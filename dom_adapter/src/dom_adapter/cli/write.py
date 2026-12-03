"""`dom write` (apply the ledger to the .2h) and `dom validate`."""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

from ..binio import checksum as cks
from ..binio.cursor import Reader
from ..fileformat.header import parse_header
from ..orders import ledger
from ..orders.apply import ApplyError, apply_orders
from ..orders.validate import validate_all
from .output import CliError, emit
from .show import _state, _trn_path


def _h2_path(trn: Path, out: str | None) -> Path:
    return Path(out) if out else trn.with_suffix(".2h")


def _check_pair(gs, h2: bytes) -> None:
    h = parse_header(Reader(h2))
    if h.get("file_type") != 0:
        raise CliError("NOT_A_2H", "the target file is not an order file", exit_code=4)
    if h.get("turn") != gs.turn:
        raise CliError("TURN_MISMATCH", f".2h is turn {h.get('turn')} but .trn is turn {gs.turn}",
                       hint="run `dom init` (or `dom write --init`) to build a fresh .2h from the turn file", exit_code=4)
    if h.get("nation") != gs.nation:
        raise CliError("NATION_MISMATCH", f".2h nation {h.get('nation')} differs from .trn nation {gs.nation}", exit_code=4)
    th = gs.doc.header
    if h.get("turnkey") != th.get("turnkey") or h.get("gamenbr") != th.get("gamenbr"):
        raise CliError("TURNKEY_MISMATCH", f".2h turnkey/game {h.get('turnkey')}/{h.get('gamenbr')} differ from the .trn's "
                       f"{th.get('turnkey')}/{th.get('gamenbr')}: the host would discard this file",
                       hint="run `dom init --force` to rebuild it from the turn file", exit_code=4)


def _is_fresh(gs, h2p: Path) -> bool:
    if not h2p.exists():
        return False
    try:
        _check_pair(gs, h2p.read_bytes())
        return True
    except CliError:
        return False


def cmd_init(args) -> int:
    """Build a fresh .2h from the .trn (what the GUI does when you open the turn)."""
    from ..fileformat.twoh import SynthError, summary, synthesize_2h
    gs = _state(args)
    trn = _trn_path(args)
    h2p = _h2_path(trn, args.out)
    replaced = None
    if h2p.exists():
        if _is_fresh(gs, h2p) and not args.force:
            raise CliError("FRESH_2H", f"{h2p} is already the order file of turn {gs.turn}",
                           hint="pass --force to replace it (pending GUI orders in it are lost)", exit_code=3)
        try:
            old = parse_header(Reader(h2p.read_bytes()))
            replaced = {"turn": old.get("turn"), "status": old.get("status")}
        except Exception:  # noqa: BLE001 - whatever it was, it is replaced
            replaced = {"turn": None}
    try:
        new = synthesize_2h(gs.doc.serialize(recompute_checksum=False), end_turn=args.end_turn, compnbr=args.compnbr)
        new = _own_serial(new, gs, args.keep_serial, h2p, serial=args.serial)
    except SynthError as e:
        raise CliError(e.code, str(e), exit_code=4) from e
    data = {"written": str(h2p), **summary(new), "replaced": replaced, "dry_run": bool(args.dry_run)}
    if args.dry_run:
        emit("init", data, game=gs.game_info(), pretty=args.pretty)
        return 0
    if h2p.exists() and not args.no_backup:
        shutil.copy(h2p, h2p.with_suffix(".2h.bak"))
    _write_file(h2p, new)
    orig = _orig_path(h2p)
    if orig.exists():
        orig.unlink()
    led = ledger.load(trn)
    if led.get("turn") is not None and led.get("turn") != gs.turn:
        ledger.clear(trn)
        data["ledger_discarded"] = led.get("turn")
    if args.game_verify:
        from ..oracle.game_exe import verify_game
        res = verify_game(trn.parent.parent, trn.parent.name, trn.stem)
        data["game_verify"] = {"ok": res.ok, "fields": res.fields}
        if not res.ok:
            raise CliError("GAME_VERIFY_FAILED", "Dominions6.exe --verify rejected the synthesized file", exit_code=5)
    emit("init", data, game=gs.game_info(), pretty=args.pretty,
         pretty_text=f"wrote {h2p}: turn {data['turn']}, {data['own_provinces']} provinces, {data['units']} units, "
                     f"{data['commanders']} commanders\n")
    return 0


