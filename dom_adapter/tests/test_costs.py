"""Gold costs the writer mirrors, checked against prices the GUI wrote (docs/RE_LOG.md E17)."""
from __future__ import annotations

import pytest

from dom_adapter.constraints.knowledge.prices import building_price, fort_price, recruit_price
from dom_adapter.staticdata.costs import unit_gold_cost
from dom_adapter.staticdata.loader import STATIC

# unit -> gold the GUI wrote into a recruitment queue of Ind (nation 67)
GUI_PRICES = {31: 7, 3282: 15, 3281: 19, 3284: 150, 3290: 160}


@pytest.mark.parametrize("unit,gold", sorted(GUI_PRICES.items()))
def test_recruit_prices_match_gui(unit, gold):
    assert unit_gold_cost(unit, 67) == gold


def test_capital_only_mage_is_a_commander():
    assert STATIC.is_commander(3286, 67) and not STATIC.is_commander(3282, 67)
    assert unit_gold_cost(3286, 67) > 300   # GUI wrote 470; the exact formula for this one is open (E17)


def test_building_costs():
    """Measured (E17) beats the nation attribute beats the manual default; evidence says which."""
    t, l = building_price(67, "temple"), building_price(67, "lab")
    assert (t.amount, t.confirmed) == (300, True) and (l.amount, l.confirmed) == (600, True)
    p = building_price(56, "temple")
    assert (p.amount, p.evidence) == (600, "confirmed")           # Pythium: the default; neither the data nor the manual name another price
    assert building_price(7, "temple").amount is None             # EA Pangaea: the price depends on the terrain (manual)
    assert building_price(7, "temple", {"terrain_mask": 128}).amount == 300 and building_price(7, "temple", {"terrain_mask": 0}).amount == 600
    assert building_price(66, "temple").amount == 900             # Uruk: nation attribute 133
    assert building_price(107, "temple").amount == 1200           # LA Gath: double (manual 3.4.4)
    assert building_price(50, "lab").amount == 300                # MA Arcoscephale: attribute 134
    assert building_price(66, "temple").evidence == "confirmed"   # Uruk 900: attribute 133 and the manual agree
    assert building_price(67, "fort").amount is None
    f = fort_price(67, 0)
    assert (f.amount, f.evidence) == (1000, "confirmed")          # user 2026-11-07 and the manual: a first Palisades is 1000
    assert fort_price(7, 0).amount == 1500                         # EA Pangaea: primitive forts 50% dearer (manual)
    assert fort_price(67, 1, era=2).amount == 600 and fort_price(67, 3, era=2).amount is None   # MA Ind: palisades -> fortress ... castle is the cap


def test_recruit_quotes():
    assert recruit_price(31, 67).confirmed and recruit_price(31, 67).amount == 7
    q = recruit_price(3286, 67)
    assert q.amount > 300 and q.evidence == "hypothesis"           # commander prices are rounded by hypothesis
