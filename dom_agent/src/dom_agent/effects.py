"""Did last turn's orders do anything? The host lists the orders it rejected, but an order can also be accepted and
change nothing (ulm60 T69: a transfer to a feeble-minded pretender; the report said "executed every order").

The check compares last turn's ledger with the turn file before it and the turn file the host made from it, for the
cases that are cheap and unambiguous:
- move / sneak: the commander is still where it stood (and was sent elsewhere); the line says it fought only when the
  battle's setup lists it, else it names the likely causes (a pact with the province's owner, a sea the army may
  not enter, a sneak, or unknown: foxgame T36, Ulm T91, Marignon T87 blamed a battle the army was never in); or it
  reached a stop short of the destination and is no longer on a move order;
- a march given in an earlier turn and still under way when last turn began (it is not in last turn's ledger) that
  ended short of its destination (foxgame Marignon T82: #39 and #524 stood on defend; "each took effect");
- ritual summons with no target province (a remote summon goes elsewhere): no new unit of the summoned type (Ulm T59,
  T60: Sea Lions from a land lab, gems taken, nothing came);
- transfer: unit by unit, against the last transfer that named the unit (a chain 208 -> 229 -> 49 is judged at 49;
  asph1 T26, T34: "each took effect" while 4 of 45 units stood unled);
- monthly rituals: a commander that was on a monthly cast after last turn's orders and is not now;
- forge: no more of that item than before, in the lab and on commanders together;
- equip: the commander does not carry the item;
- claim_throne: the throne in the claimer's province is not claimed by us.
A dead or vanished commander is left out (the brief lists the dead). A commander is the same in both files only when
its number and its type (or name) agree: the game gives a dead commander's number to a new one (foxgame Marignon
T88: "#488 fought at 34, 134" named a dead Friar by its number, now an Adventurer's). Other rituals, recruits and the
rest are not checked: their effects are not one field (the host report covers dropped recruits).
"""
from __future__ import annotations

import json
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .domtool import run_dom

CHECKED = ("move", "sneak", "transfer", "forge", "equip", "claim_throne", "cast_ritual", "cast")
MARCH = ("move", "sneak")
NO_SUMMON_TEXT = ("no new units arrived (the ritual may have been cast in the wrong place: some rituals work only "
                  "underwater or only on land)")


@dataclass
class TurnState:
    prov: dict[int, int] = field(default_factory=dict)          # cnr -> province (alive commanders on the map)
    unit_holder: dict[int, int | None] = field(default_factory=dict)   # unit id -> cnr (None: in no squad)
    carried: dict[int, set[int]] = field(default_factory=dict)  # cnr -> item ids carried
    item_count: dict[int, int] = field(default_factory=dict)    # item id -> how many we own (lab + carried)
    item_name: dict[int, str] = field(default_factory=dict)
    claimed: dict[int, str] = field(default_factory=dict)       # throne province -> claimed_by
    unit_type: dict[int, str] = field(default_factory=dict)     # unit id -> type name
    unit_type_id: dict[int, int] = field(default_factory=dict)  # unit id -> type id
    order: dict[int, str] = field(default_factory=dict)         # cnr -> order as `show commanders` prints it
    battles: set[int] = field(default_factory=set)              # provinces with a battle this turn
    ctype: dict[int, str] = field(default_factory=dict)         # cnr -> commander type name
    cname: dict[int, str] = field(default_factory=dict)         # cnr -> commander name
    # province -> {cnr: type} of our commanders the battle's setup lists there; a province with a battle and no
    # entry here has no setup in the file (who fought is not known)
    fighters: dict[int, dict[int, str]] = field(default_factory=dict)
    owner: dict[int, int] = field(default_factory=dict)         # province -> owner nation id (visible provinces)
    owner_name: dict[int, str] = field(default_factory=dict)
    sea: set[int] = field(default_factory=set)                  # sea provinces
    pacts: set[int] = field(default_factory=set)                # nations we have a pact with (-99 < code < 0)
    diplomacy: str = ""                                         # the game's setting: binding / non-binding / none


def same_commander(before: TurnState, after: TurnState, cnr: int) -> bool:
    """On the map in both files and the same commander: its type or its name agree (a type changes with a shape
    change, a name with a renaming; a reused number changes both)."""
    if cnr not in before.prov or cnr not in after.prov:
        return False
    bt, at = before.ctype.get(cnr), after.ctype.get(cnr)
    bn, an = before.cname.get(cnr), after.cname.get(cnr)
    if not (bt or at or bn or an):
        return True          # nothing to compare (a state built without types)
    return bool(bt and bt == at) or bool(bn and bn == an)


