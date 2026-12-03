"""Annotate byte diffs between consecutive snapshots with .2h regions.

Usage: python tools/diffmap.py corpus/snaps/van3 t21 [mid_ind]
Snapshots ordered by .2h mtime. Changed spans are labelled by region and
offset within it (commander block offsets are relative to the name end).
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from map2h import regions, label  # noqa: E402


def spans(a: bytes, b: bytes):
    out = []
    i = 0
    n = min(len(a), len(b))
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and (a[j] != b[j] or (j + 1 < n and a[j + 1] != b[j + 1])):
                j += 1
            out.append((i, j - i, a[i:j].hex(" "), b[i:j].hex(" ")))
            i = j
        else:
            i += 1
    if len(a) != len(b):
        out.append((n, len(b) - len(a), a[n:].hex(" "), b[n:].hex(" ")))
    return out


def main():
    root, prefix = sys.argv[1], sys.argv[2]
    nf = sys.argv[3] if len(sys.argv) > 3 else "mid_ind"
    dirs = [d for d in glob.glob(f"{root}/{prefix}_*/") if os.path.exists(f"{d}{nf}.2h") and os.path.getsize(f"{d}{nf}.2h") > 1000]
    dirs.sort(key=lambda d: os.path.getmtime(f"{d}{nf}.2h"))
    files = [(os.path.basename(d.rstrip("/\\")), open(f"{d}{nf}.2h", "rb").read(), open(f"{d}{nf}.trn", "rb").read()) for d in dirs]
    prev = files[0]
    for name, b, trn in files[1:]:
        regs = regions(prev[1], prev[2])
        sp = [s for s in spans(prev[1], b) if s[0] not in (34, 35) and s[0] != len(b) - 2 and s[0] != len(prev[1]) - 2]
        print(f"== {prev[0]} -> {name}: {len(sp)} spans")
        for off, ln, a, bb in sp[:14]:
            print(f"   {off:#07x} {ln:4d}  {label(regs, off):28s} {a[:40]:40s} -> {bb[:40]}")
        prev = (name, b, trn)


if __name__ == "__main__":
    main()
