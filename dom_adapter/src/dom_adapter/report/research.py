"""Research at a glance (`dom show research`, the brief's research section).

The turn file stores each school's level and the points gathered toward the next one (RE_LOG E27). A level costs
the game's table (50, 100, 200, 400, 700, 1300, 2400, 4400, 8100; RE_LOG E81). All research of a turn goes to the
first entry of the queue; what is left over when it finishes goes to the next entry, and a finished entry drops out
of the queue. Level 9 is researched one legendary spell at a time: the queue then holds the spell's id (E81,
`model/research.py`).
"""
from __future__ import annotations

from ..fileformat.nation import SCHOOLS
from ..model import commander_info as CI
from ..model import research as R

RESEARCH = 4
NL = chr(10)
COST_RULE = R.COST_TEXT
ABBR = {"conjuration": "conj", "alteration": "alt", "evocation": "evo", "construction": "const",
        "enchantment": "ench", "thaumaturgy": "thau", "blood": "blood"}


def researchers(ctx) -> list[dict]:
    """Commanders with the research order this turn and the points each brings (hypothesis)."""
    out = []
    for cnr, c in sorted(ctx.commanders.items()):
        if c["order"]["code"] != RESEARCH or not c["unit"]:
            continue
        u = c["unit"]
        loc = u.get("location")
        p = ctx.province(loc) if loc is not None and loc >= 0 else None
        sc = (p or {}).get("scales") or {}
        pts = CI.research_points(u["type"]["id"], ctx.magic(cnr).value, u.get("afflictions_mask") or 0,
                                 -(sc.get("drain") or 0), sloth=sc.get("prod") or 0, inspired=inspiring(ctx, loc, cnr),
                                 items=[i["id"] for i in c["items"].values() if not i.get("inactive")])
        out.append({"cnr": cnr, "name": c["name"], "province": loc, "points": pts})
    return out


def inspiring(ctx, loc, cnr) -> int:
    """The highest #inspiringres of another own commander in the province (modding manual: all other mages there
    gain it as a research bonus; only the highest counts). 0 in vanilla, where no unit has it."""
    best = 0
    for other, c in ctx.commanders.items():
        if other == cnr or not c["unit"] or c["unit"].get("location") != loc:
            continue
        best = max(best, CI._int((CI._row(c["unit"]["type"]["id"])).get("inspiringres")))
    return best


def simulate(levels: dict, progress: dict, queue: list, per_turn: int, horizon: int = 60, difficulty: int | None = None,
             known: set | None = None, restrict: bool = True) -> list[dict]:
    """When each queue entry finishes at `per_turn` points a turn (the queue as it stands). A school entry gives
    {"school", "to_level", "turns"}; a level 9 spell {"school", "spell", "name", "to_level": None, "turns"}; a school
    entry at 8 {"school", "wasted": True, "to_level": 8, "turns"} (its points buy nothing, E81). Entries the game
    drops (a spell too early, an unknown entry) are skipped."""
    if per_turn <= 0:
        return []
    from ..staticdata.loader import STATIC
    walked = R.walk(levels, set(known or ()), list(queue), restrict)
    steps = [w for w in walked if w["outcome"] in ("level", "spell", "wasted")]
    lv, pr = dict(levels), dict(progress)
    out, turn, i = [], 0, 0
    while i < len(steps) and turn < horizon:
        turn += 1
        pool = per_turn
        while i < len(steps) and pool > 0:
            w = steps[i]
            s = w["school"]
            cost = R.cost(lv[s] or 0, difficulty)
            if cost is None:
                i += 1
                continue
            need = cost - (pr[s] or 0)
            if pool < need:
                pr[s] = (pr[s] or 0) + pool
                pool = 0
                continue
            pool -= need
            pr[s] = 0
            if w["outcome"] == "level":
                lv[s] = (lv[s] or 0) + 1
                out.append({"school": s, "to_level": lv[s], "turns": turn})
            elif w["outcome"] == "spell":
                out.append({"school": s, "spell": w["entry"], "name": STATIC.spell_name(w["entry"]), "to_level": None,
                            "turns": turn})
            else:
                out.append({"school": s, "wasted": True, "to_level": lv[s], "turns": turn})
            i += 1
    return out


