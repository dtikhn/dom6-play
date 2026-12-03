"""What a commander can do, computed from the unit data, its magic paths, items and afflictions.

Leadership (RE_LOG E27): the unit data's base values plus what magic skill adds, as the manual (5.0.1, the
Freak Lord example in 8.5.1.2, the chapter-17 entries) and dom6inspector's MUnit.js state it. Only a commander
with some leadership gets the magic part:
- magic leadership +10 per level of fire, air, water, earth, nature, glamour and blood, +20 per astral level;
- undead leadership +50 per death level and +10 per blood level;
- leadership +10 per fire level;
- items add their `ldr-n`, `ldr-u`, `ldr-m`.
Experience and hero abilities are not counted (not decoded). Hypothesis evidence throughout.

Research points (manual 8.8, user 2026-11-09): 5 + 2 x the non-holy path levels + the research bonus + the
province's magic scale (+1 per Magic step, -1 per Drain step); dementia halves it; never below 1 for a mage.
"""
from __future__ import annotations

from ..fileformat.kingdom import PATH_NAMES
from ..staticdata import afflictions as AFF
from ..staticdata.datasets import on_switch
from ..staticdata.loader import STATIC

LETTERS = "FAWESDNGBH"
NON_HOLY = tuple(p for p in PATH_NAMES if p != "holy")
LEADERSHIP_SOURCE = ("unit data base values + magic paths (manual 5.0.1, 8.5.1.2 example; dom6inspector MUnit.js) "
                     "+ items; experience and hero abilities not counted")
# random-pick masks: 128 F ... 32768 B, 65536 H (staticdata/decode.py)
NON_HOLY_MASK = 128 | 256 | 512 | 1024 | 2048 | 4096 | 8192 | 16384 | 32768


