"""Step 4: build the self-contained report page.

    python tools/aar/build.py --lang en|ru [--game foxgame]

Text lives in tools/aar/text/<lang>.py (UI: dict of labels; PAGE: dict of HTML fragments). Tokens in the HTML:
{{u:135}} unit sprite, {{U:135}} large sprite, {{p:F}} path icon, {{g:F}} gem icon, {{i:351}} item icon,
{{t:42}} a turn chip that opens the map on that turn, {{n:mar}} nation name with its colour dot.
"""
from __future__ import annotations

import argparse
import base64
import importlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMG = ROOT.parent / "dom_adapter" / "corpus" / "dl" / "dom6inspector" / "images"
OUT_NAME = {"en": "Foxgame AAR.html", "ru": "Foxgame AAR (ru).html"}


def b64(p: Path) -> str:
    return base64.b64encode(p.read_bytes()).decode()


def png_size(p: Path) -> tuple[int, int]:
    with open(p, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="en")
    ap.add_argument("--game", default="foxgame")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE))
    T = importlib.import_module(f"text.{a.lang}")
    if a.lang != "en":
        E = importlib.import_module("text.en")
        for name in ("UI", "PAGE"):
            miss = set(getattr(E, name)) ^ set(getattr(T, name))
            if miss:
                raise SystemExit(f"{name}: keys differ between en and {a.lang}: {sorted(miss)}")
    run = ROOT / "runs" / a.game
    data = json.loads((run / "aar_work" / "data.json").read_text(encoding="utf-8"))
    tpl = (HERE / "template.html").read_text(encoding="utf-8")

    units = set(data["used_units"])
    items = set(data["used_items"])
    paths, gems = set("FAWESDNGBH"), set("FAWESDNGB")
    nat = T.UI["nat"]

    def token(m: re.Match) -> str:
        k, v = m.group(1), m.group(2)
        if k in "uU":
            units.add(int(v))
            return f'<i class="spr u-{v}{" big" if k == "U" else ""}"></i>'
        if k == "p":
            return f'<i class="ic p-{v}"></i>'
        if k == "g":
            return f'<i class="ic g-{v}"></i>'
        if k == "i":
            items.add(int(v))
            return f'<i class="itm i-{v}"></i>'
        if k == "t":
            return f'<span class="tl" data-t="{v}" role="button" tabindex="0">T{v}</span>'
        if k == "n":
            return f'<span class="nat"><span class="dot" style="--c:var(--{v})"></span>{nat[v]}</span>'
        return m.group(0)

    page = {k: re.sub(r"\{\{([uUpgitn]):([A-Za-z0-9]+)\}\}", token, v) for k, v in T.PAGE.items()}

    css = []
    spr = {}
    for u in sorted(units):
        f = IMG / "sprites" / f"{u:04d}_1.png"
        if not f.exists():
            continue
        w, h = png_size(f)
        spr[u] = 1
        css.append(f".u-{u}{{background-image:url(data:image/png;base64,{b64(f)});--a:{w / h:.3f}}}")
    for p in sorted(paths):
        f = IMG / "magicicons" / f"Path_{p}.png"
        if f.exists():
            css.append(f".p-{p}{{background-image:url(data:image/png;base64,{b64(f)})}}")
    for p in sorted(gems):
        f = IMG / "magicicons" / f"Gem_{p}.png"
        if f.exists():
            css.append(f".g-{p}{{background-image:url(data:image/png;base64,{b64(f)})}}")
    for i in sorted(items):
        f = IMG / "items" / f"item{i}.png"
        if f.exists():
            css.append(f".i-{i}{{background-image:url(data:image/png;base64,{b64(f)})}}")
    data["spr"] = spr
    for k in ("used_units", "used_items"):
        data.pop(k, None)

    out = tpl
    rep = {"CSS_ICONS": "\n".join(css),
           "DATA": json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"),
           "UI": json.dumps(T.UI, ensure_ascii=False).replace("</", "<\\/")}
    rep.update(page)
    for k, v in T.UI.items():
        if isinstance(v, str):
            rep.setdefault(k, v)

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key not in rep:
            raise SystemExit(f"template placeholder without text: {key}")
        return rep[key]

    out = re.sub(r"\{\{([A-Z][A-Z_a-z0-9]*)\}\}", sub, out)
    dst = run / OUT_NAME[a.lang]
    dst.write_text(out, encoding="utf-8")
    print(dst, dst.stat().st_size // 1024, "KB;", len(spr), "sprites")


if __name__ == "__main__":
    main()
