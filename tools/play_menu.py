#!/usr/bin/env python3
"""A published .nxc -> the same patch with the G+H menu in play: its cheats, switched on and off without leaving the game.

    python tools/play_menu.py PATCH GAME [--also TAPE ...] --hook ADDR --expect HEX [--go ADDR] [--way ADDR [--off ADDR]] [--low PAGE] [--bank N] [--moved BANK:OFFSET:LENGTH:ADDR ...] [--late BANK:OFFSET:HEX:GO] [--live N:BANK:OFFSET:WAS:NOW ...]
        [--put BANK:OFFSET:WAS:NOW] [--leave N ...] -o OUT

The menu is firmware/nxcplay.bin, the same code in every patch, in one 16K bank the build does not use. It is the patch's
own start menu (firmware/menu.asm) again, with the cheats alone. The hook is the only thing in the game it needs: three
bytes, JP 0x0EAC, at an instruction that runs every frame of play, always with the ROM mapped at 0 and never in an
interrupt that can come while something else is. --expect is the instructions it takes the place of, 3 to 8 bytes that
can run at any address with interrupts off (no jump, call, EI or DI, no read of the ROM), and --go where the game goes on, by default just after them. 0x0EAC is in the patch's own ROM copy, over the ZX
Printer's COPY routine. A build without a ROM copy, or one whose ROM copy is not what is mapped at the hook, needs --way:
27 bytes of memory, all zero in the build, that the game never uses, for the way in and out. --bank may name a bank the build
lists and leaves empty, if nothing uses it in play. --low names the 8K
page the game has at 0 at the hook when that is not the ROM: one of the build's ROM copies, or any page with --way. Where
the game has not 27 bytes together, --off gives a second place: a hook that never runs with interrupts on needs 8 bytes at
--way and 5 at --off.

--moved says that what the build has in a bank from an offset on is at another address in play, as the game's start copies
it there: the hook is then put in the build's bytes, and the cheats there are switched where they are in play.

A game that is packed or scrambled in the build has neither the hook's bytes nor the cheats' where they are in play. --late
then names an instruction of the build that runs once that is undone, by its place, its bytes and where the game goes on
after it: the first time the hook's bytes are found it puts the hook in, and takes itself out. --put is for a patch whose own
start code changes the unpacked game from a list of its own: the bytes of the build that make it put the hook in too. --live gives a cheat's bytes
as they are in play, without and with it.

The menu writes a cheat only where each byte is the game's own or the cheat's already. A cheat whose place holds something
else in play (code the game moves there and changes, a counter that runs) can only be chosen at the start: --leave takes its
line out of the menu in play.

Everything else is kept as it is, under the patch's own key: the header, the banks changed and every CRC are written
again, each old CRC checked first, for each set as for the default build. A patch that has the menu already is refused:
after a cheat, a name or a help line changes, the menu goes into the patch as it was without it.

Every pass of the hook writes four bytes below SP and two below SP as the instructions there leave it. SP has to be the
game's stack at the hook, not a pointer into its pictures, and this tool cannot see that: docs/MAKING-A-PATCH.md.

    python tools/play_menu.py PATCH GAME --move-way ADDR [ADDR ADDR] -o OUT

moves the way in of a patch that has the menu, for a game found to use the place it was at. With three addresses its
parts of 16, 6 and 5 bytes lie apart; two are the short way in, as --way and --off."""
import argparse
import hashlib
import os
import re
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nxc  # noqa: E402
from automap_fix import offsets, with_chunks  # noqa: E402

BINARY = os.path.join(HERE, '..', 'firmware', 'nxcplay.bin')
PLAY_AT, PLAY_BACK, PLAY_RET = 0x0EAC, 0x0EF0, 0x0F01     # nxcplay.asm's
PLAY_OFF = 0x0F02                                         # and its way in for a hook with interrupts always off
WAY_SIZE = 27
WAY_PARTS = 16, 6, 5                                      # in; out with interrupts on; out with them off
COPY_END = 0x0F0A                                         # what is compared of the ROM's COPY routine
COPY_CRC = 0x7404F647                                     # the CRC-32 of 0x0EAC to 0x0F0A in the 48K ROM
FONT, FONT_CRC = 0x3B00, 0xA71A1CF0                      # where the bank has the font; the 48K ROM's
DESC_MAX = 0x2000
OUT_AT, OUT_MAX = 0x1FC0, 64                              # the way out of a hook with its way in in its own place
FREE_MAX = 128                                            # the bytes --free may change, those between two keys' code included
MARK = b'NXPM\x01'
JUMPS = {0xC3, 0xCD} | {k | n for n in (0xC2, 0xC4) for k in range(0, 64, 8)}        # JP and CALL, and each with a condition
LOADS = {0x01, 0x11, 0x21}                              # LD BC, DE, HL (and IX, IY) with a number, which may be an address


def in_memory(address):
    """(bank, offset) of an address from 0x4000 in play. The header's entry bank is the start-up code's, which puts bank
    0 at 0xC000 before the game runs; a game that pages another there needs a hook and a way in below it."""
    return {1: 5, 2: 2, 3: 0}[address >> 14], address & 0x3FFF


def movable(code):
    """Wrong unless code is whole Z80N instructions that do the same at any address, with interrupts off and the menu's
    bank at 0."""
    bad = lambda why: nxc.Wrong('the hook takes the place of %s: %s' % (code.hex(' '), why)); i = 0
    word = {0x01, 0x11, 0x21, 0x31, 0x22, 0x2A, 0x32, 0x3A}
    flow = {0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0x76, 0xC3, 0xC9, 0xCD, 0xE9, 0xF3, 0xFB} | {k | n for n in (0xC0, 0xC2, 0xC4, 0xC7) for k in range(0, 64, 8)}
    size = lambda op: 3 if op in word else 2 if op & 0xC7 in (0x06, 0xC6) or op in (0xD3, 0xDB) else 1
    while i < len(code):
        op, n = code[i], 1; left = code[i:] + bytes(4)
        if op in (0xDD, 0xFD):
            op = left[1]
            if op in (0xDD, 0xED, 0xFD) or op in flow: raise bad('an instruction that cannot be moved')
            at_hl = op in (0x34, 0x35, 0x36) or op != 0x76 and (0x40 <= op < 0x80 and (op & 7 == 6 or 0x70 <= op < 0x78) or 0x80 <= op < 0xC0 and op & 7 == 6)
            n = 4 if op == 0xCB else 1 + size(op) + at_hl; address = left[2:4]
        elif op == 0xCB: n = 2
        elif op == 0xED:
            op = left[1]; n = 4 if op & 0xC7 == 0x43 or op in (0x34, 0x35, 0x36, 0x8A, 0x91) else 3 if op in (0x27, 0x92) else 2; address = left[2:4]
            if op & 0xC7 in (0x45, 0x46) or op in (0x57, 0x5F, 0x98): raise bad('an instruction that cannot be moved')
            if op in (0x91, 0x92) and address[0] in (0x50, 0x8E) or op & 0xC7 == 0x41: raise bad('it can page the memory the menu is in')
            op = 0x22 if op & 0xC7 == 0x43 else 0
        else:
            if op in flow: raise bad('an instruction that cannot be moved')
            if op == 0xD3 and left[1] != 0xFE: raise bad('it can page the memory the menu is in')
            n = size(op); address = left[1:3]
        if op in (0x22, 0x2A, 0x32, 0x3A) and struct.unpack('<H', address)[0] < 0x4000: raise bad('it reads or writes the ROM')
        i += n
    if i != len(code): raise bad('the last instruction is not whole')


