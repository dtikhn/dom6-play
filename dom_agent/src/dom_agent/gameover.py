"""Is the game over? A won game is not played on: no seat turn is started and nothing is hosted.

Three sources, first hit wins:
  1. `dom game status`: `game_over` / `winner` (when the CLI reports them);
  2. the marker `runs/<game>/game_over.json`, written when the service saw the end;
  3. the host log of the hosting that made the current turn: `Game Victory: 53 [Asphodel, Carrion Woods]`
     (asph1: `host_t52.log`, the game went on to turn 53 and the seat played on).
A seat whose nation is defeated is skipped; when every LLM seat is defeated the service stops too.

When the game is won no turn is played for orders, but every seat gets one last look (`play_final_turns`): it reads
the victory turn and writes its final notes. The CLI refuses every order on that turn (GAME_OVER), so nothing can
be sent; `[game] final_notes = false` turns it off.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from dataclasses import replace
from pathlib import Path
from typing import Callable

VICTORY_RE = re.compile(r"Game Victory:\s*(-?\d+)\s*(?:\[([^\]]*)\])?")
MARKER = "game_over.json"


def victory_in_host_log(path: Path) -> dict | None:
    """The winner named by a host log, or None. The line is near the end of a long log, so the tail is read first."""
    try:
        with Path(path).open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 4_000_000))
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    m = None
    for m in VICTORY_RE.finditer(text):
        pass
    if m is None:
        return None
    name = (m.group(2) or "").split(",")[0].strip() or None
    return {"winner": int(m.group(1)), "name": name, "source": f"host log {Path(path).name}"}


def from_status(st: dict) -> dict | None:
    w = st.get("winner")
    if isinstance(w, dict) and w.get("id") is not None:
        return {"winner": w["id"], "name": w.get("name"), "source": "dom game status"}
    if isinstance(w, int) and 0 <= w < 255:
        return {"winner": w, "name": None, "source": "dom game status"}
    if st.get("game_over"):
        return {"winner": None, "name": None, "source": "dom game status"}
    return None


def from_host_result(data: dict) -> dict | None:
    v = data.get("victory")
    if isinstance(v, dict) and (v.get("winner") is not None or v.get("nation") is not None):
        return {"winner": v.get("winner", v.get("nation")), "name": v.get("name"), "source": "host result"}
    if isinstance(v, int):
        return {"winner": v, "name": None, "source": "host result"}
    return None


def read_marker(runs_dir: Path) -> dict | None:
    p = Path(runs_dir) / MARKER
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_marker(runs_dir: Path, over: dict, turn: int | None) -> dict:
    rec = {**over, "turn": turn, "noted": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    Path(runs_dir).mkdir(parents=True, exist_ok=True)
    (Path(runs_dir) / MARKER).write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return rec


def detect(runs_dir: Path, st: dict) -> dict | None:
    """The end of the game as far as the files tell, or None. `st` is the data of `dom game status`."""
    over = from_status(st)
    if over:
        return over
    mark = read_marker(runs_dir)
    turn = st.get("turn")
    if mark and (mark.get("turn") is None or turn is None or turn >= mark["turn"]):
        return mark
    if isinstance(turn, int):
        return victory_in_host_log(Path(runs_dir) / f"host_t{turn - 1}.log")
    return None


def describe(over: dict) -> str:
    who = over.get("name") or (f"nation {over['winner']}" if over.get("winner") is not None else "a nation")
    return f"{who} has won" + (f" (nation {over['winner']})" if over.get("name") and over.get("winner") is not None else "")


def defeated_files(st: dict) -> set[str]:
    """Nation files whose nation is out of the game. `controllers` has it today; the per-nation value may follow."""
    out = {c.get("file") for c in st.get("controllers") or [] if c.get("controller") == "defeated" and c.get("file")}
    out |= {n.get("file") for n in st.get("nations") or [] if n.get("controller") == "defeated"}
    return out


FINAL_TOOL_CALLS = 60       # a final turn reads and writes notes; it needs far less than a played turn


def final_directive(over: dict, turn: int | None) -> str:
    return (f"THE GAME IS OVER: {describe(over)}" + (f" at turn {turn}" if turn is not None else "") + ". "
            "This is your last look at the game. There is no next turn and the CLI refuses every order, so give "
            "none and do not run `write`. Read how it ended (`show brief`, the battles and events of this turn that "
            "matter), then write your final notes with notes(\"write\", ...): how the game ended for you and why, "
            "what worked, what did not, what you would do differently from the start, and what you learned about "
            "the other players. Then stop.")


def play_final_turns(cfg, seats, over: dict, turn: int | None, log: Callable[[str], None],
                     backend_for: Callable | None = None, play: Callable | None = None) -> dict[str, str]:
    """Each seat whose turn file is the last turn reads it and writes its final notes (a turn without orders,
    archived like any other under runs/<game>/<nation>/tNNN/). Played once: a seat that has this turn's archive
    is skipped, so a restart does not play it again. Returns seat -> outcome."""
    from .gamefiles import seat_status
    from .player import AlreadyPlayed, play_turn
    play = play or play_turn
    out: dict[str, str] = {}
    if not getattr(cfg, "final_notes", True):
        return out
    for seat in seats:
        key = seat.nation_file
        st = seat_status(cfg.game_dir, key)
        if not st.get("trn_exists") or (turn is not None and st.get("turn") != turn):
            out[key] = "no last turn file"
            continue
        if (Path(cfg.runs_dir) / key / f"t{st.get('turn'):03d}" / "usage.json").exists():
            out[key] = "already played"          # checked before a backend is made: a restart costs nothing
            continue
        last = replace(seat, max_tool_calls=min(seat.max_tool_calls, FINAL_TOOL_CALLS), study_tool_calls=0)
        kw = {"backend": backend_for(seat)} if backend_for else {}
        try:
            rep = play(cfg, last, directive=final_directive(over, st.get("turn")), **kw)
            out[key] = rep.outcome
            log(f"seat {key} turn {st.get('turn')}: final notes written (outcome {rep.outcome})")
        except AlreadyPlayed:
            out[key] = "already played"
        except Exception as e:  # noqa: BLE001 - the game is over; a failed final turn is only logged
            out[key] = f"failed: {e!r}"
            log(f"seat {key} turn {st.get('turn')}: final notes failed: {e!r}")
    return out
