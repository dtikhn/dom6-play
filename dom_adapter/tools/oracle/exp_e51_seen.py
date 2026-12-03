"""E51 oracle probe, second part: is one nation's global enchantment in another nation's turn file?

Base: ea_diff_game at turn 25 (EA Arcoscephale and Muspelheim, both human; the user's saved game, copied).
Muspelheim's pretender Muspelstone (#122, Astral 4, in a laboratory) knows The Eyes of God (1181: Astral 5, 50 pearls);
the pool holds 16. Month 1: `empower 122 astral`; month 2: `cast 122 1181`. The pool is left as it was both times
(the host does not check the debit, E31), so the host's cheat line is expected. After each hosting: the enchantment
list of BOTH turn files.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e51_seen.py

Result in tests/fixtures/oracle/raw/e51_seen.json.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = Path(os.environ.get("E51_BASE") or Path(os.environ["APPDATA"]) / "Dominions6/savedgames/ea_diff_game")
RAW = ROOT / "tests/fixtures/oracle/raw/e51_seen.json"
AR, MU = "early_arcoscephale", "early_muspelheim"
MAGE, SPELL = 122, 1181


def look(exp: Experiment, nf: str) -> dict:
    gs = exp.state(nf)
    return {"turn": gs.game_info()["turn"], "enchantments": gs.enchantments(), "gems": gs.treasury()["gems"],
            "messages": [m.get("text") for m in gs.messages() if any(k in (m.get("text") or "").lower() for k in ("global", "eyes of god", "empower", "cheat"))]}


def main() -> int:
    exp = Experiment("e51_seen", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e51_seen", nations=[AR, MU])
    exp.setup()
    out = {"base": str(BASE), "months": []}
    for name, orders in (("empower", [{"kind": "empower", "cnr": MAGE, "path": "astral"}]),
                         ("cast", [{"kind": "cast_ritual", "cnr": MAGE, "spell": SPELL}])):
        for nf in (AR, MU):
            exp.synthesize(nf)
        w = exp.orders(MU, orders, gems_override="keep", validate=False)
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900, verify=False)
        log = res.host.log.splitlines()
        me = next((c for c in exp.state(MU).commanders(own_only=True) if c["cnr"] == MAGE), {})
        rec = {"step": name, "hosted": res.host.hosted, "rejected": list(res.host.rejected_orders), "cheat": list(res.host.cheat_warnings),
               "cd_key": [ln for ln in log if "CD key" in ln], "mage": me.get("magic"), "warnings": w["warnings"],
               "muspelheim": look(exp, MU), "arcoscephale": look(exp, AR)}
        out["months"].append(rec)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== {name}: hosted {rec['hosted']} rejected {rec['rejected']} cheat {rec['cheat']} cd {rec['cd_key']} mage {rec['mage']}", flush=True)
        for nf in ("muspelheim", "arcoscephale"):
            print(f"   {nf}: enchantments {rec[nf]['enchantments']}")
            for m in rec[nf]["messages"]:
                print("      msg:", m[:300].replace("\n", " "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
