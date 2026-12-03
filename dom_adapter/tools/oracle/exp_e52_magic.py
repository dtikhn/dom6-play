"""E52 oracle probe, second part: does a dragon shape count as a lower magic level in play?

Base: test_asph at turn 1 (MA Asphodel, the tool-built Carrion Wyrm: Carrion Dragon 1026 / Carrion Lord 1027, Death 5
Nature 5 in the file, standing in the capital's laboratory as the Carrion Lord). The dragon's unit data has
magicboostALL -2, magicboostD +1, magicboostN +1. Empowering costs 15 x the new level and the host prints what an
undebited empowerment was worth ("unexplainable increase of wealth (gems N)", E31), so the price tells the level the
game counts from: 90 from Death 5, 75 from Death 4.

  lord     empower death as the Carrion Lord, pool untouched
  dragon   month 1: change shape (the unit's monster number); month 2: empower death as the dragon, pool untouched

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e52_magic.py

Result in tests/fixtures/oracle/raw/e52_magic.json.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = Path(os.environ.get("E52_BASE") or Path(os.environ["APPDATA"]) / "Dominions6/savedgames/test_asph")
RAW = ROOT / "tests/fixtures/oracle/raw/e52_magic.json"
NF = "mid_asphodel"
PATH = sys.argv[1] if len(sys.argv) > 1 else "death"


def god(exp: Experiment) -> dict:
    gs = exp.state(NF)
    c = next(c for c in gs.commanders(own_only=True) if (c.get("unit") or {}).get("pretender"))
    return {"turn": gs.game_info()["turn"], "cnr": c["cnr"], "type": c["unit"]["type"], "hp": c["unit"]["hp"], "magic": c.get("magic"),
            "location": c["unit"]["location"], "gems": gs.treasury()["gems"]}


def host(exp: Experiment, orders: list[dict]) -> dict:
    exp.synthesize(NF)
    before = god(exp)
    w = exp.orders(NF, orders, gems_override="keep", validate=False) if orders else {"warnings": []}
    exp.end_turn(NF)
    res = exp.run(timeout=900, verify=False)
    log = res.host.log.splitlines()
    return {"orders": orders, "before": before, "after": god(exp), "hosted": res.host.hosted, "rejected": list(res.host.rejected_orders),
            "cheat": list(res.host.cheat_warnings), "log": [ln[:200] for ln in log if "unexplain" in ln.lower() or "invalid" in ln.lower()],
            "messages": [m.get("text") for m in exp.state(NF).messages() if "empower" in (m.get("text") or "").lower()]}


def main() -> int:
    out = {}
    exp = Experiment("e52_magic_lord", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e52_magic_lord", nations=[NF])
    exp.setup()
    cnr = god(exp)["cnr"]
    out["lord"] = [host(exp, [{"kind": "empower", "cnr": cnr, "path": PATH}])]
    exp = Experiment("e52_magic_dragon", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e52_magic_dragon", nations=[NF])
    exp.setup()
    out["dragon"] = [host(exp, [{"kind": "change_shape", "cnr": cnr}]), host(exp, [{"kind": "empower", "cnr": cnr, "path": PATH}])]
    RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    for name, months in out.items():
        for m in months:
            print(f"== {name}: {[o['kind'] for o in m['orders']]} hosted {m['hosted']} rejected {m['rejected']} cheat {m['cheat']}")
            print("   before:", m["before"]["type"], m["before"]["magic"], "| after:", m["after"]["type"], m["after"]["magic"], "hp", m["after"]["hp"], m["messages"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
