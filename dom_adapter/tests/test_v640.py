"""Turn files written by the 6.40 host (RE_LOG E79): one new settings record, otherwise the 6.39 layout."""
from __future__ import annotations

import pytest

from dom_adapter.fileformat import versions
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
from dom_adapter.model.game import load_game

from .conftest import FIXTURES

ULM = FIXTURES / "games" / "v640_ulm_t077" / "mid_ulm.trn"
TAIL = ["mercenaries", "enchantments", "hall_of_fame", "messages", "item_states", "relations", "statistics", "battles"]

pytestmark = pytest.mark.skipif(not ULM.exists(), reason="fixtures missing")


def test_parsed_to_the_end():
    data = ULM.read_bytes()
    doc = parse_document(data, parse_body)
    assert doc.version == 641
    names = [getattr(c, "kind", None) or getattr(c, "name", None) for c in doc.body.children]
    assert names[-8:] == TAIL, names
    assert doc.serialize(recompute_checksum=False) == data
    gs = load_game(ULM)
    assert not [w for w in gs.warnings if w["code"] in ("TURN_FILE_PARTLY_READ", "UNCHECKED_FILE_VERSION")]
    assert gs.game_info()["game_version"] == "6.40"


def test_settings_list():
    doc = parse_document(ULM.read_bytes(), parse_body)
    settings = next(c for c in doc.body.children if getattr(c, "kind", None) == "settings")
    lst = next(c for c in settings.children if getattr(c, "kind", None) == "list_641")
    assert [f.value for f in lst.children] == [1377, 1399, 1398, 1396, 1345, 1338, 1334, 1333, 0]
    assert settings.get("version_string") == "version 6.40"


def test_versions():
    assert versions.game_version(641) == "6.40" and versions.checked(641)
    assert versions.rival_info_hidden(641)
