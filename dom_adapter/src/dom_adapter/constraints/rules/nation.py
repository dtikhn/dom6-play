"""Nation-level orders: research queue, alchemy, diplomacy."""
from __future__ import annotations

from ...fileformat.kingdom import GEM_PATHS
from ...fileformat.nation import SCHOOLS
from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..registry import rule

DIPLOMACY = ("message", "gift_gold", "gift_gems", "gift_item", "nap", "declare_war", "nap_accept", "nap_decline")


@rule("research_queue", ("BAD_SCHOOL", "RESEARCH_DUPLICATE", "RESEARCH_LEVEL9_SCHOOL", "RESEARCH_SPELL_TOO_EARLY",
                         "RESEARCH_NOT_LEGENDARY", "RESEARCH_SPELL_KNOWN", "RESEARCH_SCHOOL_MAX"),
      evidence=CONFIRMED,
      sources=("ai40 seat T1-T2: the game keeps a repeated school",
               "ulm60 T5, T8, T57: used on purpose, Thaumaturgy 1 to 4 in one turn",
               "RE_LOG E81 (6.40 exe + host probe on ulm60 T76-T80, foxgame T83): a level 9 spell is queued by its id and "
               "learned alone; a school entry at 8 pays 8100 and learns nothing; a spell entry whose school is below 8 "
               "is dropped (`illegalresgoal`)"))
def research_queue(order: dict, ctx):
    """Every entry is a school (name or index) or a legendary spell (its id or exact name). Level 9 of every school
    but Construction is researched one spell at a time: a school name at 8 wastes the points."""
    from ...model import research as R
    out = []
    seen = []
    entries = list(order["schools"])
    r = (ctx.research if ctx is not None else None) or {}
    levels = r.get("levels") or {}
    restrict = r.get("legendary_restricted", True)
    known = {x["id"] for x in r.get("known_spells") or []}
    walked = R.walk(levels, known, [s if not isinstance(s, int) or R.is_spell_entry(s) or not 0 <= s < len(SCHOOLS)
                                    else SCHOOLS[s] for s in entries], restrict) if levels else []
    for i, s in enumerate(entries):
        if (isinstance(s, str) and s not in SCHOOLS) or (isinstance(s, int) and not R.is_spell_entry(s)
                                                          and not 0 <= s < len(SCHOOLS)):
            out.append(err("BAD_SCHOOL", f"unknown school or spell {s!r}",
                           f"one of {SCHOOLS}, or the id or exact name of a level 9 (legendary) spell"))
            continue
        if isinstance(s, str) or not R.is_spell_entry(s):
            seen.append(s if isinstance(s, str) else SCHOOLS[s])
        w = walked[i] if i < len(walked) else None
        if w is None:
            continue
        name = R.entry_name(s)
        if w["outcome"] == "wasted":
            todo = [f"{sid} {n}" for sid, n in R.legendary_spells(w["school"], ctx.nation) if sid not in known]
            out.append(err("RESEARCH_LEVEL9_SCHOOL",
                           f"{w['school']} is at level 8 when entry {i + 1} comes: a school entry there pays "
                           f"{R.cost(8, r.get('difficulty'))} points and learns NOTHING (the game says '{w['school'].title()} "
                           "has been researched to level 8'). Level 9 is researched one spell at a time",
                           (f"queue one level 9 {w['school']} spell by its id instead: " + ", ".join(todo[:14])
                            + (" ..." if len(todo) > 14 else "") + f" (`dom order research_queue {todo[0].split()[0]} ...`)")
                           if todo else f"every level 9 {w['school']} spell is known: queue another school",
                           evidence=CONFIRMED))
        elif w["outcome"] == "too_early":
            out.append(err("RESEARCH_SPELL_TOO_EARLY",
                           f"{name}: {w['school']} is only at {w['level']} when this entry comes; a level 9 spell can be "
                           "researched only once its school is at 8, and the game drops the entry",
                           f"put {w['school']} in front of it until the school reaches 8 (each school entry is one level), "
                           f"e.g. `dom order research_queue {' '.join([w['school']] * max(1, 8 - w['level']))} {s}`",
                           evidence=CONFIRMED))
        elif w["outcome"] == "not_legendary":
            out.append(err("RESEARCH_NOT_LEGENDARY",
                           f"{name} is a level {w.get('spell_level')} spell: only level 9 (legendary) spells are researched "
                           "on their own; the others come with their school's level",
                           f"queue the school: `dom order research_queue {w['school']}`", evidence=CONFIRMED))
        elif w["outcome"] == "known":
            out.append(err("RESEARCH_SPELL_KNOWN", f"{name} is already known or queued earlier: the entry would spend "
                           f"{R.cost(8, r.get('difficulty'))} points for nothing",
                           "queue another level 9 spell (`dom show research` lists the ones still to learn)",
                           evidence=HYPOTHESIS))
        elif w["outcome"] == "max":
            out.append(err("RESEARCH_SCHOOL_MAX", f"{w['school']} is at {w['level']}, the highest level: the entry adds nothing",
                           evidence=CONFIRMED))
    # a school named several times in a row is how several levels are queued (ulm60): no finding. Only a school that
    # comes back after another one gets one finding, with the right count (hellenika T1: x3 gave "twice", twice).
    runs = [n for i, n in enumerate(seen) if i == 0 or seen[i - 1] != n]
    for name in dict.fromkeys(n for n in runs if runs.count(n) > 1):
        out.append(warn("RESEARCH_DUPLICATE", f"{name} is in the queue {seen.count(name)} times, not one after another",
                        "the game keeps every entry: each one researches the school one more level when its turn comes"))
    return out


