"""The `dom` tool as the model sees it: a guarded, in-process call of the dom_adapter CLI.

The model writes the arguments that follow the word `dom` in the manual. The
harness pins the game and nation file, refuses options that would let the
model read other files or write elsewhere, runs the CLI in this process and
returns the JSON envelope, cut to a size budget.
"""
from __future__ import annotations

import io
import json
import os
import re
import shlex
import tempfile
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from pathlib import Path

ALLOWED_GROUPS = ("show", "order", "orders", "write", "validate", "static", "rules")
GROUPS_WITH_GAME = ("show", "order", "orders", "write", "validate")
# `orders apply [--check ...] [-] [ ... ]` or `{ ... }`: the JSON is everything from the first bracket on
INLINE_ORDERS = re.compile(r"\s*(?:dom\s+)?orders\s+apply\s+(?P<opts>(?:--\S+\s+)*)(?:-\s+)?(?P<json>[\[{].*)\s*$", re.S)
FORBIDDEN = ("--trn", "--game", "--nation-file", "--out", "--pretty", "--no-backup", "--rebase")

_APOS = "\x01"  # a byte no command text holds, put where an apostrophe sat


def split_args(args: str) -> list[str]:
    """shlex.split, and on an unbalanced quote one retry with the apostrophes inside or after a word kept as text
    (hellenika_test: `order message 23 --text Ys's army` failed with "No closing quotation")."""
    try:
        return shlex.split(args, posix=True)
    except ValueError:
        toks = shlex.split(re.sub(r"(?<=[A-Za-z0-9])'", _APOS, args), posix=True)   # raises again if still unbalanced
        return [t.replace(_APOS, "'") for t in toks]


@dataclass
class DomResult:
    argv: list[str]
    exit_code: int
    envelope: dict
    stdout: str
    stderr: str
    seconds: float
    text: str = ""          # what the model receives
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return bool(self.envelope.get("ok"))

    @property
    def data(self):
        return self.envelope.get("data")

    @property
    def error(self) -> dict | None:
        return self.envelope.get("error")

    @property
    def game_over(self) -> bool:
        """The CLI refuses orders and writes once the game has a winner."""
        return (self.error or {}).get("code") == "GAME_OVER"


def _strip(obj, key: str):
    if isinstance(obj, dict):
        return {k: _strip(v, key) for k, v in obj.items() if k != key}
    if isinstance(obj, list):
        return [_strip(v, key) for v in obj]
    return obj


def _error_envelope(code: str, message: str, hint: str = "", exit_code: int = 2) -> dict:
    return {"ok": False, "schema_version": 1, "error": {"code": code, "message": message, "hint": hint}, "exit_code": exit_code}


def run_dom(argv: list[str], save_dir: Path | None) -> tuple[int, str, str, float]:
    """Run `dom <argv>` in-process with the save dir pinned. Returns (exit code, stdout, stderr, seconds).
    `save_dir` None (a design run: no game, nothing reads the save dir) leaves the process's save dir alone."""
    from dom_adapter.cli import main as dom_main
    os.environ["DOM_HARNESS"] = "dom_agent"     # the CLI hides options the harness refuses (write --rebase, --out ...)
    if save_dir is not None:
        os.environ["DOM6_SAVE"] = str(save_dir)
        from dom_adapter.cli import show as dom_show
        dom_show.DEFAULT_SAVE = Path(save_dir)
    out, err = io.StringIO(), io.StringIO()
    t0 = time.perf_counter()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = dom_main.main(argv) or 0
        except SystemExit as e:  # argparse usage errors
            code = e.code if isinstance(e.code, int) else 2
        except Exception:  # noqa: BLE001 - a CLI crash is reported, not raised
            err.write(traceback.format_exc())
            code = 1
    return code, out.getvalue(), err.getvalue(), time.perf_counter() - t0


