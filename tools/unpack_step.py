"""The unpack step (UNP1, proposed: spec/NXC-FORMAT.md, "UNP1 and TAP2"): a game file whose bytes are packed, such as a loose disk file, is laid out in
8K work pages, the patch's own small Z80 unpacker is run on them, and what it leaves is a plain .tap in memory, which a
TAP2 table (TAP1's layout) then copies from as from any tape. Python 3's standard library only.

A recipe's plain bytes: method (1), pages (1 to 24); then four counted lists, each count one byte but the last's:
  placements  file offset 3, length 2, page 1, offset 2      bytes of the player's file, put into a page
  pieces      page 1, offset 2, length 2, the bytes          the unpacker itself
  runs        pages 6 (0x4000 up; 255 none), AF, BC, DE, HL, address, 2 each      called in order, each ending in RET
  outputs     page 1, offset 2, length 2                     each a data block of the plain tape, in order
The unpacker may use A, F, BC, DE and HL, the pages its run maps, and STACK bytes of stack; no other register, no port,
no interrupts and nothing of NextZXOS. This file's run() refuses anything else, so a writer finds it before a player does."""
import struct

METHOD_Z80 = 1; PAGE = 8192; PAGES_MAX = 24; RECIPE_MAX = 8192; STACK = 32; INSTRUCTIONS_MAX = 40_000_000
NO_PAGE = 255; STACK_TOP = 0x3FF0; PLACE = 8; RUN = 16; OUT = 5

class Bad(ValueError):
    pass

def recipe(pages, placements, pieces, runs, outputs):
    """The plain bytes. placements: (file offset, length, page, offset); pieces: (page, offset, bytes);
    runs: (six pages or None, af, bc, de, hl, address); outputs: (page, offset, length)."""
    o = bytearray((METHOD_Z80, pages, len(placements)))
    for at, n, p, off in placements: o += at.to_bytes(3, 'little') + struct.pack('<HBH', n, p, off)
    o.append(len(pieces))
    for p, off, d in pieces: o += struct.pack('<BHH', p, off, len(d)) + d
    o.append(len(runs))
    for m, *regs in runs: o += bytes(NO_PAGE if x is None else x for x in m) + struct.pack('<5H', *regs)
    o.append(len(outputs))
    for p, off, n in outputs: o += struct.pack('<BHH', p, off, n)
    parse(bytes(o))
    return bytes(o)

def parse(d, size=None):
    """A recipe's parts, or Bad. size: the game file's length, which no placement may pass."""
    i = 0
    def take(n):
        nonlocal i
        if i + n > len(d): raise Bad('the unpack recipe is damaged')
        i += n
        return d[i - n:i]
    def within(p, off, n):
        if p >= pages or not 1 <= n <= PAGE or off + n > PAGE: raise Bad('the unpack recipe is damaged')
    if len(d) > RECIPE_MAX: raise Bad('the unpack recipe is too long')
    method, pages = take(2)
    if method != METHOD_Z80: raise Bad('this patch needs a newer loader')
    if not 1 <= pages <= PAGES_MAX: raise Bad('the unpack recipe is damaged')
    places = []; pieces = []; runs = []; outs = []
    for _ in range(take(1)[0]):
        x = take(PLACE); at = int.from_bytes(x[:3], 'little'); n, p, off = struct.unpack('<HBH', x[3:]); within(p, off, n)
        if size is not None and at + n > size: raise Bad('the unpack recipe names bytes the file does not have')
        places.append((at, n, p, off))
    for _ in range(take(1)[0]):
        p, off, n = struct.unpack('<BHH', take(5)); within(p, off, n); pieces.append((p, off, take(n)))
    for _ in range(take(1)[0]):
        x = take(RUN); m = list(x[:6]); used = [v for v in m if v != NO_PAGE]
        if any(v >= pages for v in used) or len(set(used)) != len(used): raise Bad('the unpack recipe is damaged')
        regs = struct.unpack('<5H', x[6:])
        if regs[4] < 0x4000 or m[(regs[4] >> 13) - 2] == NO_PAGE: raise Bad('the unpack recipe is damaged')
        runs.append((m, *regs))
    for _ in range(take(1)[0]):
        p, off, n = struct.unpack('<BHH', take(OUT)); within(p, off, n); outs.append((p, off, n))
    if i != len(d) or not outs: raise Bad('the unpack recipe is damaged')
    return pages, places, pieces, runs, outs

