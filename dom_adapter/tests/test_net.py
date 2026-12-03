"""`dom net`: the client's side of the server protocol (plan 18 A1, RE_LOG E57).

The status fixtures are messages a real 6.37 server sent (corpus/net/cap1). The fake server below speaks the
protocol as that capture shows it, with the things that tripped the first parser: the lone keepalive byte, the
progress texts, the turn file sent as an 'i' + 'g' pair, a stale order file taken and ignored."""
from __future__ import annotations

import json
import socket
import struct
import threading
import zlib

import pytest

from dom_adapter.cli.main import main
from dom_adapter.net import protocol as NP

from .conftest import FIXTURES

NETFIX = FIXTURES / "net"
T21 = FIXTURES / "snaps" / "t21"
pytestmark = pytest.mark.skipif(not NETFIX.exists() or not T21.exists(), reason="fixtures missing")
NATION, TURN, KEY = 67, 21, 26940


def test_status_before_the_start():
    st = NP.parse_status((NETFIX / "status_pretenders.bin").read_bytes())
    assert (st.name, st.state, st.era, st.turn, st.timer_ms) == ("capgame", 1, 2, -1, -1)
    assert not st.running and st.slots == {} and st.submitted == {}


def test_status_one_player_ended():
    st = NP.parse_status((NETFIX / "status_turn1_ulm_ended.bin").read_bytes())
    assert st.running and (st.turn, st.turnkey) == (1, 952)
    assert st.slots == {60: 1, 76: 1} and st.submitted == {60: 2}


def test_status_after_hosting():
    st = NP.parse_status((NETFIX / "status_turn2.bin").read_bytes())
    assert (st.turn, st.turnkey) == (2, 4450) and st.submitted == {}
    assert st.slots[60] == 1 and st.slots[76] == 1 and st.slots[0] == 3


def test_frames_keepalive_and_split_reads():
    big = bytes(range(256)) * 4
    stream = NP.frame(b"\x03") + b"\x65" + NP.frame(big) + NP.frame(b"\x37\x01", tag=0x68)
    assert stream[1:2] == b"H" and stream[9:10] == b"J"
    r, got = NP.FrameReader(), []
    for i in range(len(stream)):               # one byte at a time
        got += r.feed(stream[i:i + 1])
    assert got == [(0x66, b"\x03"), (0x66, big), (0x68, b"\x37\x01")]
    with pytest.raises(NP.NetError):
        NP.FrameReader().feed(b"\x66\x51\x00\x00\x00\x00")


def test_messages_match_the_capture():
    assert NP.registration(100000).hex() == "19c48601002f00000065020000"
    assert NP.turn_request(76, "").hex() == "074c0000"
    assert NP.orders_message(60, "ab", b"XY").hex() == "093c006162002c020000005859"
    with pytest.raises(NP.NetError):
        NP.cstr("a\0b")


