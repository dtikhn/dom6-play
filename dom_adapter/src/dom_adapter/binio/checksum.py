"""Trailing 16-bit checksum of .trn / .2h / pretender files.

Verified on 27 local files (docs/RE_LOG.md, experiment E1): the last two bytes
of a file are `state & 0xFFFF` where, over every preceding byte b,
    state = (state + T[(b + state) & 0xFF]) & 0xFFFFFFFF
and T is the first 256 outputs of glibc random() seeded with 1.
`ftherlnd` stores 0 instead (not checksummed).
"""
from __future__ import annotations

import struct


def _glibc_rand_table() -> tuple[int, ...]:
    r = [0] * 600
    r[0] = 1
    for i in range(1, 31):
        r[i] = (16807 * r[i - 1]) % 2147483647
    for i in range(31, 34):
        r[i] = r[i - 31]
    for i in range(34, 600):
        r[i] = (r[i - 31] + r[i - 3]) & 0xFFFFFFFF
    return tuple((r[i] >> 1) & 0x7FFFFFFF for i in range(344, 600))


TABLE = _glibc_rand_table()


def checksum(payload: bytes) -> int:
    state = 0
    t = TABLE
    for b in payload:
        state = (state + t[(b + state) & 0xFF]) & 0xFFFFFFFF
    return state & 0xFFFF


def append_checksum(payload: bytes) -> bytes:
    return payload + struct.pack("<H", checksum(payload))


def verify(data: bytes) -> bool:
    if len(data) < 2:
        return False
    stored = struct.unpack_from("<H", data, len(data) - 2)[0]
    return checksum(data[:-2]) == stored


def stored(data: bytes) -> int:
    return struct.unpack_from("<H", data, len(data) - 2)[0]
