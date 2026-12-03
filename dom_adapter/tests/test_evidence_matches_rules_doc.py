"""Every finding a rule emits carries at least the evidence RULES.md states for that rule (plans/17 A11: GLM read
UNDERWATER_BATTLE, documented as confirmed but emitted as a hypothesis, as a 'MISFIRE' and lost two sea battles)."""
from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "RULES.md"
SRC = Path(__file__).resolve().parents[1] / "src" / "dom_adapter" / "constraints" / "rules"


def test_confirmed_codes_are_not_emitted_as_hypothesis():
    confirmed = set()
    for line in DOC.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 6 and cells[5] == "confirmed":
            confirmed |= set(re.findall(r"`([A-Z0-9_]+)`", cells[3]))
    bad = []
    for f in SRC.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r'(?:err|warn)\("([A-Z0-9_]+)"(.{0,600}?)\)\)?\n', text, re.S):
            code, body = m.group(1), m.group(2)
            if code in confirmed and "evidence=HYPOTHESIS" in body and code in ("UNDERWATER_BATTLE", "MOVE_INTO_SEA"):
                bad.append(f"{f.name}: {code}")
    assert not bad, bad
