"""Battle plan: scripts, squads, placement."""
from __future__ import annotations

from ...fileformat.commander import MAX_SQUADS
from ...orders.types import FORMATIONS, OWN_STANCES, SCRIPT_ACTIONS, SQUAD_STANCES, TARGETS
from ...staticdata import terrain as T
from ...staticdata.loader import STATIC
from ...model import commander_info as CI
from collections import Counter

from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..knowledge import sea
from ..registry import GROUP_ADVISORY, rule


def _enum(value, table: dict, code: str, what: str):
    if isinstance(value, str) and value not in table:
        return err(code, f"unknown {what} {value!r}", f"one of {sorted(table)}")
    return None


@rule("script", ("BAD_SCRIPT", "NO_SUCH_SPELL", "SPELL_NOT_KNOWN", "BAD_STANCE", "BAD_TARGET"), tags=("battle",),
      sources=("ulm60 T18: scripted spells that were not researched; the game blanked the slots",))
def script(order: dict, ctx):
    """Script slots are spell ids or known actions; stance and target are known values. A scripted spell must be
    researched: the game empties a slot with a spell the nation does not know."""
    out = []
    for s in order.get("slots") or []:
        if isinstance(s, str) and s not in SCRIPT_ACTIONS:
            out.append(err("BAD_SCRIPT", f"unknown script action {s!r}", f"one of {sorted(SCRIPT_ACTIONS)} or a spell id"))
        elif isinstance(s, int) and s >= 0 and STATIC.spells.get(s) is None:
            out.append(err("NO_SUCH_SPELL", f"spell {s} unknown"))
        elif isinstance(s, int) and s > 0 and ctx.known_spells and s not in ctx.known_spells:
            hint = "see `dom show spells`"
            if str(STATIC.spells[s].get("school")) == "7":
                # manual (Divine spells): a god with a path at 4+ replaces Banishment and Smite by its path's version;
                # foxgame Ulm T50 read this refusal as "holy spells cannot be scripted"
                divine = sorted(STATIC.spells[k]["name"] for k in ctx.known_spells
                                if str((STATIC.spells.get(k) or {}).get("school")) == "7")
                hint = ("a divine spell your priests do not have: a god with a path at 4 or more replaces Banishment "
                        "and Smite by its path's version. Your priests know: " + ", ".join(divine))
            out.append(err("SPELL_NOT_KNOWN", f"{STATIC.spells[s]['name']} is not among your known spells: the game empties the slot",
                           hint))
    out += [p for p in (_enum(order.get("own_order"), OWN_STANCES, "BAD_STANCE", "battle order"),
                        _enum(order.get("own_target"), TARGETS, "BAD_TARGET", "target")) if p]
    return out


# Battle spells that raise the caster's own paths by one for the rest of the battle (report/spells.py PATH_BOOSTS keys;
# the storm-only air and underwater-only water boosts are left out: they depend on the battlefield).
SELF_BOOSTS = {(23, 262144): ("fire",), (23, 4096): ("earth",), (23, 1048576): ("nature",),
               (23, 128): ("fire", "air", "water", "earth", "astral", "death", "nature", "glamour"),
               (81, 40): ("astral",)}


def _self_boost(spell: int) -> tuple[str, ...]:
    from ...report import spells as S
    row = STATIC.spells.get(spell) or {}
    return SELF_BOOSTS.get((S._effect_number(row), S._int(row.get("damage"))), ())


def _with_gems(s: dict, levels: dict, gems: dict) -> tuple[bool, str | None, int]:
    """Can gems make up the difference? Manual (Using gems in combat): a gem raises the mage's skill in its path by
    one for one spell, never by more than one, only in a path the mage has, and a mage uses at most as many gems a
    round as its skill in that path. So a spell one level short in one path is cast with its gem cost + 1 gems of
    that path (F1 casts Phoenix Power with 1 fire gem; an F3 mage casts an F4 spell of 2 gems with 3).
    Returns (possible at all, the path, gems needed a cast)."""
    from ...constraints.knowledge import spells as K
    short = [(p, n) for p, n in s["req"] if levels.get(p, 0) < n]
    if len(short) != 1:
        return False, None, 0
    p, n = short[0]
    have = levels.get(p, 0)
    if have < 1 or n - have != 1:
        return False, p, 0
    need = (s["gems"] if K.primary_gem_path(s["id"]) == p else 0) + 1
    return need <= have, p, need


@rule("script", "SCRIPT_CANT_CAST", severity="warning", evidence=HYPOTHESIS, tags=("battle",),
      sources=("hellenika_test T1: `order --check script 242 1264` passed for a Wise Figure (E1 D1) that cannot cast "
               "Communion Slave (S1)", "ulm60 T18: the game replaces a scripted spell the caster cannot use",
               "foxgame: Witch Hunters F2 with Phoenix Power (+1 fire) in slot 1 warned for F3 spells after it, 178 times",
               "manual, Using gems in combat (user 2026-12-02): one gem raises a path by one for one spell, at most as "
               "many gems a round as the mage's skill in that path"))
