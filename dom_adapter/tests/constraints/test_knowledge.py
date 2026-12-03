"""The knowledge layer: spells, forts, nation attributes, measured data."""
from __future__ import annotations

from dom_adapter.constraints.evidence import CONFIRMED, HYPOTHESIS
from dom_adapter.constraints.knowledge import forts, measured, nation_attrs, spells
from dom_adapter.constraints.knowledge.prices import forge_gems, ritual_gems
from dom_adapter.staticdata.loader import STATIC


def test_spell_facts():
    assert spells.is_ritual(643) is True                      # Astral Projection
    assert spells.is_ritual(728) is False                     # Rain of Stones is a battle spell (decode used to call it a ritual)
    assert sum(1 for s in STATIC.spells if spells.is_ritual(s)) > 600
    assert spells.gem_cost(643) == 2 and spells.provrange(643) == 7 and spells.primary_gem_path(643) == "astral"
    assert spells.path_requirements(643) == [("astral", 1)]
    assert spells.path_requirements(70) == []                 # Heat of Buer: path1 = -1 used to decode as "blood"
    assert spells.primary_gem_path(70) is None
    q = ritual_gems(643, 5)
    assert (q.amount, q.currency, q.confirmed) == (5, "astral", True)
    assert ritual_gems(643).amount == 2 and "below" in ritual_gems(643, 1).note
    assert any(c["attribute"] == 700 for c in []) is False    # conditions exclude the range attribute
    assert all(c["attribute"] != 700 for c in spells.conditions(643))


def test_forge_prices():
    # the manual's table by path level (E41: the E19 "measurements" of 2 and 5 were the probe's own half-counted numbers)
    q = forge_gems(7)[0]
    assert (q.amount, q.currency) == (5, "astral")
    assert forge_gems(4)[0].amount == 5 and forge_gems(25)[0].amount == 10 and forge_gems(28)[0].amount == 10
    # forge bonus: Master Smith 2, Dwarven Hammer 2, they add up; never below 1 (user, game screen)
    from dom_adapter.constraints.knowledge.prices import forge_discount
    assert forge_discount(325, [])[0] == 2 and forge_discount(325, [29]) == (4, ["Master Smith 2", "Dwarven Hammer 2"])
    assert forge_discount(1982, [])[0] == 1 and forge_discount(501, [])[0] == 0
    brand = next(i for i, r in STATIC.items.items() if r["name"] == "Fire Brand")
    assert [q.amount for q in forge_gems(brand, 4)] == [3, 3]             # the discount spreads over both paths (user)
    assert forge_gems(4, 0, 60)[0].amount == 4 and forge_gems(4, 2, 60)[0].amount == 2    # Ulm's rebate on Blacksteel
    assert forge_gems(4, 0, 67)[0].amount == 5
    assert forge_gems(1, 2)[0].amount == 3 and forge_gems(1, 4)[0].amount == 1 and forge_gems(25, 4)[0].amount == 6
    main, sec = forge_gems(5)                                     # Enchanted Sword
    assert main.amount == 5 and main.evidence == CONFIRMED and main.currency == "astral"
    # game screen 2026-11-14: an odd bonus gives the extra gem to the first path of the gem panel; the list prices
    assert [q.amount for q in forge_gems(brand, 1)] == [4, 5] and [q.amount for q in forge_gems(brand, 3)] == [3, 4]
    assert [(q.amount, q.currency, q.evidence) for q in forge_gems(264)] == [(40, "air", CONFIRMED), (40, "blood", CONFIRMED)]
    assert [(q.amount, q.currency) for q in forge_gems(240)] == [(3, "nature"), (2, "earth")]      # Kithaironic Lion Pelt
    assert forge_gems(240)[0].evidence == CONFIRMED and forge_gems(46)[0].evidence == HYPOTHESIS   # Shillelagh: not seen
    assert forge_gems(4, 2, 60)[0].evidence == CONFIRMED          # rebate and bonus: either order gives 2
    # an item with two paths charges both
    two = next((i for i in STATIC.items if forge_gems(i)[1] is not None), None)
    assert two is not None and forge_gems(two)[1].amount > 0


def test_fort_ladder():
    assert forts.name(1) == "Palisades" and forts.name(13) == "Fortified City" and forts.name(30) == "Kelp Fort"
    assert forts.tier(1)["gold"] == 1000 and forts.tier(2)["com_points"] == 1 and forts.tier(19)["admin"] == 70
    assert forts.first_fort(67).value == 1 and forts.first_fort(56).value == 1 and forts.first_fort(32).value == 27   # Rus: Fortified village
    assert forts.next_fort(67, 0).value == 1
    assert forts.next_fort(67, 1, era=2).value == 2 and forts.next_fort(67, 2, era=2).value == 3
    assert forts.next_fort(67, 3, era=2).value is None and forts.next_fort(67, 3, era=2, mason=True).value == 4
    assert forts.next_fort(66, 12).value == 13              # MA Uruk builds Fortified Cities: Walled City -> Fortified City
    assert forts.next_fort(66, 13).value is None             # castle tier is the middle-era cap
    assert forts.next_fort(67, 12, era=2).value == 3          # Ind builds standard forts: a captured Walled City is followed by a Castle
    assert forts.max_tier(53).value == 0 and forts.surcharge_pct(53) == 50   # MA Asphodel: very primitive (#fortera 0), 50% dearer
    assert forts.max_tier(8).value == 2 and forts.family(107) == "giant" and forts.ladder(32) == [27, 28]
    assert forts.next_fort(67, 24, era=2).value is None      # Wizard's Tower: one-off


def test_nation_attributes():
    assert nation_attrs.temple_cost(67).value == 300 and nation_attrs.temple_cost(56) is None
    assert nation_attrs.temple_cost(107).value == 1200 and nation_attrs.lab_cost(50).value == 300
    assert nation_attrs.home_fort(67).value == 13 and nation_attrs.castle_prod(60) == 25
    assert set(nation_attrs.start_sites(67)) >= {205, 206, 207}


def test_measured_entries():
    assert measured.get("prices", "temple:67").value == 300
    assert measured.get("prices", "temple:67").confirmed
    assert measured.get("prices", "nope") is None
    for e in measured.entries("prices"):
        assert {"key", "value", "evidence", "source"} <= set(e)


def test_asphodel_building_prices_are_measured():
    """E53: MA Asphodel (53) pays 300 for a temple or a laboratory in a forest and 1500 for Palisades (host probe)."""
    from dom_adapter.constraints.knowledge.prices import building_price, fort_price
    from dom_adapter.staticdata import terrain as T
    forest, plains = {"terrain_mask": T.KINDS["forest"]}, {"terrain_mask": 0}
    for kind in ("temple", "lab"):
        q = building_price(53, kind, forest)
        assert (q.amount, q.evidence) == (300, "confirmed")
        assert building_price(53, kind, plains).amount == 600
    q = fort_price(53, 0, era=2)
    assert (q.amount, q.evidence) == (1500, "confirmed")