def layout(binary):
    """Where the tool's bytes go in the assembled bank, found by the code round them: {name: offset}."""
    at = {'page': 5, 'desc_ptr': 6, 'font': 8, 'hook': 9, 'free': 11, 'site': 14, 'late': 17, 'off': 21, 'put': 25, 'desc': len(binary)}
    way = bytes.fromhex('f5ed57eab40eed57f3ed9150')
    back = b'\xed\x91\x50\xff'
    if binary[:len(MARK)] != MARK or binary[PLAY_AT:PLAY_AT + len(way)] != way or binary[PLAY_BACK - 4:PLAY_BACK] != back or binary[PLAY_RET - 4:PLAY_RET] != back:
        raise nxc.Wrong('firmware/nxcplay.bin is not the one this tool knows')
    at['play_page'] = PLAY_AT + len(way)
    at['x_len'] = len(way)
    second = binary.find(b'\xed\x91\x51', PLAY_RET); out = binary.find(b'\xf1\xea', at['play_page'])          # POP AF, JP PE
    if min(second, out) < 0: raise nxc.Wrong('firmware/nxcplay.bin is not the one this tool knows')
    at['play_page1'] = second + 3
    at['d1'] = out + 5; at['c1'] = at['d1'] + 10
    at['d2'] = at['c1'] + 2 + 3 + 1; at['c2'] = at['d2'] + 10
    for k in ('c1', 'c2'):
        if binary[at[k] - 2:at[k]] != b'\xed\x8a': raise nxc.Wrong('firmware/nxcplay.bin is not the one this tool knows')
    return at


def rom_copies(nex):
    """[(bank, offset in it)] of each 8K page of the build that is the 48K ROM's first, by its COPY routine: as the ROM
    has it, or with this menu's way in over it."""
    out = []
    for b, at in offsets(nex).items():
        for half in (0, 0x2000):
            page = nex[at + half:at + half + 0x2000]
            if zlib.crc32(page[PLAY_AT:COPY_END]) == COPY_CRC or page[PLAY_AT:PLAY_AT + 12] == bytes.fromhex('f5ed57eab40eed57f3ed9150'):
                out.append((b, half))
    return out


def in_play(bank, offset, moved):
    """(bank, offset) in play of a byte the build has at bank and offset."""
    for b, o, n, to in moved:
        if b == bank and o <= offset < o + n: return in_memory(to + offset - o)
    return bank, offset


def in_build(address, moved):
    """(bank, offset) in the build of what is at an address in play."""
    for b, o, n, to in moved:
        if to <= address < to + n: return b, o + address - to
    return in_memory(address)


def short_way(page, low=0xFF):
    """The way in, and the way out, for a hook where interrupts are always off: 8 and 5 bytes. The bank does the rest."""
    return b'\xf3\xed\x91\x50' + bytes((page,)) + b'\xc3' + struct.pack('<H', PLAY_OFF), b'\xed\x91\x50' + bytes((low,)) + b'\xc9'


def way(at, page, low=0xFF):
    """The way in and out as WAY_SIZE bytes at the address at, in the game's own memory. low: the page it has at 0."""
    code = b'\xf5\xed\x57\xea' + struct.pack('<H', at + 8) + b'\xed\x57\xf3\xed\x91\x50' + bytes((page,)) + b'\xc3' + struct.pack('<H', PLAY_AT + 13)
    back = b'\xed\x91\x50' + bytes((low,))
    return code + back + b'\xfb\xc9' + back + b'\xc9'


def stack_way(code, go, page, low=0xFF, ints=True):
    """The way in and out of a game with no memory to spare: (the 8 bytes in, the bank's code at OUT_AT). code: the whole
    instructions the hook takes the place of; ints: interrupts are always on there, or always off. The way out is six bytes
    under the game's stack pointer, which an interrupt could use too."""
    movable(code)
    if len(code) > 32: raise nxc.Wrong('the way in in the hook\'s own place takes 32 bytes at most')
    leave = b'\xed\x91\x50' + bytes((low,)) + (b'\xfb\xc9' if ints else b'\xc9\0')      # EI, RET, or RET
    push = lambda v: b'\xed\x8a' + v[::-1]                     # PUSH nn has the high byte first
    # PUSH go; PUSH HL, PUSH AF, LD HL,-4, ADD HL,SP, POP AF, EX (SP),HL: where the six bytes will be; they are pushed; RET to them
    out = code + push(struct.pack('<H', go)) + bytes.fromhex('e5f521fcff39f1e3') + push(leave[4:]) + push(leave[2:4]) + push(leave[:2]) + b'\x33' * 6 + b'\xc9'
    assert len(out) <= OUT_MAX
    return short_way(page, low)[0], out


def shown(f, leave=()):
    """The cheats with a line in play: (number, name, POKEs), the number the start menu's. leave: numbers without one.
    An address a cheat POKEs twice has its last value, as at the start."""
    got = [(i, name, [(b, o, v) for (b, o), v in {(b, o): v for b, o, v in pokes}.items()])
           for i, (_, name, pokes) in enumerate(nxc.trainers(f)[:nxc.TRAINERS_SHOWN], 1)]
    if not got: raise nxc.Wrong('the patch has no cheats for a menu in play')
    if set(leave) - {i for i, _, _ in got}: raise nxc.Wrong('there is no cheat %d to leave out' % min(set(leave) - {i for i, _, _ in got}))
    got = [t for t in got if t[0] not in leave]
    if not got: raise nxc.Wrong('no cheat is left for the menu in play')
    return got


def clashes(f, leave=()):
    """The pairs of cheats that give one byte two values, by number: in play the second is not written while the first is
    on, as the byte is then neither the game's nor its own."""
    got = [(i, {(b, o): v for b, o, v in pokes}) for i, _, pokes in shown(f, leave)]
    return [(i, j) for k, (i, a) in enumerate(got) for j, b in got[k + 1:] if any(b.get(at, v) != v for at, v in a.items())]


def head(f):
    """The menu's texts before the version, as `description` writes them: the title, the publisher, an empty line, the patch's author."""
    title = next((t['title'] for t in nxc.targets(f) if t.get('title')), b'') or b''
    return [nxc.menu_text(v, n) + b'\0' for v, n in ((title.upper(), nxc.MENU_TITLE), (nxc.inf1_value(f, 'publisher') or b'', nxc.MENU_ROW),
                                                     (b'', 0), (nxc.inf1_value(f, 'patch_by') or b'', nxc.CREDIT_NAME))]


