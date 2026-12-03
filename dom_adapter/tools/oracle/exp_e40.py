"""E40 oracle probe: multi-turn moves. Who picks the way, the client or the host?

Base: ea_diff_game turn 24 (corpus/snaps/ea_diff_game/t24_musp_multi), where the GUI wrote two multi-turn moves
for Muspelheim as order 1 with parameter = this month's stop, param2 = the destination, param3 = 0. Fresh files,
three months hosted, the later months with untouched `dom init` files. Each variant has its own commander; raw
writes are (order, parameter, param2, param3):

  A   #39  Chtogul, 64 troops, in 5      (1, 2, 23, 0)    the GUI's own order (control)
  A2  #93  Brynhild, alone, in 3         (1, 8, 4, 0)     the GUI's own order: 8 is two provinces from 3
  B   #32  Heidr, alone, in 3            (1, 12, 12, 0)   no stop given: parameter = the destination, 3 away
  B2  #54  Verdandi, alone, in 3         (1, 3, 12, 0)    parameter = the province she stands in
  B3  #62  Göthild, alone, in 3          (1, 12, 0, 0)    a plain move 3 provinces away
  C   #117 Gyda, alone, in 3             (1, 7, 12, 0)    first stop leads away from the destination
  D   #123 Brynhild, alone, in 3         (1, 9, 8, 1)     the van3 t07_03 form (waypoint flag 1)
  D2  #128 Hleida, alone, in 3           (1, 8, 0, 0)     a plain move two provinces away
  E   #129 Tir, alone, in 5              (1, 2, 10, 0)    from 2 the short ways to 10 cross rivers (2-10, 7-10)
  F   #44  Hrugner, scout hidden in 27   (2, 36, 43, 0)   sneak, three provinces
  G   #50  Gudrun, alone, in 5           (1, 2, 23, 0)    as A without troops: how far a month?
  H   #55  Hildur, alone, in 5           (1, 7, 23, 0)    first stop two provinces away on a long way

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e40.py [sneak]

Result in tests/fixtures/oracle/raw/e40_multi_turn_move.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

RAW = ROOT / "tests/fixtures/oracle/raw/e40_multi_turn_move.json"
EA = ROOT / "corpus/snaps/ea_diff_game/t24_musp_multi"
AR, MU = "early_arcoscephale", "early_muspelheim"
VARIANTS = {
    "A": (39, (1, 2, 23, 0)), "A2": (93, (1, 8, 4, 0)), "B": (32, (1, 12, 12, 0)), "B2": (54, (1, 3, 12, 0)),
    "B3": (62, (1, 12, 0, 0)), "C": (117, (1, 7, 12, 0)), "D": (123, (1, 9, 8, 1)), "D2": (128, (1, 8, 0, 0)),
    "E": (129, (1, 2, 10, 0)), "F": (44, (2, 36, 43, 0)), "G": (50, (1, 2, 23, 0)), "H": (55, (1, 7, 23, 0)),
}
# second run (`sneak`): Arcoscephale's scouts. Gyas and Castor stand in own 31, Sulpicius hides in independent 37.
SNEAK = {
    "F2": (42, (2, 31, 37, 0)),     # parameter = own province, destination two away (the B2 form)
    "F3": (64, (2, 30, 37, 1)),     # the waypoint form the CLI's `sneak --via` writes
    "F4": (51, (2, 30, 31, 0)),     # the GUI form towards an own province
}
MONTHS = 3


def raw_orders(exp: Experiment, nf: str, orders: dict[int, tuple[int, int, int, int]]) -> None:
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    from dom_adapter.model.game import GameState
    p = exp.gdir / f"{nf}.2h"
    od = GameState(doc=parse_document(p.read_bytes(), parse_body), path=p)
    for cnr, (code, parameter, param2, param3) in orders.items():
        c = od.commander_record(cnr)
        c.child("order").value = code
        for name, v in zip(("parameter", "param2", "param3", "param4", "param5"), (parameter, param2, param3, 0, 0)):
            c.child(name).value = v
    p.write_bytes(od.doc.serialize(recompute_checksum=True))


def look(exp: Experiment, nf: str, cnrs: list[int]) -> dict:
    gs = exp.state(nf)
    cs = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    out = {}
    for c in cnrs:
        x = cs.get(c)
        if x is None or not x["unit"]:
            out[c] = None
            continue
        o = x["order"]
        out[c] = {"province": x["unit"]["location"], "order": [o["code"], o["parameter"], o["param2"], o["param3"]]}
    return out


def main() -> int:
    sneak = "sneak" in sys.argv[1:]
    variants, nation, key = (SNEAK, AR, "sneak") if sneak else (VARIANTS, MU, "move")
    exp = Experiment(f"e40_{key}", base=EA, scratch_root=ROOT / f"corpus/scratch_save/_e40_{key}", nations=[AR, MU])
    exp.setup()
    cnrs = [c for c, _ in variants.values()]
    rec: dict = {"variants": {k: {"cnr": c, "written": list(o)} for k, (c, o) in variants.items()}, "months": []}
    out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    out[key] = rec
    for nf in (AR, MU):
        exp.synthesize(nf)
    rec["before"] = look(exp, nation, cnrs)
    raw_orders(exp, nation, {c: o for c, o in variants.values()})
    for month in range(MONTHS):
        if month:
            for nf in (AR, MU):
                exp.synthesize(nf)
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        log = res.host.log.splitlines()
        m = {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
             "cd_key": [ln for ln in log if "CD key" in ln],
             "log": [ln for ln in log if any(k in ln.lower() for k in ("invalid", "illegal"))][:40],
             "commanders": look(exp, nation, cnrs),
             "messages": [x["text"] for x in exp.state(nation).messages()
                          if any(k in (x.get("text") or "").lower() for k in ("river", "cross", "move", "battle", "march"))]}
        rec["months"].append(m)
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== month {month + 1}: hosted {m['hosted']}, turn {m['turn_after']}, cd_key {m['cd_key']}", flush=True)
        for ln in m["log"]:
            print("   ", ln)
        for k, (c, o) in variants.items():
            print(f"  {k:3s} #{c:<4d} wrote {o}  before {rec['before'][c]}  now {m['commanders'][c]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
