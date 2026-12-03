"""E51 oracle probe: a global enchantment cast through the CLI's own ritual order.

Base: ulm60 at turn 76 (MA Ulm, the only human; the user's saved game, copied). The pretender Odin (#173) stands in
the capital's laboratory with Nature 4; Ulm knows Mother Oak (846: Nature 5, 50 nature gems) and holds 130.

  month 1   `empower 173 nature` (4 -> 5, 75 gems by the rule)
  month 2   `cast 173 846`, no province, the listed 50 gems
  month 3   the same cast again while the enchantment is up (gems not debited when the pool is short)

After each hosting: Odin's paths and order, the gem pool, the turn file's enchantment list (raw fields too), the
messages, and the host log's lines about the order.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e51_global.py

Result in tests/fixtures/oracle/raw/e51_global.json.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = Path(os.environ.get("E51_BASE") or Path(os.environ["APPDATA"]) / "Dominions6/savedgames/ulm60")
RAW = ROOT / "tests/fixtures/oracle/raw/e51_global.json"
NF = "mid_ulm"
MAGE, SPELL = 173, 846
KEYS = ("invalid", "illegal", "cd key", "unexplain", "mother oak", "global", "ench", "odin", "ritual", "castspell", "cast ")


def look(exp: Experiment) -> dict:
    gs = exp.state(NF)
    me = next((c for c in gs.commanders(own_only=True) if c["cnr"] == MAGE), None)
    raw = []
    try:
        from dom_adapter.model.turnlog import _section
        sec = _section(gs, "enchantments")
        for e in (sec.records("enchantment") if sec is not None else []):
            raw.append({c.name: c.value if not isinstance(c.value, (bytes, bytearray)) else c.value.hex() for c in e.children})
    except Exception as ex:  # noqa: BLE001 - the raw view is a bonus
        raw = [f"raw view failed: {ex!r}"]
    return {"turn": gs.game_info()["turn"], "mage": me and {"magic": me.get("magic"), "order": me.get("order"), "ritual": me.get("ritual"),
                                                             "location": me.get("location")},
            "gems": gs.treasury()["gems"], "enchantments": gs.enchantments(), "enchantments_raw": raw,
            "messages": [m.get("text") for m in gs.messages() if m.get("kind") != "scouting"]}


def main() -> int:
    exp = Experiment("e51_global", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e51", nations=[NF])
    exp.setup()
    out = {"base": str(BASE), "start": look(exp), "months": []}
    plan = [("empower", [{"kind": "empower", "cnr": MAGE, "path": "nature"}]),
            ("cast", [{"kind": "cast_ritual", "cnr": MAGE, "spell": SPELL}]),
            ("recast", [{"kind": "cast_ritual", "cnr": MAGE, "spell": SPELL}])]
    for name, orders in plan:
        exp.synthesize(NF)
        before = look(exp)
        try:
            w = exp.orders(NF, orders)
            how = "debited"
        except Exception as ex:  # noqa: BLE001 - pool too short: write anyway and keep the pool
            w = exp.orders(NF, orders, gems_override="keep", validate=False)
            how = f"pool kept ({ex})"
        written = exp.orders_state(NF)
        rec_c = written.commander_record(MAGE)
        fields = {c.name: c.value for c in rec_c.children if c.name in ("order", "parameter", "param2", "param3", "param4", "param5")}
        exp.end_turn(NF)
        res = exp.run(timeout=1800, verify=False)
        log = res.host.log.splitlines()
        rec = {"step": name, "orders": orders, "write": how, "findings": w["findings"], "warnings": w["warnings"],
               "patches": [str(p)[:300] for p in w["patches"]], "written_order": fields,
               "gems_in_2h": written.treasury()["gems"], "before": before,
               "hosted": res.host.hosted, "rejected": list(res.host.rejected_orders), "cheat": list(res.host.cheat_warnings),
               "log": [ln[:240] for ln in log if any(k in ln.lower() for k in KEYS)][:60], "after": look(exp)}
        out["months"].append(rec)
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        a = rec["after"]
        print(f"== {name}: hosted {rec['hosted']} write {how} order {fields} rejected {rec['rejected']} cheat {rec['cheat']}", flush=True)
        print("   findings:", rec["findings"], "| warnings:", rec["warnings"])
        print("   mage:", a["mage"])
        print("   nature gems:", before["gems"].get("nature"), "->", rec["gems_in_2h"].get("nature"), "->", a["gems"].get("nature"))
        print("   enchantments:", a["enchantments"], "| raw:", a["enchantments_raw"])
        for ln in rec["log"][:25]:
            print("   log:", ln)
        for m in a["messages"][:40]:
            print("   msg:", (m or "")[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