def versions_in_play(f, nex):
    """The version numbers the G+H menu inside a built .nex shows, as text; empty without such a menu or number. The menu's
    text is part of the build: `nxc.py version` gives the patch a new number and leaves the old one there."""
    texts = head(f); got = set()
    for at in {i for key in (b''.join(texts), texts[-1]) if len(key) > 4 for i in ends(nex, key)}:
        ver, end, _ = nex[at:at + nxc.VERSION_MAX + 1].partition(b'\0')
        if end and ver[:1].isdigit() and not ver.strip(b'0123456789.'): got.add(ver.decode())
    return got


def ends(data, key):
    at = data.find(key)
    while at >= 0:
        yield at + len(key)
        at = data.find(key, at + 1)


def description(f, base, leave=(), moved=(), live=()):
    """The menu's description with the cheats' lines alone, their data after it, and how many lines. The data: for each
    POKE its 8K page, the offset in it, its value and the build's own byte."""
    got = shown(f, leave)
    helps = nxc.help_texts(f)
    ver = nxc.inf1_value(f, 'version') or b''
    d = bytearray((nxc.DESC_FIXED | (nxc.DESC_VERSION if ver else 0), nxc.OLD_HOLD, len(got)))
    d += b''.join(head(f))
    if ver: d += nxc.menu_text(ver, nxc.VERSION_MAX) + b'\0'
    offs = offsets(base); data = bytearray(); where = []
    for i, name, pokes in got:
        d += bytes(3) + nxc.menu_text(name.encode(), 25) + b'\0' + nxc.menu_text(helps.get('trainer_%d' % i, '').encode(), nxc.HELP_MAX) + b'\0'
        now = [q for q in live if q[0] == i]
        if now:
            where.append(len(data)); data += bytes((sum(len(q[3]) for q in now),))
            for _, b, o, was, val in now:
                if not 0 <= b < 112 or not 0 <= o <= nxc.BANK - len(was) or len(was) != len(val) or was == val or not was: raise nxc.Wrong('the cheat %s has no such bytes in play' % name)
                for k in range(len(was)): data += struct.pack('<BHBB', 2 * b + (o + k >> 13), o + k & 0x1FFF, val[k], was[k])
            continue
        if any(b not in offs for b, _, _ in pokes): raise nxc.Wrong('the cheat %s POKEs a bank only an option has' % name)
        if all(base[offs[b] + o] == v for b, o, v in pokes): raise nxc.Wrong('the cheat %s changes nothing in this build' % name)
        where.append(len(data)); data += bytes((len(pokes),))
        for b, o, v in pokes:
            pb, po = in_play(b, o, moved); data += struct.pack('<BHBB', 2 * pb + (po >> 13), po & 0x1FFF, v, base[offs[b] + o])
    return d, data, where


def option_banks(st, bl):
    """The banks any option of the patch writes."""
    return {b for t, d in bl if t in (nxc.SET_TAG, nxc.BIG_TAG) for b, _ in nxc.read_set(st, nxc.parse_set(d, big=(t == nxc.BIG_TAG)))[1]}


def started_inside(base, hook, end):
    """Wrong if the build's start-up code jumps to the game inside the bytes from hook to end."""
    offs = offsets(base); start = base[offs[base[139]]:][:nxc.BANK] if base[139] in offs else b''
    for to in range(hook + 1, end):
        if b'\xc3' + struct.pack('<H', to) in start: raise nxc.Wrong('the start-up code goes on at 0x%04X, inside the bytes the hook takes' % to)


def jumped_into(base, hook, code, moved=()):
    """What in the build may go on inside the three bytes the hook's JP takes, or may write the instructions the hook takes
    the place of: [text]. Data can look like either, so this is for a person to judge. A jump whose distance or address the
    game works out itself shows only as a run of like instructions, or as the address being loaded."""
    offs = offsets(base); out = []; end = hook + 3
    for b in sorted(offs):
        d = base[offs[b]:offs[b] + nxc.BANK]
        for to in range(hook + 1, hook + len(code)):
            at = d.find(struct.pack('<H', to), 1)
            while at > 0:
                if d[at - 1] in JUMPS and to < end or d[at - 1] in LOADS and hook >= 0x4000:
                    out.append('bank %d offset 0x%04X has %02X %04X%s' % (b, at - 1, d[at - 1], to, '' if d[at - 1] in JUMPS else ', which may be an address to go on at or to write to'))
                at = d.find(struct.pack('<H', to), at + 1)
        for to in range(hook - 1, hook + len(code)) if hook >= 0x4000 else ():
            at = d.find(struct.pack('<H', to), 2)
            while at > 0:
                if d[at - 1] == 0x22 or d[at - 1] == 0x32 and to >= hook or d[at - 2] == 0xED and d[at - 1] in (0x43, 0x53, 0x73):
                    out.append('bank %d offset 0x%04X has %02X %04X, which writes what the hook takes the place of' % (b, at - 1, d[at - 1], to))
                at = d.find(struct.pack('<H', to), at + 1)
    b, o = in_build(hook, moved)
    if b not in offs: return out
    d = base[offs[b]:offs[b] + nxc.BANK]
    for i in range(max(0, o - 129), min(len(d) - 1, o + 127)):
        if d[i] in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38) and not o <= i < o + len(code):
            to = i + 2 + (d[i + 1] ^ 0x80) - 0x80
            if o < to < o + 3: out.append('0x%04X has %02X to 0x%04X' % (hook + i - o, d[i], hook + to - o))
    for step in range(1, 5):
        if d[max(0, o - step):o - step + len(code)] == code or d[o + step:o + step + len(code)] == code:
            out.append('it is in a run of like instructions, which games enter at a place they work out'); break
    return out


