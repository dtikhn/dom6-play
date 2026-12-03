"""`dom game status` and the host-log parser."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from dom_adapter.model.status import game_status, is_fresh, read_header
from dom_adapter.oracle.game_exe import parse_host_log

from .conftest import FIXTURES

SNAPS = FIXTURES / "snaps"
LOGS = FIXTURES / "logs"


@pytest.fixture
def game_dir(tmp_path):
    g = tmp_path / "van3"
    g.mkdir()
    shutil.copy(SNAPS / "t21" / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(SNAPS / "t21" / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in (SNAPS / "t21").glob("*.map"):
        shutil.copy(m, g / m.name)
    return g


def run(*args):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", *args], capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout) if out.stdout.strip() else None


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_status_fresh_stale_ended(game_dir):
    st = game_status(game_dir)
    n = st["nations"][0]
    assert n["file"] == "mid_ind" and n["turn"] == 21 and n["fresh"] and not n["ended"]
    assert n["controller"] == "human" and n["ledger"] == {"turn": None, "pending": 0, "stale": False, "ends_turn": False}
    ctl = {c["name"]: c["controller"] for c in st["controllers"]}
    assert ctl["Ind"] == "human" and ctl["Pythium"] == "human" and ctl["Ulm"] == "ai"
    assert st["all_humans_ended"] is False
    # stale
    shutil.copy(SNAPS / "t07" / "t07_end.2h", game_dir / "mid_ind.2h")
    n = game_status(game_dir, controllers=False)["nations"][0]
    assert not n["fresh"] and n["h2"]["turn"] == 7 and n["h2"]["kind"] == "2h"
    # ended, via the CLI
    code, env = run("init", "--trn", str(game_dir / "mid_ind.trn"), "--end-turn")
    assert code == 0, env
    code, env = run("game", "status", "van3", "--save-dir", str(game_dir.parent))
    assert code == 0, env
    n = env["data"]["nations"][0]
    assert n["fresh"] and n["ended"] and env["data"]["all_humans_ended"] is True
    code, env = run("game", "status", "nope", "--save-dir", str(game_dir.parent))
    assert code == 4 and env["error"]["code"] == "NO_GAME_DIR"


def test_is_fresh_rules():
    trn = {"turn": 21, "turnkey": 5, "gamenbr": 9}
    assert is_fresh(trn, {"file_type": 0, "turn": 21, "turnkey": 5, "gamenbr": 9})
    assert not is_fresh(trn, {"file_type": 0, "turn": 20, "turnkey": 5, "gamenbr": 9})
    assert not is_fresh(trn, {"file_type": 0, "turn": 21, "turnkey": 6, "gamenbr": 9})
    assert not is_fresh(trn, {"file_type": 1, "turn": 21, "turnkey": 5, "gamenbr": 9})
    assert not is_fresh(None, None) and read_header(FIXTURES / "nonexistent") is None


@pytest.mark.skipif(not (LOGS / "host_e14_excerpt.txt").exists(), reason="log fixture missing")
def test_parse_host_log_e14():
    r = parse_host_log((LOGS / "host_e14_excerpt.txt").read_text(encoding="utf-8", errors="replace"))
    assert r.ok and r.hosted and r.turn_after == 22
    assert r.new_turn_files == {67: 22, 56: 22} or set(r.new_turn_files.values()) == {22}
    assert r.rejected_orders[0]["who"].startswith("Peitevins") and r.rejected_orders[0]["order"] == 1 and r.rejected_orders[0]["lnr"] == 40
    assert r.stale_nations == [56] and r.stale_names == ["Pythium"]
    assert r.cheat_warnings[0]["who"] == "Ind" and r.cheat_warnings[0]["gold"] == 300
    assert len(r.events) == 6 and r.events[0]["province"] == 16
    assert not parse_host_log("").hosted


def test_parse_host_log_illegal_recruits_and_offmap_commander():
    """cc20 (RE_LOG E21): the host names the recruits it throws out of a queue, and a commander that is not in
    any province (an imprisoned pretender, lnr -7) has its order rejected like any other."""
    log = ("*** Freak Rider the Freak Lord has an invalid host_order 4 (lnr -7, myland 0, myfort 0, lab 0, sneaking 0)\n"
           "illegal com: Servant of the Oracles in que 13 (liberal 0, p 102)\n"
           "illegal unit: Baculite in que 34 (liberal 1, p 56)\n"
           "Hosting turn 12 -> 13\n")
    r = parse_host_log(log)
    assert r.hosted and r.turn_after == 13
    assert [(x["who"], x["order"], x["lnr"]) for x in r.rejected_orders] == [("Freak Rider the Freak Lord", 4, -7)]
    assert r.illegal_recruits == [
        {"what": "commander", "name": "Servant of the Oracles", "province": 13, "liberal": 0, "nation": 102},
        {"what": "troop", "name": "Baculite", "province": 34, "liberal": 1, "nation": 56}]


def test_status_fixture_game_with_ftherlnd():
    g = FIXTURES / "games" / "van3_t06"
    st = game_status(g)
    assert st["ftherlnd"] == {"exists": True, "turn": 6} and st["turn"] == 6
    files = {n["file"]: n for n in st["nations"]}
    assert set(files) == {"mid_ind", "mid_pythium"}
    assert files["mid_ind"]["turn"] == 6 and files["mid_ind"]["controller"] == "human"
