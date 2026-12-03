"""Empower, blood hunt and seduce (manual "Empowerment", "Blood Hunt", "Seduction"; GUI snapshots ea t15, t18,
t23, RE_LOG E31)."""
from __future__ import annotations

from ...fileformat.kingdom import GEM_PATHS
from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS, weakest
from ..finding import err, warn
from ..knowledge.measured import rule_evidence
from ..knowledge.prices import empower_gems
from ..registry import GROUP_ADVISORY, GROUP_OWNERSHIP, rule

EMPOWER_CODE = 5


def _int(row: dict, col: str) -> int:
    try:
        return int(row.get(col) or 0)
    except ValueError:
        return 0


# ---- empower ---------------------------------------------------------------
def empower_quote(ctx, cnr, path: str) -> dict:
    """From/to level and the gems for one more level of `path`, with what the pool holds once the commander's
    current empower order of the same path (if any) is refunded."""
    level = ctx.magic(cnr).value.get(path, 0)
    q = empower_gems(level, path)
    pool = ctx.gems_pool.get(path, 0)
    c = ctx.commander(cnr)
    if c and c["order"]["code"] == EMPOWER_CODE and c["order"]["parameter"] == GEM_PATHS.index(path):
        pool += q.amount
    return {"path": path, "from": level, "to": level + 1, "gems": q.amount, "pool": pool, "price": q.as_dict()}


@rule("empower", ("EMPOWER_BAD_PATH", "EMPOWER_NEEDS_LAB", "NOT_ENOUGH_GEMS"), evidence=CONFIRMED, tags=("empower", "lab"),
      sources=("manual Empowerment: 50 gems of the path for the first level, then 15 x the target level",
               "user 2026-11-12: empowerment needs a laboratory; blood is paid in blood slaves",
               "ea t23: Hermos astral 1 -> 2, parameter 4, astral pool 48 -> 18 (RE_LOG E31)"))
def empower(order: dict, ctx):
    """Empowering raises one gem path of the commander by a level: it needs a laboratory in the province and the
    gems of that path in the lab's pool (50 for a first level, else 15 x the new level). Holy cannot be empowered."""
    cnr, path = order["cnr"], order["path"]
    if path not in GEM_PATHS:
        return err("EMPOWER_BAD_PATH", f"{path!r} is not a path that can be empowered", f"one of {', '.join(GEM_PATHS)}")
    out = []
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["lab"].value is False:
        out.append(err("EMPOWER_NEEDS_LAB", f"commander {cnr} is in province {loc}, which has no laboratory",
                       "empowerment is done in a laboratory", evidence=rule_evidence("EMPOWER_NEEDS_LAB", HYPOTHESIS)))
    d = empower_quote(ctx, cnr, path)
    unit = "slaves" if path == "blood" else "gems"
    if d["gems"] > d["pool"]:
        out.append(err("NOT_ENOUGH_GEMS", f"empowering {path} {d['from']} -> {d['to']} costs {d['gems']} {path} {unit}; "
                       f"the lab has {d['pool']}",
                       "the GUI takes the gems when the order is given; the writer cannot mirror a debit the pool does "
                       "not cover", data=d))
    return out


@rule("empower", "EMPOWER_COST", severity="warning", evidence=CONFIRMED, group=GROUP_ADVISORY, tags=("empower",),
      sources=("manual Empowerment", "ea t23 (RE_LOG E31)"))
def empower_cost(order: dict, ctx):
    """Says what the empowerment costs and what it buys; the gems leave the pool when the order is written."""
    if order.get("path") not in GEM_PATHS:
        return None
    d = empower_quote(ctx, order["cnr"], order["path"])
    unit = "slaves" if d["path"] == "blood" else "gems"
    return warn("EMPOWER_COST", f"empower {d['path']} {d['from']} -> {d['to']}: {d['gems']} {d['path']} {unit} leave the "
                f"pool now ({d['pool']} in it)", "another order for this commander gives them back",
                evidence=d["price"]["evidence"], data=d)


