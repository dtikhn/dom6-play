"""E30 oracle probe (plans/12. 2026-11-11. Mercenary bids.md): what the host does with mercenary bids.

ea_diff_game turn 10 (corpus/snaps/ea_diff_game/t10_02_2_merc_musp: both nations' GUI files), hosted twice
(t10 -> t11 -> t12, the second turn with fresh empty orders) in four variants, each in its own scratch folder,
on a private install copy (DOM6_EXE):

  control  every bid cancelled (our writer refunds them)
  gui      the GUI's bids: Arcoscephale 110 on Guifre's Swordsmen @27; Muspelheim 123 on Guifre @23, 320 on
           Dante's Stingers @8                         -> who wins Guifre, the loser's refund, the winner's charges
  below    Muspelheim keeps Guifre 123 only; Arcoscephale bids 50 on Dante (ask 250) @27, written past the rules
  foreign  as gui, but Muspelheim's Dante bid names an Arcoscephale province
  musp140  as gui, but Muspelheim bids 140 on Guifre (112 after its +25% surcharge, against Arcoscephale's 110)

Renewal (`renew` argument): the user's GUI snapshot corpus/snaps/ea_diff_game/t13_01_renew (the `gui` game hosted
on to t13, Arcoscephale renewing its Guifre's Swordsmen in their last month: bid 50, province -2), t13 -> t14 as the
GUI wrote it (renew_gui), withdrawn (renew_none), rewritten by our writer (renew_50), at 49 (renew_49) and naming
province 24 (renew_50_p24). Every file carries the install serial: a nation whose serial changes has all its
orders dropped ("CD key violation"), which voided a first round of renewal runs on synthesized files.

Each month's gold change minus the host log's "Income for <nation>" line, compared with `control`, isolates the
bids (refund, one-off or monthly payment); the raw gold differs by battles and events.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e30.py [variant ...]

Result in tests/fixtures/oracle/raw/e30_mercs.json.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402

SNAP = ROOT / "corpus/snaps/ea_diff_game/t10_02_2_merc_musp"
SRC = ROOT / "corpus/scratch_save/_e30src/ea_diff_game"
RAW = ROOT / "tests/fixtures/oracle/raw"
AR, MU = "early_arcoscephale", "early_muspelheim"
GUIFRE, DANTE = 0, 1
KEYWORDS = ("merc", "bid", "cheat", "invalid", "illegal", "bought", "hire", "guifre", "dante", "stinger", "swordsm")


def base() -> None:
    if SRC.exists():
        shutil.rmtree(SRC)
    SRC.mkdir(parents=True)
    for f in SNAP.iterdir():
        if f.is_file():
            shutil.copy(f, SRC / f.name)


def arco_province(exp: Experiment) -> int:
    gs = exp.state(AR)
    return next(p["id"] for p in gs.provinces() if p["owner"]["id"] == gs.nation and p["id"] != 27)


def variant_orders(name: str, exp: Experiment) -> dict[str, list[dict]]:
    if name == "control":
        return {AR: [{"kind": "merc_cancel", "company": GUIFRE}],
                MU: [{"kind": "merc_cancel", "company": GUIFRE}, {"kind": "merc_cancel", "company": DANTE}]}
    if name == "gui":
        return {AR: [], MU: []}
    if name == "below":
        return {AR: [{"kind": "merc_cancel", "company": GUIFRE},
                     {"kind": "merc_bid", "company": DANTE, "gold": 50, "province": 27}],
                MU: [{"kind": "merc_cancel", "company": DANTE}]}
    if name == "musp140":
        return {AR: [], MU: [{"kind": "merc_bid", "company": GUIFRE, "gold": 140, "province": 23}]}
    if name == "foreign":
        return {AR: [], MU: [{"kind": "merc_bid", "company": DANTE, "gold": 320, "province": arco_province(exp)}]}
    raise SystemExit(f"unknown variant {name}")


def observe(exp: Experiment, res, turn: str) -> dict:
    shutil.copy(exp.gdir / f"host_log_{exp.name}.txt", exp.gdir / f"host_log_{exp.name}_{turn}.txt")
    income = dict(re.findall(r"^Income for (.+?) = (-?\d+) gold", res.host.log, re.M))
    out = {"income": {k: int(v) for k, v in income.items()},"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
           "cheat": res.host.cheat_warnings,
           "log": [ln for ln in res.host.log.splitlines() if any(k in ln.lower() for k in KEYWORDS)][:60]}
    for nf in (AR, MU):
        gs = exp.state(nf)
        mercs = gs.mercenaries()
        bosses = {m["boss"]["cnr"]: m["name"] for m in mercs}
        cmdrs = [{"cnr": c["cnr"], "company": bosses[c["cnr"]], "province": (c["unit"] or {}).get("location")}
                 for c in gs.commanders(own_only=True) if c["cnr"] in bosses]
        out[nf] = {"turn": gs.turn, "gold": gs.treasury()["gold"],
                   "mercs": [{k: m[k] for k in ("index", "name", "price", "ask", "hired_by", "months")} for m in mercs],
                   "merc_commanders": cmdrs,
                   "messages": [m["text"] for m in gs.messages()
                                if any(k in (m.get("text") or "").lower() for k in KEYWORDS)]}
    return out


def run_variant(name: str) -> dict:
    exp = Experiment(f"e30_{name}", base=SRC, scratch_root=ROOT / f"corpus/scratch_save/_e30_{name}", nations=[AR, MU])
    exp.setup()
    orders = variant_orders(name, exp)
    rec = {"orders": orders, "before": {}}
    for nf in (AR, MU):
        t = exp.orders_state(nf).treasury()
        rec["before"][nf] = {"gold_2h": t["gold"], "bids": t["mercenary_bids"], "gold_trn": exp.state(nf).treasury()["gold"]}
        r = exp.orders(nf, orders[nf], validate=True) if orders[nf] else {"findings": []}
        rec.setdefault("findings", {})[nf] = r["findings"]
        exp.end_turn(nf)
        rec["before"][nf]["gold_2h_written"] = exp.orders_state(nf).treasury()["gold"]
    rec["t11"] = observe(exp, exp.run(timeout=900), "t11")
    for nf in (AR, MU):           # second month: fresh empty orders
        exp.synthesize(nf)
        exp.end_turn(nf)
    rec["t12"] = observe(exp, exp.run(timeout=900), "t12")
    return rec


RENEW_SNAP = ROOT / "corpus/snaps/ea_diff_game/t13_01_renew"     # GUI: Arcoscephale renews Guifre, 50 gold, province -2
INSTALL_SERIAL = 100000                                            # the GUI's serial in every ea_diff_game file
RENEW = {"renew_gui": None, "renew_none": [{"kind": "merc_cancel", "company": GUIFRE}],
         "renew_50": [{"kind": "merc_bid", "company": GUIFRE, "gold": 50, "province": -2}],
         "renew_49": [{"kind": "merc_bid", "company": GUIFRE, "gold": 49, "province": -2}],
         "renew_50_p24": [{"kind": "merc_bid", "company": GUIFRE, "gold": 50, "province": 24}]}


def _set_serial(exp: Experiment, nf: str, serial: int) -> None:
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    h2p = exp.gdir / f"{nf}.2h"
    doc = parse_document(h2p.read_bytes(), parse_body)
    doc.header.set("serial", serial)
    h2p.write_bytes(doc.serialize(recompute_checksum=True))


def run_renewal() -> dict:
    """t13 -> t14 from the GUI's renewal snapshot; Guifre's Swordsmen serve Arcoscephale one more month. Every
    file carries the install serial: another serial makes the host drop the nation's orders (CD key violation)."""
    out = {}
    for name, orders in RENEW.items():
        exp = Experiment(f"e30_{name}", base=RENEW_SNAP, scratch_root=ROOT / f"corpus/scratch_save/_e30_{name}", nations=[AR, MU])
        exp.setup()
        for nf in (AR, MU):
            _set_serial(exp, nf, INSTALL_SERIAL)
        rec: dict = {"orders": orders}
        if orders:
            rec["findings"] = exp.orders(AR, orders, validate=True)["findings"]
        rec["bids_t13"] = exp.orders_state(AR).treasury()["mercenary_bids"]
        for nf in (AR, MU):
            exp.end_turn(nf)
        res = exp.run(timeout=900)
        rec["cd_key"] = [ln for ln in res.host.log.splitlines() if "CD key" in ln]
        rec["t14"] = observe(exp, res, "t14")
        out[name] = rec
    return out


