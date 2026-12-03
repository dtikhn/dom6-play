"""The seat's private notes: the only memory that crosses turns."""
from __future__ import annotations

import shutil
from pathlib import Path


NOTES_BASE = 20000          # characters of notes (and so of the handoff, written into them) on turn 1
NOTES_PER_10_TURNS = 3000   # and this many more for every 10 turns played: a long game has more to carry
DESIGN_NOTE_MAX = 15000     # a design run's strategy note (its standing part has its own limit, STANDING_MAX_CHARS)


def notes_limit(turn: int | None) -> int:
    """20,000 characters, plus 3,000 for every 10 turns played (23,000 from turn 10, 35,000 from turn 50).
    asph1 hit the fixed 12,000 on T40 and T48 and dropped rules it had measured; one came back wrong. Raised from
    12,000 + 1,000 on 2026-11-28 (the user): handoffs were cut short by the limit, and the handoff is the most
    important knowledge a seat carries."""
    return NOTES_BASE + NOTES_PER_10_TURNS * (max(int(turn or 0), 0) // 10)


class NotesStore:
    def __init__(self, path: Path, max_chars: int = NOTES_BASE):
        self.path = Path(path)
        self.max_chars = max_chars
        self.writes = 0

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8") if self.path.exists() else ""

    def write(self, text: str) -> str:
        if len(text) > self.max_chars:
            return f"ERROR: notes are limited to {self.max_chars} characters (got {len(text)}); shorten them"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            shutil.copy(self.path, self.path.with_suffix(".prev.md"))
        self.path.write_text(text, encoding="utf-8")
        self.writes += 1
        return f"notes saved ({len(text)} characters)"


class FindingsStore:
    """The seat's append-only findings file: experiments with their results, CLI findings, decisions with their
    reasons. Outside the notes limit, never rewritten, so a summary at a handoff cannot soften or drop an entry.
    Each entry is one block that starts with `T<turn>:`."""

    def __init__(self, path: Path, max_entry_chars: int = 3000):
        self.path = Path(path)
        self.max_entry_chars = max_entry_chars
        self.appends = 0

    def entries(self) -> list[str]:
        if not self.path.exists():
            return []
        text = self.path.read_text(encoding="utf-8")
        out: list[str] = []
        for line in text.splitlines():
            if line.startswith("T") and ":" in line[:6] and line[1:line.index(":")].isdigit():
                out.append(line)
            elif out and line.strip():
                out[-1] += "\n" + line
        return out

    def append(self, turn: int, text: str) -> str:
        text = text.strip()
        if not text:
            return "ERROR: empty finding"
        if len(text) > self.max_entry_chars:
            return f"ERROR: one finding is limited to {self.max_entry_chars} characters (got {len(text)}); split it"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(f"T{turn}: {text}\n")
        self.appends += 1
        return f"finding {len(self.entries())} recorded"

    def tail(self, n: int = 15) -> str:
        """The last `n` entries, with a line saying how many there are in all; empty when there are none."""
        es = self.entries()
        if not es:
            return ""
        head = (f"Your findings file ({len(es)} entries; " + (f"the last {n}" if len(es) > n else "all")
                + "; `notes read_findings` returns the whole file):")
        return head + "\n\n" + "\n".join(es[-n:])
