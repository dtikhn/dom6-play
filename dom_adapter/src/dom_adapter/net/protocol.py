"""The game client's side of the Dominions 6 server protocol (docs/RE_LOG.md E57, capture corpus/net/cap1).

Everything here was read from one captured session between the 6.37 client and a 6.37 `--tcpserver`; what the
capture did not show is marked as a hypothesis.

Frames. One byte `tag`, one byte `H` (plain) or `J` (zlib), u32 length, body. A `J` body is u32 plain length +
zlib data. The tag is 'f' for ordinary messages. A file sent by the server comes as an 'i' frame (u32 size) and
a 'g' frame (16 bytes: size, a check value, 0, the check value again; then the message), and the client answers
with an 'h' frame `37 01`. The server also sends a lone byte 'e' about every two minutes (keepalive).

Messages (first body byte):
  3d  hello: u16 game version (637; net_version()), u32 (differs per client process; meaning unknown)   -> 04
  03  status request                                                                    -> 04
  04  status (see parse_status)
  11  -> 12: a u16 list ended by ffff (empty in the capture; the mod list is a hypothesis)
  01  the nations this client plays: 500 bytes, [nation] = 1
  19  registration: u32 serial ^ 0x64, u32 47, u32 613 (the last two are constants of the capture)
      The server checks the number and drops the connection when it is not a valid one (E59): send the
      installation's own, or nothing. Turn download and order upload work without 01/19/05/15.
  05, 15  -> 02, 06 (500 bytes), 16: (u16 nation, u32 check value of its order file)* ffff, u32
  13  -> 14: the map files with sizes and check values
  07  turn file request: u16 nation, password as a C string (plain text)   -> file message 08
  08  u8 ok; when ok: 2b, u32 length, the .trn
  09  order file: u16 nation, password C string, 2c, u32 length, the .2h    -> 0a, u8 ok
  34  pretender file: u16 nation, 2c, u32 length, the file
  24  progress text from the server (C string), sent unasked while it creates a game or hosts
  0b  goodbye                                                               -> 0c

The password travels as plain text: use a password that is used nowhere else.
"""
from __future__ import annotations

import os
import socket
import struct
import zlib
from dataclasses import dataclass, field

GAME_VERSION = 637          # the version of the captures; the hello sends net_version()


def net_version() -> int:
    """The game version a client announces (637 for 6.37): $DOM6_NET_VERSION, else the installed executable's,
    else 637. The lobby lists no games to a client of an older version (E68, E69: '0 games' after the 6.39 update)."""
    env = os.environ.get("DOM6_NET_VERSION")
    if env:
        return int(env)
    from ..oracle.game_exe import exe_version
    v = exe_version()
    return int(v.replace(".", "")) if v else GAME_VERSION
NATIONS = 250
COMPRESS_FROM = 64          # the capture shows H up to 34 bytes and J from 209; where the client switches is unknown
MAX_FRAME = 64 * 1024 * 1024
STATE = {1: "pretenders", 2: "running", 3: "hosting", 4: "over"}      # 3 and 4 from the lobby only (4: RE_LOG E82)
SLOT = {0: "empty", 1: "human", 2: "ai", 3: "special", -1: "defeated"}  # 1 from the capture; 2 and 3 after the Dominions 5
                                                                        # list; -1 the lobby's negative slots (E82)
SUBMITTED = {0: "none", 1: "unfinished", 2: "ended"}


