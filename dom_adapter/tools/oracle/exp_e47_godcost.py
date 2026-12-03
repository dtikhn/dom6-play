"""E47: pretender body prices from the game's own debug log.

When an AI nation designs its god at game creation the log prints, for the body it picked,

    pac: Eldest Dwarf -21,0,0,72,-23,-50,0 = 84
    godchassiscost mnr 2206, type 0, mc 10000, cost 80
      shape 80 / dom 202 / mag 786 / fin gdp 586
    randgod design points: 586/600, mode 0, t 5000, player 60

so creating throwaway games full of AI nations yields the price of one body per nation per game. This creates
`runs` games (random nations of each era), collects the lines and deletes the game folders.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e47_godcost.py [runs] [nations per run]

Accumulates in corpus/oracle/e47_godcost.json: {"cost": {mnr: cost}, "pac": {body name: parts}, "mc": {mnr: mc},
"designs": [final design lines per god], "runs": n}.
"""
from __future__ import annotations

import json
import random
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.game_exe import run_game_full  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

OUT = ROOT / "corpus/oracle/e47_godcost.json"
MEASURED = ROOT / "src/dom_adapter/constraints/data/measured/pretender_forms.json"


def promote() -> None:
    """Write the harvested prices where the CLI reads them: {monster id: price}, sorted."""
    data = json.loads(OUT.read_text())
    MEASURED.write_text(json.dumps({"source": "game debug log `godchassiscost` at AI god creation, 6.37 (RE_LOG E47)",
                                    "cost": {k: data["cost"][k] for k in sorted(data["cost"], key=int)}}, indent=0) + chr(10))
    print(f"{MEASURED.name}: {len(data['cost'])} bodies")

SAVE = ROOT / "corpus/scratch_save/_e47"
HUMAN = {1: "early_arcoscephale", 2: "mid_ulm", 3: "late_agartha"}
LORDS = ROOT / "tests/fixtures/newlords"
RE_COST = re.compile(r"^godchassiscost mnr (\d+), type (-?\d+), mc (-?\d+), cost (-?\d+)", re.M)
RE_PAC = re.compile(r"^pac: (.+?) (-?\d+(?:,-?\d+)*) = (-?\d+)", re.M)
RE_FIN = re.compile(r"^godchassiscost mnr (\d+)[^\n]*\n  shape (-?\d+)\n  dom (-?\d+)\n  mag (-?\d+)\n  fin gdp (-?\d+)\n"
                    r"randgod design points: (\d+)/(\d+), mode (\d+), t (\d+), player (\d+)", re.M)


def nations(era: int) -> list[int]:
    return [n for n, r in STATIC.nations.items() if r.get("era") == str(era) and 5 <= n < 200]


def main(argv: list[str]) -> int:
    if argv and argv[0] == "promote":
        promote()
        return 0
    runs = int(argv[0]) if argv else 3
    per = int(argv[1]) if len(argv) > 1 else 12
    data = json.loads(OUT.read_text()) if OUT.exists() else {"cost": {}, "pac": {}, "mc": {}, "designs": [], "runs": 0}
    SAVE.mkdir(parents=True, exist_ok=True)
    for i in range(runs):
        era = 1 + (data["runs"] % 3)
        human = HUMAN[era]
        hn = next(n for n, r in STATIC.nations.items() if r.get("file_name_base") == human)
        pick = random.sample([n for n in nations(era) if n != hn], per)
        game = f"e47_{data['runs']:03d}"
        folder = SAVE / game
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        shutil.copy(LORDS / f"{human}_0.2h", folder / f"{human}.2h")
        args = ["--era", str(era), "--randmap", "15", "--nocheatdet"]
        for n in pick:
            args += ["--normai", str(n)]
        t0 = time.time()
        log, out, rc = run_game_full([*args, "--newgame", game], SAVE, timeout=900, debug=2)
        new = 0
        for m in RE_COST.finditer(log):
            mnr, _type, mc, cost = m.groups()
            if data["cost"].get(mnr) not in (None, int(cost)):
                print(f"  !! mnr {mnr}: cost {data['cost'][mnr]} before, {cost} now")
            new += mnr not in data["cost"]
            data["cost"][mnr], data["mc"][mnr] = int(cost), int(mc)
        for m in RE_PAC.finditer(log):
            data["pac"][m.group(1)] = {"parts": [int(x) for x in m.group(2).split(",")], "sum": int(m.group(3))}   # by body name
        last = {}
        for m in RE_FIN.finditer(log):
            last[m.group(10)] = {"mnr": int(m.group(1)), "shape": int(m.group(2)), "dom": int(m.group(3)), "mag": int(m.group(4)),
                                 "fin": int(m.group(5)), "points": int(m.group(6)), "budget": int(m.group(7)),
                                 "mode": int(m.group(8)), "nation": int(m.group(10)), "game": game}
        data["designs"] += list(last.values())
        data["runs"] += 1
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, indent=0))
        print(f"{game}: era {era}, rc {rc}, {time.time() - t0:.0f}s, gods {len(last)}, new bodies {new}, total {len(data['cost'])}")
        if rc != 0 and not last:
            print(out[-600:])
        shutil.rmtree(folder, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
