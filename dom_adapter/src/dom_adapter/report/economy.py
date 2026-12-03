"""Gold and gems per turn: last turn's income from the score-graph row, upkeep and site gems computed.

Income and gem income are read from the player's own statistics row (RE_LOG E24). In the cc20 run
the gem income equals the change of the gem pool on every seat-turn (38/38); gold changes match
income minus the upkeep below within 50 gold on 29 of 38 seat-turns (mean -7), the rest being
plunder, events and unexplained losses up to 165 (`tools/check_stats.py`). Upkeep is the manual's
rule (3.4.2): gold cost / 15 per unit, sacred units and slaves / 30, charged on the units present
after recruitment, so this turn's queued recruits count; "most summoned units" cost nothing, which
this sum does not know (hypothesis). A mount is its own unit record and its cost is part of the
rider's price, so it is counted.
"""
from __future__ import annotations

from ..fileformat.kingdom import GEM_PATHS
from ..staticdata.costs import unit_gold_cost
from ..staticdata.loader import STATIC

GEM_COLS = dict(zip("FAWESDNGB", GEM_PATHS))
STATS_SOURCE = "own score-graph row in the turn file (RE_LOG E24)"
UPKEEP_SOURCE = "manual 3.4.2: gold cost / 15, sacred and slaves / 30; summoned units counted"


def _flag(row: dict, col: str) -> bool:
    return (row.get(col) or "0") not in ("", "0")


def unit_upkeep(uid: int, nation: int | None) -> float:
    row = STATIC.units.get(uid) or {}
    cost = unit_gold_cost(uid, nation) or 0
    # a mod's #addupkeep N: "upkeep as if the unit cost N more" (modding manual); Hellenika's megaliths cancel theirs
    from ..staticdata import datasets
    add = datasets.current().extras("unit", uid).get("addupkeep") if not datasets.current().is_vanilla else None
    if isinstance(add, (int, float)):
        cost = max(0, cost + add)
    return cost / (30 if _flag(row, "holy") or _flag(row, "slave") else 15)


def _dead(u: dict) -> bool:
    """A commander killed this month: its record keeps the province it fell in with hp below 0. Older dead records
    (off the map) stay counted: hellenika_test's dead pretender was not charged (Makedon T5-T11 exact without it),
    cc20's and cc35's fit better with them (plan 21: open)."""
    hp, loc = u.get("hp"), u.get("location")
    return hp is not None and hp < 0 and loc is not None and loc >= 0


def mercenary_units(ctx) -> set[int]:
    """Unit ids of the companies we hire: the boss and the units in its squads. Their pay is the contract, not
    upkeep (hellenika_test T12-T14: Bernard's Brave Men, 50 Pikeneers and a Captain, about 34 gold a month on
    the manual's rule, were not charged)."""
    try:
        mercs = ctx.gs.mercenaries()
    except Exception:            # noqa: BLE001 - a turn file without the section
        return set()
    bosses = {(m.get("boss") or {}).get("cnr") for m in mercs if (m.get("hired_by") or {}).get("id") == ctx.nation}
    out: set[int] = set()
    for cnr in bosses - {None}:
        c = ctx.commander(cnr)
        if c and c.get("unit"):
            out.add(c["unit"]["id"])
            out.update(i for s in c.get("squads") or [] for i in s["units"])
    return out


def upkeep(ctx, queues: dict | None = None) -> dict:
    """Next hosting's upkeep: every own unit (commanders and mounts included), from the order-file state
    when there is one, plus the recruits queued (`queues`: province id -> `queue_of` groups). Commanders killed this
    month and hired mercenaries (ulm60: 35 -> 41 of 75 seat-turns within 50 gold) are left out."""
    mercs = mercenary_units(ctx)
    units = sum(unit_upkeep(u["type"]["id"], ctx.nation) for u in ctx.own_units.values()
                if not _dead(u) and u["id"] not in mercs and u.get("mount_of") not in mercs)
    queued = sum(unit_upkeep(g["unit"]["id"], ctx.nation) * g["count"] for q in (queues or {}).values() for g in q)
    return {"gold": round(units + queued), "units_gold": round(units), "queued_gold": round(queued),
            "units": len(ctx.own_units), "evidence": "hypothesis", "source": UPKEEP_SOURCE}


def last_turn(gs) -> dict | None:
    """Last turn's provinces, forts, gross income and gem income, with the five rows before for trends."""
    rows = gs.statistics()
    if not rows or (len(rows) == 1 and rows[0]["turn"] == 0 and not rows[0]["provinces"]):
        return None     # turn 1: one empty row, no month behind (hellenika2 T1 showed "income 0", "other -6" gems)
    last = rows[-1]
    return {"turn": last["turn"], "provinces": last["provinces"], "forts": last["forts"], "income": last["income"],
            "gem_income": last["gem_income"], "history": [{k: r[k] for k in ("turn", "provinces", "income")} for r in rows[-6:]],
            "evidence": {"income": "hypothesis", "provinces": "confirmed", "forts": "hypothesis", "gem_income": "confirmed"},
            "source": STATS_SOURCE}


def site_gems(provinces) -> dict[str, int]:
    """Gems per turn from the known magic sites of these province dicts, by path."""
    out: dict[str, int] = {}
    for p in provinces:
        for s in p.get("sites") or []:
            row = STATIC.sites.get(s["id"]) or {}
            for col, path in GEM_COLS.items():
                try:
                    n = int(row.get(col) or 0)
                except ValueError:
                    n = 0
                if n:
                    out[path] = out.get(path, 0) + n
    return {p: out[p] for p in GEM_PATHS if p in out}


def queue_of(p: dict) -> list[dict]:
    """The province's recruitment queue as {unit, count, gold} groups (commanders first)."""
    groups: dict[tuple, dict] = {}
    for kind in ("commanders", "units"):
        for e in (p.get("recruitment") or {}).get(kind) or []:
            key = (kind, e["unit"]["id"])
            g = groups.setdefault(key, {"unit": e["unit"], "commander": kind == "commanders", "count": 0, "gold": 0})
            g["count"] += 1
            g["gold"] += e.get("gold") or 0
    return list(groups.values())
