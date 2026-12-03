"""E81 oracle probe: level 9 (legendary) research.

The executable (6.40, research step at 0x14015abb0) reads a research queue entry of 10 or more as a SPELL id: the
month's points go to that spell's school and, when the school is at 8 (restricted level 9, not Construction), the
spell is learned and the school stays at 8. A plain school entry at 8 completes "level 9", pays the cost and learns
nothing (foxgame T83, Marignon's Evocation). This probe checks that on the host.

Base: ulm60 at turn 76 (MA Ulm, conj/alt/evo/const 8, ench/thau 6; the user's saved game, copied).
Research takes ~9 months for one level 9, so each month also writes the school's progress in the .2h close to the
cost (8100) to see whether the host takes it from there (month 1 tells).

  month 1   queue [748 Flames from the Sky (evo 9), 1076 Call Ancient Presence (conj 9)], evo progress 8090
  month 2   queue [1076, 750 Flame Storm (evo 9)], conj progress 8090  (a second legendary: how the list grows)
  month 3   queue [alteration], alt progress 8090                      (expect: points spent, no spell, alt 8)
  month 4   queue [1245 Lichcraft (ench 9)], ench at 6, progress near its cost (expect: ench 7, no spell)

    .venv/Scripts/python.exe tools/oracle/exp_e81_legendary.py

Result in tests/fixtures/oracle/raw/e81_legendary.json.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.model.game import GameState  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = Path(os.environ.get("E81_BASE") or Path(os.environ["APPDATA"]) / "Dominions6/savedgames/ulm60")
RAW = ROOT / "tests/fixtures/oracle/raw/e81_legendary.json"
NF = "mid_ulm"
KEYS = ("invalid", "illegal", "cd key", "unexplain", "research", "epic", "cheat")


def look(exp: Experiment) -> dict:
    gs = exp.state(NF)
    r = gs.research()
    leg = gs.doc.body.child("nation").child("research")
    return {"turn": gs.game_info()["turn"], "legendary_n": leg.get("legendary_n"),
            "legendary": [c.value for c in leg.child("legendary").children], "levels": r["levels"], "progress": r["progress"], "queue": r["queue"],
            "known": [s["id"] for s in r["known_spells"]],
            "messages": [m.get("text") for m in gs.messages() if m.get("kind") == "research"]}


def set_progress(exp: Experiment, school: str, value: int) -> None:
    p = exp.gdir / f"{NF}.2h"
    gs = GameState(doc=parse_document(p.read_bytes(), parse_body), path=p)
    gs.doc.body.child("nation").child("research").child(f"progress_{school}").value = value
    p.write_bytes(gs.doc.serialize(recompute_checksum=True))


def main() -> int:
    exp = Experiment("e81_legendary", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e81", nations=[NF])
    exp.setup()
    start = look(exp)
    out = {"base": str(BASE), "start": {k: v for k, v in start.items() if k != "known"}, "months": []}
    cost = {6: 2400, 7: 4400, 8: 8100}       # the exe's table at research difficulty 2
    plan = [("legendary_spells", [748, 1076], "evocation"),
            ("second_legendary", [1076, 750], "conjuration"),
            ("school_at_8", ["alteration"], "alteration"),
            ("legendary_below_8", [1245], "enchantment")]
    known = set(start["known"])
    for name, queue, school in plan:
        exp.synthesize(NF)
        before = look(exp)
        w = exp.orders(NF, [{"kind": "research_queue", "schools": queue}], validate=False)
        lvl = before["levels"][school]
        set_progress(exp, school, cost[lvl] - 10)
        exp.end_turn(NF)
        res = exp.run(timeout=1800, verify=False)
        log = res.host.log.splitlines()
        after = look(exp)
        new = sorted(set(after["known"]) - known)
        known = set(after["known"])
        rec = {"step": name, "queue": queue, "progress_written": {school: cost[lvl] - 10},
               "before": {k: v for k, v in before.items() if k != "known"}, "hosted": res.host.hosted,
               "rejected": list(res.host.rejected_orders), "cheat": list(res.host.cheat_warnings),
               "log": [ln[:240] for ln in log if any(k in ln.lower() for k in KEYS)][:60],
               "after": {k: v for k, v in after.items() if k != "known"}, "new_spells": new,
               "patches": [str(p)[:200] for p in w["patches"]]}
        out["months"].append(rec)
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== {name}: queue {queue} hosted {rec['hosted']} rejected {rec['rejected']} cheat {rec['cheat']}", flush=True)
        print("   levels  ", before["levels"], "->", after["levels"])
        print("   progress", before["progress"], "->", after["progress"])
        print("   queue after", after["queue"], "| new spells", new, "| legendary", after["legendary_n"], after["legendary"])
        for m in after["messages"]:
            print("   msg:", m)
        for ln in rec["log"][:20]:
            print("   log:", ln)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
