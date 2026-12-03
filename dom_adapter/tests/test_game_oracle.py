"""Tests that run Dominions6.exe on scratch copies (marker `game`; skipped without the exe or the corpus).

    .venv/Scripts/python.exe -m pytest -m game -q
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from dom_adapter.oracle import game_exe

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / "corpus" / "scratch_save"
SNAP_T21 = ROOT / "corpus" / "snaps" / "van3" / "t21_00_opened"
VAN3 = ROOT / "corpus" / "vanilla_save" / "van3"


def _exe_available() -> bool:
    try:
        game_exe.exe_path()
        return not game_exe.game_running()
    except FileNotFoundError:
        return False


needs_game = pytest.mark.skipif(not _exe_available(), reason="Dominions6.exe not available or running")


def _load_e13():
    spec = importlib.util.spec_from_file_location("exp_e13", ROOT / "tools" / "oracle" / "exp_e13.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.game
@needs_game
@pytest.mark.skipif(not (SNAP_T21.exists() and VAN3.exists()), reason="van3 corpus missing")
def test_e13_batch_on_harness():
    """The E13 batch on van3 turn 21 hosts cleanly with exactly one rejection: the plain move of #105 from 40 to 35,
    three provinces away (invalid host_order 1, lnr 40, myfort 1; E13 read it as leaving a besieged fort, but 40 was
    not besieged: E40, E69), and no cheat warning."""
    from dom_adapter.oracle.experiment import Experiment
    e13 = _load_e13()
    exp = Experiment("e13_test", base=VAN3, scratch_root=SCRATCH, nations=["mid_ind", "mid_pythium"])
    gdir = exp.setup()
    for f in SNAP_T21.iterdir():
        if f.is_file():
            (gdir / f.name).write_bytes(f.read_bytes())
    gs, od = exp.state("mid_ind"), exp.orders_state("mid_ind")
    orders = []
    for o in e13.ORDERS:
        o = dict(o)
        if o.get("province") == "ADJ":
            c = next(c for c in gs.commanders(own_only=True) if c["cnr"] == o["cnr"])
            o["province"] = gs.map.adjacent(c["unit"]["location"])[0]
        if isinstance(o.get("units"), str):
            _, cnr, idx = o["units"].split(":")
            o["units"] = od.squad_units().get(od.commander_record(int(cnr)).get(f"squad{idx}"), [])
        orders.append(o)
    res = exp.orders("mid_ind", orders)
    assert not [f for _, f in res["findings"] if f["severity"] == "error"]
    exp.end_turn("mid_pythium")
    r = exp.run()
    assert r.ok and r.host.turn_after == 22
    assert [(x["order"], x["lnr"], x["myfort"]) for x in r.host.rejected_orders] == [(1, 40, 1)]
    assert r.host.cheat_warnings == []
    assert r.nations["mid_ind"]["dropped_recruits"] == []


@pytest.mark.game
@needs_game
@pytest.mark.skipif(not (SCRATCH / "newtest").exists(), reason="newtest scratch game missing")
def test_dryrun_leaves_the_game_alone(tmp_path):
    from dom_adapter.model.status import game_status
    from dom_adapter.oracle.dryrun import dryrun
    before = game_status(SCRATCH / "newtest", controllers=False)["turn"]
    res = dryrun(SCRATCH, "newtest", root=tmp_path / "dryrun")
    assert res.host.hosted and res.turn_after == before + 1
    assert game_status(SCRATCH / "newtest", controllers=False)["turn"] == before
    assert not res.scratch.exists()          # cleaned up without --keep


@pytest.mark.game
@needs_game
@pytest.mark.skipif(not (SNAP_T21.exists() and VAN3.exists()), reason="van3 corpus missing")
def test_e19_host_enforces_lab_magic_and_prophet_rules():
    """The host rejects research/ritual/forge without a lab, research by a non-mage, a ritual without the path,
    and become_prophet while a prophet exists (RE_LOG E19); the validator says the same."""
    from dom_adapter.oracle.experiment import Experiment
    exp = Experiment("e19_rejects", base=VAN3, scratch_root=SCRATCH, nations=["mid_ind", "mid_pythium"])
    exp.setup(extra=SNAP_T21)
    orders = [{"kind": "research", "cnr": 213}, {"kind": "cast_ritual", "cnr": 106, "spell": 643, "province": 7, "gems": 2},
              {"kind": "forge", "cnr": 92, "item": 7}, {"kind": "research", "cnr": 151},
              {"kind": "cast_ritual", "cnr": 84, "spell": 643, "province": 7, "gems": 2}, {"kind": "become_prophet", "cnr": 100}]
    res = exp.orders("mid_ind", orders)
    blocked = {k for k, f in res["findings"] if f["severity"] == "error"}
    assert blocked >= {"research", "cast_ritual", "forge", "become_prophet"}
    exp.end_turn("mid_ind")
    r = exp.run(verify=False)
    assert r.host.turn_after == 22
    assert sorted((x["order"], x["lab"]) for x in r.host.rejected_orders) == [(4, 0), (4, 1), (9, 0), (9, 1), (10, 1), (11, 0)]


@pytest.mark.game
@needs_game
@pytest.mark.skipif(not (SNAP_T21.exists() and VAN3.exists()), reason="van3 corpus missing")
def test_e19_palisades_price_and_construction_mark():
    """A first fort costs Ind 1000 (the treasury kept 500 short -> cheat 'gold 500'); the order carries the
    province's construction mark, without which the host aborts (RE_LOG E19)."""
    from dom_adapter.oracle.experiment import Experiment
    exp = Experiment("e19_fort", base=VAN3, scratch_root=SCRATCH, nations=["mid_ind", "mid_pythium"])
    exp.setup(extra=SNAP_T21)
    exp.orders("mid_ind", [{"kind": "build_fort", "cnr": 106}], validate=False, gold_override=176)
    exp.end_turn("mid_ind")
    r = exp.run(verify=False)
    assert r.host.turn_after == 22
    assert [c["gold"] for c in r.host.cheat_warnings if c["who"] == "Ind"] == [500]
