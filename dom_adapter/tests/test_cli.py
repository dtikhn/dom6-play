import json
import subprocess
import sys

from .conftest import FIXTURES

TRN = FIXTURES / "games" / "van3_t06" / "mid_ind.trn"


def run(*args):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", *args], capture_output=True, text=True)
    return out.returncode, out.stdout


def test_summary_envelope():
    code, out = run("show", "--trn", str(TRN), "summary")
    assert code == 0
    env = json.loads(out)
    assert env["ok"] and env["schema_version"] == 1
    assert env["game"]["nation"]["id"] == 67 and env["game"]["turn"] == 6
    assert env["data"]["provinces_total"] == 106


def test_commanders_resolve_names():
    code, out = run("show", "--trn", str(TRN), "commanders")
    env = json.loads(out)
    cols = env["data"]["columns"]
    assert cols[:3] == ["cnr", "type", "name"]
    names = {r[cols.index("type")] for r in env["data"]["rows"]}
    assert "Bishop General" in names


def test_error_envelope():
    code, out = run("show", "--trn", str(TRN), "province", "99999")
    assert code == 3
    env = json.loads(out)
    assert not env["ok"] and env["error"]["code"] == "NO_SUCH_PROVINCE"