def legendary_view(r: dict, nation: int | None) -> list[dict]:
    """Per school at 8 (restricted, not Construction): the level 9 spells known and still to research, with ids."""
    if not r.get("legendary_restricted", True):
        return []
    known = {x["id"] for x in r.get("known_spells") or []}
    out = []
    for s in SCHOOLS:
        lv = (r.get("levels") or {}).get(s)
        if not R.school_at_cap(s, lv):
            continue
        spells = R.legendary_spells(s, nation)
        out.append({"school": s, "cost_each": R.cost(8, r.get("difficulty")),
                    "to_research": [[sid, n] for sid, n in spells if sid not in known],
                    "known": [[sid, n] for sid, n in spells if sid in known]})
    return out


def research_view(ctx, spells: bool = False) -> dict:
    r = ctx.research
    levels, progress = r.get("levels", {}), r.get("progress", {})
    diff, restrict = r.get("difficulty"), r.get("legendary_restricted", True)
    known = {x["id"] for x in r.get("known_spells") or []}
    rs = researchers(ctx)
    per_turn = sum(x["points"] for x in rs)
    schools = []
    for s in SCHOOLS:
        c = R.cost(levels.get(s), diff)
        row = {"school": s, "level": levels.get(s), "progress": progress.get(s), "cost_next": c,
               "needed": c - (progress.get(s) or 0) if c else None}
        if R.school_at_cap(s, levels.get(s), restrict):
            row["next"] = "level 9 spells one at a time (queue a spell id)"
        schools.append(row)
    queue = r.get("queue", [])
    out = {"schools": schools, "queue": [R.entry_name(q) if R.is_spell_entry(q) else q for q in queue],
           "per_turn": {"estimate": per_turn, "researchers": rs, "evidence": "hypothesis",
                        "source": "per mage 5 + 2 x non-holy levels + research bonus + the province's magic scale "
                                  "(manual 8.8, user; 28 of 54 cc35 turns exact, the rest 1-3 under: experience adds 1 "
                                  "per level)"},
           "plan": simulate(levels, progress, queue, per_turn, difficulty=diff, known=known, restrict=restrict),
           "cost_rule": COST_RULE}
    leg = legendary_view(r, ctx.nation)
    if leg:
        out["level9"] = {"how": R.LEGENDARY_HOWTO, "schools": leg}
    warns = []
    if not queue:
        warns.append("the research queue is empty")
    for w in R.walk(levels, known, list(queue), restrict) if levels else []:
        if w["outcome"] == "wasted":
            warns.append(f"queue entry '{w['school']}' is at level 8: it will spend {R.cost(8, diff)} points and learn "
                         "nothing. Replace it by a level 9 spell id (`dom show research` lists them)")
        elif w["outcome"] in ("too_early", "known", "not_legendary", "unknown"):
            warns.append(f"queue entry {R.entry_name(w['entry'])} will be dropped or wasted ({w['outcome']})")
    if warns:
        out["warning"] = "; ".join(warns)
    if spells:
        from .spells import spell_row, summary                # counts: the list itself is `dom show spells <filter>`
        rows = [x for x in (spell_row(k["id"]) for k in r.get("known_spells", [])) if x and x["school"] != "none"]
        out["known_spells"] = {**summary(rows), "list": "`dom show spells --path F`, `--school evo`, `--caster <cnr>` ..."}
    return out


def _done(p: dict) -> str:
    """One finished plan entry as words."""
    if p.get("spell"):
        return f"{p.get('name') or p['spell']} ({p['school']} 9) is learned"
    if p.get("wasted"):
        return f"{p['school']} 'level 9' is paid for NOTHING (school entry at 8)"
    return f"{p['school']} reaches {p['to_level']}"


