#!/usr/bin/env python3
"""Makes the launcher's gameplay clips and clash wipes (spec/SHOW-FORMAT.md) from our recordings, on the build machine.
tools/show_batch.py runs it for every published patch with a recording; run_game() does one game:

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
7. writes WORK/sources/<name>.<kind>/ (show.json and the frames) for show_pack.py's encoder, and WORK/<name>/capture.npz
   and pick.json for tools/show_preview.py.

The builds, the recordings' memory and the full frames stay in WORK: game data, never committed or published. Only the
source folders' cropped frames go on, and show_pack.py takes nothing else. Needs SkoolKit 10.1, Pillow, numpy and
OverSpec (headless, a new data folder for each run).
"""
import base64, io, json, os, re, shutil, subprocess, sys, tempfile, time, zlib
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
MAX_FRAMES = 15000          # of a recording, at most (5 minutes)
ATTEMPT_SECONDS = 240       # an attempt that takes longer than this is given up
LEARN = 30                  # checks (300 frames) from which the bytes a build keeps its own way are learnt
OWNED_MAX = 1024            # bytes a build may keep its own way; more means it never matched the recording
FLOOR_MAX = 256             # bytes that always differ, at most, in a build that ever matches its recording
ALONE_FRAMES = 3000         # frames OverSpec plays of a recording SkoolKit cannot read far enough
DEADLINE = None
RESYNC = 10                 # frames between two chances to resync in a wipe's stretch (a multiple of CHECK)
SECONDS = 5                 # a reel and a live wipe, at 50 Hz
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

    def __init__(self, rzx, ram_every=0, stop=None, all_parts=False):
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
                    if first is not None and not all_parts:
                        break           # a later snapshot starts another part: the first part only
                    if first is None:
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

def toolkit_build(cfg, work, colours):
    """The toolkit's own build of the game from its record's start snapshot (the record's rebuild recipe, no tapes, no
    verification: seconds), for a tape patch, whose own build starts at the tape's loader, or a game whose dump is not
    among the reference files. The record's inputs are staged by name, as the toolkit's selftest stages them, and the
    build is the file the record names as its Enhanced or its default output."""
    tk = cfg['toolkit']
    out, stage = os.path.join(work, 'toolkit'), os.path.join(work, 'stage')
    if not os.path.isfile(os.path.join(out, 'built')):
        for d in (out, stage):
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
        for name, path in tk['inputs'].items():
            os.symlink(path, os.path.join(stage, name))
        cmd = [sys.executable, os.path.join(tk['dir'], 'nexclash.py'), 'auto', '--no-nxc',
               os.path.join(stage, tk['snapshot_name']), '--no-record'] + [x for x in tk['args'] if x != '--no-record']
        for r in tk['rzx']:
            cmd += ['--rzx', os.path.join(stage, r)]
        for t in tk.get('tapes', []):              # a record that builds from its tapes (the toolkit's selftest does)
            cmd += ['--tape', os.path.join(stage, t)]
        if tk.get('decisions'):
            with open(os.path.join(out, 'decisions.json'), 'w') as f:
                json.dump(tk['decisions'], f)
            cmd += ['--decisions', os.path.join(out, 'decisions.json')]
        env = dict(os.environ, NEXCLASH_BUILD_ONLY='1')
        if tk.get('rom'):
            env.setdefault('NEXCLASH_NEXT_ROM', tk['rom'])
        r = subprocess.run(cmd + ['-o', out], capture_output=True, text=True, cwd=tk['dir'], timeout=600, env=env)
        if r.returncode:
            raise RuntimeError('the toolkit build failed: %s' % (r.stderr or r.stdout)[-300:])
        open(os.path.join(out, 'built'), 'w').close()
    name = tk['enhanced'] if colours else tk['default']
    if not name or not os.path.isfile(os.path.join(out, name)):
        raise RuntimeError('the toolkit build failed: no %s (%s)' % (name, ', '.join(sorted(os.listdir(out)))[:200]))
    return os.path.join(out, name)


