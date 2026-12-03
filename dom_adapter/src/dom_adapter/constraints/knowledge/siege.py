"""Siege arithmetic: how fast walls fall.

Each month the walls lose (besiegers' reduction strength - defenders' repair strength) when that is positive, and
gain the difference back when the defenders are stronger. The host logs both numbers: `fortsiege: lnr 11, ss 156,
ds 95 (fds 58), fortdef 1000` was followed by walls 939 (ai40 T30-T33: 61, 56, 52, 93 lost against ss - ds of 61,
56, 52, 93; RE_LOG E29, E44). `fds` is the fort's own part of `ds`.

Per unit (manual, Sieges): reduction = strength squared, repair = strength squared / 2; flyers count double;
for repair mindless units count 1/8, animals and undisciplined units half. The manual gives no scale: one
hundredth fits the logs (E44: ten Jotun Hirdmen and three commanders inside gave ds - fds = 26; srvtest T26:
331 of Ulm took a Bramble Fort's 300 walls in one month against about 600 mostly mindless defenders, E66).
`siegebonus` (Siege Strength +N on rams, Gate Cleaver bearers, golems) adds to reduction; `castledef` to repair.

Everything here is an estimate: the numbers are for a warning, not for a promise.
"""
from __future__ import annotations

from ...model import commander_info as CI
from ...staticdata.loader import STATIC

SCALE = 100
EVIDENCE = "hypothesis: the manual's formula at 1/100, fitted to host logs of two sieges (E44, E66)"


def _num(row: dict, col: str) -> int:
    try:
        return int(row.get(col) or 0)
    except ValueError:
        return 0


def _flag(row: dict, col: str) -> bool:
    return (row.get(col) or "0") not in ("", "0")


def _mount(row: dict) -> int | None:
    m = _num(row, "mountmnr")
    return m if m > 0 else None


def reduction(type_id: int | None, _mounted: bool = True) -> float:
    """One unit's part of the besiegers' strength. A rider's mount counts as a unit of its own: without it the two
    srvtest sieges fall short of the walls they took (112 besiegers, half of them knights, took 221 in a month)."""
    row = STATIC.units.get(type_id) or {}
    v = _num(row, "str") ** 2 / SCALE
    if _flag(row, "flying"):
        v *= 2
    v += _num(row, "siegebonus")
    if _mounted and _mount(row):
        v += reduction(_mount(row), False)
    return v


def repair(type_id: int | None, _mounted: bool = True) -> float:
    """One unit's part of the defenders' strength."""
    row = STATIC.units.get(type_id) or {}
    v = _num(row, "str") ** 2 / (2 * SCALE)
    if _flag(row, "flying"):
        v *= 2
    if CI.is_mindless(type_id):
        v /= 8
    if _flag(row, "animal"):
        v /= 2
    if _flag(row, "undisciplined"):
        v /= 2
    v += _num(row, "castledef")
    if _mounted and _mount(row):
        v += repair(_mount(row), False)
    return v


def total(type_counts: dict[int, int], fn) -> float:
    return sum(fn(t) * n for t, n in type_counts.items())


def months_to_breach(walls: int | None, attack: float, defence: float) -> int | None:
    """Months until the walls are down; None when the defenders repair as fast as the attackers break."""
    if walls is None:
        return None
    if walls <= 0:
        return 0
    net = attack - defence
    if net <= 0:
        return None
    return int(-(-walls // net))


def explain(type_id: int | None) -> dict:
    """A unit's siege numbers and what makes them: for `static unit` and `show commander` (plans/17 A8: the seats
    guessed siege power from unit names; strength, flying and siege bonuses decide it)."""
    row = STATIC.units.get(type_id) or {}
    why = [f"strength {_num(row, 'str')}"]
    if _flag(row, "flying"):
        why.append("flying x2")
    if _num(row, "siegebonus"):
        why.append(f"siege bonus +{_num(row, 'siegebonus')}")
    m = _mount(row)
    if m:
        why.append(f"mount {(STATIC.units.get(m) or {}).get('name') or m} counts too")
    rep = []
    if CI.is_mindless(type_id):
        rep.append("mindless /8")
    if _flag(row, "animal"):
        rep.append("animal /2")
    if _flag(row, "undisciplined"):
        rep.append("undisciplined /2")
    if _num(row, "castledef"):
        rep.append(f"castle defence +{_num(row, 'castledef')}")
    return {"walls_per_month": round(reduction(type_id), 2), "repair_per_month": round(repair(type_id), 2),
            "why": ", ".join(why) + ("; repair: " + ", ".join(rep) if rep else ""), "evidence": EVIDENCE}
