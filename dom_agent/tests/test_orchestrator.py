"""The service loop with a scripted backend and a fake host (the turn-22 fixture)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import dom_adapter
from dom_agent.backend import ScriptedBackend
from dom_agent.config import GameConfig, Seat
from dom_agent.gamefiles import seat_status
from dom_agent.orchestrator import Orchestrator, RunOptions

SNAPS = Path(dom_adapter.__file__).resolve().parents[2] / "tests" / "fixtures" / "snaps" / "t21"


@pytest.fixture
def cfg(tmp_path):
    save = tmp_path / "save"
    g = save / "van3"
    g.mkdir(parents=True)
    shutil.copy(SNAPS / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(SNAPS / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in SNAPS.glob("*.map"):
        shutil.copy(m, g / m.name)
    return GameConfig(name="van3", save_dir=save, root=tmp_path / "home",
                      seats=[Seat(nation_file="mid_ind", backend="scripted", max_fix_rounds=0)])


def fake_host(cfg):
    """Pretend the exe hosted: drop in the turn-22 trn, leave the .2h stale (as the real host does)."""
    def host():
        shutil.copy(SNAPS / "hosted_t22_mid_ind.trn", cfg.game_dir / "mid_ind.trn")
        return {"ok": True, "data": {"ok": True, "turn_before": 21, "turn_after": 22, "rejected_orders": [
            {"who": "Peitevins the Cannibal Shaman Chief", "order": 1, "lnr": 40, "candidates": [{"file": "mid_ind", "cnr": 105}]},
            {"who": "Xi Mi the Starspawn", "order": 50, "lnr": -11, "candidates": []},
            {"who": "Aethelbald the Monk", "order": 4, "lnr": 14, "candidates": [{"file": "mid_man", "cnr": 9}]}],
            "stale_names": [], "cheat_warnings": []}}
    return host


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_headless_loop_plays_hosts_and_resumes(cfg):
    calls = {"n": 0}

    def backend_for(seat):
        calls["n"] += 1
        return ScriptedBackend(script=[("dom", {"args": "order patrol 213"})])

    opts = RunOptions(host="headless", turns=1, once=True, poll_seconds=0)
    orch = Orchestrator(cfg, opts, backend_for=backend_for, host_fn=fake_host(cfg))
    # pass 1: the seat is open -> played
    assert orch.step() == "played"
    assert seat_status(cfg.game_dir, "mid_ind")["ended"]
    # pass 2: everything ended -> hosted (fake), trn is now turn 22 and the 2h stale
    assert orch.step() == "hosted"
    st = seat_status(cfg.game_dir, "mid_ind")
    assert st["turn"] == 22 and not st["fresh"]
    # pass 3: turn limit reached -> the seat plays turn 22 first (auto-init), then the limit stops hosting
    assert orch.step() == "played"
    st = seat_status(cfg.game_dir, "mid_ind")
    assert st["turn"] == 22 and st["fresh"] and st["ended"]
    assert orch.step() == "stopped" and orch.state.stopped == "turn_limit"
    assert calls["n"] == 2
    assert (cfg.runs_dir / "mid_ind" / "t021" / "usage.json").exists() and (cfg.runs_dir / "mid_ind" / "t022" / "usage.json").exists()
    events = (cfg.runs_dir / "events.log").read_text()
    assert "hosted: turn 21 -> 22" in events and "rejected: Peitevins" in events
    assert "rejected orders: 1 ours, 2 others" in events                       # the AI nations' are only counted
    assert "Starspawn" not in events and "Aethelbald" not in events
    status = json.loads((cfg.runs_dir / "status.json").read_text())
    assert status["turn"] == 22
    # resuming after a restart does nothing new: the seat is ended for turn 22
    orch2 = Orchestrator(cfg, RunOptions(host="gui", once=True), backend_for=backend_for)
    assert orch2.step() == "idle" and calls["n"] == 2


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_gui_mode_waits_for_human(cfg):
    cfg.seats.append(Seat(nation_file="mid_pythium", controller="gui"))
    orch = Orchestrator(cfg, RunOptions(host="gui", once=True),
                        backend_for=lambda s: ScriptedBackend(script=[]))
    assert orch.step() == "played"
    assert orch.step() == "idle"
    note = json.loads((cfg.runs_dir / "status.json").read_text())["note"]
    assert "your move" in note


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_failed_seat_is_ended_after_max_failures(cfg):
    class Boom:
        def start(self, *a, **k):
            raise RuntimeError("model down")
    opts = RunOptions(host="headless", once=True, max_failures=2, poll_seconds=0)
    orch = Orchestrator(cfg, opts, backend_for=lambda s: Boom(), host_fn=fake_host(cfg))
    assert orch.step() == "played" and orch.state.failures["mid_ind"] == 1
    assert orch.step() == "played" and orch.state.failures["mid_ind"] == 2
    # third pass: the seat is ended without orders so the game can go on, then hosted
    assert orch.step() == "played"
    assert seat_status(cfg.game_dir, "mid_ind")["ended"]
    assert orch.step() == "hosted"


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_snapshots_and_export(cfg, tmp_path):
    from dom_agent.review import export_turn, list_snapshots, snapshot_dir, turn_report
    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0),
                        backend_for=lambda s: ScriptedBackend(script=[("dom", {"args": "order patrol 213"})]),
                        host_fn=fake_host(cfg))
    assert orch.step() == "played"
    assert list_snapshots(cfg) == [21]
    snap = snapshot_dir(cfg, 21)
    assert (snap / "mid_ind.2h").exists() and (snap / "mid_ind.trn").exists() and (snap / "__randommap_van3.map").exists()
    assert not list(snap.glob("*.bak"))
    assert orch.step() == "hosted"
    assert (snap / "host.json").exists()
    rep = turn_report(cfg, 21)
    assert rep["seats"]["mid_ind"]["ended"] is True and rep["host"]["turn_after"] == 22
    (cfg.game_dir / "__randommap_van3.d6m").write_bytes(b"img")   # the fixture has no map image
    dest = export_turn(cfg, 21, save_dir=tmp_path / "export")
    assert dest.name == "van3_t21" and (dest / "mid_ind.2h").exists() and (dest / "__randommap_van3.d6m").exists()
    review = (dest / "REVIEW.txt").read_text(encoding="utf-8")
    assert "== mid_ind ==" in review and "`patrol`" in review
    assert "REJECTED: Peitevins the Cannibal Shaman Chief (cnr 105)" in review
    with pytest.raises(FileExistsError):
        export_turn(cfg, 21, save_dir=tmp_path / "export")
    with pytest.raises(FileNotFoundError):
        export_turn(cfg, 99, save_dir=tmp_path / "export")


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_until_turn_stops_before_hosting(cfg):
    hosted = []
    orch = Orchestrator(cfg, RunOptions(host="headless", until_turn=21, once=True, poll_seconds=0),
                        backend_for=lambda s: ScriptedBackend(script=[("dom", {"args": "order patrol 213"})]),
                        host_fn=lambda: hosted.append(1))
    assert orch.step() == "played"                       # turn 21 is still played
    assert orch.step() == "stopped" and orch.state.stopped == "turn_limit" and hosted == []


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_usage_limit_stops_without_failing_the_seat(cfg):
    from dom_agent.backend import UsageLimitReached

    class Limited:
        def start(self, *a, **k):
            raise UsageLimitReached("five_hour rejected", resets_at=1000.0)
    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0),
                        backend_for=lambda s: Limited(), host_fn=fake_host(cfg))
    assert orch.step() == "stopped" and orch.state.stopped == "usage_limit" and orch.state.resets_at == 1000.0
    assert orch.state.failures.get("mid_ind", 0) == 0
    assert not seat_status(cfg.game_dir, "mid_ind")["ended"]      # never ended without orders
    slept = []
    orch.wait_for_reset(sleep=slept.append)
    assert orch.state.stopped is None and len(slept) == 1
    assert "usage limit: waiting until" in (cfg.runs_dir / "events.log").read_text()


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_host_retries_while_game_exe_busy(cfg):
    real = fake_host(cfg)
    answers = iter([{"ok": False, "error": {"code": "GAME_RUNNING", "message": "busy"}}] * 2)
    host = lambda: next(answers, None) or real()
    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0, host_busy_seconds=1),
                        backend_for=lambda s: ScriptedBackend(script=[("dom", {"args": "order patrol 213"})]),
                        host_fn=host)
    slept = []
    orch._sleep = slept.append
    assert orch.step() == "played"
    assert orch.step() == "hosted" and slept == [1, 1] and orch.state.stopped is None
    assert "busy (another process); retry 2/40" in (cfg.runs_dir / "events.log").read_text()


# ---- the end of the game (asph1: the seat won on T52's hosting and the service opened T53) ----
def test_victory_line_in_host_log(tmp_path):
    from dom_agent import gameover
    log = tmp_path / "host_t52.log"
    log.write_text("turn stuff\nGame Victory: 53 [Asphodel, Carrion Woods]\nRejoice! A true god has ascended!\n")
    assert gameover.victory_in_host_log(log) == {"winner": 53, "name": "Asphodel", "source": "host log host_t52.log"}
    log.write_text("nothing here\n")
    assert gameover.victory_in_host_log(log) is None
    assert gameover.victory_in_host_log(tmp_path / "missing.log") is None
    assert gameover.from_status({"winner": {"id": 53, "name": "Asphodel"}})["winner"] == 53
    assert gameover.from_status({"winner": None, "game_over": False}) is None
    assert gameover.defeated_files({"controllers": [{"file": "mid_ulm", "controller": "defeated"},
                                                    {"file": "mid_man", "controller": "ai"}]}) == {"mid_ulm"}


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_game_over_after_hosting_stops_the_service(cfg):
    calls = {"n": 0}

    def backend_for(seat):
        calls["n"] += 1
        return ScriptedBackend(script=[("dom", {"args": "order patrol 213"})])

    inner = fake_host(cfg)

    def host():
        (cfg.runs_dir / "host_t21.log").write_text("...\nGame Victory: 53 [Asphodel, Carrion Woods]\n")
        return inner()

    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0), backend_for=backend_for, host_fn=host)
    assert orch.step() == "played"
    assert orch.step() == "hosted" and orch.state.stopped == "game_over"
    marker = json.loads((cfg.runs_dir / "game_over.json").read_text())
    assert marker["winner"] == 53 and marker["name"] == "Asphodel" and marker["turn"] == 22
    assert json.loads((cfg.runs_dir / "status.json").read_text())["note"] == "game over"
    assert "GAME OVER: Asphodel has won" in (cfg.runs_dir / "events.log").read_text()
    # the seat had one last look at the victory turn: final notes, told there is no next turn
    t22 = cfg.runs_dir / "mid_ind" / "t022"
    assert calls["n"] == 2 and (t22 / "usage.json").exists()
    assert "THE GAME IS OVER: Asphodel has won" in (t22 / "transcript.jsonl").read_text(encoding="utf-8")
    assert "final notes written" in (cfg.runs_dir / "events.log").read_text()
    # a restart plays nothing: not the final look again, not a turn after the victory
    orch2 = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0), backend_for=backend_for, host_fn=host)
    assert orch2.step() == "stopped" and orch2.state.stopped == "game_over"
    assert calls["n"] == 2


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_final_notes_can_be_turned_off(cfg):
    cfg.final_notes = False
    calls = {"n": 0}

    def backend_for(seat):
        calls["n"] += 1
        return ScriptedBackend(script=[])

    inner = fake_host(cfg)

    def host():
        (cfg.runs_dir / "host_t21.log").write_text("Game Victory: 53 [Asphodel, Carrion Woods]\n")
        return inner()

    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0), backend_for=backend_for, host_fn=host)
    orch.step()
    assert orch.step() == "hosted" and orch.state.stopped == "game_over"
    assert calls["n"] == 1 and not (cfg.runs_dir / "mid_ind" / "t022").exists()


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_game_over_found_in_the_last_host_log_on_start(cfg):
    """No marker (the run was killed before it was written): the log of the hosting that made this turn tells."""
    cfg.runs_dir.mkdir(parents=True, exist_ok=True)
    (cfg.runs_dir / "host_t20.log").write_text("Game Victory: 60 [Ulm, Forges of Ulm]\n")
    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0),
                        backend_for=lambda s: ScriptedBackend(script=[]), host_fn=fake_host(cfg))
    assert orch.step() == "stopped" and orch.state.stopped == "game_over"
    # the seat had its final look at the turn it holds (notes only), and only that one
    assert [p.name for p in (cfg.runs_dir / "mid_ind").glob("t0*")] == ["t021"]
    assert "THE GAME IS OVER: Ulm has won" in (cfg.runs_dir / "mid_ind" / "t021" / "transcript.jsonl").read_text(encoding="utf-8")


# ---- a mod file changing under a turn (hellenika2 T23: Steam updated Hellenika while the host ran) ----
def test_mod_change_during_a_turn_stops_before_hosting(cfg):
    fp = {"Hellenika_v3_00.dm": "a"}
    cfg.mods = ["Hellenika_v3_00.dm"]
    hosted = []
    orch = Orchestrator(cfg, RunOptions(host="headless", once=True, poll_seconds=0), host_fn=lambda: hosted.append(1),
                        fingerprint_fn=lambda: dict(fp))
    assert orch.check_mods(21)                                    # the seats start turn 21: recorded
    assert json.loads((cfg.runs_dir / "mods_seen.json").read_text())["mods"] == fp
    fp["Hellenika_v3_00.dm"] = "b"                                 # updated before the host runs
    assert not orch.check_mods(21) and orch.state.stopped == "mod_changed"
    events = (cfg.runs_dir / "events.log").read_text()
    assert "MOD CHANGED during turn 21: Hellenika_v3_00.dm" in events and "--accept-mod-change" in events
    # the operator accepts: hosting goes on once, the new file is recorded
    orch2 = Orchestrator(cfg, RunOptions(host="headless", accept_mod_change=True), fingerprint_fn=lambda: dict(fp))
    assert orch2.check_mods(21) and not orch2.opts.accept_mod_change
    assert json.loads((cfg.runs_dir / "mods_seen.json").read_text())["mods"] == fp
    # a change between turns only notes it: the seats of the new turn read the new data
    fp["Hellenika_v3_00.dm"] = "c"
    assert orch2.check_mods(22) and orch2.state.stopped is None
    assert "mod file changed since turn 21" in (cfg.runs_dir / "events.log").read_text()
    assert json.loads((cfg.runs_dir / "mods_seen.json").read_text())["turn"] == 22


def test_vanilla_game_skips_the_mod_check(cfg):
    orch = Orchestrator(cfg, RunOptions(), fingerprint_fn=lambda: (_ for _ in ()).throw(AssertionError("called")))
    assert orch.check_mods(21) and not (cfg.runs_dir / "mods_seen.json").exists()
