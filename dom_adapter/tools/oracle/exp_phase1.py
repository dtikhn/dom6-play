"""Phase-1 oracle experiments (plans/4. 2026-11-08. Constraints module.md: X1a, X1c, X2, X3, X4, X6, X8) on van3 turn 21.

Every host starts from the same base: the turn-21 snapshot (corpus/snaps/van3/t21_00_opened) dropped onto a
copy of corpus/vanilla_save/van3 in corpus/scratch_save/van3. Ind's recruitment queue is cleared first (the
treasury kept) so recruit purchases do not blur the gold; Pythium's stale order file is synthesized and ended.

    .venv/Scripts/python.exe tools/oracle/exp_phase1.py [host ...]       # default: all hosts
    hosts: control rejects costs recruits unrecruit gems prophet

Results are printed and saved to tests/fixtures/oracle/raw/<host>.json (rejections, cheat lines, treasury and
gem deltas per nation, buildings that changed, units per province, commanders' state after hosting).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
# Run against a private copy of the install when DOM6_EXE points to one: the exe writes log.txt next to
# itself, so experiments then never collide with the player's own games on the same machine.
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

SNAP = ROOT / "corpus/snaps/van3/t21_00_opened"
SRC = ROOT / "corpus/vanilla_save/van3"
SCRATCH = ROOT / "corpus/scratch_save"
RAW = ROOT / "tests/fixtures/oracle/raw"
IND, PYT = "mid_ind", "mid_pythium"

# Ind at turn 21: 35 capital (Fortified City, temple, lab); 33 no fort, temple, lab; 32 nothing; 53 nothing;
# 40 Palisades (besieged), temple, no lab; 18 fort under construction, lab bit. Commanders: 72/101/117 AMS in 35,
# 213 AMS in 32, 106 AMS in 53, 92 Aviklava (prophet) in 32, 84/100 Bishop Vicomte and 151 Bishop General in 33,
# 105 Cannibal Shaman Chief in 40, 202 the pretender in 35.
HOSTS = {
    "control": {IND: []},
    # orders our rules call illegal, without any gold override (the writer deducts what it would)
    "rejects_magic": {IND: [
        {"kind": "research", "cnr": 213},                                           # no lab (32)
        {"kind": "cast_ritual", "cnr": 106, "spell": 643, "province": 7, "gems": 2},  # no lab (53)
        {"kind": "forge", "cnr": 92, "item": 7},                                    # no lab (32)
        {"kind": "research", "cnr": 151},                                           # lab, but no magic path
        {"kind": "research", "cnr": 105},                                           # no lab, besieged palisades
        {"kind": "cast_ritual", "cnr": 84, "spell": 643, "province": 7, "gems": 2},   # lab, no astral path
        {"kind": "become_prophet", "cnr": 202},                                     # the pretender; a prophet exists
        {"kind": "become_prophet", "cnr": 100},                                     # a prophet exists
    ]},
    "rejects_lab": {IND: [{"kind": "build_lab", "cnr": 72}]},                       # the capital has a lab (600 deducted)
    "rejects_temple_fort": {IND: [{"kind": "build_temple", "cnr": 117},             # the capital has a temple (300)
                                  {"kind": "build_fort", "cnr": 101}]},            # Fortified City: Ind's cap
    # prices: the treasury is set so the host's charge shows as a cheat line well under the abort threshold
    "fort_price": {IND: [{"kind": "build_fort", "cnr": 106}], "gold": 176},       # 53: Palisades; cheat = price - 500
    "lab_bit": {IND: [{"kind": "build_lab", "cnr": 213}]},                          # 32 gets a lab: the bit appears?
    "forge_s1": {IND: [{"kind": "forge", "cnr": 72, "item": 7}], "gems_keep": True},    # Enchanted Pike S1
    "forge_e1": {IND: [{"kind": "forge", "cnr": 117, "item": 4}], "gems_keep": True},   # Blacksteel Sword E1
    "forge_e2": {IND: [{"kind": "forge", "cnr": 117, "item": 28}], "gems_keep": True},  # Star of Heroes E2
    "csc_legal": {IND: [{"kind": "recruit", "province": 53, "unit": 3297, "count": 1}]},  # no-fort commander, no fort
    "recruits": {IND: [
        {"kind": "recruit", "province": 33, "unit": 3281, "count": 1},              # Baculite: capital only
        {"kind": "recruit", "province": 32, "unit": 3284, "count": 1},              # Abbot Sage: forts
        {"kind": "recruit", "province": 35, "unit": 3290, "count": 1},              # Bishop Vicomte: non-fort only
        {"kind": "recruit", "province": 35, "unit": 3280, "count": 5},              # Mirror Guard: max 3/month
        {"kind": "recruit", "province": 53, "unit": 3297, "count": 1},              # Cannibal Shaman Chief: legal control
    ], PYT: [
        {"kind": "recruit", "province": 34, "unit": 51, "count": 2},                # capital site recruit: legal
        {"kind": "recruit", "province": 34, "unit": 3281, "count": 1},              # Ind's Baculite: not Pythium's
    ]},
    "unrecruit": {"unrecruit_only": True},
    "gems": {IND: [
        {"kind": "gems", "cnr": 117, "path": "fire", "amount": 2},                  # in the capital's lab: legal
        {"kind": "gems", "cnr": 213, "path": "fire", "amount": 3},                  # 32 has no lab
        {"kind": "give_gems", "cnr": 117, "path": "fire", "amount": 1, "to": 213},   # 35 -> 32: different provinces
        {"kind": "equip", "cnr": 213, "item": 143},                                 # lab item to a commander in 32
    ]},
    "prophet": {PYT: [
        {"kind": "become_prophet", "cnr": 113},
        {"kind": "become_prophet", "cnr": 199},
    ]},
}


def commanders_after(exp: Experiment, nf: str) -> dict:
    gs = exp.state(nf)
    return {c["cnr"]: {"name": c["name"], "prov": c["unit"]["location"] if c["unit"] else None, "order": c["order"]["name"],
                       "param": c["order"]["parameter"], "gems": c["gems"], "items": {k: v["id"] for k, v in c["items"].items()},
                       "prophet": bool(c["unit"] and c["unit"]["prophet"]), "magic": c.get("magic")} for c in gs.commanders(own_only=True)}


def run(host: str) -> dict:
    spec = HOSTS[host]
    exp = Experiment(f"p1_{host}", base=SRC, scratch_root=SCRATCH, nations=[IND, PYT])
    gdir = exp.setup(extra=SNAP)
    exp.synthesize(PYT)
    if spec.get("unrecruit_only"):
        # X3b: remove the Bishop Vicomte queued on an earlier turn in 33, with the writer's refund (+160)
        r = exp.orders(IND, [{"kind": "unrecruit", "province": 33, "unit": 3290, "count": 1}], validate=False)
    else:
        exp.clear_queues(IND)
        gold = spec.get("gold", "keep" if spec.get("keep") else None)
        gems = "keep" if spec.get("keep") or spec.get("gems_keep") else None
        r = exp.orders(IND, spec.get(IND, []), validate=True, gold_override=gold, gems_override=gems)             if spec.get(IND) else {"findings": [], "warnings": []}
    if spec.get(PYT):
        exp.orders(PYT, spec[PYT], validate=True)
    exp.end_turn(IND)
    exp.end_turn(PYT)
    before_units = {nf: exp.units_by_province(nf) for nf in (IND, PYT)}
    res = exp.run(timeout=900)
    out = {"host": host, "orders": {nf: spec.get(nf, []) for nf in (IND, PYT)}, "keep": bool(spec.get("keep")),
           "findings": r.get("findings"), "writer_warnings": r.get("warnings"), "hosted": res.host.hosted, "ok": res.ok,
           "turn_after": res.host.turn_after, "rejected_orders": res.host.rejected_orders, "illegal_moves": res.host.illegal_moves,
           "cheat_warnings": res.host.cheat_warnings, "nations": res.nations,
           "units_before": {nf: {str(k): v for k, v in d.items()} for nf, d in before_units.items()},
           "units_after": {nf: {str(k): v for k, v in exp.units_by_province(nf).items()} for nf in (IND, PYT)},
           "commanders_after": {nf: commanders_after(exp, nf) for nf in (IND, PYT)},
           "provinces_after": {str(p["id"]): {"fort": p["fort_type"], "temple": p["temple"], "lab": p["lab"], "uc": p["under_construction"],
                                              "queue": [e["unit"]["name"] for e in p["recruitment"]["units"] + p["recruitment"]["commanders"]]}
                               for p in exp.state(IND).provinces() if p["owner"]["id"] in (67, 56)},
           "log_lines": [ln for ln in res.host.log.splitlines() if any(k in ln for k in ("invalid", "unexplainable", "illegal", "prophet", "Prophet"))]}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{host}.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    hosts = argv or list(HOSTS)
    for h in hosts:
        out = run(h)
        print(f"===== {h}: hosted={out['hosted']} turn_after={out['turn_after']}")
        for f in out["findings"] or []:
            print("  validator:", f)
        for x in out["rejected_orders"]:
            print("  REJECTED:", x)
        for x in out["cheat_warnings"]:
            print("  CHEAT:", x)
        for nf, n in out["nations"].items():
            print(f"  {nf}: gold {n.get('gold_before')} -> {n.get('gold_after')} gems {n.get('gems_delta')} dropped {n.get('dropped_recruits')}")
            for b in n.get("buildings_changed") or []:
                print("    building:", b)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