def plan(f, base, hook, expect, go=None, bank=None, way_at=None, free=None, leave=(), moved=(), low=0xFF, late=None, live=(), used=(), off=None, put=None):
    """(the menu's bank, its 16K, {(bank, offset): bytes} for the rest of the build, which are the hook and the way in,
    {(bank, offset): bytes} that no option or cheat may change: all the hook takes the place of). base: the default build
    without the menu. used: banks its options write. free: (address, bytes there, bytes to put there)."""
    if not 3 <= len(expect) <= 8: raise nxc.Wrong('the hook takes the place of 3 to 8 bytes of whole instructions')
    movable(expect); end = hook + len(expect); go = end if go is None else go
    if not 0 <= hook < 0x10000 or hook >> 14 != end - 1 >> 14 or hook < 0x2000 < end: raise nxc.Wrong('the hook must be in one 16K of memory, or in the ROM\'s first 8K')
    if not 0 <= go < 0x10000: raise nxc.Wrong('there is no memory at 0x%X to go on at' % go)
    offs = offsets(base); roms = rom_copies(base); header = base[:512]
    for b, o, n, to in moved:
        if b not in offs or n < 1 or o < 0 or o + n > nxc.BANK or to < 0x4000 or to + n > 0x10000: raise nxc.Wrong('the build has no such block to move')
    if low != 0xFF and (not 0 <= low < 224 or way_at is None and (low >> 1, (low & 1) << 13) not in roms): raise nxc.Wrong('a page at 0 that is not a ROM copy needs --way')
    if off is not None and way_at is None: raise nxc.Wrong('--off goes with --way')
    started_inside(base, hook, end)
    if not roms and way_at is None: raise nxc.Wrong('the build carries no copy of the ROM for the way in: it needs --way')
    big = nxc.big_sets(f)
    taken = {b for b in range(112) if header[18 + b]} | {b for e in big for b in e['added']}
    for top in [d[2] for t, d in nxc.blocks(f)[1] if t == b'OPT1'] + [e['top'] for e in big]:
        if top > max(taken): taken |= set(range(max(taken) + 1, top + 1))      # (memory the build uses and does not list)
    taken |= set(used)
    if bank is None:
        spare = [b for b in range(47, 7, -1) if b not in taken]
        if not spare: raise nxc.Wrong('no spare bank below 48')
        bank = spare[0]
    elif not 8 <= bank <= nxc.NEXT_1MB: raise nxc.Wrong('the menu\'s bank is one from 8 to %d' % nxc.NEXT_1MB)
    elif bank in taken and (bank not in offs or bank in used or any(base[offs[bank]:offs[bank] + nxc.BANK])): raise nxc.Wrong('bank %d is in use' % bank)
    binary = open_binary(); at = layout(binary); M = bytearray(binary.ljust(nxc.BANK, b'\0'))
    pages = {2 * b + h: at_ + 0x2000 * h for b, at_ in offs.items() for h in (0, 1)}      # the font: after the ROM copy, or anywhere
    fonts = [base[pages[p] + 0x1D00:pages[p] + 0x2000] for p in [2 * b + (half >> 13) + 1 for b, half in roms] + sorted(pages) if p in pages]
    font = next((x for x in fonts if zlib.crc32(x) == FONT_CRC), None)
    if font is None: M[at['font']] = 1
    else: M[FONT:FONT + 768] = font
    desc, data, where = description(f, base, leave, moved, live)
    start = at['desc'] + len(desc) + 3 * len(where)
    for w in where: desc += struct.pack('<HB', start + w, 0)
    if start + len(data) > DESC_MAX: raise nxc.Wrong('the menu\'s lines are too long for its page')
    M[at['desc']:at['desc'] + len(desc) + len(data)] = desc + data
    M[at['page']] = 2 * bank; struct.pack_into('<H', M, at['hook'], hook)
    struct.pack_into('<H', M, at['desc_ptr'], at['desc'])
    M[at['play_page']] = 2 * bank; M[at['play_page1']] = 2 * bank + 1
    for k in ('d1', 'd2'): M[at[k]:at[k] + len(expect)] = expect
    for k in ('c1', 'c2'): M[at[k]:at[k] + 2] = struct.pack('>H', go)
    changes = {}
    if way_at is not None and off is not None:
        for at_, code in zip((way_at, off), short_way(2 * bank, low)):
            where_ = in_memory(at_) if 0x4000 <= at_ < 0x10000 else (None, 0)
            if where_[0] not in offs or where_[1] + len(code) > nxc.BANK or any(base[offs[where_[0]] + where_[1]:][:len(code)]): raise nxc.Wrong('the build does not have %d zeros at 0x%04X' % (len(code), at_))
            changes[where_] = code
        if abs(way_at - off) < 8: raise nxc.Wrong('the way out is in the way in')
        M[PLAY_RET - 4:PLAY_RET] = b'\xc3' + struct.pack('<H', off) + b'\0'
        struct.pack_into('<HH', M, at['off'], way_at, off)
    elif way_at is not None:
        if not 0x4000 <= way_at <= 0x10000 - WAY_SIZE or (way_at >> 14) != (way_at + WAY_SIZE - 1) >> 14: raise nxc.Wrong('the way in must be in one 16K of memory from 0x4000')
        where_ = in_memory(way_at)
        if where_[0] not in offs or any(base[offs[where_[0]] + where_[1]:][:WAY_SIZE]): raise nxc.Wrong('the build does not have %d zeros at 0x%04X' % (WAY_SIZE, way_at))
        changes[where_] = way(way_at, 2 * bank, low)
        M[PLAY_BACK - 4:PLAY_BACK] = b'\xc3' + struct.pack('<H', way_at + 16) + b'\0'
        M[PLAY_RET - 4:PLAY_RET] = b'\xc3' + struct.pack('<H', way_at + 22) + b'\0'
    if way_at is None: M[PLAY_BACK - 1] = M[PLAY_RET - 1] = low
    for b, half in roms if way_at is None else []:
        changes[(b, half + PLAY_AT)] = bytes(M[PLAY_AT:at['play_page'] + 1])
        changes[(b, half + PLAY_BACK)] = b'\xfb\xc9'
        changes[(b, half + PLAY_RET)] = b'\xc9'
    if set(q[0] for q in live) - {i for i, _, _ in shown(f, leave)}: raise nxc.Wrong('there is no such cheat in the menu to give bytes in play for')
    jump = b'\xc3' + struct.pack('<H', PLAY_AT if way_at is None else way_at)
    if late and put: raise nxc.Wrong('--late and --put are two ways to do one thing')
    if late:
        b, o, first, to = late; movable(first); hb, ho = in_memory(hook) if hook >= 0x4000 else (None, 0); at_, code = struct.unpack_from('<HH', M, at['late'])
        if hb is None or not 3 <= len(first) <= 8 or not 0 <= to < 0x10000 or not 0 <= o <= nxc.BANK - len(first): raise nxc.Wrong('the first hook takes 3 to 8 bytes in one bank, and the real one is in memory')
        if ho >> 13 != ho + len(expect) - 1 >> 13 or o >> 13 != o + 2 >> 13: raise nxc.Wrong('the first hook and the real one must each be in one 8K page')
        struct.pack_into('<BHBHBH', M, at_, 2 * hb + (ho >> 13), 0xE000 | ho & 0x1FFF, len(expect), struct.unpack('<H', jump[1:])[0], 2 * b + (o >> 13), 0xE000 | o & 0x1FFF)
        for d in struct.unpack_from('<HH', M, at_ + 9): M[d:d + len(first)] = first; M[d + 10:d + 12] = struct.pack('>H', to)
        M[PLAY_AT + 13:PLAY_AT + 16] = b'\xc3' + struct.pack('<H', code); struct.pack_into('<BH', M, at['site'], b, o)
        places = [(b, o)] if b in offs and base[offs[b] + o:][:len(first)] == first else []; expect = first
    elif put:
        b, o, was, now = put
        if hook < 0x4000 or not 0 <= o <= nxc.BANK - len(was) or not 3 <= len(was) == len(now) <= 255 or was == now or jump not in now or expect not in now: raise nxc.Wrong('what puts the hook in has the bytes it takes the place of and the JP to 0x%04X in it' % struct.unpack('<H', jump[1:])[0])
        if b not in offs or base[offs[b] + o:][:len(was)] != was: raise nxc.Wrong('the build does not have those bytes at bank %d offset 0x%04X' % (b, o))
        places = [(b, o)]; expect, jump = was, now
        struct.pack_into('<BH', M, at['site'], b, o + now.index(b'\xc3' + struct.pack('<H', PLAY_AT if way_at is None else way_at))); struct.pack_into('<BHB', M, at['put'], b, o, len(now))
    elif hook < 0x2000:
        places = [(b, half + hook) for b, half in roms if base[offs[b] + half + hook:][:len(expect)] == expect]
    elif hook < 0x4000: raise nxc.Wrong('a hook in the ROM must be in its first 8K')
    else:
        p = in_build(hook, moved); b, places = p[0], [p]
        if b not in offs or in_build(end - 1, moved) != (b, p[1] + len(expect) - 1) or base[offs[b] + p[1]:][:len(expect)] != expect: places = []
        struct.pack_into('<BH', M, at['site'], *p)
    if not places: raise nxc.Wrong('the build does not have those bytes at 0x%04X' % hook)
    for p in places:
        if any(p[0] == b and p[1] < o + len(v) and o < p[1] + len(expect) for (b, o), v in changes.items()): raise nxc.Wrong('the hook is in the way in')
        changes[p] = jump
    if free:
        at_, was, now = free; p = in_build(at_, moved) if 0x4000 <= at_ < 0x10000 else (None, 0)
        if not 1 <= len(was) == len(now) <= FREE_MAX or was == now: raise nxc.Wrong('the freed key takes 1 to %d bytes and as many in their place' % FREE_MAX)
        if p[0] not in offs or p[1] + len(was) > nxc.BANK or in_build(min(at_ + len(was) - 1, 0xFFFF), moved) != (p[0], p[1] + len(was) - 1) or base[offs[p[0]] + p[1]:][:len(was)] != was: raise nxc.Wrong('the build does not have those bytes at 0x%04X' % at_)
        held = {q: max(len(v), len(expect) if q in places else 0) for q, v in changes.items()}
        if any(b == p[0] and p[1] < o + n and o < p[1] + len(was) for (b, o), n in held.items()): raise nxc.Wrong('the freed key is in the hook or the way in')
        changes[p] = now
        if p == in_memory(at_): struct.pack_into('<HB', M, at['free'], at_, len(now))
        elif put: raise nxc.Wrong('--put and a freed key in code the game moves take the same place in the menu')
        else: struct.pack_into('<BHB', M, at['put'], *p, len(now))
    return bank, bytes(M), changes, {p: expect for p in places}


