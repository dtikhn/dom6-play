"""`dom re ...`: reverse-engineering helpers (tree, diff, roundtrip, verify)."""
from __future__ import annotations

import json
from pathlib import Path

from ..binio import checksum as cks
from ..binio.tree import Blob, Field, Record, describe, shown_value
from ..fileformat.document import parse_document
from ..fileformat.parsers import parse_body
from .output import CliError, emit


def _load(path: str):
    data = Path(path).read_bytes()
    return data, parse_document(data, parse_body)


def cmd_tree(args) -> int:
    data, doc = _load(args.file)
    if args.pretty:
        text = describe(doc.root, max_blob=args.blob_bytes)
        emit("re.tree", None, pretty=True, pretty_text=text)
    else:
        out = [{"path": p, "type": type(n).__name__, "offset": n.offset, "size": n.size(),
                **({"value": shown_value(n), "codec": n.codec, "status": n.status} if isinstance(n, Field) else {})}
               for p, n in doc.root.walk()]
        emit("re.tree", {"kind": doc.kind, "version": doc.version, "unknown_ratio": doc.unknown_ratio(), "nodes": out})
    return 0


def _spans(data: bytes, other: bytes, context: int = 4):
    """Byte-diff two buffers into a list of changed spans (aligned, no insert/delete detection)."""
    n = min(len(data), len(other))
    spans = []
    i = 0
    while i < n:
        if data[i] != other[i]:
            j = i
            while j < n and (data[j] != other[j] or (j + 1 < n and data[j + 1] != other[j + 1])):
                j += 1
            spans.append((i, j))
            i = j
        i += 1
    return spans


def cmd_diff(args) -> int:
    a = Path(args.a).read_bytes()
    b = Path(args.b).read_bytes()
    spans = _spans(a, b)
    doc = parse_document(a, parse_body)
    index = [(p, n) for p, n in doc.root.walk() if not isinstance(n, Record)]

    def locate(off: int):
        for p, n in index:
            if n.offset <= off < n.offset + n.size():
                return p
        return None

    rows = []
    for s, e in spans:
        rows.append({"offset": s, "length": e - s, "a": a[s:e].hex(" "), "b": b[s:e].hex(" "),
                     "node": locate(s)})
    data = {"len_a": len(a), "len_b": len(b), "changed_spans": rows}
    if args.pretty:
        lines = [f"len a={len(a)} b={len(b)}"] + [
            f"{r['offset']:#08x} +{r['length']:<4d} {r['node'] or '?':40s} {r['a']}  ->  {r['b']}" for r in rows]
        emit("re.diff", data, pretty=True, pretty_text="\n".join(lines) + "\n")
    else:
        emit("re.diff", data)
    return 0


def cmd_roundtrip(args) -> int:
    paths = []
    for p in args.paths:
        p = Path(p)
        paths += sorted(x for x in p.rglob("*") if x.is_file() and (x.suffix in (".trn", ".2h") or x.name == "ftherlnd")) if p.is_dir() else [p]
    results = []
    for p in paths:
        data = p.read_bytes()
        try:
            doc = parse_document(data, parse_body)
            out = doc.serialize()
            results.append({"file": str(p), "ok": out == data, "kind": doc.kind, "version": doc.version,
                            "unknown_ratio": round(doc.unknown_ratio(), 4),
                            "checksum_ok": doc.kind == "ftherlnd" or cks.verify(data)})
        except Exception as e:  # noqa: BLE001 - report, do not crash the batch
            results.append({"file": str(p), "ok": False, "error": f"{type(e).__name__}: {e}"})
    bad = [r for r in results if not r["ok"]]
    if args.pretty:
        text = "\n".join(f"{'OK ' if r['ok'] else 'BAD'} {r['file']} {r.get('kind','')} v{r.get('version','')} unknown={r.get('unknown_ratio','')} {r.get('error','')}" for r in results)
        emit("re.roundtrip", results, pretty=True, pretty_text=text + "\n")
    else:
        emit("re.roundtrip", {"results": results, "failures": len(bad)})
    return 1 if bad else 0


def cmd_verify(args) -> int:
    from ..oracle.game_exe import verify_game
    res = verify_game(Path(args.save_dir), args.game, args.nation_file)
    data = {"ok": res.ok, "fields": res.fields, "crc_computed": res.crc_computed, "crc_read": res.crc_read,
            "chk": res.chk_text}
    emit("re.verify", data, pretty=args.pretty, pretty_text=res.chk_text + f"\ncrc {res.crc_computed} read {res.crc_read}\n")
    return 0 if res.ok else 1


def register(sub) -> None:
    p = sub.add_parser("re", help="reverse-engineering helpers")
    s = p.add_subparsers(dest="re_cmd", required=True)
    t = s.add_parser("tree", help="print the parse tree of a file")
    t.add_argument("file")
    t.add_argument("--blob-bytes", type=int, default=16)
    t.set_defaults(func=cmd_tree)
    d = s.add_parser("diff", help="byte-diff two files, mapping spans to parsed nodes of the first")
    d.add_argument("a")
    d.add_argument("b")
    d.set_defaults(func=cmd_diff)
    r = s.add_parser("roundtrip", help="parse+serialize files and report byte identity")
    r.add_argument("paths", nargs="+")
    r.set_defaults(func=cmd_roundtrip)
    v = s.add_parser("verify", help="run Dominions6.exe --verify on an isolated save dir")
    v.add_argument("save_dir")
    v.add_argument("game")
    v.add_argument("nation_file")
    v.set_defaults(func=cmd_verify)
