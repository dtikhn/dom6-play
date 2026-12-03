"""Siege, demolish, empower, seduce and blood hunt orders (RE_LOG E31): the writer against the GUI's files
(ea_diff_game t15, t18, t23), the rules, and the CLI.

The GUI files hold several orders each; a comparison takes the fresh order file built from the turn file,
applies one CLI order and checks that commander's record against the GUI's."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from dom_adapter.cli.write import _state_of
from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.affordances import special_orders
from dom_adapter.constraints.knowledge.prices import empower_gems
from dom_adapter.fileformat.twoh import synthesize_2h
from dom_adapter.model.game import load_game, load_orders
from dom_adapter.orders import ledger
from dom_adapter.orders.apply import ApplyError, apply_orders

from .conftest import FIXTURES

SNAPS = FIXTURES / "snaps"
ARCO, MUSP = "early_arcoscephale", "early_muspelheim"
THYMBRAIOS, ELOHAR, RHESOS, KASPAR, HERMOS, PHILIA = 37, 33, 113, 46, 83, 66    # Arcoscephale, t23
SULUBU = 11                                                                    # Muspelheim, t23, inside the fort of 12
MANTINEIA, GORGONA = 29, 121                                                   # t18 seducer, t15 pretender (B4)
pytestmark = pytest.mark.skipif(not (SNAPS / "ea_t23").exists(), reason="snapshot fixtures missing")


def _load(folder: str, nation: str):
    trn = SNAPS / folder / f"{nation}.trn"
    gs = load_game(trn)
    fresh = synthesize_2h(trn.read_bytes())
    return gs, fresh, _state_of(fresh, trn.with_suffix(".2h"))


def _codes(order, gs, od, **kw):
    return {f.code: f for f in check_order(order, Context(gs, od), **kw)}


CASES = [
    ("ea_t23", ARCO, "t23_08_arco.2h", {"kind": "storm_castle", "cnr": THYMBRAIOS}, 31),
    ("ea_t23", ARCO, "t23_08_arco.2h", {"kind": "demolish_fort", "cnr": ELOHAR}, 44),
    ("ea_t23", ARCO, "t23_08_arco.2h", {"kind": "demolish_lab", "cnr": RHESOS}, 45),
    ("ea_t23", ARCO, "t23_08_arco.2h", {"kind": "empower", "cnr": HERMOS, "path": "astral"}, 5),
    ("ea_t23", MUSP, "t23_08_musp.2h", {"kind": "break_siege", "cnr": SULUBU}, 32),
    ("ea_t18", ARCO, "t18_seduce.2h", {"kind": "seduce", "cnr": MANTINEIA}, 72),
    ("ea_t15", ARCO, "t15_blood_hunt.2h", {"kind": "blood_hunt", "cnr": GORGONA}, 8),
]


@pytest.mark.parametrize("folder,nation,gui,order,code", CASES, ids=[c[3]["kind"] for c in CASES])
def test_writer_matches_gui(folder, nation, gui, order, code):
    gs, fresh, od = _load(folder, nation)
    assert not [f for f in check_order(order, Context(gs, od)) if f.is_error]
    out, _, _ = apply_orders(fresh, [order], gs)
    ours = _state_of(out, SNAPS / folder / "x.2h").commander_record(order["cnr"])
    theirs = load_orders(SNAPS / folder / gui).commander_record(order["cnr"])
    assert ours.get("order") == code
    assert ours.fields() == theirs.fields()


def test_empower_pool_and_refund():
    gs, fresh, _ = _load("ea_t23", ARCO)
    gui = load_orders(SNAPS / "ea_t23" / "t23_08_arco.2h")
    emp = {"kind": "empower", "cnr": HERMOS, "path": "astral"}
    out, _, _ = apply_orders(fresh, [emp], gs)
    after = _state_of(out, SNAPS / "x.2h")
    assert after.treasury()["gems"] == gui.treasury()["gems"]                       # astral 48 -> 18
    assert after.commander_record(HERMOS).get("parameter") == 4
    out, _, _ = apply_orders(fresh, [emp, {"kind": "defend", "cnr": HERMOS}], gs)   # withdrawn: the pearls come back
    assert _state_of(out, SNAPS / "x.2h").treasury()["gems"]["astral"] == 48
    out, _, _ = apply_orders(fresh, [emp, emp], gs)                                 # given twice: charged once
    assert _state_of(out, SNAPS / "x.2h").treasury()["gems"]["astral"] == 18
    out, _, _ = apply_orders(fresh, [emp, {"kind": "empower", "cnr": HERMOS, "path": "air"}], gs)
    g = _state_of(out, SNAPS / "x.2h").treasury()["gems"]
    assert (g["astral"], g["air"]) == (48, 61 - 50)                                 # a first level costs 50


def test_empower_price_table():
    assert [empower_gems(n, "fire").amount for n in range(5)] == [50, 30, 45, 60, 75]   # the user's table
    assert empower_gems(1, "astral").evidence == "confirmed" and empower_gems(3, "astral").evidence == "hypothesis"
    assert empower_gems(0, "air").evidence == "confirmed"                           # game screen (user 2026-11-14)


def test_empower_rules():
    gs, _, od = _load("ea_t23", ARCO)
    f = _codes({"kind": "empower", "cnr": HERMOS, "path": "astral"}, gs, od)
    assert set(f) == {"EMPOWER_COST"} and f["EMPOWER_COST"].data["gems"] == 30
    f = _codes({"kind": "empower", "cnr": HERMOS, "path": "fire"}, gs, od)          # fire 1 -> 2 costs 30, pool 0
    assert f["NOT_ENOUGH_GEMS"].is_error
    assert _codes({"kind": "empower", "cnr": HERMOS, "path": "holy"}, gs, od)["EMPOWER_BAD_PATH"].is_error
    assert "MISSING_PARAM" in _codes({"kind": "empower", "cnr": HERMOS}, gs, od)
    with pytest.raises(ApplyError):
        apply_orders(synthesize_2h((SNAPS / "ea_t23" / f"{ARCO}.trn").read_bytes()),
                     [{"kind": "empower", "cnr": HERMOS, "path": "fire"}], gs)


def test_cancel_move_is_defend():
    """The GUI's cancelled move (Kaspar, 38 -> 42): order 0, the destination stays in the parameter."""
    gs, fresh, _ = _load("ea_t23", ARCO)
    out, _, _ = apply_orders(fresh, [{"kind": "move", "cnr": KASPAR, "province": 42}, {"kind": "defend", "cnr": KASPAR}], gs)
    ours = _state_of(out, SNAPS / "x.2h").commander_record(KASPAR)
    assert (ours.get("order"), ours.get("parameter")) == (0, 42)
    assert ours.fields() == load_orders(SNAPS / "ea_t23" / "t23_08_arco.2h").commander_record(KASPAR).fields()


