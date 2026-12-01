# The show pack, version 1

The NXC Games launcher's preview panel can show more than a game's loading picture: a few seconds of real play, looping, and a
clash wipe, where the original game's colour clash gives way to the NexClash version of the same moment. Those pictures are
files in the card's `c:/nxc/_games/`, beside GAMES.TXT:

    SHOW.IDX                the index: which game has what, and where
    SHOW/<L>/<NAME>.PAK     a file for each game with clips: <L> its patch folder's first letter, A to Z, or 0 for
                            anything else; <NAME> 8 hex digits (upper case) of the CRC-32 of "<patch folder>/<patch file>"

Every release carries them, the public one too, and INSTALL.NEX installs, updates and removes them as nxc's own files.
`tools/show_pack.py` writes them and holds the reference decoder the launcher's player is checked against.
`tools/show_batch.py` makes the pictures on the build machine from our recordings, for the whole catalogue in one run
(below). The Next never plays a
recording: it only plays these prepared pictures.

**Status: version 1, made 2026-11-30. The launcher's player is being built to this text.**

## What the pack holds, and what it never holds

Only rendered pixels, in the launcher's own colours, and the few numbers needed to show them. Never a game file, a snapshot,
a recording, a patch, a memory dump or any other file's bytes. Two steps keep it so:

1. `show_pack.py encode` takes a capture's frames from folders that may hold only a `show.json` (named fields, each checked)
   and PNG frames in colours the Next makes. Anything else is refused, by name and by its first bytes. The frames are
   decoded and re-encoded, so nothing of the folder's files reaches a clip but the pixels. It writes one clip file per entry
   into the repository's `show/` folder: `show/<patch folder>/<patch name>.<reel|wipe|card|wipe_reel>.shw`.
2. `show_pack.py pack`, which `make_release.py` runs for every release, takes only those clip files (nothing else may be in
   `show/`), plays every frame of each before packing it, and writes SHOW.IDX and the games' files.

### A clip file

`show/<patch folder>/<patch name>.<reel|wipe|card|wipe_reel>.shw`: a 32-byte header, then the entry's data as the game's
file will hold it. The header: `NXSC`, version 1, type, flags, build, W, H, x, y (a byte each), frames (2), period (1), 0 (1),
loop (4), largest decoded payload (2), 0 (2), the data's length (4) and `sum32` (4). The packer plays every frame of a
clip before it packs it.

## Updates

A release changes GAMES.TXT, so SHOW.IDX, which is bound to it, changes every time; it is small (48 bytes a clip and 2 a
game). **A game's file is not bound to the catalogue**: it holds that game's clips and nothing else, under a name made
from its patch's folder and file, so its bytes, CRC and size stay the same from one release to the next until one of its
clips changes. UPDATE then copies SHOW.IDX and the files of the games whose clips changed. Over the Next's Wi-Fi (about
10 KB a second) a game's file is 5 to 30 seconds (40 to 300 KB); a pack in one file, or in a chunk per letter, would cost
minutes for one new clip. One file per game rather than per clip keeps the release's list within what the launcher's
update check holds (up to 141 clip files on about 300 others); folders by letter keep each FAT directory to a few dozen
files.

## Conventions

Little-endian throughout. `sum32` is the launcher's own checksum (LAUNCH.DAT's, `tools/nxc_launcher.py`): two 16-bit sums, `a`
of the bytes and `b` of `a` after each byte, taken as `b << 16 | a`. A record's `check` is the two halves of its payload's
`sum32` XORed, 16 bits.

The panel is the picture area of `firmware/launch_view.asm`: 160 by 120 pixels, its top left at (PIC_X, PIC_Y) = (158, 60) on
the 320x256 Layer 2. Coordinates in the pack are inside the panel.

**Pixels are palette indices of the launcher's Layer 2 palette**, which is index = RGB332 colour (`launch_ui.asm`), with 0xFF
shown as the launcher's ivory. A pixel byte is copied to Layer 2 as it is: no palette is loaded and no index translated. The
packer never writes 0x05, the launcher's transparent index (`L_CLEAR`); a colour that would be 0x05 is written 0x01. A ULA
colour's index: black 0x00, blue 0x02, red 0xA0, magenta 0xA2, green 0x14, cyan 0x16, yellow 0xB4, white 0xB6; bright blue
0x03, red 0xE0, magenta 0xE3, green 0x1C, cyan 0x1F, yellow 0xFC, white 0xFF. Sprite colours are their own RGB333 with blue's
low bit dropped.