def build(cfg, ref, work, colours):
    """The patched .nex (bare): the default build, or with the patch's Enhanced colours option; for a game given a
    toolkit recipe, the toolkit's own build (toolkit_build)."""
    if cfg.get('toolkit'):
        return toolkit_build(cfg, work, colours)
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


def over_time():
    if DEADLINE and time.time() > DEADLINE:
        raise RuntimeError('over the time limit of an attempt')


def drive(os_bin, nex, scan, pic_frames, check_frames, scratch, target=None, resync=(), strict=STRICT, owned=None):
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
            if 'machine stopped' not in o.text('status'):    # the start not met in these frames: still running
                continue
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
        pics, diffs, synced, early = {}, {}, [], []
        learn = owned is None
        owned = np.zeros(0xC000, dtype=bool) if owned is None else owned
        last = max(max(pic_frames, default=0), max(check_frames, default=0))
        game = mask.copy()
        game[:0x1B00] = True                        # a resync leaves the screen alone
        for k in range(1, last + 1):
            if k % 500 == 0:
                over_time()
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
                d = diff_bytes(o.memory(), scan.memory(k), scan.sp[k], mask)
                if learn and len(early) < LEARN:
                    early.append((k, d))
                    if len(early) == LEARN:
                        owned = np.sum([x for _, x in early], axis=0) >= 0.8 * LEARN
                        for k2, x in early:
                            diffs[k2] = count_diff(x & ~owned)
                    else:
                        diffs[k] = count_diff(d)
                else:
                    diffs[k] = count_diff(d & ~owned)
        return pics, diffs, int(mask[0x1B00:].sum()), synced, owned
    finally:
        o.close()


def diff_bytes(ram, want, sp, mask):
    """The bytes of game memory (above the screen) that differ, as an array, but for those the patch changed and the
    stack's dead area."""
    a, b = np.frombuffer(ram, dtype=np.uint8), np.frombuffer(want, dtype=np.uint8)
    d = (a != b) & ~mask
    d[:0x1B00] = False
    lo, hi = max(0, sp - 0x4000 - 256), max(0, sp - 0x4000 + 16)
    d[lo:hi] = False
    return d


def count_diff(d):
    """How many of those bytes differ, but for whole buffers (a run of 512 bytes or more, gaps of up to 8 inside it):
    a build may use a buffer of the game's in its own way (Green Beret's Enhanced build, 0x8002-0x87FE), while a game
    out of step differs everywhere."""
    idx = np.nonzero(d)[0]
    if not len(idx):
        return 0
    breaks = np.nonzero(np.diff(idx) > 8)[0]
    starts = np.concatenate(([0], breaks + 1))
    ends = np.concatenate((breaks, [len(idx) - 1]))
    return int(sum(e - s + 1 for s, e in zip(starts, ends) if idx[e] - idx[s] < 512))


def game_diff(ram, want, sp, mask):
    return count_diff(diff_bytes(ram, want, sp, mask))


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
            over_time()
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
    if screen is None and cfg.get('game'):
        with open(os.path.join(ROOT, 'patches', cfg['folder'], cfg['patch']), 'rb') as f:
            off = nxc.text_fields(f.read(), b'INF1').get('build_screen', '')
        if off.isdigit():
            with open(os.path.join(ref, cfg['game']), 'rb') as f:
                screen = f.read()[int(off):int(off) + 6912]
    path = os.path.join(work, 'loading.npy')
    if screen and len(screen) >= 6912:
        np.save(path, np.array([list(r) for r in nxc_launcher.picture(screen[:6912])], dtype=np.uint8))
        with open(os.path.join(work, 'loading.scr'), 'wb') as f:
            f.write(screen[:6912])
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


