"""cc35 turn 28 (RE_LOG E27): afflictions, commander points, research progress, poptypes, leadership, the compact
`show` views, the recruit policy rules, transfer checks and unit selection."""
from __future__ import annotations

import json
import shutil

import pytest

from dom_adapter.cli.main import main
from dom_adapter.constraints import Context, check_order
from dom_adapter.model import commander_info as CI
from dom_adapter.model.game import load_game, load_orders, research_cost
from dom_adapter.orders.apply import apply_orders
from dom_adapter.orders.idlist import compact_ids, parse_ids
from dom_adapter.orders.select import SelectError, resolve
from dom_adapter.orders.validate import validate_all
from dom_adapter.report import views as V
from dom_adapter.report.research import research_view
from dom_adapter.staticdata.decode import decode_item, decode_unit
from dom_adapter.staticdata.loader import STATIC

from .conftest import FIXTURES

D = FIXTURES / "games" / "cc35_t028"
TC, AG = D / "late_tienchi.trn", D / "late_agartha.trn"


@pytest.fixture(scope="module")
def tc():
    gs = load_game(TC)
    return Context(gs, load_orders(D / "late_tienchi.2h"))


@pytest.fixture(scope="module")
def ag():
    gs = load_game(AG)
    return Context(gs, load_orders(D / "late_agartha.2h"))


def codes(ctx, order):
    return {f.code: f for f in check_order(order, ctx)}


# ---- decoding ----------------------------------------------------------------
def test_afflictions_and_status(tc):
    cs = {c["cnr"]: c for c in tc.gs.commanders(own_only=True)}
    assert cs[181]["unit"]["afflictions"] == ["feeble minded"]              # astral cord severed on T24
    assert cs[181]["magic"]["astral"] == 2                                  # the stored paths stay
    assert CI.effective_magic(cs[181]["magic"], cs[181]["unit"]["afflictions_mask"]) == {"holy": 1}
    assert cs[56]["status"] == "dead" and cs[56]["unit"]["hp"] <= 0
    assert set(cs[170]["unit"]["afflictions"]) == {"curse", "limp", "weakness"}


def test_research_progress_and_cost(tc, ag):
    r = tc.gs.research()
    assert r["levels"]["alteration"] == 3 and r["progress"]["alteration"] == 279 and r["cost_next"]["alteration"] == 400
    # RE_LOG E81: the exe table at difficulty 2 (levels 1-4 as E27 measured; 7 and 9 host-checked)
    assert [research_cost(i) for i in range(10)] == [50, 100, 200, 400, 700, 1300, 2400, 4400, 8100, None]
    assert research_cost(3, 0) == 100 and research_cost(8, 4) == 14900
    a = ag.gs.research()
    assert a["levels"]["evocation"] == 4 and a["progress"]["evocation"] == 356
    v = research_view(tc)
    assert v["per_turn"]["estimate"] > 0 and v["plan"][0]["school"] == "alteration"


def test_commander_points_and_poptype(tc, ag):
    p = {x["id"]: x for x in ag.gs.provinces()}
    assert p[50]["commander_points"] == {"stored": 2, "waiting": True}        # Necromancer (4) waiting, 3 a month
    assert p[20]["population_type"] == {"id": 26, "name": "Horse Tribe"}
    assert p[57]["population_type"]["name"] == "Ko-Oni" and p[53]["population_type"]["name"] == "Lava-born"
    t = {x["id"]: x for x in tc.gs.provinces()}
    assert t[40]["commander_points"]["stored"] == 2 and t[20]["throne_level"] > 0


def test_names_decode_utf8(ag):
    assert next(c for c in ag.gs.commanders(own_only=True) if c["cnr"] == 52)["name"] == "Van Dük"
    assert CI.display_name("G\xfcnter") == "G\xfcnter"


def test_leadership(ag, tc):
    arnold = ag.commander(30)                                              # Ktonian Necromancer F1 E2 S1 D2 H1
    assert CI.leadership(arnold["unit"]["type"]["id"], ag.magic(30).value) == {"troops": 60, "magic": 50, "undead": 150}
    general = tc.commander(36)
    assert CI.leadership(general["unit"]["type"]["id"], tc.magic(36).value)["magic"] == 0
    hound = next(i for i, r in STATIC.units.items() if r.get("name") == "Celestial Hound")
    assert CI.needs(hound) == "magic"


# ---- rules ---------------------------------------------------------------------
def test_policy_rules(ag):
    f = codes(ag, {"kind": "recruit", "province": 12, "unit": 1442, "count": 1})     # Attendant: mage, sacred; 12 has a temple
    assert f["RECRUIT_MAGE_NEEDS_LAB"].severity == "error" and f["RECRUIT_MAGE_NEEDS_LAB"].evidence == "policy"
    assert "RECRUIT_SACRED_NEEDS_TEMPLE" not in f
    f = codes(ag, {"kind": "recruit", "province": 8, "unit": 1444, "count": 1})      # Blindlord: sacred, no magic; 8 no temple
    assert f["RECRUIT_SACRED_NEEDS_TEMPLE"].severity == "error" and "RECRUIT_MAGE_NEEDS_LAB" not in f
    f = codes(ag, {"kind": "recruit", "province": 61, "unit": 1442, "count": 1})     # lab and temple: allowed, waits
    assert not [x for x in f.values() if x.severity == "error"]
    assert f["RECRUIT_COMMANDER_POINTS"].data["months"] == 2


def test_feebleminded_research(tc):
    f = codes(tc, {"kind": "research", "cnr": 181})
    assert f["RESEARCH_FEEBLEMINDED"].severity == "error" and f["RESEARCH_FEEBLEMINDED"].evidence == "confirmed"