def way_parts(nex, offs, code):
    """(the way in's address, [(address, length)] of its parts) of a menu whose way in and out is in memory. The three
    parts are the way in, the way out with interrupts on and the one with them off; together unless --move-way put them apart.
    A short way in has two, of 8 and 5 bytes; one in the hook's own place is all there is."""
    short = struct.unpack_from('<HH', code, 21)
    if short[0] and short[1] < 0x4000: return short[0], [short]
    if short[0]: return short[0], list(zip(short, (8, 5)))
    on, off = (struct.unpack_from('<H', code, at - 3)[0] for at in (PLAY_BACK, PLAY_RET)); b, o = struct.unpack_from('<BH', code, 14)
    to = struct.unpack_from('<H', nex, offs[b] + o + 1)[0] if b in offs and nex[offs[b] + o] == 0xC3 else on - WAY_PARTS[0]
    if (on, off) == (to + 16, to + 22) or not 0x4000 <= to <= 0x10000 - WAY_PARTS[0]: return on - 16, [(on - 16, WAY_SIZE)]
    return to, list(zip((to, on, off), WAY_PARTS))


def places(nex):
    """{(bank, offset)} of what this tool put in a build outside its bank, and (its bank, None); empty without the menu."""
    offs = offsets(nex); bank = next((b for b, a in offs.items() if nex[a:a + len(MARK)] == MARK), None)
    if bank is None: return set()
    code = nex[offs[bank]:offs[bank] + nxc.BANK]; own = bytes((code[PLAY_AT + 12],))
    out = {(bank, None)}
    entry = code[PLAY_AT:PLAY_AT + 12]; hook = struct.unpack_from('<H', code, 9)[0]; low = []
    short = struct.unpack_from('<HH', code, 21)
    if short[0]:                                             # a short way in and out
        to, parts = way_parts(nex, offs, code); low = [(b, half) for b, half in rom_copies(nex) if b != bank]
        out |= {(b, o + i) for at, n in parts for b, o in [in_memory(at)] for i in range(n)}
    elif code[PLAY_BACK - 4] == 0xC3:                          # a way in in memory
        to, parts = way_parts(nex, offs, code)
        out |= {(b, o + i) for at, n in parts for b, o in [in_memory(at)] for i in range(n)}
        low = [(b, half) for b, half in rom_copies(nex) if b != bank]
    else:
        to = PLAY_AT
        low = [(b, half) for b, a in offs.items() for half in (0, 0x2000) if b != bank and nex[a + half + PLAY_AT:][:13] == entry + own]
        out |= {(b, half + i) for b, half in low for i in (*range(PLAY_AT, PLAY_AT + 13), PLAY_BACK, PLAY_BACK + 1, PLAY_RET)}
    site = struct.unpack_from('<BH', code, 14)
    for b, o in [(b, half + hook) for b, half in low] if site[0] == 0xFF else [site]:
        if nex[offs[b] + o:][:3] == b'\xc3' + struct.pack('<H', to): out |= {(b, o + i) for i in range(3)}
    b, o, n = struct.unpack_from('<BHB', code, 25); out |= {(b, o + i) for i in range(n)}
    at, n = struct.unpack_from('<HB', code, 11)
    return out | {(b, o + i) for b, o in ([in_memory(at)] if n else []) for i in range(n)}


def bake_header(header, bank):
    """A build's header with the menu's bank in it."""
    out = bytearray(header)
    if not out[18 + bank]: out[18 + bank] = 1; out[9] += 1
    return out


def bake(nex, bank, page, changes, before=None):
    """nex with the menu's bank and the changes in it. before: {place: the bytes there in the default build}, checked."""
    header = bake_header(nex[:512], bank); offs = offsets(nex)
    out = bytearray(header) + nex[512:512 + nxc.screen_size(nex[10])]
    for b in nxc.ORDER:
        if not header[18 + b]: continue
        if b == bank: out += page; continue
        part = bytearray(nex[offs[b]:offs[b] + nxc.BANK])
        for (cb, o), v in changes.items():
            if cb == b:
                if before is not None and part[o:o + len(before[(cb, o)])] != before[(cb, o)]: raise nxc.Wrong('a set changes the bytes the menu needs, at bank %d offset 0x%04X' % (b, o))
                part[o:o + len(v)] = v
        out += part
    return bytes(out)


def sites(table, changes, nex, whole):
    """SIT1's table for nex: the places the old table (unpacked) has and those of changes, with nex's bytes. Every game file
    that made the old build then makes this one."""
    offs = offsets(nex); cover = {}; i = 2
    for _ in range(struct.unpack_from('<H', table)[0] if table else 0):
        b, o, n = struct.unpack_from('<BHH', table, i); i += 5 + n; cover.setdefault(b, set()).update(range(o, o + n))
    for (b, o), v in changes.items():
        if b not in whole: cover.setdefault(b, set()).update(range(o, o + len(v)))
    out = bytearray(); count = 0
    for b in [b for b in nxc.ORDER if b in cover]:
        at = sorted(cover[b]); ends = [k for k in range(1, len(at)) if at[k] != at[k - 1] + 1] + [len(at)]; k = 0
        for e in ends: out += struct.pack('<BHH', b, at[k], e - k) + nex[offs[b] + at[k]:offs[b] + at[k] + e - k]; count += 1; k = e
    return struct.pack('<H', count) + bytes(out)