def _ids(ranges: str) -> list[int]:
    out: list[int] = []
    for part in str(ranges or "").split(","):
        part = part.strip()
        if not part:
            continue
        a, _, b = part.partition("-")
        out.extend(range(int(a), int(b or a) + 1))
    return out


def _rows(env: dict) -> list[dict]:
    d = env.get("data") or {}
    cols = d.get("columns") or []
    return [dict(zip(cols, r)) for r in d.get("rows") or []]


def _show(trn: Path, save_dir: Path, *args: str) -> dict:
    code, out, err, _ = run_dom(["show", "--trn", str(trn), *args], save_dir)
    try:
        env = json.loads(out.strip().splitlines()[-1])
    except (IndexError, ValueError):
        raise RuntimeError(f"dom show {' '.join(args)} failed: {(err or out)[-300:]}") from None
    if not env.get("ok"):
        raise RuntimeError(f"dom show {' '.join(args)}: {env.get('error')}")
    return env


def read_state(trn: Path, save_dir: Path) -> TurnState:
    """The state the checks need, from a turn file alone. The file is read from a copy in a folder of its own, so
    that no orders ledger next to it is applied."""
    st = TurnState()
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / trn.name
        shutil.copy(trn, t)
        for r in _rows(_show(t, save_dir, "commanders", "--limit", "5000")):
            if isinstance(r.get("prov"), int) and r["prov"] >= 0:
                st.prov[r["cnr"]] = r["prov"]
                st.order[r["cnr"]] = str(r.get("order") or "")
                st.ctype[r["cnr"]] = str(r.get("type") or "")
                st.cname[r["cnr"]] = str(r.get("name") or "")
        for r in _rows(_show(t, save_dir, "units", "--ids", "--limit", "5000")):
            for uid in _ids(r.get("ids")):
                st.unit_holder[uid] = r.get("cnr")
                st.unit_type[uid] = str(r.get("type") or "")
                if isinstance(r.get("type_id"), int):
                    st.unit_type_id[uid] = r["type_id"]
        try:
            for r in _rows(_show(t, save_dir, "battles", "--no-setup")):
                head = str(r.get("where") or "").split(" ")[0]
                if head.lstrip("-").isdigit():
                    st.battles.add(int(head))
        except RuntimeError:
            pass   # a turn file whose battles cannot be read
        items = _show(t, save_dir, "items").get("data") or {}
        for it in items.get("lab") or []:
            st.item_count[it["id"]] = st.item_count.get(it["id"], 0) + 1
            st.item_name[it["id"]] = it.get("name", "")
        for it in items.get("carried") or []:
            st.item_count[it["id"]] = st.item_count.get(it["id"], 0) + 1
            st.item_name[it["id"]] = it.get("name", "")
            st.carried.setdefault(it["cnr"], set()).add(it["id"])
        try:
            for r in _rows(_show(t, save_dir, "thrones")):
                st.claimed[r["prov"]] = r.get("claimed_by") or ""
        except RuntimeError:
            pass   # an older CLI or a game without thrones
        _read_game(t, st)
    return st


def _read_game(trn: Path, st: TurnState) -> None:
    """What the CLI's tables do not carry, from dom_adapter's model: who fought in each battle (the replay setup),
    the provinces' owners and seas, the pacts. Best effort: without it the checks say less, never something wrong."""
    try:
        from dom_adapter.model.game import load_game
        gs = load_game(trn)
    except Exception:  # noqa: BLE001
        return
    me = gs.nation
    try:
        st.diplomacy = str(gs.game_info().get("diplomacy") or "")
    except Exception:  # noqa: BLE001
        pass
    try:
        for p in gs.provinces():
            pid, own = p.get("id"), (p.get("owner") or {})
            if own.get("id") is not None:
                st.owner[pid] = own["id"]
                st.owner_name[pid] = own.get("name") or f"nation {own['id']}"
            if any(str(n).lower().endswith("sea") for n in p.get("terrain") or []):
                st.sea.add(pid)
    except Exception:  # noqa: BLE001
        pass
    try:
        rel = gs.relations()
        for r in rel.get("own") or []:
            code = r.get("code")
            if isinstance(code, int) and -99 < code < 0:
                st.pacts.add((r.get("nation") or {}).get("id"))
    except Exception:  # noqa: BLE001
        pass
    try:
        for b in gs.battles(setup=True):
            setup = b.get("setup")
            pid = (b.get("province") or {}).get("id")
            if not setup or pid is None:
                continue
            ours = st.fighters.setdefault(pid, {})
            for side in ("attacker", "defender"):
                if ((b.get(side) or {}).get("nation") or {}).get("id") != me:
                    continue
                for c in (setup.get(side) or {}).get("commanders") or []:
                    if isinstance(c.get("cnr"), int):
                        ours[c["cnr"]] = str((c.get("unit") or {}).get("name") or "")
    except Exception:  # noqa: BLE001
        pass


