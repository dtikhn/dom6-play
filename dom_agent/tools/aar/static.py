"""Static province data (names, terrain, neighbours, border kinds, cave gates) from the final turn file loaded
with the .map files beside it. Writes runs/<game>/aar_work/static_provs.json. Run before aggregate.py.

    python tools/aar/static.py [--game foxgame] [--seat mid_marignon]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="foxgame")
    ap.add_argument("--seat", default="mid_marignon")
    a = ap.parse_args()
    from dom_adapter.model.game import load_game
    run = ROOT / "runs" / a.game
    work = run / "aar_work" / "final"
    work.mkdir(parents=True, exist_ok=True)
    last = sorted((run / a.seat).glob("t[0-9][0-9][0-9]"))[-1]
    shutil.copy(last / "before" / f"{a.seat}.trn", work)
    for m in (Path(os.path.expandvars(r"%APPDATA%\Dominions6\agent_saves")) / a.game).glob("*.map"):
        shutil.copy(m, work)
    g = load_game(work / f"{a.seat}.trn")
    out = [{"id": p["id"], "name": p["name"], "terrain": p["terrain"], "mask": p["terrain_mask"], "xy": p["map_xy"],
            "nb": p["neighbours"], "conn": p["connections"], "borders": p["borders"], "plane": p["plane"],
            "throne": p["throne_level"]} for p in g.provinces()]
    (run / "aar_work" / "static_provs.json").write_text(json.dumps(out), encoding="utf-8")
    print(len(out), "provinces")


if __name__ == "__main__":
    main()
