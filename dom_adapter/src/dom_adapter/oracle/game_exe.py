"""Wrappers around Dominions6.exe used as a reverse-engineering oracle.

Recipe established in docs/RE_LOG.md E3:
- DOM6_SAVE=<dir> makes the game use <dir>/<game>/ as its save folder, so
  experiments never touch the real savedgames directory.
- `Dominions6.exe --nosteam -T -ddd --verify <game>` runs headless, writes
  <game>/<nation>.chk and <game>/ftherlnd.chk, and writes log.txt in the
  install directory with lines like
      checkcrc done. len 24668 crc 58186 readcrc 58186
  A .chk file reads either "2h file is OK!" (+ gamenbr/turnnbr/serial/
  stardate/compnbr) or "Error: corrupted file".
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_EXE = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Dominions6\Dominions6.exe")


def exe_path() -> Path:
    p = Path(os.environ.get("DOM6_EXE", DEFAULT_EXE))
    if not p.exists():
        raise FileNotFoundError(f"Dominions6.exe not found at {p}; set DOM6_EXE")
    return p


_VERSION_CACHE: dict[tuple[str, int], str | None] = {}


def exe_version(path: Path | None = None) -> str | None:
    """The game version the executable names ("6.39"), or None when it cannot be read. Cached per file and mtime."""
    import re as _re
    try:
        p = Path(path) if path else exe_path()
        key = (str(p), p.stat().st_mtime_ns)
    except (FileNotFoundError, OSError):
        return None
    if key not in _VERSION_CACHE:
        found = _re.findall(rb"version (6\.\d\d)\b", p.read_bytes())
        _VERSION_CACHE[key] = max(found).decode() if found else None
    return _VERSION_CACHE[key]


@dataclass
class VerifyResult:
    ok: bool
    chk_text: str
    log: str
    fields: dict[str, int] = field(default_factory=dict)
    crc_computed: int | None = None
    crc_read: int | None = None


def _running_paths() -> list[str] | None:
    """Executable paths of running Dominions6.exe processes; None when they cannot be listed."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-Process Dominions6 -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                             capture_output=True, text=True, timeout=30)
    except Exception:  # noqa: BLE001
        return None
    return [ln.strip() for ln in out.stdout.splitlines() if ln.strip()]


def game_running() -> bool:
    """True when a Dominions6.exe from the same install as ours is running (Windows): instances of one install
    share log.txt in the install folder, so they must not run at the same time. A private copy of the install
    (DOM6_EXE pointing elsewhere, e.g. for oracle experiments) does not collide with the player's own games."""
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dominions6.exe", "/NH"], capture_output=True, text=True, timeout=15).stdout
    except Exception:  # noqa: BLE001
        return False
    if "Dominions6.exe" not in out:
        return False
    try:
        ours = str(exe_path().resolve()).lower()
    except FileNotFoundError:
        return True
    paths = _running_paths()
    if not paths:            # cannot tell which install: assume it is ours
        return True
    return any(str(Path(p).resolve()).lower() == ours for p in paths)


def run_game_full(args: list[str], save_dir: Path, timeout: int = 120, debug: int = 3) -> tuple[str, str, int]:
    """Run the exe headless with an isolated save dir; return (log.txt, stdout, return code)."""
    exe = exe_path()
    env = dict(os.environ, DOM6_SAVE=str(Path(save_dir).resolve()))  # the exe runs from its install folder
    log = exe.parent / "log.txt"
    if log.exists():
        log.unlink()
    cmd = [str(exe), "--nosteam", "-T", "--nocrashbox", *(["-" + "d" * debug] if debug else []), *args]
    proc = subprocess.run(cmd, cwd=exe.parent, env=env, timeout=timeout, capture_output=True, text=True, errors="replace")
    return (log.read_text(errors="replace") if log.exists() else ""), proc.stdout + proc.stderr, proc.returncode


def run_game(args: list[str], save_dir: Path, timeout: int = 120, debug: int = 3) -> str:
    """Run the exe headless with an isolated save dir; return log.txt contents."""
    return run_game_full(args, save_dir, timeout, debug)[0]


