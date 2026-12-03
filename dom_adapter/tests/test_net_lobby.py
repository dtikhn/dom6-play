"""The lobby client (RE_LOG E68) against an in-process fake that speaks the messages seen in the captures."""
from __future__ import annotations

import socket
import struct
import threading
from pathlib import Path

import pytest

from dom_adapter.net import lobby as LB
from dom_adapter.net import protocol as NP

SERIAL = 4242
GAME_ID = 0x5A036A30


def status_message(turn=2, key=8069112, state=2, records=((53, 1, 2, 3), (60, 1, -1, 0), (70, 12, -1, 0))):
    head = b"\x07" + struct.pack("<HHHII", 0x1CB, 0, state, SERIAL ^ 0x64, 0) + b"agent007\0"
    if state == 3:
        return head + b"\x00\x02" + struct.pack("<iH", 0, 1)
    body = head + b"\x00\x02" + struct.pack("<iHHI", 0, 1, turn, key)
    for nation, slot, held, flags in records:
        body += struct.pack("<HHhII", nation, slot, held, 0xAABBCCDD, flags)
    return body + b"\xff\xff"


def game_list():
    body = b"\x01" + struct.pack("<HII", 1, 2, 2)
    for gid, name, desc in ((7, "other_game", "a description"), (GAME_ID, "agent007", "")):
        body += struct.pack("<IIII", gid, 1, 0, 2) + name.encode() + b"\0" + desc.encode() + b"\0" + b"\x02\x00\x01\x00"
    return body


class FakeLobby:
    def __init__(self, lobby_password="1122", nation_password=""):
        self.lobby_password, self.nation_password = lobby_password, nation_password
        self.trn = b"TRN" * 1000
        self.maps = {"__randommap_srvgame_agent007.map": b"-- map\n" * 50, "__randommap_srvgame_agent007.d6m": bytes(5_200_000)}
        self.uploads, self.seen, self.hello = [], [], None
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(2)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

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
            conn.sendall(b"e")
            while True:
                data = conn.recv(1 << 16)
                if not data:
                    return
                for tag, body in r.feed(data):
                    k = body[0]
                    if tag != 0x66:
                        continue
                    self.seen.append(k)
                    if k == 0x00:
                        self.hello = body
                        send(game_list())
                    elif k == 0x04:
                        ok = struct.unpack_from("<I", body, 1)[0] == GAME_ID and body[5:-1].decode() == self.lobby_password
                        send(bytes([5, 1 if ok else 0, 0]))
                        if ok:
                            send(b"\x13" + bytes(44))
                            send(status_message())
                    elif k in (0x38, 0x06):
                        send(status_message())
                    elif k == 0x1C:
                        out = b"\x1d\x02\x00Pantokrator's Realm\0"
                        for name, content in self.maps.items():
                            out += name.encode() + b"\0" + struct.pack("<II", len(content), 1)
                        send(out + b"\0")
                    elif k == 0x0D:
                        content = self.maps[body[1:-1].decode()]
                        whole = b"\x0e" + struct.pack("<I", len(content)) + content
                        send(struct.pack("<I", len(whole)), 0x69)
                        for off in range(0, len(whole), 2_500_000):
                            conn.sendall(b"e")
                            send(struct.pack("<IIII", len(whole), 9, off, 9) + whole[off:off + 2_500_000], 0x67)
                    elif k == 0x1A:
                        ok = body[3:-1].decode() == self.nation_password
                        nat = body[1:3]
                        send(b"\x1b" + nat + (b"\x01" + struct.pack("<I", len(self.trn)) + self.trn if ok else b"\x00"))
                    elif k == 0x20:
                        end = body.index(0, 3)
                        ok = body[3:end].decode() == self.nation_password
                        if ok:
                            self.uploads.append((struct.unpack_from("<H", body, 1)[0], body[end + 6:]))
                        send(bytes([0x21, 1 if ok else 0]))
                        send(status_message())
        except OSError:
            return
        finally:
            conn.close()


def client(server, game="agent007", password="1122"):
    return LB.LobbyClient(game, password, SERIAL, host="127.0.0.1", port=server.port, timeout=10)


def test_status_parse():
    st = LB.parse_status(status_message(records=((53, 1, 2, 3), (60, 1, 2, 0), (61, 1, 1, 0), (70, 12, -1, 0))))
    assert (st.name, st.state, st.turn, st.turnkey, st.running) == ("agent007", 2, 2, 8069112, True)
    assert st.slots == {53: 1, 60: 1, 61: 1, 70: 3}
    assert st.submitted == {53: 1, 60: 2}          # 61 holds last turn's file only
    assert st.connected == {53: 1}
    hosting = LB.parse_status(status_message(state=3))
    assert hosting.state == 3 and hosting.turn == -1 and not hosting.running


def test_hello_and_game_list(monkeypatch):
    monkeypatch.setenv("DOM6_NET_VERSION", "637")          # the capture's client was 6.37
    assert LB.hello(100000).hex() == "0093117d02c486010000000000460000001d000000160300000000"
    monkeypatch.setenv("DOM6_NET_VERSION", "639")
    assert LB.hello(100000).hex()[6:10] == "7f02"
    games = LB.parse_games(game_list())
    assert [(g.id, g.name) for g in games] == [(7, "other_game"), (GAME_ID, "agent007")]


def test_join_fetch_submit():
    server = FakeLobby(nation_password="secret")
    with client(server) as c:
        assert c.first_status.turn == 2 and len(c.games) == 2
        assert c.fetch(53, "wrong") is None
        assert c.fetch(53, "secret") == server.trn
        assert c.submit(53, "wrong", b"orders") is False
        assert c.submit(53, "secret", b"orders" * 100) is True
        assert c.status().turnkey == 8069112
    assert server.uploads == [(53, b"orders" * 100)]
    assert struct.unpack_from("<I", server.hello, 5)[0] == SERIAL ^ 0x64


def test_map_download_in_chunks():
    server = FakeLobby()
    with client(server) as c:
        files = c.map_files()
        assert files == [(n, len(b)) for n, b in server.maps.items()]
        for name, _ in files:
            assert c.download(name) == server.maps[name]


def test_refusals():
    server = FakeLobby()
    with pytest.raises(NP.NetError) as e:
        with client(server, password="no"):
            pass
    assert e.value.code == "LOBBY_REFUSED"
    with pytest.raises(NP.NetError) as e:
        with client(server, game="nothing_like_it"):
            pass
    assert e.value.code == "NO_SUCH_GAME"
    with pytest.raises(NP.NetError) as e:
        with LB.LobbyClient("agent007", "1122", None, host="127.0.0.1", port=server.port):
            pass
    assert e.value.code == "SERIAL_UNKNOWN"


def test_cli_status_and_maps(tmp_path, monkeypatch, capsys):
    import json
    from dom_adapter.cli.main import main
    server = FakeLobby()
    monkeypatch.setenv("LPW", "1122")
    base = ["--server", f"127.0.0.1:{server.port}", "--lobby", "agent007", "--lobby-password-env", "LPW", "--serial", str(SERIAL)]
    assert main(["net", "status"] + base) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert d["turn"] == 2 and d["waiting_for"] == ["Asphodel", "Ulm"]
    assert main(["net", "maps", "--out", str(tmp_path)] + base) == 0
    files = json.loads(capsys.readouterr().out)["data"]["files"]
    assert [f["fetched"] for f in files] == [True, False]
    assert (tmp_path / "__randommap_srvgame_agent007.map").read_bytes() == server.maps["__randommap_srvgame_agent007.map"]
