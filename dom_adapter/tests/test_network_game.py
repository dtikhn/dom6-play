"""Order files for a game on a remote server (plan 18, A1.2): the installation's serial, whole-file writes.

In a network game the turn file carries the server's serial (103 in both fixtures), the game's own order file the
installation's (100000). A first order file the CLI builds must not invent one; a local game is not touched."""
from __future__ import annotations

import json
import shutil

import pytest

from dom_adapter.binio.cursor import Reader
from dom_adapter.cli.main import main
from dom_adapter.fileformat.header import install_serial, is_network_game, parse_header

from .conftest import FIXTURES

NET = FIXTURES / "games" / "LADEr"
LOCAL = FIXTURES / "snaps" / "t21"
pytestmark = pytest.mark.skipif(not NET.exists() or not LOCAL.exists(), reason="fixtures missing")


def _head(path):
    return parse_header(Reader(path.read_bytes()))


def _with_serial(path, serial):
    """The file with another header serial, as another installation's game would have written it."""
    from dom_adapter.fileformat.document import parse_document
    doc = parse_document(path.read_bytes())
    doc.header.set("serial", serial)
    return doc.serialize(recompute_checksum=True)


@pytest.fixture
def net(tmp_path, monkeypatch):
    monkeypatch.delenv("DOM6_SERIAL", raising=False)
    g = tmp_path / "LADEr"
    g.mkdir()
    for f in NET.iterdir():
        if f.suffix != ".2h":
            shutil.copy(f, g / f.name)
    return g


def _run(capsys, *argv):
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out.strip().splitlines()[-1])


def test_fixture_is_a_network_game():
    assert is_network_game(_head(NET / "modnat_202.trn")) and not is_network_game(_head(LOCAL / "mid_ind.trn"))
    assert _head(NET / "modnat_202.trn").get("serial") == 103 and _head(NET / "modnat_202.2h").get("serial") == 100000


def test_first_file_needs_the_install_serial(net, capsys, monkeypatch):
    trn = str(net / "modnat_202.trn")
    code, env = _run(capsys, "init", "--trn", trn)
    assert code == 4 and env["error"]["code"] == "SERIAL_UNKNOWN" and not (net / "modnat_202.2h").exists()
    code, env = _run(capsys, "init", "--trn", trn, "--serial", "100000")
    assert code == 0 and _head(net / "modnat_202.2h").get("serial") == 100000
    # from then on the nation's own file supplies it
    code, env = _run(capsys, "init", "--trn", trn, "--force")
    assert code == 0 and _head(net / "modnat_202.2h").get("serial") == 100000


def test_serial_from_the_environment_or_the_pretender_folder(net, capsys, monkeypatch, tmp_path):
    trn = str(net / "modnat_202.trn")
    monkeypatch.setenv("DOM6_SERIAL", "100000")
    assert _run(capsys, "init", "--trn", trn)[0] == 0 and _head(net / "modnat_202.2h").get("serial") == 100000
    monkeypatch.delenv("DOM6_SERIAL")
    (net / "modnat_202.2h").unlink()
    lords = tmp_path / "newlords"
    lords.mkdir()
    shutil.copy(NET / "modnat_202.2h", lords / "cli_built.2h")       # the fixtures and templates carry the dummy
    assert install_serial(tmp_path)[0] is None                         # ... which is nobody's installation
    (lords / "some_god.2h").write_bytes(_with_serial(NET / "modnat_202.2h", 123456))    # any file the game wrote
    assert install_serial(tmp_path) == (123456, f"pretender files in {lords}")
    assert _run(capsys, "init", "--trn", trn)[0] == 0 and _head(net / "modnat_202.2h").get("serial") == 123456


def test_the_games_own_file_is_kept(net, capsys):
    """With the order file the game wrote in place, nothing is asked: `write` keeps its serial."""
    shutil.copy(NET / "modnat_202.2h", net / "modnat_202.2h")
    code, env = _run(capsys, "write", "--trn", str(net / "modnat_202.trn"))
    assert code == 0, env
    assert _head(net / "modnat_202.2h").get("serial") == 100000
    assert not list(net.glob("*.tmp"))


def test_local_game_is_unchanged(tmp_path, capsys, monkeypatch):
    """A local game takes the old branch: per-nation serial for a first file, no question about the installation."""
    monkeypatch.delenv("DOM6_SERIAL", raising=False)
    g = tmp_path / "van3"
    g.mkdir()
    shutil.copy(LOCAL / "mid_ind.trn", g / "mid_ind.trn")
    code, env = _run(capsys, "init", "--trn", str(g / "mid_ind.trn"))
    assert code == 0
    trn_serial = _head(g / "mid_ind.trn").get("serial")
    assert _head(g / "mid_ind.2h").get("serial") == trn_serial + 67
    monkeypatch.setenv("DOM6_SERIAL", "5")            # the variable matters to network games only
    assert _run(capsys, "init", "--trn", str(g / "mid_ind.trn"), "--force")[0] == 0
    assert _head(g / "mid_ind.2h").get("serial") == trn_serial + 67


def test_cut_turn_file_is_reported_as_incomplete(tmp_path, capsys):
    """A turn file still being written (or a broken download) has its own error, so a caller can wait and retry."""
    g = tmp_path / "van3"
    g.mkdir()
    whole = (LOCAL / "mid_ind.trn").read_bytes()
    (g / "mid_ind.trn").write_bytes(whole[: len(whole) // 2])
    code, env = _run(capsys, "show", "--trn", str(g / "mid_ind.trn"), "summary")
    assert code == 6 and env["error"]["code"] == "TRN_INCOMPLETE"
    (g / "mid_ind.trn").write_bytes(whole)
    assert _run(capsys, "show", "--trn", str(g / "mid_ind.trn"), "summary")[0] == 0
