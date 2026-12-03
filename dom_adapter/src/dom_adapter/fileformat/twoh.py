"""Synthesize a fresh `.2h` order file from a `.trn` turn file.

After the host runs, `<nation>.2h` keeps the previous turn's number; only
opening the nation in the GUI writes a new one. An unattended player needs
the same file without the GUI. The GUI-written `.2h` is a projection of the
`.trn` (verified byte-for-byte on same-turn pairs, docs/RE_LOG.md E14):

  header       copied, with file_type 0, status 1 (0 after End Turn), compnbr
               (a per-GUI-process number; random here) and the game name
               without the network `srvgame_` prefix
  lands        the land records whose owner is the nation, in trn order, u32 -1
  kingdoms     the nation's kingdom record (unfinished = 1, 0 after End Turn)
  nation       the trn nation block without its leading nation id
  units        the unit records whose nation is the nation, with bit 0x08 of
               byte +24 cleared (the GUI clears it; "arrived this turn" is the
               hypothesis), i32 -1
  commanders   the commander records whose unit is among those units, i32 -1
  diplomacy    empty list (i32 -1)
  tail         00 02 31 00 00
  checksum     recomputed
"""
from __future__ import annotations

import random
from copy import deepcopy

from ..binio import checksum as cks
from ..binio.cursor import Reader
from ..binio.tree import Blob, Field, Record
from .document import Document, parse_document
from .land import LAND_LIST_END

TAIL_638 = bytes.fromhex("0002310000")
UNIT_FLAG_NEW_THIS_TURN = 0x08  # hypothesis: unit byte +24, cleared by the GUI when it writes the 2h
STAGES_2H = ["lands", "kingdoms", "nation", "units", "commanders", "diplomacy", "tail"]


class SynthError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _end(codec: str, value: int) -> Field:
    return Field(name="end", codec=codec, value=value)


def build_2h(trn: Document, *, end_turn: bool = False, compnbr: int | None = None) -> Document:
    """A fresh order-file Document for the nation of `trn`."""
    if trn.kind != "trn":
        raise SynthError("NOT_A_TRN", f"expected a turn file, got {trn.kind}")
    body = trn.body
    try:
        lands, kingdoms, units = body.child("lands"), body.child("kingdoms"), body.child("units")
        commanders, nation = body.child("commanders"), body.child("nation")
    except KeyError as e:
        raise SynthError("TRN_NOT_PARSED", f"turn file section {e} not parsed; cannot synthesize an order file") from e
    nid = trn.header.get("nation")

    header = deepcopy(trn.header)
    header.set("file_type", 0)
    header.set("status", 0 if end_turn else 1)
    header.set("compnbr", random.randint(1, 32767) if compnbr is None else int(compnbr))
    name = header.get("game_name")
    if name.startswith("srvgame_"):
        header.set("game_name", name[len("srvgame_"):])

    own_lands = [deepcopy(l) for l in lands.records("land") if l.get("owner") == nid]
    lands2 = Record(kind="lands", children=own_lands + [_end("u32", LAND_LIST_END)])

    try:
        kd = deepcopy(kingdoms.record("kingdom", nid))
    except KeyError as e:
        raise SynthError("NO_KINGDOM", f"no kingdom record for nation {nid} in the turn file") from e
    kd.set("unfinished", 0 if end_turn else 1)
    kingdoms2 = Record(kind="kingdoms", children=[kd])

    nation2 = deepcopy(nation)
    nation2.children = [c for c in nation2.children if not (isinstance(c, Field) and c.name == "nation_id")]

    own_units: list[Record] = []
    unit_ids: set[int] = set()
    for u in units.records("unit"):
        if u.get("nation") != nid:
            continue
        u2 = deepcopy(u)
        b = u2.get("unk_24")
        u2.set("unk_24", bytes([b[0] & ~UNIT_FLAG_NEW_THIS_TURN]) + b[1:])
        own_units.append(u2)
        unit_ids.add(u2.key)
    units2 = Record(kind="units", children=own_units + [_end("i32", -1)])

    own_cmdrs = [deepcopy(c) for c in commanders.records("commander") if c.get("unit_id") in unit_ids]
    commanders2 = Record(kind="commanders", children=own_cmdrs + [_end("i32", -1)])

    diplomacy = Record(kind="diplomacy", children=[_end("i32", -1)])
    tail = Blob(data=TAIL_638, name="tail")
    body2 = Record(kind="body", children=[lands2, kingdoms2, nation2, units2, commanders2, diplomacy, tail])
    root = Record(kind="file", children=[header, body2, Field(name="checksum", codec="u16", value=0)])
    return Document(root=root, kind="2h", version=trn.version, source_len=0)


def synthesize_2h(trn_bytes: bytes, *, end_turn: bool = False, compnbr: int | None = None) -> bytes:
    """`build_2h` on raw bytes, serialized and self-checked: the result parses
    with every 2h stage, its checksum verifies, and it keeps the nation's
    commanders."""
    from .parsers import parse_body
    trn = parse_document(trn_bytes, parse_body)
    doc = build_2h(trn, end_turn=end_turn, compnbr=compnbr)
    out = doc.serialize()
    check = parse_document(out, parse_body)
    kinds = [c.kind if isinstance(c, Record) else c.name for c in check.body.children]
    if kinds != STAGES_2H:
        raise SynthError("SELF_CHECK", f"synthesized file parses as {kinds}, expected {STAGES_2H}")
    if not cks.verify(out):
        raise SynthError("SELF_CHECK", "synthesized file fails its own checksum")
    n_cmdrs = len(doc.body.child("commanders").records("commander"))
    n_check = len(check.body.child("commanders").records("commander"))
    if n_cmdrs != n_check:
        raise SynthError("SELF_CHECK", f"{n_cmdrs} commanders built, {n_check} parsed back")
    return out


def summary(h2: bytes) -> dict:
    """Counts for the CLI envelope."""
    from .parsers import parse_body
    d = parse_document(h2, parse_body)
    b = d.body
    return {"turn": d.header.get("turn"), "nation": d.header.get("nation"), "compnbr": d.header.get("compnbr"),
            "status": d.header.get("status"), "bytes": len(h2),
            "own_provinces": len(b.child("lands").records("land")), "units": len(b.child("units").records("unit")),
            "commanders": len(b.child("commanders").records("commander"))}


def header_of(data: bytes) -> Record:
    from .header import parse_header
    return parse_header(Reader(data))
