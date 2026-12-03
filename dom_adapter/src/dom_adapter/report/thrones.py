"""Thrones of Ascension: where they are, who holds the province, and who of ours can claim (RE_LOG E42).

What the turn file gives:
- every throne's province and level from turn 1 (land `throne_level`, low 3 bits) with its site name, also in
  provinces the nation has never seen; `seen` (land `terrain_cur` bit 32 clear) tells the ones the game has shown
  the player, by sight or by the pretender sensing them (ulm60 T14: "sensed 4 undiscovered thrones", four cleared);
- the nation that has claimed each throne (land `unk_f0`, 0 = nobody), for every nation: the GUI's throne screen;
- the throne points needed to win (settings `unk4`).
"""
from __future__ import annotations

from ..constraints.knowledge.routes import plan
from ..staticdata import terrain as T
from ..staticdata.loader import STATIC


def claimers(ctx) -> list[dict]:
    """Own commanders that may claim a throne: the pretender, the prophet, a level 3 priest (manual 9.3.2)."""
    out = []
    for cnr, c in ctx.commanders.items():
        if not c["unit"] or (c["unit"].get("location") or 0) <= 0:
            continue
        holy = (c.get("magic") or {}).get("holy", 0)
        what = "pretender" if ctx.is_pretender(cnr).value else "prophet" if ctx.is_prophet(cnr).value else \
            f"H{holy} priest" if holy >= 3 else None
        if what:
            out.append({"cnr": cnr, "name": c["name"], "what": what, "province": c["unit"]["location"]})
    return out


def _nearest(ctx, who: list[dict], pid: int) -> dict | None:
    best = None
    for w in who:
        if w["province"] == pid:
            return {**w, "provinces_away": 0}
        r = plan(ctx, w["cnr"], w["province"], pid)
        if r.path and (best is None or r.provinces < best["provinces_away"]):
            best = {**w, "provinces_away": r.provinces}
    return best


def _sea_entry(ctx) -> dict:
    """How much of the nation can go under water (asph1: every carrion unit of Asphodel is a poor amphibian and
    the sea throne was never looked at). Counted over the units and commanders it has now."""
    from ..constraints.knowledge.sea import SEA_NATIVE
    def wet(tid) -> bool:
        row = STATIC.units.get(tid) or {}
        return any(str(row.get(k) or "0") not in ("", "0") for k in SEA_NATIVE)
    from ..model.commander_info import is_mount
    cmd_units = {c["unit"]["id"] for c in ctx.commanders.values() if c.get("unit")}
    troops = [u for u in ctx.own_units.values() if u["id"] not in cmd_units and not is_mount(u)]
    from ..constraints.knowledge.sea import sea_entry
    cmdrs = [cnr for cnr, c in ctx.commanders.items() if c.get("unit") and c.get("status") != "dead"]
    # the same count as the Frontier's sea lines: a commander that can enter, by its kind or by an item it carries
    # (foxgame T101: here 1 of 239, natives only; there 11)
    divers = [cnr for cnr in cmdrs if (e := sea_entry(ctx, cnr)) is not None and e.commander_ok
              and ctx.unit_row(cnr).get("immobile") in (None, "", "0")]
    return {"troops": sum(1 for u in troops if wet(u["type"]["id"])), "troops_total": len(troops),
            "commanders": len(divers), "commanders_total": len(cmdrs)}


