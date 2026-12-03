"""Scale names as the game shows them: a pole name and a level, never a sign.

The six scale bytes (province, pretender design, magic site) all store the second pole as positive: Turmoil,
Sloth, Cold, Death, Misfortune, Drain. Evidence: MagicSites.csv names its columns that way (Throne of Law
turmoil -1 = Order); cold and drain are host-confirmed (RE_LOG E20, E27); ai40 Ulm's design reads as a legal
build only this way (Order 2, Productivity 3, Cold 1, Growth 2, Misfortune 2, Drain 2)."""
from __future__ import annotations

# (pole when the stored value is negative, pole when it is positive), in file order
POLES = (("Order", "Turmoil"), ("Productivity", "Sloth"), ("Heat", "Cold"), ("Growth", "Death"),
         ("Luck", "Misfortune"), ("Magic", "Drain"))
# the keys of the internal numeric dict (model.game.SCALES) and the MagicSites columns, by index
_INDEX = {"order": 0, "prod": 1, "cold": 2, "growth": 3, "luck": 4, "drain": 5,
          "turmoil": 0, "sloth": 1, "death": 3, "misfortune": 4}


def scale_label(key: int | str, stored: int | None) -> str:
    """`Productivity 3` for stored -3, `Sloth 3` for +3, `Productivity 0` for neutral."""
    first, second = POLES[key if isinstance(key, int) else _INDEX[key]]
    v = stored or 0
    return f"{second if v > 0 else first} {abs(v)}"


def scales_text(scales: dict | None, *, skip_neutral: bool = False) -> str | None:
    """The numeric dict as one line in the game's order: `Order 2, Productivity 3, Cold 1, Growth 2, Luck 0, Drain 2`."""
    if not scales:
        return None
    items = sorted(scales.items(), key=lambda kv: _INDEX[kv[0]])
    return ", ".join(scale_label(k, v) for k, v in items if not (skip_neutral and not v))