def _fought_where(cnr: int, st: TurnState) -> list[int]:
    """Provinces whose battle setup lists this commander (by number and type) on our side."""
    return sorted(p for p, who in st.fighters.items()
                  if cnr in who and (not who[cnr] or not st.ctype.get(cnr) or who[cnr] == st.ctype[cnr]))


def _not_moved_why(kind: str, cnrs: list[int], dest: int, via: int | None, before: TurnState, after: TurnState) -> str:
    """Why an army is still where it stood: the battle it fought, else the likely causes in order."""
    them = "it" if len(cnrs) == 1 else "them"
    fought = sorted({p for c in cnrs for p in _fought_where(c, after)})
    if fought:
        return (f"{'it' if len(cnrs) == 1 else 'they'} fought in {' and '.join(map(str, fought))} this turn: an army "
                "that loses or routs is sent back (`show battles`)")
    unread = [p for p in dict.fromkeys((via, dest)) if p is not None and p in after.battles and p not in after.fighters]
    causes = []
    if unread:      # a battle whose setup the file does not have: who fought there is not known
        causes.append(f"there was a battle in {' and '.join(map(str, unread))} this turn and the file does not say who "
                      "fought in it: an army that loses or routs is sent back (`show battles`)")
    if before.diplomacy not in ("non-binding", "none"):
        for p in dict.fromkeys((via, dest)):
            if p is not None and before.owner.get(p) in before.pacts:
                causes.append(f"{before.owner_name.get(p, 'its owner')} held {p} and had a pact with you: the host "
                              "drops a move into a pact partner's province (`show diplomacy`)")
    for p in dict.fromkeys((via, dest)):
        if p is not None and p in before.sea:
            causes.append(f"{p} is a sea: a move into a sea is refused whole when the army's size exceeds the "
                          "commander's largest Gift of Water Breathing")
    if kind == "sneak":
        causes.append("it was a stealth move (sneak): check that every unit in the army is stealthy")
    head = "" if unread else f"no battle this turn lists {them}; "
    if not causes:
        return (f"{head}cause unknown (the host dropped the move without a message, or the commander had no map move "
                "left)")
    return head + ("likely cause: " if len(causes) == 1 else "candidate causes: ") + "; or ".join(causes)


def _march_dest(order: str) -> int | None:
    """The destination of a march as `show commanders` prints it: `move>41>>49` -> 49, `move>3` -> 3."""
    tail = order.rsplit(">", 1)[-1] if ">" in order else ""
    return int(tail) if tail.strip().isdigit() else None


def _who(cnrs: list[int]) -> str:
    return f"#{cnrs[0]}" if len(cnrs) == 1 else f"{len(cnrs)} commanders ({' '.join('#' + str(c) for c in cnrs)})"


