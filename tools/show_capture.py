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

    def __init__(self, rzx, ram_every=0, stop=None, all_parts=False, ram_at=()):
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
                if (ram_every and k % ram_every == 0) or k in ram_at:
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
    """A frame's port reads -> (keys held, Kempston bits or None): each keyboard half-row as the game last read it. A
    read of several half-rows at once does not tell which of them the key is on: if no read of one of them alone shows
    it, the first that was not read alone gets it, which that read cannot tell from the key that was held."""
    rows, j, mixed = {}, None, []
    for p, v in reads:
        if p & 0xFF == 0x1F:
            j = v & 0x1F
        elif p & 1 == 0:
            sel = [r for r in ROWS if (p >> 8) & (r ^ 0xFF) == 0]
            pressed = ~v & 0x1F
            if len(sel) == 1:
                rows[sel[0]] = pressed
            elif pressed:
                mixed.append((sel, pressed))
    alone = set(rows)
    for sel, pressed in mixed:
        left = pressed & ~sum({1 << i for r in sel for i in range(5) if rows.get(r, 0) >> i & 1})
        free = [r for r in sel if r not in alone]
        if left and free:
            rows[free[0]] = rows.get(free[0], 0) | left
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

    def sprites(self):
        """The visible hardware sprites, anchors only (a relative sprite moves with its anchor): [(slot, x, y,
        pattern)], from the Next's sprite attribute bytes as OverSpec lists them ("N: b0 b1 b2 b3 b4 shown")."""
        out = []
        for line in self.text('sprites').splitlines():
            m = re.match(r'\s*(\d+):\s*((?:[0-9a-fA-F]{2}\s+){3}[0-9a-fA-F]{2}(?:\s+[0-9a-fA-F]{2})?)(.*)$', line)
            if not m or 'shown' not in m.group(3):
                continue
            b = [int(x, 16) for x in m.group(2).split()]
            b += [0] * (5 - len(b))
            if b[3] & 0x40 and (b[4] >> 6) == 1:
                continue                            # relative to the anchor before it
            y = b[1] + ((b[4] & 1) << 8 if b[3] & 0x40 else 0)
            out.append((int(m.group(1)), b[0] + ((b[2] & 1) << 8), y, b[3] & 0x3F))
        return out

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
    black = min(0.98, max(0.85, float(np.median(dark[1:])) + 0.08))   # darker than the game usually is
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
        bad = cut[s + 1:e].sum() * 4000 + (dark[s:e] > black).sum() * 400 + (runs >= 50).sum() * 40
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
    patch = os.path.join(cfg.get('patch_dir') or os.path.join(ROOT, 'patches'), cfg['folder'], cfg['patch'])
    args = [sys.executable, os.path.join(HERE, 'nxc.py'), patch,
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


NEXT_RATE = '875000/17727'   # frames a second of a Next program's usual 70,908 T-state frame: 49.3597


class Master:
    """A stretch at full quality, for the video edit: every frame, OverSpec's whole display with its border (640x512,
    as its native screenshot gives it), lossless (FFV1 in Matroska), with the game's sound (OverSpec's sound export,
    the mix, FLAC). The sound holds the frames run after the export call to the stop call: the stretch's own. The
    picture runs at the rate the sound says (44100 samples a second over its frames; 49.36 a second in the Next's usual
    timing, not 50). Fed a frame at a time while the capture plays the stretch."""

    def __init__(self, o, base, scratch):
        self.o, self.base, self.proc, self.n = o, base, None, 0
        self.wav = os.path.join(scratch, os.path.basename(base) + '-sound')
        try:
            o.text('sound', action='export', path=self.wav)     # from the next frame on
        except Exception:
            self.wav = None

    def add(self, rgb):
        if self.proc is None:
            h, w = rgb.shape[:2]
            self.proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s',
                                          '%dx%d' % (w, h), '-framerate', NEXT_RATE, '-i', '-', '-c:v', 'ffv1',
                                          '-level', '3', self.base + '.video.mkv'], stdin=subprocess.PIPE)
        self.proc.stdin.write(np.ascontiguousarray(rgb).tobytes())
        self.n += 1

    def close(self):
        """-> the master's path, or None. Beside it, BASE.json: its frames, sound samples and frame rate."""
        import wave
        from fractions import Fraction
        if self.wav:
            try:
                self.o.text('sound', action='stop')
            except Exception:
                pass
        if self.proc is None:
            return None
        self.proc.stdin.close()
        if self.proc.wait():
            return None
        out = self.base + '.mkv'
        mix = (self.wav or '') + '-mix.wav'
        info = {'frames': self.n, 'fps': NEXT_RATE, 'sound': False}
        if self.wav and os.path.isfile(mix):
            with wave.open(mix) as w:
                samples, hz = w.getnframes(), w.getframerate()
            if samples:
                rate = Fraction(hz * self.n, samples)
                scale = Fraction(875000, 17727) / rate
                cmd = ['ffmpeg', '-v', 'error', '-y']
                if abs(scale - 1) > Fraction(1, 500):        # another timing: the picture follows the sound
                    cmd += ['-itsscale', '%.9f' % float(scale)]
                    info['fps'] = '%d/%d' % (rate.numerator, rate.denominator)
                r = subprocess.run(cmd + ['-i', self.base + '.video.mkv', '-i', mix, '-map', '0:v', '-map', '1:a',
                                          '-c:v', 'copy', '-c:a', 'flac', out])
                if r.returncode == 0:
                    info.update(sound=True, samples=samples, sample_rate=hz)
                    os.remove(self.base + '.video.mkv')
        if not info['sound']:
            os.replace(self.base + '.video.mkv', out)
        with open(self.base + '.json', 'w') as f:
            json.dump(info, f)
        return out


def drive(os_bin, nex, scan, pic_frames, check_frames, scratch, target=None, resync=(), strict=STRICT, owned=None,
          loose=False, masters=None, sprites=None):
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
        if mask is None and loose:                  # play from the build's own start, the keys from the first frame
            o.close()                               # a new machine, with no breakpoint
            o = OverSpec(os_bin, scratch)
            o.text('load', path=nex, stopped=1)
            o.text('pause')
            mask, target, check_frames = np.zeros(0xC000, dtype=bool), None, set()
        if mask is None:
            raise RuntimeError("the build never reaches its start (%04X)" % pc0)
        if target:
            mask = mask.copy()
            mask[:0x1B00] = False                   # the recording's start screen is put on the build's too
            teleport(o, scan.start_ram, scan.start_regs, mask, have)
        o.text('pause')
        o.text('detach')
        pics, diffs, synced, early = {}, {}, [], []
        live, made = {}, {}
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
            if masters and k + 1 in masters:          # a master starts with the next frame: its sound too
                live[k + 1] = Master(o, masters[k + 1][0], scratch)
            if sprites is not None and k in pic_frames and k % SAMPLE == 0:
                sprites[k] = o.sprites()
            if k in pic_frames:
                full = o.picture(True)
                pics[k] = next_screen(full)
                for m0, m in list(live.items()):
                    m.add(full)
                    if k == m0 + masters[m0][1] - 1:
                        made[m0] = m.close()
                        del live[m0]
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
        if masters is not None:
            masters['made'] = made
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
        with open(os.path.join(cfg.get('patch_dir') or os.path.join(ROOT, 'patches'), cfg['folder'], cfg['patch']),
                  'rb') as f:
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


