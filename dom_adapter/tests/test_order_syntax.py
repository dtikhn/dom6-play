"""List syntax and the replies of the order commands (plan 17 of dom_agent: A12, A13, A18).

foxgame: seats mixed commas and spaces in commander lists and got errors that pointed elsewhere; replaced orders
showed only in `data.replaced`; a JSON list `cnr` crashed the rules; `orders list`/`remove` printed the whole ledger.
"""
from __future__ import annotations

import json
import shutil

import pytest

from dom_adapter.cli.main import main
from dom_adapter.orders import ledger

from .conftest import FIXTURES

T21 = FIXTURES / "snaps" / "t21"
pytestmark = pytest.mark.skipif(not T21.exists(), reason="snapshot fixtures missing")


@pytest.fixture
def trn(tmp_path):
    g = tmp_path / "van3"
    g.mkdir()
    shutil.copy(T21 / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(T21 / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in T21.glob("*.map"):
        shutil.copy(m, g / m.name)
    return g / "mid_ind.trn"


def _run(capsys, *argv):
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def order(capsys, trn, *argv):
    return _run(capsys, "order", "--trn", str(trn), *argv)


def orders(capsys, trn, *argv):
    return _run(capsys, "orders", "--trn", str(trn), *argv)


def apply_json(capsys, trn, tmp_path, items):
    f = tmp_path / "batch.json"
    f.write_text(json.dumps(items), encoding="utf-8")
    return orders(capsys, trn, "apply", str(f))


def pending(trn):
    return [{k: v for k, v in o.items() if k != "created"} for o in ledger.load(trn)["orders"]]


# ---- A12: commas and spaces -------------------------------------------------------------------------------------
def test_placement_commanders_before_the_position_word(trn, capsys):
    # foxgame: `placement 154 246 back` read 246 as the depth and "back" as the flank
    code, env = order(capsys, trn, "placement", "101", "213", "back")
    assert code == 0, env
    assert pending(trn) == [{"kind": "placement", "cnr": 101, "x": -10, "y": 0}, {"kind": "placement", "cnr": 213, "x": -10, "y": 0}]
    code, env = order(capsys, trn, "placement", "101,213", "front", "left")
    assert code == 0 and [(o["x"], o["y"]) for o in pending(trn)] == [(10, -9), (10, -9)]
    code, env = order(capsys, trn, "placement", "101", "rear", "right")          # rear = back
    assert code == 0 and env["data"]["order"] == {"kind": "placement", "cnr": 101, "x": -10, "y": 9}


def test_placement_raw_offsets_and_wrong_way_errors(trn, capsys):
    code, env = order(capsys, trn, "placement", "101", "-12", "0")              # raw offsets still work
    assert code == 0 and env["data"]["order"] == {"kind": "placement", "cnr": 101, "x": -12, "y": 0}
    code, env = order(capsys, trn, "placement", "101", "5", "left")
    assert code == 0 and env["data"]["order"] == {"kind": "placement", "cnr": 101, "x": 5, "y": -9}
    code, env = order(capsys, trn, "placement", "101", "246")                   # a second commander, no position
    assert code == 2 and env["error"]["code"] == "USAGE" and "placement 101 246 back" in env["error"]["message"]
    code, env = order(capsys, trn, "placement", "101", "left")
    assert code == 2 and env["error"]["code"] == "USAGE" and "flank" in env["error"]["message"]
    code, env = order(capsys, trn, "placement", "101", "middle", "back")
    assert code == 2 and env["error"]["code"] == "BAD_POSITION" and "is a position" in env["error"]["hint"]


def test_script_slots_with_commas_or_spaces(trn, capsys):
    code, env = order(capsys, trn, "script", "202", "hold,attack", "--check")
    assert env["data"]["order"]["slots"] == ["hold", "attack"]
    code, env = order(capsys, trn, "script", "202", "hold", "attack", "--check")
    assert env["data"]["order"]["slots"] == ["hold", "attack"]
    code, env = order(capsys, trn, "script", "72,101", "--default", "cast_spells")
    assert code == 0 and [o["cnr"] for o in pending(trn)] == [72, 101]
    code, env = order(capsys, trn, "script", "72,", "101", "--default", "attack")   # a space after the comma
    assert code == 0 and [(o["cnr"], o["own_order"]) for o in pending(trn)] == [(72, "attack"), (101, "attack")]


def test_script_slot_that_is_a_commander_says_how_to_give_several(trn, capsys):
    # foxgame: `script 303 312` gave "Contact Jorogumo is not among your known spells" for a seat that meant two
    # commanders; 213 here is a commander and spell 213 (Halt) is not known
    code, env = order(capsys, trn, "script", "72", "213")
    assert code == 3 and env["error"]["code"] == "SPELL_NOT_KNOWN"
    assert "213 is also one of your commanders" in env["error"]["hint"] and "72,213" in env["error"]["hint"]


def test_move_simple_orders_gems_and_setup_take_comma_lists(trn, capsys):
    code, env = order(capsys, trn, "move", "72,101", "33", "--check")
    assert [o["order"] for o in env["data"]["orders"]] == [{"kind": "move", "cnr": 72, "province": 33},
                                                          {"kind": "move", "cnr": 101, "province": 33}]
    code, env = order(capsys, trn, "move", "72", "101", "33")                   # spaces need --to
    assert code == 2 and env["error"]["code"] == "USAGE" and "--to" in env["error"]["message"]
    code, env = order(capsys, trn, "move", "72,101", "--to", "33", "--check")
    assert len(env["data"]["orders"]) == 2
    code, env = order(capsys, trn, "patrol", "72,101", "213", "--check")
    assert [o["order"]["cnr"] for o in env["data"]["orders"]] == [72, 101, 213]
    code, env = order(capsys, trn, "gems", "72", "101", "fire", "2", "--check")
    assert [o["order"] for o in env["data"]["orders"]] == [{"kind": "gems", "cnr": c, "path": "fire", "amount": 2}
                                                          for c in (72, 101)]
    code, env = order(capsys, trn, "gems", "72,101", "fire", "-1", "--check")
    assert [o["order"]["amount"] for o in env["data"]["orders"]] == [-1, -1]
    code, env = order(capsys, trn, "gems", "72", "fire")
    assert code == 2 and env["error"]["code"] == "USAGE"
    code, env = order(capsys, trn, "setup", "101", "213", "--like", "72", "--check")
    assert {o["order"]["cnr"] for o in env["data"]["orders"]} == {101, 213}


def test_research_queue_takes_commas(trn, capsys):
    code, env = order(capsys, trn, "research_queue", "conjuration,evocation", "alteration")
    assert code == 0 and env["data"]["order"]["schools"] == ["conjuration", "evocation", "alteration"]


# ---- A12: JSON orders -------------------------------------------------------------------------------------------
def test_json_list_cnr_is_one_order_per_commander(trn, capsys, tmp_path):
    # foxgame: {"kind": "placement", "cnr": [41, 58], ...} crashed with "unhashable type: 'list'"
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "placement", "cnr": [101, 213], "position": "back"},
                                                   {"kind": "patrol", "cnr": "72,117"}])
    assert code == 0, env
    assert [(o["kind"], o["cnr"]) for o in pending(trn)] == [("placement", 101), ("placement", 213), ("patrol", 72),
                                                             ("patrol", 117)]


