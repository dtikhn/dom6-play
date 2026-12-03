"""`domplay remote` with transport = "tcp": the service against a fake game server that speaks the protocol
dom_adapter's client was built from (dom_adapter RE_LOG E57)."""
from __future__ import annotations

import shutil
import socket
import struct
import threading
from pathlib import Path

import pytest

import dom_adapter
from dom_adapter.net import protocol as NP
from dom_agent.backend import ScriptedBackend
from dom_agent.config import GameConfig, Seat
from dom_agent.design import seat_password
from dom_agent.gamefiles import header
from dom_agent.remote import RemoteOptions, RemoteService, TcpTransport

SNAPS = Path(dom_adapter.__file__).resolve().parents[2] / "tests" / "fixtures" / "snaps" / "t21"
pytestmark = pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")
KEY, NATION = "mid_ind", 67


class GameServer:
    """One human nation. Hosts as soon as an ended order file of the current turn arrives when `quickhost`."""

    def __init__(self, password=""):
        self.password = password
        self.trn = (SNAPS / "mid_ind.trn").read_bytes()
        self.next_trn = (SNAPS / "hosted_t22_mid_ind.trn").read_bytes()
        self.submitted, self.orders, self.quickhost, self.downloads = 0, [], False, 0
        self.state = 2                     # 4: the game is over (the lobby's state, dom_adapter RE_LOG E82)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _head(self):
        return struct.unpack_from("<i", self.trn, 14)[0], _turnkey(self.trn)

    def status(self) -> bytes:
        arr = [bytearray(250) for _ in range(6)]
        arr[0][NATION] = 1
        arr[2][NATION] = self.submitted
        turn, key = self._head()
        return (b"\x04" + struct.pack("<I", 600) + bytes([self.state]) + b"van3\0" + bytes([2, 0x40, 0x58, 0, 0, 0x2D])
                + struct.pack("<i", 0) + b"\0" + b"".join(bytes(a) for a in arr)
                + struct.pack("<i", turn) + b"\0" + struct.pack("<I", key))

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    def _talk(self, conn):
        r = NP.FrameReader()
        send = lambda b, t=0x66: conn.sendall(NP.frame(b, t))
        try:
            while True:
                data = conn.recv(65536)
                if not data:
                    return
                for tag, body in r.feed(data):
                    k = body[0]
                    if tag != 0x66:
                        continue
                    if k in (0x3D, 0x03):
                        send(self.status())
                    elif k == 0x11:
                        send(b"\x12\xff\xff")
                    elif k == 0x15:
                        send(b"\x16\xff\xff" + struct.pack("<I", 88888))
                    elif k == 0x07:
                        ok = body[3:].split(b"\0")[0].decode("latin-1") == self.password
                        self.downloads += ok
                        msg = b"\x08\x01\x2b" + struct.pack("<I", len(self.trn)) + self.trn if ok else b"\x08\x00"
                        send(struct.pack("<I", len(msg)), 0x69)
                        send(struct.pack("<IIII", len(msg), 7, 0, 7) + msg, 0x67)
                    elif k == 0x09:
                        end = body.index(0, 3)
                        ok = body[3:end].decode("latin-1") == self.password
                        if ok:
                            f = body[end + 6:]
                            self.orders.append(f)
                            if struct.unpack_from("<i", f, 14)[0] == self._head()[0]:
                                self.submitted = 1 if struct.unpack_from("<i", f, 30)[0] else 2
                                if self.submitted == 2 and self.quickhost:
                                    self.trn, self.submitted = self.next_trn, 0
                        send(bytes([0x0A, 1 if ok else 0]))
                    elif k == 0x0B:
                        send(b"\x0c")
                        return
        except OSError:
            return
        finally:
            conn.close()


def _turnkey(data: bytes) -> int:
    from dom_adapter.binio.cursor import Reader
    from dom_adapter.fileformat.header import parse_header
    return parse_header(Reader(data)).get("turnkey")


@pytest.fixture
def cfg(tmp_path):
    save = tmp_path / "save"
    g = save / "van3"
    g.mkdir(parents=True)
    for m in SNAPS.glob("*.map"):          # the maps are not sent by the server in this test
        shutil.copy(m, g / m.name)
    return GameConfig(name="van3", save_dir=save, root=tmp_path / "home",
                      seats=[Seat(nation_file=KEY, backend="scripted", max_fix_rounds=0)])


def service(cfg, server, password=""):
    opts = RemoteOptions.from_table({"transport": "tcp", "server": f"127.0.0.1:{server.port}", "serial": 100000,
                                     "poll_seconds": 0, "timeout_seconds": 10})
    opts.once = True
    alerts, played = [], {"n": 0}

    def backend_for(seat):
        played["n"] += 1
        return ScriptedBackend(script=[("dom", {"args": "order patrol 213"})])

    svc = RemoteService(cfg, opts, transport=TcpTransport(cfg, opts, password_for=lambda seat: password),
                        backend_for=backend_for, sleep=lambda s: None)
    svc.alert = lambda text: alerts.append(text)
    return svc, played, alerts


