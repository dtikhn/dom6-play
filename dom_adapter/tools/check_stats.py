"""Check the score-graph columns (RE_LOG E24) against the treasury in a run archive.

For a run archive laid out like dom_agent's (`turns/tNNN/<nation>.trn` with the `.2h` the seat
wrote that turn, the next turn in `turns/t<N+1>/`), the statistics row of turn N in the turn N+1
file should explain the treasury: gold(next .trn) - gold(.2h after orders) = income - upkeep
+ the `Gold +N` effects of the next file's event messages, and gems(next .trn) - gems(.2h after
orders) = gem income. Upkeep is `report.economy.upkeep` (units after orders plus queued recruits),
the brief's own prediction. Plunder, other events, gifts and alchemy make single turns differ; the
summary shows how many seat-turns agree within the tolerance.

    python tools/check_stats.py <run dir> [--tolerance 50] [--rows]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from dom_adapter.constraints import Context
from dom_adapter.model.game import load_game, load_orders
from dom_adapter.report import economy


GOLD_EFFECT = re.compile(r"^\s*Gold \+?(-?\d+)\s*$", re.M)


def event_gold(gs) -> int:
    """Gold credited by this turn file's event messages (their `##EFF Gold +N` line)."""
    return sum(int(x) for m in gs.messages() if m.get("effect") for x in GOLD_EFFECT.findall(m["effect"]))


def check_seat_turn(trn: Path, h2: Path, nxt: Path) -> dict | None:
    gs = load_game(trn)
    od = load_orders(h2)
    gn = load_game(nxt)
    row = next((r for r in gn.statistics() if r["turn"] == gs.turn), None)
    if row is None:
        return None
    # the brief's prediction: upkeep of the units after this turn's orders plus the queued recruits
    up = economy.upkeep(Context(gs, od), {p["id"]: economy.queue_of(p) for p in od.provinces()})["gold"]
    gold_delta = gn.treasury()["gold"] - od.treasury()["gold"]
    gem_delta = sum(gn.treasury()["gems"].values()) - sum(od.treasury()["gems"].values())
    own = [p for p in gs.provinces() if p["owner"]["id"] == gs.nation]
    ev = event_gold(gn)
    return {"turn": gs.turn, "nation": gs.nation, "gold_delta": gold_delta, "income": row["income"], "upkeep": up,
            "event_gold": ev, "residual": round(gold_delta - (row["income"] - up) - ev),
            "gem_delta": gem_delta, "gem_income": row["gem_income"],
            "site_gems": sum(economy.site_gems(own).values()), "provinces": row["provinces"],
            "provinces_next": sum(1 for p in gn.provinces() if p["owner"]["id"] == gn.nation)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--tolerance", type=int, default=50, help="gold difference counted as agreement (default 50)")
    ap.add_argument("--rows", action="store_true", help="print every seat-turn, not only the outliers")
    args = ap.parse_args(argv)
    turns = sorted((p for p in (args.run_dir / "turns").glob("t[0-9][0-9][0-9]") if p.is_dir()),
                   key=lambda p: int(re.search(r"\d+", p.name).group()))
    rows = []
    for tdir in turns:
        n = int(tdir.name[1:])
        ndir = args.run_dir / "turns" / f"t{n + 1:03d}"
        for trn in sorted(tdir.glob("*.trn")):
            h2, nxt = trn.with_suffix(".2h"), ndir / trn.name
            if h2.exists() and nxt.exists():
                r = check_seat_turn(trn, h2, nxt)
                if r:
                    rows.append(r)
    tol = args.tolerance
    gold_ok = [r for r in rows if abs(r["residual"]) <= tol]
    gems_ok = [r for r in rows if r["gem_delta"] == r["gem_income"]]
    prov_ok = [r for r in rows if r["provinces"] == r["provinces_next"]]
    summary = {"seat_turns": len(rows),
               "gold_within_tolerance": len(gold_ok), "tolerance": tol,
               "mean_residual_within": round(sum(r["residual"] for r in gold_ok) / len(gold_ok), 1) if gold_ok else None,
               "gems_exact": len(gems_ok), "provinces_match_next_file": len(prov_ok)}
    out = {"ok": bool(rows) and len(gold_ok) >= 0.8 * len(rows), "summary": summary,
           "outliers": [r for r in rows if abs(r["residual"]) > tol]}
    if args.rows:
        out["rows"] = rows
    print(json.dumps(out, indent=1))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
