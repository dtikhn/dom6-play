"""Evidence vocabulary shared by rules and facts.

The same three words as the field status in `binio.tree`: a rule or a fact is
`confirmed` when the game was observed enforcing or charging it (a GUI
snapshot, a host log, a measured price), `hypothesis` when it comes from the
manual, the data tables or a single observation, `unknown` when nothing is
known. A finding is only an error when everything it rests on is confirmed.

`policy` (user decision 2026-11-09) marks a rule the CLI enforces on purpose although the game may allow the
order (a mage recruited without a laboratory, a sacred unit without a temple): it always blocks, like
`confirmed`, so the agents cannot miss the issue.
"""
from __future__ import annotations

from typing import Any, NamedTuple

CONFIRMED = "confirmed"
HYPOTHESIS = "hypothesis"
UNKNOWN = "unknown"
POLICY = "policy"
RANK = {POLICY: 2, CONFIRMED: 2, HYPOTHESIS: 1, UNKNOWN: 0}
BLOCKING = (CONFIRMED, POLICY)


class Fact(NamedTuple):
    """A value with the evidence behind it and where it came from."""
    value: Any
    evidence: str = CONFIRMED
    source: str = ""

    @property
    def confirmed(self) -> bool:
        return self.evidence == CONFIRMED


def weakest(*evidence: str | None) -> str:
    ev = [e for e in evidence if e]
    return min(ev, key=lambda e: RANK.get(e, 0)) if ev else CONFIRMED
