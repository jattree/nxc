# NXC scenery pack (`.nxb`), format 1.0

**Status.** 1.0, frozen 2026-12-16: a change to the layout is a new version. No released patch uses it yet; test
builds do. The release, `INSTALL.NEX` and the update over Wi-Fi carry a patch's pack beside it, and
`tools/make_release.py` makes the checks below for tools on a computer before it builds a release. See [NXC-SYSTEM.md](NXC-SYSTEM.md) for where it fits and what supports it today.

A `.nxb` holds one patch's painted scenery for one machine: a header, a table of entries sorted by key, then the
entries' bytes. It sits beside the patch with the patch's stem: `Game.nxc` and `Game.nxb`. The patch never holds the
pictures, so a patch stays small however much is painted, and the game reads each picture from the card when it needs
it. The container never looks inside an entry: what an entry's bytes mean is its codec's, named in the header.

## General rules

- All numbers are unsigned little-endian.
- **Text fields** hold printable ASCII (`0x21` to `0x7E`), then `0x00` to the end of the field, with at least one
  `0x00`. A field of 64 bytes holds at most 63 characters.
- **CRC-32** is zlib's: reflected polynomial `0xEDB88320`, initial value and final XOR `0xFFFFFFFF`. The CRC of ASCII
  `123456789` is `0xCBF43926`. It is the one `OUT1` uses ([NXC-FORMAT.md](NXC-FORMAT.md)).
- **Every byte that is not a field, a table entry or an entry's data is `0x00`.** A writer may pad entries to start on
  a 512-byte boundary. A reader never relies on padding.

## Header: 512 bytes, at offset 0

| Offset | Size | Field | Rule |
| ---: | ---: | --- | --- |
| 0 | 4 | `magic` | ASCII `NXBP` |
| 4 | 1 | `version_major` | `1`. A reader refuses a major version it does not know |
| 5 | 1 | `version_minor` | `0`. A higher minor version only adds fields in bytes that are zero in 1.0; a 1.0 reader accepts it |
| 6 | 2 | `header_size` | `512` |
| 8 | 4 | `file_length` | the file's exact length in bytes |
| 12 | 2 | `entry_count` | `1` to `65535` |
| 14 | 2 | `entry_size` | `16` |
| 16 | 4 | `table_crc` | CRC-32 of the whole entry table (`entry_count × 16` bytes) |
| 20 | 2 | `revision` | the art's own revision, `1` or more. A repaint for the same `fits` raises it |
| 22 | 2 | (zero) | |
| 24 | 64 | `target_system` | machine IDs from the shared machine list, comma-separated, no spaces, none repeated, at least one: the machines this pack's codec is for. The ZX Spectrum Next is `spectrum-next` |
| 88 | 128 | `game_id` | the game's shared ID, `<slug>-<year>` (rule `^[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}$`) |
| 216 | 64 | `fits` | the ID the patch names for the packs it accepts (pattern `^[a-z][a-z0-9._-]*$`). The patch changes it only when what the pack must match changes: which entries exist and what they number, their size, their codec, where they are shown |
| 280 | 64 | `codec` | a codec tag (`nxc.<codec>@<n>`) naming what every entry's bytes are. Each machine defines its own codecs |
| 344 | 164 | (zero) | room for later minor versions |
| 508 | 4 | `header_crc` | CRC-32 of bytes 0 to 507 |

## Entry table: at offset 512, `entry_count` entries of 16 bytes

| Offset | Size | Field | Rule |
| ---: | ---: | --- | --- |
| 0 | 4 | `key` | `kind × 65536 + number` |
| 4 | 4 | `offset` | where the entry's bytes start, from the start of the file |
| 8 | 4 | `length` | how many bytes, `1` or more |
| 12 | 4 | `crc` | CRC-32 of the entry's bytes as stored, checked before anything is decoded |

- **Keys are strictly ascending,** so a reader can binary-search the table in place or read it once into memory.
- **Entries' bytes follow the table, in key order,** without overlapping: the first starts at or after
  `512 + entry_count × 16`, each next one at or after the end of the one before, and the last ends at or before
  `file_length`.
