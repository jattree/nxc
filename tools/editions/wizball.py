"""WIP, on hold (2026-11-30): the analysis step of the Wizball Enhanced Edition builder. Nothing here is packaged yet.

What it does now: from the original's start (PC A400, the TAP1 start of the Ocean TZX) and Leigh Ashton's v1.3 .z80, it
splits v1.3 into what a start-up stub can make from the player's own tape and what the patch has to carry, and prints the
sizes. Run: NXC_ZX0_DIR=<zx0 folder> python3 -I tools/editions/wizball.py START.z80 V13.z80 OCEAN.tzx

Design reached before the hold (no format or loader change needed):
- Base build (the main line, the plain original until a clash fix exists): a .nex of banks 0-7 = the TAP1 start, bank 8 =
  tape-only runs v1.3 uses (TAP1 extra-bank copies, --tape-bank 8), bank 9 = a stub with the original's state (copy list
  empty), SCR1 = the original's loading screen for build_screen=nex. PC 0xC000, entry bank 9, SP 0xFFFE.
- The edition is a kind 4 toggle (make --toggle-logic "Enhanced Edition=EDITION.nex"), OFF by default. Its chunks write
  Leigh's changes straight into banks 0-7 (C_now below) and, in bank 9, v1.3's state, the copy list and the changes that
  lie under a move's source (C_late), so the stub needs no header override. OPT1 byte 2 stays 9.
- The stub (to be firmware/edition_stub.asm, run from slots 2-3): copy list (gather each move's source into bank 8 after
  the tape-only bytes, then scatter, then tape-only and C_late copies), machine set-up as firmware/plain_stub.asm does
  (3.5MHz, DivMMC off, 50Hz, sprites, Layer 2 and hardware IM2 off, NextREG 8 and 3, 0x8F = 0), AY, border, 1FFD, 7FFD,
  I, IM, then the 57-byte handoff of firmware/nxcstub.asm built in bank 8's second page (its NEXTREGs at the same offsets,
  so tests/nex_harness.py run_to works). Nothing is left in the game's memory.
- Trainer bytes (bank 2 0x1098, 0x0FB4) are kept out of every move, source and change, so the POKEs hold in both routes.
- With the main line off, origin/main 38ae192 writes Dean's plain .nex (the start, bank 8 and plain_stub), tail below SP.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import nxc

BANK = nxc.BANK; MIN = 16
MAP_A = ((nxc.MAP_XOR, 0x4C), (nxc.MAP_ADD, 0xC2)); MAP_B = ((nxc.MAP_XOR, 0x19), (nxc.MAP_ADD, 0xC2))
OCEAN_MAPS = {7: MAP_A, 9: MAP_A, 11: MAP_A, 19: MAP_B, 21: MAP_B, 23: MAP_B, 25: MAP_B}   # Speedlock 4 byte maps, Ocean TZX
OCEAN_A_MAPS = {5: MAP_A, 6: MAP_A, 7: MAP_A, 11: MAP_B, 12: MAP_B, 13: MAP_B, 14: MAP_B}   # Ocean [a], blocks numbered 0-14
TRAINER_BYTES = {(2, 0x1098), (2, 0x0FB4)}   # Infinite Lives 9098=0, Immunity 8FB4=58: never moved, read or changed


def banks_of(path):
    return {b: bytes(v) for b, v in nxc.snapshot_of(open(path, 'rb').read(), nxc.KIND_Z80).banks.items()}


def split(orig, enh, tape, maps, keep=TRAINER_BYTES):
    """moves (src bank, off, len, dst bank, off) from the original's memory; tape runs (8, off, len, dst bank, off) with
    bank 8's bytes; and v1.3's other bytes per bank, as C_now (no move reads them) and C_late (under a move's source)."""
    flat = b''.join(orig[b] for b in range(8)); keep_flat = {b * BANK + o for b, o in keep}
    index = {}
    for p in range(len(flat) - MIN + 1):
        k = flat[p:p + MIN]
        if k.count(0) <= 12:
            places = index.setdefault(k, [])
            if len(places) < 16: places.append(p)
    built = {b: bytearray(orig[b]) for b in range(8)}; moves = []
    for b in range(8):
        want = enh[b]; i = 0
        while i <= BANK - MIN:
            if want[i] == orig[b][i] or (b, i) in keep: i += 1; continue
            best = None
            for p in index.get(want[i:i + MIN], ()):
                most = min(BANK - i, (p // BANK + 1) * BANK - p); m = 0      # a source stays within its bank
                while m < most and flat[p + m] == want[i + m] and (b, i + m) not in keep and p + m not in keep_flat: m += 1
                if m >= MIN and (best is None or m > best[1]): best = (p, m)
            if best:
                p, m = best; built[b][i:i + m] = flat[p:p + m]; moves.append((p // BANK, p % BANK, m, b, i)); i += m
            else:
                i += 1
    views = nxc.tape_views(tape, nxc.KIND_TZX, maps); tindex = nxc.tape_index(views)
    runs = []; bank8 = bytearray()
    for b in range(8):
        want = enh[b]; i = 0
        while i <= BANK - MIN:
            if built[b][i] == want[i] or (b, i) in keep: i += 1; continue
            best = None
            for v, o in tindex.get(bytes(want[i:i + MIN]), ()):
                t = views[v][2]; m = 0
                while i + m < BANK and o + m < len(t) and t[o + m] == want[i + m] and (b, i + m) not in keep: m += 1
                if m >= MIN and (best is None or m > best[1]): best = (v, m)
            if best:
                m = best[1]; runs.append((8, len(bank8), m, b, i)); bank8 += want[i:i + m]; built[b][i:i + m] = want[i:i + m]; i += m
            else:
                i += 1
    source = {b: bytearray(BANK) for b in range(8)}
    for sb, so, m, _, _ in moves: source[sb][so:so + m] = b'\1' * m
    late = {b: [i for i in range(BANK) if built[b][i] != enh[b][i] and source[b][i]] for b in range(8)}
    now = {b: [i for i in range(BANK) if built[b][i] != enh[b][i] and not source[b][i]] for b in range(8)}
    assert not any(o in late[b] or o in now[b] for b, o in keep), 'v1.3 changes a trainer byte'
    return moves, runs, bytes(bank8), now, late


def main(argv):
    start, v13, tzx = argv[:3]
    orig, enh = banks_of(start), banks_of(v13)
    moves, runs, bank8, now, late = split(orig, enh, open(tzx, 'rb').read(), OCEAN_MAPS)
    print('moves %d (%d bytes), tape runs into bank 8 %d (%d bytes)' % (len(moves), sum(m[2] for m in moves), len(runs), len(bank8)))
    print('C_now %d bytes, C_late %d bytes' % (sum(map(len, now.values())), sum(map(len, late.values()))))
    total = 0
    for b in range(8):
        nb = bytearray(orig[b])
        for i in now[b]: nb[i] = enh[b][i]
        chunk = nxc.make_chunk(orig[b], bytes(nb))
        if chunk:
            z = len(nxc.zx0(chunk)); total += z; print('bank %d chunk %d, zx0 %d' % (b, len(chunk), z))
    print('C_now chunks, zx0: %d' % total)


if __name__ == '__main__':
    main(sys.argv[1:])