@rule("alchemy", ("BAD_PATH", "BAD_AMOUNT", "NOT_ENOUGH_GEMS"), sources=("RE_LOG E12 t21_33", "host: E22 alchemy (the converted pools are kept)"))
def alchemy(order: dict, ctx):
    """An even number of gems of one non-astral path, present in the lab, becomes half as many pearls."""
    path, amount = order.get("path"), order.get("amount")
    if path not in GEM_PATHS or path == "astral":
        return err("BAD_PATH", f"cannot alchemize {path!r}", f"one of {[p for p in GEM_PATHS if p != 'astral']}")
    if not isinstance(amount, int) or amount <= 0 or amount % 2:
        return err("BAD_AMOUNT", f"amount must be a positive even number, got {amount!r}", "2 gems -> 1 astral pearl")
    if ctx.gems_pool.get(path, 0) < amount:
        return err("NOT_ENOUGH_GEMS", f"lab has {ctx.gems_pool.get(path, 0)} {path} gems")
    return None


MAX_TEXT_BYTES = 0xDAC   # longest message text read back from a turn file (domsave messages.py; hypothesis)


@rule(("message", "nap", "declare_war", "nap_accept", "nap_decline"), ("TEXT_ENCODING", "TEXT_TOO_LONG"), tags=("diplomacy",),
      sources=("format: diplomacy text is one byte per character; a person's letter is UTF-8 bytes (RE_LOG E12, E83; binio/cursor.py to_stored)",))
def text(order: dict, ctx):
    """Message text is stored one byte per character. Latin-1 text goes in as it is; anything else (Cyrillic,
    dashes, curly quotes) goes in as its UTF-8 bytes, which is how the game client stores a person's letter
    (foxgame T9, Russian), so the limit counts bytes. A NUL cannot be stored."""
    t = order.get("text")
    if not t:
        return None
    from ...binio.cursor import to_stored
    stored = to_stored(t)
    if "\x00" in stored:
        return err("TEXT_ENCODING", "the message contains a NUL character, which ends the text in the file",
                   "remove it")
    if len(stored) > MAX_TEXT_BYTES:
        extra = f" ({len(t)} characters; letters outside latin-1 take 2-4 bytes each)" if len(stored) != len(t) else ""
        return err("TEXT_TOO_LONG", f"the message is {len(stored)} bytes{extra}; at most {MAX_TEXT_BYTES} are known to fit",
                   evidence=HYPOTHESIS)
    return None


@rule(DIPLOMACY, ("NO_SUCH_NATION", "NOT_ENOUGH_GOLD", "BAD_PATH", "NOT_ENOUGH_GEMS", "ITEM_NOT_IN_LAB"), tags=("diplomacy",))
def diplomacy(order: dict, ctx):
    """The other nation is in the game; gifts come out of the treasury, the pool or the lab."""
    out = []
    if order["nation"] not in ctx.other_nations:
        out.append(err("NO_SUCH_NATION", f"nation {order['nation']} is not in this game", f"nations: {sorted(ctx.other_nations)}"))
    k = order["kind"]
    if k == "gift_gold" and ctx.gold < order["amount"]:
        out.append(err("NOT_ENOUGH_GOLD", f"treasury has {ctx.gold} gold"))
    if k == "gift_gems":
        if order.get("path") not in GEM_PATHS:
            out.append(err("BAD_PATH", f"unknown path {order.get('path')!r}", f"one of {GEM_PATHS}"))
        elif ctx.gems_pool.get(order["path"], 0) < order["amount"]:
            out.append(err("NOT_ENOUGH_GEMS", f"lab has {ctx.gems_pool.get(order['path'], 0)} {order['path']} gems"))
    if k == "gift_item" and order["item"] not in ctx.lab_items:
        out.append(err("ITEM_NOT_IN_LAB", f"item {order['item']} is not in the lab"))
    return out


