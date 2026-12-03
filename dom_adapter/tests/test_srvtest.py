"""srvtest (MA Asphodel against a human MA Ulm, lost on thrones at T35): what the CLI showed wrongly or not at all
(dom_agent plans/15. 2026-11-16. srvtest analysis - adapter and agent.md)."""
from __future__ import annotations

import contextlib
import io
import json

import pytest

from dom_adapter.cli.main import main
from dom_adapter.constraints import Context
from dom_adapter.constraints.knowledge import pd as PD
from dom_adapter.constraints.knowledge import siege as SG
from dom_adapter.model import commander_info as CI
from dom_adapter.model.game import load_game
from dom_adapter.report import brief as B
from dom_adapter.report import thrones as TH
from dom_adapter.report import views as V

from .conftest import FIXTURES

G = FIXTURES / "games"
pytestmark = pytest.mark.skipif(not (G / "srvtest_t033").exists(), reason="srvtest fixtures missing")
ASPHODEL, ULM = 53, 60


def load(turn: str):
    with contextlib.redirect_stderr(io.StringIO()):
        return load_game(G / f"srvtest_{turn}" / "mid_asphodel.trn")


@pytest.fixture(scope="module")
def gs():
    return {t: load(t) for t in ("t004", "t026", "t028", "t030", "t033")}


def run(capsys, *argv) -> tuple[int, dict]:
    capsys.readouterr()
    rc = main([str(a) for a in argv])
    return rc, json.loads(capsys.readouterr().out.strip().splitlines()[-1])


# ---- A1: a province out of sight is unknown, not an empty independent one -----
def test_province_out_of_sight_is_not_an_empty_independent_one(gs):
    """T33: 9 Mark was Ulm's with 1,700 people and PD 51 (Ulm's own file); our file holds a blanked record."""
    provs = {p["id"]: p for p in gs["t033"].provinces()}
    mark = provs[9]
    assert mark["seen"] and not mark["visible"]
    assert mark["owner"] == {"id": None, "name": None} and mark["population"] is None and mark["defence"] is None
    assert mark["last_known_owner"]["name"] == "Ulm" and "not visible" in mark["note"]
    assert mark["throne_level"] == 1                       # the throne fields survive
    holoma = provs[12]                                     # in sight: untouched
    assert holoma["visible"] and holoma["owner"]["id"] == ULM and holoma["defence"] == 42
    early = {p["id"]: p for p in gs["t004"].provinces()}   # a visible independent province stays independent
    assert early[12]["visible"] and early[12]["owner"]["id"] == 0


def test_own_provinces_are_always_visible(gs):
    for t in ("t004", "t026", "t028"):
        g = gs[t]
        assert all(p["visible"] for p in g.provinces() if p["owner"]["id"] == g.nation)


def test_thrones_and_rows_do_not_call_unseen_provinces_independent(gs):
    th = TH.thrones(Context(gs["t033"]))
    rows = {r["province"]: r for r in th["thrones"]}
    assert not rows[9]["visible"] and rows[9]["owner"] == "Ulm" and rows[19]["owner"] == "Ulm"
    text = "\n".join(TH.text(th))
    assert "Independents" not in text
    assert "9 Mark: The Throne of Might (1) | not visible now (last known: Ulm)" in text
    row = next(r for r in V.province_rows(None, gs["t033"].provinces()) if r["id"] == 9)
    assert row["owner"] == "? (was Ulm)" and row["pd"] == "?" and row["pop"] == "?"


def test_throne_race_line(gs):
    """T28: Ulm had 4 of 6 and held Holoma unclaimed. T33: 5 of 6 and the last one in hand: it wins by claiming."""
    t28 = TH.thrones(Context(gs["t028"]))["race"][0]
    assert (t28["nation"], t28["claimed"], t28["needs"], t28["holds_unclaimed"]) == ("Ulm", 4, 2, [12])
    assert not t28["can_win_by_claiming"]
    t33 = TH.thrones(Context(gs["t033"]))
    assert t33["race"][0]["holds_unclaimed"] == [9] and t33["race"][0]["can_win_by_claiming"]
    assert any(line.startswith("race: Ulm has 5 of 6, needs 1 more") and "WINS" in line for line in TH.text(t33))


