"""Golden outputs: a fixed list of `dom` commands over every turn file, pretender file and a static sample,
stored byte for byte, so a refactor can prove that nothing a player or an agent sees has changed.

    python tools/golden_outputs.py record --out DIR      # build the case list and store every output
    python tools/golden_outputs.py check --base DIR      # rerun the stored cases and compare

The cases run in this process (`dom_adapter.cli.main.main`), one after another, as an agent's turn would call them
across several games. The case list is built once, by `record`, from the outputs of that moment, and `check`
reuses it, so a changed output never changes which cases run. Files a case writes (`init --out`) are compared by
their bytes. Set DOM_GOLDEN_SUBPROCESS=1 to run a case through the `dom` executable instead (slow; for spot checks).

Plan 20 (mod support): vanilla output must stay byte-identical; this is the guard.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPDATA = Path(os.environ.get("APPDATA", ""))
AGENT = ROOT.parent / "dom_agent"


def _turn_files() -> list[Path]:
    out = sorted((ROOT / "tests" / "fixtures" / "games").glob("*/*.trn"))
    van3 = ROOT / "corpus" / "vanilla_save" / "van3"
    out += sorted(van3.glob("*.trn"))
    return out


def _pretender_files() -> list[Path]:
    out = sorted((ROOT / "tests" / "fixtures" / "newlords").glob("*.2h"))
    out += sorted((APPDATA / "Dominions6" / "savedgames" / "newlords").glob("*.2h"))
    out += sorted((AGENT / "designs").glob("*/*.2h"))
    return out


def run_case(argv: list[str]) -> tuple[int, str, float]:
    t0 = time.perf_counter()
    if os.environ.get("DOM_GOLDEN_SUBPROCESS"):
        exe = ROOT / ".venv" / "Scripts" / "dom.exe"
        p = subprocess.run([str(exe), *argv], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout, time.perf_counter() - t0
    from dom_adapter.cli.main import main
    buf = io.StringIO()
    rc = 0
    with contextlib.redirect_stdout(buf):
        try:
            rc = main(argv) or 0
        except SystemExit as e:  # argparse
            rc = e.code if isinstance(e.code, int) else 1
        except Exception as e:  # noqa: BLE001 - a crash is an output too
            buf.write(f"<<EXCEPTION {type(e).__name__}: {e}>>\n")
            rc = -1
    return rc, buf.getvalue(), time.perf_counter() - t0


def _json(text: str) -> dict:
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        return {}


def _trn_cases(trn: Path) -> list[dict]:
    """The cases of one turn file (runs a few commands to find own provinces, commanders and battles)."""
    cases: list[dict] = []

    def add(group: str, argv: list[str], writes: str | None = None):
        cases.append({"group": group, "argv": argv, "writes": writes})

    if True:
        t = str(trn)
        g = f"{trn.parent.name}/{trn.stem}"
        base = ["show", "--trn", t]
        for sub in (["summary"], ["brief"], ["brief", "--text"], ["provinces"], ["commanders"], ["units"],
                    ["nations"], ["research", "--spells"], ["spells"], ["spells", "--all"], ["summons", "--all"],
                    ["bless", "--all"], ["thrones"], ["connections"], ["treasury"], ["items"], ["diplomacy"],
                    ["messages"], ["scouting"], ["battles"], ["mercs"], ["enchantments"]):
            add(g, base + sub)
        summ = _json(run_case(base + ["summary"])[1]).get("data", {})
        me = (summ.get("nation") or {}).get("name")
        provs = _json(run_case(base + ["provinces"])[1]).get("data", {})
        cols = provs.get("columns") or []
        own = [r[0] for r in provs.get("rows") or [] if cols and r[cols.index("owner")] == me][:4]
        for p in own:
            add(g, base + ["province", str(p)])
            add(g, base + ["recruitable", str(p)])
            add(g, base + ["recruitable", "--all", str(p)])
        coms = _json(run_case(base + ["commanders"])[1]).get("data", {})
        ccols = coms.get("columns") or []
        cnrs = [r[0] for r in coms.get("rows") or []][:5] if ccols else []
        for c in cnrs:
            add(g, base + ["commander", str(c)])
            add(g, base + ["castable", str(c)])
            add(g, base + ["buildable", str(c)])
        bats = _json(run_case(base + ["battles"])[1]).get("data", {})
        if (bats.get("rows") or []):
            add(g, base + ["battle", "0"])
        add(g, ["validate", "--trn", t])
        add(g, ["init", "--trn", t, "--out", "{OUT}", "--no-backup", "--compnbr", "4242"], writes="{OUT}")
    return cases


def build_cases(pool) -> list[dict]:
    cases: list[dict] = []

    def add(group: str, argv: list[str], writes: str | None = None):
        cases.append({"group": group, "argv": argv, "writes": writes})

    for part in pool.map(_trn_cases, _turn_files()):
        cases.extend(part)

    # static lookups: a sample of every table, all nations, searches, catalogs
    for kind, ids in (("unit", range(1, 4200, 37)), ("spell", range(1, 1500, 11)), ("item", range(1, 700, 7)),
                      ("site", range(1, 1700, 17)), ("merc", range(0, 60, 3))):
        for i in ids:
            add("static", ["static", kind, str(i)])
    for nid in range(0, 140):
        add("static", ["static", "nation", str(nid)])
        add("static", ["static", "recruits", str(nid)])
    for word in ("dragon", "sword", "lord", "fire", "pretender", "golem", "mage", "throne"):
        add("static", ["static", "search", word])
    for w in ("Exhaustion", "Poison Barbs", "Fear", "Stealthy", "Awe"):
        add("static", ["static", "ability", w])
    for c in range(0, 10):
        add("static", ["static", "items", "--const", str(c)])
    add("static", ["static", "bless"])
    add("static", ["static", "bless", "--path", "F"])

    # pretender design: every nation's options and sacreds, every pretender file read and checked
    for nid in range(5, 140):
        add("pretender", ["pretender", "options", "--nation", str(nid), "--limit", "500"])
        add("pretender", ["pretender", "sacred", "--nation", str(nid)])
    for f in _pretender_files():
        add("pretender", ["pretender", "show", str(f)])
        add("pretender", ["pretender", "check", "--file", str(f)])
    for i, c in enumerate(cases):
        c["id"] = f"{i:05d}"
    return cases


def _run_chunk(chunk: list[dict]) -> list[tuple[str, int, str, str | None, float]]:
    """Run some cases in this worker, in order (a worker is one `dom` process running several commands)."""
    out = []
    with tempfile.TemporaryDirectory() as td:
        for case in chunk:
            rc, text, digest, dt = _execute(case, Path(td))
            out.append((case["id"], rc, text, digest, dt))
    return out


def _run_all(pool, cases: list[dict]) -> dict[str, tuple[int, str, str | None, float]]:
    """Every case, in chunks of the same group (one turn file, or 40 static/pretender cases) spread over workers."""
    chunks: list[list[dict]] = []
    for c in cases:
        if chunks and chunks[-1][0]["group"] == c["group"] and len(chunks[-1]) < 40:
            chunks[-1].append(c)
        else:
            chunks.append([c])
    res = {}
    for part in pool.map(_run_chunk, chunks):
        for cid, rc, text, digest, dt in part:
            res[cid] = (rc, text, digest, dt)
    return res


def _pool():
    from concurrent.futures import ProcessPoolExecutor
    # set iteration order follows the string hash seed: fix it so two runs can be compared byte for byte
    os.environ["PYTHONHASHSEED"] = os.environ.get("PYTHONHASHSEED", "0")
    return ProcessPoolExecutor(max_workers=int(os.environ.get("DOM_GOLDEN_WORKERS", max(1, (os.cpu_count() or 2) - 4))))


def _execute(case: dict, tmp: Path) -> tuple[int, str, str | None, float]:
    argv = list(case["argv"])
    out_path = None
    if case.get("writes"):
        out_path = tmp / f"{case['id']}.2h"
        if out_path.exists():
            out_path.unlink()
        argv = [str(out_path) if a == "{OUT}" else a for a in argv]
    rc, text, dt = run_case(argv)
    if out_path:
        text = text.replace(json.dumps(str(out_path))[1:-1], "{OUT}").replace(str(out_path), "{OUT}")
    digest = None
    if out_path is not None:
        digest = hashlib.sha256(out_path.read_bytes()).hexdigest() if out_path.exists() else "<no file>"
    return rc, text, digest, dt


def record(out: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    (out / "out").mkdir(parents=True)
    timings = {}
    with _pool() as pool:
        cases = build_cases(pool)
        res = _run_all(pool, cases)
    for case in cases:
        rc, text, digest, dt = res[case["id"]]
        (out / "out" / f"{case['id']}.txt").write_text(f"rc={rc}\nfile={digest}\n{text}", encoding="utf-8")
        timings[case["id"]] = round(dt, 4)
    (out / "cases.json").write_text(json.dumps(cases, indent=1), encoding="utf-8")
    (out / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    print(f"recorded {len(cases)} cases in {out} ({sum(timings.values()):.1f}s)")
    return 0


def check(base: Path, report: Path | None) -> int:
    cases = json.loads((base / "cases.json").read_text(encoding="utf-8"))
    old_t = json.loads((base / "timings.json").read_text(encoding="utf-8"))
    diffs, new_t = [], {}
    with _pool() as pool:
        res = _run_all(pool, cases)
    if True:
        for case in cases:
            rc, text, digest, dt = res[case["id"]]
            new_t[case["id"]] = dt
            now = f"rc={rc}\nfile={digest}\n{text}"
            was = (base / "out" / f"{case['id']}.txt").read_text(encoding="utf-8")
            if now != was:
                diffs.append(case)
                if report:
                    report.mkdir(parents=True, exist_ok=True)
                    (report / f"{case['id']}.now.txt").write_text(now, encoding="utf-8")
    t_old, t_new = sum(old_t.values()), sum(new_t.values())
    print(f"{len(cases)} cases, {len(diffs)} differ; time {t_old:.1f}s -> {t_new:.1f}s ({(t_new / t_old - 1) * 100:+.1f}%)")
    for c in diffs[:40]:
        print(f"  DIFF {c['id']} {c['group']}: dom {' '.join(c['argv'])}")
    return 1 if diffs else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("check")
    c.add_argument("--base", type=Path, required=True)
    c.add_argument("--report", type=Path, help="write the new output of each differing case here")
    a = ap.parse_args()
    return record(a.out) if a.cmd == "record" else check(a.base, a.report)


if __name__ == "__main__":
    sys.exit(main())
