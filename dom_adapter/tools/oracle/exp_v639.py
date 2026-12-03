"""6.38+/6.39 turn files: did the structure change, or only values? (plan 19, Phase 1)

Hosts copies of 6.37 games with the installed exe (now 6.39) and checks every resulting file structurally:
every stage parsed (no `unparsed` blob), the .trn stage list ends with statistics+battles, byte-exact round trip,
unknown ratio, header version.

    .venv/Scripts/python.exe tools/oracle/exp_v639.py host [ea|srv|ulm ...]   host one turn of each base
    .venv/Scripts/python.exe tools/oracle/exp_v639.py check <file or dir> ...  structural check only
    .venv/Scripts/python.exe tools/oracle/exp_v639.py recruit [ea|ulm ...]     queue all the CLI calls recruitable
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.fileformat.document import parse_document  # noqa: E402
from dom_adapter.fileformat.parsers import parse_body  # noqa: E402
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

SAVES = Path.home() / "AppData/Roaming/Dominions6/savedgames"
BASES = {
    "ea": (ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all", ["early_arcoscephale", "early_muspelheim"]),
    "srv": (SAVES / "srvtest", None),
    "ulm": (SAVES / "ulm60", None),
}
TAIL = ["mercenaries", "enchantments", "hall_of_fame", "messages", "item_states", "relations", "statistics", "battles"]


def check(path: Path) -> dict:
    data = path.read_bytes()
    doc = parse_document(data, parse_body)
    names = [getattr(c, "kind", None) or getattr(c, "name", None) for c in doc.body.children]
    errs = [getattr(c, "stage_error", None) for c in doc.body.children if getattr(c, "stage_error", None)]
    out = {"file": str(path), "kind": doc.kind, "version": doc.version, "turn": doc.header.get("turn"),
           "roundtrip": doc.serialize(recompute_checksum=False) == data, "unknown_ratio": round(doc.unknown_ratio(), 4),
           "unparsed": "unparsed" in names, "stage_errors": errs}
    if doc.kind == "trn":
        out["tail_ok"] = names[-8:] == TAIL
    return out


def files(p: Path) -> list[Path]:
    if p.is_file():
        return [p]
    return sorted(x for x in p.iterdir() if x.is_file() and (x.suffix in (".trn", ".2h") or x.name == "ftherlnd"))


def nations_of(base: Path) -> list[str]:
    return sorted(f.stem for f in base.glob("*.trn"))


def host(key: str) -> dict:
    base, nations = BASES[key]
    nations = nations or nations_of(base)
    exp = Experiment(f"v639_{key}", base=base, scratch_root=ROOT / f"corpus/scratch_save/_v639_{key}", nations=nations)
    exp.setup()
    for nf in nations:
        h2 = exp.gdir / f"{nf}.2h"
        stale = h2.exists() and (parse_document(h2.read_bytes(), parse_body).header.get("turn")
                                 != parse_document((exp.gdir / f"{nf}.trn").read_bytes(), parse_body).header.get("turn"))
        if not h2.exists() or stale:
            exp.synthesize(nf)
        exp.end_turn(nf)
    res = exp.run(verify=False)
    h = res.host
    return {"base": str(base), "dir": str(exp.gdir), "hosted": h.ok if hasattr(h, "ok") else None,
            "host": {k: v for k, v in vars(h).items() if k != "log"},
            "files": [check(f) for f in files(exp.gdir)]}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "host":
        out = {k: host(k) for k in (rest or ["ea"])}
    elif cmd == "recruit":
        out = {k: recruit_sweep(k) for k in (rest or ["ea"])}
    elif cmd == "check":
        out = [check(f) for p in rest for f in files(Path(p))]
    else:
        print(__doc__)
        return 2
    print(json.dumps(out, indent=1, default=str))
    return 0



def recruit_sweep(key: str) -> dict:
    """Queue one of every unit `show recruitable` calls ok, in every own province, host once, and list what the 6.39
    host threw out (`illegal unit|com` lines): any line means the CLI offers something the host refuses."""
    from dom_adapter.constraints import Context
    from dom_adapter.constraints.affordances import recruitable
    base, nations = BASES[key]
    nations = nations or nations_of(base)
    exp = Experiment(f"v639_rec_{key}", base=base, scratch_root=ROOT / f"corpus/scratch_save/_v639_rec_{key}", nations=nations)
    exp.setup()
    queued = {}
    for nf in nations:
        exp.synthesize(nf)
        exp.clear_queues(nf)
        ctx = Context(exp.state(nf), exp.orders_state(nf))
        orders = []
        for pid in sorted(ctx.own_provinces):
            coms = 0
            for r in recruitable(ctx, pid)["units"]:
                if not r["ok"]:
                    continue
                if r["commander"]:
                    if coms >= 9:
                        continue
                    coms += 1
                orders.append({"kind": "recruit", "province": pid, "unit": r["unit"]["id"], "count": 1})
        queued[nf] = len(orders)
        exp.orders(nf, orders, gold_override="keep", validate=False)
        exp.end_turn(nf)
    res = exp.run(verify=False)
    h = res.host
    return {"queued": queued, "turn_after": h.turn_after, "illegal_recruits": h.illegal_recruits,
            "rejected_orders": h.rejected_orders, "cheat": getattr(h, "cheat_warnings", None)}


if __name__ == "__main__":
    sys.exit(main())
