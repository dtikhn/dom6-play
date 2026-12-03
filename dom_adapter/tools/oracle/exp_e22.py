"""E22 oracle probes (plans/5. 2026-11-08. domsave missing data.md, Phase 1) on van3 turn 21.

Base as in exp_phase1.py: the turn-21 snapshot on a copy of corpus/vanilla_save/van3, Pythium's
stale order file synthesized and ended. Run on a private install copy (DOM6_EXE).

    .venv/Scripts/python.exe tools/oracle/exp_e22.py [host ...]
    hosts: control pd47 pd35 alch_gui_before alch_gui_after alch_ours twohop missives holy diplo diplo_decline

Results go to tests/fixtures/oracle/raw/e22_<host>.json.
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

HOSTS = {
    "control": {"orders": []},
    # P1: PD price above 30, treasury kept: the cheat line is the host's price (minus the control's offset)
    "pd47": {"orders": [{"kind": "pd", "province": 47, "levels": 34}], "gold": "keep"},     # 1 -> 35: plain sum 629
    "pd35": {"orders": [{"kind": "pd", "province": 35, "levels": 15}], "gold": "keep"},     # 25 -> 40: plain sum 495
    # P3: is the .2h gem pool a host input? the GUI's own files before and after its alchemy (air 6 -> astral 3)
    "alch_gui_before": {"snap": "t21_32_gems_pool", "no_clear": True},
    "alch_gui_after": {"snap": "t21_33_alchemy", "no_clear": True},
    "alch_ours": {"snap": "t21_32_gems_pool", "no_clear": True, "orders": [{"kind": "alchemy", "path": "air", "amount": 6}]},
    # P4: a two-hop move; hosted twice, the second time with a fresh order file and nothing written
    "twohop": {"orders": [{"kind": "move", "cnr": 213, "province": 53, "via": 47},
                          {"kind": "move", "cnr": 106, "province": 33, "via": 47}], "second_host": True},
    # P5: every missive kind to Pythium (a human seat, so it gets a turn file)
    "missives": {"orders": [{"kind": "message", "nation": 56, "text": "Greetings from Ind, probe E22."},
                            {"kind": "gift_gold", "nation": 56, "amount": 50},
                            {"kind": "gift_gems", "nation": 56, "path": "fire", "amount": 1},
                            {"kind": "gift_item", "nation": 56, "item": 143},
                            {"kind": "nap", "nation": 56}]},
    # P6: the Holy limit: 20 sacred Archer Priests in the capital (dominion 7)
    "holy": {"orders": [{"kind": "recruit", "province": 35, "unit": 3283, "count": 20}]},
    # P7: prior-art diplomacy kinds. Host 1: Pythium proposes a pact to Ind, Ind declares war on Ulm (kind 3);
    # host 2: Ind accepts Pythium's pact (kind 5)
    "diplo": {"orders": [{"kind": "declare_war", "nation": 60}], "pyt_orders": [{"kind": "nap", "nation": 67}],
              "second_host": True, "second_orders": [{"kind": "nap_accept", "nation": 56}]},
    "diplo_decline": {"pyt_orders": [{"kind": "nap", "nation": 67}], "second_host": True,
                      "second_orders": [{"kind": "nap_decline", "nation": 56}]},
}


def commanders(exp: Experiment, nf: str) -> dict:
    gs = exp.state(nf)
    return {c["cnr"]: {"prov": c["unit"]["location"] if c["unit"] else None, "order": c["order"]["name"],
                       "code": c["order"].get("code"), "param": c["order"]["parameter"],
                       "param2": c["order"].get("param2"), "param3": c["order"].get("param3")}
            for c in gs.commanders(own_only=True)}


def host_once(exp: Experiment) -> dict:
    exp.end_turn(IND)
    exp.end_turn(PYT)
    res = exp.run(timeout=900)
    ind, pyt = exp.state(IND), exp.state(PYT)
    return {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
            "cheat": res.host.cheat_warnings, "illegal_recruits": getattr(res.host, "illegal_recruits", None),
            "nations": res.nations,
            "ind_gems": ind.treasury().get("gems"), "ind_gold": ind.treasury().get("gold"),
            "pyt_gems": pyt.treasury().get("gems"), "pyt_gold": pyt.treasury().get("gold"),
            "pyt_lab": [i["id"] for i in pyt.lab_items()],
            "ind_messages": [{"kind": m["kind"], "from": m["from"], "text": m["text"]} for m in ind.messages() if m["type"] != 5],
            "pyt_messages": [{"kind": m["kind"], "from": m["from"], "text": m["text"]} for m in pyt.messages() if m["type"] != 5],
            "ind_relations": ind.relations(), "pyt_relations": pyt.relations(),
            "units_capital": exp.units_by_province(IND).get(35),
            "commanders": commanders(exp, IND),
            "log_lines": [ln for ln in res.host.log.splitlines()
                          if any(k in ln for k in ("invalid", "unexplainable", "illegal", "msg to 56", "msg to 67", "alchem"))][:80]}


def run(host: str) -> dict:
    spec = HOSTS[host]
    exp = Experiment(f"e22_{host}", base=SRC, scratch_root=SCRATCH, nations=[IND, PYT])
    exp.setup(extra=SNAPS / spec.get("snap", SNAP.name))
    exp.synthesize(PYT)
    if not spec.get("no_clear"):
        exp.clear_queues(IND)
    r = {"findings": [], "warnings": []}
    if spec.get("orders"):
        r = exp.orders(IND, spec["orders"], validate=True, gold_override=spec.get("gold"))
    if spec.get("pyt_orders"):
        exp.orders(PYT, spec["pyt_orders"], validate=True)
    before = {"ind": exp.orders_state(IND).treasury(), "commanders": commanders(exp, IND)}
    out = {"host": host, "orders": spec.get("orders", []), "findings": r.get("findings"), "before": before,
           "first": host_once(exp)}
    if spec.get("second_host"):
        exp.synthesize(IND)
        exp.synthesize(PYT)
        if spec.get("second_orders"):
            exp.orders(IND, spec["second_orders"], validate=True)
        out["second"] = host_once(exp)
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"e22_{host}.json").write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    for h in argv or list(HOSTS):
        out = run(h)
        f = out["first"]
        print(f"===== {h}: hosted={f['hosted']} turn_after={f['turn_after']} cheat={f['cheat']} rejected={f['rejected']}")
        print(f"  ind gold {out['before']['ind'].get('gold')} -> {f['ind_gold']}  gems {f['ind_gems']}")
        if "second" in out:
            s = out["second"]
            print(f"  second host: turn_after={s['turn_after']} rejected={s['rejected']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
