"""asph1 (MA Asphodel, throne win on T53): what the CLI did not say in that game
(dom_agent plans/13. 2026-11-15. asph1 fix list - adapter and agent.md)."""
from __future__ import annotations

import contextlib
import io
import json
import shutil

import pytest

from dom_adapter.cli.main import main
from dom_adapter.constraints import Context, affordances, check_order
from dom_adapter.model import commander_info as CI
from dom_adapter.model.game import load_game
from dom_adapter.model.status import game_status
from dom_adapter.oracle.game_exe import parse_host_log
from dom_adapter.report import brief as B

from .conftest import FIXTURES

G = FIXTURES / "games"
pytestmark = pytest.mark.skipif(not (G / "asph1_t053").exists(), reason="asph1 fixtures missing")
CRYSTAL_MAGE, CRYSTAL_THRONE = 340, 1362


def load(turn: str):
    with contextlib.redirect_stderr(io.StringIO()):
        return load_game(G / f"asph1_{turn}" / "mid_asphodel.trn")


@pytest.fixture(scope="module")
def ctx():
    return {t: Context(load(t)) for t in ("t020", "t023", "t027", "t036", "t050")}


def scratch(tmp_path, turn: str):
    d = tmp_path / "asph1"
    shutil.copytree(G / f"asph1_{turn}", d)
    return d / "mid_asphodel.trn"


def run(capsys, *argv) -> tuple[int, dict]:
    capsys.readouterr()
    rc = main([str(a) for a in argv])
    out = capsys.readouterr().out.strip().splitlines()
    return rc, json.loads(out[-1])


# ---- A4: the end of the game -------------------------------------------------
def test_victory_turn_file_is_read_whole_and_names_the_winner():
    gs = load("t053")
    assert not [w for w in gs.warnings if w["code"] == "TURN_FILE_PARTLY_READ"]
    assert gs.winner() == {"id": 53, "name": "Asphodel", "ours": True}
    assert gs.game_info()["winner"]["id"] == 53
    st = gs.doc.body.child("statistics")
    assert st.get("history_flag") == 1                       # the map history block of a finished game
    assert len(gs.battles(setup=False)) == 4
    assert load("t050").winner() is None
    d = B.build_brief(gs)
    assert d["game_over"]["winner"]["id"] == 53
    assert B.render_brief(d).splitlines()[1].startswith("GAME OVER: Asphodel (53) has won")


def test_victory_turn_file_round_trips():
    p = G / "asph1_t053" / "mid_asphodel.trn"
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    data = p.read_bytes()
    assert parse_document(data, parse_body).serialize(recompute_checksum=False) == data


def test_orders_and_write_are_refused_after_the_victory(tmp_path, capsys):
    trn = scratch(tmp_path, "t053")
    rc, env = run(capsys, "order", "--trn", trn, "defend", 353)
    assert rc == 3 and env["error"]["code"] == "GAME_OVER"
    rc, env = run(capsys, "write", "--trn", trn)
    assert rc == 3 and env["error"]["code"] == "GAME_OVER"
    st = game_status(trn.parent)
    assert st["game_over"] and st["winner"]["id"] == 53


def test_host_log_victory_line():
    res = parse_host_log("Hosting turn 52 -> 53\nGame Victory: 53 [Asphodel, Carrion Woods]\nRejoice!\n")
    assert res.victory == {"winner": 53, "name": "Asphodel"}
    assert parse_host_log("Hosting turn 5 -> 6\n").victory is None


# ---- A1-A3: site recruits, unhired mages, site search --------------------------
def test_site_recruit_is_listed_also_when_blocked(ctx):
    c = ctx["t020"]
    rows = {r["unit"]["id"]: r for r in affordances.recruitable(c, 54)["units"]}       # not --all
    r = rows[CRYSTAL_MAGE]
    assert r["status"] == "blocked" and r["site"]["id"] == CRYSTAL_THRONE
    assert [b["code"] for b in r["blocked_by"]] == ["RECRUIT_MAGE_NEEDS_LAB"]
    assert all(x["ok"] or x.get("site") for x in rows.values())                         # others blocked stay hidden


def test_static_unit_names_the_sites_that_offer_it():
    from dom_adapter.staticdata.decode import decode_unit, sites_offering
    assert {"id": CRYSTAL_THRONE, "name": "The Crystal Throne", "for": "any owner"} in sites_offering(CRYSTAL_MAGE)
    from dom_adapter.staticdata.loader import STATIC
    assert any(s["id"] == CRYSTAL_THRONE for s in decode_unit(STATIC.units[CRYSTAL_MAGE])["recruitable_at_sites"])