def main() -> int:
    if sys.argv[1:2] == ["renew"]:
        raw = RAW / "e30_mercs.json"
        out = json.loads(raw.read_text(encoding="utf-8"))
        out["renewal"] = run_renewal()
        raw.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        r = out["renewal"]
        for name in RENEW:
            o = r[name]["t14"]
            print(name, r[name]["bids_t13"], "cd_key", r[name]["cd_key"], "findings", [f["code"] for _, f in r[name].get("findings") or []])
            print("   ", o["income"], "gold", o[AR]["gold"], [(m["index"], (m["hired_by"] or {}).get("name"), m["months"])
                                                       for m in o[AR]["mercs"]], o[AR]["merc_commanders"], o[AR]["messages"])
        return 0

    names = sys.argv[1:] or ["control", "gui", "below", "foreign", "musp140"]
    base()
    raw = RAW / "e30_mercs.json"
    out = json.loads(raw.read_text(encoding="utf-8")) if raw.exists() else {}
    for name in names:
        print(f"== {name}", flush=True)
        out[name] = run_variant(name)
        RAW.mkdir(parents=True, exist_ok=True)
        raw.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        for t in ("t11", "t12"):
            o = out[name][t]
            print(f"  {t}: hosted={o['hosted']} cheat={o['cheat']} rejected={o['rejected']} income={o['income']}")
            for nf in (AR, MU):
                print(f"    {nf}: gold {o[nf]['gold']} mercs {[(m['index'], (m['hired_by'] or {}).get('name'), m['months']) for m in o[nf]['mercs']]}"
                      f" cmdrs {o[nf]['merc_commanders']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