def check(orders: list[dict], before: TurnState, after: TurnState, skip_cnrs: set[int] = frozenset(),
          summons: dict | None = None) -> tuple[list[str], int]:
    """(lines about orders that left no effect, how many orders were checked). `skip_cnrs`: commanders whose orders the
    host report already lists as rejected. `summons`: spell -> {"unit": type id, "name": type name, "underwater":
    text} for the summoning spells among the orders (`summon_info`); without it rituals are not checked."""
    lines: list[str] = []
    n = 0
    forges: dict[int, int] = {}
    casts: dict[tuple, list[int]] = {}
    stuck: dict[tuple, list[int]] = {}
    halted: dict[tuple, list[int]] = {}
    reordered = {o.get("cnr") for o in orders if o.get("kind") in COMMANDER_ORDERS}
    for o in orders:
        kind, cnr = o.get("kind"), o.get("cnr")
        if kind not in CHECKED or (cnr is not None and cnr in skip_cnrs):
            continue
        if kind == "forge":
            forges[o["item"]] = forges.get(o["item"], 0) + 1
            continue
        if kind == "transfer":
            continue     # judged below, unit by unit
        if not same_commander(before, after, cnr):
            continue     # dead, not on the map at one end, or its number now names another commander
        if kind in MARCH:
            dest, start = o.get("province"), before.prov[cnr]
            if dest == start:
                continue
            n += 1
            if after.prov[cnr] == start:
                stuck.setdefault((kind, dest, start, o.get("via")), []).append(cnr)
            elif after.prov[cnr] != dest and cnr in after.order and not after.order[cnr].startswith(MARCH):
                # a march of several months that ended at a stop: the commander stands there on another order
                # (srvtest T18, T28: 18 commanders on defend in 12 on their way to 1)
                halted.setdefault((kind, dest, after.prov[cnr]), []).append(cnr)
        elif kind in ("cast_ritual", "cast"):
            info = (summons or {}).get(o.get("spell"))
            # a ritual with a target province sends what it summons there (Earth Attack, foxgame Marignon T94):
            # nothing joins our armies, so only a summon with no target is judged
            if info and o.get("province") is None:
                casts.setdefault((o.get("spell"), cnr), []).append(cnr)
        elif kind == "equip":
            n += 1
            if o.get("item") not in after.carried.get(cnr, set()):
                name = after.item_name.get(o.get("item")) or before.item_name.get(o.get("item")) or f"item {o.get('item')}"
                lines.append(f"equip of {name} on #{cnr}: #{cnr} does not carry it")
        elif kind == "claim_throne":
            prov = before.prov[cnr]
            if prov not in after.claimed:
                continue
            n += 1
            if after.claimed[prov] != "us":
                lines.append(f"claim_throne by #{cnr} in {prov}: the throne there is "
                             + (f"claimed by {after.claimed[prov]}" if after.claimed[prov] else "not claimed"))
    # marches given in an earlier turn and still under way when last turn began: not in the ledger, and they can end
    # short of the destination all the same (foxgame Marignon T82: #39 on its way 21 -> 41 -> 49 stood on defend in 21)
    for cnr, was in sorted(before.order.items()):
        if not was.startswith(MARCH) or cnr in reordered or cnr in skip_cnrs or not same_commander(before, after, cnr):
            continue
        dest = _march_dest(was)
        if dest is None or dest == before.prov[cnr]:
            continue
        n += 1
        if after.prov[cnr] != dest and not after.order.get(cnr, "").startswith(MARCH):
            halted.setdefault((was.split(">")[0] + " (given before last turn)", dest, after.prov[cnr]), []).append(cnr)
    for (kind, dest, start, via), army in stuck.items():        # one line per army, not per commander (asph1 T51: 15)
        # the commanders a battle lists apart from the rest (Marignon T87: #322 fought at 23, #678 and #407 never left)
        for cnrs in _by_fighting(army, after):
            why = _not_moved_why(kind, cnrs, dest, via, before, after)
            lines.append(f"{kind} of {_who(cnrs)} toward {dest}: {'it is' if len(cnrs) == 1 else 'they are'} still in "
                         f"{start}; {why}")
    for (kind, dest, at), cnrs in [(k, g) for k, army in halted.items() for g in _by_fighting(army, after)]:
        fought = sorted({p for c in cnrs for p in _fought_where(c, after)})
        lines.append(f"{kind} of {_who(cnrs)} toward {dest}: stopped in {at} and {'is' if len(cnrs) == 1 else 'are'} no longer "
                     f"marching (order now: {after.order.get(cnrs[0]) or 'defend'})."
                     + (f" {'It' if len(cnrs) == 1 else 'They'} fought in {' and '.join(map(str, fought))} this turn "
                        "(`show battles`)." if fought else "")
                     + " The game ends a march when the way ahead closes (a province changed owner, a river thawed) or "
                     "another order replaced it: give the order again")
    for (spell, cnr), k in casts.items():
        n += len(k)
        info = summons[spell]
        if not _new_of_type(info, before, after):
            uw = f" {info['spell']}: {info['underwater']}." if info.get("underwater") else ""
            lines.append(f"cast_ritual of {info.get('spell') or 'spell ' + str(spell)} by #{cnr}"
                         + (f" x{len(k)}" if len(k) > 1 else "")
                         + f": no new {info.get('name') or 'unit'} in your armies; {NO_SUMMON_TEXT}.{uw}")
    t_lines, t_n = _transfers(orders, after, before)
    lines += t_lines
    n += t_n
    # a commander that died took its items along, and an item forged and equipped the same turn too: the count
    # cannot tell a forge that failed from one that was lost with its bearer
    gone = {c for c in before.prov if not same_commander(before, after, c)}
    lost = {i for c in gone for i in before.carried.get(c, set())}
    lost |= {o.get("item") for o in orders if o.get("kind") == "equip" and o.get("cnr") in gone}
    for item, k in forges.items():
        if item in lost:
            continue
        n += k
        gained = after.item_count.get(item, 0) - before.item_count.get(item, 0)
        if gained < k:
            name = after.item_name.get(item) or before.item_name.get(item) or f"item {item}"
            lines.append(f"forge of {name} x{k}: {max(gained, 0)} more than before, in the lab and on commanders")
    return lines, n


