"""State of a game folder from file headers: who is on which turn, whose order
file is fresh or ended, what the ledgers hold. Header reads only, plus one
turn-file parse for the controllers."""
from __future__ import annotations

from pathlib import Path

from ..binio import checksum as cks
from ..binio.cursor import Reader
from ..fileformat.header import file_kind, parse_header
from ..orders import ledger

CONTROLLERS = {1: "human", 2: "ai", 3: "special"}


def read_header(path: Path) -> dict | None:
    p = Path(path)
    if not p.exists():
        return None
    try:
        h = parse_header(Reader(p.read_bytes())).fields()
        h["kind"] = file_kind(parse_header(Reader(p.read_bytes())))
        return h
    except Exception:  # noqa: BLE001 - not a Dominions file
        return None


def is_fresh(trn_h: dict | None, h2_h: dict | None) -> bool:
    """A .2h the host will read for this turn: an order file of the same turn, turnkey and game."""
    return bool(trn_h and h2_h and h2_h.get("file_type") == 0 and h2_h.get("turn") == trn_h.get("turn")
                and h2_h.get("turnkey") == trn_h.get("turnkey") and h2_h.get("gamenbr") == trn_h.get("gamenbr"))


def nation_status(game_dir: Path, stem: str) -> dict:
    trn_p, h2_p = game_dir / f"{stem}.trn", game_dir / f"{stem}.2h"
    th, hh = read_header(trn_p), read_header(h2_p)
    fresh = is_fresh(th, hh)
    out = {
        "file": stem,
        "nation": th.get("nation") if th else None,
        "turn": th.get("turn") if th else None,
        "trn": {"exists": th is not None, "turn": th.get("turn") if th else None, "turnkey": th.get("turnkey") if th else None},
        "h2": {"exists": hh is not None, "kind": hh.get("kind") if hh else None, "turn": hh.get("turn") if hh else None,
               "status": hh.get("status") if hh else None, "compnbr": hh.get("compnbr") if hh else None,
               "checksum_ok": cks.verify(h2_p.read_bytes()) if hh else None},
        "fresh": fresh,
        "ended": bool(fresh and hh.get("status") == 0),
        # whether the position is protected by a password (never the password itself)
        "password_set": bool(th.get("password")) if th else (bool(hh.get("password")) if hh else None),
    }
    led = ledger.load(trn_p)
    out["ledger"] = {"turn": led.get("turn"), "pending": len(led.get("orders", [])),
                     "stale": led.get("turn") is not None and th is not None and led.get("turn") != th.get("turn"),
                     "ends_turn": any(o.get("kind") == "end_turn" for o in led.get("orders", []))}
    return out


def game_status(game_dir: Path, controllers: bool = True) -> dict:
    game_dir = Path(game_dir)
    if not game_dir.is_dir():
        raise FileNotFoundError(f"game folder {game_dir} not found")
    fh = read_header(game_dir / "ftherlnd")
    stems = sorted(p.stem for p in game_dir.glob("*.trn"))
    nations = [nation_status(game_dir, s) for s in stems]
    out = {"game": game_dir.name, "dir": str(game_dir),
           "ftherlnd": {"exists": fh is not None, "turn": fh.get("turn") if fh else None},
           "turn": fh.get("turn") if fh else (nations[0]["turn"] if nations else None),
           "nations": nations}
    if controllers and nations:
        try:
            from .game import load_game
            gs = load_game(game_dir / f"{stems[0]}.trn")
            ctl = {n["id"]: n for n in gs.nations()}
            by_id = {n["nation"]: n for n in nations}
            out["controllers"] = []
            for nid, n in ctl.items():
                c = n.get("controller")
                kind = CONTROLLERS.get(c, "defeated" if isinstance(c, int) and c < 0 else str(c))
                out["controllers"].append({"nation": nid, "name": n.get("name"), "controller": kind,
                                           "file": by_id[nid]["file"] if nid in by_id else None})
            for n in nations:
                c = ctl.get(n["nation"], {}).get("controller")
                n["controller"] = CONTROLLERS.get(c, "defeated" if isinstance(c, int) and c < 0 else None)
            out["winner"] = gs.winner()
            out["game_over"] = out["winner"] is not None
        except Exception as e:  # noqa: BLE001 - controllers are a convenience
            out["controllers_error"] = repr(e)
    out["all_humans_ended"] = all(n["ended"] for n in nations if n.get("controller") in (None, "human")) if nations else False
    return out
