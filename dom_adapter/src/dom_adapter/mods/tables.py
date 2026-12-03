"""In-memory copies of the vanilla data tables that a mod stack edits (mods/compiler.py), and their writer.

Two kinds of table:
  - keyed: one row per id (BaseU, BaseI, spells, weapons, armors, MagicSites, nations, effects_*), written back in
    the vanilla column order with new rows after the vanilla ones;
  - multi: several rows per owner (attributes_by_nation, *_types_by_nation, realms, attributes_by_spell,
    protections_by_armor), edited by owner.

The readers in staticdata/loader.py take a data set folder that holds only the changed tables; any table not written
there is read from staticdata/vanilla/. So writing a table is all or nothing: the whole table, vanilla rows included.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from ..staticdata.loader import VANILLA


def _read_rows(path: Path, quoting=csv.QUOTE_MINIMAL) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        r = csv.DictReader(f, delimiter="\t", quoting=quoting)
        rows = list(r)
        return list(r.fieldnames or []), rows


class Keyed:
    def __init__(self, name: str, key: str = "id", suffix: str = ".csv", quoting=csv.QUOTE_MINIMAL):
        self.name, self.key, self.suffix, self.quoting = name, key, suffix, quoting
        self.header, rows = _read_rows(VANILLA / f"{name}{suffix}", quoting)
        self.rows: dict[int, dict[str, str]] = {}
        for row in rows:
            try:
                self.rows[int(row[key])] = row
            except (ValueError, KeyError, TypeError):
                continue
        self.vanilla_ids = set(self.rows)
        self.dirty = False

    def blank(self, rid: int) -> dict[str, str]:
        row = {c: "" for c in self.header}
        row[self.key] = str(rid)
        return row

    def new(self, rid: int) -> dict[str, str]:
        row = self.blank(rid)
        self.rows[rid] = row
        self.dirty = True
        return row

    def get(self, rid: int) -> dict[str, str] | None:
        return self.rows.get(rid)

    def next_free(self, start: int) -> int:
        i = start
        while i in self.rows:
            i += 1
        return i

    def write(self, folder: Path) -> None:
        buf = io.StringIO(newline="")
        w = csv.DictWriter(buf, fieldnames=self.header, delimiter="\t", extrasaction="ignore",
                           quoting=self.quoting, lineterminator="\n")
        w.writeheader()
        order = [i for i in self.rows if i in self.vanilla_ids] + sorted(i for i in self.rows if i not in self.vanilla_ids)
        for i in order:
            w.writerow(self.rows[i])
        (folder / f"{self.name}{self.suffix}").write_text(buf.getvalue(), encoding="utf-8")


class Multi:
    """Rows grouped by an owner column (nation_number, monster_number, spell_number ...)."""

    def __init__(self, name: str, owner: str):
        self.name, self.owner = name, owner
        path = VANILLA / f"{name}.csv"
        self.header, self.rows = _read_rows(path) if path.exists() else ([owner, "end"], [])
        self.dirty = False

    def of(self, oid: int) -> list[dict[str, str]]:
        return [r for r in self.rows if r.get(self.owner) == str(oid)]

    def drop(self, pred) -> int:
        before = len(self.rows)
        self.rows = [r for r in self.rows if not pred(r)]
        if len(self.rows) != before:
            self.dirty = True
        return before - len(self.rows)

    def add(self, **vals) -> None:
        row = {c: "" for c in self.header}
        row.update({k: str(v) for k, v in vals.items()})
        self.rows.append(row)
        self.dirty = True

    def write(self, folder: Path) -> None:
        buf = io.StringIO(newline="")
        w = csv.DictWriter(buf, fieldnames=self.header, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in self.rows:
            w.writerow(r)
        (folder / f"{self.name}.csv").write_text(buf.getvalue(), encoding="utf-8")
