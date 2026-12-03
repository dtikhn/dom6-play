"""E32 oracle probe: assassinate (48), auto search (85) and hide (74), none of them captured from the GUI.

  assassin   van3 turn 16 (corpus/snaps/van3/t16_end; MA Ind's hero The Lost One, a Star Child with the assassin
             perk, stealth 55, in own province 47). Month 1: sneak into an independent neighbour (56 or 46).
             Month 2: order 48 there, and 48 for a commander without the perk in an own province.
             Run per target province: `assassin56`, `assassin46`.
  search     ea_diff_game turn 23 (t23_08_live_all), fresh files, two months. Arcoscephale: Kleophon (Mystic W2S1,
             own fort province 31, order 0) gets 85 with parameter = its province; Plakos (Mystic, 39) gets 85 with
             parameter 0; Elohar (no magic) gets 85. The pretender already carries 85 from the host.
  hide       same game: Gyas the Scout (own province 31) gets 74; Kaspar (not stealthy) gets 74.

    DOM6_EXE=<private copy>/Dominions6.exe .venv/Scripts/python.exe tools/oracle/exp_e32.py [variant ...]

Result in tests/fixtures/oracle/raw/e32_assassin_search_hide.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.oracle.experiment import Experiment  # noqa: E402
from dom_adapter.orders.apply import apply_orders  # noqa: E402

RAW = ROOT / "tests/fixtures/oracle/raw/e32_assassin_search_hide.json"
VAN3 = ROOT / "corpus/snaps/van3/t16_end"
EA = ROOT / "corpus/snaps/ea_diff_game/t23_08_live_all"
IND, PYT = "mid_ind", "mid_pythium"
AR, MU = "early_arcoscephale", "early_muspelheim"
LOST_ONE = 139
KLEOPHON, PLAKOS, ELOHAR, GYAS, KASPAR, GORGONA, SULPICIUS = 25, 124, 33, 42, 46, 121, 51
KEYWORDS = ("assassin", "murder", "killed", "slain", "search", "site", "found", "discover", "hid", "sneak", "invalid",
            "illegal", "cheat", "cd key", "lost one")


def raw_order(exp: Experiment, nf: str, cnr: int, code: int, parameter: int = 0) -> None:
    """Write an order code no CLI kind covers straight into the commander record."""
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    from dom_adapter.model.game import GameState
    p = exp.gdir / f"{nf}.2h"
    od = GameState(doc=parse_document(p.read_bytes(), parse_body), path=p)
    c = od.commander_record(cnr)
    c.child("order").value = code
    for name, v in zip(("parameter", "param2", "param3", "param4", "param5"), (parameter, 0, 0, 0, 0)):
        c.child(name).value = v
    p.write_bytes(od.doc.serialize(recompute_checksum=True))


def look(exp: Experiment, nf: str, cnrs: list[int]) -> dict:
    gs = exp.state(nf)
    cs = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    provs = {p["id"]: p for p in gs.provinces()}
    out = {"turn": gs.turn, "commanders": {}}
    for c in cnrs:
        x = cs.get(c)
        if x is None or not x["unit"]:
            out["commanders"][c] = None
            continue
        loc = x["unit"]["location"]
        p = provs.get(loc) or {}
        out["commanders"][c] = {"name": x["name"], "type": x["unit"]["type"]["name"], "province": loc,
                                "owner": (p.get("owner") or {}).get("id"), "hp": x["unit"]["hp"],
                                "order": [x["order"]["code"], x["order"]["parameter"]], "searched": p.get("searched")}
    out["battles"] = [{"kind": b["kind"], "province": b["province"].get("id"),
                       "attacker": ((b["attacker"] or {}).get("nation") or {}).get("name"),
                       "defender": ((b["defender"] or {}).get("nation") or {}).get("name")} for b in gs.battles(setup=False)]
    out["messages"] = [m["text"] for m in gs.messages() if any(k in (m.get("text") or "").lower() for k in KEYWORDS)]
    return out


def host(exp: Experiment, nations: list[str], cnrs: dict[str, list[int]]) -> dict:
    for nf in nations:
        exp.end_turn(nf)
    res = exp.run(timeout=900)
    out = {"hosted": res.host.hosted, "turn_after": res.host.turn_after, "rejected": res.host.rejected_orders,
           "cheat": res.host.cheat_warnings, "cd_key": [ln for ln in res.host.log.splitlines() if "CD key" in ln],
           "log": [ln for ln in res.host.log.splitlines() if any(k in ln.lower() for k in ("invalid", "illegal", "assass"))][:40]}
    for nf in nations:
        out[nf] = look(exp, nf, cnrs.get(nf, []))
    return out


def run_assassin(target: int) -> dict:
    exp = Experiment(f"e32_assassin{target}", base=VAN3, scratch_root=ROOT / f"corpus/scratch_save/_e32_assassin{target}",
                     nations=[IND, PYT])
    exp.setup()
    gs = exp.state(IND)
    own = {p["id"] for p in gs.provinces() if p["owner"]["id"] == gs.nation}
    plain = next(c["cnr"] for c in gs.commanders(own_only=True) if c["unit"] and c["unit"]["location"] in own
                 and c["cnr"] != LOST_ONE and not c["magic"])
    track = {IND: [LOST_ONE, plain]}
    rec: dict = {"target": target, "plain": plain, "before": look(exp, IND, track[IND])}
    h2 = exp.gdir / f"{IND}.2h"
    # its 30 Lobo Guards are not stealthy: with them the host rejects the sneak (first run), so they stay behind
    troops = [u for c in gs.commanders(own_only=True) if c["cnr"] == LOST_ONE for sq in c["squads"] for u in sq["units"]]
    new, _, _ = apply_orders(h2.read_bytes(), [{"kind": "garrison", "units": troops},
                                               {"kind": "sneak", "cnr": LOST_ONE, "province": target}], gs)
    h2.write_bytes(new)
    rec["month1"] = host(exp, [IND, PYT], track)
    for nf in (IND, PYT):
        exp.synthesize(nf)
    c = rec["month1"][IND]["commanders"].get(LOST_ONE)
    rec["arrived"] = bool(c and c["province"] == target)
    if c:                                   # wherever it stands: the order is given
        raw_order(exp, IND, LOST_ONE, 48)
    raw_order(exp, IND, plain, 48)
    rec["month2"] = host(exp, [IND, PYT], track)
    return rec


def run_ea(name: str) -> dict:
    exp = Experiment(f"e32_{name}", base=EA, scratch_root=ROOT / f"corpus/scratch_save/_e32_{name}", nations=[AR, MU])
    exp.setup()
    for nf in (AR, MU):
        exp.synthesize(nf)
    gs = exp.state(AR)
    loc = {c["cnr"]: c["unit"]["location"] for c in gs.commanders(own_only=True) if c["unit"]}
    if name == "search":
        track = {AR: [KLEOPHON, PLAKOS, ELOHAR, GORGONA]}
        raw_order(exp, AR, KLEOPHON, 85, loc[KLEOPHON])
        raw_order(exp, AR, PLAKOS, 85, 0)
        raw_order(exp, AR, ELOHAR, 85, loc[ELOHAR])
    else:
        track = {AR: [GYAS, KASPAR, SULPICIUS]}
        raw_order(exp, AR, GYAS, 74)
        raw_order(exp, AR, KASPAR, 74)
    rec: dict = {"before": look(exp, AR, track[AR])}
    rec["month1"] = host(exp, [AR, MU], track)
    for nf in (AR, MU):
        exp.synthesize(nf)
    rec["month2"] = host(exp, [AR, MU], track)
    return rec


def main() -> int:
    names = sys.argv[1:] or ["assassin56", "assassin46", "search", "hide"]
    out = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    for name in names:
        print(f"== {name}", flush=True)
        r = run_assassin(int(name[8:])) if name.startswith("assassin") else run_ea(name)
        out[name] = r
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(json.dumps(out, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        nf = IND if name.startswith("assassin") else AR
        print("  before", r["before"]["commanders"])
        for m in ("month1", "month2"):
            a = r[m]
            print(f"  {m}: hosted={a['hosted']} turn={a['turn_after']} cd_key={a['cd_key']} cheat={a['cheat']}")
            print(f"    rejected {[(x['who'], x['order'], x['lnr'], x['myland'], x['sneaking']) for x in a['rejected']]}")
            print(f"    commanders {a[nf]['commanders']}")
            print(f"    battles {a[nf]['battles']}")
            for t in a[nf]["messages"]:
                print("    msg:", t.replace("\n", " / ")[:320])
    return 0


if __name__ == "__main__":
    sys.exit(main())