def test_defend_castle_and_hide_codes():
    """73 = Defend Castle (user; the host writes it on commanders in own forts), 74 = Hide (scouts in foreign land)."""
    gs, _, od = _load("ea_t23", ARCO)
    by = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    assert by[ELOHAR]["order"] == {"code": 73, "name": "defend_castle", "parameter": 0, "param2": 0, "param3": 0}
    assert by[51]["order"]["name"] == "hide"                                         # Sulpicius the Scout in foreign 37
    assert by[121]["order"] == {"code": 85, "name": "auto_search", "parameter": 16, "param2": 0, "param3": 0}
    provs = {p["id"]: p for p in gs.provinces()}
    for c in by.values():
        if c["order"]["code"] == 73:
            p = provs[c["unit"]["location"]]
            assert p["fort_type"] and p["fort_owner"] == gs.nation
    # E44: to the host 73 and plain defend are the same order (siege defence 54 either way), also outside a fort
    assert not _codes({"kind": "defend_castle", "cnr": ELOHAR}, gs, od)
    f = _codes({"kind": "defend_castle", "cnr": 36}, gs, od, strict=True)             # Makar in 16: no fort
    assert not f["NO_FORT"].is_error
    ms, _, mod = _load("ea_t23", MUSP)                                                # Zanantes: 73 inside the besieged fort
    assert not _codes({"kind": "defend", "cnr": 40}, ms, mod)


