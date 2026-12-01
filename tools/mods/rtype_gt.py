#!/usr/bin/env python3
"""R-Type 1.2: Goodboy & Tiboh's 2019 R-Type mod (RTYPE_GT.SCL) as three menu toggles on Dean Woodyatt's R-Type 1.1.

The authors' own code and data are carried unchanged: the AY music player with its 16 tunes and sound effects, the
other AY sound effects player, and the Kempston mouse driver and its hooks. rtype_gt.asm joins them to Dean's build.
Neither this file nor the glue holds anything of the game or the mod: both come from the player's files.

  builds  OUT_DIR   from R-Type 1.1 and the plain tape, Dean's build again (MD5 checked), and from the SCL the three
                    builds the toggles need, each the same length and banks as his: Music, AY effects, no music, Kempston
                    mouse. Also the start state and the intro build, for `patch`.
  patch   OUT.nxc   R-Type 1.2: Dean's 1.1 recipe (its 7 tape targets, tape banks 58-61, REJ1, the intro toggle and
                    4 trainers, all read from the 1.1 patch) plus the three toggles, Music and AY effects, no music never on
                    together. The dumps are found by MD5 under --dumps. Notes and proof lines come from --fields.

Needs Python 3, sjasmplus, the `z80` package (to run the authors' own Hrust 1 depacker) and, for `patch`, the zx0
compressor (NXC_ZX0_DIR). tools/mods/README.md says more."""
import argparse
import glob
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import nxc  # noqa: E402

GLUE_ASM = HERE / 'rtype_gt.asm'
FIELDS = HERE / 'rtype_gt.fields'
SCL_MD5 = '522c2d091676e70c58650e612b807aab'        # RTYPE_GT.SCL, from RTYPE_GT.zip
TAPE_MD5 = '2d1e17efa08a303dc4bb783278f8cfd9'       # R-Type (1988)(Electric Dreams)[a2].tap, the plain tape
PATCH11_MD5 = '3481dc93ebd3ff635942ceb3d40966a6'    # R-Type 1.1
BASE_MD5 = '16e4645ef701f4678d4de7d4fb915cac'       # Dean's r_type_tape_sprites_loading.nex, what 1.1 rebuilds
INTRO_MD5 = '2dcd62b328b955833a88120075dc265e'      # the same with Advanced intro screen on
START_MD5 = 'e9642d1a06747f8398481b0b2dfffc1c'      # Dean's r_type_tape_start.z80, the state the build starts from
INTRO = 'Advanced intro screen'
MUSIC, EFFECTS, MOUSE = 'Music', 'AY effects, no music', 'Kempston mouse'

# ---------------------------------------------------------------- the authors' parts, from the SCL

# The SCL's files are one run of TR-DOS sectors, from track 1 (logical sector 16). The mod's loader reads them by logical
# sector: the Hrust 1 depacker to 0x5B00, the sound bank packed to 0xC000 (bank 7), and the setup code and game packed to
# 0x6000, each unpacked where it lies (catalogue.txt of the analysis).
DEPACKER = (17, 1)
SOUND = (192, 22)
GAME = (214, 73)
GAME_AT = 0x6000
SETUP_END = 0x6513                  # 0x6000-0x6512 the setup screen's code; the game after it
PART2 = (0xDD18, 0x228A)            # the setup code copies the game: 0x6513.. to 0xDD18, then the rest to 0x7000
PART1 = (0x7000, 0x54AE)
PART_MD5 = {'setup': '2896d856584f7f8909470d120a8f3bb9', 'game': '4bdcf16cf2b77930acece94d02bb988a',
            'sound': 'b8dca65521f0226cae704791a095e42d'}


def scl_stream(data):
    """The sectors of an SCL's files, in order."""
    if data[:8] != b'SINCLAIR': raise nxc.Wrong('not an SCL image')
    count, at, out = data[8], 9 + 14 * data[8], b''
    for i in range(count):
        n = data[9 + 14 * i + 13] * 256
        out += data[at:at + n]; at += n
    return out


