from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def all_save_files():
    return (sorted(FIXTURES.glob("games/*/*.trn")) + sorted(FIXTURES.glob("games/*/*.2h"))
            + sorted(FIXTURES.glob("games/*/ftherlnd")) + sorted(FIXTURES.glob("newlords/*.2h"))
            + sorted(FIXTURES.glob("unknown/*.2h")))


@pytest.fixture(params=all_save_files(), ids=lambda p: str(p.relative_to(FIXTURES)))
def save_file(request):
    return request.param


@pytest.fixture(autouse=True)
def _vanilla_data_set(tmp_path_factory, monkeypatch):
    """Plan 20: tests see the CLI as before mod support. Mod search is off (DOM_MOD_PATH names an empty folder), so a
    modded fixture (test_de, LADEr ...) falls back to vanilla data with a MOD_DATA_UNAVAILABLE warning; compiled data
    sets go to a temporary folder; every test starts and ends on the vanilla data set. Mod tests turn search on
    themselves."""
    from dom_adapter.staticdata import datasets
    empty = tmp_path_factory.getbasetemp() / "no_mods"
    empty.mkdir(exist_ok=True)
    monkeypatch.setenv("DOM_MOD_PATH", str(empty))
    monkeypatch.setenv("DOM_DATASETS", str(tmp_path_factory.getbasetemp() / "datasets"))
    monkeypatch.delenv("DOM_MODS", raising=False)
    monkeypatch.delenv("DOM_MODS_STRICT", raising=False)
    datasets.request(None)
    yield
    datasets.request(None)
