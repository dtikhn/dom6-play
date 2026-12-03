"""E73 oracle probe (plan 21): commander points timing, site commanders, non-mage research and resources, on a copy
of the Hellenika game at turn 7 (Makedon 181 and Karanaac 226 clean order files, U 229 as the user left it).

Three months are hosted; every month the queues, stored commander points, arrivals, research progress and the
troops that arrived are read back.

  Makedon 61 (capital, Fortress, 1 point stored): commanders Kaeonian Seer (Rec 2), Makedonian Captain (1),
      Makedonian Scout (1): when does each arrive, how many in one month, what is stored?
  Karanaac 79 (capital, Palisades): Boar Lord 11813 in the commander queue (a site #com; the troop queue dropped it
      twice); 10 Noble Warriors (more resources than the province gives a month).
  Karanaac research, one researcher kind a month: month 1 the Cairn alone (Fixed Research 20, #divineins,
      #magicstudy 2), month 2 the Dolmen alone (Fixed Research 7), month 3 the Cairn and the Wise Figure.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e73_hellenika.py

Result in tests/fixtures/oracle/raw/e73_hellenika.json.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

LIVE = Path.home() / "AppData/Roaming/Dominions6/savedgames/hellenika"
SRC = ROOT / "corpus/scratch_save/_e73src/hellenika"
SCRATCH = ROOT / "corpus/scratch_save/e73"
RAW = ROOT / "tests/fixtures/oracle/raw"
MAK, KAR, U = "modnat_181", "modnat_226", "modnat_229"
SEER, CAPTAIN, SCOUT = 12116, 12114, 12113
BOAR_LORD, NOBLE_WARRIOR = 11813, 0          # Noble Warrior id looked up by name
CAIRN, DOLMEN, WISE_FIGURE = 207, 289, 206    # Karanaac commander numbers at turn 7
RESEARCH_PLAN = [[CAIRN], [DOLMEN], [CAIRN, WISE_FIGURE]]


def _recruitable(exp) -> set[int]:
    import subprocess
    p = subprocess.run([str(ROOT / ".venv/Scripts/dom.exe"), "show", "--trn", str(exp.gdir / f"{KAR}.trn"), "recruitable", "79"],
                       capture_output=True, text=True, encoding="utf-8")
    return {r[0] for r in json.loads(p.stdout)["data"]["rows"]}


def base() -> None:
    """Copy the live game folder (read only) with the seats' pristine turn-7 order files."""
    if SRC.exists():
        shutil.rmtree(SRC)
    SRC.mkdir(parents=True)
    for f in LIVE.iterdir():
        if f.suffix in (".trn", ".map", ".d6m") or f.name == "ftherlnd":
            shutil.copy(f, SRC / f.name)
    for nf in (MAK, KAR):
        shutil.copy(LIVE / f"{nf}.2h.orig", SRC / f"{nf}.2h")
    shutil.copy(LIVE / f"{U}.2h", SRC / f"{U}.2h")


def snapshot(exp: Experiment, orders: bool) -> dict:
    out = {}
    for nf, provs in ((MAK, [61]), (KAR, [79])):
        gs = exp.orders_state(nf) if orders else exp.state(nf)
        for p in gs.provinces():
            if p["id"] in provs:
                rq = p["recruitment"]
                out[f"{nf}:{p['id']}"] = {"commanders": [c["unit"]["name"] for c in rq["commanders"]],
                                          "troops": [c["unit"]["name"] for c in rq["units"]],
                                          "commander_points": p.get("commander_points"), "fort_type": p["fort_type"],
                                          "resources": p.get("resources")}
        if not orders:
            out[f"{nf}:research"] = gs.research()
            out[f"{nf}:units"] = exp.units_by_province(nf)
            out[f"{nf}:commanders"] = sorted((c["unit"]["type"]["name"], c["unit"]["location"])
                                             for c in gs.commanders(own_only=True) if c["unit"])
            out[f"{nf}:gold"] = gs.treasury()["gold"]
    return out


def research_orders(exp: Experiment, month: int) -> list[dict]:
    gs = exp.state(KAR)
    want = RESEARCH_PLAN[month]
    out = []
    for c in gs.commanders(own_only=True):
        if not c["unit"] or c["unit"]["location"] != 79:
            continue
        if c["cnr"] in want:
            out.append({"kind": "research", "cnr": c["cnr"]})
        elif c["order"]["code"] == 4 or c["cnr"] in (CAIRN, DOLMEN, WISE_FIGURE) or c["unit"].get("pretender"):
            out.append({"kind": "defend", "cnr": c["cnr"]})
    return out


def main() -> int:
    from dom_adapter.staticdata.loader import STATIC
    base()
    exp = Experiment("e73_hellenika", base=SRC, scratch_root=SCRATCH, nations=[MAK, KAR, U])
    exp.setup()
    exp.state(KAR)                                    # loading the turn file activates the Hellenika data set
    nw = next((i for i, r in STATIC.units.items() if r.get("name") in ("Marverni Noble Warrior", "Noble Warrior")
               and i in _recruitable(exp)), None)
    exp.clear_queues(MAK)
    exp.clear_queues(KAR)
    mak = [{"kind": "recruit", "province": 61, "unit": u, "count": 1} for u in (SEER, CAPTAIN, SCOUT)]
    kar = [{"kind": "recruit", "province": 79, "unit": BOAR_LORD, "count": 1}]
    if nw:
        kar.append({"kind": "recruit", "province": 79, "unit": nw, "count": 10})
    log = {"orders": {MAK: mak, KAR: kar}, "noble_warrior": nw, "months": []}
    log["findings"] = {MAK: exp.orders(MAK, mak, gold_override=20000, validate=True).get("findings"),
                       KAR: exp.orders(KAR, kar, gold_override=20000, validate=True).get("findings")}
    for month in range(3):
        if month:
            for nf in (MAK, KAR, U):
                exp.synthesize(nf)                    # a fresh .2h for the new turn (a stale one is ignored)
        r = research_orders(exp, month)
        exp.orders(KAR, r, validate=False)
        before = snapshot(exp, orders=True)
        for nf in (MAK, KAR, U):
            exp.end_turn(nf)
        res = exp.run(timeout=1800)
        after = snapshot(exp, orders=False)
        log["months"].append({"research_orders": r, "before": before, "after": after, "hosted": res.host.hosted,
                              "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
                              "illegal_recruits": res.host.illegal_recruits, "cheat": res.host.cheat_warnings,
                              "log": [ln for ln in res.host.log.splitlines()
                                      if any(k in ln.lower() for k in ("illegal", "invalid", "que ", "recruit", "research"))][:80]})
        print(f"month {month + 1}: hosted={res.host.hosted} turn_after={res.host.turn_after} rejected={res.host.rejected_orders} "
              f"illegal={res.host.illegal_recruits}")
        print("  before:", json.dumps({k: v for k, v in before.items()}, default=str)[:900])
        print("  after: ", json.dumps({k: v for k, v in after.items() if not k.endswith(':units')}, default=str)[:1800])
        if not res.host.hosted:
            break
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "e73_hellenika.json").write_text(json.dumps(log, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