def depack(depacker, packed, at):
    """Run the mod's own Hrust 1 depacker (0x5B00) on packed, lying at `at`, as its loader does: in place."""
    import z80
    m = z80.Z80Machine()
    m.set_memory_block(0x5B00, depacker)
    m.set_memory_block(at, packed)
    back, sp = 0x5A00, 0x5F00
    m.set_memory_block(sp, bytes((back & 255, back >> 8)))
    m.sp, m.pc, m.hl, m.de = sp, 0x5B00, at, at
    m.set_breakpoint(back)
    for _ in range(100):
        m.ticks_to_stop = 10_000_000
        m.run()
        if m.pc == back: break
    else:
        raise nxc.Wrong('the depacker did not finish')
    if packed[:2] != b'HR': raise nxc.Wrong('not a Hrust 1 block')
    return bytes(m.memory[at:at + (packed[2] | packed[3] << 8)])


def read_scl(path):
    data = Path(path).read_bytes()
    if hashlib.md5(data).hexdigest() != SCL_MD5: raise nxc.Wrong('%s is not RTYPE_GT.SCL (MD5 %s)' % (path, SCL_MD5))
    return data


def parts(scl):
    """{'setup': 0x6000-0x6512, 'game': {address: byte} of the game as the setup code copies it, 'sound': the sound bank
    as it lies at 0xC000}, each checked by MD5."""
    stream = scl_stream(scl)
    def sectors(first, count): return stream[(first - 16) * 256:(first - 16 + count) * 256]
    depacker = sectors(*DEPACKER)
    image = depack(depacker, sectors(*GAME), GAME_AT)
    sound = depack(depacker, sectors(*SOUND), 0xC000)
    setup, game = image[:SETUP_END - GAME_AT], image[SETUP_END - GAME_AT:]
    got = {'setup': setup, 'game': game, 'sound': sound}
    for k, v in got.items():
        if hashlib.md5(v).hexdigest() != PART_MD5[k]: raise nxc.Wrong('the %s part is not as expected' % k)
    mem = {}
    (a2, n2), (a1, n1) = PART2, PART1
    for i in range(n2): mem[a2 + i] = game[i]
    for i in range(n1): mem[a1 + i] = game[n2 + i]
    return {'setup': setup, 'game': mem, 'sound': sound}


def setup_bytes(p, addr, n):
    return p['setup'][addr - GAME_AT:addr - GAME_AT + n]


def game_bytes(p, addr, n):
    return bytes(p['game'][a] for a in range(addr, addr + n))


def setup_check(p, addr, expect):
    """The setup code's bytes at addr, which this file reads values from, are those it was written against."""
    got = setup_bytes(p, addr, len(bytes.fromhex(expect)))
    if got != bytes.fromhex(expect): raise nxc.Wrong('the setup code at %04X is not as expected' % addr)


def sound_numbers(p):
    """{address: effect number} the setup code's SOUND part sets for the music's own sound effects: its run of LD A,n /
    DEC A / LD (nn),A from 0x61F1 to its RET (21 call sites)."""
    code, i, a, out = p['setup'], 0x61F1 - GAME_AT, None, {}
    while code[i] != 0xC9:
        if code[i] == 0x3E: a = code[i + 1]; i += 2
        elif code[i] == 0x3D: a = (a - 1) & 255; i += 1
        elif code[i] == 0x32: out[code[i + 1] | code[i + 2] << 8] = a; i += 3
        else: raise nxc.Wrong('the setup code at %04X is not as expected' % (GAME_AT + i))
    return out


# ---------------------------------------------------------------- the glue

