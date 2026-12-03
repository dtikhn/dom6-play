"""E41 oracle probe (plans/16. 2026-11-13. ulm60 CLI fixes.md, item 8): what the host charges for forging when the
forger has a forge bonus (BaseU `fixforgebonus`: Master Smith 2, Priest Smith 1) and carries a Dwarven Hammer
(BaseI `fixforge` 2).

Base: ulm60 turn 23 (`../dom_agent/runs/ulm60/turns/t023`, MA Ulm alone human), Construction 3, earth 27.
Method of E31: the forge order is written, the gem pool is left as it was ("keep"), and the host's cheat line
"unexplainable increase of wealth (gems N)" is read. One forger per hosted run.

RESULT (RE_LOG E41): the premise was wrong. The line does not show the game's price: the host compares the pool
with the cost written in the order (param2), counts non-astral gems at half, and confiscates N gems. The variants
below therefore read back the writer's own numbers; the `*_g<n>` variants (cost set by hand) show that the host
accepts any written cost. Names: `x:<cnr>:<item>:<path>:<debit>`, `free:<path>:<n>`, `<multi>[@debit]`.

    control       no orders (baseline pool after the turn)
    odin_pike     #173 Odin (no bonus) forges 7 Enchanted Pike (S1; list 5, measured on van3)
    ms_smasher    #7 Master Smith forges 25 Smasher (E2; list 5)
    ms_sword      #7 Master Smith forges 4 Blacksteel Sword (E1; list 2): the floor
    msh_smasher   #159 Master Smith with a Dwarven Hammer forges 25 Smasher
    msh_sword     #159 the same forges 4 Blacksteel Sword
    ps_smasher    #215 Priest Smith forges 25 Smasher
    msh_dual      #46 Master Smith F1A1E3 with a Dwarven Hammer forges 333 Stone Birds (E1 A1)
    msh_hammer    #159 forges 29 Dwarven Hammer (E3)
    paid          #7 forges 25 Smasher with the writer's own debit (no override): does a full-price debit raise a line?

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e41.py [variant ...]

Result in tests/fixtures/oracle/raw/e41_forge.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

BASE = ROOT.parent / "dom_agent/runs/ulm60/turns/t023"
RAW = ROOT / "tests/fixtures/oracle/raw/e41_forge.json"
ULM = "mid_ulm"
VARIANTS = {"control": None, "odin_pike": (173, 7), "ms_smasher": (7, 25), "ms_sword": (7, 4), "msh_smasher": (159, 25),
            "msh_sword": (159, 4), "ps_smasher": (215, 25), "msh_dual": (46, 333), "msh_hammer": (159, 29),
            "paid": (7, 25)}
GIVE = {"kind": "give_item", "cnr": 159, "slot": "hand1", "to": 173}      # the Dwarven Hammer of #159 to Odin (both in 39)
MULTI = {"odin_hammer_whip": ([GIVE, {"kind": "forge", "cnr": 173, "item": 40}], "nature"),     # N2, list 10
         "odin_hammer_club": ([GIVE, {"kind": "forge", "cnr": 173, "item": 8}], "nature"),      # N1, list 5
         "odin_hammer_cauldron": ([GIVE, {"kind": "forge", "cnr": 173, "item": 341}], "nature"),  # N3, list 15
         "ms_nohammer_smasher": ([{"kind": "unequip", "cnr": 159, "slot": "hand1"}, {"kind": "forge", "cnr": 159, "item": 25}], "earth"),
         "ms_nohammer_hammer": ([{"kind": "unequip", "cnr": 159, "slot": "hand1"}, {"kind": "forge", "cnr": 159, "item": 29}], "earth"),
         "ps_sword": ([{"kind": "forge", "cnr": 215, "item": 4}], "earth"),
         "ms_plate": ([{"kind": "forge", "cnr": 7, "item": 231}], "earth"),                     # E2, Construction 1
         "ms_firesword": ([{"kind": "forge", "cnr": 7, "item": 1}], "fire"),
         "msh_firesword": ([{"kind": "forge", "cnr": 159, "item": 1}], "fire"),
         # the cost written into the order (param2) set by hand: does the host check it against the forger?
         "odin_pike_g1": ([{"kind": "forge", "cnr": 173, "item": 7, "gems": 1}], "astral"),
         "ms_firesword_g3": ([{"kind": "forge", "cnr": 7, "item": 1, "gems": 3}], "fire"),
         "ms_firesword_g1": ([{"kind": "forge", "cnr": 7, "item": 1, "gems": 1}], "fire"),
         "msh_firesword_g1": ([{"kind": "forge", "cnr": 159, "item": 1, "gems": 1}], "fire")}
KEYWORDS = ("cheat", "invalid", "illegal", "cd key", "unexplain", "forge")


def run_variant(name: str) -> dict:
    exp = Experiment(f"e41_{name.replace(':', '_')}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e41_{name.replace(':', '_')}", nations=[ULM])
    exp.setup()
    exp.synthesize(ULM)
    gs = exp.state(ULM)
    rec: dict = {"gems_before": gs.treasury()["gems"]}
    if name.startswith("free:"):                      # free:<path>:<n>  no orders, n gems of one type added
        _, path, n = name.split(":")
        pool = dict(rec["gems_before"]); pool[path] += int(n)
        exp.orders(ULM, [], validate=False, gems_override=pool)
        what = None
    elif name.startswith("x:"):                       # x:<cnr>:<item>:<path>:<debit>  forge with a chosen debit
        _, cnr, item, path, d = name.split(":")
        pool = dict(rec["gems_before"]); pool[path] -= int(d)
        exp.orders(ULM, [{"kind": "forge", "cnr": int(cnr), "item": int(item)}], validate=True, gems_override=pool)
        rec["item"], rec["debit"] = int(item), {path: int(d)}
        what = None
    elif name.split("@")[0] in MULTI:                 # <name>[@debit]  several orders, the last one the forge
        orders, path = MULTI[name.split("@")[0]]
        d = int(name.split("@")[1]) if "@" in name else 0
        pool = dict(rec["gems_before"]); pool[path] -= d
        r = exp.orders(ULM, orders, validate=True, gems_override=pool)
        rec["orders"], rec["debit"] = orders, {path: d}
        rec["findings"] = [(f["code"], f["severity"], f["message"]) for _, f in r["findings"]]
        what = None
    else:
        what = VARIANTS[name]
    if what:
        cnr, item = what
        c = next(c for c in gs.commanders(own_only=True) if c["cnr"] == cnr)
        rec["forger"] = {"cnr": cnr, "type": c["unit"]["type"], "magic": c["magic"], "province": c["unit"]["location"],
                         "items": [i["name"] for i in c["items"].values()]}
        r = exp.orders(ULM, [{"kind": "forge", "cnr": cnr, "item": item}], validate=True,
                       gems_override=None if name == "paid" else "keep")
        rec["item"] = item
        rec["findings"] = [(f["code"], f["severity"], f["message"]) for _, f in r["findings"]]
    exp.end_turn(ULM)
    rec["gems_written"] = exp.orders_state(ULM).treasury()["gems"]
    res = exp.run(timeout=900)
    after = exp.state(ULM)
    rec.update({"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
                "cheat": res.host.cheat_warnings, "gems_after": after.treasury()["gems"],
                "log": [ln for ln in res.host.log.splitlines() if any(k in ln.lower() for k in KEYWORDS)][:40],
                "lab_items": sorted(i["name"] for i in after.lab_items()) if hasattr(after, "lab_items") else None})
    return rec


def main() -> int:
    names = sys.argv[1:] or list(VARIANTS)
    out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        print(f"== {name}", flush=True)
        out[name] = r = run_variant(name)
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"  forger {r.get('forger')} item {r.get('item')} findings {r.get('findings')}")
        print(f"  hosted={r['hosted']} turn={r['turn_after']} rejected={r['rejected']} cheat={r['cheat']}")
        print(f"  gems {r['gems_before']} -> written {r['gems_written']} -> after {r['gems_after']}")
        for ln in r["log"][:8]:
            print("  log:", ln[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
