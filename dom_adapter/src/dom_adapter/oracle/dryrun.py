"""Dry run: host a copy of a game folder and report what the host would do with the
current order files, without touching the real game.

The copy lives under a scratch root (`$DOM6_DRYRUN`, else
%LOCALAPPDATA%/dom_adapter/dryrun), never inside the save directory. Hosting
there yields the host's own verdicts: rejected commander orders (with the
lnr/myland/myfort/lab/sneaking flags), cheat-detection deltas (the gold and
gems the host thinks were conjured: a price oracle), stale nations, and, by
comparing the turn files before and after, the recruits the host dropped and
the buildings that started.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..model.game import GameState, load_game
from .game_exe import HostResult, game_running, host_game

GAME_SUFFIXES = (".trn", ".2h", ".map", ".d6m")
GAME_FILES = ("ftherlnd",)


def scratch_root(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit)
    if os.environ.get("DOM6_DRYRUN"):
        return Path(os.environ["DOM6_DRYRUN"])
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(base) / "dom_adapter" / "dryrun"


def _is_relative_to(a: Path, b: Path) -> bool:
    try:
        a.resolve().relative_to(b.resolve())
        return True
    except ValueError:
        return False


def copy_game(src: Path, root: Path) -> Path:
    """Copy the game's files (turns, orders, maps, ftherlnd; never the ledgers) to root/<game>/."""
    src = Path(src)
    root = Path(root)
    if _is_relative_to(root, src.parent):
        raise ValueError(f"scratch root {root} lies inside the save directory {src.parent}; refusing")
    dst = root / src.name
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for f in src.iterdir():
        if f.is_file() and (f.suffix in GAME_SUFFIXES or f.name in GAME_FILES):
            shutil.copy(f, dst / f.name)
    return dst


def snapshot(gdir: Path, orders: bool = False) -> dict[str, dict]:
    """Per nation file: what the dry run compares before and after hosting. With `orders`, the
    treasury and recruitment queues come from the nation's order file when it is fresh (they are
    what this turn's orders changed); everything else from the turn file."""
    out = {}
    for trn in sorted(Path(gdir).glob("*.trn")):
        try:
            gs = load_game(trn)
        except Exception as e:  # noqa: BLE001 - a broken turn file is reported, not fatal
            out[trn.stem] = {"error": repr(e)}
            continue
        od = None
        h2 = trn.with_suffix(".2h")
        if orders and h2.exists():
            try:
                from ..model.game import load_orders
                cand = load_orders(h2)
                if cand.turn == gs.turn:
                    od = cand
            except Exception:  # noqa: BLE001 - unreadable order file: use the turn file
                od = None
        out[trn.stem] = _nation_view(gs, od)
    return out


def _nation_view(gs: GameState, od: GameState | None = None) -> dict:
    src = od or gs
    t = src.treasury()
    queues = {}
    buildings = {}
    for p in src.provinces():
        if p["owner"]["id"] != gs.nation:
            continue
        q = p["recruitment"]
        queues[p["id"]] = sorted(u["unit"]["id"] for u in q.get("units", []) + q.get("commanders", []))
    for p in gs.provinces():
        if p["owner"]["id"] != gs.nation:
            continue
        buildings[p["id"]] = {"temple": p["temple"], "fort_type": p["fort_type"], "under_construction": p["under_construction"],
                              "lab": p.get("lab"), "defence": p["defence"]}
    units = {}
    for u in gs.units():
        if u["nation"] == gs.nation:
            units[(u["location"], u["type"]["id"])] = units.get((u["location"], u["type"]["id"]), 0) + 1
    return {"nation": gs.nation, "turn": gs.turn, "gold": t.get("gold"), "gems": t.get("gems", {}),
            "queues": queues, "buildings": buildings, "units": units,
            "orders": {c["cnr"]: c["order"]["code"] for c in gs.commanders(own_only=True)},
            "names": {c["name"]: c["cnr"] for c in gs.commanders(own_only=True)}}


