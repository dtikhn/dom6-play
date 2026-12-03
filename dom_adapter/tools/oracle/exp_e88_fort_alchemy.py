"""E88: what the host charges for a fort upgrade and a new fort, and whether the writer's alchemy matches the host.

foxgame T60, a proclamation to every player: "Marignon had an unexplainable increase of wealth (gold -600, gems 2,
items 0) this turn. This could be caused by cheating." Marignon's T59 orders had `build_fort` upgrading the Castle
(fort type 2) at 15, which the writer priced at 600 by the tier table (COST_DEFAULT, not measured), and alchemy of
air 8, glamour 8, water 4, nature 2, blood 4 (2 gems -> 1 astral pearl each).

Base ea_diff_game t23. One hosting each; the host's cheat line (`unexplainable increase of wealth`) is read back:

  control  no orders
  up31     Arcoscephale's #25 upgrades the fort at 31 (fort type 3); treasury kept, so the line shows the host's charge
  new16    #36 builds a fort at 16 (none there); treasury kept
  alch     alchemy air 8, glamour 8, water 4, nature 2 written as the writer does it (pools edited)

    .venv/Scripts/python.exe tools/oracle/exp_e88_fort_alchemy.py [variant ...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
AR, MU = "early_arcoscephale", "early_muspelheim"
RAW = ROOT / "tests/fixtures/oracle/raw/e88_fort_alchemy.json"
VARIANTS = {
    "control": ([], None),
    "up31": ([{"kind": "build_fort", "cnr": 25}], "keep"),
    "new16": ([{"kind": "build_fort", "cnr": 36}], "keep"),
    "alch": ([{"kind": "alchemy", "path": "air", "amount": 8}, {"kind": "alchemy", "path": "glamour", "amount": 8},
              {"kind": "alchemy", "path": "water", "amount": 4}, {"kind": "alchemy", "path": "nature", "amount": 2}], None),
}


def main() -> int:
    names = sys.argv[1:] or list(VARIANTS)
    rec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        orders, gold = VARIANTS[name]
        exp = Experiment(f"e88_{name}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e88_{name}", nations=[AR, MU])
        exp.setup()
        for nf in (AR, MU):
            exp.synthesize(nf)
        before = exp.orders_state(AR).treasury()
        w = exp.orders(AR, orders, gold_override=gold, validate=False) if orders else {}
        written = exp.orders_state(AR).treasury()
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        after = exp.state(AR)
        p = {x["id"]: x for x in after.provinces()}
        r = {"orders": orders, "gold_override": gold, "writer_warnings": (w or {}).get("warnings"),
             "before": {"gold": before["gold"], "gems": before["gems"]}, "written": {"gold": written["gold"], "gems": written["gems"]},
             "after": {"gold": after.treasury()["gold"], "gems": after.treasury()["gems"],
                       "forts": {k: (p[k]["fort_type"], p[k].get("under_construction")) for k in (16, 31)}},
             "cheat": res.host.cheat_warnings, "rejected": res.host.rejected_orders}
        rec[name] = r
        RAW.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(name, "| written gold", written["gold"], "gems", written["gems"], "| cheat", res.host.cheat_warnings,
              "| forts", r["after"]["forts"], "| rejected", res.host.rejected_orders, "| warn", [x.get("code") for x in r["writer_warnings"] or []], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