class NetError(Exception):
    """A failure talking to the server. `code` is the CLI error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Status:
    name: str
    state: int
    era: int
    timer_ms: int
    turn: int
    turnkey: int
    slots: dict[int, int] = field(default_factory=dict)       # nation -> slot value, non-zero only
    submitted: dict[int, int] = field(default_factory=dict)   # nation -> 1 unfinished, 2 ended
    connected: dict[int, int] = field(default_factory=dict)
    unknown: dict = field(default_factory=dict)

    @property
    def running(self) -> bool:
        return self.state == 2

    @property
    def over(self) -> bool:
        """The game has ended (lobby state 4, foxgame T101, RE_LOG E82). The last turn's files are still handed
        out: the victory turn is fetched like any other."""
        return self.state == 4


def parse_status(body: bytes) -> Status:
    """Message 04. u32 (600 in the capture), u8 state (1 waiting for pretenders, 2 running), game name, 6 bytes
    (the first was 2 in an era-2 game at the start and 0 at turn 11: not the era for sure), i32 timer in ms (-1 none; counts down before the start and before hosting), one byte,
    six arrays of 250 bytes (0: nation slot, 2: orders received, 4: connected now; 1, 3, 5 were zero), i32 turn
    (-1 before the start), one byte, u32 turn key (equal to the turnkey in the header of that turn's files)."""
    if not body or body[0] != 0x04:
        raise NetError("NET_PROTOCOL", f"expected a status message, got {body[:1].hex() or 'nothing'}")
    end = body.index(0, 6)
    name = body[6:end].decode("latin-1")
    p = end + 1
    need = p + 11 + 6 * NATIONS + 9
    if len(body) < need:
        raise NetError("NET_PROTOCOL", f"status message of {len(body)} bytes, expected {need}")
    misc = body[p:p + 6]
    timer = struct.unpack_from("<i", body, p + 6)[0]
    a = p + 11
    arr = [body[a + k * NATIONS:a + (k + 1) * NATIONS] for k in range(6)]
    t = a + 6 * NATIONS
    turn = struct.unpack_from("<i", body, t)[0]
    turnkey = struct.unpack_from("<I", body, t + 5)[0]
    nz = lambda b: {i: v for i, v in enumerate(b) if v}
    unknown = {"head": struct.unpack_from("<I", body, 1)[0], "misc": misc[1:].hex(), "byte_after_timer": body[p + 10],
               "byte_after_turn": body[t + 4]}
    for k in (1, 3, 5):
        if any(arr[k]):
            unknown[f"array{k}"] = nz(arr[k])
    return Status(name=name, state=body[5], era=misc[0], timer_ms=timer, turn=turn, turnkey=turnkey,
                  slots=nz(arr[0]), submitted=nz(arr[2]), connected=nz(arr[4]), unknown=unknown)


def frame(body: bytes, tag: int = 0x66) -> bytes:
    if len(body) >= COMPRESS_FROM:
        z = struct.pack("<I", len(body)) + zlib.compress(body)
        return bytes([tag, 0x4A]) + struct.pack("<I", len(z)) + z
    return bytes([tag, 0x48]) + struct.pack("<I", len(body)) + body


class FrameReader:
    """Cuts a byte stream into (tag, body) frames; lone keepalive bytes are dropped."""

    def __init__(self):
        self.buf = b""

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self.buf += data
        out = []
        while self.buf:
            b = self.buf
            if b[0] == 0x65:                       # keepalive; no frame in the capture has the tag 'e'
                self.buf = b[1:]
                continue
            if len(b) < 6:
                break
            if b[1] not in (0x48, 0x4A):
                raise NetError("NET_PROTOCOL", f"not a frame: {b[:6].hex()}")
            n = struct.unpack_from("<I", b, 2)[0]
            if n > MAX_FRAME:
                raise NetError("NET_PROTOCOL", f"frame of {n} bytes")
            if len(b) < 6 + n:
                break
            body = b[6:6 + n]
            if b[1] == 0x4A:
                plain = struct.unpack_from("<I", body, 0)[0]
                if plain > MAX_FRAME:
                    raise NetError("NET_PROTOCOL", f"frame of {plain} bytes")
                try:
                    body = zlib.decompress(body[4:])
                except zlib.error as e:
                    raise NetError("NET_PROTOCOL", f"bad compressed frame: {e}") from e
                if len(body) != plain:
                    raise NetError("NET_PROTOCOL", "compressed frame with a wrong length")
            out.append((b[0], body))
            self.buf = b[6 + n:]
        return out


def cstr(text: str) -> bytes:
    raw = (text or "").encode("latin-1")
    if b"\0" in raw:
        raise NetError("BAD_PASSWORD", "a password cannot hold a zero byte")
    return raw + b"\0"


def registration(serial: int) -> bytes:
    return bytes([0x19]) + struct.pack("<III", (serial ^ 0x64) & 0xFFFFFFFF, 47, 613)


def turn_request(nation: int, password: str) -> bytes:
    return bytes([0x07]) + struct.pack("<H", nation) + cstr(password)


def orders_message(nation: int, password: str, data: bytes) -> bytes:
    return bytes([0x09]) + struct.pack("<H", nation) + cstr(password) + b"\x2c" + struct.pack("<I", len(data)) + data


def pretender_message(nation: int, data: bytes) -> bytes:
    return bytes([0x34]) + struct.pack("<H", nation) + b"\x2c" + struct.pack("<I", len(data)) + data


class Client:
    """One connection to a server. Use as a context manager; every call raises NetError on failure."""

    def __init__(self, host: str, port: int, timeout: float = 30.0):
        self.host, self.port, self.timeout = host, port, timeout
        self.sock: socket.socket | None = None
        self.reader = FrameReader()
        self.queue: list[tuple[int, bytes]] = []
        self.progress: list[str] = []          # 24 texts seen on the way
        self.first_status: Status | None = None

    # -- transport
    def __enter__(self) -> "Client":
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError as e:
            raise NetError("NET_UNREACHABLE", f"cannot connect to {self.host}:{self.port}: {e}") from e
        self.send(bytes([0x3D]) + struct.pack("<HI", net_version(), int.from_bytes(os.urandom(3), "little")))
        self.first_status = parse_status(self.expect(0x04))
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.sock is None:
            return
        try:
            if exc_type is None:
                self.sock.settimeout(5)
                self.send(b"\x0b")
                self.expect(0x0C)
        except (NetError, OSError):
            pass
        finally:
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
                data = self.sock.recv(65536)
            except socket.timeout as e:
                raise NetError("NET_TIMEOUT", f"no answer from the server in {self.timeout:.0f} s") from e
            except OSError as e:
                raise NetError("NET_LOST", f"the connection broke: {e}") from e
            if not data:
                raise NetError("NET_LOST", "the server closed the connection")
            self.queue.extend(self.reader.feed(data))
        return self.queue.pop(0)

    def expect(self, *ids: int, tag: int = 0x66) -> bytes:
        """The next message with one of these ids; progress texts and messages nobody asked for are skipped."""
        for _ in range(10000):
            t, body = self._next()
            if t == 0x66 and body[:1] == b"\x24":
                text = body[1:].split(b"\0")[0].decode("latin-1")
                if text:
                    self.progress.append(text)
                continue
            if t == tag and body and body[0] in ids:
                return body
        raise NetError("NET_PROTOCOL", "the expected answer never came")

    def _file_message(self) -> bytes:
        """A message the server sends as a file: 'i' (u32 size), then 'g' frames; acknowledged with 'h' 37 01.
        One 'g' frame carried the whole 86 KB turn file; several frames for a larger one is a hypothesis."""
        t, body = self._next()
        while t != 0x69:
            if t == 0x66 and body[:1] == b"\x24":
                t, body = self._next()
                continue
            raise NetError("NET_PROTOCOL", f"expected a file, got frame {chr(t)!r} {body[:1].hex()}")
        size = struct.unpack_from("<I", body, 0)[0]
        if size > MAX_FRAME:
            raise NetError("NET_PROTOCOL", f"file of {size} bytes")
        got = b""
        first = True
        while len(got) < size:
            t, body = self._next()
            if t != 0x67:
                raise NetError("NET_PROTOCOL", f"expected file data, got frame {chr(t)!r}")
            got += body[16:] if first else body
            first = False
        if len(got) != size:
            raise NetError("NET_PROTOCOL", f"file of {len(got)} bytes, announced {size}")
        self.send(b"\x37\x01", tag=0x68)
        return got

    # -- conversation
    def status(self) -> Status:
        self.send(b"\x03")
        return parse_status(self.expect(0x04))

    def join(self, nations: list[int], serial: int) -> dict[int, int]:
        """Announce which nations this client plays, as the game does before it asks for a turn. Returns the
        server's check value per nation that has an order file there."""
        claim = bytearray(2 * NATIONS)
        for n in nations:
            claim[n] = 1
        self.send(b"\x11")
        self.expect(0x12)
        self.send(b"\x01" + bytes(claim))
        self.send(registration(serial))
        self.send(b"\x05")
        self.send(b"\x15")
        body = self.expect(0x16)
        held, p = {}, 1
        while p + 2 <= len(body):
            n = struct.unpack_from("<H", body, p)[0]
            if n == 0xFFFF:
                break
            held[n] = struct.unpack_from("<I", body, p + 2)[0]
            p += 6
        return held

    def fetch(self, nation: int, password: str) -> bytes | None:
        """The nation's turn file, or None when the server refuses (wrong password, or no such player)."""
        self.send(turn_request(nation, password))
        msg = self._file_message()
        if len(msg) < 2 or msg[0] != 0x08:
            raise NetError("NET_PROTOCOL", f"expected a turn file, got message {msg[:1].hex()}")
        if msg[1] != 1:
            return None
        if len(msg) < 7 or msg[2] != 0x2B:
            raise NetError("NET_PROTOCOL", "turn file message without a file")
        n = struct.unpack_from("<I", msg, 3)[0]
        data = msg[7:7 + n]
        if len(data) != n:
            raise NetError("NET_PROTOCOL", f"turn file of {len(data)} bytes, announced {n}")
        return data

    def submit(self, nation: int, password: str, data: bytes) -> bool:
        """Upload an order file. True when the server took it. It also takes a file of an older turn and then
        ignores it (seen in the capture), so the caller checks the turn first and the status afterwards."""
        self.send(orders_message(nation, password, data))
        body = self.expect(0x0A)
        return len(body) > 1 and body[1] == 1

    def upload_pretender(self, nation: int, data: bytes) -> None:
        """Send a pretender file while the game waits for pretenders. No answer comes; the status shows the slot."""
        self.send(pretender_message(nation, data))
