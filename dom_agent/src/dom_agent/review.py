"""Turn snapshots and GUI review.

After the agents have played a turn, the whole game folder (without the big
`.d6m` map images) is copied to `runs/<game>/turns/tNNN/`. `domplay export`
turns such a snapshot back into a game folder under the save directory, so
the turn can be opened in Dominions 6 like any other game: pick the nation,
look at the orders the agent gave, open the battle reports of that turn.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .config import GameConfig
from .prompt import _order_text, host_report

SKIP_SUFFIXES = (".d6m", ".bak", ".tmp")


def snapshot_dir(cfg: GameConfig, turn: int) -> Path:
    return cfg.runs_dir / "turns" / f"t{turn:03d}"


def snapshot_turn(cfg: GameConfig, turn: int, note: str = "") -> Path:
    """Copy the game folder as it is now (orders written) into the archive; overwrites."""
    dst = snapshot_dir(cfg, turn)
    dst.mkdir(parents=True, exist_ok=True)
    for p in cfg.game_dir.iterdir():
        if p.is_file() and p.suffix not in SKIP_SUFFIXES:
            shutil.copy(p, dst / p.name)
    if note:
        (dst / "note.txt").write_text(note, encoding="utf-8")
    return dst


def list_snapshots(cfg: GameConfig) -> list[int]:
    d = cfg.runs_dir / "turns"
    if not d.exists():
        return []
    return sorted(int(p.name[1:]) for p in d.iterdir() if p.is_dir() and p.name.startswith("t") and p.name[1:].isdigit())


def export_turn(cfg: GameConfig, turn: int, name: str | None = None, save_dir: Path | None = None,
                force: bool = False) -> Path:
    """Build `<save>/<name>/` from the snapshot of `turn` plus the map images of the live game."""
    src = snapshot_dir(cfg, turn)
    if not src.exists():
        raise FileNotFoundError(f"no snapshot of turn {turn}: {src} (have {list_snapshots(cfg)})")
    # the map images come from the live game folder; without them the copy does not load
    maps = sorted(cfg.game_dir.glob("*.d6m")) if cfg.game_dir.is_dir() else []
    if not maps:
        what = "has no .d6m map images" if cfg.game_dir.is_dir() else "does not exist"
        raise FileNotFoundError(
            f"live game folder {cfg.game_dir} {what}; the save dir {cfg.save_dir} comes from {cfg.save_dir_source}. "
            "Set save_dir in the game's toml, or clear DOM6_SAVE in this shell.")
    name = name or f"{cfg.name}_t{turn:02d}"
    dest = (save_dir or cfg.save_dir) / name
    if dest.exists():
        if not force:
            raise FileExistsError(f"{dest} exists; use --force to replace it")
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for p in src.iterdir():
        if p.is_file() and p.name not in ("note.txt", "host.json"):
            shutil.copy(p, dest / p.name)
    for p in maps:
        shutil.copy(p, dest / p.name)
    (dest / "REVIEW.txt").write_text(review_text(cfg, turn, src), encoding="utf-8")
    return dest


def _ledger_line(o: dict) -> str:
    return (f"cnr {o['cnr']}: " if "cnr" in o else "") + _order_text(o)


def review_text(cfg: GameConfig, turn: int, src: Path) -> str:
    """REVIEW.txt: what each nation ordered this turn (its ledger) and what the host did with it,
    to check against what the GUI shows."""
    host = json.loads((src / "host.json").read_text(encoding="utf-8")) if (src / "host.json").exists() else None
    ids = {n.get("file"): n.get("nation") for n in (host or {}).get("nations_before") or []}
    out = [f"Review copy of game {cfg.name}, turn {turn}, made from {src}.",
           "Open it in Dominions 6 like any game (the folder name is what the game list shows).",
           "Changes you make here do not touch the real game.", ""]
    for led in sorted(src.glob("*.orders.json")):
        nation = led.name[: -len(".orders.json")]
        orders = json.loads(led.read_text(encoding="utf-8")).get("orders") or []
        out.append(f"== {nation}" + (f" (nation {ids[nation]})" if ids.get(nation) is not None else "") + " ==")
        out.append("Orders the agent gave, in the order it gave them (a later order for the same commander replaces the earlier):")
        out += [f"  {i}. {_ledger_line(o)}" for i, o in enumerate(orders, 1)] or ["  (none)"]
        out.append("")
        if host is None:
            out.append("Not hosted by the service (no host.json): there is no host verdict for this turn.")
        else:
            # older host.json files lack the written order per candidate: take it from the ledger
            last = {o["cnr"]: o for o in orders if "cnr" in o}
            for r in host.get("rejected_orders") or []:
                for c in r.get("candidates") or []:
                    if c.get("file") == nation and not c.get("written") and c.get("cnr") in last:
                        c["written"] = last[c["cnr"]]
            out.append(host_report(host, nation, nation_id=ids.get(nation)))
        out.append("")
    return "\n".join(out) + "\n"


def turn_report(cfg: GameConfig, turn: int) -> dict:
    """What happened in that turn, for `domplay export` to print."""
    out = {"turn": turn, "seats": {}}
    for seat in cfg.llm_seats():
        d = cfg.runs_dir / seat.nation_file / f"t{turn:03d}"
        if (d / "usage.json").exists():
            u = json.loads((d / "usage.json").read_text(encoding="utf-8"))
            out["seats"][seat.nation_file] = {k: u.get(k) for k in ("outcome", "tool_calls", "cost_usd", "ended")}
    host = snapshot_dir(cfg, turn) / "host.json"
    if host.exists():
        out["host"] = json.loads(host.read_text(encoding="utf-8"))
    return out
