"""E52 oracle probe: does the host accept a changed shape written as the unit's monster number in the order file?

Base: corpus/scratch_save/_e48/e48_linnormr_plain (MA Ulm, turn 1, pretender #90 "Probe", a Linnormr 2803 whose
`shapechange` is 2802). Variants, one hosting each:

  control   nothing written
  swap      the pretender's unit record in the .2h gets type 2802 (hit points untouched)

Read back: the pretender's type and hit points in the next turn file, the host's `invalid` / `illegal` / cheat lines.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e52_shape.py [base cnr]

Result in tests/fixtures/oracle/raw/e52_shape.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

BASE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "corpus/scratch_save/_e48/e48_linnormr_plain"
CNR = int(sys.argv[2]) if len(sys.argv) > 2 else 90
RAW = ROOT / "tests/fixtures/oracle/raw/e52_shape.json"
KEYS = ("invalid", "illegal", "unexplain", "cd key", "shape")


def nation_file() -> str:
    return sorted(BASE.glob("*.trn"))[0].stem


def look(exp: Experiment, nf: str) -> dict:
    gs = exp.state(nf)
    c = next(c for c in gs.commanders(own_only=True) if c["cnr"] == CNR)
    u = c["unit"]
    return {"turn": gs.game_info()["turn"], "unit": u["id"], "type": u["type"], "hp": u["hp"], "location": u["location"],
            "afflictions": u["afflictions"], "magic": c.get("magic"), "order": c.get("order"), "raw": u.get("_unconfirmed")}


def main() -> int:
    nf = nation_file()
    out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in ("control", "swap"):
        exp = Experiment(f"e52_{name}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e52_{name}", nations=[nf])
        exp.setup()
        exp.synthesize(nf)
        before = look(exp, nf)
        other = int(float(STATIC.units[before["type"]["id"]].get("shapechange") or 0))
        if name == "swap":
            from dom_adapter.fileformat.document import parse_document
            from dom_adapter.fileformat.parsers import parse_body
            from dom_adapter.model.game import GameState
            p = exp.gdir / f"{nf}.2h"
            od = GameState(doc=parse_document(p.read_bytes(), parse_body), path=p)
            od.unit_record(before["unit"]).child("type").value = other
            p.write_bytes(od.doc.serialize(recompute_checksum=True))
        exp.end_turn(nf)
        res = exp.run(timeout=900, verify=False)
        log = res.host.log.splitlines()
        rec = {"base": str(BASE), "cnr": CNR, "other_shape": {"id": other, "name": STATIC.unit_name(other)}, "before": before,
               "after": look(exp, nf), "hosted": res.host.hosted, "rejected": list(res.host.rejected_orders),
               "cheat": list(res.host.cheat_warnings), "log": [ln[:220] for ln in log if any(k in ln.lower() for k in KEYS)][:30],
               "messages": [m.get("text") for m in exp.state(nf).messages() if m.get("kind") != "scouting"][:10]}
        out[f"{BASE.name}:{name}"] = rec
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== {name}: hosted {rec['hosted']} rejected {rec['rejected']} cheat {rec['cheat']} other shape {rec['other_shape']}", flush=True)
        print("   before:", before)
        print("   after: ", rec["after"])
        for ln in rec["log"]:
            print("   log:", ln)
        for m in rec["messages"]:
            print("   msg:", (m or "")[:160].replace("\n", " "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
