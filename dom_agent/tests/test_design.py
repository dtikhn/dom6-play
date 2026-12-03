"""The design run (`domplay design`): the pre-game tool surface, the prompt, the run with the scripted backend,
and the hand-over of the strategy note to the seat's first turn."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import dom_adapter
from dom_agent import prompt
from dom_agent.backend import ScriptedBackend
from dom_agent.config import GameConfig, Seat
from dom_agent.design import (AlreadyDesigned, UnknownNation, design_line, note_for_seat, prepare, resolve_nation,
                              run_design)
from dom_agent.domtool import DesignTool

SNAPS = Path(dom_adapter.__file__).resolve().parents[2] / "tests" / "fixtures" / "snaps" / "t21"
ULM = 60          # MA Ulm, file mid_ulm
FORM = 2206       # Eldest Dwarf: a cheap form of MA Ulm with a known price


NOTE = "# Standing\n## The god\nEldest Dwarf, dormant, E4 S3.\n\n# Opening\n## Why this design\nCheap.\n"


def seat(**kw) -> Seat:
    return Seat(nation_file="", backend="scripted", persistent_session=False, max_tool_calls=20, **kw)


def tool(tmp_path) -> DesignTool:
    return DesignTool("", "mid_ulm", None, nation_id=ULM, out_file=tmp_path / "d" / "mid_ulm.2h")


def test_resolve_nation():
    for text in ("60", "mid_ulm", "MA Ulm", "ma ulm"):
        n = resolve_nation(text)
        assert (n.id, n.stem, n.era) == (ULM, "mid_ulm", 2) and n.label == "MA Ulm (nation 60, file mid_ulm)"
    with pytest.raises(UnknownNation, match="several match"):
        resolve_nation("Ulm")            # three eras have an Ulm
    with pytest.raises(UnknownNation):
        resolve_nation("nowhere")


def test_design_tool_guards(tmp_path):
    t = tool(tmp_path)
    for refused in ("show summary", "order move 1 2", "write", "game new x", "re tree f", "rules"):
        e = t.argv_for(refused)
        assert e["error"]["code"] == "USAGE" and "design run" in e["error"]["message"], refused
    for refused in ("pretender build --form 2206 --out C:/x.2h", "pretender check --file C:/other.json",
                    "pretender build --form 2206 --out=x.2h", "static unit 10 --pretty"):
        assert t.argv_for(refused)["error"]["code"] == "USAGE", refused
    assert t.argv_for("pretender show C:/somewhere/else.2h")["error"]["code"] == "USAGE"     # no file of the model's choice
    assert t.argv_for("pretender show")["error"]["code"] == "NOT_FOUND"                       # nothing built yet
    assert t.argv_for("pretender check --form 2206 --nation 57")["error"]["code"] == "USAGE"  # another nation's god
    assert t.argv_for("dom static unit 10") == ["static", "unit", "10"]
    assert t.argv_for("pretender options") == ["pretender", "options", "--nation", "mid_ulm"]
    assert t.argv_for("pretender bless --paths E4") == ["pretender", "bless", "--paths", "E4", "--nation", "mid_ulm"]
    assert t.argv_for("pretender options --nation 57") == ["pretender", "options", "--nation", "57"]   # reading is free
    assert t.argv_for("pretender check --form 2206 --nation 'MA Ulm'")[-1] == "MA Ulm"
    assert t.argv_for("pretender build --form 2206")[-2:] == ["--out", str(t.out_file)]


def test_design_tool_builds_only_its_own_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DOM6_SAVE", "untouched")
    t = tool(tmp_path)
    assert t.run("static bless --path E --max-cost 2").ok
    r = t.run(f"pretender check --form {FORM} --paths E3")
    assert r.ok and r.data["ok"] and r.data["design"]["nation"]["id"] == ULM
    r = t.run(f"pretender build --form {FORM} --paths E3 --dominion 3")
    assert r.ok and Path(r.data["file"]) == t.out_file and t.out_file.exists()
    assert sorted(p.name for p in t.out_file.parent.iterdir()) == ["mid_ulm.2h", "mid_ulm.json"]
    shown = t.run("pretender show")
    assert shown.ok and shown.data["form"]["id"] == FORM and shown.data["dominion"] == 3
    bad = t.run(f"pretender build --form {FORM} --paths E9S9N9")
    assert not bad.ok and bad.error["code"] == "DESIGN_NOT_LEGAL"
    import os
    assert os.environ["DOM6_SAVE"] == "untouched"      # a design run never moves the process's save dir


def test_design_prompt_has_the_pretender_section_and_the_play_prompt_does_not():
    play, design = prompt.shared_text(), prompt.design_shared_text()
    assert "### Pretender design: `dom pretender`" in design and "pretender build" in design
    assert "### Pretender design" not in play and "## Game folder and headless host" not in play
    for part in ("# Designing a pretender", "# Judging a design", "# Playing well", "## Output format", "## The bless rule",
                 "### Looking things up: `dom static`"):
        assert part in design, part
    assert design.index("# Judging a design") < design.index("# Playing well") < design.index("## Output format")
    for gone in ("## The turn loop", "## Writing: `dom order`", "Dominions6.exe -g", "dom game new", "## Reverse-engineering"):
        assert gone not in design.split("# The dom manual", 1)[1].replace("`dom game new --pretender <file>`", ""), gone
    assert "- Blesses." in design and "incarnate" in design
    assert "## The bless and sacred troops" in play and "`show bless`" in play     # prompts/play/strategy/25_bless.md
    blocks = prompt.design_blocks("Design to win.", nation_file="mid_ulm", national="default")
    assert len(blocks) == 3 and blocks[0]["cache_control"] and blocks[0]["text"] == design
    assert blocks[1]["text"].startswith("# Your nation: the national guide") and "## MA Ulm: pretender and bless" in blocks[1]["text"]
    assert blocks[1]["text"].index("### Weaknesses") < blocks[1]["text"].index("For the designer only") \
        < blocks[1]["text"].index("## MA Ulm: pretender and bless")
    played = prompt.national_text("mid_ulm", "default")                 # the player's guide has no design part
    assert "pretender and bless" not in played.lower() and "For the designer only" not in played
    assert "the nation you design for" in blocks[1]["text"] and blocks[2]["text"].startswith("# Instructions for this seat")
    assert "no national guide" in prompt.design_blocks("", nation_file="late_nowhere", national="default")[1]["text"]


def test_design_message():
    msg = prompt.design_message("MA Ulm (nation 60, file mid_ulm)", 60, '{"rows":[]}', game="15 provinces, 3 AIs")
    assert "${" not in msg and msg.startswith("Design the pretender of MA Ulm (nation 60, file mid_ulm). You have 60 tool calls.")
    assert "15 provinces, 3 AIs" in msg and '{"rows":[]}' in msg and "`manual` tool is available" in msg
    assert "standing part at most 5000 characters" in msg
    bare = prompt.design_message("X", 10, "{}", has_manual=False)
    assert prompt.NO_GAME_TOLD in bare and "no manual tool" in bare


def test_prepare_writes_nothing(tmp_path):
    pre = prepare("mid_ulm", "dry", seat(), "a small map", root=tmp_path)
    assert pre.nation.id == ULM and pre.dir == tmp_path / "designs" / "dry" and not (tmp_path / "designs").exists()
    assert pre.options["total"] == pre.options["shown"] > 50          # every form, not the first page
    assert "a small map" in pre.message and '"sacred"' in pre.message and "Eldest Dwarf" in pre.message


def test_run_design_scripted(tmp_path):
    be = ScriptedBackend(script=[
        ("dom", {"args": "pretender options"}),
        ("dom", {"args": f"pretender check --form {FORM} --paths E4S3 --dominion 4 --scales \"Order 2, Sloth 1\" --awake dormant --bless \"Reinvigoration\""}),
        ("dom", {"args": f"pretender build --form {FORM} --paths E4S3 --dominion 4 --scales \"Order 2, Sloth 1\" --awake dormant --bless \"Reinvigoration\" --name Wieland"}),
        ("notes", {"action": "add_finding", "text": "x"}),
        ("notes", {"action": "write", "text": NOTE})])
    rep = run_design("MA Ulm", "d1", seat(), say="test game", root=tmp_path, backend=be)
    d = tmp_path / "designs" / "d1"
    assert rep.outcome == "completed" and rep.tool_calls == 5 and rep.dir == d and not rep.errors
    assert sorted(p.name for p in d.iterdir()) == ["calls.log", "design.json", "mid_ulm.2h", "prompt.json", "strategy.md",
                                                   "transcript.jsonl", "usage.json"]
    results = be_results(d)
    assert results[3]["is_error"] and "no findings file" in results[3]["text"]
    design = json.loads((d / "design.json").read_text(encoding="utf-8"))
    assert design["nation"] == ULM and design["form"] == FORM and design["awake"] == "dormant" and design["bless"] == "Reinvigoration"
    usage = json.loads((d / "usage.json").read_text(encoding="utf-8"))
    assert usage["outcome"] == "completed" and usage["file"] == "mid_ulm.2h" and usage["design"]["god"] == "Wieland"
    assert usage["design"]["paths"] == "E4S3" and usage["design"]["dominion"] == 4
    assert "Eldest Dwarf (2206), dormant, paths E4S3" in design_line(rep.design)
    # dom_adapter reads the file back as the same design, and its JSON checks clean
    t = DesignTool("", "mid_ulm", None, nation_id=ULM, out_file=d / "mid_ulm.2h")
    back = t.run_harness("pretender", "check", "--file", str(d / "design.json"))
    assert back.ok and back.data["ok"] and back.data["design"]["form"]["id"] == FORM
    prompt_json = json.loads((d / "prompt.json").read_text(encoding="utf-8"))
    assert "test game" in prompt_json["message"] and len(prompt_json["blocks"]) == 2
    with pytest.raises(AlreadyDesigned):
        run_design("MA Ulm", "d1", seat(), root=tmp_path, backend=be)
    again = run_design("MA Ulm", "d1", seat(), root=tmp_path, force=True)      # --backend scripted: the default script
    assert again.outcome == "completed" and again.design["bless"] == []


def test_export_design(tmp_path):
    """`domplay export-design`: the file goes to <save>/newlords/ under the game's naming, first free number."""
    from dom_agent.design import export_design
    with pytest.raises(FileNotFoundError):
        export_design("none", tmp_path / "save", tmp_path)
    run_design("60", "d1", seat(), root=tmp_path)
    lords = tmp_path / "save" / "newlords"
    lords.mkdir(parents=True)
    (lords / "mid_ulm_0.2h").write_bytes(b"the user's own god")
    dest = export_design("d1", tmp_path / "save", tmp_path)
    assert dest == lords / "mid_ulm_1.2h" and dest.read_bytes() == (tmp_path / "designs" / "d1" / "mid_ulm.2h").read_bytes()
    assert (lords / "mid_ulm_0.2h").read_bytes() == b"the user's own god"
    assert export_design("d1", tmp_path / "save", tmp_path) == dest and len(list(lords.iterdir())) == 2   # no second copy