def add(f, game, hook, expect, go=None, bank=None, way_at=None, free=None, leave=(), moved=(), low=0xFF, late=None, live=(), off=None, put=None):
    """The patch f (bytes) for game with the menu in play. -> (new patch, report)."""
    opened = nxc.check_key(f, game); st, bl, crc, size = opened[:4]
    old = nxc.apply(f, game=game)
    if zlib.crc32(old) != crc or len(old) != size: raise nxc.Wrong('the patch does not rebuild its own OUT1')
    if any(old[a:a + len(MARK)] == MARK for a in offsets(old).values()): raise nxc.Wrong('the patch has the menu in play already: start from the one without it')
    return written(f, game, old, st, bl, leave, live, *plan(f, old, hook, expect, go, bank, way_at, free, leave, moved, low, late, live, option_banks(st, bl), off, put))


def by_stack(f, game, old, st, bl, bank, M, hook, site, to, code, ints, low, had):
    """move_way() with the way out on the game's stack, and the way in at the address to, or if None where the hook's JP is."""
    at = layout(open_binary()); offs = offsets(old); go = struct.unpack_from('>H', M, at['c1'])[0]; n = go - hook
    if ints is None or (code is None) != (to is not None): raise nxc.Wrong('a way out by the stack needs whether interrupts are on, and with the way in in the hook\'s own place the instructions there')
    if not 3 <= n <= 8: raise nxc.Wrong('the game goes on at 0x%04X and not after the hook' % go)
    if to is not None: code = bytes(M[at['d1']:at['d1'] + n])
    elif len(code) < 8: raise nxc.Wrong('the way in in the hook\'s own place needs 8 bytes or more of whole instructions')
    if hook >> 14 != hook + len(code) - 1 >> 14 or hook < 0x4000: raise nxc.Wrong('the hook\'s own place must be in one 16K of memory from 0x4000')
    if bytes(M[at['d1']:at['d1'] + n]) + old[offs[site[0]] + site[1] + n:][:len(code) - n] != code: raise nxc.Wrong('the game does not have %s at 0x%04X' % (code.hex(), hook))
    if any(M[OUT_AT:OUT_AT + OUT_MAX]): raise nxc.Wrong('the menu\'s lines are too long for the way out behind them')
    started_inside(old, hook, hook + len(code)); changes = {in_memory(a): bytes(m) for a, m in had}
    into, out = stack_way(code, hook + len(code), M[PLAY_AT + 12], low, ints); M[OUT_AT:OUT_AT + len(out)] = out
    for k in ('d1', 'd2'): M[at[k]:at[k] + 3] = b'\xc3' + struct.pack('<H', OUT_AT)
    for k in (PLAY_BACK, PLAY_RET): M[k - 4:k] = b'\xed\x91\x50\xff'
    struct.pack_into('<HH', M, 21, *((hook, len(code)) if to is None else (to, 8)))
    if to is None: changes[site] = into.ljust(len(code), b'\0')
    else:
        where = in_memory(to) if 0x4000 <= to < 0x10000 else (None, 0)
        if where[0] not in offs or where[1] + 8 > nxc.BANK or any(old[offs[where[0]] + where[1]:][:8]) or any(a < to + 8 and to < a + m for a, m in had): raise nxc.Wrong('the build does not have 8 zeros at 0x%04X' % to)
        changes[where] = into; changes[site] = b'\xc3' + struct.pack('<H', to)
    g, _ = written(f, game, old, st, bl, None, (), bank, bytes(M), changes, {})
    return g, 'the way in: %s, hook 0x%04X, interrupts %s; out by the stack' % ('in the hook\'s own place, %d bytes' % len(code) if to is None else 'to 0x%04X' % to, hook, 'on' if ints else 'off')


def open_binary():
    with open(BINARY, 'rb') as g: return g.read()


def move_way(f, game, *to, code=None, ints=None):
    """The patch f, which has the menu with a way in in the game's memory, with that at the address to, or its three
    parts (WAY_PARTS) at three addresses, or the short one's two (8 and 5 bytes, for a hook with interrupts always off) at
    two. ints: interrupts at the hook are always on, or always off, and the way out is on the game's stack; the way in is
    then 8 bytes at one address, or with none in the hook's own place, code being the 8 bytes or more of whole instructions
    the game has there. -> (new patch, report). For a game found to use the place it was at: all else, the hook and the
    menu, stays as it is."""
    opened = nxc.check_key(f, game); st, bl, crc, size = opened[:4]; old = nxc.apply(f, game=game); offs = offsets(old)
    if zlib.crc32(old) != crc or len(old) != size: raise nxc.Wrong('the patch does not rebuild its own OUT1')
    bank = next((b for b, a in offs.items() if old[a:a + len(MARK)] == MARK), None)
    if bank is None: raise nxc.Wrong('the patch has no menu in play')
    M = bytearray(old[offs[bank]:offs[bank] + nxc.BANK]); hook = struct.unpack_from('<H', M, 9)[0]; site = struct.unpack_from('<BH', M, 14); short = struct.unpack_from('<HH', M, 21)
    at_ = lambda a: (lambda b, o: old[offs[b] + o:])(*in_memory(a))
    if short[0] and short[1] < 0x4000: raise nxc.Wrong('the way in is in the hook\'s own place already')
    if short[0]: had = [(short[0], 8), (short[1], 5)]; low = at_(short[1])[3]
    elif M[PLAY_BACK - 4] == 0xC3: had = way_parts(old, offs, M)[1]; low = at_(struct.unpack_from('<H', M, PLAY_BACK - 3)[0])[3]
    else: raise nxc.Wrong('the way in is in the ROM copy: there is nothing to move')
    page = M[PLAY_AT + 12]; first = had[0][0]; jump = b'\xc3' + struct.pack('<H', first)
    parts = lambda at, low: [c[a:b] for c in [way(at, page, low)] for a, b in ((0, 16), (16, 22), (22, 27))]
    if b''.join(at_(a)[:n] for a, n in had) != b''.join(short_way(page, low) if short[0] else parts(first, low)): raise nxc.Wrong('the way in is not as this tool writes it')
    if site[0] not in offs or old[offs[site[0]] + site[1]:][:3] != jump: raise nxc.Wrong('the hook is not in the build at bank %d offset 0x%04X' % site)
    if M[25:29] != bytes(4) or M[PLAY_AT + 13] == 0xC3: raise nxc.Wrong('a menu that puts its own hook in: make it again from the patch without it')
    if not to or ints is not None and len(to) == 1:
        return by_stack(f, game, old, st, bl, bank, M, hook, site, to[0] if to else None, code, ints, low, had)
    if len(to) not in (1, 2, 3): raise nxc.Wrong('the way in goes to one address, or its parts to three; to two the short one')
    now = list(zip(to, (8, 5))) if len(to) == 2 else list(zip(to if len(to) == 3 else (to[0], to[0] + 16, to[0] + 22), WAY_PARTS)); changes = {in_memory(a): bytes(n) for a, n in had}
    every = sorted(had + now)
    if any(a + n > b for (a, n), (b, _) in zip(every, every[1:])): raise nxc.Wrong('a new place is in the old one, or in another')
    for (a, n), code in zip(now, short_way(page, low) if len(to) == 2 else parts(now[0][0], low)):
        if not 0x4000 <= a <= 0x10000 - n or (a >> 14) != (a + n - 1) >> 14: raise nxc.Wrong('each part of the way in must be in one 16K of memory from 0x4000')
        b, o = in_memory(a)
        if b not in offs or any(old[offs[b] + o:][:n]): raise nxc.Wrong('the build does not have %d zeros at 0x%04X' % (n, a))
        changes[(b, o)] = code
    changes[site] = b'\xc3' + struct.pack('<H', now[0][0])
    M[PLAY_BACK - 4:PLAY_BACK] = b'\xed\x91\x50\xff' if len(to) == 2 else b'\xc3' + struct.pack('<H', now[1][0]) + b'\0'
    M[PLAY_RET - 4:PLAY_RET] = b'\xc3' + struct.pack('<H', now[-1][0]) + b'\0'; struct.pack_into('<HH', M, 21, *(to if len(to) == 2 else (0, 0)))
    g, _ = written(f, game, old, st, bl, None, (), bank, bytes(M), changes, {})
    return g, 'the way in: from %s to %s, hook 0x%04X' % (' and '.join('0x%04X' % a for a, _ in had), ' and '.join('0x%04X' % a for a in to), hook)


