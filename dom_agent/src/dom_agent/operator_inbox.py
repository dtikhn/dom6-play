"""Operator messages to a seat while the game runs: `runs/<game>/<nation_file>/operator.md`.

The harness reads the file at the start of every turn, so a running `domplay run` picks up a new message on the
seat's next turn without a restart. Two sections:

- `## New`: shown once, in the next turn message, then moved to `operator.done.md` (and copied into that turn's
  run folder);
- `## Standing`: shown in every turn message until the operator deletes it.

`domplay say` appends dated entries; the operator may also edit the file by hand. Anything under a section heading
counts, so a hand-written line without a `###` entry heading is delivered too.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

NEW, STANDING = "## New", "## Standing"
HEADER = ("# Operator messages\n\n"
          "Read by the harness at the start of every turn of this seat.\n"
          "Under `## New`: shown once in the next turn message, then moved to operator.done.md.\n"
          "Under `## Standing`: shown in every turn message until you delete it.\n\n")


@dataclass
class Delivery:
    new: str = ""        # the body of `## New` as read (entry headings included)
    standing: str = ""   # the body of `## Standing`

    def __bool__(self) -> bool:
        return bool(self.new or self.standing)


def _sections(text: str) -> dict[str, str]:
    """{"## New": body, "## Standing": body}; other `## ` sections and the preamble are ignored."""
    out: dict[str, str] = {}
    cur = None
    buf: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            if cur:
                out[cur] = "".join(buf)
            head = line.strip()
            cur = head if head in (NEW, STANDING) else None
            buf = []
        elif cur:
            buf.append(line)
    if cur:
        out[cur] = "".join(buf)
    return out


class OperatorInbox:
    def __init__(self, seat_dir: Path):
        self.path = Path(seat_dir) / "operator.md"
        self.done = Path(seat_dir) / "operator.done.md"

    def read(self) -> Delivery:
        if not self.path.exists():
            return Delivery()
        s = _sections(self.path.read_text(encoding="utf-8"))
        return Delivery(new=s.get(NEW, "").strip(), standing=s.get(STANDING, "").strip())

    def add(self, text: str, standing: bool = False, turn: int | None = None, now: datetime | None = None) -> Path:
        """Append a dated entry to `## New` (or `## Standing`)."""
        text = text.strip()
        if not text:
            raise ValueError("empty operator message")
        stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
        entry = f"### {stamp}" + (f", game turn {turn}" if turn is not None else "") + f"\n{text}\n"
        old = self.path.read_text(encoding="utf-8") if self.path.exists() else HEADER
        s = _sections(old)
        bodies = {NEW: s.get(NEW, "").strip(), STANDING: s.get(STANDING, "").strip()}
        key = STANDING if standing else NEW
        bodies[key] = (bodies[key] + "\n\n" + entry) if bodies[key] else entry
        self._write(old, bodies[NEW], bodies[STANDING])
        return self.path

    def mark_delivered(self, delivered_new: str, turn: int, run_dir: Path | None = None) -> None:
        """Move what was delivered from `## New` to operator.done.md. Re-reads the file, so an entry the operator
        added while the turn was being played stays for the next turn."""
        if not delivered_new.strip() or not self.path.exists():
            return
        old = self.path.read_text(encoding="utf-8")
        s = _sections(old)
        body = s.get(NEW, "").strip()
        rest = body.replace(delivered_new.strip(), "", 1).strip() if delivered_new.strip() in body else body
        self._write(old, rest, s.get(STANDING, "").strip())
        with self.done.open("a", encoding="utf-8") as f:
            f.write(f"## Delivered with turn {turn}\n\n{delivered_new.strip()}\n\n")
        if run_dir is not None:
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "operator.md").write_text(delivered_new.strip() + "\n", encoding="utf-8")

    def _write(self, old: str, new_body: str, standing_body: str) -> None:
        """Rewrite the two sections, keeping the preamble (the part before the first `## `) as it was."""
        m = re.search(r"^## ", old, flags=re.M)
        pre = old[: m.start()] if m else (old if old.strip() else HEADER)
        text = (pre.rstrip() + "\n\n" + NEW + "\n\n" + (new_body.strip() + "\n\n" if new_body.strip() else "")
                + STANDING + "\n\n" + (standing_body.strip() + "\n" if standing_body.strip() else ""))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")


def operator_text(new: str, standing: str) -> str:
    """The turn message's operator part: standing instructions, then the new message(s)."""
    parts = []
    if standing.strip():
        parts.append("Standing instructions from the operator (they come with every turn until the operator "
                      "withdraws them; you need not copy them into your notes):\n\n" + standing.strip())
    if new.strip():
        parts.append("Message from the operator (new this turn):\n\n" + new.strip())
    return "\n\n".join(parts)
