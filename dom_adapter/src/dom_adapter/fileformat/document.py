"""Document = header + body + trailing checksum, with byte-exact serialization."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..binio import checksum as cks
from ..binio.cursor import Reader
from ..binio.tree import Blob, Field, Record
from .header import parse_header, file_kind

BodyParser = Callable[[Reader, str, Record], Record]


@dataclass
class Document:
    root: Record
    kind: str
    version: int
    source_len: int

    @property
    def header(self) -> Record:
        return self.root.child("header")

    @property
    def body(self) -> Record:
        return self.root.child("body")

    def serialize(self, recompute_checksum: bool = True) -> bytes:
        payload = self.header.encode() + self.body.encode()
        if self.kind == "ftherlnd":
            tail = 0
        elif recompute_checksum:
            tail = cks.checksum(payload)
        else:
            tail = self.root.get("checksum")
        self.root.set("checksum", tail)
        return payload + self.root.child("checksum").encode()

    def unknown_ratio(self) -> float:
        return self.root.unknown_bytes() / max(1, self.source_len)


def parse_document(data: bytes, body_parser: BodyParser | None = None) -> Document:
    r = Reader(data)
    header = parse_header(r)
    kind = file_kind(header)
    body_start = r.pos
    body_end = len(data) - 2
    if body_parser is None:
        body = Record(offset=body_start, kind="body",
                      children=[Blob(offset=body_start, data=data[body_start:body_end], name="unparsed")])
    else:
        body = body_parser(Reader(data[:body_end], body_start), kind, header)
    stored = cks.stored(data)
    root = Record(offset=0, kind="file",
                  children=[header, body, Field(offset=body_end, name="checksum", codec="u16", value=stored)])
    return Document(root=root, kind=kind, version=header.get("version"), source_len=len(data))
