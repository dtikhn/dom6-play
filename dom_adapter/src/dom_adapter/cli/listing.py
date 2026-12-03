"""Lists as JSON `columns` + `rows` with paging, shared by `show commanders|units|provinces`.

The data is {"columns": [...], "rows": [[...], ...], "total": N, "shown": M, "offset": O}; with grouping,
{"columns", "groups": [{"key", "count", "rows"}], ...}. When rows remain beyond the page a `MORE_ROWS` warning
names the next `--offset`. `--pretty` prints a table instead.
"""
from __future__ import annotations

from .output import emit


def add_paging(q, default_limit: int = 100) -> None:
    q.add_argument("--limit", type=int, default=default_limit, help=f"rows per page (default {default_limit})")
    q.add_argument("--offset", type=int, default=0, help="skip this many rows (paging)")


def int_list(text: str | None) -> list[int] | None:
    if text is None:
        return None
    return [int(x) for x in str(text).replace(" ", "").split(",") if x]


def _table(columns: list[str], rows: list[list]) -> str:
    if not rows:
        return "(none)\n"
    cells = [[("" if v is None else str(v)) for v in r] for r in rows]
    widths = [max(len(c), *(len(r[i]) for r in cells)) for i, c in enumerate(columns)]
    line = "  ".join(c.ljust(w) for c, w in zip(columns, widths))
    out = [line, "-" * len(line)]
    out += ["  ".join(v.ljust(w) for v, w in zip(r, widths)) for r in cells]
    return "\n".join(out) + "\n"


def emit_rows(command: str, columns: list[str], rows: list[list], args, *, warnings: list | None = None,
              game: dict | None = None, keys: list | None = None, extra: dict | None = None, head: str = "") -> None:
    """Emit `rows` (already filtered and sorted) one page at a time; `keys` (one per row) groups the page."""
    total = len(rows)
    off = max(0, getattr(args, "offset", 0) or 0)
    lim = getattr(args, "limit", None) or total or 1
    page = rows[off:off + lim]
    pkeys = keys[off:off + lim] if keys is not None else None
    warns = list(warnings or [])
    rest = total - off - len(page)
    if rest > 0:
        warns.append({"code": "MORE_ROWS", "message": f"{rest} more row(s) after this page",
                      "hint": f"repeat with --offset {off + len(page)}, or narrow the list with a filter"})
    data: dict = {"columns": columns, "total": total, "shown": len(page), "offset": off}
    text = head
    if pkeys is not None:
        groups: dict = {}
        for k, r in zip(pkeys, page):
            groups.setdefault(k, []).append(r)
        data["groups"] = [{"key": k, "count": len(rs), "rows": rs} for k, rs in groups.items()]
        for k, rs in groups.items():
            text += f"== {k} ({len(rs)})\n" + _table(columns, rs)
    else:
        data["rows"] = page
        text += _table(columns, page)
    if extra:
        data.update(extra)
    emit(command, data, warnings=warns, game=game, pretty=args.pretty, pretty_text=text)
