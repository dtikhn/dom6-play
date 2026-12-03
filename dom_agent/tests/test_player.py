"""The harness end to end with the scripted backend on a copied dom_adapter fixture game."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import dom_adapter
from dom_agent.backend import ScriptedBackend
from dom_agent.config import GameConfig, Seat
from dom_agent.domtool import DomTool
from dom_agent.gamefiles import seat_status
from dom_agent.player import AlreadyPlayed, NeedsFreshOrderFile, append_metrics, cost_delta, play_turn, previous_usage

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
    return GameConfig(name="van3", save_dir=save, seats=[Seat(nation_file="mid_ind", backend="scripted")],
                      root=tmp_path / "home")


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_domtool_guards_and_runs(cfg):
    t = DomTool("van3", "mid_ind", cfg.save_dir, max_result_chars=500)
    r = t.run("show summary")
    assert r.ok and r.envelope["game"]["turn"] == 21
    assert t.argv_for("show --trn x.trn summary")["error"]["code"] == "USAGE"
    assert t.argv_for("re tree foo")["error"]["code"] == "USAGE"
    assert t.argv_for("show summary --game other")["error"]["code"] == "USAGE"
    r = t.run("show units")
    assert r.truncated and "[TRUNCATED" in r.text
    r = t.run("show province 99999")
    assert not r.ok and r.error["code"] == "NO_SUCH_PROVINCE"
    r = t.run("order move")
    assert not r.ok and r.error["code"] == "USAGE"
    r = t.run("static unit 10")
    assert r.ok


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_play_turn_scripted(cfg):
    seat = cfg.seats[0]
    be = ScriptedBackend(script=[("dom", {"args": "show summary"}),
                                 ("dom", {"args": "order patrol 213"}),
                                 ("dom", {"args": "order pd 47 1"}),
                                 ("dom", {"args": "write"}),
                                 ("notes", {"action": "write", "text": "Patrolling with 213."})])
    rep = play_turn(cfg, seat, backend=be, directive="test run")
    assert rep.outcome == "completed" and rep.ended and rep.wrote
    assert rep.tool_calls == 5
    st = seat_status(cfg.game_dir, "mid_ind")
    assert st["fresh"] and st["ended"]
    d = rep.run_dir
    assert (d / "transcript.jsonl").exists() and (d / "calls.log").exists()
    orders = json.loads((d / "orders.json").read_text())
    assert [o["kind"] for o in orders["orders"]] == ["patrol", "pd", "end_turn"]
    assert (d / "before" / "mid_ind.2h").exists() and (d / "after" / "mid_ind.2h").exists()
    assert (d / "notes.md").read_text() == "Patrolling with 213."
    usage = json.loads((d / "usage.json").read_text())
    assert usage["outcome"] == "completed" and usage["notes_written"] == 1
    assert usage["cost_usd"] == 0.0 and usage["cost_usd_cumulative"] is None and usage["utilization"] == {}
    metrics = (cfg.runs_dir / "metrics.csv").read_text()
    assert metrics.count("\n") == 2
    header = metrics.splitlines()[0].split(",")
    for col in ("cost_usd", "cost_usd_cumulative", "requests", "cache_creation", "five_hour_util", "five_hour_delta", "seven_day_util"):
        assert col in header
    # the pd order was applied once even though write ran twice (model + harness)
    events = [json.loads(l) for l in (d / "transcript.jsonl").read_text().splitlines()]
    final_write = [e for e in events if e["ev"] == "finalize" and e["step"] == "write"][-1]
    assert final_write["envelope"]["data"]["by_kind"]["pd"] == 1   # `write` summarises; `--patches` lists fields
    # second run of the same turn is refused
    with pytest.raises(AlreadyPlayed):
        play_turn(cfg, seat, backend=be)
    # notes carry into the next run's first message
    rep2 = play_turn(cfg, seat, backend=ScriptedBackend(script=[]), force=True)
    events = [json.loads(l) for l in (rep2.run_dir / "transcript.jsonl").read_text().splitlines()]
    first_user = [e for e in events if e["ev"] == "user"][0]
    assert "Patrolling with 213." in first_user["text"] and "test run" not in first_user["text"]
    # the harness ran the brief: archived and in the turn message; the metrics count the rivals' provinces
    brief = (rep2.run_dir / "brief.md").read_text(encoding="utf-8")
    assert "## Nations" in brief and brief.strip() in first_user["text"]
    assert usage["rival_provinces"] == "Ermor:5 Ulm:5 Marignon:4" and "rival_provinces" in header
    by_owner = json.loads((d / "summary.json").read_text())["provinces_by_owner"]
    # provinces never seen or out of sight this turn are "?", not Independents (dom_adapter E64)
    assert by_owner["Independents"] + by_owner["?"] == 85 and by_owner["?"] >= 57 and by_owner["Ind"] == 7


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_stale_2h_is_rebuilt_or_refused(cfg):
    shutil.copy(SNAPS.parent / "t07" / "t07_end.2h", cfg.game_dir / "mid_ind.2h")
    seat = cfg.seats[0]
    seat.auto_init = False
    with pytest.raises(NeedsFreshOrderFile):
        play_turn(cfg, seat, backend=ScriptedBackend(script=[]))
    seat.auto_init = True
    rep = play_turn(cfg, seat, backend=ScriptedBackend(script=[("dom", {"args": "order patrol 213"})]))
    assert rep.outcome == "completed" and rep.ended
    st = seat_status(cfg.game_dir, "mid_ind")
    assert st["fresh"] and st["ended"] and st["h2_turn"] == 21
    events = [json.loads(l) for l in (rep.run_dir / "transcript.jsonl").read_text().splitlines()]
    assert [e for e in events if e["ev"] == "init"][0]["was"] == "from turn 7"
    # the .2h is gone entirely: also rebuilt
    (cfg.game_dir / "mid_ind.2h").unlink()
    rep = play_turn(cfg, seat, backend=ScriptedBackend(script=[]), force=True)
    assert rep.ended


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_turn_message_reports_last_hosts_verdicts(cfg):
    """The service's host.json of the previous turn (turn 20 -> 21) reaches the seat in its first message."""
    from dom_agent.review import snapshot_dir
    d = snapshot_dir(cfg, 20)
    d.mkdir(parents=True)
    (d / "host.json").write_text(json.dumps({
        "turn_before": 20, "turn_after": 21,
        "rejected_orders": [{"who": "Peitevins the Cannibal Shaman Chief", "order": 1, "kind": "move", "lnr": 40, "myland": 1,
                             "myfort": 1, "lab": 0, "sneaking": 0,
                             "candidates": [{"file": "mid_ind", "cnr": 105, "location": 40, "written": {"kind": "move", "cnr": 105, "province": 41}}],
                             "why": ["the fort was besieged"]}],
        "illegal_recruits": [{"what": "commander", "name": "Abbot Sage", "province": 32, "liberal": 1, "nation": 67, "file": "mid_ind",
                              "written": {"kind": "recruit", "province": 32, "unit": 3284, "count": 1}, "why": ["no fort"]}],
        "cheat_warnings": [], "cd_key_violations": [], "stale_nations": []}), encoding="utf-8")
    rep = play_turn(cfg, cfg.seats[0], backend=ScriptedBackend(script=[("dom", {"args": "order patrol 213"})]))
    assert rep.ended
    first_user = next(json.loads(l) for l in (rep.run_dir / "transcript.jsonl").read_text().splitlines() if json.loads(l)["ev"] == "user")
    assert "orders of turn 20" in first_user["text"]
    assert "Peitevins the Cannibal Shaman Chief (cnr 105)" in first_user["text"] and "`move` to province 41" in first_user["text"]
    assert "RECRUIT DROPPED: Abbot Sage (unit 3284), 1 queued in province 32" in first_user["text"]
    assert (rep.run_dir / "host_report.md").exists()
    # no host.json (GUI-hosted game): no report, no mention of the host
    shutil.rmtree(d)
    rep2 = play_turn(cfg, cfg.seats[0], backend=ScriptedBackend(script=[]), force=True)
    first_user = next(json.loads(l) for l in (rep2.run_dir / "transcript.jsonl").read_text().splitlines() if json.loads(l)["ev"] == "user")
    assert "What the host did" not in first_user["text"] and not (rep2.run_dir / "host_report.md").exists()