def test_brief_builds_with_unseen_provinces(gs):
    for t in ("t028", "t033"):
        text = B.render_brief(B.build_brief(gs[t]))
        assert "## Thrones" in text and "## Frontier" in text
    assert "16 (not visible, was Ulm)" in B.render_brief(B.build_brief(gs["t028"]))


# ---- A2: who a PD number puts in the field -------------------------------------
@pytest.mark.parametrize("nation, pd, fort, poptype, defenders", [
    (ASPHODEL, 40, True, None, 153),     # the capital, T32 battle
    (ASPHODEL, 25, False, 52, 77),       # Holoma, T26
    (ASPHODEL, 6, True, None, 19),       # Spire Woods (Bramble Fort), T26
    (ULM, 25, True, None, 45),           # Ulm's capital, T14
    (ULM, 29, True, None, 55),           # Duvan (Fortress), T26
    (ULM, 15, True, None, 23),           # Golan Fens (Fortress), T34
    (ULM, 20, False, 52, 49),            # Holoma, T30: "PD 20" met a Carrion Lord and 30 Shade Beasts
    (ULM, 1, False, 52, 3),              # Bluecoast, T16
])
def test_pd_lineup_matches_the_battles(nation, pd, fort, poptype, defenders):
    assert PD.lineup(nation, pd, fort=fort, poptype=poptype)["defenders"] == defenders


def test_pd_lineup_units():
    d = PD.lineup(ULM, 20, fort=False, poptype=52)
    assert {r["name"]: r["count"] for r in d["units"]} == {"Militia": 20, "Light Cavalry": 20, "Heavy Cavalry": 6, "Crossbowman": 1}
    assert PD.lineup(ULM, 0, fort=False, poptype=52) is None and PD.lineup(None, 10, fort=True) is None
    assert PD.text(d).startswith("~49 defenders: 20 Militia")


def test_show_province_gives_the_lineup_and_not_for_unseen(gs, capsys):
    rc, env = run(capsys, "show", "--trn", G / "srvtest_t030" / "mid_asphodel.trn", "province", "12")
    assert rc == 0 and env["data"]["defence"] == 20 and env["data"]["defence_lineup"]["defenders"] == 49
    rc, env = run(capsys, "show", "--trn", G / "srvtest_t033" / "mid_asphodel.trn", "province", "9")
    assert rc == 0 and "defence_lineup" not in env["data"] and env["data"]["visible"] is False


# ---- A3: how long walls last ---------------------------------------------------
def test_siege_strength_per_unit():
    assert SG.reduction(2321) == pytest.approx(1.21)             # Clockwork Soldier, strength 11
    assert SG.repair(2321) == pytest.approx(1.21 / 2 / 8)        # mindless: an eighth
    assert SG.reduction(69) > SG.reduction(72)                   # a Black Knight brings its horse
    assert SG.months_to_breach(300, 600, 150) == 1 and SG.months_to_breach(300, 100, 150) is None
    assert SG.months_to_breach(0, 1, 1) == 0


def test_brief_warns_that_the_fort_falls_in_a_month(gs):
    """T26: about 530 of ours stood in a Bramble Fort (walls 300) with Ulm's 410 next door; the walls fell that month."""
    text = B.render_brief(B.build_brief(gs["t026"]))
    line = next(t for t in text.splitlines() if t.startswith("- walls against the rival army"))
    assert "10 Spire Woods (Bramble Fort, walls 300)" in line and "down in about 1 month(s)" in line
    assert "a storm that is lost kills everything inside" in line


# ---- A5: the bless's leadership -------------------------------------------------
def test_bless_adds_leadership_to_sacred_commanders(gs):
    """3x Undead Command: +150 undead leadership for every sacred commander, with no blessing cast."""
    ctx = Context(gs["t004"])
    assert ctx.bless_leadership == {"troops": 0, "magic": 0, "undead": 150}
    dryad = V.commander_detail(ctx, 107)                        # Black Dryad: sacred, D1
    assert dryad["leadership"]["undead"]["max"] == 250
    assert CI.bless_leadership([54, 54, 5]) == {"troops": 50, "magic": 0, "undead": 100}
    plain = CI.leadership(36, {}, bless={"troops": 50, "magic": 0, "undead": 150})      # independent Commander: not sacred
    assert plain == CI.leadership(36, {})