def _int(v, default: int = 0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _row(type_id: int | None) -> dict:
    return STATIC.units.get(type_id or -1) or {}


def display_name(s: str | None) -> str | None:
    """Names are stored as single-byte text; the game writes some generated names in UTF-8 ('Van D\\xc3\\xbck').
    Show those decoded; leave real latin-1 names ('G\\xfcnter') as they are. The stored bytes never change."""
    from ..binio.cursor import recover_utf8
    return recover_utf8(s)


def paths_text(magic: dict) -> str:
    """{'air': 1, 'holy': 1} -> 'A1H1' in the game's path order."""
    return "".join(f"{L}{magic[p]}" for L, p in zip(LETTERS, PATH_NAMES) if magic.get(p))


def is_mindless(type_id: int | None) -> bool:
    """Mindless: morale 50 in the data (manikins, longdead, soulless, vine men, golems). Mindless units and all
    others cannot share a squad (the game's interface; asph1 T23/T26)."""
    return _int(_row(type_id).get("mor")) == 50


def is_undisciplined(type_id: int | None) -> bool:
    """Undisciplined units (satyrs, forest giants, soulless) take no formation: they fight as a loose skirmish
    line whatever the squad is set to (asph1 T3-T5: `box` read back as skirmish)."""
    return _int(_row(type_id).get("undisciplined")) > 0


def is_sacred_type(type_id: int | None) -> bool:
    """Sacred: the sacred flag or any holy (priest) level. Every priest is sacred (user 2026-11-09)."""
    r = _row(type_id)
    return _int(r.get("holy")) > 0 or _int(r.get("H")) > 0


def is_mage_type(type_id: int | None) -> bool:
    """A mage: a fixed non-holy path, or a random pick that can land on one."""
    r = _row(type_id)
    if any(_int(r.get(L)) > 0 for L in LETTERS[:-1]):
        return True
    return any(_int(r.get(f"nbr{i}")) and _int(r.get(f"rand{i}")) and _int(r.get(f"mask{i}")) & NON_HOLY_MASK
               for i in range(1, 7))


def needs(type_id: int | None) -> str:
    """The leadership a unit needs: undead and demons undead leadership (also when they are magic beings,
    manual 5.2.2), magic beings magic leadership, everything else ordinary leadership."""
    r = _row(type_id)
    if _int(r.get("undead")) or _int(r.get("demon")):
        return "undead"
    if _int(r.get("magicbeing")):
        return "magic"
    return "troops"


PATH_OF_LETTER = dict(zip(LETTERS, PATH_NAMES))


def unit_boost(type_id: int | None, magic: dict) -> dict:
    """The unit's own magic boost (BaseU magicboostF..magicboostALL; mod #magicboost): path -> change, only on the
    non-holy paths it has. Hellenika T1->T2 host: Athenaia (A3 E3 S3, +1 all) searched sites at A4 E4 S4 and
    researched 6 points over the unboosted estimate."""
    r = _row(type_id)
    every = _int(r.get("magicboostALL"))
    out = {}
    for L in LETTERS[:-1]:
        p = PATH_OF_LETTER[L]
        if _int(magic.get(p)) > 0:
            b = every + _int(r.get(f"magicboost{L}"))
            if b:
                out[p] = b
    return out


def boosted(type_id: int | None, magic: dict) -> dict:
    """Path levels with the unit's own magic boost (never below 0)."""
    m = dict(magic)
    for p, b in unit_boost(type_id, magic).items():
        m[p] = max(0, _int(m.get(p)) + b)
    return m


def effective_magic(magic: dict, mask: int | None) -> dict:
    """Path levels a commander can use: feeble minded none (non-holy), mute halved (hypothesis)."""
    m = dict(magic)
    if mask and mask & AFF.FEEBLE_MINDED:
        return {p: v for p, v in m.items() if p == "holy"}
    if mask and mask & AFF.MUTE:
        return {p: (v if p == "holy" else v // 2) for p, v in m.items() if p == "holy" or v // 2}
    return m


BLESS_LEADERSHIP = {160: "troops", 158: "magic", 159: "undead"}     # bless.tsv attrs: +N leadership for sacred commanders


def bless_leadership(bless_ids: list[int] | None, god_awake: bool = True) -> dict:
    """What the nation's bless adds to every sacred commander's leadership, with no blessing cast: Inspirational
    Presence (+50 troops), Arcane Command (+25 magic), Undead Command (+50 undead), Reanimators (+5 undead), each
    per pick. Incarnate effects only while the god is awake (srvtest: 3x Undead Command = +150, E67)."""
    out = {"troops": 0, "magic": 0, "undead": 0}
    for i in bless_ids or []:
        r = STATIC.bless.get(i) or {}
        if r.get("incarnate") == "1" and not god_awake:
            continue
        for part in (r.get("attrs") or "").split(";"):
            k, _, v = part.partition("=")
            if k.strip().isdigit() and int(k) in BLESS_LEADERSHIP and v.strip().lstrip("-").isdigit():
                out[BLESS_LEADERSHIP[int(k)]] += int(v)
    return out


def leadership(type_id: int | None, magic: dict, items: list[int] | None = None, mask: int | None = None,
               bless: dict | None = None) -> dict:
    """`mask` = the commander's affliction mask: a feeble-minded commander has no usable paths, so no magic or undead
    leadership from them (ulm60 T69: feeble-minded Odin, S3 D4 N4, was given 45 magic beings and the host left them
    behind)."""
    r = _row(type_id)
    magic = effective_magic(magic, mask)
    troops, undead, mag = _int(r.get("leader")), _int(r.get("undeadleader")), _int(r.get("magicleader"))
    if troops > 0:
        lv = {p: _int(magic.get(p)) for p in NON_HOLY}
        mag += 10 * (lv["fire"] + lv["air"] + lv["water"] + lv["earth"] + lv["nature"] + lv["glamour"] + lv["blood"])
        mag += 20 * lv["astral"]
        undead += 50 * lv["death"] + 10 * lv["blood"]
        troops += 10 * lv["fire"]
    for iid in items or []:
        it = STATIC.items.get(iid) or {}
        troops += _int(it.get("ldr-n"))
        undead += _int(it.get("ldr-u"))
        mag += _int(it.get("ldr-m"))
    if bless and is_sacred_type(type_id):
        troops, mag, undead = troops + bless.get("troops", 0), mag + bless.get("magic", 0), undead + bless.get("undead", 0)
    return {"troops": troops, "magic": mag, "undead": undead}


def item_paths(items) -> dict[str, int]:
    """Path levels carried items add (BaseI letter columns F..B, H)."""
    out: dict[str, int] = {}
    for iid in items or ():
        row = STATIC.items.get(iid) or {}
        for letter, p in zip("FAWESDNGBH", NON_HOLY + ("holy",)):
            b = _int(row.get(letter))
            if b:
                out[p] = out.get(p, 0) + b
    return out


def research_points(type_id: int | None, magic: dict, mask: int | None = None, magic_scale: int = 0, sloth: int = 0,
                    inspired: int = 0, items=()) -> int:
    """Research points a turn if this commander researches; 0 when it cannot (no magic, feeble minded).
    `sloth` = the province's Sloth level (negative: Productivity), `inspired` = the highest #inspiringres of another
    unit in the province (modding manual: all other mages there gain it; E73: fixed researchers gain it too)."""
    carried = item_paths(items)          # path boosters count: hellenika_test t007-t015, a pretender with a Coin of
    #                                      Meteoritic Iron (+1 astral) researched 35 = 5 + 2 x 14 + 2 (plan 21)
    eff = effective_magic(boosted(type_id, {p: magic.get(p, 0) + carried.get(p, 0) for p in set(magic) | set(carried)}), mask)
    levels = sum(v for p, v in eff.items() if p != "holy")
    # a mage stays a mage when its shape's boost takes its paths to 0 (a Linnormr as a dragon): only +1 is measured
    # (Athenaia, E73); then the base 5 and its bonuses still count
    # items alone do not make a mage (the order needs one, E19: not measured with a booster on a non-mage)
    is_mage = any(sum(v for p, v in effective_magic(m, mask).items() if p != "holy") > 0
                  for m in (magic, boosted(type_id, magic)))
    r = _row(type_id)
    fixed = _int(r.get("fixedresearch"))      # "produces this amount of research even without magic skills" (modding manual)
    if not is_mage and fixed > 0:
        # philosophers (Sloth Research): a bonus from Sloth, nothing from Magic/Drain (manual 8.8). E73 host: a
        # Philosopher (Fixed 10) in Arcoscephale's capital at Productivity 2, Magic 2 researched 8 a month = 10 - 2:
        # one point per Sloth step. Other fixed researchers: fixed + (1 + magicstudy) x Magic scale + the province's
        # Inspiring Researcher bonus. E73 host, Karanaac's capital at Magic 2 with the Wise Figure (Inspiring
        # Researcher 2) on defend there: Dolmen (Fixed 7) 11 = 7 + 2 + 2, Cairn (Fixed 20, magicstudy 2) 28 = 20 + 6
        # + 2; hellenika_test t008-t015 after the Wise Figure died: Cairn 26 (plan 21). The inspiring bonus on a
        # philosopher is not measured; taken to apply the same way.
        if _int(r.get("slothresearch")):
            return max(1, fixed + sloth + inspired)
        return max(1, fixed + (1 + _int(r.get("magicstudy"))) * magic_scale + inspired)
    if not is_mage and not _int(r.get("researchwithoutmagic")):
        return 0
    if magic_scale < 0 and _int(r.get("drainimmune")):    # Ulm's smiths ignore Drain (foxgame_test T5: 12, not 9)
        magic_scale = 0
    # #magicstudy N (Magically Attuned Researcher): 2 x N more per Magic step (Hellenika T1-T5, Karanaac's Wise Figure,
    # magicstudy 1 at Magic 2: 18 points, not 14)
    study = 2 * _int(r.get("magicstudy")) * magic_scale
    pts = 5 + 2 * levels + _int(r.get("researchbonus")) + magic_scale + study + (inspired if is_mage else 0)
    if mask and mask & AFF.DEMENTIA:
        pts //= 2
    return max(1, pts)


_MOUNTS: frozenset[int] | None = None


@on_switch
def _reset_mounts() -> None:
    global _MOUNTS
    _MOUNTS = None


def mount_types() -> frozenset[int]:
    """Unit types that are mounts or co-riders of another unit (Dom6 keeps them as separate unit records)."""
    global _MOUNTS
    if _MOUNTS is None:
        out = set()
        for row in STATIC.units.values():
            for col in ("mountmnr", "coridermnr"):
                v = row.get(col) or ""
                if v.isdigit() and int(v) > 0:
                    out.add(int(v))
        _MOUNTS = frozenset(out)
    return _MOUNTS


def is_mount(u) -> bool:
    """A mount or co-rider of another unit. Told by the unit record's link to its rider (+81), not by type: a
    Kaeonian Peltast is a co-rider of the Warchief's chariot and a recruitable troop of its own, a Gryphon is a
    mount and a summon (plan 21). `u` is a unit dict of GameState.units() or a unit Record; the type decides only
    when neither carries the link."""
    if isinstance(u, dict):
        if "mount_of" in u:
            return u["mount_of"] is not None
        t = u.get("type")
        return (t.get("id") if isinstance(t, dict) else t) in mount_types()
    link = u.get("mount_link")
    if link is not None:
        return link >= 0
    return u.get("type") in mount_types()


def mounts_by_rider(units) -> dict[int, set[int]]:
    """rider unit id -> the types of the records linked to it (its mount, co-riders), from GameState.units()."""
    out: dict[int, set[int]] = {}
    for u in (units.values() if isinstance(units, dict) else units):
        if u.get("mount_of") is not None:
            out.setdefault(u["mount_of"], set()).add(u["type"]["id"])
    return out


def has_ability(u: dict, col: str, linked: dict[int, set[int]]) -> bool:
    """The unit has the ability itself or rides a mount that has it: a rider on a flying mount flies (E77: the Lord of
    Heroes on a Pegasus crossed an unfrozen river; Pegasus Riders, Wind Lords and Gryphon Riders carry no Flying of
    their own in the data, their mounts do). `linked` is `mounts_by_rider`."""
    row = STATIC.units.get(u["type"]["id"]) or {}
    if (row.get(col) or "0") not in ("", "0"):
        return True
    m = row.get("mountmnr") or ""
    if not (str(m).isdigit() and int(m) > 0 and int(m) in linked.get(u["id"], ())):
        return False
    return ((STATIC.units.get(int(m)) or {}).get(col) or "0") not in ("", "0")


# Manual p59 "Squad limits related to leadership values": base leadership -> (morale for its squads, squads led
# without penalty); every squad beyond that costs all squads 1 morale. The base value of the commander type counts,
# not the experience, path or item additions. Values between the rows (75: 84 unit types, 20, 25, 35, 40, 60, 90,
# 125) take the row below them: unconfirmed (user, 2026-11-12).
SQUAD_MORALE_TIERS = ((200, 3, 5), (150, 2, 4), (100, 1, 3), (50, 0, 2), (10, -1, 1))
GOOD_LEADER_SQUADS = 3          # line formations need a "good commander" (manual p59): taken as the 100 tier, unconfirmed


def squad_morale(type_id: int | None, squads: int = 0) -> dict | None:
    """What a commander type does to the morale of its squads when it leads `squads` of them; None when it has no
    leadership. `exact` is False when the base leadership is between two rows of the manual's table."""
    base = _int(_row(type_id).get("leader"))
    if base <= 0:
        return None
    tier = next((t for t in SQUAD_MORALE_TIERS if base >= t[0]), SQUAD_MORALE_TIERS[-1])
    over = max(0, squads - tier[2])
    return {"base_leadership": base, "bonus": tier[1], "squads_without_penalty": tier[2], "squads": squads,
            "morale_now": tier[1] - over, "exact": base == tier[0]}


def squad_morale_text(m: dict) -> str:
    sign = lambda v: f"+{v}" if v > 0 else str(v)
    text = (f"{sign(m['bonus'])} morale to its squads for up to {m['squads_without_penalty']} squad(s), -1 to all for "
            f"each squad above that (base leadership {m['base_leadership']}"
            + ("" if m["exact"] else ", between two rows of the manual's table: unconfirmed") + ")")
    if m["squads"]:
        text += f"; leads {m['squads']} now: {sign(m['morale_now'])}"
    return text

