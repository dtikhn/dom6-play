"""Finding a mod's .dm file from what a turn file records (name, folder) or from what a user typed.

The turn file's mod record holds the file name (`Hellenika_v3_00.dm`) and a folder: the Steam workshop item id for a
workshop mod (`3845043202`), the folder under the mods directory otherwise. Search order:
  1. DOM_MOD_PATH (folders separated by os.pathsep; an empty or missing folder turns the search off: tests use it),
  2. extra folders given by the caller (--mod-dir, the game folder),
  3. the user's mods folder (%APPDATA%/Dominions6/mods, DOM6_MODS if set),
  4. Steam workshop content of Dominions 6 (app 2511500) in the Steam libraries found on this machine.
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

APP_ID = "2511500"


@dataclass(frozen=True)
class ModRef:
    name: str
    folder: str
    path: Path

    def stat_key(self) -> str:
        st = self.path.stat()
        return f"{self.name}|{self.folder}|{st.st_size}|{st.st_mtime_ns}"

    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


def _steam_libraries() -> list[Path]:
    roots = []
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        v = os.environ.get(env)
        if v:
            roots.append(Path(v) / "Steam" / "steamapps")
    libs: list[Path] = []
    for r in roots:
        if r.is_dir():
            libs.append(r)
            vdf = r / "libraryfolders.vdf"
            if vdf.exists():
                for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="replace")):
                    p = Path(m.group(1).replace("\\\\", "\\")) / "steamapps"
                    if p.is_dir() and p not in libs:
                        libs.append(p)
    return libs


def search_dirs(extra: list[Path] | None = None) -> list[Path] | None:
    """Where to look, in order. None when DOM_MOD_PATH names no existing folder (the search is off)."""
    env = os.environ.get("DOM_MOD_PATH")
    if env is not None:
        dirs = [Path(p) for p in env.split(os.pathsep) if p]
        dirs = [d for d in dirs if d.is_dir()]
        return (dirs + [Path(e) for e in extra or []]) or None
    dirs = [Path(e) for e in extra or []]
    mods = os.environ.get("DOM6_MODS")
    if mods:
        dirs.append(Path(mods))
    appdata = os.environ.get("APPDATA")
    if appdata:
        dirs.append(Path(appdata) / "Dominions6" / "mods")
    for lib in _steam_libraries():
        dirs.append(lib / "workshop" / "content" / APP_ID)
    return dirs


def find_mod(name: str, folder: str = "", extra: list[Path] | None = None) -> ModRef | None:
    """The .dm file of a mod record, or None when it is not on this machine."""
    dirs = search_dirs(extra)
    if not dirs:
        return None
    for d in dirs:
        for cand in ([d / folder / name] if folder else []) + [d / name]:
            if cand.is_file():
                return ModRef(name, folder, cand)
    # a mods folder may hold the file one level down under another folder name
    for d in dirs:
        if d.is_dir():
            for cand in d.glob(f"*/{name}"):
                if cand.is_file():
                    return ModRef(name, cand.parent.name if folder == "" else folder, cand)
    return None


def from_user(text: str, extra: list[Path] | None = None) -> ModRef | None:
    """A mod given on the command line: a path to a .dm, `folder/name.dm`, or a bare file name."""
    p = Path(text)
    if p.is_file():
        return ModRef(p.name, p.parent.name, p.resolve())
    if "/" in text or "\\" in text:
        folder, _, name = text.replace("\\", "/").rpartition("/")
        return find_mod(name, folder, extra)
    name = text if text.lower().endswith(".dm") else f"{text}.dm"
    return find_mod(name, "", extra)
