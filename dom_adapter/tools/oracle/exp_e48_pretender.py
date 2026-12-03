"""E48 host proof for tool-built pretender files (private install copy).

  plain    a new design on a plain form (Great Sage): the game must load it and turn 1 must show the design.
  special  forms the writer refuses without a template (starting item, affliction, battle summons), built from
           the plain template with only the mount / second-shape rules: does the game still give the god its item,
           affliction and mount? Allfather is built both ways (own template, plain template) for comparison.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e48_pretender.py

Prints one line per game: what the turn-1 file says about the god.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter import pretender as PR  # noqa: E402
from dom_adapter.model.game import load_game  # noqa: E402
from dom_adapter.oracle.game_exe import run_game_full  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

SAVE = ROOT / "corpus/scratch_save/_e48"
PLAIN = (PR.TEMPLATES / "plain.2h").read_bytes()
# (label, nation file, nation id, form, template: None = the writer's own choice, "plain" = forced plain template)
CASES = [
    ("allfather_own", "mid_ulm", 60, 501, None),
    ("allfather_plain", "mid_ulm", 60, 501, "plain"),
    ("linnormr_plain", "mid_ulm", 60, 2803, "plain"),          # starting item 4
    ("forge_plain", "mid_ulm", 60, 1230, "plain"),             # Titan of the Forge: starting affliction
    ("idol_plain", "mid_ulm", 60, 2448, "plain"),              # Idol of Beasts: battle summons
]


def god(trn: Path, nid: int) -> dict:
    gs = load_game(trn)
    c = next(c for c in gs.commanders(own_only=True) if c["unit"] and c["unit"].get("pretender"))
    u = c["unit"]
    mounts = [x["type"]["name"] for x in gs.units() if x["nation"] == nid and x.get("location") == u["location"]
              and x["type"]["id"] == int(STATIC.units[u["type"]["id"]].get("mountmnr") or -1)]
    return {"type": u["type"], "hp": u["hp"], "afflictions": u["afflictions"], "age": u["age"], "paths": c.get("magic"),
            "items": c.get("items"), "state": gs.god_designs()[nid]["state"], "mount_units_here": mounts}


def main() -> int:
    SAVE.mkdir(parents=True, exist_ok=True)
    for label, nfile, nid, uid, tpl in CASES:
        design = {"nation": nid, "form": uid, "name": "Probe", "dominion": PR.form(uid, nid)["start_dominion"],
                  "paths": {p: int(STATIC.units[uid].get(p) or 0) for p in PR.PATHS if int(STATIC.units[uid].get(p) or 0)},
                  "scales": {k: 0 for k in PR.SCALE_KEYS}, "awake": 0, "bless": []}
        data = PR.build_file(design, template=PLAIN if tpl == "plain" else None)
        game = f"e48_{label}"
        folder = SAVE / game
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        (folder / f"{nfile}.2h").write_bytes(data)
        log, out, rc = run_game_full(["--era", "2", "--randmap", "10", "--normai", "57", "--nocheatdet", "--newgame", game],
                                     SAVE, timeout=600, debug=2)
        trn = folder / f"{nfile}.trn"
        lines = [ln for ln in log.splitlines() if "newlord" in ln or "user created god" in ln or "bad" in ln.lower()][:6]
        print(f"== {label}: rc {rc}, trn {'yes' if trn.exists() else 'NO'}")
        for ln in lines:
            print("   log:", ln[:160])
        if trn.exists():
            print("   god:", god(trn, nid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
