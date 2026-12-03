"""Modded games (dom_adapter plan 20). Nothing here runs for a vanilla game: a game config without `mods` and a
design run without `--mods` leave the environment, the prompt and the manual tool exactly as they were.

A modded game's seats run every `dom` command on the mods' data: the turn file names its mods, and `DOM_MODS` covers
the commands without a turn file (`static`, `pretender`). `DOM_MODS_STRICT=1` makes a missing mod an error instead of
a silent fall back to vanilla data.

Per mod (key = the file name without its version: `Hellenika_v3_00.dm` -> `hellenika`):
  prompts/mods/<key>/rules.md   what the mod changes for every nation (added to the prompt after docs/MODS.md)
  data/<key>/*.txt               the mod's own documents (its changelist): extra sections of the `manual` tool
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from .prompt import PROMPTS, docs_dir

DATA = Path(__file__).resolve().parents[2] / "data"


def mod_key(name: str) -> str:
    stem = Path(name).stem
    return re.sub(r"[_ ]?v?\d[\d_.]*$", "", stem).lower()


def use(mods) -> bool:
    """Point dom_adapter at these mods for this process; False (and nothing done) when there are none."""
    mods = [m for m in (mods or []) if m]
    if not mods:
        return False
    os.environ["DOM_MODS"] = ",".join(mods)
    os.environ["DOM_MODS_STRICT"] = "1"
    from dom_adapter.mods.resolve import for_names
    from dom_adapter.staticdata import datasets
    datasets.request(for_names(os.environ["DOM_MODS"]))
    return True


def fingerprint(mods) -> dict[str, str]:
    """Mod file name -> sha256 of the file the game would load now ("missing" when none is found). A Steam workshop
    update renumbers a mod's entries (hellenika2 T23, 2026-11-30: one spell inserted, every spell id from 2932 +1), so
    orders written before it name other spells when the host reads them after it."""
    from dom_adapter.mods.compile import _file_sha
    from dom_adapter.mods.locate import find_mod
    out = {}
    for m in mods or ():
        ref = find_mod(Path(m).name)
        out[m] = _file_sha(ref) if ref is not None else "missing"
    return out


def mods_text(mods=()) -> str:
    """dom_adapter's docs/MODS.md (how the CLI behaves in a modded game) and each mod's rules file."""
    parts = []
    p = docs_dir() / "MODS.md"
    if p.exists():
        parts.append(p.read_text(encoding="utf-8").strip())
    for m in mods or ():
        r = PROMPTS / "mods" / mod_key(m) / "rules.md"
        if r.exists():
            parts.append(r.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)


def mod_documents(mods=()) -> list[Path]:
    """The mods' own documents (data/<key>/*.txt), searchable through the manual tool."""
    out = []
    for m in mods or ():
        d = DATA / mod_key(m)
        if d.is_dir():
            out += sorted(d.glob("*.txt"))
    return out
