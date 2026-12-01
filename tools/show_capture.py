#!/usr/bin/env python3
"""Makes the launcher's gameplay clips and clash wipes (spec/SHOW-FORMAT.md) from our recordings, on the build machine.

    show_capture.py [NAME...] --work DIR [--games tools/show_games.json] [--picks tools/show_picks.json]
                    [--reference DIR] [--overspec PATH]

For each game in the games file (all, or the NAMEs given):

1. builds the patch on the reference copy of the game (tools/nxc.py --bare; its Enhanced colours too where it has them);
2. replays the game's RZX recording with SkoolKit, reading for every frame which keys the game found held, how much of
   the screen changed and how much of it is black;
3. picks the stretches to capture (the most movement, no still menus, scene cuts or black screens);
4. plays the recording in OverSpec for the original's pictures, and drives the patched build in OverSpec, from its first
   instruction, with the same keys each frame for NexClash's; both are OverSpec's own display, the Spectrum's 256x192
   cut out 1:1, so the Next's sprites and layers are in NexClash's;
5. checks the two are at the same instant: every few frames the game's memory outside the screen, the stack and the
   bytes the patch changes must match the recording's. A stretch that does not is never used;
6. chooses the reel (its stretch and a 160x120 crop that follows the action), the wipe's instant (where the original
   and NexClash differ most in cells a figure shares with scenery) and the live wipe's stretch; tools/show_picks.json
   replaces any of them by hand;
7. writes WORK/sources/<name>.<kind>/ (show.json and the frames) for `show_pack.py encode`, and WORK/<name>/capture.npz
   and pick.json for tools/show_preview.py.

The builds, the recordings' memory and the full frames stay in WORK: game data, never committed or published. Only the
source folders' cropped frames go on, and show_pack.py takes nothing else. Needs SkoolKit 10.1, Pillow, numpy and
OverSpec (headless, a new data folder for each run), for example:

    uv run --with skoolkit==10.1 --with pillow --with numpy python3 tools/show_capture.py --work ~/nxc-show-work
"""
import argparse, base64, io, json, os, re, shutil, subprocess, sys, tempfile, time, zlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import show_pack as S  # noqa: E402

PW, PH = S.PANEL_W, S.PANEL_H
ROWS = {0xFE: ['caps', 'z', 'x', 'c', 'v'], 0xFD: ['a', 's', 'd', 'f', 'g'], 0xFB: ['q', 'w', 'e', 'r', 't'],
        0xF7: ['1', '2', '3', '4', '5'], 0xEF: ['0', '9', '8', '7', '6'], 0xDF: ['p', 'o', 'i', 'u', 'y'],
        0xBF: ['enter', 'l', 'k', 'j', 'h'], 0x7F: ['space', 'symbol', 'm', 'n', 'b']}
STICK = ((1, 'right'), (2, 'left'), (4, 'down'), (8, 'up'), (16, 'fire'))
CHECK = 10                  # frames between two memory checks
STRICT, LOOSE = 16, 128     # bytes of game memory that may differ: in step (a wipe's two sides), nearly (a reel)
MAX_FRAMES = 40000          # of a recording, at most
RESYNC = 10                 # frames between two chances to resync in a wipe's stretch (a multiple of CHECK)
SECONDS = 6                 # a reel and a live wipe, at 50 Hz
DEAD_X, DEAD_Y, GLIDE = 28, 20, 2   # the crop holds while the action stays this near its centre, else glides 2 px a frame


def say(*a):
    print(*a, flush=True)


# ---- the screen's addresses, for SkoolKit's memory

def _line_addresses():
    out = np.zeros((192, 32), dtype=np.int32)
    for y in range(192):
        for c in range(32):
            out[y, c] = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | c
    return out


LINE_AT = _line_addresses()


def cell_maps(scr):
    """A 6,912-byte screen -> (bitmap as 192x32 bytes, attributes as 24x32)."""
    a = np.frombuffer(scr, dtype=np.uint8)
    return a[LINE_AT], a[6144:6912].reshape(24, 32)


# ---- the recording: keys, movement and memory, by SkoolKit

