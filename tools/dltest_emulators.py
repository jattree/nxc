#!/usr/bin/env python3
"""DLTEST (firmware/dltest.asm) in OverSpec or JNext, headless, each with its emulated ESP8266 on this computer's
network: NextZXOS booted from a private copy of a card image with DLTEST in c:/dot and an autoexec.bas that runs it,
against tools/dltest_serve.py on this computer or the live site. OverSpec: the report is read from DLTEST's memory at
its end (a breakpoint where it prints). JNext: from c:/nxcupd/DLTEST.TXT on the card copy after the run. Frames are
the emulator's.

    python3 tools/dltest_emulators.py overspec|jnext [--url URL|live] [--dltest FILE] [--frames N]

    overspec  OverSpec --headless --mcp --esp-wifi --esp-wifi-local, the card 26.11a (classic/BOOT.md)
    jnext     jnext --headless --esp --sdcard COPY --delayed-automatic-exit-frames N, its own roms/ image
    --image   the card image (default: the emulator's own, above), never changed: a copy is made
    --rom     the FPGA boot ROM (OverSpec; default: JNext's roms/nextboot.rom)
    --url     what .dltest is given; default the 1 MB test file of tools/dltest_serve.py, started here for the run
              ("live": no URL, the 1.1 MB object on updates.fogjaw.com)
    --command the dot command line instead (a test build of the launcher: "nxct check", say); given twice, two
              lines of autoexec.bas, the second run after the first returns
    --put     DEST=SRC files put on the card copy too (dot/NXCT=OUT/NXCT, nxcupd/SITE.TXT=OUT/SITE.TXT); a folder is
              copied whole (nxc=OUT/release/nxc-install/nxc: the games, for the list)
    --serve   DIR: that folder served on this computer for the run (tools/upd_test_site.py's OUT/site), in place
              of tools/dltest_serve.py
    --card    DIR: a host folder's tree put on the card copy too (a card as INSTALL.NEX leaves it: nxc/, dot/...)
    --extract DIR: JNext, after the run: the card copy's nxc, nxcupd, dot and nextzxos folders copied out to DIR
              (JNext writes the card copy itself; OverSpec keeps its writes in its own journal)
    --keep-card IMG: JNext: run on this card copy as it is (a second run after a first, or after a cut), nothing put
    --keep    keep the 1 GB card copy after the run (JNext: for a reopen with --keep-card); otherwise it is deleted
    --shots   N: with --command, OverSpec's picture saved every N frames (shot-FRAME.png in the work folder)
    --key     FRAME:KEY[:HOLD]: with --command, a key held HOLD frames (3) from that frame (OverSpec), as many as
              wanted; caps+6 holds both

The launcher's check in OverSpec, as the KS3 will run it (tools/upd_test_site.py OUT --no-serve first):

    python3 tools/dltest_emulators.py overspec --serve OUT/site --put dot/NXCT=OUT/NXCT \
        --put nxcupd/SITE.TXT=OUT/SITE.TXT --put nxc/INSTALLED.TXT=RECORD --command "nxct check" --command nxct \
        --shots 100 --key 1500:enter --frames 2500

Each run has a fresh OverSpec data folder (--data-dir), removed after."""
import argparse
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE = os.path.expanduser("~/Downloads/overspec-next-reference/26.11a/cspect-next-1gb-fat32s16.img")
ROM = os.path.expanduser("~/Dev_Projects/ZXNext_Tools/jnext/roms/nextboot.rom")
OVERSPEC = os.environ.get("OVERSPEC", os.path.expanduser("~/Dev_Projects/overspec/desktop/overspec"))
JNEXT = os.environ.get("JNEXT", os.path.expanduser("~/.local/bin/jnext"))
JNEXT_IMAGE = os.path.expanduser("~/Dev_Projects/ZXNext_Tools/jnext/roms/nextzxos-1gb-fat32fix.img")
OFFSET = 63 * 512                       # the image's FAT partition


def lan_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    finally:
        s.close()


