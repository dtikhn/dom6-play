"""Client for a game on Illwinter's lobby server (docs/RE_LOG.md E68), from packet captures of the 6.37 client.

One port serves every lobby game (ulm.illwinter.com:20997). The frames are those of a game server
(`protocol.frame`, `FrameReader`, keepalive byte `e` every 10 s); the messages are the lobby's own:

  00  hello: u16 0x1193, u16 game version (net_version(): the installed exe's, 639 for 6.39), u32 serial ^ 0x64, u32 0, u32 70, u32 29, u32 790, u16 (0 or 1)
        -> 01 the game list: 11 bytes, then per game u32 id, 12 bytes, name, description, 4 bytes
  04  u32 game id, the game's lobby password as a C string
        -> 05 01 00, then 13 (settings), 23, 07 (status) without being asked
  38  01 00 on entering the game's nation list, 00 00 on leaving it        -> 07
  06  status request                                                        -> 07
  1c  -> 1d the game's map files (name, size, check value)
  0d  file name -> the file: frame `i` (u32 size), `g` frames (u32 size, u32 check value, u32 offset, u32 check
        value of the chunk, then up to 2 500 000 bytes), each answered by frame `h` 37 01. The content starts with
        0e and a u32 length.
  1a  u16 nation, password       -> 1b u16 nation, 01, u32 length, the .trn       (one `f` frame)
  34  u16 nation, password       -> 35 u16 nation, 01, u32 length, the .2h the server holds
  44  u16 nation: this client plays the nation now (no answer)
  20  u16 nation, password, 2c, u32 length, the .2h      -> 21 01
  2c, 2a  leave the game, back to the list (no answer needed)

Status 07: u16, u16, u16 state (2 running, 3 hosting, 4 over), u32 serial ^ 0x64, u32, the game name, one byte,
era, i32 timer in ms (9000 once every turn was ended, else 0), u16, u16 turn, u32 turn key, then 14 bytes per nation
until ffff: u16 nation, u16 slot (1 human, 12 the game's own, ffff/fffe a defeated nation), i16 turn of the order file
the server holds (-1 none), u32 its check value, u32 flags (1 the file is an unfinished turn, 2 a connected client
plays the nation). A game that has ended (E82, foxgame T101) keeps state 4 with the last turn and its key, and the
turn files of that turn are still handed out (the victory turn).

Not seen: a refused nation password (taken to be a 0 in place of the 01), a game before its start, a timed game.
"""
from __future__ import annotations

import os
import socket
import struct
from dataclasses import dataclass

from .protocol import MAX_FRAME, FrameReader, NetError, Status, cstr, frame, net_version

HOST, PORT = "ulm.illwinter.com", 20997
HELLO_TAIL = struct.pack("<IIII", 0, 70, 29, 790)     # as the 6.37 client sent them; meaning unknown


@dataclass
class LobbyGame:
    id: int
    name: str
    description: str


def hello(serial: int) -> bytes:
    return b"\x00" + struct.pack("<HHI", 0x1193, net_version(), (serial ^ 0x64) & 0xFFFFFFFF) + HELLO_TAIL + b"\0\0"


def parse_games(body: bytes) -> list[LobbyGame]:
    """Message 01. Stops at the first entry that does not fit."""
    if not body or body[0] != 0x01:
        raise NetError("NET_PROTOCOL", f"expected the game list, got {body[:1].hex() or 'nothing'}")
    out, p = [], 11
    while p + 18 <= len(body):
        gid = struct.unpack_from("<I", body, p)[0]
        e1 = body.find(0, p + 16)
        e2 = body.find(0, e1 + 1) if e1 >= 0 else -1
        if e2 < 0:
            break
        out.append(LobbyGame(gid, body[p + 16:e1].decode("latin-1"), body[e1 + 1:e2].decode("latin-1")))
        p = e2 + 5
    return out


