"""Header-level facts about the files in a game folder (used by the harness, never by the model)."""
from __future__ import annotations

from pathlib import Path

from dom_adapter.binio.cursor import Reader
from dom_adapter.fileformat.header import parse_header


def header(path: Path) -> dict | None:
    p = Path(path)
    if not p.exists():
        return None
    try:
        return parse_header(Reader(p.read_bytes()))
    except Exception:  # noqa: BLE001 - a half-written or foreign file is "no header"
        return None


def turn_of(path: Path) -> int | None:
    h = header(path)
    return h.get("turn") if h else None


def seat_status(game_dir: Path, nation_file: str) -> dict:
    """turn of the .trn, whether the .2h is fresh for that turn and whether it is ended."""
    trn = game_dir / f"{nation_file}.trn"
    h2 = game_dir / f"{nation_file}.2h"
    ht, hh = header(trn), header(h2)
    fresh = bool(ht and hh and hh.get("file_type") == 0 and hh.get("turn") == ht.get("turn")
                 and hh.get("turnkey") == ht.get("turnkey") and hh.get("gamenbr") == ht.get("gamenbr"))
    return {
        "nation_file": nation_file,
        "trn": str(trn), "trn_exists": ht is not None, "turn": ht.get("turn") if ht else None,
        "nation": ht.get("nation") if ht else None,
        "h2_exists": hh is not None, "h2_turn": hh.get("turn") if hh else None,
        "fresh": fresh,
        "ended": fresh and hh.get("status") == 0,
    }
