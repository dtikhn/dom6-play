"""JSON envelope and error reporting for the CLI."""
from __future__ import annotations

import json
import sys
from typing import Any

SCHEMA_VERSION = 1


class CliError(Exception):
    def __init__(self, code: str, message: str, hint: str = "", exit_code: int = 3, details: list | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.exit_code = exit_code
        self.details = details   # every finding when more than the first error matters


# The full game block (name, date, nation name, era, map, mods, version) only where a reader orients itself; every
# other reply carries turn and nation id (the footer was 13% of all tool output in ai40, E29).
FULL_FOOTER = {"show.summary", "show.brief"}


def compact_game(game: dict) -> dict:
    nation = game.get("nation")
    return {"turn": game.get("turn"), "nation": nation.get("id") if isinstance(nation, dict) else nation}


def emit(command: str, data: Any, warnings: list[dict] | None = None, game: dict | None = None,
         pretty: bool = False, pretty_text: str | None = None) -> None:
    if pretty:
        sys.stdout.write(pretty_text if pretty_text is not None else json.dumps(data, indent=2, default=str) + "\n")
        for w in warnings or []:
            sys.stderr.write(f"warning {w.get('code')}: {w.get('message')}" + (f" ({w['hint']})" if w.get("hint") else "") + "\n")
        return
    env = {"ok": True, "schema_version": SCHEMA_VERSION, "command": command, "data": data,
           "warnings": warnings or []}
    if game:
        env["game"] = game if command in FULL_FOOTER or command.startswith("game.") else compact_game(game)
    sys.stdout.write(json.dumps(env, default=str) + "\n")


def emit_error(e: CliError) -> None:
    err = {"code": e.code, "message": e.message, "hint": e.hint}
    if e.details:
        err["details"] = e.details
    env = {"ok": False, "schema_version": SCHEMA_VERSION, "error": err, "exit_code": e.exit_code}
    sys.stdout.write(json.dumps(env, default=str) + "\n")