def _next_hint(done: list[dict]) -> str:
    """What to queue after: a school name for the next level, a spell id once the school is at 8."""
    at8 = [p["school"] for p in done if (p.get("spell") or p.get("wasted") or p.get("to_level") == 8)
           and p["school"] not in R.NOT_RESTRICTED]
    hint = ""
    if at8:
        hint = (f" {', '.join(dict.fromkeys(at8))} is at 8 then: level 9 goes ONE SPELL AT A TIME, queue a spell id "
                "(`dom show research` lists them under level9), never the school name")
    return hint


def queue_runs_out(d: dict) -> str | None:
    """The queue drops an entry when it finishes: when every queued entry finishes this turn the queue is empty next
    turn and that turn's research is not steered (ulm60 T50, T63). `d` is `research_view`."""
    q = d.get("queue") or []
    done = [p for p in d.get("plan") or [] if p["turns"] == 1]
    if not q or len(done) < len(q):
        return None
    return ("the research queue empties this turn~: " + ", ".join(_done(p) for p in done)
            + " and nothing is queued after: `dom order research_queue <school or level 9 spell id> ...` (a school may "
              "be named twice, one entry per level)" + _next_hint(done))


def research_text(d: dict) -> str:
    line = " | ".join(f"{ABBR.get(s['school'], s['school'])} {s['level']}"
                      + (f" ({s['progress']}/{s['cost_next']})" if s["cost_next"] else "") for s in d["schools"])
    out = line + NL
    out += f"queue: {', '.join(str(q) for q in d['queue']) or '(empty)'}" + NL   # an unnamed school stays a number
    pt = d["per_turn"]
    out += f"research per turn ~{pt['estimate']} from {len(pt['researchers'])} researcher(s)"
    if pt["researchers"]:
        out += ": " + ", ".join(f"#{x['cnr']} {x['points']}" for x in pt["researchers"])
    out += NL
    if d["plan"]:
        out += "next: " + ", ".join(
            (f"{p.get('name') or p['spell']} in {p['turns']}" if p.get("spell") else
             f"{ABBR.get(p['school'], p['school'])} WASTED in {p['turns']}" if p.get("wasted") else
             f"{ABBR.get(p['school'], p['school'])} {p['to_level']} in {p['turns']}") for p in d["plan"][:6]) + NL
    for sc in (d.get("level9") or {}).get("schools", []):
        out += (f"level 9 {sc['school']} ({sc['cost_each']} each, one spell per queue entry): "
                + (", ".join(f"{i} {n}" for i, n in sc["to_research"]) or "all known")
                + (f" | known: {', '.join(n for _, n in sc['known'])}" if sc["known"] else "") + NL)
    if d.get("level9"):
        out += "  " + d["level9"]["how"] + NL
    if d.get("warning"):
        out += "WARNING: " + d["warning"] + NL
    return out


def queue_leavers(d: dict) -> str | None:
    """An entry leaves the queue when it finishes. When a school levels this turn and is not queued again behind
    itself, research moves on to the next entry (asph1: 25 `research_queue` calls on 25 turns to keep one school
    going). `d` is `research_view`; the all-entries-leave case is `queue_runs_out`."""
    q = d.get("queue") or []
    done = [p for p in d.get("plan") or [] if p["turns"] == 1 and not p.get("spell") and q.count(p["school"]) == 1]
    if not done or len(done) >= len(set(map(str, q))):
        return None
    rest = [s for s in q if s not in {p["school"] for p in done}]
    at8 = [p for p in done if p.get("wasted") or (p.get("to_level") == 8 and p["school"] not in R.NOT_RESTRICTED)]
    keep = [p for p in done if p not in at8]
    text = "research: " + ", ".join(_done(p) + " this turn~ and leaves the queue" for p in done) + f"; next is {rest[0]}."
    if keep:
        text += (" To keep a school going name it once per level: `dom order research_queue "
                 + " ".join([keep[0]["school"]] * 2) + " ...`")
    return text + _next_hint(at8)
