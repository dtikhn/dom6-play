"""Experiment E11: write a move order into a .2h, --verify it, host a turn, check the move.

Usage: python tools/exp_move.py <fixture game dir> <nation file stem> <scratch save root>
"""
import re
import shutil
import struct
import sys
from pathlib import Path

from dom_adapter.binio import checksum as cks
from dom_adapter.binio.cursor import encode_xstr
from dom_adapter.model.game import load_game
from dom_adapter.oracle.game_exe import run_game, verify_game

src = Path(sys.argv[1])
stem = sys.argv[2]
scratch = Path(sys.argv[3])
name = src.name
dst = scratch / name
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
real_dir = Path.home() / "AppData/Roaming/Dominions6/savedgames" / name
for m in real_dir.glob("*.map"):
    shutil.copy(m, dst)
for m in real_dir.glob("*.d6m"):
    shutil.copy(m, dst)

gs = load_game(dst / f"{stem}.trn")
print("game", gs.game_info())
assert gs.map, "need map for adjacency"
owned = {p["id"] for p in gs.provinces() if p["owner"]["id"] == gs.nation}
cands = []
for c in gs.commanders(own_only=True):
    u = c["unit"]
    if c["order"]["code"] != 0 or not u:
        continue
    for nb in gs.map.adjacent(u["location"]):
        if nb in owned and nb != u["location"]:
            cands.append((c, u["location"], nb))
            break
if not cands:
    sys.exit("no candidate commander")
c, here, there = cands[0]
print(f"commander {c['cnr']} {c['name']} in {here} -> move to {there}")

h2 = bytearray((dst / f"{stem}.2h").read_bytes())
pat = struct.pack("<i", c["cnr"]) + encode_xstr(c["name"])
hits = [m.start() for m in re.finditer(re.escape(pat), h2)]
assert len(hits) == 1, hits
blk = hits[0] + len(pat)
print("block at", hex(blk), "order byte", h2[blk + 164], "param", struct.unpack_from("<i", h2, blk + 116)[0])
h2[blk + 164] = 1
struct.pack_into("<i", h2, blk + 116, there)
payload = bytes(h2[:-2])
h2 = payload + struct.pack("<H", cks.checksum(payload))
(dst / f"{stem}.2h").write_bytes(h2)

res = verify_game(scratch, name, stem)
print("verify:", res.ok, res.fields, "crc", res.crc_computed, res.crc_read)
assert res.ok

log = run_game(["-g", name], scratch, timeout=600, debug=1)
print("hosted; log lines", log.count("\n"))
gs2 = load_game(dst / f"{stem}.trn")
print("new turn", gs2.turn)
for c2 in gs2.commanders(own_only=True):
    if c2["cnr"] == c["cnr"]:
        print("after:", c2["name"], "location", c2["unit"]["location"], "order", c2["order"])
        print("RESULT:", "MOVED" if c2["unit"]["location"] == there else "DID NOT MOVE")