# ---- hosting ---------------------------------------------------------------
RE_REJECTED = re.compile(r"^\*\*\* (?P<who>.+?) has an invalid host_order (?P<order>\d+) \(lnr (?P<lnr>-?\d+), myland (?P<myland>\d+), "
                         r"myfort (?P<myfort>\d+), lab (?P<lab>\d+), sneaking (?P<sneaking>\d+)\)", re.M)
RE_STALE = re.compile(r"^msg to (?P<nation>\d+): 'Stale Turn", re.M)
RE_TOO_OLD = re.compile(r"^(?P<who>.+?)'s 2h file is too old", re.M)
RE_CHEAT = re.compile(r"^(?P<who>.+?) had an unexplainable increase of wealth \(gold (?P<gold>-?\d+), gems (?P<gems>-?\d+), "
                      r"items (?P<items>-?\d+)\)", re.M)
RE_NEW_TRN = re.compile(r"^createfileheader: gname (?P<game>\S+) realm (?P<nation>\d+) turn (?P<turn>\d+) turnfile 1", re.M)
RE_PLAYTURN = re.compile(r"^playturn: autohost (?P<autohost>\d+) readypl (?P<readypl>\d+) humanpl (?P<humanpl>\d+)", re.M)
RE_EVENT = re.compile(r"^eventlog turn (?P<turn>\d+): \((?P<text>.*?)\) rare (?P<rare>-?\d+), lnr (?P<lnr>\d+)", re.M)
# exe format strings not yet seen in a log (plans/3. 2026-11-07. Order constraints mirroring options.md): parsed when they appear
RE_ILLEGAL_MOVE = re.compile(r"^Move order for (?P<who>.+?) \(player (?P<player>\d+)\) is illegal and has been removed \(sneak (?P<sneak>\d+)\)", re.M)
RE_BAD_2H = re.compile(r"^failed reading 2h file from (?P<nation>\d+), error (?P<error>-?\d+)", re.M)
RE_HOSTING = re.compile(r"^Hosting turn (?P<before>\d+) -> (?P<after>\d+)", re.M)
RE_REG_VIOLATION = re.compile(r"^reg nbr violation (?P<a>\d+)\((?P<reg_a>\d+)\) (?P<b>\d+)\((?P<reg_b>\d+)\)", re.M)
RE_CDKEY = re.compile(r"^msg to (?P<nation>\d+): 'CD key violation", re.M)
# the host removes a queued recruit it judges illegal where it was queued (cc20 t12, E19 X3): "com" = commander, "unit" = troop
RE_ILLEGAL_RECRUIT = re.compile(r"^illegal (?P<what>com|unit): (?P<name>.+?) in que (?P<province>\d+) \(liberal (?P<liberal>\d+), p (?P<nation>\d+)\)", re.M)
RE_VICTORY = re.compile(r"^Game Victory: (?P<nation>\d+)(?: \[(?P<name>[^\]]*)\])?", re.M)


@dataclass
class HostResult:
    ok: bool
    returncode: int
    hosted: bool                       # the log shows a new turn was generated
    turn_after: int | None
    rejected_orders: list[dict] = field(default_factory=list)
    stale_nations: list[int] = field(default_factory=list)
    stale_names: list[str] = field(default_factory=list)
    cheat_warnings: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    new_turn_files: dict[int, int] = field(default_factory=dict)   # nation -> turn written
    illegal_moves: list[dict] = field(default_factory=list)
    unreadable_2h: list[dict] = field(default_factory=list)
    cd_key_violations: list[dict] = field(default_factory=list)   # nations whose orders were NOT executed (E19)
    illegal_recruits: list[dict] = field(default_factory=list)    # recruits the host removed from a queue ("illegal com/unit")
    victory: dict | None = None        # {"winner": nation id, "name": ...}: this hosting ended the game
    log: str = ""


