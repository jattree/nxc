# .NEXCLASH: a NexClash patch from the NextZXOS browser

`nexclash.asm` is a NextZXOS dot command. Given a `.nxc` patch and the player's own copy of the game, it shows a menu and
rebuilds the NexClash `.nex`, with enhanced colours if chosen, or hands over the game itself, with any trainers chosen. The patch format is in
`../spec/NXC-FORMAT.md`; `../tools/nxc.py` is the reference it matches byte for byte. It is level 2 in `OPT1`'s terms:
`.z80` games and loading screens; and it reads `.tap` and `.tzx` games through `TAP1`, so takes `OPT1`'s tape flag. Built with NexClash by
Dean Woodyatt (Bleugh.biz, `bleughb/nexclash`, GPL-3.0-or-later); this command is GPL-3.0-or-later too. Its ZX0 decoder is
derived from dzx0_standard by Einar Saukas and Urusergi (BSD-3-Clause).

**Status. It has run on a Z80 emulator with NextZXOS faked, and in JNext on real NextZXOS v2.09 from a copy of an SD
image. On real hardware it has run on Jon's NextNano (a Tang Nano 20K FPGA build of the Next) with NextZXOS v2.09, and
nothing beyond that. It has not run on an official Next board.**

The file is longer than 8K, in one piece, which NextZXOS allows. It needs nothing else on the card. It reads sets as `SET2`; a patch made with `SET1` plays with no enhanced line, and has to be made again. It reads a `SET3`, an option that needs more memory and adds banks of its own (spec, "SET3"): it asks NextZXOS for the total of ZX memory (`IDE_BANK` through `M_P3DOS`, H = 0, L = 0, the answer in E) before the menu and at ENTER, shows the line as `[N/A]` with the help `Needs a 2MB Next` when there is too little, and otherwise builds it, its added banks from zeros, with any set of the other kind, toggles and trainers chosen besides, each set's CRC term from the `SET3`'s table (`big_term`), and no chunk of another set taken on a bank it adds (`big_slot`). Since 2026-11-30: a loader from before refuses a `SET3` with another set or toggle as needing a newer loader. SPACE writes the bare `.nex` when a patch has one, as this command writes no carrier. That code runs from the menu's page mapped at 0x6000 (`big_call`), as the command's 8K is full; `check_screen` and `all_banks_available` moved there too, to make room. Tested on the Z80 harness (`tests/test_nexclash_ram.py`) and in JNext 1.1.104 with NextZXOS v2.09 and 26.11 card copies, where 1MB is NextZXOS's answer set to 96 by a script, as JNext's memory is a fixed 2MB. Not run on a Next. A `SET3` with other sets, toggles and trainers: every menu combination of the 31 published patches with a `SET3`, 117 runs, 16 of them 3D Stock Car's (Backgrounds, Enhanced colours, Engines, a trainer), was byte for byte what `nxc.py` writes, on the Z80 harness with NextZXOS saying 2MB, with the games to hand; not in JNext, not on a Next.

With INF1's `build_screen` (spec, "INF1"), ENTER with the main line on reads a screen the game file itself holds, 6,912 bytes at the offset given, straight to the display before anything is checked, with `Patching` on the last line and a dot for each bank made. Tested on the Z80 harness (`tests/test_nexclash_build_screen.py`); on a Next (Dean's, 2026-11-22) one tape patch showed its loading screen from ENTER and started. Not in JNext.