def _by_fighting(cnrs: list[int], after: TurnState) -> list[list[int]]:
    """The commanders split into those a battle lists and the rest (each group in order, empty ones left out)."""
    fought = [c for c in cnrs if _fought_where(c, after)]
    rest = [c for c in cnrs if c not in fought]
    return [g for g in (fought, rest) if g]


def _new_of_type(info: dict, before: TurnState, after: TurnState) -> bool:
    """A unit or commander of the summoned type that was not in last turn's file."""
    tid, name = info.get("unit"), info.get("name") or ""
    for uid in after.unit_holder:
        if uid in before.unit_holder:
            continue
        if (tid is not None and after.unit_type_id.get(uid) == tid) or (name and after.unit_type.get(uid) == name):
            return True
    return any(name and t == name and not same_commander(before, after, c) for c, t in after.ctype.items())


def summon_info(spells, save_dir: Path | None) -> dict:
    """spell -> {"spell": name, "unit": type id, "name": type name, "underwater": text} for the spells that summon,
    from `dom static spell` (the game's data)."""
    out = {}
    for sp in dict.fromkeys(spells):
        if sp is None:
            continue
        try:
            code, stdout, _, _ = run_dom(["static", "spell", str(sp)], save_dir)
            data = (json.loads(stdout.strip().splitlines()[-1]).get("data") or {}) if code == 0 else {}
        except (IndexError, ValueError):
            continue
        s = (data.get("effect") or {}).get("summons") if isinstance(data, dict) else None
        if isinstance(s, dict) and (s.get("unit") is not None or s.get("name")) and "remote" not in str(s.get("how") or ""):
            out[sp] = {"spell": data.get("name") or f"spell {sp}", "unit": s.get("unit"), "name": s.get("name") or "",
                       "underwater": data.get("underwater") or ""}
    return out


def _transfers(orders: list[dict], after: TurnState, before: TurnState | None = None) -> tuple[list[str], int]:
    """Each unit is judged against the last order that named it: a later transfer or garrison of the same unit
    replaces an earlier one. One line per receiving commander that did not get all of its units. With `before`, a
    receiver whose number now names another commander is left out (it died)."""
    last: dict[int, int | None] = {}
    for o in orders:
        if o.get("kind") == "transfer":
            for u in o.get("units") or []:
                last[u] = o.get("to")
        elif o.get("kind") == "garrison":
            for u in o.get("units") or []:
                last[u] = None
    want: dict[int, list[int]] = {}
    for u, to in last.items():
        if to is None or u not in after.unit_holder or to not in after.prov:     # dead units and receivers are left out
            continue
        if before is not None and to in before.prov and not same_commander(before, after, to):
            continue
        want.setdefault(to, []).append(u)
    lines = []
    for to, units in sorted(want.items()):
        missing = [u for u in units if after.unit_holder.get(u) != to]
        if not missing:
            continue
        kinds: dict[str, int] = {}
        for u in missing:
            k = after.unit_type.get(u) or "unit"
            kinds[k] = kinds.get(k, 0) + 1
        where = sorted({f"#{after.unit_holder[u]}" if after.unit_holder[u] else "no squad" for u in missing})
        what = ", ".join(f"{c} x {k}" for k, c in sorted(kinds.items(), key=lambda x: -x[1]))
        fought = sorted(_fought(orders, to, after))
        # units that rout in a battle flee unled, back to where they came from (hellenika_test T5-T13: 6 units in 4
        # transfers to a commander that moved into a battle the same turn; the rest of each squad went on)
        rout = (f". #{to} fought at {', '.join(map(str, fought))}: units that rout in a battle flee without their "
                "commander and stand unled where they fled to (`show battle <province>`); give them to a commander "
                "again") if fought and "no squad" in where else ""
        if len(missing) == len(units):
            lines.append(f"transfer of {len(units)} unit(s) to #{to}: none is under #{to}; they are with {', '.join(where)}"
                         + rout)
        else:
            lines.append(f"transfer of {len(units)} unit(s) to #{to}: {len(missing)} did not arrive ({what}); they are "
                         f"with {', '.join(where)}" + rout)
    return lines, len(want)