def thrones(ctx) -> dict:
    gs = ctx.gs
    info = gs.game_info()
    who = claimers(ctx)
    rows, score = [], {}
    for pid, p in sorted(ctx.provinces.items()):
        lvl = p.get("throne_level") or 0
        if not lvl:
            continue
        site = next((s for s in p.get("sites") or [] if "throne" in (s.get("name") or "").lower()), None)
        own = p["owner"]["id"] == ctx.nation
        fort = bool(p.get("fort_type"))
        # a throne is claimed by the holder of its fort (RE_LOG E84): the field alone is not enough
        fort_enemy = own and fort and p.get("fort_owner") not in (None, ctx.nation)
        by = p.get("throne_claimed_by") or 0
        visible = p.get("visible", True)
        last = (p.get("last_known_owner") or {}).get("name")
        if by:
            score[by] = score.get(by, 0) + lvl
        row = {"province": pid, "name": p["name"], "throne": site["name"] if site else None, "site": site["id"] if site else None,
               "points": lvl, "seen": bool(p.get("seen", True)), "own": own,
               "visible": visible,
               # out of sight the record is blank (E64): a claim stands while the claimer holds the province's fort
               # (or the province, without a fort; E84), so a claimed throne is its claimer's; otherwise the last
               # owner the event log names, or nobody known
               "owner": ("us" if own else "Independents" if p["owner"]["id"] == 0 else p["owner"]["name"]) if visible
                        else (STATIC.nation_name(by) if by and by != ctx.nation else last) or None,
               "claimed_by": "us" if by == ctx.nation else STATIC.nation_name(by) if by else None, "ours": by == ctx.nation,
               "fort": ("ours" if p.get("fort_owner") == ctx.nation else STATIC.nation_name(p.get("fort_owner")) or "yes") if fort else None,
               "fort_enemy": bool(fort_enemy)}
        if own and by != ctx.nation and not fort_enemy:
            row["claimer"] = _nearest(ctx, who, pid)
        if T.is_sea(ctx.terrain_mask(pid)):
            row["sea"] = _sea_entry(ctx)
        rows.append(row)
    rows.sort(key=lambda r: (not r["own"], not r["ours"], r["province"]))
    total = sum(r["points"] for r in rows)
    hidden = sum(1 for r in rows if not r["seen"])
    rows = [r for r in rows if r["seen"]]         # the game has not shown the others to the player yet
    need = info.get("throne_points_to_win")
    race = []
    for n, pts in sorted(score.items(), key=lambda x: -x[1]):
        if n == ctx.nation or not need:
            continue
        name = STATIC.nation_name(n)
        # thrones it holds (or held when last known) and has not claimed: one claimer's visit each
        open_ = [r for r in rows if r["seen"] and r["owner"] == name and not r["claimed_by"]]
        short = need - pts
        race.append({"nation": name, "claimed": pts, "needs": max(0, short),
                     "holds_unclaimed": [r["province"] for r in open_],
                     "can_win_by_claiming": short > 0 and sum(r["points"] for r in open_) >= short})
    return {"points_to_win": need, "points_on_map": total, "not_found_yet": hidden, "race": race,
            "claimed": score.get(ctx.nation, 0),
            "claimed_by_nation": {("us" if n == ctx.nation else STATIC.nation_name(n)): v
                                  for n, v in sorted(score.items(), key=lambda x: -x[1])},
            "to_claim": [r["province"] for r in rows if r["own"] and not r["ours"] and not r["fort_enemy"]],
            "claimers": who, "thrones": rows,
            "evidence": "confirmed against the GUI for ulm60 (E42): claiming nation and points to win"}


def line(r: dict) -> str:
    """One throne as a brief line."""
    t = f"{r['province']} {r['name']}: {r['throne'] or 'throne'} ({r['points']})"
    if r.get("visible", True):
        t += f" | {r['owner']}" + (f", fort {r['fort']}" if r["fort"] else ", no fort")
    else:
        t += " | not visible now" + (f" (last known: {r['owner']})" if r["owner"] else "") + ", fort and defence unknown"
    t += f" | claimed by {r['claimed_by']}" if r["claimed_by"] else " | unclaimed"
    w = r.get("sea")
    if w and not r["ours"]:
        t += (f" | under water: {w['troops']} of your {w['troops_total']} troops and {w['commanders']} of "
              f"{w['commanders_total']} commanders can enter the sea (troops: amphibious; commanders: by kind or a water breathing item; land troops go along within the largest Gift of Water Breathing a commander carries)"
              if w["troops"] or w["commanders"] else " | under water: none of your units can enter the sea")
    c = r.get("claimer")
    if r.get("fort_enemy"):
        t += (f": the fort is {r['fort']}'s; a throne is claimed only by its fort's holder"
              + (f", and {r['claimed_by']}'s claim stands while it holds the fort" if r["claimed_by"] else "")
              + ": take the fort, then claim")
    elif r["own"] and not r["ours"]:
        t += ": " + (f"#{c['cnr']} {c['what']} " + ("is here" if not c["provinces_away"] else f"{c['provinces_away']} province(s) away")
                     if c else "no claimer of ours can reach it")
    return t


def text(d: dict) -> list[str]:
    need = d["points_to_win"]
    head = f"victory: {need if need else '?'} throne points of {d['points_on_map']} on the map | claimed: "
    head += ", ".join(f"{n} {v}" for n, v in d["claimed_by_nation"].items()) or "none"
    if "us" not in d["claimed_by_nation"]:
        head += ", us 0"
    if d["not_found_yet"]:
        head += f" | {d['not_found_yet']} throne(s) not found yet"
    if not d["claimers"]:
        head += " | no pretender, prophet or H3 priest of ours on the map"
    race = []
    for x in d.get("race") or []:
        t = f"race: {x['nation']} has {x['claimed']} of {need}, needs {x['needs']} more"
        if x["holds_unclaimed"]:
            t += f"; it holds unclaimed {', '.join(map(str, x['holds_unclaimed']))}"
        if x["can_win_by_claiming"]:
            t += (": it WINS the month its claimers have claimed them. A claim takes a pretender, prophet or H3 priest "
                  "standing there; taking the fort of one of its claimed thrones (the province, where there is no "
                  "fort) takes that point away")
        race.append(t)
    return [head] + race + [line(r) for r in d["thrones"]]
