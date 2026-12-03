"""Change shape (RE_LOG E52): the other shape of a shapechanger, written as the unit's monster number."""
from __future__ import annotations

import contextlib
import io

import pytest

from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.affordances import special_orders
from dom_adapter.fileformat.twoh import synthesize_2h
from dom_adapter.model.game import load_game
from dom_adapter.orders.apply import ApplyError, apply_orders
from dom_adapter.orders.ledger import same_slot

from .conftest import FIXTURES

TRN = FIXTURES / "games" / "e52_linnormr" / "mid_ulm.trn"
PRETENDER = 90          # "Probe", a Linnormr (2803) whose other shape is the Svartalf Mastersmith (2802)


@pytest.fixture(scope="module")
def gs():
    with contextlib.redirect_stderr(io.StringIO()):
        return load_game(TRN)


def test_change_shape_swaps_the_monster_number_and_nothing_else(gs):
    h2 = synthesize_2h(TRN.read_bytes())
    new, patches, _ = apply_orders(h2, [{"kind": "change_shape", "cnr": PRETENDER}], gs)
    (p,) = patches
    assert p.changes == {"type": [2803, 2802]} and "Linnormr -> Svartalf Mastersmith" in p.target
    again, _, _ = apply_orders(new, [{"kind": "change_shape", "cnr": PRETENDER}], gs)
    assert again == new                     # the target comes from the turn file: applying twice does not flip back


def test_change_shape_is_offered_and_refused_by_the_unit_data(gs):
    ctx = Context(gs)
    offer = [o for o in special_orders(ctx, PRETENDER) if o["order"] == "change_shape"]
    assert offer and offer[0]["to"]["name"] == "Svartalf Mastersmith"
    assert not [f for f in check_order({"kind": "change_shape", "cnr": PRETENDER}, ctx) if f.is_error]
    plain = next(c["cnr"] for c in gs.commanders(own_only=True) if c["cnr"] != PRETENDER)
    assert "SHAPE_NO_OTHER" in {f.code for f in check_order({"kind": "change_shape", "cnr": plain}, ctx)}
    assert not [o for o in special_orders(ctx, plain) if o["order"] == "change_shape"]
    with pytest.raises(ApplyError):
        apply_orders(synthesize_2h(TRN.read_bytes()), [{"kind": "change_shape", "cnr": plain}], gs)
    a = {"kind": "change_shape", "cnr": PRETENDER}
    assert same_slot(a, dict(a)) and not same_slot(a, {"kind": "change_shape", "cnr": plain})


def test_shape_comparison_and_items_without_a_slot():
    """The user's screens of the Carrion Wyrm (2026-11-15): the dragon has a crown slot and misc slots only, the
    Carrion Lord hands, bow, head, body and feet; items without a slot stay on the commander and do nothing."""
    from dom_adapter.constraints.rules.special import idle_items, shape_changes
    from dom_adapter.staticdata.loader import STATIC
    dragon, lord = STATIC.units[1026], STATIC.units[1027]
    to_lord = shape_changes(dragon, lord)
    assert "hp 200->53" in to_lord and "size 10->4" in to_lord and "gains slots: hand, bow, body, feet" in to_lord
    assert "magic in this shape (unit data): all paths -2, D +1, N +1" in to_lord
    to_dragon = shape_changes(lord, dragon)
    assert "loses slots: hand, bow, body, feet, head (crowns only)" in to_dragon and "magic in the new shape" in to_dragon
    items = {"hand1": {"id": 1, "name": "Fire Sword"}, "feet": {"id": 295, "name": "Earth Boots"},
             "misc1": {"id": 369, "name": "Amulet of Antimagic"}}
    assert idle_items(items, dragon) == ["Fire Sword", "Earth Boots"] and idle_items(items, lord) == []
