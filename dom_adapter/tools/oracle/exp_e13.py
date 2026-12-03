"""Experiment E13 on the harness: a batch of 25 orders written with the tree-based writer,
hosted headlessly, results printed. Reproduces the one known host rejection (a plain move from 40
to 35, three provinces away; not a besieged fort as first read: E40, E69),
`invalid host_order 1 (lnr 40, myland 1, myfort 1, lab 0, sneaking 0)`.

Base: corpus/snaps/van3/t21_00_opened (turn 21, Ind just opened, no orders) dropped onto
a copy of corpus/vanilla_save/van3. Scratch game: corpus/scratch_save/van3.

    .venv/Scripts/python.exe tools/oracle/exp_e13.py [--no-host] [--synth] [--pythium-stale]

`--synth` replaces the GUI-written mid_ind.2h by one synthesized from the .trn (E14);
`--pythium-stale` leaves Pythium's turn-10 .2h untouched instead of ending its turn.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

SNAP = ROOT / "corpus/snaps/van3/t21_00_opened"
SRC = ROOT / "corpus/vanilla_save/van3"
SCRATCH = ROOT / "corpus/scratch_save"

ORDERS = [
    {"kind": "patrol", "cnr": 213},
    {"kind": "forge", "cnr": 101, "item": 7},
    {"kind": "sneak", "cnr": 93, "province": "ADJ"},
    {"kind": "cast_ritual", "cnr": 117, "spell": 930},
    {"kind": "cast_ritual", "cnr": 72, "spell": 643, "province": 7, "gems": 5},
    {"kind": "build_temple", "cnr": 106},
    {"kind": "split", "cnr": 138, "units": [2185, 2192, 2193, 2196, 2197]},
    {"kind": "move", "cnr": 138, "province": 24},
    {"kind": "move", "cnr": 105, "province": 35, "direct": True},   # a plain move 3 provinces away: the rejection (E40, E69)
    {"kind": "preach", "cnr": 84},
    {"kind": "transfer", "to": 100, "units": "SQUAD:151:1"},
    {"kind": "search_sites", "cnr": 100},
    {"kind": "squad", "cnr": 138, "squad": 0, "formation": "skirmish", "order": "hold_and_attack", "target": "rearmost", "x": 3, "y": -2},
    {"kind": "script", "cnr": 151, "slots": [200, 216, "hold"], "own_order": "cast_spells", "own_target": "none"},
    {"kind": "placement", "cnr": 151, "x": 5, "y": 2},
    {"kind": "equip", "cnr": 202, "item": 319},
    {"kind": "gems", "cnr": 202, "path": "earth", "amount": 2},
    {"kind": "conservative_gems", "cnr": 202, "on": True},
    {"kind": "research_queue", "schools": ["construction", "enchantment"]},
    {"kind": "recruit", "province": 47, "unit": 31, "count": 2},
    {"kind": "pd", "province": 47, "levels": 2},
    {"kind": "message", "nation": 56, "text": "hello from the cli"},
    {"kind": "gift_gold", "nation": 56, "amount": 10},
    {"kind": "nap", "nation": 56},
    {"kind": "end_turn"},
]


def main() -> None:
    host = "--no-host" not in sys.argv
    exp = Experiment("e13", base=SRC, scratch_root=SCRATCH, nations=["mid_ind", "mid_pythium"])
    gdir = exp.setup()
    # the base copy brings every file of the live game; the turn-21 snapshot replaces the turn files
    for f in SNAP.iterdir():
        if f.is_file():
            (gdir / f.name).write_bytes(f.read_bytes())
    if "--synth" in sys.argv:
        from dom_adapter.fileformat.twoh import summary, synthesize_2h
        gui = (gdir / "mid_ind.2h").read_bytes()
        synth = synthesize_2h((gdir / "mid_ind.trn").read_bytes())
        (gdir / "mid_ind.2h").write_bytes(synth)
        print("synthesized mid_ind.2h:", summary(synth), "| differs from GUI file only in compnbr:",
              synth[:34] == gui[:34] and synth[38:-2] == gui[38:-2])
    gs = exp.state("mid_ind")
    od = exp.orders_state("mid_ind")
    orders = [dict(o) for o in ORDERS]
    for o in orders:
        if o.get("province") == "ADJ":
            c = next(c for c in gs.commanders(own_only=True) if c["cnr"] == o["cnr"])
            o["province"] = gs.map.adjacent(c["unit"]["location"])[0]
        if isinstance(o.get("units"), str) and o["units"].startswith("SQUAD:"):
            _, cnr, idx = o["units"].split(":")
            c = od.commander_record(int(cnr))
            o["units"] = od.squad_units().get(c.get(f"squad{idx}"), [])
    res = exp.orders("mid_ind", orders)
    for kind, f in res["findings"]:
        print(f"validate {kind}: {f['severity']} {f['code']} [{f['evidence']}] {f['message']}")
    if any(f["severity"] == "error" for _, f in res["findings"]):
        sys.exit("validation errors")
    (gdir / "mid_ind.orders.e13.json").write_text(json.dumps(orders, indent=1))
    print("patches:", len(res["patches"]), "warnings:", res["warnings"])
    if "--pythium-stale" not in sys.argv:
        exp.end_turn("mid_pythium")
    if not host:
        for nf in exp.nations:
            v = exp.verify(nf)
            print(f"verify {nf}: ok={v.ok} crc={v.crc_computed}/{v.crc_read}")
        return
    r = exp.run()
    print(r.summary())
    new_gs = exp.state("mid_ind")
    print("new turn:", new_gs.turn)
    for c in new_gs.commanders(own_only=True):
        u = c["unit"]
        print(f"  {c['cnr']:4d} {c['name'][:16]:16s} prov {u['location'] if u else '?':>3} order {c['order']['name']:12s} p={c['order']['parameter']} "
              f"gems={c['gems']} items={ {k: v['name'] for k, v in c['items'].items()} }")
    print("treasury:", new_gs.treasury())
    expected = [x for x in r.host.rejected_orders if x["order"] == 1 and x["lnr"] == 40]
    print("E13 rejection reproduced:" if expected else "E13 rejection NOT reproduced:", r.host.rejected_orders)


if __name__ == "__main__":
    main()
