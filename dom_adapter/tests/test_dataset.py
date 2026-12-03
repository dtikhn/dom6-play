"""Data-set switching (plan 20): a data set folder overrides single tables, every cache built from static data follows
the switch, and switching back gives the vanilla answers again."""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from dom_adapter.staticdata import datasets
from dom_adapter.staticdata.datasets import VANILLA_SET, DataSet, use
from dom_adapter.staticdata.loader import STATIC, VANILLA

SRC = Path(__file__).parents[1] / "src" / "dom_adapter"


def _overlay(tmp_path: Path) -> Path:
    """A data set with one changed unit (Logrian Slinger renamed, hp 99) and one new summon spell for it."""
    folder = tmp_path / "ds"
    folder.mkdir()
    with (VANILLA / "BaseU.csv").open(encoding="utf-8", newline="") as f:
        r = csv.DictReader(f, delimiter="\t")
        header, rows = r.fieldnames, list(r)
    for row in rows:
        if row["id"] == "1":
            row["name"], row["hp"] = "Overlay Slinger", "99"
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=header, delimiter="\t", lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    (folder / "BaseU.csv").write_text(buf.getvalue(), encoding="utf-8")
    return folder


def test_switch_and_back(tmp_path):
    from dom_adapter.model.commander_info import mount_types
    from dom_adapter.staticdata.decode import summoned_by
    assert STATIC.unit_name(1) == "Logrian Slinger"
    vanilla_mounts = mount_types()
    summoned_by(1)
    ds = DataSet(key="test-overlay", root=_overlay(tmp_path))
    with use(ds):
        assert datasets.current() is ds
        assert STATIC.unit_name(1) == "Overlay Slinger"
        assert STATIC.units[1]["hp"] == "99"
        assert STATIC.spells[1]["name"] == "Minor Area Shock"        # a table the data set lacks: vanilla
        assert mount_types() == vanilla_mounts                         # rebuilt from the overlay, same content here
    assert datasets.current() is VANILLA_SET
    assert STATIC.unit_name(1) == "Logrian Slinger"


def test_vanilla_set_answers():
    assert VANILLA_SET.pristine("unit", 1, "cost") and VANILLA_SET.internal("unit", 1) is None
    assert VANILLA_SET.provenance("unit", 1) == [] and VANILLA_SET.touched("unit", 1) == set()
    assert datasets.activate(VANILLA_SET) is VANILLA_SET               # a no-op when already active


def test_hygiene_no_new_unregistered_caches():
    """Caches over static data must follow a data-set switch: new `lru_cache`s and direct `VANILLA` reads need a
    reason (an engine table no mod changes, or vanilla knowledge gated by `pristine`)."""
    allowed_lru = {"staticdata/loader.py", "staticdata/afflictions.py", "constraints/knowledge/forts.py",
                   "constraints/knowledge/manual.py", "constraints/knowledge/measured.py",
                   "constraints/knowledge/pd.py", "constraints/knowledge/prices.py",
                   "constraints/knowledge/recruitment.py", "pretender/__init__.py", "staticdata/datasets.py"}
    allowed_vanilla = {"staticdata/loader.py", "staticdata/afflictions.py", "report/spells.py", "mods/tables.py",
                       "mods/compile.py"}
    bad = []
    for p in SRC.rglob("*.py"):
        rel = p.relative_to(SRC).as_posix()
        text = p.read_text(encoding="utf-8")
        if "lru_cache(" in text and rel not in allowed_lru:
            bad.append(f"lru_cache in {rel}")
        if re.search(r"\bVANILLA\s*/|import[^\n]*\bVANILLA\b", text) and rel not in allowed_vanilla:
            bad.append(f"VANILLA in {rel}")
    assert bad == []
