"""Pretender design, read side: a nation's forms and rules, pretender files as designs, point breakdown (plans/17 B)."""
import json
from pathlib import Path

from dom_adapter import pretender as PR
from dom_adapter.cli.main import main

LORDS = Path(__file__).parent / "fixtures" / "newlords"


def _run(capsys, *argv):
    assert main(list(argv)) == 0
    return json.loads(capsys.readouterr().out)


def test_read_design():
    d = PR.read_design(LORDS / "mid_ulm_0.2h")
    assert d["nation"] == 60 and d["form"] == 501 and d["name"] == "Odin"
    assert d["paths"] == {"S": 3, "D": 4, "N": 4, "G": 1} and d["dominion"] == 4 and d["awake"] == 1
    assert d["bless"].count(63) == 4
    assert PR.read_design(LORDS / "mid_pythium_0.2h")["awake"] == 2
    assert PR.read_design(LORDS / "mid_ind_1.2h")["dominion"] == 9


def test_breakdown_fits_a_form_with_a_listed_price():
    # Azure Dragon of the East is the one fixture form whose price is in the data (200, 20 cheaper for T'ien Ch'i):
    # the manual's prices leave 9 points, a believable remainder for a finished design
    b = PR.breakdown(PR.read_design(LORDS / "late_tienchi_1.2h"))
    assert b["magic"] == -200 and b["dominion"] == -21 and b["form_cost"] == 200 and b["points_left"] == 9
    assert b["bless_points"] == {"have": 9, "spent": 9}


def test_bless_points_never_overspent_on_current_files():
    for f in ("mid_ulm_0", "early_arcoscephale_0", "early_muspelheim_0", "late_agartha_0", "mid_ind_0", "mid_ind_1"):
        b = PR.breakdown(PR.read_design(LORDS / f"{f}.2h"))["bless_points"]
        assert b["spent"] == b["have"], f


def test_forms_and_rules():
    ids = PR.form_ids(60)
    assert 501 in ids and 134 not in ids and len(ids) > 30
    assert PR.form(501, 60)["start_dominion"] == 3 and PR.form(501, 60)["new_path_cost"] == 40
    assert PR.form(3929, 109)["cheaper_by"] == 20
    assert PR.nation_rules(67)["bless_points"] == 2 and PR.nation_rules(34)["prefers"] == {"scale": "cold", "level": 2}


def test_cli(capsys):
    d = _run(capsys, "pretender", "show", str(LORDS / "mid_ulm_0.2h"))["data"]
    assert d["awake"] == "dormant" and d["scales"].startswith("Order 2, Productivity 3") and d["points"]["left_for_form"] == 329
    o = _run(capsys, "pretender", "options", "--nation", "60")["data"]
    assert o["budget"] == 450 and any(r[1] == "Allfather" for r in o["rows"])
    b = _run(capsys, "pretender", "bless", "--paths", "S3D4N4G1")["data"]
    assert b["bless_points"] == 8 and all(r[3] <= 8 for r in b["rows"]) and not any(r[1] == "Regeneration" for r in b["rows"])


def test_points_left_match_the_design_screen():
    """The user's Hinnom Demilich "Shriek" (2026-11-14): 3 points left awake, 153 dormant, 353 imprisoned."""
    for i, left in ((0, 3), (1, 153), (2, 353)):
        b = PR.breakdown(PR.read_design(LORDS / f"early_gath_{i}.2h"))
        assert b["form_cost"] == 170 and b["points_left"] == left, i
    # the user's other finished 6.37 designs come out legal with a small remainder
    for f in ("mid_ulm_0", "early_arcoscephale_0", "early_muspelheim_0", "late_agartha_0", "late_tienchi_1"):
        r = PR.check(PR.read_design(LORDS / f"{f}.2h"))
        assert r["ok"] and 0 <= r["design"]["points"]["points_left"] < 20, f