class Scan:
    """One pass over an RZX. keys[k], joy[k]: what frame k (1-based, as OverSpec counts frames run) read; moved[k]:
    the 8x8 cells that changed in it (24x32 bools); dark[k]: the share of cells that are black; game memory and SP
    every ram_every frames (memory(k), sp[k], regs[k], SkoolKit's register list); start_pc, start_ram, start_regs:
    the recording's first snapshot (48K)."""

    def __init__(self, rzx, ram_every=0, stop=None):
        import skoolkit.rzxplay as rp
        from skoolkit.snapshot import Snapshot
        from types import SimpleNamespace
        self.keys, self.joy, self.moved, self.dark, self.ram, self.sp, self.regs = [None], [None], [None], [0.0], {}, {}, {}
        reads, prev = [], [None]
        scan = self
        stop = stop or 10 ** 9

        class Tracer(rp.RZXTracer):
            def read_port(self, registers, port):
                v = super().read_port(registers, port)
                reads.append((port, v))
                return v

        class Screen:
            def draw(self, scr, frame, border):
                k = len(scan.keys)
                scan.keys.append(None)
                scan.keys[k], j = frame_keys(reads)
                scan.joy.append(j)
                reads.clear()
                bm, at = cell_maps(bytes(scr))
                if prev[0] is None:
                    scan.moved.append(np.ones((24, 32), dtype=bool))
                else:
                    pb, pa = prev[0]
                    scan.moved.append((bm != pb).reshape(24, 8, 32).any(axis=1) | (at != pa))
                prev[0] = (bm, at)
                blank = (bm.reshape(24, 8, 32) == 0).all(axis=1)
                ink, paper = at & 7, (at >> 3) & 7
                scan.dark.append(float(((paper == 0) & ((ink == 0) | blank)).mean()))
                if ram_every and k % ram_every == 0:
                    scan.ram[k] = zlib.compress(cpu_view(ctx.simulator.memory), 1)
                    scan.sp[k] = ctx.simulator.registers[12]
                    scan.regs[k] = list(ctx.simulator.registers[:29])
                return k < stop

        old = rp.RZXTracer
        rp.RZXTracer = Tracer
        try:
            blocks = rp.parse_rzx(rzx)
            ctx = rp.RZXContext(Screen())
            for b in blocks:
                if isinstance(b.obj, rp.InputRecording):
                    ctx.total_frames += len(b.obj.frames)
            opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=0, force=False)
            first = None
            for b in blocks:
                if isinstance(b.obj, Snapshot):
                    if first is not None:
                        break           # a later snapshot starts another part: the first part only
                    first = b.obj
                rp.process_block(b.obj, opts, 0, ctx)
                if ctx.stop or len(self.keys) > stop:
                    break
        except Exception as e:          # SkoolKit's desync: the frames before it stand
            if 'port reading' not in str(e).lower():
                raise
            say('  the recording loses step at frame %d: %d frames used' % (len(self.keys), len(self.keys) - 1))
        finally:
            rp.RZXTracer = old
        self.frames = len(self.keys) - 1
        self.start_pc, self.start_ram, self.start_regs = snapshot_state(first)

    def memory(self, k):
        return zlib.decompress(self.ram[k])


def cpu_view(memory):
    """0x4000-0xFFFF as the processor sees it: a 48K list, or a 128K Memory's banks 5, 2 and the one paged in."""
    if hasattr(memory, 'banks'):
        return bytes(memory.memory[1]) + bytes(memory.memory[2]) + bytes(memory.memory[3])
    return bytes(memory[0x4000:0x10000])


def snapshot_state(snap):
    """A SkoolKit snapshot -> (PC, 0x4000-0xFFFF as the processor sees it, its registers as SkoolKit lists them)."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    ram = bytes(snap.ram(-1))
    regs = list(from_snapshot(Simulator, snap).registers[:29])
    if len(ram) == 0x20000:
        bank = [ram[i * 0x4000:(i + 1) * 0x4000] for i in range(8)]
        ram = bank[5] + bank[2] + bank[snap.out7ffd & 7]
    return snap.pc, ram[:0xC000], regs


def target_state(path):
    """The patch's target snapshot (a .z80 or .sna) -> snapshot_state; None for a tape."""
    from skoolkit.snapshot import Snapshot
    if not path.lower().endswith(('.z80', '.sna')):
        return None
    return snapshot_state(Snapshot.get(path))


def frame_keys(reads):
    """A frame's port reads -> (keys held, Kempston bits or None): each keyboard half-row as the game last read it."""
    rows, j = {}, None
    for p, v in reads:
        if p & 0xFF == 0x1F:
            j = v & 0x1F
        elif p & 1 == 0:
            sel = [r for r in ROWS if (p >> 8) & (r ^ 0xFF) == 0]
            pressed = ~v & 0x1F
            if len(sel) == 1:
                rows[sel[0]] = pressed
            elif pressed == 0:
                for r in sel:
                    rows.setdefault(r, 0)
    keys = sorted(ROWS[r][i] for r, bits in rows.items() for i in range(5) if bits >> i & 1)
    return keys, j


# ---- OverSpec, by its MCP server on stdin and stdout

