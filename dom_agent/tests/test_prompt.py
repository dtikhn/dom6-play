"""The prompts: the shared system text (protocol, playing well, the dom manual), the seat block, the study and
turn messages, and the host report in the turn message."""
from __future__ import annotations

import re

from dom_agent.prompt import (PROMPTS, docs_dir, host_report, protocol_path, shared_text, strategy_files,
                              system_blocks, turn_message)

HOST = {
    "turn_before": 15, "turn_after": 16,
    "rejected_orders": [
        {"who": "Tulka the Ktonian Reanimator", "order": 1, "kind": "move", "lnr": 13, "myland": 1, "myfort": 1, "lab": 0, "sneaking": 0,
         "candidates": [{"file": "late_agartha", "cnr": 15, "location": 13, "written": {"kind": "move", "cnr": 15, "province": 7}}],
         "why": ["the destination was not reachable for this commander"]},
        {"who": "Hou Ji the Celestial Master", "order": 1, "kind": "move", "lnr": 3, "myland": 1, "myfort": 1, "lab": 0, "sneaking": 0,
         "candidates": [{"file": "late_tienchi", "cnr": 20, "location": 3, "written": {"kind": "move", "cnr": 20, "province": 2}}],
         "why": ["the destination was not reachable for this commander"]},
        {"who": "Freak Rider the Freak Lord", "order": 4, "kind": "research", "lnr": -7, "myland": 0, "myfort": 0, "lab": 0, "sneaking": 0,
         "candidates": [{"file": "late_agartha", "cnr": 87, "location": -7, "written": {"kind": "research", "cnr": 87}}],
         "why": ["the commander is not in any province"]},
        {"who": "Nobody the Unknown", "order": 1, "kind": "move", "lnr": 5, "myland": 1, "myfort": 0, "lab": 0, "sneaking": 0,
         "candidates": [], "why": ["the destination was not reachable for this commander"]},
    ],
    "illegal_recruits": [
        {"what": "commander", "name": "Ktonian Reanimator", "province": 13, "liberal": 0, "nation": 102, "file": "late_agartha",
         "written": {"kind": "recruit", "province": 13, "unit": 2456, "count": 1}, "why": ["not recruitable there"]},
        {"what": "troop", "name": "Baculite", "province": 34, "liberal": 1, "nation": 109, "file": "late_tienchi", "written": None, "why": []},
    ],
    "cheat_warnings": [{"who": "Agartha", "gold": 300, "gems": 0, "items": 0}],
    "illegal_moves": [{"who": "Gunderik the Earth Reader", "player": 102, "sneak": 0},
                      {"who": "Hou Ji the Celestial Master", "player": 109, "sneak": 1}],
    "cd_key_violations": [], "stale_nations": [], "stale_names": [],
}


def test_host_report_filters_to_the_seat():
    text = host_report(HOST, "late_agartha", nation_id=102, nation_name="Agartha")
    assert "turn 15" in text
    assert "REJECTED: Tulka the Ktonian Reanimator (cnr 15) in province 13, fort, no lab: `move` to province 7." in text
    assert "Freak Rider the Freak Lord (cnr 87)" in text and "not in any province" in text
    assert "not on the map" in text and "give it no orders until then" in text    # the not-on-map explanation
    assert text.count("not on the map") == 1                                       # only for the location -7 one
    assert "MOVE REMOVED: the host judged Gunderik the Earth Reader's move order illegal" in text
    assert "Hou Ji" not in text
    assert "Hou Ji" not in text and "Nobody" not in text          # the other seat's, and an unmatched name
    assert "RECRUIT DROPPED: Ktonian Reanimator (unit 2456), 1 queued in province 13" in text
    assert "Baculite" not in text
    assert "gold 300" in text                                    # the host corrected this nation's treasury
    assert "pending" not in text.lower()