def test_export_design_with_a_password(tmp_path):
    """For a game on a server the exported pretender carries a generated password. It lives in secrets/ only: not
    in the design folder (the model's files), and the design run's own file stays without one."""
    from dom_adapter import pretender as PR
    from dom_adapter.binio.cursor import Reader
    from dom_adapter.fileformat.header import parse_header
    from dom_agent.design import export_design, secrets_file
    run_design("60", "d1", seat(), root=tmp_path)
    src = tmp_path / "designs" / "d1" / "mid_ulm.2h"
    dest = export_design("d1", tmp_path / "save", tmp_path, protect=True)
    pw = json.loads(secrets_file(tmp_path).read_text(encoding="utf-8"))["d1"]
    assert len(pw) == 8 and pw[:4].isalpha() and pw[:4].islower() and pw[4:].isdigit()      # four letters, four digits
    assert parse_header(Reader(dest.read_bytes())).get("password") == pw
    assert not PR.password_set(src.read_bytes()) and PR.set_password(src.read_bytes(), pw) == dest.read_bytes()
    assert PR.read_design(dest)["form"] == PR.read_design(src)["form"]
    assert export_design("d1", tmp_path / "save", tmp_path, protect=True) == dest      # same password, same file
    for f in (tmp_path / "designs").rglob("*"):
        if f.is_file():
            assert pw.encode() not in f.read_bytes(), f