- **Kinds:** `0` is the game's own places (rooms, stages, circuits), numbered as the game numbers them; `1` is other
  painted screens (menu, title, results), numbered by the patch; `2` to `65535` are left to the codec, for example a
  palette shared by every room.

## What is checked, and when

| When | What | If it fails |
| --- | --- | --- |
| **The patch menu, each launch** | One 512-byte read and the file's size: `magic`, `version_major`, `header_size`, `header_crc`, `file_length` equal to the file's size, `target_system` including this machine, and `game_id` and `fits` equal to the patch's `nxb=` line. Not the `codec`: the patch does not name it, as `fits` changes whenever it does | The option is unavailable (greyed out), with the reason. The game plays without it |
| **First use in the game** | The entry table against `table_crc`, keys ascending, entries in place, and the header's `codec` equal to the game's own | No pictures this session (a `codec` that is not the game's included). The game plays on |
| **Each entry, before it is decoded** | Its CRC-32, the first time the entry is read in a session; a reader may remember that it passed | No picture for that entry. The game plays on with its own scenery |
| **Tools and installers on a computer** | All of the above, every entry's CRC, the zero bytes, and the whole file's SHA-256 against the one recorded for this pack | Refused |

The whole file's SHA-256 is never inside the pack. On the Next it is recorded in the patch's recipe and the release
list.

## On the ZX Spectrum Next

- **Where the pack is:** beside the patch, named with the patch's stem and `.nxb`.
- **How the patch names it:** one `INF1` key, `nxb=GAME_ID FITS CHOICE BANK:OFFSET`, after the menu's lines and
  ending within the first 252 bytes. `CHOICE` is the option that uses the pack, and `BANK:OFFSET` is where the game
  keeps the pack's path. For example, `nxb=la-abadia-del-crimen-1988 rooms.611814ed 2 38:9216`.
  [NXC-FORMAT.md](NXC-FORMAT.md), "INF1", has it. The patch does not name the codec: `FITS` changes whenever the codec
  does, and the game checks the header's codec against its own at first use.
- **The menu line** for painted scenery is **Painted scenery**, off by default. It is never part of Enhanced colours,
  which is the figures and the items in the scenery.
- **The loader checks the pack at the menu.** Since loader 26.12.16, the `.nxcload` dot command reads the pack's first
  512 bytes and its size before the menu is drawn, as "What is checked, and when" says for the patch menu: `game_id`
  and `fits` against the key's `GAME_ID` and `FITS`, not the codec. It also refuses, as damaged, an `entry_size`
  other than 16, which no 1.0 pack has. When the pack
  is missing or fails, the option's line reads `[N/A]`, its key does nothing, and its help gives the reason:
  - `Needs its .nxb beside the patch`;
  - `Its .nxb pack is damaged`;
  - `The .nxb is for another build`;
  - `The path to its .nxb is too long`.
- **The game is told where its pack is:** a game started from the patch menu runs with `c:/tmp` as its folder. When
  the pack passed and the option is on, the loader writes the pack's full path into the 256 bytes at `BANK:OFFSET`, after
  it has checked the output. With no path, the game shows its own scenery.
- **Tested:**
  - **In the test harness:** `tests/test_nexclash_nxb.py`, with made-up packs.
  - **End to end in OverSpec under NextZXOS (2026-12-16):** with 3D Stock Car's patch in one folder and the game
    running from `c:/tmp`. With its `.nxb` beside the patch, the game held the pack's path and showed the painted
    scenery. Without the `.nxb`, the line read `[N/A]` with the help `Needs its .nxb beside the patch`.
  - **On a Next:** not yet tried with this loader.
- **Codecs** are defined by the patch engine that writes the pack, in the codec tag form above.

## Tried on a Next

Test builds of 3D Stock Car Championship 1.1 with its 26 circuit and menu pictures in a `.nxb` (1,102,310 bytes)
instead of inside the patch (2026-12-15, ZX Spectrum Next KS3): the patch went from 1,168,232 bytes to 28,292, and the
game started in 7 seconds against 28 with the pictures inside the patch, timed by hand. A format test on the same Next
measured the header check at 9 ms, the table at 2 ms, a 40,960-byte entry read in 65 to 67 ms and its CRC-32 in 165
to 168 ms.
