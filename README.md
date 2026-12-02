<p align="center">
  <img src="assets/readme/hero.svg" width="100%" alt=".nxc: colour-clash-free Spectrum games for the ZX Spectrum Next, from your own copy of the game. Your game plus the patch, which holds no game, becomes the game with its clash fixed, on your Next.">
</p>

<p align="center">
  <a href="patches/"><b>The patches</b></a>
  &nbsp;·&nbsp; <a href="#one-time-card-setup">Set up your card</a>
  &nbsp;·&nbsp; <a href="#play-a-game">Play a game</a>
  &nbsp;·&nbsp; <a href="#part-2-make-a-patch">Make a patch</a>
  &nbsp;·&nbsp; <a href="spec/NXC-FORMAT.md">The format</a>
</p>

<p align="center">
  <img src="assets/readme/showcase.png" width="100%" alt="Three Weeks in Paradise three ways. The original: Wally turns the red and yellow of the tree he walks past. With its .nxc: he is a Next sprite and keeps his own colours. With its Enhanced colours: he is in fuller colour.">
  <br><sub>Three Weeks in Paradise (Mikro-Gen, 1986). Its Enhanced colours come from an older Spec256 conversion.</sub>
</p>

[NexClash](https://github.com/bleughb/nexclash), by Dean Woodyatt (Bleugh.biz), rebuilds Spectrum games so that
their moving figures are Next hardware sprites, which keep their own colours. Its builds contain the game, so they
can't be shared. A `.nxc` patch holds only what the build adds. You put it beside your own copy of the game, and the
Next rebuilds the game with the clash fixed, plus any cheats or colour sets the patch offers.

The format and tools are by Jon Attree. Built with NexClash by Dean Woodyatt (Bleugh.biz,
[bleughb/nexclash](https://github.com/bleughb/nexclash), GPL-3.0-or-later).

> **Status: early.** Everything has been tested in the JNext emulator. On real hardware, Jon has played 94 of the 136
> patches on a Kickstarter 3 Spectrum Next with System/Next 26.11a (each patch's `.nfo` says so), and the loader has
> also run on his NextNano (a Tang Nano 20K FPGA build of the Next) with NextZXOS v2.09. INSTALL.NEX's UPDATE and
> REMOVE have run only in JNext so far. The format may still change.

# Part 1: Play a patch on your Next

## What you need

- A ZX Spectrum Next, or a compatible machine, running **NextZXOS 2.09 or later**. Older versions are untested.
- Its SD card, in a PC (Windows, macOS or Linux).
- This repository: `git clone https://github.com/jattree/nxc.git`, or download it as a zip.
- Your own copy of each game you want to play, as the exact dump its patch asks for, under any name.

## One-time card setup

**The easiest way: copy the release folder to your card and open INSTALL.NEX.** The release folder, `nxc-install`,
holds `INSTALL.NEX`, `README-INSTALL.txt`, the `nxc` folder with every published patch (no game files) and, in
`nxc/_games`, the launcher's games index and gameplay clips (`SHOW.IDX`, and a file for each game in `SHOW/`: rendered
pictures only, [spec/SHOW-FORMAT.md](spec/SHOW-FORMAT.md)), and two lists,
`RELEASE.TXT` (this release's files) and `KNOWN.TXT` (those of earlier releases). What does not change from one
release to the next is inside `INSTALL.NEX` itself: the three files it installs (the loader, its hand-off and the
launcher), the `nxc` folder's `README.txt`, and the Fogjaw ident it plays. Build the folder, and a zip of it, from this repository with
`python3 tools/make_release.py OUT_DIR`. Then:

1. Copy the whole `nxc-install` folder to the top of the card.
2. On the Next, open the Browser, go into `nxc-install` and choose `INSTALL.NEX`. After the Fogjaw ident (any key skips
   it), it shows what the card has and what the folder offers, and four choices; I shows who made what.
3. **1 INSTALL** checks the card first, and if anything is wrong it changes nothing and says what to do. Then it does
   what the computer script below does, showing each step and its result: it copies the loader `dot/NXCLOAD`
   (deleting `dot/NEXCLASH`, its name until 26.12.03),
   `nextzxos/NXCHAND.BAS` and the launcher `dot/NXC` from inside itself to the card, keeps `browser.cfg` as
   `browser.cfg.bak-pre-nxc` the first time, adds the NXC line to `browser.cfg` (writing a new file and then swapping it
   in, so the file is never left half written), puts **NXC Games** in the NextZXOS main menu, after Browser (in
   `nextzxos/enMenus.cfg`, below), and makes the `nxc` and `tmp` folders. A file it writes over keeps its attributes: a read-only one is made writable for the copy,
   then read-only again. It then offers to copy the patch folders to `nxc/` on the card. Press Y: a file already there
   and the same is skipped, and your game files are left alone. A bar shows how far it has got and the time left.
4. Put your own copy of each game beside its `.nxc`, as below. Then choose **NXC Games** in the main menu: it lists
   the games whose files are there, with each one's loading screen, and starts the one you choose as the Browser
   would. In it, 0 steps through the views (ready, all, favourites, played lately), F makes a game a favourite, I
   shows the patch's detail card (what it changes, its options and cheats, how it was tested, its changes and
   credits), C shows who made what, and U asks the updates site whether there is a newer release (also `.nxc info`
   and `.nxc check`, typed in NextBASIC).

**With a joystick or a pad.** Everything in NXC Games and INSTALL.NEX can be done from a Kempston joystick, or a Mega
Drive pad in Kempston mode, with its directions and FIRE alone. In the list up and down move, left and right page, and
FIRE plays the game as you let it go. Hold FIRE for half a second, or press START, for the actions box. Its lines are
Info card, Fav, View, Jump to (a letter: left and right step through them, held to repeat), Credits, Check updates (or
Update now, when one is ready), Main menu and Close. Up and down choose a line, left and right change its value, FIRE
does it. A Mega Drive pad's A opens the detail card and its C goes back. On the detail card FIRE or C goes back and A
shows the credits. In INSTALL.NEX up and down move a bar over the menu's jobs and its info, and over a question's Yes
and No; FIRE chooses, A shows the info page, C answers No. The bar starts on UPDATE when nxc is on the card, else on
INSTALL. A question that adds something starts on Yes; one that takes something away starts on No. Any button does
what any key does. The key hints name the pad's buttons (in lime caps) beside the keyboard's keys where both fit, and
otherwise those of whichever you used last. A button held down from before, or stuck, never counts until it is let
go, and a port that reads as no joystick does nothing. When the pad chose the game, the loader's patch menu opens
ready for the pad too. Leaving the patch menu (BACK, C or BREAK) of a game started from NXC Games brings you back to
NXC Games on that game. Plug the pad into joystick port 1. Whatever joystick mode the Next's configuration sets for
it, NXC Games and INSTALL.NEX put it in Mega Drive mode while they are on screen, so that A and START arrive, and
put it back as it was before a game or NextZXOS starts.

**The main menu's item.** INSTALL adds one line to menu 0 of `nextzxos/enMenus.cfg`, right after Browser, and keeps
the file as `enMenus.cfg.bak-pre-nxc` the first time; a card with no `enMenus.cfg`, or one without a main menu, gets
the main menu from the card's own `enMenus-example.cfg`. Your other items stay as they are. A main menu that already
has ten items, the most NextZXOS takes, is left alone, and INSTALL says so: the Browser still opens every `.nxc`.
REMOVE takes the line out again and leaves `enMenus.cfg` byte for byte as it was before INSTALL, or gone again if
there was none.

**A new release:** copy its folder to the card and choose **2 UPDATE**. It adds the new patches, replaces the changed
ones, and deletes the ones the release no longer has (a game's level patches made into one, a patch renamed), then
says how many games are new, updated and removed, and whether the loader and the launcher were updated; the launcher
marks the new and updated games. **3 REMOVE** asks once more whether to take nxc off the card (N or ENTER goes back
to the menu), then takes nxc off the card: the loader, its hand-off, the launcher, the NXC
line (every other line of `browser.cfg` as it was), the main menu's item and the launcher's favourites and recently
played (`nxc/_games/FAVS.TXT` and `RECENT.TXT`, which UPDATE leaves), and, if you say so, the patch files too. Neither ever changes or
deletes a file of yours: each job keeps a list of the files nxc put on the card, `nxc/INSTALLED.TXT`, and a file it
did not put there (or that you have changed) is left alone, as is a folder until it is empty. A card set up before
there was that list is handled the same way: its files are recognised by name, size and CRC from the release's lists.
Any key or button at the end restarts the Next.

Running a job again changes nothing that is already right. **A NextZXOS update can replace `browser.cfg`** (System/Next
26.11a did), and `.nxc` files then stop launching from the Browser: open `INSTALL.NEX` again and it puts the line back.

**On a computer.** With [Python 3](https://www.python.org/) installed, run this from the repository's folder, giving
the card's top folder:

```sh
py tools\setup_card.py E:\                    # Windows
python3 tools/setup_card.py /Volumes/NEXT      # macOS
python3 tools/setup_card.py /media/you/NEXT    # Linux
```

Add `--dry-run` first to see what it would do. It checks the card is a NextZXOS card, copies three files, keeps a copy
of `browser.cfg` as `browser.cfg.bak-pre-nxc`, adds one line to `browser.cfg` and the main menu's item to
`enMenus.cfg`, makes the `nxc` folder, and keeps the same list of what it put there as `INSTALL.NEX` does. Run it again any time, for example after updating this
repository: it changes only what is out of date. `--release DIR` takes the files from a release folder instead of this
repository (the loader, its hand-off and the launcher from the `INSTALL.NEX` in it, or from the folder itself if it
is an older release that holds them), and `--patches` copies its patch folders too; `--update` and `--remove` (with `--delete-patches`) do what
UPDATE and REMOVE do, with the same results, byte for byte.

**By hand.** Copy what is in [`sdcard/`](sdcard/) to the top of the card: `dot/NEXCLASH` (as `dot/NXCLOAD`, the
loader's installed name since 26.12.03; delete an old `dot/NEXCLASH`), `dot/NXC`,
`nextzxos/NXCHAND.BAS` and the `nxc` folder. Then add this line to `nextzxos/browser.cfg`, just before the first line that starts `Z80,SNA`:

```
NXC:clear 65367:load "<7F>snapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "<7F>nxchand.bas":.nxcload "|":cd "c:/tmp":goto 0
```

Each `<7F>` is one byte, 0x7F, not four characters, and the file uses Windows (CRLF) line endings. The simplest way to
get both right is to copy the first `Z80,SNA` line, which already has those bytes, and edit the copy. Keep a copy of
the original file first. For the main menu's item, copy `nextzxos/enMenus-example.cfg` to `nextzxos/enMenus.cfg` if
there is none, and add this line after `B_rowser:i10` in its first menu (`=0`):

```
NX_C Games:b.nxc:if %g then clear 65367:load "c:/nextzxos/snapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "c:/nextzxos/nxchand.bas":merge "c:/tmp/nxcgame.bas":cd d$:.$ nxcload p$:cd "c:/tmp":goto 0
```

## Play a game

1. Copy the game's folder from [`patches/`](patches/) into `nxc/` on the card, for example
   `nxc/Jet Pac (1983)(Ultimate Play The Game)(16K)/`. `INSTALL.NEX` copies them all if you press Y.
2. Put your copy of the game in that folder, beside the `.nxc`. Its `.nfo` gives the MD5 it needs. Any name will do:
   the loader looks for the name in the `.nfo` first, then for any file in the folder of the right length, and takes it
   only if it is that exact dump.
3. On the Next, open the Browser, go to the folder and choose the `.nxc`.

The patch's menu comes up: its cheats under `TRAINER`, and under `OPTIONS` the clash fix and any colour sets. Press a
line's number to turn it on or off. Press ENTER. `Patching...` flashes while the game is rebuilt, which can take a few
seconds. Then the game's title screen shows, if it has one, and the game starts. BREAK cancels.

With the clash fix turned off, ENTER plays your own game as it is, with any cheats chosen.

## If it refuses

The loader stops with a message.

<details>
<summary><b>What each message means</b></summary>

| Message | What to do |
|---|---|
| `Game not beside the patch` | Put your game file in the same folder as the `.nxc`. |
| `Wrong game file for this patch` | Your file is a different dump. Check its MD5 against the `.nfo`. If a file has the name the `.nfo` gives but is another dump, remove it: the loader tries that name first. |
| `Needs this game file:` and a name | The dump the patch wants, by the name the `.nfo` gives. Your copy can have any name, but must be that dump, in the patch's folder. |
| `Game file is damaged` | Copy the game to the card again. |
| `Patch damaged: get it again` or `Not a .nxc file` | Copy the `.nxc` again. |
| `Patch needs a newer .NEXCLASH`, from a loader of 2026-11-30 on `Needs a .NEXCLASH after 26.11.30`, or from 2026-12-03 on `Needs a .nxcload after 26.12.03` (the date of the one on the card) | Update this repository and run the card setup again. The date at the end of the patch menu's blue bar is the loader's. |
| `.nxcload cut or mixed: recopy it` (before 2026-12-03, `NEXCLASH cut or mixed: recopy it`) | Run the card setup again. |
| `Needs NEXT/enNextZX.rom: no font` | The card is missing `machines/next/enNextZX.rom`. Use a standard NextZXOS card. |
| `Cannot write to /tmp` | The card needs a `tmp` folder at its top, and room for the game. |
| `Needs more RAM: turn fix off` | The rebuilt game needs more memory than this Next has. With the clash fix off, the original game still plays. |
| `Needs 72K free RAM` and the like | Not enough memory is free for the rebuild. Restart the Next and try again. |
| `No menu .nex: press ENTER` | SPACE, which saves a `.nex` with the menu in it, can't be used for this game. Press ENTER. |

</details>

If the Browser doesn't start the loader when you choose a `.nxc`, the `browser.cfg` line is missing, as after a
NextZXOS update: open `INSTALL.NEX` again, or run the card setup again another way.

## Or make a .nex on a PC

You can also build the game as a `.nex` file on a PC, with only Python 3, and run it on any Next or in an emulator:

```sh
python3 tools/nxc.py PATCH.nxc YOUR_GAME.z80 -o Game.nex
```

Leave out `YOUR_GAME.z80` and the tool finds the game beside the patch, as the loader does, under any name, by its MD5.

The `.nex` carries the patch's menu, so you choose cheats and colours when it starts. `--bare` builds one without the
menu, with your choices fixed. [docs/BUILDING-A-NEX.md](docs/BUILDING-A-NEX.md) has every step. A `.nex` contains the
game, so it is for your own use: share the `.nxc`, never the `.nex`.

## The patches

[`patches/`](patches/) holds the 149 patches made so far, for 145 games, one folder per game, each played through the real loader in
JNext. Each has a `.nfo` naming the exact game file it needs, what it changes, its cheats, its credits and how it
was tested. None of them carries game code.

# Part 2: Make a patch

`tools/nxc.py` packages a finished NexClash build as a `.nxc`, adds cheats, colour sets, languages, help text and
credits to it, and applies it. [The format](spec/NXC-FORMAT.md) says exactly what a patch holds; the loader in
[`firmware/`](firmware/README.md) and the tool must match it byte for byte.

A `.nxc` holds what the build adds, with the game's own banks left out, and only the player's own copy of the game
unlocks it. What it adds includes sprite data derived from the game's graphics, held encrypted, and some of it is
readable to anyone: names, credits, cheats. Anyone who owns the game can read a patch, or forge one. This is not
cryptographic strength: a patch is code from whoever made it. With the patch and the right game file, you get back
exactly the `.nex` that was built, byte for byte; `make` proves that before it writes anything.

Each patch records how it was proven in its `INF1` fields, shown in its `.nfo`: replays of recorded play checked
against the original game, emulator runs, coverage, and hardware runs where there are any. Credits go in the
patch too: `patch_by` and `colours_by` on the menu, and the full `credit` (NexClash and Dean Woodyatt always) in the
`.nfo`.

| | |
|---|---|
| PC tool | Tested |
| Next loader | Tested on a Z80 emulator and in JNext on NextZXOS v2.09; run on a NextNano with NextZXOS v2.09 and a Kickstarter 3 Next with System/Next 26.11a |
| A `.nex` with its menu | Tested on a Z80 emulator and in JNext 1.1.104 |
| Official Next board | Kickstarter 3 Next, System/Next 26.11a: 94 of the 136 patches played |
| Review by Dean Woodyatt | Testing, from 2026-11-04 |

## Making a patch

You need a finished `.nex`, usually from [NexClash](https://github.com/bleughb/nexclash), and the exact
game file it was built from. This tool packages a build: it doesn't make one, so sprites, a foreground or
a loading screen shown by the build's own start-up code all belong in the build, and carry over as they are.

**1. Package it,** which also proves it rebuilds your `.nex` exactly:

```sh
python tools/nxc.py make Game.nex Game.z80 -o Game.nxc --title "Game" --zxdb 0000123 \
    --publisher "Ocean, 1986" --patch-by "Your Name" --patch-version 1.0 --rom 1 \
    --proof "replay=IDENTICAL on 2 recordings" --proof replay_when=2026-11-03 --proof hardware=none
```

**2. Add cheats,** from a `.pok`, which you can write by hand as it's plain text. `--only` picks which:

```sh
python tools/nxc.py import-pok Game.nxc Game.pok Game.z80 -o Game2.nxc --only "Infinite Lives,Immunity"
```

On a 128K game, a `.pok` line at 0xC000 or above with bank 8 doesn't say which bank the game has paged
there when it reads the byte, and the snapshot only knows the one paged when it was saved. Such a line is
refused until you say which with `--top-bank N`, having watched the game run (or put the bank in the `.pok`).

**3. Add colours or languages** when you package it. Colours follow the [colour standard](docs/COLOUR-STANDARD.md). Each is the same build with that one change applied,
and they can be combined if they don't touch the same bytes:

```sh
python tools/nxc.py make Game.nex Game.z80 -o Game.nxc --title "Game" \
    --colours "Arcade=Game_painted.nex" --colours-by "Their Name" \
    --language "Espanol=Game_es.nex" --language-code "Espanol=es" --game-language en --text-by "Their Name"
```

**4. Check it,** on a PC, then in an emulator or on a Next. Try every cheat in play: a POKE that applies
cleanly can still do nothing, or the wrong thing, in a patched build.

```sh
python tools/nxc.py Game.nxc Game.z80 -o Check.nex --bare --trainer 1 --colours Arcade
```

**5. Share the patch only if it's yours to share.** It holds no copy of the game's code or levels, but a
sprite build's graphics are made from the game's, held encrypted, and a screen or art you add may not be in the
player's file at all. Get the agreement of whoever made the build.

<details>
<summary><b>The details</b></summary>

The game can be `.z80` or `.sna`. It rebuilds the `.nex` from what it wrote before keeping anything, and refuses one it can't package: a `.nex` above `V1.2`, a screen of a later version, anything past the banks, or too much changed from the game for a loader to hold in `SIT1`. A colour or language set has no such limit, and is always a choice on the menu: the plain build stays the default. `--proof-file` takes the proof fields as lines of `KEY=VALUE`, and the [format](spec/NXC-FORMAT.md) lists them. `--colours NAME=NEX` and `--language NAME=NEX` add sets, each from the same build with it applied, and `--colours-by` credits a colour set.

**Memory.** A loader on a 1MB Next refuses a build that needs more, from the highest bank the `.nex` lists. If your build uses higher banks at run time than it loads, as with Layer 2 buffers, say so with `--highest-bank N`.

**From a tape.** A patch can take the game's banks from its original `.tap` or `.tzx` instead of a snapshot, if the tape holds the
game plainly: give `make` the tape, and with `--start` the `.z80` the build was made from, taken from that tape in an emulator.
What the tape does not hold of that start, such as the screen and variables, the patch carries, encrypted; more than 8,192 bytes
of it is refused, as the sign of a packed or protected tape. `--tape-bank N` names banks of the build that hold a multiload's
blocks. [docs/TAP1-NOTES.md](docs/TAP1-NOTES.md) has the steps.

```sh
python tools/nxc.py make Game.nex "Game (1989)(Ocean).tap" --start Game_start.z80 -o Game.nxc --title "Game"
python tools/nxc.py add-target Game.nxc "Game (1989)(Ocean).tap" "Game (1989)(Ocean).tzx" -o Game2.nxc
```

</details>

## Adding to a patch

```sh
python tools/nxc.py import-pok Game.nxc Game.pok Game.z80 -o Out.nxc --publisher "Ocean, 1986"
python tools/nxc.py credit Game.nxc Game.z80 -o Out.nxc --patch-by "Your Name" --colours-by "Their Name"
python tools/nxc.py version Game.nxc Game.z80 1.1 -o Out.nxc
python tools/nxc.py help Game.nxc Game.z80 -o Out.nxc --line "trainer_1=Lives stay at three." --line "fix=The sprite build."
python tools/nxc.py set Game.nxc Game.z80 notes "No outlines on the figures: my choice for this game." -o Out.nxc
python tools/nxc.py pak Out.nxc Game.z80 -o Out2.nxc
python tools/make_nfo.py Out2.nxc
```

`set` sets any one field of `INF1` or `PRF1`, keeping the patch's key, and refuses one it doesn't know or a value that
breaks a limit: `colours_on` (for a patch whose default is the richer look and whose one colour set is the plainer: the
colours line's name, then reading ON with no set chosen; keep `colours_label` the set's own name for older loaders), `notes`, `enhanced` (what the colour set looks like; `enhanced_N` for set N of several), `changes`
(`1.1: what changed | 1.2: ...`), `tested` (who played it, where, when), `credit`, the menu's names, and `PRF1`'s proofs,
`pace` among them (`ORIGINAL`, `SLOWDOWN REMOVED` or `TURBO`, with `pace_measured` such as `the first room: +0.15%`).
`''` removes a field. None of them changes what the patch builds. `make_nfo.py` writes the `.nfo` from the patch alone.

`pak` adds `PAK1`, and a `PKS1` for each colour set, language or toggle (and, since 26.12.04, for an option with banks of
its own, such as Enhanced colours, for those banks, and since 26.12.05 for its changes to the patch's own banks too), which let the loader (from 26.12.03) write a
packed `.nex` that unpacks itself, with the chosen options applied by it too, so a game starts sooner the first time;
without them the loader writes more of the `.nex` whole, as before. Run it on every patch you publish, as the last step
once its banks and sets are final (after `make`, and after anything else that makes the banks or sets again). It is safe
to run again: it drops any `PAK1` and `PKS1` the patch has and works them out afresh, so a patch that already has them
comes out byte for byte the same, and running it over a whole folder of patches changes only those without them. A tape set needs its other
tapes with `--also`, as for the other commands. It changes no build.

`version` sets the patch's own version, up to 8 characters such as `1.1`, which the menu shows as `v1.1` at the right
of its `Patch:` row; give it a new one each time you change a published patch. `''` removes it.

`help` sets the menu's help line for each option (`fix`, `colours`, `language`, `trainer_N`, `toggle_N`), up to two rows
of 32 characters, wrapped at a space.

A POKE that lands on a byte the patch changes is refused. Passing that check doesn't prove a cheat
works in the patched build, so try it.

To accept another dump, which must rebuild the same banks or is refused:

```sh
python tools/nxc.py add-dump Game.nxc Game.z80 Other.z80 -o Out.nxc
```

A `.nex` with a loading screen is packaged too, in `V1.0` to `V1.2` screen types. Such a screen may be art
the player's file doesn't hold, and the patch then holds it, encrypted.

## Backgrounds

There are two ways, neither run on a real machine:

- **Behind any game, with no patch:** [`.bgshow`](backgrounds/README.md), which makes the game's black see-through. Good on plain black backgrounds, poor on dithered scenery. It doesn't remove clash.
- **In a patch:** a build with its own background in its banks and start-up code is packaged by `make` as it is. A menu choice of backgrounds is reserved in the format as `L2B1`, and isn't built yet.

## Requirements

- **To apply, list, add a dump or target, import cheats, credit, or set help:** Python 3 and nothing else. The tool
  reads `.z80`, `.sna`, `.tap` and `.tzx` itself, and carries its own ZX0 decoder and the menu stub
  (`firmware/nxcstub.bin`).
- **To make a patch,** and to add a tape release that needs a table of its own: [ZX0](https://github.com/einar-saukas/ZX0)'s
  `zx0` compressor, version 2: set `NXC_ZX0_DIR` to its folder. The builds themselves come from
  [NexClash](https://github.com/bleughb/nexclash), but the tool needs no NexClash checkout.
- **To build the loader, the stub or INSTALL.NEX:** [sjasmplus](https://github.com/z00m128/sjasmplus):
  `sjasmplus --nologo --raw=NEXCLASH firmware/nexclash.asm`, and in `firmware/`,
  `sjasmplus --nologo --raw=nxcstub.bin nxcstub.asm` and `sjasmplus --nologo install.asm`. Tests check that the stub
  and `firmware/INSTALL.NEX` in the repository are their sources. `tools/make_release.py` needs only Python 3 (and
  git, for `KNOWN.TXT`). Making `INSTALL.NEX`'s pictures again needs Pillow, and the ident numpy and ffmpeg.
- **To run the tests:** also the Python `z80` package (`pip install z80`); tests needing what is missing skip.

## Tests

```sh
python -m unittest discover -s tests
```

Tests that need real games or builds skip without them. Set `NXC_EVIDENCE` and `NXC_REFERENCE` to your
own folders of those files. None are included. `tests/vectors/` is made only from synthetic bytes, for
checking another implementation.

## Documents

- [docs/BUILDING-A-NEX.md](docs/BUILDING-A-NEX.md): building a .nex from a patch on a PC, step by step
- [spec/NXC-FORMAT.md](spec/NXC-FORMAT.md): the format
- [spec/SHOW-FORMAT.md](spec/SHOW-FORMAT.md): the launcher's gameplay clips and clash wipes: the pack every release
  carries, how `tools/show_batch.py` makes them from our recordings for the whole catalogue (`show/COVERAGE.md` says
  which game has what) and `tools/show_pack.py` packs them
- [docs/COLOUR-STANDARD.md](docs/COLOUR-STANDARD.md): how colours are chosen: the Next's standard 256-colour palette, and how many colours a figure can use
- [firmware/README.md](firmware/README.md): the loader and its setup
- [tools/setup_card.py](tools/setup_card.py): the card setup, its update and its removal, from a computer
- [tools/make_release.py](tools/make_release.py): the release folder and zip, with `INSTALL.NEX`, the card setup on the Next,
  and its lists of files
- [tools/install_art.py](tools/install_art.py) and [tools/fogjaw_ident/](tools/fogjaw_ident/): `INSTALL.NEX`'s pictures
  and font, and the Fogjaw ident it plays (firmware/README.md, "INSTALL.NEX" and "The Fogjaw ident")
- [backgrounds/README.md](backgrounds/README.md): a picture behind any game, an experiment that has only run in JNext
- [docs/TAP1-NOTES.md](docs/TAP1-NOTES.md): tape targets, how to make one, and what was tested
- [docs/MENU-NOTES.md](docs/MENU-NOTES.md): the menu round: the new menu, a `.nex` that carries it, and what was tested
- [tools/mods/README.md](tools/mods/README.md): a mod by other people as options on a patch: R-Type 1.2's Music, AY sound
  effects and Kempston mouse, from Goodboy & Tiboh's R-Type GT mod

## Credits and licence

The sprite method, and the engines that patches package, are Dean Woodyatt's NexClash, under
GPL-3.0-or-later.

This project is under GPL-3.0-or-later: see [LICENSE](LICENSE). The loader's decompressor is derived
from Einar Saukas and Urusergi's ZX0, under BSD-3-Clause; the tool's snapshot reader follows NexClash's:
see [THIRD-PARTY-NOTICES](THIRD-PARTY-NOTICES).
