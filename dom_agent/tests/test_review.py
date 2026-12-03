"""`domplay export`: the review copy of a turn, its checklist, and refusing a copy that cannot load."""
from __future__ import annotations

import json

import pytest

from dom_agent.config import GameConfig, load_config
from dom_agent.review import export_turn, snapshot_dir

LEDGER = {"turn": 4, "orders": [
    {"kind": "move", "cnr": 22, "province": 12},
    {"kind": "transfer", "units": [328, 329], "to": 2},
    {"kind": "sneak", "cnr": 78, "province": 13},
    {"kind": "recruit", "province": 20, "unit": 1355, "count": 5},
    {"kind": "end_turn"},
]}
HOST = {"turn_before": 4, "turn_after": 5,
        "nations_before": [{"file": "late_agartha", "nation": 102}, {"file": "late_tienchi", "nation": 109}],
        "rejected_orders": [
            # an old host.json: the candidate has no `written`, the export fills it from the ledger
            {"who": "Donner the Agarthan Scout", "order": 2, "lnr": 20, "myland": 1, "myfort": 1, "lab": 1, "sneaking": 1,
             "candidates": [{"file": "late_agartha", "cnr": 78}]},
            {"who": "Freak Rider the Freak Lord", "order": 4, "lnr": -7, "candidates": [{"file": "late_tienchi", "cnr": 87}]}],
        "cheat_warnings": [], "cd_key_violations": [], "stale_nations": [], "stale_names": []}


def _game(tmp_path, host=True, maps=True) -> GameConfig:
    cfg = GameConfig(name="cc20", save_dir=tmp_path / "save", root=tmp_path / "home")
    cfg.game_dir.mkdir(parents=True)
    if maps:
        (cfg.game_dir / "__randommap_cc20.d6m").write_bytes(b"img")
    snap = snapshot_dir(cfg, 4)
    snap.mkdir(parents=True)
    for f in ("late_agartha.trn", "late_agartha.2h", "ftherlnd", "__randommap_cc20.map", "note.txt"):
        (snap / f).write_bytes(b"x")
    (snap / "late_agartha.orders.json").write_text(json.dumps(LEDGER), encoding="utf-8")
    (snap / "late_agartha.orders.t3.json").write_text(json.dumps({"orders": []}), encoding="utf-8")
    if host:
        (snap / "host.json").write_text(json.dumps(HOST), encoding="utf-8")
    return cfg


def test_export_writes_the_checklist(tmp_path):
    cfg = _game(tmp_path)
    dest = export_turn(cfg, 4)
    assert dest == cfg.save_dir / "cc20_t04"
    assert (dest / "__randommap_cc20.d6m").exists() and (dest / "late_agartha.2h").exists()
    assert not (dest / "note.txt").exists() and not (dest / "host.json").exists()
    text = (dest / "REVIEW.txt").read_text(encoding="utf-8")
    assert "== late_agartha (nation 102) ==" in text
    assert "1. cnr 22: `move` to province 12" in text
    assert "2. `transfer` (units [328, 329], to 2)" in text
    assert "4. `recruit` (province 20, unit 1355, count 5)" in text
    assert "REJECTED: Donner the Agarthan Scout (cnr 78)" in text and "`sneak` to province 13" in text
    assert "Freak Rider" not in text                       # the other nation's rejection
    assert "orders.t3" not in text                         # older ledgers are not this turn's


def test_export_without_host_verdict(tmp_path):
    cfg = _game(tmp_path, host=False)
    text = (export_turn(cfg, 4) / "REVIEW.txt").read_text(encoding="utf-8")
    assert "== late_agartha ==" in text and "no host.json" in text


def test_export_refuses_a_missing_live_game(tmp_path):
    cfg = _game(tmp_path)
    cfg.save_dir_source = "$DOM6_SAVE"
    cfg.save_dir = tmp_path / "elsewhere"                  # what a leaked DOM6_SAVE does
    with pytest.raises(FileNotFoundError, match=r"does not exist.*\$DOM6_SAVE"):
        export_turn(cfg, 4, save_dir=tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_export_refuses_a_game_without_map_images(tmp_path):
    cfg = _game(tmp_path, maps=False)
    with pytest.raises(FileNotFoundError, match="no .d6m"):
        export_turn(cfg, 4)


def test_save_dir_source(tmp_path, monkeypatch):
    (tmp_path / "games").mkdir()
    (tmp_path / "games" / "a.toml").write_text('[game]\nname = "a"\nsave_dir = "C:/s"\n', encoding="utf-8")
    (tmp_path / "games" / "b.toml").write_text('[game]\nname = "b"\n', encoding="utf-8")
    monkeypatch.setenv("DOM6_SAVE", str(tmp_path / "env"))
    assert load_config("a", root=tmp_path).save_dir_source == "save_dir in a.toml"
    b = load_config("b", root=tmp_path)
    assert b.save_dir == tmp_path / "env" and b.save_dir_source == "$DOM6_SAVE"
