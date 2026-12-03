"""Data sets: which game data the static tables come from (plan 20, mod support).

The vanilla data set is the default and the only one most processes ever see. A modded game (its turn file lists
mods) activates a compiled data set: a folder of tables in the vanilla shapes that holds only the tables the mods
changed; every other table still comes from `staticdata/vanilla/`.

Switching keeps `STATIC` the same object (39 modules import it by name): `activate()` points it at another root and
clears every cache that was built from static data. In a process that never activates a mod data set nothing here
runs, so vanilla behaviour is the old behaviour by construction.

Caches derived from static data register here: `@dataset_cache` on a function (an `lru_cache` that is cleared on a
switch), or `on_switch(fn)` for a module global that has to be reset.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable

_CLEARERS: list[Callable[[], None]] = []


def on_switch(fn: Callable[[], None]) -> Callable[[], None]:
    """Register a reset function, called whenever the active data set changes."""
    _CLEARERS.append(fn)
    return fn


def dataset_cache(fn=None, *, maxsize=None):
    """`functools.lru_cache` whose contents are dropped when the active data set changes."""
    def wrap(f):
        cached = lru_cache(maxsize=maxsize)(f)
        _CLEARERS.append(cached.cache_clear)
        return cached
    return wrap(fn) if fn is not None else wrap


@dataclass
class DataSet:
    """One set of game data. `root` is None for vanilla; else a compiled folder (mods/compile.py)."""
    key: str
    root: Path | None = None
    mods: list[dict] = field(default_factory=list)
    manifest: dict = field(default_factory=dict)
    _internal: dict | None = field(default=None, repr=False)
    _touched: dict | None = field(default=None, repr=False)
    _provenance: dict | None = field(default=None, repr=False)
    _extras: dict | None = field(default=None, repr=False)

    @property
    def is_vanilla(self) -> bool:
        return self.root is None

    @property
    def label(self) -> str:
        return "vanilla" if self.is_vanilla else "+".join(m.get("name", "?") for m in self.mods)

    def _json(self, name: str) -> dict:
        if self.root is None:
            return {}
        p = self.root / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def internal(self, kind: str, eid) -> str | None:
        """The reason a mod entity is hidden machinery (event dummies, helper spells), else None. Never for vanilla."""
        if self.root is None:
            return None
        if self._internal is None:
            self._internal = self._json("internal.json")
        return (self._internal.get(kind) or {}).get(str(eid))

    def touched(self, kind: str, eid) -> set[str]:
        """Aspects of an entity a mod changed ('new' for one the mod created). Empty for vanilla."""
        if self.root is None:
            return set()
        if self._touched is None:
            self._touched = self._json("touched.json")
        return set((self._touched.get(kind) or {}).get(str(eid)) or ())

    def pristine(self, kind: str, eid, *aspects: str) -> bool:
        """True when vanilla knowledge (manual, measurements) still applies to this entity: it exists in vanilla
        and no mod changed any of the named aspects (no aspects: changed at all). Always True for vanilla."""
        if self.root is None:
            return True
        t = self.touched(kind, eid)
        if not t:
            return True
        if "new" in t or "unmodelled" in t or not aspects:
            return False
        return not (t & set(aspects))

    def extras(self, kind: str, eid) -> dict:
        """Mod commands the tables have no column for, as written ({command: value}). Empty for vanilla."""
        if self.root is None:
            return {}
        if self._extras is None:
            self._extras = self._json("extras.json")
        return dict((self._extras.get(kind) or {}).get(str(eid)) or {})

    def provenance(self, kind: str, eid) -> list[dict]:
        """[{mod, line}] of the mod blocks that made or changed the entity. Empty for vanilla."""
        if self.root is None:
            return []
        if self._provenance is None:
            self._provenance = self._json("provenance.json")
        return list((self._provenance.get(kind) or {}).get(str(eid)) or [])


VANILLA_SET = DataSet(key="vanilla")
_current: DataSet = VANILLA_SET
_requested: DataSet | None = None


def request(ds: DataSet | None) -> None:
    """The data set named on the command line (--mods) or in DOM_MODS: active until a turn file names its own."""
    global _requested
    _requested = ds
    activate(ds if ds is not None else VANILLA_SET)    # a command without a turn file never inherits an earlier one's


def requested() -> DataSet | None:
    return _requested


def current() -> DataSet:
    return _current


@dataset_cache
def montags() -> dict[int, set[int]]:
    """unit id -> the monster tags (#montag) a mod gave it; empty for vanilla."""
    if _current.root is None:
        return {}
    ex = _current._json("extras.json").get("unit") or {}
    out = {}
    for uid, e in ex.items():
        tags = e.get("montag")
        if tags is not None:
            out[int(uid)] = {int(t) for t in (tags if isinstance(tags, list) else [tags]) if isinstance(t, (int, float))}
    return out


def hidden(kind: str, eid) -> bool:
    """True for mod machinery (event dummies, helper spells) in the active mod data set; always False for vanilla."""
    return _current.root is not None and bool(_current.internal(kind, eid))


def activate(ds: DataSet) -> DataSet:
    """Make `ds` the active data set; returns the one it replaced. A no-op when it is already active."""
    global _current
    prev = _current
    if ds.key == prev.key:
        return prev
    from .loader import STATIC
    _current = ds
    STATIC._set_root(ds.root)
    for clear in _CLEARERS:
        clear()
    return prev


class use:
    """`with use(ds): ...` activates a data set for a block and restores the previous one."""

    def __init__(self, ds: DataSet):
        self.ds = ds
        self.prev: DataSet | None = None

    def __enter__(self) -> DataSet:
        self.prev = activate(self.ds)
        return self.ds

    def __exit__(self, *exc) -> None:
        activate(self.prev or VANILLA_SET)