def original_alone(cfg, pick, a, rzx, length, work, scratch, t0):
    """The original's reel where SkoolKit cannot read the recording far enough: OverSpec plays it (up to a minute) and
    the busiest 5 seconds of its own pictures are taken."""
    name = cfg['name']
    o = OverSpec(a.overspec, scratch)
    pics = {}
    try:
        o.text('load', path=rzx)
        o.text('pause')
        m = re.search(r'record (\d+) of (\d+)', o.text('status'))
        if not m:
            raise RuntimeError('OverSpec does not play the recording')
        k, total = int(m.group(1)), int(m.group(2))
        while k < min(total, ALONE_FRAMES):
            over_time()
            o.text('run', frames=1)
            k += 1
            if k % 50 == 0 and 'replay: playing' not in o.text('status'):
                break
            pics[k] = classic_screen(o.picture(False))
    finally:
        o.close()
    ks = sorted(pics)
    if len(ks) < length + 10:
        raise RuntimeError('the recording plays only %d frames: too short' % len(ks))
    moved = np.array([0] + [int((pics[ks[i]] != pics[ks[i - 1]]).sum()) for i in range(1, len(ks))], dtype=np.int64)
    dark = np.array([float((pics[k] == 0).mean()) for k in ks])
    score = np.where(moved > 0.6 * 256 * 192, -20000, np.minimum(moved, 4000)) - (dark > 0.85) * 2000
    sums = np.convolve(score, np.ones(length, dtype=np.int64), 'valid')
    first = int(np.argmax(sums))
    frames = ks[first:first + length]
    crop = pick.get('reel', {}).get('crop')
    crops = [tuple(crop)] * len(frames) if crop else track_crop(pics, frames)
    write_source(os.path.join(a.work, 'sources', name + '.reel'),
                 {'folder': cfg['folder'], 'patch': cfg['patch'], 'fps': 50, 'type': 'reel', 'build': 'original',
                  'origin': 'OverSpec, %s, frames %d-%d, the original' % (os.path.basename(rzx), frames[0], frames[-1])},
                 [pics[k][y:y + PH, x:x + PW] for k, (x, y) in zip(frames, crops)])
    np.savez_compressed(os.path.join(work, 'capture.npz'), frames=np.array(frames),
                        original=np.stack([pics[k] for k in frames]), reel_crops=np.array(crops))
    result = {'name': name, 'frames': len(ks), 'rzx': os.path.basename(rzx), 'build': 'original', 'alone': True,
              'reel': {'start': frames[0], 'frames': len(frames), 'crop': list(crops[0])}, 'wipe': None,
              'wipe_reel': None, 'seconds': round(time.time() - t0, 1)}
    with open(os.path.join(work, 'pick.json'), 'w') as f:
        json.dump(result, f, indent=1)
    say('  the original, from OverSpec alone: reel %d-%d; %.0f s' % (frames[0], frames[-1], time.time() - t0))
    return result


