"""Commands on files the CLI reads only in part: they answer with a warning instead of crashing (found by the golden
outputs of plan 20: 24 commands raised on these fixtures)."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from dom_adapter.cli.main import main

GAMES = Path(__file__).parent / "fixtures" / "games"
NEWLORDS = Path(__file__).parent / "fixtures" / "newlords"


def _run(*argv) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(list(argv))
    return rc, buf.getvalue()


def _env(out: str) -> dict:
    return json.loads(out.strip().splitlines()[-1])


@pytest.mark.parametrize("sub", [["commanders"], ["brief"], ["units"], ["treasury"], ["recruitable", "34"]])
def test_unparsed_unit_list_falls_back(sub):
    """test1's turn file has a unit list the parser stops in: no order file can be built, so the pending-order state
    falls back to the turn file (STATE_FALLBACK) instead of raising SynthError."""
    rc, out = _run("show", "--trn", str(GAMES / "test1" / "late_pyrene.trn"), *sub)
    e = _env(out)
    assert rc == 0 and e["ok"]
    assert "STATE_FALLBACK" in [w.get("code") for w in e.get("warnings") or []]


def test_research_queue_with_an_unnamed_school():
    """dom6ea_ (a 2024 network game played in the GUI) queues 757: Stellar Strike, a legendary spell picked in the
    game's research screen (RE_LOG E81: an entry of 10 or more is a spell id)."""
    rc, out = _run("--pretty", "show", "--trn", str(GAMES / "dom6ea_" / "early_rlyeh.trn"), "research", "--spells")
    assert rc == 0 and "queue: Stellar Strike (757, evocation 9)" in out and "next: Stellar Strike in" in out


def test_diplomacy_with_an_unnamed_nation():
    """A mod nation read with vanilla data has no name: shown by its number."""
    rc, out = _run("show", "--trn", str(GAMES / "test_la_tienchi" / "late_tienchi.trn"), "diplomacy")
    assert rc == 0 and _env(out)["ok"]


@pytest.mark.parametrize("f", sorted(NEWLORDS.glob("modnat_*.2h")), ids=lambda p: p.name)
def test_pretender_with_a_form_not_in_the_data(f):
    from dom_adapter.staticdata.loader import STATIC
    rc, out = _run("pretender", "show", str(f))
    d = _env(out)["data"]
    assert rc == 0
    assert ("form_unknown" in d["points"]) == (d["form"]["id"] not in STATIC.units)


def test_immobile_commander_cannot_move(tmp_path):
    """E72: the host rejects a move order for an immobile commander; the CLI refuses it first."""
    from types import SimpleNamespace
    from dom_adapter.constraints.rules.movement import immobile
    ctx = SimpleNamespace(unit_row=lambda cnr: {"name": "Monolith", "immobile": "1"})
    f = immobile({"kind": "move", "cnr": 7, "province": 3}, ctx)
    assert f is not None and f.code == "IMMOBILE"
    ctx = SimpleNamespace(unit_row=lambda cnr: {"name": "Scout", "immobile": ""})
    assert immobile({"kind": "move", "cnr": 7, "province": 3}, ctx) is None


def test_fixed_research_without_magic():
    """#fixedresearch: research points even without magic paths (7 vanilla units, Hellenika's megaliths)."""
    import csv
    from dom_adapter.model.commander_info import research_points
    from dom_adapter.staticdata.loader import VANILLA
    with (VANILLA / "BaseU.csv").open(encoding="utf-8") as f:
        row = next(r for r in csv.DictReader(f, delimiter="\t") if (r.get("fixedresearch") or "0") not in ("", "0")
                   and not any((r.get(p) or "0") not in ("", "0") for p in "FAWESDNGB"))
    assert research_points(int(row["id"]), {}) == int(row["fixedresearch"])
