"""Measure which independent units each population type recruits, from dom_agent runs (RE_LOG E29).

For every `recruit` in a seat's ledger whose unit is not one of the nation's own recruits, the province's population
type is read from that turn's file; the unit counts as accepted when the next turn file has more units of that type
in the province than this one. Writes `constraints/data/measured/poptypes.json` (merged with what is there).

    python tools/measure_poptypes.py ../dom_agent/runs/ai40 ../dom_agent/runs/cc20 ../dom_agent/runs/cc35 [--write]
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from collections import Counter
from pathlib import Path

from dom_adapter.constraints.knowledge import recruitment
from dom_adapter.model.game import load_game
from dom_adapter.staticdata.loader import STATIC

OUT = Path(__file__).resolve().parents[1] / "src" / "dom_adapter" / "constraints" / "data" / "measured" / "poptypes.json"


def _load(p: Path):
    with contextlib.redirect_stderr(io.StringIO()):
        return load_game(p)


def _count(gs, pid: int, uid: int) -> int:
    return sum(1 for u in gs.units() if u["nation"] == gs.nation and u["location"] == pid and u["type"]["id"] == uid)


def measure(run: Path) -> list[dict]:
    out = []
    for seat in sorted(d.name for d in run.iterdir() if d.is_dir() and (d / "t001").exists()):
        for tdir in sorted((run / seat).glob("t[0-9][0-9][0-9]")):
            n = int(tdir.name[1:])
            trn, nxt, led = run / "turns" / tdir.name / f"{seat}.trn", run / "turns" / f"t{n + 1:03d}" / f"{seat}.trn", tdir / "orders.json"
            if not (trn.exists() and nxt.exists() and led.exists()):
                continue
            recs = [o for o in json.loads(led.read_text(encoding="utf-8")).get("orders", []) if o.get("kind") == "recruit"]
            gs = None
            for o in recs:
                uid, pid = int(o["unit"]), int(o["province"])
                if gs is None:
                    gs = _load(trn)
                    after = _load(nxt)
                    provs = {p["id"]: p for p in gs.provinces()}
                if recruitment.for_unit(gs.nation, uid).places or uid in recruitment.national_units(gs.nation):
                    continue
                p = provs.get(pid)
                if p is None or p["owner"]["id"] != gs.nation:
                    continue
                pt = (p.get("population_type") or {}).get("id")
                arrived = _count(after, pid, uid) > _count(gs, pid, uid)
                out.append({"run": run.name, "seat": seat, "turn": n, "province": pid, "poptype": pt, "unit": uid,
                            "arrived": arrived})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    obs = [o for r in a.runs for o in measure(r)]
    tally = Counter((o["poptype"], o["unit"], o["arrived"]) for o in obs)
    for (pt, uid, ok), c in sorted(tally.items()):
        print(f"poptype {pt} ({(STATIC.poptypes.get(pt) or {}).get('name')}): unit {uid} {STATIC.unit_name(uid)}: "
              f"{'arrived' if ok else 'not seen'} x{c}")
    if a.write:
        data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
        data["_doc"] = ("Independent units a population type was seen recruiting: a recruit that arrived the next turn. "
                        "key poptype:<id>:unit:<id>; measured by tools/measure_poptypes.py over dom_agent runs "
                        "(RE_LOG E29). A unit missing here is not known to be refused.")
        entries = {e["key"]: e for e in data.get("entries", [])}
        for o in obs:
            if not o["arrived"]:
                continue
            key = f"poptype:{o['poptype']}:unit:{o['unit']}"
            e = entries.setdefault(key, {"key": key, "value": True, "evidence": "confirmed",
                                         "poptype": (STATIC.poptypes.get(o["poptype"]) or {}).get("name"),
                                         "unit": STATIC.unit_name(o["unit"]), "source": "RE_LOG E29", "date": "2026-11-11",
                                         "exe": "6.37", "seen": []})
            where = f"{o['run']} t{o['turn']} province {o['province']}"
            if where not in e["seen"]:
                e["seen"].append(where)
        data["entries"] = sorted(entries.values(), key=lambda e: e["key"])
        OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