def run_game(cfg, pick, a, source='patched'):
    """One game from one recording -> its result; RuntimeError when it cannot be made this way. source 'patched': the
    patch's build (with cfg['enhanced'] when that is given), the reel from a stretch where it stays nearly in step with
    the recording, the wipes only where they come free (that stretch exactly in step); 'original': the game itself as
    the recording plays it, a reel only, which always works."""
    name = cfg['name']
    work = os.path.join(a.work, name)
    os.makedirs(work, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix='show-', dir=a.work)
    t0 = time.time()
    global DEADLINE
    DEADLINE = t0 + getattr(a, 'attempt_seconds', ATTEMPT_SECONDS)
    try:
        rzx = os.path.join(a.reference, pick.get('rzx', cfg['rzx']))
        if not rzx.lower().endswith('.rzx'):        # OverSpec knows a recording by its name (a link's target's, too):
            shutil.copyfile(rzx, os.path.join(scratch, 'recording.rzx'))     # one without .rzx is copied
            rzx = os.path.join(scratch, 'recording.rzx')
        length = int(pick.get('seconds', cfg.get('seconds', SECONDS)) * 50)
        say('%s: scanning %s' % (name, os.path.basename(rzx)))
        patched = source != 'original'
        try:
            scan = Scan(rzx, ram_every=CHECK if patched else 0, stop=pick.get('stop', cfg.get('stop', MAX_FRAMES)),
                        all_parts=not patched)      # the original plays on through a recording's later parts, as OverSpec does
        except Exception:
            if patched:
                raise
            scan = None
        if not patched and (scan is None or scan.frames < length + 50):
            return original_alone(cfg, pick, a, rzx, length, work, scratch, t0)
        if scan.frames < length + 50:
            raise RuntimeError('the recording plays only %d frames: too short' % scan.frames)
        skip = pick.get('skip_frames', 0)
        src = os.path.join(a.work, 'sources')
        for kind in ('reel', 'wipe', 'wipe_reel'):
            if os.path.isdir(os.path.join(src, name + '.' + kind)):
                shutil.rmtree(os.path.join(src, name + '.' + kind))
        base = {'folder': cfg['folder'], 'patch': cfg['patch'], 'fps': 50}
        where = 'OverSpec, %s' % os.path.basename(rzx)
        result = {'name': name, 'frames': scan.frames, 'rzx': os.path.basename(rzx)}
        if not patched:
            ok = np.ones(scan.frames + 2, dtype=bool)
            wins = [(pick['reel']['start'], 1.0)] if pick.get('reel', {}).get('start') else candidates(
                window_scores(scan, length, ok, skip), length, 1)
            if not wins:
                raise RuntimeError('no stretch of the recording moves')
            frames = list(range(wins[0][0], min(wins[0][0] + length, scan.frames + 1)))
            opics, _ = capture_original(a.overspec, rzx, set(frames), scan, scratch)
            frames = [k for k in frames if k in opics]
            crop = pick.get('reel', {}).get('crop')
            crops = [tuple(crop)] * len(frames) if crop else track_crop(opics, frames)
            write_source(os.path.join(src, name + '.reel'),
                         dict(base, type='reel', build='original', origin='%s, frames %d-%d, the original' % (
                             where, frames[0], frames[-1])),
                         [opics[k][y:y + PH, x:x + PW] for k, (x, y) in zip(frames, crops)])
            np.savez_compressed(os.path.join(work, 'capture.npz'), frames=np.array(frames),
                                original=np.stack([opics[k] for k in frames]), reel_crops=np.array(crops))
            result.update(build='original', reel={'start': frames[0], 'frames': len(frames), 'crop': list(crops[0])},
                          wipe=None, wipe_reel=None, seconds=round(time.time() - t0, 1))
            with open(os.path.join(work, 'pick.json'), 'w') as f:
                json.dump(result, f, indent=1)
            say('  the original: reel %d-%d; %.0f s' % (frames[0], frames[-1], time.time() - t0))
            return result
        build_name = 'enhanced' if cfg.get('enhanced') else 'default'
        nex = build(cfg, a.reference, scratch, bool(cfg.get('enhanced')))
        loading_picture(nex, cfg, a.reference, work)
        start = cfg['toolkit']['snapshot'] if cfg.get('toolkit') else os.path.join(a.reference, cfg['game'])
        target = target_state(start)
        if target and target[1] is not None and target[0] == scan.start_pc and np.count_nonzero(
                np.frombuffer(target[1], dtype=np.uint8)[0x1B00:] != np.frombuffer(scan.start_ram,
                                                                                    dtype=np.uint8)[0x1B00:]) < 0x100:
            target = None                           # the recording starts where the build does
        say('  %d frames; driving the %s build in OverSpec%s, checking its memory every %d frames' % (
            scan.frames, build_name, ', put at the recording\'s start' if target else '', CHECK))
        _, diffs, masked, _, owned = drive(a.overspec, nex, scan, set(), set(scan.ram), scratch, target)
        if owned.sum() > OWNED_MAX:
            raise RuntimeError('no stretch of %d s with movement stays nearly in step: the build never matches the '
                               'recording (%d bytes always differ)' % (length // 50, owned.sum()))
        early = sorted(diffs[k] for k in sorted(diffs)[:60])     # the first 600 frames: in step there, if anywhere
        floor = early[len(early) // 5] if early else 0
        if floor > FLOOR_MAX:
            raise RuntimeError('no stretch of %d s with movement stays nearly in step: the build never matches the '
                               'recording (%d bytes always differ)' % (length // 50, floor))
        strict, loose = max(STRICT, floor + STRICT), max(LOOSE, floor + LOOSE)
        sok, lok = step_ok(diffs, scan.frames, strict), step_ok(diffs, scan.frames, loose)
        say('  in step (within %d bytes) %d%% of frames, nearly (within %d) %d%%; the patch changes %d bytes' % (
            strict, 100 * sok.mean(), loose, 100 * lok.mean(), masked))
        wins = [(pick['reel']['start'], 1.0)] if pick.get('reel', {}).get('start') else candidates(
            window_scores(scan, length, lok, skip), length, 1)
        if not wins:
            raise RuntimeError('no stretch of %d s with movement stays nearly in step' % (length // 50))
        frames = list(range(wins[0][0], min(wins[0][0] + length, scan.frames + 1)))
        npics, diffs2, _, _, _ = drive(a.overspec, nex, scan, set(frames), {k for k in frames if k in scan.ram},
                                       scratch, target, set(), strict, owned)
        sok = step_ok(diffs2, scan.frames, strict)
        opics, _ = capture_original(a.overspec, rzx, set(frames), scan, scratch)
        frames = [k for k in frames if k in npics and k in opics]
        crop = pick.get('reel', {}).get('crop')
        crops = [tuple(crop)] * len(frames) if crop else track_crop(npics, frames)
        write_source(os.path.join(src, name + '.reel'), dict(base, type='reel', build=build_name, origin='%s, frames '
                                                             '%d-%d' % (where, frames[0], frames[-1])),
                     [npics[k][y:y + PH, x:x + PW] for k, (x, y) in zip(frames, crops)])
        # the wipes, only where they come free: frames of this stretch exactly in step
        scored = [best_crop(clash_map(opics[k], npics[k])) + (k,) for k in frames if sok[k]]
        wipe = max(scored, key=lambda t: t[2]) if scored else None
        if wipe:
            x, y, _, k = wipe
            write_source(os.path.join(src, name + '.wipe'), dict(base, type='wipe', build='both',
                                                                 origin='%s, frame %d' % (where, k)),
                         [opics[k][y:y + PH, x:x + PW], npics[k][y:y + PH, x:x + PW]])
        span = longest_run([k for k in frames if sok[k]])
        lw = None
        if len(span) >= 4 * 50:
            x, y, _ = best_crop(sum(clash_map(opics[k], npics[k]) for k in span[::5]))
            lw = (x, y, span)
            write_source(os.path.join(src, name + '.wipe_reel'),
                         dict(base, type='wipe_reel', build='both', origin='%s, frames %d-%d' % (where, span[0],
                                                                                                 span[-1])),
                         live_wipe([opics[k][y:y + PH, x:x + PW] for k in span],
                                   [npics[k][y:y + PH, x:x + PW] for k in span]))
        np.savez_compressed(os.path.join(work, 'capture.npz'), frames=np.array(frames),
                            original=np.stack([opics[k] for k in frames]), nexclash=np.stack([npics[k] for k in frames]),
                            in_step=np.array([bool(sok[k]) for k in frames]), reel_crops=np.array(crops))
        result.update(build=build_name, masked=masked, strict=strict, loose=loose, teleported=bool(target),
                      in_step=round(float(step_ok(diffs, scan.frames, strict).mean()), 3),
                      nearly=round(float(lok.mean()), 3),
                      reel={'start': frames[0], 'frames': len(frames), 'crop': list(crops[0]),
                            'moves': sum(1 for i in range(1, len(crops)) if crops[i] != crops[i - 1])},
                      wipe={'frame': wipe[3], 'crop': [wipe[0], wipe[1]]} if wipe else None,
                      wipe_reel={'start': lw[2][0], 'frames': len(lw[2]), 'crop': [lw[0], lw[1]]} if lw else None,
                      seconds=round(time.time() - t0, 1))
        with open(os.path.join(work, 'pick.json'), 'w') as f:
            json.dump(result, f, indent=1)
        say('  %s build: reel %d-%d; wipe %s; live wipe %s; %.0f s' % (
            build_name, frames[0], frames[-1], 'at %d' % wipe[3] if wipe else 'none',
            '%d-%d' % (lw[2][0], lw[2][-1]) if lw else 'none', time.time() - t0))
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main(argv=None):
    """The capture is run by tools/show_batch.py, for every published patch with a recording."""
    print('show_capture.py is a library: run tools/show_batch.py (its --only picks games)', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