def script_paths(order: dict, ctx):
    """Scripted spells the commander cannot cast: its paths (items and its own magic boost counted), raised by the
    self-boosts scripted in earlier slots (Phoenix Power, Summon Earthpower ...), short by one level that carried
    gems cannot make up. The game casts something else in that slot. One finding per commander."""
    from ...report import spells as S
    from .rituals import boosted_paths
    c = ctx.commander(order.get("cnr"))
    if not c or not c.get("unit"):
        return None
    levels = dict(boosted_paths(ctx, order["cnr"])[0])
    gems = c.get("gems") or {}
    cant, short_gems = [], []
    for slot in order.get("slots") or []:
        if not isinstance(slot, int) or slot <= 0 or STATIC.spells.get(slot) is None:
            continue
        s = S.spell_row(slot)
        if not s or not s["req"]:
            continue
        if not S.can_cast(s, levels):
            ok, p, need = _with_gems(s, levels, gems)
            if ok and gems.get(p, 0) >= need:
                pass                                   # cast with gems; the boost below still counts once it is cast
            elif ok:
                short_gems.append(f"{s['name']} (needs {need} {p} gem(s) a cast, carries {gems.get(p, 0)})")
                continue
            else:
                cant.append(f"{s['name']} ({''.join(f'{S.LETTERS.get(q, q)}{n}' for q, n in s['req'])})")
                continue
        for p in _self_boost(slot):                    # the boost holds for the rest of the battle
            if levels.get(p, 0) >= 1:
                levels[p] = levels[p] + 1
    if not cant and not short_gems:
        return None
    has = "".join(f"{S.LETTERS.get(p, p)}{v}" for p, v in boosted_paths(ctx, order["cnr"])[0].items() if v) or "no magic"
    parts = []
    if cant:
        parts.append("cannot cast " + ", ".join(cant))
    if short_gems:
        parts.append("could cast with gems it does not carry: " + ", ".join(short_gems))
    return warn("SCRIPT_CANT_CAST", f"#{c['cnr']} {c['name']} ({has}): " + "; ".join(parts) + ": the game casts "
                "something else in those slots", "boosts scripted earlier and carried gems are counted; "
                "`dom show spells --caster <cnr> --battle` lists what it can cast", evidence=HYPOTHESIS,
                data={"cannot": cant, "gems_short": short_gems, "paths": levels})


@rule("squad", ("NO_SUCH_SQUAD", "BAD_FORMATION", "BAD_STANCE", "BAD_TARGET"), tags=("battle",))
def squad(order: dict, ctx):
    """The squad index exists on the commander; formation, order and target are known values."""
    c = ctx.commander(order["cnr"])
    i = order["squad"]
    out = []
    if not isinstance(i, int) or not 0 <= i < MAX_SQUADS or not any(s["index"] == i for s in c["squads"]):
        out.append(err("NO_SUCH_SQUAD", f"commander {c['cnr']} has no squad {i}", f"squads: {[s['index'] for s in c['squads']]}"
                       "; a transfer that was only checked (`order --check`) made no squad: record it first"))
    out += [p for p in (_enum(order.get("formation"), FORMATIONS, "BAD_FORMATION", "formation"),
                        _enum(order.get("order"), SQUAD_STANCES, "BAD_STANCE", "squad order"),
                        _enum(order.get("target"), TARGETS, "BAD_TARGET", "target")) if p]
    return out


@rule("squad", "FORMATION_NEEDS_GOOD_LEADER", tags=("battle",), group=GROUP_ADVISORY,
      sources=("manual p59: line, double line and sparse line are 'only available to good commanders'",
               "good = base leadership 100 or more, the tier that leads three squads (user, unconfirmed)"))
def formation_leader(order: dict, ctx):
    """Line formations need a good commander; with a weaker one the game may keep the old formation."""
    f = order.get("formation")
    name = f if isinstance(f, str) else next((k for k, v in FORMATIONS.items() if v == f), None)
    if name not in ("line", "double_line", "sparse"):
        return None
    c = ctx.commander(order["cnr"])
    m = CI.squad_morale(c["unit"]["type"]["id"]) if c and c["unit"] else None
    if m and m["squads_without_penalty"] < CI.GOOD_LEADER_SQUADS:
        return warn("FORMATION_NEEDS_GOOD_LEADER", f"{name} needs a good commander; #{c['cnr']} {c['name']} has base "
                    f"leadership {m['base_leadership']}", "use box or skirmish, or put the squad under a commander with "
                    "base leadership 100 or more", evidence=HYPOTHESIS, data=m)
    return None



def _waters(ctx, c) -> list[tuple[int, bool]]:
    """(province, is sea) for where the commander stands and where its move order leads."""
    loc = c["unit"]["location"] if c and c["unit"] else None
    o = c.get("order") or {}
    pids = [loc] + ([o.get("parameter"), o.get("param2")] if o.get("code") in (1, 2) else [])
    return [(p, T.is_sea(ctx.terrain_mask(p))) for p in dict.fromkeys(pids) if p and ctx.province_exists(p)]


