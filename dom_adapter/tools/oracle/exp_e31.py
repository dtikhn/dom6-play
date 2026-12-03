"""E31 oracle probe (plans/13. 2026-11-12. Siege and special orders.md): what the host does with storm castle,
break siege, demolish fort / lab, empower, blood hunt and seduce.

ea_diff_game snapshots (corpus/snaps/ea_diff_game), one host run per variant, each in its own scratch folder,
on a private install copy (DOM6_EXE):

  t23 (t23_08_live_all: both nations' GUI files)
    gui        the GUI's files as they are: Thymbraios storms 12, Sulubu breaks the siege of 12, Elohar and Rhesos
               demolish the fort and the lab of 38, Hermos empowers astral 1 -> 2 (30 pearls taken by the GUI)
    control    fresh files, no orders                      -> the baseline for pools, buildings, battles
    storm      our writer: every Arcoscephale commander in 12 storms
    break      our writer: every Muspelheim commander in 12 breaks the siege
    writer     our writer: demolish fort (Elohar), demolish lab (Rhesos), empower astral (Hermos)
    keep       empower astral by Hermos with the pool left at 48 (does the host charge, or only the GUI?)
    emp0       empower air 0 -> 1 by Hermos, pool kept: the cheat line reports the price the host expected
    emp2       empower astral 2 -> 3 by Schoinos, pool kept
    neg        written past the rules: storm by Elohar (own fort 38), break siege by Kaspar (not besieged),
               demolish fort / lab in 16 (neither there), empower earth by Plakos in 39 (no laboratory), empower
               fire by Schoinos with 0 fire gems; Muspelheim: storm by Sulubu (inside the fort), demolish fort
               by a besieged commander
  t15 (t15_blood_hunt: Arcoscephale's GUI file, Muspelheim fresh)
    hunt_gui   the pretender (Blood 4) hunts in 27
    hunt_b0    our writer: commanders without Blood magic hunt in own provinces, one hunts outside our land
  t18 (t18_seduce: Arcoscephale's GUI file, Muspelheim fresh)
    seduce_gui Mantineia the Oreiad seduces in independent 25
    seduce_neg our writer: an Oreiad in an own province and a commander without the ability seduce

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e31.py [variant ...]

Result in tests/fixtures/oracle/raw/e31_special.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

SNAPS = ROOT / "corpus/snaps/ea_diff_game"
RAW = ROOT / "tests/fixtures/oracle/raw/e31_special.json"
AR, MU = "early_arcoscephale", "early_muspelheim"
THYMBRAIOS, ELOHAR, RHESOS, KASPAR, HERMOS, PLAKOS, SCHOINOS, MAKAR, OROS = 37, 33, 113, 46, 83, 124, 52, 36, 110
SULUBU, MANTINEIA, GORGONA = 11, 29, 121
KEYWORDS = ("storm", "siege", "sieg", "demol", "empower", "blood", "slave", "seduc", "lured", "fort", "castle", "lab",
            "cheat", "invalid", "illegal", "cd key", "unexplain")
BASES = {"t23": "t23_08_live_all", "t15": "t15_blood_hunt", "t18": "t18_seduce"}
VARIANTS = {"gui": "t23", "control": "t23", "storm": "t23", "break": "t23", "writer": "t23", "keep": "t23", "emp0": "t23", "emp2": "t23", "neg": "t23",
            "hunt_gui": "t15", "hunt_b0": "t15", "seduce_gui": "t18", "seduce_neg": "t18"}


def at(exp: Experiment, nf: str, province: int) -> list[int]:
    return sorted(c["cnr"] for c in exp.state(nf).commanders(own_only=True) if c["unit"] and c["unit"]["location"] == province)


def plan(name: str, exp: Experiment) -> dict:
    """{nation file: (orders, keep the GUI file?, gems_override)} for one variant."""
    gs = exp.state(AR)
    own = {p["id"] for p in gs.provinces() if p["owner"]["id"] == gs.nation}
    cmdrs = [c for c in gs.commanders(own_only=True) if c["unit"] and c["unit"]["location"] >= 0]
    if name in ("gui", "hunt_gui", "seduce_gui"):
        return {AR: ([], True, None), MU: ([], name == "gui", None)}
    if name == "control":
        return {AR: ([], False, None), MU: ([], False, None)}
    if name == "storm":
        return {AR: ([{"kind": "storm_castle", "cnr": c} for c in at(exp, AR, 12)], False, None), MU: ([], False, None)}
    if name == "break":
        return {AR: ([], False, None), MU: ([{"kind": "break_siege", "cnr": c} for c in at(exp, MU, 12)], False, None)}
    if name == "writer":
        return {AR: ([{"kind": "demolish_fort", "cnr": ELOHAR}, {"kind": "demolish_lab", "cnr": RHESOS},
                      {"kind": "empower", "cnr": HERMOS, "path": "astral"}], False, None), MU: ([], False, None)}
    if name == "keep":
        return {AR: ([{"kind": "empower", "cnr": HERMOS, "path": "astral"}], False, "keep"), MU: ([], False, None)}
    if name == "emp0":
        return {AR: ([{"kind": "empower", "cnr": HERMOS, "path": "air"}], False, "keep"), MU: ([], False, None)}
    if name == "emp2":
        return {AR: ([{"kind": "empower", "cnr": SCHOINOS, "path": "astral"}], False, "keep"), MU: ([], False, None)}
    if name == "neg":
        besieged = [c for c in at(exp, MU, 12) if c != SULUBU]
        return {AR: ([{"kind": "storm_castle", "cnr": ELOHAR}, {"kind": "break_siege", "cnr": KASPAR},
                      {"kind": "demolish_fort", "cnr": MAKAR}, {"kind": "demolish_lab", "cnr": OROS},
                      {"kind": "empower", "cnr": PLAKOS, "path": "earth"},
                      {"kind": "empower", "cnr": SCHOINOS, "path": "fire"}], False, "keep"),
                MU: ([{"kind": "storm_castle", "cnr": SULUBU}] +
                     [{"kind": "demolish_fort", "cnr": c} for c in besieged[:1]], False, None)}
    if name == "hunt_b0":
        hunters = [c["cnr"] for c in cmdrs if c["unit"]["location"] in own and not c["magic"].get("blood")
                   and c["cnr"] != GORGONA][:6]
        outside = [c["cnr"] for c in cmdrs if c["unit"]["location"] not in own][:1]
        return {AR: ([{"kind": "blood_hunt", "cnr": c} for c in hunters + outside], False, None), MU: ([], False, None)}
    if name == "seduce_neg":
        oreiad_home = [c["cnr"] for c in cmdrs if c["unit"]["type"]["id"] == 1650 and c["unit"]["location"] in own][:1]
        plain = [c["cnr"] for c in cmdrs if c["unit"]["type"]["id"] != 1650 and c["unit"]["location"] not in own][:1] or \
                [c["cnr"] for c in cmdrs if c["unit"]["type"]["id"] != 1650][:1]
        return {AR: ([{"kind": "seduce", "cnr": c} for c in oreiad_home + plain], False, None), MU: ([], False, None)}
    raise SystemExit(f"unknown variant {name}")


def picture(gs, cnrs: set[int], provinces: set[int]) -> dict:
    t = gs.treasury()
    provs = {p["id"]: p for p in gs.provinces()}
    cs = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    return {"turn": gs.turn, "gold": t["gold"], "gems": t["gems"],
            "commanders": {c: ({"name": cs[c]["name"], "province": (cs[c]["unit"] or {}).get("location"),
                                "hp": (cs[c]["unit"] or {}).get("hp"), "order": cs[c]["order"]["code"],
                                "magic": cs[c]["magic"], "gems": cs[c]["gems"]} if c in cs else None) for c in sorted(cnrs)},
            "commander_count": len(cs),
            "provinces": {p: {k: (provs[p][k]["id"] if k == "owner" else provs[p][k]) for k in
                              ("owner", "fort_type", "fort_owner", "wall_integrity", "lab", "temple", "unrest", "population")}
                          for p in sorted(provinces) if p in provs}}


def observe(exp: Experiment, res, cnrs: dict[str, set[int]], provinces: set[int]) -> dict:
    out = {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
           "cheat": res.host.cheat_warnings, "cd_key": [ln for ln in res.host.log.splitlines() if "CD key" in ln],
           "log": [ln for ln in res.host.log.splitlines() if any(k in ln.lower() for k in KEYWORDS)][:80]}
    for nf in (AR, MU):
        gs = exp.state(nf)
        out[nf] = picture(gs, cnrs[nf], provinces)
        out[nf]["battles"] = [{"kind": b["kind"], "province": b["province"].get("id"),
                               "attacker": (b["attacker"] or {}).get("nation"), "defender": (b["defender"] or {}).get("nation")}
                              for b in gs.battles(setup=False)]
        out[nf]["messages"] = [m["text"] for m in gs.messages() if any(k in (m.get("text") or "").lower() for k in KEYWORDS)]
    return out


def run_variant(name: str) -> dict:
    exp = Experiment(f"e31_{name}", base=SNAPS / BASES[VARIANTS[name]], scratch_root=ROOT / f"corpus/scratch_save/_e31_{name}",
                     nations=[AR, MU])
    exp.setup()
    todo = plan(name, exp)
    cnrs = {nf: {o["cnr"] for o in todo[nf][0]} for nf in (AR, MU)}
    cnrs[AR] |= {THYMBRAIOS, ELOHAR, RHESOS, HERMOS} if VARIANTS[name] == "t23" else {MANTINEIA, GORGONA}
    cnrs[MU] |= {SULUBU} if VARIANTS[name] == "t23" else set()
    locs = {(c["unit"] or {}).get("location") for nf in (AR, MU) for c in exp.state(nf).commanders(own_only=True)
            if c["cnr"] in cnrs[nf]}
    provinces = {p for p in locs if p is not None and p >= 0} | {12, 38, 36, 27, 25}
    rec: dict = {"orders": {nf: todo[nf][0] for nf in (AR, MU)}, "findings": {}}
    for nf in (AR, MU):
        orders, keep_gui, gems = todo[nf]
        if not keep_gui:
            exp.synthesize(nf)
    for nf in (AR, MU):
        orders, keep_gui, gems = todo[nf]
        if orders:
            r = exp.orders(nf, orders, validate=True, gems_override=gems)
            rec["findings"][nf] = [(k, f["code"], f["severity"], f["evidence"]) for k, f in r["findings"]]
        exp.end_turn(nf)
    rec["before"] = {nf: picture(exp.state(nf), cnrs[nf], provinces) for nf in (AR, MU)}
    rec["written"] = {nf: {"gems": exp.orders_state(nf).treasury()["gems"],
                           "orders": {c: exp.orders_state(nf).commander_record(c).get("order") for c in sorted(cnrs[nf])
                                      if exp.orders_state(nf).commander_record(c) is not None}} for nf in (AR, MU)}
    rec["after"] = observe(exp, exp.run(timeout=900), cnrs, provinces)
    return rec


def main() -> int:
    names = sys.argv[1:] or list(VARIANTS)
    out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        print(f"== {name}", flush=True)
        out[name] = r = run_variant(name)
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        a = r["after"]
        print(f"  hosted={a['hosted']} turn={a['turn_after']} cd_key={a['cd_key']} cheat={a['cheat']}")
        print(f"  rejected={a['rejected']}")
        for nf in (AR, MU):
            print(f"  {nf}: findings {r['findings'].get(nf)}")
            print(f"    written {r['written'][nf]['orders']}")
            print(f"    gems {r['before'][nf]['gems']} -> {a[nf]['gems']}")
            print(f"    commanders {a[nf]['commanders']}")
            print(f"    battles {a[nf]['battles']}")
            for m in a[nf]["messages"]:
                print("    msg:", m.replace("\n", " / ")[:300])
        print(f"  provinces before {r['before'][AR]['provinces']}")
        print(f"  provinces after  {a[AR]['provinces']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
