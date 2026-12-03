"""The rule engine and its evidence policy, on a hand-built context."""
from __future__ import annotations

import pytest

from dom_adapter.constraints import REGISTRY, Context, check_order, rules_for
from dom_adapter.constraints.evidence import CONFIRMED, HYPOTHESIS, POLICY, UNKNOWN, Fact, weakest
from dom_adapter.constraints.finding import effective_severity, err, warn
from dom_adapter.constraints.registry import GROUP_STATE, GROUP_STRUCTURAL, Rule, rule


class FakeContext:
    """The attribute surface of `Context`, filled by hand."""

    def __init__(self, **kw):
        self.allow_unconfirmed = False
        self.commanders = kw.pop("commanders", {})
        self.own_provinces = kw.pop("own_provinces", set())
        self.treasury = kw.pop("treasury", {"gold": 0, "gems": {}})
        self.map = kw.pop("map", None)
        self.gs = kw.pop("gs", None)
        self.od = kw.pop("od", None)
        self.nation = kw.pop("nation", 67)
        self.__dict__.update(kw)

    gold = property(lambda s: s.treasury.get("gold", 0))
    gems_pool = property(lambda s: s.treasury.get("gems", {}))

    def commander(self, cnr):
        return self.commanders.get(cnr)

    def location(self, cnr):
        c = self.commander(cnr)
        return c["unit"]["location"] if c and c["unit"] else None


def test_weakest_and_policy():
    assert weakest(CONFIRMED, HYPOTHESIS) == HYPOTHESIS and weakest(UNKNOWN, CONFIRMED) == UNKNOWN and weakest() == CONFIRMED
    assert effective_severity("error", CONFIRMED) == "error"
    assert effective_severity("error", HYPOTHESIS) == "warning"
    assert effective_severity("error", HYPOTHESIS, strict=True) == "error"
    assert effective_severity("warning", CONFIRMED) == "warning"
    assert Fact(3, HYPOTHESIS).confirmed is False and Fact(3).confirmed


def test_registry_shape():
    assert REGISTRY, "importing constraints registers the rules"
    names = set(REGISTRY)
    assert {"structural.order_shape", "structural.own_commander", "recruit.gold", "rituals.gems"} <= names
    for r in REGISTRY.values():
        assert r.codes and r.kinds and r.severity in ("error", "warning") and r.evidence in (CONFIRMED, HYPOTHESIS, UNKNOWN, POLICY)
    assert [r.group for r in rules_for("recruit")] == sorted(r.group for r in rules_for("recruit"))
    assert rules_for("recruit")[0].group == GROUP_STRUCTURAL


def test_structural_stops_evaluation():
    ctx = FakeContext()
    out = check_order({"kind": "no_such_kind"}, ctx)
    assert [f.code for f in out] == ["UNKNOWN_ORDER"]
    out = check_order({"kind": "move", "cnr": 5}, ctx)            # province missing: ownership is not even checked
    assert [f.code for f in out] == ["MISSING_PARAM"]
    out = check_order({"kind": "move", "cnr": 5, "province": 3}, ctx)
    assert [f.code for f in out] == ["NOT_OWN_COMMANDER"]
    out = check_order({"kind": "instill_uprising", "cnr": 5}, ctx)
    assert [f.code for f in out] == ["UNCONFIRMED_ORDER"]
    assert check_order({"kind": "instill_uprising", "cnr": 5}, ctx, allow_unconfirmed=True)[0].code == "NOT_OWN_COMMANDER"


def test_commander_off_map_is_blocked():
    """cc20 (E21): an imprisoned pretender sits at location -7; the host rejected its research order every turn."""
    ctx = FakeContext(commanders={87: {"cnr": 87, "unit": {"location": -7}}, 2: {"cnr": 2, "unit": {"location": 20}}})
    out = check_order({"kind": "research", "cnr": 87}, ctx)
    assert out and out[0].code == "COMMANDER_NOT_ON_MAP" and out[0].is_error and out[0].evidence == "confirmed"
    assert "COMMANDER_NOT_ON_MAP" not in {f.code for f in check_order({"kind": "patrol", "cnr": 2}, ctx)}


def test_evidence_downgrades_hypothesis_rules(monkeypatch):
    """A rule declared as error but resting on a hypothesis warns; --strict blocks; a confirmed one blocks."""
    saved = dict(REGISTRY)
    try:
        REGISTRY.clear()

        @rule("test_kind", "HYPO", evidence=HYPOTHESIS, group=GROUP_STATE)
        def hypo(order, ctx):
            return err("HYPO", "maybe illegal")

        @rule("test_kind", "SURE", group=GROUP_STATE)
        def sure(order, ctx):
            return err("SURE", "illegal", evidence=ctx.fact.evidence)

        ctx = FakeContext(fact=Fact(True, CONFIRMED))
        out = {f.code: f for f in check_order({"kind": "test_kind"}, ctx)}
        assert out["HYPO"].severity == "warning" and out["HYPO"].evidence == HYPOTHESIS and out["HYPO"].rule == "test_engine.hypo"
        assert out["SURE"].severity == "error"
        out = {f.code: f for f in check_order({"kind": "test_kind"}, ctx, strict=True)}
        assert out["HYPO"].severity == "error"
        ctx = FakeContext(fact=Fact(True, HYPOTHESIS))        # the fact, not the rule, is the hypothesis
        out = {f.code: f for f in check_order({"kind": "test_kind"}, ctx)}
        assert out["SURE"].severity == "warning" and out["SURE"].evidence == HYPOTHESIS
        with pytest.raises(ValueError):
            rule("test_kind", "DUP", name="test_engine.hypo")(lambda o, c: None)
    finally:
        REGISTRY.clear()
        REGISTRY.update(saved)


def test_finding_dict_and_warn():
    f = warn("X", "m", "h", data={"a": 1})
    d = f.as_dict()
    assert d["severity"] == "warning" and d["data"] == {"a": 1} and set(d) >= {"code", "message", "hint", "evidence", "rule"}
    assert "declared" not in d


def test_context_on_fixture():
    from dom_adapter.model.game import load_game
    from .conftest_paths import SNAPS
    gs = load_game(SNAPS / "t21" / "mid_ind.trn")
    ctx = Context(gs)
    assert ctx.nation == 67 and 35 in ctx.own_provinces and ctx.gold == 676
    assert ctx.commander(106) is not None and ctx.location(106) in ctx.own_provinces
    assert ctx.has_lab(35) == (True, CONFIRMED, ctx.has_lab(35).source) and "E19" in ctx.has_lab(35).source
    assert ctx.has_lab(32).value is False
