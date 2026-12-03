"""The operator inbox: new messages once, standing ones every turn, hand edits survive."""
from __future__ import annotations

from datetime import datetime

from dom_agent.operator_inbox import OperatorInbox, operator_text
from dom_agent.prompt import turn_message

NOW = datetime(2026, 11, 14, 18, 20)


def test_new_once_standing_kept(tmp_path):
    box = OperatorInbox(tmp_path)
    assert not box.read()
    box.add("Hold 83 at any cost.", turn=57, now=NOW)
    box.add("The game runs to turn 120.", standing=True, now=NOW)
    d = box.read()
    assert d.new.startswith("### 2026-11-14 18:20, game turn 57") and "Hold 83" in d.new
    assert "turn 120" in d.standing and "Hold 83" not in d.standing
    run_dir = tmp_path / "t057"
    box.mark_delivered(d.new, 57, run_dir)
    after = box.read()
    assert after.new == "" and "turn 120" in after.standing
    assert "Hold 83" in box.done.read_text() and "Hold 83" in (run_dir / "operator.md").read_text()


def test_message_added_during_the_turn_stays(tmp_path):
    box = OperatorInbox(tmp_path)
    box.add("first", now=NOW)
    taken = box.read().new
    box.add("second, written while the turn was played", now=NOW)
    box.mark_delivered(taken, 5)
    left = box.read().new
    assert "second" in left and "first" not in left


def test_hand_written_file(tmp_path):
    (tmp_path / "operator.md").write_text("# mine\n\n## New\nTake 12 next.\n\n## Standing\nNo attacks on Man.\n",
                                          encoding="utf-8")
    box = OperatorInbox(tmp_path)
    d = box.read()
    assert d.new == "Take 12 next." and d.standing == "No attacks on Man."
    box.mark_delivered(d.new, 3)
    text = (tmp_path / "operator.md").read_text()
    assert text.startswith("# mine") and "Take 12" not in text and "No attacks on Man." in text


def test_turn_message_places_operator_text_last():
    msg = turn_message("g", 5, "Ind", "my notes", 100, directive="take 12", standing="no attacks on Man")
    assert msg.index("Before you `write`") < msg.index("no attacks on Man") < msg.index("take 12")
    assert "Standing instructions from the operator" in msg and "Message from the operator (new this turn)" in msg
    assert operator_text("", "") == ""