def test_host_report_says_when_everything_went_through():
    clean = dict(HOST, rejected_orders=[], illegal_recruits=[], cheat_warnings=[], illegal_moves=[])
    text = host_report(clean, "late_agartha", nation_id=102, nation_name="Agartha")
    assert "rejected none of your orders of turn 15" in text and "executed every order" not in text
    assert "moves arrived" in text


def test_host_report_when_the_seat_was_skipped():
    skipped = dict(HOST, rejected_orders=[], illegal_recruits=[], cheat_warnings=[], illegal_moves=[],
                   cd_key_violations=[{"nation": 102, "orders_executed": False, "same_serial_as": [109]}], stale_nations=[102])
    text = host_report(skipped, "late_agartha", nation_id=102, nation_name="Agartha")
    assert "NOT executed" in text and "stale" in text


def test_turn_message_carries_the_report():
    rep = host_report(HOST, "late_agartha", nation_id=102, nation_name="Agartha")
    msg = turn_message("cc20", 16, "Agartha", "my notes", 100, host_report=rep)
    assert msg.index("my notes") < msg.index("Tulka")         # notes first, then what the host did, then the directive
    assert turn_message("cc20", 16, "Agartha", "", 100) .count("host") == 0


def test_shared_text_drops_what_a_seat_cannot_use():
    """The install lines, `dom game` and the RE commands are not for the player; the envelope format is."""
    raw_manual = (docs_dir() / "MANUAL.md").read_text(encoding="utf-8")
    raw_agent = protocol_path().read_text(encoding="utf-8")
    text = shared_text()
    assert "## Setup" not in text and "pip install" not in text and "set DOM6_SAVE" not in text
    assert "## Output format" in text and "schema_version" in text and "Exit codes" in text
    assert "## Game folder and headless host" not in text and "Dominions6.exe -g" not in text   # the orchestrator's section
    assert "## Reverse-engineering commands" not in text and "## The turn loop" in text
    assert "Every command takes either `--trn" not in text and "`--pretty` (before the subcommand)" not in text
    assert "## Your two tools" not in text
    assert "## Your tools" in text and "## Game rules the data does not show" in text   # protocol + MANUAL
    assert "### Looking things up: `dom static`" in text
    raw_strategy = sum(len(f.read_text(encoding="utf-8")) for f in strategy_files())
    assert len(text) - raw_strategy < len(raw_agent) + len(raw_manual)          # the manual is trimmed
    if "the conversation does not." in raw_agent:
        assert "the conversation does not" in text                 # a fresh conversation every turn: AGENT.md is right
        assert "the conversation does not" not in shared_text(persistent=True)
    assert shared_text(persistent=True) != text or "the conversation does not." not in raw_agent


def test_study_message_from_templates():
    """prompts/study/: the template is filled completely, with the manual or the no-manual variant of step 1."""
    from dom_agent.prompt import study_message
    with_manual = study_message("g", 3, "Ind (nation 67)", 60, True)
    without = study_message("g", 3, "Ind (nation 67)", 60, False)
    for text in (with_manual, without):
        assert "${" not in text and text.startswith("Game g. You are Ind (nation 67). Before your first turn (turn 3)")
        assert "up to 60 tool calls" in text and "2. **The game data**" in text and "3. **The `dom` CLI" in text
    assert "Use the `manual` tool" in with_manual and "no manual tool" in without


def test_prompt_folders_and_personas():
    """prompts/play, prompts/study and prompts/persona; every persona a game file names resolves."""
    from dom_agent.config import load_config
    from dom_agent.prompt import PROMPTS, system_blocks
    assert {p.name for p in PROMPTS.iterdir() if p.is_dir()} >= {"play", "study", "persona"}
    assert system_blocks("", persistent=True)[1]["text"].startswith("# One conversation for several turns")
    root = PROMPTS.parent
    for game in sorted((root / "games").glob("*.toml")):
        cfg = load_config(game, root)
        for seat in cfg.seats:
            if seat.persona and "\n" not in seat.persona:
                assert seat.persona.startswith("prompts/persona/"), (game.name, seat.persona)
            seat.persona_text(root)   # raises when a named file is missing