def parse_status(body: bytes) -> Status:
    """Message 07 as a `protocol.Status`: submitted 1 unfinished, 2 ended; a hosting server says turn -1."""
    if not body or body[0] != 0x07 or len(body) < 16:
        raise NetError("NET_PROTOCOL", f"expected a game status, got {body[:1].hex() or 'nothing'}")
    state = struct.unpack_from("<H", body, 5)[0]
    end = body.find(0, 15)
    if end < 0:
        raise NetError("NET_PROTOCOL", "game status without a name")
    name = body[15:end].decode("latin-1")
    p = end + 1
    st = Status(name=name, state=state, era=body[p + 1] if len(body) > p + 1 else 0, timer_ms=-1, turn=-1, turnkey=0)
    if len(body) >= p + 6:
        st.timer_ms = struct.unpack_from("<i", body, p + 2)[0]
    if len(body) < p + 14:
        return st                                   # the short message sent while the server hosts
    st.turn = struct.unpack_from("<H", body, p + 8)[0]
    st.turnkey = struct.unpack_from("<I", body, p + 10)[0]
    q = p + 14
    while q + 14 <= len(body):
        nation, slot = struct.unpack_from("<HH", body, q)
        if nation == 0xFFFF:
            break
        held = struct.unpack_from("<h", body, q + 4)[0]
        flags = struct.unpack_from("<I", body, q + 10)[0]
        st.slots[nation] = 1 if slot == 1 else -1 if slot >= 0x8000 else 3     # ffff, fffe: defeated (E82)
        if slot == 1 and held == st.turn:
            st.submitted[nation] = 1 if flags & 1 else 2
        if flags & 2:
            st.connected[nation] = 1
        q += 14
    return st