class OverSpec:
    """One headless OverSpec with a data folder of its own, removed after."""

    def __init__(self, binary, scratch):
        self.dir = tempfile.mkdtemp(prefix='overspec-', dir=scratch)
        self.p = subprocess.Popen([binary, '--headless', '--data-dir', self.dir, '--mcp'], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = 0
        self.req('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
                                'clientInfo': {'name': 'show_capture', 'version': '1'}})
        self.p.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.flush()

    def req(self, method, params):
        self.n += 1
        self.p.stdin.write((json.dumps({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params}) +
                            '\n').encode())
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('OverSpec ended')
            m = json.loads(line)
            if m.get('id') == self.n:
                return m

    def call(self, name, **args):
        m = self.req('tools/call', {'name': name, 'arguments': args}).get('result', {})
        texts = [c['text'] for c in m.get('content', []) if c.get('type') == 'text']
        if m.get('isError'):
            raise RuntimeError('%s: %s' % (name, ' '.join(texts)))
        return m

    def text(self, name, **args):
        return '\n'.join(c['text'] for c in self.call(name, **args)['content'] if c.get('type') == 'text')

    def picture(self, native):
        from PIL import Image
        m = self.call('screenshot', native=True) if native else self.call('screenshot', scale=1)
        data = next(c['data'] for c in m['content'] if c.get('type') == 'image')
        return np.asarray(Image.open(io.BytesIO(base64.b64decode(data))).convert('RGB'))

    def memory(self, lo=0x4000, hi=0x10000):
        out = bytearray()
        for a in range(lo, hi, 4096):
            out += bytes.fromhex(self.text('read_memory', address=a, length=min(4096, hi - a)))
        return bytes(out)

    def write(self, address, data):
        for i in range(0, len(data), 2048):
            self.text('write_memory', address=address + i, bytes=data[i:i + 2048].hex())

    def set_registers(self, r):
        """SkoolKit's register list -> the stopped machine's registers, but I and the interrupt mode, which stay the
        build's own (a build may move the interrupt vectors: 3D Stock Car's does), and the interrupt flip-flops."""
        pairs = {'af': (0, 1), 'bc': (2, 3), 'de': (4, 5), 'hl': (6, 7), 'ix': (8, 9), 'iy': (10, 11),
                 "af'": (16, 17), "bc'": (18, 19), "de'": (20, 21), "hl'": (22, 23)}
        for name, (hi, lo) in pairs.items():
            self.text('set_register', register=name, value=r[hi] << 8 | r[lo])
        for name, i in (('sp', 12), ('r', 15), ('pc', 24)):
            self.text('set_register', register=name, value=r[i])

    def pc_sp(self):
        t = self.text('registers')
        return int(re.search(r'PC ([0-9A-F]{4})', t).group(1), 16), int(re.search(r'SP ([0-9A-F]{4})', t).group(1), 16)

    def step(self, keys, joy):
        if keys:
            self.text('keys', keys=keys, frames=1)
        elif joy:
            self.text('joystick', directions=[n for b, n in STICK if joy & b], frames=1)
        else:
            self.text('run', frames=1)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=30)
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)


def to_index(rgb):
    """OverSpec's RGB picture -> the launcher's palette indices (show_pack.index_of, every pixel at once)."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    i = ((r >> 5) << 5 | (g >> 5) << 2 | (b >> 6)).astype(np.uint8)
    i[i == S.TRANSPARENT] = S.TRANSPARENT_TO
    return i


def next_screen(rgb):
    """The Next's whole display (640x512, each pixel twice) -> the Spectrum's 256x192, 1:1."""
    return to_index(rgb[64:448:2, 64:576:2])


CLASSIC = np.zeros(256, dtype=np.uint8)
CLASSIC[255], CLASSIC[215] = 255, 182          # OverSpec's classic Spectrum: 215 for a colour not bright; the Next's 182


def classic_screen(rgb):
    """A classic Spectrum's picture (320x240, its border 32 and 24) -> 256x192 in the Next's ULA colours."""
    part = rgb[24:216, 32:288]
    return to_index(CLASSIC[part])


# ---- the stretches worth showing

def window_scores(scan, length, ok, skip=0):
    """Each start frame (1-based) -> how good the stretch from it is: the cells that move, in the best 20x15 cells,
    less a stretch with a scene cut, black screens or a still second. Only stretches whose every frame is ok."""
    n = scan.frames
    moved = np.zeros((n + 1, 24, 32), dtype=np.uint8)
    for k in range(1, n + 1):
        moved[k] = scan.moved[k]
    total = moved.reshape(n + 1, -1).sum(axis=1)
    cut = total > 0.6 * 768
    dark = np.array(scan.dark)
    still = total == 0
    keys = np.array([bool(scan.keys[k] or scan.joy[k]) if k else False for k in range(n + 1)])
    out = {}
    first = max(1, skip + 1)
    bad_before = np.concatenate(([0], np.cumsum(~ok[1:n + 1])))     # frames not ok up to each frame
    m = moved[first:first + length].sum(axis=0, dtype=np.int32)
    for s in range(first, n - length + 2, 5):
        e = s + length
        if s > first:                                      # the sum slides on by 5 frames
            m += moved[e - 5:e].sum(axis=0, dtype=np.int32) - moved[s - 5:s].sum(axis=0, dtype=np.int32)
        if bad_before[e - 1] - bad_before[s - 1]:
            continue
        sat = np.minimum(m, 0.6 * length)                  # a cell flickering every frame counts no more than one moving
        win = max(sat[y:y + 15, x:x + 20].sum() for y in range(0, 10, 3) for x in range(0, 13, 4))
        runs = np.convolve(still[s:e].astype(int), np.ones(50, dtype=int), 'valid')
        bad = cut[s + 1:e].sum() * 4000 + (dark[s:e] > 0.85).sum() * 400 + (runs >= 50).sum() * 40
        out[s] = win * (0.5 + keys[s:e].mean()) - bad
    return out


def candidates(scores, length, count):
    """The best stretches that do not overlap."""
    picked = []
    for s, v in sorted(scores.items(), key=lambda kv: -kv[1]):
        if v <= 0:
            break
        if all(abs(s - p) >= length for p, _ in picked):
            picked.append((s, v))
        if len(picked) == count:
            break
    return sorted(picked)


# ---- capturing

def build(cfg, ref, work, colours):
    """The patched .nex (bare): the default build, or with the patch's Enhanced colours option."""
    out = os.path.join(work, '%s_%s.nex' % (cfg['name'], 'enhanced' if colours else 'default'))
    args = [sys.executable, os.path.join(HERE, 'nxc.py'), os.path.join(ROOT, 'patches', cfg['folder'], cfg['patch']),
            os.path.join(ref, cfg['game'])] + ['--also=' + os.path.join(ref, t) for t in cfg.get('also', [])]
    args += ['--bare', '-o', out] + (cfg.get('enhanced', []) if colours else [])
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode or not os.path.isfile(out):
        raise RuntimeError('nxc.py: %s' % (r.stderr or r.stdout)[-400:])
    return out


