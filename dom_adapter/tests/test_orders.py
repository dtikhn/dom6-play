"""Writer tests against GUI-written snapshots (tests/fixtures/snaps).

Each case applies orders to a base .2h and compares the result with the
.2h the GUI wrote for the same action. Bytes that cannot match are masked:
the per-commander nonce at block offset +150, random squad ids, and the
checksum. A case passes when nothing else differs.
"""
from __future__ import annotations

import struct
import re

import pytest

from dom_adapter.binio import checksum as cks
from dom_adapter.binio.cursor import encode_xstr
from dom_adapter.fileformat.commander import COMMANDER_BLOCK_SIZE
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
from dom_adapter.model.game import GameState, load_game
from pathlib import Path
from dom_adapter.orders.apply import ApplyError, apply_orders
from dom_adapter.orders.validate import validate_all

from .conftest import FIXTURES

SNAPS = FIXTURES / "snaps"

CASES = {
    "patrol": ("t21/t21_00_opened", "t21/t21_02_patrol", [{"kind": "patrol", "cnr": 213}]),
    "sneak": ("t21/t21_07_attack_province", "t21/t21_08_sneak", [{"kind": "sneak", "cnr": 93, "province": 14}]),
    "ritual": ("t21/t21_08_sneak", "t21/t21_10_ritual_notarget", [{"kind": "cast_ritual", "cnr": 117, "spell": 930}]),
    "ritual_province": ("t21/t21_10_ritual_notarget", "t21/t21_11_ritual_province",
                        [{"kind": "cast_ritual", "cnr": 72, "spell": 643, "province": 7, "gems": 5}]),
    "monthly": ("t21/t21_11_ritual_province", "t21/t21_12_ritual_monthly", [{"kind": "monthly_ritual", "cnr": 101, "spell": 930}]),
    "unequip": ("t21/t21_21_equip", "t21/t21_22_unequip", [{"kind": "unequip", "cnr": 117, "slot": "misc1"}]),
    "equip_give": ("t21/t21_22_unequip", "t21/t21_23_item_to_cmdr",
                   [{"kind": "equip", "cnr": 117, "item": 319}, {"kind": "give_item", "cnr": 117, "slot": "misc1", "to": 202}]),
    "item_to_lab": ("t21/t21_23_item_to_cmdr", "t21/t21_24_item_to_lab", [{"kind": "unequip", "cnr": 202, "slot": "misc1"}]),
    "gems_take": ("t21/t21_24_item_to_lab", "t21/t21_30_gems_lab_to_cmdr", [{"kind": "gems", "cnr": 117, "path": "fire", "amount": 3}]),
    "gems_between": ("t21/t21_30_gems_lab_to_cmdr", "t21/t21_31_gems_cmdr_to_cmdr",
                     [{"kind": "gems", "cnr": 117, "path": "fire", "amount": -1}, {"kind": "gems", "cnr": 72, "path": "fire", "amount": 1}]),
    "give_gems": ("t21/t21_30_gems_lab_to_cmdr", "t21/t21_31_gems_cmdr_to_cmdr",
                  [{"kind": "give_gems", "cnr": 117, "path": "fire", "amount": 1, "to": 72}]),
    "gems_return": ("t21/t21_31_gems_cmdr_to_cmdr", "t21/t21_32_gems_pool",
                    [{"kind": "gems", "cnr": 117, "path": "fire", "amount": -2}, {"kind": "gems", "cnr": 72, "path": "fire", "amount": -1}]),
    "garrison_unrecruit": ("t21/t21_44_recruit_other", "t21/t21_46_disband",
                           [{"kind": "unrecruit", "province": 47, "unit": 31, "count": 1}, {"kind": "garrison", "units": [345]}]),
    "merge": ("t21/t21_50_squad_split", "t21/t21_51_squad_merge", [{"kind": "merge", "cnr": 138, "squad": 1, "into": 0}]),
    "own_stance": ("t21/t21_45_recruit_remove", "t21/t21_53_cmdr_stance",
                   [{"kind": "script", "cnr": 101, "slots": [], "own_order": "stay_behind_troops"}]),
    "own_target": ("t21/t21_53_cmdr_stance", "t21/t21_54_cmdr_target",
                   [{"kind": "script", "cnr": 117, "slots": [], "own_order": "attack", "own_target": "archers"}]),
    "placement": ("t21/t21_54_cmdr_target", "t21/t21_55_cmdr_placement", [{"kind": "placement", "cnr": 101, "x": -12, "y": 0}]),
    "conservative": ("t21/t21_55_cmdr_placement", "t21/t21_56_conservative_gems", [{"kind": "conservative_gems", "cnr": 72, "on": True}]),
    "squad_fire": ("t21/t21_56_conservative_gems", "t21/t21_57_squad_fire",
                   [{"kind": "squad", "cnr": 151, "squad": 1, "order": "fire", "target": "large_monsters"}]),
    "formation": ("t21/t21_57_squad_fire", "t21/t21_58_formation_skirm", [{"kind": "squad", "cnr": 84, "squad": 0, "formation": "skirmish"}]),
    "alchemy": ("t21/t21_32_gems_pool", "t21/t21_33_alchemy", [{"kind": "alchemy", "path": "air", "amount": 6}]),
    "temple": ("t21/t21_33_alchemy", "t21/t21_40_build_temple", [{"kind": "build_temple", "cnr": 106}]),
    "merc_bid_ind": ("t21/t21_60_formation_sparse", "t21/t21_70_merc_bid",
                     [{"kind": "merc_bid", "company": 0, "gold": 150, "province": 47}]),
    "merc_bid_musp": ("ea_t10/t10_02_1_merc_musp", "ea_t10/t10_02_2_merc_musp",
                      [{"kind": "merc_bid", "company": 1, "gold": 320, "province": 8}]),
    "merc_cancel_musp": ("ea_t10/t10_02_2_merc_musp", "ea_t10/t10_03_1_merc_musp_cancel",
                         [{"kind": "merc_cancel", "company": 1}]),
    "message": ("t21/t21_70_merc_bid", "t21/t21_71_message",
                [{"kind": "message", "nation": 56, "text": "I will find your pity nation and destroy you"}]),
    "gift_gems": ("t21/t21_71_message", "t21/t21_71b_send_gems", [{"kind": "gift_gems", "nation": 60, "path": "air", "amount": 3}]),
    "gift_item": ("t21/t21_71b_send_gems", "t21/t21_71c_send_item", [{"kind": "gift_item", "nation": 54, "item": 143}]),
    "nap": ("t21/t21_71c_send_item", "t21/t21_72_war_or_nap", [{"kind": "nap", "nation": 54}]),
    "gift_gold": ("t21/t21_72_war_or_nap", "t21/t21_73_gift_gold", [{"kind": "gift_gold", "nation": 56, "amount": 50}]),
    "end_turn": ("t21/t21_74_rename_cmdr", "t21/t21_76_end_turn", [{"kind": "end_turn"}]),
    # PD: each new level costs its number (25 -> 30 debits 140); the GUI redid the turn, so the search order goes too
    "pd_capital": ("t07/t07_06_search_A", "t07/t07_10_pd_5",
                   [{"kind": "defend", "cnr": 202}, {"kind": "pd", "province": 35, "levels": 5}]),
    "pd_other": ("t21/t21_42_build_fort", "t21/t21_43_pd_other_prov", [{"kind": "pd", "province": 47, "levels": 1}]),
    "move_2hops": ("t07/t07_01_move_A_to_Y", "t07/t07_03_move_A_2hops", [{"kind": "move", "cnr": 152, "province": 16, "via": 24}]),
    "research": ("t07/t07_03_move_A_2hops", "t07/t07_05_research_A", [{"kind": "research", "cnr": 152}]),
    "defend_search": ("t07/t07_05_research_A", "t07/t07_06_search_A", [{"kind": "defend", "cnr": 152}, {"kind": "search_sites", "cnr": 202}]),
    "transfer_existing": ("t07/t07_13_transfer_units", "t07/t07_14_formation",
                          [{"kind": "transfer", "to": 151, "squad": 1, "units": [3906, 3907, 3908, 3909, 3910]},
                           {"kind": "squad", "cnr": 151, "squad": 0, "formation": "line"}]),
    "squad_placement": ("t07/t07_14_formation", "t07/t07_15_placement", [{"kind": "squad", "cnr": 151, "squad": 0, "formation": "box", "x": 8}]),
    "squad_order": ("t07/t07_15_placement", "t07/t07_16_squad_order",
                    [{"kind": "squad", "cnr": 151, "squad": 0, "x": 0, "order": "hold_and_attack", "target": "rearmost"}]),
    "script": ("t07/t07_16_squad_order", "t07/t07_17_script",
               [{"kind": "squad", "cnr": 151, "squad": 0, "order": 0, "target": 0},
                {"kind": "script", "cnr": 202, "slots": [924, 763, 764, 252, "fly_attack"], "own_order": "cast_spells"}]),
    "script2": ("t07/t07_17_script", "t07/t07_17_script_2",
                [{"kind": "script", "cnr": 202, "slots": ["hold", "hold", "attack", 763], "own_order": "retreat"},
                 {"kind": "conservative_gems", "cnr": 202, "on": True}]),
}
# bytes the GUI changed as a side effect of unrelated clicks (stale parameters
# of other commanders): (cnr, block offset, width) masked before comparing.
EXTRA_MASK = {
    "patrol": [(101, 116, 5)],
    "ritual_province": [(101, 116, 1)],
    "script2": [(152, 116, 1)],
}
# cases where the GUI also changed something unrelated (stale parameters of
# other commanders) or where ids are random: compare after masking those spans.
MASK_RANDOM_SQUADS = {"split": ("t21/t21_46_disband", "t21/t21_50_squad_split",
                                [{"kind": "split", "cnr": 138, "units": [2185, 2192, 2193, 2196, 2197]}]),
                      "transfer_new": ("t07/t07_12_research_alloc", "t07/t07_13_transfer_units",
                                       [{"kind": "transfer", "to": 152, "units": [3906, 3907, 3908, 3909, 3910]}])}


