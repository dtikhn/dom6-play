"""Order constraints: what the game lets a nation do, mirrored before the host sees the file.

Two layers: `knowledge/` holds facts about the game (prices, fort ladders,
recruit availability, ritual conditions), each with evidence and provenance;
`rules/` holds small registered predicates evaluated against a `Context`.
`check_order` is the entry point; `orders.validate` and the CLI affordances
call it.
"""
from .context import Context
from .engine import check_order
from .evidence import CONFIRMED, HYPOTHESIS, UNKNOWN, Fact
from .finding import Finding, err, warn
from .registry import REGISTRY, Rule, rules_for

__all__ = ["Context", "check_order", "CONFIRMED", "HYPOTHESIS", "UNKNOWN", "Fact", "Finding", "err", "warn",
           "REGISTRY", "Rule", "rules_for"]