def test_cost_delta_and_previous_usage(tmp_path):
    """claude-code reports a cumulative conversation cost; a turn's own cost is the step from the previous archived turn."""
    seat_dir = tmp_path / "runs" / "g" / "nation"
    t5 = seat_dir / "t005"
    t5.mkdir(parents=True)
    (t5 / "usage.json").write_text(json.dumps({"cost_usd": 0.4, "cost_usd_cumulative": 2.5, "session_id": "abc"}))
    assert previous_usage(seat_dir / "t006") == {"cost_usd": 0.4, "cost_usd_cumulative": 2.5, "session_id": "abc"}
    assert previous_usage(seat_dir / "t005") == {} and previous_usage(seat_dir / "weird") == {}
    prev = previous_usage(seat_dir / "t006")
    assert cost_delta(3.1, prev, "abc") == pytest.approx(0.6)        # same conversation: the step
    assert cost_delta(3.1, prev, "new") == 3.1                        # a new conversation starts from zero
    assert cost_delta(3.1, {}, "abc") == 3.1                          # nothing archived (or an old archive)
    assert cost_delta(1.0, prev, "abc") == 1.0                        # the total fell: not the same conversation
    assert cost_delta(3.1, prev, None) == 3.1


def test_append_metrics_migrates_old_columns(tmp_path):
    p = tmp_path / "metrics.csv"
    p.write_text("game,turn,cost_usd\ng,1,0.5\n")
    append_metrics(p, {"game": "g", "turn": 2, "cost_usd": 0.6, "five_hour_util": 0.3})
    append_metrics(p, {"game": "g", "turn": 3, "cost_usd": 0.7, "five_hour_util": 0.35})
    lines = p.read_text().splitlines()
    assert lines == ["game,turn,cost_usd,five_hour_util", "g,1,0.5,", "g,2,0.6,0.3", "g,3,0.7,0.35"]