def be_results(d: Path) -> list[dict]:
    return [json.loads(l) for l in (d / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
            if json.loads(l)["ev"] == "tool_result"]


def test_run_design_fix_rounds(tmp_path):
    """No file and no note: the harness says what is missing, twice, then fails the run; a fix in a round is accepted."""
    rep = run_design("60", "empty", seat(), root=tmp_path, backend=ScriptedBackend(batches=[[("dom", {"args": "static bless"})]]))
    assert rep.outcome == "design_failed" and len(rep.errors) == 2 and "no pretender file" in rep.errors[0]
    users = [json.loads(l)["text"] for l in (rep.dir / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
             if json.loads(l)["ev"] == "user"]
    assert len(users) == 3 and all("The design run is not finished" in u and "strategy note is empty" in u for u in users[1:])
    assert json.loads((rep.dir / "usage.json").read_text(encoding="utf-8"))["file"] is None
    fixed = run_design("60", "fixed", seat(), root=tmp_path, backend=ScriptedBackend(batches=[
        [("dom", {"args": f"pretender build --form {FORM}"})],
        [("notes", {"action": "write", "text": "a note without the two parts"})],
        [("notes", {"action": "write", "text": NOTE})]]))
    assert fixed.outcome == "completed" and (fixed.dir / "strategy.md").read_text(encoding="utf-8") == NOTE
    users = [json.loads(l)["text"] for l in (fixed.dir / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
             if json.loads(l)["ev"] == "user"]
    assert "strategy note is empty" in users[1] and "has no standing part" in users[2]
    long = "# Standing\n" + "x" * 5100 +"\n# Opening\nwhy\n"
    over = run_design("60", "long", seat(max_fix_rounds=0), root=tmp_path, backend=ScriptedBackend(batches=[
        [("dom", {"args": f"pretender build --form {FORM}"}), ("notes", {"action": "write", "text": long})]]))
    assert over.outcome == "design_failed" and "the limit is 5000" in over.errors[0]


def test_seat_design_key_and_note(tmp_path):
    from dom_agent.config import _seat_from
    assert Seat(nation_file="mid_ulm").design == "" and _seat_from({"nation_file": "mid_ulm", "design": "designs/d1"}).design == "designs/d1"
    assert note_for_seat(tmp_path, Seat(nation_file="mid_ulm")) == ("", "")
    d = tmp_path / "designs" / "d1"
    d.mkdir(parents=True)
    s = Seat(nation_file="mid_ulm", design="designs/d1")
    with pytest.raises(FileNotFoundError, match="strategy.md"):
        note_for_seat(tmp_path, s)
    (d / "strategy.md").write_text("the plan", encoding="utf-8")
    (d / "mid_man.2h").write_bytes(b"x")
    with pytest.raises(ValueError, match="mid_man.2h"):          # another nation's design
        note_for_seat(tmp_path, s)
    (d / "mid_ulm.2h").write_bytes(b"x")
    assert note_for_seat(tmp_path, s) == ("", "the plan")        # no `# Opening` heading: all of it is shown once
    (d / "strategy.md").write_text(NOTE, encoding="utf-8")
    assert note_for_seat(tmp_path, s) == ("## The god\nEldest Dwarf, dormant, E4 S3.", "## Why this design\nCheap.")
    assert prompt.split_design_note("# Standing (the god)\nA\n# Opening for the first year\nB") == ("A", "B")
    blocks = prompt.system_blocks("Play.", nation_file="mid_ulm", national="default", design_standing="A")
    assert [b["text"].split("\n")[0] for b in blocks] == ["# Playing Dominions 6 through the `dom` CLI",
                                                         "# Your nation: the national guide",
                                                         "# Your pretender: the design note", "# Instructions for this seat"]
    assert blocks[2]["text"].endswith("\n\nA") and "this note is right" in blocks[2]["text"]
    assert len(prompt.system_blocks("Play.", nation_file="mid_ulm", national="default")) == 3
    text = prompt.design_note_text("the plan")
    assert "<design_note>\nthe plan\n</design_note>" in text and prompt.design_note_text(" ") == ""
    assert text in prompt.study_message("g", 1, "Ulm", 60, True, design_note="the plan")
    assert text in prompt.turn_message("g", 1, "Ulm", "", 100, design_note="the plan")
    assert "design_note" not in prompt.turn_message("g", 1, "Ulm", "", 100)


@pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
def test_first_turn_gets_the_design_note_once(tmp_path):
    from dom_agent.player import play_turn
    save, home = tmp_path / "save", tmp_path / "home"
    g = save / "van3"
    g.mkdir(parents=True)
    shutil.copy(SNAPS / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(SNAPS / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in SNAPS.glob("*.map"):
        shutil.copy(m, g / m.name)
    d = home / "designs" / "ind1"
    d.mkdir(parents=True)
    (d / "strategy.md").write_text("# Standing\nThe god casts Spectre at Conjuration 6.\n# Opening\nSleep the god, "
                                   "mass the sacreds.", encoding="utf-8")
    (d / "mid_ind.2h").write_bytes(b"x")
    s = Seat(nation_file="mid_ind", backend="scripted", design="designs/ind1")
    cfg = GameConfig(name="van3", save_dir=save, seats=[s], root=home)

    def first_user(run_dir: Path) -> str:
        return next(json.loads(l)["text"] for l in (run_dir / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
                    if json.loads(l)["ev"] == "user")

    rep = play_turn(cfg, s, backend=ScriptedBackend(script=[("notes", {"action": "write", "text": "my own notes"})]))
    msg = first_user(rep.run_dir)
    assert "Sleep the god, mass the sacreds." in msg and "written before the game by the designer" in msg
    assert "Spectre" not in msg                                   # the standing part is not in the message ...

    def system_text(run_dir: Path) -> str:
        return "\n".join(b["text"] for b in json.loads((run_dir / "prompt.json").read_text(encoding="utf-8"))["blocks"])

    assert "The god casts Spectre at Conjuration 6." in system_text(rep.run_dir)      # ... it is in the system prompt
    assert "Sleep the god" not in system_text(rep.run_dir)
    rep2 = play_turn(cfg, s, backend=ScriptedBackend(script=[]), force=True)     # the seat has notes now: not again
    assert "Sleep the god" not in first_user(rep2.run_dir) and "my own notes" in first_user(rep2.run_dir)
    assert "The god casts Spectre at Conjuration 6." in system_text(rep2.run_dir)     # the standing part: every turn


def test_rivals_reach_the_designer(tmp_path):
    """`--rivals`: a short summary of each expected nation in the system prompt, a line for one without a summary,
    never the designed nation itself; the note format asks how the design plays around them."""
    from dom_agent import prompt
    from dom_agent.design import resolve_rivals
    assert resolve_rivals("mid_ulm, MA Marignon,mid_ulm") == ["mid_ulm", "mid_marignon"]
    pre = prepare("mid_asphodel", "dry", seat(), "a duel", root=tmp_path, rivals="mid_ulm,mid_marignon,mid_asphodel,mid_man")
    text = "\n".join(b["text"] for b in pre.blocks)
    assert "# The nations you expect to meet" in text
    assert "### MA Ulm, Forges of Ulm" in text and "### MA Marignon, Fiery Justice" in text
    assert "### MA Asphodel, Carrion Woods" not in text            # its own nation is not a rival
    assert "No summary for: ma_man" in text
    assert "## Against the rivals" in text                          # the note's section, from the protocol
    assert "# The nations you expect to meet" not in "\n".join(b["text"] for b in prepare("mid_asphodel", "dry", seat(), "", root=tmp_path).blocks)
    for p in sorted((prompt.PROMPTS / "rivals").glob("*.md")):      # every summary stays a glance: short, one nation
        body = p.read_text(encoding="utf-8")
        assert body.startswith("### ") and len(body) < 2600 and "**Bless:**" in body and "**Paths:**" in body, p.name