def _mask_spans(h2: bytes, gs, extra: list[tuple[int, int, int]]) -> list[tuple[int, int]]:
    """(offset, width) spans to blank: every commander's +150 nonce plus `extra`."""
    out = []
    blocks = {}
    for c in gs.commanders(own_only=True):
        pat = struct.pack("<i", c["cnr"]) + encode_xstr(c["name"])
        for m in re.finditer(re.escape(pat), h2):
            blocks[c["cnr"]] = m.start() + len(pat)
            out.append((m.start() + len(pat) + 150, 2))
    for cnr, off, width in extra:
        out.append((blocks[cnr] + off, width))
    return out


def _masked(b: bytes, spans_: list[tuple[int, int]]) -> bytes:
    buf = bytearray(b)
    buf[34:36] = bytes(2)  # header compnbr changes between GUI sessions
    for o, width in spans_:
        buf[o:o + width] = bytes(width)
    return bytes(buf[:-2])


def _parse(data: bytes) -> GameState:
    return GameState(doc=parse_document(data, parse_body), path=Path("<bytes>"))


def _load(name: str):
    turn = name.split("/")[0]
    trn = SNAPS / turn / "mid_ind.trn"
    if not trn.exists():     # other games' fixture directories hold one nation's turn file
        trn, = [t for t in (SNAPS / turn).glob("*.trn") if not t.name.startswith("hosted_")]
    return load_game(trn), (SNAPS / f"{name}.2h").read_bytes()


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
@pytest.mark.parametrize("case", sorted(CASES))
def test_writer_matches_gui(case):
    base, expect, orders = CASES[case]
    gs, b = _load(base)
    e = (SNAPS / f"{expect}.2h").read_bytes()
    for o, probs in validate_all(orders, gs, od=_parse(b)):
        assert not [p for p in probs if p.severity == "error"], (o, probs)
    new, patches, warns = apply_orders(b, orders, gs)
    assert cks.verify(new)
    mask = _mask_spans(e, gs, EXTRA_MASK.get(case, []))
    assert _masked(new, mask) == _masked(e, mask), case


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
@pytest.mark.parametrize("case", sorted(MASK_RANDOM_SQUADS))
def test_writer_new_squad(case):
    base, expect, orders = MASK_RANDOM_SQUADS[case]
    gs, b = _load(base)
    e = (SNAPS / f"{expect}.2h").read_bytes()
    new, patches, warns = apply_orders(b, orders, gs)
    ours, theirs = _parse(new), _parse(e)
    # same squad membership structure, ids aside
    def shape(g):
        return [(c["cnr"], [sorted(s["units"]) for s in c["squads"]]) for c in g.commanders()]
    assert shape(ours) == shape(theirs)


