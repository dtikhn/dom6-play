"""`dom` command-line entry point."""
from __future__ import annotations

import argparse
import json
import sys

from ..binio.cursor import ReadError
from ..fileformat.header import HeaderError
from ..model.game import IncompleteFile
from ..mods.resolve import ModDataUnavailable
from . import game, mods, net, order, pretender, re_cmd, rules_cmd, show, static, write
from .output import CliError, emit_error


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dom", description="Dominions 6 turn-file CLI")
    p.add_argument("--pretty", action="store_true", help="human-readable output instead of JSON")
    p.add_argument("--mods", metavar="MODS", help="game data for commands without a turn file (static, pretender): "
                   "'vanilla' or mod files separated by commas (default: DOM_MODS, else vanilla); a turn file's own "
                   "mods always win")
    sub = p.add_subparsers(dest="cmd", required=True)
    re_cmd.register(sub)
    show.register(sub)
    order.register(sub)
    write.register(sub)
    static.register(sub)
    pretender.register(sub)
    game.register(sub)
    net.register(sub)
    rules_cmd.register(sub)
    mods.register(sub)
    return p


def _subcommands(parser) -> dict:
    return next((a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction)), {})


def _misplaced(parser, argv: list[str]) -> CliError | None:
    """`dom alchemy ...`: a subcommand of `order`, `show` or `static` given at the top (ulm60 T31) gets its place named."""
    first = next((a for a in argv if not a.startswith("-")), None)
    top = _subcommands(parser)
    if first is None or first in top:
        return None
    for group in ("order", "show", "static", "orders"):
        if group in top and first in _subcommands(top[group]):
            return CliError("USAGE", f"`dom {first}` is not a command", hint=f"it is `dom {group} {first} ...`", exit_code=2)
    return None


def _request_mods(args) -> None:
    """--mods / DOM_MODS: the data set for commands without a turn file (plan 20). Nothing runs when neither is set."""
    import os
    text = getattr(args, "mods", None) or os.environ.get("DOM_MODS")
    from ..staticdata import datasets
    if not text:
        datasets.request(None)
        return
    from ..mods.resolve import for_names
    datasets.request(for_names(text))


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    e = _misplaced(parser, sys.argv[1:] if argv is None else list(argv))
    if e is not None:
        emit_error(e)
        return e.exit_code
    args = parser.parse_args(argv)
    if getattr(args, "pretty", False):
        # tables carry names with non-ASCII letters (Van Dük); a Windows pipe defaults to cp1252. JSON is ASCII-escaped.
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        _request_mods(args)
        return args.func(args) or 0
    except CliError as e:
        emit_error(e)
        return e.exit_code
    except FileNotFoundError as e:
        emit_error(CliError("FILE_NOT_FOUND", str(e), exit_code=4))
        return 4
    except IncompleteFile as e:
        emit_error(CliError("TRN_INCOMPLETE", str(e), hint="the file is still being written or the download broke off: "
                                                          "wait and read it again, or fetch it again", exit_code=6))
        return 6
    except (HeaderError, ReadError) as e:
        emit_error(CliError("BAD_FILE", f"cannot read the file: {e}", exit_code=4))
        return 4
    except ModDataUnavailable as e:
        emit_error(CliError("MOD_DATA_UNAVAILABLE", str(e), hint=e.hint, exit_code=7))
        return 7


if __name__ == "__main__":
    sys.exit(main())
