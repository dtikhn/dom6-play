"""Unit id lists as ranges: `4822-4832,4840` <-> [4822, ..., 4832, 4840]."""
from __future__ import annotations

from collections.abc import Iterable


def compact_ids(ids: Iterable[int]) -> str:
    xs = sorted(set(int(i) for i in ids))
    out, start, prev = [], None, None
    for x in xs:
        if start is None:
            start = prev = x
        elif x == prev + 1:
            prev = x
        else:
            out.append(f"{start}-{prev}" if prev != start else str(start))
            start = prev = x
    if start is not None:
        out.append(f"{start}-{prev}" if prev != start else str(start))
    return ",".join(out)


def parse_ids(tokens: Iterable[str | int]) -> list[int]:
    """Ids from tokens such as `4822`, `4822-4832` or `4822,4825-4827`, in order, without repeats."""
    out: list[int] = []
    for t in tokens:
        for part in str(t).split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part[1:]:
                a, b = part.split("-", 1) if not part.startswith("-") else (part, "")
                lo, hi = int(a), int(b)
                if hi < lo or hi - lo > 5000:
                    raise ValueError(f"bad id range {part!r}")
                rng = range(lo, hi + 1)
            else:
                rng = [int(part)]
            for i in rng:
                if i not in out:
                    out.append(i)
    return out
