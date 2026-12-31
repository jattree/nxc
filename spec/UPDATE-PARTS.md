# The update's parts in c:/dot/NXC

**Status: version 1, 2026-11-30. The contract the Z80 side of `spec/UPDATE-PROTOCOL.md` is built to: which part
holds what, where each one runs, how they call each other and what each entry takes and gives back. A change to
anything here is agreed first, then made here, then in the code.**

The launcher (`firmware/nxc.asm`) is one file read in parts (`firmware/README.md`, "The file"). The update adds parts
after part 2, from offset 49,152, each 8K, so nothing before them moves. All parts are assembled in the one
sjasmplus run that makes `sdcard/dot/NXC`, so a part uses the launcher's labels and the shared equates
(`firmware/upd_defs.asm`) by name; between parts, only the jump tables below are used.

## The parts

| Part | Name | File offset | Runs at | Tag (last 4 bytes) | Source | Who |
|---:|---|---:|---|---|---|---|
| 0 | stub | 0 | 0x2000 | | `nxc.asm` | launcher |
| 1 | launcher | 8,192 | 0x8000-0xFFFF | `NXL1` | `launch*.asm` | launcher, plus `launch_upd.asm` (main) |
| 2 | NET | 40,960 | slot A, 0x6000 | `NXN2` | `net.asm` | net |
| 3 | HASH | 49,152 | slot B, 0x4000 | `NXH1` | `upd_hash.asm` (+ `crypto/blake2s.asm`) | crypto |
| 4 | VER1 | 57,344 | slot B, 0x4000 | `NXV1` | `upd_ver.asm` | crypto |
| 5 | VER2 | 65,536 | slot B, 0x4000 | `NXV2` | `upd_ver2.asm` (tables, SHA-512 or what VER1 does not hold) | crypto |
| 6 | CHECK | 73,728 | slot A, 0x6000 | `NXK1` | `upd_check.asm` | main |
| 7 | PLAN | 81,920 | slot A, 0x6000 | `NXP1` | `upd_plan.asm` (+ `upd_plan_lib.asm`) | main |
| 8 | PLAN2 | 90,112 | slot A, 0x6000 | `NXP2` | `upd_plan2.asm` (+ `upd_plan_lib.asm`) | main |
| 9 | APPLY | 98,304 | slot A, 0x6000 | `NXA1` | `upd_apply.asm` | main |
| 10 | DET | 106,496 | slot A, 0x6000 | `NXD1` | `launch_det.asm` | launcher (not the update's) |
| 11 | SAY | 114,688 | read at 0x4000 a text at a time; below 0x2000 | `NXS1` | `launch_say.asm` | launcher (not the update's) |

The file is then 122,880 bytes. Part N (N >= 2) is at offset `40960 + (N - 2) * 8192` (`PART_AT(N)`), 8,192 bytes,
its tag in its last 4 (0x7FFC in slot A, 0x5FFC in slot B). Until a part's code lands its place holds 8,188 zero
bytes and its tag, so offsets never move. A later part goes at the end.

Part 2 keeps its place and becomes the network part for the update: UART, AT, HTTP GET (whole or with a Range) into
memory or into a file on the card, with the hash taken as the bytes come. Its old job (`nxc/latest`, then
RELEASE.TXT counted against the record) goes: `.nxc check` becomes the check of the protocol (u1, FILES.TXT), run in
the foreground. The record's table leaves part 2 for CHECK.

## Memory

| Where | What | Rules |
|---|---|---|
| 0x2000-0x3FFF | the stub's 8K (DivMMC RAM) | the launcher's; nothing of the update |
| 0x4000-0x5FFF, MMU2 | page 10 (BASIC's screen and system variables), or **slot B** | page 10 is there whenever NextZXOS is called |
| 0x6000-0x7FFF, MMU3 | **slot A**, or the launcher's pages (Layer 2, the picture, GAMES.TXT, clips) | |
| 0x8000-0xBFFF | bank 2: launcher code, `launch_upd.asm`, its variables, `NAMEBUF`, `IOBUF`, the stacks | always there |
| 0xC000-0xFFFF | bank 0: the screen's code, art, texts, and the update's shared area `UPD` | always there; never given to NextZXOS |

**Slot A parts** (NET, CHECK, PLAN, PLAN2, APPLY) do the I/O. They call NextZXOS directly (`rst $08`), with page 10
at 0x4000 as always. Names given to NextZXOS go through `NAMEBUF` (bank 2: `open_read` and its kind copy them there).
Data for F_READ and F_WRITE may be in the part's own page (0x6000-0x7FFF): the loader writes the `.nex` from pages
at 0x6000 that way on the KS3. Nothing given to NextZXOS is at 0x4000-0x5FFF or at 0xC000 and above. A slot A part
never calls `page_take` or `ide_bank` (they remap 0x6000): every page the update uses is taken before it starts.

**Slot B parts** (HASH, VER1, VER2) are pure computation: no NextZXOS, no `rst $10`, no launcher routine but
`lib_call`, no ports but the NextREG port for `lib_call`'s mapping. Their state lives in their own page, so it lasts
from one call to the next (a hash across a whole file, a verify across many slices). Every pointer given to a slot B
part is outside 0x4000-0x5FFF (in slot A's page, bank 2 or bank 0). A slot B part may call another through
`lib_call` (VER1 into VER2, say): `lib_call` puts back whatever page was in slot B when it returns.

**Data pages**: the plan's tables (two 8K pages, 16 bytes a file) are main's, mapped in slot B by PLAN and APPLY
between calls to NextZXOS, page 10 put back before each.

**Interrupts** stay on (the frame interrupt counts `frames` and latches keys; it touches no paged memory). A part may
turn them off for at most 5 ms and must put them back as they were. The speed is 28 MHz throughout.

## The task

The update runs as a **task**: a second stack, so the launcher's list stays up and answers keys while the check works
in the background, and the same code serves U's screen, `.nxc check` and `.nxc update`.

- The task's stack is `TASK_STACK` in bank 2, 320 bytes (an esxDOS or M_P3DOS call is made on it safely). A part
  uses at most 160 bytes of it, NextZXOS's own use included.
- `task_start` (the launcher, on its own stack): A = the job (`UJ_CHECK_BG`, `UJ_CHECK`, `UJ_UPDATE`,
  `UJ_RECOVER`). Takes the pages the job's parts need and reads those parts in (each checked by its tag), then starts
  the task at CHECK's or APPLY's entry. Carry and A = `E_NO_RAM` or `E_CUT` if it cannot. Behind the list only CHECK
  is read (one page at each open); once the check is due CHECK calls `upd_need` (bank 2), which reads NET, HASH,
  VER1 and VER2 and takes the first three data pages, from the task, putting 0x6000 and 0x4000 back as they were.
- `task_resume` (the launcher): runs the task until it yields or ends. NC: it yielded. Carry: it ended, its result in
  `upd_result` (and the fields below).
- `task_yield` (a part, on the task's stack): back to the launcher, which runs and later resumes it. Keeps BC, DE,
  HL, IX, IY and the alternate set; MMU2 and MMU3 are put back as they were. **NC: go on. Carry: the launcher wants
  the task to end** (the player left the list): the part unwinds at once to its failure path, closes its files and
  the connection, and returns from its entry with `E_CANCEL`. From then on `task_yield` returns carry at once without
  leaving the task, so a clean-up's own wait loops still run.
- `task_stop` (the launcher): asks the task to end and resumes it until it has.
- **How often**: a part yields at least every 20 ms of work (a frame), and in every wait for the ESP or the site.
  While `upd_rx` is not 0 (NET sets it from the request's sending to the answer's end), the launcher does nothing but
  read the keys and move the cursor before it resumes the task: no picture, clip or pass over the folders. In the
  foreground (U's screen) the launcher only draws the progress between resumes.
- A part never yields while it has bytes in a buffer that must reach the card before something else happens to them:
  the buffer is in its own page, which no one else touches, so a yield is safe at any point but inside NextZXOS.

## Calling another part

Both in bank 2 (`launch_upd.asm`), callable from the launcher and from any part:

- `part_call`: A = a slot A part (2, 6, 7, 8, 9), HL = an entry in it (from its jump table, 0x6000 + 3k). Maps it at
  0x6000, calls HL, maps back the page that was there. BC, DE, IX, IY and the alternate set go in as they are; AF,
  BC, DE, HL come back as the callee leaves them. Pointers passed must be outside 0x6000-0x7FFF (in bank 2 or bank 0).
- `lib_call`: A = a slot B part (3, 4, 5), HL = an entry in it (0x4000 + 3k). The same for 0x4000: maps it, calls,
  puts back what was there (page 10, or the slot B part that called). As HL names the entry, a slot B entry takes
  its pointer in DE.

Every part starts with its jump table, `jp` per entry, at 0x6000 or 0x4000, in the order given below. Its labels are
its own (nxc.asm includes each in a `MODULE` of its own, so two parts may use one name); only the table is called
from outside it. As `part_call` and `lib_call` take the part in A and the entry in HL, an entry's arguments come in
BC, DE, IX or the shared area, never A or HL.

## The shared area `UPD` (bank 0, `launch_upd.asm`)

Not given to NextZXOS: a part copies a name into `NAMEBUF` (or data into its own page) before a call.

| Field | Size | What |
|---|---:|---|
| `upd_job` | 1 | the job `task_start` was given |
| `upd_result` | 1 | `E_*` (0: done, or nothing to say) |
| `upd_status` | 2 | the HTTP status, for `E_STATUS` |
| `upd_num` | 4 | a number for the line (`E_FULL`'s K) |
| `upd_name` | 64 | a name for the line (`E_WRONG_COPY`'s path), 0-ended |
| `upd_rx` | 1 | NET: an answer is coming in |
| `upd_url` | 48 | NET's input: the site path, `/nxc/u1`, `/nxc/o/` and 16 hex digits, `/nxc/DATE-SHORT/FILES.TXT`; 0-ended |
| `upd_file` | 32 | NET's input: the card file to fetch into, `c:/nxcupd/1A2B3C4D.PRT`, 0-ended |
| `upd_size` | 4 | NET's input: the file's length, little-endian |
| `upd_hash` | 32 | NET's input: its BLAKE2s-256 |
| `upd_got` | 4 | NET's output, as it goes: bytes of the file on the card |
| `upd_win`, `upd_win_pages` | 1, 8 | NET's window: 1 to 8 pages (taken with the data pages), each answer received into them at 0x4000 and written to the card only once it is all in, so no card call happens while the UART fills |
| `upd_u1` | 290 | the announcement, as NET's `net_get_mem` got it |
| `upd_ready` | 40 | the banner's fields, as STATE.TXT's `ready` line |
| `upd_seen` | 14 | STATE.TXT's `seen` |

## The results: `E_*` (`firmware/upd_defs.asm`)

One byte, in A from every entry and in `upd_result` at the task's end. The launcher turns each into its line
(`spec/UPDATE-PROTOCOL.md`, "Errors and time limits"); a part never draws.

| Code | Name | Line |
|---:|---|---|
| 0 | `E_OK` | (none) |
| 1 | `E_NO_RECORD` | `No record: c:/nxc/INSTALLED.TXT` |
| 2 | `E_NO_ANSWER` | `No answer from updates.fogjaw.com` (no Wi-Fi chip, no connection, no answer in time, three drops in a row) |
| 3 | `E_STATUS` | `updates.fogjaw.com says N`, N from `upd_status` (but a 404 for `nxc/u1`: `E_NO_UPDATE`) |
| 4 | `E_PIECES` | `The answer came in pieces` (Transfer-Encoding) |
| 5 | `E_NO_LENGTH` | `The answer has no length` |
| 6 | `E_RANGE` | `A wrong range came back` |
| 7 | `E_NOT_GENUINE` | `The update is not genuine` |
| 8 | `E_OLDER` | `The site offers an older update` |
| 9 | `E_LIST_SIGNED` | `The file list is not the one signed` |
| 10 | `E_LIST_FORM` | `The file list is not one` |
| 11 | `E_WRONG_COPY` | `The site sent a wrong copy of NAME`, NAME from `upd_name` (the path's last name) |
| 12 | `E_NEEDS` | `A new release needs INSTALL.NEX: see github.com/jattree/nxc` |
| 13 | `E_FULL` | `The card is nearly full: N K more needed`, N from `upd_num` |
| 14 | `E_STOPPED` | `Stopped: press U to go on` (BREAK, in the foreground only) |
| 15 | `E_CARD` | `The card could not be written` |
| 16 | `E_NO_LOADER` | `nxc is not set up on this card: use INSTALL.NEX` (no c:/dot/NXCLOAD) |
| 17 | `E_CUT` | `NXC cut or mixed: recopy it` (a part not in the file as it should be) |
| 18 | `E_NO_RAM` | `Not enough free RAM` |
| 19 | `E_CANCEL` | (none: the launcher stopped the task) |
| 20 | `E_UP_TO_DATE` | `Up to date` |
| 21 | `E_READY` | the banner, from `upd_ready` |
| 22 | `E_LONG` | `PATH is too long` (more than `net_get_mem` was given room for) |
| 23 | `E_PLAN` | `The plan is not one` |
| 24 | `E_SAME_NAME` | `Two files of the release have one name in c:/nxcupd` |
| 25 | `E_UPDATED` | `Updated to RELEASE: N new, N updated, N removed. Open NXC Games again` |
| 26 | `E_NOT_YET` | `Not in this build yet` (a part still a stand-in) |
| 27 | `E_NO_UPDATE` | `No update available.` (CHECK: `nxc/u1` answered 404, no announcement published yet; in green, as `Up to date`; behind the list, nothing, as for every failure) |

## NET, part 2 (slot A)

| Entry | At | In | Out |
|---|---|---|---|
| `net_open` | 0x6000 | C = 0 background, 1 foreground (A carries the part's number through `part_call`) | A = `E_OK` or `E_NO_ANSWER` |
| `net_close` | 0x6003 | | the echo as it was; safe at any time, twice too |
| `net_get_mem` | 0x6006 | `upd_url`; DE = where (bank 2 or bank 0); BC = room | A; BC = the length |
| `net_fetch` | 0x6009 | `upd_url`, `upd_file`, `upd_size`, `upd_hash` | A; the file whole and its hash right on `E_OK` |

- `net_open`: the UART at 115200 for the video timing (as part 2 does now), AT (its echo noted), ATE0, AT+CIPMUX=0;
  AT+CIPRECVMODE=1 if the firmware takes it (passive receive: then nothing can be lost). The waits (frames, 50 Hz):
  AT 100; a connection 1,000 in the foreground, 250 in the background; CIPSEND's prompt 250; between pieces of an
  answer 500 in the foreground, 250 in the background. In the foreground BREAK stops any wait with `E_STOPPED`; in
  the background BREAK is the launcher's.
- `net_get_mem`: GET, one connection, `Connection: close`. 200 with a Content-Length no more than BC: the body at DE.
  For `/nxc/u1` (289 bytes). No retries: the caller decides.
- `net_fetch`: `spec/UPDATE-PROTOCOL.md`, "The fetch", exactly. `upd_file` is the partial file. Not there: GET
  without Range. There with HAVE bytes: GET with `Range: bytes=HAVE-LAST`, after hashing what it holds again (HASH's
  state may instead be kept beside it later, `.HST`); longer than `upd_size`: deleted, from the start. 206 must have
  `Content-Range: bytes HAVE-LAST/SIZE`; 200 to a Range begins the file again; any other status `E_STATUS`; no
  Content-Length `E_NO_LENGTH`; Transfer-Encoding `E_PIECES`. A connection that ends early or goes quiet: GET again
  from the file's length; three in a row that bring nothing: `E_NO_ANSWER`. Whole: HASH's digest against `upd_hash`;
  wrong: the file deleted and fetched once more from its start; wrong twice: `E_WRONG_COPY` (the caller fills
  `upd_name`). **NET does not rename**: on `E_OK` the caller renames the partial file (`.PRT` to `.OBJ`, or the
  replace of a small file). `upd_got` follows the file's length on the card. Used for FILES.TXT too, into
  `c:/nxcupd/FILES.NEW`, and KNOWN.TXT.
- **The 40 ms rule**: the UART is read at least every 40 ms; the card is written in pieces of 2K or less; HASH is
  given at most 64 bytes a call (one compression, 5 ms). The file's length is kept at the end of each whole `+IPD`
  piece; a piece header not where one should be means bytes were lost: the file is cut back to before that piece
  (F_SEEK, and F_TRUNC or rewrite) and the fetch goes on with a Range.
- NET yields (`task_yield`) in every wait and after each piece is written, and sets `upd_rx` while an answer comes.

## HASH, part 3 (slot B)

`firmware/crypto/blake2s.asm` (`DEFINE CRYPTO_LIB`) behind a table.

| Entry | At | In | Out |
|---|---|---|---|
| `h_init` | 0x4000 | | a new hash |
| `h_update` | 0x4003 | DE = data, BC = length | |
| `h_final` | 0x4006 | DE = 32 bytes for the digest | |
| `h_save` | 0x4009 | DE = `H_STATE_SIZE` bytes | the state copied out |
| `h_load` | 0x400C | DE = a state from `h_save` | the hash goes on from it |

Registers: as `blake2s.asm` says (all but IX, IY and the alternate set may change). A call of 64 bytes or fewer
compresses at most once: about 4 ms, 5 ms with the waits.

## VER1 and VER2, parts 4 and 5 (slot B)

Ed25519 (RFC 8032) of the announcement, as `tools/nxc_sign.py`'s `split_verify` does it (each scalar in two 128-bit
halves of signed digits: 128 doublings, 991 multiplies and 766 squares, the same answers as `verify`), the key and
its `split_tables` made from `keys/release-public.txt` at build time (`nxc_sign.py next-key --pub
keys/release-public.txt -o firmware/upd_key.asm`, committed; `tests/test_update_verify.py` checks it against the key
file). VER1 holds the field, the points, the key and its tables; VER2 SHA-512 and the scalar; VER1 calls VER2 through
`lib_call`. Measured: a whole verify 106.1M T-states, 3.8 s at 28 MHz, 4.7 s with the wait state; the longest
`v_step` 357K T-states, 15.7 ms with the wait state; 318 steps.

| Entry | At | In | Out |
|---|---|---|---|
| `v_start` | 0x4000 (VER1) | DE = the 289 bytes of an announcement | A = 0 started; its bytes copied, DE's not needed again |
| `v_step` | 0x4003 (VER1) | | A = 0 more to do, 1 genuine, 2 not genuine |

Each `v_step` does at most 20 ms of work (a frame), so the list answers keys while it runs. An answer once given
is given again by every later `v_step`; a VER1 never started answers 2.
`v_start` does not look at the form of the announcement (CHECK has); it checks bytes 0 to 154 against the signature in
bytes 159 to 286 (128 hex digits).

## CHECK, PLAN, PLAN2, APPLY (slot A, main)

| Entry | At | What |
|---|---|---|
| `chk_main` | CHECK 0x6000 | the task's first part for `UJ_CHECK_BG`, `UJ_CHECK` and `UJ_UPDATE` (it reads `upd_job`) |
| `plan_make` | PLAN 0x6000 | the plan, called by CHECK during U |
| `plan_emit` | PLAN2 0x6000 | the plan written, called by PLAN once it has found whose each file is |
| `apply_open` | APPLY 0x6000 | the recovery at each open (`UJ_RECOVER`) |
| `apply_run` | APPLY 0x6003 | the steps and the clean-up after U's commit |

**The check** (`UJ_CHECK_BG`, `UJ_CHECK`): `nxc_update_ref.check()`. STATE.TXT (or STATE.OLD) read; in the
background, not due: an open counted with no clock, `E_READY` with the banner's fields from its ready line or
`E_OK`. Otherwise the record into a table in the data pages (each path's hash in lower case, its CRC XOR its size,
its game folder's hash, its kind), `net_open`, `net_get_mem` of `/nxc/u1` into `upd_u1`, its form, then U1.TXT the
same or VER1 (`v_start`, then `v_step` with a yield between), its seq against `seen`; U1.TXT written if new; up to
date or `needs` above the client's level (`CLIENT`, 02): `E_UP_TO_DATE`, `E_NEEDS`; else FILES.TXT (the one kept if its length and hash are the
signed ones, else `net_fetch` into FILES.NEW and swapped in), read once, hashed and every line checked as
`parse_files` checks it, and counted against the record (`summary`); STATE.TXT written; `E_READY` with
`upd_ready`: the release (18 and a 0), games (2), launcher (1), loader (1), clips (2), bytes (4).

**U** (`UJ_UPDATE`): `nxc_update_ref.update()`. The record, c:/dot/NXCLOAD there (else `E_NO_LOADER`), the
announcement and FILES.TXT as above (no STATE.TXT written), then:

1. `part_call` PLAN's `plan_make`. In: FILES.TXT and the record on the card, `upd_u1`, the first three data pages. Out, on
   `E_OK`, in c:/nxcupd: PLAN.NEW (`Plan.text()`), RECORD.STG (`plan.record`), NEWS.STG (`plan.news`, if any),
   OBJS.STG (`HASH SIZE PATH` a line, each object in the order of its first step); in UPD: `upd_counts` (games new,
   updated, removed), `upd_written` (`plan.written`), `upd_staged` (the bytes of the objects whose `.OBJ` is not
   there). KNOWN.TXT, when a file needs it, through `net_fetch` into c:/nxcupd/KNOWN.TXT.
2. The room: F_GETFREE against `upd_staged` + `upd_written` + 128K; `E_FULL` with the K short in `upd_num`.
3. Each OBJS.STG line: `NAME.OBJ` there, nothing; size 0, an empty `NAME.OBJ`; else `net_fetch` (`/nxc/o/H16` into
   `NAME.PRT`) and the rename to `NAME.OBJ`; `E_WRONG_COPY` with the path's last name in `upd_name`.
4. STATE.TXT: `seen` the larger, `ready` cleared, before the commit, so that no cut after the commit leaves a banner
   offering what is already on the card.
5. The commit: DONE.TXT deleted, PLAN.NEW renamed PLAN.TXT.
6. `part_call` APPLY's `apply_run`: the steps, then the clean-up (`apply`, `clean`). `E_UPDATED`, the line from
   `upd_counts` and the release.

**PLAN and PLAN2** are `make_plan()` in two halves. PLAN finds out whose each file is: c:/nxc and each folder in it
walked as `scan()` walks them, FILES.TXT, the record, KNOWN.TXT if a file needs it, the CRCs `same()` and
`candidates()` read (zlib's CRC-32, a table in its page). PLAN2 writes the plan from that, each path as the card
spells it (a name looked for in its folder with F_READDIR, the same name first, else one the same without regard to
case; the last path's folder kept). What both use is `upd_plan_lib.asm`, included in each one's `MODULE`. The table
is `upd_tab.asm`'s, below: the files and folders of c:/nxc, the clips the list has and the record's the list has not, a
folder's name once in NEWS.STG, and each object (the first 4 bytes of its hash and where the whole of it is: its line in
FILES.TXT, read again if another object has the same name). What PLAN hands PLAN2 is at 0x5E00 in the index's page.

**The table** (`upd_tab.asm`, 2026-12-28; before it a fixed one of 1,024 entries, two pages). CHECK, PLAN and PLAN2 each
include it. An entry is 16 bytes, found by the hash of a path in lower case: 32 bits, 16 more, a type, flags, two
values. Page `DP_INDEX` of `upd_dpages` has 2,048 chains; `DP_LINKS` and those from `DP_LINKS2` a link of 2 bytes for
each entry; those from `DP_TABLE` the entries, 512 a page. `task_start` and `upd_need` take the first three, for 512
entries. `dp_page` takes each other page as the first entry in it is made (`page_more`, which maps the part's own page
back at 0x6000 after). With none left it takes one of NET's window, while that keeps one; then `E_NO_RAM`. At most
`PT_MAX` entries, 24,576. The pages stay taken until the task's end.

PLAN.NEW, RECORD.STG and NEWS.STG are written before the fetch, not at the commit as the reference writes them: a cut
before the commit leaves them in c:/nxcupd (the next open deletes PLAN.NEW; U writes them again), and nothing outside
c:/nxcupd is changed until the commit, as the protocol asks.

## DET, part 10 (slot A, the launcher's own)

Not the update's: what the launcher's banks have no room for, loaded and called as the update's parts are (`upd_load`,
`part_call`, by `det_call` in `launch_view.asm`), between keys, never while the update's task holds slot A.
Favourites and recently played (c:/nxc/_games/FAVS.TXT and RECENT.TXT), the favourites and recent views, and the
lines of the detail card (I, the pad's A) and of the credits (C, `.nxc info`), which the launcher's pager draws from
`det_page`. `tools/nxc_launcher.py` is the reference. Its pages, `det_page` (the lines) and `det_vpage` (a patch's
INF1 and PRF1, read whole), are taken by the launcher before it is called, as for every slot A part. Each entry
leaves page 10 at 0x4000 and NC, but `DET_CARD` and `DET_CREDITS` with carry when there is no page for the lines.

| Entry | At | In | Out |
|---|---|---|---|
| `DET_OPEN` | 0x6000 | | FAVS.TXT and RECENT.TXT read (`read_list`): `GF_FAV` in the games' table, the recent list, `all_mode` |
| `DET_VIEW` | 0x6003 | `all_mode` 2 or 3 | `VIEW`, `view_n`: the favourites, or the recent games |
| `DET_FAV` | 0x6006 | DE a game | its `GF_FAV` the other way, FAVS.TXT written (`favs_bytes`) |
| `DET_PLAYED` | 0x6009 | DE a game | first in the recent list (`played`), RECENT.TXT written (`recent_bytes`) |
| `DET_SAVE` | 0x600C | | RECENT.TXT written: the view, the list |
| `DET_CARD` | 0x600F | DE a game | its card's lines in `det_page` (`detail_lines`), `det_count` |
| `DET_CREDITS` | 0x6012 | | the credits' lines in `det_page`, `det_foot` (the loader's date, the release from INSTALLED.TXT) |
| `DET_LAST` | 0x6015 | | `last_game`: the recent list's first, the game played last ($FFFF: none), for `.nxc back` |

A file is written as FILE.NEW, then FILE.TXT deleted and FILE.NEW renamed to it; FILE.NEW is read when FILE.TXT is
not there (a cut between the two). A file that is not there, or not one, is as if empty.

The card's help (HLP1) is kept at the out page's top (`D_HLP`, 0x5BFF with `det_page` at 0x4000), the card's lines
below it. The credits' footer (`det_foot`) is in the launcher's bank 0.

## SAY, part 11 (the launcher's own)

What the launcher says on its screens (`launch_say.asm`), assembled at addresses below 0x2000 (`TXT_AT` 0): no code
runs there and nothing calls it. Until 2026-12-01 it was part 10's second half, which then had no room for the pad's
words. The launcher reads it in its own banks' routines that draw or copy a text (`txt`, `launch_txt.asm`), with the
part mapped at 0x4000 for a moment; it reads the part in for that if it is not (`upd_load`, a page of its own), and
ends with the stub's `msg_cut` if it cannot be.

## Room

Bytes free in each part as sjasmplus builds it (2026-12-01, branch pad-everywhere), the zeros before its tag; the
launcher's banks are in `firmware/README.md`, "Room". A part's code that runs while others are mapped keeps to its own
page and the shared area; a new part goes at the end.

| Part | Name | Free |
|---:|---|---:|
| 2 | NET | 3,908 |
| 3 | HASH | 5,212 |
| 4 | VER1 | 1,721 |
| 5 | VER2 | 4,252 |
| 6 | CHECK | 2,989 |
| 7 | PLAN | 3,546 |
| 8 | PLAN2 | 2,057 |
| 9 | APPLY | 6,423 |
| 10 | DET | 1,701 (after its code and variables) |
| 11 | SAY | 6,321 (after the launcher's texts) |

## The launcher's side (`launch_upd.asm`, main)

- At each open, before the list: `c:/dot/NXC.OLD` deleted; `c:/nxcupd/PLAN.TXT` there: the task `UJ_RECOVER` in the
  foreground ("Finishing the update"); `DONE.TXT` or `PLAN.NEW` with no plan: deleted.
- With the list up, if STATE.TXT's rule says the check is due: `task_start UJ_CHECK_BG`, resumed from `idle`;
  the banner when it ends with `E_READY`, nothing on a failure. Otherwise the banner from STATE.TXT's `ready`.
- U: its own screen, `task_start UJ_UPDATE` (check, plan, room, fetch, commit, apply), the progress, the end line.
  The progress line is `upd_text` (a text of part 11, 0 for none), `upd_at` ` of ` `upd_of`, which PLAN, PLAN2 and APPLY
  keep up as they go; while the objects are fetched it is their bytes (`upd_done` + `upd_got` of `upd_staged`).
  At the line's end a sign turns twice a second for as long as the task comes back (`task_yield`).
- `.nxc check`: `UJ_CHECK` in the foreground, its line. `.nxc update`: `UJ_UPDATE` in the foreground, no list (and
  what the tests run).
- Leaving the list (ENTER on a game, BREAK, SPACE) with the task running: `task_stop` first.

## Tests

Helpers: `tests/nxc_harness.py` (`trap()` to stand in for a routine, power cuts by `fail`, MUL D,E by `mul_at()`),
`tests/upd_build.py` (NXC built with a test key: never the release key), `tests/fake_esp.py` and `tests/dl_harness.py`
(the chip by time), `tools/upd_test_site.py` (a test-key NXCT and a signed site served on this computer, for a Next).
A run with the real NET over the timed chip is slow on the harness (every look at the UART is a call into Python):
keep such tests few and their waits short.

- crypto: each slot B part on `tests/crypto_harness.py`, at 0x4000, against hashlib and `nxc_sign.next_verify`
  (genuine, every byte of the signed part changed, every byte of the signature changed), with the frame interrupt
  firing; the time of the worst `v_step`.
- net: `tests/nxc_harness.py`'s fake ESP grown to serve a site folder with ranges, pieces of any size, a connection
  that ends at any byte, a quiet answer, a 200 to a Range, a wrong Content-Range, chunked, 404; bytes delivered by
  time at 115200 into a 512-byte receive buffer that drops what overflows, so the 40 ms rule is tested, not assumed.
  The fetch's result on the card byte for byte as `tools/nxc_update_ref.py`'s `fetch_part` leaves it.
- main: the whole update on the harness against `tools/nxc_update_ref.py` with power cuts at every card write, as
  `tests/test_nxc_update_ref.py` does it to the reference.