# ---- blood hunt ------------------------------------------------------------
def blood_hunt_odds(ctx, cnr) -> dict | None:
    """The manual's three checks for a hunt where the commander stands (population as the game shows it)."""
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    blood = ctx.magic(cnr).value.get("blood", 0)
    pop = f.get("population") or 0
    level = min(100, 10 + 30 * blood)
    popc = min(100, pop // 75)
    unrest = min(100, (f.get("unrest") or 0) // 4)
    chance = round(level * popc * (100 - unrest) / 10000)
    return {"province": loc, "blood_level": blood, "population": pop, "unrest": f.get("unrest") or 0,
            "level_check": level, "population_check": popc, "unrest_fail": unrest, "success_percent": chance,
            "slaves_on_success": f"d6 + {blood}", "unrest_added": "d(3 x slaves + 4) on success, d6 - 1 on failure"}


@rule("blood_hunt", "NOT_OWN_PROVINCE", group=GROUP_OWNERSHIP, evidence=rule_evidence("BLOOD_HUNT_NOT_OWN", HYPOTHESIS),
      tags=("blood",),
      sources=("manual Blood Hunt", "ea t15: the pretender in own province 27 got order 8 (RE_LOG E31)"))
def blood_hunt_province(order: dict, ctx):
    """Blood hunting is done in a province you own."""
    loc = ctx.location(order["cnr"])
    if loc is not None and loc not in ctx.own_provinces:
        return err("NOT_OWN_PROVINCE", f"commander {order['cnr']} is in province {loc}, which you do not own",
                   evidence=rule_evidence("BLOOD_HUNT_NOT_OWN", HYPOTHESIS))
    return None


@rule("blood_hunt", "BLOOD_HUNT_ODDS", severity="warning", evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("blood",),
      sources=("manual Blood Hunt: level check 10 + 30 x blood level %, population check population / 75 %, unrest "
               "check unrest / 4 % failure; d6 + level slaves; unrest rises",
               "user 2026-11-12: any commander can hunt"))
def blood_hunt_odds_rule(order: dict, ctx):
    """Any commander may hunt; the odds follow the blood level, the population and the unrest, and every hunt raises
    unrest. Reported with each order so the hunter and the province can be chosen."""
    d = blood_hunt_odds(ctx, order["cnr"])
    if d is None:
        return None
    return warn("BLOOD_HUNT_ODDS", f"blood hunt in {d['province']} (repeats every month until another order; the "
                f"hunter carries the slaves): about {d['success_percent']}% to find "
                f"{d['slaves_on_success']} slaves (blood {d['blood_level']}: {d['level_check']}%, population "
                f"{d['population']}: {d['population_check']}%, unrest {d['unrest']}: -{d['unrest_fail']}%); unrest rises "
                "either way",
                "hunt with blood mages in populous provinces and keep unrest down (patrol)" if d["success_percent"] < 50 else "",
                evidence=HYPOTHESIS, data=d)


# ---- stealth: sneak, hide ---------------------------------------------------
def _stealthy(row: dict) -> bool:
    return _int(row, "stealthy") > 0


def unstealthy_troops(ctx, cnr) -> dict[str, int]:
    """Unit types under the commander that cannot sneak (mounts, which are separate unit records, left out)."""
    from ...staticdata.loader import STATIC
    c = ctx.commander(cnr) or {}
    mounts = {_int(r, "mountmnr") for r in STATIC.units.values() if _int(r, "mountmnr")}
    out: dict[str, int] = {}
    for sq in c.get("squads") or []:
        for unr in sq["units"]:
            u = ctx.own_units.get(unr)
            tid = u["type"]["id"] if u else None
            if tid is None or tid in mounts or _stealthy(STATIC.units.get(tid) or {}):
                continue
            out[u["type"]["name"]] = out.get(u["type"]["name"], 0) + 1
    return out


@rule(("sneak", "hide"), ("NOT_STEALTHY", "SNEAK_WITH_TROOPS"), evidence=CONFIRMED, tags=("move", "stealth"),
      sources=("manual Sneak / Hide: stealthy commanders, leading only stealthy units",
               "E32 host: Kaspar the Commander (not stealthy) 'invalid host_order 74' and then 'invalid host_order 2'; "
               "The Lost One (stealth 55) leading 30 Lobo Guards 'invalid host_order 2', and the same sneak carried "
               "out once the guards were left behind"))
def stealth(order: dict, ctx):
    """Sneaking and hiding need a stealthy commander; a sneaking commander can take only stealthy units along."""
    cnr = order["cnr"]
    row = ctx.unit_row(cnr)
    if not row:
        return None
    if not _stealthy(row):
        return err("NOT_STEALTHY", f"commander {cnr} ({row.get('name') or 'unit'}) is not stealthy: the host rejects "
                   f"{order['kind']}", "scouts, spies, assassins and other stealthy units can",
                   evidence=rule_evidence("NOT_STEALTHY", HYPOTHESIS))
    troops = unstealthy_troops(ctx, cnr)
    if troops and order["kind"] == "sneak":
        return err("SNEAK_WITH_TROOPS", f"commander {cnr} leads units that are not stealthy ({troops}): the host rejects "
                   "the sneak", f"leave them behind first (`dom order garrison <ids>`; ids: `dom show commander {cnr} --ids`)",
                   evidence=rule_evidence("SNEAK_WITH_TROOPS", HYPOTHESIS), data={"units": troops})
    return None


# ---- auto search -------------------------------------------------------------
@rule("auto_search", ("AUTO_SEARCH_NEEDS_MAGE", "NOT_OWN_PROVINCE"), evidence=CONFIRMED, tags=("sites",),
      sources=("user 2026-11-12: a mage on Auto Search wanders and searches the provinces not yet searched by a mage of "
               "its power or more in its paths; the host renews the order; with nothing left it changes to defend",
               "turn files: 43 commanders with order 85, all mages in own provinces",
               "E32 host: Kleophon and Plakos searched their provinces and walked on; Elohar (no magic) was read back as "
               "defend"))
def auto_search(order: dict, ctx):
    """Auto Search is for a commander with a magic path or priest level, standing in a province of yours."""
    cnr = order["cnr"]
    out = []
    m = ctx.magic(cnr)
    if not any(m.value.values()):
        out.append(err("AUTO_SEARCH_NEEDS_MAGE", f"commander {cnr} has no magic path: the order would do nothing",
                       evidence=weakest(rule_evidence("AUTO_SEARCH_NEEDS_MAGE", HYPOTHESIS), m.evidence)))
    loc = ctx.location(cnr)
    if loc is not None and loc not in ctx.own_provinces:
        out.append(err("NOT_OWN_PROVINCE", f"commander {cnr} is in province {loc}, which you do not own; Auto Search was "
                       "only ever seen in own provinces", evidence=HYPOTHESIS))
    return out


@rule("auto_search", "AUTO_SEARCH_WANDERS", severity="warning", evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("sites",),
      sources=("user 2026-11-12", "E32 host: after its province each mage walked to another own province; one kept the "
               "order there, two arrived on defend"))
def auto_search_note(order: dict, ctx):
    """The mage leaves on its own: it picks the provinces, walks alone, and may end on defend somewhere else."""
    return warn("AUTO_SEARCH_WANDERS", f"commander {order['cnr']} will search here and then walk on its own to other "
                "provinces of yours; check where it is each turn (it may arrive on defend and need the order again)",
                "use `search_sites` to search one province and stay", evidence=HYPOTHESIS)


# ---- assassinate -------------------------------------------------------------
@rule("assassinate", ("ASSASSIN_NO_ABILITY", "ASSASSINATE_OWN_PROVINCE"), evidence=CONFIRMED, tags=("assassinate",),
      sources=("manual Assassinate: a random enemy commander in that province is targeted; the assassin fights it, with "
               "any guards or townsfolk nearby", "user 2026-11-12: the rules are those of seduce, the perk is Assassin",
               "unit data column assassin",
               "E32 host: The Lost One (assassin) in independent 56 and 46 'tried to assassinate' a commander; in own "
               "province 47 the same order, and a plain commander's, were 'invalid host_order 48'"))
def assassinate(order: dict, ctx):
    """Assassination needs a unit with the Assassin ability, standing in a province that is not yours."""
    cnr = order["cnr"]
    row = ctx.unit_row(cnr)
    out = []
    if _int(row, "assassin") <= 0:
        out.append(err("ASSASSIN_NO_ABILITY", f"commander {cnr} ({row.get('name') or 'unit'}) is not an assassin",
                       evidence=rule_evidence("ASSASSIN_NO_ABILITY", HYPOTHESIS)))
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["own"] and not f["besieging"]:
        out.append(err("ASSASSINATE_OWN_PROVINCE", f"commander {cnr} is in your own province {loc}: there is no enemy "
                       "commander to assassinate", f"sneak into an enemy province first, without troops (`dom order sneak "
                       f"{cnr} <province>`), and assassinate next turn",
                       evidence=rule_evidence("ASSASSINATE_OWN_PROVINCE", HYPOTHESIS)))
    return out


@rule("assassinate", ("ASSASSINATE_AT_SIEGE", "ASSASSINATE_RANDOM_TARGET"), severity="warning", evidence=HYPOTHESIS,
      group=GROUP_ADVISORY, tags=("assassinate",),
      sources=("manual Assassinate: the target is random; walls protect a besieged target unless the assassin flies, "
               "teleports or scales walls", "E32 host: one of two attempts cost the assassin its life"))
def assassinate_advice(order: dict, ctx):
    """The game picks the victim, and the assassin fights it alone: it can die. A siege's walls are in the way."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    row = ctx.unit_row(cnr)
    out = [warn("ASSASSINATE_RANDOM_TARGET", "the game picks the enemy commander (the order has no target); the assassin "
                "fights it alone, with any bodyguards, and can die", evidence=HYPOTHESIS)]
    if (f["besieged"] or f["besieging"]) and not (_int(row, "flying") > 0 or _int(row, "teleport") > 0):
        out.append(warn("ASSASSINATE_AT_SIEGE", f"a siege is on in province {loc}: an assassin cannot cross the walls "
                        "unless it flies, teleports or scales walls", evidence=HYPOTHESIS))
    return out


# ---- change shape ------------------------------------------------------------
def other_shape(row: dict) -> int | None:
    """The monster number a unit can change to at will (unit data `shapechange`), or None."""
    n = _int(row, "shapechange")
    return n if n > 0 else None


SHAPE_STATS = ("hp", "size", "prot", "mr", "mor", "str", "att", "def", "prec", "ap", "mapmove", "enc")
SHAPE_SLOTS = (("hand", "hand"), ("bow", "bow"), ("head", "head"), ("body", "body"), ("foot", "feet"))


def _slots(row: dict) -> dict[str, int]:
    return {name: _int(row, col) for col, name in SHAPE_SLOTS}


def shape_changes(now: dict, other: dict) -> str:
    """One line on what differs between two shapes in the unit data: base stats (the game adds dominion, age and
    items on top), item slots, and the shape's own magic adjustment."""
    parts = [f"{k} {_int(now, k)}->{_int(other, k)}" for k in SHAPE_STATS if _int(now, k) != _int(other, k)]
    a, b = _slots(now), _slots(other)
    lost = [n for n in a if a[n] and not b[n]] + (["head (crowns only)"] if _int(other, "crownonly") and not _int(now, "crownonly") else [])
    gained = [n for n in a if b[n] and not a[n]]
    if lost:
        parts.append("loses slots: " + ", ".join(lost))
    if gained:
        parts.append("gains slots: " + ", ".join(gained))
    for row, label in ((other, "magic in the new shape"), (now, "magic in this shape")):
        boosts = [f"{'all paths' if k == 'magicboostALL' else k[len('magicboost'):]} {_int(row, k):+d}"
                  for k in sorted(row) if k.startswith("magicboost") and _int(row, k)]
        if boosts:
            parts.append(f"{label} (unit data): " + ", ".join(boosts))
    for flag in ("flying", "stealthy", "amphibian", "aquatic"):
        if bool(_int(now, flag)) != bool(_int(other, flag)):
            parts.append(("gains " if _int(other, flag) else "loses ") + flag)
    return "; ".join(parts)


def idle_items(items: dict, other: dict) -> list[str]:
    """Carried items the other shape has no slot for: they stay on the commander and do nothing (user, game screen,
    2026-11-15). `items` is the commander's slot -> item dict."""
    cap = _slots(other)
    out = []
    for slot, it in (items or {}).items():
        kind = next((n for n in cap if slot.startswith(n)), None)
        if kind is None or not it:
            continue
        crown = (STATIC.items.get(it.get("id")) or {}).get("type") == "crown"
        if not cap[kind] or (kind == "head" and _int(other, "crownonly") and not crown):
            out.append(it.get("name") or str(it.get("id")))
    return out


@rule("change_shape", ("SHAPE_NO_OTHER", "SHAPE_ITEMS_IDLE"), evidence=CONFIRMED, tags=("shape",),
      sources=("unit data column shapechange (180 units; modding manual #shapechange: 'able to change shape to and from "
               "another monster')", "manual p. 31: a dragon pretender stays a wizard until the change shape order or a wound",
               "RE_LOG E52: the host took the other shape written as the unit's monster number (Linnormr -> Svartalf "
               "Mastersmith, Sorgina -> Black Cat), hit points rescaled, no cheat line"))
def change_shape(order: dict, ctx):
    """Only a unit with a second shape it can take at will can change shape. Items the new shape has no slot for
    stay on the commander without effect (user, from the game screen)."""
    cnr = order["cnr"]
    row = ctx.unit_row(cnr)
    c = ctx.commander(cnr)
    if c is None:
        return None
    shape = other_shape(row)
    if shape is None:
        return err("SHAPE_NO_OTHER", f"commander {cnr} ({row.get('name') or 'unit'}) has no other shape to change to")
    idle = idle_items(c.get("items"), STATIC.units.get(shape) or {})
    if idle:
        return warn("SHAPE_ITEMS_IDLE", f"as {STATIC.unit_name(shape)} commander {cnr} has no slot for {', '.join(idle)}: the items stay "
                    "on it and do nothing until it changes back", evidence=HYPOTHESIS, data={"items": idle, "shape": shape})
    return None


# ---- seduce ----------------------------------------------------------------
SEDUCE_COLUMNS = ("seduce", "succubus", "corrupt")


def seduce_kinds(row: dict) -> list[str]:
    return [k for k in SEDUCE_COLUMNS if _int(row, k) > 0]


@rule("seduce", ("SEDUCE_NO_ABILITY", "SEDUCE_OWN_PROVINCE"), evidence=CONFIRMED, tags=("seduce",),
      sources=("manual Seduction / Dream Seduction / Corruption", "unit data columns seduce, succubus, corrupt",
               "user 2026-11-12: seduce is offered only in a province that is not yours (after sneaking in, or at a siege)",
               "ea t18: Mantineia the Oreiad (seduce 9) in independent province 25 got order 72 (RE_LOG E31)"))
def seduce(order: dict, ctx):
    """Seduction needs a unit with the ability, standing in a province that is not yours (reached by sneaking)."""
    cnr = order["cnr"]
    row = ctx.unit_row(cnr)
    out = []
    kinds = seduce_kinds(row)
    if not kinds:
        out.append(err("SEDUCE_NO_ABILITY", f"commander {cnr} ({row.get('name') or 'unit'}) cannot seduce",
                       "units with Seduction (dryads, nagini, oreiads ...) can",
                       evidence=rule_evidence("SEDUCE_NO_ABILITY", HYPOTHESIS)))
    elif "seduce" not in kinds:
        out.append(warn("SEDUCE_NO_ABILITY", f"commander {cnr} has {' / '.join(kinds)}, not plain Seduction: order 72 was "
                        "captured for Seduction only; dream seduction and corruption may use another order code",
                        evidence=HYPOTHESIS))
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["own"] and not f["besieging"]:     # at a siege the enemy is in the province too (user)
        out.append(err("SEDUCE_OWN_PROVINCE", f"commander {cnr} is in your own province {loc}: there is no enemy "
                       "commander to seduce", f"sneak into an enemy province first (`dom order sneak {cnr} <province>`) "
                       "and seduce next turn", evidence=rule_evidence("SEDUCE_OWN_PROVINCE", HYPOTHESIS)))
    return out


@rule("seduce", ("SEDUCE_AT_SIEGE", "SEDUCE_NO_FRIENDLY_NEIGHBOUR", "SEDUCE_RANDOM_TARGET"), severity="warning",
      evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("seduce",),
      sources=("manual Seduction: the seducer must be adjacent to a friendly province into which the target is taken "
               "(a flying seducer takes it to the capital); it cannot be attempted when besieged or besieging a fort "
               "unless the seducer flies, teleports or scales walls; a failed attempt may end in an assassination fight",
               "ea t18: the order stores no target"))
def seduce_advice(order: dict, ctx):
    """The manual's conditions the file does not show: a friendly province next door (unless the seducer flies), no
    siege in the way, and a victim the game picks."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    row = ctx.unit_row(cnr)
    mobile = _int(row, "flying") > 0 or _int(row, "teleport") > 0
    out = [warn("SEDUCE_RANDOM_TARGET", "the game picks the enemy commander (the order has no target); a badly failed "
                "attempt becomes a fight between the seducer and the victim", evidence=HYPOTHESIS)]
    if (f["besieged"] or f["besieging"]) and not mobile:
        out.append(warn("SEDUCE_AT_SIEGE", f"a siege is on in province {loc}: seduction cannot reach across the walls "
                        "unless the seducer flies, teleports or scales walls", evidence=HYPOTHESIS))
    if not mobile and not any(n in ctx.own_provinces for n in ctx.neighbours(loc)):
        out.append(warn("SEDUCE_NO_FRIENDLY_NEIGHBOUR", f"no province of yours borders {loc}: the seduced commander is "
                        "taken into an adjacent friendly province, and there is none", evidence=HYPOTHESIS))
    return out
