"""Game configuration: seats, models, budgets, paths.

A game is described by `games/<name>.toml`:

    [game]
    name = "mygame"            # folder under the save directory
    # save_dir = "C:/.../savedgames"   # default: $DOM6_SAVE or %APPDATA%/Dominions6/savedgames
    # horizon = "about 100 turns"      # told to the seat every turn; default "no fixed end: play for the long game"

    [[seats]]
    nation_file = "mid_ind"    # <stem>.trn / <stem>.2h in the game folder
    controller = "llm"         # llm | gui | ai
    model = "claude-opus-5-5"
    effort = "medium"
    persona = "prompts/persona/minmax.md"   # optional file, or inline text with newlines
    max_tool_calls = 40

    [[seats]]
    nation_file = "mid_pythium"
    controller = "gui"
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path


def home() -> Path:
    """The dom_agent checkout: $DOM_AGENT_HOME, else the cwd if it has games/, else the repo of this file."""
    env = os.environ.get("DOM_AGENT_HOME")
    if env:
        return Path(env)
    cwd = Path.cwd()
    if (cwd / "games").is_dir():
        return cwd
    return Path(__file__).resolve().parents[2]


def default_save_dir() -> Path:
    return Path(os.environ.get("DOM6_SAVE") or Path(os.environ.get("APPDATA", "")) / "Dominions6" / "savedgames")


def default_save_dir_source() -> str:
    """Where `default_save_dir` took its answer from, for messages that print the save dir."""
    return "$DOM6_SAVE" if os.environ.get("DOM6_SAVE") else "the default %APPDATA%/Dominions6/savedgames"


@dataclass
class Seat:
    nation_file: str
    controller: str = "llm"           # llm | gui | ai
    backend: str = "anthropic"        # anthropic | claude-code | scripted
    model: str = "claude-opus-5-5"
    effort: str = "medium"            # low | medium | high | xhigh | max
    persona: str = ""                 # path (relative to home) or inline text
    directives: str = ""              # inline text appended after the persona
    primer: str = ""                  # optional strategy primer file
    national: str = "default"         # the set of national guides: prompts/national/<set>/<era>_<nation>.md ("" = none)
    design: str = ""                  # the design run that built this seat's pretender ("designs/<name>", relative to
                                      # home): its strategy.md is given to the seat on its first turn ("" = none)
    max_tool_calls: int = 40
    max_tokens: int = 16000
    max_fix_rounds: int = 2
    max_result_chars: int = 20000
    strip_unconfirmed: bool = True
    allow_unconfirmed: bool = False
    auto_init: bool = True            # run `dom init` when the .2h is missing or stale
    game_verify: bool = False         # run Dominions6.exe --verify after the final write
    fallbacks: bool = True            # server-side refusal fallbacks (Anthropic backend)
    thinking_display: str = "summarized"
    study_tool_calls: int = 0         # >0: a read-only study phase (manual, static data, CLI) before the first turn
    persistent_session: bool = True   # claude-code: the seat's turns continue one conversation (resumed each turn)
    session_max_turns: int = 8        # persistent: after this many turns in one conversation the seat writes a handoff
                                      # into its notes and the next turn starts a new conversation (0 = never)
    session_max_context_tokens: int = 500_000   # persistent: the same once a turn's last request was this big (0 = off)
    turn_timeout: int = 1800          # claude-code: seconds one message may take before the CLI is killed
    max_turn_cost_usd: float = 0.0    # claude-code: >0 passes --max-budget-usd. The CLI counts the whole resumed
                                      # conversation's spend, so with persistent_session set it above the expected
                                      # cumulative total, not the per-turn cost
    claude_exe: str = ""              # claude-code: path to claude(.exe); default $CLAUDE_EXE, PATH, newest VS Code extension
    provider: str = "anthropic"       # claude-code: anthropic (the logged-in Claude subscription) | zai (GLM through
                                      # z.ai's Anthropic-compatible endpoint; model e.g. "glm-5.3[1m]")
    api_key_env: str = "ZAI_API_KEY"  # provider zai: the environment variable holding the key (never put it in a toml)
    # Dealing with other nations (diplomacy.py, screen.py); the same in every kind of game
    diplomacy: str = "full"           # full: may send messages, gifts, pact answers | read / off: reads only
    message_screen: str = "off"       # other players' messages that try to give the seat instructions:
                                      # off (default since 2026-12-02: every message is fenced, none checked)
                                      # | block (withheld, kept in quarantine/) | flag (shown with a warning)
    max_gift_gold_share: float = 0.25 # gold given away per turn, all nations together, as a share of the treasury
    max_gift_gems_share: float = 0.25 # the same for gems (all paths together)
    max_gift_items: int = 1           # items given away per turn
    max_messages: int = 6             # messages sent per turn

    def persona_text(self, root: Path) -> str:
        parts = []
        for src in (self.persona, self.primer):
            if not src:
                continue
            if "\n" in src or len(src) > 300:
                parts.append(src.strip())
            else:
                p = Path(src) if Path(src).is_absolute() else root / src
                if not p.exists():
                    raise FileNotFoundError(f"persona/primer file {p} not found")
                parts.append(p.read_text(encoding="utf-8").strip())
        if self.directives:
            parts.append(self.directives.strip())
        return "\n\n".join(parts)


DEFAULT_HORIZON = "no fixed end: play for the long game"


@dataclass
class GameConfig:
    name: str
    save_dir: Path
    seats: list[Seat] = field(default_factory=list)
    path: Path | None = None
    root: Path = field(default_factory=home)
    save_dir_source: str = "given"    # "save_dir in <toml>", "$DOM6_SAVE" or the default; for messages
    horizon: str = DEFAULT_HORIZON    # [game] horizon: how long the game runs, as the seat is told every turn
    remote: dict = field(default_factory=dict)   # the [remote] table: only `domplay remote` reads it (remote.py)
    mods: list[str] = field(default_factory=list)  # [game] mods: the game's mod files (dom_adapter plan 20); [] = vanilla
    roster: bool | str = False        # [game] roster: tell every seat who plays each nation (LLM, person, game AI);
                                      # "masked": the game's AI by name, the others only as "an LLM agent or a person"
    final_notes: bool = True          # [game] final_notes: when the game is won every seat reads the last turn and
                                      # writes its final notes (no orders; gameover.play_final_turns)

    @property
    def game_dir(self) -> Path:
        return self.save_dir / self.name

    @property
    def runs_dir(self) -> Path:
        return self.root / "runs" / self.name

    def seat(self, nation_file: str) -> Seat:
        for s in self.seats:
            if s.nation_file == nation_file:
                return s
        raise KeyError(f"no seat {nation_file!r} in {self.path or self.name}; seats: {[s.nation_file for s in self.seats]}")

    def llm_seats(self) -> list[Seat]:
        return [s for s in self.seats if s.controller == "llm"]


def _seat_from(d: dict) -> Seat:
    known = {f.name for f in fields(Seat)}
    unknown = set(d) - known
    if unknown:
        raise ValueError(f"unknown seat keys {sorted(unknown)}; known: {sorted(known)}")
    seat = Seat(**d)
    if seat.provider not in PROVIDERS:
        raise ValueError(f"unknown provider {seat.provider!r} ({' | '.join(PROVIDERS)})")
    if seat.diplomacy not in ("full", "read", "off"):
        raise ValueError(f"unknown diplomacy mode {seat.diplomacy!r} (full | read | off)")
    if seat.message_screen not in ("block", "flag", "off"):
        raise ValueError(f"unknown message_screen {seat.message_screen!r} (block | flag | off)")
    return seat


PROVIDERS = ("anthropic", "zai")


def load_config(game: str | Path, root: Path | None = None) -> GameConfig:
    """`game` is a config path or a game name resolved to <root>/games/<name>.toml."""
    root = root or home()
    p = Path(game)
    if not p.suffix == ".toml":
        p = root / "games" / f"{game}.toml"
    if not p.exists():
        raise FileNotFoundError(f"game config {p} not found")
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    g = data.get("game", {})
    name = g.get("name") or p.stem
    if g.get("save_dir"):
        save_dir, source = Path(g["save_dir"]), f"save_dir in {p.name}"
    else:
        save_dir, source = default_save_dir(), default_save_dir_source()
    seats = [_seat_from(s) for s in data.get("seats", [])]
    return GameConfig(name=name, save_dir=save_dir, seats=seats, path=p, root=root, save_dir_source=source,
                      horizon=str(g.get("horizon") or DEFAULT_HORIZON), remote=dict(data.get("remote") or {}),
                      mods=[str(m) for m in g.get("mods") or []], roster=_roster(g.get("roster", False)),
                      final_notes=bool(g.get("final_notes", True)))


def _roster(v) -> bool | str:
    return "masked" if str(v).strip().lower() == "masked" else bool(v)
