"""E27 oracle probe (plans/9. 2026-11-10. cc35 CLI fixes.md, step D4): why the host drops some queued commanders.

cc35 turn 28 (both seats' clean order files, `runs/cc35/turns/t028`), hosted once on a scratch copy with a private
install copy (DOM6_EXE). Every queue is cleared first; then, each variant in its own province:

  (a) Attendant of the Dead (mage, Rec 2) at Agartha's 8: Palisades, no lab
  (b) Attendant of the Dead at Agartha's 61: Palisades with a lab
  (c) Gate Lord (no magic, Rec 2) at Agartha's 12: Palisades, no lab           -> "lab" or "mage without a lab"?
  (d) Spirit Master (mage, Rec 2) at T'ien Ch'i's 40 (Palisades, lab) and 42 (Palisades, no lab)
  (f) build_fort at 61 (Palisades -> Fortress): started? charged 600?
  (g) claim_throne by a non-claimant in a province without a throne
  (h) a two-hop sneak

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e27.py

Result in tests/fixtures/oracle/raw/e27_commanders.json.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

RUN = ROOT.parent / "dom_agent/runs/cc35/turns/t028"
SRC = ROOT / "corpus/scratch_save/_e27src/cc35"
SCRATCH = ROOT / "corpus/scratch_save"
RAW = ROOT / "tests/fixtures/oracle/raw"
AG, TC = "late_agartha", "late_tienchi"
ATTENDANT, GATE_LORD, SPIRIT_MASTER = 1442, 1446, 1710
WATCH_PROVS = {AG: [8, 61, 12, 50], TC: [40, 42]}


def base() -> None:
    """A game folder named after the game (cc35) with the clean order files of turn 28."""
    if SRC.exists():
        shutil.rmtree(SRC)
    SRC.mkdir(parents=True)
    for f in RUN.iterdir():
        if f.suffix in (".trn", ".map") or f.name == "ftherlnd":
            shutil.copy(f, SRC / f.name)
    for nf in (AG, TC):
        shutil.copy(RUN / f"{nf}.2h.orig", SRC / f"{nf}.2h")


def queues(exp: Experiment, nf: str, after: bool) -> dict:
    gs = exp.state(nf) if after else exp.orders_state(nf)
    out = {}
    for p in gs.provinces():
        if p["id"] in WATCH_PROVS[nf]:
            out[p["id"]] = {"commanders": [c["unit"]["name"] for c in p["recruitment"]["commanders"]],
                            "fort_type": p["fort_type"], "under_construction": p.get("under_construction"),
                            "lab": p["lab"], "temple": p["temple"],
                            "commander_points": p.get("commander_points")}
    return out


def pick_sneak(exp: Experiment, nf: str) -> dict | None:
    """A stealthy own commander and a two-hop route through open borders."""
    from dom_adapter.constraints import Context
    from dom_adapter.staticdata.loader import STATIC
    gs = exp.state(nf)
    ctx = Context(gs, exp.orders_state(nf))
    for c in gs.commanders(own_only=True):
        u = c["unit"] or {}
        row = STATIC.units.get((u.get("type") or {}).get("id")) or {}
        loc = u.get("location")
        if row.get("stealthy") in (None, "", "0") or loc is None or loc < 0:
            continue
        a = u["location"]
        for v in ctx.neighbours(a):
            for e in ctx.neighbours(v):
                if e in (a, v):
                    continue
                return {"kind": "sneak", "cnr": c["cnr"], "province": e, "via": v, "_from": a}
    return None


def main() -> int:
    base()
    exp = Experiment("e27_commanders", base=SRC, scratch_root=SCRATCH, nations=[AG, TC])
    exp.setup()
    exp.clear_queues(AG)
    exp.clear_queues(TC)
    ag_gs = exp.state(AG)
    at61 = next(c["cnr"] for c in ag_gs.commanders(own_only=True) if c["unit"] and c["unit"]["location"] == 61)
    at50 = next(c["cnr"] for c in ag_gs.commanders(own_only=True)
                if c["unit"] and c["unit"]["location"] == 50 and not c["unit"].get("pretender") and not (c["magic"].get("holy") or 0) >= 3)
    sneak = pick_sneak(exp, AG) or pick_sneak(exp, TC)
    ag_orders = [{"kind": "recruit", "province": 8, "unit": ATTENDANT, "count": 1},
                 {"kind": "recruit", "province": 61, "unit": ATTENDANT, "count": 1},
                 {"kind": "recruit", "province": 12, "unit": GATE_LORD, "count": 1},
                 {"kind": "build_fort", "cnr": at61},
                 {"kind": "claim_throne", "cnr": at50}]
    tc_orders = [{"kind": "recruit", "province": 40, "unit": SPIRIT_MASTER, "count": 1},
                 {"kind": "recruit", "province": 42, "unit": SPIRIT_MASTER, "count": 1}]
    sneak_nf, sneak_from = None, None
    if sneak:
        sneak_from = sneak.pop("_from")
        sneak_nf = AG if any(c["cnr"] == sneak["cnr"] for c in ag_gs.commanders(own_only=True)) else TC
        (ag_orders if sneak_nf == AG else tc_orders).append(sneak)
    gold_before = {nf: exp.orders_state(nf).treasury()["gold"] for nf in (AG, TC)}
    r_ag = exp.orders(AG, ag_orders, validate=True)
    r_tc = exp.orders(TC, tc_orders, validate=True)
    before = {nf: queues(exp, nf, after=False) for nf in (AG, TC)}
    exp.end_turn(AG)
    exp.end_turn(TC)
    res = exp.run(timeout=900)
    after = {nf: queues(exp, nf, after=True) for nf in (AG, TC)}
    sneak_after = None
    if sneak:
        gs = exp.state(sneak_nf)
        c = next((c for c in gs.commanders(own_only=True) if c["cnr"] == sneak["cnr"]), None)
        sneak_after = {"from": sneak_from, "via": sneak["via"], "to": sneak["province"],
                       "now": (c["unit"] or {}).get("location") if c else None,
                       "order_now": c["order"] if c else None}
    new_cmdrs = {}
    for nf in (AG, TC):
        gs = exp.state(nf)
        new_cmdrs[nf] = [{"cnr": c["cnr"], "type": c["unit"]["type"]["name"], "prov": c["unit"]["location"]}
                         for c in gs.commanders(own_only=True) if c["unit"]
                         and c["unit"]["type"]["id"] in (ATTENDANT, GATE_LORD, SPIRIT_MASTER)]
    log = res.host.log
    out = {"orders": {AG: ag_orders, TC: tc_orders},
           "findings": {AG: r_ag.get("findings"), TC: r_tc.get("findings")},
           "gold_before": gold_before, "hosted": res.host.hosted, "turn_after": res.host.turn_after,
           "rejected": res.host.rejected_orders, "illegal_recruits": res.host.illegal_recruits,
           "cheat": res.host.cheat_warnings, "queues_before": before, "queues_after": after,
           "commanders_of_probed_types_after": new_cmdrs, "sneak": sneak_after,
           "nations": {nf: {k: v for k, v in d.items() if k in ("gold_before", "gold_after", "gold_delta", "dropped_recruits",
                                                                  "buildings_changed")}
                       for nf, d in res.nations.items()},
           "log_lines": [ln for ln in log.splitlines()
                         if any(k in ln.lower() for k in ("illegal", "invalid", "claim", "throne", "fort", "sneak", "que "))][:150]}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "e27_commanders.json").write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"hosted={out['hosted']} turn_after={out['turn_after']}")
    print("rejected:", out["rejected"])
    print("illegal recruits:", out["illegal_recruits"])
    print("cheat:", out["cheat"])
    print("queues before:", json.dumps(before, default=str))
    print("queues after: ", json.dumps(after, default=str))
    print("new commanders:", new_cmdrs)
    print("sneak:", sneak_after)
    for ln in out["log_lines"][:40]:
        print("  log:", ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
