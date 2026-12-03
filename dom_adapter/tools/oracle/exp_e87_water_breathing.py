"""E87: Gift of Water Breathing at the host: do two gift items add up, and is a move over capacity dropped whole?

foxgame (Ulm T90-T91, Marignon T86-T87): commanders whose `show commander` read "water breathing 255 of 300" with two
Manuals never moved; the CLI adds the items' gifts, and its MOVE_INTO_SEA warning said "units beyond the gift stay
behind".

Base: ea_diff_game t23 (t23_08_live_all). Arcoscephale's Stentor (#53, Myrmidon Champion, size 3) at 44 leads 40
Cardaces (size 3: 120 size points); 40 Dark Blue Sea (independent) is next to 44. Items are written into his
commander record in the turn file and in ftherlnd (found by its bytes, as E84). One hosting each, #53 ordered into 40:

  pills1   one Pills of Water Breathing (351, 75 points): 120 needed
  manual1  one Manual of Water Breathing (364, 150 points): fits
  pills2   two Pills (75 + 75): fits only if the gifts add up

Read back: where #53 and the Cardaces are after the hosting, battles in 40, host log lines about the move.

    .venv/Scripts/python.exe tools/oracle/exp_e87_water_breathing.py [variant ...]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from exp_e40 import raw_orders  # noqa: E402

BASE = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
AR, MU = "early_arcoscephale", "early_muspelheim"
RAW = ROOT / "tests/fixtures/oracle/raw/e87_water_breathing.json"
CNR, HOME, SEA = 53, 44, 40
PILLS, MANUAL = 351, 364
VARIANTS = {"pills1": [PILLS], "manual1": [MANUAL], "pills2": [PILLS, PILLS]}
SLOTS = ("item_misc1", "item_misc2", "item_misc3")


def give_items(exp: Experiment, items: list[int]) -> None:
    tp = exp.gdir / f"{AR}.trn"
    doc = parse_document(tp.read_bytes(), parse_body)
    rec = doc.body.child("commanders").record("commander", CNR)
    old = rec.encode()
    for slot, item in zip(SLOTS, items):
        rec.child(slot).value = item
    new = rec.encode()
    tp.write_bytes(doc.serialize(recompute_checksum=True))
    fp = exp.gdir / "ftherlnd"
    data = fp.read_bytes()
    if data.count(old) != 1:
        raise RuntimeError(f"commander {CNR}: {data.count(old)} copies of its record in ftherlnd")
    fp.write_bytes(data.replace(old, new))


def where(exp: Experiment) -> dict:
    gs = exp.state(AR)
    c = next((c for c in gs.commanders(own_only=True) if c["cnr"] == CNR), None)
    units = Counter(u["location"] for u in gs.units() if u["nation"] == gs.nation and u["type"]["id"] == 199)
    return {"turn": gs.turn, "commander": c["unit"]["location"] if c and c["unit"] else None,
            "items": list((c or {}).get("items", {}).values()), "cardaces_by_province": dict(units),
            "battles": [{"p": (b.get("province") or {}).get("id"), "kind": b.get("kind")} for b in gs.battles(setup=False)]}


def main() -> int:
    names = sys.argv[1:] or list(VARIANTS)
    rec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        exp = Experiment(f"e87_{name}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e87_{name}", nations=[AR, MU])
        exp.setup()
        give_items(exp, VARIANTS[name])
        for nf in (AR, MU):
            exp.synthesize(nf)
        before = where(exp)
        raw_orders(exp, AR, {CNR: (1, SEA, 0, 0)})
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        log = [ln for ln in res.host.log.splitlines()
               if any(k in ln.lower() for k in ("illegal", "invalid", "move order", "lnr 40", "water", "drown"))
               and "savepath" not in ln][:30]
        r = {"items": VARIANTS[name], "before": before, "after": where(exp), "hosted": res.host.hosted, "log": log}
        rec[name] = r
        RAW.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(name, "before", before["commander"], before["cardaces_by_province"], before["items"], "| after",
              r["after"]["commander"], r["after"]["cardaces_by_province"], r["after"]["battles"], "| log", log[:6], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
