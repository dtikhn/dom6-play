"""Pack the game's spell and item texts into the repo (plans/16, item 5).

The inspector folder (`corpus/dl/dom6inspector/gamedata`, gitignored) has one text file per spell and item,
named after it without spaces or punctuation, and `details<Name>.txt` with the game's own numbers for a spell
("Astral cord detection chance = 40% * enemy mage's astral level"). This writes

    src/dom_adapter/staticdata/vanilla/descr_spells.tsv   id, name, text, details
    src/dom_adapter/staticdata/vanilla/descr_items.tsv    id, name, text

Units are left out: 1.6 MB, and unit records already carry their abilities.

    .venv/Scripts/python tools/build_descriptions.py
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "corpus/dl/dom6inspector/gamedata"
OUT = ROOT / "src/dom_adapter/staticdata/vanilla"


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def texts(folder: Path) -> dict[str, str]:
    out = {}
    for f in folder.glob("*.txt"):
        t = " ".join(f.read_text(encoding="utf-8", errors="replace").split())
        if t:
            out[key(f.stem)] = t
    return out


def rows(table: str) -> list[dict]:
    with (OUT / table).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write(name: str, header: list[str], data: list[list]) -> None:
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
        w.writerow(header)
        w.writerows(data)
    print(f"{name}: {len(data)} rows, {(OUT / name).stat().st_size // 1024} KB")


def main() -> int:
    sp = texts(SRC / "spelldescr")
    out = []
    for r in rows("spells.csv"):
        k = key(r["name"])
        t, d = sp.get(k, ""), sp.get("details" + k, "")
        if t or d:
            out.append([r["id"], r["name"], t.replace("\t", " "), d.replace("\t", " ")])
    write("descr_spells.tsv", ["id", "name", "text", "details"], out)
    it = texts(SRC / "itemdescr")
    out = [[r["id"], r["name"], it[key(r["name"])].replace("\t", " ")] for r in rows("BaseI.csv") if key(r["name"]) in it]
    write("descr_items.tsv", ["id", "name", "text"], out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