def test_siege_rules():
    gs, _, od = _load("ea_t23", ARCO)
    f = _codes({"kind": "storm_castle", "cnr": THYMBRAIOS}, gs, od)
    assert not any(x.is_error for x in f.values())
    f = _codes({"kind": "storm_castle", "cnr": ELOHAR}, gs, od, strict=True)        # own fort in 38
    assert f["STORM_NO_ENEMY_FORT"].is_error
    assert _codes({"kind": "break_siege", "cnr": THYMBRAIOS}, gs, od, strict=True)["NOT_BESIEGED"].is_error
    ms, _, mod = _load("ea_t23", MUSP)
    assert not _codes({"kind": "break_siege", "cnr": SULUBU}, ms, mod)
    assert _codes({"kind": "storm_castle", "cnr": SULUBU}, ms, mod, strict=True)["STORM_NO_ENEMY_FORT"].is_error


def test_demolish_rules():
    gs, _, od = _load("ea_t23", ARCO)
    f = _codes({"kind": "demolish_fort", "cnr": ELOHAR}, gs, od)
    assert set(f) == {"DEMOLISH_SCHEDULED"} and not f["DEMOLISH_SCHEDULED"].is_error
    assert "CAPITAL" in _codes({"kind": "demolish_lab", "cnr": HERMOS}, gs, od)["DEMOLISH_SCHEDULED"].message
    f = _codes({"kind": "demolish_fort", "cnr": THYMBRAIOS}, gs, od, strict=True)   # the fort of 12 is Muspelheim's
    assert f["NO_FORT"].is_error
    ms, _, mod = _load("ea_t23", MUSP)
    f = _codes({"kind": "demolish_fort", "cnr": SULUBU}, ms, mod)                   # besieged: blocks without --strict
    assert f["DEMOLISH_UNDER_SIEGE"].is_error and f["DEMOLISH_UNDER_SIEGE"].evidence == "confirmed"


def test_seduce_and_blood_hunt_rules():
    gs, _, od = _load("ea_t18", ARCO)
    f = _codes({"kind": "seduce", "cnr": MANTINEIA}, gs, od)
    assert not any(x.is_error for x in f.values()) and "SEDUCE_RANDOM_TARGET" in f
    other = next(c["cnr"] for c in gs.commanders(own_only=True)
                 if c["unit"] and c["unit"]["location"] >= 0 and c["unit"]["type"]["id"] != 1650)
    assert _codes({"kind": "seduce", "cnr": other}, gs, od, strict=True)["SEDUCE_NO_ABILITY"].is_error
    gs, _, od = _load("ea_t23", ARCO)                                               # Philia the Oreiad in the capital
    assert _codes({"kind": "seduce", "cnr": PHILIA}, gs, od, strict=True)["SEDUCE_OWN_PROVINCE"].is_error
    gs, _, od = _load("ea_t15", ARCO)
    d = _codes({"kind": "blood_hunt", "cnr": GORGONA}, gs, od)["BLOOD_HUNT_ODDS"].data
    assert (d["blood_level"], d["level_check"], d["population"], d["population_check"]) == (4, 100, 2260, 30)


def test_special_orders_affordance():
    gs, _, od = _load("ea_t23", ARCO)
    ctx = Context(gs, od)
    assert [s["order"] for s in special_orders(ctx, THYMBRAIOS)] == ["storm_castle"]
    emp = {s["order"]: s for s in special_orders(ctx, HERMOS)}
    assert emp["empower"]["paths"]["astral"] == {"to": 2, "gems": 30} and "fire" not in emp["empower"]["paths"]
    assert special_orders(ctx, ELOHAR) == []                                        # demolition is not advertised
    ms, _, mod = _load("ea_t23", MUSP)
    assert "break_siege" in [s["order"] for s in special_orders(Context(ms, mod), SULUBU)]
    gs, _, od = _load("ea_t18", ARCO)
    assert "seduce" in [s["order"] for s in special_orders(Context(gs, od), MANTINEIA)]
    gs, _, od = _load("ea_t15", ARCO)
    hunt = next(s for s in special_orders(Context(gs, od), GORGONA) if s["order"] == "blood_hunt")
    assert hunt["success_percent"] == 30