## SHOW.IDX

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `NXSH` |
| 4 | 1 | version, 1 |
| 5 | 1 | header size, 32 |
| 6 | 1 | entry size, 48 |
| 7 | 1 | flags: bit 0, some record is zx0-compressed |
| 8 | 4 | GAMES.TXT's length |
| 12 | 4 | GAMES.TXT's `sum32` |
| 16 | 2 | R, the games GAMES.TXT lists (its lines after `NXC games 1`) |
| 18 | 2 | E, the entries |
| 20 | 2 | 0 |
| 22 | 1 | panel width, 160 |
| 23 | 1 | panel height, 120 |
| 24 | 8 | 0 |
| 32 | 2R | for each game, by its line in GAMES.TXT (0 the first after the version line): its first entry's number, 0xFFFF for none |
| 32 + 2R | 48E | the entries, by game and then type, at most one of a type |
| end - 4 | 4 | `sum32` of every byte before it |

**SHOW.IDX belongs to one release.** GAMES.TXT's length and `sum32` are the key the launcher keeps in LAUNCH.DAT already (it
reads all of GAMES.TXT anyway). If they are not the card's, or SHOW.IDX's own `sum32` fails, or its version or sizes are not
these, the launcher shows no clip at all: the normal panel, as with no SHOW.IDX. A game's entries are found by its line: from
the row table's entry, while the entry's row is that line.

### An entry

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | row: the game's line in GAMES.TXT |
| 2 | 1 | type: 1 reel, 2 wipe pair, 3 card, 4 wipe reel |
| 3 | 1 | flags: bit 0 loops (a loop record follows the last frame), bit 1 some record is zx0, bit 2 own palette (never in version 1) |
| 4 | 1 | width W, 1 to 160 |
| 5 | 1 | height H, 1 to 120 |
| 6 | 1 | x of its top left in the panel |
| 7 | 1 | y of its top left in the panel |
| 8 | 2 | frames: a reel's frames, 2 for a wipe pair, 1 for a card |
| 10 | 1 | period: 50 Hz ticks a frame is shown (2 is 25 fps, 4 is 12.5 fps); 0 for a picture that does not move by itself |
| 11 | 1 | palette entries: 0 (the launcher's palette); version 1 has no other |
| 12 | 1 | the letter of its folder: `A` to `Z`, or `0` |
| 13 | 1 | build shown: 0 the patch's default, 1 its Enhanced colours, 2 the original, 3 both (a wipe) |
| 14 | 2 | the largest decoded payload of its records, at most 8,192 |
| 16 | 8 | its file's name, 8 characters `0`-`9` `A`-`F`: the file is `c:/nxc/_games/SHOW/<letter>/<name>.PAK` |
| 24 | 4 | the file's length, its header too |
| 28 | 4 | the file's `sum32` |
| 32 | 4 | offset of its data in the file (16 or more) |
| 36 | 4 | length of its data |
| 40 | 4 | `sum32` of its data |
| 44 | 4 | loop: where playback goes on after the loop record, from the data's start (frame 1's first record); 0 for none |

x + W is at most 160 and y + H at most 120; the data lies inside the file; the entries of one game name the same file. A smaller picture
is centred by the packer; the panel round it stays as the launcher left it (black).

The types:

- **Reel**: 5 seconds of real play from our recording, looping: the patched build with its Enhanced colours where the
  patch has them, else the patched build, else the original game as the recording plays it (the entry's build byte says
  which), the first of these that stays close to the recording.
- **Wipe pair**: one instant twice, frame 0 the original game, frame 1 NexClash. The launcher draws frame 0, then sweeps a
  divider from left to right, applying frame 1's columns as the divider passes them (columns come in order of x), so
  NexClash is left of the divider and the original right of it; then back, applying the loop record's columns (frame 0
  again) from the right. Labels go outside the picture (under it: NexClash at the left, Original at the right), never on
  it.
- **Card**: a still picture, one key frame.
- **Wipe reel**: the wipe made in advance as a reel, both builds playing in step with the divider drawn in (two ivory
  columns between black ones), played exactly as a reel. NexClash is left of the divider and the original right, as in a
  wipe pair, and the launcher labels it the same way.

## A game's file: SHOW/*L*/*NAME*.PAK

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `NXSP` |
| 4 | 1 | version, 1 |
| 5 | 11 | 0 |
| 16 | | its entries' data, one after another, by type |

**A missing file turns off only its own game's clips.** If the file is not there, or its length is not the one SHOW.IDX
gives, or a record's check fails, the launcher shows the normal panel for that title and the others keep their clips.
Tools also check the file's and each entry's `sum32` (`show_pack.py check`).

### An entry's data: records

Records follow one another. **A record fits one 8K media page, its header too**, so the player reads exactly one record at a
time into its page:

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | S, the payload's length; 5 + S is at most 8,192 |
| 2 | 1 | flags: bit 0 key (this frame draws every pixel), bit 1 zx0, bit 2 loop (the change from the last frame back to frame 0), bit 3 more (the frame goes on in the next record) |
| 3 | 2 | check of the payload |
| 5 | S | the payload |

A frame is one record, or several when it is large: every record but its last has bit 3 set, and the frame is shown only after
its last record. A zx0 record's payload is the decoded length (2 bytes, at most 8,192) and then a ZX0 (version 2) stream, as
`nexclash.asm` decodes it; the decoded bytes are what a plain record holds.