_kept = {}

def unpack(d, game):
    """The plain .tap the recipe makes of a game file's bytes. The last few are kept: a writer asks several times."""
    key = (bytes(d), hash(bytes(game)), len(game))
    if key in _kept: return _kept[key]
    pages, places, pieces, runs, outs = parse(d, len(game))
    work = [bytearray(PAGE) for _ in range(pages)]
    for at, n, p, off in places: work[p][off:off + n] = game[at:at + n]
    for p, off, x in pieces: work[p][off:off + len(x)] = x
    for m, *regs in runs: run(work, m, *regs)
    tap = b''.join(struct.pack('<H', n) + bytes(work[p][off:off + n]) for p, off, n in outs)
    while len(_kept) >= 4: _kept.pop(next(iter(_kept)))
    _kept[key] = tap
    return tap

def run(work, pages, af, bc, de, hl, pc):
    """Call the code at pc with the pages mapped, until it returns; the pages are changed in place. Bad if it does anything
    the format does not allow. Returns how many instructions ran."""
    mem = bytearray(65536); can = [False] * 8
    for k, p in enumerate(pages):
        if p != NO_PAGE: mem[0x4000 + k * PAGE:0x4000 + (k + 1) * PAGE] = work[p]; can[k + 2] = True
    r = [bc >> 8, bc & 255, de >> 8, de & 255, hl >> 8, hl & 255, 0, af >> 8]      # B C D E H L - A
    f = af & 255; sp = STACK_TOP; low = STACK_TOP - STACK; n = 0
    parity = PARITY
    def no(what): raise Bad('the unpacker at %04X %s' % (at, what))
    def rd(a):
        a &= 65535
        if not can[a >> 13] and not low <= a < STACK_TOP: no('reads %04X, which is not its own' % a)
        return mem[a]
    def wr(a, v):
        a &= 65535
        if not can[a >> 13] and not low <= a < STACK_TOP: no('writes %04X, which is not its own' % a)
        mem[a] = v
    def push(v):
        nonlocal sp
        sp -= 2
        if sp < low: no('uses more than %d bytes of stack' % STACK)
        mem[sp] = v & 255; mem[sp + 1] = v >> 8
    def pop():
        nonlocal sp
        if sp >= STACK_TOP: no('takes more from the stack than it put there')
        v = mem[sp] | mem[sp + 1] << 8; sp += 2
        return v
    def pair(k): return sp if k == 3 else r[2 * k] << 8 | r[2 * k + 1]
    def setp(k, v):
        if k == 3: no('moves the stack')
        r[2 * k] = v >> 8 & 255; r[2 * k + 1] = v & 255
    def get(k): return rd(r[4] << 8 | r[5]) if k == 6 else r[k]
    def put(k, v):
        if k == 6: wr(r[4] << 8 | r[5], v)
        else: r[k] = v
    def sz(v): return v & 0xA8 | (64 if v == 0 else 0)
    def alu(k, v):
        nonlocal f
        a = r[7]
        if k in (0, 1, 2, 3, 7):
            c = f & 1 if k in (1, 3) else 0
            if k < 2: x = a + v + c; f = sz(x & 255) | (a ^ v ^ x) & 16 | (((a ^ x) & (v ^ x)) >> 5 & 4) | x >> 8
            else:
                x = a - v - c; f = sz(x & 255) | (a ^ v ^ x) & 16 | (((a ^ v) & (a ^ x)) >> 5 & 4) | 2 | (x >> 8 & 1)
                if k == 7: f = f & ~0x28 | v & 0x28
            if k != 7: r[7] = x & 255
        else:
            x = a & v if k == 4 else a ^ v if k == 5 else a | v
            r[7] = x; f = sz(x) | parity[x] | (16 if k == 4 else 0)
    def cond(k): return bool(f & (64, 1, 4, 128)[k >> 1]) == bool(k & 1)
    def fetch():
        nonlocal pc
        v = rd(pc); pc = pc + 1 & 65535
        return v
    def word():
        lo = fetch()
        return lo | fetch() << 8
    def rot(k, v):
        nonlocal f
        c = f & 1
        if k == 0: x = v << 1 | v >> 7; c = v >> 7
        elif k == 1: x = v >> 1 | (v & 1) << 7; c = v & 1
        elif k == 2: x = v << 1 | c; c = v >> 7
        elif k == 3: x = v >> 1 | c << 7; c = v & 1
        elif k == 4: x = v << 1; c = v >> 7
        elif k == 5: x = v >> 1 | v & 128; c = v & 1
        elif k == 6: no('runs an instruction the format does not allow')
        else: x = v >> 1; c = v & 1
        x &= 255; f = sz(x) | parity[x] | c
        return x
    while True:
        at = pc; op = fetch(); n += 1
        if n > INSTRUCTIONS_MAX: no('runs for too long')
        x = op >> 6; y = op >> 3 & 7; z = op & 7
        if x == 1:
            if op == 0x76: no('stops the processor')
            put(y, get(z))
        elif x == 2: alu(y, get(z))
        elif x == 0:
            if z == 0:
                if y == 0: continue
                if y == 1: no('uses AF\'')
                e = fetch(); e -= (e & 128) << 1
                if y == 2:
                    r[0] = r[0] - 1 & 255
                    if r[0]: pc = pc + e & 65535
                elif y == 3 or cond(y - 4): pc = pc + e & 65535
            elif z == 1:
                if y & 1:
                    a, b = pair(2), pair(y >> 1); v = a + b
                    f = f & 0xC4 | v >> 8 & 0x28 | (a ^ b ^ v) >> 8 & 16 | v >> 16; setp(2, v & 65535)
                else: setp(y >> 1, word())
            elif z == 2:
                if y < 4:
                    a = pair(y >> 1)
                    if y & 1: r[7] = rd(a)
                    else: wr(a, r[7])
                else:
                    a = word()
                    if y == 4: wr(a, r[5]); wr(a + 1, r[4])
                    elif y == 5: r[5] = rd(a); r[4] = rd(a + 1)
                    elif y == 6: wr(a, r[7])
                    else: r[7] = rd(a)
            elif z == 3: setp(y >> 1, pair(y >> 1) + (-1 if y & 1 else 1) & 65535)
            elif z == 4: v = get(y); w = v + 1 & 255; put(y, w); f = f & 1 | sz(w) | (16 if v & 15 == 15 else 0) | (4 if v == 127 else 0)
            elif z == 5: v = get(y); w = v - 1 & 255; put(y, w); f = f & 1 | sz(w) | (16 if v & 15 == 0 else 0) | (4 if v == 128 else 0) | 2
            elif z == 6: put(y, fetch())
            elif y < 4: g = f & 0xC4; r[7] = rot(y, r[7]); f = g | r[7] & 0x28 | f & 1
            elif y == 4:
                a = r[7]; c = f & 1; d = 0
                if f & 16 or a & 15 > 9: d = 6
                if c or a > 0x99: d |= 0x60; c = 1
                w = (a - d if f & 2 else a + d) & 255; f = sz(w) | parity[w] | (a ^ w) & 16 | f & 2 | c; r[7] = w
            elif y == 5: r[7] ^= 255; f = f & 0xC5 | r[7] & 0x28 | 18
            elif y == 6: f = f & 0xC4 | r[7] & 0x28 | 1
            else: f = f & 0xC4 | r[7] & 0x28 | (f & 1) << 4 | (f & 1) ^ 1
        else:
            if z == 0:
                if cond(y):
                    if sp == STACK_TOP: break
                    pc = pop()
            elif z == 1:
                if y & 1 == 0:
                    v = pop()
                    if y == 6: r[7] = v >> 8; f = v & 255
                    else: setp(y >> 1, v)
                elif y == 1:
                    if sp == STACK_TOP: break
                    pc = pop()
                elif y == 5: pc = pair(2)
                else: no('uses the other registers' if y == 3 else 'moves the stack')
            elif z == 2:
                a = word()
                if cond(y): pc = a
            elif z == 3:
                if y == 0: pc = word()
                elif y == 1:
                    b = fetch(); k = b & 7; v = get(k); q = b >> 3 & 7
                    if b < 64: put(k, rot(q, v))
                    elif b < 128: w = v & 1 << q; f = f & 1 | 16 | (0 if w else 68) | w & 128 | v & 0x28
                    else: put(k, v & ~(1 << q) if b < 192 else v | 1 << q)
                elif y == 4: a = rd(sp) | rd(sp + 1) << 8; mem[sp], mem[sp + 1] = r[5], r[4]; setp(2, a)
                elif y == 5: r[2], r[3], r[4], r[5] = r[4], r[5], r[2], r[3]
                else: no('uses a port or interrupts')
            elif z == 4:
                a = word()
                if cond(y): push(pc); pc = a
            elif z == 5:
                if y & 1 == 0: push(r[7] << 8 | f if y == 6 else pair(y >> 1))
                elif y == 1: a = word(); push(pc); pc = a
                elif y == 5:
                    b = fetch(); k = b >> 4 & 3
                    if b in (0xA0, 0xA8, 0xB0, 0xB8):
                        s = -1 if b & 8 else 1; c = pair(0); h = pair(2); d = pair(1); many = (c or 65536) if b & 16 else 1
                        if b & 16: n += many - 1
                        for _ in range(many):
                            v = rd(h); wr(d, v); h += s; d += s
                            if many > 1 and at <= d & 65535 <= at + 1: no('copies over itself')
                        c = c - many & 65535; setp(0, c); setp(2, h & 65535); setp(1, d & 65535)
                        v = v + r[7] & 255; f = f & 0xC1 | (4 if c else 0) | v & 8 | (v & 2) << 4
                    elif b & 0xC7 == 0x42:
                        a, v = pair(2), pair(k); c = f & 1
                        if b & 8: w = a + v + c; o = (a ^ w) & (v ^ w); f = 0
                        else: w = a - v - c; o = (a ^ v) & (a ^ w); f = 2
                        f |= w >> 8 & 0xA8 | (64 if w & 65535 == 0 else 0) | (a ^ v ^ w) >> 8 & 16 | o >> 13 & 4 | w >> 16 & 1; setp(2, w & 65535)
                    elif b & 0xC7 == 0x43:
                        a = word()
                        if b & 8: setp(k, rd(a) | rd(a + 1) << 8)
                        else: v = pair(k); wr(a, v & 255); wr(a + 1, v >> 8)
                    elif b == 0x44: v = r[7]; r[7] = 0; alu(2, v)
                    else: no('runs an instruction the format does not allow')
                else: no('uses IX or IY')
            elif z == 6: alu(y, fetch())
            else: no('calls the ROM')
    for k, p in enumerate(pages):
        if p != NO_PAGE: work[p][:] = mem[0x4000 + k * PAGE:0x4000 + (k + 1) * PAGE]
    return n

PARITY = [4 if bin(v).count('1') % 2 == 0 else 0 for v in range(256)]
