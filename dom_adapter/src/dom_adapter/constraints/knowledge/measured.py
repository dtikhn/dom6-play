"""Values measured against the game, shipped as data/measured/<topic>.json.

Each file is {"entries": [{"key": ..., "value": ..., "evidence": "confirmed",
"source": "...", "date": "YYYY-MM-DD", "exe": "6.37", ...}]}. Entries are
written by the oracle experiments (tools/oracle/promote.py) and reviewed by
hand; the `source` names the experiment or RE_LOG entry that produced them.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..evidence import CONFIRMED, Fact

DATA = Path(__file__).resolve().parent.parent / "data"
MEASURED = DATA / "measured"


@lru_cache(maxsize=None)
def _table(topic: str) -> dict[str, dict]:
    p = MEASURED / f"{topic}.json"
    if not p.exists():
        return {}
    doc = json.loads(p.read_text(encoding="utf-8"))
    return {e["key"]: e for e in doc.get("entries", [])}


def _applies(topic: str, key: str) -> bool:
    """In a mod data set a measurement about a nation, unit or site the mods changed is not used (plan 20)."""
    from ...staticdata import datasets
    ds = datasets.current()
    if ds.is_vanilla:
        return True
    parts = key.split(":")

    def num(i):
        try:
            return int(parts[i].split("->")[0])
        except (IndexError, ValueError):
            return None
    if topic == "prices" and len(parts) >= 2:
        n = num(1)
        if n is not None and not ds.pristine("nation", n, "buildings", "economy", "recruits"):
            return False
        if parts[0] == "recruit":
            u = num(2)
            return u is None or ds.pristine("unit", u, "cost")
        return True
    if topic == "site_recruits" and parts[0] == "site":
        s, u = num(1), num(3)
        return (s is None or ds.pristine("site", s, "recruits")) and (u is None or ds.pristine("unit", u, "cost"))
    if topic == "poptypes" and len(parts) >= 4 and parts[2] == "unit":
        u = num(3)
        return u is None or ds.pristine("unit", u, "cost")
    return True


def entry(topic: str, key: str) -> dict | None:
    e = _table(topic).get(key)
    return e if e is None or _applies(topic, key) else None


def get(topic: str, key: str) -> Fact | None:
    e = entry(topic, key)
    if e is None:
        return None
    return Fact(e.get("value"), e.get("evidence", CONFIRMED), e.get("source", f"measured {topic}:{key}"))


def entries(topic: str) -> list[dict]:
    return [e for e in _table(topic).values() if _applies(topic, e["key"])]


def load_json(name: str) -> dict:
    """A non-measured data file (forts.json, buildings.json)."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def host_status(code: str) -> str | None:
    """'enforced' when the host was seen rejecting or dropping what rule `code` forbids, 'accepted' when it
    carried it out (a GUI rule the host does not police), None when not measured (host_matrix.json)."""
    e = entry("host_matrix", code)
    return e.get("value") if e else None


def rule_evidence(code: str, default: str) -> str:
    """Evidence a rule declares: confirmed once the host was seen enforcing it ('enforced': the order was rejected
    or dropped; 'reverted': it was read back as defend and did nothing), else `default`."""
    return CONFIRMED if host_status(code) in ("enforced", "reverted") else default


def field_evidence(key: str, default: str) -> tuple[str, str]:
    """(evidence, source) of a decoded field's meaning (format_bits.json)."""
    e = entry("format_bits", key)
    return (e.get("evidence", default), e.get("source", "")) if e else (default, "")
