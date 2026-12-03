"""E84: when is a throne claim lost, and what does a claim order under an enemy fort do?

foxgame T40 and T62 (RE_LOG E84): the claimer's fort still stood, the field was ours; our claim order was refused
by the host and in that same hosting the fort holder's claim vanished. Two readings fit: the refused order wiped
the claim (the user's reading: a Dominions 6 bug; a claim is otherwise lost only when the fort falls), or a claim
dies one month after its province is lost.

Base: ea_diff_game t23 (t23_08_live_all), as E44. Province 12 Vertlyn: Arcoscephale (5) holds the field, Muspelheim
(34) the fort (walls 0), three Muspelheim commanders inside. The script makes 12 a throne (Throne of War, level 1)
claimed by Muspelheim, and Cliffport (5), a Muspelheim fort province, a throne claimed by Muspelheim (the control:
does the host keep a hand-made claim at all?). Edited in ftherlnd and both turn files, the way tools/add_sites.py
edits lands. Arcoscephale's pretender #121 (Mother of Monsters) stands at 16, next to 12.

  hold    nobody gives a claim order; three months hosted. Does Muspelheim's claim on 12 last while it holds the fort?
  claim   month 1 #121 moves to 12; month 2 #121 claim_throne there (the order the CLI now refuses); month 3 nothing.
  storm   month 1 #121 moves to 12 and Arcoscephale's champions #37 #60 storm the breached fort; month 2 #121 claims.
  h3      as foxgame: the claimer is a level-3 priest, not the pretender. Demetria (#109, H1, already at 12) is made
          H3 in ftherlnd and the turn file; month 1 she claims; month 2 nothing.
  h3walls h3 with the walls of 12 back at 200 (foxgame's forts were not breached: 692 of 1000, 500 of 500).
  walls   the pretender claims (as `claim`) with the walls back at 200.

    .venv/Scripts/python.exe tools/oracle/exp_e84_throne_claim.py [variant ...]

Read back after each hosting: province 12 and 5 owner, fort owner, throne level, claimed by (land unk_f0) in
ftherlnd and both turn files; kingdom unk_a8 (claimed points) of each; `invalid host_order` and claim lines.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
sys.path.insert(0, str(ROOT / "tools"))
from add_sites import find_lands  # noqa: E402
from dom_adapter.binio import checksum as cks  # noqa: E402
from dom_adapter.binio.tree import Field, Record  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from exp_e40 import look, raw_orders  # noqa: E402

BASE = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
AR, MU = "early_arcoscephale", "early_muspelheim"
AR_ID, MU_ID = 5, 34
RAW = ROOT / "tests/fixtures/oracle/raw/e84_throne_claim.json"
THRONES = {12: 1333, 5: 1334}           # province -> throne site (level 1)
PRETENDER = 121
CHAMPIONS = (37, 60)
INSIDE = (11, 40, 120)
MOVE, DEFEND, STORM, CLAIM = 1, 0, 31, 69


def make_thrones(path: Path) -> None:
    """Throne site in a free slot, throne level 1, claimed by Muspelheim, known to both nations."""
    data = path.read_bytes()
    doc, lands = find_lands(data)
    out = data
    for land in sorted((l for l in lands.records("land") if l.key in THRONES), key=lambda l: -l.offset):
        old = land.encode()
        if out[land.offset:land.offset + len(old)] != old:
            raise RuntimeError(f"{path.name}: province {land.key} does not re-encode byte for byte")
        slots = land.child("sites").children
        i = next(i for i, s in enumerate(slots) if s.value == 0)
        slots[i].value = THRONES[land.key]
        land.child("throne_level").value = (land.get("throne_level") & ~7) | 1
        land.child("unk_f0").value = MU_ID
        know = land.child("site_knowledge")
        end = know.children.pop()
        for nat in (AR_ID, MU_ID):
            know.children.append(Record(kind="entry", key=nat, children=[
                Field(name="nation", codec="i16", value=nat), Field(name="slot", codec="i8", value=i),
                Field(name="flag", codec="i8", value=1)]))
        know.children.append(end)
        out = out[:land.offset] + land.encode() + out[land.offset + len(old):]
    if doc.kind != "ftherlnd":
        out = cks.append_checksum(out[:-2])
    path.write_bytes(out)


def set_walls(path: Path, value: int) -> None:
    data = path.read_bytes()
    doc, lands = find_lands(data)
    land = next(l for l in lands.records("land") if l.key == 12)
    old = land.encode()
    land.child("wall_integrity").value = value
    out = data[:land.offset] + land.encode() + data[land.offset + len(old):]
    if doc.kind != "ftherlnd":
        out = cks.append_checksum(out[:-2])
    path.write_bytes(out)


def make_priest(exp: Experiment, cnr: int, level: int) -> None:
    """The commander's holy level, in the turn file and in ftherlnd (whose commander list is not parsed: the record
    is found by its bytes, which are the turn file's)."""
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    tp = exp.gdir / f"{AR}.trn"
    doc = parse_document(tp.read_bytes(), parse_body)
    rec = doc.body.child("commanders").record("commander", cnr)
    old = rec.encode()
    rec.child("path_H").value = level
    new = rec.encode()
    tp.write_bytes(doc.serialize(recompute_checksum=True))
    fp = exp.gdir / "ftherlnd"
    data = fp.read_bytes()
    if data.count(old) != 1:
        raise RuntimeError(f"commander {cnr}: {data.count(old)} copies of its record in ftherlnd")
    fp.write_bytes(data.replace(old, new))


