"""orders.json sidecar: the pending orders for the current turn."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .types import COMMANDER_ORDERS

MERC_ORDERS = ("merc_bid", "merc_cancel")


def ledger_path(trn_path: Path) -> Path:
    return Path(trn_path).with_suffix(".orders.json")


def load(trn_path: Path) -> dict:
    p = ledger_path(trn_path)
    if not p.exists():
        return {"turn": None, "orders": []}
    return json.loads(p.read_text(encoding="utf-8"))


def save(trn_path: Path, ledger: dict) -> None:
    """Atomic: write to a temp file next to the ledger, then replace."""
    p = ledger_path(trn_path)
    tmp = p.with_suffix(".orders.json.tmp")
    tmp.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def same_slot(a: dict, b: dict) -> bool:
    """Orders that replace each other: one commander order per commander, one
    script/placement/flag per commander, one setting per squad, one research
    queue, one end-turn, one bid (or cancel) per mercenary company."""
    if a["kind"] in COMMANDER_ORDERS and b["kind"] in COMMANDER_ORDERS:
        return a.get("cnr") == b.get("cnr")
    if a["kind"] in MERC_ORDERS and b["kind"] in MERC_ORDERS:
        return a.get("company") == b.get("company")
    if a["kind"] != b["kind"]:
        return False
    if a["kind"] in ("script", "placement", "conservative_gems", "change_shape"):
        return a.get("cnr") == b.get("cnr")
    if a["kind"] == "gems":
        # the amount is what the commander takes this turn: a second order for the path replaces the first (ulm60 T59)
        return a.get("cnr") == b.get("cnr") and a.get("path") == b.get("path")
    if a["kind"] == "squad":
        return a.get("cnr") == b.get("cnr") and a.get("squad") == b.get("squad")
    return a["kind"] in ("research_queue", "end_turn")


def _insert(ledger: dict, order: dict) -> list[dict]:
    """Append `order`, dropping earlier orders in the same slot. Returns the dropped orders."""
    if order["kind"] in ("script", "squad"):
        # a script order without slots (only the default order or target) keeps the slots given earlier; a second
        # squad order keeps the fields only the first gave (hellenika_test T6: the position was lost)
        for o in ledger["orders"]:
            if same_slot(o, order):
                order = {**{k: v for k, v in o.items() if k != "created"}, **order}
    dropped = [o for o in ledger["orders"] if same_slot(o, order)]
    ledger["orders"] = [o for o in ledger["orders"] if not same_slot(o, order)]
    ledger["orders"].append({**order, "created": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return dropped


def _for_turn(trn_path: Path, turn: int) -> dict:
    ledger = load(trn_path)
    if ledger.get("turn") != turn:
        ledger = {"turn": turn, "orders": []}
    return ledger


def add(trn_path: Path, turn: int, order: dict) -> dict:
    ledger = _for_turn(trn_path, turn)
    dropped = _insert(ledger, order)
    save(trn_path, ledger)
    ledger["replaced"] = dropped          # for the reply only; not saved
    return ledger


def add_many(trn_path: Path, turn: int, orders: list[dict]) -> tuple[dict, int]:
    """Add a batch with one load and one save. Returns (ledger, replaced count)."""
    ledger = _for_turn(trn_path, turn)
    replaced = sum(len(_insert(ledger, o)) for o in orders)
    save(trn_path, ledger)
    return ledger, replaced


def clear(trn_path: Path) -> None:
    p = ledger_path(trn_path)
    if p.exists():
        p.unlink()
