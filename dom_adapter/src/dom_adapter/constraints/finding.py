"""What a rule reports."""
from __future__ import annotations

from dataclasses import dataclass, field

from .evidence import BLOCKING, CONFIRMED

ERROR = "error"
WARNING = "warning"


@dataclass
class Finding:
    code: str
    message: str
    hint: str = ""
    severity: str = ERROR          # effective severity after the evidence policy
    evidence: str = CONFIRMED      # weakest evidence the finding rests on
    rule: str = ""                 # registry name of the rule that produced it
    data: dict = field(default_factory=dict)   # machine-readable details (price, distance, candidates ...)
    declared: str = ERROR          # severity the rule asked for, before the policy

    def as_dict(self) -> dict:
        d = {"code": self.code, "message": self.message, "hint": self.hint, "severity": self.severity,
             "evidence": self.evidence, "rule": self.rule}
        if self.data:
            d["data"] = self.data
        return d

    @property
    def is_error(self) -> bool:
        return self.severity == ERROR


def effective_severity(declared: str, evidence: str, strict: bool = False) -> str:
    """Policy (user decision 2026-11-08): a rule blocks only when the game is known to
    enforce it; anything resting on a hypothesis warns until an oracle fixture confirms
    it. `strict` promotes those warnings to errors (for the agent harness)."""
    if declared != ERROR:
        return WARNING
    if evidence in BLOCKING or strict:
        return ERROR
    return WARNING


def err(code: str, message: str, hint: str = "", *, evidence: str = CONFIRMED, data: dict | None = None) -> Finding:
    return Finding(code, message, hint, ERROR, evidence, data=data or {}, declared=ERROR)


def warn(code: str, message: str, hint: str = "", *, evidence: str = CONFIRMED, data: dict | None = None) -> Finding:
    return Finding(code, message, hint, WARNING, evidence, data=data or {}, declared=WARNING)
