"""Per-turn archive: JSONL transcript, readable call log, JSON side files."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

_WRITE_LOCK = threading.Lock()   # the claude-code backend also logs from the MCP server's thread


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class TurnLog:
    def __init__(self, run_dir: Path):
        self.dir = Path(run_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.transcript = self.dir / "transcript.jsonl"
        self.calls = self.dir / "calls.log"

    def event(self, ev: str, **fields) -> None:
        line = json.dumps({"t": now(), "ev": ev, **fields}, default=str) + "\n"
        with _WRITE_LOCK, self.transcript.open("a", encoding="utf-8") as f:
            f.write(line)

    def call_line(self, line: str) -> None:
        with _WRITE_LOCK, self.calls.open("a", encoding="utf-8") as f:
            f.write(f"{now()}  {line}\n")

    def save_json(self, name: str, data) -> None:
        (self.dir / name).write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

    def read_events(self) -> list[dict]:
        if not self.transcript.exists():
            return []
        return [json.loads(l) for l in self.transcript.read_text(encoding="utf-8").splitlines() if l.strip()]