def test_json_wrong_types_are_errors_not_tracebacks(trn, capsys, tmp_path):
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "research", "cnr": [72, "x"]}])
    assert code == 3 and env["error"]["code"] == "BAD_CNR"
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "pd", "province": [47, 53], "levels": 1}])
    assert code == 3 and env["error"]["code"] == "BAD_PARAM"
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "move", "cnr": 213, "province": "abc"}])
    assert code == 3 and env["error"]["code"] == "BAD_PARAM"
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "move", "cnr": "213", "province": "33"}])
    assert code == 0 and pending(trn) == [{"kind": "move", "cnr": 213, "province": 33}]


def test_json_script_slots_as_numeric_strings(trn, capsys, tmp_path):
    # foxgame: "938" gave BAD_SCRIPT "unknown script action '938'"
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "script", "cnr": 202, "slots": ["hold", "-5"]},
                                                   {"kind": "script", "cnr": 72, "slots": "hold,attack"}])
    assert code == 0, env
    assert [o["slots"] for o in pending(trn)] == [["hold", -5], ["hold", "attack"]]


def test_engine_turns_a_rule_type_error_into_bad_order():
    from dom_adapter.constraints import REGISTRY, check_order
    from dom_adapter.constraints.registry import GROUP_STATE, rule
    saved = dict(REGISTRY)
    try:
        REGISTRY.clear()

        @rule("test_kind", "X", group=GROUP_STATE)
        def boom(order, ctx):
            return {order["cnr"]: 1}            # unhashable list: TypeError

        class Ctx:
            allow_unconfirmed = False
        out = check_order({"kind": "test_kind", "cnr": [1, 2]}, Ctx())
        assert [f.code for f in out] == ["BAD_ORDER"] and out[0].is_error and "unhashable" in out[0].message
    finally:
        REGISTRY.clear()
        REGISTRY.update(saved)


