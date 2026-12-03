"""Read the bless effect table out of the game executable (plans/17, RE_LOG E45).

    .venv/Scripts/python tools/build_bless_table.py [--exe PATH] [--dump]

Writes src/dom_adapter/staticdata/vanilla/bless.tsv, one row per bless effect. The id is the number the turn
file stores in a nation's design record.

The table (6.37: file offset 0x3be2f0, found here by its first name) holds records of 0xC0 bytes:

    +0    name, zero padded to 32 bytes
    +32   i16 path0, i16 level0, i16 path1 (-1 = none), i16 level1     paths 0-8 = F A W E S D N G B
    +40   u64 unit buff bits (buffs_1_types.csv)                        Barkskin, Flight, Quickness ...
    +48   u64 second buff bits (buffs_2_types.csv)
    +56   up to 7 pairs (i64 attribute, i64 value), 0-terminated
    +176  scale requirements: (u8 scale, u8 level) pairs, 0xff-terminated

Attribute 550 = passive (always on), 551 = can be taken more than once (hypothesis, fits every repeated pick in
the corpus). Record 0 is "Increased Morale", the +1 morale every blessing gives. The cost in bless points is
level0 + level1 (game manual 4.1.4). "Incarnate only" (works only while the god is awake and alive) is not a
field: the game derives it, and cost >= 5 reproduces the manual's bold list (hypothesis).

The texts come from the executable's key/text pointer list (":bless <name>" followed by the text).
"""
from __future__ import annotations

import argparse
import csv
import mmap
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src/dom_adapter/staticdata/vanilla/bless.tsv"
DEFAULT_EXE = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Dominions6\Dominions6.exe")
REC = 0xC0
PATHS = "FAWESDNGB"
SCALES = ["turmoil", "sloth", "cold", "death", "misfortune", "drain", "order", "productivity", "heat", "growth", "luck", "magic"]
PASSIVE, STACKABLE = 550, 551
FIELDS = ["id", "name", "path0", "level0", "path1", "level1", "cost", "scales", "stackable", "passive", "incarnate",
          "buffs1", "buffs2", "attrs", "text"]


def sections(m) -> tuple[int, list[tuple[int, int, int]]]:
    """Image base and (virtual address, file offset, raw size) of each section."""
    pe = struct.unpack_from("<I", m, 0x3C)[0]
    nsec, optsz = struct.unpack_from("<H", m, pe + 6)[0], struct.unpack_from("<H", m, pe + 20)[0]
    base = struct.unpack_from("<Q", m, pe + 24 + 24)[0]
    out, o = [], pe + 24 + optsz
    for _ in range(nsec):
        _vsz, va, rsz, raw = struct.unpack_from("<IIII", m, o + 8)
        out.append((va, raw, rsz))
        o += 40
    return base, out


def records(m) -> list[dict]:
    start = -1
    for x in re.finditer(rb"Increased Morale\0", m):
        if m[x.start() + REC:x.start() + REC + 16] == b"Superior Morale\0":
            start = x.start()
            break
    if start < 0:
        raise SystemExit("bless table not found in the executable")
    out = []
    for i in range(400):
        r = m[start + i * REC:start + (i + 1) * REC]
        name = r[:r.find(b"\0")].decode("latin1")
        if name == "end" or not name:
            break
        p0, l0, p1, l1 = struct.unpack_from("<4h", r, 32)
        b1, b2 = struct.unpack_from("<2Q", r, 40)
        attrs = []
        for k in range(7):
            a, v = struct.unpack_from("<2q", r, 56 + k * 16)
            if a == 0:
                break
            attrs.append((a, v))
        scales, o = [], 176
        while r[o] != 0xFF and o < REC - 1:
            scales.append(f"{SCALES[r[o]]} {r[o + 1]}")
            o += 2
        cost = l0 + (l1 if p1 >= 0 else 0)
        ids = {a for a, _ in attrs}
        out.append({"id": i, "name": name, "path0": PATHS[p0], "level0": l0, "path1": PATHS[p1] if p1 >= 0 else "",
                    "level1": l1 if p1 >= 0 else "", "cost": cost, "scales": ", ".join(scales),
                    "stackable": int(STACKABLE in ids), "passive": int(PASSIVE in ids), "incarnate": int(cost >= 5),
                    "buffs1": b1 or "", "buffs2": b2 or "",
                    "attrs": ";".join(f"{a}={v}" for a, v in attrs if a not in (PASSIVE, STACKABLE)), "text": ""})
    return out


def texts(m) -> dict[str, str]:
    """':bless <name>' -> text, from the pointer list of key and text strings."""
    base, secs = sections(m)

    def va(off: int) -> int:
        for v, raw, size in secs:
            if raw <= off < raw + size:
                return base + v + off - raw
        raise ValueError(off)

    def off(addr: int) -> int | None:
        for v, raw, size in secs:
            if base + v <= addr < base + v + size:
                return addr - base - v + raw
        return None

    def string(addr: int) -> str | None:
        o = off(addr)
        if o is None:
            return None
        return m[o:m.find(b"\0", o)].decode("latin1")

    key = m.find(b":bless Superior Morale\0")
    if key < 0:
        return {}
    at = m.find(struct.pack("<Q", va(key)))
    if at < 0:
        return {}
    out, i = {}, at
    while True:                                   # walk the list in both directions while entries are strings
        k = string(struct.unpack_from("<Q", m, i)[0])
        if k is None:
            break
        i -= 8
    i += 8
    while True:
        k = string(struct.unpack_from("<Q", m, i)[0])
        if k is None:
            break
        if k.startswith(":bless "):
            t = string(struct.unpack_from("<Q", m, i + 8)[0]) or ""
            out[k[7:]] = " ".join(t.split())
        i += 8
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    ap.add_argument("--dump", action="store_true", help="print the rows instead of writing the file")
    args = ap.parse_args()
    with args.exe.open("rb") as f:
        m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        rows, tx = records(m), texts(m)
    missing = []
    for r in rows:
        r["text"] = tx.get(r["name"], "")
        if not r["text"] and r["id"]:
            missing.append(r["name"])
    if args.dump:
        for r in rows:
            print(r)
    else:
        with OUT.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, FIELDS, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
            w.writeheader()
            w.writerows(rows)
        print(f"{OUT.name}: {len(rows)} rows")
    unused = sorted(set(tx) - {r["name"] for r in rows})
    print(f"texts: {len(tx)} in the executable; effects without one: {missing or 'none'}; unused keys: {unused or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