@rule(("move", "storm_castle"), ("PACT_BLOCKS_ATTACK", "PACT_BREAK"), tags=("diplomacy", "move"),
      sources=("E86 host probe (ea_diff_game t23): with a pact (-13) a storm on the partner's fort was dropped in a "
               "binding game and went through in a --weakdiplo one, where the pact broke at once (relation 5)",
               "foxgame (binding): Ulm's attacks on Vanarus dropped T20-T25; Marignon's attack at relation -1 dropped "
               "at T35, the next month's went through",
               "E85: settings unk5 bit 0x10000 = non-binding, 0x20000 = no formal diplomacy"))
def pact(order: dict, ctx):
    """An attack on a nation we have a pact with: a binding game drops it, silently; a non-binding one lets it
    through and the pact ends at once. Moves into the partner's province and storms of its fort count."""
    if not ctx.pacts or ctx.diplomacy_setting == "none":
        return None
    cnr = order.get("cnr")
    if order["kind"] == "storm_castle":
        loc = ctx.location(cnr)
        p = ctx.province(loc) if loc is not None and loc >= 0 else None
        target = p.get("fort_owner") if p else None
    else:
        pid = order.get("via") if order.get("via") is not None else order.get("province")
        p = ctx.province(pid) if pid is not None else None
        target = (p.get("owner") or {}).get("id") if p else None
    code = ctx.pacts.get(target)
    if code is None:
        return None
    from ...staticdata.loader import STATIC
    who = STATIC.nation_name(target) or f"nation {target}"
    where = f"province {p['id']} {p['name']}"
    if ctx.diplomacy_setting == "non-binding":
        return warn("PACT_BREAK", f"{who} has a pact with us and holds {where}: in this game pacts are not binding, "
                    f"so the attack goes through and the pact ends at once; {who} will see it",
                    "fine if you mean to break it")
    when = (f"; war was declared, attacks go through from turn {ctx.turn - code}" if -12 <= code <= -1 else
            "; end the pact first with `dom order war <nation>` (about 3 months' notice)")
    return err("PACT_BLOCKS_ATTACK", f"{who} has a pact with us and holds {where}: this game's pacts are binding, the "
               f"host drops the attack without a message{when}", "attack another target this month")


@rule("research_queue", "RESEARCH_DROPPED", severity="warning", tags=("research",),
      sources=("foxgame: GLM's 'freeze bug' (Ulm T11, T21, T77) and Marignon T27, T54: a new research_queue left out a "
               "school that had points toward its next level; the points waited and the turn's research went elsewhere",))
def research_dropped(order: dict, ctx):
    """`research_queue` replaces the whole queue. A school in the current queue with points gathered toward its next
    level that the new queue leaves out keeps those points but stops growing until it is queued again."""
    from ...model import research as R
    from ...staticdata.loader import STATIC
    r = (ctx.research if ctx is not None else None) or {}
    progress = r.get("progress") or {}
    old = [s for s in r.get("queue") or [] if isinstance(s, str)]
    new = set()
    for s in order.get("schools") or []:
        if isinstance(s, int) and R.is_spell_entry(s):          # a level 9 spell carries its school on
            sch = (STATIC.spells.get(s) or {}).get("school")
            try:
                new.add(SCHOOLS[int(sch)])
            except (TypeError, ValueError, IndexError):
                pass
        elif isinstance(s, int) and 0 <= s < len(SCHOOLS):
            new.add(SCHOOLS[s])
        else:
            new.add(s)
    gone = [s for s in dict.fromkeys(old) if s not in new and (progress.get(s) or 0) > 0]
    if not gone:
        return None
    what = ", ".join(f"{s} ({progress[s]} points toward {((r.get('levels') or {}).get(s) or 0) + 1})" for s in gone)
    return warn("RESEARCH_DROPPED", f"the new queue leaves out {what}: those points wait and the school stops until it "
                "is queued again", "research_queue replaces the whole queue: name every school you want, in order")
