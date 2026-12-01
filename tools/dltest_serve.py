#!/usr/bin/env python3
"""Serves DLTEST's 1 MB test file to a Next on the same network, with byte ranges as GitHub Pages has them.

    python3 tools/dltest_serve.py [--port 8080]

Then on the Next: .dltest http://THIS-COMPUTER:8080/dltest.bin (the address is printed). The file is 1,048,576 bytes
of xorshift32 from 1 (each value's low byte); firmware/dltest.asm holds its BLAKE2s-256, so the Next can check it."""
import argparse
import hashlib
import os
import socket
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nxc_update_ref  # noqa: E402

SIZE = 1 << 20
DIGEST = "6d371e7366da836cc30d3800fe98e02fd8c2ed698a566dfe8cc6af67f409f0b2"


def test_file(n=SIZE, seed=1):
    x, out = seed, bytearray(n)
    for i in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        out[i] = x & 255
    return bytes(out)


def lan_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))          # (no packet is sent: only the route is looked up)
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()
    root = tempfile.mkdtemp(prefix="dltest-")
    data = test_file()
    assert hashlib.blake2s(data).hexdigest() == DIGEST
    with open(os.path.join(root, "dltest.bin"), "wb") as f:
        f.write(data)
    handler = type("Handler", (nxc_update_ref.SiteHandler,), {"root": root, "faults": {}, "hits": []})
    server = nxc_update_ref.Server(("0.0.0.0", a.port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("serving dltest.bin (1 MB); on the Next type:")
    print("  .dltest http://%s:%d/dltest.bin" % (lan_address(), a.port))
    print("Ctrl-C stops it. Requests:")
    seen = 0
    try:
        while True:
            threading.Event().wait(1)
            for path, rng in handler.hits[seen:]:
                print("  GET %s%s" % (path, "  Range: " + rng if rng else ""))
            seen = len(handler.hits)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
