"""Span-preserving parse tree.

A parsed file is a tree of nodes. `Field` nodes carry a decoded value with a
codec; `Blob` nodes carry bytes we do not (yet) understand; `Record` nodes
group children. Serialization is the concatenation of the children, so a
freshly parsed document round-trips byte-for-byte, and reverse engineering
proceeds by carving fields out of blobs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator

from .cursor import encode_value, INT_SIZES

STATUS_UNKNOWN = "unknown"
STATUS_HYPOTHESIS = "hypothesis"
STATUS_CONFIRMED = "confirmed"


@dataclass
class Node:
    offset: int = -1  # offset in the source buffer at parse time (informative only)

    def encode(self) -> bytes:
        raise NotImplementedError

    def size(self) -> int:
        return len(self.encode())


@dataclass
class Field(Node):
    name: str = ""
    codec: str = "u8"
    value: Any = None
    status: str = STATUS_CONFIRMED
    note: str = ""

    def encode(self) -> bytes:
        return encode_value(self.codec, self.value)

    def size(self) -> int:
        if self.codec in INT_SIZES:
            return INT_SIZES[self.codec]
        return len(self.encode())


@dataclass
class Blob(Node):
    data: bytes = b""
    name: str = "blob"

    def encode(self) -> bytes:
        return self.data

    def size(self) -> int:
        return len(self.data)


@dataclass
class Record(Node):
    kind: str = ""
    key: Any = None
    children: list[Node] = field(default_factory=list)

    def encode(self) -> bytes:
        return b"".join(c.encode() for c in self.children)

    # --- navigation -----------------------------------------------------
    def child(self, name: str) -> Node:
        """The first child called `name` (a Field's or Blob's name, a Record's kind).

        Looked up through an index of first positions (foxgame T92: `dom write` spent most of its 324 s in a linear
        scan here, 54 million calls). The index is checked on every hit and rebuilt when the children list changed
        length or the node at the indexed position is no longer that name, so edits to `children` are safe."""
        kids = self.children
        idx = self.__dict__.get("_idx")
        fresh = idx is None or idx[0] is not kids or idx[1] != len(kids)
        if fresh:
            idx = self._index()
        pos = idx[2].get(name)
        if pos is not None and _node_name(kids[pos]) == name:
            return kids[pos]
        if not fresh:                 # a node renamed or replaced in place since the index was built: look again
            pos = self._index()[2].get(name)
            if pos is not None:
                return kids[pos]
        raise KeyError(name)

    def _index(self):
        first: dict[str, int] = {}
        for i, c in enumerate(self.children):
            first.setdefault(_node_name(c), i)
        idx = (self.children, len(self.children), first)
        self.__dict__["_idx"] = idx
        return idx

    def get(self, name: str) -> Any:
        c = self.child(name)
        return c.value if isinstance(c, Field) else c

    def set(self, name: str, value: Any) -> None:
        c = self.child(name)
        if not isinstance(c, Field):
            raise TypeError(f"{name} is not a Field")
        c.value = value

    def fields(self) -> dict[str, Any]:
        return {c.name: c.value for c in self.children if isinstance(c, Field)}

    def records(self, kind: str | None = None) -> list["Record"]:
        return [c for c in self.children if isinstance(c, Record) and (kind is None or c.kind == kind)]

    def record(self, kind: str, key: Any) -> "Record":
        for c in self.children:
            if isinstance(c, Record) and c.kind == kind and c.key == key:
                return c
        raise KeyError((kind, key))

    def walk(self, path: str = "") -> Iterator[tuple[str, Node]]:
        for c in self.children:
            if isinstance(c, Record):
                sub = f"{path}/{c.kind}" + (f"[{c.key}]" if c.key is not None else "")
                yield sub, c
                yield from c.walk(sub)
            elif isinstance(c, Field):
                yield f"{path}/{c.name}", c
            else:
                yield f"{path}/{c.name}", c

    def unknown_bytes(self) -> int:
        n = 0
        for c in self.children:
            if isinstance(c, Blob):
                n += c.size()
            elif isinstance(c, Record):
                n += c.unknown_bytes()
            elif isinstance(c, Field) and c.status == STATUS_UNKNOWN:
                n += c.size()
        return n


def _node_name(c: Node) -> str | None:
    if isinstance(c, Record):
        return c.kind
    return getattr(c, "name", None)


def is_password(node: Node) -> bool:
    """A header password or one of the host's stored passwords (not other text in the same encoding)."""
    import re
    return isinstance(node, Field) and node.codec == "secret" and bool(re.fullmatch(r"(master_)?password|pw\d+", node.name or ""))


def shown_value(node: "Field") -> Any:
    """A field's value for any output: a password is never printed, only whether one is set."""
    if is_password(node):
        return "<set>" if node.value else ""
    return node.value


def describe(node: Node, indent: int = 0, max_blob: int = 16) -> str:
    pad = "  " * indent
    if isinstance(node, Field):
        v = shown_value(node)
        if isinstance(v, int) and node.codec != "f32":
            vs = f"{v} ({v & 0xFFFFFFFF:#x})" if v < 0 else f"{v} ({v:#x})"
        else:
            vs = repr(v)
        flag = "" if node.status == STATUS_CONFIRMED else f" [{node.status}]"
        return f"{pad}{node.offset:#08x} {node.name}: {node.codec} = {vs}{flag}\n"
    if isinstance(node, Blob):
        head = node.data[:max_blob].hex(" ")
        more = " ..." if len(node.data) > max_blob else ""
        return f"{pad}{node.offset:#08x} <{node.name} {len(node.data)} bytes> {head}{more}\n"
    assert isinstance(node, Record)
    key = f"[{node.key}]" if node.key is not None else ""
    s = f"{pad}{node.offset:#08x} {node.kind}{key} ({node.size()} bytes)\n"
    for c in node.children:
        s += describe(c, indent + 1, max_blob)
    return s
