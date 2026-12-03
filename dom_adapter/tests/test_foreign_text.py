"""Player-typed text in any language (foxgame T9: a Russian letter from a person reached the seat with half its
letters turned to spaces and replacement marks).

The game client stores what a person types as UTF-8 bytes in a one-byte-per-character field. The CLI reads it as
latin-1, so the text has to be recovered before control characters are dropped: bytes 0x80-0x9F read as latin-1
are controls and are the second byte of П, Р, С, Т, р, с, т ... (RE_LOG E83)."""
from __future__ import annotations

import pytest

from dom_adapter.binio.cursor import decode_secret, encode_secret, recover_utf8, to_stored
from dom_adapter.model import turnlog
from dom_adapter.model.game import load_game

from .conftest import FIXTURES
from .test_orders import SNAPS, _load, _parse

FOX_T9 = FIXTURES / "games" / "foxgame_t009" / "mid_marignon.trn"
GREETING = "Приветствую, правитель Marignon! Наши разведчики наконец-то встретились в центральных землях"


@pytest.mark.skipif(not FOX_T9.exists(), reason="foxgame fixture missing")
def test_russian_letter_arrives_whole():
    gs = load_game(FOX_T9)
    (m,) = [m for m in turnlog.messages(gs) if m["kind"] == "diplomacy" and m["from"]["name"] == "Vanarus"]
    text = m["diplo"]["foreign_text"]
    assert text.startswith(GREETING)
    assert "�" not in text and "Ð" not in text and "Ñ" not in text
    assert sum(1 for ch in text if "Ѐ" <= ch <= "ӿ") > 600
    assert m["text"].count("Приветствую") == 1          # the plain text view is decoded too


def test_recover_utf8():
    assert recover_utf8("Mir".encode().decode("latin-1")) == "Mir"
    assert recover_utf8("Мир".encode("utf-8").decode("latin-1")) == "Мир"
    assert recover_utf8("G\xfcnter") == "G\xfcnter"                 # real latin-1 stays
    assert recover_utf8("Van D\xc3\xbck") == "Van D\xfck"
    assert recover_utf8(None) is None and recover_utf8("") == ""


def test_control_characters_still_go():
    raw = ("Мир" + "\x07" + " ok").encode("utf-8").decode("latin-1")
    assert turnlog.clean_foreign(recover_utf8(raw)) == "Мир  ok"


def test_outgoing_text_round_trip():
    """What a seat writes comes back the same through the file's string codec, in any language."""
    for text in ("Peace, caf\xe9 owner!", "Мир и дружба", "Peace — or war", "plain"):
        stored = to_stored(text)
        back, _ = decode_secret(encode_secret(stored), 0)
        assert recover_utf8(back) == text
    assert to_stored("caf\xe9") == "caf\xe9"                        # latin-1 text is stored as before


@pytest.mark.skipif(not SNAPS.exists(), reason="snapshot fixtures missing")
def test_message_order_writes_utf8_and_reads_back():
    from dom_adapter.orders.apply import apply_orders
    gs, b = _load("t21/t21_70_merc_bid")
    new, _, _ = apply_orders(b, [{"kind": "message", "nation": 56, "text": "Мир, Pythium"}], gs)
    queued = _parse(new).diplomacy()
    assert queued[-1]["kind"] == "message" and queued[-1]["text"] == "Мир, Pythium"