@dataclass
class DomTool:
    game: str
    nation_file: str
    save_dir: Path
    allow_unconfirmed: bool = False
    max_result_chars: int = 20000
    strip_unconfirmed: bool = True   # drop `_unconfirmed` hex fields: hypotheses the model cannot use
    calls: int = 0
    history: list[DomResult] = field(default_factory=list)
    _tmp: list[str] = field(default_factory=list, repr=False)      # order lists written for `orders apply <JSON>`
    screen: object = None            # screen.Screen: other players' text is checked and fenced in every result
    guard: object = None             # diplomacy.Guard: the per-turn limits on what the seat sends to other nations
    _inline: list = field(default_factory=list, repr=False)        # the order objects of the current inline list

    def _inline_orders(self, args: str) -> str | dict:
        """`orders apply [--check] [-] <JSON>`: the tool has no stdin, so the JSON given in the call is written to a
        file and its path takes its place (asph1 T49: `orders apply -` failed with "- is not valid JSON" and every
        order went out one call at a time). Returns the argument string to parse, or an error envelope."""
        m = INLINE_ORDERS.match(args)
        if m is None:
            if re.match(r"\s*(?:dom\s+)?orders\s+apply\s+(?:--\S+\s+)*-\s*$", args):
                return _error_envelope("USAGE", "`orders apply -` reads the orders from standard input, which this tool "
                                       "does not have", "put the JSON list in the call itself: "
                                       "`orders apply [{\"kind\":\"patrol\",\"cnr\":18},{\"kind\":\"move\",\"cnr\":28,\"province\":31}]`")
            return args
        try:
            data = json.loads(m["json"])
        except json.JSONDecodeError as e:
            return _error_envelope("BAD_ORDER", f"the orders are not valid JSON: {e}",
                                   'a list of order objects: [{"kind":"patrol","cnr":18}, ...]')
        from .diplomacy import from_orders
        self._inline = from_orders(data)
        fd, path = tempfile.mkstemp(prefix="dom_orders_", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self._tmp.append(path)
        return f"orders apply {m['opts'] or ''}{shlex.quote(path)}"

    def argv_for(self, args: str) -> list[str] | dict:
        """Turn the model's argument string into argv, or return an error envelope."""
        self._inline = []
        args = self._inline_orders(args)
        if isinstance(args, dict):
            return args
        try:
            toks = split_args(args)
        except ValueError as e:
            return _error_envelope("USAGE", f"cannot parse arguments: {e}", "quote free text with double quotes")
        if toks and toks[0] == "dom":
            toks = toks[1:]
        if not toks:
            return _error_envelope("USAGE", "empty command", f"first word must be one of {ALLOWED_GROUPS}")
        group = toks[0]
        if group not in ALLOWED_GROUPS:
            return _error_envelope("USAGE", f"'{group}' is not available", f"first word must be one of {ALLOWED_GROUPS}")
        bad = [t for t in toks if t.split("=")[0] in FORBIDDEN]
        if bad:
            return _error_envelope("USAGE", f"option {bad[0]} is not available: the game and nation are fixed for you")
        if "--allow-unconfirmed" in toks and not self.allow_unconfirmed:
            return _error_envelope("USAGE", "--allow-unconfirmed is not available in this game")
        argv = [group]
        if group in GROUPS_WITH_GAME:
            argv += ["--game", self.game, "--nation-file", self.nation_file]
            if self.allow_unconfirmed and group in ("order", "orders", "write", "validate") and "--allow-unconfirmed" not in toks:
                argv.append("--allow-unconfirmed")
        argv += toks[1:]
        if self.guard is not None:
            from .diplomacy import from_command
            refusal = self.guard.check(from_command(toks) + self._inline)
            if refusal:
                return _error_envelope("DIPLOMACY_LIMIT", refusal, "", 5)
        return argv

    def run_harness(self, *argv_tail: str) -> DomResult:
        """A call by the harness itself (not subject to the model's allow-list), e.g. `init --force`."""
        group, *rest = argv_tail
        return self._execute([group, "--game", self.game, "--nation-file", self.nation_file, *rest])

    def _execute(self, argv: list[str]) -> DomResult:
        """Run an argv the harness built itself and wrap the envelope."""
        code, out, err, secs = run_dom(argv, self.save_dir)
        env = None
        if out.strip():
            try:
                env = json.loads(out.strip().splitlines()[-1])
            except json.JSONDecodeError:
                env = None
        if env is None:
            env = _error_envelope("CLI_ERROR", (err.strip() or out.strip() or "no output")[-2000:], "", code)
        if self.screen is not None:
            env, out = self.screen.apply(env), ""
        res = DomResult(argv=argv, exit_code=code, envelope=env, stdout=out, stderr=err, seconds=secs)
        res.text, res.truncated = self.render(env)
        return res

    def run(self, args: str) -> DomResult:
        self.calls += 1
        argv = self.argv_for(args)
        if isinstance(argv, dict):
            res = DomResult(argv=[args], exit_code=2, envelope=argv, stdout="", stderr="", seconds=0.0)
        else:
            code, out, err, secs = run_dom(argv, self.save_dir)
            env = None
            if out.strip():
                try:
                    env = json.loads(out.strip().splitlines()[-1])
                except json.JSONDecodeError:
                    env = None
            if env is None:
                msg = (err.strip() or out.strip() or "no output")[-2000:]
                env = _error_envelope("USAGE" if code == 2 else "CLI_ERROR", msg, "", code)
            if self.screen is not None:      # before anything keeps the result: the transcript and logs get this copy
                env, out = self.screen.apply(env), " " * len(out)
            res = DomResult(argv=argv, exit_code=code, envelope=env, stdout=out, stderr=err, seconds=secs)
        while self._tmp:
            try:
                os.unlink(self._tmp.pop())
            except OSError:
                pass
        res.text, res.truncated = self.render(res.envelope)
        self.history.append(res)
        return res

    def render(self, env: dict) -> tuple[str, bool]:
        """Compact JSON for the model, cut to the size budget with a hint."""
        slim = {k: v for k, v in env.items() if k not in ("schema_version", "command")}
        if slim.get("ok") and not slim.get("warnings"):
            slim.pop("warnings", None)
        if self.strip_unconfirmed:
            slim = _strip(slim, "_unconfirmed")
        # ensure_ascii=False: a letter in Russian reaches the model as letters, not as \u escapes
        s = json.dumps(slim, separators=(",", ":"), default=str, ensure_ascii=False)
        if len(s) <= self.max_result_chars:
            return s, False
        cut = s[: self.max_result_chars]
        return (cut + f"\n[TRUNCATED: showed {len(cut)} of {len(s)} characters. Use a narrower command: "
                      "a single id (province <id>, commander <cnr>), a filter (units --prov N, provinces --owned), "
                      "or static search with --kind.]"), True


DESIGN_GROUPS = ("static", "pretender")
DESIGN_FORBIDDEN = FORBIDDEN + ("--file",)
PRETENDER_WITH_NATION = ("options", "sacred", "bless", "check", "build")


def _option(toks: list[str], name: str) -> str | None:
    """The value of `--name V` or `--name=V` in an argument list, None when the option is absent."""
    for i, t in enumerate(toks):
        if t == name:
            return toks[i + 1] if i + 1 < len(toks) else ""
        if t.startswith(name + "="):
            return t.split("=", 1)[1]
    return None


@dataclass
class DesignTool(DomTool):
    """The `dom` tool of a design run (`domplay design`): no game exists. The model gets the data tables
    (`static`) and `pretender`; the nation is filled in for it; `pretender build` writes one file, `out_file`, and
    `pretender show` reads that file only, so the model can write exactly one file and read none."""
    nation_id: int = 0
    out_file: Path | None = None

    def argv_for(self, args: str) -> list[str] | dict:
        try:
            toks = split_args(args)
        except ValueError as e:
            return _error_envelope("USAGE", f"cannot parse arguments: {e}", "quote free text with double quotes")
        if toks and toks[0] == "dom":
            toks = toks[1:]
        if not toks:
            return _error_envelope("USAGE", "empty command", f"first word must be one of {DESIGN_GROUPS}")
        group = toks[0]
        if group not in DESIGN_GROUPS:
            return _error_envelope("USAGE", f"'{group}' is not available: this is a design run, no game exists yet",
                                   f"first word must be one of {DESIGN_GROUPS}")
        bad = [t for t in toks if t.split("=")[0] in DESIGN_FORBIDDEN]
        if bad:
            return _error_envelope("USAGE", f"option {bad[0]} is not available: the harness names the files",
                                   "`pretender build` needs no --out; `pretender show` shows the file you built")
        if group != "pretender":
            return toks
        sub = toks[1] if len(toks) > 1 else ""
        argv = list(toks)
        if sub in PRETENDER_WITH_NATION:
            given = _option(toks, "--nation")
            if given is None:
                argv += ["--nation", self.nation_file]
            elif sub in ("check", "build"):
                from dom_adapter import pretender as PR
                nid, _ = PR.find_nation(given)
                if nid != self.nation_id:
                    return _error_envelope("USAGE", f"this run designs the pretender of {self.nation_file} "
                                                    f"(nation {self.nation_id}), not of {given!r}",
                                           "leave --nation out: the harness fills it in")
        if sub == "build":
            argv += ["--out", str(self.out_file)]
        if sub == "show":
            if len(toks) > 2:
                return _error_envelope("USAGE", "`pretender show` takes no file here: it shows the file you built")
            if not self.out_file or not self.out_file.exists():
                return _error_envelope("NOT_FOUND", "no pretender file yet", "`pretender build ...` writes it", 3)
            argv.append(str(self.out_file))
        return argv

    def run_harness(self, *argv: str) -> DomResult:
        """A call by the harness itself: the argv as given (no game to pin)."""
        return self._execute(list(argv))
