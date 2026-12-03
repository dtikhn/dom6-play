"""Walls of forts that are not besieged, by fort type, over every vanilla turn file under the given folders (E70).

The value a fort type shows at rest is its full wall; forts.json `type_wall` comes from this.

    .venv/Scripts/python.exe tools/scan_fort_walls.py tests/fixtures/games corpus %APPDATA%/Dominions6/savedgames ...
"""
import glob
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from collections import defaultdict, Counter
from dom_adapter.model.game import load_game
from dom_adapter.constraints.knowledge import forts
roots = sys.argv[1:]
files = []
for r in roots:
    files += glob.glob(os.path.join(r, "**", "*.trn"), recursive=True)
seen = defaultdict(Counter); where = defaultdict(set)
for f in files:
    try:
        g = load_game(f)
    except Exception:
        continue
    if g.game_info().get("mods"):
        continue
    for p in g.provinces():
        ft, w = p.get("fort_type"), p.get("wall_integrity")
        if not ft or w is None or not p.get("visible", True):
            continue
        if p["owner"]["id"] != p.get("fort_owner"):      # besieged: walls may be down
            continue
        if p.get("under_construction"):
            continue
        seen[ft][w] += 1
        where[(ft, w)].add(f"{os.path.basename(os.path.dirname(f))}/{os.path.basename(f)} p{p['id']}")
for ft in sorted(seen):
    t = forts.wall_max(ft)
    print(f"{ft:3d} {forts.name(ft):28s} cli {t if t else '-':>5}  seen {dict(seen[ft].most_common(6))}")
    for (k, w), s in where.items():
        if k == ft and len(seen[ft]) > 1 and w != seen[ft].most_common(1)[0][0]:
            print(f"      odd {w}: {sorted(s)[:3]}")