def autoexec(lines):
    """c:/nextzxos/autoexec.bas: lines 10, 20 and on, each the text as typed (a dot command is not tokenised), run at
    boot."""
    prog = b""
    for k, line in enumerate([lines] if isinstance(lines, str) else lines):
        text = line.encode("latin-1") + b"\r"
        prog += struct.pack(">H", 10 * (k + 1)) + struct.pack("<H", len(text)) + text
    head = bytearray(128)
    head[0:11] = b"PLUS3DOS\x1a\x01\x00"
    head[11:15] = struct.pack("<I", 128 + len(prog))
    head[15] = 0
    head[16:22] = struct.pack("<HHH", len(prog), 10, len(prog))
    head[127] = sum(head[:127]) & 255
    return bytes(head) + prog


def card(image, scratch, files, command):
    """A private copy of the image with these files put on it and autoexec.bas running the command (a list: one line
    each)."""
    copy = os.path.join(scratch, "card.img")
    if subprocess.run(["cp", "--reflink=auto", image, copy]).returncode:
        shutil.copyfile(image, copy)
    at = "%s@@%d" % (copy, OFFSET)
    for dest, src in files:
        parts = dest.split("/")[:-1]
        for k in range(1, len(parts) + 1):                  # its folders made where missing
            subprocess.run(["mmd", "-i", at, "::/" + "/".join(parts[:k])], capture_output=True)
        if os.path.isdir(src):                              # a folder: copied whole, under its own name
            assert os.path.basename(src.rstrip("/")) == dest.split("/")[-1], (src, dest)
            subprocess.run(["mcopy", "-s", "-o", "-i", at, src.rstrip("/"), "::/" + "/".join(parts)], check=True)
        else:
            subprocess.run(["mcopy", "-o", "-i", at, src, "::/" + dest], check=True)
    bas = os.path.join(scratch, "autoexec.bas")
    with open(bas, "wb") as f:
        f.write(autoexec(["." + c for c in ([command] if isinstance(command, str) else command)]))
    subprocess.run(["mcopy", "-o", "-i", at, bas, "::/nextzxos/autoexec.bas"], check=True)
    subprocess.run(["mdel", "-i", at, "::/nextzxos/AUTOEXEC.1ST"], capture_output=True)   # (the first boot's welcome)
    return copy


class OverSpec:
    """One headless OverSpec over MCP (as tools/show_capture.py drives it), with its ESP8266 on, able to reach this
    computer, and a data folder of its own."""

    def __init__(self, binary, scratch, wifi=True):
        self.dir = tempfile.mkdtemp(prefix="overspec-", dir=scratch)
        args = [binary, "--headless", "--data-dir", self.dir, "--mcp"]
        if wifi:
            args += ["--esp-wifi", "--esp-wifi-local"]
        self.err = open(os.path.join(scratch, "overspec.log"), "wb")
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err)
        self.n = 0
        self.req("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                "clientInfo": {"name": "dltest_emulators", "version": "1"}})
        self.p.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.flush()

    def req(self, method, params):
        self.n += 1
        self.p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) +
                            "\n").encode())
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("OverSpec ended")
            m = json.loads(line)
            if m.get("id") == self.n:
                return m

    def text(self, name, **args):
        m = self.req("tools/call", {"name": name, "arguments": args}).get("result", {})
        texts = [c["text"] for c in m.get("content", []) if c.get("type") == "text"]
        if m.get("isError"):
            raise RuntimeError("%s: %s" % (name, " ".join(texts)))
        return "\n".join(texts)

    def screenshot(self, path):
        import base64
        m = self.req("tools/call", {"name": "screenshot", "arguments": {"scale": 1}}).get("result", {})
        data = next(c["data"] for c in m["content"] if c.get("type") == "image")
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=30)
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)


def symbols(sym_file):
    out = {}
    for line in open(sym_file):
        m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
        if m:
            out[m.group(1)] = int(m.group(2), 16) & 0xFFFF
    return out


