"""`dom orders apply`: whole-file validation, chaining, atomicity."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from .conftest import FIXTURES

SNAPS = FIXTURES / "snaps" / "t21"


@pytest.fixture
def game_dir(tmp_path):
    g = tmp_path / "van3"
    g.mkdir()
    shutil.copy(SNAPS / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(SNAPS / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in SNAPS.glob("*.map"):
        shutil.copy(m, g / m.name)
    return g


def run(game_dir, group, *args):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", group, "--trn", str(game_dir / "mid_ind.trn"), *args],
                         capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout) if out.stdout.strip() else None


def _apply(game_dir, orders):
    f = game_dir / "batch.json"
    f.write_text(json.dumps({"orders": orders}), encoding="utf-8")
    return run(game_dir, "orders", "apply", str(f))


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_apply_chains_and_is_atomic(game_dir):
    # equip then hand on in one file: the second order must see the first
    code, env = _apply(game_dir, [{"kind": "patrol", "cnr": 213},
                                  {"kind": "equip", "cnr": 117, "item": 319},
                                  {"kind": "give_item", "cnr": 117, "slot": "misc1", "to": 202}])
    assert code == 0, env
    assert env["data"] == {"added": 3, "replaced": [], "pending": 3, "indices": [0, 1, 2]}

    # one bad order in the middle: nothing is recorded, every error is reported
    code, env = _apply(game_dir, [{"kind": "defend", "cnr": 213},
                                  {"kind": "move", "cnr": 999999, "province": 1},
                                  {"kind": "defend"}])
    assert code == 3 and env["error"]["code"] == "NOT_OWN_COMMANDER"
    assert "order 1" in env["error"]["message"] and "order 2" in env["error"]["message"]
    code, env = run(game_dir, "orders", "list")
    assert len(env["data"]["orders"]) == 3 and env["data"]["stale"] is False
    # the same-slot rule still applies inside a batch
    code, env = _apply(game_dir, [{"kind": "defend", "cnr": 213}])
    # the replaced order is listed and named in a warning (plan 17 A13)
    assert env["data"] == {"added": 1, "replaced": [{"kind": "patrol", "cnr": 213}], "pending": 3, "indices": [2]}
    assert [w["code"] for w in env["warnings"]] == ["ORDER_REPLACED"]


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_apply_rejects_bad_files(game_dir):
    f = game_dir / "bad.json"
    f.write_text("{not json", encoding="utf-8")
    code, env = run(game_dir, "orders", "apply", str(f))
    assert code == 3 and env["error"]["code"] == "BAD_ORDER"
    f.write_text(json.dumps({"orders": "patrol 213"}), encoding="utf-8")
    code, env = run(game_dir, "orders", "apply", str(f))
    assert code == 3 and env["error"]["code"] == "BAD_ORDER"
    assert not (game_dir / "mid_ind.orders.json").exists()


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_write_rebuilds_from_base(game_dir):
    """Writing twice applies cumulative orders once; end_turn can be added later."""
    h2 = game_dir / "mid_ind.2h"
    pristine = h2.read_bytes()
    code, env = _apply(game_dir, [{"kind": "pd", "province": 47, "levels": 1}])
    assert code == 0, env
    code, env = run(game_dir, "write")
    assert code == 0, env
    first = h2.read_bytes()
    assert (game_dir / "mid_ind.2h.orig").read_bytes() == pristine
    code, env = run(game_dir, "write")
    assert code == 0 and h2.read_bytes() == first
    code, env = run(game_dir, "order", "end_turn")
    assert code == 0, env
    code, env = run(game_dir, "write", "--patches")
    assert code == 0 and env["data"]["orders_applied"] == 2
    third = h2.read_bytes()
    assert third != first and len(third) == len(first)
    # the pd patch is the same in both writes (applied once, not twice)
    pd_patch = [p for p in env["data"]["patches"] if p["kind"] == "pd"][0]
    assert pd_patch["changes"]["defense"][1] - pd_patch["changes"]["defense"][0] == 1
    # orders remove really undoes
    code, env = run(game_dir, "orders", "remove", "0")
    code, env = run(game_dir, "write")
    assert code == 0 and "pd" not in env["data"]["by_kind"] and env["data"]["by_kind"] == {"end_turn": 1}
    # --rebase adopts the current file and clears the ledger
    code, env = run(game_dir, "write", "--rebase")
    assert code == 0 and env["data"]["rebased"]
    assert (game_dir / "mid_ind.2h.orig").read_bytes() == h2.read_bytes()
    assert not (game_dir / "mid_ind.orders.json").exists()


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_init_replaces_stale_2h(game_dir):
    h2 = game_dir / "mid_ind.2h"
    fresh = h2.read_bytes()
    # a fresh file is not replaced without --force
    code, env = run(game_dir, "init")
    assert code == 3 and env["error"]["code"] == "FRESH_2H"
    # a stale file (turn 7) blocks write and is replaced by init
    shutil.copy(SNAPS.parent / "t07" / "t07_end.2h", h2)
    code, env = run(game_dir, "write")
    assert code == 4 and env["error"]["code"] == "TURN_MISMATCH"
    code, env = run(game_dir, "init", "--compnbr", "8851", "--keep-serial")
    assert code == 0, env
    assert env["data"]["replaced"]["turn"] == 7 and env["data"]["turn"] == 21
    assert h2.read_bytes() == fresh  # byte-identical to what the GUI wrote
    # the host's CD key check (RE_LOG E19, E30): a nation keeps the serial its order files carry (the GUI's here) ...
    import struct
    code, env = run(game_dir, "init", "--compnbr", "8851", "--force")
    assert code == 0, env
    assert h2.read_bytes() == fresh
    assert (game_dir / "mid_ind.2h.bak").exists()
    # ... a nation's first file gets a per-nation serial; nothing else differs
    for p in (h2, game_dir / "mid_ind.2h.bak"):
        p.unlink()
    code, env = run(game_dir, "init", "--compnbr", "8851")
    assert code == 0, env
    own = h2.read_bytes()
    assert struct.unpack_from("<I", own, 6)[0] == struct.unpack_from("<I", fresh, 6)[0] + 67
    assert own[:6] == fresh[:6] and own[10:-2] == fresh[10:-2]
    # ... and a file sharing its serial with another nation's file of this turn takes that file's compnbr
    other = bytearray(fresh)
    struct.pack_into("<i", other, 26, 56)                    # header nation -> Pythium
    struct.pack_into("<I", other, 6, struct.unpack_from("<I", own, 6)[0])
    struct.pack_into("<I", other, 34, 4242)                  # compnbr
    (game_dir / "mid_pythium.2h").write_bytes(bytes(other))
    code, env = run(game_dir, "init", "--force")
    assert code == 0, env
    assert struct.unpack_from("<I", h2.read_bytes(), 34)[0] == 4242
    (game_dir / "mid_pythium.2h").unlink()
    # orders validate and write on the synthesized file; write --init also works from a stale file
    shutil.copy(SNAPS.parent / "t07" / "t07_end.2h", h2)
    code, env = _apply(game_dir, [{"kind": "patrol", "cnr": 213}, {"kind": "end_turn"}])
    assert code == 0, env
    code, env = run(game_dir, "write", "--init")
    assert code == 0 and env["data"]["synthesized"] and env["data"]["orders_applied"] == 2, env
    code, env = run(game_dir, "init", "--dry-run", "--force")
    assert code == 0 and env["data"]["dry_run"]
    # a missing .2h is also fine for recording orders and for init
    h2.unlink()
    (game_dir / "mid_ind.2h.orig").unlink()
    code, env = run(game_dir, "order", "defend", "213")
    assert code == 0, env
    code, env = run(game_dir, "init", "--end-turn")
    assert code == 0 and env["data"]["status"] == 0 and env["data"]["replaced"] is None
