"""Rule registry: small predicates keyed by order kind, with the metadata the
catalogue (`dom rules`, docs/RULES.md) and the affordances need."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .evidence import CONFIRMED

# Evaluation groups. After a group that produced an error the engine stops:
# nothing later can be judged without the order's parameters or commander.
GROUP_STRUCTURAL = 0    # kind known, confirmed, parameters present
GROUP_OWNERSHIP = 5     # the commander / province / unit is yours
GROUP_STATE = 10        # legality against the game state
GROUP_ADVISORY = 20     # informational


@dataclass(frozen=True)
class Rule:
    name: str
    kinds: tuple[str, ...]        # order kinds, ("*",) for every kind
    codes: tuple[str, ...]        # finding codes this rule may emit
    severity: str                 # "error" | "warning": what the rule asks for
    evidence: str                 # how sure we are the GAME enforces this
    group: int
    sources: tuple[str, ...]      # manual sections, RE_LOG entries, measured keys
    tags: tuple[str, ...]         # families used by the affordances ("recruit", "build", "ritual")
    doc: str
    fn: Callable

    def as_dict(self) -> dict:
        return {"name": self.name, "kinds": list(self.kinds), "codes": list(self.codes), "severity": self.severity,
                "evidence": self.evidence, "group": self.group, "sources": list(self.sources), "tags": list(self.tags),
                "doc": self.doc}


REGISTRY: dict[str, Rule] = {}


def rule(kinds, codes, *, severity: str = "error", evidence: str = CONFIRMED, group: int = GROUP_STATE,
         sources=(), tags=(), name: str | None = None):
    """Register `fn(order, ctx) -> Finding | list[Finding] | None` for the given order kinds."""
    kinds_t = (kinds,) if isinstance(kinds, str) else tuple(kinds)
    codes_t = (codes,) if isinstance(codes, str) else tuple(codes)

    def deco(fn):
        nm = name or f"{fn.__module__.rsplit('.', 1)[-1]}.{fn.__name__}"
        if nm in REGISTRY:
            raise ValueError(f"rule {nm} registered twice")
        REGISTRY[nm] = Rule(nm, kinds_t, codes_t, severity, evidence, group, tuple(sources), tuple(tags),
                            (fn.__doc__ or "").strip(), fn)
        return fn
    return deco


def rules_for(kind: str | None, tags: tuple[str, ...] | None = None) -> list[Rule]:
    out = [r for r in REGISTRY.values() if ("*" in r.kinds or kind in r.kinds) and (not tags or set(tags) & set(r.tags))]
    out.sort(key=lambda r: r.group)   # stable: registration order within a group
    return out
