"""Promote reviewed oracle fixtures into the shipped measured data.

    .venv/Scripts/python.exe tools/oracle/promote.py prices [--dry-run]

Reads tests/fixtures/oracle/<topic>.jsonl (written by oracle.experiment.Experiment.record),
merges the entries by key into src/dom_adapter/constraints/data/measured/<topic>.json
(a later entry for the same key wins) and prints a docs/RE_LOG.md paragraph skeleton.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "oracle"
MEASURED = ROOT / "src" / "dom_adapter" / "constraints" / "data" / "measured"
KEEP = ("key", "value", "currency", "evidence", "source", "date", "exe", "game", "turn", "nation", "note")


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    topic = argv[0]
    dry = "--dry-run" in argv
    src = FIXTURES / f"{topic}.jsonl"
    if not src.exists():
        print(f"no fixtures at {src}")
        return 1
    dst = MEASURED / f"{topic}.json"
    doc = json.loads(dst.read_text(encoding="utf-8")) if dst.exists() else {"entries": []}
    by_key = {e["key"]: e for e in doc.get("entries", [])}
    added = []
    for line in src.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        source = e.get("source") or f"experiment {e.get('experiment')} ({e.get('date')}, exe {e.get('exe')}, game {e.get('game')})"
        if e.get("log_excerpt"):
            source += ": " + e["log_excerpt"].splitlines()[0][:160]
        entry = {k: e[k] for k in KEEP if k in e}
        entry["source"] = source
        by_key[e["key"]] = entry
        added.append(entry)
    doc["entries"] = sorted(by_key.values(), key=lambda x: x["key"])
    print(f"{len(added)} entries -> {dst}{' (dry run)' if dry else ''}")
    for e in added:
        print(f"  {e['key']} = {e['value']} [{e.get('evidence')}] {e['source'][:100]}")
    if not dry:
        dst.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\nRE_LOG skeleton:\n")
    print(f"## E??: {topic} measured against the host")
    for e in added:
        print(f"- `{e['key']}` = {e['value']}: {e.get('note') or ''} ({e['source'][:120]})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
