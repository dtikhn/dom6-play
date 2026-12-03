"""Which data set a game or a command uses (plan 20).

`for_game(records, game_dir)`: the turn file's mod records -> (DataSet, warnings). When the mods cannot be found or
compiled, the result is the vanilla data set plus a MOD_DATA_UNAVAILABLE warning: the CLI then behaves exactly as it
did before mod support (the user's rule: vanilla behaviour is kept at all costs), and says so. DOM_MODS_STRICT=1
turns that warning into an error (ModDataUnavailable), for seats that must never play a modded game on vanilla data.

`for_names(text)`: an explicit choice (`--mods`, DOM_MODS) for commands without a turn file: `vanilla`, or mod files
separated by commas (a path, `folder/name.dm`, or a file name found by mods/locate.py).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..staticdata.datasets import VANILLA_SET, DataSet
from .locate import ModRef, find_mod, from_user


class ModDataUnavailable(Exception):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


def strict() -> bool:
    return os.environ.get("DOM_MODS_STRICT", "") not in ("", "0")


def _dataset(refs: list[ModRef]) -> DataSet:
    from .compile import compile_stack
    folder = compile_stack(refs)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    return DataSet(key=manifest["key"], root=folder, mods=manifest["mods"], manifest=manifest)


def for_refs(refs: list[ModRef]) -> DataSet:
    return VANILLA_SET if not refs else _dataset(refs)


def for_game(records: list[dict], game_dir: Path | None = None) -> tuple[DataSet, list[dict]]:
    if not records:
        return VANILLA_SET, []
    names = [r.get("name") or "?" for r in records]
    refs, missing = [], []
    for r in records:
        ref = find_mod(r.get("name") or "", str(r.get("folder") or ""), [game_dir] if game_dir else None)
        if ref is None:
            missing.append(f"{r.get('folder')}/{r.get('name')}")
        else:
            refs.append(ref)
    hint = "install the mod (Steam workshop or the Dominions6 mods folder) or point DOM_MOD_PATH at its folder; " \
           "`dom mods compile <file.dm>` shows compile problems"
    if missing:
        msg = f"the game uses mods {names}; not found on this machine: {missing}. Game data shown is VANILLA, " \
              f"so modded units, spells, items, nations and pretenders are wrong or missing"
        if strict():
            raise ModDataUnavailable(msg, hint)
        return VANILLA_SET, [{"code": "MOD_DATA_UNAVAILABLE", "message": msg, "hint": hint}]
    try:
        ds = _dataset(refs)
    except Exception as e:  # noqa: BLE001 - any compile failure falls back to the old behaviour
        msg = f"the game uses mods {names}; compiling their data failed ({type(e).__name__}: {e}). Game data shown " \
              f"is VANILLA"
        if strict():
            raise ModDataUnavailable(msg, hint) from e
        return VANILLA_SET, [{"code": "MOD_DATA_UNAVAILABLE", "message": msg, "hint": hint}]
    return ds, []


def for_names(text: str) -> DataSet:
    text = (text or "").strip()
    if not text or text.lower() == "vanilla":
        return VANILLA_SET
    refs = []
    for part in [p.strip() for p in text.split(",") if p.strip()]:
        ref = from_user(part)
        if ref is None:
            raise ModDataUnavailable(f"mod {part!r} not found", "give a path to the .dm file, folder/name.dm, or a file "
                                     "name in the mods folder or Steam workshop; DOM_MOD_PATH adds folders")
        refs.append(ref)
    return _dataset(refs)
