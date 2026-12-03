from dom_adapter.binio.cursor import Reader, encode_xstr, decode_xstr, encode_secret, decode_secret
from dom_adapter.fileformat.header import parse_header, file_kind, SENTINEL


def test_xstr_roundtrip():
    for s in ["", "LADEr", "srvgame_LADEr", "Storn Woods", "OOOOO", "Behemoth's Rest"]:
        b = encode_xstr(s)
        assert decode_xstr(b, 0) == (s, len(b))


def test_secret_roundtrip():
    for s in ["", "a", "hunter2", "x" * 40]:
        b = encode_secret(s)
        assert decode_secret(b, 0) == (s, len(b))
    assert encode_secret("") == b"\x78"


def test_header_parses(save_file):
    d = save_file.read_bytes()
    h = parse_header(Reader(d))
    assert h.get("sentinel") == SENTINEL
    kind = file_kind(h)
    if save_file.parent.name == "newlords":
        assert kind == "pretender" and h.get("game_name") == "newlords"
    elif save_file.name == "ftherlnd":
        assert kind == "ftherlnd" and h.get("nation") == -1
    elif save_file.suffix == ".trn":
        assert kind == "trn"
    elif save_file.parent.name != "unknown":
        # a game folder's <nation>.2h at turn 0 is the pretender file copied in at game creation
        assert kind == ("pretender" if h.get("turn") == 0 else "2h")
    assert h.encode() == d[:h.size()]


def test_header_with_passwords():
    """A hosted ftherlnd carries the game password (all 142 local ftherlnd files do) and may carry a master
    password; any byte but NUL must survive a parse and re-encode (domsave saw one that broke a naive parser)."""
    import struct
    for pw, master in (("father", ""), ("p\u00e5ss", "m\u00ff\u0080\x01x")):
        d = (b"\x01\x02\x04DOM" + struct.pack("<IIiIIiiI", 0x186A0, 638, 6, 2, 1234, -1, 0, 0) + encode_xstr("g")
             + encode_secret(pw) + encode_secret(master) + struct.pack("<II", 77, SENTINEL))
        h = parse_header(Reader(d))
        assert (h.get("password"), h.get("master_password"), h.get("turnkey")) == (pw, master, 77)
        assert h.encode() == d
