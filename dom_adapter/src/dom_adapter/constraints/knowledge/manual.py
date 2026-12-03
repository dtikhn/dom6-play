"""The official manual's nation chapter (data/manual_nations.json, built by
tools/extract_manual_nations.py): per nation the fort family, fort surcharge,
temple and lab prices, and per recruitable unit its gold, resources,
recruitment points ("Rec": commander points for commanders) and where it can be
recruited. The manual documents the game's own data; values are hypotheses for
6.37 until a snapshot or host run confirms them, and are treated as confirmed
where they agree with an independent source (the exe's data tables).
"""
from __future__ import annotations

from functools import lru_cache

from . import measured


@lru_cache(maxsize=None)
def _nations() -> dict[str, dict]:
    try:
        return measured.load_json("manual_nations.json").get("nations", {})
    except FileNotFoundError:
        return {}


def nation(nid: int | None) -> dict | None:
    """The manual's entry for a nation; None in a mod data set when the mods changed the nation's recruits or
    buildings (the manual describes vanilla; plan 20)."""
    if nid is None:
        return None
    from ...staticdata import datasets
    ds = datasets.current()
    if not ds.is_vanilla and not ds.pristine("nation", nid, "recruits", "buildings", "era"):
        return None
    return _nations().get(str(nid))


@lru_cache(maxsize=None)
def _units(nid: int) -> dict[int, dict]:
    e = _nations().get(str(nid))
    return {u["id"]: u for u in (e or {}).get("units", []) if u.get("id") is not None}


def unit(nid: int | None, uid: int) -> dict | None:
    if nid is None:
        return None
    from ...staticdata import datasets
    ds = datasets.current()
    if not ds.is_vanilla and (not ds.pristine("unit", uid, "cost") or nation(nid) is None):
        return None
    return _units(nid).get(uid)


def units(nid: int | None) -> list[dict]:
    return list((nation(nid) or {}).get("units", []))


def buildings(nid: int | None) -> dict:
    return (nation(nid) or {}).get("buildings", {})


def source(nid: int | None) -> str:
    e = nation(nid)
    return f"manual {e['section']} (p{e.get('page')})" if e else "manual"