# ---- a reel of our build, started at the recording's own state: nothing has had time to drift

CANDIDATES = 3              # stretches tried, the busiest first
STILL_MAX = 75              # frames a lively reel may hold still at most


def snapshot_at(rzx, frame, out):
    """The recording's machine state after `frame` frames, as a .z80 (SkoolKit's rzxplay --stop N OUTFILE)."""
    import skoolkit.rzxplay as rp
    try:
        rp.main(['--quiet', '--no-screen', '--fps', '0', '--stop', str(frame), rzx, out])
    except SystemExit:
        pass
    if not os.path.isfile(out):
        raise RuntimeError('SkoolKit wrote no snapshot at frame %d' % frame)
    return out


def play_build(os_bin, nex, pc0, ram0, keys, joys, scratch, checks=None, master=None, sprites=None):
    """Our build from its start (the state pc0/ram0), the recorded keys held frame by frame -> (pictures, {frame:
    differing bytes of game memory against checks[frame] = (ram, sp)})."""
    o = OverSpec(os_bin, scratch)
    try:
        o.text('load', path=nex, stopped=1)
        o.text('pause')
        o.text('breakpoint', address=pc0)
        mask = None
        for _ in range(6):
            o.text('continue', frames=4000)
            if 'machine stopped' not in o.text('status'):
                continue
            diff = np.frombuffer(o.memory(), dtype=np.uint8) != np.frombuffer(ram0, dtype=np.uint8)
            if diff[0x1B00:].sum() < 0x1000:
                mask = diff
                break
        if mask is None:
            raise RuntimeError("the build never reaches its start (%04X)" % pc0)
        o.text('pause')
        o.text('detach')
        pics, diffs = [], {}
        m = Master(o, master, scratch) if master else None
        for j in range(len(keys)):
            if j % 50 == 0:
                over_time()
            o.step(keys[j], joys[j])
            full = o.picture(True)
            pics.append(next_screen(full))
            if m:
                m.add(full)
            if sprites is not None and (j + 1) % SAMPLE == 0:
                sprites[j + 1] = o.sprites()
            if checks and j + 1 in checks:
                diffs[j + 1] = count_diff(diff_bytes(o.memory(), checks[j + 1][0], checks[j + 1][1], mask))
        if m:
            m.close()
        return pics, diffs
    finally:
        o.close()


def cell_sigs(pic):
    """Each 8x8 cell's darkest and brightest index: what a screen's layout looks like, cell by cell."""
    c = pic.reshape(24, 8, 32, 8)
    return c.min(axis=(1, 3)), c.max(axis=(1, 3))


def lively(pics, opics=None, loose=False, black=0.92, calm=False):
    """Whether a reel shows play: its picture changes through it and never holds still long, it does not go black,
    and (opics: the original's pictures of the same frames, our build started at the same instant) it starts where the
    recording is and has not left the recording's scene by its end (a game over or a title). calm: a stretch someone
    has looked at and passed as play may be slower, never frozen for two seconds. -> (ok, why)."""
    n = len(pics)
    moves = [bool((pics[i] != pics[i - 1]).any()) for i in range(1, n)]
    run = best = 0
    for m in moves:
        run = 0 if m else run + 1
        best = max(best, run)
    if np.mean(moves) < (0.03 if calm else 0.1):    # a game may draw every fourth frame or less often
        return False, 'the picture hardly changes'
    if best >= (100 if calm else STILL_MAX):
        return False, 'the picture holds still for %d frames' % best
    if np.mean([(p == 0).mean() for p in pics[-50:]]) > black:
        return False, 'the picture goes black'
    if opics is not None:
        def same(a, b):                             # colour-blind: Enhanced builds paint scenery too
            (a0, a1), (b0, b1) = cell_sigs(a), cell_sigs(b)
            return float(((a0 == a1) == (b0 == b1)).mean())
        first = np.mean([same(pics[i], opics[i]) for i in range(min(10, n))])
        last = np.median([same(pics[i], opics[i]) for i in range(max(0, n - 50), n)])
        if first < (0.5 if loose else 0.7):
            return False, 'it does not start where the recording is (%.0f%% of cells alike)' % (100 * first)
        if last < (0.4 if loose else 0.55):
            return False, 'it leaves the recording\'s scene (%.0f%% of cells alike at the end)' % (100 * last)
    return True, 'lively'


def cut_windows(scan, length, count=CANDIDATES):
    """Stretches that start at a scene change (a new room or screen: most of the cells change at once), the busiest
    first: [(start frame, score)]. Built from the recording's state just before it, our build draws the new scene
    itself; built from any other moment, the figures the original had already drawn on the screen stay there as
    pictures our build never erases (Sabre Wulf's and The Arc of Yesod's second player)."""
    out = []
    for k in range(2, scan.frames - length):
        m = scan.moved[k]
        if m is not None and np.sum(m) > 0.6 * 768 and not (scan.dark[k] > 0.85):
            busy = sum(int(np.sum(scan.moved[j])) for j in range(k + 1, k + length, 5) if scan.moved[j] is not None)
            if busy > 0 and all(abs(k - 3 - j) >= length for j, _ in out):
                out.append((k - 3, busy))           # a few frames before: a redraw may take more than one frame
    return sorted(out, key=lambda w: -w[1])[:count]


def reel_windows(scan, length, count=CANDIDATES):
    """The busiest stretches of the recording that do not overlap, the busiest first: [(start frame, score)]."""
    ok = np.ones(scan.frames + 2, dtype=bool)
    wins = candidates(window_scores(scan, length, ok, 0), length, 2 * count)
    return sorted(wins, key=lambda w: -w[1])[:count]


def write_reel(cfg, a, name, pics, frames, build_name, origin, opics=None, diffs=None):
    """The reel's source folder (cropped to follow the action), and the wipes where they come free: a still wipe at
    a frame where the build is exactly in step with the recording, a live wipe over a run of 4 s of such frames."""
    src = os.path.join(a.work, 'sources')
    for kind in ('reel', 'wipe', 'wipe_reel'):
        shutil.rmtree(os.path.join(src, name + '.' + kind), ignore_errors=True)
    base = {'folder': cfg['folder'], 'patch': cfg['patch'], 'fps': 50}
    bypic = dict(zip(frames, pics))
    crops = track_crop(bypic, frames)
    write_source(os.path.join(src, name + '.reel'), dict(base, type='reel', build=build_name, origin=origin),
                 [bypic[k][y:y + PH, x:x + PW] for k, (x, y) in zip(frames, crops)])
    wipe = lw = False
    if opics is not None and diffs is not None:
        sok = step_ok({frames[0] - 1 + j: d for j, d in diffs.items()}, frames[-1] + 1, STRICT)
        steady = sorted(set(frames[2:50]) | {k for k in frames if sok[k]})     # the first frames: the same instant
        wipe, lw = make_wipes(src, name, base, origin, frames, pics, opics, steady)
    work = os.path.join(a.work, name)
    os.makedirs(work, exist_ok=True)
    np.savez_compressed(os.path.join(work, 'capture.npz'), frames=np.array(frames), nexclash=np.stack(pics),
                        **({'original': np.stack(opics)} if opics is not None else {}), reel_crops=np.array(crops))
    return {'wipe': bool(wipe), 'wipe_reel': bool(lw), 'crop': list(crops[0])}


