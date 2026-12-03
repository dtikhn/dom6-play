"""Multi-turn moves (RE_LOG E40): the writer against the GUI's file (ea_diff_game t24), the host's own
continuation (t25), the route the CLI picks, and the batch forms of `order move` and `order recruit`."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from dom_adapter.cli.write import _state_of
from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.knowledge.routes import plan, waypoint_flag
from dom_adapter.fileformat.twoh import synthesize_2h
from dom_adapter.model.game import load_game, load_orders
from dom_adapter.orders import ledger
from dom_adapter.orders.apply import apply_orders
from dom_adapter.orders.select import SelectError, resolve
from dom_adapter.orders.validate import validate_all
from dom_adapter.report.views import order_text

from .conftest import FIXTURES

EA = FIXTURES / "snaps" / "ea_t24"
MUSP = "early_muspelheim"
CHTOGUL, BRYNHILD, GUDRUN, HILDUR, HRUGNER = 39, 93, 50, 55, 44   # army in 5; alone in 3; alone in 5 (two); scout in 27
pytestmark = pytest.mark.skipif(not EA.exists(), reason="snapshot fixtures missing")


def _load():
    trn = EA / f"{MUSP}.trn"
    gs = load_game(trn)
    fresh = synthesize_2h(trn.read_bytes())
    return gs, fresh, _state_of(fresh, trn.with_suffix(".2h"))


def test_writer_matches_gui():
    """The GUI wrote Chtogul 5 -> 23 as (2, 23, 0) and Brynhild 3 -> 4 as (8, 4, 0): 8 is two provinces from 3."""
    gs, fresh, od = _load()
    orders = [{"kind": "move", "cnr": CHTOGUL, "province": 23}, {"kind": "move", "cnr": BRYNHILD, "province": 4, "via": 8}]
    res = validate_all(orders, gs, od=od)
    assert not [p for _, ps in res for p in ps if p.is_error]
    assert orders[0]["via"] == 2                                    # filled in: the neighbour on the shortest way
    assert {p.code for p in res[0][1]} == {"MOVE_MULTI_TURN"} and res[0][1][0].data["rest"] == [7, 11, 23]
    assert {p.code for p in res[1][1]} == {"NOT_ADJACENT", "MOVE_MULTI_TURN"}
    out, _, _ = apply_orders(fresh, orders, gs)
    ours, gui = _state_of(out, EA / "x.2h"), load_orders(EA / "t24_musp_multi.2h")
    for cnr, params in ((CHTOGUL, (1, 2, 23, 0)), (BRYNHILD, (1, 8, 4, 0))):
        rec = ours.commander_record(cnr)
        assert tuple(rec.get(k) for k in ("order", "parameter", "param2", "param3")) == params
        drop = lambda r: {k: v for k, v in r.fields().items() if k != "nonce"}     # the GUI's change counter
        assert drop(rec) == drop(gui.commander_record(cnr))


def test_host_continues():
    """After hosting, the turn file carries the next stop the host chose: 7, which the order file never named."""
    gs = load_game(EA / "hosted_t25_muspelheim.trn")
    by = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    assert by[CHTOGUL]["unit"]["location"] == 2
    assert by[CHTOGUL]["order"] == {"code": 1, "name": "move", "parameter": 7, "param2": 23, "param3": 0}
    assert order_text(by[CHTOGUL]) == "move>7>>23"
    assert by[BRYNHILD]["unit"]["location"] == 8 and order_text(by[BRYNHILD]) == "move>4"


def test_route_and_flag():
    gs, _, od = _load()
    ctx = Context(gs, od)
    assert plan(ctx, CHTOGUL, 5, 23).path == [5, 2, 7, 11, 23]
    assert plan(ctx, CHTOGUL, 5, 2).path == [5, 2]
    m = gs.map
    assert waypoint_flag(m, 5, 2, 7) == 1            # start -> stop -> end, province by province (van3 t07_03)
    assert waypoint_flag(m, 5, 2, 23) == 0 and waypoint_flag(m, 3, 8, 4) == 0
    # a neighbour, an explicit stop and --direct are left as given
    for o in ({"kind": "move", "cnr": CHTOGUL, "province": 2}, {"kind": "move", "cnr": CHTOGUL, "province": 23, "via": 13},
              {"kind": "move", "cnr": BRYNHILD, "province": 8, "direct": True}):
        assert resolve(dict(o), gs, od) == o
    f = {x.code: x for x in check_order({"kind": "move", "cnr": BRYNHILD, "province": 8, "direct": True}, Context(gs, od))}
    assert set(f) == {"NOT_ADJACENT"} and not f["NOT_ADJACENT"].is_error
    # the scout in 27: the only way to 43 that crosses no river leads through the sea province 40
    with pytest.raises(SelectError) as e:
        resolve({"kind": "sneak", "cnr": HRUGNER, "province": 43}, gs, od)
    assert e.value.code == "NO_ROUTE"


# ---- CLI ------------------------------------------------------------------
@pytest.fixture
def game_dir(tmp_path):
    g = tmp_path / "ea_diff_game"
    g.mkdir()
    for f in EA.iterdir():
        if f.suffix == ".map" or f.name == f"{MUSP}.trn":
            shutil.copy(f, g / f.name)
    return g


def run(game_dir, group, *args):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", group, "--trn", str(game_dir / f"{MUSP}.trn"), *args],
                         capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout) if out.stdout.strip() else None


def test_cli_move_far_and_several(game_dir):
    trn = game_dir / f"{MUSP}.trn"
    code, env = run(game_dir, "order", "move", str(CHTOGUL), "23")
    assert code == 0, env
    assert env["data"]["order"] == {"kind": "move", "cnr": CHTOGUL, "province": 23, "via": 2}
    assert [w["code"] for w in env["warnings"]] == ["MOVE_MULTI_TURN"]
    code, env = run(game_dir, "order", "move", str(GUDRUN), str(HILDUR), "--to", "23")
    assert code == 0 and env["data"]["added"] == 2, env
    led = ledger.load(trn)["orders"]
    assert [(o["cnr"], o["province"], o.get("via")) for o in led] == [(CHTOGUL, 23, 2), (GUDRUN, 23, 2), (HILDUR, 23, 2)]
    code, env = run(game_dir, "write", "--init")
    assert code == 0, env
    od = load_orders(game_dir / f"{MUSP}.2h")
    for cnr in (CHTOGUL, GUDRUN, HILDUR):
        rec = od.commander_record(cnr)
        assert (rec.get("order"), rec.get("parameter"), rec.get("param2"), rec.get("param3")) == (1, 2, 23, 0)


def test_cli_move_usage_and_all_or_none(game_dir):
    trn = game_dir / f"{MUSP}.trn"
    code, env = run(game_dir, "order", "move", str(GUDRUN), str(HILDUR), "23")           # three numbers, no --to
    assert code == 2 and env["error"]["code"] == "USAGE"
    code, env = run(game_dir, "order", "move", str(GUDRUN), "9999", "--to", "2")         # no such commander
    assert code == 3
    assert ledger.load(trn)["orders"] == []
    code, env = run(game_dir, "order", "move", str(BRYNHILD), "8", "--direct")            # a plain move, two provinces
    assert code == 0 and "via" not in env["data"]["order"], env
    assert [w["code"] for w in env["warnings"]] == ["NOT_ADJACENT"]


def test_cli_recruit_also(game_dir):
    trn = game_dir / f"{MUSP}.trn"
    gs = load_game(trn)
    forts = [p["id"] for p in gs.provinces() if p["owner"]["id"] == gs.nation and p.get("fort_type") and p["id"] != 3][:2]     # 3 is the capital
    assert len(forts) == 2
    ok = []
    for p in forts:
        code, env = run(game_dir, "show", "recruitable", str(p))
        assert env["data"]["columns"][:4] == ["id", "name", "cmdr", "gold"]
        ok.append({r["id"] for r in _rows(env) if r["status"] == "ok" and not r["cmdr"]})
    unit = min(ok[0] & ok[1])
    code, env = run(game_dir, "order", "recruit", str(forts[0]), str(unit), "--count", "2", "--also", str(forts[1]))
    assert code == 0 and env["data"]["added"] == 2, env
    assert [(o["province"], o["unit"], o["count"]) for o in ledger.load(trn)["orders"]] == [(p, unit, 2) for p in forts]
    # all or none: a province that is not ours records nothing
    code, env = run(game_dir, "order", "recruit", str(forts[0]), str(unit), "--also", "16")
    assert code == 3 and len(ledger.load(trn)["orders"]) == 2


def _rows(env) -> list[dict]:
    d = env["data"]
    return [dict(zip(d["columns"], r)) for r in d["rows"]]