def glue():
    """(rtype_gt.asm's bytes from its ORG, {symbol: address}), assembled with sjasmplus."""
    with tempfile.TemporaryDirectory() as d:
        out, sym = Path(d, 'glue.bin'), Path(d, 'glue.sym')
        subprocess.run(['sjasmplus', '--nologo', '--raw=%s' % out, '--sym=%s' % sym, str(GLUE_ASM)], check=True, capture_output=True)
        syms = {}
        for line in sym.read_text().splitlines():
            m = re.match(r'(\S+): EQU 0x([0-9A-Fa-f]+)', line)
            if m: syms[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        return out.read_bytes(), syms


# ---------------------------------------------------------------- the builds

HOOK_BANK, HOOK_AT = 12, 0x2000     # Dean's hook page: 8K page 24, the low half of 16K bank 12, at 0x2000 in play
SOUND_BANK = 26                     # the glue's SND_PAGE / 2
LEVEL8_BANK, LEVEL8_AT = 61, 0xC4AE  # Dean's tape route keeps level 8's block in bank 61 from offset 0; it runs at 0xC4AE
MOUSE_BANK = 4                      # the mouse driver's bank in the mod, at 0xF618; level 3's block ends at 0xF30B there

# The tune starts: (address, Dean's bytes there, the glue routine its CALL goes to). Each routine does what it replaces.
TUNE_CALLS = [(0xBE2D, '218a7a', 'tick'),       # the game's interrupt: one frame of the player
              (0x8646, 'cdae8b', 'life'),       # a life starts: the level's tune, 0-7
              (0x8634, 'cd9686', 'title'),      # the title, after level 1 is in: tune 8
              (0xC299, 'cd7cf8', 'cleared'),    # a level done: tune 0B, in place of its sound effect
              (0x92D0, 'cd7cf8', 'over'),       # mission over: tune 0A, in place of two sound effects
              (0x92D6, 'cd7cf8', 'over'),
              (0x8BF0, 'cdf0fd', 'cont'),       # the continue screen: tune 0E
              (0x90B7, '328e7a', 'boss'),       # a boss is reached: tune 0D
              (0xFE93, 'afd3fe', 'loaded')]     # after Dean's level load: level 8's boss tune may play once
LEVEL8_CALL = (0xEFE0, 'fd7e05', 'l8')          # level 8's own code: tune 0F, once a level load
PAUSE_CALL = (0x8B80, 'cdc5c2', 'pause')        # the pause: the AY goes quiet first (Music and AY sound effects)
EFFECT_TASKS = (0xBE65, 0xBE66, 0xBE6A, 0xBE6B, 0xBE6F)   # the interrupt's three sound tasks, the mod points at 0xF922
EFFECTS_BLOCK = (0xF87C, 0xFB45)                # the beeper sound effects; the mod's AY ones in their place
EFFECTS_NUMBERS = (0xC00C, 0xBF9B)              # two effect numbers the AY sound effects use differently


def where(addr):
    """(bank, offset) of a game address as the game has its memory: banks 5, 2 and 0."""
    if 0x4000 <= addr < 0x8000: return 5, addr - 0x4000
    if 0x8000 <= addr < 0xC000: return 2, addr - 0x8000
    if 0xC000 <= addr <= 0xFFFF: return 0, addr - 0xC000
    raise ValueError('%04X is not in the game\'s RAM' % addr)


class Build:
    """A .nex whose banks are changed in place: the same header, length and banks."""
    def __init__(self, nex):
        nxc.check_nex(nex)
        self.data = bytearray(nex); self.at = {}
        at = 512 + len(nxc.nex_screen(nex))
        for b in nxc.ORDER:
            if nex[18 + b]: self.at[b] = at; at += nxc.BANK
        if at != len(nex): raise nxc.Wrong('that .nex has data past its banks')

    def get(self, bank, off, n):
        return bytes(self.data[self.at[bank] + off:self.at[bank] + off + n])

    def put(self, bank, off, new, old=None):
        """Write new at bank + off; old, when given, is what must be there first (Dean's bytes)."""
        if bank not in self.at or off + len(new) > nxc.BANK: raise nxc.Wrong('bank %d + %04X is not in the build' % (bank, off))
        if old is not None and self.get(bank, off, len(old)) != bytes(old):
            raise nxc.Wrong('bank %d + %04X holds %s, not %s' % (bank, off, self.get(bank, off, len(old)).hex(), bytes(old).hex()))
        self.data[self.at[bank] + off:self.at[bank] + off + len(new)] = new

    def poke(self, addr, new, old=None):
        bank, off = where(addr)
        self.put(bank, off, bytes(new), None if old is None else bytes.fromhex(old) if isinstance(old, str) else old)

    def call(self, addr, old, to):
        self.poke(addr, b'\xCD' + to.to_bytes(2, 'little'), old)


def effects_player(b, p, stub=None):
    """The mod's other AY sound effects player in place of the beeper ones, and the interrupt's sound tasks pointing at
    its tick; with stub, its first 7 bytes are the music's effect hand-over instead (and its tick returns at once)."""
    lo, hi = EFFECTS_BLOCK
    block = bytearray(game_bytes(p, lo, hi - lo))
    if stub is not None:
        block[:len(stub)] = stub
        block[0xF922 - lo] = 0xC9
    b.poke(lo, block)
    for a in EFFECT_TASKS:
        b.poke(a, game_bytes(p, a, 1))


def music(base, p, code, syms):
    """Music: the authors' sound bank in bank 26, its player ticked from the game's interrupt and its tunes started at the
    game's moments by the glue, the music's own AY sound effects in place of the beeper ones, as the mod's SOUND=MSX."""
    b = Build(base)
    setup_check(p, 0x6178, '21ec62117cf8010700edb0')     # LD HL,62EC; LD DE,F87C; LD BC,7; LDIR: the effect hand-over
    stub = bytearray(setup_bytes(p, 0x62EC, 7))
    if bytes(stub) != bytes.fromhex('f57c321f8ff1c9'): raise nxc.Wrong('the effect hand-over is not as expected')
    stub[3:5] = syms['effect'].to_bytes(2, 'little')     # PUSH AF; LD A,H; LD (effect),A; POP AF; RET
    effects_player(b, p, bytes(stub))
    setup_check(p, 0x6183, '3ec93222f93245c032c58c210000221f8c22208c')   # RETs at F922, C045, 8CC5; 8C1F-8C21 cleared
    b.poke(0xC045, b'\xC9', '21'); b.poke(0x8CC5, b'\xC9', '21'); b.poke(0x8C1F, bytes(3), 'cd7cf8')
    numbers = sound_numbers(p)
    if len(numbers) != 21: raise nxc.Wrong('the music\'s effect numbers are not as expected')
    for a, v in numbers.items(): b.poke(a, bytes((v,)))
    b.put(SOUND_BANK, 0, p['sound'], bytes(len(p['sound'])))
    b.put(HOOK_BANK, syms['pause'] - HOOK_AT, code, bytes(len(code)))
    for addr, old, to in TUNE_CALLS + [PAUSE_CALL]: b.call(addr, old, syms[to])
    addr, old, to = LEVEL8_CALL
    b.put(LEVEL8_BANK, addr - LEVEL8_AT, b'\xCD' + syms[to].to_bytes(2, 'little'), bytes.fromhex(old))
    return bytes(b.data)


def effects(base, p, code, syms):
    """AY sound effects: the mod's other AY sound effects player in place of the beeper ones, without music (SOUND=CPC);
    the AY goes quiet at the pause."""
    b = Build(base)
    effects_player(b, p)
    for a in EFFECTS_NUMBERS: b.poke(a, game_bytes(p, a, 1))
    n = syms['pause_end'] - syms['pause']
    b.put(HOOK_BANK, syms['pause'] - HOOK_AT, code[:n], bytes(n))
    b.call(*PAUSE_CALL[:2], syms[PAUSE_CALL[2]])
    return bytes(b.data)


# The mouse's two pagings of bank 4 through 7FFD, in its input reader (0x8B3E) and its button setting (0xBF6B), become
# MMU7 writes of the same length: the driver and its variables are all in 0xF618-0xF796, which is page 9, the high
# half of bank 4, and bank 0's page 1 comes back after, as 7FFD = 10 brought bank 0 back.
TO_BANK4 = (bytes.fromhex('3e1401fd7fed79'), bytes.fromhex('ed915709000000'))  # LD A,14 LD BC,7FFD OUT (C),A -> NEXTREG 57h,9
BACK_LONG = (bytes.fromhex('3e1001fd7fed79'), bytes.fromhex('ed915701000000'))  # LD A,10 LD BC,7FFD OUT (C),A -> NEXTREG 57h,1
BACK_SHORT = (bytes.fromhex('3e10ed79'), bytes.fromhex('ed915701'))             # LD A,10 OUT (C),A (BC still 7FFD)


def no_7ffd(code, at, changes):
    """code with each (offset, (old, new)) replaced, old checked."""
    code = bytearray(code)
    for off, (old, new) in changes:
        if code[off:off + len(old)] != old: raise nxc.Wrong('the mouse code at %04X is not as expected' % (at + off))
        code[off:off + len(old)] = new
    return bytes(code)


def mouse(base, p):
    """Kempston mouse: the mod's MOUSE option, its driver in bank 4 and its hooks, with its 7FFD pagings made MMU writes."""
    b = Build(base)
    setup_check(p, 0x6109, '21af0022f1732111c022d7772176c82216c021908c360123360423360a2336182336213e0232d47732f1773e1401fd7f'
                'ed79216f631118f6017f01edb0113e8b0e19edb00e0c116093edb03e1001fd7fed792132632224631155bf013100edb00e0c1187bfedb0')
    b.poke(0x73F1, b'\xAF\x00', 'ed78')             # Kempston: always found
    b.poke(0x77D4, b'\x02', '04')                   # the title loop: fewer passes, as its fire test now waits a frame
    b.poke(0x77D7, b'\x11\xC0', '92bf')             # the title's fire test called directly (ENTER, redefine keys, skipped)
    b.poke(0x77F1, b'\x02', '54')
    b.poke(0xC016, b'\x76\xC8', '2804')             # the fire test: only the mouse's fire picks a control, after a frame
    b.poke(0x8C90, bytes.fromhex('01040a1821'), 'ed4ba17afe')    # a life starts with the ship in place, not flying in
    b.put(MOUSE_BANK, 0xF618 - 0xC000, setup_bytes(p, 0x636F, 0x17F), bytes(0x17F))
    b.poke(0x8B3E, no_7ffd(setup_bytes(p, 0x64EE, 0x19), 0x8B3E, [(1, TO_BANK4), (14, BACK_LONG)]), '0e00cd708b2002cbc1cd708b2002cbc9cd708b2002cbd9cd70')
    b.poke(0x9360, setup_bytes(p, 0x6507, 0x0C), 'cb47200acb4f2012cb672028')
    b.poke(0xBF55, no_7ffd(setup_bytes(p, 0x6332, 0x31), 0xBF55, [(0x17, TO_BANK4), (0x26, BACK_SHORT)]),   # mouse buttons as keys
           '112fff01fefeed782fe61f280d14c0677bd608cb3c30fac057681dcb0038e77ae6380f0f0fe521f07206004f0946e160af')
    b.poke(0xBF87, setup_bytes(p, 0x6363, 0x0C), 'cd55bf20fb7afeff28f6c93e')     # the any-key wait waits for a button
    return bytes(b.data)


def md5(data):
    return hashlib.md5(data).hexdigest()


def dean(patch11, tape):
    """(base .nex, intro .nex, start .z80): Dean's 1.1 build rebuilt from the plain tape, each checked by MD5."""
    if md5(patch11) != PATCH11_MD5: raise nxc.Wrong('that is not R-Type 1.1')
    if md5(tape) != TAPE_MD5: raise nxc.Wrong('that is not the plain tape, R-Type (1988)(Electric Dreams)[a2].tap')
    base = nxc.apply(patch11, game=tape)
    intro = nxc.apply(patch11, game=tape, toggles=[INTRO])
    snap = nxc.game_snapshot(nxc.check_key(patch11, tape), tape)
    start = nxc.start_snapshot(snap.header, snap.banks)
    for name, data, want in (('the build', base, BASE_MD5), ('the intro build', intro, INTRO_MD5), ('the start', start, START_MD5)):
        if md5(data) != want: raise nxc.Wrong('%s is not Dean\'s (MD5 %s)' % (name, want))
    return base, intro, start


def builds(patch11, tape, scl):
    """{file name: bytes}: Dean's build, start and intro build, and the three toggles' builds."""
    base, intro, start = dean(patch11, tape)
    p = parts(scl)
    code, syms = glue()
    out = {'base.nex': base, 'intro.nex': intro, 'start.z80': start,
           'music.nex': music(base, p, code, syms), 'effects.nex': effects(base, p, code, syms), 'mouse.nex': mouse(base, p)}
    for name in ('music.nex', 'effects.nex', 'mouse.nex'):
        if len(out[name]) != len(base) or out[name][:512] != base[:512]: raise nxc.Wrong('%s is not the same build shape' % name)
    return out


# ---------------------------------------------------------------- R-Type 1.2

def read_fields(path):
    """{'INF1': {k: v}, 'PRF1': {k: v}, 'HLP1': {k: v}} from lines of `BLOCK key=value`; # starts a comment."""
    out = {'INF1': {}, 'PRF1': {}, 'HLP1': {}}
    for n, line in enumerate(Path(path).read_text(encoding='ascii').splitlines(), 1):
        if not line.strip() or line.startswith('#'): continue
        tag, _, kv = line.partition(' ')
        key, eq, value = kv.partition('=')
        if tag not in out or not eq: raise nxc.Wrong('%s line %d is not BLOCK key=value' % (path, n))
        out[tag][key] = value
    return out


def find_dumps(root, wanted):
    """{MD5: path} of the tape and snapshot files under root with an MD5 in wanted."""
    found = {}
    for path in sorted(glob.glob(os.path.join(root, '**', '*'), recursive=True)):
        if path.lower().endswith(('.tap', '.tzx', '.z80')) and os.path.isfile(path) and os.path.getsize(path) < 400000:
            d = md5(Path(path).read_bytes())
            if d in wanted: found.setdefault(d, path)
    return found


def target_fields(t):
    """The fields a TGT1 entry was made with, as make and add_target take them, and its files' MD5s in order."""
    lines = dict(l.decode('latin-1').partition('=')[::2] for l in t['text'].split(b'\n') if b'=' in l)
    names = [lines['file']] + [lines['file_%d' % k] for k in range(2, len(t['files']) + 1)]
    md5s = [lines['md5']] + [lines['md5_%d' % k] for k in range(2, len(t['files']) + 1)]
    return dict(file=names if len(names) > 1 else names[0], title=lines.get('title'), source=lines.get('source'),
                zxdb_entry=lines.get('zxdb_entry')), md5s


def tape_maps_of(f, opened, t, game):
    """The byte maps of the TAP1 table that serves target t in f, {block field: steps}, as make and add_target take them."""
    for tag, d in nxc.blocks(f)[1]:
        if tag != nxc.TAPE_TAG: continue
        e = nxc.parse_tap1(d)
        if t['index'] in e['targets']:
            table = nxc.parse_tape_table(nxc.tape_table_of(opened[0], e), (game, t['kind'] & ~nxc.KIND_SET))
            return {table['copies'][c][0]: steps for c, steps in table['maps'].items()}
    raise nxc.Wrong('R-Type 1.1 has no tape table for %s' % t['file'])


def remake(patch11, dumps_root, made, fields, work):
    """R-Type 1.2's bytes. made: builds()'s files, written to work for make."""
    f11 = patch11
    for name, data in made.items(): Path(work, name).write_bytes(data)
    have = nxc.targets(f11)
    wanted = {m for t in have for m in target_fields(t)[1]} | {r[3].hex() for r in nxc.rejects_of(f11)}
    found = find_dumps(dumps_root, wanted)
    missing = sorted(wanted - set(found))
    if missing: raise nxc.Wrong('not under %s: the dumps with MD5 %s' % (dumps_root, ', '.join(missing)))
    def game_of(md5s):
        paths = [found[m] for m in md5s]
        return paths if len(paths) > 1 else paths[0]
    def data_of(path):
        if isinstance(path, list): return nxc.FileSet([Path(x).read_bytes() for x in path], [nxc.kind_of_name(x) for x in path])
        return Path(path).read_bytes()
    first, first_md5s = target_fields(have[0])
    game = game_of(first_md5s)
    opened = nxc.check_key(f11, data_of(game))
    more = []
    for t in have[1:]:
        fields_t, md5s = target_fields(t)
        g = game_of(md5s)
        maps = tape_maps_of(f11, nxc.check_key(f11, data_of(g)), t, data_of(g))
        more.append((g, dict(fields_t, tape_maps=maps or None)))
    rejects = [(found[r[3].hex()], r[0], r[4]) for r in nxc.rejects_of(f11)]
    info = dict(nxc.text_fields(f11, b'INF1')); info.update(fields['INF1'])
    proof = dict(nxc.text_fields(f11, b'PRF1')); proof.update(fields['PRF1'])
    for k in [k for k, v in list(info.items()) + list(proof.items()) if v == '']: info.pop(k, None); proof.pop(k, None)
    build_screen = info.pop('build_screen', None)
    info['build'] = info.get('build') or 'r_type_tape_sprites_loading'
    trainers = [d for tag, d in nxc.blocks(f11)[1] if tag == b'TRN1']
    tape_banks = sorted(set(nxc.game_snapshot(opened, data_of(game)).extra))
    w = lambda n: str(Path(work, n))
    f, _ = nxc.make(game, w('base.nex'), first, info, proof=proof, trainer_blocks=trainers,
                    toggles={INTRO: (w('intro.nex'), False), MUSIC: (w('music.nex'), True),
                             EFFECTS: (w('effects.nex'), True), MOUSE: (w('mouse.nex'), True)},
                    rules=[(nxc.RULE_EXCLUDES, MUSIC, EFFECTS)], start=w('start.z80'), tape_banks=tape_banks,
                    more_dumps=more, rejects=rejects)
    game_data = data_of(game)
    if build_screen: f = nxc.set_field(f, game_data, 'build_screen', build_screen)
    if fields['HLP1']: f = nxc.set_help(f, game_data, fields['HLP1'])
    return f, game_data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='job', required=True)
    for name in ('builds', 'patch'):
        s = sub.add_parser(name)
        s.add_argument('--patch11', required=True, help="R-Type 1.1's .nxc")
        s.add_argument('--tape', required=True, help='the plain tape, R-Type (1988)(Electric Dreams)[a2].tap')
        s.add_argument('--scl', required=True, help="RTYPE_GT.SCL, from the authors' RTYPE_GT.zip")
        s.add_argument('-o', '--output', required=True, help='a folder for builds, the .nxc for patch')
        if name == 'patch':
            s.add_argument('--dumps', required=True, help="a folder holding every dump R-Type 1.1 accepts or refuses, found by MD5")
            s.add_argument('--fields', default=str(FIELDS), help='INF1, PRF1 and HLP1 lines (default: rtype_gt.fields)')
    a = ap.parse_args(argv)
    try:
        patch11, tape, scl = (Path(x).read_bytes() for x in (a.patch11, a.tape, a.scl))
        made = builds(patch11, tape, scl)
        if a.job == 'builds':
            os.makedirs(a.output, exist_ok=True)
            for name, data in made.items():
                Path(a.output, name).write_bytes(data)
                print('%-12s %s' % (name, md5(data)))
            return
        with tempfile.TemporaryDirectory() as work:
            f, _ = remake(patch11, a.dumps, made, read_fields(a.fields), work)
        Path(a.output).write_bytes(f)
        print('wrote', a.output, len(f), 'bytes, MD5', md5(f))
    except (nxc.Wrong, OSError, subprocess.CalledProcessError) as e:
        raise SystemExit('Refused: %s' % e)


if __name__ == '__main__':
    main()