def _fought(orders: list[dict], cnr: int, after: TurnState) -> set[int]:
    """Provinces with a battle this turn in which the commander fought: the battle's setup lists it. Without a setup
    (an older file), the provinces with a battle where it went or stands."""
    if after.fighters:
        return set(_fought_where(cnr, after))
    out = {p for o in orders if o.get("cnr") == cnr and o.get("kind") in MARCH
           for p in (o.get("province"), o.get("via")) if p in after.battles}
    if after.prov.get(cnr) in after.battles:
        out.add(after.prov[cnr])
    return out


COMMANDER_ORDERS = frozenset({
    "move", "sneak", "defend", "patrol", "research", "cast_ritual", "forge", "search_sites", "auto_search", "build_fort",
    "build_temple", "build_lab", "preach", "hide", "claim_throne", "break_siege", "storm_castle", "empower",
    "blood_hunt", "call_god", "change_shape"})


def monthly_ended(orders: list[dict], before: TurnState, after: TurnState) -> list[str]:
    """Commanders that were on a monthly ritual once last turn's orders were given and stand on something else now.
    The game ends a monthly cast without a message when the gem pool cannot pay the next one (asph1 T26-T29, T42,
    T49, T50: about 15 caster-months lost before the seat worked out why)."""
    on = {c for c, o in before.order.items() if o.startswith("monthly")}
    for o in orders:
        cnr = o.get("cnr")
        if o.get("kind") == "monthly_ritual":
            on.add(cnr)
        elif o.get("kind") in COMMANDER_ORDERS:
            on.discard(cnr)
    return [f"#{cnr}: its monthly ritual has ended, it stands on `{after.order.get(cnr) or 'defend'}`"
            for cnr in sorted(c for c in on if same_commander(before, after, c)
                              and not after.order.get(c, "").startswith("monthly"))]


def effects_report(prev_run_dir: Path, now_trn: Path, nation_file: str, save_dir: Path,
                   skip_cnrs: set[int] = frozenset()) -> str:
    """The turn message's block, or "" when last turn left nothing to compare (no archive, nothing checkable)."""
    led_p, before_trn = prev_run_dir / "orders.json", prev_run_dir / "before" / f"{nation_file}.trn"
    if not (led_p.exists() and before_trn.exists() and now_trn.exists()):
        return ""
    try:
        orders = json.loads(led_p.read_text(encoding="utf-8")).get("orders") or []
    except (OSError, ValueError):
        return ""
    before, after = read_state(before_trn, save_dir), read_state(now_trn, save_dir)
    ended = monthly_ended(orders, before, after)
    monthly = ("" if not ended else
               "Monthly rituals that stopped without a message (the gem pool your orders left could not pay the next "
               "cast, which is taken at hosting before the month's gem income; order them again and leave the gems):\n"
               + "\n".join(f"- {line}" for line in ended))
    try:
        summons = summon_info([o.get("spell") for o in orders if o.get("kind") in ("cast_ritual", "cast")], save_dir)
    except Exception:  # noqa: BLE001 - without the spell data the rituals are not checked
        summons = {}
    lines, n = check(orders, before, after, skip_cnrs, summons=summons)
    if not n:
        return monthly
    head = (f"The harness compared {n} of your orders of last turn (moves, and marches given earlier and still under "
            "way, transfers unit by unit, forges, equips, throne claims, summoning rituals) with this turn's file.")
    if not lines:
        out = head + " Each of them shows its effect in the file."
    else:
        out = (head + " These left no effect that the file shows; find out why before you count on them or repeat them:\n"
               + "\n".join(f"- {line}" for line in lines))
    return out + ("\n\n" + monthly if monthly else "")
