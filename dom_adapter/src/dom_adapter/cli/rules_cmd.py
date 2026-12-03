"""`dom rules`: the catalogue of order constraints the CLI checks, with their evidence."""
from __future__ import annotations

from ..constraints import REGISTRY
from ..constraints import engine as _engine  # noqa: F401  (registers the rules)
from .output import emit
from .show import _pretty_table


def cmd_rules(args) -> int:
    rules = list(REGISTRY.values())
    if args.kind:
        rules = [r for r in rules if "*" in r.kinds or args.kind in r.kinds]
    if args.code:
        rules = [r for r in rules if args.code in r.codes]
    if args.tag:
        rules = [r for r in rules if args.tag in r.tags]
    data = [r.as_dict() for r in rules]
    rows = [{"rule": r.name, "orders": ",".join(r.kinds), "codes": ",".join(r.codes), "severity": r.severity,
             "evidence": r.evidence} for r in rules]
    emit("rules", {"rules": data, "policy": "a rule blocks only when the game is known to enforce it (evidence confirmed); "
                                           "hypothesis rules warn, --strict makes them block"},
         pretty=args.pretty, pretty_text=_pretty_table(rows, ["rule", "orders", "codes", "severity", "evidence"]))
    return 0


def register(sub) -> None:
    p = sub.add_parser("rules", help="list the order constraints the CLI checks and how sure it is of each")
    p.add_argument("--kind", help="only rules that apply to this order kind")
    p.add_argument("--code", help="only rules that can emit this finding code")
    p.add_argument("--tag", help="only rules of this family (recruit, build, ritual, forge, move ...)")
    p.set_defaults(func=cmd_rules)