# ---- CLI ------------------------------------------------------------------
@pytest.fixture
def game_dir(tmp_path):
    g = tmp_path / "ea_diff_game"
    g.mkdir()
    for f in (SNAPS / "ea_t23").iterdir():
        if f.suffix in (".trn", ".map"):
            shutil.copy(f, g / f.name)
    return g


def run(game_dir, group, *args, nation=ARCO):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", group, "--trn", str(game_dir / f"{nation}.trn"), *args],
                         capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout) if out.stdout.strip() else None


def test_cli_storm_several_commanders(game_dir):
    gs = load_game(game_dir / f"{ARCO}.trn")
    at12 = sorted(c["cnr"] for c in gs.commanders(own_only=True) if c["unit"] and c["unit"]["location"] == 12)
    assert THYMBRAIOS in at12
    code, env = run(game_dir, "order", "storm_castle", *map(str, at12))
    assert code == 0, env
    led = ledger.load(game_dir / f"{ARCO}.trn")["orders"]
    assert [(o["kind"], o["cnr"]) for o in led] == [("storm_castle", c) for c in at12]
    code, env = run(game_dir, "write", "--init")
    assert code == 0, env
    od = load_orders(game_dir / f"{ARCO}.2h")
    assert all(od.commander_record(c).get("order") == 31 for c in at12)


def test_cli_several_commanders_all_or_none(game_dir):
    code, env = run(game_dir, "order", "--strict", "storm_castle", str(THYMBRAIOS), str(ELOHAR))
    assert code == 3 and env["error"]["code"] == "STORM_NO_ENEMY_FORT"
    assert ledger.load(game_dir / f"{ARCO}.trn")["orders"] == []


def test_cli_empower_and_show(game_dir):
    code, env = run(game_dir, "order", "empower", str(HERMOS), "astral", "--check")
    assert code == 0 and env["data"]["ok"]
    assert next(f for f in env["data"]["findings"] if f["code"] == "EMPOWER_COST")["data"]["gems"] == 30
    code, env = run(game_dir, "order", "empower", str(HERMOS), "astral")
    assert code == 0, env
    code, env = run(game_dir, "show", "commander", str(THYMBRAIOS))
    assert [s["order"] for s in env["data"]["special_orders"]] == ["storm_castle"]
    code, env = run(game_dir, "write", "--init")
    assert code == 0, env
    od = load_orders(game_dir / f"{ARCO}.2h")
    assert od.treasury()["gems"]["astral"] == 18 and od.commander_record(HERMOS).get("order") == 5


def test_carried_over_fort_order_is_not_refunded():
    """E31: Castor carries build_fort (20) from an earlier month in the t15 turn file. Replacing it must not put
    the fort's price back (the host flagged our 1000 gold refund as unexplained wealth), and giving the same
    order again must not charge it twice."""
    castor = 64
    gs, fresh, od = _load("ea_t15", ARCO)
    assert gs.commander_record(castor).get("order") == 20
    gold = od.treasury()["gold"]
    for orders in ([{"kind": "blood_hunt", "cnr": castor}], [{"kind": "defend", "cnr": castor}],
                   [{"kind": "build_fort", "cnr": castor}]):
        out, _, _ = apply_orders(fresh, orders, gs)
        assert _state_of(out, SNAPS / "x.2h").treasury()["gold"] == gold, orders
    assert "NOT_ENOUGH_GOLD" not in _codes({"kind": "build_fort", "cnr": castor}, gs, od)