The records of an entry are frame 0 (a key frame), each later frame as the change from the one before, and, when the entry
loops, a loop record: the change from the last frame back to frame 0. After the loop record the player goes on at the entry's
loop offset (frame 1), so a reel loops without drawing a key frame again.

### A payload: columns

Layer 2 at 320x256 is held a column at a time (256 bytes, top to bottom), so the pictures are too. A payload is the columns
that change, in increasing x, then 0xFF:

    column:  x (0 to W-1), n (its spans, at least 1)
    span:    y (0 to H-1), c
             c below 0x80: c pixels follow (1 to 127), from line y down
             c 0x80 or more: one pixel follows, drawn c - 0x80 times (1 to 127), from line y down
    end:     0xFF

Spans in a column go down the picture and do not overlap; a span ends inside the picture. Column x of the entry is column
158 + entry x + x of Layer 2, line y is line 60 + entry y + y; a span is one run of consecutive bytes in one 8K Layer 2 page
(32 columns a page), so it is one LDIR (or a fill) once its page is mapped.

## The player (what the launcher does)

- Read and check SHOW.IDX once, when the panel first wants it (header, row table, entries: a few K); keep the header and
  the row table. No SHOW.IDX, a failed check or another catalogue: the normal panel, and never ask
  again in that run.
- On a settled game with entries: show its loading picture as now, then the reel (or the wipe). Open its file; if it is not
  there or not the length its entry gives, the normal panel for this title.
- Each frame: read its record(s) into the media page; check each record's length and check before drawing anything from it; a
  zx0 record is decoded into a second buffer first (the picture page is idle while a reel plays). Then draw its columns.
  Wait for the frame's period before showing the next; a record late from the card holds the picture (never skip a record:
  each frame is drawn on the one before).
- Any key between reads ends the show at once and goes on as now. A damaged record ends the show and draws the still again.

`tools/show_pack.py` is the reference: `play` decodes an entry exactly as above and checks every rule here, so a player that
gives the same frames from the same bytes is right. `tests/vectors/show/` holds a small pack made from synthetic frames (three
games' files, a reel, a wipe pair, a card split over three records and a zx0 reel), with every frame it must give in
FRAMES.BIN.

## Sizes and rates

`encode` measures each reel and picks its rate: 25 fps when its data at 25 fps is at most 64 KiB a second (`--budget`),
otherwise 12.5. Of each rate it keeps the phase of the 50 Hz capture that shows the most changes, so a game that moves every
other frame loses nothing at 25 fps. Records are zx0-compressed with `--zx0` where that saves bytes.

## Where the pictures come from

`tools/show_batch.py`, on the build machine, for every published patch whose game has a recording among the reference
files (by the patch's target dump, or else by the game's title), with no choice made by hand:

1. Tries, in order, and keeps the first that works: our build with its Enhanced colours (where it has them), our default
   build, and the original game straight from the recording, which always works. Each attempt has a time limit
   (4 minutes), and the run has one (6 hours by default).
2. Our build is the published patch applied to the reference copy of its dump (`nxc.py --bare`), where that dump is a
   snapshot. A tape patch's build starts at the tape's loader, so it never meets a recording made after the load; for
   it, and for a game whose dump is not among the reference files, our build is the toolkit's own, from the start
   snapshot of the game's record (the record's rebuild recipe, `nexclash.py auto --no-nxc`, seconds, the same bytes the
   record verified). The batch reads from the RZX with SkoolKit which keys the game found held each frame, and drives
   the build in OverSpec (headless, a new data folder each run) from its first instruction with those keys. Its
   pictures are OverSpec's whole display, the Spectrum's 256x192 cut out 1:1, so the Next's sprites and layers are in
   them.
3. Checks the build stays with the recording: every 10 frames the game's memory (outside the screen, the stack, whole
   buffers and the bytes the patch changes) is compared with the recording's. A build can drift where the game draws on
   the R register or on timing for its random numbers, which the patch's hooks change. The reel needs a stretch that
   stays close; a build that never matches (more than 256 bytes always differ) or drifts everywhere gives way to the
   next attempt.
4. Chooses the busiest 5 seconds (the most movement, no still menus, scene cuts or black screens) and a 160x120 crop
   that follows the action. The wipes come only where they fall out for free: frames of that stretch exactly in step
   with the recording, whose own pictures OverSpec plays alongside.
5. Encodes the game's clips into `show/` and writes `show/COVERAGE.md`: a line a patch, where its reel came from, its
   clips and sizes, and why it has none. `tools/show_picks.json` may give a game another stretch, recording or build.

It is safe to stop and run again: a game whose inputs have not changed is not captured again. It stops when the records'
checkout is behind its remote (a stale checkout would read as games with no recording), and lists every published patch
no record names and every one whose recordings are not among the reference files.