def test_strategy_sits_between_protocol_and_manual():
    """prompts/play/strategy/*.md form "Playing well", in filename order, after the protocol and before the manual."""
    text = shared_text()
    proto, play, manual = text.index("## How one turn goes"), text.index("# Playing well"), text.index("# The dom manual")
    assert proto < play < manual
    files = strategy_files()
    assert [f.name for f in files] == sorted(f.name for f in files) and len(files) >= 6
    heads = [f.read_text(encoding="utf-8").splitlines()[0] for f in files]
    pos = [text.index(h + "\n", play) for h in heads]     # search after "Playing well": the notes example reuses names
    assert pos == sorted(pos) and all(play < p < manual for p in pos)
    for f in files:
        body = f.read_text(encoding="utf-8")
        assert body.startswith("## ") and "${" not in body, f.name


def test_commands_named_in_prompts_exist_in_the_manual():
    """Every `show X`, `order X`, `static X`, `orders X` or `pretender X` a prompt names is a command of the dom
    manual the seat sees (the play prompt's manual, or the design run's for `pretender`), so the prompts do not
    drift from the CLI."""
    from dom_agent.prompt import design_manual_text
    manual = shared_text().split("# The dom manual", 1)[1] + design_manual_text()
    named, missing = set(), set()
    for p in PROMPTS.rglob("*.md"):
        for span in re.findall(r"`([^`\n]+)`", p.read_text(encoding="utf-8")):
            m = re.match(r"(?:dom )?(show|order|orders|static|pretender)\s+([a-z_]+)", span)
            if m:
                named.add(m.groups())
    for group, sub in named:
        if not re.search(rf"[`|](?:dom )?(?:{group} )?{sub}\b", manual):    # also `dom orders list|remove <n>|clear`
            missing.add(f"{group} {sub}")
    assert len(named) > 30 and not missing, sorted(missing)


def test_seat_block_lines_for_seat_settings():
    """The protocol says --allow-unconfirmed is unavailable; a seat that allows it, or shows `_unconfirmed`
    fields, gets a line saying so. Other seats get the persona alone."""
    assert system_blocks("Play to win.")[-1]["text"] == "# Instructions for this seat\n\nPlay to win."
    assert len(system_blocks("")) == 1
    exp = system_blocks("Learn.", allow_unconfirmed=True, show_unconfirmed=True)[-1]["text"]
    assert exp.startswith("# Instructions for this seat\n\nLearn.")
    assert "Unconfirmed orders are enabled for this seat" in exp and "Raw fields are shown to this seat" in exp
    only = system_blocks("", allow_unconfirmed=True)
    assert len(only) == 2 and "Raw fields" not in only[-1]["text"] and "Unconfirmed orders" in only[-1]["text"]
    assert "unless the instructions for your seat say so" in protocol_path().read_text(encoding="utf-8")


def test_turn_message_carries_the_checklist():
    msg = turn_message("g", 5, "Ind", "my notes", 100, directive="take 12", host_report="REPORT")
    assert msg.index("my notes") < msg.index("REPORT") < msg.index("Before you `write`") < msg.index("take 12")
    assert "show castable" in msg and "mage scripts" in msg


def test_every_persona_file_loads():
    from dom_agent.config import Seat
    personas = sorted((PROMPTS / "persona").glob("*.md"))
    assert {"minmax.md", "roleplay.md", "experimentator.md", "against_human.md"} <= {p.name for p in personas}
    for p in personas:
        text = Seat(nation_file="x", persona=f"prompts/persona/{p.name}").persona_text(PROMPTS.parent)
        assert text.strip() and "${" not in text, p.name