def test_turn_is_downloaded_played_uploaded_and_acknowledged(cfg):
    server = GameServer()
    svc, played, alerts = service(cfg, server)
    assert svc.step() == ["submitted"]
    assert (cfg.game_dir / "mid_ind.trn").read_bytes() == server.trn and server.downloads == 1
    assert played["n"] == 1 and len(server.orders) == 1 and server.submitted == 2
    assert svc.step() == ["submitted"] and svc.seats[KEY].state == "acknowledged"
    assert svc.step() == ["idle"]
    assert played["n"] == 1 and server.downloads == 1 and len(server.orders) == 1 and alerts == []


def test_server_hosts_and_the_next_turn_is_fetched(cfg):
    server = GameServer()
    server.quickhost = True
    svc, played, _ = service(cfg, server)
    assert svc.step() == ["submitted"] and svc.seats[KEY].turn == 21
    svc.step()                                      # sees turn 22, downloads it and plays it
    assert svc.seats[KEY].turn == 22 and server.downloads == 2 and played["n"] == 2
    assert (cfg.game_dir / "mid_ind.trn").read_bytes() == server.next_trn


def test_wrong_password_alerts_once_and_plays_nothing(cfg):
    server = GameServer(password="the right one")
    svc, played, alerts = service(cfg, server, password="a wrong one")
    assert svc.step() == ["failed"] and svc.step() == ["failed"]
    assert played["n"] == 0 and not (cfg.game_dir / "mid_ind.trn").exists()
    assert len(alerts) == 1 and "password" in alerts[0] and "a wrong one" not in alerts[0]
    log = (cfg.runs_dir / "events.log").read_text(encoding="utf-8")
    assert "a wrong one" not in log and "the right one" not in log


def test_server_down_is_a_failed_pass_not_a_crash(cfg):
    server = GameServer()
    svc, played, alerts = service(cfg, server)
    server.sock.close()
    svc.transport.addr = ("127.0.0.1", 1)
    svc.opts.timeout_seconds = 2
    assert svc.step() == ["failed"] and played["n"] == 0


def test_tcp_needs_a_server_address():
    with pytest.raises(ValueError, match="host:port"):
        RemoteOptions.from_table({"transport": "tcp"})
    assert RemoteOptions.from_table({"transport": "tcp", "server": "example.org:6000"}).server == "example.org:6000"


def test_seat_password_lookup(tmp_path):
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "pretenders.json").write_text('{"ulm_d1": "aaa", "mid_ind": "bbb"}', encoding="utf-8")
    assert seat_password(Seat(nation_file="mid_ulm", design="designs/ulm_d1"), tmp_path) == "aaa"
    assert seat_password(Seat(nation_file="mid_ind"), tmp_path) == "bbb"
    assert seat_password(Seat(nation_file="mid_man"), tmp_path) == ""
    assert seat_password(Seat(nation_file="mid_ind"), tmp_path / "nowhere") == ""


def test_game_over_on_the_server_fetches_the_last_turn_and_plays_final_notes(cfg):
    """foxgame T101: the lobby said "over" (state 4) and the service waited without a word. The victory turn is
    downloaded, the game end is noted, the seat writes its final notes, and nothing is uploaded."""
    server = GameServer()
    svc, played, alerts = service(cfg, server)
    assert svc.step() == ["submitted"] and svc.step() == ["submitted"]      # turn 21 played and acknowledged
    server.trn, server.submitted, server.state = server.next_trn, 0, 4      # hosted: turn 22, and the game is over
    assert svc.step() == ["stopped"] and svc.stopped == "game_over"
    assert (cfg.game_dir / "mid_ind.trn").read_bytes() == server.next_trn and server.downloads == 2
    assert svc.seats[KEY].turn == 22 and svc.seats[KEY].state == "game_over"
    assert any("GAME OVER" in a for a in alerts)
    assert played["n"] == 2 and (cfg.runs_dir / KEY / "t022" / "usage.json").exists()      # the final look
    assert "THE GAME IS OVER" in (cfg.runs_dir / KEY / "t022" / "transcript.jsonl").read_text(encoding="utf-8")
    assert len(server.orders) == 1                                          # only turn 21's orders went out
    # a restart: nothing is downloaded, played or sent again
    svc2, played2, _ = service(cfg, server)
    assert svc2.step() == ["stopped"] and played2["n"] == 0 and server.downloads == 2 and len(server.orders) == 1


def test_a_wait_is_logged_once_with_its_reason(cfg):
    server = GameServer()
    server.state = 3                                                        # hosting
    svc, played, _ = service(cfg, server)
    assert svc.step() == ["waiting"] and svc.step() == ["waiting"]
    log = (cfg.runs_dir / "events.log").read_text(encoding="utf-8")
    assert log.count("waiting: the server is hosting") == 1 and played["n"] == 0