class LobbyClient:
    """One connection to the lobby, inside one game. The interface of `protocol.Client` (first_status, status,
    fetch, submit), so the callers do not care which kind of server it is."""

    def __init__(self, game: str, lobby_password: str = "", serial: int | None = None,
                 host: str = HOST, port: int = PORT, timeout: float = 30.0):
        self.game, self.lobby_password, self.serial = game, lobby_password or "", serial
        self.host, self.port, self.timeout = host, port, timeout
        self.sock: socket.socket | None = None
        self.reader = FrameReader()
        self.queue: list[tuple[int, bytes]] = []
        self.first_status: Status | None = None
        self.games: list[LobbyGame] = []

    def __enter__(self) -> "LobbyClient":
        if self.serial is None:
            raise NetError("SERIAL_UNKNOWN", "the lobby wants the installation's serial and it is not known")
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError as e:
            raise NetError("NET_UNREACHABLE", f"cannot connect to the lobby {self.host}:{self.port}: {e}") from e
        try:
            self.send(hello(self.serial))
            self.games = parse_games(self.expect(0x01))
            if not self.game:
                return self
            found = [g for g in self.games if g.name.lower() == self.game.lower()]
            if not found:
                raise NetError("NO_SUCH_GAME", f"the lobby lists no game named {self.game!r} ({len(self.games)} games)")
            self.send(b"\x04" + struct.pack("<I", found[0].id) + cstr(self.lobby_password))
            ans = self.expect(0x05)
            if len(ans) < 2 or ans[1] != 1:
                raise NetError("LOBBY_REFUSED", f"the lobby refused the way into {self.game!r}: the game's lobby "
                                                "password is wrong or missing")
            self.expect(0x07)
            self.send(b"\x38\x01\x00")
            self.first_status = parse_status(self.expect(0x07))
        except BaseException:
            self._close()
            raise
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.sock is None:
            return
        try:
            if exc_type is None and self.first_status is not None:
                self.send(b"\x38\x00\x00")
                self.send(b"\x2c")
                self.send(b"\x2a")
        except (NetError, OSError):
            pass
        finally:
            self._close()

    def _close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass
        self.sock = None

    def send(self, body: bytes, tag: int = 0x66) -> None:
        try:
            self.sock.sendall(frame(body, tag))
        except OSError as e:
            raise NetError("NET_LOST", f"the connection broke while sending: {e}") from e

    def _next(self) -> tuple[int, bytes]:
        while not self.queue:
            try:
                data = self.sock.recv(1 << 18)
            except socket.timeout as e:
                raise NetError("NET_TIMEOUT", f"no answer from the lobby in {self.timeout:.0f} s") from e
            except OSError as e:
                raise NetError("NET_LOST", f"the connection broke: {e}") from e
            if not data:
                raise NetError("NET_LOST", "the lobby closed the connection (it does so for a serial it does not accept)")
            self.queue.extend(self.reader.feed(data))
        return self.queue.pop(0)

    def expect(self, *ids: int) -> bytes:
        """The next message with one of these ids; the ones nobody asked for (status pushes) are skipped."""
        for _ in range(10000):
            t, body = self._next()
            if t == 0x66 and body and body[0] in ids:
                return body
        raise NetError("NET_PROTOCOL", "the expected answer never came")

    # -- conversation
    def status(self) -> Status:
        self.send(b"\x06")
        return parse_status(self.expect(0x07))

    def join(self, nations, serial) -> dict:
        return {}                      # a game server's registration; the lobby took the serial in the hello

    def fetch(self, nation: int, password: str) -> bytes | None:
        self.send(b"\x1a" + struct.pack("<H", nation) + cstr(password))
        msg = self.expect(0x1B)
        if len(msg) < 4 or msg[3] != 1:
            return None
        n = struct.unpack_from("<I", msg, 4)[0]
        data = msg[8:8 + n]
        if len(msg) < 8 or len(data) != n:
            raise NetError("NET_PROTOCOL", f"turn file of {len(data)} bytes, announced {n}")
        return data

    def held_orders(self, nation: int, password: str) -> bytes | None:
        """The order file the server holds for the nation (the game asks for it when a turn is opened), or None."""
        self.send(b"\x34" + struct.pack("<H", nation) + cstr(password))
        msg = self.expect(0x35)
        if len(msg) < 8 or msg[3] != 1:
            return None
        n = struct.unpack_from("<I", msg, 4)[0]
        data = msg[8:8 + n]
        return data if len(data) == n else None

    def submit(self, nation: int, password: str, data: bytes) -> bool:
        self.send(b"\x44" + struct.pack("<H", nation))
        self.send(b"\x20" + struct.pack("<H", nation) + cstr(password) + b"\x2c" + struct.pack("<I", len(data)) + data)
        body = self.expect(0x21)
        return len(body) > 1 and body[1] == 1

    def map_files(self) -> list[tuple[str, int]]:
        """(file name, size) of the files the game's maps need; names that end in .map, .d6m or .tga."""
        body = self.expect_after(b"\x1c", 0x1D)
        out, p = [], 3
        while p < len(body):
            e = body.find(0, p)
            if e < 0:
                break
            name = body[p:e].decode("latin-1")
            if name.lower().endswith((".map", ".d6m", ".tga", ".rgb", ".png")) and e + 9 <= len(body):
                out.append((name, struct.unpack_from("<I", body, e + 1)[0]))
                p = e + 9
            else:
                p = e + 1
        return out

    def expect_after(self, request: bytes, *ids: int) -> bytes:
        self.send(request)
        return self.expect(*ids)

    def download(self, name: str) -> bytes:
        """One map file by name."""
        self.send(b"\x0d" + cstr(name))
        t, body = self._next()
        while t != 0x69:
            t, body = self._next()
        size = struct.unpack_from("<I", body, 0)[0]
        if size > 4 * MAX_FRAME:
            raise NetError("NET_PROTOCOL", f"file of {size} bytes")
        got = bytearray()
        while len(got) < size:
            t, body = self._next()
            if t != 0x67:
                continue
            if len(body) < 16 or struct.unpack_from("<I", body, 8)[0] != len(got):
                raise NetError("NET_PROTOCOL", "file data out of order")
            got += body[16:]
            self.send(b"\x37\x01", tag=0x68)
        if len(got) != size or got[:1] != b"\x0e" or struct.unpack_from("<I", got, 1)[0] != size - 5:
            raise NetError("NET_PROTOCOL", f"file {name}: {len(got)} bytes, announced {size}")
        return bytes(got[5:])
