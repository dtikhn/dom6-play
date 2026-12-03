"""Replace an installation serial with another one in the header of game files (plan 22, Phase C step 3).

One-off tool used before the repo went public: test fixtures and pretender templates written by the game carried
the author's installation serial (derived from the CD key and checked by the Illwinter server). The real number is
passed on the command line, so it never appears in the repo:

    .venv\\Scripts\\python.exe dom_adapter\\tools\\scrub_serial.py --old <real> --new 100000 dom_adapter\\tests dom_adapter\\src

For every file under the given paths that parses as a Dominions file header (.2h, .trn, ftherlnd, pretenders), a
header serial in [old, old + 1000) becomes new + (serial - old): the install serial and the per-nation serials
(header.nation_serial = serial + nation) keep their relation. The trailing checksum is recomputed only when the
original one was valid (ftherlnd stores 0 and keeps it). Each rewritten file must differ from the original only in
the four serial bytes and the two checksum bytes, and must not hold the old serial's bytes anywhere else.
--dry-run lists what would change.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dom_adapter.binio import checksum as cks  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402

MAGIC = b"\x01\x02\x04DOM"
SPAN = 1000


def rewrite(data: bytes, old: int, new: int) -> tuple[bytes, int, int] | None:
    """(new bytes, old header serial, new header serial), or None when the file is not one to change."""
    if not data.startswith(MAGIC) or len(data) < 12:
        return None
    doc = parse_document(data)
    serial = doc.header.get("serial")
    if not (old <= serial < old + SPAN):
        return None
    target = new + (serial - old)
    valid = doc.kind != "ftherlnd" and cks.stored(data) == cks.checksum(data[:-2])
    doc.header.set("serial", target)
    out = doc.serialize(recompute_checksum=valid)
    diff = [i for i in range(len(data)) if data[i] != out[i]] if len(out) == len(data) else None
    if diff is None or any(not (6 <= i < 10 or i >= len(data) - 2) for i in diff):
        raise SystemExit(f"unexpected change beyond serial and checksum (diff at {diff and diff[:10]})")
    return out, serial, target


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--old", type=int, required=True, help="the serial to remove")
    ap.add_argument("--new", type=int, required=True, help="the dummy serial to put in its place")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("paths", nargs="+", type=Path)
    a = ap.parse_args()
    old_le = struct.pack("<I", a.old)
    changed = 0
    for root in a.paths:
        for p in sorted([root] if root.is_file() else root.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            data = p.read_bytes()
            try:
                r = rewrite(data, a.old, a.new)
            except SystemExit as e:
                print(f"STOP {p}: {e}", file=sys.stderr)
                return 1
            except Exception as e:  # noqa: BLE001 - starts with the magic but does not parse: report, never touch
                print(f"skip {p}: {type(e).__name__}: {e}", file=sys.stderr)
                continue
            if r is None:
                continue
            out, was, now = r
            if old_le in out:
                print(f"STOP {p}: the old serial's bytes remain elsewhere in the file", file=sys.stderr)
                return 1
            changed += 1
            print(f"{'would rewrite' if a.dry_run else 'rewrote'} {p}: {was - a.old:+d} -> {now}")
            if not a.dry_run:
                p.write_bytes(out)
    print(f"{changed} files {'to change' if a.dry_run else 'changed'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
