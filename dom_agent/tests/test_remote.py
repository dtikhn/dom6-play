"""`domplay remote`: the service for a game on a server, driven here by a fake transport and scripted seats."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import dom_adapter
from dom_agent.backend import ScriptedBackend, UsageLimitReached
from dom_agent.cli import main
from dom_agent.config import GameConfig, Seat, load_config
from dom_agent.gamefiles import seat_status
from dom_agent.remote import FolderTransport, LockHeld, RemoteOptions, RemoteService

SNAPS = Path(dom_adapter.__file__).resolve().parents[2] / "tests" / "fixtures" / "snaps" / "t21"
pytestmark = pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
KEY = "mid_ind"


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
                      seats=[Seat(nation_file=KEY, backend="scripted", max_fix_rounds=0)])


class FakeServer(FolderTransport):
    """The folder transport plus what a server knows: the time to the host and what it has received."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.time_to_host = None
        self.submits = []
        self.acknowledge = True

    def status(self, seat):
        got = bool(self.submits) and self.acknowledge
        return {"time_to_host": self.time_to_host, "received": got}

    def submit(self, seat):
        self.submits.append((self.cfg.game_dir / f"{seat.nation_file}.2h").read_bytes())
        return {"accepted": True, "detail": "uploaded"}


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def service(cfg, transport=None, script=None, fail=None):
    played = {"n": 0}

    def backend_for(seat):
        played["n"] += 1
        if fail and fail():
            raise fail.error
        return ScriptedBackend(script=script or [("dom", {"args": "order patrol 213"})])

    clock = Clock()
    svc = RemoteService(cfg, RemoteOptions(once=True, poll_seconds=0), transport=transport or FakeServer(cfg),
                        backend_for=backend_for, sleep=lambda s: None, clock=clock)
    return svc, played, clock


def test_new_turn_is_played_submitted_and_not_played_twice(cfg):
    srv = FakeServer(cfg)
    svc, played, _ = service(cfg, srv)
    assert svc.step() == ["submitted"]
    assert played["n"] == 1 and len(srv.submits) == 1 and seat_status(cfg.game_dir, KEY)["ended"]
    assert svc.seats[KEY].state == "submitted" and svc.seats[KEY].turn == 21
    assert svc.step() == ["submitted"] and svc.seats[KEY].state == "acknowledged"      # the server has it
    assert svc.step() == ["idle"] and played["n"] == 1
    # a restart reads the state file and does nothing
    svc2, played2, _ = service(cfg, srv)
    assert svc2.step() == ["idle"] and played2["n"] == 0
    state = json.loads((cfg.runs_dir / "remote_state.json").read_text())
    assert state[KEY]["state"] == "acknowledged"
    assert json.loads((cfg.runs_dir / "status.json").read_text())["mode"] == "remote"


def test_replaced_order_file_is_rewritten_not_replayed(cfg):
    """The game client opening the turn writes a fresh, un-ended order file. The paid turn is not played again:
    the file is rebuilt from the ledger and submitted again."""
    srv = FakeServer(cfg)
    srv.acknowledge = False
    svc, played, _ = service(cfg, srv)
    assert svc.step() == ["submitted"]
    ended = (cfg.game_dir / "mid_ind.2h").read_bytes()
    shutil.copy(SNAPS / "t21_00_opened.2h", cfg.game_dir / "mid_ind.2h")
    assert not seat_status(cfg.game_dir, KEY)["ended"]
    assert svc.step() == ["submitted"]
    assert played["n"] == 1 and len(srv.submits) == 2
    assert seat_status(cfg.game_dir, KEY)["ended"] and srv.submits[1] == ended
    assert "rewriting it from the ledger" in (cfg.runs_dir / "events.log").read_text()


