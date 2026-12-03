"""Independent and site recruits (RE_LOG E33): the population-type table, the host sweep, the queues."""
from __future__ import annotations

import pytest

from dom_adapter.cli.write import _state_of
from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.affordances import recruitable
from dom_adapter.constraints.knowledge import measured, recruitment
from dom_adapter.constraints.knowledge.prices import recruit_price
from dom_adapter.fileformat.twoh import synthesize_2h
from dom_adapter.model.game import load_game
from dom_adapter.orders.apply import apply_orders
from dom_adapter.staticdata.loader import STATIC

from .conftest import FIXTURES

EA = FIXTURES / "snaps" / "ea_t23"
ARCO, MUSP = 5, 34
KISHIA, PALAME, ESTANOPHIA, CAPITAL, DHARA = 39, 24, 42, 36, 29
pytestmark = pytest.mark.skipif(not EA.exists(), reason="snapshot fixtures missing")


def _ctx(nation_file: str):
    trn = EA / f"{nation_file}.trn"
    gs = load_game(trn)
    fresh = synthesize_2h(trn.read_bytes())
    return gs, fresh, Context(gs, _state_of(fresh, trn.with_suffix(".2h")))


def test_table_covers_every_population_type():
    t = recruitment.poptype_table()
    assert len(t) == 82 and set(t) == set(range(25, 107))
    assert all(u in STATIC.units for d in t.values() for u in d["troops"] + d["commanders"])
    assert all(STATIC.poptype_name(i) == d["name"] for i, d in t.items())
    # look-alike types use different unit ids for units of the same name
    assert t[59]["troops"] == [30, 28, 17] and t[60]["troops"] == [18, 29, 33]
    assert t[48]["troops"] == [30, 28, 38] and t[50]["troops"] == [31, 29, 40]


def test_host_sweep_agrees_with_the_table():
    """Everything the host accepted from a population type is in the executable's table."""
    seen = 0
    for e in measured.entries("poptypes"):
        if ":unit:" not in e["key"]:
            continue
        _, pt, _, u = e["key"].split(":")
        t = recruitment.poptype_table()[int(pt)]
        assert int(u) in (t["commanders"] if e["kind"] == "commander" else t["troops"]), e["key"]
        seen += 1
    assert seen >= 70
    assert recruitment.poptype_host_checked(48) and not recruitment.poptype_host_checked(30)


def test_independent_commanders_go_to_the_commander_queue():
    """The data tables call Commander 34 and 3186 troops; the host takes them from the commander queue."""
    assert not STATIC.is_commander(34, ARCO) and not STATIC.is_commander(3186, ARCO)
    assert recruitment.is_commander(ARCO, 34) and recruitment.is_commander(ARCO, 3186) and recruitment.is_commander(ARCO, 46)
    assert not recruitment.is_commander(ARCO, 38)
    gs, fresh, _ = _ctx("early_arcoscephale")
    out, _, _ = apply_orders(fresh, [{"kind": "recruit", "province": KISHIA, "unit": 34, "count": 1},
                                     {"kind": "recruit", "province": KISHIA, "unit": 38, "count": 2}], gs)
    q = _state_of(out, EA / "x.2h")
    q = q.recruit_queue(q.province_record(KISHIA))
    assert [e["unit"]["id"] for e in q["commanders"]] == [34] and [e["unit"]["id"] for e in q["units"]] == [38, 38]
    assert recruit_price(34, ARCO).amount > recruit_price(38, ARCO).amount      # priced as a commander


def test_recruitable_lists_the_population_and_refuses_the_rest():
    gs, _, ctx = _ctx("early_arcoscephale")
    r = recruitable(ctx, KISHIA)                                   # Militia, Lt Inf, Hvy Inf (48), no fort
    assert r["independents"] == "complete"
    got = {u["unit"]["id"]: u["commander"] for u in r["units"]}
    assert {28: False, 30: False, 38: False, 34: True}.items() <= got.items()
    assert 46 in {u["unit"]["id"] for u in recruitable(ctx, PALAME)["units"]}          # Mounted Commander (user's GUI)
    assert 3186 in {u["unit"]["id"] for u in recruitable(ctx, ESTANOPHIA)["units"]}    # Commander in bronze
    assert recruitable(ctx, CAPITAL)["independents"] == "none (capital)"
    ok = {f.code: f for f in check_order({"kind": "recruit", "province": KISHIA, "unit": 38, "count": 1}, ctx)}
    assert not any(f.is_error for f in ok.values()) and "NOT_NATIONAL" not in ok
    bad = {f.code: f for f in check_order({"kind": "recruit", "province": KISHIA, "unit": 39, "count": 1}, ctx)}
    assert bad["RECRUIT_NOT_HERE"].is_error and bad["RECRUIT_NOT_HERE"].data["offers"] == [28, 30, 34, 38, 240]


def test_site_recruits_follow_the_host():
    """Merman Village: the data lists Merman 1065 and Captain 1067, the host took 1066 and 1068 (E33)."""
    assert recruitment.site_units(MUSP, 573) == [1066, 1068]
    _, _, ctx = _ctx("early_muspelheim")
    ids = {u["unit"]["id"]: u["where"] for u in recruitable(ctx, DHARA)["units"]}
    assert "Merman Village" in ids[1066] and 1065 not in ids


def test_queue_limits():
    gs, _, ctx = _ctx("early_arcoscephale")
    f = {x.code: x for x in check_order({"kind": "recruit", "province": KISHIA, "unit": 34, "count": 11}, ctx)}
    assert f["RECRUIT_QUEUE_FULL"].is_error
    assert "RECRUIT_QUEUE_FULL" not in {x.code for x in check_order({"kind": "recruit", "province": KISHIA, "unit": 34, "count": 10}, ctx)}
    f = {x.code: x for x in check_order({"kind": "recruit", "province": KISHIA, "unit": 30, "count": 201}, ctx)}
    assert f["RECRUIT_QUEUE_FULL"].is_error
