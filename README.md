<p align="center">
  <img src="assets/readme/hero.svg" width="100%" alt=".nxc: colour-clash-free Spectrum games for the ZX Spectrum Next, from your own copy of the game. Your game plus the patch, which holds no game, becomes the game with its clash fixed, on your Next.">
</p>

<p align="center">
  <a href="https://github.com/jattree/nxc/releases/latest/download/nxc-install.zip"><b>Download the installer</b></a>
  &nbsp;·&nbsp; <a href="#install">Install</a>
  &nbsp;·&nbsp; <a href="#play">Play</a>
  &nbsp;·&nbsp; <a href="#updates">Updates</a>
  &nbsp;·&nbsp; <a href="patches/">The patches</a>
  &nbsp;·&nbsp; <a href="docs/MAKING-A-PATCH.md">Make a patch</a>
</p>

<p align="center">
  <img src="assets/readme/showcase.png" width="100%" alt="Three Weeks in Paradise three ways. The original: Wally turns the red and yellow of the tree he walks past. With its .nxc: he is a Next sprite and keeps his own colours. With its Enhanced colours: he is in fuller colour.">
  <br><sub>Three Weeks in Paradise (Mikro-Gen, 1986). Its Enhanced colours come from an older Spec256 conversion.</sub>
</p>

Play Spectrum games on your ZX Spectrum Next without colour clash. A `.nxc` patch turns your own copy of a game into
one whose moving figures are Next sprites in their own colours. Many patches also offer Enhanced colours and cheats,
chosen from a menu before the game starts, and the original game is always one switch away.

There are 150 patches so far, for 146 games. No game files are included: you need your own copy of each game.

## Download