def renumber(f, game, version):
    """The patch f with the version number version, also in the menu in play, whose text is part of the build and which
    `nxc.py version` leaves as it was. A patch without that menu, or whose menu shows no number, gets the number alone.
    -> (new patch, report)."""
    opened = nxc.check_key(f, game); st, bl, crc, size = opened[:4]; old = nxc.apply(f, game=game); offs = offsets(old)
    if zlib.crc32(old) != crc or len(old) != size: raise nxc.Wrong('the patch does not rebuild its own OUT1')
    shown_now = versions_in_play(f, old); now = nxc.menu_text(version.encode('ascii'), nxc.VERSION_MAX)
    if not shown_now - {version}: return nxc.set_version(f, game, version), 'version %s; %s' % (version, 'the menu in play has it already' if shown_now else 'no number in play')
    bank = next((b for b, a in offs.items() if old[a:a + len(MARK)] == MARK), None)
    if bank is None: raise nxc.Wrong('the number in play is not in a menu this tool knows')
    M = bytearray(old[offs[bank]:offs[bank] + nxc.BANK]); texts = head(f); key = b''.join(texts); at = [i for i in ends(bytes(M), key)]
    if len(at) != 1: raise nxc.Wrong('the menu in play does not have its title and author once')
    was = bytes(M[at[0]:]).partition(b'\0')[0]
    if was.decode('ascii', 'replace') not in shown_now or len(was) != len(now): raise nxc.Wrong('the number in play is %r: the new one must be as long' % was.decode('ascii', 'replace'))
    M[at[0]:at[0] + len(now)] = now
    g, _ = written(f, game, old, st, bl, None, (), bank, bytes(M), {}, {})
    return nxc.set_version(g, game, version), 'version %s, in the menu in play too (it was %s)' % (version, was.decode())


def written(f, game, old, st, bl, leave, live, bank, page, changes, kept):
    """The patch f, whose default build is old, with the menu's bank and the changes in every build. leave None: the
    menu's cheats are what they were."""
    offs = offsets(old); before = {(b, o): old[offs[b] + o:offs[b] + o + max(len(v), len(kept.get((b, o), b'')))] for (b, o), v in changes.items()}
    for b, o, _ in nxc.chosen_pokes(f, list(range(1, len(nxc.trainers(f)) + 1))):
        if any(b == cb and co <= o < co + len(v) for (cb, co), v in before.items()): raise nxc.Wrong('a cheat POKEs into the bytes the menu needs')
    poked = set() if leave is None else {(b, o) for i, _, pokes in shown(f, leave) if i not in {q[0] for q in live} for b, o, _ in pokes}

    def built(painted, chunks, name, header=None):
        """The build with an option as it is with the menu: Wrong if the option's own bytes would undo the menu's, or if
        it changes a byte a cheat POKEs, as the menu puts the default build's back."""
        out = done(painted); at = offsets(painted); name = name.decode('ascii', 'replace')
        if with_chunks(new, chunks, header and bake_header(header, bank)) != out: raise nxc.Wrong('option %s writes over the bytes the menu needs' % name)
        for b, o in sorted(poked):
            if painted[at[b] + o] != old[offs[b] + o]: raise nxc.Wrong('option %s changes a byte a cheat POKEs, at bank %d offset 0x%04X' % (name, b, o))
        return out
    done = lambda nex: bake(nex, bank, page, changes, before)
    new = done(old); whole = {d[0] for t, d in bl if t == b'BNK1'}
    table = dict(bl)[b'SIT1']
    table = sites(nxc.unzx0(st.block(b'SIT1')(table), nxc.SITE_TABLE_MAX) if table else b'', changes, new, whole)
    if len(table) > nxc.SITE_TABLE_MAX: raise nxc.Wrong('the patch site table would be too big for a loader')
    held = {}
    for t, d in bl:
        if t in (nxc.SET_TAG, nxc.BIG_TAG):
            e = nxc.parse_set(d, big=(t == nxc.BIG_TAG)); held[e['stream']] = (e, nxc.read_set(st, e))
    out = []; report = []; noff = offsets(new); touched = {b for b, _ in changes}
    def bank_block(b):
        data = new[noff[b]:noff[b] + nxc.BANK].rstrip(b'\0')
        return struct.pack('<BH', b, len(data)) + (st.block(b'BNK1', b)(nxc.zx0(data)) if data else b'')
    for t, d in bl:
        if t in (nxc.PAK_TAG, nxc.PKS_TAG) or t == b'BNK1' and d[0] == bank: continue
        if t == b'NEX1': d = st.block(b'NEX1')(nxc.zx0(new[:512]))
        elif t == b'OUT1': d = st.block(b'OUT1')(struct.pack('<II', zlib.crc32(new), len(new)))
        elif t == b'SIT1' and len(table) > 2: d = st.block(b'SIT1')(nxc.zx0(table))
        elif t == b'INF1': d = b'\n'.join(b'nex_md5=' + hashlib.md5(new).hexdigest().encode() if line.startswith(b'nex_md5=') else line for line in d.split(b'\n'))
        elif t == b'OPT1': d = d[:2] + bytes((max(d[2], bank),)) + d[3:]
        elif t == b'BNK1' and d[0] in touched: d = bank_block(d[0])
        elif t == nxc.SET_TAG:
            e = nxc.parse_set(d); set_crc, chunks = held[e['stream']][1]; painted = with_chunks(old, chunks)
            if zlib.crc32(painted) != set_crc: raise nxc.Wrong('set %s does not rebuild its own CRC' % e['name'].decode('ascii', 'replace'))
            head = len(d) - len(e['data'])
            d = d[:head] + nxc.set_use(st, e['stream'], nxc.SET_CRC_INDEX)(struct.pack('<I', zlib.crc32(built(painted, chunks, e['name'])))) + d[head + nxc.SET_CRC:]
            report.append(e['name'].decode('ascii', 'replace'))
        elif t == nxc.BIG_TAG:
            e = held[nxc.parse_set(d, big=True)['stream']][0]; set_crc, chunks = held[e['stream']][1]
            header = nxc.extended_header(old[:512], e); painted = with_chunks(old, chunks, header)
            carrier = with_chunks(old, [(b, c) for b, c in chunks if b in e['added']], header); crcs = []
            for other in e['table']:
                both = with_chunks(painted, [(b, c) for b, c in held[other][1][1] if old[18 + b]])
                if zlib.crc32(both) != e['crcs'][other]: raise nxc.Wrong('option %s with set %d does not rebuild its CRC' % (e['name'].decode('ascii', 'replace'), other))
                crcs.append(zlib.crc32(built(both, chunks + [(b, c) for b, c in held[other][1][1] if old[18 + b]], e['name'], header)))
            if zlib.crc32(painted) != set_crc or zlib.crc32(carrier) != e['carrier']: raise nxc.Wrong('option %s does not rebuild its own CRCs' % e['name'].decode('ascii', 'replace'))
            m = len(e['table']); head = len(d) - len(e['data']); use = lambda i, e=e: nxc.set_use(st, e['stream'], i)
            top = nxc.SET_FIXED + d[4]; d = d[:top] + bytes((max(d[top], bank),)) + d[top + 1:]
            d = (d[:head] + use(nxc.SET_CRC_INDEX)(struct.pack('<I', zlib.crc32(built(painted, chunks, e['name'], header)))) + use(nxc.BIG_CARRIER_INDEX)(struct.pack('<I', zlib.crc32(done(carrier))))
                 + use(nxc.BIG_TABLE_INDEX)(struct.pack('<%dI' % m, *crcs)) + d[head + nxc.SET_CRC * (2 + m):])
            report.append(e['name'].decode('ascii', 'replace'))
        out.append([t, d])
    out.append([b'BNK1', bank_block(bank)])
    g = nxc.seal(f[:nxc.CHECK_AT], out, st)
    if any(t == nxc.PAK_TAG for t, _ in bl): g = nxc.with_pak(g, game)
    if nxc.apply(g, game=game) != new: raise nxc.Wrong('the patch with the menu does not rebuild its build')
    return g, 'bank %d, hook 0x%04X, %d cheats%s' % (bank, struct.unpack_from('<H', page, 9)[0], len(shown(f, leave or ())), ''.join(', set ' + r for r in report))



