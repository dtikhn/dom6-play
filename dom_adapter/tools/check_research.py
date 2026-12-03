"""Check the research model (RE_LOG E27) against a run archive.

For a run archive laid out like dom_agent's (`turns/tNNN/<nation>.trn` with the `.2h` the seat wrote that turn,
the next turn in `turns/t<N+1>/`): the points gathered between two turn files, i.e. the change in the per-school
progress counters plus 50 x 2^level for every level reached, should equal the research the seat's researchers
made: per researcher 5 + 2 x non-holy path levels + research bonus + the magic scale of its province
(`report.research.researchers`, the brief's own estimate). Experience adds 1 per level and is not counted, so
later turns run a few points above the estimate. Prints one row per seat-turn and a summary.

    python tools/check_research.py <run dir> [--rows]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dom_adapter.constraints import Context
from dom_adapter.fileformat.nation import SCHOOLS
from dom_adapter.model.game import load_game, load_orders, research_cost
from dom_adapter.report.research import researchers


def gained(a, b) -> int:
    ra, rb = a.research(), b.research()
    total = sum((rb["progress"][s] or 0) - (ra["progress"][s] or 0) for s in SCHOOLS)
    for s in SCHOOLS:
        for lvl in range(ra["levels"][s] or 0, rb["levels"][s] or 0):
            total += research_cost(lvl) or 0
    return total


def check(run: Path, rows: bool) -> int:
    turns = sorted(p for p in (run / "turns").iterdir() if p.is_dir())
    seats = sorted({t.stem for d in turns for t in d.glob("*.trn")})
    exact = near = n = 0
    for seat in seats:
        for d, nd in zip(turns, turns[1:]):
            trn, h2, nxt = d / f"{seat}.trn", d / f"{seat}.2h", nd / f"{seat}.trn"
            if not (trn.exists() and h2.exists() and nxt.exists()):
                continue
            gs, gn = load_game(trn), load_game(nxt)
            ctx = Context(gs, load_orders(h2))
            est = sum(x["points"] for x in researchers(ctx))
            got = gained(gs, gn)
            if not est and not got:
                continue
            n += 1
            exact += got == est
            near += 0 <= got - est <= 3
            if rows:
                print(f"{seat} {d.name}: gained {got}, estimated {est}, diff {got - est:+d}")
    print(f"{n} seat-turns with research: {exact} exact, {near} within +0..+3 (experience), "
          f"{n - near} off by more or below")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", type=Path)
    ap.add_argument("--rows", action="store_true")
    a = ap.parse_args(argv)
    return check(a.run, a.rows)


if __name__ == "__main__":
    sys.exit(main())
