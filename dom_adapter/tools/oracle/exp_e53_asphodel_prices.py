"""E53 oracle probe: MA Asphodel's building prices against the host.

Manual 17.39: "Very Primitive Forts (50% more expensive), temples cost 300 in forests, ... labs cost 300 in forests".
Base: a turn-1 Asphodel game whose capital is a forest (default: the unmodded corpus/scratch_save/_e49/e49a; the
first run used the user's test_asph, which has the mod DomEnhanced enabled). The host prints what an undebited
building was worth ("unexplainable increase of wealth (gold N)", E14/E17), so each building is ordered with the
treasury left as it was and the line is the price. Everything happens in the capital:

  m1  the mage-priest demolishes the laboratory
  m2  it builds the laboratory again
  m3  it orders a temple (one stands already: the host prices the order all the same, E19 TEMPLE_EXISTS)
  m4  the army commander demolishes the fort
  m5  it builds a fort again; the treasury is set to 5000 for it

    DOM6_EXE=<private copy>/Dominions6.exe [E53_BASE=<game dir>] .venv/Scripts/python.exe tools/oracle/exp_e53_asphodel_prices.py

Result in tests/fixtures/oracle/raw/e53_asphodel_prices.json, one entry per base.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = Path(os.environ.get("E53_BASE") or ROOT / "corpus/scratch_save/_e49/e49a")
RAW = ROOT / "tests/fixtures/oracle/raw/e53_asphodel_prices.json"
NF = "mid_asphodel"
RICH = 5000
CAP = OUT = LORD = PRIEST = GOD = None


def cast(exp: Experiment) -> None:
    """The capital and the three starting commanders of this game."""
    global CAP, OUT, LORD, PRIEST, GOD
    from dom_adapter.constraints import Context
    gs = exp.state(NF)
    ctx = Context(gs)
    CAP = OUT = sorted(ctx.own_provinces)[0]
    for c in gs.commanders(own_only=True):
        if c["unit"]["pretender"]:
            GOD = c["cnr"]
        elif (c.get("magic") or {}).get("holy"):
            PRIEST = c["cnr"]
        elif any(s["units"] for s in c["squads"]):
            LORD = c["cnr"]


def plan() -> list:
    return [("m1", [{"kind": "demolish_lab", "cnr": PRIEST}], None),
            ("m2 lab in the forest capital", [{"kind": "build_lab", "cnr": PRIEST}], "keep"),
            ("m3 temple in the forest capital", [{"kind": "build_temple", "cnr": PRIEST}], "keep"),
            ("m4", [{"kind": "demolish_fort", "cnr": LORD}], None),
            ("m5 fort in the forest capital", [{"kind": "build_fort", "cnr": LORD}], RICH)]


def view(exp: Experiment) -> dict:
    from dom_adapter.constraints import Context
    from dom_adapter.constraints.affordances import buildable
    from dom_adapter.staticdata import terrain as T
    gs = exp.state(NF)
    ctx = Context(gs)
    out = {"turn": gs.game_info()["turn"], "gold": gs.treasury()["gold"], "own": sorted(ctx.own_provinces), "provinces": {}, "quotes": {}}
    out["mods"] = gs.game_info().get("mods")
    for pid in (CAP,):
        p = ctx.province(pid) or {}
        out["provinces"][pid] = {"owner": (p.get("owner") or {}).get("id"), "terrain": T.names(p.get("terrain_mask") or 0),
                                 "fort": p.get("fort_type"), "lab": p.get("lab"), "temple": p.get("temple")}
    for cnr in (LORD, PRIEST, GOD):
        if ctx.commander(cnr) is None:
            continue
        try:
            b = buildable(ctx, cnr)
            out["quotes"][cnr] = {"province": b.get("province"), "options": b.get("options")}
        except Exception as ex:  # noqa: BLE001
            out["quotes"][cnr] = repr(ex)
    return out


def main() -> int:
    exp = Experiment("e53", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e53", nations=[NF])
    exp.setup()
    cast(exp)
    allrec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    if "months" in allrec:
        allrec = {}
    out = allrec[BASE.name] = {"base": str(BASE), "cast": {"capital": CAP, "lord": LORD, "priest": PRIEST, "god": GOD}, "months": []}
    for name, orders, gold in plan():
        exp.synthesize(NF)
        before = view(exp)
        try:
            w = exp.orders(NF, orders, gold_override=gold, validate=True)
            err = None
        except Exception as ex:  # noqa: BLE001 - keep going: the order may not apply (province not taken ...)
            w, err = {"findings": [], "warnings": []}, repr(ex)
        gold_2h = exp.orders_state(NF).treasury()["gold"]
        exp.end_turn(NF)
        res = exp.run(timeout=900, verify=False)
        log = res.host.log.splitlines()
        rec = {"step": name, "orders": orders, "gold_override": gold, "apply_error": err, "before": before, "gold_in_2h": gold_2h,
               "findings": [(k, f["code"], f["message"]) for k, f in w["findings"]], "hosted": res.host.hosted,
               "rejected": list(res.host.rejected_orders), "cheat": list(res.host.cheat_warnings),
               "log": [ln[:220] for ln in log if any(k in ln.lower() for k in ("unexplain", "invalid", "illegal", "income for asph"))][:12],
               "after": view(exp)}
        cheat = sum(c.get("gold", 0) for c in rec["cheat"])
        rec["price_from_cheat_line"] = cheat - (gold_2h - before["gold"]) if cheat else None
        out["months"].append(rec)
        RAW.write_text(json.dumps(allrec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== {name}: hosted {rec['hosted']} apply_error {err} rejected {rec['rejected']} cheat {rec['cheat']} -> price {rec['price_from_cheat_line']}", flush=True)
        print("   gold", before["gold"], "->2h", gold_2h, "->", rec["after"]["gold"], "| own", rec["after"]["own"], "| provinces", rec["after"]["provinces"])
        print("   findings:", rec["findings"])
        for cnr, q in before["quotes"].items():
            if isinstance(q, dict) and cnr in (o["cnr"] for o in orders):
                print("   CLI quote", cnr, [(o["order"], o["gold"]["amount"], o["gold"]["evidence"]) for o in q["options"] or []])
        for ln in rec["log"]:
            print("   log:", ln)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
