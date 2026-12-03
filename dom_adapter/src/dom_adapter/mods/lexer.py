"""Tokenizer for Dominions 6 mod files (.dm): one command per line, `#name` then a quoted string and/or up to three
numbers; `--` starts a comment; a quoted string may run over several lines (#descr). Follows the regular
expressions of dom6inspector's parsemod.js (GPLv3), the reference the compiler is checked against.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_CMD = re.compile(r'^\s*#(\w+)\s*(?:"([^"]*)"|)\s*(-?\d+\.?\d*|)\s*(-?\d+\.?\d*|)\s*(-?\d+\.?\d*|)')
_MULTI = re.compile(r'^\s*#(\w+)\s*"([^"]*)$')        # opening quote without its closing one


@dataclass(frozen=True)
class Cmd:
    cmd: str                    # lower case, without '#'
    s: str | None               # the quoted argument
    n: tuple[int | float, ...]  # the numbers after it
    line: int                   # 1-based line of the command
    text: str                   # the source line (first line of a multi-line string)

    @property
    def n1(self):
        return self.n[0] if self.n else None

    @property
    def n2(self):
        return self.n[1] if len(self.n) > 1 else None

    def ref(self):
        """The argument as a reference: the number if there is one, else the name in lower case (None if neither)."""
        if self.n:
            return self.n[0]
        return self.s.strip().lower() if self.s is not None else None


def _num(t: str):
    if not t:
        return None
    return float(t) if "." in t else int(t)


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def tokenize(text: str) -> Iterator[Cmd]:
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        lineno = i + 1
        i += 1
        stripped = raw.lstrip()
        if not stripped.startswith("#"):
            continue
        m = _MULTI.match(raw)
        if m:
            # a string that goes on over the next lines, up to the line with the closing quote
            parts = [m.group(2)]
            while i < len(lines):
                nxt = lines[i]
                i += 1
                if '"' in nxt:
                    parts.append(nxt[:nxt.index('"')])
                    break
                parts.append(nxt)
            yield Cmd(m.group(1).lower(), "\n".join(parts), (), lineno, raw)
            continue
        m = _CMD.match(raw)
        if not m:
            continue
        # cut a trailing comment from a numeric command: '#hp 12 -- comment'
        nums = tuple(v for v in (_num(m.group(3)), _num(m.group(4)), _num(m.group(5))) if v is not None)
        yield Cmd(m.group(1).lower(), m.group(2), nums, lineno, raw)