def test_claim_throne_checks(tc):
    assert not [x for x in check_order({"kind": "claim_throne", "cnr": 170}, tc) if x.severity == "error"]  # the Dragon at 20
    f = codes(tc, {"kind": "claim_throne", "cnr": 26})                              # a Celestial Master in the capital
    assert {"NO_THRONE_HERE", "NOT_A_CLAIMANT"} <= set(f)


def test_transfer_checks(tc):
    hounds = resolve({"kind": "transfer", "to": 36, "type": "Celestial Hound", "count": 2, "from": "37"}, tc.gs, tc.od)
    assert len(hounds["units"]) == 2 and "type" not in hounds
    f = codes(tc, hounds)
    assert f["NO_MAGIC_LEADERSHIP"].severity == "error"                         # a General leads no magic beings
    f = codes(tc, {"kind": "transfer", "to": 37, "units": [tc.commander(36)["unit"]["id"]]})
    assert f["UNIT_IS_COMMANDER"].severity == "error"
    f = codes(tc, {"kind": "transfer", "to": 36, "units": hounds["units"][:1], "squad": 4})
    assert "NO_SUCH_SQUAD" not in f                    # a squad index it does not have makes a new squad (ulm60)
    f = codes(tc, {"kind": "transfer", "to": 36, "units": hounds["units"][:1], "squad": 7})
    assert f["NO_SUCH_SQUAD"].severity == "error"
    with pytest.raises(SelectError):
        resolve({"kind": "transfer", "to": 36, "type": "Celestial Hound", "count": 99, "from": "37"}, tc.gs, tc.od)


def test_selection_chains_in_apply(tc):
    orders = [{"kind": "transfer", "to": 37, "type": 1577, "count": 3, "from": "36"},
              {"kind": "transfer", "to": 37, "type": 1577, "count": 3, "from": "36"}]
    res = validate_all(orders, tc.gs, od=tc.od)
    a, b = (o["units"] for o, _ in res)
    assert len(a) == len(b) == 3 and not set(a) & set(b)                      # the second picks the remaining three


def test_squad_ids_are_stable(tc):
    b = (D / "late_tienchi.2h").read_bytes()
    orders = [{"kind": "transfer", "to": 37, "units": [u["id"] for u in tc.st.units() if u["type"]["id"] == 1577
                                                       and u["location"] == 35][:2]}]
    one, _, _ = apply_orders(b, orders, tc.gs)
    two, _, _ = apply_orders(b, orders, tc.gs)
    assert one == two


def test_ids_helpers():
    assert compact_ids([5, 1, 2, 3, 7, 8]) == "1-3,5,7-8"
    assert parse_ids(["1-3,7", "9", "3"]) == [1, 2, 3, 7, 9]


# ---- views and CLI ---------------------------------------------------------------
def test_commander_views(tc):
    cs = V.commanders(tc)
    row = {r[0]: r for r in map(V.commander_row, cs)}
    assert row[181][V.COMMANDER_COLUMNS.index("flags")] == "feeble_minded"
    assert row[170][V.COMMANDER_COLUMNS.index("paths")] == "S4N6"
    d = V.commander_detail(tc, 37, ids=True)
    assert d["leadership"]["magic"]["used"] == 10 and d["leadership"]["magic"]["max"] >= 10
    assert d["squads"][0]["ids"] and d["squads"][0]["composition"] == {"Celestial Hound": 8}


def test_cli_lists(capsys):
    assert main(["show", "--trn", str(TC), "commanders", "--limit", "5"]) == 0
    env = json.loads(capsys.readouterr().out)
    d = env["data"]
    assert d["columns"][:4] == ["cnr", "type", "name", "paths"] and d["shown"] == 5 and d["total"] > 20
    assert any(w["code"] == "MORE_ROWS" for w in env["warnings"])
    assert main(["show", "--trn", str(TC), "commanders", "--group", "prov", "--mage"]) == 0
    g = json.loads(capsys.readouterr().out)["data"]["groups"]
    assert {x["key"] for x in g} >= {20, 41, 46}
    assert main(["show", "--trn", str(AG), "units", "--prov", "50", "--unled", "--ids"]) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert "ids" in d["columns"] and d["units"] > 50
    assert main(["show", "--trn", str(AG), "units"]) == 0
    assert len(capsys.readouterr().out) < 8000                                 # was ~107 KB in the game


def test_cli_transfer_by_type(tmp_path, capsys):
    for f in D.iterdir():
        if f.name != "late_agartha.played.2h":
            shutil.copy(f, tmp_path / f.name)
    trn = tmp_path / "late_agartha.trn"
    assert main(["order", "--trn", str(trn), "transfer", "30", "--type", "1354", "--count", "5"]) == 0
    env = json.loads(capsys.readouterr().out)
    assert len(env["data"]["order"]["units"]) == 5 and env["data"]["index"] == 0
    assert main(["show", "--trn", str(trn), "commander", "30"]) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert d["leadership"]["troops"]["used"] == 5                             # read with the pending orders


# ---- static ----------------------------------------------------------------------
def test_static_decode():
    assert decode_unit(STATIC.units[1354])["commander"] is False               # Agarthan Heavy Infantry
    dragon = decode_unit(STATIC.units[3929])
    gas = next(w for w in dragon["weapons"] if w["name"] == "Dragon Gas")
    assert "Poison" in gas["modifiers"] and gas["area"] > 1
    assert "Poison Res 15" in dragon["abilities"] and "pretender_note" in dragon
    staff = next(i for i, r in STATIC.items.items() if r.get("name") == "Skull Staff")
    assert decode_item(STATIC.items[staff])["construction_level"] == 5          # Dom6 tiers 1, 3, 5, 7, 9
