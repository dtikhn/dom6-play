"""Maintain src/dom_adapter/staticdata/abilities.tsv, the glossary behind `dom static unit` abilities.

The glossary has one row per BaseU.csv ability column: key, label, fmt, inline, note. Labels and value formats
start from dom6inspector's display tables (corpus/dl/dom6inspector/scripts/DMI/MUnit.js); the notes are written by
hand from the game's own tooltips, which this tool dumps for reference.

    python tools/build_ability_glossary.py            # add rows for columns the glossary lacks (keeps the others)
    python tools/build_ability_glossary.py --dump-exe # write corpus/exe_ability_strings.txt (label + tooltip text)

fmt: flag (label only) | v (Label 10) | pct (Label 10%) | signed (Label +10) | unit | spell (value is an id) |
     hide (never shown: sprites, name lists, AI hints) | a template with {v}, e.g. "{v} (max 150)".
     item works like unit and spell.
inline: 1 = the note is printed with every unit that has the ability (anything the label does not explain);
     2 = the same for a drawback, listed first; 0 = only `dom static ability <key>` prints it.
The `mindless` row is not a column: decode shows it for morale 50.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
MUNIT = ROOT / "corpus" / "dl" / "dom6inspector" / "scripts" / "DMI" / "MUnit.js"
OUT = ROOT / "src" / "dom_adapter" / "staticdata" / "abilities.tsv"
DUMP = ROOT / "corpus" / "exe_ability_strings.txt"
FIELDS = ["key", "label", "fmt", "inline", "note"]
EXE_REGION = (0x32C0000, 0x3300000)      # 6.37: stat-screen labels and tooltips, plain ASCII


def inspector_labels() -> dict[str, tuple[str, str]]:
    """key -> (label, fmt) from the two display tables of MUnit.js."""
    out: dict[str, tuple[str, str]] = {}
    section = None
    for line in MUNIT.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("var displayorder_other"):
            section = "v"
        elif s.startswith("var flagorder"):
            section = "flag"
        elif section and s.startswith("]"):
            section = None
        if not section or s.startswith("//"):
            continue
        m = re.match(r"'([^']+)'\s*,\s*'([^']*)'\s*(?:,\s*(.*))?$", s)
        if not m:
            continue
        key, label, fn = m.group(1), m.group(2), m.group(3) or ""
        fmt = section
        if "Percent" in fn:
            fmt = "pct"
        elif "Signed" in fn:
            fmt = "signed"
        elif "spellRef" in fn:
            fmt = "spell"
        elif "nitRef" in fn:
            fmt = "unit"
        out.setdefault(key, (label.title(), fmt))
    return out


def used_columns() -> dict[str, set[str]]:
    """Ability column -> the nonzero values it takes over the vanilla units."""
    from dom_adapter.staticdata import decode as D
    from dom_adapter.staticdata.loader import STATIC
    out: dict[str, set[str]] = {}
    for row in STATIC.units.values():
        for k, v in row.items():
            if D.is_ability_column(k) and v not in (None, "", "0"):
                out.setdefault(k, set()).add(v)
    return out


def update() -> None:
    have: dict[str, dict] = {}
    if OUT.exists():
        with OUT.open(encoding="utf-8", newline="") as f:
            have = {r["key"]: r for r in csv.DictReader(f, delimiter="\t")}
    labels = inspector_labels()
    added = []
    for key, values in sorted(used_columns().items()):
        if key in have:
            continue
        label, fmt = labels.get(key, (key, "v"))
        if fmt == "v" and values == {"1"}:
            fmt = "flag"
        have[key] = {"key": key, "label": label, "fmt": fmt, "inline": "0", "note": ""}
        added.append(key)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        for key in sorted(have):
            w.writerow({k: have[key].get(k, "") for k in FIELDS})
    print(f"{OUT}: {len(have)} rows, {len(added)} added{': ' + ', '.join(added) if added else ''}")


def dump_exe() -> None:
    from dom_adapter.oracle.game_exe import exe_path
    data = exe_path().read_bytes()
    a, b = EXE_REGION
    lines = [f"{a + m.start():#x}\t{m.group().decode('ascii')}" for m in re.finditer(rb"[\x20-\x7e]{6,}", data[a:b])]
    DUMP.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{DUMP}: {len(lines)} strings")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump-exe", action="store_true", help="dump the game's label and tooltip strings to corpus/")
    args = ap.parse_args()
    dump_exe() if args.dump_exe else update()
