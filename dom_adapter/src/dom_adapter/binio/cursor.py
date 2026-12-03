"""Primitive readers/writers for the Dominions 6 save-file serialization.

Facts (verified on real files, see docs/RE_LOG.md):
- all integers are little-endian;
- plain strings are XOR 0x4F per byte, terminated by a raw 0x4F (encoded NUL);
- "secret" strings (passwords) use a rolling XOR: key starts at 0x78, each
  plaintext byte is XORed with the key, then key = (key + plaintext) & 0xFF;
  the terminating NUL is encoded the same way.
"""
from __future__ import annotations

import struct

XOR_KEY = 0x4F
SECRET_KEY0 = 0x78

_INT_FORMATS = {
    "u8": "<B", "i8": "<b",
    "u16": "<H", "i16": "<h",
    "u32": "<I", "i32": "<i",
    "u64": "<Q", "i64": "<q",
    "f32": "<f",
}
INT_SIZES = {k: struct.calcsize(v) for k, v in _INT_FORMATS.items()}


class ReadError(Exception):
    pass


def decode_xstr(buf: bytes | memoryview, pos: int) -> tuple[str, int]:
    """Decode a XOR-0x4F string at pos. Returns (text, bytes_consumed)."""
    out = bytearray()
    i = pos
    n = len(buf)
    while True:
        if i >= n:
            raise ReadError(f"unterminated xstr at {pos:#x}")
        b = buf[i]
        i += 1
        if b == XOR_KEY:
            break
        out.append(b ^ XOR_KEY)
    return out.decode("latin-1"), i - pos


def encode_xstr(text: str) -> bytes:
    raw = text.encode("latin-1")
    if 0 in raw:
        raise ValueError("xstr cannot contain NUL")
    return bytes(b ^ XOR_KEY for b in raw) + bytes([XOR_KEY])


def decode_secret(buf: bytes | memoryview, pos: int) -> tuple[str, int]:
    out = bytearray()
    key = SECRET_KEY0
    i = pos
    n = len(buf)
    while True:
        if i >= n:
            raise ReadError(f"unterminated secret at {pos:#x}")
        c = buf[i]
        i += 1
        p = c ^ key
        if p == 0:
            break
        out.append(p)
        key = (key + p) & 0xFF
    return out.decode("latin-1"), i - pos


def recover_utf8(s: str | None) -> str | None:
    """Text is stored one byte per character and read as latin-1, but the game client writes what a player types
    as UTF-8 (foxgame T9: a Russian letter; generated names such as 'Van D\\xc3\\xbck'). Give the text back decoded
    when its bytes are valid UTF-8; leave real latin-1 text ('G\\xfcnter') as it is. Run this BEFORE dropping
    control characters: bytes 0x80-0x9F read as latin-1 are controls and are the second byte of half the Cyrillic
    letters (П Р С Т р с т ...)."""
    if not s or all(ord(ch) < 128 for ch in s):
        return s
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def to_stored(text: str) -> str:
    """The one-byte-per-character form of player text for the file: latin-1 text as it is, anything else as its
    UTF-8 bytes, which is how the game client stores what a person types. `recover_utf8` reads it back."""
    try:
        text.encode("latin-1")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8").decode("latin-1")


def encode_secret(text: str) -> bytes:
    raw = text.encode("latin-1") + b"\x00"
    key = SECRET_KEY0
    out = bytearray()
    for p in raw:
        out.append(p ^ key)
        key = (key + p) & 0xFF
    return bytes(out)


PINT_ESCAPE = 0x81
PINT_END = 0xFF


def decode_pint(buf, pos: int) -> tuple[int, int]:
    """Compact int: one byte 0..127, or 0x81 + i16, or 0xff meaning -1 (list end).
    Returns (value, consumed)."""
    b = buf[pos]
    if b == PINT_END:
        return -1, 1
    if b == PINT_ESCAPE:
        (v,) = struct.unpack_from("<h", buf, pos + 1)
        return v, 3
    if b < 0x80:
        return b, 1
    raise ReadError(f"unexpected packed-int lead byte {b:#x} at {pos:#x}")


