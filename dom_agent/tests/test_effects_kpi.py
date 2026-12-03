"""The effects check (orders the host accepted but that changed nothing) and the KPI / trend columns."""
from __future__ import annotations

import csv
from pathlib import Path

from dom_agent.effects import TurnState, _ids, check
from dom_agent.kpi import gems_text, parse_gems, trend_line, turn_kpis


def test_ids_ranges():
    assert _ids("326,334,532-535") == [326, 334, 532, 533, 534, 535] and _ids("") == []


def _states():
    before = TurnState(prov={1: 10, 2: 10, 3: 20, 173: 83, 9: 30}, unit_holder={100: 1, 101: 1},
                       carried={9: {327}}, item_count={369: 1, 327: 1}, item_name={369: "Amulet of Antimagic"})
    after = TurnState(prov={1: 10, 2: 11, 3: 20, 173: 83}, unit_holder={100: 1, 101: 1},
                      carried={3: set()}, item_count={369: 1}, item_name={369: "Amulet of Antimagic"},
                      claimed={83: "Man"})
    return before, after


def test_check_finds_orders_without_effect():
    before, after = _states()
    orders = [{"kind": "move", "cnr": 1, "province": 12},            # still in 10: flagged
              {"kind": "move", "cnr": 2, "province": 12},            # moved on to 11: fine
              {"kind": "transfer", "to": 3, "units": [100, 101]},    # still under #1: flagged
              {"kind": "forge", "cnr": 3, "item": 369},              # no new amulet: flagged
              {"kind": "forge", "cnr": 3, "item": 327},              # its bearer #9 died: not judged
              {"kind": "equip", "cnr": 3, "item": 369},              # not carried: flagged
              {"kind": "claim_throne", "cnr": 173},                  # Man holds the claim: flagged
              {"kind": "move", "cnr": 9, "province": 40},            # dead: left out
              {"kind": "cast_ritual", "cnr": 3, "spell": 1}]         # not checked
    lines, n = check(orders, before, after)
    text = "\n".join(lines)
    assert n == 6 and len(lines) == 5
    assert "move of #1 toward 12: it is still in 10" in text and "#2" not in text
    assert "transfer of 2 unit(s) to #3: none is under #3; they are with #1" in text
    assert "forge of Amulet of Antimagic x1: 0 more" in text and "327" not in text
    assert "equip of Amulet of Antimagic on #3" in text
    assert "claim_throne by #173 in 83: the throne there is claimed by Man" in text
    lines, n = check(orders, before, after, skip_cnrs={1, 173})    # already in the host report as rejected
    assert not any("#1 " in x or "#173" in x for x in lines)


def test_turn_kpis():
    tr = {"gold": 119, "gems": {"fire": 45, "earth": 39, "death": 20},
          "at_turn_start": {"gold": 1597, "gems": {"fire": 45, "earth": 55, "death": 20}}}
    k = turn_kpis(tr, [{"kind": "cast_ritual"}, {"kind": "monthly_ritual"}, {"kind": "forge"}],
                  [{"order": "defend", "paths": "F1E2"}, {"order": "defend", "paths": ""},
                   {"order": "defend", "paths": "H1"}, {"order": "research", "paths": "E2"}],
                  [{"owner": "us", "claimed_by": "us"}, {"owner": "us", "claimed_by": ""}, {"owner": "Man", "claimed_by": "Man"}])
    assert k == {"gold_start": 1597, "gems_start": "F45 A0 W0 E55 S0 D20 N0 G0 B0", "gems_spent": "E16",
                 "rituals": 2, "forges": 1, "mages_defend": 1, "thrones_owned": 2, "thrones_claimed": 1}
    assert parse_gems("F45 A0 E55") == {"F": 45, "A": 0, "E": 55}
    assert gems_text({"death": 3}).startswith("F0 A0 W0 E0 S0 D3")


def _metrics(p: Path, rows: list[dict]) -> None:
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["nation_file", "turn", "gems_start", "gems_spent", "rituals", "forges"])
        w.writeheader()
        for r in rows:
            w.writerow(r)


