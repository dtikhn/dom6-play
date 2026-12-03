"""Make the host's verdicts actionable: name the commander and the order as the
player wrote it, say which recruit was thrown out of which queue, and offer the
likely reason. `index_before_host` must run before the host (a commander that
dies during the turn is gone from the new turn file); `enrich` runs after.

Host lines (docs/RE_LOG.md E13, E19, E20):
  *** <name> the <type> has an invalid host_order N (lnr L, myland M, myfort F, lab B, sneaking S)
      the commander's order was dropped and it defended instead; the flags describe the commander's
      situation (L < 0: not in any province), not the failed condition
  illegal com|unit: <unit name> in que P (liberal X, p NATION)
      a queued recruit was removed from province P's queue
"""
from __future__ import annotations

from pathlib import Path

from ..model.game import load_game
from ..orders import ledger
from ..orders.types import COMMANDER_ORDERS, ORDER_BY_CODE
from ..staticdata.loader import STATIC
from .game_exe import HostResult

MOVES = {"move", "sneak"}
LAB_ORDERS = {"research", "cast_ritual", "monthly_ritual", "forge"}
BUILD_ORDERS = {"build_temple", "build_lab", "build_fort"}


def index_before_host(gdir: Path, nation_files: list[str]) -> dict:
    """Commander names and pending ledgers of every nation file, read before hosting."""
    names: dict[str, list[dict]] = {}
    ledgers: dict[str, list[dict]] = {}
    nation_of: dict[str, int] = {}
    for nf in nation_files:
        trn = gdir / f"{nf}.trn"
        try:
            gs = load_game(trn)
        except Exception:  # noqa: BLE001 - best effort: a missing or foreign file indexes nothing
            continue
        nation_of[nf] = gs.nation
        for c in gs.commanders(own_only=True):
            names.setdefault(c["name"], []).append({"file": nf, "cnr": c["cnr"], "location": c["unit"].get("location")})
        try:
            ledgers[nf] = [dict(o) for o in ledger.load(trn).get("orders", [])]
        except Exception:  # noqa: BLE001
            ledgers[nf] = []
    return {"names": names, "ledgers": ledgers, "nation_of": nation_of}


def _written(ledgers: dict, nf: str, cnr: int) -> dict | None:
    for o in ledgers.get(nf, []):
        if o.get("kind") in COMMANDER_ORDERS and o.get("cnr") == cnr:
            return {k: v for k, v in o.items() if k != "created"}
    return None


def explain_rejection(r: dict) -> list[str]:
    """Likely reasons, from the order kind and the host's flags. Hypotheses, worded as such."""
    kind, out = r.get("kind"), []
    if r.get("lnr", 0) < 0:
        out.append("the commander is not in any province: an imprisoned or dormant pretender that has not arrived yet, "
                   "or a dead one; the host drops every order given to it until it stands in a province")
        return out
    if kind in MOVES:
        out.append("the destination was not reachable for this commander: a river not frozen or a mountain pass not open "
                   "this month (`dom show province` gives each border's verdict), an impassable border, or a province "
                   "that is not adjacent; the commander stayed and defended")
        if r.get("myfort") and kind == "move":
            out.append("or the fort was besieged and the army could not leave")
    elif kind in LAB_ORDERS and not r.get("lab"):
        out.append("no laboratory in the province")
    elif kind in LAB_ORDERS:
        out.append("the commander lacks the magic path or gems for it")
    elif kind in BUILD_ORDERS:
        out.append("the building already exists, the commander is not qualified (temple: priest; lab: mage), "
                   "or the gold was short when the host charged it")
        if not r.get("myland"):
            out.append("the province is not yours")
    elif kind == "become_prophet":
        out.append("a prophet already exists, or this commander cannot be one")
    elif not r.get("myland"):
        out.append("the order needs a province you own")
    else:
        out.append("the host's own check for this order failed; the flags describe the commander's situation")
    return out


def enrich(res: HostResult, idx: dict) -> None:
    """Attach kind, candidates (with the ledger order each wrote) and likely reasons to every
    rejection; attach the nation file and the ledger recruit to every illegal recruit."""
    names, ledgers, nation_of = idx["names"], idx["ledgers"], idx["nation_of"]
    file_of = {v: k for k, v in nation_of.items()}
    for r in res.rejected_orders:
        base = r["who"].split(" the ")[0]
        r["kind"] = ORDER_BY_CODE.get(r["order"])
        cands = [dict(c) for c in names.get(base, [])]
        for c in cands:
            c["written"] = _written(ledgers, c["file"], c["cnr"])
        if len(cands) > 1:                                    # same name twice: the one standing where the host says,
            here = [c for c in cands if c.get("location") == r["lnr"]]   # then the one that wrote this kind of order
            cands = here or cands
            same_kind = [c for c in cands if (c.get("written") or {}).get("kind") == r["kind"]]
            cands = same_kind or cands
        r["candidates"] = cands
        r["why"] = explain_rejection(r)
    for d in res.illegal_recruits:
        nf = file_of.get(d["nation"])
        d["file"] = nf
        d["written"] = None
        for o in ledgers.get(nf, []):
            if o.get("kind") == "recruit" and o.get("province") == d["province"] and STATIC.unit_name(o.get("unit")) == d["name"]:
                d["written"] = {k: v for k, v in o.items() if k != "created"}
                break
        d["why"] = ["the host does not allow this unit to be recruited in that province (wrong place for it: no fort, "
                    "not the capital, wrong terrain or coast), or the queue was over the recruitment limit"]
        if d.get("what") == "commander":
            d["why"].insert(0, "a mage the province's commander points cannot pay this month is dropped when the "
                               "province has no laboratory (E27, host-confirmed); recruit mages where there is a lab")
