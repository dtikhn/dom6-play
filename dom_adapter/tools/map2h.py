"""Map the regions of a .2h file using the matching .trn for commander names.

Usage: python tools/map2h.py <dir-with-mid_x.2h-and-.trn> [nation_file]
Prints regions; importable: regions(h2_bytes, trn_bytes) -> list of (start, end, label).
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dom_adapter.binio.cursor import Reader, encode_xstr  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.fileformat.unit import UNIT_RECORD_SIZE  # noqa: E402
from dom_adapter.fileformat.commander import COMMANDER_BLOCK_SIZE  # noqa: E402
from dom_adapter.model.game import GameState  # noqa: E402


def regions(h2: bytes, trn: bytes) -> list[tuple[int, int, str]]:
    doc = parse_document(h2, parse_body)
    gs = GameState(parse_document(trn, parse_body), Path("x"))
    out: list[tuple[int, int, str]] = []
    out.append((0, doc.header.size(), "header"))
    body = doc.body
    for l in body.child("lands").records("land"):
        out.append((l.offset, l.offset + l.size(), f"land {l.key}"))
    # commanders: locate by cnr+name
    cm = []
    for c in gs.commanders(own_only=True):
        pat = struct.pack("<i", c["cnr"]) + encode_xstr(c["name"])
        hits = [m.start() for m in re.finditer(re.escape(pat), h2)]
        if len(hits) == 1:
            cm.append((hits[0], hits[0] + len(pat) + COMMANDER_BLOCK_SIZE, c["cnr"], c["name"], hits[0] + len(pat)))
    cm.sort()
    # units: walk back from the first commander (preceded by i32 -1 terminator)
    units_end = cm[0][0] if cm else None
    units_start = None
    if units_end and h2[units_end - 4:units_end] == b"\xff\xff\xff\xff":
        p = units_end - 4
        keys = []
        while p - UNIT_RECORD_SIZE >= 0:
            k = struct.unpack_from("<i", h2, p - UNIT_RECORD_SIZE)[0]
            if k < 0 or (keys and k >= keys[-1]):
                break
            keys.append(k)
            p -= UNIT_RECORD_SIZE
        units_start = p
        for i, k in enumerate(reversed(keys)):
            out.append((units_start + i * UNIT_RECORD_SIZE, units_start + (i + 1) * UNIT_RECORD_SIZE, f"unit {k}"))
        out.append((units_end - 4, units_end, "units end"))
    lands_end = body.child("lands").offset + body.child("lands").size()
    if h2[lands_end:lands_end + 4] != b"\xff\xff\xff\xff":
        out.append((lands_end, lands_end + 4, "lands end?"))
    kstart = lands_end
    kend = h2.find(b"\x86\x22", kstart)
    out.append((kstart, kend + 2 if kend > 0 else kstart, "kingdom"))
    if kend > 0 and units_start:
        out.append((kend + 2, units_start, "nation-region"))
    for s, e, cnr, name, blk in cm:
        out.append((s, e, f"cmdr {cnr} {name} (block@{blk})"))
    if cm:
        out.append((cm[-1][1], len(h2) - 2, "tail"))
    out.append((len(h2) - 2, len(h2), "checksum"))
    out.sort()
    return out


def label(regs, off: int) -> str:
    for s, e, lab in regs:
        if s <= off < e:
            if lab.startswith("cmdr"):
                blk = int(lab.split("block@")[1].rstrip(")"))
                return f"{lab.split(' (')[0]} +{off - blk}" if off >= blk else f"{lab.split(' (')[0]} name"
            return f"{lab} +{off - s}"
    return "?"


if __name__ == "__main__":
    d = Path(sys.argv[1])
    nf = sys.argv[2] if len(sys.argv) > 2 else "mid_ind"
    h2 = (d / f"{nf}.2h").read_bytes()
    trn = (d / f"{nf}.trn").read_bytes()
    for s, e, lab in regions(h2, trn):
        print(f"{s:#07x}-{e:#07x} {e - s:6d}  {lab}")