def test_trend_line(tmp_path):
    p = tmp_path / "metrics.csv"
    assert trend_line(p, "mid_ulm", {"death": 50}) == ""
    rows = [{"nation_file": "mid_ulm", "turn": t, "gems_start": f"E{30 + t} D{20 + 3 * t} N{40 - t}",
             "gems_spent": "E5", "rituals": 0, "forges": 1} for t in range(1, 7)]
    rows.append({"nation_file": "other", "turn": 6, "gems_start": "D1", "gems_spent": "D1", "rituals": 9, "forges": 0})
    _metrics(p, rows)
    line = trend_line(p, "mid_ulm", {"earth": 60, "death": 41, "nature": 34})
    # death grew six turns running and nothing drew on it; earth was spent; nature shrank every turn
    assert line == ("Gem pools nobody draws on (from your last turns): death 41 (none spent for 6+ turns). "
                    "last turn: 0 ritual(s) cast, 1 item(s) forged.")
    assert trend_line(p, "mid_ulm", {"death": 10}) == ""          # small pools are not worth a line
    assert trend_line(p, "mid_ulm", {"death": 30}) == ""          # fell since the last turn's start (38): drawn on


def test_transfers_are_judged_unit_by_unit_and_along_chains():
    """asph1 T26: 41 of 45 units arrived and the report said every order took effect; T45: a chain was flagged."""
    from dom_agent.effects import _transfers
    after = TurnState(prov={3: 20, 4: 20, 5: 20}, unit_holder={100: 3, 101: 3, 102: None, 103: None, 200: 5, 201: 5},
                      unit_type={102: "Sagittarian Carcass", 103: "Carrion Fury"})
    lines, n = _transfers([{"kind": "transfer", "to": 3, "units": [100, 101, 102, 103]},
                           {"kind": "transfer", "to": 4, "units": [200, 201]},          # passed on below
                           {"kind": "transfer", "to": 5, "units": [200, 201]}], after)
    assert n == 2 and len(lines) == 1
    assert lines[0] == ("transfer of 4 unit(s) to #3: 2 did not arrive (1 x Sagittarian Carcass, 1 x Carrion Fury); "
                        "they are with no squad")


def test_transfer_to_a_commander_that_fought_names_the_rout():
    """hellenika_test T13: a falxman given to #255, who moved into a battle at 4, stood unled back in 15."""
    from dom_agent.effects import _transfers
    after = TurnState(prov={255: 4}, unit_holder={447: 255, 459: None}, unit_type={459: "Kaeonian Falxman"}, battles={4})
    lines, _ = _transfers([{"kind": "transfer", "to": 255, "units": [447, 459]},
                           {"kind": "move", "cnr": 255, "province": 4}], after)
    assert "1 did not arrive" in lines[0] and "#255 fought at 4: units that rout" in lines[0]


def test_move_line_says_whether_there_was_a_battle():
    before = TurnState(prov={1: 10, 2: 10})
    after = TurnState(prov={1: 10, 2: 10}, battles={12})
    lines, n = check([{"kind": "move", "cnr": 1, "province": 12}, {"kind": "move", "cnr": 2, "province": 14, "via": 13}],
                     before, after)
    assert n == 2
    assert "there was a battle in 12 this turn and the file does not say who fought in it" in lines[0]
    assert "cause unknown" in lines[1]


