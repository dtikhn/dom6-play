"""hellenika2 T27-T33 fixes (RE_LOG E80): JSON script stance words, divinely inspired researchers and dominion."""
from __future__ import annotations

from dom_adapter.cli.order import _as_subcommand
from dom_adapter.constraints.rules.research import divine_researcher


def test_json_script_takes_the_subcommand_flags():
    o = _as_subcommand({"kind": "script", "cnr": 284, "slots": [951], "default": "cast_spells", "target": "closest"})
    assert o["own_order"] == "cast_spells" and o["own_target"] == "closest"
    assert "default" not in o and "target" not in o
    o = _as_subcommand({"kind": "script", "cnr": 252, "own_order": "attack", "default": "cast_spells"})
    assert o["own_order"] == "attack"        # the stored key wins


class Ctx:
    """Karanaac (226): Cairns 1-3 with Divinely Inspired, a druid 9 without."""
    nation = 226

    def __init__(self, provinces, at, researching=()):
        self.provinces, self.at, self.researching = provinces, at, set(researching)
        self.commanders = {c: {} for c in at}

    def unit_row(self, cnr):
        return {"divineins": "0" if cnr == 9 else "1"}

    def location(self, cnr):
        return self.at[cnr]

    def province(self, pid):
        return self.provinces[pid]

    def order_code(self, cnr):
        return 4 if cnr in self.researching else 0


def test_divine_researcher_needs_own_dominion():
    ctx = Ctx({87: {"dominion_nation": 181, "dominion": 1}, 63: {"dominion_nation": 226, "dominion": 2}},
              {1: 87, 2: 63, 9: 87})
    f = divine_researcher({"kind": "research", "cnr": 1}, ctx)
    assert f.code == "RESEARCH_NO_DOMINION" and f.severity == "error" and f.evidence == "confirmed"
    assert divine_researcher({"kind": "research", "cnr": 2}, ctx) is None
    assert divine_researcher({"kind": "research", "cnr": 9}, ctx) is None     # not divinely inspired


def test_divine_researchers_over_the_dominion_strength():
    ctx = Ctx({63: {"dominion_nation": 226, "dominion": 2}}, {1: 63, 2: 63, 3: 63}, researching=(1, 2))
    f = divine_researcher({"kind": "research", "cnr": 3}, ctx)
    assert f.code == "RESEARCH_DIVINE_LIMIT" and f.severity == "warning"
    assert divine_researcher({"kind": "research", "cnr": 2}, ctx) is None    # itself and one other: 2 of 2
