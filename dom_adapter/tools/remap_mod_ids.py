"""Rewrite spell/unit/item/site ids in text files after a mod update renumbered them.

A mod update that inserts an entry moves every id after it (Hellenika 2026-11-30: one spell at 2932, every spell from
2932 up +1). Hand-written texts that name ids (national guides, notes) go stale. This tool compares two compiled data
sets (see `dom mods compile`, folders under %LOCALAPPDATA%/dom_adapter/datasets) and maps each id whose name changed
to the id the same entry has now: same name, same position among the entries of that name (Geodetic Pathways
2978/2979/2980 -> 2979/2980/2981).

A number is rewritten only when the entry's old name appears in the text just before it (same line, within
--window characters, a slash list like `Ancient Tumulus 2990/2991` counts). Everything else that looks like a moved
id is listed as unverified and left alone. Dry run unless --write.

    python tools/remap_mod_ids.py --old <old dataset dir> --new <new dataset dir> FILE... [--write]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

TABLES = {"spell": "spells.csv", "unit": "BaseU.csv", "item": "BaseI.csv", "site": "MagicSites.csv"}
NUM = re.compile(r"(?<![\w.])(\d{3,5})(?![\w.])")


def _names(ds: Path, fname: str) -> dict[int, str]:
    p = ds / fname
    if not p.exists():
        return {}
    with open(p, encoding="utf-8", errors="replace") as fh:
        return {int(r["id"]): (r.get("name") or "").strip() for r in csv.DictReader(fh, delimiter="\t") if r.get("id", "").lstrip("-").isdigit()}


def build_map(old: dict[int, str], new: dict[int, str]) -> dict[int, tuple[str, int | None]]:
    """old id -> (old name, new id or None) for every entry that moved: the k-th entry of a name in the old data is
    the k-th entry of that name in the new data (a same-name run like Geodetic Pathways 2978-2980 moves as a whole,
    even where the new data has the same name at the old id). None: the count of entries of that name changed."""
    def by_name(t):
        out: dict[str, list[int]] = {}
        for i in sorted(t):
            out.setdefault(t[i].lower(), []).append(i)
        return out
    on, nn = by_name(old), by_name(new)
    out = {}
    for i, name in old.items():
        if not name:
            continue
        olds, news = on.get(name.lower(), []), nn.get(name.lower(), [])
        if len(news) != len(olds):
            if new.get(i) != name:
                out[i] = (name, None)
            continue
        j = news[olds.index(i)]
        if j != i:
            out[i] = (name, j)
    return out


def remap_text(text: str, maps: dict[str, dict], window: int, force: set[int] = frozenset()) -> tuple[str, list[str], list[str]]:
    done, unverified = [], []
    pieces, last = [], 0
    for m in NUM.finditer(text):
        i = int(m.group(1))
        line_start = text.rfind("\n", 0, m.start()) + 1
        before = text[max(line_start, m.start() - window):m.start()].lower()
        hit = None
        for kind, mp in maps.items():
            if i in mp and (mp[i][0].lower() in before or i in force):
                hit = (kind, mp[i])
                break
        if hit is None:
            cands = [f"{k} {mp[i][0]!r}" for k, mp in maps.items() if i in mp]
            if cands:
                unverified.append(f"{i} (old: {', '.join(cands)}) | {text[max(line_start, m.start() - 60):m.end() + 20].strip()}")
            continue
        kind, (name, new_id) = hit
        if new_id is None:
            unverified.append(f"{i} {kind} {name!r}: the number of entries with this name changed; fix by hand")
            continue
        pieces += [text[last:m.start()], str(new_id)]
        last = m.end()
        done.append(f"{kind} {name}: {i} -> {new_id}")
    pieces.append(text[last:])
    return "".join(pieces), done, unverified


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--old", required=True, type=Path)
    ap.add_argument("--new", required=True, type=Path)
    ap.add_argument("--window", type=int, default=120)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", type=lambda s: {int(x) for x in s.split(",") if x}, default=set(),
                    help="comma-separated ids to rewrite without the name check (checked by hand: the text names them "
                         "differently, e.g. `Rebirth 3054` for Great Syzygy)")
    ap.add_argument("files", nargs="+", type=Path)
    a = ap.parse_args(argv)
    maps = {k: build_map(_names(a.old, f), _names(a.new, f)) for k, f in TABLES.items()}
    print("moved ids:", {k: len(v) for k, v in maps.items()})
    for f in a.files:
        text = f.read_text(encoding="utf-8")
        new, done, unv = remap_text(text, maps, a.window, a.force)
        print(f"== {f}: {len(done)} rewritten, {len(unv)} unverified")
        for d in done:
            print("   ", d)
        for u in unv:
            print("    UNVERIFIED", u)
        if a.write and new != text:
            f.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