def test_a_stuck_army_fought_only_when_the_battle_lists_it():
    """foxgame Marignon T36: 10 commanders kept out of 31 by a pact were told "there was a battle in 31" (a scout of
    theirs was found there); T87: #322 fought at 23, #678 and #407 never left 41 (23 is a sea)."""
    before = TurnState(prov={1: 29, 2: 29, 322: 41, 678: 41, 407: 41, 9: 5, 10: 6},
                       owner={31: 79, 23: 0}, owner_name={31: "Vanarus", 23: "Independents"}, pacts={79}, sea={23},
                       diplomacy="binding")
    after = TurnState(prov={1: 29, 2: 29, 322: 41, 678: 41, 407: 41, 9: 5, 10: 6}, battles={31, 23},
                      fighters={31: {73: "Scout"}, 23: {322: "Paladin"}})
    lines, n = check([{"kind": "move", "cnr": 1, "province": 31}, {"kind": "move", "cnr": 2, "province": 31},
                      {"kind": "move", "cnr": 322, "province": 23}, {"kind": "move", "cnr": 678, "province": 23},
                      {"kind": "move", "cnr": 407, "province": 23}, {"kind": "sneak", "cnr": 9, "province": 7},
                      {"kind": "move", "cnr": 10, "province": 8}], before, after)
    text = "\n".join(lines)
    assert n == 7 and len(lines) == 5
    assert ("move of 2 commanders (#1 #2) toward 31: they are still in 29; no battle this turn lists them; likely cause: "
            "Vanarus held 31 and had a pact with you") in text
    assert "battle in 31" not in text and "fought in 31" not in text
    assert "move of #322 toward 23: it is still in 41; it fought in 23 this turn" in text
    assert ("move of 2 commanders (#678 #407) toward 23: they are still in 41; no battle this turn lists them; likely "
            "cause: 23 is a sea: a move into a sea is refused whole when the army's size exceeds the commander's largest "
            "Gift of Water Breathing") in text
    assert "sneak of #9 toward 7: it is still in 5; no battle this turn lists it; likely cause: it was a stealth move" in text
    assert "move of #10 toward 8: it is still in 6; no battle this turn lists it; cause unknown" in text
    before.diplomacy = "non-binding"                     # a pact the game does not enforce is no cause
    lines, _ = check([{"kind": "move", "cnr": 1, "province": 31}], before, after)
    assert "pact" not in lines[0] and "cause unknown" in lines[0]


def test_a_reused_commander_number_is_not_the_same_commander():
    """foxgame Marignon T88: #488 was a Friar in 131 that died; the number came back as an Adventurer in 34, and the
    report said "#488 fought at 34, 134" and that its march had stopped."""
    before = TurnState(prov={488: 131, 5: 10}, ctype={488: "Friar", 5: "Paladin"}, cname={488: "Sezilie", 5: "Ann"},
                       unit_holder={4287: None})
    after = TurnState(prov={488: 34, 5: 10}, ctype={488: "Adventurer", 5: "Paladin"}, cname={488: "Ecus", 5: "Ann"},
                      order={488: "defend"}, unit_holder={4287: None}, battles={34, 134},
                      fighters={34: {488: "Adventurer"}, 134: {}})
    orders = [{"kind": "transfer", "to": 488, "units": [4287]}, {"kind": "move", "cnr": 488, "province": 134},
              {"kind": "move", "cnr": 5, "province": 12}]
    lines, n = check(orders, before, after)
    assert not any("488" in x for x in lines) and n == 1 and "#5" in lines[0]
    # a shape change keeps the name, a renaming keeps the type: the same commander
    after.ctype[488], after.cname[488] = "Friar", "Brother Sezilie"
    lines, _ = check(orders, before, after)
    assert any("#488" in x for x in lines)


def test_a_march_given_earlier_that_stopped_is_reported():
    """foxgame Marignon T82: #39 (21 -> 41 -> 49) and #524 (38 -> 49), ordered in an earlier turn, stood on defend; the
    report said every order took effect because neither was in last turn's ledger."""
    before = TurnState(prov={39: 21, 524: 38, 75: 12, 22: 7, 73: 48, 7: 5},
                       order={39: "move>41>>49", 524: "move>49", 75: "move>7>>3", 22: "move>3", 73: "sneak",
                              7: "move>6"})
    after = TurnState(prov={39: 21, 524: 38, 75: 7, 22: 3, 73: 48, 7: 5},
                      order={39: "defend", 524: "defend", 75: "move>3", 22: "defend", 73: "sneak", 7: "defend"})
    lines, n = check([{"kind": "defend", "cnr": 7}], before, after)        # #7's march was replaced on purpose
    assert n == 4 and len(lines) == 2
    assert lines[0].startswith("move (given before last turn) of #39 toward 49: stopped in 21 and is no longer marching")
    assert lines[1].startswith("move (given before last turn) of #524 toward 49: stopped in 38")


