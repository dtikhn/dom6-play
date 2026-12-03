"""Per-turn KPIs for metrics.csv (gems, gold left, rituals, idle mages, thrones) and the one trend line the turn
message carries: what the brief cannot know because it sees one turn only."""
from __future__ import annotations

import csv
from pathlib import Path

PATHS = {"fire": "F", "air": "A", "water": "W", "earth": "E", "astral": "S", "death": "D", "nature": "N",
         "glamour": "G", "blood": "B"}
LETTER_NAME = {v: k for k, v in PATHS.items()}
ARCANE = set("FAWESDNGB")


def gems_text(gems: dict | None) -> str:
    """{"fire": 45, ...} -> "F45 A47 ..." (every path, in the game's order)."""
    gems = gems or {}
    return " ".join(f"{letter}{int(gems.get(name) or 0)}" for name, letter in PATHS.items())


def parse_gems(text: str | None) -> dict[str, int]:
    """"F45 A47" -> {"F": 45, "A": 47}."""
    out: dict[str, int] = {}
    for tok in str(text or "").split():
        if len(tok) > 1 and tok[0] in ARCANE and tok[1:].lstrip("-").isdigit():
            out[tok[0]] = int(tok[1:])
    return out


def turn_kpis(treasury: dict | None, orders: list[dict] | None, commanders: list[dict] | None,
              thrones: list[dict] | None) -> dict:
    """The KPI columns of one seat-turn. `treasury`: `show treasury` data after the turn's orders (its
    `at_turn_start` is the turn's start); `commanders` and `thrones`: rows as dicts."""
    t = treasury if isinstance(treasury, dict) else {}
    start = (t.get("at_turn_start") or {}) if isinstance(t.get("at_turn_start"), dict) else {}
    g0, g1 = start.get("gems") or {}, t.get("gems") or {}
    spent = {PATHS[p]: int(g0.get(p) or 0) - int(g1.get(p) or 0) for p in PATHS
             if int(g0.get(p) or 0) > int(g1.get(p) or 0)}
    orders = orders or []
    mages_defend = sum(1 for c in commanders or []
                       if c.get("order") == "defend" and ARCANE & set(str(c.get("paths") or "")))
    th = thrones or []
    return {"gold_start": start.get("gold"),
            "gems_start": gems_text(g0) if g0 else "",
            "gems_spent": " ".join(f"{k}{v}" for k, v in spent.items()),
            "rituals": sum(1 for o in orders if o.get("kind") in ("cast_ritual", "monthly_ritual")),
            "forges": sum(1 for o in orders if o.get("kind") == "forge"),
            "mages_defend": mages_defend if commanders is not None else None,
            "thrones_owned": sum(1 for r in th if r.get("owner") == "us") if thrones is not None else None,
            "thrones_claimed": sum(1 for r in th if r.get("claimed_by") == "us") if thrones is not None else None}


def trend_line(metrics: Path, nation_file: str, gems_now: dict | None, min_turns: int = 4, min_gems: int = 20) -> str:
    """"Gems not spent: death 118 (none spent for 14 turns), ..." for paths with a pool of at least `min_gems` and no
    gem of it spent in the last `min_turns` or more turns of this seat; then last turn's rituals and forges. Empty
    when there is nothing to say or no history."""
    if not metrics.exists():
        return ""
    with metrics.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("nation_file") == nation_file and "gems_spent" in r]
    rows = [r for r in rows if r.get("gems_start")]           # turns from before the column existed say nothing
    if not rows:
        return ""
    now = {PATHS[k]: int(v or 0) for k, v in (gems_now or {}).items() if k in PATHS}
    idle = []
    starts = [parse_gems(r.get("gems_start")) for r in rows]
    for letter in PATHS.values():
        # a turn counts as idle when its orders spent none of the path and the pool did not shrink from the turn
        # before (standing monthly rituals are paid by the host, so only the pool shows them)
        streak = 0
        if now.get(letter, 0) < starts[-1].get(letter, 0):
            continue                  # the pool fell since last turn's start: something drew on it
        for i in range(len(rows) - 1, -1, -1):
            if parse_gems(rows[i].get("gems_spent")).get(letter):
                break
            if i > 0 and starts[i].get(letter, 0) < starts[i - 1].get(letter, 0):
                break
            streak += 1
        if streak >= min_turns and now.get(letter, 0) >= min_gems:
            idle.append(f"{LETTER_NAME[letter]} {now[letter]} (none spent for {streak}"
                        f"{'+' if streak == len(rows) else ''} turns)")
    last = rows[-1]
    tail = f"last turn: {last.get('rituals') or 0} ritual(s) cast, {last.get('forges') or 0} item(s) forged"
    if not idle:
        return ""
    return "Gem pools nobody draws on (from your last turns): " + ", ".join(idle) + f". {tail}."