def test_check_from_flags(capsys):
    ok = _run(capsys, "pretender", "check", "--nation", "17", "--form", "Demilich", "--paths", "S3N3G2B3", "--dominion", "5",
              "--scales", "Order 2, Productivity 1, Heat 3, Death 1, Misfortune 2, Magic 2", "--bless",
              "Strength of the Flesh, Poison Resistance, Forest Survival, Undying, Resilient, Heroism")["data"]
    assert ok["ok"] and ok["design"]["points"]["points_left"] == 3 and ok["design_json"]["paths"] == "S3D3N3G2B3"
    bad = _run(capsys, "pretender", "check", "--nation", "60", "--form", "501", "--paths", "S5N4", "--dominion", "6",
               "--scales", "Order 3, Productivity 3, Drain 3", "--bless", "Regeneration, 2x Unaging")["data"]
    codes = {e["code"] for e in bad["errors"]}
    assert not bad["ok"] and codes == {"SCALE_LIMIT", "BLESS_PATH_TOO_LOW", "BLESS_NOT_STACKABLE", "BLESS_SCALE_REQ",
                                       "BLESS_POINTS_OVER", "DESIGN_OVER_BUDGET"}
    # Ulm's own limits: Productivity 3 and Drain 3 are allowed, Order 3 is not
    assert [e["message"] for e in bad["errors"] if e["code"] == "SCALE_LIMIT"] == \
        ["Order 3: the limit for this nation and form is Order 2"]


def test_rebuild_is_byte_identical():
    """Every 6.37 pretender file of the user's, rebuilt from its decoded design (same age), equals the file the
    game wrote; only the commander's unit number, which the game counts up per saved file, is set to 0."""
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    done = 0
    for f in sorted(LORDS.glob("*.2h")):
        doc = parse_document(f.read_bytes(), parse_body)
        if doc.version != 638 or "modnat" in f.name or f.name == "late_tienchi_0.2h":
            continue          # older versions and mod forms
        age = doc.body.child("unit").get("unk_66") & 0xFFFF
        doc.body.child("commander").set("unit_id", 0)
        assert PR.build_file(PR.read_design(f), age=age) == doc.serialize(), f.name
        done += 1
    assert done >= 18


def test_build_cli(capsys, tmp_path):
    out = tmp_path / "mid_ulm_9.2h"
    args = ["--nation", "60", "--form", "251", "--name", "Probus", "--paths", "S5E4F2", "--dominion", "6", "--scales",
            "Order 2, Productivity 3, Misfortune 1, Drain 2, Cold 1", "--bless", "Magic Resistance, Reinvigoration, Far Caster"]
    r = _run(capsys, "pretender", "build", *args, "--out", str(out))["data"]
    assert r["design"]["points"]["points_left"] == 7
    d = PR.read_design(out)
    assert d["name"] == "Probus" and d["paths"] == {"F": 2, "E": 4, "S": 5} and d["dominion"] == 6 and sorted(d["bless"]) == [35, 44, 47]
    assert json.loads(out.with_suffix(".json").read_text())["bless"] == "Reinvigoration, Magic Resistance, Far Caster"
    assert _run(capsys, "pretender", "check", "--file", str(out.with_suffix(".json")))["data"]["ok"]
    # an illegal design writes nothing
    assert main(["pretender", "build", *args[:-1], "Regeneration", "--out", str(tmp_path / "bad.2h")]) != 0
    assert not (tmp_path / "bad.2h").exists()
    # a form with a starting item is written from the plain template (the game adds the item itself, E48)
    assert main(["pretender", "build", "--nation", "60", "--form", "2803", "--out", str(tmp_path / "worm.2h")]) == 0
    assert PR.read_design(tmp_path / "worm.2h")["form"] == 2803
    capsys.readouterr()


def test_options_for_a_designer(capsys):
    """dom_agent's requests (2026-11-14): nation by name, sacred units and priests, unbuildable forms marked."""
    assert PR.find_nation("MA Ulm") == (60, []) and PR.find_nation("mid_ulm") == (60, []) and PR.find_nation("60") == (60, [])
    assert PR.find_nation("Ulm") == (None, [13, 60, 101])
    o = _run(capsys, "pretender", "options", "--nation", "mid_marignon")["data"]
    sac = o["sacred"]
    assert o["nation"] == "Marignon" and "135 Knight of the Chalice (holy cost 1)" in sac["recruit, every fort"]
    # the Eternal Knight needs a magic site that has to be found: not a capital recruit (it read "capital only")
    rare = next(k for k in sac if "The Holy Crypt of Anre" in k)
    assert sac[rare] == ["366 Eternal Knight (holy cost 1)"] and "recruit, capital only" not in sac
    assert any(t.startswith("583 Cardinal H4") for t in sac["priests"])
    assert sac["summons"][0] == "3870 Angel of the Host x1: 477 Contact Angel of the Host, Conj 5, S3, 7S"
    notes = {r[1]: r[8] for r in o["rows"]}
    assert not any("cannot be built" in n for n in notes.values())
    priced = _run(capsys, "pretender", "check", "--file", str(LORDS / "mid_ulm_0.2h"))["data"]["design"]["points"]
    assert "hypothes" not in priced["evidence"] and "not known" not in priced["evidence"]
    rec = _run(capsys, "static", "recruits", "61")["data"]["recruits"]["fort_commanders"]
    assert next(u for u in rec if u["name"] == "Inquisitor")["priest"] == 2


