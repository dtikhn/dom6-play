"""Squads and unit transfers."""
from __future__ import annotations

from collections import Counter

from ...model import commander_info as CI
from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..registry import GROUP_ADVISORY, rule


def _commander_units(ctx) -> dict[int, int]:
    """unit id -> cnr for every own commander's own unit record."""
    return {c["unit"]["id"]: cnr for cnr, c in ctx.commanders.items() if c["unit"]}


@rule(("transfer", "split", "garrison"), ("NOT_OWN_UNIT", "NOT_OWN_COMMANDER", "NOT_SAME_PROVINCE", "UNIT_IS_COMMANDER"),
      tags=("units",), sources=("cc35 T24: a commander's own unit id was transferred into another commander's squad",))
def own_units(order: dict, ctx):
    """Units must be yours and not commanders; transferred units must stand where the receiving commander stands."""
    units = ctx.own_units
    cmd_units = _commander_units(ctx)
    out = []
    for unr in order["units"]:
        if unr in cmd_units:
            out.append(err("UNIT_IS_COMMANDER", f"unit {unr} is commander #{cmd_units[unr]}'s own unit, not a troop",
                           "commanders are not squad members; move the commander itself (`order move`)",
                           data={"unit": unr, "cnr": cmd_units[unr]}))
        elif unr not in units:
            out.append(err("NOT_OWN_UNIT", f"unit {unr} is not one of your units"))
    if order["kind"] == "transfer":
        d = ctx.commander(order["to"])
        if d is None:
            out.append(err("NOT_OWN_COMMANDER", f"commander {order['to']} is not one of your commanders"))
        elif d["unit"]:
            locs = {units[u]["location"] for u in order["units"] if u in units}
            if locs and locs != {d["unit"]["location"]}:
                out.append(err("NOT_SAME_PROVINCE", "units must be in the receiving commander's province",
                               data={"units_in": sorted(locs), "commander_in": d["unit"]["location"]}))
    return out


@rule("transfer", "NO_SUCH_SQUAD", tags=("units",),
      sources=("cc35 T27: `transfer --squad 0` to a commander without squads was recorded; the writer then failed and "
               "every later order ran on STATE_FALLBACK",))
def transfer_squad(order: dict, ctx):
    """`--squad I` joins that squad of the receiving commander; an index it does not have makes a new squad (the
    writer does, ulm60: six NO_SUCH_SQUAD errors for this), so only an index outside 0-4 is refused."""
    if order.get("squad") is None or 0 <= int(order["squad"]) < 5:
        return None
    return err("NO_SUCH_SQUAD", f"squad {order['squad']}: a commander has squads 0 to 4")


LEADERSHIP_SOURCES = ("manual 5.0.1, 5.2.2: undead and demons need undead leadership, magic beings magic leadership "
                      "(undead magic beings: undead)", "cc35 T24/T25: Celestial Hounds (magic beings) transferred to a "
                      "General (no magic leadership) were left unled by the host",
                      "leadership = unit data + magic paths + items (model/commander_info.py, E27)")


@rule("transfer", ("NO_MAGIC_LEADERSHIP", "NO_UNDEAD_LEADERSHIP", "OVER_LEADERSHIP"), tags=("units",),
      sources=LEADERSHIP_SOURCES, group=GROUP_ADVISORY)
