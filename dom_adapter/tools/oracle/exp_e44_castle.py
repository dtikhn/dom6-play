"""E44: Defend Castle (order 73) against plain defend (order 0) inside a besieged fort, and outside a fort.

Base: ea_diff_game t23 (t23_08_live_all), fresh files. Province 12: Arcoscephale holds the province, Muspelheim the
fort (walls 0 of 200) with three lone commanders inside (#11, #40, #120). Arcoscephale's two armies (#37, #60)
leave for 16, so only three lone commanders keep the siege and the walls can come back up. Variants, one host each:

  d73   the three inside on 73 (Defend Castle)
  d0    the three inside on 0 (plain defend, what `dom order defend` writes)
  dres  the three inside on research (4)
  stay  Arcoscephale's armies stay (the base's siege), the three on 73: the walls under the full siege

In every run, outside the siege: one commander in an own fort gets 0, one in an own province without a fort gets 73.
Read back: the walls of 12, every probe commander's order in the next turn file, `invalid host_order` lines.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e44_castle.py [variant ...]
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

BASE = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
AR, MU = "early_arcoscephale", "early_muspelheim"
RAW = ROOT / "tests/fixtures/oracle/raw/e44_castle.json"
INSIDE = (11, 40, 120)
VARIANTS = {"d73": 73, "d0": 0, "dres": 4, "stay": 73}


def walls(exp: Experiment, nf: str) -> dict:
    from dom_adapter.constraints import Context
    ctx = Context(exp.state(nf))
    p = ctx.province(12)
    return {"wall_integrity": p.get("wall_integrity"), "siege_defense": p.get("siege_defense"), "owner": p["owner"]["id"],
            "fort_owner": p.get("fort_owner")}


def outside(exp: Experiment) -> tuple[int | None, int | None]:
    """(a lone commander in an own fort that is not 12, one in an own province without a fort)."""
    from dom_adapter.constraints import Context
    ctx = Context(exp.state(MU))
    fort = nofort = None
    for cnr, c in sorted(ctx.commanders.items()):
        if not c["unit"] or c["unit"]["location"] <= 0 or cnr in INSIDE or any(s["units"] for s in c["squads"]):
            continue
        loc = c["unit"]["location"]
        if loc not in ctx.own_provinces:
            continue
        has = bool(ctx.province(loc).get("fort_type"))
        if has and fort is None:
            fort = cnr
        if not has and nofort is None:
            nofort = cnr
    return fort, nofort


def main() -> int:
    names = sys.argv[1:] or list(VARIANTS)
    rec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        code = VARIANTS[name]
        exp = Experiment(f"e44_castle_{name}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e44_castle_{name}", nations=[AR, MU])
        exp.setup()
        for nf in (AR, MU):
            exp.synthesize(nf)
        fort, nofort = outside(exp)
        mu = {c: (code, 0, 0, 0) for c in INSIDE}
        if fort is not None:
            mu[fort] = (0, 0, 0, 0)
        if nofort is not None:
            mu[nofort] = (73, 0, 0, 0)
        r = {"written": {str(k): list(v) for k, v in mu.items()}, "in_fort": fort, "no_fort": nofort,
             "before": {"walls": walls(exp, MU), "commanders": look(exp, MU, list(mu))}}
        raw_orders(exp, MU, mu)
        if name != "stay":
            raw_orders(exp, AR, {37: (1, 16, 0, 0), 60: (1, 16, 0, 0)})
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        log = res.host.log.splitlines()
        r["after"] = {"hosted": res.host.hosted, "walls": walls(exp, MU), "walls_arco": walls(exp, AR),
                      "commanders": look(exp, MU, list(mu)),
                      "log": [ln for ln in log if any(k in ln.lower() for k in ("invalid", "illegal", "siege", "repair", "wall"))][:30],
                      "cd_key": [ln for ln in log if "CD key" in ln]}
        rec[name] = r
        RAW.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(name, "walls", r["before"]["walls"], "->", r["after"]["walls"], "| orders", r["after"]["commanders"], "| log", r["after"]["log"][:6], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