def encode_pint(v: int) -> bytes:
    if v == -1:
        return bytes([PINT_END])
    if 0 <= v < 0x80:
        return bytes([v])
    return bytes([PINT_ESCAPE]) + struct.pack("<h", v)


class Reader:
    __slots__ = ("buf", "pos")

    def __init__(self, buf: bytes, pos: int = 0):
        self.buf = buf
        self.pos = pos

    def remaining(self) -> int:
        return len(self.buf) - self.pos

    def eof(self) -> bool:
        return self.pos >= len(self.buf)

    def int(self, codec: str) -> int | float:
        fmt = _INT_FORMATS[codec]
        size = INT_SIZES[codec]
        if self.pos + size > len(self.buf):
            raise ReadError(f"need {size} bytes for {codec} at {self.pos:#x}, have {self.remaining()}")
        (v,) = struct.unpack_from(fmt, self.buf, self.pos)
        self.pos += size
        return v

    def peek(self, codec: str, offset: int = 0) -> int | float:
        fmt = _INT_FORMATS[codec]
        (v,) = struct.unpack_from(fmt, self.buf, self.pos + offset)
        return v

    def bytes(self, n: int) -> bytes:
        if self.pos + n > len(self.buf):
            raise ReadError(f"need {n} bytes at {self.pos:#x}, have {self.remaining()}")
        v = self.buf[self.pos:self.pos + n]
        self.pos += n
        return bytes(v)

    def xstr(self) -> str:
        s, n = decode_xstr(self.buf, self.pos)
        self.pos += n
        return s

    def pint(self) -> int:
        v, n = decode_pint(self.buf, self.pos)
        self.pos += n
        return v

    def secret(self) -> str:
        s, n = decode_secret(self.buf, self.pos)
        self.pos += n
        return s

    def u8(self): return self.int("u8")
    def i8(self): return self.int("i8")
    def u16(self): return self.int("u16")
    def i16(self): return self.int("i16")
    def u32(self): return self.int("u32")
    def i32(self): return self.int("i32")
    def u64(self): return self.int("u64")
    def i64(self): return self.int("i64")
    def f32(self): return self.int("f32")


class Writer:
    __slots__ = ("out",)

    def __init__(self):
        self.out = bytearray()

    def int(self, codec: str, v: int | float) -> None:
        self.out += struct.pack(_INT_FORMATS[codec], v)

    def bytes(self, b: bytes) -> None:
        self.out += b

    def xstr(self, s: str) -> None:
        self.out += encode_xstr(s)

    def secret(self, s: str) -> None:
        self.out += encode_secret(s)

    def getvalue(self) -> bytes:
        return bytes(self.out)


def encode_value(codec: str, value) -> bytes:
    """Encode one value with a codec name ('u16', 'xstr', 'secret', 'bytes')."""
    if codec in _INT_FORMATS:
        return struct.pack(_INT_FORMATS[codec], value)
    if codec == "xstr":
        return encode_xstr(value)
    if codec == "secret":
        return encode_secret(value)
    if codec == "pint":
        return encode_pint(value)
    if codec == "bytes":
        return bytes(value)
    raise ValueError(f"unknown codec {codec}")


def decode_value(codec: str, buf: bytes, pos: int, size: int | None = None):
    """Decode one value; returns (value, consumed)."""
    if codec in _INT_FORMATS:
        (v,) = struct.unpack_from(_INT_FORMATS[codec], buf, pos)
        return v, INT_SIZES[codec]
    if codec == "xstr":
        return decode_xstr(buf, pos)
    if codec == "secret":
        return decode_secret(buf, pos)
    if codec == "pint":
        return decode_pint(buf, pos)
    if codec == "bytes":
        if size is None:
            raise ValueError("bytes codec needs a size")
        return bytes(buf[pos:pos + size]), size
    raise ValueError(f"unknown codec {codec}")