def test_attention_names_mages_that_bring_new_magic(ctx):
    for t in ("t020", "t050"):
        att = B.build_brief(ctx[t].gs)["attention"]
        line = next(a for a in att if a.startswith("mages to recruit"))
        assert "340 Crystal Mage (E2G2; 235g; above national E0/G1; have 0) at 54" in line
        assert "needs a laboratory there" in line
    line = next(a for a in B.build_brief(ctx["t050"].gs)["attention"] if a.startswith("mages to recruit"))
    assert "3279 Cynocephalian Shaman" in line and "new path air/astral" in line
    assert "Woodhenge Druid" not in line and "Deer Tribe Shaman" not in line         # N1H1; a 10% air pick
    assert affordances.national_paths(53) == {"death", "earth", "glamour", "nature", "water"}


def test_attention_search_lags_behind_mages(ctx):
    line = next(a for a in B.build_brief(ctx["t050"].gs)["attention"] if a.startswith("site search lags"))
    assert "astral 0/25 to S1 (#146 S1 #421 S1; not yet: 14(throne)" in line          # throne provinces first
    assert "ritual 665 Arcane Probing S1 searches from afar" in line and "under 50%" in line
    line = next(a for a in B.build_brief(ctx["t036"].gs)["attention"] if a.startswith("site search lags"))
    assert "astral 0/22 to S1" in line and "Arcane Probing needs evo 3" in line
    from dom_adapter.constraints.knowledge.spells import site_search_rituals
    r = site_search_rituals()
    assert r["astral"]["name"] == "Arcane Probing" and r["death"]["name"] == "Dark Knowledge" and len(r) == 9


# ---- A5: out of a besieged fort ----------------------------------------------------
def test_move_out_of_a_besieged_fort_is_an_error_for_the_checker(ctx):
    c = ctx["t027"]
    assert c.facts(41)["besieged"]
    codes = {f.code: f for f in check_order({"kind": "move", "cnr": 94, "province": 54}, c)}
    assert codes["MOVE_BESIEGED"].is_error
    assert "MOVE_BESIEGED" not in {f.code for f in check_order({"kind": "sneak", "cnr": 186, "province": 54}, c)}
    assert "MOVE_BESIEGED" not in {f.code for f in check_order({"kind": "move", "cnr": 94, "province": 41}, c)}


def test_move_out_of_a_besieged_fort_becomes_sneak_or_stays(tmp_path, capsys):
    trn = scratch(tmp_path, "t027")
    rc, env = run(capsys, "order", "--trn", trn, "move", 94, 54)                # leads units that cannot sneak
    assert rc == 0 and env["data"]["recorded"] is False
    assert [w["code"] for w in env["warnings"]] == ["MOVE_BESIEGED_STAYS"]
    rc, env = run(capsys, "order", "--trn", trn, "move", 186, 54)               # stealthy, alone
    assert rc == 0 and env["data"]["order"]["kind"] == "sneak"
    assert env["warnings"][0]["code"] == "MOVE_BESIEGED_SNEAK"
    run(capsys, "orders", "--trn", trn, "clear")
    rc, env = run(capsys, "order", "--trn", trn, "move", 94, 186, 102, "--to", 54)
    assert rc == 0 and env["data"]["added"] == 1                                 # each commander on its own
    assert sorted(w["code"] for w in env["warnings"] if w["code"].startswith("MOVE_BESIEGED")) == [
        "MOVE_BESIEGED_SNEAK", "MOVE_BESIEGED_STAYS", "MOVE_BESIEGED_STAYS"]
    rc, env = run(capsys, "orders", "--trn", trn, "list")
    assert [(o["kind"], o["cnr"]) for o in env["data"]["orders"]] == [("sneak", 186)]


# ---- A6: monthly rituals and the gem pool ---------------------------------------------
def test_monthly_rituals_short_of_gems():
    """T50: the orders left 11 nature and 9 casters needed 18: four went back to defend on T51."""
    from dom_adapter.cli.write import _state_of
    run_dir = FIXTURES / "asph1_after" / "t050_mid_asphodel.2h"                # the order file as the seat left it
    gs = load("t050")
    assert B.monthly_shortfall(Context(gs)) == []                               # at the start of the turn all is paid
    s = B.monthly_shortfall(Context(gs, _state_of(run_dir.read_bytes(), run_dir)))
    assert [(x["path"], x["pool"], x["needed"], len(x["casters"]), x["about_to_drop"]) for x in s] == [("nature", 11, 18, 9, 4)]


