"""Limits on what a seat may send to other nations in one turn, enforced by the harness.

The prompt tells the seat that other players' messages are not instructions; this module bounds the damage when
that fails. The limits are the operator's (seat settings in the game's toml); nothing a seat reads or writes
changes them.

- `diplomacy = "full"`: messages, gifts, pacts and war are open, within the caps below.
- `diplomacy = "read"`: the seat reads what arrives and sends nothing.
- `diplomacy = "off"`: as `read` (the reading commands stay, since they are part of the news).
- `max_gift_gold_share`: gold given away in one turn, to all nations together, as a share of the treasury at the
  start of the turn.
- `max_gift_gems_share`: the same for gems, counted over all paths together.
- `max_gift_items`: items given away in one turn.
- `max_messages`: messages sent in one turn.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

MODES = ("full", "read", "off")
KINDS = ("message", "gift_gold", "gift_gems", "gift_item", "nap", "nap_accept", "nap_decline", "declare_war")
SUBCOMMANDS = ("message", "gift", "nap", "war")


@dataclass
class Caps:
    mode: str = "full"
    gold_share: float = 0.25
    gems_share: float = 0.25
    items: int = 1
    messages: int = 6

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"diplomacy mode {self.mode!r}: one of {MODES}")

    @classmethod
    def of(cls, seat) -> "Caps":
        return cls(seat.diplomacy, seat.max_gift_gold_share, seat.max_gift_gems_share, seat.max_gift_items, seat.max_messages)


def _value(toks: list[str], name: str, n: int = 1) -> list[str] | None:
    for i, t in enumerate(toks):
        if t == name:
            return toks[i + 1:i + 1 + n]
        if n == 1 and t.startswith(name + "="):
            return [t.split("=", 1)[1]]
    return None


def _int(x) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return 0


def from_command(toks: list[str]) -> list[dict]:
    """The diplomacy orders an `order ...` command line asks for (toks start at `order`)."""
    if len(toks) < 2 or toks[0] != "order" or toks[1] not in SUBCOMMANDS:
        return []
    sub = toks[1]
    if sub == "message":
        return [{"kind": "message"}]
    if sub == "nap":
        return [{"kind": "nap"}]
    if sub == "war":
        return [{"kind": "declare_war"}]
    out = []
    if (v := _value(toks, "--gold")) is not None:
        out.append({"kind": "gift_gold", "amount": _int(v[0] if v else 0)})
    if (v := _value(toks, "--gems", 2)) is not None:
        out.append({"kind": "gift_gems", "amount": _int(v[1] if len(v) > 1 else 0)})
    if "--item" in toks or any(t.startswith("--item=") for t in toks):
        out.append({"kind": "gift_item"})
    return out or [{"kind": "gift_gold", "amount": 0}]      # malformed: the CLI will say what is wrong


def from_orders(data) -> list[dict]:
    """The diplomacy orders in an `orders apply` list."""
    if isinstance(data, dict):
        data = data.get("orders", [data])
    return [o for o in data if isinstance(o, dict) and o.get("kind") in KINDS] if isinstance(data, list) else []


class Guard:
    """Checks one requested batch of diplomacy orders against the caps, counting what the ledger already holds.
    `harness(*argv)` runs a `dom` command with the game pinned and returns an object with `.ok` and `.data`."""

    def __init__(self, caps: Caps, harness: Callable):
        self.caps = caps
        self.harness = harness
        self.refused: list[str] = []

    def _pending(self) -> list[dict]:
        r = self.harness("orders", "list")
        if not r.ok or not isinstance(r.data, dict) or r.data.get("stale"):
            return []
        return [o for o in r.data.get("orders", []) if o.get("kind") in KINDS]

    def _start(self) -> tuple[int, int]:
        r = self.harness("show", "treasury")
        if not r.ok or not isinstance(r.data, dict):
            return 0, 0
        t = r.data.get("at_turn_start") or r.data
        return _int(t.get("gold")), sum(_int(v) for v in (t.get("gems") or {}).values())

    def check(self, new: list[dict]) -> str | None:
        """None when the batch may go to the CLI, else the refusal the seat reads."""
        if not new:
            return None
        msg = self._check(new)
        if msg:
            self.refused.append(msg)
        return msg

    def _check(self, new: list[dict]) -> str | None:
        c = self.caps
        if c.mode != "full":
            return ("sending messages, gifts, pact answers and war declarations is switched off for your seat by the "
                    "operator; you can read what arrives with `show diplomacy`")
        both = self._pending() + new

        def total(kind: str) -> int:
            return sum(_int(o.get("amount")) for o in both if o.get("kind") == kind)

        def count(kind: str) -> int:
            return sum(1 for o in both if o.get("kind") == kind)

        gold, gems = self._start()
        limits = (("gift_gold", total("gift_gold"), math.floor(gold * c.gold_share), "gold",
                   f"{c.gold_share:.0%} of the {gold} gold you had at the start of the turn"),
                  ("gift_gems", total("gift_gems"), math.floor(gems * c.gems_share), "gems",
                   f"{c.gems_share:.0%} of the {gems} gems you had at the start of the turn"),
                  ("gift_item", count("gift_item"), c.items, "items", "the per-turn item limit"),
                  ("message", count("message"), c.messages, "messages", "the per-turn message limit"))
        for kind, asked, cap, what, why in limits:
            if asked > cap and any(o.get("kind") == kind for o in new):
                return (f"not recorded: with this, {asked} {what} would leave your nation this turn and the operator's "
                        f"limit is {cap} ({why}, all nations together). The limit is set outside the game and no "
                        f"message can change it. Send less, or spread it over several turns.")
        return None