def teleport(o, ram, regs, mask, have=None):
    """Put the stopped patched build at a state of the original: its game memory (above the screen when have is the
    build's own memory: the screen and figures stay the build's), and its registers, but for the bytes the patch
    changes."""
    have = have if have is not None else o.memory()
    a, b = np.frombuffer(have, dtype=np.uint8), np.frombuffer(ram, dtype=np.uint8)
    d = (a != b) & ~mask
    idx = np.nonzero(d)[0]
    if len(idx):
        breaks = np.nonzero(np.diff(idx) > 4)[0]
        for s0, e0 in zip(np.concatenate(([0], breaks + 1)), np.concatenate((breaks, [len(idx) - 1]))):
            lo, hi = int(idx[s0]), int(idx[e0]) + 1
            o.write(0x4000 + lo, bytes(b[lo:hi]))
    o.set_registers(regs)
    return len(idx)


def drive(os_bin, nex, scan, pic_frames, check_frames, scratch, target=None, resync=(), strict=STRICT):
    """Drive the patched build with the recording's keys -> ({frame: 192x256 indices}, {frame: differing bytes of game
    memory}, how many bytes the patch changes, the frames it was put back in step at). target: the patch's target
    snapshot state when the recording starts from another one: the build is then put at the recording's start. resync:
    frames after which, where the build is out of step (more than strict bytes differ) and its PC and SP are the
    original's, its game memory and registers are set to the original's (the screen and the live stack stay its own:
    a hook may have its own return address there, as 3D Stock Car's do)."""
    o = OverSpec(os_bin, scratch)
    try:
        o.text('load', path=nex, stopped=1)
        o.text('pause')
        pc0, ram0 = (target[0], target[1]) if target else (scan.start_pc, scan.start_ram)
        o.text('breakpoint', address=pc0)
        mask = None
        for _ in range(6):
            o.text('continue', frames=4000)
            have = o.memory()
            diff = np.frombuffer(have, dtype=np.uint8) != np.frombuffer(ram0, dtype=np.uint8)
            if diff[0x1B00:].sum() < 0x1000:
                mask = diff
                break
        if mask is None:
            raise RuntimeError("the build never reaches its start (%04X)" % pc0)
        if target:
            mask = mask.copy()
            mask[:0x1B00] = False                   # the recording's start screen is put on the build's too
            teleport(o, scan.start_ram, scan.start_regs, mask, have)
        o.text('pause')
        o.text('detach')
        pics, diffs, synced = {}, {}, []
        last = max(max(pic_frames, default=0), max(check_frames, default=0))
        game = mask.copy()
        game[:0x1B00] = True                        # a resync leaves the screen alone
        for k in range(1, last + 1):
            o.step(scan.keys[k], scan.joy[k])
            if k in resync and k in scan.regs:
                have = o.memory()
                if game_diff(have, scan.memory(k), scan.sp[k], mask) > strict:
                    o.text('break')
                    pc, sp = o.pc_sp()
                    if (pc, sp) == (scan.regs[k][24], scan.regs[k][12]):
                        keep = game.copy()
                        keep[max(0, sp - 0x4000 - 32):sp - 0x4000 + 64] = True
                        teleport(o, scan.memory(k), scan.regs[k], keep, have)
                        synced.append(k)
                    o.text('pause')
                    o.text('detach')
            if k in pic_frames:
                pics[k] = next_screen(o.picture(True))
            if k in check_frames and k in scan.ram:
                diffs[k] = game_diff(o.memory(), scan.memory(k), scan.sp[k], mask)
        return pics, diffs, int(mask[0x1B00:].sum()), synced
    finally:
        o.close()


