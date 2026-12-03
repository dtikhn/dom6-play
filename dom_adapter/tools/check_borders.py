"""Replay a dom_agent run's moves across rivers, passes and impassable borders against the host's outcome (E20, E29).

For every move or sneak in a seat's ledger whose first hop crosses a special border, the border rule's verdict
for that turn is compared with where the commander stands in the next turn file: at the hop (or the final
destination) = crossed, still at the start = stayed, anything else (dead, retreated, ...) = unknown.

    python tools/check_borders.py ../dom_agent/runs/ai40 [../dom_agent/runs/cc20 ...] [-v]
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from collections import Counter
from pathlib import Path

from dom_adapter.constraints import Context
from dom_adapter.constraints.knowledge.borders import cold_now, crossing, kind
from dom_adapter.constraints.rules.movement import route
from dom_adapter.model import season
from dom_adapter.model.game import load_game


def _load(p: Path):
    with contextlib.redirect_stderr(io.StringIO()):
        return load_game(p)


def seats(run: Path) -> list[str]:
    return sorted(d.name for d in run.iterdir() if d.is_dir() and d.name != "turns" and (d / "t001").exists())


def check(run: Path, verbose: bool) -> Counter:
    tally: Counter = Counter()
    for seat in seats(run):
        for tdir in sorted((run / seat).glob("t[0-9][0-9][0-9]")):
            n = int(tdir.name[1:])
            trn, nxt, led = run / "turns" / tdir.name / f"{seat}.trn", run / "turns" / f"t{n + 1:03d}" / f"{seat}.trn", tdir / "orders.json"
            if not (trn.exists() and nxt.exists() and led.exists()):
                continue
            orders = [o for o in json.loads(led.read_text(encoding="utf-8")).get("orders", []) if o.get("kind") in ("move", "sneak")]
            if not orders:
                continue
            gs = _load(trn)
            ctx = Context(gs)
            after = None
            for o in orders:
                loc = ctx.location(o["cnr"])
                if loc is None or gs.map is None:
                    continue
                path = route(o, loc)
                a, b = path[0], path[1]
                k = kind(gs.map.border(a, b))
                if k in (None, "road"):
                    continue
                x = crossing(ctx, o["cnr"], a, b)
                if after is None:
                    after = _load(nxt)
                c2 = next((c for c in after.commanders() if c["cnr"] == o["cnr"]), None) if hasattr(after, "commanders") else None
                where = c2["unit"]["location"] if c2 and c2.get("unit") else None
                outcome = "crossed" if where in path[1:] else ("stayed" if where == a else "unknown")
                tally[(k, x.verdict, outcome)] += 1
                bad = (x.verdict == "open" and outcome == "stayed") or (x.verdict == "blocked" and outcome == "crossed")
                if verbose or bad:
                    print(f"{run.name}/{seat} T{n} ({season.month_name(n)}) cnr {o['cnr']} {a}->{b} {k}: "
                          f"cold {[cold_now(ctx, p) for p in (a, b)]} verdict {x.verdict}, {outcome}"
                          f"{'  <-- MISMATCH' if bad else ''}{' (exempt)' if x.exempt else ''}")
    return tally


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    for run in a.runs:
        t = check(run, a.v)
        print(f"== {run.name}")
        for (k, v, o), c in sorted(t.items()):
            print(f"  {k:<14} verdict {v:<8} {o:<8} {c}")


if __name__ == "__main__":
    main()
