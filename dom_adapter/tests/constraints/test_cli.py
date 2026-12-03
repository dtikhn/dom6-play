"""CLI surface of the constraints: --check, --strict, error details, `dom rules`."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from .conftest_paths import SNAPS

T21 = SNAPS / "t21"


@pytest.fixture
def game_dir(tmp_path):
    g = tmp_path / "van3"
    g.mkdir()
    shutil.copy(T21 / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(T21 / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in T21.glob("*.map"):
        shutil.copy(m, g / m.name)
    return g


def run(*args, game_dir=None):
    argv = [sys.executable, "-m", "dom_adapter.cli.main", *args]
    out = subprocess.run(argv, capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout) if out.stdout.strip() else None


@pytest.mark.skipif(not T21.exists(), reason="snapshot fixtures missing")
def test_check_records_nothing(game_dir):
    trn = str(game_dir / "mid_ind.trn")
    code, env = run("order", "--trn", trn, "--check", "recruit", "47", "31", "--count", "200")
    assert code == 3 and env["ok"] and env["command"] == "order.check"
    assert env["data"]["ok"] is False
    codes = {f["code"]: f for f in env["data"]["findings"]}
    assert codes["NOT_ENOUGH_GOLD"]["severity"] == "error" and codes["NOT_ENOUGH_GOLD"]["evidence"] == "confirmed"
    assert codes["NOT_ENOUGH_GOLD"]["data"]["total"] == 1400
    assert not (game_dir / "mid_ind.orders.json").exists()
    code, env = run("order", "--trn", trn, "--check", "patrol", "213")
    assert code == 0 and env["data"]["ok"] and env["data"]["findings"] == []
    assert not (game_dir / "mid_ind.orders.json").exists()


@pytest.mark.skipif(not T21.exists(), reason="snapshot fixtures missing")
def test_error_details_and_warning_shape(game_dir):
    trn = str(game_dir / "mid_ind.trn")
    code, env = run("order", "--trn", trn, "recruit", "47", "12", "--count", "200")   # Gladiator: not on its population's list (E33)
    assert code == 3 and env["error"]["code"] == "NOT_ENOUGH_GOLD"
    assert any(d["code"] == "RECRUIT_NOT_HERE" for d in env["error"]["details"])
    code, env = run("order", "--trn", trn, "recruit", "47", "12", "--count", "2")
    assert code == 0, env
    w = env["warnings"]
    assert w and all({"code", "message", "hint", "severity", "evidence", "rule"} <= set(x) for x in w)
    code, env = run("validate", "--trn", trn)
    assert code == 0 and env["data"]["orders"][0]["problems"][0]["rule"] == "recruit.location"


@pytest.mark.skipif(not T21.exists(), reason="snapshot fixtures missing")
def test_orders_apply_check(game_dir):
    trn = str(game_dir / "mid_ind.trn")
    f = game_dir / "batch.json"
    f.write_text(json.dumps({"orders": [{"kind": "patrol", "cnr": 213}, {"kind": "move", "cnr": 999999, "province": 1}]}), encoding="utf-8")
    code, env = run("orders", "--trn", trn, "--check", "apply", str(f))
    assert code == 3 and env["command"] == "orders.check" and env["data"]["ok"] is False
    assert env["data"]["orders"][1]["findings"][0]["code"] == "NOT_OWN_COMMANDER"
    assert not (game_dir / "mid_ind.orders.json").exists()


def test_rules_catalogue():
    code, env = run("rules")
    assert code == 0 and env["data"]["rules"]
    codes = {c for r in env["data"]["rules"] for c in r["codes"]}
    assert {"NOT_ENOUGH_GOLD", "NOT_ADJACENT", "NOT_SAME_PROVINCE", "UNKNOWN_ORDER"} <= codes
    code, env = run("rules", "--kind", "recruit")
    assert all("*" in r["kinds"] or "recruit" in r["kinds"] for r in env["data"]["rules"])
    code, env = run("rules", "--code", "NOT_ADJACENT")
    assert [r["name"] for r in env["data"]["rules"]] == ["movement.adjacent"]


@pytest.mark.skipif(not T21.exists(), reason="snapshot fixtures missing")
def test_show_connections_and_move_through_one(game_dir):
    trn = str(game_dir / "mid_ind.trn")
    code, env = run("show", "--trn", trn, "connections")
    assert code == 0 and env["command"] == "show.connections"
    assert [p["name"] for p in env["data"]["planes"]] == ["Pantokrator's Realm", "The Realm Beneath", "The Void"]
    (c,) = env["data"]["connections"]
    assert (c["from"]["id"], c["from"]["plane"], c["to"]["id"], c["to"]["plane"]) == (35, "Pantokrator's Realm", 93, "The Realm Beneath")
    code, env = run("order", "--trn", trn, "--check", "move", "101", "93")
    assert code == 0 and env["data"]["ok"] and env["data"]["findings"] == []
