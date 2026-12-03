"""E44 oracle probes on ea_diff_game turn 25 (corpus/snaps/ea_diff_game/t25_base), both seats ours.

  move     map move against terrain: every commander on the map gets a plain move (order 1, parameter = a province two
           or three borders away, no stop), chosen so that the manual's half-step cost lies around its map move. The
           host either carries it out or logs `invalid host_order 1`.
  raw      named raw commander orders (defend castle, sneak forms ...): see RAW_SETS.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e44.py move|<raw set> [months]

Results in tests/fixtures/oracle/raw/e44_<part>.json.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from exp_e40 import look, raw_orders  # noqa: E402

import os  # noqa: E402
BASE = ROOT / "corpus/snaps/ea_diff_game" / os.environ.get("E44_BASE", "t25_base")
TAG = os.environ.get("E44_BASE", "t25_base").split("_")[0]
AR, MU = "early_arcoscephale", "early_muspelheim"
RAWDIR = ROOT / "tests/fixtures/oracle/raw"

# raw sets: nation file -> {cnr: (order, parameter, param2, param3)}
LATER = {"m4": {1: {MU: {40: (1, 2, 0, 0), 30: (1, 6, 0, 0)}}}}     # part -> month index -> orders
RAW_SETS: dict[str, dict[str, dict[int, tuple[int, int, int, int]]]] = {
    # t25: is province 6 cheap, or was #40's 12 -> 5 (map move 14) something else? Plain moves two borders away.
    "m2": {MU: {40: (1, 5, 0, 0), 30: (1, 12, 0, 0), 11: (1, 5, 0, 0), 120: (1, 5, 0, 0), 21: (1, 12, 0, 0),
                22: (1, 6, 0, 0), 134: (1, 4, 0, 0), 93: (1, 6, 0, 0), 101: (1, 3, 0, 0), 118: (1, 5, 0, 0)}},
    # t25: snow or dominion? #31 (map move 14) 23 > 29 > 32: 29 has cold 1 and nobody's dominion; 23 and 32 are cold 3
    # under Muspelheim's dominion. +1 by cold gives 16 (refused), +1 by own dominion 14 (carried out).
    "m3": {MU: {31: (1, 32, 0, 0)}},
    # t25, two months: snow or dominion, through 5 (cold 1, Arcoscephale's dominion). Month 1: #40 12 -> 6, #30 5 -> 2
    # (next door). Month 2 (LATER): #40 6 -> 2 and #30 2 -> 6, both by 5. By cold 15 (refused), by dominion 13.
    "m4": {MU: {40: (1, 6, 0, 0), 30: (1, 2, 0, 0)}},
    # t25: are stealthy units that stand openly in their own province in the enemy's scout report? Muspelheim has
    # reports on Arcoscephale's 27 ("about 1": an Ettin) and 24. An Oreiad (36 -> 27) and a Scout (31 -> 24) arrive
    # by a plain move (st_move) or sneaking (st_sneak); st_none is the same month without them.
    "st_move": {AR: {66: (1, 27, 0, 0), 42: (1, 24, 0, 0)}},
    "st_sneak": {AR: {66: (2, 27, 0, 0), 42: (2, 24, 0, 0)}},
    "st_none": {AR: {}},
    # t25: how long a way does the host route? (ulm60 T57: a sneak nine provinces off came back with parameter 0, "no
    # way", where the CLI saw a route; one seven provinces off was routed.) Arcoscephale's commanders in 31, first stop
    # 30, destinations 3 to 12 provinces away over open borders; the two Scouts sneak.
    "far": {AR: {25: (1, 30, 39, 0), 94: (1, 30, 22, 0), 131: (1, 30, 7, 0), 135: (1, 30, 3, 0), 73: (1, 30, 9, 0),
                 99: (1, 30, 8, 0), 29: (1, 30, 12, 0), 42: (2, 30, 35, 0), 64: (2, 30, 9, 0)},
            MU: {6: (1, 9, 38, 0), 20: (1, 9, 33, 0), 24: (1, 9, 35, 0)}},
}


def candidates(gs) -> list[dict]:
    """Every (commander, destination two or three borders away) with the cheapest manual cost over open borders."""
    from dom_adapter.constraints import Context
    from dom_adapter.constraints.knowledge import mapmove as MM
    from dom_adapter.constraints.knowledge.borders import crossing
    from dom_adapter.staticdata import terrain as T
    ctx = Context(gs)
    out = []
    for cnr, c in ctx.commanders.items():
        if not c["unit"] or c["unit"]["location"] <= 0:
            continue
        m = MM.mover(ctx, cnr)
        if m is None or m.points <= 0:
            continue
        start = c["unit"]["location"]
        best: dict[int, tuple[int, list[int]]] = {}

        def walk(path):
            a = path[-1]
            for b in ctx.map.adjacent(a):
                if b in path or crossing(ctx, cnr, a, b).verdict != "open":
                    continue
                if T.is_sea(ctx.terrain_mask(b)) != T.is_sea(ctx.terrain_mask(start)):
                    continue
                p = path + [b]
                if len(p) >= 3:
                    cost = MM.path_cost(ctx, m, p)
                    if b not in best or cost < best[b][0]:
                        best[b] = (cost, p)
                if len(p) < 4:
                    walk(p)
        walk([start])
        near = set(ctx.map.adjacent(start))
        for dest, (cost, p) in best.items():
            if dest in near:
                continue
            out.append({"cnr": cnr, "type": c["unit"]["type"]["name"], "troops": sum(len(s["units"]) for s in c["squads"]),
                        "points": m.points, "flying": m.flying, "stealthy": m.stealthy, "from": start, "to": dest,
                        "path": p, "cost": cost, "margin": m.points - cost,
                        "terrain": ["/".join(T.kinds(ctx.terrain_mask(x))) + ("" if x in ctx.own_provinces else "*") for x in p]})
    return out


def pick(cands: list[dict]) -> list[dict]:
    """One destination per commander: spread over (points, margin) and the terrains on the way, margins near 0 first."""
    by: dict[int, list[dict]] = {}
    for c in cands:
        by.setdefault(c["cnr"], []).append(c)
    seen: Counter = Counter()
    chosen = []
    for cnr in sorted(by, key=lambda k: len(by[k])):
        def key(c):      # what a case tells: the map move, the terrains on the way in order, troops or not
            return (c["points"], tuple(t.replace("/freshwater", "") for t in c["terrain"]), bool(c["troops"]))

        def score(c):
            return (seen[key(c)], len(c["path"]), abs(c["margin"]), c["to"])
        c = min(by[cnr], key=score)
        seen[key(c)] += 1
        chosen.append(c)
    return chosen


def host(exp: Experiment, months: int, cnrs: dict[str, list[int]], rec: dict, save) -> None:
    for month in range(months):
        if month:
            for nf in (AR, MU):
                exp.synthesize(nf)
            for nf, o in LATER.get(rec["part"], {}).get(month, {}).items():
                raw_orders(exp, nf, o)
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        log = res.host.log.splitlines()
        m = {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
             "cd_key": [ln for ln in log if "CD key" in ln],
             "log": [ln for ln in log if any(k in ln.lower() for k in ("invalid", "illegal"))][:120],
             "commanders": {nf: look(exp, nf, cnrs[nf]) for nf in (AR, MU)},
             "scouting": {nf: [{"province": r["province"]["id"], "about": r["about_units"], "unc": r["uncertainty_pct"],
                                "main": [(u["name"], u["count"]) for u in r["main_units"]], "text": r["text"]}
                               for r in exp.state(nf).scouting()] for nf in (AR, MU)}}
        rec["months"].append(m)
        save()
        print(f"== month {month + 1}: hosted {m['hosted']}, turn {m['turn_after']}, cd_key {m['cd_key']}, "
              f"{len(m['log'])} invalid/illegal lines", flush=True)


def main() -> int:
    part = sys.argv[1]
    months = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    exp = Experiment(f"e44_{part}_{TAG}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e44_{part}_{TAG}", nations=[AR, MU])
    exp.setup()
    for nf in (AR, MU):
        exp.synthesize(nf)
    raw = RAWDIR / f"e44_{part}_{TAG}.json"
    rec: dict = {"part": part, "base": BASE.name, "date": exp.state(MU).game_info().get("date"), "months": []}

    def save():
        RAWDIR.mkdir(parents=True, exist_ok=True)
        raw.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")

    if part == "move":
        rec["cases"] = {}
        cnrs = {}
        for nf in (AR, MU):
            chosen = pick(candidates(exp.state(nf)))
            rec["cases"][nf] = chosen
            cnrs[nf] = [c["cnr"] for c in chosen]
            raw_orders(exp, nf, {c["cnr"]: (1, c["to"], 0, 0) for c in chosen})
    else:
        sets = RAW_SETS[part]
        rec["written"] = {nf: {str(k): list(v) for k, v in o.items()} for nf, o in sets.items()}
        cnrs = {nf: list(sets.get(nf, {})) for nf in (AR, MU)}
        for nf, o in sets.items():
            raw_orders(exp, nf, o)
    rec["before"] = {nf: look(exp, nf, cnrs[nf]) for nf in (AR, MU)}
    host(exp, months, cnrs, rec, save)
    if part == "move":
        m = rec["months"][0]
        for nf in (AR, MU):
            for c in rec["cases"][nf]:
                now = m["commanders"][nf].get(c["cnr"])
                c["now"] = now and now["province"]
                c["arrived"] = c["now"] == c["to"]
        save()
        for nf in (AR, MU):
            for c in sorted(rec["cases"][nf], key=lambda c: (c["points"], c["margin"])):
                print(f"{nf[6:10]} #{c['cnr']:<4d} mm {c['points']:2d} cost {c['cost']:2d} margin {c['margin']:+3d} "
                      f"{'OK ' if c['arrived'] else 'no '} now {c['now']}  {' > '.join(f'{p} {t}' for p, t in zip(c['path'], c['terrain']))}"
                      f"{'  troops ' + str(c['troops']) if c['troops'] else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
