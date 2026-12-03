"""E44 on a third nation: the two-border grid of exp_e44_grid.py on ulm60 (Ulm alone, the other nations are AI).

Every lone, non-flying commander of Ulm gets a plain move (order 1, parameter = an own province two borders away
over own land, no stop). Cases are keyed by (start, destination, unit type), so a unit type whose map move the data
does not give (the Master Smith: 2 in the table) is measured too. Result:
tests/fixtures/oracle/raw/e44_ulm_<turn>.json.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e44_ulm.py t060 [max runs]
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

ULM = "mid_ulm"


def plan(gs) -> list[dict]:
    from dom_adapter.constraints import Context
    from dom_adapter.constraints.knowledge import mapmove as MM
    from dom_adapter.constraints.knowledge.borders import crossing
    from dom_adapter.staticdata import terrain as T
    ctx = Context(gs)
    own = ctx.own_provinces
    movers: dict[tuple[int, str], list[tuple[int, int, bool]]] = {}
    for cnr, c in ctx.commanders.items():
        if not c["unit"] or c["unit"]["location"] not in own or any(s["units"] for s in c["squads"]):
            continue
        m = MM.mover(ctx, cnr)
        if m is None or m.flying:
            continue
        movers.setdefault((c["unit"]["location"], c["unit"]["type"]["name"]), []).append((cnr, m.points, m.sure))
    out = []
    for (start, name), cs in sorted(movers.items()):
        near = set(ctx.map.adjacent(start))
        dests: dict[int, list[int]] = {}
        for mid in near & own:
            if T.is_sea(ctx.terrain_mask(mid)) or crossing(ctx, cs[0][0], start, mid).verdict != "open":
                continue
            for d in ctx.map.adjacent(mid):
                if d in near or d == start or d not in own or T.is_sea(ctx.terrain_mask(d)) or crossing(ctx, cs[0][0], mid, d).verdict != "open":
                    continue
                dests.setdefault(d, []).append(mid)
        for d, mids in sorted(dests.items()):
            cost = min(MM.path_cost(ctx, MM.Mover(99), [start, v, d]) for v in mids)
            out.append({"from": start, "to": d, "via": sorted(mids), "type": name, "cost": cost, "movers": cs,
                        "cold": {p: ((ctx.province(p) or {}).get("scales") or {}).get("cold") for p in [start, d, *mids]},
                        "terrain": {p: "/".join(T.kinds(ctx.terrain_mask(p))) for p in [start, d, *mids]}})
    return out


def main() -> int:
    turn = sys.argv[1]
    max_runs = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    base = ROOT.parent / "dom_agent/runs/ulm60/turns" / turn
    raw = ROOT / "tests/fixtures/oracle/raw" / f"e44_ulm_{turn}.json"
    rec = json.loads(raw.read_text(encoding="utf-8")) if raw.exists() else {"results": []}
    done = {(r["from"], r["to"], r["type"]) for r in rec["results"]}
    for run in range(max_runs):
        exp = Experiment(f"e44_ulm_{turn}", base=base, scratch_root=ROOT / f"corpus/scratch_save/_e44_ulm_{turn}", nations=[ULM])
        exp.setup()
        exp.synthesize(ULM)
        gs = exp.state(ULM)
        rec["date"] = gs.game_info().get("date")
        todo = [t for t in plan(gs) if (t["from"], t["to"], t["type"]) not in done]
        used: set[int] = set()
        batch = []
        for t in todo:
            c = next((c for c in t["movers"] if c[0] not in used), None)
            if c is not None:
                used.add(c[0])
                batch.append({**t, "cnr": c[0], "points": c[1], "sure": c[2]})
        if not batch:
            break
        raw_orders(exp, ULM, {t["cnr"]: (1, t["to"], 0, 0) for t in batch})
        exp.end_turn(ULM)
        res = exp.run(timeout=1500)
        after = look(exp, ULM, [t["cnr"] for t in batch])
        log = [ln for ln in res.host.log.splitlines() if "invalid host_order" in ln]
        for t in batch:
            now = after.get(t["cnr"])
            t["now"] = now and now["province"]
            t["arrived"] = t["now"] == t["to"]
            t.pop("movers")
            rec["results"].append(t)
            done.add((t["from"], t["to"], t["type"]))
        raw.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        print(f"run {run + 1}: {len(batch)} cases, {sum(t['arrived'] for t in batch)} arrived, {len(log)} invalid lines, "
              f"{len(todo) - len(batch)} left, hosted {res.host.hosted}, cd key {[ln for ln in res.host.log.splitlines() if 'CD key' in ln]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
