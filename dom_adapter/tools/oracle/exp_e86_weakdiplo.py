"""E86: does a non-binding game (--weakdiplo, settings unk5 bit 0x10000, E85) let an attack on a pact partner through?

Base: ea_diff_game t23 (t23_08_live_all), as E44/E84. Province 12: Arcoscephale (5) holds the field, Muspelheim (34)
the breached fort with three commanders inside; Arcoscephale's champions #37 #60 stand there.

  binding   the game as it is (pacts binding)
  weak      the same with bit 0x10000 set in ftherlnd and both turn files

Month 1 Arcoscephale proposes a pact; month 2 Muspelheim accepts; month 3 the champions storm the fort at 12.
Read back: relation codes of both nations after each month, the storm (fort owner of 12, host log lines).

    .venv/Scripts/python.exe tools/oracle/exp_e86_weakdiplo.py [variant ...]
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
sys.path.insert(0, str(ROOT / "tools"))
from add_sites import find_lands  # noqa: E402
from dom_adapter.binio import checksum as cks  # noqa: E402
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from exp_e40 import raw_orders  # noqa: E402

BASE = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
AR, MU = "early_arcoscephale", "early_muspelheim"
AR_ID, MU_ID = 5, 34
RAW = ROOT / "tests/fixtures/oracle/raw/e86_weakdiplo.json"
CHAMPIONS = (37, 60)
INSIDE = (11, 40, 120)
WEAK = 0x10000


def set_weak(path: Path) -> None:
    data = bytearray(path.read_bytes())
    doc = parse_document(bytes(data), parse_body)
    f = doc.body.child("settings").child("unk5")
    old = struct.unpack_from("<i", data, f.offset)[0]
    if old != f.value:
        raise RuntimeError(f"{path.name}: unk5 not at its parse offset")
    struct.pack_into("<i", data, f.offset, old | WEAK)
    out = bytes(data)
    if doc.kind != "ftherlnd":
        out = cks.append_checksum(out[:-2])
    path.write_bytes(out)


def unk5(path: Path) -> int:
    return parse_document(path.read_bytes(), parse_body).body.child("settings").get("unk5")


def snapshot(exp: Experiment) -> dict:
    out = {"unk5": {n: hex(unk5(exp.gdir / n)) for n in ("ftherlnd", f"{AR}.trn")}}
    _, lands = find_lands((exp.gdir / "ftherlnd").read_bytes())
    l12 = next(l for l in lands.records("land") if l.key == 12)
    out["12"] = {"owner": l12.get("owner"), "fort_owner": l12.get("fortowner")}
    for nf, other in ((AR, MU_ID), (MU, AR_ID)):
        gs = exp.state(nf)
        rel = gs.relations()
        out[nf] = {"turn": gs.turn, "relations": [r for r in rel.get("own", []) if (r.get("nation") or {}).get("id") == other],
                   "diplomacy": [{"kind": m["kind"], "text": m["text"][:160]} for m in gs.messages() if m["kind"] == "diplomacy"]}
    return out


def month(exp: Experiment, label: str, ar: list[dict], mu: list[dict], storm: bool) -> dict:
    for nf in (AR, MU):
        exp.synthesize(nf)
    alive = {nf: {c["cnr"] for c in exp.orders_state(nf).commanders(own_only=True)} for nf in (AR, MU)}
    raw_orders(exp, AR, {c: ((31 if storm else 0), 0, 0, 0) for c in CHAMPIONS if c in alive[AR]})
    raw_orders(exp, MU, {c: (0, 0, 0, 0) for c in INSIDE if c in alive[MU]})
    if ar:
        exp.orders(AR, ar, validate=False)
    if mu:
        exp.orders(MU, mu, validate=False)
    for nf in (AR, MU):
        exp.end_turn(nf)
    res = exp.run(timeout=900)
    log = res.host.log.splitlines()
    keep = ("invalid", "storm", "castle", "pact", "treaty", "peace", "war", "diplo", "conquer")
    return {"month": label, "hosted": res.host.hosted, "state": snapshot(exp),
            "log": [ln for ln in log if any(k in ln.lower() for k in keep) and "savepath" not in ln][:40]}


def main() -> int:
    names = sys.argv[1:] or ["binding", "weak"]
    rec = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        exp = Experiment(f"e86_{name}", base=BASE, scratch_root=ROOT / f"corpus/scratch_save/_e86_{name}", nations=[AR, MU])
        exp.setup()
        if name == "weak":
            for f in ("ftherlnd", f"{AR}.trn", f"{MU}.trn"):
                set_weak(exp.gdir / f)
        r = {"start": snapshot(exp), "months": []}
        print(name, "start", json.dumps(r["start"], default=str)[:400], flush=True)
        for label, ar, mu, storm in (("m1 propose", [{"kind": "nap", "nation": MU_ID}], [], False),
                                     ("m2 accept", [], [{"kind": "nap_accept", "nation": AR_ID}], False),
                                     ("m3 storm", [], [], True)):
            m = month(exp, label, ar, mu, storm)
            r["months"].append(m)
            s = m["state"]
            print(f"  {label}: hosted {m['hosted']} | 12 {s['12']} | AR rel {s[AR]['relations']} | MU rel {s[MU]['relations']}"
                  f" | MU diplo {[d['text'][:80] for d in s[MU]['diplomacy']]} | log {m['log'][:8]}", flush=True)
        rec[name] = r
        RAW.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
