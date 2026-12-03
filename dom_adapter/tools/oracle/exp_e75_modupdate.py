"""E75 oracle probe: does the host keep a nation's known spells by number when the mod's spell numbers change?

Steam updated Hellenika_v3_00.dm on 2026-11-29 12:18; Hellenika's own #newspell ids moved up by 4. The first
Hellenika game (runs/hellenika) was created and hosted with the old file. This copies its turn-1 state (before the
first hosting), hosts one month on a private install copy with the new file, and compares the known spells of
Makedon and Karanaac before and after, by number and by name under the new data.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e75_modupdate.py

Result in tests/fixtures/oracle/raw/e75_modupdate.json.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

T001 = ROOT.parent / "dom_agent/runs/hellenika/turns/t001"
LIVE = Path.home() / "AppData/Roaming/Dominions6/savedgames/hellenika"
SRC = ROOT / "corpus/scratch_save/_e75src/hellenika"
SCRATCH = ROOT / "corpus/scratch_save/e75"
RAW = ROOT / "tests/fixtures/oracle/raw"
MAK, KAR, U = "modnat_181", "modnat_226", "modnat_229"


def base() -> None:
    if SRC.exists():
        shutil.rmtree(SRC)
    SRC.mkdir(parents=True)
    for f in T001.iterdir():
        if f.suffix in (".trn", ".map") or f.name == "ftherlnd":
            shutil.copy(f, SRC / f.name)
    for f in LIVE.glob("*.d6m"):
        shutil.copy(f, SRC / f.name)
    for nf in (MAK, KAR):
        shutil.copy(T001 / f"{nf}.2h.orig", SRC / f"{nf}.2h")


def known(exp: Experiment, nf: str) -> list[list]:
    from dom_adapter.constraints import Context
    from dom_adapter.staticdata.loader import STATIC
    gs = exp.state(nf)
    return [[s, STATIC.spell_name(s)] for s in sorted(Context(gs).known_spells) if s >= 1500]


def main() -> int:
    base()
    exp = Experiment("e75_modupdate", base=SRC, scratch_root=SCRATCH, nations=[MAK, KAR, U])
    exp.setup()
    exp.synthesize(U)                       # U's turn-1 order file was not kept: a plain one, no orders
    before = {nf: known(exp, nf) for nf in (MAK, KAR)}
    for nf in (MAK, KAR, U):
        exp.end_turn(nf)
    res = exp.run(timeout=1800)
    after = {nf: known(exp, nf) for nf in (MAK, KAR)} if res.host.hosted else {}
    log = {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
           "cheat": res.host.cheat_warnings, "before": before, "after": after}
    for nf in (MAK, KAR):
        b = {s for s, _ in before[nf]}
        a = {s for s, _ in after.get(nf, [])}
        log[f"{nf}_lost"] = sorted(b - a)
        log[f"{nf}_gained"] = sorted(a - b)
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "e75_modupdate.json").write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in log.items() if k not in ("before", "after")}, ensure_ascii=False))
    print("after:", json.dumps(after, ensure_ascii=False)[:2500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