**[nxc-install.zip](https://github.com/jattree/nxc/releases/latest/download/nxc-install.zip)**, from the
[latest release](https://github.com/jattree/nxc/releases/latest), holds `INSTALL.NEX`, which sets up your Next's SD
card, and every patch. Each release's notes say what is new in it.

## What you need

- A ZX Spectrum Next, or a compatible machine, with NextZXOS 2.09 or later, and a way to copy files to its SD card.
- Your own copy of each game you want to play. Each patch's `.nfo` names the exact file it needs, with its MD5. Your
  copy can have any name, but it must be that file.
- For updates over Wi-Fi, the Next's Wi-Fi connected to your network. Without it, updates come in the zip.

## Install

1. Unzip `nxc-install.zip` and copy the `nxc-install` folder to the top of the SD card.
2. On the Next, open the Browser, go into `nxc-install` and choose `INSTALL.NEX`.
3. Choose **1 INSTALL**. When it offers to copy the patches to the card, press **Y**.
4. Put your own copy of each game in the `nxc` folder at the top of the SD card, beside its patch, for example in
   `nxc/Jet Pac (1983)(Ultimate Play The Game)(16K)/`. On the Next that is `C:/nxc` (C: is the SD card); on a PC it
   is on the card's own drive, not the PC's C: drive. It is not the `nxc` folder inside `nxc-install`: INSTALL copies
   only its own files, so a game left in `nxc-install` stays there and NXC Games does not see it.
5. Choose **NXC Games** in the NextZXOS main menu.

INSTALL checks the card before it changes anything, and if something is wrong it says what to do and changes nothing.
It never changes or deletes your own files: it keeps a list of the files it puts on the card, and the first time it
keeps a copy of the two NextZXOS files it edits, `browser.cfg` and `enMenus.cfg`.

`INSTALL.NEX` has two more jobs. **2 UPDATE** brings a card set up from an older release up to date: new patches
added, changed ones replaced, the ones a release no longer has removed, and the loader and the launcher updated.
**3 REMOVE** takes nxc off the card and puts the NextZXOS files back as they were; it asks before it deletes the
patches. A Kempston joystick or a Mega Drive pad works it too. [firmware/README.md](firmware/README.md) says exactly what
each job does.

If `.nxc` files stop opening after a NextZXOS update (an update can replace `browser.cfg`), open `INSTALL.NEX` again
and choose INSTALL or UPDATE: it puts the line back.

## Play

**NXC Games** lists the games whose files are on the card, with each one's loading screen. Rest on a game for a
second and clips of it playing come up.

| Key | |
|---|---|
| ENTER | play the game |
| 0 | the next view: ready to play, all of them (with what a missing one needs), favourites, played lately |
| F | make the game a favourite, or not |
| I | the patch's detail card: what it changes, its options and cheats, how it was tested |
| C | who made what |
| U | check for an update, or install one |

With a Kempston joystick, or a Mega Drive pad in joystick port 1, up and down move, left and right turn the page, and
FIRE plays. Hold FIRE, or press START, for a box with the other actions. A pad's A opens the detail card and its C goes
back.

Starting a game opens its patch's menu: cheats under `TRAINER`, and the clash fix and any colour options under
`OPTIONS`. Press a line's number to turn it on or off, then ENTER. The first time you start a game with those choices,
the Next builds it while `Patching...` flashes, which can take a few seconds; the next time it loads at once. With the
clash fix off you play the original game, with any cheats you chose. Leaving the menu (BACK, C or BREAK) takes you
back to NXC Games.

You can also open any `.nxc` from the Browser.

## Updates

NXC Games looks for a new release once a day, over the Next's Wi-Fi. When there is one it says `Update ready` and
what it brings: press U, and it fetches the files that changed, checks them and installs them. Releases are signed,
and the Next installs only a genuine one. `.nxc update`, typed in NextBASIC, does the same.

Without Wi-Fi, or if your card was set up from a release before v2026.12.03, which brought updates over Wi-Fi,
download the new `nxc-install.zip`, copy its `nxc-install` folder to the card, open its `INSTALL.NEX` and choose
**2 UPDATE**.

## If a game won't start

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
| `Patch needs a newer .NEXCLASH`, from a loader of 2026-11-30 on `Needs a .NEXCLASH after 26.11.30`, or from 2026-12-03 on `Needs a .nxcload after 26.12.03` (the date of the one on the card) | Update nxc: U in NXC Games, or the latest `nxc-install.zip` and UPDATE in its `INSTALL.NEX`. The date at the end of the patch menu's blue bar is the loader's. |
| `.nxcload cut or mixed: recopy it` (before 2026-12-03, `NEXCLASH cut or mixed: recopy it`) | Open `INSTALL.NEX` again and choose UPDATE. |
| `Needs NEXT/enNextZX.rom: no font` | The card is missing `machines/next/enNextZX.rom`. Use a standard NextZXOS card. |
| `Cannot write to /tmp` | The card needs a `tmp` folder at its top, and room for the game. |
| `Needs more RAM: turn fix off` | The rebuilt game needs more memory than this Next has. With the clash fix off, the original game still plays. |
| `Needs 72K free RAM` and the like | Not enough memory is free for the rebuild. Restart the Next and try again. |
| `No menu .nex: press ENTER` | SPACE, which saves a `.nex` with the menu in it, can't be used for this game. Press ENTER. |

</details>

If the Browser doesn't start the loader when you choose a `.nxc`, the `browser.cfg` line is missing, as after a
NextZXOS update: open `INSTALL.NEX` again, or set up the card again another way.

## The patches

[`patches/`](patches/) has a folder for each game, holding its `.nxc` and a `.nfo`. The `.nfo` names the exact game
file the patch needs, and says what the patch changes, its options and cheats, how it was tested and who made it.
None of them holds the game: a patch holds only what it adds, and only your own copy of the game unlocks it.

## One-time card setup on a computer, or by hand

`INSTALL.NEX` is the easy way. These two need this repository on a computer: `git clone
https://github.com/jattree/nxc.git`, or Code, then Download ZIP, on this page.

<details>
<summary><b>On a computer, with Python</b></summary>

With [Python 3](https://www.python.org/) installed, run this from the repository's folder, giving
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
</details>

<details>
<summary><b>By hand</b></summary>

Copy what is in [`sdcard/`](sdcard/) to the top of the card: `dot/NEXCLASH` (as `dot/NXCLOAD`, the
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
</details>

## Make a .nex on a computer

You can also build the game as a `.nex` file on a PC, with only Python 3, and run it on any Next or in an emulator:

```sh
python3 tools/nxc.py PATCH.nxc YOUR_GAME.z80 -o Game.nex
```

Leave out `YOUR_GAME.z80` and the tool finds the game beside the patch, as the loader does, under any name, by its MD5.

The `.nex` carries the patch's menu, so you choose cheats and colours when it starts. `--bare` builds one without the
menu, with your choices fixed. [docs/BUILDING-A-NEX.md](docs/BUILDING-A-NEX.md) has every step. A `.nex` contains the
game, so it is for your own use: share the `.nxc`, never the `.nex`.

## Make your own patches

`tools/nxc.py` packages a finished [NexClash](https://github.com/bleughb/nexclash) build as a `.nxc`, adds cheats,
colour sets, languages, help text and credits to it, and applies it. [docs/MAKING-A-PATCH.md](docs/MAKING-A-PATCH.md)
has the steps, what they need and the tests, and [spec/NXC-FORMAT.md](spec/NXC-FORMAT.md) says exactly what a patch
holds.

**Documents**

- [docs/MAKING-A-PATCH.md](docs/MAKING-A-PATCH.md): making a patch, adding to one, what the tools need, and the tests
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

- `.nxc`, its format, the loader, `INSTALL.NEX` and NXC Games: Jon Attree, Fogjaw Games.
- Each patch: whoever made it, named on its menu and in its `.nfo`.
- The NexClash toolkit the patches are built with: Dean Woodyatt (Bleugh.biz), with Jon Attree
  ([bleughb/nexclash](https://github.com/bleughb/nexclash), GPL-3.0-or-later).

This project is under GPL-3.0-or-later: see [LICENSE](LICENSE). The loader's decompressor is derived
from Einar Saukas and Urusergi's ZX0, under BSD-3-Clause; the tool's snapshot reader follows NexClash's:
see [THIRD-PARTY-NOTICES](THIRD-PARTY-NOTICES).