def enhanced_graft(cfg, a, scratch):
    """The bytes the patch's Enhanced colours change in its build, for a record whose toolkit recipe makes only the
    default build: (length, offsets, Enhanced bytes, default bytes), from the published patch applied to its dump both
    ways."""
    return graft_of(build(dict(cfg, toolkit=None), a.reference, scratch, False),
                    build(dict(cfg, toolkit=None), a.reference, scratch, True))


def graft_of(plain, painted):
    """(length, offsets, painted bytes, plain bytes, banks) of two builds of one game, default and Enhanced."""
    x = np.fromfile(plain, dtype=np.uint8)
    y = np.fromfile(painted, dtype=np.uint8)
    if len(x) != len(y):
        raise RuntimeError('the Enhanced set adds banks: it cannot be laid on a build from the recording')
    at = np.nonzero(x != y)[0]
    return len(x), at, y[at], x[at], int(x[9])


def lay_graft(nex, graft):
    """The toolkit's default build with the Enhanced bytes laid on, where it is the same build as the published one
    at every one of those bytes (sprites and palettes do not change as the game plays)."""
    size, at, painted, plain, banks = graft
    z = np.fromfile(nex, dtype=np.uint8)
    if len(z) != size:                          # other screens before the banks: the banks are the files' ends
        if int(z[9]) != banks or (at.size and at.min() < size - 16384 * banks):
            raise RuntimeError('the toolkit build is laid out unlike the published one (%d bytes, not %d)'
                               % (len(z), size))
        at = at - size + len(z)
    if at.size and not (z[at] == plain).all():
        raise RuntimeError('the Enhanced bytes fall where this build differs from the published one')
    z[at] = painted
    out = nex[:-4] + '_enhanced.nex'
    z.tofile(out)
    return out


def missing(orig, nex):
    """How many 8x8 cells hold a picture in the original and are one colour in our build: figures our build has not
    drawn (a build started mid-game draws its sprites only as the game next draws them)."""
    (a0, a1), (b0, b1) = cell_sigs(orig), cell_sigs(nex)
    return int(((a0 != a1) & (b0 == b1)).sum())


def make_wipes(src, name, base, origin, frames, pics, opics, steady):
    """A still wipe at the steady frame where the two differ most around a figure, a live wipe over the longest run of
    4 s or more of steady frames. -> (still made, live made)"""
    bypic, obypic = dict(zip(frames, pics)), dict(zip(frames, opics))
    still = [k for k in steady if missing(obypic[k], bypic[k]) <= 2]       # every figure drawn on both sides
    scored = [best_crop(clash_map(obypic[k], bypic[k])) + (k,) for k in still]
    wipe = max(scored, key=lambda t: t[2]) if scored else None
    if wipe:
        x, y, _, k = wipe
        write_source(os.path.join(src, name + '.wipe'), dict(base, type='wipe', build='both',
                                                             origin='%s, frame %d' % (origin, k)),
                     [obypic[k][y:y + PH, x:x + PW], bypic[k][y:y + PH, x:x + PW]])
    span = longest_run(steady)
    if len(span) >= 4 * 50:
        x, y, _ = best_crop(sum(clash_map(obypic[k], bypic[k]) for k in span[::5]))
        write_source(os.path.join(src, name + '.wipe_reel'), dict(base, type='wipe_reel', build='both', origin=origin),
                     live_wipe([obypic[k][y:y + PH, x:x + PW] for k in span],
                               [bypic[k][y:y + PH, x:x + PW] for k in span]))
    return bool(wipe), len(span) >= 4 * 50


def still_wipe_again(cfg, a):
    """A still wipe from a capture already made from the recording's own state (capture.npz): its first frames."""
    name = cfg['name']
    z = np.load(os.path.join(a.work, name, 'capture.npz'))
    if 'original' not in z:
        return False
    frames = [int(k) for k in z['frames']]
    base = {'folder': cfg['folder'], 'patch': cfg['patch'], 'fps': 50}
    return make_wipes(os.path.join(a.work, 'sources'), name, base, cfg['origin'], frames, list(z['nexclash']),
                      list(z['original']), frames[2:50])[0]


DRIFT_FRAMES = 9000         # how far a build played from its start is followed: 3 minutes
SAMPLE = 5                  # every 5th frame of it is looked at to choose its stretch


def layout(pic):
    """Which 8x8 cells hold a picture (not one colour): a screen's layout, whatever its colours."""
    lo, hi = cell_sigs(pic)
    return lo != hi


