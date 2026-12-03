"""Declarative field tables.

A table is an ordered list of `F(name, codec, status, note)`; `parse_table`
runs it over a Reader and returns Field nodes with offsets. Tables live in
`fileformat/*.py` next to their evidence notes.
"""
from __future__ import annotations

from dataclasses import dataclass

from .cursor import Reader, INT_SIZES
from .tree import Field, STATUS_CONFIRMED


@dataclass(frozen=True)
class F:
    name: str
    codec: str
    status: str = STATUS_CONFIRMED
    note: str = ""
    size: int | None = None  # for codec 'bytes'


def parse_table(r: Reader, table: list[F]) -> list[Field]:
    out: list[Field] = []
    for f in table:
        off = r.pos
        if f.codec in INT_SIZES:
            v = r.int(f.codec)
        elif f.codec == "xstr":
            v = r.xstr()
        elif f.codec == "secret":
            v = r.secret()
        elif f.codec == "pint":
            v = r.pint()
        elif f.codec == "bytes":
            v = r.bytes(f.size)
        else:
            raise ValueError(f"unknown codec {f.codec} for {f.name}")
        out.append(Field(offset=off, name=f.name, codec=f.codec, value=v, status=f.status, note=f.note))
    return out
