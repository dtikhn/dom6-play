"""Add magic sites to a province of a running game (ftherlnd and the players' .trn files).

    .venv/Scripts/python.exe tools/add_sites.py <game dir> <province> <nation> <site id>... [--no-trn]

The sites go into the province's free site slots (12 per province). <nation> gets a known-site entry for each, so
the sites show at once. The originals are kept as <file>.presites. Host facts (ai40_t33 probes, 2026-11-14):
  - the host keeps all 12 slots and every known site pays its gems from the second hosted month on;
  - each month the host rebuilds the known-site list: level-0 sites stay known, a hand-written entry for a site of
    level 1+ is dropped (the site stays in ftherlnd, hidden, until a search finds it). Use level-0 sites
    (MagicSites.csv `level`) when they must stay visible;
  - ftherlnd's province list does not follow the preamble directly; it is found by trying each `u32 1`.
"""
from __future__ import annotations

import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dom_adapter.binio import checksum as cks  # noqa: E402
from dom_adapter.binio.cursor import Reader  # noqa: E402
from dom_adapter.binio.tree import Field, Record  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.land import parse_lands  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402


def find_lands(data: bytes):
    """(document, lands record) of a .trn or an ftherlnd."""
    doc = parse_document(data, parse_body)
    for c in doc.body.children:
        if isinstance(c, Record) and c.kind == "lands":
            return doc, c
    pos = doc.body.child("unparsed").offset
    while True:
        pos = data.find(struct.pack("<I", 1), pos)
        if pos < 0:
            raise RuntimeError("province list not found")
        try:
            lands = parse_lands(Reader(data[:len(data) - 2], pos))
            if len(lands.children) > 20:
                return doc, lands
        except Exception:  # noqa: BLE001 - not the list start
            pass
        pos += 1


def add_sites(path: Path, province: int, nation: int, sites: list[int]) -> list[int]:
    data = path.read_bytes()
    doc, lands = find_lands(data)
    land = next(l for l in lands.records("land") if l.key == province)
    old = land.encode()
    if data[land.offset:land.offset + len(old)] != old:
        raise RuntimeError(f"{path.name}: province {province} does not re-encode byte for byte")
    todo, used = list(sites), []
    for i, slot in enumerate(land.child("sites").children):
        if slot.value == 0 and todo:
            slot.value = todo.pop(0)
            used.append(i)
    if todo:
        raise SystemExit(f"{path.name}: no free site slot for {todo}")
    know = land.child("site_knowledge")
    have = {(e.get("nation"), e.get("slot")) for e in know.records("entry")}
    end = know.children.pop()
    for i in used:
        if (nation, i) not in have:
            know.children.append(Record(kind="entry", key=nation, children=[
                Field(name="nation", codec="i16", value=nation), Field(name="slot", codec="i8", value=i),
                Field(name="flag", codec="i8", value=1)]))
    know.children.append(end)
    out = data[:land.offset] + land.encode() + data[land.offset + len(old):]
    if doc.kind != "ftherlnd":                      # ftherlnd stores checksum 0
        out = cks.append_checksum(out[:-2])
    backup = path.with_name(path.name + ".presites")
    if not backup.exists():
        shutil.copy(path, backup)
    path.write_bytes(out)
    return used


def main(argv: list[str]) -> None:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) < 4:
        raise SystemExit(__doc__)
    game, province, nation, sites = Path(args[0]), int(args[1]), int(args[2]), [int(x) for x in args[3:]]
    files = [game / "ftherlnd"] + ([] if "--no-trn" in argv else sorted(game.glob("*.trn")))
    for f in files:
        print(f.name, "slots", add_sites(f, province, nation, sites))


if __name__ == "__main__":
    main(sys.argv[1:])
