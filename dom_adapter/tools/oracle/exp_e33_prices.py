"""E33 price check: does the host agree with the gold the writer debits for independent and site recruits?

ea_diff_game t23, Arcoscephale, fresh files, one recruit of each listed unit in a province whose population (or
site) offers it, the treasury debited by the writer as usual. The host compares the treasury with what it charges
itself: a mismatch shows as "unexplainable increase of wealth (gold N)" (we debited N too much is silent; too
little is reported), so the run is repeated with the treasury left undebited: then the line reports the host's
own total price for everything that was recruited.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e33_prices.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.constraints.knowledge.prices import recruit_price  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

EA = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
RAW = ROOT / "tests/fixtures/oracle/raw/e33_prices.json"
AR, MU = "early_arcoscephale", "early_muspelheim"
# (province, unit): one case per run, so the cheat line's gold is that unit's price
CASES = [(39, 34), (24, 46), (42, 3186), (39, 38), (39, 28), (39, 30), (24, 20), (24, 24), (16, 137), (42, 3188),
         (33, 1592), (35, 124), (41, 423), (20, 126), (31, 240), (31, 426), (16, 136)]


def run(case, keep: bool) -> dict:
    prov, unit = case
    exp = Experiment(f"e33p_{unit}", base=EA, scratch_root=ROOT / "corpus/scratch_save/_e33_prices", nations=[AR, MU])
    exp.setup()
    for nf in (AR, MU):
        exp.synthesize(nf)
    exp.clear_queues(AR)
    gold0 = exp.orders_state(AR).treasury()["gold"]
    exp.orders(AR, [{"kind": "recruit", "province": prov, "unit": unit, "count": 1}], validate=False,
               gold_override="keep" if keep else None)
    written = exp.orders_state(AR).treasury()["gold"]
    for nf in (AR, MU):
        exp.end_turn(nf)
    res = exp.run(timeout=900, verify=False)
    gs = exp.state(AR)
    arrived = sum(1 for u in gs.units() if u["nation"] == gs.nation and u["location"] == prov and u["type"]["id"] == unit)
    return {"province": prov, "unit": unit, "name": STATIC.unit_name(unit), "debited": gold0 - written,
            "cli_price": recruit_price(unit, 5).amount, "cheat": res.host.cheat_warnings, "arrived": arrived,
            "illegal": [x for x in res.host.illegal_recruits][:3]}


def main() -> int:
    out = {}
    control = run((39, 38), keep=False)        # to count the units that were there before
    for case in CASES:
        r = run(case, keep=True)
        host = sum(c["gold"] for c in r["cheat"] if c["who"] == "Arcoscephale")
        r["host_price"] = host or None
        out[f"{case[0]}:{case[1]}"] = r
        print(f"{r['name']:22s} {case[1]:5d} in {case[0]:3d}: cli {r['cli_price']}, host cheat line {r['host_price']}, "
              f"arrived {r['arrived']}, illegal {r['illegal']}", flush=True)
    RAW.write_text(json.dumps({"control": control, "cases": out}, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