# ---- A6, A10: order entry -------------------------------------------------------
def scratch(tmp_path, turn: str):
    import shutil
    d = tmp_path / "srvtest"
    shutil.copytree(G / f"srvtest_{turn}", d)
    return d / "mid_asphodel.trn"


def test_gold_shortage_is_judged_the_same_for_every_order_of_a_type(tmp_path, capsys):
    """T22: `recruit 4026 --count 2` over budget was a warning and `--count 1` right after it an error, because the
    first order's own queue entry had "confirmed" the price."""
    trn = scratch(tmp_path, "t022")
    rc1, a = run(capsys, "order", "--trn", trn, "recruit", "1", "4026", "--count", "9")
    rc2, b = run(capsys, "order", "--trn", trn, "recruit", "1", "4026", "--count", "9")
    sev = lambda env: ("error" if not env["ok"] else "warning" if any(w["code"] == "NOT_ENOUGH_GOLD" for w in env.get("warnings") or []) else "none")  # noqa: E731
    assert sev(a) == sev(b) != "none" and rc1 == rc2


def test_json_orders_take_the_subcommands_words(tmp_path, capsys):
    """T1, T2: `orders apply` refused a recruit without `count` and squad/placement orders written with `index`,
    `position` and `flank`."""
    trn = scratch(tmp_path, "t004")
    f = tmp_path / "batch.json"
    f.write_text(json.dumps([{"kind": "recruit", "province": 1, "unit": 4026},
                             {"kind": "squad", "cnr": 103, "index": 0, "position": "front", "flank": "left", "order": "attack"},
                             {"kind": "placement", "cnr": 103, "position": "back"}]), encoding="utf-8")
    rc, env = run(capsys, "orders", "--trn", trn, "apply", f)
    assert rc == 0 and env["data"]["added"] == 3, env
    rc, led = run(capsys, "orders", "--trn", trn, "list")
    by = {o["kind"]: o for o in led["data"]["orders"]}
    assert by["recruit"]["count"] == 1 and by["squad"]["squad"] == 0 and "x" in by["squad"] and "y" in by["placement"]


def test_site_recruit_of_a_site_the_nation_does_not_start_with_is_not_capital_only():
    """MA Marignon's Eternal Knight comes from The Holy Crypt of Anre, a magic site that has to be found; the list
    of sacred units called it "capital only"."""
    from dom_adapter.pretender import sacred_sources
    from dom_adapter.staticdata.decode import decode_nation
    from dom_adapter.staticdata.loader import STATIC
    knight = next(r for r in sacred_sources(61) if r["id"] == 366)
    assert "The Holy Crypt of Anre" in knight["where"] and "not in the capital" in knight["where"]
    assert STATIC.national_site_of(61, 366) == {"id": 1116, "name": "The Holy Crypt of Anre", "start_site": False}
    entry = decode_nation(STATIC.nations[61])["recruits"]["site_troops"][0]
    assert entry["site"] == "The Holy Crypt of Anre" and "rare" in entry["where"]
    # a recruit of a start site stays a capital recruit (MA Asphodel's Black Centaur, Carrion Grove)
    assert all(r["where"] == "capital only" for r in sacred_sources(53) if r["source"] == "recruit" and "site" in r.get("where", ""))


def test_drain_immune_researchers_ignore_drain():
    """foxgame_test T5: Ulm's Master Smiths (drainimmune) research at full rate under Drain; others lose a point a step."""
    smith, initiate = CI.research_points(325, {"fire": 1, "earth": 2}, 0, -2), CI.research_points(225, {"fire": 1}, 0, -2)
    assert smith == CI.research_points(325, {"fire": 1, "earth": 2}) and initiate == CI.research_points(225, {"fire": 1}) - 2
    assert CI.research_points(325, {"fire": 1, "earth": 2}, 0, 1) == smith + 1      # a Magic scale still adds


def test_cast_in_json():
    """foxgame_test T3: `orders apply` takes `cast` as the subcommand does."""
    from dom_adapter.cli.order import _as_subcommand
    assert _as_subcommand({"kind": "cast", "cnr": 1, "spell": 759})["kind"] == "cast_ritual"
    assert _as_subcommand({"kind": "cast", "cnr": 1, "spell": 759, "monthly": True})["kind"] == "monthly_ritual"
