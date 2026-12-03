"""E73 vanilla probe (plan 21): commander point timing and a non-mage researcher, on a copy of ea_diff_game
(EA Arcoscephale and Muspelheim, both ours).

Arcoscephale's capital: queue a Philosopher (no magic, Fixed Research 10, Sloth Research 2, Rec 2) and two
1-point commanders behind it; host up to 4 months, reading the queue, stored points and arrivals each month. Once
the Philosopher is there it gets the research order (and nobody else researches): is the order accepted, how many
points does it add?

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e73_vanilla.py

Result in tests/fixtures/oracle/raw/e73_vanilla.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = Path(os.environ.get("E73_BASE") or Path(os.environ["APPDATA"]) / "Dominions6/savedgames/ea_diff_game")
RAW = ROOT / "tests/fixtures/oracle/raw/e73_vanilla.json"
AR, MU = "early_arcoscephale", "early_muspelheim"
PHILOSOPHER = 1070
DOM = ROOT / ".venv/Scripts/dom.exe"


def dom(*args) -> dict:
    p = subprocess.run([str(DOM), *args], capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout)["data"]


def total(schools: list) -> int:
    return sum(50 * (2 ** s["level"] - 1) + (s["progress"] or 0) for s in schools)


def look(exp: Experiment, cap: int) -> dict:
    gs = exp.state(AR)
    p = next(p for p in gs.provinces() if p["id"] == cap)
    r = dom("show", "--trn", str(exp.gdir / f"{AR}.trn"), "research")
    return {"turn": gs.game_info()["turn"], "queue": [c["unit"]["name"] for c in p["recruitment"]["commanders"]],
            "commander_points": p.get("commander_points"), "fort_type": p["fort_type"],
            "commanders_here": sorted((c["cnr"], c["unit"]["type"]["name"], c["order"]["name"])
                                      for c in gs.commanders(own_only=True) if c["unit"] and c["unit"]["location"] == cap),
            "research_total": total(r["schools"]), "research_estimate": r["per_turn"]["estimate"]}


def main() -> int:
    exp = Experiment("e73_vanilla", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e73_vanilla", nations=[AR, MU])
    exp.setup()
    gs = exp.state(AR)
    from dom_adapter.constraints import Context
    cap = Context(gs, exp.orders_state(AR)).capital
    rec = dom("show", "--trn", str(exp.gdir / f"{AR}.trn"), "recruitable", str(cap))
    cols = rec["columns"]
    ones = [r[cols.index("id")] for r in rec["rows"] if r[cols.index("cmdr")] and r[cols.index("rec")] == 1][:2]
    queue = [PHILOSOPHER] + ones
    out = {"base": str(BASE), "capital": cap, "queue": queue, "months": []}
    for nf in (AR, MU):
        exp.synthesize(nf)
    exp.clear_queues(AR)
    w = exp.orders(AR, [{"kind": "recruit", "province": cap, "unit": u, "count": 1} for u in queue], gold_override=20000)
    out["findings"] = w["findings"]
    out["start"] = look(exp, cap)
    for month in range(4):
        if month:
            for nf in (AR, MU):
                exp.synthesize(nf)
        orders = []
        gs = exp.state(AR)
        for c in gs.commanders(own_only=True):
            if not c["unit"]:
                continue
            if c["unit"]["type"]["id"] == PHILOSOPHER:
                orders.append({"kind": "research", "cnr": c["cnr"]})
            elif c["order"]["code"] == 4:
                orders.append({"kind": "defend", "cnr": c["cnr"]})
        chk = exp.orders(AR, orders, validate=True) if orders else {}
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900, verify=False)
        rec = {"month": month + 1, "orders": orders, "findings": chk.get("findings"), "hosted": res.host.hosted,
               "rejected": list(res.host.rejected_orders), "cheat": list(res.host.cheat_warnings),
               "illegal": list(res.host.illegal_recruits), "after": look(exp, cap)}
        out["months"].append(rec)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(rec, default=str)[:1500], flush=True)
        if not res.host.hosted:
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