def lands_now(exp: Experiment) -> dict:
    out = {}
    for name in ("ftherlnd", f"{AR}.trn", f"{MU}.trn"):
        _, lands = find_lands((exp.gdir / name).read_bytes())
        out[name] = {l.key: {"owner": l.get("owner"), "fort_owner": l.get("fortowner"), "throne": l.get("throne_level") & 7,
                             "claimed_by": l.get("unk_f0"), "walls": l.get("wall_integrity"), "sites": [s.value for s in l.child("sites").children if s.value]}
                     for l in lands.records("land") if l.key in THRONES}
    for nf in (AR, MU):
        gs = exp.state(nf)
        k = gs.own_kingdom()
        out[f"{nf}.points"] = k.get("unk_a8") if k is not None else None
        out[f"{nf}.turn"] = gs.turn
    return out


def host(exp: Experiment, label: str, orders: dict[str, dict[int, tuple]]) -> dict:
    for nf in (AR, MU):
        exp.synthesize(nf)
    for nf, o in orders.items():
        alive = {c["cnr"] for c in exp.orders_state(nf).commanders(own_only=True)}
        o = {c: v for c, v in o.items() if c in alive}       # commanders killed by a storm get no orders
        if o:
            raw_orders(exp, nf, o)
    for nf in (AR, MU):
        exp.end_turn(nf)
    res = exp.run(timeout=900)
    log = res.host.log.splitlines()
    keep = ("invalid", "throne", "claimed", "nothing to be", "storm", "fortsiege", "conquer")
    return {"month": label, "hosted": res.host.hosted, "orders": {nf: {str(k): list(v) for k, v in o.items()} for nf, o in orders.items()},
            "lands": lands_now(exp), "pretender": look(exp, AR, [PRETENDER]),
            "log": [ln for ln in log if any(k in ln.lower() for k in keep)][:40]}


def quiet() -> dict[str, dict[int, tuple]]:
    """Everyone at 12 on plain defend: no storm, no break-out."""
    return {AR: {c: (DEFEND, 0, 0, 0) for c in CHAMPIONS}, MU: {c: (DEFEND, 0, 0, 0) for c in INSIDE}}


def plan(name: str) -> list[tuple[str, dict]]:
    q = quiet
    if name == "hold":
        return [("m1", q()), ("m2", q()), ("m3", q())]
    if name == "claim":
        m1, m2 = q(), q()
        m1[AR][PRETENDER] = (MOVE, 12, 0, 0)
        m2[AR][PRETENDER] = (CLAIM, 0, 0, 0)
        return [("m1 move", m1), ("m2 claim", m2), ("m3", q())]
    if name in ("h3", "h3walls"):
        m1 = q()
        m1[AR][109] = (CLAIM, 0, 0, 0)
        return [("m1 claim (H3)", m1), ("m2", q())]
    if name == "walls":
        return plan("claim")
    if name == "storm":
        m1, m2 = q(), q()
        m1[AR][PRETENDER] = (MOVE, 12, 0, 0)
        for c in CHAMPIONS:
            m1[AR][c] = (STORM, 0, 0, 0)
        m2[AR][PRETENDER] = (CLAIM, 0, 0, 0)
        return [("m1 move+storm", m1), ("m2 claim", m2)]
    raise SystemExit(f"unknown variant {name}")


def main() -> int:
    names = sys.argv[1:] or ["hold", "claim", "storm", "h3", "h3walls", "walls"]
    rec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        exp = Experiment(f"e84_{name}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e84_{name}", nations=[AR, MU])
        exp.setup()
        for f in ("ftherlnd", f"{AR}.trn", f"{MU}.trn"):
            make_thrones(exp.gdir / f)
            if name in ("h3walls", "walls"):
                set_walls(exp.gdir / f, 200)
        if name in ("h3", "h3walls"):
            make_priest(exp, 109, 3)
        r = {"start": lands_now(exp), "months": []}
        print(name, "start", json.dumps(r["start"]["ftherlnd"]), flush=True)
        for label, orders in plan(name):
            m = host(exp, label, orders)
            r["months"].append(m)
            print(f"  {label}: hosted {m['hosted']} | ftherlnd {json.dumps(m['lands']['ftherlnd'])} | AR pts "
                  f"{m['lands'][AR + '.points']} MU pts {m['lands'][MU + '.points']} | #121 {m['pretender']} | log {m['log'][:6]}",
                  flush=True)
        rec[name] = r
        RAW.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