def _dropped_recruits(before: dict, after: dict) -> list[dict]:
    """Queued units that neither stayed queued nor appeared in the province."""
    out = []
    for pid, queued in before.get("queues", {}).items():
        still = list(after.get("queues", {}).get(pid, []))
        for unit in queued:
            if unit in still:
                still.remove(unit)
                continue
            appeared = after.get("units", {}).get((pid, unit), 0) - before.get("units", {}).get((pid, unit), 0)
            if appeared > 0:
                after["units"][(pid, unit)] -= 1
                continue
            out.append({"province": pid, "unit": unit})
    return out


def compare(before: dict, after: dict) -> dict:
    if "error" in before or "error" in after:
        return {"error": before.get("error") or after.get("error")}
    gems_delta = {p: (after["gems"].get(p, 0) or 0) - (before["gems"].get(p, 0) or 0) for p in before["gems"]}
    started = []
    for pid, b in before["buildings"].items():
        a = after["buildings"].get(pid)
        if a and (a["temple"] != b["temple"] or a["fort_type"] != b["fort_type"] or a["under_construction"] != b["under_construction"]
                  or a.get("lab") != b.get("lab")):
            started.append({"province": pid, "before": b, "after": a})
    return {"nation": before["nation"], "turn_before": before["turn"], "turn_after": after["turn"],
            "gold_before": before["gold"], "gold_after": after["gold"], "gold_delta": (after["gold"] or 0) - (before["gold"] or 0),
            "gems_delta": {p: d for p, d in gems_delta.items() if d},
            "dropped_recruits": _dropped_recruits(before, dict(after, units=dict(after["units"]))),
            "buildings_changed": started}


@dataclass
class DryrunResult:
    ok: bool
    scratch: Path
    host: HostResult
    nations: dict[str, dict] = field(default_factory=dict)
    turn_before: int | None = None
    turn_after: int | None = None

    def as_dict(self, with_log: bool = False) -> dict:
        d = {"ok": self.ok, "scratch": str(self.scratch), "turn_before": self.turn_before, "turn_after": self.turn_after,
             "hosted": self.host.hosted, "rejected_orders": self.host.rejected_orders, "illegal_moves": self.host.illegal_moves,
             "cheat_warnings": self.host.cheat_warnings, "stale_nations": self.host.stale_nations, "stale_names": self.host.stale_names,
             "unreadable_2h": self.host.unreadable_2h, "cd_key_violations": self.host.cd_key_violations,
             "illegal_recruits": self.host.illegal_recruits,
             "events": self.host.events, "nations": self.nations}
        if with_log:
            d["log"] = self.host.log
        return d


def dryrun(save_dir: Path, game: str, *, timeout: int = 900, keep: bool = False, root: Path | None = None) -> DryrunResult:
    if game_running():
        raise RuntimeError("Dominions6.exe is already running; close the game (or wait for the other host) first")
    rt = scratch_root(root)
    dst = copy_game(Path(save_dir) / game, rt)
    try:
        before = snapshot(dst, orders=True)
        res = host_game(rt, game, timeout=timeout)
        after = snapshot(dst)
        nations = {nf: compare(before[nf], after.get(nf, {"error": "no turn file after hosting"})) for nf in before}
        names = {}
        for nf, v in before.items():
            for name, cnr in v.get("names", {}).items():
                names.setdefault(name, []).append({"file": nf, "cnr": cnr})
        for r in res.rejected_orders + res.illegal_moves:
            r["candidates"] = names.get(r["who"].split(" the ")[0], [])
        turns_b = [v["turn"] for v in before.values() if "turn" in v]
        turns_a = [v["turn"] for v in after.values() if "turn" in v]
        ok = res.ok and not res.rejected_orders and not res.illegal_moves and not res.cheat_warnings and not res.cd_key_violations and \
            not any(n.get("dropped_recruits") for n in nations.values() if "error" not in n)
        return DryrunResult(ok, dst, res, nations, max(turns_b) if turns_b else None, max(turns_a) if turns_a else None)
    finally:
        if not keep and dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
