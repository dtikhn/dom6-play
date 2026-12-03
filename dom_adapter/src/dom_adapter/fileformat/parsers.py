"""Body parser dispatch: (reader, kind, header) -> Record('body').

Each file kind is a sequence of stages. A stage that fails leaves the reader
where the stage started and everything from there on becomes a Blob, so
serialization stays byte-exact while the format is still being mapped.
"""
from __future__ import annotations

import logging
from typing import Callable

from ..binio.cursor import Reader
from ..binio.tree import Blob, Field, Record
from .commander import parse_commander, parse_commanders
from .design import parse_design, parse_designs
from .diplomacy import parse_diplomacy
from .kingdom import parse_kingdoms, parse_own_kingdom
from .nation import parse_nation_block
from .land import parse_lands
from .settings import parse_preamble
from . import turnlog
from .unit import parse_unit, parse_units

log = logging.getLogger(__name__)

Stage = Callable[[Reader, int, Record], list]


def _preamble(r, v, h):
    return parse_preamble(r, v, with_passwords=False)


def _preamble_ftherlnd(r, v, h):
    return parse_preamble(r, v, with_passwords=True)


def _lands(r, v, h):
    return [parse_lands(r)]


def _kingdoms(r, v, h):
    return [parse_kingdoms(r)]


def _own_kingdom(r, v, h):
    return [parse_own_kingdom(r)]


def _nation_2h(r, v, h):
    return [parse_nation_block(r, with_nation_id=False)]


def _nation_trn(r, v, h):
    return [parse_nation_block(r, with_nation_id=True)]


def _diplomacy(r, v, h):
    return [parse_diplomacy(r)]


def _tail(r, v, h):
    if len(r.buf) - r.pos != 5:
        raise ValueError(f"unexpected tail length {len(r.buf) - r.pos}")
    b = Blob(offset=r.pos, data=bytes(r.buf[r.pos:]), name="tail")
    r.pos = len(r.buf)
    return [b]


def _one(fn):
    return lambda r, v, h: [fn(r)]


def _units(r, v, h):
    return [parse_units(r)]


def _commanders(r, v, h):
    return [parse_commanders(r)]


def _designs(r, v, h):
    return [parse_designs(r)]


def _pretender_unit(r, v, h):
    koff = r.pos
    k = r.i32()
    u = parse_unit(r, k)
    u.children.insert(0, Field(offset=koff, name="id", codec="i32", value=k))
    u.offset = koff
    return [u]


def _pretender_commander(r, v, h):
    koff = r.pos
    k = r.i32()
    c = parse_commander(r, k)
    c.children.insert(0, Field(offset=koff, name="cnr", codec="i32", value=k))
    c.offset = koff
    return [c]


def _design(r, v, h):
    return [parse_design(r)]


STAGES: dict[str, list[tuple[str, Stage]]] = {
    "trn": [("preamble", _preamble), ("lands", _lands), ("kingdoms", _kingdoms), ("units", _units),
            ("commanders", _commanders), ("designs", _designs), ("nation", _nation_trn),
            ("mercenaries", _one(turnlog.parse_mercenaries)), ("enchantments", _one(turnlog.parse_enchantments)),
            ("hall_of_fame", _one(turnlog.parse_hall_of_fame)), ("messages", _one(turnlog.parse_messages)),
            ("item_states", _one(turnlog.parse_item_states)), ("relations", _one(turnlog.parse_relations)),
            ("statistics", _one(turnlog.parse_statistics)), ("battles", _one(turnlog.parse_battles))],
    "ftherlnd": [("preamble", _preamble_ftherlnd)],
    "2h": [("lands", _lands), ("kingdoms", _own_kingdom), ("nation", _nation_2h), ("units", _units),
           ("commanders", _commanders), ("diplomacy", _diplomacy), ("tail", _tail)],
    "pretender": [("unit", _pretender_unit), ("commander", _pretender_commander), ("design", _design)],
}


def parse_body(r: Reader, kind: str, header: Record) -> Record:
    start = r.pos
    children: list = []
    end = len(r.buf)
    version = header.get("version")
    failed = None
    stages = STAGES.get(kind, [])
    for i, (name, stage) in enumerate(stages):
        save = r.pos
        try:
            children += stage(r, version, header)
        except Exception as e:  # noqa: BLE001 - any failure degrades to a blob
            log.warning("%s: stage %s not parsed (%s: %s); rest kept as blob", kind, name, type(e).__name__, e)
            failed = {"stage": name, "skipped": [n for n, _ in stages[i:]], "error": f"{type(e).__name__}: {e}"}
            r.pos = save
            break
    if r.pos < end:
        blob = Blob(offset=r.pos, data=bytes(r.buf[r.pos:end]), name="unparsed")
        blob.stage_error = failed            # read by load_game: the stages a reader must report as unavailable
        children.append(blob)
    return Record(offset=start, kind="body", children=children)
