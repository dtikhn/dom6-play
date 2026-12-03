"""Step 2: per-turn reading material for whoever writes the narrative. Not shipped in the page.

Writes runs/<game>/aar_work/digest/<seat>_tAAA-BBB.md and diplomacy.md (every letter, both directions,
with player-typed text recovered).

    python tools/aar/digest.py [--game foxgame]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAT = {60: "Ulm", 61: "Marignon", 70: "Shinuyama", 74: "Xibalba", 79: "Vanarus", 0: "independents"}
CHUNKS = [(1, 12), (13, 23), (24, 32), (33, 40), (41, 52), (53, 64), (65, 76), (77, 88), (89, 101)]
NOTES_AT = {5, 10, 15, 20, 25, 30, 35, 40, 50, 60, 70, 80, 83, 90, 100}


def load(run: Path, seat: str, t: int) -> dict | None:
    f = run / "aar_work" / "turns" / f"{seat}_t{t:03d}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def nat(n) -> str:
    return NAT.get(n, f"nation {n}")


def side(s: dict | None, names) -> str:
    if not s:
        return "?"
    from dom_adapter.staticdata.loader import STATIC
    us = sorted(s.get("units") or [], key=lambda x: -x[1])[:6]
    txt = ", ".join(f"{x[1]}->{x[2]} {STATIC.unit_name(x[0])}" for x in us)
    pd = f" + PD {s['pd'][0]}->{s['pd'][1]}" if s.get("pd") else ""
    return f"{nat(s.get('n'))} {s.get('start')}->{s.get('surv')}{pd} [{txt}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="foxgame")
    a = ap.parse_args()
    from dom_adapter.staticdata.loader import STATIC
    run = ROOT / "runs" / a.game
    out = run / "aar_work" / "digest"
    out.mkdir(parents=True, exist_ok=True)
    metrics = list(csv.DictReader(open(run / "metrics.csv", encoding="utf-8")))
    final = load(run, "mid_marignon", 101)
    stats = {(r["turn"], r["nation"]): r for r in final["stats"]}
    diplo: list[tuple[int, str, str, str, str]] = []

    for seat in ("mid_marignon", "mid_ulm"):
        prev_findings = ""
        for lo, hi in CHUNKS:
            L: list[str] = []
            for t in range(lo, hi + 1):
                d = load(run, seat, t)
                td = run / seat / f"t{t:03d}"
                if d is None:
                    continue
                me = d["nation"]
                names = {int(k): v for k, v in d["names"].items()}
                pn = lambda p: f"{names.get(p, '?')} ({p})"
                m = [x for x in metrics if x["nation_file"] == seat and int(x["turn"]) == t and x["outcome"] != "error"]
                m = m[-1] if m else {}
                L.append(f"\n\n# {nat(me)} TURN {t}  ({d['info']['date']['month']} year {d['info']['date']['year']}; model {m.get('model')})")
                row = " | ".join(f"{nat(n)} prov {stats[(t - 1, n)]['provinces']} forts {stats[(t - 1, n)]['forts']} "
                                 f"income {stats[(t - 1, n)]['income']} gems/turn {stats[(t - 1, n)]['gem_income']} "
                                 f"army {stats[(t - 1, n)]['v7']} VP {stats[(t - 1, n)]['v8']}"
                                 for n in (61, 60, 79, 70, 74) if (t - 1, n) in stats)
                L.append(f"All nations at start of turn (game score table): {row}")
                L.append(f"Own: gold {d['gold']}, gems {d['gems']}, research {d['research']}, commanders {len(d['commanders'])}, "
                         f"troops {sum(sum(c.values()) for c in d['units'].values())}, site gems {d['site_gems']}")
                ctl = {x["id"]: x["controller"] for x in d["nations"]}
                L.append("Controllers (1 human/agent, 2 AI, -1 defeated): " + ", ".join(f"{nat(k)} {v}" for k, v in ctl.items()))
                op = td / "operator.md"
                if op.exists():
                    L.append("## Operator note delivered this turn\n" + op.read_text(encoding="utf-8", errors="replace")[:3000])
                if d["incoming"]:
                    L.append("## Letters and diplomatic notices received")
                    for x in d["incoming"]:
                        body = x["text"]
                        L.append(f"- FROM {nat(x['from'])} [{x['kind']}]: {body}")
                        diplo.append((t, nat(x["from"]), nat(me), x["kind"] or "", body))
                        if x.get("seen") and x["kind"] == "message" and re.search(r"[Ѐ-ӿ]", body):
                            L.append(f"  (what the agent saw, damaged encoding: {x['seen'][:300]!r} ...)")
                if d["battles"]:
                    L.append("## Battles reported at start of this turn (fought in last hosting)")
                    for b in d["battles"]:
                        L.append(f"- {b['kind']} at {pn(b['p'])}: ATT {side(b['att'], names)} vs DEF {side(b['def'], names)} :: "
                                 + " ".join((b["text"] or "").split())[:200])
                ev = [e for e in d["events"] if e["kind"] not in ("battle",)]
                if ev:
                    L.append("## Events")
                    c = Counter()
                    for e in ev:
                        key = e["title"][:90]
                        c[key] += 1
                    L.extend(f"- {k}" + (f" x{n}" if n > 1 else "") for k, n in c.most_common(25))
                # orders
                oj = td / "orders.json"
                orders = json.loads(oj.read_text(encoding="utf-8")).get("orders", []) if oj.exists() else []
                kinds = Counter(o["kind"] for o in orders)
                L.append("## Orders given this turn\ncounts: " + ", ".join(f"{k} {v}" for k, v in kinds.most_common()))
                cn = {c["cnr"]: c for c in d["commanders"]}
                who = lambda o: (f"#{o.get('cnr')} {STATIC.unit_name(cn[o['cnr']]['type'])} at {pn(cn[o['cnr']]['loc'])}"
                                 if o.get("cnr") in cn else f"#{o.get('cnr')}")
                for o in orders:
                    k = o["kind"]
                    if k in ("cast_ritual", "monthly_ritual"):
                        L.append(f"- RITUAL {STATIC.spell_name(o.get('spell'))} by {who(o)}"
                                 + (f" -> {pn(o['province'])}" if o.get("province") else ""))
                    elif k == "forge":
                        L.append(f"- FORGE {STATIC.item_name(o.get('item'))} by {who(o)}")
                    elif k in ("claim_throne", "build_fort", "storm_castle", "break_siege", "search_sites"):
                        L.append(f"- {k.upper()} by {who(o)}")
                    elif k == "message":
                        L.append(f"- LETTER TO {nat(o.get('nation'))}: {o.get('text')}")
                        diplo.append((t, nat(me), nat(o.get("nation")), "message", o.get("text") or ""))
                    elif k in ("nap", "declare_war", "gift_gold", "gift_gems", "gift_item", "merc_bid"):
                        L.append(f"- {k.upper()}: {json.dumps({x: y for x, y in o.items() if x not in ('kind', 'created')})}")
                        if k != "merc_bid":
                            diplo.append((t, nat(me), nat(o.get("nation")), k,
                                          json.dumps({x: y for x, y in o.items() if x not in ("kind", "created", "nation")})))
                rec = Counter()
                for o in orders:
                    if o["kind"] == "recruit":
                        rec[STATIC.unit_name(o.get("unit"))] += o.get("count") or 1
                if rec:
                    L.append("- RECRUIT: " + ", ".join(f"{v} {k}" for k, v in rec.most_common(12)))
                # the agent's own end-of-turn summary
                tj = td / "transcript.jsonl"
                if tj.exists():
                    res = None
                    with open(tj, encoding="utf-8", errors="replace") as fh:
                        for line in fh:
                            if '"ev": "cc_result"' in line or '"ev": "handoff"' in line:
                                try:
                                    e = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                if e["ev"] == "cc_result" and e.get("result"):
                                    res = e["result"]
                    if res:
                        L.append("## Agent's own end-of-turn summary\n" + res[:4500])
                # findings added this turn
                ff = td / "findings.md"
                if ff.exists():
                    cur = ff.read_text(encoding="utf-8", errors="replace")
                    new = cur[len(prev_findings):] if cur.startswith(prev_findings) else cur[-3000:]
                    prev_findings = cur
                    if new.strip():
                        L.append("## Findings the agent recorded this turn\n" + new.strip()[:3500])
                if t in NOTES_AT and (td / "notes.md").exists():
                    L.append(f"## Agent's notes file as it stood at the end of turn {t} (full)\n"
                             + (td / "notes.md").read_text(encoding="utf-8", errors="replace")[:14000])
            f = out / f"{seat}_t{lo:03d}-{hi:03d}.md"
            f.write_text("\n".join(L), encoding="utf-8")
            print(f.name, f.stat().st_size // 1024, "KB")

    diplo.sort(key=lambda x: (x[0], x[1]))
    D = ["# foxgame: every letter and diplomatic act, by turn (sender's turn for sent, arrival turn for received)\n"]
    seen = set()
    for t, a_, b_, k, body in diplo:
        key = (a_, b_, k, body[:80])
        if key in seen:      # a letter between the two seats shows up as sent (turn t) and received (turn t+1)
            continue
        seen.add(key)
        D.append(f"\n## T{t} {a_} -> {b_} [{k}]\n{body}")
    (out / "diplomacy.md").write_text("\n".join(D), encoding="utf-8")
    print("diplomacy.md", (out / "diplomacy.md").stat().st_size // 1024, "KB", len(D), "entries")


if __name__ == "__main__":
    main()