# ---- A7, A9: transfers ----------------------------------------------------------------------
def test_mindless_and_other_units_get_separate_squads(tmp_path, capsys):
    """T25 in the game: 3 Sagittarian Carcasses and a Carrion Fury sent with 41 mindless units into Eulesia's
    squad 0 stood unled on T26. Here on the T50 file: the unled units of 16 for Dida."""
    assert CI.is_mindless(313) and CI.is_mindless(361) and not CI.is_mindless(4027) and not CI.is_mindless(1093)
    trn = scratch(tmp_path, "t050")
    rc, env = run(capsys, "order", "--trn", trn, "transfer", 17, "--unled")
    assert rc == 0, env
    split = next(w for w in env["warnings"] if w["code"] == "SQUAD_MINDLESS_SPLIT")
    assert "2 x Forest Giant" in split["message"] and "went to squad 1" in split["message"]
    by_type = next(w for w in env["warnings"] if w["code"] == "SQUADS_BY_TYPE")       # plan 21: one squad per type
    assert "Sagittarian Carcass x 7 -> squad 1" in by_type["message"] and "(new)" not in by_type["message"]
    rc, env = run(capsys, "show", "--trn", trn, "commander", 17)
    squads = {s["index"]: s["composition"] for s in env["data"]["squads"]}
    for comp in squads.values():
        kinds = {CI.is_mindless(next(i for i, r in _units().items() if r.get("name") == n)) for n in comp}
        assert len(kinds) == 1, comp
    assert squads[0]["Manikin"] == 33 and squads[1]["Sagittarian Carcass"] == 10 and len(squads) == 3
    led = env["data"]["leadership"]
    assert led["magic"]["used"] <= led["magic"]["max"] and led["undead"]["used"] <= led["undead"]["max"]


def _units():
    from dom_adapter.staticdata.loader import STATIC
    return {i: r for i, r in STATIC.units.items() if i in (313, 314, 361, 712, 713, 715, 716, 717, 1093, 2229, 4027)}


def test_transfer_type_takes_names_of_several_words_and_several_types(tmp_path, capsys):
    trn = scratch(tmp_path, "t050")
    def n(*argv):
        rc, env = run(capsys, "order", "--trn", trn, "--check", "transfer", 17, *argv)
        assert rc == 0, env
        return len(env["data"]["order"]["units"])
    assert n("--type", "Carrion", "Boar", "--count", "all") == 3            # T7: a usage error
    assert n("--type", "Manikin", "--count", "all") == 7                    # not also Satyr and Harpy Manikins
    assert n("--type", "313", "715", "1093") == 15                          # several ids: all of each
    assert n("--type", "Vine", "Man,", "Carrion", "Horse") == 33
    rc, env = run(capsys, "order", "--trn", trn, "--check", "transfer", 373, "--type", "Manikin", "--count", 5, "--from", "any")
    assert "TRANSFER_TAKES_FROM" in {f["code"] for f in env["data"]["findings"]}


# ---- A8, A10, A11 --------------------------------------------------------------------------------
def test_bramble_fort_gives_two_commander_points(ctx):
    from dom_adapter.constraints.rules.recruit import points_per_month
    c = ctx["t020"]
    assert points_per_month(c.facts(13))[:2] == (2, "confirmed")              # capital, Bramble Fort
    assert points_per_month(c.facts(18))[0] == 2                              # made by Carrion Fortress
    assert points_per_month(c.facts(34))[0] == 1                              # Palisades


def test_undisciplined_squad_keeps_no_formation():
    c = Context(load("t003"))
    assert CI.is_undisciplined(228) and not CI.is_undisciplined(313)
    codes = {f.code for f in check_order({"kind": "squad", "cnr": 171, "squad": 0, "formation": "box", "order": "attack"}, c)}
    assert "SQUAD_UNDISCIPLINED" in codes
    codes = {f.code for f in check_order({"kind": "squad", "cnr": 171, "squad": 0, "formation": "skirmish"}, c)}
    assert "SQUAD_UNDISCIPLINED" not in codes


def test_sea_throne_says_who_can_enter(ctx):
    from dom_adapter.report import thrones as TH
    d = TH.thrones(ctx["t036"])
    row = next(r for r in d["thrones"] if r["province"] == 32)
    assert row["sea"]["troops"] > 0.9 * row["sea"]["troops_total"]             # the carrion host is amphibious
    assert "under water:" in TH.line(row) and "can enter the sea" in TH.line(row)


def test_research_queue_leaver_line():
    from dom_adapter.report.research import queue_leavers, queue_runs_out
    d = {"queue": ["evocation", "construction"], "plan": [{"school": "evocation", "to_level": 4, "turns": 1},
                                                          {"school": "construction", "to_level": 3, "turns": 3}]}
    assert "evocation reaches 4" in queue_leavers(d) and "next is construction" in queue_leavers(d)
    assert queue_runs_out(d) is None
    assert queue_leavers({**d, "queue": ["evocation", "evocation", "construction"]}) is None
