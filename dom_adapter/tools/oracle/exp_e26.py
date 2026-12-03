"""E26 oracle probe (plans/8. 2026-11-09. Plane connections.md): does a move go through a cave entrance like an
ordinary border? van3 turn 21, where Ind's capital 35 links to 93 Crystal Fields in The Realm Beneath.

Base as in exp_e22.py: the turn-21 snapshot on a copy of corpus/vanilla_save/van3, Pythium's stale order file
synthesized and ended. Run on a private install copy (DOM6_EXE).

    .venv/Scripts/python.exe tools/oracle/exp_e26.py

Result in tests/fixtures/oracle/raw/e26_cave.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

SNAPS = ROOT / "corpus/snaps/van3"
SNAP = SNAPS / "t21_00_opened"
SRC = ROOT / "corpus/vanilla_save/van3"
SCRATCH = ROOT / "corpus/scratch_save"
RAW = ROOT / "tests/fixtures/oracle/raw"
IND, PYT = "mid_ind", "mid_pythium"

ORDERS = [
    {"kind": "move", "cnr": 101, "province": 93},               # one hop through the entrance 35 -> 93
    {"kind": "move", "cnr": 117, "province": 83, "via": 93},    # entrance, then the open 93-83 border
    {"kind": "move", "cnr": 72, "province": 94},                # control: 94 is not a neighbour of 35
]
WATCH = {101, 117, 72}


def commanders(exp: Experiment, nf: str) -> dict:
    gs = exp.state(nf)
    return {c["cnr"]: {"prov": c["unit"]["location"] if c["unit"] else None, "order": c["order"]["name"],
                       "param": c["order"]["parameter"]}
            for c in gs.commanders(own_only=True) if c["cnr"] in WATCH}


def main() -> int:
    exp = Experiment("e26_cave", base=SRC, scratch_root=SCRATCH, nations=[IND, PYT])
    exp.setup(extra=SNAP)
    exp.synthesize(PYT)
    exp.clear_queues(IND)
    r = exp.orders(IND, ORDERS, validate=True)
    before = commanders(exp, IND)
    exp.end_turn(IND)
    exp.end_turn(PYT)
    res = exp.run(timeout=900)
    ind = exp.state(IND)
    out = {"orders": ORDERS, "findings": r.get("findings"), "warnings": r.get("warnings"), "before": before,
           "hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
           "cheat": res.host.cheat_warnings, "after": commanders(exp, IND),
           "battles": [{"province": b["province"],
                        "attacker": {"nation": b["attacker"]["nation"], "start": b["attacker"]["start"], "survived": b["attacker"]["survived"],
                                     "units": [u["unit"] for u in b["attacker"]["units"]]},
                        "defender": {"nation": b["defender"]["nation"], "start": b["defender"]["start"], "survived": b["defender"]["survived"]}}
                       for b in ind.battles()],
           "messages": [{"kind": m["kind"], "text": m["text"]} for m in ind.messages()
                        if any(k in (m["text"] or "") for k in ("Crystal", "93", "Abbot"))][:30],
           "log_lines": [ln for ln in res.host.log.splitlines()
                         if any(k in ln.lower() for k in ("illegal", "invalid", "move", "battle", " 93", "lnr 93"))][:120]}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "e26_cave.json").write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"hosted={out['hosted']} turn_after={out['turn_after']} rejected={out['rejected']} cheat={out['cheat']}")
    print("before:", before)
    print("after: ", out["after"])
    print("battles:", out["battles"])
    for ln in out["log_lines"][:60]:
        print("  log:", ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