def test_changes_game():
    from dom_agent.player import changes_game
    assert changes_game("order move 1 2") and changes_game("write") and changes_game("orders clear")
    assert changes_game("orders remove 1") and changes_game("dom write")
    assert not changes_game("order move 1 2 --check") and not changes_game("orders list")
    assert not changes_game("show summary") and not changes_game("static unit 10") and not changes_game("rules")


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_study_phase_once_and_read_only(cfg):
    seat = cfg.seats[0]
    seat.study_tool_calls = 5
    be = ScriptedBackend(batches=[
        [("dom", {"args": "order patrol 213"}),            # refused: study phase
         ("dom", {"args": "order patrol 213 --check"}),    # allowed: only asks
         ("dom", {"args": "show summary"}),
         ("notes", {"action": "write", "text": "Learned: patrol works."})],
        [("dom", {"args": "order patrol 213"})]])          # the turn itself
    rep = play_turn(cfg, seat, backend=be)
    assert rep.study_tool_calls == 4 and rep.tool_calls == 5 and rep.ended
    calls = (rep.run_dir / "calls.log").read_text()
    assert "order patrol 213  ->  refused (study phase)" in calls and "study phase done" in calls
    assert "Learned: patrol works." in (rep.run_dir / "notes.md").read_text()
    assert any(o.get("kind") == "patrol" for o in json.loads((rep.run_dir / "orders.json").read_text())["orders"])
    usage = json.loads((rep.run_dir / "usage.json").read_text())
    assert usage["study_tool_calls"] == 4 and usage["restarted"] is False
    # the seat has studied: a replay of the turn goes straight to the turn, and says it was restarted
    rep2 = play_turn(cfg, seat, force=True, backend=ScriptedBackend(batches=[[("dom", {"args": "orders list"})]]))
    assert rep2.study_tool_calls == 0 and rep2.restarted
    first_user = next(json.loads(l) for l in (rep2.run_dir / "transcript.jsonl").read_text().splitlines()
                      if json.loads(l)["ev"] == "user")
    assert "interrupted" in first_user["text"]


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_episodic_rollover(cfg, tmp_path, monkeypatch):
    """claude-code seat, session_max_turns = 2: turn 1 studies and starts a conversation, turn 2 resumes it (notes not
    pasted) and ends with the handoff (orders refused, notes written, session retired), turn 3 starts a new
    conversation without a study phase and is told so. The fixture has one turn (21): earlier turns are made by
    renaming the archive."""
    import sys
    from dom_agent.claude_code import ClaudeCodeBackend
    fake = str(Path(__file__).with_name("fake_claude.py"))
    projects = tmp_path / "projects"
    monkeypatch.setenv("FAKE_CLAUDE_PROJECTS", str(projects))
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "normal")
    monkeypatch.delenv("FAKE_CLAUDE_SCRIPT", raising=False)
    seat = cfg.seats[0]
    seat.backend, seat.study_tool_calls, seat.session_max_turns, seat.session_max_context_tokens = "claude-code", 3, 2, 0
    seat_dir = cfg.runs_dir / "mid_ind"

    def play():
        return play_turn(cfg, seat, backend=ClaudeCodeBackend(argv_prefix=[sys.executable, fake], projects_dir=projects))

    def user_texts(rep):
        return [json.loads(l)["text"] for l in (rep.run_dir / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
                if json.loads(l)["ev"] == "user"]

    rep1 = play()                                         # study + turn, a new conversation
    assert rep1.ended and rep1.session_turn == 1 and rep1.handoff is None and (seat_dir / "studied.json").exists()
    assert rep1.context_tokens == 5200
    sid1 = rep1.session_id
    (rep1.run_dir).rename(seat_dir / "t020")
    (seat_dir / "notes.md").write_text("Plan: hold the line.", encoding="utf-8")

    monkeypatch.setenv("FAKE_CLAUDE_SCRIPT", json.dumps({"2": [["dom", {"args": "order patrol 213"}],
                                                               ["notes", {"action": "write", "text": "HANDOFF: hold."}]]}))
    rep2 = play()                                         # resumed; the 2nd turn of the conversation: handoff after it
    assert rep2.ended and rep2.session_id == sid1 and rep2.session_turn == 2 and rep2.study_tool_calls == 0
    texts = user_texts(rep2)
    assert "Plan: hold the line." not in texts[0] and "as you saved them at the end of last turn" in texts[0]
    assert texts[1].startswith("## Handoff") and "2 turns in this conversation" in texts[1]
    calls = (rep2.run_dir / "calls.log").read_text()
    assert "order patrol 213  ->  refused (handoff phase)" in calls and "handoff done" in calls
    usage = json.loads((rep2.run_dir / "usage.json").read_text())
    assert usage["handoff"]["ok"] and usage["handoff"]["notes_written"] and usage["session_turn"] == 2
    state = json.loads((seat_dir / "claude_session.json").read_text())
    assert "session_id" not in state and state["previous"] == [sid1]
    assert (seat_dir / "notes.md").read_text() == "HANDOFF: hold."
    assert "Your previous handoff" not in texts[1]                # the first handoff has nothing to compare with
    assert (seat_dir / "handoff.md").read_text() == "HANDOFF: hold."   # the next one is compared with it
    (rep2.run_dir).rename(seat_dir / "t021_played")

    monkeypatch.delenv("FAKE_CLAUDE_SCRIPT")
    rep3 = play()                                         # a new conversation: no study, the handoff pasted
    assert rep3.ended and rep3.session_id != sid1 and rep3.session_turn == 1 and rep3.study_tool_calls == 0
    texts = user_texts(rep3)
    assert len(texts) == 1 and "This is a new conversation" in texts[0] and "HANDOFF: hold." in texts[0]
    metrics = (cfg.runs_dir / "metrics.csv").read_text().splitlines()
    assert metrics[0].split(",").count("handoff") == 1 and "2 turns in this conversation" in metrics[2]


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_operator_inbox_prev_brief_and_restart(cfg):
    """An inbox message reaches one turn only, a standing one every turn; the brief gets last turn's file; a restart
    says how many orders the interrupted attempt left."""
    from dom_agent.operator_inbox import OperatorInbox
    from dom_agent.player import previous_trn
    seat = cfg.seats[0]
    box = OperatorInbox(cfg.runs_dir / "mid_ind")
    box.add("Raid 40 this turn.")
    box.add("Never attack Ermor.", standing=True)
    prev = cfg.runs_dir / "mid_ind" / "t020" / "before" / "mid_ind.trn"
    prev.parent.mkdir(parents=True)
    shutil.copy(SNAPS / "mid_ind.trn", prev)        # stands in for turn 20's file
    assert previous_trn(cfg, "mid_ind", 21) == prev and previous_trn(cfg, "mid_ind", 1) is None
    rep = play_turn(cfg, seat, backend=ScriptedBackend(script=[("dom", {"args": "order patrol 213"})]))
    events = [json.loads(l) for l in (rep.run_dir / "transcript.jsonl").read_text().splitlines()]
    first = [e for e in events if e["ev"] == "user"][0]["text"]
    assert "Raid 40 this turn." in first and "Never attack Ermor." in first
    assert "Since turn" in (rep.run_dir / "brief.md").read_text(encoding="utf-8")
    assert box.read().new == "" and "Raid 40" in (rep.run_dir / "operator.md").read_text()
    # the ledger keeps the patrol; a replay of the turn is a restart and says so
    (cfg.game_dir / "mid_ind.2h").unlink()
    shutil.copy(SNAPS / "t21_00_opened.2h", cfg.game_dir / "mid_ind.2h")
    rep2 = play_turn(cfg, seat, backend=ScriptedBackend(script=[]), force=True)
    events = [json.loads(l) for l in (rep2.run_dir / "transcript.jsonl").read_text().splitlines()]
    first = [e for e in events if e["ev"] == "user"][0]["text"]
    assert "Raid 40" not in first and "Never attack Ermor." in first
    assert "interrupted" in first and "pending: start from `orders list`" in first
    # the first attempt's call log is kept beside the new one (a replay used to delete it)
    assert "order patrol 213" in (rep2.run_dir / "interrupted-1.calls.log").read_text(encoding="utf-8")
    assert "`notes write` takes at most 26,000 characters this turn" in first      # turn 21


def test_earlier_attempts_are_kept_and_counted(tmp_path):
    """foxgame Ulm T90: the replay said "No orders from that attempt are pending" and nothing told whether the seat
    had played at all (it had not: the service died before the turn message was sent)."""
    from dom_agent.player import earlier_attempts, model_calls
    from dom_agent.prompt import turn_message
    run = tmp_path / "t090"
    run.mkdir()
    (run / "calls.log").write_text("2026-12-02T03:32:55  harness: dom init (from turn 89)  ->  ok, turn 90\n",
                                   encoding="utf-8")
    first = earlier_attempts(run)
    assert list(first) == ["interrupted-1.calls.log"] and model_calls(first) == 0
    (run / "interrupted-1.calls.log").write_text(first["interrupted-1.calls.log"], encoding="utf-8")
    (run / "calls.log").write_text("t  harness: dom init\nt  dom show brief  ->  ok\nt  notes read_findings  ->  ok\n",
                                   encoding="utf-8")
    second = earlier_attempts(run)
    assert list(second) == ["interrupted-1.calls.log", "interrupted-2.calls.log"] and model_calls(second) == 2
    never = turn_message("g", 90, "Ulm", "n", 100, restarted=True, pending_orders=0, attempt_calls=0)
    assert "That attempt ended before your first tool call (it never reached you)" in never
    some = turn_message("g", 90, "Ulm", "n", 100, restarted=True, pending_orders=0, attempt_calls=3)
    assert "No orders from that attempt are pending (it ended after 3 of your tool calls" in some
    assert "No orders from that attempt are pending:" in turn_message("g", 90, "Ulm", "n", 100, restarted=True,
                                                                     pending_orders=0)


def test_previous_handoff_and_its_message(tmp_path):
    from dom_agent.player import previous_handoff
    from dom_agent.prompt import handoff_message
    assert previous_handoff(tmp_path, 30) == ""
    d = tmp_path / "t024"
    d.mkdir()
    (d / "usage.json").write_text(json.dumps({"handoff": {"ok": True}}), encoding="utf-8")
    (d / "notes.md").write_text("83: throne lvl 1, ours", encoding="utf-8")
    (tmp_path / "t025").mkdir()                                    # a later turn without a handoff
    assert previous_handoff(tmp_path, 30) == "83: throne lvl 1, ours"
    (tmp_path / "handoff.md").write_text("newer", encoding="utf-8")
    assert previous_handoff(tmp_path, 30) == "newer"
    msg = handoff_message(32, "8 turns", 12000, 12, previous="83: throne lvl 1, ours")
    assert "list in your reply what you removed and why" in msg and "<previous_handoff>\n83: throne" in msg
    assert "Your previous handoff" not in handoff_message(32, "8 turns", 12000, 12)


def test_findings_store(tmp_path):
    from dom_agent.notes import FindingsStore
    f = FindingsStore(tmp_path / "findings.md", max_entry_chars=50)
    assert f.tail() == "" and f.append(3, "  ") .startswith("ERROR")
    assert f.append(3, "cli: mercs empty\nshow mercs at T3") == "finding 1 recorded"
    assert f.append(4, "x" * 51).startswith("ERROR")
    for t in range(5, 25):
        f.append(t, f"decision: hold {t}")
    es = f.entries()
    assert len(es) == 21 and es[0] == "T3: cli: mercs empty\nshow mercs at T3"
    tail = f.tail()
    assert tail.startswith("Your findings file (21 entries; the last 15;") and "T24: decision: hold 24" in tail
    assert "T9: decision" not in tail and "T10: decision" in tail


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_findings_through_the_notes_tool(cfg):
    seat = cfg.seats[0]
    rep = play_turn(cfg, seat, backend=ScriptedBackend(script=[
        ("notes", {"action": "add_finding", "text": "experiment: patrol 213 lowers unrest in 40"}),
        ("notes", {"action": "read_findings", "text": ""}),
        ("notes", {"action": "write", "text": "short notes"})]))
    assert "T21: experiment: patrol 213" in (rep.run_dir / "findings.md").read_text()
    assert "finding 1 recorded" in (rep.run_dir / "calls.log").read_text()
    rep2 = play_turn(cfg, seat, backend=ScriptedBackend(script=[]), force=True)
    first = [json.loads(l) for l in (rep2.run_dir / "transcript.jsonl").read_text().splitlines()
             if json.loads(l)["ev"] == "user"][0]["text"]
    assert first.index("short notes") < first.index("Your findings file (1 entries; all") < first.index("T21: experiment")


# ---- asph1 fixes -------------------------------------------------------------
@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_orders_apply_takes_the_json_in_the_call(cfg):
    """The tool has no stdin: `orders apply -` cannot work, the list is given in the call (asph1 T49)."""
    t = DomTool("van3", "mid_ind", cfg.save_dir)
    r = t.run('orders apply [{"kind": "patrol", "cnr": 213}, {"kind": "defend", "cnr": 105}]')
    assert r.ok and r.envelope["data"]["added"] == 2, r.envelope
    r = t.run('orders apply --check - {"orders": [{"kind": "patrol", "cnr": 213}]}')
    assert r.ok and r.envelope["data"]["ok"] is True
    assert not t._tmp                                            # the temporary files are gone
    r = t.run("orders apply -")
    assert not r.ok and "standard input" in r.error["message"]
    r = t.run("orders apply [{not json")
    assert not r.ok and r.error["code"] == "BAD_ORDER"
    r = t.run("orders list")
    assert [o["kind"] for o in r.envelope["data"]["orders"]] == ["patrol", "defend"]


def test_notes_limit_grows_with_the_game(tmp_path):
    from dom_agent.notes import FindingsStore, NotesStore, notes_limit
    assert [notes_limit(t) for t in (None, 1, 9, 10, 25, 50, 76)] == [20000, 20000, 20000, 23000, 26000, 35000, 41000]
    n = NotesStore(tmp_path / "notes.md", max_chars=notes_limit(40))
    assert n.write("x" * 32000).startswith("notes saved")
    assert n.write("x" * 32001).startswith("ERROR: notes are limited to 32000")
    f = FindingsStore(tmp_path / "findings.md")
    assert f.append(3, "y" * 3000).startswith("finding 1") and f.append(3, "y" * 3001).startswith("ERROR")


def test_finalize_takes_game_over_as_the_end_not_as_a_failed_write(tmp_path):
    from types import SimpleNamespace
    from dom_agent.domtool import DomResult
    from dom_agent.player import TurnLog, TurnReport, _finalize
    over = {"ok": False, "error": {"code": "GAME_OVER", "message": "the game is over: Ulm (60) has won"}}

    class Tool:
        calls = []

        def run(self, args):
            self.calls.append(args)
            env = {"ok": True, "data": {"orders": []}} if args == "orders list" else over
            return DomResult(argv=[], exit_code=0 if env["ok"] else 3, envelope=env, stdout="", stderr="", seconds=0.0)

    sent = []
    session = SimpleNamespace(max_tool_calls=0, tool_calls=0, send=sent.append)
    rep = TurnReport(game="g", nation_file="n", turn=35, run_dir=tmp_path)
    _finalize(rep, Seat(nation_file="n", max_fix_rounds=2), Tool(), session, TurnLog(tmp_path))
    assert rep.outcome == "game_over" and not rep.wrote and sent == [] and Tool.calls == ["orders list", "order end_turn"]


def test_metrics_row_reads_research_from_schools(tmp_path):
    from dom_agent.player import TurnReport, _metrics_row
    cfg = GameConfig(name="g", save_dir=tmp_path, root=tmp_path, seats=[])
    rep = TurnReport(game="g", nation_file="n", turn=3, run_dir=tmp_path)
    snap = {"research": {"schools": [{"school": "alteration", "level": 5}, {"school": "conjuration", "level": 4}],
                         "per_turn": {"estimate": 48}}}
    _metrics_row(cfg, Seat(nation_file="n"), rep, snap)
    head, row = (cfg.runs_dir / "metrics.csv").read_text().splitlines()
    rec = dict(zip(head.split(","), row.split(",")))
    assert rec["research_total"] == "9" and rec["research_per_turn"] == "48"


def test_five_hour_delta_compares_a_seat_with_its_own_last_turn(tmp_path):
    """Two seats on two providers (foxgame_test: Fable 0.66, GLM 0.27): the delta is taken from the seat's own
    previous row, not from whichever seat wrote last."""
    from dom_agent.player import TurnReport, _metrics_row
    cfg = GameConfig(name="g", save_dir=tmp_path, root=tmp_path, seats=[])
    for nf, turn, five in (("mid_marignon", 1, 0.63), ("mid_ulm", 1, 0.27), ("mid_marignon", 2, 0.66)):
        rep = TurnReport(game="g", nation_file=nf, turn=turn, run_dir=tmp_path)
        rep.utilization = {"five_hour": five}
        _metrics_row(cfg, Seat(nation_file=nf), rep, {})
    import csv
    rows = list(csv.DictReader((cfg.runs_dir / "metrics.csv").open(encoding="utf-8")))
    assert rows[1]["five_hour_delta"] == "" and float(rows[2]["five_hour_delta"]) == 0.03


V639 = SNAPS.parents[1] / "games" / "v639_new_t004"


def _v639_cfg(tmp_path):
    g = tmp_path / "save" / "v639new"
    g.mkdir(parents=True)
    for f in V639.iterdir():
        shutil.copy(f, g / f.name)
    return GameConfig(name="v639new", save_dir=tmp_path / "save", seats=[Seat(nation_file="mid_ind", backend="scripted")],
                      root=tmp_path / "home")


@pytest.mark.skipif(not V639.exists(), reason="dom_adapter 6.39 fixtures missing")
def test_play_turn_on_a_639_file(tmp_path):
    """A turn file written by the 6.39 host (tag 640, dom_adapter E69): init, orders and write as on 6.37."""
    cfg = _v639_cfg(tmp_path)
    be = ScriptedBackend(script=[("dom", {"args": "show summary"}), ("dom", {"args": "write"})])
    rep = play_turn(cfg, cfg.seats[0], backend=be)
    assert rep.outcome == "completed" and rep.wrote and rep.ended


@pytest.mark.skipif(not V639.exists(), reason="dom_adapter 6.39 fixtures missing")
def test_unchecked_version_stops_the_seat(tmp_path, monkeypatch):
    from dom_adapter.fileformat import versions
    from dom_agent.player import UnreadableTurnFile
    monkeypatch.setattr(versions, "CHECKED", frozenset({638}))
    cfg = _v639_cfg(tmp_path)
    be = ScriptedBackend(script=[("dom", {"args": "write"})])
    with pytest.raises(UnreadableTurnFile, match="UNCHECKED_FILE_VERSION"):
        play_turn(cfg, cfg.seats[0], backend=be)
    assert not (cfg.runs_dir / "mid_ind" / "t004" / "usage.json").exists()