def test_host_confirmed_rules_block_without_strict():
    """Promoted by the E31 probe (host_matrix.json): these block as errors on their own."""
    gs, _, od = _load("ea_t23", ARCO)
    assert _codes({"kind": "storm_castle", "cnr": ELOHAR}, gs, od)["STORM_NO_ENEMY_FORT"].is_error
    assert _codes({"kind": "break_siege", "cnr": KASPAR}, gs, od)["NOT_BESIEGED"].is_error
    assert _codes({"kind": "seduce", "cnr": PHILIA}, gs, od)["SEDUCE_OWN_PROVINCE"].is_error
    assert _codes({"kind": "empower", "cnr": 124, "path": "earth"}, gs, od)["EMPOWER_NEEDS_LAB"].is_error   # Plakos in 39
    assert _codes({"kind": "demolish_fort", "cnr": 36}, gs, od)["NO_FORT"].is_error                         # Makar in 16


def test_hide_auto_search_assassinate_and_stealth_rules():
    """E32 (host probe, no GUI diffs): hide 74 and sneak need a stealthy commander without unstealthy troops,
    auto_search 85 carries the commander's province, assassinate 48 needs an assassin outside own land."""
    gs, fresh, od = _load("ea_t23", ARCO)
    gyas, kleophon = 42, 25                                          # a Scout and a Mystic in own province 31
    assert not [f for f in _codes({"kind": "hide", "cnr": gyas}, gs, od).values() if f.is_error]
    assert _codes({"kind": "hide", "cnr": KASPAR}, gs, od)["NOT_STEALTHY"].is_error
    assert _codes({"kind": "sneak", "cnr": KASPAR, "province": 42}, gs, od)["NOT_STEALTHY"].is_error
    f = _codes({"kind": "auto_search", "cnr": kleophon}, gs, od)
    assert set(f) == {"AUTO_SEARCH_WANDERS"}
    assert _codes({"kind": "auto_search", "cnr": ELOHAR}, gs, od)["AUTO_SEARCH_NEEDS_MAGE"].is_error
    out, _, _ = apply_orders(fresh, [{"kind": "auto_search", "cnr": kleophon}, {"kind": "hide", "cnr": gyas}], gs)
    st = _state_of(out, SNAPS / "x.2h")
    assert (st.commander_record(kleophon).get("order"), st.commander_record(kleophon).get("parameter")) == (85, 31)
    assert st.commander_record(gyas).get("order") == 74
    assert _codes({"kind": "assassinate", "cnr": gyas}, gs, od, strict=True)["ASSASSIN_NO_ABILITY"].is_error


@pytest.mark.skipif(not (SNAPS / "van3_t16").exists(), reason="van3 t16 fixture missing")
def test_assassin_must_leave_its_troops_and_its_own_land():
    """van3 t16: The Lost One (Star Child, assassin, stealthy) leads 30 Lobo Guards in own province 47. The host
    rejected its sneak with them and carried it out without; assassinate in own land was rejected (E32)."""
    lost_one = 139
    trn = SNAPS / "van3_t16" / "mid_ind.trn"
    gs = load_game(trn)
    od = _state_of(synthesize_2h(trn.read_bytes()), trn.with_suffix(".2h"))
    f = _codes({"kind": "sneak", "cnr": lost_one, "province": 56}, gs, od)
    assert f["SNEAK_WITH_TROOPS"].is_error and f["SNEAK_WITH_TROOPS"].data["units"] == {"Lobo Guard": 30}
    assert _codes({"kind": "assassinate", "cnr": lost_one}, gs, od)["ASSASSINATE_OWN_PROVINCE"].is_error
    troops = [u for c in gs.commanders(own_only=True) if c["cnr"] == lost_one for sq in c["squads"] for u in sq["units"]]
    out, _, _ = apply_orders(od.doc.serialize(recompute_checksum=True), [{"kind": "garrison", "units": troops}], gs)
    od2 = _state_of(out, trn.with_suffix(".2h"))
    assert not [x for x in _codes({"kind": "sneak", "cnr": lost_one, "province": 56}, gs, od2).values() if x.is_error]
    assert special_orders(Context(gs, od2), lost_one) == []          # at home: nothing to assassinate
