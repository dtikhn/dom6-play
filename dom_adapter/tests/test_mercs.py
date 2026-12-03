"""Mercenary bids (E30): asking price, rules, ledger slots, the CLI from `show mercs` to `dom write`."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from dom_adapter.constraints.evidence import CONFIRMED, HYPOTHESIS
from dom_adapter.constraints.knowledge.prices import merc_ask
from dom_adapter.model.game import load_game, load_orders
from dom_adapter.orders import ledger

from .conftest import FIXTURES

EA = FIXTURES / "snaps" / "ea_t10"
NF = "early_muspelheim"
GUIFRE, DANTE = 0, 1
pytestmark = pytest.mark.skipif(not EA.exists(), reason="snapshot fixtures missing")


def test_merc_ask():
    assert (merc_ask(99, 34).amount, merc_ask(250, 34).amount) == (123, 312)      # Muspelheim, GUI-shown
    assert merc_ask(99, 34).evidence == CONFIRMED
    assert merc_ask(146, 67).amount == 146 and merc_ask(146, 67).evidence == CONFIRMED  # Ind: no surcharge
    q = merc_ask(250, 54)                                                             # Ashen Ermor +100
    assert q.amount == 500 and q.evidence == HYPOTHESIS


def test_same_slot_per_company():
    bid = {"kind": "merc_bid", "company": 1, "gold": 320, "province": 8}
    assert ledger.same_slot(bid, {"kind": "merc_cancel", "company": 1})
    assert ledger.same_slot(bid, {**bid, "gold": 400})
    assert not ledger.same_slot(bid, {**bid, "company": 0})


@pytest.fixture
def game_dir(tmp_path):
    """Muspelheim at t10 with a bid of 123 on Guifre's Swordsmen (province 23) in the order file, 458 gold."""
    g = tmp_path / "ea_diff_game"
    g.mkdir()
    shutil.copy(EA / f"{NF}.trn", g / f"{NF}.trn")
    shutil.copy(EA / "t10_02_1_merc_musp.2h", g / f"{NF}.2h")
    for m in EA.glob("*.map"):
        shutil.copy(m, g / m.name)
    return g


def run(game_dir, group, *args):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", group, "--trn", str(game_dir / f"{NF}.trn"), *args],
                         capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout) if out.stdout.strip() else None


def _kingdom(game_dir):
    t = load_orders(game_dir / f"{NF}.2h").treasury()
    return t["gold"], {b["slot"]: (b["bid"], b["province"]) for b in t["mercenary_bids"]}


def test_show_mercs(game_dir):
    code, env = run(game_dir, "show", "mercs")
    assert code == 0, env
    by = {m["index"]: m for m in env["data"]["companies"]}
    assert (by[GUIFRE]["price"], by[GUIFRE]["ask"]) == (99, 123)
    assert (by[DANTE]["price"], by[DANTE]["ask"]) == (250, 312)
    assert by[GUIFRE]["your_bid"] == {"gold": 123, "province": 23} and by[DANTE]["your_bid"] is None


def test_bid_write_cancel(game_dir):
    code, env = run(game_dir, "order", "merc", "--company", "dante", "--gold", "300", "--province", "8")
    assert code == 3 and env["error"]["code"] == "BID_BELOW_ASK"
    code, env = run(game_dir, "order", "merc", "--company", "dante", "--gold", "5000", "--province", "8")
    assert code == 3 and env["error"]["code"] == "NOT_ENOUGH_GOLD"
    code, env = run(game_dir, "order", "merc", "--company", "dante", "--gold", "320", "--province", "8")
    assert code == 0, env
    assert env["data"]["order"] == {"kind": "merc_bid", "company": DANTE, "gold": 320, "province": 8}
    code, env = run(game_dir, "write")
    assert code == 0, env
    assert _kingdom(game_dir) == (138, {GUIFRE: (123, 23), DANTE: (320, 8)})          # = GUI t10_02_2

    # a cancel replaces the pending bid: nothing left to withdraw, the file is back to the base
    code, env = run(game_dir, "order", "merc", "--company", str(DANTE), "--cancel")
    assert code == 0, env
    code, env = run(game_dir, "orders", "list")
    assert [o["kind"] for o in env["data"]["orders"]] == ["merc_cancel"]
    code, env = run(game_dir, "write")
    assert code == 0 and _kingdom(game_dir) == (458, {GUIFRE: (123, 23)})

    # withdrawing the bid the GUI placed refunds it
    code, env = run(game_dir, "order", "merc", "--company", "guifre", "--cancel")
    assert code == 0, env
    code, env = run(game_dir, "write")
    assert code == 0 and _kingdom(game_dir) == (581, {})