While the menu waits for a key, the command makes the key and the keyed check that the clash fix needs (spec, "INF1", "The key during the menu"): a piece of at most 1K of the game or the patch each time round the menu's key loop, about 2 ms at 28 MHz, in a page of its own taken with the menu's, mapped at 0x8000 only while it works with the stack in the 8K, and freed when the menu ends; ENTER does what is left, 6K at a time into the same page (until 2026-11-30 1K, which in JNext made the rest of a 1.17 MB patch's check 13.3 s, now 6.0 s; the harness gives file calls no time, so it shows no change), and unlock then takes the state as it was left. With `build_screen=nex` the patch's own ULA loading screen (`SCR1`) is decoded to the display at ENTER, once the check has passed. Tested on the Z80 harness: the R-Type patch (577K, its `.z80` 112K) showed its loading screen with `Patching` and wrote the same `.nex` byte for byte, the key 2.9 s after an immediate ENTER and none of it after the menu. Not run in JNext or on a Next.

## Building

```
sjasmplus --nologo --raw=NEXCLASH firmware/nexclash.asm
python tools/nxc.py handoff-bas -o NXCHAND.BAS
```

## Tapes

A `.tap` or `.tzx` target is read through its `TAP1` table, as the spec says, with the same checks as `tools/nxc.py` and the same
refusals. In order, after the game unlocks the patch: the table is decoded into its three pages and checked whole (the start
state's header; every copy's block, length, bank and order; every site; nothing left over); then the tape is walked from its
start, a block's head at a time, as far as the highest data block a copy names, and each copy is given its place in the file,
in the table itself; then every bank the start state has is built once and its CRC compared with the table's; building the
`.nex`, an extra bank the header does not list is refused. A bank is then built when it is needed: zeros, each copy read from
the tape straight into it, then the table's sites. A tape is never handed over as it is: with the clash fix off, trainer or not,
the start state is written as a `.z80` of whole pages to `/tmp/NEXCLASH.Z80`, and `%x` is 2 as for a snapshot.

Measured on the Z80 harness at 28 MHz, with no file I/O: The New Zealand Story (a 178,176-byte `.tap`, a 147,968-byte `.nex`)
takes 2.75 s from Enter to the output being made, nearly all of it the tape absorbed for the key, then 0.90 s to write the `.nex`,
or 0.19 s for the `.z80`, in 9 pages. In JNext on NextZXOS v2.09, through the Browser, its `.nex` from the `.tap` and from the
`.tzx`, and its `.z80` with the fix off, were each byte for byte what `nxc.py` writes, and the game reached play. None of this has
run on a Next.

## Card setup

`../sdcard/` holds these files laid out as a card's root, and `../tools/setup_card.py SDCARD_ROOT` does every step below,
as `INSTALL.NEX` does on the Next itself (below; the top-level README, "One-time card setup", has all three ways). By hand:

- `NEXCLASH` goes in `C:/DOT/`, `NXCHAND.BAS` in `C:/NEXTZXOS/`. `C:/TMP/` must exist, as it does on the standard card.
- The patch goes beside the player's game, named `NAME.nxc`. The game is looked for under each name in the patch's `TGT1`
  blocks, then as `NAME.z80`, and must have the length of one that the patch lists. If none of those is there with a
  listed length, the folder is read (`F_OPENDIR`, `F_READDIR`, 8.3 names) for the first file of a listed length,
  whatever its name, which must then unlock the patch, even with the clash fix off and no trainer. That has run only on
  the Z80 harness, whose directory calls follow JNext's model of NextZXOS; not yet in JNext or on a Next. A tape keeps its archive name, such as
  `New Zealand Story, The (1989)(Ocean)(48K-128K).tap`: the long name is opened as it is, as for a `.z80`. **Keep the extension to three letters:** the Browser goes by the 8.3 short name, so an old
  `Cobra.nexclash` is `COBRA~1.NEX` to it. It went to `.nexload`, which took it for a `.nex` and asked for a core update.
  The command itself reads any name.
- Add to `C:/NEXTZXOS/BROWSER.CFG`, before the `Z80,SNA` lines (CRLF line endings; `<7F>` is the single byte 0x7F, which
  the Browser replaces with `c:/nextzxos/`):

```
NXC:clear 65367:load "<7F>snapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "<7F>nxchand.bas":.nexclash "|":cd "c:/tmp":goto 0
```

## INSTALL.NEX: the card setup on the Next

`install.asm` assembles to `INSTALL.NEX` (`cd firmware && sjasmplus --nologo install.asm`), which `../tools/make_release.py`
puts at the top of the release folder, beside `dot/NEXCLASH`, `nextzxos/NXCHAND.BAS` and `nxc/`. Opened from the Browser
in that folder, it does what `setup_card.py` does, through NextZXOS's esxDOS calls (RST $08), and shows each step and its
result: it checks first and writes nothing unless every check passes; makes `c:/dot`, `c:/nxc` and `c:/tmp` if missing;
copies the two files unless each is already the same; copies `nxc/README.txt` if `c:/nxc` has none; keeps `browser.cfg`
as `browser.cfg.bak-pre-nxc` the first time only; and puts the NXC line in by `setup_card.py`'s rules, the line's bytes
the same. Then it offers to copy the release's `nxc/` folders to `c:/nxc`, skipping each file already there and the
same. At the end any key restarts the Next with a soft reset (NextREG 2), as a `.nex` cannot return to the Browser.

`browser.cfg` is never half written: the new file is written whole as `browser.cfg.nxc-new` and its length checked, then
`browser.cfg` is renamed `browser.cfg.nxc-old`, the new one renamed `browser.cfg` and given the old one's attributes, and
the old one deleted. Each file is opened once and its length taken from its handle (`F_FSTAT`), and a folder just made
has nothing compared: every name NextZXOS is given costs it a search of the folder, and among `c:/nxc`'s 130 long names
that is most of the time a copy takes. If the second rename fails the first is undone. A run cut short leaves at most those two files,
which the next run removes; if `browser.cfg` itself is missing and `browser.cfg.nxc-old` is there, it refuses and says
to rename that.

What NextZXOS v2.09 was seen to do, in JNext from a card copy, 2026-11-29, which the code follows:

- `.nexload` leaves the 48K ROM paged (MMU0 and MMU1 0xFF), so the font is read at 0x3D00, and `F_GETCWD` gives the
  folder the Browser was in, in capitals with its 8.3 names, such as `C:/NXC-IN~1/`.
- `F_STAT` refuses a folder (error 7); folders are found with `F_OPENDIR`.
- A read-only file cannot be opened for writing or deleted (error 24), but can be renamed; a system or hidden one can be
  written. Creating over a file makes it again, without its attributes. `F_RENAME` and `F_MKDIR` refuse a name that is
  there (error 18).
- `F_CHMOD` changes one bit to a call. Its bit 0, `A_WRITE`, set means writable, the opposite of FAT's read-only bit,
  which `F_STAT` returns; read-only and archive can each be set or cleared. Hidden and system are one attribute to it:
  setting or clearing either does both. A call with several bits in its mask was not applied as asked (with
  B=0x20, C=0x27 nothing changed; with B=0x24, C=0x27 only read-only was set).

So a file already there is written over in place, opened with mode 0x0A and cut to the new length with `F_FTRUNCATE`,
which keeps its entry and its attributes: a read-only one is made writable for the copy and read-only again after, and
an archive bit the writing sets is cleared again if it had none, each with a call of its own. `browser.cfg`, a new
file each time, is given the old one's attributes the same way, bit by bit, except that a `browser.cfg` that was only
hidden or only system comes back as both.
- A name longer than 193 characters is refused (error 7), however it is made up, but a name relative to the current
  folder works whatever the length of the whole path. Some patch folders and files together are longer (Dizzy 6's
  source path is 198), so every call that takes a long name first makes that name's drive the default (`M_GETSETDRV`)
  and its folder the current one (`F_CHDIR`), and passes only the last part.

Memory: everything is in bank 2, which the `.nex` holds; nothing given to NextZXOS lies at 0xC000 or above, and
NextZXOS's system variables are not touched. `browser.cfg` must fit in about 5K (the stock one is 1.5K); a larger one is
refused, with the other two ways to set the card up named.

## The hand-off

A dot command cannot start another, so the line does it, in this order, for these reasons, each found by trying it in
JNext:

1. The snapshot loader is loaded first, with `f$` set, as the card's own `Z80,SNA` line does. `LOAD` clears NextBASIC's
   integer variables, so `.nexclash`, which leaves its answer in `%x`, has to come after it.
2. `.nexclash` runs. A refusal stops the line there with its message. `%x` is 1 for a `.nex`, 2 for a `.z80`.
3. `cd "c:/tmp"`: `.nexload` takes its name unquoted, and a `:` ends an unquoted argument, so it cannot be given a drive.
4. `goto 0` runs `NXCHAND.BAS`'s one merged line, `IF %x=1 THEN CLS:.nexload nexclash.nex`; otherwise line 1 of the snapshot
   loader follows, with `f$` as set.

The branch is in a merged program because a browser line cannot do it: `IF ... ELSE` and `ON` both fell through to the
menu when run from a browser line, in lower or upper case, or with the ELSE token as a byte.

The clash fix off with no trainer copies the game to `/tmp/NEXCLASH.Z80` unchanged and does not check it beyond finding
it by its length. Off with a trainer checks it against the patch, then writes it as a `.z80` of whole pages with the POKEs
in (version 1 becomes version 2).

A patch or game with the name of either output is refused, however the path is written: `F_GETCWD` with A=0xFF gives its
folder in one form on NextZXOS, tried in JNext for `/tmp/x`, `c:/tmp/x`, `C:\TMP\x`, `tmp/x` from the root, `x` from
`/tmp`, and paths through `..`. A failure to create an output deletes nothing.

## The stub of a .nex that carries its menu

`nxcstub.asm` is the start of a `.nex` that carries its menu, which `tools/nxc.py` writes by default (the spec's "A .nex
that carries its menu" has every rule). It includes `menu.asm`, the menu's one source, which draws the new menu on the ULA
screen from a description and runs its keys. `nxcstub.bin` is its assembled form, kept in the repository so that applying a
patch needs no assembler; `tests/test_menu_nex.py` checks it is what the source assembles to:

```
cd firmware && sjasmplus --nologo --raw=nxcstub.bin nxcstub.asm
cd firmware && sjasmplus --nologo -DMENU_RULES --raw=nxcstub2.bin nxcstub.asm
cd firmware && sjasmplus --nologo -DMENU_RULES -DMENU_LANG --raw=nxcstub3.bin nxcstub.asm
```

`nxcstub2.bin` is the menu that keeps to `OPR1`'s rules, for a patch with them. `nxcstub3.bin` is that menu with
`MENU_LANG` too, for a patch whose `INF1` names the game's own language (`game_language_name`): its `Language` line
then reads `[Spanish]` with no language set chosen and the set's name, such as `[English]`, with one, never `[ ON]` or
`[OFF]`. Every other patch carries the stub it always did, byte for byte.

## The menu

The command shows the same menu, from the same `menu.asm`, as a `.nex` that carries it (the spec's "The menu"): a blue bar
with the title and stripes, the publisher in white below, `TRAINER` and `OPTIONS` in yellow, `ON`
green and `OFF` red, `ENTER play` and `BREAK exit`, the help from `HLP1` of the line last keyed (the number keys are the only keys;
no cursor, no highlight), `Colours:` and `Patch:`, then the fixed footer, two bars crediting the format and the engine that no patch can change. The command ends the upper bar with its own date, `LOADER_DATE` in `nexclash.asm` (now `26.11.30`), which is also in its refusal `Needs a .NEXCLASH after 26.11.30` (NextZXOS shows 32 characters of a command's error: the loader before said `Patch needs a newer .NEXCLASH`), so that a player can tell which `.NEXCLASH` ran; raise it with every change to the command. A `.nex`'s menu has no date. Before the menu the command takes one 8K page for it, reads its menu part from its own file
(after the tape parts) into the page at 0xA000, with interrupts off, and builds the description there from the patch; the font
is ROM 3's, read from the card's `C:/MACHINES/NEXT/enNextZX.rom` at 0xFD00, as a dot command cannot see the ROM (without the
file it stops with `Needs NEXT/enNextZX.rom: no font`). It switches to layer 0 for the menu if the caller is in another, and
back after it.

**What the keys write.** With the clash fix on, **ENTER writes the bare `.nex`** with the choices fixed in it, so the
game starts straight after its title with no second menu (the owner's call, 2026-11-04). **SPACE writes the `.nex` that
carries its menu**: the bare `.nex` with nothing chosen, then the menu banks, its lines starting as they were left here, byte
for byte what `nxc.py PATCH GAME` with the same choices writes; `.nexload` then starts it, and its menu comes up again,
already set. With the fix off either key writes the
player's own game, as before. Either way the keys' row then flashes `Patching...` (`Loading...` with the fix off),
by the ULA's own FLASH, and the menu stays up until the command finishes, as some games take a few seconds (the owner's
suggestion, 2026-11-04). BREAK stops with `Cancelled`. The menu `.nex` is written by a part read over the game's part
once the bare banks are done; it decodes each set a chunk at a time in three pages of its own (a tape's, by then done with, or
three more), writes M0 and the data, and puts the header, the stub's count and the lines' offsets in place by seeking back
(the output is opened for reading too, to take the 16 bytes below the build's stack from it). A build that cannot carry a
menu is refused with `No menu .nex: press ENTER`.

**Memory.** The menu's page is held from before the menu to the end, so every route needs 8K more than before; the RAM
messages still name what the rebuild itself needs on top of it. The menu `.nex` needs no more pages than the bare one, but
for three to decode sets in when the patch has any.

**Assumed, and tested only in JNext running the card's own NextZXOS v2.09:** that all of the above behaves the same on
a Next, including the Browser's 8.3 matching, the merge at line 0, `cd` before `.nexload`, and the Enter that chose being
cleared from `FLAGS` (bit 5, or `PAUSE` and the snapshot loader see it). The snapshot loader keeps per-file options under
`/tmp/NEXCLASH.Z80`, so options set for one game apply to the next one started this way. Its "To begin loading, press
ENTER" page shows the first time, as it does for any snapshot.

## Testing on the Tang

Copy the three files as above with the game and `Cobra.nxc` into one folder, select `Cobra.nxc`, press Enter. Check by eye:

1. The menu fits in 41 columns (the command switches to layer 1,1 with 6-pixel characters and back).
2. `/tmp/NEXCLASH.NEX` has the MD5 in the patch's `INF1`, checked on the PC afterwards with the card out. The command's
   second part is read from its own file: cut the file short on a copy, and it should say so after the menu.
3. Cobra starts: any key, any key, hold 1, then P and O to move. Sprites stay clean over the backdrop.
4. Space and Enter with the clash fix off reach the snapshot loader. Number keys toggle the trainers; with Infinite lives
   on, the lives stay at three.
   With a patch with sets, a set's key steps through them, the `.nex` has the chosen ones, and with the fix off each line reads
   `[N/A]`.
5. Press Break at the menu: it stops with "Cancelled". Rename the game: it is still found. Put another file of the same length in its place: it refuses and names the file.
6. After a refusal, `.MEM` (or the menu's free RAM figure) shows the same as before: the pages are freed.

## Memory

8K for the command, loaded in steps, then variables, buffers and a 154-byte stack. NextZXOS loads the file's first
8,192 bytes at 0x2000, and leaves the file open after them. That part is resident code, 1,547 bytes, with 5,076 bytes used only up
to the menu after it, then padding. After the menu, with `M_GETHANDLE`, the next 5,065 bytes are read in over what
was only for the menu: the code every route shares, then, from 0x3539, 1,179 bytes that read a snapshot, behind a table of five
jumps. For a tape, three parts that follow in the file are read in their turn over the snapshot's: the first, 916 bytes, finds and
checks the table and keys a set's further files; the second, 896 bytes, walks the tape (a set's files one after another); the
third, 571 bytes, builds the banks and writes the clash fix off. The slot holds 1,254. Code run once that has no room
there runs from the menu's page mapped at 0x6000 (`big_call`): the `SET3` code, `check_screen`, `all_banks_available` and
`load_bank_index`. A set's names are kept, after its files
are found, in the patch path's buffer, and each part opens the one it needs with gh, so only one game file is open at a time. A short or mismatched file, at any
part, gets a message and does nothing. Plus six 8K pages
from `IDE_BANK`, paged at MMU3 to MMU5 with interrupts off and the stack in the 8K: two for the bank being built, one for
the file buffer and tables, three for the site table, three more for each set chosen, and three for a tape's table,
so 48K, or 72K with one set or a tape, or 96K with two sets or a set and a tape. A tape and two sets need 120K, and the refusal for
too little still says 96K. MMU6 and MMU7 are never changed, and nothing given to the OS lies above `0xC000`. A bank at a
time goes to the card, so the `.nex` is never all in RAM.

**A set is held a bank at a time, so its size makes no difference to any of that.** Its three pages hold one chunk, at most 18,432 bytes, decoded when needed, read from the patch 4K at a time into the same pages, after the most it decodes to and before the 2K of bits taken so far (256 bytes at a time, into the 8K, until 2026-11-30). Since 2026-11-30 each chunk of a chosen set is decoded and checked once, as its bank is written: a damaged chunk, two sets changing one byte, or a chunk left over at the end stops the build and deletes the file it had started (the spec's "Applying a patch", step 5). Until then every chunk was decoded and checked before any file was made, then again as its bank was written, so a damaged set was refused with nothing written, and a set added both passes to the time: in JNext, from Enter to the finished file, Everyone's a Wally (393,728 bytes) took 6.1 s without its 43,389-byte set and 7.9 s with it, and Sabre Wulf (164,352 bytes) 3.2 s and 4.7 s, before that and the other changes under "Speed".

Variables used only before the menu lie in the key state's memory, which is made after it, those needing no clearing below
the stack, and those used only with the I/O page mapped in that page. In JNext on NextZXOS the stack stayed within 64 bytes
of the top in the runs measured; on the Z80 harness 30, with several dumps and with a loading screen too.

**Sets refuse by name.** Without its pages a choice stops, before reading anything but the file's check, with `Needs 72K free RAM` or `Needs 96K free RAM`, and all pages are given back. JNext, whose machine is 2MB, showed 9 pages allocated for one set and 12 for two in a real run, with the stack within 64 bytes of the top; the Z80 harness has passed the real sets with 96 pages reported and 9 free, and refused them with 8. A small dot command, run from the same Browser line in JNext, could allocate 199 of the 224 pages; if NextZXOS keeps the same 25 on a 1MB Next, 71 of its 96 are free, against the 12 this ever asks for. No 1MB machine has been tried.

**How much memory the machine has** comes from `IDE_BANK` with reason `rc_bank_total` through `M_P3DOS`, whose total of 8K banks of ZX memory is compared with `OPT1`'s highest bank when ENTER is pressed with the clash fix on. In JNext it answers 224. Its refusal has only run on the Z80 harness, since JNext has no 1MB machine to try: what a real 1MB Next or a Tang answers is unverified.

A loading screen needs no more: it goes through the 16K for a bank, a piece at a time. The largest, 92,928 bytes of noise with
every type at once, takes 1.8 s from the screen's start to the end on a 98K build, at 28 MHz with no file I/O.

## Speed

Measured on the Z80 harness at 28 MHz, the speed this command sets for the whole run, with no file I/O and no wait
states, from ENTER pressed as soon as the menu takes a key to the file closed, for 3D Stock Car Championship (a 1,167,123-byte
patch): with Backgrounds, a `SET3` that adds 75 banks, a 1,318,144-byte `.nex`; and the base, 122,112 bytes.

| | Backgrounds, before | Backgrounds, after | Base, before | Base, after |
|---|---|---|---|---|
| The rest of the key at ENTER: the keyed check over the whole patch | 4.7 s | 3.4 s | 4.8 s | 3.4 s |
| Every chunk decoded and checked before the file (no longer done) | 11.2 s | | | |
| Writing: decoding each chunk, applying it, the CRC | 27.2 s | 16.2 s | 1.4 s | 1.3 s |
| **From ENTER to the file closed** | **43.1 s** | **19.6 s** | **6.2 s** | **4.7 s** |
| Patch read | 3.47 MB in 10,559 calls | 2.33 MB in 1,841 calls | 1.19 MB | 1.19 MB |

With every chunk still decoded twice, once before the file is made, Backgrounds takes 27.2 s with the rest of these changes.

Within those, for Backgrounds, before and after: the key stream over the chunks 14.2 s and 4.6 s (each chunk once, not
twice, at 108 T-states a byte, from 179: the bytes and the count in the other register set); applying them 7.9 s and 1.5 s (the bitmap and the chunk's bytes in
their own pages at once, with no page change for each byte, and eight bytes copied at once for a byte of the bitmap with all
bits set); the CRC 6.3 s and 5.3 s (119 T-states a byte, from 133); counting a chunk's bytes, a byte of the bitmap with all
bits set at once; zeros for the added banks 0.9 s, unchanged. The keyed check takes 78 T-states a byte, from 120; it runs while
the menu waits, a piece each time round its key loop, so only what is left of it is waited for at ENTER, all of it in the
table, as ENTER was pressed at once. The `.nex` itself, 1.3 MB written and 1.3 MB
read back by `.nexload`, is the same either way, and what the card's time for it is has not been measured: the harness gives
file calls no time, and nothing here has timed a Next's card.

In JNext 1.3.5, booted from a stock NextZXOS 26.11 card through the Browser, which runs NextZXOS's own file code, from ENTER
(pressed about 1.5 s after the menu came up) to the game's first instruction, `.nexload` included, for the same patch:

| | main before 2026-11-30 | the `SET3` and speed changes | and the rest of the check read 6K at a time |
|---|---|---|---|
| Backgrounds | 86.4 s | 46.4 s | 39.1 s |
| Base | 18.6 s | 16.8 s | 9.3 s |

For Backgrounds that last is the rest of the keyed check 6.0 s, writing the `.nex` 28.1 s and the hand-off and `.nexload`
4.8 s; for the base 6.3 s, 2.2 s and 0.7 s.

## Tests

```
python -m unittest discover -s tests
```

Set `NXC_ZX0_DIR` to the folder with the `zx0` compressor, and `NXC_EVIDENCE` or
`build/inputs` for the games, and `build/v1` for patches made from them, none of which are in this repository; what is
missing is skipped with a message. Needs `sjasmplus` and the `z80` package.
