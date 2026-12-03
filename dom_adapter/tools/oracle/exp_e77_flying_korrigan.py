"""E77 oracle probes on hellenika2 snapshots (2026-11-30): does a rider on a flying mount fly, and who can cast
Gold of the Korrigan?

1. flying (turn 14): Makedon's Lord of Heroes #107 (Hellenika 12121, Wind Lord stats, mounted on a Pegasus 11131;
   the rider's own record has no Flying, the mount's has) stands in 77 Lapintha; the river 77-61 is not frozen
   (Cold 1 / Heat 0). Its only order: move to 61. Flying -> it is in 61 next month; a land army stays in 77.
2. korrigan (turn 17): Karanaac's god #285 (E3 S3 N3 G3) casts Gold of the Korrigan (2971, G3) in its capital 79
   with 2090 gold. The ritual only triggers its hidden follow-up Glamour Essence (N3 E3), which places the
   enchantment the payout event needs; a Cromlech (S3 G3) cast it four times in the real game with no payout.
   Payout -> gold -900 and about 16 glamour gems at turn 18.

Each starts from the seats' pristine turn order files (`.2h.orig`); U's is synthesized empty.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e77_flying_korrigan.py

Raw result in tests/fixtures/oracle/raw/e77_flying_korrigan.json.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

TURNS = ROOT.parent / "dom_agent/runs/hellenika2/turns"
LIVE = Path.home() / "AppData/Roaming/Dominions6/savedgames/hellenika2"
SCRATCH = ROOT / "corpus/scratch_save/e77"
RAW = ROOT / "tests/fixtures/oracle/raw"
MAK, KAR, U = "modnat_181", "modnat_226", "modnat_229"


def base(turn: str) -> Path:
    src = ROOT / f"corpus/scratch_save/_e77src_{turn}/hellenika2"
    if src.exists():
        shutil.rmtree(src)
    src.mkdir(parents=True)
    snap = TURNS / turn
    for f in snap.iterdir():
        if f.suffix in (".trn", ".map") or f.name == "ftherlnd":
            shutil.copy(f, src / f.name)
    for f in LIVE.glob("*.d6m"):
        shutil.copy(f, src / f.name)
    for nf in (MAK, KAR):
        shutil.copy(snap / f"{nf}.2h.orig", src / f"{nf}.2h")
    return src


def commander(exp: Experiment, nf: str, cnr: int) -> dict | None:
    for c in exp.state(nf).commanders(own_only=True):
        if c["cnr"] == cnr:
            return {"cnr": cnr, "province": c["unit"]["location"] if c["unit"] else None, "name": c.get("name")}
    return None


def treasury(exp: Experiment, nf: str) -> dict:
    t = exp.state(nf).treasury()
    return {"gold": t["gold"], "glamour": t["gems"].get("glamour")}


def messages(exp: Experiment, nf: str, words: tuple[str, ...]) -> list[str]:
    out = []
    try:
        for m in exp.state(nf).messages():
            t = m.get("text") or ""
            if any(w in t for w in words):
                out.append(t[:300])
    except Exception as e:  # noqa: BLE001
        out.append(f"messages unreadable: {e!r}")
    return out


def run(name: str, turn: str, orders: dict[str, list[dict]], probe) -> dict:
    exp = Experiment(f"e77_{name}", base=base(turn), scratch_root=SCRATCH / name, nations=[MAK, KAR, U])
    exp.setup()
    exp.synthesize(U)
    before = probe(exp)
    applied = {nf: exp.orders(nf, os_, validate=False) for nf, os_ in orders.items()}
    for nf in (MAK, KAR, U):
        exp.end_turn(nf)
    res = exp.run(timeout=1800)
    after = probe(exp) if res.host.hosted else None
    return {"turn": turn, "hosted": res.host.hosted, "turn_after": res.host.turn_after,
            "rejected": res.host.rejected_orders, "cheat": res.host.cheat_warnings,
            "cd_key": getattr(res.host, "cd_key_violations", None),
            "patches": {nf: [p.get("kind") for p in a["patches"]] for nf, a in applied.items()},
            "before": before, "after": after}


def main() -> int:
    log = {}
    if "--korrigan-province" in sys.argv:
        # the first run's host log: "eff_reveal lnr 0" -- the CLI wrote target province 0 for a ritual without range
        log["korrigan_79"] = run("korrigan79", "t017",
                                 {KAR: [{"kind": "cast_ritual", "cnr": 285, "spell": 2971, "province": 79}]},
                                 lambda e: {"treasury": treasury(e, KAR),
                                            "messages": messages(e, KAR, ("orrigan", "lamour"))})
        out = RAW / "e77_korrigan_province.json"
        out.write_text(json.dumps(log, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        print(json.dumps(log, indent=1, ensure_ascii=False, default=str)[:3000])
        return 0
    log["flying"] = run("flying", "t014", {MAK: [{"kind": "move", "cnr": 107, "province": 61}]},
                        lambda e: {"lord": commander(e, MAK, 107)})
    log["korrigan"] = run("korrigan", "t017", {KAR: [{"kind": "cast_ritual", "cnr": 285, "spell": 2971}]},
                          lambda e: {"treasury": treasury(e, KAR), "god": commander(e, KAR, 285),
                                     "messages": messages(e, KAR, ("orrigan", "lamour"))})
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "e77_flying_korrigan.json").write_text(json.dumps(log, indent=1, ensure_ascii=False, default=str),
                                                 encoding="utf-8")
    print(json.dumps(log, indent=1, ensure_ascii=False, default=str)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