# ---- A13: replaced orders ---------------------------------------------------------------------------------------
def test_replaced_order_warns_and_is_always_a_list(trn, capsys, tmp_path):
    code, env = order(capsys, trn, "patrol", "213")
    assert code == 0 and env["data"]["replaced"] == []
    code, env = order(capsys, trn, "move", "213", "33")
    assert code == 0 and env["data"]["replaced"] == [{"kind": "patrol", "cnr": 213}]
    (w,) = [w for w in env["warnings"] if w["code"] == "ORDER_REPLACED"]
    assert w["severity"] == "warning"
    assert w["message"].startswith("commander 213's earlier order patrol is replaced by move to 33")
    code, env = apply_json(capsys, trn, tmp_path, [{"kind": "defend", "cnr": 213}, {"kind": "patrol", "cnr": 72},
                                                   {"kind": "defend", "cnr": 72}])
    assert code == 0
    assert env["data"]["replaced"] == [{"kind": "move", "cnr": 213, "province": 33}, {"kind": "patrol", "cnr": 72}]
    msgs = [w["message"] for w in env["warnings"] if w["code"] == "ORDER_REPLACED"]
    assert len(msgs) == 2 and msgs[0].startswith("order 0: commander 213's earlier order move to 33 is replaced by defend")
    assert "given earlier in this list" in msgs[1]
    assert env["data"]["indices"] == [0, 1] and env["data"]["pending"] == 2


# ---- A18 --------------------------------------------------------------------------------------------------------
def test_gems_reply_says_add_and_replace(trn, capsys):
    code, env = order(capsys, trn, "gems", "72", "fire", "2")
    d = env["data"]
    assert code == 0 and d["carried_at_turn_start"] == 0 and d["carries_after"] == 2 and "replaces this one" in d["note"]
    code, env = order(capsys, trn, "gems", "72", "fire", "3")
    assert env["data"]["carries_after"] == 3 and env["data"]["replaced"][0]["amount"] == 2
    assert [w["code"] for w in env["warnings"]] == ["ORDER_REPLACED"]


def test_recruit_also_queues_what_the_gold_allows(trn, capsys):
    code, env = order(capsys, trn, "gift", "54", "--gold", "600")          # 76 gold left
    assert code == 0, env
    code, env = order(capsys, trn, "recruit", "47", "31", "--count", "5", "--also", "32:10")
    assert code == 0, env
    assert [(o["province"], o["count"]) for o in pending(trn) if o["kind"] == "recruit"] == [(47, 5)]
    (w,) = [w for w in env["warnings"] if w["code"] == "RECRUIT_LEFT_OUT"]
    assert w["province"] == 32 and w["count"] == 10
    code, env = order(capsys, trn, "recruit", "47", "31", "--count", "50", "--also", "32:20")   # nothing fits
    assert code == 3 and env["error"]["code"] == "NOT_ENOUGH_GOLD"


def test_orders_list_brief_and_remove_reply(trn, capsys):
    for argv in (("move", "213", "33"), ("gems", "72", "fire", "2"), ("research_queue", "conjuration")):
        assert order(capsys, trn, *argv)[0] == 0
    code, env = orders(capsys, trn, "list", "--brief")
    assert env["data"]["orders"] == ["0: move cnr=213 to 33", "1: gems cnr=72 2 fire", "2: research_queue conjuration"]
    assert env["data"]["count"] == 3
    code, env = orders(capsys, trn, "remove", "0")
    assert code == 0 and env["data"] == {"removed": {"index": 0, "order": {"kind": "move", "cnr": 213, "province": 33}},
                                         "pending": 2}


def test_static_name_lookups(capsys):
    code, env = _run(capsys, "static", "site", "Throne", "of", "Night")
    assert code == 0 and env["data"]["name"] == "The Throne of Night"
    code, env = _run(capsys, "static", "site", "throne", "of", "nite")
    assert code == 3 and "1334 The Throne of Night" in env["error"]["hint"] and env["error"]["hint"].count(",") <= 4
    code, env = _run(capsys, "static", "items", "--gives", "ritual_range_bonus")
    assert code == 2 and env["error"]["code"] == "NO_SUCH_ABILITY" and "range" in env["error"]["hint"]
    code, env = _run(capsys, "static", "items", "--gives", "WaterBreathing")
    assert code == 0 and env["data"]["total"] > 0


def test_write_help_hides_rebase_under_the_harness(monkeypatch):
    from dom_adapter.cli.main import build_parser

    def write_help():
        p = build_parser()
        sub = next(a for a in p._actions if a.__class__.__name__ == "_SubParsersAction")
        return sub.choices["write"].format_help()
    monkeypatch.delenv("DOM_HARNESS", raising=False)
    assert "--rebase" in write_help()
    monkeypatch.setenv("DOM_HARNESS", "1")
    assert "--rebase" not in write_help()
