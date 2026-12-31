# .NEXCLASH: a NexClash patch from the NextZXOS browser

`nexclash.asm` is a NextZXOS dot command. Given a `.nxc` patch and the player's own copy of the game, it shows a menu and
rebuilds the NexClash `.nex`, with enhanced colours if chosen, or hands over the game itself, with any trainers chosen. The patch format is in
`../spec/NXC-FORMAT.md`; `../tools/nxc.py` is the reference it matches byte for byte. It is level 2 in `OPT1`'s terms:
`.z80` games and loading screens; and it reads `.tap` and `.tzx` games through `TAP1`, byte maps included, so takes `OPT1`'s tape and byte-map flags. Built with NexClash by
Dean Woodyatt (Bleugh.biz, `bleughb/nexclash`, GPL-3.0-or-later); this command is GPL-3.0-or-later too. Its ZX0 decoder is
derived from dzx0_standard by Einar Saukas and Urusergi (BSD-3-Clause).

**Status. It has run on a Z80 emulator with NextZXOS faked, and in JNext on real NextZXOS v2.09 from a copy of an SD
image. On real hardware it has run on Jon's NextNano (a Tang Nano 20K FPGA build of the Next) with NextZXOS v2.09, and
nothing beyond that. It has not run on an official Next board.**

The file is longer than 8K, in one piece, which NextZXOS allows. It needs nothing else on the card. It reads sets as `SET2`; a patch made with `SET1` plays with no enhanced line, and has to be made again. It reads a `SET3`, an option that needs more memory and adds banks of its own (spec, "SET3"): it asks NextZXOS for the total of ZX memory (`IDE_BANK` through `M_P3DOS`, H = 0, L = 0, the answer in E) before the menu and at ENTER, shows the line as `[N/A]` with the help `Needs a 2MB Next` when there is too little, and otherwise builds it, its added banks from zeros, with any set of the other kind, toggles and trainers chosen besides, each set's CRC term from the `SET3`'s table (`big_term`), and no chunk of another set taken on a bank it adds (`big_slot`). Since 2026-11-30: a loader from before refuses a `SET3` with another set or toggle as needing a newer loader. SPACE writes the bare `.nex` when a patch has one, as this command writes no carrier. That code runs from the menu's page mapped at 0x6000 (`big_call`), as the command's 8K is full; `check_screen` and `all_banks_available` moved there too, to make room. Tested on the Z80 harness (`tests/test_nexclash_ram.py`) and in JNext 1.1.104 with NextZXOS v2.09 and 26.11 card copies, where 1MB is NextZXOS's answer set to 96 by a script, as JNext's memory is a fixed 2MB. Not run on a Next. A `SET3` with other sets, toggles and trainers: every menu combination of the 31 published patches with a `SET3`, 117 runs, 16 of them 3D Stock Car's (Backgrounds, Enhanced colours, Engines, a trainer), was byte for byte what `nxc.py` writes, on the Z80 harness with NextZXOS saying 2MB, with the games to hand; not in JNext, not on a Next.

It offers five toggles (from 26.12.31; four before), `TOGGLES_MAX`, and lets every line be on at once (from 26.12.31; at most two sets and toggles before, in a patch without `OPR1`). A sixth leaves a tape's third part no room under the variables, which end where the key state starts. With INF1's `main_line=none` the main line's place among the ten goes to a trainer: ten lines are counted before the menu, and `nb_menu` takes one trainer back once it knows that there is a main line and eleven lines. Tested on the Z80 harness (`tests/test_nexclash_five_toggles.py`). Not on a Next.

INF1's `toggle_on_1` to `toggle_on_4` (from 26.12.16; spec, "INF1"): the toggle line of that choice shows the name given and reads `[ ON]` with its set not chosen and `[OFF]` with it, the other way round, the build unchanged (chosen, the set is built). The pack check's part reads the names (`nb_names`, `mp_ton_in`) and notes each toggle line's choice (`mp_ton_note`); `menu.asm`, only with `MENU_TOGGLE_ON` (the command's own menu, never a stub, whose bytes stay the same), asks it for a line's name (`mp_ton_line`) as it draws the line, its value, and the rules' "Also on/off". The description keeps the set's own name, so that a `.nex` that carries its menu is as `nxc.py` writes it. Tested on the Z80 harness (`tests/test_nexclash_toggle_on.py`). Not in JNext, not on a Next.

With INF1's `build_screen` (spec, "INF1"), ENTER with the main line on reads a screen the game file itself holds, 6,912 bytes at the offset given, straight to the display before anything is checked, and leaves it as it is: from 26.12.31 only the mascot in the border says that it patches (the owner, 2026-12-30). `Patching` and a dot for each bank made, on its last line until 26.12.30, are left for a machine with no page to spare for the mascot (`scr_bank`, `look_page`). Tested on the Z80 harness (`tests/test_nexclash_build_screen.py`); on a Next (Dean's, 2026-11-22) one tape patch showed its loading screen from ENTER and started. Not in JNext.

