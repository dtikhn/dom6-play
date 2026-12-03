"""Check the battle setup decode (fileformat/vcr.py) and the battle summary's kills and PD rows against
every turn file at hand, and against the kept host logs where there are any (RE_LOG E28).

    .venv\\Scripts\\python tools\\check_vcr.py [dir ...] [-v]

Without arguments: corpus/, tests/fixtures/games and ../dom_agent/runs. Battles are counted once per
(game folder, turn, seed, province).
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dom_adapter.fileformat.vcr import decode_setup  # noqa: E402
from dom_adapter.model.commander_info import mount_types  # noqa: E402
from dom_adapter.model.game import load_game  # noqa: E402
from dom_adapter.model.turnlog import _section  # noqa: E402
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

RE_CHECK = re.compile(r"^Saving checksum (?:for setup|\d+) \((-?\d+)\)", re.M)
RE_SEED = re.compile(r"createvcr to\d+ lnr(\d+) .*?seed(\d+)")
RE_KILLS = re.compile(r"^battlecount (.+?), kills (\d+)", re.M)


def _rows(b) -> dict[int, dict[int, dict]]:
    out: dict[int, dict[int, dict]] = {}
    for row in b.child("summary").records("row"):
        d = out.setdefault(row.get("group"), {})
        e = d.setdefault(row.get("unit"), {"troops": 0, "commanders": 0, "kills_troops": 0, "kills_commanders": 0,
                                           "lost_mounts": 0, "rows": 0})
        for k in ("troops", "commanders", "kills_troops", "kills_commanders", "lost_mounts"):
            e[k] += row.get(k)
        e["rows"] += 1
    return out


def _n(group: dict[int, dict]) -> int:
    return sum(e["troops"] + e["commanders"] for e in group.values())


def _kills(group: dict[int, dict]) -> int:
    return sum(e["kills_troops"] + e["kills_commanders"] for e in group.values())


def _lost(start: dict, end: dict, mounts_twice: bool) -> int:
    n = 0
    for uid, s in start.items():
        e = end.get(uid, {"troops": 0, "commanders": 0})
        d = s["troops"] + s["commanders"] - e["troops"] - e["commanders"]
        row = STATIC.units.get(uid) or {}
        mounted = str(row.get("mountmnr") or "").isdigit() and int(row.get("mountmnr")) > 0
        n += d * (2 if mounts_twice and mounted else 1)
    return n


def host_checksums(trn: Path) -> dict[int, tuple[list[int], dict[str, int]]]:
    """seed -> (checksum list, kills per commander type name) from a host log beside the turn folder
    (dom_agent/runs/<game>/host_tN.log). The log prints `battlecount` for every commander before the battle
    (all 0) and again after it: the second half holds the kills."""
    m = re.search(r"t(\d+)$", trn.parent.name)
    if not m:
        return {}
    log = trn.parent.parent.parent / f"host_t{int(m.group(1)) - 1}.log"
    if not log.exists():
        return {}
    text = log.read_text(errors="replace")
    out: dict[int, tuple[list[int], dict[str, int]]] = {}
    marks = [(mm.start(), int(mm.group(2))) for mm in RE_SEED.finditer(text)]
    for i, (pos, seed) in enumerate(marks):
        if seed in out:
            continue
        nxt = next((p for p, s in marks[i + 1:] if s != seed), len(text))
        part = text[pos:nxt]
        counts = RE_KILLS.findall(part)
        kills: Counter = Counter()
        for who, n in counts[len(counts) // 2:]:
            kills[who.partition(" the ")[2] or who] += int(n)
        out[seed] = ([int(x) for x in RE_CHECK.findall(part)], dict(+kills))
    return out


def main(argv: list[str]) -> int:
    verbose = "-v" in argv
    dirs = [Path(a) for a in argv if a != "-v"] or [ROOT / "corpus", ROOT / "tests" / "fixtures" / "games",
                                                    ROOT.parent / "dom_agent" / "runs"]
    seen: set[tuple] = set()
    c = Counter()
    mounts = mount_types()
    for d in dirs:
        for trn in sorted(d.rglob("*.trn"), key=lambda t: ("turns" not in t.parts, str(t))):
            try:
                gs = load_game(trn)
            except Exception:  # noqa: BLE001
                c["files_unreadable"] += 1
                continue
            sec = _section(gs, "battles")
            if sec is None:
                continue
            logs = None
            for b in sec.records("battle"):
                blob = next(ch for ch in b.children if getattr(ch, "name", None) == "replay").data
                key = (gs.turn, b.get("seed"), b.get("province"), len(blob))
                if key in seen:
                    continue
                seen.add(key)
                c["battles"] += 1
                rows = _rows(b)
                tag = f"{trn} prov {b.get('province')} seed {b.get('seed')}"
                c["battles_with_pd"] += bool(rows.get(4))
                c["groups_above_5"] += any(g > 5 for g in rows)
                c["rows_at_255"] += any(e[k] >= 255 for g in rows.values() for e in g.values()
                                        for k in ("troops", "commanders", "kills_troops", "kills_commanders"))
                c["type_in_two_rows"] += any(e["rows"] > 1 for g in rows.values() for e in g.values())
                # kills of one side against the losses of the other
                att_k = _kills(rows.get(1, {}))
                def_k = _kills(rows.get(3, {})) + _kills(rows.get(5, {}))
                for name, kills, pairs in (("att", att_k, ((2, 3), (4, 5))), ("def", def_k, ((0, 1),))):
                    plain = sum(_lost(rows.get(s, {}), rows.get(e, {}), False) for s, e in pairs)
                    twice = sum(_lost(rows.get(s, {}), rows.get(e, {}), True) for s, e in pairs)
                    c[f"kills_{name}_sides"] += 1
                    c[f"kills_{name}_le_losses"] += kills <= twice
                    c[f"kills_{name}_eq_losses"] += kills == plain
                    c[f"kills_{name}_eq_losses_mounts_twice"] += kills == twice and twice != plain
                    if verbose and kills > twice:
                        print(f"  kills > losses ({name}): {kills} vs {plain}/{twice}  {tag}")
                bad_mount = [u for g in rows.values() for u, e in g.items() if e["lost_mounts"]
                             and not str((STATIC.units.get(u) or {}).get("mountmnr") or "").isdigit()]
                c["lost_mounts_rows"] += any(e["lost_mounts"] for g in rows.values() for e in g.values())
                c["lost_mounts_on_unmounted"] += bool(bad_mount)
                if verbose and bad_mount:
                    print(f"  lost_mounts on unmounted {bad_mount}  {tag}")
                # the setup
                st = decode_setup(blob)
                if st is None:
                    c["setup_none"] += 1
                    if verbose:
                        print(f"  no setup: {tag} (blob {len(blob)})")
                    continue
                c["setup_decoded"] += 1
                units = {u.key: u for u in st.units.records("unit")}
                com_units = {cm.get("unit_id") for cm in st.commanders.records("commander")}
                got_c, got_t = Counter(), Counter()
                for uid, u in units.items():
                    (got_c if uid in com_units else got_t)[u.get("type")] += 1
                want_c, want_t = Counter(), Counter()
                for g in (0, 2):
                    for uid, e in rows.get(g, {}).items():
                        want_c[uid] += e["commanders"]
                        want_t[uid] += e["troops"]
                want_c, want_t = +want_c, +want_t
                for t in [t for t in got_t if t in mounts and t not in want_t]:   # mounts are unit records of their own
                    c["setup_mount_records"] += got_t.pop(t)
                ok_c, ok_t = got_c == want_c, got_t == want_t
                c["setup_commanders_match"] += ok_c
                c["setup_troops_match"] += ok_t
                if verbose and not (ok_c and ok_t):
                    print(f"  setup differs: {tag}\n     commanders +{dict(got_c - want_c)} -{dict(want_c - got_c)}"
                          f"\n     troops +{dict(got_t - want_t)} -{dict(want_t - got_t)}")
                if logs is None:
                    logs = host_checksums(trn)
                if b.get("seed") in logs:
                    c["host_log_battles"] += 1
                    sums, log_kills = logs[b.get("seed")]
                    c["host_log_checksums_match"] += sums == st.checksums
                    mine: Counter = Counter()
                    for g in (1, 3, 5):
                        for uid, e in rows.get(g, {}).items():
                            mine[STATIC.unit_name(uid)] += e["kills_commanders"]
                    ok = dict(+mine) == log_kills
                    c["host_log_commander_kills_match"] += ok
                    if verbose and not ok:
                        print(f"  commander kills differ: {tag}")
                        print(f"     summary {dict(+mine)}")
                        print(f"     log     {log_kills}")
    width = max(len(k) for k in c) if c else 0
    for k in sorted(c):
        print(f"{k:{width}}  {c[k]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
