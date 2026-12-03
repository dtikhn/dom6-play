"""E33 oracle probe: which independents and site recruits a province really offers.

The recruit list of a population type is neither in the turn file nor in the data tables. The host knows it: a queued
unit the province cannot recruit is thrown out with `illegal unit|com: <name> in que <province> (liberal 1, ...)`.
So: queue a block of unit ids in every own province except the capital, in the troop queue AND the commander
queue, host once, and read what survived: units of a queued type that arrived, and ids still queued next turn
(waiting for resources or commander points). `liberal 0` lines are recruits the place offers but dropped for
another reason (a mage without a laboratory, E27); their names are kept apart.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e33.py <game> <lo> <hi> [step]

    game: ea23 (ea_diff_game t23_08_live_all) | van3 (corpus/vanilla_save/van3)
    lo..hi in blocks of `step` ids, one host run per block. E33_MODE=troop|com picks the queue: the troop queue
    takes 200 ids a run (300 aborts the host with "bad unitque"); the commander queue holds 10 entries (the host
    reads whatever follows as "unknown monster"), so commanders go in blocks of 10. A recruit can die the month it
    arrives (an independent attack on the province), so a pass is repeated with E33_PASS=2 and the results united.

Result merged into corpus/oracle/e33_recruits.json: per game, nation and province the poptype, fort,
sites, terrain and the recruits found: {unit id: "troop" | "commander"}.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.binio.tree import Field as TField, STATUS_CONFIRMED  # noqa: E402
from dom_adapter.constraints import Context  # noqa: E402
from dom_adapter.constraints.knowledge.prices import recruit_price  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.model.game import GameState  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

RAW = ROOT / "corpus/oracle/e33_recruits.json"      # 6 MB: kept out of the repository
GAMES = {"ea23": (ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all", ["early_arcoscephale", "early_muspelheim"]),
         "van3": (ROOT / "corpus/vanilla_save/van3", ["mid_ind", "mid_pythium"])}
RE_ILLEGAL = re.compile(r"illegal (com|unit): (.+?) in que (\d+) \(liberal (\d+), p (\d+)\)")
import os  # noqa: E402
MODE = os.environ.get("E33_MODE", "both")       # both | troop | com: which queue(s) get the block
PASS = os.environ.get("E33_PASS", "")           # a suffix for a repeated pass (a random battle can kill a fresh recruit)
QUEUES = (("units_recruiting", "troop_goldcosts", "unitrec_count"), ("commanders_recruiting", "commander_goldcosts", "comrec_count"))


def raw_queue(exp: Experiment, nf: str, provinces: list[int], all_ids: list[int]) -> None:
    """Replace both recruitment queues of every province by the id block, each id at the price the writer would
    put (with price 0 the host called every entry illegal, the legal ones too)."""
    p = exp.gdir / f"{nf}.2h"
    od = GameState(doc=parse_document(p.read_bytes(), parse_body), path=p)
    for pid in provinces:
        land = od.province_record(pid)
        for qi, (ids_name, cost_name, cnt) in enumerate(QUEUES):
            ids = all_ids if MODE == "both" or (MODE == "troop") == (qi == 0) else []
            for name, values in ((ids_name, ids), (cost_name, [recruit_price(u, od.nation).amount or 0 for u in ids])):
                land.child(name).children = [TField(offset=-1, name=str(i), codec="u16", value=v, status=STATUS_CONFIRMED)
                                             for i, v in enumerate(values)]
            land.child(cnt).value = len(ids)
    p.write_bytes(od.doc.serialize(recompute_checksum=True))


def own_types(gs) -> tuple[Counter, set]:
    """(count of own units by (province, type), set of (province, type) that are commanders)."""
    c: Counter = Counter()
    for u in gs.units():
        if u["nation"] == gs.nation:
            c[(u["location"], u["type"]["id"])] += 1
    cmd = {(x["unit"]["location"], x["unit"]["type"]["id"]) for x in gs.commanders(own_only=True) if x["unit"]}
    return c, cmd


def run_block(game: str, lo: int, hi: int, only_ids: list[int] | None = None) -> dict:
    base, nations = GAMES[game]
    exp = Experiment(f"e33_{game}_{lo}", base=base, scratch_root=ROOT / f"corpus/scratch_save/_e33_{game}", nations=nations)
    exp.setup()
    ids = only_ids if only_ids is not None else [u for u in range(lo, hi + 1) if u in STATIC.units]
    rec: dict = {}
    before = {}
    for nf in nations:
        exp.synthesize(nf)
    for nf in nations:
        gs = exp.state(nf)
        ctx = Context(gs)
        provs = sorted(p for p in ctx.own_provinces if p != ctx.capital)
        raw_queue(exp, nf, provs, ids)
        before[nf] = own_types(gs)
        rec[nf] = {"nation": gs.nation,
                   "provinces": {p: {"name": ctx.facts(p)["name"], "poptype": ctx.facts(p).get("poptype"),
                                     "fort": ctx.facts(p)["fort"], "sites": ctx.facts(p)["site_ids"],
                                     "terrain": ctx.facts(p)["terrain"]} for p in provs}}
        exp.end_turn(nf)
    res = exp.run(timeout=3000, verify=False)
    log = res.host.log
    dropped: dict[tuple[int, int], list[str]] = {}
    n_illegal = 0
    for m in RE_ILLEGAL.finditer(log):
        n_illegal += 1
        if m[4] == "0":
            dropped.setdefault((int(m[5]), int(m[3])), []).append(f"{m[1]}: {m[2]}")
    out = {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "ids": [lo, hi], "queued": len(ids),
           "illegal_lines": n_illegal, "cd_key": [ln for ln in log.splitlines() if "CD key" in ln][:3], "nations": rec}
    for nf, r in rec.items():
        gs = exp.state(nf)
        c1, cmd1 = own_types(gs)
        c0, _ = before[nf]
        for p, d in r["provinces"].items():
            found: dict[int, str] = {}
            for u in ids:
                if c1.get((p, u), 0) > c0.get((p, u), 0):
                    found[u] = "commander" if (p, u) in cmd1 else "troop"
            land = gs.province_record(p)
            if land is not None:
                q = gs.recruit_queue(land)
                for e in q["units"]:
                    found.setdefault(e["unit"]["id"], "troop")
                for e in q["commanders"]:
                    found.setdefault(e["unit"]["id"], "commander")
            d["recruits"] = found
            d["dropped_liberal0"] = sorted(set(dropped.get((r["nation"], p), [])))
    return out


def main() -> int:
    game, lo, hi = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    step = int(sys.argv[4]) if len(sys.argv) > 4 else 600
    for a in range(lo, hi + 1, step):
        b = min(a + step - 1, hi)
        out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
        if (out.get(f"{game}:{MODE}{PASS}:{a}-{b}") or {}).get("turn_after"):
            continue                                    # done in an earlier call: the sweep can be resumed
        r = run_block(game, a, b)
        out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
        out[f"{game}:{MODE}{PASS}:{a}-{b}"] = r
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== {game} {a}-{b}: hosted={r['hosted']} turn={r['turn_after']} queued {r['queued']}, illegal lines "
              f"{r['illegal_lines']}, cd_key {r['cd_key']}", flush=True)
        for nf, rr in r["nations"].items():
            for p, d in rr["provinces"].items():
                if d["recruits"] or d["dropped_liberal0"]:
                    print(f"  {nf[:10]} {p:3d} {'fort' if d['fort'] else '    '} {str((d['poptype'] or {}).get('name')):30s} "
                          f"{[(u, STATIC.unit_name(int(u)), k) for u, k in d['recruits'].items()]} dropped {d['dropped_liberal0']}",
                          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