def test_rebid_counts_the_old_bid(game_dir):
    # 458 gold + 123 already bid on Guifre: a 581 bid fits, 582 does not
    code, env = run(game_dir, "order", "merc", "--company", "0", "--gold", "582", "--province", "23", "--check")
    assert code == 3 and env["data"]["findings"][0]["code"] == "NOT_ENOUGH_GOLD"
    code, env = run(game_dir, "order", "merc", "--company", "0", "--gold", "581", "--province", "23")
    assert code == 0, env
    code, env = run(game_dir, "write")
    assert code == 0 and _kingdom(game_dir) == (0, {GUIFRE: (581, 23)})


def test_bad_company_and_province(game_dir):
    code, env = run(game_dir, "order", "merc", "--company", "nobody", "--gold", "500", "--province", "8")
    assert code == 3 and env["error"]["code"] == "NO_SUCH_COMPANY"
    code, env = run(game_dir, "order", "merc", "--company", "7", "--gold", "500", "--province", "8")
    assert code == 3 and env["error"]["code"] == "NO_SUCH_COMPANY"
    gs = load_game(game_dir / f"{NF}.trn")
    foreign = next(p["id"] for p in gs.provinces() if p["owner"]["id"] != gs.nation)
    code, env = run(game_dir, "order", "merc", "--company", "dante", "--gold", "320", "--province", str(foreign))
    assert code == 3 and env["error"]["code"] == "MERC_PROVINCE_NOT_OWNED", env    # host E30: such a bid hires nothing
    code, env = run(game_dir, "order", "merc", "--company", "dante", "--gold", "320")      # only a renewal has no province
    assert code == 3 and env["error"]["code"] == "NO_SUCH_PROVINCE"
    code, env = run(game_dir, "order", "merc", "--company", "dante", "--province", "8")
    assert code == 2 and env["error"]["code"] == "USAGE"


EA13D = FIXTURES / "games" / "ea_t13"       # E30 `gui` game hosted on to t13: Guifre has 1 month left (Arcoscephale's)
EA13 = EA13D / "early_arcoscephale.trn"


@pytest.mark.skipif(not EA13.exists(), reason="fixture missing")
def test_last_month_renewal():
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    from dom_adapter.model.game import GameState
    from dom_adapter.orders.apply import apply_orders
    from dom_adapter.orders.validate import validate_order
    from dom_adapter.report.brief import build_brief
    gs = load_game(EA13)
    g = next(m for m in gs.mercenaries() if m["index"] == GUIFRE)
    assert (g["hired_by"]["name"], g["months"], g["boss"]["cnr"], g["renewal"], g["ask"]) == ("Arcoscephale", 1, 82, True, 49)
    lines = [a for a in build_brief(gs)["attention"] if a.startswith("mercenary company")]
    assert len(lines) == 1 and "Guifre's Swordsmen" in lines[0] and "--gold 49" in lines[0]
    # the GUI's renewal (t13_01_renew): bid 50, province -2, gold -50; the base is `dom init`'s file, which keeps a
    # dead hero the GUI dropped, so the kingdom fields are compared, not the whole file
    renew = {"kind": "merc_bid", "company": GUIFRE, "gold": 50, "province": -2}
    assert [p.code for p in validate_order(renew, gs) if p.severity == "error"] == []
    new, _, _ = apply_orders((EA13D / "t13_00_base.2h").read_bytes(), [renew], gs)
    gui = load_orders(EA13D / "t13_01_renew.2h")
    ours = GameState(doc=parse_document(new, parse_body), path=EA13D)
    assert ours.treasury()["gold"] == gui.treasury()["gold"]
    for arr in ("bids", "provinces"):
        assert (ours.own_kingdom().child("mercenaries").child(arr).fields()
                == gui.own_kingdom().child("mercenaries").child(arr).fields())
    # a renewal below half the ask warns (hypothesis); a new hire still needs a province
    low = validate_order({**renew, "gold": 40}, gs)
    assert [(p.code, p.severity) for p in low] == [("BID_BELOW_ASK", "warning")]
    other = next(m for m in gs.mercenaries() if not m["renewal"])
    probs = validate_order({"kind": "merc_bid", "company": other["index"], "gold": 500, "province": -2}, gs)
    assert "NO_SUCH_PROVINCE" in [p.code for p in probs if p.severity == "error"]