def test_recruit_appends_queue():
    gs, b = _load("t21/t21_43_pd_other_prov")
    new, patches, warns = apply_orders(b, [{"kind": "recruit", "province": 47, "unit": 31, "count": 2}], gs)
    od = _parse(new)
    q = od.recruit_queue(od.province_record(47))
    assert [u["unit"]["id"] for u in q["units"]] == [31, 31]
    assert [u["gold"] for u in q["units"]] == [7, 7]   # the price the GUI wrote in t21_44 (E17)
    assert not any(w["code"] == "COST_UNKNOWN" for w in warns)


def test_hosted_turn_reflects_orders():
    """Turn 22 produced by the headless host from the E13 batch (docs/RE_LOG.md E13)."""
    gs = load_game(SNAPS / "t21" / "hosted_t22_mid_ind.trn")
    assert gs.turn == 22
    cs = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    assert cs[213]["order"]["name"] == "patrol"
    assert cs[84]["order"]["name"] == "preach"
    assert cs[93]["unit"]["location"] == 2
    assert cs[202]["items"]["misc1"]["id"] == 319 and cs[202]["gems"] == {"earth": 2} and cs[202]["battle"]["conservative_gems"]
    assert cs[151]["battle"]["placement"] == [5, 2]
    assert len(cs[100]["squads"]) == 1 and len(cs[100]["squads"][0]["units"]) == 12
    assert gs.research()["queue"] == ["construction", "enchantment"]
    assert any(i["id"] == 7 for i in gs.lab_items())
    p = {p["id"]: p for p in gs.provinces()}
    assert p[47]["defence"] == 3 and p[53]["temple"]


