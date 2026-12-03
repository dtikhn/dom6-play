"""Check the turn-file message reader against the host's own log.

The host logs every message it sends as `msg to <nation>: '<paragraph>` (one log line per
paragraph). For a run archive laid out like dom_agent's (`host_tN.log` hosting turn N into
`turns/t<N+1>/<nation file>.trn`), every logged paragraph addressed to a nation must occur in
that nation's turn file, and every message in the turn file must have its first paragraph in
the log (scout reports excepted: the host does not log them).

    python tools/check_messages.py <run dir> [--turns 2-20]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from dom_adapter.model.game import load_game

MSG = re.compile(r"^msg to (-?\d+): '(.*)$")


def logged(log: Path) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for line in log.read_text(encoding="latin-1", errors="replace").splitlines():
        m = MSG.match(line)
        if m:
            text = m.group(2).rstrip("'").strip()
            if text:
                out.setdefault(int(m.group(1)), []).append(text)
    return out


def norm(s: str) -> str:
    return " ".join(s.split())


def check_turn(log: Path, turn_dir: Path) -> dict:
    sent = logged(log)
    res = {"log": log.name, "turn_dir": turn_dir.name, "nations": {}}
    for trn in sorted(turn_dir.glob("*.trn")):
        gs = load_game(trn)
        msgs = gs.messages()
        texts = [norm(m["text"]) for m in msgs]
        blob = "\n".join(texts)
        frags = [norm(t) for t in sent.get(gs.nation, []) + sent.get(gs.nation + 1000, [])]
        missing_in_trn = [f for f in frags if f not in blob]
        firsts = [norm(m["text"].split("\n")[0]) for m in msgs
                  if m["recipient"] in (gs.nation, gs.nation + 1000) and m["type"] != 5]   # scout reports are not logged
        log_blob = "\n".join(frags)
        missing_in_log = [f for f in firsts if f and f not in log_blob]
        res["nations"][gs.nation] = {"trn": trn.name, "messages": len(msgs), "logged": len(frags),
                                     "missing_in_trn": missing_in_trn, "missing_in_log": missing_in_log}
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--turns", default=None, help="range of hosted turns N, e.g. 2-19")
    args = ap.parse_args(argv)
    logs = sorted(args.run_dir.glob("host_t*.log"), key=lambda p: int(re.search(r"\d+", p.stem).group()))
    lo, hi = (map(int, args.turns.split("-")) if args.turns else (0, 10**6))
    report, bad = [], 0
    for log in logs:
        n = int(re.search(r"\d+", log.stem).group())
        tdir = args.run_dir / "turns" / f"t{n + 1:03d}"
        if not (lo <= n <= hi) or not tdir.exists():
            continue
        r = check_turn(log, tdir)
        bad += sum(len(v["missing_in_trn"]) + len(v["missing_in_log"]) for v in r["nations"].values())
        report.append(r)
    print(json.dumps({"ok": bad == 0, "mismatches": bad, "turns": report}, indent=1, ensure_ascii=False))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
