"""E49 oracle probe: which commander order is MA Asphodel's "Awaken Manikins" (user: the carrion priests' reanimation).

Base: a fresh MA Asphodel game (tool-built pretender), turn 1; the nation starts with a Carrion Centaur (#88, H1) in
the capital. One hosting per candidate code: the code is written raw into the commander record (parameter 0), the
host either rejects it (`invalid host_order N`) or carries it out; the capital's own units before and after and the
turn's messages tell what it did.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e49_manikins.py [codes ...]

Result in tests/fixtures/oracle/raw/e49_manikins.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "oracle"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from exp_e40 import look, raw_orders  # noqa: E402

BASE = ROOT / "corpus/scratch_save/_e49/e49a"
RAW = ROOT / "tests/fixtures/oracle/raw/e49_manikins.json"
NF = "mid_asphodel"
PRIEST = 88
CODES = [20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 50, 51, 76]


def main() -> int:
    codes = [int(a) for a in sys.argv[1:]] or CODES
    out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for code in codes:
        exp = Experiment(f"e49_{code}", base=BASE, scratch_root=ROOT / "corpus/scratch_save/_e49_run", nations=[NF])
        exp.setup()
        exp.synthesize(NF)
        before = exp.units_by_province(NF)
        raw_orders(exp, NF, {PRIEST: (code, 0, 0, 0)})
        exp.end_turn(NF)
        res = exp.run(timeout=900, verify=False)
        log = res.host.log.splitlines()
        after = exp.units_by_province(NF)
        new = {}
        for prov, units in after.items():
            for name, n in units.items():
                d = n - before.get(prov, {}).get(name, 0)
                if d:
                    new[f"{prov}:{name}"] = d
        rec = {"hosted": res.host.hosted, "rejected": [r for r in res.host.rejected_orders],
               "log": [ln for ln in log if "invalid" in ln.lower() or "manikin" in ln.lower() or "reanim" in ln.lower()][:12],
               "cd_key": [ln for ln in log if "CD key" in ln], "unit_changes": new, "priest_after": look(exp, NF, [PRIEST])[PRIEST],
               "messages": [m.get("text") for m in exp.state(NF).messages() if m.get("kind") not in ("scouting",)][:8]}
        gs = exp.state(NF)
        me = next((c for c in gs.commanders(own_only=True) if c["cnr"] == PRIEST), None)
        led = {}
        for sq in (me or {}).get("squads") or []:
            for name, n in sq["composition"].items():
                led[name] = led.get(name, 0) + n
        rec["led_by_priest"] = led
        out.setdefault(str(code), []).append(rec) if isinstance(out.get(str(code)), list) else out.__setitem__(str(code), [rec])
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"== code {code}: hosted {rec['hosted']} rejected {[r.get('order') for r in rec['rejected']]} cd {rec['cd_key']}", flush=True)
        print("   units:", new)
        print("   priest:", rec["priest_after"], "| led by the priest:", rec["led_by_priest"])
        for ln in rec["log"]:
            print("   log:", ln[:170])
        for m in rec["messages"]:
            print("   msg:", (m or "")[:170])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