While the menu waits for a key, the command makes the key and the keyed check that the clash fix needs (spec, "INF1", "The key during the menu"): a piece of at most 1K of the game or the patch each time round the menu's key loop, about 2 ms at 28 MHz, in a page of its own taken with the menu's, mapped at 0x8000 only while it works with the stack in the 8K, and freed when the menu ends; ENTER does what is left, 6K at a time into the same page (until 2026-11-30 1K, which in JNext made the rest of a 1.17 MB patch's check 13.3 s, now 6.0 s; the harness gives file calls no time, so it shows no change), and unlock then takes the state as it was left. With `build_screen=nex` the patch's own ULA loading screen (`SCR1`) is decoded to the display at ENTER, once the check has passed. Tested on the Z80 harness: the R-Type patch (577K, its `.z80` 112K) showed its loading screen with `Patching` and wrote the same `.nex` byte for byte, the key 2.9 s after an immediate ENTER and none of it after the menu. Not run in JNext or on a Next.

## Building

```
sjasmplus --nologo --raw=NEXCLASH firmware/nexclash.asm
python tools/nxc.py handoff-bas -o NXCHAND.BAS
```

## Tapes

A `.tap` or `.tzx` target is read through its `TAP1` table, as the spec says, with the same checks as `tools/nxc.py` and the same
refusals. In order, after the game unlocks the patch: the table is decoded into its three pages and checked whole (the start
state's header; every copy's block, length, bank and order; every site; any byte maps, each naming a copy above the last one's,
with 1 to 8 steps that are all XOR, ADD or a rotation by 1 to 7; nothing left over); then the tape is walked from its
start, a block's head at a time, as far as the highest data block a copy names, and each copy is given its place in the file,
in the table itself; then every bank the start state has is built once and its CRC compared with the table's; building the
`.nex`, an extra bank the header does not list is refused. A bank is then built when it is needed: zeros, each copy read from
the tape straight into it and, if the table gives it a byte map, each step of the map run over its bytes in the bank, then the
table's sites. The maps are found for each copy by walking the list from its start, which `tap_maps` (two spare bytes after the
table's bank bits, over the nonce) keeps from the first part to the third; they are few, so this costs nothing that shows. A tape is never handed over as it is: with the clash fix off, trainer or not,
the start state is written as a `.z80` of whole pages to `/tmp/NEXCLASH.Z80`, and `%x` is 2 as for a snapshot. If the table
makes a bank above 7 for a 128K start (a 48K start keeps the `.z80`: the spec's "Clash fix off") and the start leaves the stub's tail a place (`p_room`, as `nxc.py`'s `plain_room`: 88 zero bytes at
0x5B00, POKEs in, or room below the start's SP; New Zealand Story and Rick Dangerous 2 have neither and keep the `.z80`), it is
written instead as the plain `.nex` (the spec's "Clash fix off") to `/tmp/NEXCLASH.NEX`, and `%x`
is 1: the start's banks, the extra ones, and a stub bank whose 463-byte stub (`plain_stub.asm`, kept in the dot file after the
third part and read in only for this) sets the start state. A machine without its highest bank gets `Needs more RAM`.

Since 26.12.03 the stub turns DivMMC's automap off in NextReg `$0A` bit 4, where cores from 3.01.10 keep it and NextZXOS
leaves it on, as well as in `$06` bit 4, its place before, which was all it cleared: with automap on, each interrupt paged
DivMMC over the ROM under the game, so a game that reads its keys through the ROM saw none (Bubble Bobble's controls menu,
fix off). The toolkit's start-up code does the same for fix-on builds. It changes the fix-off build of the 9 published
patches whose fix off is the plain `.nex`: Cisco Heat, Darkman, Double Dragon, Gauntlet, Impossamole, R-Type (5 tapes),
Seymour at the Movies, The Simpsons: Bart vs the Space Mutants and Turrican II; each one's build on the Z80 harness, with no
trainer and with the first, is byte for byte what `nxc.py` writes (Darkman 1.0 refused its first trainer with the fix off. Version 1.1 carries the loader and trainer records in the
plain start state). `test_nxc_tape.py` runs the stub on the Z80 model from NextZXOS's `$0A` (0x11) to the game's first instruction:
`$0A` is 0x01 there, and with the stub before it 0x11. In JNext (1.3.5, its stock 26.11 card, through the Browser, the
fix turned off on the menu), R-Type from its `.tap`, Gauntlet from its two `.tzx` and Seymour at the Movies from its `.tzx`
each reached the game's first instruction with automap off (the stub before it: on, checked with Seymour), and each took
keys: R-Type into play, Gauntlet past its credits, Seymour into the first room. Not run on a Next.

Measured on the Z80 harness at 28 MHz, with no file I/O: The New Zealand Story (a 178,176-byte `.tap`, a 147,968-byte `.nex`)
takes 2.75 s from Enter to the output being made, nearly all of it the tape absorbed for the key, then 0.90 s to write the `.nex`,
or 0.19 s for the `.z80`, in 9 pages. In JNext on NextZXOS v2.09, through the Browser, its `.nex` from the `.tap` and from the
`.tzx`, and its `.z80` with the fix off, were each byte for byte what `nxc.py` writes, and the game reached play. None of this has
run on a Next.

## Card setup

`../sdcard/` holds these files laid out as a card's root, and `../tools/setup_card.py SDCARD_ROOT` does every step below,
as `INSTALL.NEX` does on the Next itself (below; the top-level README, "One-time card setup", has all three ways). By hand:

- The loader goes in `C:/DOT/` as `NXCLOAD` (run as `.nxcload`, since 26.12.03; built here as `../sdcard/dot/NEXCLASH`,
  its file name in the repository), `NXCHAND.BAS` in `C:/NEXTZXOS/`. `C:/TMP/` must exist, as it does on the standard
  card. The loader writes to `/tmp/NEXCLASH.NEX` and `/tmp/NEXCLASH.Z80`, names that stay.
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
NXC:clear 65367:load "<7F>snapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "<7F>nxchand.bas":.nxcload "|":cd "c:/tmp":goto 0
```

## INSTALL.NEX: the card setup on the Next

`install.asm`, with the `inst_*.asm` files it includes and `install_art.asm`, assembles to `INSTALL.NEX`
(`cd firmware && sjasmplus --nologo install.asm`), which `../tools/make_release.py` puts at the top of the release
folder. That folder holds only `INSTALL.NEX`, `README-INSTALL.txt`, the release's lists `RELEASE.TXT` and `KNOWN.TXT`,
and `nxc/` with the patch folders: what does not change from one release to the next is in `INSTALL.NEX` itself
(below, "What INSTALL.NEX carries"). Opened from the Browser in that folder, it plays the ident (any key skips it), then a
menu on Layer 2 shows the card's state beside this folder's (whether nxc is installed; the release the card's record
names, and its date; how many patches the record lists, or how many folders `c:/nxc` holds if there is no record; the
release on offer and how many patches it has) and four jobs, each the same, file for file and byte for byte, as
`setup_card.py` with the same options, through NextZXOS's esxDOS calls (RST $08), each step and its result shown. Its
footer has the key help, the keyboard's and the pad's (`1-4 or [up down] [FIRE] choose  I [A] info`), and I shows an
info page, who made what (the `.nxc` loader, installer and launcher, each patch's author, the NexClash toolkit and its
licence, the font's licence, Fogjaw Games), and any key or button goes back. **With a pad** (`inst_pad.asm`, port $1F
read as the launcher reads it): up and down move a lime bar over the four jobs' words and the footer's `info`, FIRE
chooses, A shows the info page; the bar starts on UPDATE when nxc is on the card (the loader there), else on INSTALL.
Each question has its two answers under the log, each with its key (`Y  Yes, copy them`, `N  No`), and the keys that
answer it under them (`Y or N, or [up down] and [FIRE]`); up and down move the bar between them, FIRE answers the one
in the bar, C is No; a question that adds something starts the bar on Yes (INSTALL's copy of the patches), one that
takes something away on No (REMOVE's). Y, N and ENTER are as they were (ENTER is No). The bars appear from the pad's
first touch, which also does what it would (FIRE chooses the job or the answer the bar starts on; a direction only
shows the bar), so the keyboard's screens are as they were until then. Any key or button skips the ident and restarts
the Next at the end. A button held from before, or stuck, is never a press; a port that reads as no joystick has
none.

- **INSTALL** (`setup_card.py SDCARD --release DIR`, and `--patches` for Y): it checks first and writes nothing unless
  every check passes; makes `c:/dot`, `c:/nxc` and `c:/tmp` if missing; copies the loader, its hand-off and the
  launcher `c:/dot/NXC` unless each is already the same; copies `nxc/README.txt` if `c:/nxc` has none; keeps
  `browser.cfg` as `browser.cfg.bak-pre-nxc` the first time only; puts the NXC line in by `setup_card.py`'s rules, the
  line's bytes the same; and puts NXC Games in the main menu (below). The initial prompt offers to copy the
  release's patch folders to `c:/nxc`: each file the card lacks, or has but not the same, is copied; one the record
  says is there, at the size the card's folder shows, is not read at all, and one with no record is read only for its
  CRC. A patch's picture pack (`.nxb`, where the release has one) is a file of its folder like the others: checked,
  copied, updated and deleted with it, and its game counted once. Its first change deletes what an update over Wi-Fi
  left unfinished (below).
- **UPDATE** (`--update`): the same setup, but refused if neither `c:/dot/NXCLOAD` nor `c:/dot/NEXCLASH` (its old
  name) is there (INSTALL first); then every
  file in `c:/nxc` and its folders is looked at, and each release file is copied if the card has none there, or copied
  over one of nxc's with another CRC or size; each of nxc's that the release no longer has is deleted, and a folder
  that held only those, and is empty after, is deleted too. It says how many games (folders) are new, updated and
  removed (a folder whose name starts with `_`, the launcher's games index, is not a game), and how many files it left
  alone, and first `Loader: updated` or `Loader: up to date`, then `Launcher:` the same: the loader, its hand-off and
  the launcher are copied whenever the card's are not the release's, whoever put them there (one copied over by hand
  too), as they are nxc's. It writes `c:/nxc/NEWS.TXT` for the launcher's NEW and UPDATED marks: a line `N FOLDER` or
  `U FOLDER` (CR LF) for each game folder it made or changed, in the release's order, unless the one there is the same;
  an UPDATE that brings no game leaves the marks of the last one that did, so UPDATE run twice writes nothing the
  second time. The scans pass over it, as over the record and the launcher's cache, `c:/nxc/LAUNCH.DAT`. The
  loader's build cache, `c:/nxc/_cache` (its `INDEX.DAT` and a `.NEX` and `.KEY` a build), is neither the record's
  nor the player's: the scans pass over it, and UPDATE deletes every file in it, then the folder, when the loader,
  its hand-off or any patch file changed, as its builds are then stale; otherwise it stays. Every job installs the
  loader as `c:/dot/NXCLOAD` and deletes `c:/dot/NEXCLASH`, its name until 26.12.03, with its record line, and the
  NXC line and the main menu's item call `.nxcload`, so an old card comes out right after one UPDATE.
- **REMOVE** (`--remove`, `--delete-patches` for Y): asks first whether to take nxc off the card at all (`Take nxc off
  this card?`: N or ENTER goes back to the menu, nothing changed; since 2026-12-01), then whether to delete the patch
  files too (N or ENTER keeps them); then takes every NXC line out of `browser.cfg`, every other line byte for byte as it was, takes the main
  menu's item out (below), deletes `c:/dot/NXCLOAD` (and `c:/dot/NEXCLASH`), `c:/nextzxos/NXCHAND.BAS`,
  `c:/dot/NXC`, the loader's build cache `c:/nxc/_cache` and all of the update's `c:/nxcupd` (Y or N; below), and
  `browser.cfg.bak-pre-nxc` if it is the same as `browser.cfg` then (kept if not); with Y, every file of nxc's in
  `c:/nxc`, the record, `NEWS.TXT`, the launcher's cache `LAUNCH.DAT`, each folder left empty and `c:/nxc` if nothing
  is left in it. `c:/dot` and `c:/tmp` stay: they are NextZXOS's. With N the record stays, without the loader
  and its hand-off.
- **QUIT** restarts the Next.

**The launcher's clips** (`inst_clips.asm`, by `setup_card.py`'s `copy_clips` and `drop_clips`): `c:/nxc/_games/SHOW.IDX`
and `SHOWnn.PAK` (`../spec/SHOW-FORMAT.md`), which `RELEASE.TXT` lists with the rest, are nxc's own as the loader is:
their release entries and record lines are flagged as the loader's, so the record keeps them as the release's and the
scans pass over them (never counted as the player's, never deleted as a patch). INSTALL, with Y or N, copies each one
the card has not the same, `c:/nxc/_games` made first if need be; UPDATE first deletes each the record names that the
release no longer has, then copies the changed ones, and its done screen says `Clips: updated` or `Clips: up to
date`; REMOVE deletes every one the record or the release names, whether the patches go or not, before it reads the
card. The update check counts them with the other files, as they are in the record and the release's list.

**What an update over Wi-Fi left** (`inst_upd.asm`, by `setup_card.py`'s `drop_update`; `../spec/UPDATE-PROTOCOL.md`,
"INSTALL.NEX and c:/nxcupd"): the launcher keeps an update in `c:/nxcupd` and swaps a file in whole beside its
temporary names, its extension made `NEW` and `OLD`. An offline update supersedes one over Wi-Fi that was not finished,
which must never then be taken forward over it, so INSTALL and UPDATE, as their first change, once every check has
passed, delete `c:/nxcupd/PLAN.TXT` first (a cut later in the job leaves no plan for the launcher to take over what the
job has done), then every `.OBJ`, `.PRT` and `.STG`, `PLAN.NEW`, `FILES.TXT` and `KNOWN.TXT`, and `DONE.TXT` last (a
cut leaves it, and the launcher's next open cleans up again), as the launcher's own clean-up does. `STATE.TXT` (its
`seen` is the rollback guard, with `STATE.OLD` while it is replaced), `U1.TXT` and anything else stay, such as a test
build's `SITE.TXT` and the download test's `DLTEST.TXT`. REMOVE, while `PLAN.TXT` is there (an update cut short),
refuses and changes nothing (`Wi-Fi update ... cut short`: open NXC Games once to finish it); otherwise, as its first
change and with Y or N, it deletes every file in `c:/nxcupd`, then the folder. Every job then deletes the temporary
names where they are files: `c:/dot/NXC.NEW`, `NXC.OLD`, `NXCLOAD.NEW`, `NXCLOAD.OLD`, `c:/nextzxos/NXCHAND.NEW`,
`NXCHAND.OLD`, `c:/nxc/INSTALLED.NEW`, `INSTALLED.OLD`, `NEWS.NEW` and `NEWS.OLD` (`c:/dot/NXC.OLD` is the launcher
replaced last time, never the one running). The folder is read with long names, so a name is matched as
`setup_card.py` matches it, and the step, `Wi-Fi update ... deleted`, is shown only when something was deleted, so a
job run twice still writes nothing the second time.

**The main menu's item** (`inst_menus.asm`, by `setup_card.py`'s `with_menu_item` and `without_menu_item`): INSTALL and
UPDATE put `NX_C Games:b.nxc:if %g then ...` (`MENU_ITEM`) in menu 0 of `c:/nextzxos/enMenus.cfg`, right after the
Browser's option (action `i10`), or first if there is none, with the line ending of menu 0's `=0` line; an NXC item
there already (an option whose action, without spaces and in lower case, is `b.nxc`, alone or followed by `:`) is
kept if it is the item, and otherwise replaced, any others dropped. The player's file is kept as
`enMenus.cfg.bak-pre-nxc` the first time it is changed. A file without menu 0 gets the card's own stock menu 0, from
`enMenus-example.cfg` (the same on v2.09 and v26.11), before its first menu; no file, a new one of just that. A menu 0
with 10 items, the most NextZXOS takes, is left alone and the step says `not added` and why, as does a menu 0 with no
title line, a card with no `enMenus-example.cfg`, or an `enMenus.cfg` over 8K (it is read into one page): the Browser
still opens every `.nxc`. REMOVE takes NXC's items out of menu 0, every other line byte for byte as it was, and all
of menu 0 too if NXC made it: without the item it is the stock one and the rest of the file is what was there before
INSTALL (the backup, compared by length and CRC-32, or nothing); the file is deleted if that leaves nothing and there
was none before, and the backup if it is then the same. So REMOVE leaves `enMenus.cfg` byte for byte as it was before
INSTALL, or gone again. The new file is written whole and swapped in as `browser.cfg` is (`replace_file`, with
`enMenus.cfg.nxc-new` and `.nxc-old`). `.nxc` (the launcher) sets `%g` to 1 when a game is chosen and writes
`c:/tmp/nxcgame.bas`, a BASIC file with no lines and two variables, the game's folder in `d$` and its patch in `p$`,
which the item merges before `.$ nxcload p$`, the Browser's own hand-off with them.

**The record.** Each job leaves `c:/nxc/INSTALLED.TXT`: `NXC installed` and the release's id, then a line for each
file nxc put on the card, as `RELEASE.TXT` gives it: its CRC-32 in eight hex digits, its size, its path from the
card's top. Its lines follow the release's list, then any the old record had for paths the release has not (INSTALL
keeps those; UPDATE has deleted them). It is written only if it would differ from the one there, so a job run twice
writes nothing the second time. **Whose a file is.** A file in `c:/nxc` or one of its folders is nxc's if the record
lists its current size and CRC, or else if its path, size and CRC are those of a file this release (`RELEASE.TXT`)
or an earlier one (`KNOWN.TXT`, every `.nxc` that `patches/manifest.tsv` listed at any commit, its `.nfo`, its `.nxb`
where the manifest gave a pack MD5, and the README) published. Anything else is the player's and is never written, deleted or moved; UPDATE also leaves alone one
of the player's at a path where the release has a file. So a card set up by the first `INSTALL.NEX` or by
`setup_card.py`, before there were records, is updated and cleared the same: its files are read once for their CRCs,
and the record is made.

**Speed.** In JNext, copying all 133 patch folders to a card with none took 6,570 frames (2 min 11 s), against 7,242
(2 min 25 s) before; where it goes, timed call by call: making each new folder 230 ms (`F_MKDIR`), making a folder
current 67 ms (a search among `c:/nxc`'s long names), creating a file 24 ms and closing it 28 ms, and the data about
205K a second (31 ms to write 8K, 9 ms to read it), which a bigger buffer did not change. So every job makes a folder
current once for all it does there (`at` remembers which is current): INSTALL and UPDATE open all of a patch folder's
files in the release's folder first, up to six, then write each in the card's. What makes the second run fast is
reading nothing it need not: the record says what is there, at what size, so INSTALL run again, or UPDATE, only lists
each folder, and reads no patch at all (UPDATE with nothing to do: about 30 s, where the first
INSTALL.NEX took 2 min to find all 133 folders the same); a card without a record has each file read once, for its
CRC. The bar
counts the bytes still to be written and 110,000 more for each folder (its making and searches, in the same time),
and the time left is worked out from the time so far, once a second has gone. That time is kept by CTC channels 0
to 2 chained (a timer of 2.34 ms, then two counters of 256), not by frame interrupts, of which 28% were lost in a long
copy, while NextZXOS was in its calls; "Done", at the end, says how long the job took by the same clock. At 28 MHz
throughout.

`browser.cfg` is never half written: the new file is written whole as `browser.cfg.nxc-new` and its length checked, then
`browser.cfg` is renamed `browser.cfg.nxc-old`, the new one renamed `browser.cfg` and given the old one's attributes, and
the old one deleted. Each file is opened once and its length taken from its handle (`F_FSTAT`). If the second rename
fails the first is undone. A run cut short leaves at most those two files, which the next run removes; if `browser.cfg`
itself is missing and `browser.cfg.nxc-old` is there, it refuses and says to rename that.

What NextZXOS v2.09 was seen to do, in JNext from a card copy, 2026-11-29, which the code follows:

- `.nexload` leaves the 48K ROM paged (MMU0 and MMU1 0xFF), and `F_GETCWD` gives the folder the Browser was in, in
  capitals with its 8.3 names, such as `C:/NXC-IN~1/`.
- `F_STAT` refuses a folder (error 7); folders are found with `F_OPENDIR`. `F_READDIR` gives an entry's attributes, its
  name and its 0, its date (4 bytes) and its size (4 bytes). `F_RMDIR` refuses a folder that is not empty (error 9).
  14 files could be open at once.
- A read-only file cannot be opened for writing or deleted (error 24), but can be renamed; a system or hidden one can be
  written. Creating over a file makes it again, without its attributes. `F_RENAME` and `F_MKDIR` refuse a name that is
  there (error 18).
- `F_CHMOD` changes one bit to a call. Its bit 0, `A_WRITE`, set means writable, the opposite of FAT's read-only bit,
  which `F_STAT` returns; read-only and archive can each be set or cleared. Hidden and system are one attribute to it:
  setting or clearing either does both. A call with several bits in its mask was not applied as asked (with
  B=0x20, C=0x27 nothing changed; with B=0x24, C=0x27 only read-only was set).
- `IDE_BANK` through `M_P3DOS` gave 8K pages from 222 down to 24 (of 224): 0 to 23, and 223, are NextZXOS's. Reading
  into 0xC000 was half as fast as into 0x6000.
- The frame interrupt, in the Next's own IM2 mode, went on through esxDOS calls: 710 of 723 frames counted.

So a file already there is written over in place, opened with mode 0x0A and cut to the new length with `F_FTRUNCATE`,
which keeps its entry and its attributes: a read-only one is made writable for the copy and read-only again after, and
an archive bit the writing sets is cleared again if it had none, each with a call of its own. `browser.cfg`, a new
file each time, is given the old one's attributes the same way, bit by bit, except that a `browser.cfg` that was only
hidden or only system comes back as both.
- A name longer than 193 characters is refused (error 7), however it is made up, but a name relative to the current
  folder works whatever the length of the whole path. Some patch folders and files together were longer (Dizzy 6's
  source path was 198), so every call that takes a long name first makes that name's drive the default (`M_GETSETDRV`)
  and its folder the current one (`F_CHDIR`), and passes only the last part. Other programs on the Next need not do
  that: on one player's card those two Dizzy 6 files, the only ones over the limit, were there under shortened names,
  and INSTALL and UPDATE stopped at them (issue 65). Since 2026-12-08 Dizzy 6's files have their folder's name, and
  `tools/make_release.py` refuses a release with a file whose whole name from `c:/nxc-install/` is over 193.

**What INSTALL.NEX carries.** After its two banks (2 and 0, 32K) come the files every release has the same: the loader
`dot/NXCLOAD` (`dot/NEXCLASH` there), its hand-off `nextzxos/NXCHAND.BAS` and the launcher `dot/NXC` from `../sdcard/`, the nxc folder's
`README.txt`, and the Fogjaw ident, `IDENT.GMS` then `IDENT.GIN` from `fogjaw/`, 720K in all, so that `INSTALL.NEX` is 838,824 bytes. NEXLOAD loads
only the banks and, as the header's bytes 140 and 141 ask, leaves the file open and writes its handle to `nex_handle`;
everything after the banks is read through that handle (`inst_own.asm`), from offset 33,280, and never loaded as banks,
as the ident alone is more than a 1MB Next could spare. That part, the tail, starts with a list of what it holds (`NXC
tail` and a 0, then each file's place from the tail's start and its length, 4 bytes each, and its path with a 0; an
entry with an empty path ends it), which `make_release.py` and `setup_card.py` read. sjasmplus builds it in pages of its
own (from 96, never banks of the `.nex`), for the places and lengths, and appends the same bytes to `INSTALL.NEX` with
`OUTPUT "INSTALL.NEX", a` after `SAVENEX CLOSE`, so that the build is still the one command and leaves no other file.
Between the list and the first file comes, unlisted, what `INSTALL.NEX` says on its screens (`inst_say.asm`, 5K,
padded to 8K with its tag `NXT1` last, so that the files after it keep their places in the card's clusters as before):
see "The text page" below.

**The text page** (`inst_txt.asm`). Its screens' words are not in its banks: they are assembled in the tail at
addresses 0x2000 to 0x3FFF (the ROM's, which no text is ever read from otherwise) and read at the start, after the
tail's check, into an 8K page of their own from `IDE_BANK` (`txt_load`: the whole of it read, its tag there). The
routines that print (`print`, `wrap_print`, `step`, `draw_text_at`, `copy_text`) give each text to `txt` first, which
copies one of those addresses to `TXTBUF` in bank 2 with the page mapped at 0x6000 for that moment (what was there put
back), and leaves any other text as it is; the info page copies its lines out whole (`txt_copy`). What it must say
when that page cannot be read stays in bank 0 (`inst_text.asm`: that `INSTALL.NEX` is not whole, stopped, press any
key, and the screen's header): with no handle, a file cut before or inside the texts, or the tag not there,
`txt_fail` says so, draws nothing else, changes nothing, and the next key restarts the Next. A file cut after the texts
behaves as before (the ident skipped, every job refusing at "Files to install").

At the start, `INSTALL.NEX` checks that NEXLOAD gave the handle, that the file is the length assembled and that the tail
starts as it should; if not, the ident is skipped and every job refuses at "Files to install" (`INSTALL.NEX is not
whole`). Each job then checks that each file it carries has the length and CRC-32 `RELEASE.TXT` lists for it, or
refuses (`INSTALL.NEX and RELEASE.TXT ... are not from the same release`), as the record would be wrong. A carried file
is a copy's source like any other: `open_source` knows it by its path, the handle is moved to its start, and reads end
at its length; the handle is never closed. `nxc/README.txt` is copied, as before, only if `RELEASE.TXT` lists it. A
release folder of the older kind, with `dot/`, `nextzxos/`, `nxc/README.txt` and `fogjaw/` beside its own
`INSTALL.NEX`, still works with that `INSTALL.NEX`, and `setup_card.py --release` takes those files from it; the records
either kind writes are the same, as are their lists' lines for those files.

**Memory.** Bank 2 (0x8000) holds the IM2 vectors (at 0x8000, page aligned), the code, its variables, the rest of the
code (`inst_menus.asm`) and the stack; bank 0 (0xC000) the screen's code, its art, the names it uses, the text page's
code, `inst_upd.asm` and the CRC-32 tables; what it says is in the text page (above).
The paths `PA` and `PB` and a folder entry `DIR1` are in bank 5 at 0x4000, over the ULA's screen, where the ident's
sound plays from: they are not used until it has. An esxDOS call made from code at 0xC000 in another bank came back, in JNext, with
bank 0 there again, so nothing else is ever mapped there but by the ident, which maps Layer 2 at 0xE000 each time it
draws, from code in bank 2. The lists, the card's names, the copy buffer, `browser.cfg` (to 8K) and the record being written are in 8K
pages from `IDE_BANK`, mapped one at a time at 0x6000 (`enMenus.cfg` and `enMenus-example.cfg` too, to 8K each); Layer 2 is in banks 13 to 17 (and 18 to 22 for the ident's
second buffer), pages 24 to 45, which it reserves with `IDE_BANK` first. The ident has 16 pages of its own while it
plays, a chunk's, three for its palette stream and twelve for its sound, and gives them back (`IDE_BANK` reason 3)
before the menu, for the lists; with too few for the sound it plays silent. Some buffers are over the ULA's screen,
which Layer 2 hides. Nothing given to NextZXOS lies at 0xC000 or above, and its system variables are not touched.

**The look.** Layer 2 at 320x256, black, with Fogjaw's lime (#c5f900) and ivory (#fff9e6): the Fogjaw logo, `.nxc` and
the job's name in Lilita One, and all the small text in Press Start 2P (the pixel font of Fogjaw's site), 8 by 8,
drawn 1:1. There is no credit footer: the menu's footer, under a dim rule, has the key help and `I info`, and the
info page says who made what. Every glyph is one solid colour on black: no anti-aliased edge and no grey text, as a TV
scaling the Next's picture smeared both (the owner's KS3 over HDMI, 2026-11-30: the credits, then in Rubik with grey
edges, and the grey labels). So the headings are one bit a pixel with a pixel more between their letters than the font
has, the labels, the descriptions and the key help are ivory (its I lime), the dots from a step to its result dim lime, and the logo
is in its own three colours, each pixel the one that covers most of it, drawn at the size it is shown (52 wide in the
headers, one picture pixel a screen pixel), with FOGJAW reduced a letter at a time and its letters a pixel apart, each
keeping its holes, so that it reads as the owner's name and not FDGJMW (his KS3, 2026-12-01; `install_art.py` checks
it, as `tests/test_logo_art.py` does), and its GAMES line written under it in the font, as the picture's own was 3
pixels tall and a row of dots on the KS3's TV. They are drawn from `install_art.asm`, which
`../tools/install_art.py` makes from `../assets/fogjaw/` (it needs Pillow); `tests/test_install_nex.py` reads Layer 2
back at its own resolution after the menu, on the info page and after a job and finds no other colour.

## .NXC: the NXC Games launcher

`nxc.asm`, with the `launch*.asm` files and `net.asm` it includes and `launcher_art.asm` (`../tools/launcher_art.py`
makes it from `../assets/fogjaw/`, with the font, the `.nxc` title and the logo copied as they are from
`install_art.asm`, and none of INSTALL.NEX's other art), assembles to `../sdcard/dot/NXC`, the dot command `.nxc`,
which the main menu's "NXC Games" item runs:

```
sjasmplus --nologo --raw=sdcard/dot/NXC firmware/nxc.asm
```

The item, in `c:/nextzxos/enMenus.cfg`, menu 0, after Browser:

```
NX_C Games:b.nxc:if %g then clear 65367:load "c:/nextzxos/snapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "c:/nextzxos/nxchand.bas":merge "c:/tmp/nxcgame.bas":cd d$:.$ nxcload p$:cd "c:/tmp":goto 0
```

`.nxc` lists the games `c:/nxc/_games/GAMES.TXT` names (`../tools/make_release.py`, `games_index`) in its order, A to
Z, those whose files are in their folders first (0 steps to the next view: all of them, the others dim, then the
favourites, then those played lately, then the ready ones again; and one not ready has a card that says what it needs: the files not found of the target with the fewest missing, the first of them on a tie). Ready is by name and length alone, as the loader finds a game: any file in the
folder of the length of a target of one file, or every file of a set by its name, in any case, at its own length; a
`.sna` target does not count, and a folder whose name starts with `_` is never a game. No game file is read at the
start, and after the first time the folders are not looked at before the list either (the cache, below). The highlighted game's loading picture comes once the cursor has rested 0.3 s, a piece at a time between key
reads, so any key abandons it: `build_screen` an offset, 6,912 bytes of the game file (a set's first); `nex`, the
patch's SCR1, decoded only once the game has unlocked the patch and the keyed check over the whole patch has passed,
as the loader does it (its key code and its ZX0 decoder are copied from `nexclash.asm`). Each 8x8 cell becomes 5x5
pixels, box-filtered in Layer 2's own colours (`../tools/nxc_launcher.py`, `picture`), and comes in as a tape would
load it (the show, below). Round Layer 2, where a TV
shows a border beyond the Next's 320x256, NextREG $4A is black, as INSTALL.NEX has it (until 2026-12-02 it was $E3,
the transparent colour, which the owner's KS3 showed as a magenta border); the transparent colour, NextREG $14, is
$05, which no picture can be drawn in (no blend of a cell's two ULA colours gives it: `picture_colours`) and the art
never is, its palette entry made black, so no pixel is ever transparent and a picture's bright magenta, $E3, shows
as itself. NEW and UPDATED come from
`c:/nxc/NEWS.TXT` ("N folder" or "U folder", CRLF lines; none, no marks), the credits' date from the first dd.dd.dd
and 0 in `c:/dot/NXCLOAD`. ENTER on a game that is ready writes `c:/tmp/nxcgame.bas` (`nxcgame_bas` in
`../tools/nxc_launcher.py`) and sets `%G` to 1; SPACE or BREAK sets it to 0; the command waits for every key on the
keyboard to be let go first, as BASIC would otherwise stop the item's line with BREAK (not for the joystick, which
BASIC does not read, so a button stuck down cannot hold it), and NextZXOS then shows its main menu
again (`if %g` with `%G` 0 falls through to it: seen in OverSpec and JNext). I shows the highlighted game's detail
card, F makes it a favourite (or not), C shows the credits, U the update over Wi-Fi (below), CAPS SHIFT and a
letter jumps to that letter, I, F, C and U too. `.nxc info` shows the credits alone; `.nxc check` the update's check
alone and `.nxc update` the update alone, each on a page of its own (below); `.nxc back` the list again, with no
ident, on the game played last (the hand-off, below). A Kempston joystick, or a Mega Drive pad in Kempston mode, does
everything too, with its directions and FIRE alone (below, "The pad"). ENTER or FIRE also sets NextREG $7F, user
register 0, for the loader: $50 ('P') when the pad chose the game, $4C ('L') when the keyboard did; the loader reads it
once and puts $FF back, so a start from the Browser leaves it $FF. With it, the loader's menu opens ready for the pad,
and BACK, C or BREAK there ends it with no report and `%x` 3, which NXCHAND.BAS's line 1 takes back to NXC Games.

**The hand-off** (`../sdcard/nextzxos/NXCHAND.BAS`, `../tools/nxc.py`'s `handoff_bas`): merged into the snapshot
loader (`c:/nextzxos/snapload.bas`, lines 10 to 3120) by the Browser's NXC line and by the NXC Games item, which then
GO TO 0 after the loader. Line 0: `IF %x=1 THEN CLS:.nexload nexclash.nex`, the loader's `.nex`; `%x` 2, the `.z80`,
goes on to lines 2 to 7 and then the snapshot loader's lines. Line 1: `IF %x=3 THEN GO TO 9000`, the loader's menu left when NXC Games
started it. Line 9000: `%x=0`; 9001: `.nxc back`, then for a game chosen there `MERGE "c:/tmp/nxcgame.bas"` (its d$
and p$), `CD d$`, `.$ nxcload p$`, `CD "c:/tmp"` and `GO TO 0`, as the item does; 9002: none chosen (BREAK, or the
pad's C or Main menu), `GO TO 9999` ends the program, and NextZXOS shows its main menu again (seen in OverSpec,
NextZXOS 26.11). So cancelling the patch menu lands back in the list, on the same game, with no report to dismiss,
from the item as every card has it (unchanged): only the loader and this file are new, and they go out together, as a
hand-off that only knows `%x` 1 would take the loader's 3 as a `.z80` and load a stale one. `%x=0` has a line of its
own, as a dot command after it on the same line was not run. From the Browser the loader's cancel stays `Cancelled`.

**No page before the original game (from 26.12.30).** The snapshot loader shows its page of options, "To begin loading,
press ENTER", for a snapshot that has none saved. With every line of the menu off, that page stood between ENTER and the
game. Lines 2 to 7 of `NXCHAND.BAS` ask NextZXOS's `.metadata` for the game's saved options as the loader does, and only
if there are none save the loader's own defaults, `l0001E0000`: 3 MHz, the hardware as the page has it, the joysticks
left as they are. Options a player has saved for a game are kept. `.metadata` needs NextZXOS 2.09; where it is missing or
fails, `ON ERROR` goes on to the loader, which does as it always did. Tried in OverSpec (NextZXOS 26.11), from the Browser:
three games on a card without options start straight from ENTER; a game with 7 MHz saved for it starts at 7 MHz; without
`.metadata` on the card, a stand-in for an older loader is reached. Not on a Next yet.

**The pad** (`launch.asm`, `launch_box.asm`, `launch_box0.asm`, `pad_art.asm`). Port $1F, as the loader reads it
(`scan_pad`, `pad_code`: bit 0 right, 1 left, 2 down, 3 up, 4 FIRE, 5 C, 6 A, 7 START; none for $FF or two opposite
directions; each button a press as it goes down, so one held from before or stuck down never is). A Mega Drive pad's A
and START reach the port only in Mega Drive mode (Kempston 1 masks it to bits 0 to 5; a Sinclair or cursor mode gives
keys, not the port; the owner's cards set cursor, `joystick1=2` in `machines/next/CONFIG.INI`), so while the launcher
is up joystick 1 is in Mega Drive mode (`pad_mode`: NextREG $05's bits 7 and 6, and bit 3, made 101; joystick 2's,
50/60 Hz and the scandoubler left as they are) and the stub puts $05 back exactly as it was with the other NextREGs, so
the loader, a game and NextZXOS get the owner's mode; in I/O mode (111) it is left alone and no pad is read.
INSTALL.NEX does the same (`inst_pad.asm`), $05 put back just before the Next restarts. In the list up and
down move (held, they glide and repeat), left and right page, FIRE plays as it is let go, and held `HOLD_FRAMES` (25,
half a second) it opens the actions box and plays nothing; the pad's START opens the box at once, its A the detail
card, its C goes back to the main menu, as BREAK. **The actions box**, over the picture: a line each, Update now
(while an update is ready, then first), Info card, Fav (on or off), View (the view shown), Jump to (the marked game's
letter), Credits, Check updates (while none is ready), Main menu and Close, each with the list's key that does the same
at its right, which does it here too. Up and down choose (round from the last to the first), left and right change
Fav, View and Jump to (the list following behind; held, they repeat: Jump to steps to the next letter's first game,
or back to the first of its own and then the letter before's), FIRE or ENTER does the line, and C, START or BREAK
close it. FIRE acts as it goes down there, so one still held from the hold that opened it is no press. The words
under the picture follow the marked game; the picture comes back when the box closes. On the detail card FIRE or C
goes back and A shows the credits; on the credits, and at the end of the check and the update, any key or button
goes back; during the check or the update the pad's FIRE or C stops it, as BREAK does (pressed after the page began:
`stop_pad`, from NET's tick and CHECK's `stop_key`). The ident is skipped by any key or button.
**The hints**: a pad's button is drawn as a cap, black on lime (mark 4 in a text, to the next mark, a row over the
glyphs and a column before them as cells have a blank one after and under), and its directions as four glyphs
(`pad_art.asm`, codes 128 to 131). Where both fit, a line names both (the detail card's, the actions box's, the
check's "BREAK, FIRE or C stops it", "Press any key or button to go back"); where they do not (the list's two lines,
the update's banner, an empty view's second line, "Stopped"), the keys of whichever was used last are named: the
keyboard's as the launcher starts, the pad's once it is touched, the keyboard's again at a key (`dev_pad`, kept by
the frame interrupt, the lines drawn again at once).

**Memory.** NextZXOS loads the first 8K, the stub, at 0x2000. On BASIC's stack it asks `IDE_BANK` for four pages and
copies banks 2 and 0 (pages 4, 5, 0, 1) into them; on a stack in its 8K, interrupts off, it reads part 1, the
launcher, a 32K image, into those pages through MMU3, and runs it at 0x8000 (code that makes esxDOS calls from 0xC000
must be in bank 0 itself: see "Memory" above). The launcher runs in the Next's IM2 mode with vectors of its own in
bank 2 and its stack there, and takes, through `IDE_BANK`, ten pages in a row for Layer 2 (reserved from the highest
it can get, 16K-aligned), one for the picture, one or more for GAMES.TXT's lines (four for 240 games), one
for each 1,024 games' table and one for their folders' names ("The list's size", below), and for the update
(below) one page at each open for its check's part, then once a check is due its other parts (four), three data
pages and up to eight for the network's window, and for U the plan's and the apply's parts too: about 20 pages, 160K,
with no update work, at most 40 or so during U, on a 1MB Next's 72 (the table of pages taken holds 149). At the end the stub puts back every
NextREG it changed (speed, Layer 2's bank, mode, clip window and whole first palette, the layers, transparency,
fallback, interrupt control, MMU3 to MMU7), IM 1 and I, banks 2 and 0 from their copies, the drive and folder, gives
every page back, and sets `%G` with `IDE_INTEGER_VAR`. `M_P3DOS` is never called on a stack in the 8K, and every
address given to esxDOS from code outside the 8K is in HL and IX both (a dot command's calls take HL). No call to
NextZXOS is made with a page of Layer 2 at 0x6000 (`io_safe` maps the picture's page there first): NextZXOS may use
a little of what is at 0x6000 while a call runs, building names in it and putting it back after, and a shown page
would show it (a column of the Fogjaw ident, for a few frames, until 2026-12-01). Part 1 uses 0x8000-0xA9FF for code
(the update's task stack at its end), 0xAA00-0xBEFF for data and buffers (the IM2 vectors first, page aligned; the
key's states and IOBUF last, from the next page boundary), 0xC000-0xFFFB for the screen's code, the art and the texts
it keeps (none of INSTALL.NEX's art but the font, title and logo); the stub's 8K holds the index, the view, a line of
the list, the reveal's stripes and the clip's state. The clips take one more page, the media page, the first time one
plays. What the launcher says on its screens is in part 11 (below, "Its texts").

**Its texts** (`launch_txt.asm`). The words the list, the panel, the card, the box, the credits and the update show
are in part 11 (`launch_say.asm`), a part of their own since 2026-12-01 (they were in part 10's second half, which
had no room for the pad's), at addresses below 0x2000 (the ROM's, which no text is ever read from otherwise; `TXT_AT`
0). The routines that draw or
copy a text (`draw_text_at`, `draw_marked`, `str_len`, `copy_text`) give it to `txt` first, which copies one of those
to `TXTBUF` (bank 0) with the part mapped at 0x4000 for that moment, what was there put back; `txt_nth` finds the
update's lines by number. The part is read in where it was before (at `DET_OPEN` on a cached open; on the first, when
the scan's "Looking at the games..." is drawn; for `.nxc check` and `.nxc update`, at their first line), and if it
cannot be, cut or without its tag, the launcher ends with the stub's own `NXC cut or mixed: recopy it` (or `Not
enough free RAM`), as nothing could be drawn. Kept in the banks: what is drawn before the part can be had or walked a
character at a time (the ident's `GAMES`, the counts' labels, NEW, UPDATED, UPD, the cut sets), " of " (drawn for every
folder the first scan looks at), and the stub's messages. The hand-off file is made in `IOBUF` (`OUTBUF`), free when
ENTER has been pressed.

**The show** (`launch_card.asm`; the rules in `../tools/nxc_launcher.py`, from "the panel's motion and cards"), for the
owner's video. One thing moves at a time, in the foreground; the interrupt only counts frames.

- The Fogjaw ident on start: the logo 104 wide, drawn at that size (one picture pixel a screen pixel, packed as runs
  of a colour a column at a time, 683 bytes), with GAMES under it in the font, each letter under the picture's own;
  loading stripes in a ring round it for a
  moment (red and cyan, then blue and yellow), 2 s in all; it runs while GAMES.TXT is read and alongside a first scan
  (whose "Looking at the games..." comes under it), and a cached open waits for its end. Any key skips it, and is not
  taken by the list. `.nxc info` and `.nxc check` have none.
- The counts, when the list first shows: games (GAMES.TXT's folders), patches, those with Enhanced colours (the E
  badge) and cheats (every patch's trainers added up), each ticked up in the panel in turn, in the count's big digits,
  then held; then the cursor's own panel. Any key ends them, and is taken as itself.
- The picture comes in as a tape loads a screen: loading stripes over the panel (the pilot), then the bitmap in two
  colours, a pixel line at a time in the Spectrum's order (the thirds, in each the first line of its eight character
  rows, then the second...), each of a cell's five rows of pixels once the last of its lines has come, blue and yellow
  stripes in the rows still to come; then each character row in its own colours. The stripes are inside the frame and
  stop when the bitmap is in. A frame's work at a time between key reads; any move cancels it. A move within 0.5 s of
  the one before is rapid: its picture comes in its own colours at once, six character rows a frame.
- A patch's picture whose work runs past 0.2 s (its keyed check: 3D Stock Car's, 5.4 s) shows the game's card with
  "Checking picture" until the picture comes.
- A game with no picture has a card in the frame: its initial four times the font's size, solid, its title and
  publisher beside it, a rule, then "Game needed" and every file it needs, wrapped, for a game not ready (at most six
  lines), or "Ready to play" for one that is there with no loading screen (Gauntlet, Manic Miner, Quazatron, Turrican
  II: no screen field) or whose picture cannot be made.
- NEW and UPDATED, the list's marks and the tag under the frame, are drawn in palette entries of their own, $B9 and
  $F9, which no picture makes; each is stepped up and down a ramp of 9-bit colours, a step every 4 frames (1.3 s a
  cycle): a glow, not a flash. The stub puts the palette back at the end, as before.
- The clips (`launch_show.asm`; `../spec/SHOW-FORMAT.md`, `../tools/show_pack.py`'s `read_pack` and `play` the
  reference): once a ready game's picture or card has been held 1 s, its clips play in the panel, from
  `c:/nxc/_games/SHOW.IDX` and the game's own file, `SHOW/<letter>/<name>.PAK` as its entry names it. A game with a
  reel and a wipe shows the wipe once (a wipe pair: frame 0 held 1 s, swept to NexClash, held 1 s; else a wipe reel's
  one round), then its reel, looping from then on; any other game its reel, wipe pair, wipe reel or card, looping. A
  record at a time is read into the media page (a page taken the first time), its length and check compared; a zx0
  record is decoded into the picture's page (idle by then), bounded to it; its columns are drawn with that page mapped
  at 0x4000 (MMU2, put back at once, before any call to NextZXOS) and Layer 2's at 0x6000. The next record is read as
  soon as a frame is shown and drawn when its period is up (25 fps in OverSpec for the release's 160x120 zx0 reels).
  A wipe pair swept: frame 1's columns as a divider passes them from the left, 2 columns a frame, NexClash left of it
  and the original right, a mark on the frame above and below where it is; looping (a wipe pair alone), held, then
  the loop record's columns (frame 0 again) as it sweeps back from the right, its records (a frame may take several)
  from the last; "NexClash" and "Original" in place of the publisher under the picture during a wipe, the game's own
  lines again for its reel. One read or one frame's drawing between key reads, and any move ends it. At each loop the
  pass over the folders gets four folders' turn, so a clip cannot hide a game file added or removed. SHOW.IDX is read
  and checked once, the first time it is wanted (its magic, version and sizes, this GAMES.TXT's length and sum, a row
  for each game, its length and sum), and kept open; not there, damaged, another release's, or a GAMES.TXT line that
  is not a game (a row would then not be a game's place): no clip at all. A game's file missing or not the length its
  entries give, an entry or a record not right: that game's picture again, and its clips not tried again until the
  cursor moves; the other games keep theirs.
- Keys while the list is up: the frame interrupt reads the keyboard each frame and latches a key that went down since
  the frame before (with CAPS SHIFT as it was), and the list takes it from the latch, so a tap that starts and ends
  inside a long read or decode is still taken, once; a key held is repeated as before. In the list FIRE is timed
  instead (`hold_on`, `fire_st`): let go within `HOLD_FRAMES` it is latched as a press, held that long it is latched as
  the box's, and nothing comes as it is let go then. The interrupt touches no paged memory. In OverSpec, ten taps of 8 frames down and 10 up during 3D Stock Car's reel moved the cursor ten.
  The joystick's buttons are latched each by itself as it goes down, so one held all along (stuck, or held from
  before) is never a press, stops none of the others, and does not come again when another is let go; a port that
  reads as no joystick (two opposite directions both down, as $FF has) is none. While a key or button that does not
  repeat is held, the picture and the clips go on. Interrupts are off only for a few instructions at a time (key_get
  taking the latch, the interrupt itself); a frame's interrupt that comes then is held by the Next's IM2 mode until
  they are on again (zxnext.vhd's im2 peripheral; OverSpec does the same), so no frame's keys go unread. The harness
  holds it too; until 2026-12-01 it lost it, and a one-frame tap whose frame came in key_get's few instructions was
  missed there, never on a Next.
- The bar glides (`launch_touch.asm`): a move of one or two rows on the same page moves the cursor at once (the panel,
  the picture and the keys all go by it, as before) and the lime bar follows it, half the way a frame and at least 3
  rows, so it is there in 3 frames for a row and keeps up with a held key's repeat (every 3 frames after 18): a key
  held 30 frames still moves the cursor 5 rows, 60 frames 15, as before (`tests/test_launcher_touches.py`). It goes
  on while the key is still down (key_get gives it its frames between the repeats). A row the
  bar is part way over is drawn with that part lime and the title's pixels black there, ivory or dim elsewhere
  (`draw_icon_split`), each pixel written once. A page, a letter jump of more than two rows, a new view or the list
  drawn whole snaps the bar to the cursor's row.
- The glint (`launch_touch0.asm`): every 6 s with the list up, a highlight 8 columns wide (cream at its middle, a
  pale lime, $DD, either side) runs along the header's lime rule, its two rows only, 6 columns a frame from column 16
  to 304, the rule put back behind it; nothing else on the screen changes, nothing is drawn in the border, and it
  waits while an answer comes in over Wi-Fi.
- Favourites and recently played (`launch_det.asm`, part 10, `../spec/UPDATE-PARTS.md`): F, or the actions box's Fav, marks the
  highlighted game a favourite, a heart left of where NEW's mark goes (its title a column shorter to clear it), and
  again takes the mark off; in the favourites view the game goes from it at once and the cursor goes to the game
  after it there, or the one before when it was the last. ENTER on a game puts it first among those played lately
  (ten at most, newest first). 0 steps ready, all, favourites, recent; the footer's first line names the view 0 goes
  to next, and the count says which this is ("of N ready", games, favourites, played lately); an empty view shows
  its two lines ("No favourites yet" / "F marks a game.", "Nothing played" / "from here yet."). The view is kept for
  the next time. The lists are `c:/nxc/_games/FAVS.TXT` ("NXC favourites 1", then a line "FOLDER<tab>PATCH" for each,
  in the list's order) and `RECENT.TXT` ("NXC recent 1", "view N", then the games, newest first), CRLF lines, read at
  the open and written whole at each change as `.NEW`, then the `.TXT` deleted and the `.NEW` renamed (a `.NEW` alone
  is read in its place). One that is not there or not one is as if empty; a line naming no game GAMES.TXT has is
  passed over, and gone at the next write. INSTALL.NEX's UPDATE and the update over Wi-Fi leave them; REMOVE deletes
  them (`../tools/setup_card.py`, `LISTS`). `../tools/nxc_launcher.py` is the reference: `read_list`, `favs_bytes`,
  `recent_bytes`, `played`, `view_games`.
- The detail card (`launch_det.asm`): I, or the pad's A or the box's Info card, shows the highlighted game's patch on a page of its own, as
  `../tools/nxc_launcher.py`'s `detail_lines` has it, line for line: the title; the publisher, the version at the
  right; "Patch: " and who made it, the newest date of PRF1's `*_when` at the right (none, no date); the game file
  and whether it is ready; what the patch changes (INF1's notes); its options and cheats by the names the patch menu
  gives them (an option that starts on as the menu names it), each with its help in dim; how it was tested; its
  changes, newest first; its credits. A patch that cannot be read has one line, "Nothing more is known of this
  patch." 6 and 7 (the pad's down and up) scroll it a line, 5 and 8 (left and right) a page; C (the pad's A) goes on
  to the credits; any other key goes back to the list (BREAK, the pad's FIRE or C). The credits are today's lines, the loader's date and the
  release from INSTALLED.TXT on the first footer line ("loader 26.12.05  2026-12-01 9712cbf"). The part's pages, one
  for the lines and one for the patch's INF1 and PRF1, are taken by the launcher before it calls the part. While an
  answer comes in over Wi-Fi, a key that needs the part (I, F, 0, C, ENTER) waits for it, the update's task running
  meanwhile, as the picture does.
- For a TV's overscan, the keys' last line ends at row 240 (it was 252: the list's rows are 10 apart, not 11, and
  the lines under the frame 9), and text under the frame ends by column 310 (19 columns, not 20); nothing is drawn
  right of 310 or below 240 but the picture and its frame.

**The file.** The stub's 8K; part 1, 32K, ending in `NXL1`; then the update's parts, 8K each from offset 40,960,
each ending in its own tag (`../spec/UPDATE-PARTS.md`): NET, HASH, VER1, VER2, CHECK, PLAN, PLAN2, APPLY; then the
launcher's own part 10, DET (favourites, recently played, the detail card and the credits), and part 11, SAY (what
the launcher says, `NXS1`). 120K.

**Room**, in bytes, as sjasmplus builds it (2026-12-01, branch pad-everywhere with loader-pad; the table in
`../spec/UPDATE-PARTS.md` has each part). Where to put something new: code that draws, or reads GAMES.TXT's lines (mapped at 0x6000), or takes a
page, stays in part 1; code and data that do neither can go in a part (slot A, as the detail part); a text the screen
shows goes in `launch_say.asm`.

| Where | Free | What it holds |
|---|---:|---|
| stub, 0x2000-0x3EFF | 73 | the stub's code and messages, the pages taken, a line with the files it accepts, the reveal's and the clip's state |
| bank 2 code, 0x8000-0xA9FF | 159 | the launcher's code but the screen's, the actions box (`launch_box.asm`), the update's task stack |
| bank 2 data, 0xAA00-0xBEFF | 141 | (before the page boundary the key's states start on) variables, names, paths, a folder entry, IOBUF |
| bank 0, 0xC000-0xFFFB | 323 | the screen's code, the list's lines and counts (`launch_list0.asm`), the box's drawing, the picture's tables, the art and arrows, the texts it keeps, the update's shared area |
| part 10, slot A | 1,701 | the detail part's code and variables |
| part 11 | 6,321 | the launcher's texts |

(The +136 in bank 0 is before the page boundary the picture's tables start on: room for code placed before them.
Before the pad, 2026-12-01 on program-room: stub 145, bank 2 code 1,062, data 151, bank 0 1,088 (+82), part 10 199
with the texts in it.)

INSTALL.NEX, the same way: bank 2 55 (the jobs' code, the lists' and the paths' code, the ident's player, the
variables, `inst_menus.asm`, the stack); bank 0 3,743 (the screen's code, the pad's (`inst_pad.asm`), the art, font
and arrows, the names, the CRC-32 tables, `inst_clips.asm`, `inst_cache.asm`, `inst_upd.asm`, `inst_txt.asm`); before
the pad 103 and 4,511; the text page has 2,989 of its 8K free (3,185 before). Bank 2 can be freed the same way as bank 0
was, by moving code to bank 0 now that it has room: `inst_menus.asm` (3.3K, enMenus.cfg's editing, INSTALL and REMOVE
only), `inst_cfg.asm` (1K) or the ident's player (`inst_ident.asm`, 1.5K, which runs once at the start and could also
be a page read from the tail like the texts). The art (`install_art.asm`, 4.8K) can follow the texts later: it is read
inside the drawing loops (every glyph, every picture), so its page would have to be mapped around each one, and the
texts alone free the room asked for.

**The list's size.** Up to 4,096 games (2026-12-28; before that 400, or 64K of GAMES.TXT, which 240 patches filled, and
the games past it were left out with nothing said). A game takes 8 bytes of a table in pages of its own (its line's
place, its flags, what it needs, and the view's game at that place: `GT_ENTRY` in `nxc.asm`), mapped at 0x6000, or at
0x4000 for the detail part; and its line, of GAMES.TXT, in the text pages, some 80 to 100 bytes, without the files it
accepts, which are half of the file: the line has where they are, and `accepts_read` reads them from the card when a
folder is looked at or a card drawn (the first pass over the folders keeps GAMES.TXT open for it). A line of the file
may so be any length, as long as its first eight fields are within 1,023 bytes, and the files a game accepts within
3,072 with them, 32 targets and 64 files; `make_release.py` refuses a release past any of these, or with more games
(`check_fits`). Pages are taken
as the list needs them. It leaves 20 for the launcher's parts, the clips and the update, but has its first 12 before
all but 4 of those: the harness, given the 72 pages a 1MB Next has free, lists some 2,000 games of today's lengths,
and all 4,096 with 200. Where there is no more, the
games there was room for are listed, and the footer's second line says how many do not fit. The folders are counted, and
NEWS.TXT's marks set, by a table of the names' hashes, so that a list ten times as long takes ten times as long to
read, not a hundred. `tests/test_nxc_launcher.py`, `TestLongList`: 1,500 games, and 4,096, on the
harness. Not on a Next.

**The cache.** Looking at a folder costs NextZXOS a search of `c:/nxc` (66 ms a folder in OverSpec), so the launcher
keeps what it found in `c:/nxc/LAUNCH.DAT`, which it alone writes (`launch_cache.asm`; `cache_bytes` and `read_cache`
in `../tools/nxc_launcher.py`): `NXCLDAT1`, its format; GAMES.TXT's length and checksum; how many folders `c:/nxc` has
and the checksum of their names in the card's order, from one pass over `c:/nxc`; the number of games; 3 bytes a game,
ready, and the target and files that the needs text names; then the checksum of all before it, little-endian. The
checksum is two 16-bit sums, of the bytes and of the first sum after each byte (Fletcher's, 32 bits). It is over all
of GAMES.TXT, not its first 8K: the launcher reads all of it anyway to make the list, the sums cost about 5 frames for
30K at 28 MHz, and a change anywhere in it can be a game's. Files in `c:/nxc` are not in the key, so NEWS.TXT, INSTALLED.TXT and
LAUNCH.DAT itself coming and going change nothing. With the key the card's, the list is shown at once from the file;
then, while the cursor rests and once its picture is done, every game's folder is looked at again, one between key
reads, as the pictures are made; a game that has changed has its mark, the count and the list put right, the cursor
kept on its game (in the list of those ready, at the same row), and at the end of the pass, or when the launcher is
left before it, the file is written again if anything changed. The cursor's game is looked at again when its picture
starts, and ENTER looks at the game's folder once more before the hand-off, so a game file removed since the file was
written is caught there. With no file, one not whole (its length, its checksum), of another format, or with another
key, every folder is looked at first, as before, and the file written at the end. If it cannot be written (a full or
locked card) the launcher carries on without it. An UPDATE need not delete it: a release changes GAMES.TXT, so the
key, and the file's format has its own name.

**The update over Wi-Fi.** `../spec/UPDATE-PROTOCOL.md` is the protocol and `../tools/nxc_update_ref.py` its
reference; `../spec/UPDATE-PARTS.md` says how the Z80 side is made: the parts after part 1, read into pages of their
own as they are wanted and run at 0x6000 (those that talk to the card and the Wi-Fi chip) or 0x4000 (the BLAKE2s hash
and the Ed25519 verify, which only compute), and a task, a second stack in bank 2, on which the update's work runs
so that the list goes on answering keys (`launch_upd.asm`: `part_call`, `lib_call`, `task_start`, `task_resume`,
`task_yield`). At each open, before anything else, a plan left by a cut is finished ("Finishing the update"), the
launcher replaced last time (`c:/dot/NXC.OLD`) deleted. Once the list has rested a second, the daily check runs behind
it (CHECK: c:/nxcupd/STATE.TXT says whether it is due; the record; the signed `nxc/u1` from updates.fogjaw.com,
checked; the release's file list, checked; the banner's counts) and, if a newer release is signed, its banner
replaces the keys' line: `Update ready: 3 games, launcher. Press U`. A failure says nothing. U, and `.nxc update`,
make the update on a page of their own: the check again, the plan (PLAN: what INSTALL.NEX's UPDATE would do), the
room, every file that changed fetched into c:/nxcupd and checked, the commit, the swap with its journal (APPLY), the
launcher's own file last; "Updated to DATE SHORT: N new, N updated, N removed. Open NXC Games again", and any key goes
back to the menu, so the new launcher is the one that opens next. `.nxc check` is the check on a page of its own.
Every line it can end with is in the protocol's "Errors and time limits".

**Tested.** On the Z80 harness (`../tests/nxc_harness.py`: the card a host folder, NextZXOS's calls answered as it
answers them, a fake Wi-Fi chip), `../tests/test_nxc_launcher.py` against `../tools/nxc_launcher.py`, and the update's
`../tests/test_upd_*.py`, `test_net_fetch.py` and `test_update_verify*.py` against `../tools/nxc_update_ref.py` and
`../tools/nxc_sign.py`. In OverSpec, headless, on its 26.11a card image with the
release's 143 patches and six games (two by SCR1, one under another name, three tapes by offset), an incomplete tape
set, NEWS.TXT and the item in the menu: the list, the pictures, all mode, the info page, ENTER on 3D Stock Car to its
own patch menu (footer 26.11.30), BREAK back to the main menu; and the check against the live site, up to date with a
record of the current release, and 2 new, 3 updated, 1 removed with an older one, as `nxc_check.py` says, from the
launcher and from NextBASIC. In JNext 1.3.5 on its stock 26.11 card, the same up to the patch menu, and BREAK. The
cache, with the release's 145 games in 141 folders: in both, the first open writes LAUNCH.DAT byte for byte as
`nxc_launcher.py` makes it of that card, a later open (after BREAK, in the same session) uses it and looks at no
game's folder before the list, the pass behind the list finds nothing and writes nothing; with a tape added to
Gauntlet and Firelord's tape removed on the card between opens, the pass finds both and writes the file again, as the
reference makes it. Not on a Next.

**Times**, in OverSpec (JNext): looking at 143 folders 534 frames, 10.7 s (635, 12.7 s), nearly all of it NextZXOS
finding each folder in `c:/nxc` (66 ms a folder; by 8.3 name it is no faster), with a progress bar after the first
second. With 145 games in 141 folders, from the command's start to the list: the first open 648 frames, 13 s (764,
15.3 s, of which writing LAUNCH.DAT 19 frames); a later open 79 frames, 1.6 s (94, 1.9 s: GAMES.TXT 39 frames, the
loader's date 17, NEWS.TXT 10, the pass over `c:/nxc` 13, LAUNCH.DAT 9, each name in `c:/nxc` a search of it). The
pass behind the list starts once the first game's picture is done (3D Stock Car's, the slowest) and ends 17 s after
the list (20 s); Firelord's tape removed showed 7.9 s after the list (9.4 s) and Gauntlet's added 8.3 s (9.8 s), games
46 and 51 of 145; a picture from an offset 3 frames; Cobra's SCR1 (a small patch) 23 frames (28); 3D Stock Car's, the largest
patch, 1.17 MB, 280 frames, 5.6 s (336, 6.7 s), the keyed check over all of it. The show, in OverSpec on the private
release (every game's file there): a cold open's list 667 frames after the command starts, the ident in the first
100; a cached open's 111, the ident to its end; the counts 130 frames, then 3D Stock Car's card "Checking picture"
for 272 frames, then its reveal 128 frames (2.6 s); another picture's reveal 128; after rapid moves, 20; the check 1.9 s up to date and 5 s
with the release's list, in OverSpec on this computer's network.

## The Fogjaw ident

`fogjaw/IDENT.GIN` and `IDENT.GMS` are the Fogjaw ident and its jingle, carried inside `INSTALL.NEX` (above), made
from the studio's video (`../assets/fogjaw/ident-sound.mp4`) by the Gods Fogjaw edition's own scripts, copied as they
are into `../tools/fogjaw_ident/`; they give the same files byte for byte as that edition's. They need numpy and
ffmpeg:

```
python3 -I tools/fogjaw_ident/ident.py assets/fogjaw/ident-sound.mp4 OUTDIR     # OUTDIR/ident.gmi and ident.gms
python3 -I tools/fogjaw_ident/intro_pack.py OUTDIR/ident.gmi OUTDIR/ident.gin
cp OUTDIR/ident.gin firmware/fogjaw/IDENT.GIN; cp OUTDIR/ident.gms firmware/fogjaw/IDENT.GMS
```

Then assemble `INSTALL.NEX` again: `make_release.py` refuses one that does not carry the ident, the loader, its
hand-off and the README as they are in the repository.

`inst_ident.asm` plays them the way that edition's `next/intro.asm` does: keyframes of column spans and a palette
stream, from two Layer 2 buffers in turn, a keyframe built a chunk a frame in the hidden one while the other shows, and
the sound in a 4K ring at 0x4000 that CTC 0's interrupt plays at 15,625 Hz to the DACs, topped up each frame. The
pictures are read from `INSTALL.NEX` as they play; the sound, 94K, is read into twelve pages first, as the one handle
cannot be at two places at once, and the ring is topped up from them. If `INSTALL.NEX` is not whole it is skipped. On
the Z80 harness, with CTC 0's interrupt modelled, every sample of `IDENT.GMS` reaches the DAC in order, then silence
to the ident's end.

## The hand-off

A dot command cannot start another, so the line does it, in this order, for these reasons, each found by trying it in
JNext:

1. The snapshot loader is loaded first, with `f$` set, as the card's own `Z80,SNA` line does. `LOAD` clears NextBASIC's
   integer variables, so `.nxcload`, which leaves its answer in `%x`, has to come after it.
2. `.nxcload` runs. A refusal stops the line there with its message. `%x` is 1 for a `.nex`, 2 for a `.z80`.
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

## The menu in play

`nxcplay.asm` is the 16K bank `tools/play_menu.py` puts in a build for the G+H menu in play, with `menu.asm` in it once
more. `nxcplay.bin` is its assembled form, kept in the repository for the same reason; `tests/test_play_menu.py` checks it:

```
cd firmware && sjasmplus --nologo --raw=nxcplay.bin nxcplay.asm
```

- **Each time the hook runs,** the bank's first 8K comes in at 0, it looks at G and H, runs the instructions the hook took
  the place of, and goes back with the ROM at 0. Its registers and interrupts are as they were.
- **Opened,** it keeps the ULA screen's first 6,912 bytes, its palette and clip window, the NextREGs it changes and the one
  that was selected, Layer 2's port and the volumes of the sound chip that was selected, and puts them all back. The
  Copper, Layer 2, the tilemap, the sprites and the NMI buttons are off while it is up.
- **A cheat is written** only if every byte of it in memory is the game's own or the cheat's. Anything else there, such as
  another level's code, is left alone, and the line shows as off when the menu is opened again.
- **On the game's stack** every pass writes four bytes below SP, and two below SP as the hook's own instructions leave it.
- **Known limits:** with more than one sound chip in use, the others hold their
  last note while the menu is up. A sound the Next plays by DMA goes on. The sound chip's selected register is 10 after the
  menu, which matters only to a hook between a game's OUT to 0xFFFD and the one to 0xBFFD. Two cheats that give one byte two
  values cannot both be on in play. An interrupt that comes in the 200 T-states of a pass is lost.
- `tests/test_play_menu_run.py` runs it on the Z80 emulator and compares the whole machine with a run where it is not
  opened. Nothing has run on a Next yet.

## The menu

The command shows the same menu, from the same `menu.asm`, as a `.nex` that carries it (the spec's "The menu"): a blue bar
with the title and stripes, the publisher in white below, `TRAINER` and `OPTIONS` in yellow, `ON`
green and `OFF` red, `ENTER play` and `BREAK exit`, the help from `HLP1` of the line last keyed (on the keyboard the number keys are the
only keys, with no cursor and no highlight; the command's own menu also takes a joystick, below), `Colours:` and `Patch:`, then the fixed footer, two bars crediting the format and the engine that no patch can change. The command ends the upper bar with its own date, `LOADER_DATE` in `nexclash.asm` (now `26.12.29`), which is also in its refusal `Needs a .nxcload after 26.12.29` (NextZXOS shows 32 characters of a command's error: the loaders before said `Patch needs a newer .NEXCLASH` and, from 26.11.30, `Needs a .NEXCLASH after` with their date; the loader is installed as `.nxcload` from 26.12.03, so its own texts name it that way, `.nxcload cut or mixed: recopy it` among them), so that a player can tell which `.NEXCLASH` ran; raise it with every change to the command. A `.nex`'s menu has no date. Before the menu the command takes one 8K page for it, reads its menu part from its own file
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

**The joystick (from 26.12.06).** The command's own menu also works from a joystick or a Mega Drive pad on the
Kempston port, $1F, so that a player holding one in NXC Games need not reach for the keyboard (the owner, 2026-12-01). A
`.nex`'s menu does not: the stubs are unchanged. The port is read as NXC Games and the installer read it (`launch.asm`'s
`scan_pad` and `pad_code`, the same code): bit 0 right, 1 left, 2 down, 3 up, 4 FIRE, 5 C, 6 A, 7 START; a port that reads
both of two opposite directions ($FF, nothing there; $1F) is no joystick, and nothing on it acts. A button counts only when
it goes down after being seen up, so the fire that chose the game in NXC Games, still held as the menu starts, does
nothing until it is let go, and a stuck one never acts.

- Up and down move a marker (the line's paper blue) over the numbered lines, then two more, `PLAY` and under it `BACK`,
  round again. The menu opens with it on `PLAY`, so in NXC Games fire, let go, fire starts the game with the choices
  as they were saved.
- FIRE on a line does what its number key does, rules and the "Also" rows included; on `PLAY` what ENTER does, on `BACK`
  what BREAK does. Left and right step a line of more than two values (colour sets, languages) back and on, where its key
  would change it (from off, the main line comes on with it, and only with room for one more); on any other line they do what fire does, and
  on `PLAY` and `BACK` nothing. START plays, C goes back, and A shows the marked line's help as its key does, changing
  nothing (no help: nothing).
- The marker, `PLAY` and `BACK` show from the first press, or from the start when NextREG $7F held $50 as the command
  started (NXC Games' game chosen with the joystick, below) or fire is held; neither acts.
  Until then the menu is the keyboard's, as before, but for its keys' row: once the port reads as a joystick it names
  both, `ENTER/FIRE play   BREAK/C back`. With the marker, `PLAY` goes in the blank row after the lines and `BACK` in the
  keys' row, each naming its keys, `ENTER/START` and `BREAK/C` (ten lines in two sections leave no blank row: both share
  the keys' row, half each, with room only for `START` and `C`, or `ENTER` and `BREAK` once a key was used last). The joystick's buttons are named in black on bright green, the keyboard's keys as before.
- The numbered lines keep their numbers, and every key works as before throughout.
- While the menu is up, joystick 1 is a Mega Drive pad on port $1F (NextREG $05 mode 101, MD 1), whatever it is set to
  (the owner's cards have it on cursor keys, which give port $1F nothing; Kempston 1 gives it no A or START), its other
  bits as they were; NextREG $05 is put back exactly as the menu ends, so that the game gets the joystick as set, as NXC
  Games and `INSTALL.NEX` do. In I/O mode (111, its pins another device's) it is left alone and never read: no joystick
  in the menu, and no joystick's view for NXC Games' $50.
- At the end, the rows it drew are blanked again for `Patching...`, which goes in the keys' row as before.

**Every line starts off (from 26.12.30).** `mp_head` writes state 0 for every line, the main line too, so ENTER alone
writes the player's own game. A set's or a toggle's line needs the rebuilt game, so its key turns the main line on with
it (`md_fix_with` in `menu.asm`), and the main line off turns every set and toggle off (`md_rules.fail`). A line of
`colours_on` or `toggle_on_N` reads `[OFF]` while the main line is off, and turning the main line on is all it needs.
`[N/A]` is left for a pack that is missing or damaged (`mp_pack_there`) and a set with too little memory. All of it is
behind `MENU_FIX_KEY`, defined by the command alone: the stubs of a `.nex` that carries its menu, whose main line is
fixed on, keep their bytes. A trainer whose bank only the rebuilt game has stops with `Cheat needs fix ON`
(`load_pokes`). `tests/test_nexclash_starts_off.py`; every other loader test opens its menu with the main line on
(`fix_on` in `tests/nexclash_harness.py`).

**No main line (from 26.12.16).** A patch whose `INF1` says `main_line=none` (spec, "main_line") has no main line:
the pack check's part, read in for every patch, reads the key before the lines are counted (`nb_names`, `mp_main_line`, `no_main`), leaves the line out, and every line
after the trainers takes the key one lower; the trainers keep the room they have with the line. After the menu the
command does not trust the flag, which a start from the cache never reads, but asks the menu itself whether the line
after the trainers is a main line (`mp_chosen`): none, and the clash fix is on and the kinds' lines start there; the
menu `.nex` writer then leaves the line's data out too. A value other than `none`, or the key cut off at 252 bytes, is
the line as before, and a loader before 26.12.16 shows it. `tests/test_nexclash_main_line.py`.

**Back to NXC Games (from 26.12.06).** As NXC Games starts a game it leaves in NextREG $7F how the game was chosen,
$50 (`P`) with the joystick or $4C (`L`) with the keyboard; the Browser leaves it alone, $FF since power on. The
command reads it once at its start, before anything can refuse, and puts $FF back whatever it read, so that a later start
from the Browser never sees it (`nxc_said`). $50 opens the menu in the joystick's view (above). With $50 or $4C, BREAK at
the menu (the joystick's C, fire on `BACK`) ends the command with no error and `%X` 3, for the hand-off
(`NXCHAND.BAS`) to start NXC Games again; from anywhere else BREAK stops with `Cancelled` as before. `%X` 1 (the `.nex`)
and 2 (the `.z80`, fix off) are as before, and every other refusal is still an error. Without the check's page the menu
has no joystick, but NextREG $7F is still taken and BREAK still goes back. A hand-off that knows only `%X` 1 takes 3 as
the `.z80` route, so this needs the hand-off that knows 3, shipped with it.

The code is in the build cache check's page (`pad_idle` and after, in the `ci_*` part), read in with it at each menu
start (`mp_cache_in`) and mapped at 0x6000 the same way; the menu's part has only a hook: `menu.asm`'s `MENU_PAD` (here
`mp_draw`, the menu drawn and then the joystick's own over it), MENU_IDLE (`mp_idle`) giving the key the joystick chose,
which the menu then takes as the keyboard's, and `mp_cache_out` taking the marker off at the end (`pad_end`). Without that
page (almost no free RAM) there is no joystick in the menu. No other place in the
command waits for a key: its refusals and the cache's results go back to NextZXOS as an error, with nothing to press.

**Memory.** The menu's page is held from before the menu to the end, so every route needs 8K more than before; the RAM
messages still name what the rebuild itself needs on top of it. The menu `.nex` needs no more pages than the bare one, but
for three to decode sets in when the patch has any.

**Assumed, and tested only in JNext running the card's own NextZXOS v2.09:** that all of the above behaves the same on
a Next, including the Browser's 8.3 matching, the merge at line 0, `cd` before `.nexload`, and the Enter that chose being
cleared from `FLAGS` (bit 5, or `PAUSE` and the snapshot loader see it). The snapshot loader keeps per-file options under
`/tmp/NEXCLASH.Z80`. Its "To begin loading, press ENTER" page shows for every snapshot with no options saved: in OverSpec
(NextZXOS 26.11) again for a second game started this way, so from 26.12.30 the hand-off saves the defaults (above).

## Testing on the Tang

Copy the three files as above with the game and `Cobra.nxc` into one folder, select `Cobra.nxc`, press Enter. Check by eye:

1. The menu fits in 41 columns (the command switches to layer 1,1 with 6-pixel characters and back).
2. `/tmp/NEXCLASH.NEX` has the MD5 in the patch's `INF1`, checked on the PC afterwards with the card out. The command's
   second part is read from its own file: cut the file short on a copy, and it should say so after the menu.
3. Cobra starts: any key, any key, hold 1, then P and O to move. Sprites stay clean over the backdrop.
4. Space and Enter with the clash fix off reach the snapshot loader. Number keys toggle the trainers; with Infinite lives
   on, the lives stay at three.
   With a patch with sets, a set's key steps through them and turns the fix on, the `.nex` has the chosen ones, and with the fix
   off each line reads `[OFF]`.
5. Press Break at the menu: it stops with "Cancelled". Rename the game: it is still found. Put another file of the same length in its place: it refuses and names the file.
6. After a refusal, `.MEM` (or the menu's free RAM figure) shows the same as before: the pages are freed.

## Memory

8K for the command, loaded in steps, then variables, buffers and a 154-byte stack. NextZXOS loads the file's first
8,192 bytes at 0x2000, and leaves the file open after them. That part is resident code, 1,525 bytes, with 5,067 bytes used only up
to the menu after it, then padding. After the menu, with `M_GETHANDLE`, the next 5,065 bytes are read in over what
was only for the menu: the code every route shares, then, from 0x3523, 1,179 bytes that read a snapshot, behind a table of five
jumps. For a tape, three parts that follow in the file are read in their turn over the snapshot's: the first, 1,044 bytes, finds and
checks the table, byte maps included, and keys a set's further files; the second, 896 bytes, walks the tape (a set's files one
after another); the third, 1,213 bytes, builds the banks, applies the byte maps and writes the clash fix off (the `.z80`, or the
plain `.nex`). The slot holds 1,276. Code run once that has no room
there runs from the menu's page mapped at 0x6000 (`big_call`): the `SET3` code, `check_screen`, `all_banks_available` and
`load_bank_index`. A set's names are kept, after its files
are found, in the patch path's buffer, and each part opens the one it needs with gh, so only one game file is open at a time. A short or mismatched file, at any
part, gets a message and does nothing. Every refusal of the game file, at any of those points, reads one more part over
the slot, 771 bytes from the end of the file, which checks the patch's `REJ1` (dumps known not to work): it looks through the
patch's folder for a file of an entry's length, whatever its name, works out its CRC-32 and, if it is an entry's, shows
`This dump is known not to work` with the entry's message above it; its variables lie in the trainers' table. Plus six 8K pages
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

## Walks over the patch's blocks, noted once

Each step of a walk over the patch's blocks (`walk_next`) is a seek and an 8-byte read, about 6 ms in JNext, and the
checks before a build walked the whole file four or five times (R-Type's 117 blocks: about 2.5 s). Since 26.12.04, when
the packed part is in its page, the cache's part sets `walk_tag` to $FF, and the next walk, the bank index's
(`load_bank_index`), goes through the packed part (`pk_walk`), which reads the file as before and notes each `SCR1`,
`PAK1` and `PKS1` block's place and length (48 at most, in its page; more and nothing is noted). The screen's check
(`check_screen`), its writing (`write_screen`) and the packed part's `PAK1` and `PKS1` walks then go through the notes
(`pk_wscr`, `pk_wbeg`): one seek to each block they want, and none for the rest. Without the packed part's page, every
walk reads the file as before. It cost 13 bytes in the resident part and 7 each in the overlay and the big part (two
small rewrites there paid some back), and 33 in the cache's part. Tested on the Z80 harness: the same files, and far
fewer seeks (`test_nexclash_pack.py`'s `test_the_first_walk_noted`, against a loader that does not note them).

## The launcher's rescue, and a patch for a newer loader

Since 26.12.04, as the menu starts, if `c:/dot/NXC` is not there and `c:/dot/NXC.NEW` is, as a power cut between NXC
Games' update's two renames of the launcher leaves them, the command renames `NXC.NEW` to `NXC` (`mp_rescue`, as
`tools/nxc_update_ref.py`'s `rescue_launcher` on the update's branch). And a patch that needs a newer loader (its `OPT1`
level or flags, or no target this one reads) is refused with `This patch needs a newer loader.` and (since 26.12.06,
naming the keyboard's U and the actions the joystick reaches) `NXC Games: U, or actions: Update` on the screen first,
then the 32 characters NextZXOS shows as before (`level_fail`). Tested on the Z80
harness (`test_nexclash_cache.py`'s `test_the_launcher_rescued`, `test_nxc_format.py`'s `test_levels`).

## The build cache

Since 26.12.03 the last `.nex` built for each patch, packed or bare, is kept, so that the next start with the same
choices loads it at once. The cache's part (`c_look`, "the build cache" in `nexclash.asm`) is read at ENTER into the menu's page, over
the menu's own code, which is done with by then, and runs there as the big part does. Since 26.12.04 it runs once the
keyed check over the whole patch has passed, with the header decoded, a chosen `SET3` prepared and the POKEs read, and
before the walk over the patch's blocks and the build's other checks (the sites, memory, the screen, the sets' CRCs),
which a start from the cache does not need; a build makes all of them, as before, before its first byte is written.

**Where.** On the system drive, as `/tmp` is, in `/nxc/_cache` (made in `/nxc` if `/nxc` is there; a card without
`/nxc` builds every time): `NNNNNNNN.NEX`, the `.nex` as built, and `NNNNNNNN.KEY`, what it was built from, `NNNNNNNN`
being the CRC-32 of the patch's file name in capitals; one for each patch, the last built. The one started last is not
in the folder but at `/tmp/NEXCLASH.NEX`, where the hand-off's `.nexload` reads it: a start of another patch moves it
back first (`F_RENAME`), and a start of the same patch finds it there, so a cached start copies nothing. `INDEX.DAT`
lists the entries, the last started first, with each `.nex`'s length and whether it is at `/tmp`; past 32MB of `.nex`
files in all, or 64 entries, those started longest ago are deleted. The hand-off and `browser.cfg` are unchanged.

**The key** is this loader's date, the patch's length, nonce and check field, the game's length and target, and every
choice but the trainers (each colour set, language and toggle). Any of them changed and the game is built again, once,
and the entry replaced. **The trainers are not in the key:** the cached `.nex` is the build's own bytes, whose CRC is
the one `OUT1` and the sets give, and each start writes its chosen POKEs into it (only bytes not already right); the
`.KEY` lists where they are and the bytes they replaced, so the next start puts those back for its check. A build kept
for the cache makes the same file as before: `apply_pokes` keeps, in the POKEs' table, each byte it replaces. A packed
`.nex` writes whole every bank a trainer the menu offers changes, chosen or not (spec, "A packed .nex"), so any trainer
can go into a kept one later.

**The check.** The `.KEY` ("NXK2") holds the `.nex`'s length and CRC-32 without the trainers' POKEs: for a bare one
`OUT1`'s and the sets', checked as every build's output is; for a packed one 0, not known, as working it out would make
the first start pay for it (26.12.03 did, 1.2 to 1.6 s for Hysteria). **During the menu** (since 26.12.04), once the key
is made, the cached `.nex` is read through a piece at a time (`ci_*`, 4K each time the menu waits, in a page of its own
with its own CRC tables, as the I/O page's are not made until ENTER), with the bytes the `.KEY` lists put back, and what
it found goes into the menu's page: that it read it through, the `.KEY`'s own CRC, and the `.nex`'s CRC. At ENTER a
cached `.nex` is used only if its `.KEY` is whole (its own CRC-32), of this key, and the file of its length, and then:
read through during the menu with this `.KEY`, its CRC the `.KEY`'s, or for a packed one not known yet, which the
menu's CRC then becomes, the `.KEY` written again (so a packed build is checked from its second start on); otherwise it
is read through now (8K at a time into the second work page, `c_verify`): a bare one checked, a packed one whose CRC is
still not known given the CRC found, the `.KEY` written again, as reading it costs less than building it again. With the file not read at ENTER, the bytes at the trainers' POKEs are read one by
one (`c_cnotes`). A packed one's own header is read first, for where the POKEs go (and the build's put back should the
entry not stand). Anything else, a `.nex` cut short,
a byte changed, a `.KEY` or `INDEX.DAT` damaged or gone, and the entry is dropped and the game built again. SPACE's
`.nex` that carries its menu is not kept (one at `/tmp` is moved back first); nor is the clash fix off's output, and a
plain `.nex` written over `/tmp/NEXCLASH.NEX` there is found by its length, or its CRC, at the next start.

**What it costs.** The overlay 26 bytes (71 free), tape part 3 three (34 free in its slot), the menu's part 24 for
`big_cache` (1,481 left for the description); the cache's part is 2,175 bytes of the 2,188 of menu code it is read
over. Not yet in INSTALL.NEX or `setup_card.py` (asked of their branch): REMOVE is to delete `c:/nxc/_cache` and what
is in it, Y or N, and UPDATE what is in it whenever it updates the loader or adds, updates or removes a patch; their
scans pass over the folder, as over `_` folders. Stale entries are never used, so until then they only take room.

**Packed, in JNext** (1.3.5, its stock 26.11 card, through the Browser, ENTER 1.4 s after the menu, to the game's first
instruction): Hysteria 1.1, the first start 15.2 s (13.6 s without keeping it: the file's CRC costs 1.2 s of the CPU at
28 MHz over its 17 regions and M0), the next 8.9 s (1.3 s to the menu's end, 3.3 s for the checks, the cached file's
CRC and the trainers, 4.3 s for `.nexload` and the stub); Enhanced 18.3 s and then 10.7 s. A bare kept build of
Enhanced took 19.9 s to start again.

**Tested** on the Z80 harness (`tests/test_nexclash_cache.py`, with NextZXOS's `F_RENAME`, `F_MKDIR`, `F_STAT` and
opening a file to write over it answered as the API says; packed, `PackedCache` in `tests/test_nexclash_pack.py`: kept,
started again with the trainer in and out and a colour set the stub applies, each what `nxc.py` makes, and a byte
changed in its header, a region or M0 refused): a second start loads the first build with nothing written;
trainers on and off between starts with no build, each what `nxc.py` makes; a colour set, a toggle, another patch
under the same name, another dump of the game and another loader date each build once; each kind of damage refused;
two patches taking turns at `/tmp`; the cap; SPACE; a card without `/nxc`.

## The packed .nex

Since 26.12.03, ENTER with the clash fix on writes the packed `.nex` when the build can be packed (spec, "A packed
`.nex`"; `tools/nxc.py PATCH GAME --bare --packed` writes the same): each `BNK1` bank that no trainer the menu offers
changes, chosen or not, and that is not the entry bank, is left out of the file, and its stream, decrypted, lies in a bank above it, in a spare bank the
build does not list (since 26.12.04), or in M0, the bank after the most the game needs, whose stub (`pakstub.asm`, 806 bytes) decodes them at 28 MHz as the game starts and then
starts it as `.nexload` would. A bank a chosen set, language or toggle changes is left out too when its chunk is the only
one there, of any chosen set (the `SET3`'s since 26.12.04 on a bank it adds, and since 26.12.05 on the patch's own banks too), and the patch's `PKS1` for that set gives it: the chunk's stream, decrypted,
follows the bank's, and the stub decodes it into the two lowest banks from 8 up the build does not list (besides M0) and
writes its bytes where its bitmap says (`pk_head`, `pk_sets`; in the stub, `chunk`). Any other bank a set changes is
written whole as before. The file is still written in `.nex` order, and the build's CRC is still the bare `.nex`'s,
checked against `OUT1`'s: a bank left out goes into it by its term from the patch's optional `PAK1` block (a fixed step
for 16K, `pk_cols`), XOR its chunk's term from `PKS1`, or, without `PAK1`, by decoding it as before; with `PAK1` each
bank's stream written has its CRC-32 checked, and each chunk's always. `tools/nxc.py pak PATCH GAME -o OUT` adds `PAK1`
and the `PKS1` blocks to a patch; every build is the same, and run again on a patch that has them, it writes the same
bytes (all 145 published patches, 2026-11-30).

Since 26.12.04 a stream goes in the first region opened with room for it (`pk_open`), and the build's spare banks, from 8
below its highest that it does not list but M0 and the two lowest others, are regions before the banks of P
(`pk_spare`); a spare bank with streams is written in its own place (`pk_m0turn`). R-Type had 21 banks written whole,
each decoded by the command (3.3 s of its 13.5 s on the harness, the decode and their CRC): now none, and its packed
`.nex` is 843K, not 958K. Hysteria's is 319K, not 335K.

Also since 26.12.04 a chosen `SET3`'s chunks on the banks it adds are the stub's to apply, by the `SET3`'s own `PKS1`
(`nxc.py pak` writes it; all 34 published patches with a `SET3` carry it). Such a bank has no stream of its own, only
its chunk's (`pk_head` keeps the chunk when the bank is in the `SET3`'s map, `pk_bmap`, copied from the big part's
`B_MAP` by the cache's part; `pk_cand` takes the bank; `pk_take` puts its term at the end of the `PAK1` table, as `PAK1`
has none). The stub now decodes a bank's chunk before the bank, so a bank with no stream of its own whose chunk's stream
no region has room for holds that stream itself (the layout's `.open`; `.below` passes it over later); a bank so kept
is no smaller in the file, but the command copies its stream rather than decoding and checking the bank. The stub also
copies eight bytes at once for a byte of the bitmap with all bits set, and a bank with only a chunk gets its bytes and
the zeros between them in one pass (`chunkz`), not zeros first. A region's 8K buffer is no longer zeroed before its
streams are copied in, only its gaps (`pk_gap`). Of the 620 banks the 35 `SET3` options add, 391 are now the stub's, 47
of them holding their own stream. Chase H.Q.'s 128 are not: its builds leave no two banks for a chunk's pages. 3D Stock
Car Championship's Backgrounds has 23 of its 73 by the stub. The other 50 have chunk streams of 16,401 to 16,593 bytes,
more than a region holds, so the command still makes them. Knight Lore Enhanced is 187,648 bytes packed, from 662,784.
Room it took: the packed part 112 bytes (3,489, 7,884 of its page with its tables), the cache's part 11 (2,419 to 2,430
of 2,519), the stub 130 (806 bytes); nothing before the menu, in the overlay, the menu or the tape parts.

| JNext, ENTER to the game | 26.12.04 before this | now |
|---|---|---|
| Dynamite Dan Enhanced, first start | 11.1 s (531,712 bytes, not packed) | 5.4 s (171,264 packed) |
| Dynamite Dan Enhanced, started again | 2.4 s | 2.2 s |
| 3D Stock Car Championship, Backgrounds, first start | 35.5 s | 33.8 s |
| 3D Stock Car Championship, Backgrounds, started again | 16.1 s | 16.7 s |

Stock Car's first start, now: the menu's part to the build 2.7 s, writing the `.nex` 25.1 s (27.9 s before), `.nexload`
and the stub 5.7 s (4.9 s before, for the stub's 23 more banks; on the harness the stub takes 1.0 s, 1.6 s before its two
faster loops). Started again it loads the kept build, so it pays the stub and not the writing: 0.6 s more than before. On
the harness the build's own work after ENTER is 14.1 s, from 16.0 s: the CRC 5.0 s, the key stream 4.6 s, copying 0.9 s,
and decoding, zeroing and applying chunks, now mostly for the 50 banks the command still makes, 2.8 s (4.4 s before).

Since 26.12.05 the `SET3`'s chunks on the patch's own `BNK1` banks are the stub's too, as a `SET2`'s are: `nxc.py pak`
gives those banks in the `SET3`'s `PKS1` (all 34 published patches with a `SET3` carry it), and `pk_head` keeps a
`SET3`'s chunk on a bank of the base as any set's, a chunk on a bank the `SET3` adds still only the `SET3`'s; `pk_sets`
and `pk_take` then treat the entry as a `SET2`'s, its term XORed into the bank's `PAK1` term. The 26.12.04 command
marks such a chunk's bank whole in `pk_head`, before `PKS1` is read, so it writes what it wrote before from the wider
block. Of the 111 chunks the 35 published `SET3` options have on `BNK1` banks, 80 are now the stub's (28 of the rest are
on the entry bank). Space Harrier Enhanced colours 32 of the patch's own banks and adds one: packed, 285,952 bytes, from
597,248. Room it took: none; the packed part is 5 bytes smaller (3,499, 7,894 of its page with its tables).

Also since 26.12.05, with only one bank to spare for a chunk's pages (S1, `pk_s1`), the stub's third page is M0's second
when the shadow is not there: `pk_plan` keeps the third page itself in `pk_s2` (S2's first, or M0's second, which is
odd), and once `pk_sets` has taken a chunk for the stub (a record with bit 7) and the page is M0's, M0's second page gets
no room for streams (`pk_tail_end` 0). The stub is unchanged: it decodes a chunk at 0xA000 to 0xFFFF and runs from M0's
first page alone. Chase H.Q.'s builds list every bank to 109, M0 being 110, so 111 was the only bank left and no chunk
was the stub's: with `Speed` its packed `.nex` was 1,334,528 bytes with 68 of its banks written whole, and is now 548,096
with only the entry bank whole and 65 chunks by the stub. No other published build changes. Room it took: the packed
part 66 bytes (3,565, 7,960 of its page with its tables); nothing else.

| JNext, ENTER to the game, the `SET3` chosen | 26.12.04 | 26.12.05 |
|---|---|---|
| Space Harrier Enhanced, first start | 17.2 s (597,248 bytes) | 10.5 s (285,952) |
| Space Harrier Enhanced, started again | 3.0 s | 4.5 s |
| Chase H.Q. Speed, first start | 33.7 s (1,334,528 bytes) | 18.0 s (548,096) |
| Chase H.Q. Speed, started again | 15.9 s | 11.5 s |
| Dizzy (the Ultimate Cartoon Adventure) Enhanced, first start | 9.8 s | 7.3 s |
| All 34 published patches with a `SET3`, its heaviest option, first starts | 288.0 s | 255.1 s |
| The same, started again | 104.6 s | 102.4 s |

Every one of the 34 starts first as fast or faster (Atom Ant, Into the Eagle's Nest and Silkworm are unchanged: their
`SET3`'s only chunk on a `BNK1` bank is on the entry bank). Started again, the build the cache keeps pays the stub's work
each time: Space Harrier's stub now applies 30 more chunks, 1.5 s more, and Dizzy's 11 more, 0.3 s; the others are
within 0.1 s of before. That trade was chosen: Space Harrier Enhanced's repeat start goes from 3.0 s to 4.5 s for 6.7 s off
its first start, as a slow first start is what matters most.

The packed part (`pak_start`, 3,014 bytes, 7,646 of its page with its tables) is read at ENTER by the cache's part into
an 8K page `work_begin` takes beyond the build's own when there is one, and runs from it at 0x6000 (`pak_call`), as the
big part does from the menu's; with no page to spare, a 1MB Next for a game that needs bank 47, SPACE, the fix off, or a
build that cannot be packed, the bare `.nex` as before. Of the 141 published patches with their games to hand, 136 are packed with nothing
chosen. R-Type's builds need every bank to 111, so since 26.12.04 M0 is the lowest bank they do not list that comes
after the entry bank (11), written in its own place in `.nex` order (`pk_m0pick`, `pk_m0turn`). BraveStarr passes its
file handle on. Three (Atom Ant, Into the Eagle's Nest, Silkworm) have only their entry bank to leave out. Renegade
III's only bank to leave out, 12, is a trainer's, and a trainer's bank is written whole. Room it took: the overlay 9
bytes for `pak_call` and 34 for its hooks, with `check_result` and `scr_first` moved into the big part to make room;
tape parts 1 and 3 find their pages from `page_goal`; the page list one longer. Each bank made now also changed the
border, as a tape's loading stripes do, so a long build looked like loading (until the patching look, below). Room after it all: 94 bytes up to the menu,
71 in the overlay, 34 in tape part 3's slot, 1,403 for the menu's description, 13 in the menu code the cache's part
is read over.

**Tested** on the Z80 harness (`tests/test_nexclash_pack.py`, and every published patch): each file the command writes
on ENTER is what `nxc.py` writes, byte for byte, and each packed one, started as `.nexload` starts it
(`tests/nex_harness.py`), reaches the build's first instruction with every listed bank, the registers, the MMU and the
speed as the bare `.nex` leaves them. Every published patch with its game to hand, with `PAK1` and `PKS1` and without
them, with no choice, each set alone, each toggle alone, the first trainer and all together: 1,228 runs, 1,065 packed
(26.12.04, R-Type's among them), 174 of them with chunks the stub applies, all the same but Quazatron's `Centred view`, whose `OPR1` rule turns on
`Smooth scrolling` too (main's loader does the same). A `PAK1` or `PKS1` whose stream CRC or term is not the patch's is
refused. A chunk is written whole with no `PKS1`, with a second chunk on its bank, with a trainer's POKE there, and with
no two banks to spare (`test_chunks_the_stub_does_not_apply`).

**Times,** JNext 1.3.5 on its stock 26.11 card, through the Browser, from ENTER to the game's first instruction:

| | main (26.12.02) | packed, with PAK1 |
|---|---|---|
| Hysteria 1.1, ENTER 5 s after the menu | 32.1 s | 12.3 s |
| Hysteria 1.1, ENTER 1.4 s after the menu | 35.9 s | 13.3 s |
| Hysteria 1.1 Enhanced | 36.6 s | 16.4 s (23.1 s with its 32 coloured banks written whole) |
| R-Type 1.1 from its `.tap` (26.12.04), ENTER 0.8 s after the menu | 42.7 s | 33.5 s; started again, 18.9 s |

R-Type's 1,662,208-byte build is 957,696 bytes packed, M0 in bank 11.

Hysteria's 1,678,592-byte build is 335,104 bytes packed, 400,640 with Enhanced, whose 32 chunks on packed banks, 58,283
bytes of streams, the stub applies (761,088 when those banks were written whole). In the same JNext run as the 16.4 s,
plain Hysteria took 13.6 s: the 2.8 s between them is about 0.6 s reading the chunks' heads and `PKS1` before the file,
1.3 s writing their streams, and 1.2 s more for `.nexload` and the stub. On the harness the build's own CPU work after ENTER is 4.4 s with `PAK1`, 16.8 s without, 15.7 s on main.

## The patching look

Since 26.12.04, while a build runs, the game's loading screen (or the menu, without one) stays in the middle, the border
around it is black, and hardware sprites lie over the border, as the owner's mock-ups have it (`Loader patching look`,
`pac3.py`'s numbers). A ring runs from (16,16) to (304,240) in the sprites' 320x256, 1,024 long, clockwise from its top
left. On it are 64 dots, one every 16, 3x3 and red, orange, yellow, green, cyan, blue and magenta in turn, the last back
at the start, 7x7 and cream. Fogjaw, the studio's mascot, 32x16 in two sprites, lime with cream teeth, goes round it
eating them: his jaw open (as the logo), half shut and shut, the lower jaw coming up over the teeth and the fog trail
as it is, open, half, shut, half as he goes, so that every dot gets a bite; as drawn along the top, turned clockwise
down the right, mirrored along the bottom, turned the other way up the left, by the sprites' rotate and mirror flags.
Behind him `PaTcHiNg`, then `pAtChInG`, in the menu's font (ROM 3's, from the menu's page), lime and cream in turn,
rippling, each letter turning the corners with him. The border's colour no longer changes with each bank.

**His place is the build's progress**: the length of the file written so far against the length it will have, OUT1's,
less 16K for each bank a packed `.nex` leaves out (the packed part's count, `pk_count`), or the plain `.nex`'s or the
`.z80`'s with the clash fix off; and at each other call to NextZXOS (a 4K read, a seek) half again of the way to where
the next write will put him, so that he moves on in small steps and never goes back. The last dot is eaten when the file
is closed (`close_out`), and then the game starts. The same goes for the packed and the bare `.nex`, the `.nex` that
carries its menu, and the clash fix off (`original_with_trainers`, `tape_fix_off`, `plain_fix_off`); a start from the
build cache, which writes no file, goes round once at its end, 32 at a time about 1.3 ms apart (about 0.1 s; until 2026-12-01, 16 at a time 4 ms apart, 0.3 s). The `.z80` copied
as it is with the fix off and no trainer, which takes no pages, has none.

**Where it lives.** In a part of its own (`lk_*`, "the patching look" in `nexclash.asm`), read at the build's start
(`big_look`, from `work_begin`) into an 8K page taken after all the build's own, the last, and run from it at 0x6000
as the packed part is. With no page to spare it is not shown, the build is the same, and a loading picture has `Patching` and its dots on the last line instead. `after_os`, which every call
to NextZXOS passes through, calls it (`look_end`) while the build's pages are in; `finish` calls it at the end, on a
refusal and on the hand-off alike, and there it hides all 128 sprites, puts NextReg $15 back and gives its page back. It
changes only NextReg $15 (sprites on, over the border, bit 5 clear so that no clip window applies there, sprite 127 on
top), the border (black), the sprites' attributes and their patterns; not the palette (the default sprite palette's
index is its colour, RRRGGGBB, and see-through is what NextReg $4B says, $E3 by default, so magenta is $E7, lime $DC,
cream $FF), nor the clip window.

**What it costs**, against 26.12.04 before it (`sjasmplus` shows each): the resident part 5 bytes (`after_os`'s jump
on, `finish`'s call); before the menu 1 (a RET where the overlay starts with `look_end`); the overlay 22 (`look_end`)
and 7 (`work_begin`'s call of `big_look`), less the 7 of the border's colour; the menu's page 44 (`big_look`); the
packed part 15 (`pk_count`); the menu `.nex`'s part 17 (when its sets need the look's page, they take it, `lk_quit`, and
the look stops); the variables 2 (`look_page`, and the page list one longer); and the look's own part, 1,737 bytes of
the file (1,901 of its page with its variables). To pay for that: one routine for the eleven calls to `IDE_BANK`
(`ide_bank`; the resident part 1 byte more, 25 less before the menu, 6 in the overlay, 5 in tape part 3, 10 in the
menu's page, 5 in the menu `.nex`'s part); the output's check (`big_check`) moved into the cache's part, which then
keeps the build and marks it done (`c_done`: 21 less in the overlay, 37 in the menu's page, 45 more in the cache's
part); and `all_banks_available` going on into `check_screen` (7 and 1). Room after it all: 29 bytes before the menu
(13 before), 16 in tape part 3's slot (7), 1,041 for the menu's description (1,037), 45 in the menu code the cache's
part is read over (100), 419 in the packed part's page (434). The loader is 40,969 bytes, 1,788 more.

**Times,** JNext 1.3.5 on its stock 26.11 card, through the Browser, from ENTER (1.4 s after Hysteria's menu came up,
2.3 s after Cobra's) to the game's first instruction (`time_jnext.py`), before the look and with it:

| | before | with the look | of which |
|---|---|---|---|
| Hysteria 1.1, packed, 102 banks | 11.72 s | 11.86 s | 0.04 s from the menu's end to the file made (the page, the part, the patterns), 0.08 s while it is written (5.86 s, 5.94 s), 0.02 s after |
| Cobra, a small patch, 14 banks | 3.62 s | 3.68 s | 0.02 s, 0.04 s (1.96 s, 2.00 s) |
| Cobra again, from the build cache | 1.36 s | 1.44 s | the quick lap, about 0.08 s (`LK_WAIT`; 1.70 s with the 0.3 s lap before 2026-12-01) |

On the Z80 harness at 28 MHz, with no file I/O, the look's CPU time in Hysteria's build is 3.0M T-states (0.11 s), 2.2M
of them while the file is written, in 189 steps drawn. Seen in JNext and OverSpec (screenshots of the real thing);
not yet on a Next.

**Tested** on the Z80 harness, which now records ports $303B, $57 and $5B and the NextREGs (`tests/test_patching_look.py`):
every sprite at every step against a model of the mock-up (the dots passed hidden, Fogjaw's halves, flags and jaw, the
word behind him), the patterns made, his place never going back and reaching the end only once the file is closed, many
small steps, the file the same as `nxc.py` makes; packed, bare, with its menu, the clash fix off from a `.z80` with a
trainer and from a tape with and without one, a start from the cache (a lap in steps of 16), a refusal while it runs,
no page to spare, and a `.nex` with its menu whose sets take the look's page on a Next with no other. `clean()`, which most tests call, now also wants every sprite hidden and the NextREGs as they were.

## A picture pack beside the patch

Since 26.12.16 (the spec's "INF1", a picture pack beside the patch). A patch whose `INF1` names a pack
(`nxb=GAME_ID FITS CHOICE BANK:OFFSET`) has its toggle's line checked before the menu is drawn, and the pack's absolute
path written into the `.nex` after its CRC.

**The check** is a part of its own (`nb_*`, "a picture pack beside the patch: the menu's check" in `nexclash.asm`, 1,037
bytes, after the patching look's part in the file). `mp_main` reads it at its start into `MP_HELP` in the menu's page,
before `HLP1` is read there, and runs it on the 8K's stack with the key's page at 0x8000 for its buffers (`pre_call`), as
nothing is in that page until the menu waits; with no key's page (`PS_OFF`) the keys are skipped and the toggle is an
ordinary one. It reads `INF1`'s first 252 bytes (`TEXT_MAX`, as the menu's lines) into that page and takes `nxb=` only
in its shape: two words, each ended by one space (`nb_word`); `CHOICE`, 1 to 3 digits, then a space, the first toggle
the menu offers with that choice and of kind 3; `BANK:OFFSET`, the bank below 112 and the 256 bytes within it, to the
value's end. Otherwise there is no pack. The path is the patch's folder as `F_GETCWD` with A=$FF gives it for the patch's path as the
caller gave it, then the patch's name to its last dot, then `.nxb`; at most 255 characters. The patch's path is changed
before the menu (`build_game_b` writes `.z80` over its extension; a set of tapes writes the set's names over it), so
`menu_page`, called from `start_menu` before them, now takes the menu's page and copies the path to its end (`NB_KEPT`,
224 bytes below 0xC000); `menu` no longer takes the page. The pack is opened, `F_FSTAT`ed and its first 512 bytes read and
checked as `nxc.py nxb_check` does (the header's CRC-32 bit by bit, 508 bytes), `game_id` and `fits` against the
key's words as they are (`nb_same`); the codec is the game's to check. The result is in the menu's variables:
`mp_nb` 0 (no pack), 1 (it passed) or 2 (it did not), the toggle, the bank and offset, and the help; when it passed, the path
and zeros are at `NB_PATH`, the menu page's last 256 bytes, and the description must end below it. When it did not, the
toggle's line is recorded (`mp_nb_rec`) and `mp_kind_allowed` gives Z for it, so `md_value` shows `[N/A]` and `md_act`
does nothing; its help in the description is the reason. The menu `.nex`'s stub has no such hook: on SPACE its line is
offered as any toggle, with the reason as its help, and no path is written. `toggle_find`, `toggle_bit` and
`toggles_to_slots` moved from the part before the menu into the menu part, `toggles_to_slots` now called there after
`mp_chosen`, to make room for `menu_page`.

**The path** is written by the cache's part (`c_pack`), which is in at ENTER on every build with the fix on: after `c_keep`
in `c_done`, and before `c_write_idx` on a start from the cache. It opens `/tmp/NEXCLASH.NEX`, reads its header, and writes
the 256 bytes where `c_place` puts the key's `BANK:OFFSET` by that header; nothing if the header does not list the
bank. `c_place` counts the banks the header lists before the bank in `.nex` order; `c_offsets`, for the trainers' POKEs, now
uses it too (it had counted every bank before the eighth in `.nex` order as listed, which `order_bank` clobbering E hid).
A write that fails stops with `Cannot write to /tmp`, and the file is not kept as done.

**The cache** keeps the file with the path in it. `c_verify` (`c_nbat`, `c_zero`) and the menu's check of the cached
`.nex` (`ci_nbat`, `ci_nbz`, from the file's own header in its first 4K) both put those 256 bytes back to zeros before the
CRC, so a packed build's CRC, worked out by either, is the other's. A packed `.nex` writes the bank whole (`pk_nbank`, set
by the cache's part, marked with the entry bank's).

**Room it took:** the part before the menu 53 bytes back (it had 1, now 54, for the resident and it together in 6,684);
the menu part 199 more (5,708), the description's room 1,311 (from 1,582; the longest published description is 713); the
cache's part 2,727 of 2,932 (C_END moved with the menu part); the menu's cache check 1,908 with its variables 1,935 of
2,048; the packed part's tables 7,969 of 8,192.

**Tested** on the Z80 harness (`tests/test_nexclash_nxb.py`, on the made-up tape game and the packed test's made-up
game): ENTER with the toggle on writes the path, the file otherwise `nxc.py`'s; with it off, or another toggle or a
trainer on, no path; SPACE writes it whatever the toggle; `[N/A]`, its key doing nothing and the reason in the SPACE
`.nex`'s description, for a missing pack, another machine, another game or build, major version 2, a bad CRC, a wrong
length, a short file and a bad magic; a pack with another codec passing; `nxb=` out of its shape (two spaces, a field
missing or added, the bank 112, the 256 bytes over the bank's end, no such toggle, a choice of 4 digits or over 255,
something after the offset, a key ending on byte 253) taken as no pack, as `nxc.py` takes it, and in its shape (ending
on byte 252, leading zeros, words outside `nxc.py set`'s rules) taken; `nxc.py set` refusing the key out of its rules;
255 characters of path written and 256 refused; the cache keeping
the build with the path, by the menu's check and by ENTER's, and writing the path again when the patch is moved; a
packed build with the bank written whole, kept, its CRC worked out by either check and taken by the other; a patch
without the keys, and its SPACE `.nex`, byte for byte as the loader before (`4878336`) writes them; and that loader
offering the pack's toggle as any other and writing no path. Controls: neither check zeroing, the path not written on a
start from the cache, the toggle's key taken with the pack missing, the key's end not checked and an empty word taken,
each caught.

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

`test_install_nex.py` checks INSTALL against `setup_card.py`, and `test_install_jobs.py` UPDATE, REMOVE and the menu, on
a Z80 emulator with NextZXOS's calls answered as v2.09 answered them in JNext (`install_harness.py`), which, as NEXLOAD
does, loads the banks and leaves `INSTALL.NEX` open for it, its handle written where the header says. A key skips the
ident in each run but the one that plays it whole. Set `NXC_ZX0_DIR` to the folder with the `zx0` compressor, and `NXC_EVIDENCE` or
`build/inputs` for the games, and `build/v1` for patches made from them, none of which are in this repository; what is
missing is skipped with a message. Needs `sjasmplus` and the `z80` package.