def parse_host_log(log: str) -> HostResult:
    rejected = [m.groupdict() | {"order": int(m["order"]), "lnr": int(m["lnr"]), "myland": int(m["myland"]), "myfort": int(m["myfort"]),
                                 "lab": int(m["lab"]), "sneaking": int(m["sneaking"])} for m in RE_REJECTED.finditer(log)]
    illegal = [{"who": m["who"], "player": int(m["player"]), "sneak": int(m["sneak"])} for m in RE_ILLEGAL_MOVE.finditer(log)]
    bad2h = [{"nation": int(m["nation"]), "error": int(m["error"])} for m in RE_BAD_2H.finditer(log)]
    pairs = [(int(m["a"]), int(m["b"])) for m in RE_REG_VIOLATION.finditer(log)]
    cdkey = [{"nation": int(m["nation"]), "orders_executed": False,
              "same_serial_as": sorted({b for a, b in pairs if a == int(m["nation"])} | {a for a, b in pairs if b == int(m["nation"])})}
             for m in RE_CDKEY.finditer(log)]
    dropped = [{"what": "commander" if m["what"] == "com" else "troop", "name": m["name"], "province": int(m["province"]),
                "liberal": int(m["liberal"]), "nation": int(m["nation"])} for m in RE_ILLEGAL_RECRUIT.finditer(log)]
    stale = [int(m["nation"]) for m in RE_STALE.finditer(log)]
    too_old = [m["who"] for m in RE_TOO_OLD.finditer(log)]
    cheats = [{"who": m["who"], "gold": int(m["gold"]), "gems": int(m["gems"]), "items": int(m["items"])} for m in RE_CHEAT.finditer(log)]
    events = [{"turn": int(m["turn"]), "text": m["text"], "rare": int(m["rare"]), "province": int(m["lnr"])} for m in RE_EVENT.finditer(log)]
    files = {int(m["nation"]): int(m["turn"]) for m in RE_NEW_TRN.finditer(log)}
    hosted = "Generating new turn" in log or bool(files) or bool(RE_HOSTING.search(log))
    turn_after = max(files.values()) if files else None
    if turn_after is None:
        m = RE_HOSTING.search(log)
        turn_after = int(m["after"]) if m else None
    failed = "*** Host failed" in log
    won = None
    for m in RE_VICTORY.finditer(log):       # asph1 host_t52.log: "Game Victory: 53 [Asphodel, Carrion Woods]"
        won = {"winner": int(m["nation"]), "name": (m["name"] or "").split(",")[0].strip() or None}
    return HostResult(victory=won,ok=hosted and not failed and not cdkey, returncode=0, hosted=hosted, turn_after=turn_after, rejected_orders=rejected,
                      stale_nations=stale, stale_names=too_old, cheat_warnings=cheats, events=events, new_turn_files=files,
                      illegal_moves=illegal, unreadable_2h=bad2h, cd_key_violations=cdkey, illegal_recruits=dropped, log=log)


def host_game(save_dir: Path, game: str, timeout: int = 900, debug: int = 1) -> HostResult:
    """`Dominions6.exe -g <game>`: generate the next turn and exit (docs/RE_LOG.md E11/E13/E14)."""
    if game_running():
        raise RuntimeError("Dominions6.exe is already running; close the game (or wait for the other host) first")
    log, out, rc = run_game_full(["-g", game], Path(save_dir), timeout=timeout, debug=debug)
    res = parse_host_log(log)
    res.returncode = rc
    if not log:
        res.ok = False
        res.log = out
    return res


def verify_game(save_dir: Path, game: str, nation_file: str) -> VerifyResult:
    """Run --verify on <save_dir>/<game>/ and parse <nation_file>.chk."""
    gdir = Path(save_dir) / game
    chk = gdir / f"{nation_file}.chk"
    if chk.exists():
        chk.unlink()
    log = run_game(["--verify", game], Path(save_dir))
    text = chk.read_text() if chk.exists() else ""
    fields = {k: int(v) for k, v in re.findall(r"^\s+(\w+) (-?\d+)$", text, re.M)}
    m = re.search(r"checkcrc done\. len (\d+) crc (\d+) readcrc (\d+)", log)
    res = VerifyResult(ok=text.startswith("2h file is OK"), chk_text=text, log=log, fields=fields)
    if m:
        res.crc_computed, res.crc_read = int(m.group(2)), int(m.group(3))
    return res


def verify_2h_bytes(data: bytes, template_game_dir: Path, scratch_root: Path, nation_file: str) -> VerifyResult:
    """Copy a game folder into scratch_root/<name>/, drop `data` in as the 2h, and --verify it."""
    name = template_game_dir.name
    dst = Path(scratch_root) / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(template_game_dir, dst)
    (dst / f"{nation_file}.2h").write_bytes(data)
    return verify_game(Path(scratch_root), name, nation_file)