def run_overspec(a, scratch, dltest, sym):
    files = card_files(a, dltest)
    command = a.command or ("dltest" + (" " + a.url if a.url else ""))
    image = card(a.image, scratch, files, command)
    o = OverSpec(a.overspec, scratch)
    try:
        print(o.text("nextzxos", image=image, rom=a.rom))
        if a.command:                                       # a command of the launcher's: pictures by frames
            keys = sorted((int(k.split(":")[0]), k.split(":")[1], int((k.split(":") + ["3"])[2])) for k in a.key)
            frame, step = 0, a.shots or 100
            while frame < a.frames:
                while keys and keys[0][0] <= frame:                 # FRAME:KEY[:HOLD]; caps+6: both held
                    _, key, hold = keys.pop(0)
                    o.text("keys", keys=key.split("+"), frames=hold)
                o.text("run", frames=step)
                frame += step
                if a.shots:
                    o.screenshot(os.path.join(scratch, "shot-%05d.png" % frame))
            print(o.text("status"))
            print("pictures: %s/shot-*.png" % scratch)
            return True
        stop = "$%04X" % sym["finish"] if sym else None       # DLTEST's end: its report is in RES then
        if stop:
            o.text("breakpoint", address=stop)
        frames, step, hit = 0, 250, False
        while frames < a.frames:
            if stop:
                said = o.text("continue", frames=step)
                frames += step
                if "breakpoint" in said.lower() or "stopped at" in said.lower():
                    title = bytes.fromhex(o.text("read_memory", address=sym["s_title"], length=8))
                    if title == b"NXC down":
                        hit = True
                        break
            else:
                o.text("run", frames=step)
                frames += step
        status = o.text("status")
        print(status)
        if hit:
            res = bytes.fromhex(o.text("read_memory", address=sym["RES"], length=900)).split(b"\0")[0]
            print("--- DLTEST's report (frames: about %d to here) ---" % frames)
            print(res.replace(b"\r", b"\n").decode("latin-1"))
            o.text("detach")
            o.text("run", frames=100)
        else:
            print("DLTEST did not reach its end in %d frames" % frames)
        o.screenshot(os.path.join(scratch, "end.png"))
        print("picture:", os.path.join(scratch, "end.png"))
    finally:
        o.close()
    return hit


def card_files(a, dltest):
    files = [("dot/DLTEST", dltest)]
    if a.card:
        for name in sorted(os.listdir(a.card)):
            files.append((name, os.path.join(a.card, name)))
    return files + [tuple(p.split("=", 1)) for p in a.put]


