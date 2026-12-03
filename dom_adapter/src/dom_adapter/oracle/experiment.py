"""Experiment harness: a scratch game, orders written past or through the validator,
one host run, and measured values recorded with provenance.

    exp = Experiment("x1a_temple", base=ROOT / "corpus/scratch_save/probe1", scratch_root=ROOT / "corpus/scratch_save/_exp",
                     nations=["mid_ind", "mid_pythium"])
    exp.setup()
    exp.orders("mid_ind", [{"kind": "build_temple", "cnr": 12}], gold_override="keep")   # under-deduct: the cheat line reports the price
    exp.end_turn("mid_pythium")
    res = exp.run()
    exp.record("prices", "temple:67", res.host.cheat_warnings[0]["gold"], note="cheat delta with 0 deducted")

Recorded values go to tests/fixtures/oracle/<topic>.jsonl (one JSON object per
line with experiment, date, exe version, game, turn and the host-log excerpt
that justifies them); `tools/oracle/promote.py` moves reviewed entries into
`constraints/data/measured/<topic>.json`. Generalises tools/exp_e13.py.
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ..model.game import GameState, load_game, load_orders
from ..orders.apply import apply_orders
from ..orders.validate import validate_all
from .dryrun import GAME_FILES, GAME_SUFFIXES, compare, snapshot
from .game_exe import HostResult, VerifyResult, game_running, host_game, verify_game

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "fixtures" / "oracle"
EXE_VERSION = "6.37"


@dataclass
class ExperimentResult:
    verify: dict[str, VerifyResult]
    host: HostResult
    before: dict[str, dict]
    after: dict[str, dict]
    nations: dict[str, dict] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.host.ok and all(v.ok for v in self.verify.values())

    def summary(self) -> str:
        lines = [f"hosted={self.host.hosted} ok={self.host.ok} turn_after={self.host.turn_after}"]
        for nf, v in self.verify.items():
            lines.append(f"verify {nf}: {'ok' if v.ok else 'FAILED'}")
        for r in self.host.rejected_orders:
            lines.append(f"rejected: {r}")
        for c in self.host.cheat_warnings:
            lines.append(f"cheat: {c}")
        for nf, n in self.nations.items():
            lines.append(f"{nf}: gold {n.get('gold_before')} -> {n.get('gold_after')} gems {n.get('gems_delta')} dropped {n.get('dropped_recruits')} "
                         f"buildings {n.get('buildings_changed')}")
        return "\n".join(lines)


class Experiment:
    def __init__(self, name: str, base: Path, scratch_root: Path, nations: list[str], fixtures: Path = FIXTURES):
        self.name = name
        self.base = Path(base)
        self.scratch_root = Path(scratch_root)
        self.nations = list(nations)
        self.fixtures = Path(fixtures)
        self.gdir = self.scratch_root / self.base.name
        self.notes: list[str] = []
        self.result: ExperimentResult | None = None

    # ---- setup -----------------------------------------------------------
    def setup(self, extra: Path | None = None) -> Path:
        """Copy the base game folder (and the files of `extra`, e.g. a snapshot dir) into the scratch root."""
        if self.gdir.exists():
            shutil.rmtree(self.gdir)
        self.gdir.mkdir(parents=True)
        for src in (self.base, extra):
            if src is None:
                continue
            for f in Path(src).iterdir():
                if f.is_file() and (f.suffix in GAME_SUFFIXES or f.name in GAME_FILES):
                    shutil.copy(f, self.gdir / f.name)
        return self.gdir

    # ---- state -----------------------------------------------------------
    def state(self, nation_file: str) -> GameState:
        return load_game(self.gdir / f"{nation_file}.trn")

    def orders_state(self, nation_file: str) -> GameState:
        return load_orders(self.gdir / f"{nation_file}.2h")

    # ---- orders ----------------------------------------------------------
    def orders(self, nation_file: str, orders: list[dict], *, gold_override: int | str | None = None,
               gems_override: dict[str, int] | str | None = None, validate: bool = True, allow_unconfirmed: bool = True) -> dict:
        """Write orders into the nation's .2h. `gold_override="keep"` (or a number) resets the
        treasury after the orders were applied: the writer's deduction is undone, so the host's
        cheat line reports exactly what it charged (the under-deduct trick). Same for gems."""
        gs = self.state(nation_file)
        h2p = self.gdir / f"{nation_file}.2h"
        h2 = h2p.read_bytes()
        findings = []
        if validate:
            for o, probs in validate_all(orders, gs, allow_unconfirmed=allow_unconfirmed, od=load_orders(h2p)):
                findings += [(o["kind"], p.as_dict()) for p in probs]
        from ..fileformat.document import parse_document
        from ..fileformat.parsers import parse_body
        before = load_orders(h2p).treasury()
        if gold_override is not None or gems_override is not None:
            # the writer refuses deductions the treasury cannot cover; a probe restores the treasury
            # afterwards anyway, so apply against an ample one
            rich = GameState(doc=parse_document(h2, parse_body), path=h2p)
            k = rich.own_kingdom()
            if gold_override is not None:
                k.child("gold").value = 10 ** 6
            if gems_override is not None:
                for p in before["gems"]:
                    k.child("gems").child(p).value = 10 ** 4
            h2 = rich.doc.serialize(recompute_checksum=True)
        new, patches, warns = apply_orders(h2, orders, gs)
        if gold_override is not None or gems_override is not None:
            od = GameState(doc=parse_document(new, parse_body), path=h2p)
            k = od.own_kingdom()
            if gold_override is not None:
                k.child("gold").value = before["gold"] if gold_override == "keep" else int(gold_override)
            if gems_override is not None:
                g = k.child("gems")
                src = before["gems"] if gems_override == "keep" else gems_override
                for p, v in src.items():
                    g.child(p).value = v
            new = od.doc.serialize(recompute_checksum=True)
        h2p.write_bytes(new)
        self.notes.append(f"{nation_file}: {len(orders)} orders, gold_override={gold_override}, gems_override={gems_override}")
        return {"patches": [p.__dict__ for p in patches], "warnings": warns, "findings": findings}

    def end_turn(self, nation_file: str) -> None:
        self.orders(nation_file, [{"kind": "end_turn"}], validate=False)

    def synthesize(self, nation_file: str) -> None:
        """Replace a stale .2h by one built from the .trn (what `dom init` does)."""
        from ..fileformat.document import parse_document
        from ..fileformat.header import nation_serial
        from ..fileformat.parsers import parse_body
        from ..fileformat.twoh import synthesize_2h
        from ..fileformat.header import serial_in_use
        trn = (self.gdir / f"{nation_file}.trn").read_bytes()
        doc = parse_document(synthesize_2h(trn), parse_body)
        prior = serial_in_use(self.gdir / f"{nation_file}.2h", doc.header.get("nation"))   # E30: a changed serial drops the orders
        serial = prior if prior is not None else nation_serial(doc.header.get("serial"), doc.header.get("nation"))
        doc.header.set("serial", serial)
        from ..fileformat.header import shared_compnbr
        comp = shared_compnbr(self.gdir / f"{nation_file}.2h", doc.header.get("nation"), serial, doc.header.get("turn"))
        if comp is not None:
            doc.header.set("compnbr", comp)
        (self.gdir / f"{nation_file}.2h").write_bytes(doc.serialize(recompute_checksum=True))

    def clear_queues(self, nation_file: str, keep_gold: bool = True) -> list[dict]:
        """Unrecruit every queued unit (the queue persists from earlier turns), treasury kept as it was."""
        od = self.orders_state(nation_file)
        orders = []
        for p in od.provinces():
            q = od.recruit_queue(od.province_record(p["id"]))
            counts: dict[int, int] = {}
            for e in q["units"] + q["commanders"]:
                counts[e["unit"]["id"]] = counts.get(e["unit"]["id"], 0) + 1
            orders += [{"kind": "unrecruit", "province": p["id"], "unit": u, "count": n} for u, n in counts.items()]
        if orders:
            self.orders(nation_file, orders, gold_override="keep" if keep_gold else None, validate=False)
        return orders

    def units_by_province(self, nation_file: str) -> dict[int, dict[str, int]]:
        gs = self.state(nation_file)
        out: dict[int, dict[str, int]] = {}
        for u in gs.units():
            if u["nation"] == gs.nation:
                d = out.setdefault(u["location"], {})
                d[u["type"]["name"]] = d.get(u["type"]["name"], 0) + 1
        return out

    # ---- run -------------------------------------------------------------
    def verify(self, nation_file: str) -> VerifyResult:
        return verify_game(self.scratch_root, self.gdir.name, nation_file)

    def run(self, timeout: int = 900, verify: bool = True) -> ExperimentResult:
        if game_running():
            raise RuntimeError("Dominions6.exe is running; close it first")
        ver = {nf: self.verify(nf) for nf in self.nations} if verify else {}
        before = snapshot(self.gdir, orders=True)
        host = host_game(self.scratch_root, self.gdir.name, timeout=timeout)
        (self.gdir / f"host_log_{self.name}.txt").write_text(host.log, encoding="utf-8", errors="replace")
        after = snapshot(self.gdir)
        nations = {nf: compare(before[nf], after.get(nf, {"error": "no turn file after hosting"})) for nf in before}
        self.result = ExperimentResult(ver, host, before, after, nations)
        return self.result

    # ---- record ----------------------------------------------------------
    def record(self, topic: str, key: str, value, evidence: str = "confirmed", note: str = "", nation: int | None = None,
               log_excerpt: str | None = None, **extra) -> dict:
        """Append a measured value with provenance to tests/fixtures/oracle/<topic>.jsonl."""
        self.fixtures.mkdir(parents=True, exist_ok=True)
        entry = {"key": key, "value": value, "evidence": evidence, "experiment": self.name, "date": date.today().isoformat(),
                 "exe": EXE_VERSION, "game": self.gdir.name, "note": note, **extra}
        if nation is not None:
            entry["nation"] = nation
        if self.result is not None:
            entry["turn"] = self.result.host.turn_after
            if log_excerpt is None:
                keep = [ln for ln in self.result.host.log.splitlines()
                        if "invalid host_order" in ln or "unexplainable" in ln or "illegal" in ln]
                log_excerpt = "\n".join(keep[:20])
        if log_excerpt:
            entry["log_excerpt"] = log_excerpt
        with (self.fixtures / f"{topic}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return entry