def test_half_written_turn_file_waits(cfg):
    whole = (cfg.game_dir / "mid_ind.trn").read_bytes()
    (cfg.game_dir / "mid_ind.trn").write_bytes(whole[: len(whole) // 2])
    svc, played, _ = service(cfg)
    assert svc.step() == ["waiting"] and played["n"] == 0 and KEY not in svc.seats
    (cfg.game_dir / "mid_ind.trn").write_bytes(whole)
    assert svc.step() == ["submitted"] and played["n"] == 1


def test_failures_hold_and_alert_and_never_submit_an_empty_turn(cfg, tmp_path):
    class Fail:
        error = RuntimeError("model unavailable")
        on = True

        def __call__(self):
            return self.on

    fail = Fail()
    srv = FakeServer(cfg)
    svc, played, clock = service(cfg, srv, fail=fail)
    marker = tmp_path / "alerted.txt"
    svc.opts.alert_cmd = f'echo alert>> "{marker}"'
    before = (cfg.game_dir / "mid_ind.2h").read_bytes()
    for n in range(1, 6):                       # far more than the local service's three failures
        assert svc.step() == ["failed"]
        assert svc.seats[KEY].failures == n and svc.seats[KEY].state == "playing"
        assert svc.step() == ["waiting"]        # backing off
        clock.t = svc.seats[KEY].retry_at + 1
    assert not srv.submits and (cfg.game_dir / "mid_ind.2h").read_bytes() == before
    assert marker.read_text().count("alert") == 1                 # one alert, not one per failure
    waits = svc.seats[KEY].retry_at - clock.t
    assert waits <= svc.opts.max_backoff_seconds
    fail.on = False                              # the model is back: the turn is played and goes out
    assert svc.step() == ["submitted"] and len(srv.submits) == 1 and svc.seats[KEY].failures == 0


def test_usage_limit_waits_without_counting_a_failure(cfg):
    class Limit:
        on = True

        def __call__(self):
            return self.on

    lim = Limit()
    svc, played, clock = service(cfg, fail=lim)
    lim.error = UsageLimitReached("window used up", resets_at=clock.t + 1800)
    assert svc.step() == ["failed"] and svc.seats[KEY].failures == 0
    assert svc.seats[KEY].retry_at == clock.t + 1800 and svc.step() == ["waiting"]
    lim.on, clock.t = False, clock.t + 1801
    assert svc.step() == ["submitted"]


def test_deadline_submits_what_the_ledger_holds(cfg):
    """A turn that failed half-way, with the host close: the recorded orders go out as a partial turn. With
    nothing recorded, nothing goes out."""
    class Fail:
        error = RuntimeError("crashed mid-turn")

        def __call__(self):
            return True

    srv = FakeServer(cfg)
    svc, played, clock = service(cfg, srv, fail=Fail())
    assert svc.step() == ["failed"]
    srv.time_to_host = 600                       # ten minutes: inside the margin
    assert svc.step() == ["failed"] and not srv.submits           # no orders in the ledger: nothing is sent
    assert "no orders recorded" in (cfg.runs_dir / "events.log").read_text()
    tool = svc._tool(cfg.seats[0])
    assert tool.run_harness("order", "patrol", "213").ok          # what an interrupted attempt would have left
    assert svc.step() == ["submitted"] and len(srv.submits) == 1
    assert seat_status(cfg.game_dir, KEY)["ended"] and svc.seats[KEY].state == "submitted"
    assert "a partial turn" in (cfg.runs_dir / "events.log").read_text()


def test_next_turn_starts_a_new_cycle(cfg):
    srv = FakeServer(cfg)
    svc, played, _ = service(cfg, srv)
    assert svc.step() == ["submitted"] and svc.step() == ["submitted"]
    shutil.copy(SNAPS / "hosted_t22_mid_ind.trn", cfg.game_dir / "mid_ind.trn")       # the server hosted
    assert svc.step() == ["submitted"]
    assert svc.seats[KEY].turn == 22 and played["n"] == 2 and len(srv.submits) == 2
    assert (cfg.runs_dir / KEY / "t022" / "usage.json").exists()


def test_one_service_per_game(cfg):
    svc, _, clock = service(cfg)
    svc.acquire_lock()
    other, _, clock2 = service(cfg)
    clock2.t = clock.t + 60
    with pytest.raises(LockHeld):
        other.acquire_lock()
    other.acquire_lock(force=True)
    svc.release_lock()
    stale, _, clock3 = service(cfg)
    svc.acquire_lock()
    clock3.t = clock.t + 4 * 3600                 # no sign of life for hours: the lock is taken over
    stale.acquire_lock()


def test_remote_and_local_configs_do_not_mix(tmp_path, capsys):
    """A game with a [remote] table runs under `domplay remote` only; a local game under `domplay run` only."""
    games = tmp_path / "games"
    games.mkdir()
    (games / "srv.toml").write_text('[game]\nname = "srv"\nsave_dir = "x"\n[remote]\ntransport = "folder"\n'
                                    '[[seats]]\nnation_file = "mid_ind"\nbackend = "scripted"\n', encoding="utf-8")
    (games / "loc.toml").write_text('[game]\nname = "loc"\nsave_dir = "x"\n[[seats]]\nnation_file = "mid_ind"\n'
                                    'backend = "scripted"\n', encoding="utf-8")
    assert load_config(games / "srv.toml", tmp_path).remote == {"transport": "folder"}
    assert load_config(games / "loc.toml", tmp_path).remote == {}
    assert main(["run", "--game", str(games / "srv.toml"), "--once"]) == 2
    assert "domplay remote" in capsys.readouterr().err
    assert main(["remote", "--game", str(games / "loc.toml"), "--once"]) == 2
    assert "no [remote] table" in capsys.readouterr().err
    with pytest.raises(ValueError, match="host:port"):
        RemoteOptions.from_table({"transport": "tcp"})
    with pytest.raises(ValueError, match="unknown"):
        RemoteOptions.from_table({"trnsport": "folder"})


def test_victory_turn_from_the_server_is_not_played(cfg, monkeypatch):
    """A tcp server delivers the last turn inside the seat's fetch, after the pass's first look (srvtest T35):
    the service looks again before it starts the seat. The seat then gets its final look only (notes, told the
    game is over), not an ordinary turn."""
    import dom_agent.remote as remote
    calls = {"n": 0}

    def status(cfg_):
        calls["n"] += 1
        return {"turn": 21} if calls["n"] == 1 else {"turn": 21, "winner": {"id": 60, "name": "Ulm"}}

    monkeypatch.setattr(remote, "game_status", status)
    svc, played, _ = service(cfg)
    alerts = []
    svc.alert = alerts.append
    assert svc.step() == ["stopped"]
    assert played["n"] == 1 and svc.stopped == "game_over" and svc.seats[KEY].state == "game_over"
    assert "THE GAME IS OVER: Ulm has won" in (cfg.runs_dir / KEY / "t021" / "transcript.jsonl").read_text(encoding="utf-8")
    assert len(alerts) == 1 and "GAME OVER" in alerts[0] and "Ulm" in alerts[0]
    assert "FAILED" not in (cfg.runs_dir / "events.log").read_text()


def test_game_over_from_the_cli_is_not_a_failed_turn(cfg, monkeypatch):
    import dom_agent.remote as remote
    from types import SimpleNamespace
    monkeypatch.setattr(remote, "play_turn", lambda *a, **k: SimpleNamespace(outcome="game_over", wrote=False, ended=False))
    svc, _, _ = service(cfg)
    alerts = []
    svc.alert = alerts.append
    assert svc.step() == ["stopped"]
    assert svc.stopped == "game_over" and svc.seats[KEY].failures == 0
    assert len(alerts) == 1 and "GAME OVER" in alerts[0]


def test_usage_limit_at_the_deadline_alerts_and_submits_what_is_recorded(cfg):
    """A seat waiting for its provider's window (no failure counted) with the host close: the operator is told, and
    what the interrupted turn recorded goes out. Before, the turn went stale without a word."""
    class Limit:
        def __call__(self):
            return True

    lim = Limit()
    srv = FakeServer(cfg)
    svc, played, clock = service(cfg, srv, fail=lim)
    lim.error = UsageLimitReached("window used up", resets_at=clock.t + 4 * 3600)
    alerts = []
    svc.alert = alerts.append
    assert svc.step() == ["failed"] and svc.seats[KEY].failures == 0
    assert svc.step() == ["waiting"] and not alerts              # far from the host: just wait
    srv.time_to_host = 600
    assert svc.step() == ["failed"] and len(alerts) == 1 and "no orders recorded" in alerts[0]
    assert svc._tool(cfg.seats[0]).run_harness("order", "patrol", "213").ok
    assert svc.step() == ["submitted"] and len(srv.submits) == 1 and "a partial turn" in alerts[-1]


class Flaky(FakeServer):
    """A server whose fetch raises `error` while it is set."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.error = None

    def fetch(self, seat):
        if self.error is not None:
            raise self.error
        return super().fetch(seat)


def _events(cfg) -> str:
    return (cfg.runs_dir / "events.log").read_text(encoding="utf-8")


def test_a_repeating_error_is_logged_once_then_hourly_and_when_it_clears(cfg):
    """foxgame 2026-11-27: "the lobby lists no game named 'foxgame'" was logged every 2 minutes for 70 minutes."""
    srv = Flaky(cfg)
    svc, played, clock = service(cfg, srv)
    srv.error = RuntimeError("the lobby lists no game named 'foxgame' (0 games)")
    for _ in range(36):                          # 72 minutes of passes 2 minutes apart
        assert svc.step() == ["failed"]
        clock.t += 120
    log = _events(cfg)
    assert log.count("lists no game") == 2 and log.count("still RuntimeError") == 1
    srv.error = None
    assert svc.step() == ["submitted"]
    assert "cleared after 36 passes (72 min)" in _events(cfg) and played["n"] == 1


def test_a_file_held_by_another_process_is_not_a_password_problem(cfg, monkeypatch):
    """foxgame 2026-11-27 12:23: `WinError 5` renaming remote_state.tmp was alerted with "Check its entry in
    secrets/pretenders.json". The rename is now tried again; an error it cannot get past names no password."""
    import os as _os
    from dom_agent import remote as R
    real, fails = _os.replace, {"n": 2}

    def flaky_replace(a, b):
        if str(b).endswith("remote_state.json") and fails["n"] > 0:
            fails["n"] -= 1
            raise PermissionError(13, "Access is denied")
        return real(a, b)

    monkeypatch.setattr(R.os, "replace", flaky_replace)
    srv = Flaky(cfg)
    svc, played, _ = service(cfg, srv)
    alerts = []
    svc.alert = alerts.append
    assert svc.step() == ["submitted"] and fails["n"] == 0            # two refusals, then the rename went through
    srv.error = PermissionError(13, "Access is denied")
    assert svc.step() == ["failed"]
    assert not alerts and "pretenders" not in _events(cfg) and "PermissionError(13" in _events(cfg)
    srv.error = R.PasswordRefused("the server refused the turn file of mid_ind: wrong or missing password")
    assert svc.step() == ["failed"] and len(alerts) == 1 and "secrets/pretenders.json" in alerts[0]


def test_every_start_and_stop_is_logged_with_its_reason(cfg):
    """foxgame 2026-12-02: the service died while Ulm played turn 90 (03:32) and the next line was a start at 05:11."""
    srv = Flaky(cfg)
    svc, _, clock = service(cfg, srv)
    svc.acquire_lock()
    assert svc.run() is None
    log = _events(cfg)
    assert "service start: game van3" in log and "service stop: one pass done (--once)" in log
    assert not svc.lock_path.exists()
    # a service that dies leaves its lock behind and no stop line; the next start says so
    svc2, _, clock2 = service(cfg, srv)
    svc2.acquire_lock()
    svc2.seats[KEY].state = "playing"
    svc3, _, clock3 = service(cfg, srv)
    clock3.t = clock2.t + 4 * 3600
    svc3.seats = svc2.seats
    svc3.acquire_lock()
    srv.error = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        svc3.run()
    log = _events(cfg)
    assert "ended without a stop line" in log and "in progress then: mid_ind turn 21 (playing)" in log
    assert log.rstrip().endswith("service stop: Ctrl-C (a turn in progress is replayed on the next start; a played turn is not)")
    svc4, _, _ = service(cfg, srv)
    srv.error = None

    def boom():
        raise ValueError("bad state")
    svc4.step = boom
    with pytest.raises(ValueError):
        svc4.run()
    assert "service stop: crashed: ValueError('bad state')" in _events(cfg)
