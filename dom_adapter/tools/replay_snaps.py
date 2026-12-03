"""Replay GUI snapshot pairs through the writer and report residual byte diffs.

For each case: take the base snapshot's .2h, apply the listed orders with the
same code `dom write` uses, and diff the result against the GUI-written
snapshot. Residual spans are labelled by region; the +150 nonce and the
checksum are ignored. Usage: python tools/replay_snaps.py [case-name-filter]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from map2h import regions, label  # noqa: E402
from diffmap import spans  # noqa: E402
from dom_adapter.model.game import load_game, load_orders  # noqa: E402
from dom_adapter.orders.apply import apply_orders  # noqa: E402

S = Path("corpus/snaps/van3")

CASES = [
    ("t21_00_opened", "t21_02_patrol", [{"kind": "patrol", "cnr": 213}]),
    ("t21_02_patrol", "t21_01_move_then_defend", [{"kind": "move", "cnr": 101, "province": 33}]),
    ("t21_01_move_then_defend", "t21_07_attack_province", [{"kind": "move", "cnr": 138, "province": 24}]),
    ("t21_07_attack_province", "t21_08_sneak", [{"kind": "sneak", "cnr": 93, "province": 14}]),
    ("t21_08_sneak", "t21_10_ritual_notarget", [{"kind": "cast_ritual", "cnr": 117, "spell": 930}]),
    ("t21_10_ritual_notarget", "t21_11_ritual_province", [{"kind": "cast_ritual", "cnr": 72, "spell": 643, "province": 7, "gems": 5}]),
    ("t21_11_ritual_province", "t21_12_ritual_monthly", [{"kind": "monthly_ritual", "cnr": 101, "spell": 930}]),
    ("t21_12_ritual_monthly", "t21_13_research_queue2", [{"kind": "research_queue", "schools": ["enchantment", "blood"]}]),
    ("t21_13_research_queue2", "t21_14_research_remove", [{"kind": "research_queue", "schools": ["enchantment"]}]),
    ("t21_20_forge", "t21_21_equip", [{"kind": "equip", "cnr": 117, "item": 319}]),
    ("t21_21_equip", "t21_22_unequip", [{"kind": "unequip", "cnr": 117, "slot": "misc1"}]),
    ("t21_22_unequip", "t21_23_item_to_cmdr", [{"kind": "equip", "cnr": 117, "item": 319}, {"kind": "give_item", "cnr": 117, "slot": "misc1", "to": 202}]),
    ("t21_23_item_to_cmdr", "t21_24_item_to_lab", [{"kind": "unequip", "cnr": 202, "slot": "misc1"}]),
    ("t21_24_item_to_lab", "t21_30_gems_lab_to_cmdr", [{"kind": "gems", "cnr": 117, "path": "fire", "amount": 3}]),
    ("t21_30_gems_lab_to_cmdr", "t21_31_gems_cmdr_to_cmdr", [{"kind": "gems", "cnr": 117, "path": "fire", "amount": -1}, {"kind": "gems", "cnr": 72, "path": "fire", "amount": 1}]),
    ("t21_31_gems_cmdr_to_cmdr", "t21_32_gems_pool", [{"kind": "gems", "cnr": 117, "path": "fire", "amount": -2}, {"kind": "gems", "cnr": 72, "path": "fire", "amount": -1}]),
    ("t21_33_alchemy", "t21_40_build_temple", [{"kind": "build_temple", "cnr": 106}]),
    ("t21_43_pd_other_prov", "t21_44_recruit_other", [{"kind": "recruit", "province": 47, "unit": 31, "count": 2}]),
    ("t21_44_recruit_other", "t21_46_disband", [{"kind": "unrecruit", "province": 47, "unit": 31, "count": 1}, {"kind": "garrison", "units": [345]}]),
    ("t21_46_disband", "t21_50_squad_split", [{"kind": "split", "cnr": 138, "units": [2185, 2192, 2193, 2196, 2197]}]),
    ("t21_50_squad_split", "t21_51_squad_merge", [{"kind": "merge", "cnr": 138, "squad": 1, "into": 0}]),
    ("t21_51_squad_merge", "t21_52_squad_to_cmdr", [{"kind": "transfer", "to": 84, "units": "SQUAD:138:0"}]),
    ("t21_45_recruit_remove", "t21_53_cmdr_stance", [{"kind": "script", "cnr": 101, "slots": [], "own_order": "stay_behind_troops"}]),
    ("t21_53_cmdr_stance", "t21_54_cmdr_target", [{"kind": "script", "cnr": 117, "slots": [], "own_order": "attack", "own_target": "archers"}]),
    ("t21_54_cmdr_target", "t21_55_cmdr_placement", [{"kind": "placement", "cnr": 101, "x": -12, "y": 0}]),
    ("t21_55_cmdr_placement", "t21_56_conservative_gems", [{"kind": "conservative_gems", "cnr": 72, "on": True}]),
    ("t21_56_conservative_gems", "t21_57_squad_fire", [{"kind": "squad", "cnr": 151, "squad": 1, "order": "fire", "target": "large_monsters"}]),
    ("t21_57_squad_fire", "t21_58_formation_skirm", [{"kind": "squad", "cnr": 84, "squad": 0, "formation": "skirmish"}]),
    ("t21_58_formation_skirm", "t21_59_formation_double", [{"kind": "squad", "cnr": 84, "squad": 0, "formation": "double_line"}]),
    ("t21_59_formation_double", "t21_60_formation_sparse", [{"kind": "squad", "cnr": 84, "squad": 0, "formation": "sparse"}]),
    ("t21_70_merc_bid", "t21_71_message", [{"kind": "message", "nation": 56, "text": "I will find your pity nation and destroy you"}]),
    ("t21_71_message", "t21_71b_send_gems", [{"kind": "gift_gems", "nation": 60, "path": "air", "amount": 3}]),
    ("t21_71b_send_gems", "t21_71c_send_item", [{"kind": "gift_item", "nation": 54, "item": 143}]),
    ("t21_71c_send_item", "t21_72_war_or_nap", [{"kind": "nap", "nation": 54}]),
    ("t21_72_war_or_nap", "t21_73_gift_gold", [{"kind": "gift_gold", "nation": 56, "amount": 50}]),
    ("t21_74_rename_cmdr", "t21_76_end_turn", [{"kind": "end_turn"}]),
    ("t07_01_move_A_to_X", "t07_01_move_A_to_Y", [{"kind": "move", "cnr": 152, "province": 24}]),
    ("t07_01_move_A_to_Y", "t07_03_move_A_2hops", [{"kind": "move", "cnr": 152, "province": 16, "via": 24}]),
    ("t07_03_move_A_2hops", "t07_05_research_A", [{"kind": "research", "cnr": 152}]),
    ("t07_05_research_A", "t07_06_search_A", [{"kind": "defend", "cnr": 152}, {"kind": "search_sites", "cnr": 202}]),
    ("t07_12_research_alloc", "t07_13_transfer_units", [{"kind": "transfer", "to": 152, "units": [3906, 3907, 3908, 3909, 3910]}]),
    ("t07_13_transfer_units", "t07_14_formation", [{"kind": "transfer", "to": 151, "squad": 1, "units": [3906, 3907, 3908, 3909, 3910]}, {"kind": "squad", "cnr": 151, "squad": 0, "formation": "line"}]),
    ("t07_14_formation", "t07_15_placement", [{"kind": "squad", "cnr": 151, "squad": 0, "formation": "box", "x": 8}]),
    ("t07_15_placement", "t07_16_squad_order", [{"kind": "squad", "cnr": 151, "squad": 0, "x": 0, "order": "hold_and_attack", "target": "rearmost"}]),
    ("t07_16_squad_order", "t07_17_script", [{"kind": "squad", "cnr": 151, "squad": 0, "order": 0, "target": 0}, {"kind": "script", "cnr": 202, "slots": [924, 763, 764, 252, "fly_attack"], "own_order": "cast_spells"}]),
    ("t07_17_script", "t07_17_script_2", [{"kind": "script", "cnr": 202, "slots": ["hold", "hold", "attack", 763], "own_order": "retreat"}]),
]


def run(filt: str | None) -> None:
    total = 0
    for base, expect, orders in CASES:
        if filt and filt not in expect:
            continue
        b = (S / base / "mid_ind.2h").read_bytes()
        e = (S / expect / "mid_ind.2h").read_bytes()
        gs = load_game(S / base / "mid_ind.trn")
        od = load_orders(S / base / "mid_ind.2h")
        for o in orders:
            if isinstance(o.get("units"), str) and o["units"].startswith("SQUAD:"):
                _, cnr, idx = o["units"].split(":")
                c = od.commander_record(int(cnr))
                o["units"] = od.squad_units().get(c.get(f"squad{idx}"), [])
        try:
            new, patches, warns = apply_orders(b, orders, gs)
        except Exception as ex:  # noqa: BLE001
            print(f"== {base} -> {expect}: ERROR {type(ex).__name__}: {ex}")
            total += 1
            continue
        regs = regions(e, (S / expect / "mid_ind.trn").read_bytes())
        sp = []
        for off, ln, a, bb in spans(new, e):
            lab = label(regs, off)
            if off in (34, 35) or off >= len(e) - 2 or lab.endswith("+150") or lab.endswith("+151"):
                continue
            sp.append((off, ln, lab, a[:30], bb[:30]))
        status = "OK" if not sp else f"{len(sp)} residual"
        print(f"== {base} -> {expect}: {status}" + (f"  warnings={[w['code'] for w in warns]}" if warns else ""))
        for off, ln, lab, a, bb in sp[:8]:
            print(f"     {off:#07x} {ln:3d} {lab:30s} ours {a:30s} gui {bb}")
        total += bool(sp)
    print("cases with residual diffs:", total)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
