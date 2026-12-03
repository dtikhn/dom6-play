"""Scales reach the agent as the game shows them: a pole name and a level, never a signed number (ai40: Ulm's
`"prod": -3` was read as Sloth 3 for forty turns)."""
import json
from pathlib import Path

from dom_adapter.cli.main import main
from dom_adapter.model.scales import scale_label, scales_text
from dom_adapter.staticdata.decode import abilities, decode_site, is_ability_column
from dom_adapter.staticdata.loader import STATIC

TRN = Path(__file__).parent / "fixtures" / "games" / "ai40_t040" / "mid_ulm.trn"
ULM = "Order 2, Productivity 3, Cold 1, Growth 2, Misfortune 2, Drain 2"


def test_labels():
    assert scale_label("prod", -3) == "Productivity 3" and scale_label("prod", 3) == "Sloth 3"
    assert scale_label("drain", 0) == "Magic 0" and scale_label("cold", -1) == "Heat 1" and scale_label(2, 1) == "Cold 1"
    assert scales_text({"order": -2, "prod": -3, "cold": 1, "growth": -2, "luck": 2, "drain": 2}) == ULM
    assert scales_text({"turmoil": -1, "sloth": 0}, skip_neutral=True) == "Order 1"


def test_cli_never_prints_signed_scales(capsys):
    assert main(["show", "--trn", str(TRN), "nations"]) == 0
    nations = json.loads(capsys.readouterr().out)["data"]
    assert next(n for n in nations if n["name"] == "Ulm")["pretender"]["scales"] == ULM
    assert main(["show", "--trn", str(TRN), "province", "49"]) == 0
    scales = json.loads(capsys.readouterr().out)["data"]["scales"]
    assert isinstance(scales, str) and "-" not in scales and scales.count(",") == 5


def test_site_scales():
    law = next(r for r in STATIC.sites.values() if r["name"] == "The Throne of Law")
    assert decode_site(law)["scales"] == "Order 1"


def test_every_ability_column_has_a_label():
    """A data refresh must not bring raw column names back (tools/build_ability_glossary.py adds the rows)."""
    used = {k for r in STATIC.units.values() for k, v in r.items() if is_ability_column(k) and v not in (None, "", "0")}
    assert not used - set(STATIC.abilities)
    for r in STATIC.units.values():
        labels, notes = abilities(r)
        assert all(any(t.startswith(k) for t in labels) for k in notes)
