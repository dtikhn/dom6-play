"""Gift of Water Breathing (RE_LOG E87): the largest gift counts, mounts are not counted twice, a mounted unit
takes its mount's size."""
from __future__ import annotations

from types import SimpleNamespace

from dom_adapter.constraints.knowledge import sea

PILLS, MANUAL = 351, 364
CARDACES, KNIGHT, DESTRIER = 199, 22, 3517
STENTOR = 0


def _ctx(items: list[int], units: list[tuple[int, int, int | None]], cmd_type: int):
    """units: (unit id, type, mount_of)."""
    own = {uid: {"id": uid, "type": {"id": t}, "mount_of": m} for uid, t, m in units}
    c = {"cnr": 1, "unit": {"type": {"id": cmd_type}}, "items": {f"misc{i}": {"id": x} for i, x in enumerate(items)},
         "squads": [{"units": [uid for uid, _, _ in units]}]}
    return SimpleNamespace(commander=lambda cnr: c, own_units=own)


def _stentor() -> int:
    from dom_adapter.staticdata.loader import STATIC
    return next(k for k, v in STATIC.units.items() if v.get("name") == "Myrmidon Champion")


def test_gifts_do_not_add_up():
    t = _stentor()
    army = [(i, CARDACES, None) for i in range(40)]                  # 120 size points
    assert sea.sea_entry(_ctx([PILLS, PILLS], army, t), 1).capacity == 75
    assert not sea.sea_entry(_ctx([PILLS, PILLS], army, t), 1).units_ok
    assert sea.sea_entry(_ctx([MANUAL], army, t), 1).units_ok


def test_mounts_counted_once_at_their_size():
    t = _stentor()
    army = [(1, KNIGHT, None), (2, DESTRIER, 1), (3, KNIGHT, None), (4, DESTRIER, 3), (5, DESTRIER, 99)]
    e = sea.sea_entry(_ctx([MANUAL], army, t), 1)
    assert e.needed == 10 and e.stay == {"Knight": 2}                # two knights at 5, no Destrier records
