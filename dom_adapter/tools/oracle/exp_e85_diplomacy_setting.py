"""E85: where a game stores its diplomacy setting (binding / --weakdiplo / --nodiplo).

Creates three throwaway games that differ only in that flag (same era, map size, one human pretender, one AI) and
prints every settings field that differs between them, in the .trn and in ftherlnd.

    .venv/Scripts/python.exe tools/oracle/exp_e85_diplomacy_setting.py
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter import pretender as PR  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.oracle.game_exe import run_game_full  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

SAVE = ROOT / "corpus/scratch_save/_e85"
NFILE, NID, FORM = "mid_ulm", 60, 2803
VARIANTS = {"binding": [], "weakdiplo": ["--weakdiplo"], "nodiplo": ["--nodiplo"]}


def settings(path: Path) -> dict:
    doc = parse_document(path.read_bytes(), parse_body)
    rec = doc.body.child("settings")
    out = {}
    for f in rec.children:
        name = getattr(f, "name", None)
        val = getattr(f, "value", None)
        if name and isinstance(val, (int, str, bytes, float)):
            out[name] = val.hex() if isinstance(val, bytes) else val
        elif name and isinstance(val, list):
            out[name] = val
    return out


def main() -> int:
    SAVE.mkdir(parents=True, exist_ok=True)
    design = {"nation": NID, "form": FORM, "name": "Probe", "dominion": PR.form(FORM, NID)["start_dominion"],
              "paths": {p: int(STATIC.units[FORM].get(p) or 0) for p in PR.PATHS if int(STATIC.units[FORM].get(p) or 0)},
              "scales": {k: 0 for k in PR.SCALE_KEYS}, "awake": 0, "bless": []}
    data = PR.build_file(design, template=(PR.TEMPLATES / "plain.2h").read_bytes())
    got = {}
    for label, flags in VARIANTS.items():
        game = f"e85_{label}"
        folder = SAVE / game
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        (folder / f"{NFILE}.2h").write_bytes(data)
        log, out, rc = run_game_full(["--era", "2", "--randmap", "10", "--normai", "57", "--nocheatdet", "--nomods",
                                      *flags, "--newgame", game], SAVE, timeout=600, debug=1)
        trn = folder / f"{NFILE}.trn"
        print(f"== {label}: rc {rc}, trn {'yes' if trn.exists() else 'NO'}")
        if not trn.exists():
            print(out[-1500:])
            continue
        got[label] = {"trn": settings(trn), "ftherlnd": settings(folder / "ftherlnd")}
    if not got:
        return 1
    base = got.get("binding")
    for label, d in got.items():
        for which in ("trn", "ftherlnd"):
            diff = {k: (base[which].get(k), v) for k, v in d[which].items() if base and base[which].get(k) != v}
            print(f"{label:10s} {which:8s} unk5={d[which].get('unk5'):#x} differs from binding: {json.dumps(diff, default=str)}")
    (SAVE / "e85_settings.json").write_text(json.dumps(got, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