def run_jnext(a, scratch, dltest):
    command = a.command or ("dltest" + (" " + a.url if a.url else ""))
    if a.keep_card:
        image = a.keep_card
        bas = os.path.join(scratch, "autoexec.bas")
        with open(bas, "wb") as f:
            f.write(autoexec(["." + c for c in ([command] if isinstance(command, str) else command)]))
        subprocess.run(["mcopy", "-o", "-i", "%s@@%d" % (image, OFFSET), bas, "::/nextzxos/autoexec.bas"], check=True)
    else:
        image = card(a.image or JNEXT_IMAGE, scratch, card_files(a, dltest), command)
    args = [a.jnext, "--headless", "--esp", "--sdcard", image, "--delayed-automatic-exit-frames", str(a.frames)]
    if a.jnext_debug:                                       # its ESP's every line, in the work folder's jnext.log
        args += ["--log-level", "info,esp01=debug"]
    if a.shots:                                             # one picture, at that frame
        args += ["--delayed-screenshot", os.path.join(scratch, "shot-%05d.png" % a.shots),
                 "--delayed-screenshot-frames", str(a.shots)]
    print(" ".join(args))
    r = subprocess.run(args, capture_output=True, text=True, timeout=3600)
    with open(os.path.join(scratch, "jnext.log"), "w") as f:
        f.write(r.stdout + r.stderr)
    print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if "[esp01]" in l and "info" in l)[-2000:])
    at = "%s@@%d" % (image, OFFSET)
    print("card:", image)
    if a.extract:
        shutil.rmtree(a.extract, ignore_errors=True)
        os.makedirs(a.extract)
        for name in ("nxc", "nxcupd", "dot", "nextzxos"):
            subprocess.run(["mcopy", "-s", "-n", "-i", at, "::/" + name, a.extract], capture_output=True)
    if a.command:                                           # the launcher's: what it left in c:/nxcupd
        print(subprocess.run(["mdir", "-i", at, "::/nxcupd"], capture_output=True, text=True).stdout)
        print(subprocess.run(["mtype", "-i", at, "::/nxcupd/STATE.TXT"], capture_output=True, text=True).stdout)
        return True
    report = subprocess.run(["mtype", "-i", at, "::/nxcupd/DLTEST.TXT"], capture_output=True, text=True).stdout
    print("--- DLTEST's report (c:/nxcupd/DLTEST.TXT) ---")
    print(report.replace("\r", "\n") or "(none: DLTEST did not finish in %d frames)" % a.frames)
    return bool(report)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("emulator", choices=("overspec", "jnext"))
    ap.add_argument("--image")
    ap.add_argument("--jnext", default=JNEXT)
    ap.add_argument("--rom", default=ROM)
    ap.add_argument("--overspec", default=OVERSPEC)
    ap.add_argument("--url")
    ap.add_argument("--command", action="append")
    ap.add_argument("--put", action="append", default=[])
    ap.add_argument("--serve")
    ap.add_argument("--card")
    ap.add_argument("--extract")
    ap.add_argument("--keep-card")
    ap.add_argument("--jnext-debug", action="store_true")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--shots", type=int)
    ap.add_argument("--key", action="append", default=[])
    ap.add_argument("--dltest")
    ap.add_argument("--frames", type=int, default=30000)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--scratch")
    a = ap.parse_args()
    scratch = a.scratch or tempfile.mkdtemp(prefix="dltest-emu-")
    os.makedirs(scratch, exist_ok=True)
    sym = None
    dltest = a.dltest
    if not dltest:                                          # built here, with its symbols
        dltest = os.path.join(scratch, "DLTEST")
        sym_file = os.path.join(scratch, "dltest.sym")
        subprocess.run(["sjasmplus", "--nologo", "--raw=" + dltest, "--sym=" + sym_file, "dltest.asm"],
                       cwd=os.path.join(ROOT, "firmware"), check=True, capture_output=True)
        sym = symbols(sym_file)
    server = None
    if a.serve:
        code = ("import sys; sys.path.insert(0, %r); import nxc_update_ref as r; "
                "h = type('H', (r.SiteHandler,), {'root': %r, 'faults': {}, 'hits': [], "
                "'log_message': lambda s, f, *x: print(f %% x, flush=True)}); "
                "r.Server(('0.0.0.0', %d), h).serve_forever()") % (os.path.join(ROOT, "tools"),
                                                                    os.path.abspath(a.serve), a.port)
        server = subprocess.Popen([sys.executable, "-c", code], stdout=open(os.path.join(scratch, "serve.log"), "w"),
                                  stderr=subprocess.STDOUT)
    elif a.url is None and not a.command:
        a.url = "http://%s:%d/dltest.bin" % (lan_address(), a.port)
        server = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "dltest_serve.py"), "--port",
                                   str(a.port)], stdout=open(os.path.join(scratch, "serve.log"), "w"))
    if server:
        for _ in range(300):                                # until it listens
            try:
                socket.create_connection(("127.0.0.1", a.port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.1)
    elif a.url == "live":
        a.url = None
    try:
        t = time.time()
        if a.emulator == "jnext":
            ok = run_jnext(a, scratch, dltest)
        else:
            a.image = a.image or IMAGE
            ok = run_overspec(a, scratch, dltest, sym)
        print("(%.0f s of this computer's time; the work folder %s)" % (time.time() - t, scratch))
    finally:
        copy = os.path.join(scratch, "card.img")              # (1 GB a run: not kept unless asked)
        if not a.keep and os.path.exists(copy):
            os.remove(copy)
        if server:
            server.terminate()
            server.wait(timeout=10)
            print(open(os.path.join(scratch, "serve.log")).read())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