def attract(os_bin, nex, scratch, frames=1000, every=10):
    """Our build left to run with no keys for 20 seconds, a picture every 10 frames: its title, menus and score
    tables, what a reel must not show."""
    o = OverSpec(os_bin, scratch)
    try:
        o.text('load', path=nex, stopped=1)
        o.text('pause')
        o.text('detach')
        pics = []
        for _ in range(frames // every):
            o.text('run', frames=every)
            pics.append(next_screen(o.picture(True)))
        return pics
    finally:
        o.close()


PLAYER_SEEN = 0.9       # the player's sprite is on screen this share of the stretch, at least
PLAYER_TRAVEL = 16      # and travels this many pixels through it, at least
GONE_MAX = 25           # and no frame of the stretch is without sprites for longer than this


KEY_DIRS = {'p': 'right', 'x': 'right', 'o': 'left', 'z': 'left', 'q': 'up', 'a': 'down'}   # the usual letters


def dirs_of(keys, joy):
    """The directions a frame's input holds: Kempston bits, and the usual letters (QAOP, Z/X); digits are left out,
    as the cursor and Sinclair layouts give them opposite meanings."""
    out = {KEY_DIRS[k] for k in (keys or ()) if k in KEY_DIRS}
    out |= {n for b, n in STICK if joy and joy & b and n != 'fire'}
    return out


def answers(path, dirs):
    """Whether the player's figure answers the directions held: its mean move while right is held against while
    left is, or down against up, at least 1.5 pixels a reading apart. -> True, False, or None when the input does not
    hold both of a pair often enough to tell."""
    moves = {d: [] for d in ('right', 'left', 'down', 'up')}
    for (k, x, y), (k2, x2, y2) in zip(path, path[1:]):
        held = dirs.get(k, set())
        if abs(x2 - x) + abs(y2 - y) >= 64:
            continue
        for d in held & set(moves):
            moves[d].append(x2 - x if d in ('right', 'left') else y2 - y)
    told = None
    for a, b in (('right', 'left'), ('down', 'up')):
        if len(moves[a]) >= 3 and len(moves[b]) >= 3:
            if np.mean(moves[a]) - np.mean(moves[b]) >= 1.5:
                return True
            told = False
    return told


def in_play(sprites, start, length, dirs=None):
    """The proof that a stretch is play, from our build's own state: the Next's sprite attribute table, which the
    patch's hooks fill only while the game draws its figures (a title, a menu or a score table draws none). The player
    is the sprite slot on screen longest; in play it is there all through the stretch and moves. -> (ok, evidence)."""
    ks = [k for k in sorted(sprites) if start <= k < start + length]
    if len(ks) < length // SAMPLE // 2:
        return False, {'check': 'sprites', 'why': 'too few sprite readings'}
    seen, where = {}, {}
    gone = run = 0
    for k in ks:
        vis = sprites[k]
        run = 0 if vis else run + SAMPLE
        gone = max(gone, run)
        for slot, x, y, _ in vis:
            seen[slot] = seen.get(slot, 0) + 1
            where.setdefault(slot, []).append((k, x, y))
    if not seen:
        return False, {'check': 'sprites', 'why': 'no sprite on screen: not play'}
    slot = max(seen, key=lambda q: (seen[q], q))
    share = seen[slot] / len(ks)
    path = where[slot]
    travel = sum(abs(a[1] - b[1]) + abs(a[2] - b[2]) for a, b in zip(path, path[1:]) if
                 abs(a[1] - b[1]) + abs(a[2] - b[2]) < 64)          # a jump across the screen is a respawn or reuse
    told = answers(path, dirs) if dirs is not None else None
    ev = {'check': 'sprites: the player is the slot on screen longest', 'player_slot': slot,
          'player_seen': round(share, 2), 'player_travel_px': int(travel), 'longest_without_sprites': gone,
          'readings': len(ks), 'answers_keys': told}
    if share < PLAYER_SEEN:
        return False, dict(ev, why='the player is not on screen all through it (dies, or not play)')
    if travel < PLAYER_TRAVEL:
        return False, dict(ev, why='the player stands still')
    if gone > GONE_MAX:
        return False, dict(ev, why='no sprites for %d frames' % gone)
    if told is False:
        return False, dict(ev, why='the figure does not answer the keys (a menu\'s or a demo\'s, not play)')
    return True, ev


def drift_windows(sampled, length, count=CANDIDATES, before_play=250, menus=(), held=None, plays=(), sprites=None,
                  dirs=None, least_held=0.25, black=0.92, avoid=()):
    """The busiest stretches (start frames, the busiest first) of a build's own pictures, sampled every SAMPLE
    frames: those where the picture keeps changing, never holds still a second and a half, is not dark, and does not
    look like the screens the build showed before play began (its title or menu, by 8x8 cell layout: the pictures
    before the recording's first key, before_play, and with no keys at all, menus), moves more than a few cells (a
    blinking menu line does not), has keys held through a quarter of it (held: the player is being played; least_held for
    another share), looks like the game's play half the time or more (plays: the original's busiest moments; a menu, a
    title or a score table shares under half its drawn cells with them, play two thirds or more), has no title in it (a
    game begun again) and none of the frames somebody has ruled out (avoid: [first, last] pairs), and neither begins nor
    ends in the dark or on a picture with far less drawn in it than the stretch has (half drawn, or the end)."""
    ks = sorted(sampled)
    if len(ks) < 3:
        return []
    lay = {k: layout(sampled[k]) for k in ks}
    opening = [lay[k] for k in ks if k <= before_play]
    def alike(x, y):                                # the cells either holds a picture in: mostly the same ones
        both = (x | y).sum()
        return both == 0 or (x & y).sum() / both >= 0.8
    opening += [layout(p) for p in menus]
    title = {k: any(alike(lay[k], o) for o in opening) or any(a <= k <= b for a, b in avoid) for k in ks}

    def share(x, y):
        both = (x | y).sum()
        return 0 if both == 0 else (x & y).sum() / both
    plays = [layout(p) for p in plays]           # the original's play: its recording's busiest moments
    play = {k: not plays or any(share(lay[k], p) >= 0.5 for p in plays) for k in ks}
    moved = {k: (sampled[k] != sampled[p]).reshape(24, 8, 32, 8).any(axis=(1, 3)) for p, k in zip(ks, ks[1:])}
    dark = {k: (sampled[k] == 0).mean() > black for k in ks}
    full = {k: int(lay[k].sum()) for k in ks}
    n = length // SAMPLE
    scored = []
    for i in range(1, len(ks) - n):
        win = ks[i:i + n]
        if win[-1] - win[0] > length:
            continue
        changes = [moved[k].any() for k in win]
        run = best = 0
        for c in changes:
            run = 0 if c else run + 1
            best = max(best, run)
        if np.mean(changes) < 0.6 or best * SAMPLE >= STILL_MAX or sum(dark[k] for k in win) > n // 5 or \
                any(title[k] for k in win) or np.logical_or.reduce([moved[k] for k in win]).sum() < 20 or \
                sum(play[k] for k in win) < n // 2:
            continue                                # (a blinking menu line moves the same few cells)
        if any(title[k] or dark[k] or full[k] < 0.7 * np.median([full[q] for q in win]) for k in (win[0], win[-1])):
            continue                                # it would begin or end on something that is not play
        if sprites is not None and not in_play(sprites, win[0], length, dirs)[0]:
            continue                                # not proven play by our build's own sprites
        busy = np.minimum(sum(moved[k].astype(int) for k in win), 0.6 * n).sum()
        if held is not None:                        # the player is being played: keys held through the stretch
            share = held[win[0]:win[0] + length].mean()
            if share < least_held:
                continue
            busy *= 0.5 + share
        scored.append((win[0], float(busy)))
    picked = []
    for s0, v in sorted(scored, key=lambda t: -t[1]):
        if all(abs(s0 - p) >= length for p in picked):
            picked.append(s0)
        if len(picked) == count:
            break
    return picked


def drift_why(sampled, length):
    """In a few words, why no stretch of a build's own pictures is lively."""
    ks = sorted(sampled)
    changes = [bool((sampled[k] != sampled[p]).any()) for p, k in zip(ks, ks[1:])]
    if not changes or np.mean(changes) < 0.2:
        return 'hardly changes its picture (it does not get into play on the recording\'s keys)'
    return 'shows no 5 seconds of play away from its title and menus'


def same_build(cfg, a, scratch, colours=None):
    """Whether the toolkit's build from the record's start snapshot is the published patch's build: the same banks,
    byte for byte (a loading screen in front of them aside). A record's recipe may have moved on since the patch was
    made (Rainbow Islands' patch is another engine's build with a sky palette fix); a build from it is not our build."""
    tk = cfg['toolkit']
    colours = not tk.get('default') if colours is None else colours
    pub = np.fromfile(build(dict(cfg, toolkit=None), a.reference, scratch, colours), dtype=np.uint8)
    own = np.fromfile(toolkit_build(cfg, os.path.join(scratch, 'start'), colours), dtype=np.uint8)
    n = 16384 * int(pub[9])
    return int(pub[9]) == int(own[9]) and len(pub) >= n and len(own) >= n and bool((pub[-n:] == own[-n:]).all())


def keep_master(path, a, name):
    """The accepted stretch's master, kept in WORK as master.mkv (the batch names it after the video)."""
    out = os.path.join(a.work, name, 'master.mkv')
    for x in (out, out[:-4] + '.json'):
        if os.path.isfile(x):
            os.remove(x)
    if path and os.path.isfile(path):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.move(path, out)
        if os.path.isfile(path[:-4] + '.json'):
            shutil.move(path[:-4] + '.json', out[:-4] + '.json')


# ---- into play without a recording: start keys found by trying, then a scripted walk

START_KEYS = ['enter', 'space', 'fire', '0', '1', '2', '3', '4', '5', 's', 'k', 'j']
SETTLE = 300                # frames our build runs before the first key: its title is up
WALK = [('joy', ['right']), ('joy', ['right', 'fire']), ('keys', ['p']), ('joy', ['left']), ('keys', ['o']),
        ('joy', ['up']), ('joy', ['left', 'fire']), ('keys', ['q']), ('joy', ['down']), ('keys', ['a']),
        ('keys', ['space']), ('keys', ['m']), ('keys', ['0'])]
JOY_WALK = [m for m in WALK if m[0] == 'joy']     # for a game whose letter keys pause or end it (show_picks.json walk)
WALK_STEP = 40              # frames each move of the walk is held


def press(o, step):
    """One step of a key script: ('keys', [names]) or ('joy', [directions]) held 5 frames, or ('wait', frames)."""
    kind, what = step
    if kind == 'wait':
        o.text('run', frames=int(what))
    elif kind == 'keys':
        o.text('keys', keys=list(what), frames=5)
    else:
        o.text('joystick', directions=list(what), frames=5)


def walk_dirs(start, frames, moves=WALK):
    """The directions the walk holds at each frame from `start` (the usual letters and the Kempston stick)."""
    out = {}
    for k in range(start, start + frames + 1):
        kind, what = moves[((k - start) // WALK_STEP) % len(moves)]
        out[k] = dirs_of(what, None) if kind == 'keys' else {w for w in what if w != 'fire'}
    return out


def candidate_scripts():
    """The start sequences the finder tries, in order: each key alone, then each followed by ENTER or fire."""
    def one(k):
        return ('joy', ['fire']) if k == 'fire' else ('keys', [k])
    out = [[one(k), ('wait', 50)] for k in START_KEYS]
    for then in ('enter', 'fire'):
        out += [[one(k), ('wait', 50), one(then), ('wait', 50)] for k in START_KEYS if k != then]
    return out


def walk(o, frames, sprites=None, pics=None, start=0, master=None, moves=WALK):
    """The scripted walk: each of the moves held WALK_STEP frames in turn, for `frames` frames; sprites and pictures
    every SAMPLE frames into the dicts given (frame numbers from `start`), every frame into the master if given."""
    k = start
    while k < start + frames:
        kind, what = moves[((k - start) // WALK_STEP) % len(moves)]
        if kind == 'keys':
            o.text('keys', keys=list(what), frames=1)
        else:
            o.text('joystick', directions=list(what), frames=1)
        k += 1
        if master is not None and master[0] <= k < master[0] + master[1]:
            full = o.picture(True)
            master[2].add(full)
            if pics is not None:
                pics[k] = next_screen(full)
        elif pics is not None and k % SAMPLE == 0:
            pics[k] = next_screen(o.picture(True))
        if sprites is not None and k % SAMPLE == 0:
            sprites[k] = o.sprites()


def find_start(os_bin, nex, scratch, frames=500):
    """Start keys for our build by trying: from its title (SETTLE frames in), each candidate script in turn, then the
    walk; the first after which the play proof holds over the walk wins. -> (script, evidence, tried)."""
    o = OverSpec(os_bin, scratch)
    tried = []
    try:
        o.text('load', path=nex, stopped=1)
        o.text('pause')
        o.text('detach')
        o.text('run', frames=SETTLE)
        title = os.path.join(scratch, 'title.sav')
        o.text('save_state', path=title)
        for script in candidate_scripts():
            o.text('load_state', path=title)
            for step in script:
                press(o, step)
            spr = {}
            walk(o, frames, sprites=spr)
            ok, ev = in_play(spr, 100, frames - 100, walk_dirs(0, frames))   # the game a moment to start
            tried.append({'script': script, 'proof': ev})
            if ok:
                return script, ev, tried
        return None, None, tried
    finally:
        o.close()


def script_reel(cfg, a, script, scratch, length, need, start=None, seen=None, moves=WALK):
    """Our build from its own start, the start script, then the walk: the stretch of the walk with the busiest play
    that the play proof accepts; a second, identical run captures it frame by frame with its master. -> result."""
    nex = build(dict(cfg, toolkit=None), a.reference, scratch, need == 'enhanced')
    span = 3000

    def run(pics, spr):
        o = OverSpec(a.overspec, scratch)
        try:
            o.text('load', path=nex, stopped=1)
            o.text('pause')
            o.text('detach')
            o.text('run', frames=SETTLE)
            for step in script:
                press(o, step)
            walk(o, span, sprites=spr, pics=pics, moves=moves)
        finally:
            o.close()
    if start:                                   # a stretch given by hand (show_picks.json reel.start)
        s0 = start
    else:
        pics, spr = {}, {}
        run(pics, spr)
        wins = drift_windows(pics, length, before_play=0, sprites=spr, dirs=walk_dirs(0, span, moves))
        if not wins:
            raise RuntimeError('the walk after the start keys shows no 5 seconds of proven play')
        s0 = wins[0]
    full, spr2 = {}, {}
    base = os.path.join(scratch, 'master-script')
    o = OverSpec(a.overspec, scratch)
    try:
        o.text('load', path=nex, stopped=1)
        o.text('pause')
        o.text('detach')
        o.text('run', frames=SETTLE)
        for step in script:
            press(o, step)
        k, m = 0, None
        while k < s0 + length:
            kind, what = moves[(k // WALK_STEP) % len(moves)]
            if k + 1 == s0:
                m = Master(o, base, scratch)
            if kind == 'keys':
                o.text('keys', keys=list(what), frames=1)
            else:
                o.text('joystick', directions=list(what), frames=1)
            k += 1
            if k >= s0:
                pic = o.picture(True)
                full[k] = next_screen(pic)
                if m:
                    m.add(pic)
                if k % SAMPLE == 0:
                    spr2[k] = o.sprites()
        if m:
            m.close()
    finally:
        o.close()
    frames = list(range(s0, s0 + length))
    pics2 = [full[k] for k in frames]
    ok, why = lively(pics2, calm=bool(seen))
    proof = in_play(spr2, s0, length, walk_dirs(0, s0 + length, moves))
    if seen:                                    # a stretch someone has looked at and passed as play (show_picks.json)
        proof = (True, dict(proof[1], why=None, seen_as_play=seen))
    if not ok or not proof[0]:
        raise RuntimeError('the walk\'s stretch from frame %d: %s' % (s0, why if not ok else proof[1].get('why')))
    return pics2, frames, proof[1], base + '.mkv'


# ---- our build led by a recording's pictures

SYNC_EVENTS = 14            # presses before play that are led by the picture, at most
SYNC_WAIT = 1500            # frames to wait for the recording's picture before the first press; later ones SYNC_LATER
SYNC_LATER = 400
SYNC_PLAY = 3000            # frames played on with the recording's keys after the last of them


def edges(pic):
    """Where a picture changes from dot to dot: its drawing, whatever its colours."""
    return np.diff(pic.astype(np.int16), axis=1) != 0


def same_drawing(x, y):
    """Whether two pictures' edges are mostly the same ones (a menu with another line lit, or in other colours, is)."""
    both = (x | y).sum()
    return both > 0 and (x & y).sum() / both >= 0.7


def same_scene(a, b):
    """Whether two pictures draw in mostly the same cells: a game's panel and frame stay while its scenery scrolls."""
    x, y = layout(a), layout(b)
    both = (x | y).sum()
    return both > 0 and (x & y).sum() / both >= 0.75


def presses(scan, last):
    """The recording's presses up to frame `last`: [first frame, last frame, keys, joystick bits], a key let go for up to
    two frames and held again being one press."""
    out = []
    for k in range(1, min(last, scan.frames) + 1):
        now = (list(scan.keys[k]), scan.joy[k] or 0)
        if not now[0] and not now[1]:
            continue
        if out and out[-1][2:] == [now[0], now[1]] and k - out[-1][1] <= 3:
            out[-1][1] = k
        else:
            out.append([k, k, now[0], now[1]])
    return out


def synced_reel(cfg, a, rzx, scratch, length, need, play_at=(), avoid=(), s0=None, seen=None):
    """Our build from its own start, led into play by the recording's pictures, not by its clock: before each of the
    recording's presses our build runs until it shows what the recording showed then (a title's tune with interrupts
    off, a loading picture or a slower fade take another time in the two), and the press lasts four frames or more.
    Once our build shows sprites, or the recording's play has begun, its keys follow frame by frame. A second,
    identical run captures the stretch frame by frame with its master. play_at: frames of the recording that show play as
    our build meets it, where its busiest moments are of later levels; avoid: see drift_windows. s0, seen: a stretch
    somebody has looked at and passed as play, and who (show_picks.json reel.start, reel.seen_as_play). -> pictures,
    frames, proof, master, misses."""
    nex = build(dict(cfg, toolkit=None), a.reference, scratch, need == 'enhanced')
    scan = Scan(rzx, stop=8000)
    busiest = [b for b, _ in reel_windows(scan, length, 6) if np.mean(
        [bool(scan.keys[k] or scan.joy[k]) for k in range(b, min(b + length, scan.frames + 1))]) >= 0.08]
    if not busiest:
        raise RuntimeError('the recording has no stretch played with keys held')
    todo = presses(scan, min(busiest))[:SYNC_EVENTS] or presses(scan, scan.frames)[:1]
    op, _ = capture_original(a.overspec, rzx, {max(1, e[0] - 1) for e in todo} |
                             set(play_at) | {k for b in busiest[:3] for k in range(b, b + length, 25)}, scan, scratch)
    plays = [op[k] for k in [*play_at, *(k for b in busiest[:3] for k in range(b, b + length, 25))] if k in op]
    sched, pics, spr, missed = [], {}, {}, 0

    def start():
        o = OverSpec(a.overspec, scratch)
        o.text('load', path=nex, stopped=1)
        o.text('pause')
        o.text('detach')
        return o

    def go(o, keys, joy, n=1):
        for _ in range(n):
            o.step(keys, joy)
            sched.append((keys, joy))
            if len(sched) % SAMPLE == 0:
                pics[len(sched)] = next_screen(o.picture(True))
                spr[len(sched)] = o.sprites()

    def press_it(o, keys, joy, least):
        """Held for `least` frames, and then until the picture changes, a second at most: a menu that plays its tune with
        interrupts off reads its keys only now and then."""
        before = next_screen(o.picture(True))
        go(o, keys, joy, least)
        for _ in range(50 // SAMPLE):
            if (next_screen(o.picture(True)) != before).reshape(24, 8, 32, 8).any(axis=(1, 3)).sum() >= 4:
                break
            go(o, keys, joy, SAMPLE)
    def in_sight():
        """Whether our build shows play: our figures, or a picture laid out as the recording's play."""
        n = max(pics)
        return bool(n > first and spr[n]) or any(same_scene(pics[n], p) for p in plays)
    o = start()
    try:
        at = first = 0                              # first: where our build's first press ends
        for i, (k0, k1, keys, joy) in enumerate(todo):
            over_time()
            shown = op.get(max(1, k0 - 1))
            if i and shown is not None and any(same_scene(shown, p) for p in plays):
                for _ in range(3):                  # the recording is in play by now; ours may have missed the press
                    go(o, None, None, 100)
                    if in_sight():
                        break
                    go(o, *last, 25)
                break
            want = edges(shown) if shown is not None and edges(shown).any() else None
            go(o, None, None, max(5, min(k0 - at, 50)))
            hit = want is None
            for turn in range(2 if i == 0 else 1):
                left = (SYNC_WAIT if i == 0 else SYNC_LATER) // SAMPLE
                while not hit and left:
                    go(o, None, None, SAMPLE)
                    left -= 1
                    hit = same_drawing(edges(pics[max(pics)]), want)
                if hit or i:
                    break
                press_it(o, ['space'], None, 4)     # a tune or a picture that waits for any key
            if i and any(spr[n] for n in spr if n > first):
                break                               # our figures are on the screen: play has begun
            missed += not hit
            press_it(o, keys or None, joy or None, max(4, min(k1 - k0 + 1, 50)))
            at, last = k1, (keys or None, joy or None)
            first = first or len(sched)
        before = min([len(sched)] + [max(0, n - 50) for n in spr if n > first and (    # no figure of ours and nothing like
            spr[n] or any(same_scene(pics[n], p) for p in plays))])                   # the recording's play: not play yet
        for k in range(at + 1, min(at + SYNC_PLAY, scan.frames) + 1):
            if k % 50 == 0:
                over_time()
            go(o, scan.keys[k], scan.joy[k])
    finally:
        o.close()
    if any(same_scene(pics[k], p) for k in pics if k <= before for p in plays):
        before = 0                                  # the game starts in play: nothing of it is a title
    held = np.array([False] + [bool(k or j) for k, j in sched] + [False] * length)
    dirs = {n + 1: dirs_of(k or [], j) for n, (k, j) in enumerate(sched)}
    drawn = figures = not any(spr.values())     # no sprite in the whole run: the patch draws its figures on a layer
    def windows(sprites):                       # some games are played in short taps
        return drift_windows(pics, length, before_play=before, held=held, plays=plays, sprites=sprites, dirs=dirs,
                             least_held=0.08, black=0.97, avoid=avoid)
    wins = [s0] if seen else [] if drawn else windows(spr)
    if not wins:                                # a patch may give its figures other sprites from frame to frame, or none
        wins = [w for w in windows(None) if drawn or np.mean(
            [bool(v) for n, v in spr.items() if w <= n < w + length] or [0]) >= 0.9]
        drawn = True                            # proven by the keys, below
    if not wins:
        raise RuntimeError('no lively stretch: led by the recording\'s pictures (%d of %d not met), it %s' % (
            missed, len(todo), drift_why(pics, length)))
    def goes_on(w):
        """Whether play still goes on two seconds after the stretch: otherwise the player has died in it or at its end."""
        mid, later = [pics.get((w + n) // SAMPLE * SAMPLE) for n in (length // 2, length + 100)]
        return mid is not None and later is not None and same_scene(mid, later) and (
            figures or any(v for n, v in spr.items() if w + length + 50 <= n <= w + length + 100))
    wins, spr2 = sorted(wins, key=lambda w: not goes_on(w)), {}
    base = os.path.join(scratch, 'master-synced')

    def again(s0, keyed):
        """The same run up to the stretch, and the stretch with its keys (captured) or without them."""
        o, m, seen = start(), None, {}
        try:
            for n, (keys, joy) in enumerate(sched[:s0 + length - 1], 1):
                if keyed and n == s0:
                    m = Master(o, base, scratch)
                o.step(*((keys, joy) if keyed or n < s0 else (None, None)))
                if n >= s0 and (keyed or n % SAMPLE == 0):
                    pic = o.picture(True)
                    seen[n] = next_screen(pic)
                    if m:
                        m.add(pic)
                    if keyed and n % SAMPLE == 0:
                        spr2[n] = o.sprites()
            if m:
                m.close()
        finally:
            o.close()
        return seen
    if seen:
        full, proof = again(s0, True), (True, {'check': 'looked at', 'seen_as_play': seen})
    elif drawn:                                 # proven by leaving the keys out: a menu or a demo goes on the same
        for s0 in wins[:3]:
            over_time()
            idle = {n: p for n, p in again(s0, False).items() if n in pics}
            other = int(sum((pics[n] != p).reshape(24, 8, 32, 8).any(axis=(1, 3)).sum() >= 4 for n, p in idle.items()))
            proof = (other >= 0.3 * max(1, len(idle)), {
                'check': 'keys: the same stretch without them looks different', 'differs_in': other,
                'readings': len(idle), 'answers_keys': bool(other)})
            if proof[0]:
                break
        else:
            raise RuntimeError('led by the recording\'s pictures, the stretches from frames %s: the picture does not '
                               'answer the keys (a menu\'s or a demo\'s, not play)' % ', '.join(map(str, wins[:3])))
        full = again(s0, True)
    else:
        s0 = wins[0]
        full = again(s0, True)
        proof = in_play(spr2, s0, length, dirs)
    frames = list(range(s0, s0 + length))
    ok, why = lively([full[k] for k in frames], black=0.97, calm=bool(seen))      # proven play may be dark, as space is
    if not ok or not proof[0]:
        raise RuntimeError('led by the recording\'s pictures, the stretch from frame %d: %s' % (
            s0, why if not ok else proof[1].get('why')))
    return [full[k] for k in frames], frames, proof[1], base + '.mkv', missed


def run_reel(cfg, pick, a, route):
    """One game's reel of our build (cfg['need']: 'enhanced' or 'default') by one route, the first lively one of the
    recording's busiest stretches -> result; RuntimeError naming why when none is. Routes: 'snapshot' builds the game
    with the toolkit from the recording's own state at the stretch's start (cfg['toolkit'], the record's recipe), so
    the build starts at that very instant; 'synced' leads the published patch into play by the recording's pictures
    (synced_reel); 'patch' (the published patch) and 'record' (the toolkit's build from the
    record's start snapshot) play from their start to the stretch, however far they have drifted."""
    name, need = cfg['name'], cfg['need']
    scratch = tempfile.mkdtemp(prefix='show-', dir=a.work)
    t0 = time.time()
    global DEADLINE
    DEADLINE = t0 + getattr(a, 'attempt_seconds', ATTEMPT_SECONDS)
    try:
        if route == 'script':                       # no recording: the start keys found, then the walk
            length = int(pick.get('seconds', SECONDS) * 50)
            say('%s: script route, %s build, keys %s' % (name, need, pick['keys']))
            pics, frames, proof, master = script_reel(cfg, a, [tuple(x) for x in pick['keys']], scratch, length, need,
                                                      (pick.get('reel') or {}).get('start'),
                                                      (pick.get('reel') or {}).get('seen_as_play'),
                                                      JOY_WALK if pick.get('walk') == 'joy' else WALK)
            keys = ' '.join(str(w) if k == 'wait' else '+'.join(w) for k, w in pick['keys'])
            info = write_reel(cfg, a, name, pics, frames, need, 'OverSpec, our build from its start, the start keys %s, '
                              'then a scripted walk, frames %d-%d' % (keys[:90], frames[0], frames[-1]))
            keep_master(master, a, name)
            return dict(info, route=route, start=frames[0], build=need, tried=[], seconds=round(time.time() - t0),
                        fixed_check=proof)
        rzx = cfg['rzx']
        if not rzx.lower().endswith('.rzx'):        # OverSpec knows a recording by its name
            shutil.copyfile(rzx, os.path.join(scratch, 'recording.rzx'))
            rzx = os.path.join(scratch, 'recording.rzx')
        length = int(pick.get('seconds', SECONDS) * 50)
        say('%s: %s route, %s build, %s' % (name, route, need, os.path.basename(cfg['rzx'])))
        if route == 'synced':
            pics, frames, proof, master, missed = synced_reel(cfg, a, rzx, scratch, length, need, pick.get('play_at', ()),
                                                             pick.get('avoid', ()), (pick.get('reel') or {}).get('start'),
                                                             (pick.get('reel') or {}).get('seen_as_play'))
            info = write_reel(cfg, a, name, pics, frames, need, 'OverSpec, our build from its start, led into play by the '
                              'pictures of %s, frames %d-%d' % (os.path.basename(cfg['rzx']), frames[0], frames[-1]))
            keep_master(master, a, name)
            return dict(info, route=route, start=frames[0], build=need, tried=[], seconds=round(time.time() - t0),
                        fixed_check=proof)
        # every part of the recording: from its own state any part will do, and a build left to drift plays them all
        scan = Scan(rzx, stop=pick.get('stop', MAX_FRAMES), all_parts=True)
        if scan.frames < length + 50:
            raise RuntimeError('the recording plays only %d frames: too short' % scan.frames)
        wins = [(pick['reel']['start'], 1.0)] if pick.get('reel', {}).get('start') else reel_windows(scan, length)
        if not wins:
            raise RuntimeError('no stretch of the recording moves')
        tried = []
        if route == 'snapshot':
            wins = cut_windows(scan, length)
            if not wins:
                raise RuntimeError('no scene change in the recording to start our build at')
            tk = cfg['toolkit']
            graft = own = None
            if not tk.get(need):
                if need != 'enhanced' or not tk.get('default') or not cfg.get('game') or cfg.get('tape'):
                    raise RuntimeError('the record has no %s build' % need)
                graft = enhanced_graft(cfg, a, scratch)
            want = {k for s, _ in wins for k in range(s + 9, s + length, CHECK)}
            ramscan = Scan(rzx, ram_at=want, stop=max(s for s, _ in wins) + length, all_parts=True)
            for i, (s, _) in enumerate(wins):
                over_time()
                cand = os.path.join(scratch, 'c%d' % i)
                os.makedirs(cand)
                snap = snapshot_at(rzx, s - 1, os.path.join(cand, tk['snapshot_name']))
                ccfg = dict(cfg, toolkit=dict(tk, inputs=dict(tk['inputs'], **{tk['snapshot_name']: snap})))
                try:
                    try:
                        nex = toolkit_build(ccfg, cand, need == 'enhanced' and not graft)
                    except RuntimeError as e:          # built from a mid-game state, the recipe makes only the default
                        if graft or need != 'enhanced' or not str(e).startswith('the toolkit build failed: no '):
                            raise
                        if own is None:                 # the toolkit's own two builds from the record's start
                            start = os.path.join(scratch, 'start')
                            own = graft_of(toolkit_build(cfg, start, False), toolkit_build(cfg, start, True))
                        nex = lay_graft(toolkit_build(ccfg, cand, False), own)
                    if graft:
                        nex = lay_graft(nex, graft)
                except RuntimeError as e:
                    tried.append('from frame %d: %s' % (s, str(e)[:120]))
                    continue
                from skoolkit.snapshot import Snapshot
                pc0, ram0, _ = snapshot_state(Snapshot.get(snap))
                frames = list(range(s, min(s + length, scan.frames + 1)))
                checks = {k - s + 1: (ramscan.memory(k), ramscan.sp[k]) for k in frames if k in ramscan.ram}
                try:
                    spr = {}
                    pics, diffs = play_build(a.overspec, nex, pc0, ram0, [scan.keys[k] for k in frames],
                                             [scan.joy[k] for k in frames], scratch, checks,
                                             master=os.path.join(scratch, 'master-%d' % s), sprites=spr)
                except RuntimeError as e:
                    tried.append('from frame %d: %s' % (s, e))
                    continue
                opics, _ = capture_original(a.overspec, rzx, set(frames), scan, scratch)
                opics = [opics[k] for k in frames] if all(k in opics for k in frames) else None
                ok, why = lively(pics, opics)
                proof = in_play(spr, 1, len(frames), {j + 1: dirs_of(scan.keys[k], scan.joy[k])
                                                      for j, k in enumerate(frames)})
                if ok and not proof[0]:
                    ok, why = False, proof[1].get('why', 'not proven play')
                if not ok:
                    tried.append('from frame %d: %s' % (s, why))
                    continue
                keep_master(os.path.join(scratch, 'master-%d.mkv' % s), a, name)
                info = write_reel(cfg, a, name, pics, frames, need, 'OverSpec, %s, frames %d-%d, built from frame %d'
                                  % (os.path.basename(cfg['rzx']), frames[0], frames[-1], s - 1), opics, diffs)
                return dict(info, route=route, start=s, build=need, tried=tried, seconds=round(time.time() - t0),
                            fixed_check=proof[1])
            raise RuntimeError('no lively stretch from the recording\'s own state: ' + '; '.join(tried))
        # from the build's own start, however far it drifts: the stretch is chosen from its own pictures
        if route == 'patch':
            nex = build(dict(cfg, toolkit=None), a.reference, scratch, need == 'enhanced')
            start = os.path.join(a.reference, cfg['game'])
        else:
            nex = toolkit_build(cfg, scratch, need == 'enhanced')
            start = cfg['toolkit']['snapshot']
        target = target_state(start)
        if target and target[1] is not None and target[0] == scan.start_pc and np.count_nonzero(
                np.frombuffer(target[1], dtype=np.uint8)[0x1B00:] != np.frombuffer(scan.start_ram,
                                                                                    dtype=np.uint8)[0x1B00:]) < 0x100:
            target = None
        keys = scan
        last = min(keys.frames, DRIFT_FRAMES)
        none = np.zeros(0xC000, dtype=bool)
        first = Scan(rzx, ram_every=CHECK, stop=min(last, pick.get('stop', MAX_FRAMES)))   # the first part's memory
        keys.ram, keys.sp, keys.regs = first.ram, first.sp, first.regs
        spr = {}
        sampled, diffs, _, _, _ = drive(a.overspec, nex, keys, set(range(SAMPLE, last + 1, SAMPLE)), set(first.ram),
                                        scratch, target, set(), STRICT, None, loose=True, sprites=spr)
        k0 = next((k for k in range(1, last + 1) if keys.keys[k] or keys.joy[k]), 0)
        menus = attract(a.overspec, nex, scratch)
        busiest = [(b, v) for b, v in reel_windows(first, length, 6) if np.mean(
            [bool(first.keys[k] or first.joy[k]) for k in range(b, min(b + length, first.frames + 1))]) >= 0.3][:3]
        # what play looks like: the original's busiest moments with keys held through them (a title, an attract
        # sequence or a score table can be busy too, but nobody is playing it)
        plays = []
        if busiest:
            op, _ = capture_original(a.overspec, rzx, {k for b, _ in busiest for k in range(b, b + length, 25)}, first,
                                     scratch)
            plays = list(op.values())
        held = np.array([bool(keys.keys[k] or keys.joy[k]) if k else False for k in range(last + 1)] + [False] * length)
        dirs = {k: dirs_of(keys.keys[k], keys.joy[k]) for k in range(1, last + 1)}
        wins = drift_windows(sampled, length, before_play=min(k0, 1500) if k0 > 25 else 0, menus=menus, held=held,
                             plays=plays, sprites=spr, dirs=dirs, avoid=pick.get('avoid', ()))
        if not wins:
            if not any(spr.values()):
                raise RuntimeError('no lively stretch: played from its start, our build never shows a sprite, so play '
                                   'cannot be proven')
            raise RuntimeError('no lively stretch: played from its start, the build %s' % drift_why(sampled, length))
        # where it is still in step with the recording (its first part), the wipes come free
        early = sorted(diffs[k] for k in sorted(diffs)[:60])
        floor = early[len(early) // 5] if early else FLOOR_MAX + 1
        steady = []
        if floor <= FLOOR_MAX:
            sok = step_ok(diffs, first.frames, max(STRICT, floor + STRICT))
            steady = [k for k in range(1, first.frames + 1) if sok[k]]
        span = longest_run(steady)[:500]
        span = span if len(span) >= 4 * 50 else []
        cand = sorted(set(steady[::25][:40]) | set(span))
        want = {k for w in wins for k in range(w, w + length)} | set(cand)
        masters = {w: (os.path.join(scratch, 'master-%d' % w), length) for w in wins}
        npics = drive(a.overspec, nex, keys, want, set(), scratch, target, set(), STRICT, none, loose=True,
                      masters=masters)[0]
        for s0 in wins:
            frames = list(range(s0, s0 + length))
            pics = [npics[k] for k in frames]
            ok, why = lively(pics)
            if not ok:
                tried.append('from frame %d: %s' % (s0, why))
                continue
            origin = 'OverSpec, %s, frames %d-%d, played from the start' % (os.path.basename(cfg['rzx']), frames[0],
                                                                              frames[-1])
            info = write_reel(cfg, a, name, pics, frames, need, origin)
            info['fixed_check'] = in_play(spr, s0, length, dirs)[1]
            keep_master(masters.get('made', {}).get(s0), a, name)
            if cand:
                try:
                    opics, _ = capture_original(a.overspec, rzx, set(cand), first, scratch)
                    have = [k for k in cand if k in opics and k in npics]
                    base = {'folder': cfg['folder'], 'patch': cfg['patch'], 'fps': 50}
                    info['wipe'], info['wipe_reel'] = make_wipes(
                        os.path.join(a.work, 'sources'), name, base, 'OverSpec, %s' % os.path.basename(cfg['rzx']),
                        have, [npics[k] for k in have], [opics[k] for k in have], have)
                except RuntimeError as e:          # the wipes are a by-product: the reel stands without them
                    say('  no wipes: %s' % e)
            return dict(info, route=route, start=s0, build=need, tried=tried, seconds=round(time.time() - t0))
        raise RuntimeError('no lively stretch: ' + '; '.join(tried))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main(argv=None):
    """The capture is run by tools/show_batch.py, for every published patch with a recording."""
    print('show_capture.py is a library: run tools/show_batch.py (its --only picks games)', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
