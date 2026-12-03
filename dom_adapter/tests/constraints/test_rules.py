"""The phase-1 rules on the real turn-21 position of MA Ind (van3, tests/fixtures/snaps/t21).

Province facts there: 35 the capital (Fortified City, temple, lab), 33 no fort (lab), 32 no fort, no lab,
40 Palisades in the mountains, 53 nothing. Commanders: 72/117 Abbot Magus Supreme in 35, 106 in 53,
213 in 32, 151 Bishop General (priest, no magic) in 33, 92 Aviklava the prophet, 202 the pretender.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.affordances import buildable, castable, recruitable
from dom_adapter.constraints.knowledge import geography
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
from dom_adapter.model.game import GameState, load_game

from .conftest_paths import SNAPS

T21 = SNAPS / "t21"
pytestmark = pytest.mark.skipif(not T21.exists(), reason="snapshot fixtures missing")


@pytest.fixture(scope="module")
def ctx():
    gs = load_game(T21 / "mid_ind.trn")
    od = GameState(doc=parse_document((T21 / "t21_00_opened.2h").read_bytes(), parse_body), path=Path("<2h>"))
    return gs, od


def run(ctx, order, **kw):
    gs, od = ctx
    return {f.code: f for f in check_order(order, Context(gs, od), **kw)}


def test_decoded_facts(ctx):
    gs, _ = ctx
    p = {x["id"]: x for x in gs.provinces()}
    assert p[35]["lab"] and p[33]["lab"] and not p[32]["lab"] and not p[40]["lab"]
    assert "Mountains" in p[40]["terrain"]
    cs = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    assert cs[72]["magic"] == {"fire": 1, "earth": 1, "astral": 3, "nature": 1, "holy": 2}
    assert cs[92]["unit"]["prophet"] and not cs[72]["unit"]["prophet"]
    assert cs[202]["unit"]["pretender"] and not cs[92]["unit"]["pretender"]


def test_recruit_location(ctx):
    f = run(ctx, {"kind": "recruit", "province": 33, "unit": 3281, "count": 1})   # Baculite: capital only (host-confirmed, E19)
    assert f["RECRUIT_CAPITAL_ONLY"].is_error and f["RECRUIT_CAPITAL_ONLY"].evidence == "confirmed"
    # a phrase the host was not seen enforcing stays a warning until --strict
    m = run(ctx, {"kind": "recruit", "province": 35, "unit": 3315, "count": 1})    # Gog Reaver: terrain list, terrain unclear
    assert "RECRUIT_NOT_HERE" not in m
    assert "RECRUIT_CAPITAL_ONLY" not in run(ctx, {"kind": "recruit", "province": 35, "unit": 3281, "count": 1})
    assert "RECRUIT_NOT_HERE" in run(ctx, {"kind": "recruit", "province": 35, "unit": 3290, "count": 1})   # Bishop Vicomte: no-fort only
    assert "RECRUIT_NOT_HERE" not in run(ctx, {"kind": "recruit", "province": 33, "unit": 3290, "count": 1})
    assert "RECRUIT_NOT_HERE" in run(ctx, {"kind": "recruit", "province": 33, "unit": 3284, "count": 1})    # Abbot Sage: forts
    assert "NOT_NATIONAL" not in run(ctx, {"kind": "recruit", "province": 47, "unit": 31, "count": 1})    # Militia: its population names it (E29)
    g = run(ctx, {"kind": "recruit", "province": 47, "unit": 12, "count": 1})        # Gladiator: not on the population's list (E33)
    assert "NOT_NATIONAL" not in g and g["RECRUIT_NOT_HERE"].data["offers"] == [29, 31, 36, 40, 240, 426]
    lim = run(ctx, {"kind": "recruit", "province": 35, "unit": 3281, "count": 5})                         # max 3 per month
    assert lim["RECRUIT_LIMIT"].severity == "warning"


def test_buildings(ctx):
    gs, _ = ctx
    warlord = next(c["cnr"] for c in gs.commanders(own_only=True) if c["unit"]["type"]["name"] == "Cannibal Warlord")
    assert "BUILD_NEEDS_SACRED" in run(ctx, {"kind": "build_temple", "cnr": warlord})
    t = run(ctx, {"kind": "build_temple", "cnr": 72})
    assert t["TEMPLE_EXISTS"].is_error and "BUILD_NEEDS_SACRED" not in t
    assert "BUILD_NEEDS_MAGE" in run(ctx, {"kind": "build_lab", "cnr": 151})
    assert run(ctx, {"kind": "build_lab", "cnr": 72})["LAB_EXISTS"].is_error                   # the lab bit is confirmed (E19)
    assert "FORT_MAXED" in run(ctx, {"kind": "build_fort", "cnr": 72})        # MA Ind's capital is a Fortified City: castle tier, the cap
    ft = run(ctx, {"kind": "build_fort", "cnr": 106, "fort_type": 3})
    assert "FORT_TYPE" in ft and ft["NOT_ENOUGH_GOLD"].is_error               # Palisades first, and 1000 > 676
    assert "FORT_TYPE" not in run(ctx, {"kind": "build_fort", "cnr": 106})
    assert not [f for f in run(ctx, {"kind": "build_temple", "cnr": 106}).values() if f.declared == "error"]   # 300 of 676, priest, no temple


def test_rituals(ctx):
    gs, _ = ctx
    assert "RITUAL_NEEDS_LAB" in run(ctx, {"kind": "cast_ritual", "cnr": 213, "spell": 643, "province": 7})
    assert run(ctx, {"kind": "cast_ritual", "cnr": 72, "spell": 643, "province": 7, "gems": 1})["RITUAL_GEMS_BELOW_MIN"].is_error
    assert not [f for f in run(ctx, {"kind": "cast_ritual", "cnr": 72, "spell": 643, "province": 7, "gems": 5}).values()
                if f.declared == "error"]                                        # the GUI's own order (t21_11)
    assert "RITUAL_PATH_TOO_LOW" in run(ctx, {"kind": "cast_ritual", "cnr": 117, "spell": 935})   # Pack of Wolves: nature
    assert "RITUAL_NOT_RITUAL" in run(ctx, {"kind": "cast_ritual", "cnr": 117, "spell": 728})     # Rain of Stones is a battle spell
    # Tapestry of Dreams reaches 4 provinces: pick a surface province farther away
    d = geography.distances(gs.map.adjacent, lambda p: gs.map.terrain.get(p, 0), 35)
    far = next(p for p, n in sorted(d.items()) if n > 4 and p <= 64)
    oor = run(ctx, {"kind": "cast_ritual", "cnr": 117, "spell": 937, "province": far})
    assert oor["RITUAL_OUT_OF_RANGE"].data["distance"] == d[far] and oor["RITUAL_OUT_OF_RANGE"].data["range"] == 4
    near = next(p for p, n in sorted(d.items()) if n == 2)
    assert "RITUAL_OUT_OF_RANGE" not in run(ctx, {"kind": "cast_ritual", "cnr": 117, "spell": 937, "province": near})
    assert "RITUAL_TARGET_REQUIRED" in run(ctx, {"kind": "cast_ritual", "cnr": 117, "spell": 937})


def test_forge_research_prophet(ctx):
    assert "FORGE_NEEDS_LAB" in run(ctx, {"kind": "forge", "cnr": 213, "item": 7})
    assert "FORGE_PATH_TOO_LOW" in run(ctx, {"kind": "forge", "cnr": 151, "item": 7})     # Enchanted Pike: astral 1
    assert not [f for f in run(ctx, {"kind": "forge", "cnr": 101, "item": 7}).values() if f.declared == "error"]   # E13's forge
    assert "RESEARCH_NEEDS_LAB" in run(ctx, {"kind": "research", "cnr": 213})
    assert "RESEARCH_NEEDS_MAGE" in run(ctx, {"kind": "research", "cnr": 151})
    assert "PROPHET_EXISTS" in run(ctx, {"kind": "become_prophet", "cnr": 72}, allow_unconfirmed=True)
    assert "PROPHET_IS_PRETENDER" in run(ctx, {"kind": "become_prophet", "cnr": 202}, allow_unconfirmed=True)
    assert "PROPHET_ALREADY" in run(ctx, {"kind": "become_prophet", "cnr": 92}, allow_unconfirmed=True)


def test_gems_between_commanders(ctx):
    gs, od = ctx
    f = run(ctx, {"kind": "give_gems", "cnr": 117, "path": "fire", "amount": 1, "to": 213})
    assert f["NOT_SAME_PROVINCE"].is_error or f.get("NOT_ENOUGH_GEMS")
    assert "GEMS_NEED_LAB" in run(ctx, {"kind": "gems", "cnr": 213, "path": "fire", "amount": 1})


def test_affordances(ctx):
    gs, od = ctx
    c = Context(gs, od)
    r = recruitable(c, 33)
    names = {u["unit"]["name"]: u for u in r["units"]}
    assert "Bishop Vicomte" in names and "Baculite" not in names and names["Bishop Vicomte"]["gold"] == 160
    allr = {u["unit"]["name"]: u for u in recruitable(c, 33, include_blocked=True)["units"]}
    assert allr["Baculite"]["status"] == "blocked" and allr["Baculite"]["blocked_by"][0]["code"] == "RECRUIT_CAPITAL_ONLY"   # host-confirmed (E19)
    cap = {u["unit"]["name"]: u for u in recruitable(c, 35)["units"]}
    assert cap["Abbot Magus Supreme"]["gold"] == 470 and cap["Abbot Magus Supreme"]["rec_points"] == 4
    b = {o["order"]: o for o in buildable(c, 106)["options"]}
    assert b["build_temple"]["gold"]["amount"] == 300 and b["build_temple"]["status"] == "ok"
    assert b["build_fort"]["fort"]["name"] == "Palisades" and b["build_fort"]["status"] == "blocked"
    cs = castable(c, 72, spell=643)
    assert cs["rituals"][0]["range"] == 7 and 7 in cs["rituals"][0]["reach"]
    assert all(r["status"] == "ok" for r in castable(c, 72)["rituals"])


def test_pd_gold(ctx):
    gs, od = ctx
    gold = Context(gs, od).gold
    assert "NOT_ENOUGH_GOLD" not in run(ctx, {"kind": "pd", "province": 47, "levels": 1})
    big = run(ctx, {"kind": "pd", "province": 47, "levels": 60})        # 2+...+61 = 1890 > the treasury
    assert gold < 1890 and big["NOT_ENOUGH_GOLD"].evidence == "hypothesis"   # above level 30 the price is unmeasured
    assert run(ctx, {"kind": "pd", "province": 47, "levels": 60}, strict=True)["NOT_ENOUGH_GOLD"].is_error
    assert run(ctx, {"kind": "pd", "province": 47, "levels": 0})["BAD_PD"].is_error


def test_pd_cost_formula():
    from dom_adapter.constraints.knowledge.prices import pd_cost
    assert pd_cost(25, 30).amount == 140 and pd_cost(25, 30).confirmed          # GUI t07_10
    assert pd_cost(1, 2).amount == 2                                             # GUI t21_43
    assert pd_cost(12, 30).amount == 387 and pd_cost(12, 25).amount == 247       # domsave's host runs
    assert not pd_cost(30, 31).confirmed


def test_message_text(ctx):
    """Any text can be written: beyond latin-1 it is stored as UTF-8 bytes, as the game client stores a person's
    letter (foxgame T9). The limit counts bytes."""
    assert "TEXT_ENCODING" not in run(ctx, {"kind": "message", "nation": 56, "text": "Peace, caf\u00e9 owner!"})
    assert "TEXT_ENCODING" not in run(ctx, {"kind": "message", "nation": 56, "text": "Peace \u2014 or war"})
    assert "TEXT_ENCODING" not in run(ctx, {"kind": "nap", "nation": 56, "text": "\u041c\u0438\u0440"})
    assert run(ctx, {"kind": "message", "nation": 56, "text": "a\x00b"})["TEXT_ENCODING"].is_error
    f = run(ctx, {"kind": "message", "nation": 56, "text": "\u041c" * 1800})      # 1800 letters, 3600 bytes
    assert "TEXT_TOO_LONG" in f and "3600 bytes" in f["TEXT_TOO_LONG"].message


def test_holy_limit_is_advisory(ctx):
    """Sacred units need no temple in Dom6 (manual 5.1.1.1); the Holy limit only delays them."""
    f = run(ctx, {"kind": "recruit", "province": 35, "unit": 3282, "count": 20})   # Soldier Priest
    assert "RECRUIT_HOLY_LIMIT" in f and not f["RECRUIT_HOLY_LIMIT"].is_error
    # host, E22: Ind's capital dominion 7 + 3 temples -> 10 of 20 queued Archer Priests arrived
    assert f["RECRUIT_HOLY_LIMIT"].data["holy_limit"] == 10


def test_holy_limit_temples_per_point(ctx, monkeypatch):
    """One per temple only for Ind and Piconye (manual 17.53, 17.97; nation attribute 427); one per five elsewhere."""
    from dom_adapter.constraints.knowledge import nation_attrs
    from dom_adapter.staticdata.loader import STATIC
    special = {n for n, attrs in STATIC.nation_attributes.items() if any(a == nation_attrs.TEMPLE_HOLY for a, _ in attrs)}
    assert special == {67, 120}
    assert nation_attrs.temples_per_holy(67) == 1 and nation_attrs.temples_per_holy(56) == 5
    # the same Ind position under the general rule: 3 temples // 5 adds nothing
    monkeypatch.setattr(nation_attrs, "temples_per_holy", lambda n: 5)
    f = run(ctx, {"kind": "recruit", "province": 35, "unit": 3282, "count": 20})
    assert f["RECRUIT_HOLY_LIMIT"].data["holy_limit"] == 7