class FakeServer:
    """A server for one game with one human nation, as the capture shows a real one behave."""

    def __init__(self, password="", turn=TURN, turnkey=KEY, running=True):
        self.password, self.turn, self.turnkey, self.running = password, turn, turnkey, running
        self.trn = (T21 / "mid_ind.trn").read_bytes()
        self.submitted = 0
        self.stored = None
        self.pretender = None
        self.seen = []
        self.cut_trn = False
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def status(self) -> bytes:
        arr = [bytearray(250) for _ in range(6)]
        if self.running or self.pretender:
            arr[0][NATION] = 1
        arr[2][NATION] = self.submitted
        return (b"\x04" + struct.pack("<I", 600) + bytes([2 if self.running else 1]) + b"fake\0" + bytes([2, 0x40, 0x58, 0, 0, 0x2D])
                + struct.pack("<i", 0) + b"\0" + b"".join(bytes(a) for a in arr)
                + struct.pack("<i", self.turn if self.running else -1) + b"\0" + struct.pack("<I", self.turnkey))

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    def _talk(self, conn):
        r = NP.FrameReader()
        try:
            while True:
                data = conn.recv(65536)
                if not data:
                    return
                for tag, body in r.feed(data):
                    self.seen.append((tag, body[0]))
                    if self._answer(conn, tag, body):
                        return
        except OSError:
            return
        finally:
            conn.close()

    def _answer(self, conn, tag, body) -> bool:
        send = lambda b, t=0x66: conn.sendall(NP.frame(b, t))
        k = body[0]
        if tag != 0x66:
            return False
        if k in (0x3D, 0x03):
            conn.sendall(b"\x65")                                   # a keepalive wherever it likes
            send(b"\x24Please Wait\0")
            send(self.status())
        elif k == 0x11:
            send(b"\x12\xff\xff")
        elif k == 0x15:
            send(b"\x02")
            send(b"\x06" + bytes(500))
            send(b"\x16\xff\xff" + struct.pack("<I", 88888))
        elif k == 0x07:
            nation = struct.unpack_from("<H", body, 1)[0]
            ok = nation == NATION and body[3:].split(b"\0")[0].decode("latin-1") == self.password
            trn = self.trn[:-40] if self.cut_trn else self.trn
            msg = b"\x08\x01\x2b" + struct.pack("<I", len(trn)) + trn if ok else b"\x08\x00"
            send(struct.pack("<I", len(msg)), 0x69)
            send(struct.pack("<IIII", len(msg), 7, 0, 7) + msg, 0x67)
        elif k == 0x09:
            nation = struct.unpack_from("<H", body, 1)[0]
            end = body.index(0, 3)
            ok = nation == NATION and body[3:end].decode("latin-1") == self.password
            if ok:
                self.stored = body[end + 6:]
                turn = struct.unpack_from("<i", self.stored, 14)[0]
                if turn == self.turn:                                # an older file is taken and ignored
                    self.submitted = 1 if struct.unpack_from("<i", self.stored, 30)[0] else 2
            send(bytes([0x0A, 1 if ok else 0]))
        elif k == 0x34:
            self.pretender = body[8:]
        elif k == 0x0B:
            send(b"\x0c")
            return True
        return False


def run(capsys, *argv) -> tuple[int, dict]:
    rc = main(list(argv))
    return rc, json.loads(capsys.readouterr().out)


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("DOM6_SERIAL", "100000")
    return FakeServer()


def test_net_status(server, capsys):
    rc, out = run(capsys, "net", "status", "--server", f"127.0.0.1:{server.port}")
    d = out["data"]
    assert rc == 0 and (d["game"], d["state"], d["turn"], d["turnkey"]) == ("fake", "running", TURN, KEY)
    assert d["nations"] == [{"nation": NATION, "name": "Ind", "file": "mid_ind", "controller": "human", "orders": "none",
                             "connected": False}]
    assert d["waiting_for"] == ["Ind"]
    assert server.seen[-1] == (0x66, 0x0B)


def test_net_unreachable(capsys):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    rc, out = run(capsys, "net", "status", "--server", f"127.0.0.1:{port}", "--timeout", "2")
    assert rc == 7 and out["error"]["code"] == "NET_UNREACHABLE"


def test_net_fetch(server, capsys, tmp_path):
    rc, out = run(capsys, "net", "fetch", "--server", f"127.0.0.1:{server.port}", "--nation", "mid_ind", "--out", str(tmp_path / "g"))
    assert rc == 0 and out["data"]["fetched"] and (out["data"]["turn"], out["data"]["turnkey"]) == (TURN, KEY)
    assert (tmp_path / "g" / "mid_ind.trn").read_bytes() == server.trn
    asked = len([1 for s in server.seen if s == (0x66, 0x07)])
    rc, out = run(capsys, "net", "fetch", "--server", f"127.0.0.1:{server.port}", "--nation", "67", "--out", str(tmp_path / "g"), "--if-newer")
    assert rc == 0 and out["data"]["fetched"] is False
    assert len([1 for s in server.seen if s == (0x66, 0x07)]) == asked          # no second download


