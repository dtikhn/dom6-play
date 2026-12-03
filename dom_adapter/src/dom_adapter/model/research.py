"""Research rules from the executable (RE_LOG E81), shared by the turn view, the order check and the reports.

Cost: the game looks a level up in one table, `COSTS[difficulty + next level]` (6.40 exe 0x14334d320; the next level is
capped at 9). At the default difficulty 2 the levels 1..9 cost 50, 100, 200, 400, 700, 1300, 2400, 4400, 8100. Host:
levels 1-4 (E27), 7 and 9 (E81 probe, foxgame T83) agree.

Legendary spells (level 9 of every school but Construction, with the game's default "restricted legendary spell
research"): a school stops at 8. Each level 9 spell is researched on its own by putting its SPELL ID in the research
queue (an entry of 10 or more); it costs a full level (8100), the school stays at 8 and the spell joins the nation's
legendary list. A plain school entry at 8 pays the cost and learns nothing ("Evocation has been researched to level 8").
A spell entry whose school is below 8 is dropped by the host (`illegalresgoal`), and the month's points go where an
empty queue sends them. All four host-confirmed (E81, ulm60 T76-T80; foxgame T83).
"""
from __future__ import annotations

COSTS = (0, 20, 25, 50, 100, 200, 400, 700, 1300, 2400, 4400, 8100, 14900, 14900, 14900)
DEFAULT_DIFFICULTY = 2
LEGENDARY = 9
SPELL_ENTRY_MIN = 10           # a queue entry of 10 or more is a spell id (exe research step)
NOT_RESTRICTED = ("construction",)   # Construction 9 is an ordinary level (artifacts), no spells to pick
RESTRICT_BIT = 0x1000          # settings unk5: "Restricted legendary spell research" (on in every game seen; hypothesis)
COST_TEXT = ("a level costs 50, 100, 200, 400, 700, 1300, 2400, 4400, 8100 points (levels 1-9, the game's table at the "
             "default research difficulty; RE_LOG E81); each legendary (level 9) spell costs 8100 on its own")
LEGENDARY_HOWTO = ("level 9 is researched ONE SPELL AT A TIME: put each spell's id in the queue, e.g. "
                   "`dom order research_queue 757 748` (Stellar Strike, then Flames from the Sky), mixed with schools "
                   "below 8 as you like; points already gathered in the school count. `dom show research` lists the "
                   "level 9 spells of every school at 8 with their ids. A school name at 8 wastes 8100 points")


def cost(level: int | None, difficulty: int | None = None) -> int | None:
    """Points to take a school from `level` to the next one (None at 9 or unknown)."""
    if level is None or level < 0 or level >= LEGENDARY:
        return None
    d = DEFAULT_DIFFICULTY if difficulty is None else max(0, min(int(difficulty), 4))
    return COSTS[d + min(level + 1, LEGENDARY)]


def restricted(settings_flags: int | None) -> bool:
    """Whether level 9 is researched spell by spell (the game's default). Unknown flags count as restricted."""
    return True if settings_flags is None else bool(settings_flags & RESTRICT_BIT)


def is_spell_entry(v) -> bool:
    return isinstance(v, int) and v >= SPELL_ENTRY_MIN


def school_at_cap(school: str, level: int | None, restrict: bool = True) -> bool:
    """A school whose next 'level' is the legendary pick: a school entry there wastes the points."""
    return restrict and school not in NOT_RESTRICTED and (level or 0) >= LEGENDARY - 1


def spell_school(sid: int) -> tuple[str | None, int | None]:
    """(school name, research level) of a spell from the game data."""
    from ..staticdata.decode import SCHOOLS
    from ..staticdata.loader import STATIC
    row = STATIC.spells.get(sid)
    if row is None:
        return None, None
    try:
        return SCHOOLS.get(int(row.get("school")), None), int(row.get("researchlevel"))
    except (TypeError, ValueError):
        return None, None


