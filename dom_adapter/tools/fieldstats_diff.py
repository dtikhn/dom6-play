"""Compare two turn files field by field, by field path with indices removed (E69).

For each normalized path: count, share non-zero, distinct values. Prints the paths whose non-zero share or count
changed most between file A and file B, so a field that a new game version stopped filling stands out.

    .venv/Scripts/python.exe tools/fieldstats_diff.py A.trn B.trn [--min-count 5]
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.binio.tree import Blob, Field  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402

NUM = re.compile(r"\[\d+\]|(?<=[/.])\d+(?=[/.]|$)")


def stats(path: Path) -> dict[str, dict]:
    doc = parse_document(path.read_bytes(), parse_body)
    out: dict[str, dict] = defaultdict(lambda: {"n": 0, "nz": 0, "vals": set()})
    for p, n in doc.body.walk():
        if isinstance(n, Field):
            v = n.value
        elif isinstance(n, Blob):
            v = n.data
        else:
            continue
        k = NUM.sub("*", p)
        s = out[k]
        s["n"] += 1
        if v not in (0, None, "", b"") and not (isinstance(v, (bytes, bytearray)) and not any(v)):
            s["nz"] += 1
        if len(s["vals"]) < 1000:
            s["vals"].add(v if not isinstance(v, (bytes, bytearray)) else bytes(v[:64]))
    return out


def main() -> int:
    a, b = Path(sys.argv[1]), Path(sys.argv[2])
    mc = int(sys.argv[sys.argv.index("--min-count") + 1]) if "--min-count" in sys.argv else 5
    sa, sb = stats(a), stats(b)
    rows = []
    for k in sorted(set(sa) | set(sb)):
        x, y = sa.get(k, {"n": 0, "nz": 0, "vals": set()}), sb.get(k, {"n": 0, "nz": 0, "vals": set()})
        if max(x["n"], y["n"]) < mc:
            continue
        fa = x["nz"] / x["n"] if x["n"] else None
        fb = y["nz"] / y["n"] if y["n"] else None
        cnt = (y["n"] - x["n"]) / max(x["n"], 1)
        score = abs((fa or 0) - (fb or 0)) + (abs(cnt) if (x["n"] == 0 or y["n"] == 0 or abs(cnt) > 0.5) else 0)
        rows.append((score, k, x["n"], fa, len(x["vals"]), y["n"], fb, len(y["vals"])))
    rows.sort(reverse=True)
    print(f"{'path':60s} {'nA':>6s} {'nzA':>5s} {'dA':>4s} | {'nB':>6s} {'nzB':>5s} {'dB':>4s}")
    for score, k, na, fa, da, nb, fb, db in rows[:int(sys.argv[sys.argv.index('--top') + 1]) if '--top' in sys.argv else 60]:
        if score < 0.15:
            break
        f = lambda v: "  -  " if v is None else f"{v:5.2f}"  # noqa: E731
        print(f"{k[:60]:60s} {na:6d} {f(fa)} {da:4d} | {nb:6d} {f(fb)} {db:4d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
