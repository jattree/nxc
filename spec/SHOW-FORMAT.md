# The show pack, version 1

The NXC Games launcher's preview panel can show more than a game's loading picture: a few seconds of real play, looping, and a
clash wipe, where the original game's colour clash gives way to the NexClash version of the same moment. Those pictures come
from one optional pair of files on the card:

    c:/nxc/_games/SHOW.IDX      the index: which game has what, and where
    c:/nxc/_games/SHOW.PAK      the pictures

`tools/show_pack.py` writes them and holds the reference decoder the launcher's player is checked against. `tools/show_capture.py`
makes the pictures, on the build machine, from our recordings (below). The Next never plays a recording: it only plays these
prepared pictures.

**Status: version 1, made 2026-11-30. The launcher does not read it yet; its player is to be built to this text.**

## What the pack holds, and what it never holds

Only rendered pixels, in the launcher's own colours, and the few numbers needed to show them. Never a game file, a snapshot, a
recording, a patch, a memory dump or any other file's bytes. The packer takes its input from folders that may hold only a
`show.json` (named fields, each checked) and PNG frames in colours the Next makes; anything else is refused, by name and by its
first bytes, and nothing reaches the pack except the pixels, re-encoded. The pack is a separate download beside the release zip,
not inside it, unless the release is built with `--show-in-release`.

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
| 6 | 1 | entry size, 32 |
| 7 | 1 | flags: bit 0, some record is zx0-compressed |
| 8 | 4 | GAMES.TXT's length |
| 12 | 4 | GAMES.TXT's `sum32` |
| 16 | 2 | R, the games GAMES.TXT lists (its lines after `NXC games 1`) |
| 18 | 2 | E, the entries |
| 20 | 4 | SHOW.PAK's length |
| 24 | 4 | SHOW.PAK's `sum32`, all of it |
| 28 | 1 | panel width, 160 |
| 29 | 1 | panel height, 120 |
| 30 | 2 | 0 |
| 32 | 2R | for each game, by its line in GAMES.TXT (0 the first after the version line): its first entry's number, 0xFFFF for none |
| 32 + 2R | 32E | the entries, by game and then type |
| end - 4 | 4 | `sum32` of every byte before it |

**The pack belongs to one release.** GAMES.TXT's length and `sum32` are the key the launcher keeps in LAUNCH.DAT already (it
reads all of GAMES.TXT anyway). If they are not the card's, the pack is stale: the launcher shows the normal panel, as with no
pack. The same if SHOW.IDX's own `sum32` fails, its version is not 1, SHOW.PAK's length is not the one SHOW.IDX names, or
SHOW.PAK's header names another GAMES.TXT. A game's entries are found by its line: from the row table's entry, while the entry's
row is that line.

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
| 12 | 4 | offset of its data in SHOW.PAK |
| 16 | 4 | length of its data |
| 20 | 4 | `sum32` of its data |
| 24 | 4 | loop: where playback goes on after the loop record, from the data's start (frame 1's first record); 0 for none |
| 28 | 2 | the largest decoded payload of its records, at most 8,192 |
| 30 | 1 | build shown: 0 the patch's default, 1 its Enhanced colours, 2 the original, 3 both (a wipe) |
| 31 | 1 | 0 |

x + W is at most 160 and y + H at most 120. A smaller picture is centred by the packer; the panel round it stays as the
launcher left it (black).

The types:

- **Reel**: real play from our recording, the patched build (Enhanced colours where the patch has them), looping.
- **Wipe pair**: one instant twice, frame 0 the original game, frame 1 NexClash. The launcher draws frame 0, then sweeps a
  divider across, applying frame 1's columns as the divider passes them (columns come in order of x), and back by the loop
  record, which is frame 0 again. Labels go outside the picture (under it, in the info area), never on it.
- **Card**: a still picture, one key frame.
- **Wipe reel**: the wipe made in advance as a reel, both builds playing in step with the divider drawn in, played exactly as a
  reel. The launcher labels it as a wipe: the original left of the divider, NexClash right.

## SHOW.PAK

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `NXSP` |
| 4 | 1 | version, 1 |
| 5 | 3 | 0 |
| 8 | 4 | GAMES.TXT's length |
| 12 | 4 | GAMES.TXT's `sum32` |
| 16 | | each entry's data, at its offset |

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

- Read and check SHOW.IDX once, when the panel first wants it (it is a few K: header, row table, entries); keep the header and
  row table. No pack, a failed check or another catalogue: the normal panel, and never ask again in that run.
- On a settled game with entries: show its loading picture as now, then the reel (or the wipe). Check an entry's bounds before
  reading it.
- Each frame: read its record(s) into the media page; check each record's length and check before drawing anything from it; a
  zx0 record is decoded into a second buffer first (the picture page is idle while a reel plays). Then draw its columns.
  Wait for the frame's period before showing the next; a record late from the card holds the picture (never skip a record:
  each frame is drawn on the one before).
- Any key between reads ends the show at once and goes on as now. A damaged record ends the show and draws the still again.

`tools/show_pack.py` is the reference: `play` decodes an entry exactly as above and checks every rule here, so a player that
gives the same frames from the same bytes is right. `tests/vectors/show/` holds a small pack made from synthetic frames, with
each frame it must give.

## Sizes and rates

The packer measures each reel and picks its rate: 25 fps when its data at 25 fps is at most 64 KiB a second (`--budget`),
otherwise 12.5. Of each rate it keeps the phase of the 50 Hz capture that shows the most changes. Frames are taken from the
50 Hz capture, so a game that moves every other frame loses nothing at 25 fps. Sizes for the first pack, and an estimate for
the whole catalogue, are in `tools/show_capture.py`'s report and `../firmware/README.md`.

## Where the pictures come from

`tools/show_capture.py`, on the build machine, for each game in `tools/show_games.json`:

1. Applies the patch to the reference copy of the game (`nxc.py --bare`, and `--colours` for Enhanced).
2. Replays the game's RZX recording on the original with SkoolKit and reads, for every frame, which keys the game found held.
3. Plays the recording's own file in OverSpec for the original's pictures, and the patched build in OverSpec (headless, a new
   data folder each run) from its first instruction, holding the same keys each frame; the frames are OverSpec's whole
   display, the Spectrum's 256x192 cut out 1:1, so the Next's sprites and layers are in them.
4. Checks the two are at the same instant: every few frames the game's memory (outside the screen, the stack and the bytes
   the patch changes) is compared between the recording and the patched build. Frames where they differ are never used.
5. Chooses the clip (the stretch with the most movement, skipping still menus, scene cuts and black screens), a 160x120 crop
   that follows the action, and the wipe's instant (where the original and NexClash differ most around a figure); an entry in
   the overrides replaces any of them.