@rule(("script", "squad"), "UNDERWATER_BATTLE", severity="warning", tags=("battle", "sea"),
      sources=("effects_spells modifiers: 'May Use Underwater', 'Use Underwater Only' (manual: NUW, UW)",
               "ulm60 T66-T71: crossbows on fire orders and Magma Bolts scripts in sea 31"))
def underwater_plan(order: dict, ctx):
    """For a commander that stands in a sea or is ordered into one: spells without the underwater mark cannot be
    cast there and most missile weapons do not work; underwater-only spells do not work on land."""
    c = ctx.commander(order["cnr"])
    if c is None or not c["unit"]:
        return None
    out = []
    for pid, wet in _waters(ctx, c):
        if order["kind"] == "script":
            notes = sea.battle_notes(ctx, order["cnr"], wet, slots=order.get("slots") or [], squads=[])
        else:
            name = order.get("order")
            name = name if isinstance(name, str) else next((k for k, v in SQUAD_STANCES.items() if v == name), None)
            sq = next((s for s in c["squads"] if s["index"] == order.get("squad")), None)
            notes = sea.battle_notes(ctx, order["cnr"], wet, slots=[], squads=[dict(sq, battle_order=name)]) if sq and wet else []
        if notes:
            out.append(warn("UNDERWATER_BATTLE", f"{pid} is {'a sea' if wet else 'land'}: " + "; ".join(notes),
                            evidence=CONFIRMED, data={"province": pid, "underwater": wet, "notes": notes}))
    return out[:1]


UNDISCIPLINED_SOURCES = (
    "the game: undisciplined units fight as a loose skirmish line and cannot be given formations (user, 2026-11-15)",
    "asph1 T3-T5: squads with Satyrs or Satyr Sneaks set to box + attack / hold_and_attack read back as skirmish, "
    "order none, every month; position and target were kept; a Black Minotaur squad with satyrs mixed in lost its "
    "order too, pure manikin and infantry squads kept theirs")


def _undisciplined(ctx, unit_ids) -> Counter:
    out: Counter = Counter()
    for u in unit_ids:
        t = (ctx.own_units.get(u) or {}).get("type") or {}
        if CI.is_undisciplined(t.get("id")):
            out[t.get("name") or "unit"] += 1
    return out


@rule("squad", "SQUAD_UNDISCIPLINED", severity="warning", tags=("battle",), group=GROUP_ADVISORY, sources=UNDISCIPLINED_SOURCES)
def squad_undisciplined(order: dict, ctx):
    """A squad with undisciplined units (satyrs, forest giants, soulless) keeps no formation but skirmish and no
    battle order: the game resets both when the turn is hosted. Position and target are kept."""
    f, st = order.get("formation"), order.get("order")
    fname = f if isinstance(f, str) else next((k for k, v in FORMATIONS.items() if v == f), None)
    if (f is None or fname == "skirmish") and st is None:
        return None
    c = ctx.commander(order["cnr"])
    sq = next((s for s in (c or {}).get("squads") or [] if s["index"] == order.get("squad")), None)
    wild = _undisciplined(ctx, sq["units"]) if sq else None
    if not wild:
        return None
    what = " and ".join(x for x in ("the formation" if f is not None and fname != "skirmish" else "",
                                    "the battle order" if st is not None else "") if x)
    return warn("SQUAD_UNDISCIPLINED", f"squad {order['squad']} of commander {order['cnr']} has undisciplined units "
                f"({', '.join(f'{n} x {k}' for k, n in wild.items())}): the game resets {what} to skirmish / no order. "
                "Position and target are kept",
                "undisciplined units advance and fight on their own; keep them in a squad of their own, since one of "
                "them costs the whole squad its formation and order", evidence=CONFIRMED,
                data={"undisciplined": dict(wild)})


@rule("transfer", "SQUAD_UNDISCIPLINED_MIX", severity="warning", tags=("units", "battle"), group=GROUP_ADVISORY,
      sources=UNDISCIPLINED_SOURCES)
def undisciplined_mix(order: dict, ctx):
    """Undisciplined units joining a squad of disciplined ones (or the reverse) cost that squad its formation and
    battle order."""
    if order.get("squad") is None:
        return None
    c = ctx.commander(order["to"])
    sq = next((s for s in (c or {}).get("squads") or [] if s["index"] == int(order["squad"])), None)
    if not sq or not sq["units"]:
        return None
    new, old = _undisciplined(ctx, order["units"]), _undisciplined(ctx, sq["units"])
    new_all, old_all = sum(new.values()) == len(order["units"]), sum(old.values()) == len(sq["units"])
    if (new and not old) or (old and not new and not new_all and order["units"]):
        wild = new or old
        return warn("SQUAD_UNDISCIPLINED_MIX", f"squad {order['squad']} of commander {order['to']} would mix undisciplined "
                    f"units ({', '.join(f'{n} x {k}' for k, n in wild.items())}) with disciplined ones: the whole squad "
                    "then fights as skirmish with no battle order",
                    "leave out --squad (a new squad) or pick a squad of the same kind", evidence=CONFIRMED,
                    data={"undisciplined": dict(wild)})
    return None
