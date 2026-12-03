"""Build `constraints/data/measured/poptypes.json` and `site_recruits.json` from the E33 host sweep.

The sweep (`tools/oracle/exp_e33.py`, raw `corpus/oracle/e33_recruits.json`) queued every unit id in
every own province and kept what the host did not throw out. Here each surviving unit of a province is
attributed to

  national   the nation's own recruit, where its recruit rule matches the province (left out),
  site       a magic site of the province offers it (data tables), or it survived only in a province with a
             recruit site and no other province of that population type has it,
  poptype    the executable's population-type table (data/poptype_recruits.json) lists it for the province's type,
  other      none of these: printed for a look (a national recruit our rules miss, a site whose data ids differ).

A population type is `complete` (host-checked) when every unit id went through both queues for at least one of its
provinces. The run prints where the host and the executable's table disagree.

    .venv/Scripts/python.exe tools/build_poptype_recruits.py [--write]
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
from dom_adapter.constraints import Context  # noqa: E402
from dom_adapter.constraints.knowledge import recruitment  # noqa: E402
from dom_adapter.model.game import load_game  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

RAW = ROOT / "corpus/oracle/e33_recruits.json"      # 6 MB: kept out of the repository
OUT = ROOT / "src/dom_adapter/constraints/data/measured"
GAMES = {"ea23": ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all", "van3": ROOT / "corpus/vanilla_save/van3"}
MAX_ID = max(STATIC.units)
TABLE = recruitment.poptype_table()
SITE_COLS = [f"mon{i}" for i in range(1, 6)] + [f"com{i}" for i in range(1, 6)] + ["natmon", "natcom"]
DATE = "2026-11-12"


def covered(ranges: list[str]) -> bool:
    got = set()
    for r in ranges:
        a, b = map(int, r.split("-"))
        got |= set(range(a, b + 1))
    return all(u in got for u in STATIC.units)


def site_units(sites) -> dict[int, int]:
    out = {}
    for sid in sites:
        s = STATIC.sites.get(sid) or {}
        for c in SITE_COLS:
            if (s.get(c) or "").isdigit():
                out[int(s[c])] = sid
    return out


def main() -> int:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    ranges: dict[tuple[str, str], list[str]] = defaultdict(list)
    prov: dict[tuple[str, str, int], dict] = {}
    for key, r in raw.items():
        game, mode, rng = key.split(":")
        if not r.get("turn_after") or mode not in ("troop", "troop2", "com10"):
            continue                        # com blocks longer than 10 are not trusted (the queue holds 10)
        kind = "troop" if mode.startswith("troop") else "commander"
        ranges[(game, mode)].append(rng)
        for nf, rr in r["nations"].items():
            for p, x in rr["provinces"].items():
                e = prov.setdefault((game, nf, int(p)), {**{k: x[k] for k in ("name", "poptype", "fort", "sites")},
                                                         "nation": rr["nation"], "troop": set(), "commander": set()})
                for u, k in x["recruits"].items():
                    if k == kind:           # a troop block can only prove troops, a commander block commanders
                        e[kind].add(int(u))
    complete_games = {g for g in GAMES if covered(ranges.get((g, "troop"), [])) and covered(ranges.get((g, "com10"), []))}
    print("blocks:", {k: len(v) for k, v in ranges.items()}, "complete sweeps:", sorted(complete_games))

    ctxs = {}
    for (game, nf, _p) in prov:
        if (game, nf) not in ctxs:
            with contextlib.redirect_stderr(io.StringIO()):
                ctxs[(game, nf)] = Context(load_game(GAMES[game] / f"{nf}.trn"))

    other: list = []
    replaced: dict[tuple[int, int], tuple[int, str]] = {}
    pop: dict[int, dict] = {}
    site_seen: dict[tuple[int, int], dict] = {}
    site_missing: dict[tuple[int, int], list[str]] = defaultdict(list)
    cand: dict[tuple[int, int], dict] = {}       # (poptype, unit) -> {"kind", "where": [...]}
    for (game, nf, p), e in sorted(prov.items()):
        ctx = ctxs[(game, nf)]
        f = ctx.facts(p)
        pt = e["poptype"] or {}
        if pt.get("id") is None or f is None:
            continue
        where = f"{game} {nf} province {p} {e['name']}"
        d = pop.setdefault(pt["id"], {"name": pt.get("name"), "provinces": [], "complete": False})
        d["provinces"].append(where)
        d["complete"] = d["complete"] or game in complete_games
        su = site_units(e["sites"])
        for kind in ("troop", "commander"):
            for u in e[kind]:
                rc = recruitment.for_unit(e["nation"], u)
                if rc.places and any(pl.matches(f) for pl in rc.places):
                    continue                                    # the nation's own recruit here
                if u in su:
                    site_seen.setdefault((su[u], u), {"kind": kind, "where": []})["where"].append(where)
                    continue
                t = TABLE.get(pt["id"]) or {"troops": [], "commanders": []}
                if u not in t["troops"] + t["commanders"]:
                    if u in recruitment.national_units(e["nation"]):
                        continue                                # national, in a place our rules do not model
                    # same name as a unit of a site here (Merman Village: the data says 1065, the host takes 1066)
                    twin = next(((sid, su_u) for su_u, sid in su.items() if STATIC.unit_name(su_u) == STATIC.unit_name(u)), None)
                    if twin is not None:
                        site_seen.setdefault((twin[0], u), {"kind": kind, "where": []})["where"].append(where)
                        replaced[(twin[0], twin[1])] = (u, where)       # the data's id is the wrong one of the pair
                        continue
                    other.append((pt["id"], pt.get("name"), u, STATIC.unit_name(u), kind, where, e["sites"]))
                    continue
                cand.setdefault((pt["id"], u), {"kind": kind, "where": [], "sites": []})
                cand[(pt["id"], u)]["where"].append(where)
                cand[(pt["id"], u)]["sites"].append(tuple(e["sites"]))
        if game in complete_games:
            for u, sid in su.items():
                if u not in e["troop"] | e["commander"]:
                    site_missing[(sid, u)].append(where)

    print("\naccepted by the host, in neither the table, the nation's recruits nor a site here:")
    for o in other:
        print("  ", o)
    print("\nexecutable's table against the host, per swept population type (- = in the table, not accepted by the host):")
    for ptid, d in sorted(pop.items()):
        t = TABLE.get(ptid)
        if t is None:
            print(f"   {ptid} {d['name']}: not in the table")
            continue
        got = {u for (pp, u) in cand if pp == ptid}
        miss_t = [f"{u} {STATIC.unit_name(u)}" for u in t["troops"] if u not in got]
        miss_c = [f"{u} {STATIC.unit_name(u)}" for u in t["commanders"] if u not in got]
        if miss_t or miss_c:
            print(f"   {ptid} {d['name']}: -troops {miss_t} -commanders {miss_c}")
    entries = []
    odd = []
    for (ptid, u), c in sorted(cand.items()):
        n_prov = len(pop[ptid]["provinces"])
        if len(c["where"]) < n_prov and pop[ptid]["complete"]:
            # not in every province of the population type: a site the data does not list, or a recruit lost that month
            odd.append((ptid, pop[ptid]["name"], u, STATIC.unit_name(u), c["kind"], c["where"], n_prov))
        entries.append({"key": f"poptype:{ptid}:unit:{u}", "value": True, "kind": c["kind"], "evidence": "confirmed",
                        "poptype": pop[ptid]["name"], "unit": STATIC.unit_name(u), "source": "RE_LOG E33 (host sweep)",
                        "date": DATE, "exe": "6.37", "seen": c["where"][:4],
                        "in_provinces": f"{len(c['where'])} of {n_prov}"})
    for ptid, d in sorted(pop.items()):
        if d["complete"]:
            entries.append({"key": f"poptype:{ptid}:complete", "value": True, "evidence": "confirmed", "poptype": d["name"],
                            "source": "RE_LOG E33: every unit id queued in both queues; anything not listed was thrown out",
                            "date": DATE, "exe": "6.37", "seen": d["provinces"][:4]})
    for ptid, d in sorted(pop.items()):
        rows = [(e["unit"], e["key"].rsplit(":", 1)[1], e["kind"]) for e in entries
                if e["key"].startswith(f"poptype:{ptid}:unit:")]
        print(f"poptype {ptid:3d} {d['name']:32s} {'complete' if d['complete'] else 'partial ':8s} {len(d['provinces'])} prov  "
              + ", ".join(f"{n} {u}{'*' if k == 'commander' else ''}" for n, u, k in rows))
    print("\nnot in every province of a complete population type (check: unlisted site, or lost that month):")
    for o in odd:
        print("  ", o)
    print("\nsite recruits the host accepted:")
    for (sid, u), c in sorted(site_seen.items()):
        print(f"   site {sid} {STATIC.site_name(sid)}: {u} {STATIC.unit_name(u)} ({c['kind']}) in {c['where']}")
    print("site recruits in the data that did not arrive (a mage or priest without laboratory or temple is dropped, and a "
          "recruit can die the month it arrives, so this alone proves nothing):")
    for (sid, u), w in sorted(site_missing.items()):
        if (sid, u) not in site_seen:
            print(f"   site {sid} {STATIC.site_name(sid)}: {u} {STATIC.unit_name(u)} in {w}"
                  + (f"  <- the host took {replaced[(sid, u)][0]} instead" if (sid, u) in replaced else ""))

    if "--write" in sys.argv:
        path = OUT / "poptypes.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"entries": []}
        keep = [e for e in old["entries"] if "E33" not in e.get("source", "") and e["key"] not in {x["key"] for x in entries}]
        doc = {"_doc": "Independent recruits of a population type. key poptype:<id>:unit:<id> = the host accepted this "
                       "unit in a province of that type (kind: the queue it must go to, troop or commander); "
                       "poptype:<id>:complete = every unit id was tried there (RE_LOG E33, tools/oracle/exp_e33.py), "
                       "so a unit that is not listed is refused. Entries from RE_LOG E29 were seen in dom_agent runs. "
                       "Built by tools/build_poptype_recruits.py.",
               "entries": keep + entries}
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        sites = [{"key": f"site:{sid}:unit:{u}", "value": True, "kind": c["kind"], "evidence": "confirmed",
                  "site": STATIC.site_name(sid), "unit": STATIC.unit_name(u), "source": "RE_LOG E33 (host sweep)",
                  "date": DATE, "exe": "6.37", "seen": c["where"][:4]} for (sid, u), c in sorted(site_seen.items())]
        sites += [{"key": f"site:{sid}:unit:{u}", "value": False, "evidence": "confirmed", "site": STATIC.site_name(sid),
                   "unit": STATIC.unit_name(u), "source": f"RE_LOG E33: in the site data, but the host took unit {other_u} "
                   "of the same name there instead", "date": DATE, "exe": "6.37", "seen": [w]}
                  for (sid, u), (other_u, w) in sorted(replaced.items()) if (sid, u) not in site_seen]
        (OUT / "site_recruits.json").write_text(json.dumps({
            "_doc": "Site recruits checked against the host (RE_LOG E33): value true = accepted in a province with the "
                    "site, false = listed for the site in the data tables but thrown out. Built by "
                    "tools/build_poptype_recruits.py.", "entries": sites}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nwrote {len(entries)} poptype entries (+{len(keep)} kept), {len(sites)} site entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
