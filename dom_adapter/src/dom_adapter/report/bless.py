"""Blesses: what a nation's sacred units get when blessed (RE_LOG E45).

What the turn file gives:
- every nation's chosen bless effects (design record `values` = effect ids of staticdata `bless.tsv`; a repeated
  id is an effect taken several times) and what its god is doing now (`awake`: awake, dormant, imprisoned, dead);
- the own pretender's designed path levels (kingdom `god_paths`), which the bless points come from.

The game shows another nation's bless once the player has met it in battle (user, 2026-11-14). In the turn file
that is a relation entry between the two nations: it matched the game's bless screen on three readings (ai40 t33
and t41, ulm60 t75; RE_LOG E45), where the other candidate field did not.
"""
from __future__ import annotations

from collections import Counter

from ..model.commander_info import is_sacred_type
from ..staticdata.decode import bless_flags, bless_needs, bless_short, site_bless
from ..staticdata.loader import STATIC

INCARNATE_RULE = "incarnate effects work only while the pretender is awake and alive"
HOW = ("a priest casts Blessing (holy 1, a few units) or Divine Blessing (holy 3, the whole field) in battle: script it; "
       "only sacred units can be blessed; passive effects need no blessing")
BASIS = "shown once your two nations have fought or signed a pact (a relation entry in the turn file; this matched the game's bless screen)"


def picks(ids: list[int]) -> list[dict]:
    """Effect ids -> one entry per effect with its count, in table order."""
    out = []
    for i, n in sorted(Counter(ids).items()):
        r = STATIC.bless.get(i)
        if r is None:
            out.append({"id": i, "name": f"effect {i}", "count": n})
            continue
        out.append({"id": i, "name": r["name"], "count": n, "needs": bless_needs(r), "cost": int(r["cost"]) * n,
                    "flags": bless_flags(r), "incarnate": r["incarnate"] == "1", "effect": bless_short(r, 110)})
    return out


def names(ids: list[int]) -> str:
    return ", ".join((f"{e['count']}x " if e["count"] > 1 else "") + e["name"] for e in picks(ids))


def known(gs, nation: int) -> tuple[bool, str]:
    """(is the nation's bless shown, why). Own: always. Others: contact, an approximation of the game's rule."""
    if nation == gs.nation:
        return True, "own"
    for r in gs.relations().get("own") or []:
        if r["nation"]["id"] == nation and r.get("code"):
            return True, "contact"
    return False, "no contact yet"


def throne_bless(gs, nation: int) -> list[dict]:
    """Bless effects from the thrones a nation has claimed (the claims are public: the throne screen)."""
    out = []
    for p in gs.provinces():
        if p.get("throne_claimed_by") != nation:
            continue
        for site in p.get("sites") or []:
            eff = site_bless(STATIC.sites.get(site["id"]) or {})
            if eff:
                out.append({"throne": site["name"], "province": p["id"], "effects": ", ".join(eff)})
    return out


def _sacred(gs) -> dict:
    """Own sacred troop types with counts, and how many own priests can bless."""
    own = gs.commanders(own_only=True)
    cmd_units = {c["unit"]["id"] for c in own if c.get("unit")}
    holy = [(c.get("magic") or {}).get("holy", 0) for c in own]
    troops: Counter = Counter()
    for u in gs.units():
        if u["nation"] == gs.nation and u["id"] not in cmd_units and is_sacred_type(u["type"]["id"]):
            troops[u["type"]["name"]] += 1
    return {"sacred_troops": dict(troops.most_common(8)), "priests": sum(1 for h in holy if h >= 1),
            "priests_holy3": sum(1 for h in holy if h >= 3)}


def bless(gs, nation: int | None = None) -> dict:
    nid = gs.nation if nation is None else nation
    d = gs.god_designs().get(nid)
    out: dict = {"nation": {"id": nid, "name": STATIC.nation_name(nid)}}
    if d is None:
        return {**out, "known": False, "reason": "no such nation in this game"}
    ok, _why = known(gs, nid)
    own = nid == gs.nation
    # a rival god's state is not shown by the game (user 2026-11-29): only the own god's
    out.update({"god": d["god"], **({"god_state": d["state"]} if own else {}), "known": ok})
    if not ok:
        out["reason"] = "not known yet: shown once your two nations have fought or signed a pact"
        return out
    eff = picks(d["bless_ids"])
    active = d["state"] == "awake"
    for e in eff:
        if e.get("incarnate") and own:
            e["works_now"] = active
    out["effects"] = eff
    out["standard"] = "+1 morale for every blessed unit"
    th = throne_bless(gs, nid)
    if th:
        out["from_thrones"] = th
    if any(e.get("incarnate") for e in eff):
        out["incarnate"] = (("on" if active else f"OFF: the god is {d['state']}") if own else
                            "only while that god is awake (not shown for another nation's god)") + f" ({INCARNATE_RULE})"
    if nid == gs.nation:
        paths = d.get("paths") or {}
        out["designed_paths"] = "".join(f"{p}{v}" for p, v in paths.items()) or None
        out["bless_points"] = {"from_paths": sum(v - 1 for p, v in paths.items() if p != "H" and v > 1),
                               "spent": sum(e.get("cost", 0) for e in eff)}
        out.update(_sacred(gs))
        out["how"] = HOW
    else:
        out["basis"] = BASIS
    return out


def overview(gs) -> list[dict]:
    """One row per nation: god, state, bless status (own / known / unknown) and the effect names when shown."""
    rows = []
    for nid, d in sorted(gs.god_designs().items()):
        ok, _ = known(gs, nid)
        rows.append({"id": nid, "nation": STATIC.nation_name(nid), "god": d["god"],
                     "god_state": d["state"] if nid == gs.nation else None,
                     "bless": "own" if nid == gs.nation else "known" if ok else "unknown",
                     "effects": names(d["bless_ids"]) if ok else ""})
    return rows


def text(d: dict) -> str:
    lines = [f"{d['nation']['name']}: god {d.get('god')}" + (f" ({d['god_state']})" if d.get('god_state') else "")]
    if not d.get("known"):
        return lines[0] + f"\nbless: {d.get('reason')}\n"
    for e in d["effects"]:
        mark = "" if not e.get("incarnate") else " [incarnate, on]" if e.get("works_now") else " [incarnate, OFF]"
        lines.append(f"  {e['count']}x {e['name']} ({e.get('needs', '?')}){mark}: {e.get('effect', '')}")
    lines.append(f"  {d['standard']}")
    for t in d.get("from_thrones") or []:
        lines.append(f"  {t['throne']} (claimed, province {t['province']}): {t['effects']}")
    if d.get("incarnate"):
        lines.append(f"incarnate: {d['incarnate']}")
    if d.get("bless_points"):
        lines.append(f"designed paths {d.get('designed_paths')}; bless points {d['bless_points']}")
        lines.append(f"sacred troops {d.get('sacred_troops')}; priests {d.get('priests')} (holy 3+: {d.get('priests_holy3')})")
        lines.append(d["how"])
    if d.get("basis"):
        lines.append(d["basis"])
    return "\n".join(lines) + "\n"