def test_net_fetch_wrong_password(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("DOM6_SERIAL", "100000")
    server = FakeServer(password="right one")
    pw = tmp_path / "pw.txt"
    pw.write_text("wrong")
    rc, out = run(capsys, "net", "fetch", "--server", f"127.0.0.1:{server.port}", "--nation", "67", "--out", str(tmp_path / "g"),
                  "--password-file", str(pw))
    assert rc == 5 and out["error"]["code"] == "WRONG_PASSWORD" and not (tmp_path / "g" / "mid_ind.trn").exists()
    monkeypatch.setenv("NATION_PW", "right one")
    rc, out = run(capsys, "net", "fetch", "--server", f"127.0.0.1:{server.port}", "--nation", "67", "--out", str(tmp_path / "g"),
                  "--password-env", "NATION_PW")
    assert rc == 0 and "right one" not in json.dumps(out)


def test_net_fetch_cut_file_is_not_written(server, capsys, tmp_path):
    server.cut_trn = True
    rc, out = run(capsys, "net", "fetch", "--server", f"127.0.0.1:{server.port}", "--nation", "67", "--out", str(tmp_path / "g"))
    assert rc == 6 and out["error"]["code"] == "TRN_INCOMPLETE" and not (tmp_path / "g" / "mid_ind.trn").exists()


def test_net_submit(server, capsys):
    rc, out = run(capsys, "net", "submit", "--server", f"127.0.0.1:{server.port}", "--file", str(T21 / "t21_76_end_turn.2h"))
    d = out["data"]
    assert rc == 0 and d["acknowledged"] and d["turn_ended"] and d["server_shows"] == "ended" and out["warnings"] == []
    assert server.stored == (T21 / "t21_76_end_turn.2h").read_bytes()


def test_net_submit_unfinished_warns(server, capsys):
    rc, out = run(capsys, "net", "submit", "--server", f"127.0.0.1:{server.port}", "--file", str(T21 / "t21_02_patrol.2h"))
    assert rc == 0 and out["data"]["acknowledged"] and out["data"]["server_shows"] == "unfinished"
    assert [w["code"] for w in out["warnings"]] == ["TURN_NOT_ENDED"]


def test_net_submit_stale_is_not_sent(capsys, monkeypatch):
    monkeypatch.setenv("DOM6_SERIAL", "100000")
    server = FakeServer(turn=22, turnkey=5627)
    rc, out = run(capsys, "net", "submit", "--server", f"127.0.0.1:{server.port}", "--file", str(T21 / "t21_76_end_turn.2h"))
    assert rc == 5 and out["error"]["code"] == "STALE_ORDERS"
    assert (0x66, 0x09) not in server.seen and server.stored is None


def test_net_submit_wrong_password(capsys, monkeypatch):
    monkeypatch.setenv("DOM6_SERIAL", "100000")
    server = FakeServer(password="right one")
    rc, out = run(capsys, "net", "submit", "--server", f"127.0.0.1:{server.port}", "--file", str(T21 / "t21_76_end_turn.2h"))
    assert rc == 5 and out["error"]["code"] == "ORDERS_REFUSED" and server.stored is None


def test_net_submit_refuses_a_turn_file(server, capsys):
    rc, out = run(capsys, "net", "submit", "--server", f"127.0.0.1:{server.port}", "--file", str(T21 / "mid_ind.trn"))
    assert rc == 4 and out["error"]["code"] == "BAD_FILE" and (0x66, 0x09) not in server.seen


def test_bad_server_address(capsys):
    rc, out = run(capsys, "net", "status", "--server", "nowhere")
    assert rc == 2 and out["error"]["code"] == "USAGE"


def test_compressed_frame_roundtrip_is_what_zlib_reads():
    body = b"\x09" + bytes(500)
    f = NP.frame(body)
    assert f[:2] == b"fJ" and struct.unpack_from("<I", f, 6)[0] == len(body) and zlib.decompress(f[10:]) == body