def entry_name(v) -> str:
    """A queue entry as text: a school name, or 'Stellar Strike (757, evocation 9)'."""
    from ..staticdata.loader import STATIC
    if isinstance(v, str):
        return v
    if is_spell_entry(v):
        school, lvl = spell_school(v)
        return f"{STATIC.spell_name(v) or 'spell'} ({v}{', ' + school + ' ' + str(lvl) if school else ''})"
    return str(v)


def resolve_entry(v, schools: tuple[str, ...]) -> int | str:
    """A queue entry from the command line or JSON: a school name or index stays a school; a number of 10 or more,
    or a spell name, becomes a spell id. Anything else is returned as it came (the order check reports it)."""
    if isinstance(v, int):
        return v
    s = str(v).strip()
    if s.lstrip("-").isdigit():
        return int(s)
    if s.lower() in schools:
        return s.lower()
    from ..staticdata.loader import STATIC
    want = s.lower()
    hits = [sid for sid, row in STATIC.spells.items() if (row.get("name") or "").lower() == want]
    return hits[0] if len(hits) == 1 else s


def legendary_spells(school: str, nation: int | None) -> list[tuple[int, str]]:
    """(id, name) of the level 9 spells of a school this nation may research (national spells of others and a mod's
    #notfornation left out), by id."""
    from ..cli.static import _spell_nations, spell_barred
    from ..staticdata.decode import SCHOOLS
    from ..staticdata.loader import STATIC
    only = _spell_nations()
    out = []
    for sid, row in STATIC.spells.items():
        try:
            if SCHOOLS.get(int(row.get("school"))) != school or int(row.get("researchlevel")) != LEGENDARY:
                continue
        except (TypeError, ValueError):
            continue
        if only.get(sid) and nation not in only[sid] or spell_barred(sid, nation):
            continue
        out.append((sid, row.get("name")))
    return sorted(out)


def walk(levels: dict, known: set[int], queue: list, restrict: bool = True) -> list[dict]:
    """What each queue entry does when its turn comes, in order (levels carried along the queue):
    outcome 'level' (school +1), 'spell' (legendary learned), 'wasted' (school entry at 8), 'too_early' (spell whose
    school is below 8 then: the host drops it), 'known' (spell known or queued before), 'not_legendary' (a spell that
    is not level 9), 'unknown' (not a school or spell), 'max' (school at 9)."""
    lv = dict(levels)
    seen = set(known)
    out = []
    for v in queue:
        school = v if isinstance(v, str) else None
        if school is None and isinstance(v, int) and 0 <= v < len(lv) and not is_spell_entry(v):
            school = list(lv)[v]
        if school is not None and school in lv:
            cur = lv[school] or 0
            if cur >= LEGENDARY:
                out.append({"entry": v, "school": school, "outcome": "max", "level": cur})
            elif school_at_cap(school, cur, restrict):
                out.append({"entry": v, "school": school, "outcome": "wasted", "level": cur})
            else:
                lv[school] = cur + 1
                out.append({"entry": v, "school": school, "outcome": "level", "level": cur + 1})
            continue
        if not is_spell_entry(v):
            out.append({"entry": v, "school": None, "outcome": "unknown"})
            continue
        sch, slv = spell_school(v)
        if sch is None:
            out.append({"entry": v, "school": None, "outcome": "unknown"})
        elif slv != LEGENDARY or sch in NOT_RESTRICTED:
            out.append({"entry": v, "school": sch, "outcome": "not_legendary", "spell_level": slv})
        elif v in seen:
            out.append({"entry": v, "school": sch, "outcome": "known"})
        elif (lv.get(sch) or 0) < LEGENDARY - 1:
            out.append({"entry": v, "school": sch, "outcome": "too_early", "level": lv.get(sch) or 0})
        else:
            seen.add(v)
            out.append({"entry": v, "school": sch, "outcome": "spell", "level": lv.get(sch)})
    return out