def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('--also', action='append', default=[], metavar='TAPE')
    number = lambda s: int(s, 0)
    ap.add_argument('--hook', type=number); ap.add_argument('--expect', type=bytes.fromhex)
    ap.add_argument('--move-way', type=number, metavar='ADDR', nargs='*', help='the patch has the menu: only its way in goes to another address, or its parts of 16, 6 and 5 bytes to three; two are the short way in, of 8 and 5 bytes, for a hook where interrupts are always off. With --ints, one address takes 8 bytes, as the way out is on the game\'s stack; none: in the hook\'s own place, with --expect, 8 bytes or more')
    ap.add_argument('--ints', choices=('on', 'off'), help='interrupts at the hook, always')
    ap.add_argument('--go', type=number); ap.add_argument('--way', type=number); ap.add_argument('--off', type=number); ap.add_argument('--bank', type=number)
    free = lambda s: (int(s.split(':')[0], 16), *map(bytes.fromhex, s.split(':')[1:]))
    ap.add_argument('--free', type=free, metavar='ADDR:WAS:NOW'); ap.add_argument('--leave', type=int, action='append', default=[], metavar='N')
    ap.add_argument('--moved', action='append', default=[], metavar='BANK:OFFSET:LENGTH:ADDR', type=lambda s: (int(s.split(':')[0]), *(int(x, 16) for x in s.split(':')[1:])))
    ap.add_argument('--low', type=number, default=0xFF, metavar='PAGE')
    ap.add_argument('--late', metavar='BANK:OFFSET:HEX:GO', type=lambda s: (lambda b, o, h, g: (int(b), int(o, 16), bytes.fromhex(h), int(g, 16)))(*s.split(':')))
    ap.add_argument('--put', metavar='BANK:OFFSET:WAS:NOW', type=lambda s: (lambda b, o, w, v: (int(b), int(o, 16), bytes.fromhex(w), bytes.fromhex(v)))(*s.split(':')))
    ap.add_argument('--live', action='append', default=[], metavar='N:BANK:OFFSET:WAS:NOW', type=lambda s: (lambda n, b, o, w, v: (int(n), int(b), int(o, 16), bytes.fromhex(w), bytes.fromhex(v)))(*s.split(':')))
    ap.add_argument('--version', metavar='V', help='the patch gets this version number, in the menu in play too if it has one; nothing else changes')
    ap.add_argument('-o', '--output', required=True)
    a = ap.parse_args(argv)
    with open(a.patch, 'rb') as g: f = g.read()
    if a.version is not None:
        try: g, report = renumber(f, nxc.game_arg(a.game, a.also), a.version)
        except nxc.Wrong as e: sys.exit('Refused: %s' % e)
        with open(a.output, 'wb') as h: h.write(g)
        print(report)
        return 0
    if a.move_way is None and (a.hook is None or a.expect is None): ap.error('--hook and --expect are needed')
    try: g, report = move_way(f, nxc.game_arg(a.game, a.also), *a.move_way, code=a.expect, ints=None if a.ints is None else a.ints == 'on') if a.move_way is not None else add(f, nxc.game_arg(a.game, a.also), a.hook, a.expect, a.go, a.bank, a.way, a.free, a.leave, a.moved, a.low, a.late, a.live, a.off, a.put)
    except nxc.Wrong as e: sys.exit('Refused: %s' % e)
    with open(a.output, 'wb') as h: h.write(g)
    print(report)
    for why in jumped_into(nxc.apply(f, game=nxc.game_arg(a.game, a.also)), a.hook, a.expect, a.moved) if a.move_way is None else (): print('Does the game jump into the hook, or write in it? %s. Stop at 0x%04X and 0x%04X in play, in the patch without the menu: nothing may run from there, and the bytes at the hook have to stay as they are.' % (why[0].upper() + why[1:], a.hook + 1, a.hook + 2))
    for i, j in clashes(f, a.leave) if a.move_way is None else (): print('Cheats %d and %d give one byte two values: in play only one of them can be on.' % (i, j))
    return 0


if __name__ == '__main__':
    sys.exit(main())