def test_apply_errors():
    gs, b = _load("t21/t21_00_opened")
    with pytest.raises(ApplyError):
        apply_orders(b, [{"kind": "equip", "cnr": 117, "item": 9999}], gs)
    with pytest.raises(ApplyError):
        apply_orders(b, [{"kind": "gems", "cnr": 117, "path": "death", "amount": 1}], gs)


def test_recruit_gold():
    """The GUI deducts the price when queueing and refuses beyond the treasury (E17); with the order
    file state that is an error, judged against the gold left after the earlier orders."""
    gs, b = _load("t21/t21_00_opened")
    ok = validate_all([{"kind": "recruit", "province": 47, "unit": 31, "count": 2}], gs, od=_parse(b))
    assert not [p for _, ps in ok for p in ps if p.code in ("LOW_GOLD", "NOT_ENOUGH_GOLD")]
    bad = validate_all([{"kind": "recruit", "province": 47, "unit": 31, "count": 200}], gs, od=_parse(b))
    probs = [p for _, ps in bad for p in ps]
    assert [p.code for p in probs if p.severity == "error"] == ["NOT_ENOUGH_GOLD"]
    g = next(p for p in probs if p.code == "NOT_ENOUGH_GOLD")
    assert g.evidence == "confirmed" and g.data["total"] == 1400 and g.rule == "recruit.gold"
    # a temple first (300 of 676 gold), then 60 militia (420 > 376): the building's gold counts
    chain = validate_all([{"kind": "build_temple", "cnr": 106}, {"kind": "recruit", "province": 47, "unit": 31, "count": 60}], gs, od=_parse(b))
    assert [p.code for _, ps in chain for p in ps if p.is_error] == ["NOT_ENOUGH_GOLD"]
    # two recruits in a row: the second is judged against the reduced gold (no double counting)
    two = validate_all([{"kind": "recruit", "province": 47, "unit": 31, "count": 50}, {"kind": "recruit", "province": 47, "unit": 31, "count": 50}], gs, od=_parse(b))
    assert [p.code for _, ps in two for p in ps if p.is_error] == ["NOT_ENOUGH_GOLD"] and not [p for p in two[0][1] if p.is_error]
    # without the order file only a warning is possible
    nood = validate_all([{"kind": "recruit", "province": 47, "unit": 31, "count": 200}], gs)
    assert [p.code for _, ps in nood for p in ps if p.code not in ("NOT_NATIONAL", "RECRUIT_RESOURCES")] == ["LOW_GOLD"]


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_fort_order_matches_gui():
    """t21_41 -> t21_42: the GUI empties the capital's queue (refund 617) and replaces Sevree's lab order by a
    first fort in 53: gold 76 -> 293 (Palisades 1000), order 20 parameter 1, and the province's
    under_construction set to 1. Without the construction mark the host aborts the turn (RE_LOG E19)."""
    gs, b = _load("t21/t21_41_build_lab")
    e = _parse((SNAPS / "t21" / "t21_42_build_fort.2h").read_bytes())
    orders = [{"kind": "unrecruit", "province": 35, "unit": u, "count": n} for u, n in ((3282, 6), (3281, 3), (3286, 1))]
    new = _parse(apply_orders(b, orders + [{"kind": "build_fort", "cnr": 106}], gs)[0])
    assert new.treasury()["gold"] == e.treasury()["gold"] == 293
    c, g = new.commander_record(106), e.commander_record(106)
    assert (c.get("order"), c.get("parameter")) == (g.get("order"), g.get("parameter")) == (20, 1)
    assert new.province_record(53).get("under_construction") == e.province_record(53).get("under_construction") == 1
    # emptying the queue zeroes the recruitment counters as the GUI does (stored commander points 2 -> 0, E27)
    for name in ("unk_a0", "com_points_stored", "com_waiting", "unk_d1", "unk_d2"):
        assert new.province_record(35).get(name) == e.province_record(35).get(name) == 0, name
    back = _parse(apply_orders(new.doc.serialize(recompute_checksum=True), [{"kind": "defend", "cnr": 106}], gs)[0])
    assert back.province_record(53).get("under_construction") == 0 and back.treasury()["gold"] == 1293


def test_diplomacy_replies():
    """nap --accept / --decline (kinds 5/6, host-confirmed in E22) and war (kind 3, confirmed in foxgame, E86) as queued actions."""
    gs, b = _load("t21/t21_00_opened")
    orders = [{"kind": "nap_accept", "nation": 56}, {"kind": "nap_decline", "nation": 54}, {"kind": "declare_war", "nation": 60}]
    res = dict((o["kind"], ps) for o, ps in validate_all(orders, gs, od=_parse(b)))
    assert not res["nap_accept"] and not res["nap_decline"]
    assert "UNCONFIRMED_ORDER" not in [p.code for p in res["declare_war"]]
    new, patches, warns = apply_orders(b, orders, gs)
    assert [(a["kind"], a["nation"]["id"]) for a in _parse(new).diplomacy()] == [("nap_accept", 56), ("nap_decline", 54), ("declare_war", 60)]