def test_national_guide_block(tmp_path, monkeypatch):
    """prompts/national/<set>/<era>_<nation>.md: the guide is a block of its own after the shared (cached) block and
    before the seat block; a nation without one gets a warning instead; no set, no block."""
    from dom_agent import prompt
    from dom_agent.config import Seat
    assert [prompt.national_name(n) for n in ("mid_ulm", "early_ermor", "late_tienchi", "odd")] == [
        "ma_ulm", "ea_ermor", "la_tienchi", "odd"]
    assert Seat(nation_file="mid_ulm").national == "default"
    assert prompt.national_path("mid_ulm").exists()                     # the first guide: MA Ulm, in the default set
    blocks = system_blocks("Play to win.", persistent=True, nation_file="mid_ulm", national="default")
    assert len(blocks) == 4 and blocks[0]["text"] == shared_text(True)   # the cache block does not change
    assert blocks[2]["text"].startswith("# Your nation: the national guide") and "## MA Ulm" in blocks[2]["text"]
    assert blocks[3]["text"].startswith("# Instructions for this seat")
    missing = system_blocks("", nation_file="late_nowhere", national="default")
    assert len(missing) == 2 and "no national guide" in missing[1]["text"] and "la_nowhere" in missing[1]["text"]
    assert len(system_blocks("", nation_file="mid_ulm", national="")) == 1          # the layer switched off
    monkeypatch.setattr(prompt, "PROMPTS", tmp_path)                    # another set is another folder
    (tmp_path / "national" / "experimental").mkdir(parents=True)
    (tmp_path / "national" / "experimental" / "ma_ulm.md").write_text("## Odd Ulm\n", encoding="utf-8")
    assert "## Odd Ulm" in prompt.national_text("mid_ulm", "experimental")
    assert "no national guide" in prompt.national_text("mid_ulm", "default")


def test_national_guides_are_guides():
    """Every guide is named <ea|ma|la>_<nation>.md, starts with a `## ` heading and has no placeholders."""
    guides = sorted((PROMPTS / "national").glob("*/*.md"))
    assert guides
    for g in guides:
        body = g.read_text(encoding="utf-8")
        # a mod's own nation is named like the game names its files: modnat_<id>.md
        assert re.fullmatch(r"((ea|ma|la)_[a-z_]+|modnat_\d+)\.md", g.name) and body.startswith("## ") and "${" not in body, g


def test_turn_message_states_the_horizon():
    msg = turn_message("g", 5, "Ind", "", 100, horizon="about 100 turns")
    assert msg.splitlines()[0].endswith("How long the game runs: about 100 turns. The way to win is in the brief's Thrones block.")
    assert "How long" not in turn_message("g", 5, "Ind", "", 100)


def test_horizon_from_the_game_file(tmp_path):
    from dom_agent.config import DEFAULT_HORIZON, load_config
    (tmp_path / "games").mkdir()
    (tmp_path / "games" / "a.toml").write_text('[game]\nname = "a"\nhorizon = "60 turns"\n', encoding="utf-8")
    (tmp_path / "games" / "b.toml").write_text('[game]\nname = "b"\n', encoding="utf-8")
    assert load_config("a", root=tmp_path).horizon == "60 turns"
    assert load_config("b", root=tmp_path).horizon == DEFAULT_HORIZON


def test_prompts_point_at_the_new_commands():
    """ulm60 follow-up (plan 9 §2.6): thrones, scouting the neighbours, mage summons, bulk orders."""
    text = shared_text()
    for needle in ("### How the game is won", "show thrones", "show summons --mages", "unseen next",
                   "setup 28,63 --like 18", "static items --boosts D", "write it\ndown as unexplained"):
        assert needle in text, needle
    assert "throne_level`) and the scout report" not in text


def test_against_human_persona_stands_alone():
    """A game with people or other LLM seats: the file is the seat's persona and carries its own note on the CLI."""
    from dom_agent.config import Seat
    text = Seat(nation_file="x", persona="prompts/persona/against_human.md").persona_text(PROMPTS.parent)
    assert "supercombatants" in text and "Do not expect the same army again" in text and "`dom` CLI is young" in text