def test_a_summon_that_brought_nothing():
    """foxgame Ulm T59, T60: Summon Sea Lions cast from a land lab; the gems were taken and no Leocampus came."""
    info = {960: {"spell": "Summon Sea Lions", "unit": 1063, "name": "Leocampus", "underwater": "only underwater (UW)"},
            1008: {"spell": "Summon Earth Elementals", "unit": 500, "name": "Earth Elemental", "underwater": ""}}
    before = TurnState(prov={263: 40, 379: 40}, unit_holder={1: 263}, unit_type_id={1: 1063})
    after = TurnState(prov={263: 40, 379: 40}, unit_holder={1: 263, 2: None}, unit_type_id={1: 1063, 2: 500})
    orders = [{"kind": "cast_ritual", "cnr": 263, "spell": 960}, {"kind": "cast_ritual", "cnr": 379, "spell": 1008},
              {"kind": "cast", "cnr": 379, "spell": 960, "province": 70},       # a remote cast: not judged
              {"kind": "cast_ritual", "cnr": 379, "spell": 1008, "province": 35},  # sent elsewhere (Earth Attack)
              {"kind": "cast_ritual", "cnr": 379, "spell": 1302}]               # not a summon: not judged
    lines, n = check(orders, before, after, summons=info)
    assert n == 2 and len(lines) == 1
    assert lines[0] == ("cast_ritual of Summon Sea Lions by #263: no new Leocampus in your armies; no new units arrived "
                        "(the ritual may have been cast in the wrong place: some rituals work only underwater or only on "
                        "land). Summon Sea Lions: only underwater (UW).")
    assert check(orders, before, after) == ([], 0)                  # without the spell data nothing is judged


def test_monthly_rituals_that_ended():
    from dom_agent.effects import monthly_ended
    before = TurnState(prov={1: 10, 2: 10, 3: 10, 4: 10}, order={1: "monthly 1039", 2: "monthly 932", 3: "defend", 4: "monthly 932"})
    after = TurnState(prov={1: 10, 2: 10, 3: 10, 4: 10}, order={1: "monthly 1039", 2: "defend", 3: "defend", 4: "research"})
    orders = [{"kind": "monthly_ritual", "cnr": 3, "spell": 1039}, {"kind": "research", "cnr": 4}]
    assert monthly_ended(orders, before, after) == ["#2: its monthly ritual has ended, it stands on `defend`",
                                                    "#3: its monthly ritual has ended, it stands on `defend`"]


def test_march_that_ended_at_a_stop():
    """srvtest T28: the column sneaking 10 -> 1 stood on defend in 12; one commander kept its march."""
    before = TurnState(prov={1: 10, 2: 10, 3: 10})
    after = TurnState(prov={1: 12, 2: 12, 3: 12}, order={1: "defend", 2: "defend", 3: "sneak>8>>1"})
    lines, n = check([{"kind": "sneak", "cnr": c, "province": 1, "via": 12} for c in (1, 2, 3)], before, after)
    assert n == 3 and len(lines) == 1
    assert lines[0].startswith("sneak of 2 commanders (#1 #2) toward 1: stopped in 12") and "give the order again" in lines[0]


def test_split_args_keeps_apostrophes_in_words():
    """hellenika_test: `order message ... --text Ys's army` failed with "No closing quotation"."""
    import pytest
    from dom_agent.domtool import split_args
    assert split_args("order message 23 --text Ys's army") == ["order", "message", "23", "--text", "Ys's", "army"]
    assert split_args('order message 23 --text "I\'m fine"') == ["order", "message", "23", "--text", "I'm fine"]
    with pytest.raises(ValueError):
        split_args("order message 23 --text 'oops")