def game_diff(ram, want, sp, mask):
    """Bytes of game memory (above the screen) that differ, but for those the patch changed, the stack's dead area and
    whole buffers (a run of 512 bytes or more, gaps of up to 8 bytes inside it): a build may use a buffer of the game's
    in its own way (Green Beret's Enhanced build, 0x8002-0x87FE), while a game out of step differs everywhere."""
    a, b = np.frombuffer(ram, dtype=np.uint8), np.frombuffer(want, dtype=np.uint8)
    d = (a != b) & ~mask
    d[:0x1B00] = False
    lo, hi = max(0, sp - 0x4000 - 256), max(0, sp - 0x4000 + 16)
    d[lo:hi] = False
    idx = np.nonzero(d)[0]
    if not len(idx):
        return 0
    breaks = np.nonzero(np.diff(idx) > 8)[0]
    starts = np.concatenate(([0], breaks + 1))
    ends = np.concatenate((breaks, [len(idx) - 1]))
    return int(sum(e - s + 1 for s, e in zip(starts, ends) if idx[e] - idx[s] < 512))


def capture_original(os_bin, rzx, frames, scan, scratch):
    """The recording played in OverSpec -> ({frame: 192x256 indices}, {frame: bytes that differ from SkoolKit's}), frame
    k after k records, as SkoolKit counts. Stops where OverSpec leaves the replay (a record that no longer fits)."""
    o = OverSpec(os_bin, scratch)
    try:
        o.text('load', path=rzx)
        o.text('pause')
        at = int(re.search(r'record (\d+)', o.text('status')).group(1))
        pics, diffs = {}, {}
        for k in sorted(frames):
            if k < at:
                raise RuntimeError('the replay ran past frame %d before it could be paused' % k)
            if k > at:
                o.text('run', frames=k - at)
                at = k
            if k in scan.ram:
                st = o.text('status')
                m = re.search(r'replay: playing, record (\d+)', st)
                if not m or int(m.group(1)) != k:
                    say('  OverSpec left the replay by frame %d (%s)' % (k, st.split('replay: ')[-1].split('\n')[0]))
                    break
                diffs[k] = game_diff(o.memory(), scan.memory(k), scan.sp[k], np.zeros(0xC000, dtype=bool))
            pics[k] = classic_screen(o.picture(False))
        return pics, diffs
    finally:
        o.close()


# ---- choosing the crop and the wipe

