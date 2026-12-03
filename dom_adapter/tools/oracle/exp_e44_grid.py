"""E44 grid: bracket the map-move cost of every pair of provinces two borders apart (ea_diff_game t25, Muspelheim).

Each run gives every commander one plain move (order 1, parameter = the destination, no stop). Over the runs every
(start, destination) pair is tried with each map move that stands in the start province (14, 16, 18). The host
either moves the commander or logs `invalid host_order 1`. Result: tests/fixtures/oracle/raw/e44_grid.json, one
entry per pair with the map moves that made it and those that did not.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e44_grid.py [max runs]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from exp_e40 import look, raw_orders  # noqa: E402

import os  # noqa: E402
TURN = os.environ.get("E44_BASE", "t25_base")
BASE = ROOT / "corpus/snaps/ea_diff_game" / TURN
ONLY = int(os.environ.get("E44_POINTS", "0"))
AR, MU = "early_arcoscephale", "early_muspelheim"
import os  # noqa: E402
WHO = AR if os.environ.get("E44_NATION") == "arco" else MU
RAW = ROOT / "tests/fixtures/oracle/raw" / ("e44_grid" + ("_arco" if WHO == AR else "") + ("" if TURN == "t25_base" else "_" + TURN.split("_")[0]) + ".json")


def plan(gs) -> list[dict]:
    """Every (start, destination, map move) to try, with one commander that can try it."""
    from dom_adapter.constraints import Context
    from dom_adapter.constraints.knowledge import mapmove as MM
    from dom_adapter.constraints.knowledge.borders import crossing
    from dom_adapter.staticdata import terrain as T
    ctx = Context(gs)
    movers: dict[tuple[int, int], list[int]] = {}
    for cnr, c in ctx.commanders.items():
        if not c["unit"] or c["unit"]["location"] <= 0 or any(s["units"] for s in c["squads"]):
            continue
        m = MM.mover(ctx, cnr)
        if m is None or m.points < 10 or m.stealthy or m.flying or c["unit"].get("afflictions") or (ONLY and m.points != ONLY):
            continue
        movers.setdefault((c["unit"]["location"], m.points), []).append(cnr)
    out = []
    for (start, pts), cnrs in sorted(movers.items()):
        near = set(ctx.map.adjacent(start))
        dests: dict[int, list[int]] = {}
        for mid in near:
            if T.is_sea(ctx.terrain_mask(mid)) or crossing(ctx, cnrs[0], start, mid).verdict != "open":
                continue
            for d in ctx.map.adjacent(mid):
                if d in near or d == start or T.is_sea(ctx.terrain_mask(d)) or crossing(ctx, cnrs[0], mid, d).verdict != "open":
                    continue
                dests.setdefault(d, []).append(mid)
        for d, mids in sorted(dests.items()):
            out.append({"from": start, "to": d, "via": sorted(mids), "points": pts, "cnrs": cnrs,
                        "enemy": [p for p in [start, d, *mids] if p not in ctx.own_provinces]})
    return out


def main() -> int:
    max_runs = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    rec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {"results": []}
    done = {(r["from"], r["to"], r["points"]) for r in rec["results"]}
    for run in range(max_runs):
        exp = Experiment("e44_grid", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e44_grid", nations=[AR, MU])
        exp.setup()
        for nf in (AR, MU):
            exp.synthesize(nf)
        todo = [t for t in plan(exp.state(WHO)) if (t["from"], t["to"], t["points"]) not in done]
        used: set[int] = set()
        batch = []
        for t in todo:
            c = next((c for c in t["cnrs"] if c not in used), None)
            if c is not None:
                used.add(c)
                batch.append({**t, "cnr": c})
        if not batch:
            break
        raw_orders(exp, WHO, {t["cnr"]: (1, t["to"], 0, 0) for t in batch})
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        after = look(exp, WHO, [t["cnr"] for t in batch])
        log = [ln for ln in res.host.log.splitlines() if "invalid host_order" in ln]
        for t in batch:
            now = after.get(t["cnr"])
            t["now"] = now and now["province"]
            t["arrived"] = t["now"] == t["to"]
            t.pop("cnrs")
            rec["results"].append(t)
            done.add((t["from"], t["to"], t["points"]))
        RAW.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        print(f"run {run + 1}: {len(batch)} cases, {sum(t['arrived'] for t in batch)} arrived, {len(log)} invalid lines, "
              f"{len(todo) - len(batch)} left, cd key {[ln for ln in res.host.log.splitlines() if 'CD key' in ln]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