def leadership(order: dict, ctx):
    """The receiving commander can lead the units: magic beings need magic leadership, undead and demons undead
    leadership, everything else ordinary leadership. A commander with none of the kind needed cannot lead them at all
    (error for magic beings: host-observed; undead: hypothesis); beyond the amount the extra units are a warning."""
    d = ctx.commander(order["to"])
    if d is None or not d["unit"]:
        return None
    units = ctx.own_units
    new = Counter(CI.needs(units[u]["type"]["id"]) for u in order["units"] if u in units)
    if not new:
        return None
    tid = d["unit"]["type"]["id"]
    mask = d["unit"].get("afflictions_mask") or 0
    ldr = CI.leadership(tid, ctx.magic(order["to"]).value, [i["id"] for i in d["items"].values() if not i.get("inactive")], mask,
                        ctx.bless_leadership)
    already = Counter(CI.needs(units[u]["type"]["id"]) for s in d["squads"] for u in s["units"]
                      if u in units and not CI.is_mount(units[u]) and u not in order["units"])
    name = f"#{order['to']} {d['name']} ({STATIC.unit_name(tid)})"
    out = []
    if new["magic"] and ldr["magic"] <= 0:
        out.append(err("NO_MAGIC_LEADERSHIP", f"{name} has no magic leadership: it cannot lead the {new['magic']} magic "
                       "being(s); the host leaves them unled", "give them to a mage (magic leadership comes with magic "
                       "paths) or a commander with magic leadership", evidence=CONFIRMED,
                       data={"leadership": ldr}))
    if new["undead"] and ldr["undead"] <= 0:
        out.append(err("NO_UNDEAD_LEADERSHIP", f"{name} has no undead leadership: it cannot lead the {new['undead']} "
                       "undead or demon(s)", "give them to a death mage (50 per death level) or a commander with undead "
                       "leadership", evidence=HYPOTHESIS, data={"leadership": ldr}))
    for kind in ("troops", "magic", "undead"):
        if new[kind] and ldr[kind] > 0 and already[kind] + new[kind] > ldr[kind]:
            out.append(warn("OVER_LEADERSHIP", f"{name} would lead {already[kind] + new[kind]} {kind} units with "
                            f"{kind} leadership {ldr[kind]}", "units beyond the leadership lower morale or are left "
                            "out (manual 5.2.2); split them over commanders", evidence=HYPOTHESIS,
                            data={"kind": kind, "leadership": ldr[kind], "units": already[kind] + new[kind]}))
    return out


@rule(("transfer", "split"), "SQUAD_MORALE_PENALTY", tags=("units",), group=GROUP_ADVISORY,
      sources=("manual p59, Squad limits related to leadership values",
               "values between the table's rows take the lower row (user)"))
def squad_morale(order: dict, ctx):
    """A new squad costs morale when the commander already leads as many squads as its base leadership allows.
    A warning only: some splits are right (archers apart from infantry). Squad size is not judged: four regenerating
    giants are a good squad, fifteen militia are not (user, 2026-11-12)."""
    cnr = order["to"] if order["kind"] == "transfer" else order["cnr"]
    d = ctx.commander(cnr)
    if d is None or not d["unit"]:
        return None
    joins = order["kind"] == "transfer" and order.get("squad") is not None
    if joins and int(order["squad"]) in {s["index"] for s in d["squads"]}:
        return None                                   # joins an existing squad
    moving = set(order["units"])
    kept = sum(1 for q in d["squads"] if set(q["units"]) - moving)
    m = CI.squad_morale(d["unit"]["type"]["id"], kept + 1)
    name = f"#{cnr} {d['name']} ({STATIC.unit_name(d['unit']['type']['id'])})"
    out = []
    if m and m["squads"] > m["squads_without_penalty"]:
        out.append(warn("SQUAD_MORALE_PENALTY", f"{name} would lead {m['squads']} squads: {CI.squad_morale_text(m)}",
                        "put the units into one of its squads (`--squad I`, or `order merge`), or give them to a "
                        "commander with higher base leadership", evidence=CONFIRMED if m["exact"] else HYPOTHESIS, data=m))
    return out


@rule("merge", "NO_SUCH_SQUAD", tags=("units",))
def merge(order: dict, ctx):
    """Both squads exist on the commander and differ."""
    c = ctx.commander(order["cnr"])
    idx = {s["index"] for s in c["squads"]}
    if order["squad"] not in idx or order["into"] not in idx or order["squad"] == order["into"]:
        return err("NO_SUCH_SQUAD", f"squads {order['squad']} and {order['into']} must both exist and differ", f"squads: {sorted(idx)}")
    return None


@rule("transfer", "TRANSFER_TAKES_FROM", severity="warning", tags=("units",), group=GROUP_ADVISORY,
      sources=("asph1 T36, T44: `transfer --from any` took Forest Giants and manikins out of the squads of three other "
               "commanders, among them an army about to march; nothing said so",))
def takes_from(order: dict, ctx):
    """Units that stand in another commander's squad leave that commander: said, with who loses how many."""
    owner = {u: cnr for cnr, c in ctx.commanders.items() for s in c["squads"] for u in s["units"]}
    lost = Counter(owner[u] for u in order["units"] if u in owner and owner[u] != order["to"])
    if not lost:
        return None
    who = ", ".join(f"#{cnr} {(ctx.commander(cnr) or {}).get('name') or ''} loses {n}".replace("  ", " ") for cnr, n in sorted(lost.items()))
    return warn("TRANSFER_TAKES_FROM", f"{sum(lost.values())} of these units are in other commanders' squads: {who}",
                "`--from unled` (the default) takes only units in no squad", evidence=CONFIRMED,
                data={"from": dict(lost)})