def _write_file(path: Path, data: bytes) -> None:
    """Write an order file whole or not at all: a temporary file beside it, then a rename, then a read-back. A
    reader (the game, a server upload) never sees a half-written file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    if path.read_bytes() != data:
        raise CliError("WRITE_FAILED", f"{path} does not hold what was written", exit_code=4)


def _own_serial(data: bytes, gs, keep: bool, h2p: Path | None = None, in_use: int | None = None,
                serial: int | None = None) -> bytes:
    """The installation fields of the header, so the host's CD key check passes (RE_LOG E19, E30):
    - serial: the one the nation's order files already carry (the host drops a nation's orders when it changes),
      else a per-nation serial (header.nation_serial) for a nation's first file; `in_use` is read before the old
      file is replaced;
    - compnbr: the one of another nation's order file of this turn with the same serial (one serial with two
      compnbrs is one CD key on two installations).
    --keep-serial leaves the file as built (byte identity with the GUI)."""
    if keep:
        return data
    from ..fileformat.document import parse_document
    from ..fileformat.header import install_serial, is_network_game, nation_serial, serial_in_use, shared_compnbr
    from ..fileformat.parsers import parse_body
    want = serial if serial is not None else in_use if in_use is not None else (
        serial_in_use(h2p, gs.nation) if h2p is not None else None)
    if want is None and is_network_game(gs.doc.header):
        # a server's turn file carries the server's serial, not ours: the per-nation rule below would invent one
        # the server has never seen from this installation (local games are not touched by this branch)
        want, source = install_serial(h2p.parent.parent if h2p is not None else Path("."))
        if want is None:
            raise CliError("SERIAL_UNKNOWN", "this is a network game and the installation's serial is not known "
                           f"({source}); an order file with a made-up serial may be refused by the server",
                           hint="pass --serial N or set DOM6_SERIAL to the serial of this installation (the first "
                                "header number of any order file the game itself wrote: `dom re tree <file>`), or "
                                "open the turn once in the game so that it writes the order file", exit_code=4)
    if want is None:
        want = nation_serial(gs.doc.header.get("serial"), gs.nation)
    doc = parse_document(data, parse_body)
    comp = shared_compnbr(h2p, gs.nation, want, doc.header.get("turn")) if h2p is not None else None
    if doc.header.get("serial") == want and (comp is None or doc.header.get("compnbr") == comp):
        return data
    doc.header.set("serial", want)
    if comp is not None:
        doc.header.set("compnbr", comp)
    return doc.serialize(recompute_checksum=True)


SERIAL_HELP = ("the installation's serial to put in the order file. Needed once for a network game whose order "
               "file the game itself has not written yet (the server's turn file does not carry it); also $DOM6_SERIAL")


def _orig_path(h2p: Path) -> Path:
    return h2p.with_suffix(".2h.orig")


def _base_2h(gs, h2p: Path, create: bool) -> bytes:
    """The pristine order file of this turn.

    `dom write` always rebuilds the .2h from it and applies the whole ledger,
    so writing several times in one turn applies each order once and
    `orders remove` really undoes. The first time it is the current .2h
    (copied to <nation>.2h.orig when `create`); afterwards the .orig, as long
    as it belongs to this turn and nation.
    """
    orig = _orig_path(h2p)
    if orig.exists():
        b = orig.read_bytes()
        h = parse_header(Reader(b))
        if h.get("turn") == gs.turn and h.get("nation") == gs.nation:
            return b
    b = h2p.read_bytes()
    if create:
        orig.write_bytes(b)
    return b


def _summary(before: bytes, after: bytes, path: Path, patches) -> dict:
    """What a write changed, in a few lines: orders by kind, gold and gems before and after (the full patch list,
    about 4k characters a call in ai40, is behind --patches)."""
    from collections import Counter
    out: dict = {"by_kind": dict(Counter(p.kind for p in patches))}
    try:
        t0, t1 = _state_of(before, path).treasury(), _state_of(after, path).treasury()
        out["gold"] = [t0.get("gold"), t1.get("gold")]
        gems = {k: [v, (t1.get("gems") or {}).get(k)] for k, v in (t0.get("gems") or {}).items()
                if v != (t1.get("gems") or {}).get(k)}
        if gems:
            out["gems"] = gems
    except Exception:  # noqa: BLE001 - the summary is a convenience
        pass
    out["patches"] = "summary; `dom write --patches` lists every field changed"
    return out


def _grouped(warns: list[dict]) -> list[dict]:
    """One warning per code: the first message, how many orders raised it and which (the ledger repeats every turn's
    warnings on each write)."""
    groups: dict[str, dict] = {}
    for w in warns:
        g = groups.get(w.get("code"))
        if g is None:
            g = groups[w.get("code")] = {k: v for k, v in w.items() if k != "order"} | {"count": 0, "orders": []}
        g["count"] += 1
        o = w.get("order")
        if o:
            g["orders"].append(" ".join(str(o.get(k)) for k in ("kind", "cnr", "province", "unit") if o.get(k) is not None))
    for g in groups.values():
        if g["count"] == 1:
            g.pop("count")
        if not g["orders"]:
            g.pop("orders")
    return list(groups.values())


def _state_of(h2: bytes, path: Path):
    from ..fileformat.document import parse_document
    from ..fileformat.parsers import parse_body
    from ..model.game import GameState
    return GameState(doc=parse_document(h2, parse_body), path=path)


def cmd_validate(args) -> int:
    gs = _state(args)
    trn = _trn_path(args)
    led = ledger.load(trn)
    h2p = _h2_path(trn, args.out)
    od = None
    if h2p.exists():
        try:
            od = _state_of(_base_2h(gs, h2p, create=False), h2p)
        except Exception:  # noqa: BLE001 - validate without the order file state
            od = None
    results = validate_all(led["orders"], gs, allow_unconfirmed=args.allow_unconfirmed, od=od, strict=args.strict)
    data = {"turn": gs.turn, "orders": [{"order": o, "problems": [p.as_dict() for p in ps]} for o, ps in results]}
    if h2p.exists():
        h2 = h2p.read_bytes()
        data["h2"] = {"path": str(h2p), "checksum_ok": cks.verify(h2), "turn": parse_header(Reader(h2)).get("turn"),
                      "base": str(_orig_path(h2p)) if _orig_path(h2p).exists() else None}
    if args.game_verify:
        from ..oracle.game_exe import verify_game
        res = verify_game(trn.parent.parent, trn.parent.name, trn.stem)
        data["game_verify"] = {"ok": res.ok, "fields": res.fields, "crc": res.crc_computed, "readcrc": res.crc_read}
    bad = any(p.severity == "error" for _, ps in results for p in ps)
    emit("validate", data, game=gs.game_info(), pretty=args.pretty)
    return 3 if bad else 0


def cmd_write(args) -> int:
    gs = _state(args)
    from .order import refuse_if_over
    refuse_if_over(gs)
    trn = _trn_path(args)
    led = ledger.load(trn)
    if led.get("turn") is not None and led.get("turn") != gs.turn:
        raise CliError("LEDGER_TURN", f"ledger is for turn {led.get('turn')}, trn is turn {gs.turn}",
                       hint="`dom orders clear` discards it", exit_code=3)
    h2p = _h2_path(trn, None)
    from ..fileformat.header import serial_in_use
    prior_serial = serial_in_use(h2p, gs.nation)     # before --init replaces the file
    if args.init and not _is_fresh(gs, h2p):
        from ..fileformat.twoh import SynthError, synthesize_2h
        try:
            new = synthesize_2h(gs.doc.serialize(recompute_checksum=False))
        except SynthError as e:
            raise CliError(e.code, str(e), exit_code=4) from e
        if h2p.exists() and not args.no_backup:
            shutil.copy(h2p, h2p.with_suffix(".2h.bak"))
        _write_file(h2p, new)
        if _orig_path(h2p).exists():
            _orig_path(h2p).unlink()
    if not h2p.exists():
        raise CliError("NO_2H", f"{h2p} does not exist", hint="run `dom init` or pass --init", exit_code=4)
    if args.rebase:
        _orig_path(h2p).write_bytes(h2p.read_bytes())
        ledger.clear(trn)
        emit("write", {"rebased": True, "base": str(_orig_path(h2p)), "ledger_cleared": True}, game=gs.game_info(),
             pretty=args.pretty, pretty_text=f"{h2p} adopted as the base for this turn; ledger cleared\n")
        return 0
    h2 = _base_2h(gs, h2p, create=not args.dry_run)
    _check_pair(gs, h2)
    if not cks.verify(h2):
        raise CliError("BAD_2H_CHECKSUM", "existing .2h fails the checksum; refusing to build on it", exit_code=4)
    try:
        od = _state_of(h2, h2p)
    except Exception:  # noqa: BLE001
        od = None
    results = validate_all(led["orders"], gs, allow_unconfirmed=args.allow_unconfirmed, od=od, strict=args.strict)
    errors = [(o, p) for o, ps in results for p in ps if p.severity == "error"]
    if errors:
        o, p = errors[0]
        raise CliError(p.code, f"order {o['kind']} cnr {o.get('cnr')}: {p.message}", hint=p.hint, exit_code=3,
                       details=[{"order": o, **p.as_dict()} for o, p in errors])
    findings = [{"order": o, **p.as_dict()} for o, ps in results for p in ps if p.rule != "apply.cost"]
    try:
        new, patches, warns = apply_orders(h2, led["orders"], gs)
        new = _own_serial(new, gs, args.keep_serial, h2p, in_use=prior_serial, serial=args.serial)
    except ApplyError as e:
        raise CliError(e.code, str(e), exit_code=4) from e
    except KeyError as e:
        raise CliError("BAD_ORDER", f"order is missing field {e}", exit_code=3) from e
    except ValueError as e:   # e.g. message text the latin-1 format cannot store
        raise CliError("BAD_ORDER", f"an order cannot be written: {e}", exit_code=3) from e
    out = _h2_path(trn, args.out)
    plist = [p.__dict__ for p in patches]
    warns = findings + warns   # validation warnings (per order) then the writer's cost notes
    try:                       # the whole turn's orders are in: will the research queue be empty next turn?
        from ..constraints import Context
        from ..model.research import LEGENDARY_HOWTO
        from ..report.research import queue_runs_out, research_view
        rv = research_view(Context(gs, _state_of(new, h2p)))
        text = queue_runs_out(rv)
        if text:
            warns.append({"code": "RESEARCH_QUEUE_EMPTIES", "severity": "warning", "evidence": "hypothesis", "message": text})
        if rv.get("queue") and "level 8" in (rv.get("warning") or ""):
            # E81: a queue kept from an earlier turn is not checked by the research_queue rule
            warns.append({"code": "RESEARCH_LEVEL9_SCHOOL", "severity": "warning", "evidence": "confirmed",
                          "message": rv["warning"] + ". " + LEGENDARY_HOWTO})
    except Exception:          # noqa: BLE001 - advice only, never a reason to fail a write
        pass
    summary = _summary(h2, new, h2p, patches)
    if not args.patches:
        warns = _grouped(warns)
    if args.dry_run:
        emit("write", {"dry_run": True, **({"patches": plist} if args.patches else summary), "out": str(out)},
             warnings=warns, game=gs.game_info(), pretty=args.pretty)
        return 0
    if out == h2p and not args.no_backup:
        bak = h2p.with_suffix(".2h.bak")
        shutil.copy(h2p, bak)
    _write_file(out, new)
    data = {"written": str(out), "bytes": len(new), **({"patches": plist} if args.patches else summary),
            "checksum": cks.stored(new), "base": str(_orig_path(h2p)), "orders_applied": len(led["orders"]),
            "synthesized": bool(args.init)}
    if args.game_verify:
        from ..oracle.game_exe import verify_game
        res = verify_game(trn.parent.parent, trn.parent.name, trn.stem)
        data["game_verify"] = {"ok": res.ok, "fields": res.fields}
        if not res.ok:
            raise CliError("GAME_VERIFY_FAILED", "Dominions6.exe --verify rejected the written file", exit_code=5)
    emit("write", data, warnings=warns, game=gs.game_info(), pretty=args.pretty,
         pretty_text=f"wrote {out} ({len(patches)} orders applied)\n")
    return 0


def register(sub) -> None:
    for name, fn, extra in (("write", cmd_write, True), ("validate", cmd_validate, False)):
        p = sub.add_parser(name)
        p.add_argument("--trn")
        p.add_argument("--game")
        p.add_argument("--nation-file")
        p.add_argument("--out", help=argparse.SUPPRESS if os.environ.get("DOM_HARNESS") else "write to this path instead of the game's .2h")
        p.add_argument("--allow-unconfirmed", action="store_true")
        p.add_argument("--strict", action="store_true", help="treat rules the game is only suspected to enforce as errors too")
        p.add_argument("--game-verify", action="store_true", help="also run Dominions6.exe --verify (needs DOM6_SAVE-style layout)")
        if extra:
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--patches", action="store_true", help="list every field each order changed (default: a summary)")
            p.add_argument("--no-backup", action="store_true", help=argparse.SUPPRESS if os.environ.get("DOM_HARNESS") else None)
            # an agent harness (DOM_HARNESS set) refuses --rebase: the help does not offer it there (foxgame)
            p.add_argument("--rebase", action="store_true",
                           help=argparse.SUPPRESS if os.environ.get("DOM_HARNESS") else
                           "adopt the current .2h (e.g. after changes in the GUI) as this turn's base and clear the ledger")
            p.add_argument("--init", action="store_true", help="build a fresh .2h from the .trn first when it is missing or stale")
            p.add_argument("--serial", type=lambda x: int(x, 0), help=SERIAL_HELP)
            p.add_argument("--keep-serial", action="store_true",
                           help="keep the installation's serial (byte-identical to the GUI); by default the file gets a per-nation "
                                "serial so two seats played from one machine do not trip the host's CD key check (RE_LOG E19)")
        p.set_defaults(func=fn)
    p = sub.add_parser("init", help="build a fresh .2h from the .trn (what opening the turn in the game does)")
    p.add_argument("--trn")
    p.add_argument("--game")
    p.add_argument("--nation-file")
    p.add_argument("--out", help="write to this path instead of the game's .2h")
    p.add_argument("--end-turn", action="store_true", help="write it already ended (no orders, End Turn pressed)")
    p.add_argument("--compnbr", type=int, help="header compnbr (default random, as the game does)")
    p.add_argument("--serial", type=lambda x: int(x, 0), help=SERIAL_HELP)
    p.add_argument("--keep-serial", action="store_true", help="keep the installation's serial (byte-identical to the GUI); see `write --keep-serial`")
    p.add_argument("--force", action="store_true", help="replace a .2h that is already fresh for this turn")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--game-verify", action="store_true", help="also run Dominions6.exe --verify on the result")
    p.set_defaults(func=cmd_init)
