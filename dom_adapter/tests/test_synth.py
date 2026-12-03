"""`.2h` synthesis from the `.trn`: byte-identical to the GUI's own file."""
from __future__ import annotations

import pytest

from dom_adapter.binio import checksum as cks
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
from dom_adapter.fileformat.twoh import SynthError, build_2h, summary, synthesize_2h
from dom_adapter.model.game import GameState, load_game
from dom_adapter.orders.apply import apply_orders

from .conftest import FIXTURES
from .test_orders import _mask_spans, _masked

SNAPS = FIXTURES / "snaps"
# (trn, GUI-written 2h of the same turn with no orders, end_turn, compnbr the GUI used)
PAIRS = {
    "t21_opened": ("t21/mid_ind.trn", "t21/t21_00_opened.2h", False, 8851),
    "t07_end": ("t07/mid_ind.trn", "t07/t07_24_end_ind.2h", True, 1696),
}
pytestmark = pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")


@pytest.mark.parametrize("case", sorted(PAIRS))
def test_byte_identical_to_gui(case):
    trn, h2, end_turn, compnbr = PAIRS[case]
    doc = parse_document((SNAPS / trn).read_bytes(), parse_body)
    out = build_2h(doc, end_turn=end_turn, compnbr=compnbr).serialize()
    expect = (SNAPS / h2).read_bytes()
    assert out == expect, case


@pytest.mark.parametrize("case", sorted(PAIRS))
def test_self_check_and_structure(case):
    trn, h2, end_turn, compnbr = PAIRS[case]
    out = synthesize_2h((SNAPS / trn).read_bytes(), end_turn=end_turn)
    assert cks.verify(out)
    d = parse_document(out, parse_body)
    g = parse_document((SNAPS / h2).read_bytes(), parse_body)
    assert d.unknown_ratio() == pytest.approx(g.unknown_ratio(), abs=1e-6)
    s = summary(out)
    assert s["commanders"] == len(GameState(doc=g, path=SNAPS / h2).commanders(own_only=True))
    assert 1 <= s["compnbr"] <= 32767 and s["status"] == (0 if end_turn else 1)


def test_orders_apply_on_synthesized():
    """The writer behaves the same on a synthesized base as on the GUI's."""
    gs = load_game(SNAPS / "t21" / "mid_ind.trn")
    synth = synthesize_2h((SNAPS / "t21" / "mid_ind.trn").read_bytes(), compnbr=8851)
    expect = (SNAPS / "t21" / "t21_02_patrol.2h").read_bytes()
    new, patches, warns = apply_orders(synth, [{"kind": "patrol", "cnr": 213}], gs)
    mask = _mask_spans(expect, gs, [(101, 116, 5)])
    assert _masked(new, mask) == _masked(expect, mask)


def test_refuses_non_trn():
    h2 = parse_document((SNAPS / "t21" / "t21_00_opened.2h").read_bytes(), parse_body)
    with pytest.raises(SynthError) as e:
        build_2h(h2)
    assert e.value.code == "NOT_A_TRN"
