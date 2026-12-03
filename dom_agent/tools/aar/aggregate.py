"""Step 3: turn the per-turn caches into the data the page ships (runs/<game>/aar_work/data.json).

    python tools/aar/aggregate.py [--game foxgame]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEATS = {"mid_marignon": 61, "mid_ulm": 60}
NATIONS = [0, 61, 60, 79, 70, 74]            # index = owner code in the map strings
NAT_KEY = {0: "ind", 61: "mar", 60: "ulm", 79: "van", 70: "shi", 74: "xib"}
PATHS = ["fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood", "holy"]
PL = "FAWESDNGBH"
SCHOOLS = ["conjuration", "alteration", "evocation", "construction", "enchantment", "thaumaturgy", "blood", "divine"]
SAMPLE_TURNS = [20, 40, 60, 80, 100]
# what a ritual is for, by spell id (hand-sorted from the list of rituals cast in this game)
RITUAL_KIND = {
    1302: "scry", 1297: "search", 665: "search", 1299: "search", 643: "scry", 952: "search", 971: "search",
    477: "summon", 480: "summon", 1007: "summon", 478: "summon", 1068: "summon", 1100: "summon",
    1085: "summon", 1096: "summon", 1008: "summon", 1149: "summon", 1098: "summon", 954: "summon", 945: "summon",
    1123: "summon", 1036: "summon", 960: "summon", 923: "summon", 1230: "summon", 1013: "summon",
    902: "siege", 901: "fort", 748: "strike", 1067: "strike", 1136: "strike", 1284: "other",
}
SUMMON_NAMES = {"Angel of the Host", "Arch Angel", "Harbinger", "King of Mountains", "King of Deeper Earth",
                "King of Banefires", "Terracotta Soldier", "Dispossessed Spirit", "Ether Warrior", "Clockwork Soldier",
                "Mechanical Man", "Siege Golem", "Crocodile", "Spectral Mage", "Bane", "Sea Lion", "Kraken",
                "Mechanical Militia", "Troll", "War Troll", "Troll King", "Troll Moose Knight", "Spectre", "Leviathan",
                "Wight Mage", "Mound King", "Statue of Order", "Lesser Earth Elemental", "Earth Elemental",
                "Fire Elemental", "Salamander", "Living Fire"}


def load(run: Path, seat: str, t: int) -> dict | None:
    f = run / "aar_work" / "turns" / f"{seat}_t{t:03d}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def terrain_class(names: list[str]) -> str:
    s = set(names)
    if "Cave Wall" in s:
        return "rock"
    if "Deep Sea" in s:
        return "deep"
    if "Sea" in s:
        return "sea"
    if "Cave" in s:
        return "cave"
    for k, v in (("Mountains", "mnt"), ("Highlands", "high"), ("Swamp", "swamp"), ("Waste", "waste"),
                 ("Forest", "forest"), ("Farm", "farm")):
        if k in s:
            return v
    return "plain"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="foxgame")
    a = ap.parse_args()
    from dom_adapter.staticdata.loader import STATIC
    from dom_adapter.model import turnlog
    run = ROOT / "runs" / a.game
    work = run / "aar_work"
    T = {s: {t: load(run, s, t) for t in range(1, 102)} for s in SEATS}
    final = T["mid_marignon"][101]
    hist = final["history"]
    hid = hist["ids"]
    NT = 101
    stat = json.loads((work / "static_provs.json").read_text())
    geom = json.loads((work / "mapgeom.json").read_text())
    used_units: set[int] = set()
    used_items: set[int] = set()
    uname = lambda u: STATIC.unit_name(u) or f"unit {u}"

    # ---------------------------------------------------------------- static map
    thr = {}
    for line in (run / "mid_marignon" / "t100" / "brief.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d+) ([^:]+): (.+?) \((\d)\) \|", line)
        if m:
            thr[int(m[1])] = {"name": m[3], "pts": int(m[4])}
    caps = {x["capital"]: x["id"] for x in final["nations"]}
    provs = {}
    for p in stat:
        pid = p["id"]
        plane = "surface" if pid <= 84 else ("caves" if pid <= 140 else "void")
        g = geom.get(plane, {}).get("provs", {}).get(str(pid))
        if not g:
            continue
        H = geom[plane]["img_h"]
        f = geom[plane]["f"]
        provs[pid] = {"n": p["name"], "t": terrain_class(p["terrain"]), "pl": plane,
                      "x": round(p["xy"][0] / f, 1), "y": round((H - p["xy"][1]) / f, 1),
                      "big": int("Large Province" in p["terrain"]), "fresh": int("Freshwater" in p["terrain"])}
        if pid in thr:
            provs[pid]["throne"] = thr[pid]
        if pid in caps:
            provs[pid]["cap"] = NAT_KEY[caps[pid]]
        if p["conn"]:
            provs[pid]["gate"] = p["conn"]
    nb = {p["id"]: set(p["nb"] or []) for p in stat}
    bspec = {}
    for p in stat:
        for k, v in (p["borders"] or {}).items():
            bspec[(p["id"], int(k))] = v
    borders = {}
    for plane in ("surface", "caves"):
        out = []
        for b in geom[plane]["borders"]:
            x, y = b["a"], b["b"]
            if x == 0:
                kind = "edge"
            else:
                spec = bspec.get((x, y)) or bspec.get((y, x))
                if y not in nb.get(x, ()) and x not in nb.get(y, ()):
                    kind = "none"            # touching on the picture, no way across
                elif spec:
                    kind = {"river": "river", "mountain pass": "pass", "impassable": "imp", "road": "road"}.get(spec, "plain")
                else:
                    kind = "plain"
                tx = provs.get(x, {}).get("t"), provs.get(y, {}).get("t")
                if "rock" in tx:
                    kind = "rock" if tx[0] == tx[1] else "wall"
            out.append({"k": kind, "d": b["d"]})
        merged = defaultdict(str)
        for o in out:
            merged[o["k"]] += o["d"]
        borders[plane] = dict(merged)
    print("border kinds", {pl: {k: len(v) for k, v in b.items()} for pl, b in borders.items()},
          Counter(bspec.values()))

    # ---------------------------------------------------------------- per-turn map state
    code = {n: i for i, n in enumerate(NATIONS)}
    order = sorted(provs)                    # province order of the per-turn strings
    hidx = {pid: i for i, pid in enumerate(hid)}
    mapturns = []
    last_scout: dict[int, tuple] = {}
    claimed_log = {}
    check = Counter()
    for t in range(1, NT + 1):
        row = hist["rows"][t - 1]
        views = [T[s][t]["provinces"] for s in SEATS if T[s][t]]
        O, F, D, S, X = [], [], [], [], []
        for pid in order:
            h = row[hidx[pid]]
            o = h[0]
            seen = None
            for v in views:
                d = v.get(str(pid))
                if d and d.get("v"):
                    seen = d
                    break
            hi = h[3] >> 8
            fort = hi & 3
            flags = 0
            if seen:
                if seen["o"] != o:
                    check["owner_differs_from_history"] += 1
                if fort and seen["fo"] != seen["o"]:
                    flags |= 1                      # besieged: fort holder is not the province owner
                    if seen["fo"] != o:
                        check["fort_holder_mismatch"] += 1
                o = seen["o"]
                if seen.get("tc"):
                    claimed_log.setdefault(pid, {})[t] = seen["tc"]
            if hi & 0x20:
                flags |= 2                          # temple
            if hi & 0x10:
                flags |= 4                          # claimed throne (history flag)
            O.append(str(code.get(o, 0)))
            F.append(str(fort))
            dn = h[1]
            D.append(str(code.get(dn, 0)) if dn != 0xFFFF else "0")
            S.append("0123456789abcdefghij"[min(h[3] & 0xFF, 19)])
            X.append(str(flags))
        tip = {}
        army = {}
        for s, me in SEATS.items():
            d = T[s][t]
            if not d:
                continue
            cm = defaultdict(Counter)
            for c in d["commanders"]:
                cm[c["loc"]][c["type"]] += 1
            locs = set(d["units"]) | {str(k) for k in cm}
            for loc in locs:
                u = Counter({int(k): v for k, v in (d["units"].get(loc) or {}).items()})
                c = cm.get(int(loc), Counter())
                tot = sum(u.values())
                top = u.most_common(7)
                ctop = c.most_common(5)
                for k, _ in top + ctop:
                    used_units.add(k)
                tip[loc] = [NAT_KEY[me], tot, [[k, v] for k, v in top], sum(c.values()), [[k, v] for k, v in ctop]]
                army[loc] = army.get(loc, 0) + tot
            for sc in d["scouting"]:
                if sc["n"]:
                    last_scout[sc["p"]] = (t, sc["n"], sc["main"][:4], sc.get("leader"), NAT_KEY[me])
        sc_out = {}
        for pid, (ts, n, main, leader, by) in last_scout.items():
            if t - ts <= 3 and str(pid) not in tip:
                for k, _ in main:
                    used_units.add(k)
                sc_out[pid] = [ts, n, main, leader or "", by]
        bt = {}
        for s, me in SEATS.items():
            d = T[s][t]
            for b in (d or {}).get("battles", []):
                if b["p"] is None or b["p"] in bt:
                    continue
                at, df = b["att"] or {}, b["def"] or {}
                bt[b["p"]] = [NAT_KEY.get(at.get("n"), "ind"), at.get("start") or 0, at.get("surv") or 0,
                              NAT_KEY.get(df.get("n"), "ind"), (df.get("start") or 0) + ((df.get("pd") or [0])[0] or 0),
                              (df.get("surv") or 0) + ((df.get("pd") or [0, 0])[1] or 0), b["kind"]]
        mapturns.append({"o": "".join(O), "f": "".join(F), "d": "".join(D), "s": "".join(S), "x": "".join(X),
                         "u": tip, "sc": sc_out, "b": bt})
    print("history check", dict(check))

    # ---------------------------------------------------------------- score series (all nations)
    stats = {(r["turn"], r["nation"]): r for r in final["stats"]}
    series = {}
    for n in NATIONS[1:]:
        k = NAT_KEY[n]
        series[k] = {m: [stats.get((t, n), {}).get(src) for t in range(0, NT)]
                     for m, src in (("provinces", "provinces"), ("forts", "forts"), ("income", "income"),
                                    ("gems", "gem_income"), ("research", "v5"), ("dominion", "v6"), ("army", "v7"),
                                    ("vp", "v8"))}
    controllers = {NAT_KEY[n]: [] for n in NATIONS[1:]}
    for t in range(1, NT + 1):
        d = T["mid_marignon"][t]
        for x in d["nations"]:
            controllers[NAT_KEY[x["id"]]].append(x["controller"])
    # throne claims over time
    thrones = {pid: {"name": v["name"], "pts": v["pts"], "prov": provs[pid]["n"], "claims": []} for pid, v in thr.items()}
    for pid in thr:
        prev = None
        for t in range(1, NT + 1):
            h = hist["rows"][t - 1][hidx[pid]]
            c = claimed_log.get(pid, {}).get(t)
            holder = mapturns[t - 1]["o"][order.index(pid)]
            key = (c, holder)
            if key != prev:
                thrones[pid]["claims"].append([t, NAT_KEY.get(c) if c else None, NAT_KEY[NATIONS[int(holder)]], (h[3] >> 8) & 0x10])
                prev = key

    # ---------------------------------------------------------------- seats
    metrics = list(csv.DictReader(open(run / "metrics.csv", encoding="utf-8")))
    seats = {}
    for s, me in SEATS.items():
        k = NAT_KEY[me]
        recruited: set[int] = set()
        all_orders = {}
        for t in range(1, NT):
            f = run / s / f"t{t:03d}" / "orders.json"
            all_orders[t] = json.loads(f.read_text(encoding="utf-8")).get("orders", []) if f.exists() else []
            for o in all_orders[t]:
                if o["kind"] == "recruit":
                    recruited.add(o["unit"])
        ser = defaultdict(list)
        types_troop = Counter()
        types_cmd = Counter()
        per_turn_types = []
        for t in range(1, NT + 1):
            d = T[s][t]
            troops = Counter()
            for u in d["units"].values():
                for uid, n in u.items():
                    troops[int(uid)] += n
            cmds = Counter(c["type"] for c in d["commanders"])
            per_turn_types.append((troops, cmds))
            for uid, n in troops.items():
                types_troop[uid] = max(types_troop[uid], n)
            for uid, n in cmds.items():
                types_cmd[uid] = max(types_cmd[uid], n)
            summ = sum(n for uid, n in troops.items() if uid not in recruited and uname(uid) in SUMMON_NAMES)
            other = sum(n for uid, n in troops.items() if uid not in recruited and uname(uid) not in SUMMON_NAMES)
            ser["troops"].append(sum(troops.values()))
            ser["troops_summoned"].append(summ)
            ser["troops_other"].append(other)
            ser["commanders"].append(len(d["commanders"]))
            mages = [c for c in d["commanders"] if any(p != "holy" for p in c["magic"])]
            ser["mages"].append(len(mages))
            ser["priests"].append(sum(1 for c in d["commanders"] if c["magic"] and all(p == "holy" for p in c["magic"])))
            ser["cmd_summoned"].append(sum(1 for c in d["commanders"] if c["type"] not in recruited and uname(c["type"]) in SUMMON_NAMES))
            ser["mage_levels"].append(sum(v for c in mages for p, v in c["magic"].items() if p != "holy"))
            scripted = [c for c in mages if c.get("script") and any(x not in (None, "none") for x in c["script"])]
            ser["mages_scripted"].append(len(scripted))
            ser["researching"].append(sum(1 for c in d["commanders"] if c.get("order") == "research"))
            ser["gold"].append(d["gold"])
            for p in PATHS[:9]:
                ser["gi_" + p].append((d["site_gems"] or {}).get(p, 0))
                ser["gs_" + p].append((d["gems"] or {}).get(p, 0))
            leg = Counter()        # level-9 spells are researched one by one: the game shows them as "8+2"
            for sid in d.get("legendary") or []:
                sch = int((STATIC.spells.get(sid) or {}).get("school") or -1)
                if 0 <= sch < 7:
                    leg[SCHOOLS[sch]] += 1
            for sc in SCHOOLS[:7]:
                lv = (d["research"] or {}).get(sc, 0)
                n9 = leg[sc] if lv == 8 else 0
                ser["r_" + sc].append(lv + n9)
                ser["rl_" + sc].append(n9)
            ser["items"].append(sum(len(c.get("items") or []) for c in d["commanders"]))
            own = [p for p in d["provinces"].values() if p.get("v") and p.get("o") == me]
            ser["sites"].append(sum(len(p.get("sites") or []) for p in own))
            ser["pd"].append(sum(p.get("pd") or 0 for p in own))
            ser["temples"].append(sum(p.get("t") or 0 for p in own))
            ser["labs"].append(sum(p.get("l") or 0 for p in own))
            ser["pop"].append(sum(p.get("pop") or 0 for p in own))
        top_troops = [u for u, _ in types_troop.most_common(9)]
        top_cmds = [u for u, _ in types_cmd.most_common(8)]
        used_units.update(top_troops + top_cmds)
        comp = {"troops": [{"id": u, "name": uname(u), "v": [pt[0].get(u, 0) for pt in per_turn_types]} for u in top_troops],
                "cmds": [{"id": u, "name": uname(u), "v": [pt[1].get(u, 0) for pt in per_turn_types]} for u in top_cmds]}

        # orders
        rituals, forges, scripts, recs, fortb, searches, claims, dip = [], [], [], Counter(), [], [], [], []
        per_turn = defaultdict(lambda: [0] * (NT - 1))
        script_seq = Counter()
        script_spell = Counter()
        script_by_type = defaultdict(Counter)
        rec_turn = defaultdict(lambda: [0] * (NT - 1))
        for t, orders in all_orders.items():
            d = T[s][t]
            cn = {c["cnr"]: c for c in d["commanders"]}
            last = {}
            lastscript = {}
            for o in orders:
                kd = o["kind"]
                per_turn[kd][t - 1] += 1
                if kd in ("cast_ritual", "monthly_ritual", "forge"):
                    last[o.get("cnr")] = o
                elif kd == "script":
                    lastscript[o.get("cnr")] = o
                elif kd == "recruit":
                    n = o.get("count") or 1
                    recs[o["unit"]] += n
                    is_cmd = STATIC.is_commander(o["unit"], me)
                    rec_turn["cmd" if is_cmd else "troop"][t - 1] += n
                elif kd == "build_fort":
                    c = cn.get(o.get("cnr"))
                    fortb.append([t, c["loc"] if c else None])
                elif kd in ("search_sites", "auto_search"):
                    c = cn.get(o.get("cnr"))
                    searches.append([t, kd, c["type"] if c else None, c["loc"] if c else None])
                elif kd == "claim_throne":
                    c = cn.get(o.get("cnr"))
                    claims.append([t, c["loc"] if c else None])
                elif kd in ("message", "nap", "nap_accept", "declare_war", "gift_gold", "gift_gems", "give_item"):
                    if o.get("nation") is not None or kd in ("declare_war",):
                        dip.append([t, kd, NAT_KEY.get(o.get("nation"), "?"), len(o.get("text") or ""),
                                    o.get("amount") or o.get("gold") or 0])
            for o in last.values():
                c = cn.get(o.get("cnr"))
                if o["kind"] == "forge":
                    it = STATIC.items.get(o["item"], {})
                    used_items.add(o["item"])
                    forges.append([t, o["item"], it.get("name"), int(it.get("constlevel") or 0), (it.get("mainpath") or "") + (it.get("secondarypath") or ""),
                                   it.get("type")])
                else:
                    sp = STATIC.spells.get(o["spell"], {})
                    pth = ""
                    for pa, pb in (("path1", "pathlevel1"), ("path2", "pathlevel2")):
                        if sp.get(pa) not in (None, "", "-1"):
                            pth += PL[int(sp[pa])] + sp[pb]
                    rituals.append([t, o["spell"], sp.get("name"), SCHOOLS[int(sp.get("school") or 0)] if 0 <= int(sp.get("school") or 0) < 8 else "?",
                                    int(sp.get("researchlevel") or 0), pth, int(sp.get("gemcost") or 0),
                                    RITUAL_KIND.get(o["spell"], "other"), int(o["kind"] == "monthly_ritual"),
                                    o.get("province")])
            for cnr, o in lastscript.items():
                c = cn.get(cnr)
                names = []
                for v in o.get("slots") or []:
                    nm = v if isinstance(v, str) else turnlog._script_slot(v)
                    if nm and nm != "none":
                        names.append(nm)
                        script_spell[nm] += 1
                if names:
                    seq = " > ".join(names)
                    script_seq[seq] += 1
                    if c:
                        script_by_type[c["type"]][seq] += 1
                    scripts.append(t)
        per_turn_scripts = [0] * (NT - 1)
        for t in scripts:
            per_turn_scripts[t - 1] += 1
        used_units.update(u for u, _ in recs.most_common())

        # site search coverage on sample turns
        cover = []
        for t in SAMPLE_TURNS:
            d = T[s][t]
            own = [p for p in d["provinces"].values() if p.get("v") and p.get("o") == me]
            land = len(own)
            dist = {p: [0, 0, 0, 0, 0] for p in PATHS}
            never = 0
            for p in own:
                sr = p.get("s") or {}
                if not sr:
                    never += 1
                for pa in PATHS:
                    dist[pa][min(sr.get(pa, 0), 4)] += 1
            sites = Counter()
            nsites = 0
            for p in own:
                for sid in p.get("sites") or []:
                    nsites += 1
                    row = STATIC.sites.get(sid, {})
                    sites[row.get("path") or "?"] += 1
            cover.append({"turn": t, "provinces": land, "never": never, "dist": dist, "sites": nsites,
                          "site_paths": dict(sites)})
        # magic paths among mages on sample turns
        magic = []
        for t in SAMPLE_TURNS:
            d = T[s][t]
            lv = {p: [0, 0, 0, 0, 0, 0] for p in PATHS}
            for c in d["commanders"]:
                for p, v in c["magic"].items():
                    lv[p][min(v, 5)] += 1
            magic.append({"turn": t, "levels": lv})
        # battles
        bl = []
        for t in range(1, NT + 1):
            for b in T[s][t]["battles"]:
                at, df = b["att"] or {}, b["def"] or {}
                if b["p"] is None:
                    continue
                mine_att = at.get("n") == me
                opp = df.get("n") if mine_att else at.get("n")
                my = at if mine_att else df
                th = df if mine_att else at
                mystart = (my.get("start") or 0) + ((my.get("pd") or [0])[0] or 0)
                mysurv = (my.get("surv") or 0) + ((my.get("pd") or [0, 0])[1] or 0)
                thstart = (th.get("start") or 0) + ((th.get("pd") or [0])[0] or 0)
                thsurv = (th.get("surv") or 0) + ((th.get("pd") or [0, 0])[1] or 0)
                txt = (b.get("text") or "").lower()
                if "sneaking enemy" in txt or "there was an incident" in txt:
                    continue
                if any(k in txt for k in ("conquered by our forces", "our forces defeated", "beaten by our forces", "we captured", "previously owned")):
                    won = True
                elif any(k in txt for k in ("beaten by a stronger", "beaten by the enemy", "failed to capture", "was defeated", "were defeated")):
                    won = False
                else:
                    won = mysurv * max(thstart, 1) >= thsurv * max(mystart, 1)
                bl.append([t - 1, b["p"], int(mine_att), NAT_KEY.get(opp, "ind"), mystart, mysurv, thstart, thsurv, int(won), b["kind"]])
        mrows = {int(x["turn"]): x for x in metrics if x["nation_file"] == s and x["outcome"] != "error"}
        cost = [float(mrows[t]["cost_usd"] or 0) if t in mrows else 0 for t in range(1, NT)]
        calls = [int(mrows[t]["tool_calls"] or 0) if t in mrows else 0 for t in range(1, NT)]
        secs = [int(float(mrows[t]["seconds"] or 0)) if t in mrows else 0 for t in range(1, NT)]
        model = [mrows[t]["model"] if t in mrows else "" for t in range(1, NT)]
        gems_spent = [sum(int(x) for x in re.findall(r"\d+", mrows[t]["gems_spent"] or "")) if t in mrows else 0 for t in range(1, NT)]
        seats[k] = {"series": dict(ser), "comp": comp, "rituals": rituals, "forges": forges,
                    "recruits": [[u, uname(u), n, int(STATIC.is_commander(u, me))] for u, n in recs.most_common()],
                    "recruit_turn": dict(rec_turn), "fort_builds": fortb, "searches": searches, "claims": claims,
                    "diplomacy": dip, "orders_per_turn": {kk: v for kk, v in per_turn.items()},
                    "order_totals": {kk: sum(v) for kk, v in per_turn.items()},
                    "script_turn": per_turn_scripts, "script_seq": script_seq.most_common(14),
                    "script_spell": script_spell.most_common(16),
                    "script_by_type": [[u, uname(u), sum(c.values()), c.most_common(3)] for u, c in
                                       sorted(script_by_type.items(), key=lambda x: -sum(x[1].values()))[:6]],
                    "cover": cover, "magic": magic, "battles": bl, "cost": cost, "calls": calls, "secs": secs,
                    "model": model, "gems_spent": gems_spent}
        for u, *_ in seats[k]["script_by_type"]:
            used_units.add(u)
        print(k, "rituals", len(rituals), "forges", len(forges), "battles", len(bl), "scripts", len(scripts))

    data = {"game": a.game, "turns": NT, "nations": [NAT_KEY[n] for n in NATIONS], "order": order,
            "provs": provs, "geom": {pl: {"w": geom[pl]["w"], "h": geom[pl]["h"],
                                          "fill": {pid: v["d"] for pid, v in geom[pl]["provs"].items()}} for pl in ("surface", "caves")},
            "borders": borders, "map": mapturns, "series": series, "controllers": controllers, "thrones": thrones,
            "seats": seats, "unit_names": {u: uname(u) for u in sorted(used_units)},
            "used_units": sorted(used_units), "used_items": sorted(used_items)}
    dst = work / "data.json"
    dst.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("data.json", dst.stat().st_size // 1024, "KB; map", len(json.dumps(mapturns)) // 1024, "KB; units", len(used_units))


if __name__ == "__main__":
    main()
