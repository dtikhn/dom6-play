"""Special borders on cc20 turn 15 (tests/fixtures/games/cc20_t15, from the dom_agent run): the host rejected
every river crossing out of 3 and 14 on turns 15-17 and every move across the impassable 13-7, and accepted
the frozen 10-4 river nine times (RE_LOG E20)."""
from __future__ import annotations

from pathlib import Path

import pytest

from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.knowledge.borders import crossing, kind
from dom_adapter.model.game import load_game

F = Path(__file__).resolve().parents[1] / "fixtures" / "games" / "cc20_t15"
pytestmark = pytest.mark.skipif(not F.exists(), reason="cc20 fixture missing")


def codes(gs, order):
    return {f.code: f for f in check_order(order, Context(gs))}


def test_border_kinds():
    assert kind(2) == "river" and kind(36) == "impassable" and kind(1) == "mountain pass" and kind(8) == "road" and kind(0) is None


def test_rivers_and_impassable():
    tc = load_game(F / "late_tienchi.trn")
    f = codes(tc, {"kind": "move", "cnr": 96, "province": 2})          # 3 (cold 1) -> 2 (cold -1): never freezes
    assert f["BORDER_RIVER"].is_error and f["BORDER_RIVER"].evidence == "confirmed"
    assert codes(tc, {"kind": "sneak", "cnr": 93, "province": 2})["BORDER_RIVER"].is_error   # sneaking does not help
    assert crossing(Context(tc), 96, 10, 4).verdict == "open"             # cold 2 on both sides: frozen all year
    ag = load_game(F / "late_agartha.trn")
    assert codes(ag, {"kind": "move", "cnr": 2, "province": 7})["BORDER_IMPASSABLE"].is_error


def test_season_decides_this_turn():
    """E29: turn N moves in month N mod 12 (0 = Early Spring); winter adds a step of cold, summer one of heat."""
    tc = load_game(F / "late_tienchi.trn")
    ctx = Context(tc)
    ctx.provinces[11]["scales"]["cold"] = 0                       # 14 is cold +1 or more
    assert crossing(ctx, 99, 14, 11, turn=10).verdict == "open"     # Winter: [.., 1]
    assert crossing(ctx, 99, 14, 11, turn=13).verdict == "blocked"  # Spring
    assert "freezes in Early Winter" in crossing(ctx, 99, 14, 11, turn=8).reason
    assert "thaws in Early Spring" in crossing(ctx, 99, 14, 11, turn=11).reason
    ctx.provinces[11]["scales"]["cold"] = -1
    assert crossing(ctx, 99, 14, 11, turn=10).verdict == "blocked"
    assert crossing(Context(tc), 96, 10, 4, turn=4).verdict == "open"   # cold 2 on both sides: frozen even in Summer
    # no seasonal warnings any more: a river is open or blocked for this turn
    assert {f.severity for f in check_order({"kind": "move", "cnr": 99, "province": 11}, ctx) if f.code == "BORDER_RIVER"} <= {"error"}


def test_via():
    tc = load_game(F / "late_tienchi.trn")
    # --via names this month's stop: the border to it is checked, the way beyond is the game's to plan (E40)
    f = codes(tc, {"kind": "move", "cnr": 96, "province": 8, "via": 2})
    assert f["BORDER_RIVER"].is_error and (f["BORDER_RIVER"].data["from"], f["BORDER_RIVER"].data["to"]) == (3, 2)
    f = codes(tc, {"kind": "move", "cnr": 96, "province": 13, "via": 2})    # 2 and 13 are not neighbours: a longer way
    assert "NOT_ADJACENT" not in f and f["MOVE_MULTI_TURN"].data["rest"][-1] == 13
    # a stop that is not next door is legal only within the map move: a warning
    assert not codes(tc, {"kind": "move", "cnr": 96, "province": 13, "direct": True})["NOT_ADJACENT"].is_error


def test_show_province_borders():
    tc = load_game(F / "late_tienchi.trn")
    p = {x["id"]: x for x in tc.provinces()}
    assert p[3]["borders"] == {2: "river", 8: "river"} and p[13]["borders"] == {7: "impassable", 20: "river"}
    assert "cold" in p[3]["scales"] and "heat" not in p[3]["scales"]


def test_commander_points_at_a_fort():
    """cc20 (E21): Agartha's 4-point Ktonian Necromancer at the Citadel capital (com +2) was not recruited within the
    month and held up the Servant behind it; the agent gave up on it twice. A 1-point captain draws nothing."""
    gs = load_game(F / "late_agartha.trn")
    f = {x.code: x for x in check_order({"kind": "recruit", "province": 20, "unit": 1438, "count": 1}, Context(gs, None))}
    w = f["RECRUIT_COMMANDER_POINTS"]
    assert w.severity == "warning" and w.evidence == "confirmed"      # E27: Citadel capitals give 3 a month
    assert w.data["points_needed"] == 4 and w.data["points_per_month"] == 3 and w.data["months"] == 2
    assert "arrives in about 2 months" in w.message
    assert "RECRUIT_COMMANDER_POINTS" not in codes(gs, {"kind": "recruit", "province": 20, "unit": 1445, "count": 1})
