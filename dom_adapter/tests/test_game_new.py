"""`dom game new` argument checks: nothing touches the save directory until every input is valid, and a leftover
empty folder does not crash a retry. The exe is never run (game_running / run_game_full are stubbed)."""
from __future__ import annotations

import json

import pytest

from dom_adapter.cli.main import main
from dom_adapter.oracle import game_exe


@pytest.fixture
def fake_exe(monkeypatch):
    calls = []

    def run(flags, save, timeout, debug):
        calls.append(flags)
        gdir = save / flags[-1]
        (gdir / "ftherlnd").write_bytes(b"")
        (gdir / "mid_ind.trn").write_bytes(b"")
        return "", "", 0

    monkeypatch.setattr(game_exe, "game_running", lambda: False)
    monkeypatch.setattr(game_exe, "run_game_full", run)
    return calls


def _err(capsys):
    return json.loads(capsys.readouterr().out)["error"]["code"]


def test_missing_pretender_leaves_no_folder(tmp_path, capsys, fake_exe):
    assert main(["game", "new", "g1", "--save-dir", str(tmp_path), "--pretender", "nope.2h"]) == 4
    assert _err(capsys) == "FILE_NOT_FOUND"
    assert not (tmp_path / "g1").exists() and not fake_exe


def test_bad_ai_level_leaves_no_folder(tmp_path, capsys, fake_exe):
    assert main(["game", "new", "g1", "--save-dir", str(tmp_path), "--ai", "5=godlike"]) == 2
    assert _err(capsys) == "BAD_AI_LEVEL" and not (tmp_path / "g1").exists()


def test_empty_leftover_folder_and_newlords_lookup(tmp_path, capsys, fake_exe):
    (tmp_path / "g1").mkdir()                                   # what the old code left behind
    (tmp_path / "newlords").mkdir()
    (tmp_path / "newlords" / "mid_ind_0.2h").write_bytes(b"x")
    assert main(["game", "new", "g1", "--save-dir", str(tmp_path), "--pretender", "mid_ind_0.2h", "--ai", "7"]) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert d["pretenders"] == ["mid_ind.2h"] and (tmp_path / "g1" / "mid_ind.2h").read_bytes() == b"x"
    assert fake_exe[0][-2:] == ["--newgame", "g1"] and "--normai" in fake_exe[0]


def test_mod_nation_pretenders_keep_their_id(tmp_path, capsys, fake_exe):
    # Hellenika 2026-11-28: modnat_181.2h and modnat_226.2h were both copied in as modnat.2h, and the game ran without them
    (tmp_path / "newlords").mkdir()
    for n in ("modnat_229_0.2h", "modnat_181.2h", "modnat_226.2h"):
        (tmp_path / "newlords" / n).write_bytes(n.encode())
    argv = ["game", "new", "g1", "--save-dir", str(tmp_path)]
    for n in ("modnat_229_0.2h", "modnat_181.2h", "modnat_226.2h"):
        argv += ["--pretender", n]
    assert main(argv) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert d["pretenders"] == ["modnat_229.2h", "modnat_181.2h", "modnat_226.2h"]
    assert (tmp_path / "g1" / "modnat_226.2h").read_bytes() == b"modnat_226.2h"


def test_two_pretenders_for_one_nation_are_refused(tmp_path, capsys, fake_exe):
    (tmp_path / "newlords").mkdir()
    for n in ("mid_ind_0.2h", "mid_ind_1.2h"):
        (tmp_path / "newlords" / n).write_bytes(b"x")
    argv = ["game", "new", "g1", "--save-dir", str(tmp_path), "--pretender", "mid_ind_0.2h", "--pretender", "mid_ind_1.2h"]
    assert main(argv) == 2
    assert _err(capsys) == "DUPLICATE_PRETENDER" and not (tmp_path / "g1").exists() and not fake_exe
