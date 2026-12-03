"""A logging TCP relay for capturing what the game client and a Dominions server say to each other (plan 18, E57).

    .venv\\Scripts\\python tools\\net_proxy.py --listen 6000 --target 127.0.0.1:6001 --out corpus\\net\\cap1

Point the game client at 127.0.0.1:6000; the relay passes everything to the real server and writes:

    <out>/capture.jsonl   one line per chunk: time, connection number, direction (c2s / s2c), length, hex
    <out>/connNNN_c2s.bin and connNNN_s2c.bin   each direction of each connection as one byte stream
    <out>/notes.txt       the labels typed while it runs

While it runs, type a line and press Enter to label what you are about to do ("wrong password", "end turn"):
the label goes into capture.jsonl at that moment, so the bytes that follow can be matched to the action.
Ctrl-C stops it. Nothing is changed in transit.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
from pathlib import Path


class Capture:
    def __init__(self, out: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.log = (out / "capture.jsonl").open("a", encoding="utf-8")
        self.t0 = time.time()
        self.conns = 0
        self.bytes = {"c2s": 0, "s2c": 0}

    def write(self, rec: dict) -> None:
        with self.lock:
            rec = {"t": round(time.time() - self.t0, 3), "wall": time.strftime("%H:%M:%S"), **rec}
            self.log.write(json.dumps(rec) + "\n")
            self.log.flush()

    def note(self, text: str) -> None:
        self.write({"note": text})
        with (self.out / "notes.txt").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')}  {text}\n")
        print(f"  [label] {text}")

    def new_conn(self) -> int:
        with self.lock:
            self.conns += 1
            return self.conns


def pump(cap: Capture, n: int, direction: str, src: socket.socket, dst: socket.socket) -> None:
    raw = (cap.out / f"conn{n:03d}_{direction}.bin").open("ab")
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            raw.write(data)
            raw.flush()
            cap.bytes[direction] += len(data)
            cap.write({"conn": n, "dir": direction, "len": len(data), "hex": data.hex()})
            dst.sendall(data)
    except OSError as e:
        cap.write({"conn": n, "dir": direction, "error": repr(e)})
    finally:
        raw.close()
        cap.write({"conn": n, "dir": direction, "closed": True})
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def serve(cap: Capture, listen: int, target: tuple[str, int]) -> None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", listen))
    srv.listen(8)
    print(f"relay: 127.0.0.1:{listen} -> {target[0]}:{target[1]}; writing {cap.out}")
    print("type a label and press Enter before each action; Ctrl-C to stop")
    while True:
        client, addr = srv.accept()
        n = cap.new_conn()
        try:
            server = socket.create_connection(target, timeout=15)
            server.settimeout(None)
        except OSError as e:
            print(f"  conn {n}: cannot reach the server at {target}: {e}")
            cap.write({"conn": n, "error": f"connect failed: {e!r}"})
            client.close()
            continue
        for s in (client, server):
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        print(f"  conn {n}: opened from {addr[0]}:{addr[1]}")
        cap.write({"conn": n, "opened": True})
        threading.Thread(target=pump, args=(cap, n, "c2s", client, server), daemon=True).start()
        threading.Thread(target=pump, args=(cap, n, "s2c", server, client), daemon=True).start()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listen", type=int, default=6000, help="port the game client connects to (default 6000)")
    ap.add_argument("--target", default="127.0.0.1:6001", help="the real server, host:port (default 127.0.0.1:6001)")
    ap.add_argument("--out", required=True, help="folder for the capture")
    a = ap.parse_args()
    host, _, port = a.target.rpartition(":")
    cap = Capture(Path(a.out))
    cap.write({"start": True, "listen": a.listen, "target": a.target})
    threading.Thread(target=serve, args=(cap, a.listen, (host, int(port))), daemon=True).start()
    try:
        for line in sys.stdin:
            if line.strip():
                cap.note(line.strip())
        while True:            # stdin closed (not a console): keep relaying
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    cap.write({"stop": True, "connections": cap.conns, "bytes": cap.bytes})
    print(f"stopped: {cap.conns} connections, {cap.bytes['c2s']} bytes client->server, {cap.bytes['s2c']} server->client")
    return 0


if __name__ == "__main__":
    sys.exit(main())
