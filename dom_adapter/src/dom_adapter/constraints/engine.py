"""Run the registered rules for one order."""
from __future__ import annotations

from .context import Context
from .evidence import weakest
from .finding import Finding, effective_severity, err
from .registry import rules_for
from . import rules as _rules  # noqa: F401  (importing the package registers every rule module)


def check_order(order: dict, ctx: Context, *, allow_unconfirmed: bool = False, strict: bool = False,
                tags: tuple[str, ...] | None = None) -> list[Finding]:
    """Findings for one order. Rules run by group; after a group that produced an
    error nothing later is evaluated (it could not be judged anyway)."""
    ctx.allow_unconfirmed = allow_unconfirmed
    out: list[Finding] = []
    group = None
    for r in rules_for(order.get("kind"), tags):
        if group is not None and r.group != group and any(f.is_error for f in out):
            break
        group = r.group
        try:
            res = r.fn(order, ctx)
        except KeyError as e:
            res = err("MISSING_PARAM", f"order {order.get('kind')} needs {e.args[0] if e.args else e}")
        except (TypeError, ValueError) as e:
            # a field of the wrong shape (a list `cnr`, a word where a number goes) is an error the caller can act
            # on, not a traceback (foxgame: `"cnr": [41, 58]` crashed in structural.own_commander)
            res = err("BAD_ORDER", f"a field of this {order.get('kind')} order has the wrong type or value ({e})",
                      "check the order's fields against `dom order <kind> --help`; a commander number is one integer")
        if res is None:
            continue
        for f in (res if isinstance(res, list) else [res]):
            f.rule = f.rule or r.name
            f.evidence = weakest(r.evidence, f.evidence)
            f.severity = effective_severity(f.declared, f.evidence, strict)
            out.append(f)
    return out