def track_crop(pics, frames, start=None):
    """A 160x120 crop for each frame that follows the action: the centre of what moves, smoothed; the crop holds while
    that stays near its centre and glides towards it when it does not."""
    cx, cy, track = None, None, []
    sx = sy = None
    for i, k in enumerate(frames):
        prev = pics[frames[i - 1]] if i else pics[k]
        moving = pics[k] != prev
        if moving.sum() > 20 and moving.mean() < 0.5:
            ys, xs = np.nonzero(moving)
            mx, my = xs.mean(), ys.mean()
            sx = mx if sx is None else sx * 0.9 + mx * 0.1
            sy = my if sy is None else sy * 0.9 + my * 0.1
        track.append((sx, sy))
    known = [t for t in track if t[0] is not None]
    if not known:
        return [start or ((256 - PW) // 2, (192 - PH) // 2)] * len(frames)
    if start:
        cx, cy = start[0] + PW / 2, start[1] + PH / 2
    else:
        cx = float(np.median([t[0] for t in known[:50]]))
        cy = float(np.median([t[1] for t in known[:50]]))
    out = []
    for tx, ty in track:
        if tx is not None:
            if abs(tx - cx) > DEAD_X:
                cx += max(-GLIDE, min(GLIDE, tx - cx - np.sign(tx - cx) * DEAD_X))
            if abs(ty - cy) > DEAD_Y:
                cy += max(-GLIDE, min(GLIDE, ty - cy - np.sign(ty - cy) * DEAD_Y))
        x = int(round(min(max(cx - PW / 2, 0), 256 - PW)))
        y = int(round(min(max(cy - PH / 2, 0), 192 - PH)))
        cx, cy = x + PW / 2, y + PH / 2
        out.append((x, y))
    return out


def clash_map(orig, nex):
    """Per 8x8 cell, how much the clash shows: pixels that differ, counted in full where a figure shares the cell with
    scenery (part of the cell differs) and a third where the whole cell changed colour."""
    d = (orig != nex).reshape(24, 8, 32, 8).sum(axis=(1, 3)).astype(np.float32)
    return np.where(d >= 60, d / 3, d)


def best_crop(cells):
    """The 20x15-cell crop with the most clash (cell-aligned) -> (x, y, score)."""
    best = (0, 0, -1.0)
    for y in range(0, 10):
        for x in range(0, 13):
            v = float(cells[y:y + 15, x:x + 20].sum())
            if v > best[2]:
                best = (x * 8, y * 8, v)
    return best


# ---- the source folders

def write_source(path, meta, frames):
    from PIL import Image
    if os.path.exists(path):
        shutil.rmtree(path)
    os.makedirs(path)
    lut = np.array([S.rgb_of(i) for i in range(256)], dtype=np.uint8)
    for i, f in enumerate(frames):
        Image.fromarray(lut[f]).save(os.path.join(path, '%04d.png' % i))
    meta = dict(meta, frames=len(frames), width=frames[0].shape[1], height=frames[0].shape[0])
    with open(os.path.join(path, 'show.json'), 'w') as f:
        json.dump(meta, f, indent=1)


def divider(frame, x, width=PW):
    """The wipe's divider at column x: two ivory columns with a black one each side."""
    out = frame.copy()
    for dx, c in ((-2, 0x00), (-1, 0xFF), (0, 0xFF), (1, 0x00)):
        if 0 <= x + dx < width:
            out[:, x + dx] = c
    return out


def divider_at(t, style):
    """The divider's column at time t (0 to 1 of the loop): 'sweep' holds the original, sweeps right to NexClash,
    holds it and sweeps back; 'split' slides to and fro across the middle."""
    if style == 'split':
        return int(round(PW / 2 + PW * 0.3 * np.sin(2 * np.pi * t)))
    for a, b, x0, x1 in ((0, 0.15, 0, 0), (0.15, 0.45, 0, PW), (0.45, 0.6, PW, PW), (0.6, 0.9, PW, 0), (0.9, 1.01, 0, 0)):
        if a <= t < b:
            return int(round(x0 + (x1 - x0) * (t - a) / (b - a)))
    return 0


def live_wipe(orig, nex, style='sweep'):
    """Both builds playing in step, the divider moving: NexClash left of it, the original right."""
    out = []
    for i in range(len(orig)):
        x = divider_at(i / len(orig), style)
        f = orig[i].copy()
        f[:, :x] = nex[i][:, :x]
        out.append(divider(f, x) if 0 < x < PW else f)
    return out


# ---- one game

def loading_picture(nex, cfg, ref, work):
    """The game's loading picture as the launcher's panel draws it (nxc_launcher.py picture), for the previews:
    the patch's own (SCR1) or 6,912 bytes at the offset GAMES.TXT gives in the game file. None for neither."""
    import nxc, nxc_launcher
    with open(nex, 'rb') as f:
        d = f.read()
    screen = nxc.nex_screen(d) if d[10] & 2 else None
    if screen is None:
        with open(os.path.join(ROOT, 'patches', cfg['folder'], cfg['patch']), 'rb') as f:
            off = nxc.text_fields(f.read(), b'INF1').get('build_screen', '')
        if off.isdigit():
            with open(os.path.join(ref, cfg['game']), 'rb') as f:
                screen = f.read()[int(off):int(off) + 6912]
    path = os.path.join(work, 'loading.npy')
    if screen and len(screen) >= 6912:
        np.save(path, np.array([list(r) for r in nxc_launcher.picture(screen[:6912])], dtype=np.uint8))
    elif os.path.exists(path):
        os.remove(path)


def longest_run(frames):
    """The longest run of consecutive frames."""
    best, cur = [], []
    for k in frames:
        cur = cur + [k] if cur and k == cur[-1] + 1 else [k]
        if len(cur) > len(best):
            best = cur
    return best


def step_ok(diffs, n, limit):
    """Frame k (1..n) is in step when the checks either side of it are within limit."""
    ok = np.zeros(n + 2, dtype=bool)
    ks = sorted(diffs)
    for a, b in zip(ks, ks[1:]):
        if diffs[a] <= limit and diffs[b] <= limit:
            ok[a:b + 1] = True
    return ok


def run_game(cfg, pick, a):
    name = cfg['name']
    work = os.path.join(a.work, name)
    os.makedirs(work, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix='show-', dir=a.work)
    t0 = time.time()
    try:
        rzx = os.path.join(a.reference, pick.get('rzx', cfg['rzx']))
        length = int(pick.get('seconds', cfg.get('seconds', SECONDS)) * 50)
        say('%s: scanning %s' % (name, os.path.basename(rzx)))
        scan = Scan(rzx, ram_every=CHECK, stop=pick.get('stop', cfg.get('stop', MAX_FRAMES)))
        build_name = 'enhanced' if cfg.get('enhanced') else 'default'
        nex = build(cfg, a.reference, scratch, bool(cfg.get('enhanced')))
        loading_picture(nex, cfg, a.reference, work)
        target = target_state(os.path.join(a.reference, cfg['game']))
        if target and target[1] is not None and target[0] == scan.start_pc and np.count_nonzero(
                np.frombuffer(target[1], dtype=np.uint8)[0x1B00:] != np.frombuffer(scan.start_ram,
                                                                                    dtype=np.uint8)[0x1B00:]) < 0x100:
            target = None                           # the recording starts where the build does
        say('  %d frames; driving the %s build in OverSpec%s, checking its memory every %d frames' % (
            scan.frames, build_name, ', put at the recording\'s start' if target else '', CHECK))
        _, diffs, masked, _ = drive(a.overspec, nex, scan, set(), set(scan.ram), scratch, target)
        values = sorted(diffs.values())
        floor = values[len(values) // 20] if values else 0
        strict, loose = max(STRICT, floor + STRICT), max(LOOSE, floor + LOOSE)
        sok, lok = step_ok(diffs, scan.frames, strict), step_ok(diffs, scan.frames, loose)
        say('  in step (within %d bytes) %d%% of frames, nearly (within %d) %d%%; the patch changes %d bytes' % (
            strict, 100 * sok.mean(), loose, 100 * lok.mean(), masked))
        skip = pick.get('skip', cfg.get('skip', 0))
        reel_w = candidates(window_scores(scan, length, lok, skip), length, 2)
        wipe_w = candidates(window_scores(scan, length, lok, skip), length, 3)
        if pick.get('reel', {}).get('start'):
            reel_w = [(pick['reel']['start'], 1.0)]
        if pick.get('wipe_reel', {}).get('start'):
            wipe_w = [(pick['wipe_reel']['start'], 1.0)]
        if pick.get('wipe', {}).get('frame'):
            wipe_w.append((max(1, pick['wipe']['frame'] - 25), 0.0))
        if not reel_w:
            raise RuntimeError('no stretch of %d s with movement stays nearly in step' % (length // 50))
        spans = {s: [k for k in range(s, min(s + length, scan.frames + 1))] for s, _ in reel_w + wipe_w}
        frames = sorted({k for v in spans.values() for k in v})
        resync = set()
        for s, _ in wipe_w:                         # put back in step before each wipe stretch and through it
            first = max(CHECK, (s - 2 * CHECK) // CHECK * CHECK)
            resync.update(range(first, s + length, RESYNC))
        say('  reel stretches %s; wipe stretches %s' % (', '.join('%d' % s for s, _ in reel_w),
                                                         ', '.join('%d' % s for s, _ in wipe_w) or 'none'))
        npics, diffs2, _, synced = drive(a.overspec, nex, scan, set(frames), {k for k in frames if k in scan.ram},
                                         scratch, target, resync, strict)
        sok2 = step_ok(diffs2, scan.frames, strict)
        say('  put back in step %d times (%d chances); in step after: %d%% of the captured frames' % (
            len(synced), len(resync), 100 * np.mean([sok2[k] for k in frames])))
        sok = sok2
        opics, odiffs = capture_original(a.overspec, rzx, set(frames), scan, scratch)
        if max(odiffs.values(), default=0):
            say('  OverSpec plays the recording %d bytes away from SkoolKit' % max(odiffs.values()))
        result = {'name': name, 'frames': scan.frames, 'build': build_name, 'masked': masked, 'strict': strict,
                  'loose': loose, 'in_step': round(float(step_ok(diffs, scan.frames, strict).mean()), 3),
                  'nearly': round(float(lok.mean()), 3), 'reel_windows': reel_w, 'wipe_windows': wipe_w,
                  'teleported': bool(target), 'resynced': len(synced), 'resync_asked': len(resync)}
        # the reel: the best stretch nearly in step, its crop following the action
        reel_frames = [k for k in spans[reel_w[0][0]] if k in npics]
        crop = pick.get('reel', {}).get('crop')
        crops = [tuple(crop)] * len(reel_frames) if crop else track_crop(npics, reel_frames)
        # the wipe: the instant, in step, where the clash shows most; the live wipe: the stretch in step with most
        scored = [best_crop(clash_map(opics[k], npics[k])) + (k,) for k in frames if sok[k] and k in opics]
        if pick.get('wipe', {}).get('frame'):
            k = pick['wipe']['frame']
            wipe = best_crop(clash_map(opics[k], npics[k])) + (k,)
        else:
            wipe = max(scored, key=lambda t: t[2]) if scored else None
        if wipe and pick.get('wipe', {}).get('crop'):
            wipe = tuple(pick['wipe']['crop']) + wipe[2:]
        lw = None
        for s, _ in wipe_w:
            span = longest_run([k for k in spans[s] if k in opics and sok[k]])
            if len(span) < 4 * 50:
                continue
            x, y, v = best_crop(sum(clash_map(opics[k], npics[k]) for k in span[::5]))
            if lw is None or v > lw[2]:
                lw = (x, y, v, span)
        if lw and pick.get('wipe_reel', {}).get('crop'):
            lw = tuple(pick['wipe_reel']['crop']) + lw[2:]
        result.update(reel={'start': reel_frames[0], 'frames': len(reel_frames), 'crop': list(crops[0]),
                            'moves': sum(1 for i in range(1, len(crops)) if crops[i] != crops[i - 1])},
                      wipe={'frame': wipe[3], 'crop': [wipe[0], wipe[1]], 'score': round(wipe[2])} if wipe else None,
                      wipe_reel={'start': lw[3][0], 'frames': len(lw[3]), 'crop': [lw[0], lw[1]]} if lw else None)
        src = os.path.join(a.work, 'sources')
        base = {'folder': cfg['folder'], 'patch': cfg['patch'], 'fps': 50}
        where = 'OverSpec, %s' % os.path.basename(rzx)
        reel_pics = [npics[k][y:y + PH, x:x + PW] for k, (x, y) in zip(reel_frames, crops)]
        write_source(os.path.join(src, name + '.reel'), dict(base, type='reel', build=build_name, origin='%s, frames '
                                                             '%d-%d' % (where, reel_frames[0], reel_frames[-1])), reel_pics)
        for kind in ('wipe', 'wipe_reel'):
            if os.path.isdir(os.path.join(src, name + '.' + kind)):
                shutil.rmtree(os.path.join(src, name + '.' + kind))
        if wipe:
            x, y, _, k = wipe
            write_source(os.path.join(src, name + '.wipe'), dict(base, type='wipe', build='both',
                                                                 origin='%s, frame %d' % (where, k)),
                         [opics[k][y:y + PH, x:x + PW], npics[k][y:y + PH, x:x + PW]])
        if lw:
            x, y, _, span = lw
            write_source(os.path.join(src, name + '.wipe_reel'),
                         dict(base, type='wipe_reel', build='both', origin='%s, frames %d-%d' % (where, span[0],
                                                                                                 span[-1])),
                         live_wipe([opics[k][y:y + PH, x:x + PW] for k in span],
                                   [npics[k][y:y + PH, x:x + PW] for k in span]))
        keep = sorted(set(reel_frames) | ({wipe[3]} if wipe else set()) | (set(lw[3]) if lw else set()))
        np.savez_compressed(os.path.join(work, 'capture.npz'), frames=np.array(keep),
                            original=np.stack([opics[k] for k in keep]), nexclash=np.stack([npics[k] for k in keep]),
                            in_step=np.array([bool(sok[k]) for k in keep]), reel_crops=np.array(crops))
        result['seconds'] = round(time.time() - t0, 1)
        with open(os.path.join(work, 'pick.json'), 'w') as f:
            json.dump(result, f, indent=1)
        say('  reel %d-%d (crop %s, %d moves); wipe %s; live wipe %s; %.0f s' % (
            reel_frames[0], reel_frames[-1], crops[0], result['reel']['moves'],
            'at %d' % wipe[3] if wipe else 'none (never in step)', '%d-%d' % (lw[3][0], lw[3][-1]) if lw else 'none',
            time.time() - t0))
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='show_capture.py', description=__doc__.split('\n\n')[0])
    ap.add_argument('names', nargs='*', help='games to capture (default all)')
    ap.add_argument('--work', required=True, help='a folder for the builds, frames and sources (never committed)')
    ap.add_argument('--games', default=os.path.join(HERE, 'show_games.json'))
    ap.add_argument('--picks', default=os.path.join(HERE, 'show_picks.json'))
    ap.add_argument('--reference', default=os.environ.get('NXC_REFERENCE', os.path.expanduser(
        '~/Dev_Projects/nexclash-upstream/reference-local')))
    ap.add_argument('--overspec', default=os.environ.get('OVERSPEC', os.path.expanduser(
        '~/Dev_Projects/overspec/desktop/overspec')))
    a = ap.parse_args(argv)
    a.work = os.path.abspath(a.work)
    with open(a.games) as f:
        games = json.load(f)['games']
    picks = {}
    if os.path.isfile(a.picks):
        with open(a.picks) as f:
            picks = json.load(f).get('games', {})
    todo = [g for g in games if not a.names or g['name'] in a.names]
    results = []
    for cfg in todo:
        try:
            results.append(run_game(cfg, picks.get(cfg['name'], {}), a))
        except Exception as e:         # one game's failure is reported, the others go on
            say('%s: NOT CAPTURED: %s' % (cfg['name'], e))
            results.append({'name': cfg['name'], 'failed': str(e)})
    with open(os.path.join(a.work, 'capture-report.json'), 'w') as f:
        json.dump(results, f, indent=1)
    return 0 if all('failed' not in r for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())