def test_sacred_sources(capsys):
    """User 2026-11-14: sacreds are capital-only or every-fort recruits, summons (with the research level) and
    sometimes free arrivals."""
    rows = _run(capsys, "pretender", "sacred", "--nation", "early_mictlan")["data"]["rows"]
    by = {r[1]: r for r in rows}
    assert by["Jaguar Warrior"][3:5] == ["recruit", "every fort"] and by["Eagle Warrior"][4] == "capital only"
    assert by["Jaguar Toad"][3:7] == ["summon", "504 Summon Jaguar Toads", "Conj 1", "N1H1, 2N"]
    assert not any("Mictlan Priest" in r[1] for r in rows)                      # priests only with --priests
    assert any("Mictlan Priest" in r[1] for r in _run(capsys, "pretender", "sacred", "--nation", "early_mictlan", "--priests")["data"]["rows"])
    ctis = PR.sacred_sources(PR.find_nation("early_ctis")[0])
    free = [r for r in ctis if r["source"] == "free"]
    assert free and free[0]["unit"] == "Sacred Serpent" and "temple" in free[0]["how"]
    assert not [r for r in PR.sacred_sources(60) if r["kind"] == "troop"]       # MA Ulm has no sacred troops


def test_password_is_set_and_never_shown(capsys, tmp_path, monkeypatch):
    """Plan 18 A1.3: a pretender for a game server gets a password from the environment or a file; no output of the
    CLI contains it, and a file without one says so."""
    import io
    from contextlib import redirect_stdout
    from dom_adapter.binio.cursor import Reader
    from dom_adapter.fileformat.header import parse_header
    secret = "Zq7-harbour-93"
    monkeypatch.setenv("TEST_GOD_PW", secret)
    out = tmp_path / "mid_ulm_9.2h"
    args = ["--nation", "60", "--form", "2803"]
    printed = io.StringIO()
    with redirect_stdout(printed):
        assert main(["pretender", "build", *args, "--out", str(out), "--password-env", "TEST_GOD_PW"]) == 0
        assert main(["pretender", "show", str(out)]) == 0
        assert main(["pretender", "password", str(out)]) == 0
        assert main(["re", "tree", str(out)]) == 0
        assert main(["--pretty", "re", "tree", str(out)]) == 0
    text = printed.getvalue()
    assert secret not in text and '"password_set": true' in text and "<set>" in text
    assert parse_header(Reader(out.read_bytes())).get("password") == secret
    assert PR.read_design(out)["form"] == 2803                         # still the same pretender
    plain = tmp_path / "plain.2h"
    assert main(["pretender", "build", *args, "--out", str(plain)]) == 0
    assert PR.set_password(plain.read_bytes(), secret) == out.read_bytes()   # only the password differs
    capsys.readouterr()
    assert _run(capsys, "pretender", "show", str(plain))["data"]["password_set"] is False
    pw_file = tmp_path / "pw.txt"
    pw_file.write_text("other-word\n", encoding="utf-8")
    assert _run(capsys, "pretender", "password", str(plain), "--password-file", str(pw_file))["data"] == {
        "file": str(plain), "password_set": True, "changed": True}
    assert _run(capsys, "pretender", "password", str(plain), "--clear")["data"]["password_set"] is False
    for bad in ("", "x" * 40, "pąssword"):
        monkeypatch.setenv("TEST_GOD_PW", bad)
        assert main(["pretender", "password", str(plain), "--password-env", "TEST_GOD_PW"]) == 2
    capsys.readouterr()
