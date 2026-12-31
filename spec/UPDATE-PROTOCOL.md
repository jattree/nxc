# NXC updates over Wi-Fi, protocol version 1

**Status: version 1, made 2026-11-30. The computer's side is built and tested: `tools/make_release.py` (the file
list), `tools/nxc_sign.py` (keys, signing, Ed25519), `tools/pages_site.py` and `.github/workflows/pages.yml` (the
site), and `tools/nxc_update_ref.py`, the reference client. The Next's side is built (`spec/UPDATE-PARTS.md`: NET,
HASH, VER1, VER2, CHECK, PLAN, PLAN2, APPLY in c:/dot/NXC) and checked against the reference on the Z80 harness,
card for card, with a power cut at every card write. On real hardware so far: the owner's KS3 fetched 1.1 MB from
updates.fogjaw.com at 11.5K a second with nothing lost (DLTEST). In OverSpec: the check, against a site on the same
computer signed with a test key. Still to run on the KS3: the check and U.**

The goal, in the owner's words: "we dont want people to get stuck on old versions. so we need to make the update as
simple and automatic as possible."

## What the player sees

1. **NXC Games opens** and shows its list at once, as now. On a Next with Wi-Fi, once a day (below, "The daily
   check"), it asks the updates site, quietly and in the background, whether there is a newer release. A failed
   check says nothing and is tried again at the next open.
2. **If one is waiting**, a banner says what is in it: `Update ready: 3 games, launcher. Press U`.
3. **U** shows what it will fetch and about how long that takes, then fetches only the files that changed, checks
   every one, and swaps them in. A dropped connection or BREAK loses nothing: U again goes on from where it stopped.
   A power cut never leaves a broken card: nothing on the card changes until every new file is on it and checked,
   and from then on a journal lets the next start finish the job.
4. **The launcher itself** is replaced last; the new one is the one that opens next time.
5. **No Wi-Fi**: INSTALL.NEX from the release zip, as now. Either way the card ends the same, file for file, with the
   same record (`c:/nxc/INSTALLED.TXT`).

## The parts

| Where | What | Status |
|---|---|---|
| GitHub's environment `release`, and the owner's computer | the private key; signs each release's announcement once the owner has approved it ("Signing a release") | `release.yml`, `tools/nxc_sign.py` |
| GitHub Actions | makes a release of each push to main that changes one, lays out the site, publishes it on GitHub Pages | `release.yml`, `cut_release.py`, `pages.yml`, `pages_site.py` |
| http://updates.fogjaw.com | plain HTTP (GitHub Pages, HTTPS not enforced on purpose: the Next's Wi-Fi chip cannot do TLS) | live |
| The launcher, c:/dot/NXC | the daily check, U: downloader, verifier, apply, recovery | to build (Z80) |
| `tools/nxc_update_ref.py` | the same rules in Python, the reference for the Z80 code | built |

## Trust

The site is plain HTTP, so anyone on the path (a Wi-Fi network, an ISP, a DNS answer) can change what the Next
receives. What arrives is therefore never trusted for what it says, only for what it can prove:

1. **The announcement** (`nxc/u1`) is signed with Ed25519 (RFC 8032). The launcher holds the 32-byte public key.
   Without the private key nobody can make an announcement the launcher accepts.
2. **It names one file list** (`FILES.TXT`) by length and BLAKE2s-256 (RFC 7693, 32 bytes).
3. **The list names every file** of the release by length, CRC-32 and BLAKE2s-256. A file is used only if its hash is
   the list's.

So every byte the client writes to the card is the signer's. That covers the patches, the games index and the clips,
**the loader** (`dot/NXCLOAD`), its hand-off (`nextzxos/NXCHAND.BAS`), **the launcher** (`dot/NXC`), the nxc
folder's README, and also the files of the release folder that never go on a card: **INSTALL.NEX**, RELEASE.TXT,
KNOWN.TXT and README-INSTALL.txt (kind `r` in the list). So a PC tool, or a later Next, can check an INSTALL.NEX
against a signed release too (`nxc_sign.py verify ANNOUNCE --pub KEY --release DIR` checks a whole release folder).

**Rollback.** Each announcement has `seq`, the UTC time it was signed. The client keeps the largest seq it has seen
from a genuine announcement and refuses a smaller one, so an old genuine announcement cannot be replayed to take a
card back to old files.

**What it does not do.** HTTP shows what is fetched. Someone on the path can block the site, or keep serving the
announcement of today forever (a freeze), and with no reliable clock the Next cannot tell. The launcher says "No answer"
then; it never says "Up to date" without a genuine announcement. A compromised signing key can ship anything,
including a launcher: the remedy is a new key in a new launcher installed from a zip (INSTALL.NEX), whose download over
HTTPS from GitHub is then the root of trust, as it is for the first install anyway.

**Key rotation.** The launcher holds the key, and the launcher is updated by this protocol: to move to a new key, sign
a release whose launcher holds the new key with the old key. After that update the card trusts only the new key.

**Allowed places.** Even a genuine list may only put files under `nxc/` or at the three paths INSTALL.NEX writes
(`dot/NXCLOAD`, `nextzxos/NXCHAND.BAS`, `dot/NXC`), with plain printable ASCII names, no `..`, no empty part, no
`\ : * ? " < > |`, at most 240 characters. The client refuses a list that breaks any of these.

## The announcement: `nxc/u1`

Exactly 289 bytes, ASCII, CRLF lines, every field fixed in width so a Z80 can take each at its offset:

| Offset | Bytes | Line |
|---:|---:|---|
| 0 | 14 | `NXC update 1` |
| 14 | 20 | `seq YYYYMMDDHHMMSS`: when it was signed, UTC; a later announcement always has a larger one |
| 34 | 28 | `release DATE SHORT`: the release id as RELEASE.TXT's first line has it, such as `2026-12-04 abcd123` |
| 62 | 83 | `files SIZE HASH`: FILES.TXT's length in 10 digits and its BLAKE2s-256 in 64 lower-case hex digits |
| 145 | 10 | `needs NN`: the lowest client level that can install it, 2 digits: `01` or `02`, below |
| 155 | 134 | `sig SIG`: the Ed25519 signature of bytes 0 to 154, 128 lower-case hex digits |

Anything else (another length, a byte out of place) is not an announcement. `needs` is the escape hatch: a client
below it says `A new release needs INSTALL.NEX` and fetches nothing. The client never changes browser.cfg or
enMenus.cfg, so a release that needs something only INSTALL.NEX does (a new browser.cfg line, a new menu item, a new
place on the card) is signed with a level above every client's.

| Level | Clients | Takes |
|---|---|---|
| `01` | the launchers of 2026-12-03 to 2026-12-20 | no release with another launcher in it, so none any more (below) |
| `02` | the launchers after them | 8,192 lines and 2 MB of FILES.TXT; as many files on the card as its memory holds |

**Every release is signed `needs 02`** (`nxc_sign.NEEDS`). A level 01 launcher renames its own file while NextZXOS has
it open, which NextZXOS refuses ("The launcher's own file", below): the update's last step fails, at that update and at
each open after it, and the launchers of 2026-12-07 and 2026-12-08 then do not open. So those cards are brought up to
date by INSTALL.NEX once, which also clears an update that was left so; from then on they update over Wi-Fi.

## The file list: `nxc/DATE-SHORT/FILES.TXT`

ASCII, CRLF lines (`make_release.files_list`):

    NXC files 1 2026-12-04 abcd123
    HASH CRC SIZE c PATH        each file RELEASE.TXT lists, in its order
    ...
    HASH CRC SIZE r PATH        INSTALL.NEX, README-INSTALL.txt, RELEASE.TXT, KNOWN.TXT

HASH is BLAKE2s-256 (64 hex digits), CRC the CRC-32 (8 hex digits, as RELEASE.TXT and the record have it), SIZE the
length in decimal (at most 10 digits), then `c` (the file goes on the card, PATH from the card's top) or `r` (in the
release folder only). The `c` lines are RELEASE.TXT's lines with the hash added, so the record the client writes is
taken from them. At most 8,192 lines after the first (1,024 for a client of level 01). The release of 2026-12-28 has
649 lines and 99,313 bytes.

## A release from main

`.github/workflows/release.yml` runs on each push to main. It builds the release folder; if its files are the ones the
newest release published has already (the second part of a release's id is made from them), it stops. Otherwise it runs
every test and asks the owner; once approved it makes a GitHub Release (tag vYYYY.MM.DD, then .2, .3 and on in the same
day; its notes from `patches/manifest.tsv` against the last release's), signed, and has `pages.yml` lay out the site
from that tag. So the list the Next reads, FILES.TXT, is what main's `patches/` holds. A merge that comes while a
release waits or is being made takes its place: only the newest main is ever asked about. A commit that is older than
the newest release published is refused, and so is a site whose announcement would go back in time. If a release was
published but its site was not laid out, the next run of `release.yml` does that, with nothing to approve.

A release main cannot make fails there and changes nothing a player sees: a stale INSTALL.NEX, a list the launcher
would not show whole (`make_release.check_fits`), a test that does not pass.

## The site

Laid out by `tools/pages_site.py` from the release folder the workflow builds:

| Path | What | Changes |
|---|---|---|
| `nxc/u1` | the signed announcement | each signed release |
| `nxc/o/H16` | each file of FILES.TXT by the first 16 hex digits of its BLAKE2s-256 | never: the same bytes, the same name |
| `nxc/DATE-SHORT/FILES.TXT` | the list | never |
| `nxc/DATE-SHORT/RELEASE.TXT` | for `.nxc check` of the launchers of 2026-12-02 and before | never |
| `nxc/latest` | those launchers' check: the current id, files, bytes; `tools/cut_release.py` reads it too | each release |
| `test/hello.txt` | a fixed small file, for proving a Next can reach the site | never |

**Only what changed is fetched**: a file that did not change between two releases has the same hash and so the same
object name, and the client already has it on the card (the record says so).

**The switch is atomic.** Only `nxc/u1` and `nxc/latest` ever change; every other path, once published, always has the
same bytes. GitHub Pages swaps a whole deployment at once, so the new announcement and its objects appear together.
Its CDN caches each path for up to 10 minutes (`Cache-Control: max-age=600`), so a Next can read the old `u1` for a
while after a deploy: `pages_site.py --previous http://updates.fogjaw.com` therefore carries the last signed release
(its FILES.TXT, RELEASE.TXT and objects, each checked by hash against its own signed `u1`) into the new site for one
more release. Hosting elsewhere: upload `nxc/o/` and `nxc/DATE-SHORT/` first, `nxc/u1` and `nxc/latest` last.

**Checked on the live site** (2026-11-30): `Range: bytes=5-14` gives `206 Partial Content`, `Content-Range: bytes
5-14/43` and a Content-Length; a plain GET gives 200 with a Content-Length and no chunked encoding. Each answer's
header is about 700 bytes.

**No game file reaches the site**: `pages_site.py` refuses a release folder holding any file RELEASE.TXT and the four
release files do not name, or any file with a game's extension, before it writes anything; `make_release.py` already
refuses to build such a folder (`tests/test_pages_site.py` checks this repository's own release, file by file).

## Signing a release

`tools/nxc_sign.py keygen` makes the key pair: the private key in `~/.config/nxc/release-signing.key` (mode 600, its
folder 700; refused inside any git work tree; never over an existing file; never printed or logged), the public key
printed as 64 hex digits. The public key goes in the repository as `keys/release-public.txt` and into the launcher.
`.gitignore` keeps `*.key` and `release-signing*` out of the repository, and a test checks nothing tracked holds a key.

**Where the private key lives** (decided 2026-12-28): in the secret NXC_SIGNING_KEY of GitHub's environment `release`,
with the owner's own copy on the owner's computer. The environment gives it only to a job on main that the owner has
approved: `release.yml` stops before the job `release` and asks. So a merge alone reaches no Next, whoever made it. The
key is no secret of the whole repository, so no other job can read it. If it is missing the job fails there, and
nothing is published.

A release that waits for approval is dropped when a later merge asks in its place, when it is rejected, or after 30
days.

**By hand,** if the workflow cannot sign: make the release (tag and zip) and, in a clean checkout of its tag,

    python3 tools/make_release.py build --no-zip --sign ~/.config/nxc/release-signing.key
    gh release upload TAG build/nxc-update.txt
    gh workflow run pages.yml --ref TAG                # the workflow builds, checks and publishes

The workflow builds the release again from the tag and lays out the site only if the uploaded announcement signs that
very build (same FILES.TXT, byte for byte); otherwise it fails and the site is not changed. The build is reproducible
(the date is the commit's, KNOWN.TXT comes from the history), so a clean checkout of the tag on the owner's computer
gives the same list.

Until a public key is in the repository, the workflow publishes the site as before, without `nxc/u1`.

## On the Next: `c:/nxcupd`

Everything the client keeps is in its own folder at the card's top, outside `c:/nxc`, so that the scans of `c:/nxc`
by INSTALL.NEX's jobs and by the launcher never see it (INSTALL.NEX sees to it apart: "INSTALL.NEX and `c:/nxcupd`",
below). Names are 8.3.

| File | What |
|---|---|
| `STATE.TXT` | the check's state (below) |
| `U1.TXT` | the last genuine announcement: the same bytes again need no new verify |
| `FILES.TXT` | its list, checked against it |
| `KNOWN.TXT` | KNOWN.TXT, only if a file needed it (below), checked against the list |
| `HHHHHHHH.PRT` | a file being fetched: the first 8 hex digits of its hash, upper case |
| `HHHHHHHH.OBJ` | a fetched file, whole and checked |
| `RECORD.STG`, `NEWS.STG` | the record and NEWS.TXT the update writes |
| `PLAN.NEW`, `PLAN.TXT` | the plan, being written, then committed |
| `DONE.TXT` | one byte for each step of the plan taken |

A small file of the client's own (STATE.TXT, U1.TXT, FILES.TXT) is never written in place: it is written whole as
`NAME.NEW`, then `NAME` renamed `NAME.OLD`, `NAME.NEW` renamed `NAME`, `NAME.OLD` deleted; a reader that finds no
`NAME` takes `NAME.OLD`. (NextZXOS's F_RENAME refuses a name that is there, so a rename cannot replace a file.)

## The daily check

The Next may have no clock, so "once a day" is:

- **With the RTC**: if M_GETDATE answers and the year is 2026 to 2099, once a date: the check is due when STATE.TXT's
  `day` is not today.
- **Without it**: every 4th open. Each open adds one to `opens` in STATE.TXT; the check is due when that makes 4.
- **Always** on a card with no STATE.TXT, and whenever the player presses U or runs `.nxc check`.
- **A check that fails** (no Wi-Fi, no answer, not genuine) changes neither `day` nor `opens`, so the next open tries
  again. A check that gets an answer sets `day` to today (or `0000-00-00`) and `opens` to 0.

STATE.TXT, ASCII, CRLF lines:

    NXC update state 1
    seen 20261204153000                     the largest seq of a genuine announcement (rollback)
    day 2026-12-04                          the clock's date of the last check, or 0000-00-00
    opens 0                                 opens since the last check, with no clock
    ready 2026-12-04 abcd123 3 1 0 2 1234567    or "ready -": release, games, launcher, loader, clips, bytes

`ready` holds what the banner says, so an open with no check due shows the banner without the network; but not when
the record already has that release or a later one (an INSTALL.NEX since: its UPDATE does not touch STATE.TXT), read
from the record's first line alone.

**The check**, in the background (between key reads, as the launcher's other background work, never before the list):

1. No record (`c:/nxc/INSTALLED.TXT`): no check. The record must be a record (`NXC installed DATE SHORT`).
2. GET `/nxc/u1`. Not 289 bytes of the form: `The update is not genuine`. The same bytes as `U1.TXT`: already verified.
   Otherwise verify the signature (seconds: below, "What it costs"), in slices between key reads; on failure, the same
   line and nothing kept. A seq below `seen`: `The site offers an older update`.
3. Its release the record's, or of an earlier date than the record's: up to date, no banner.
4. `needs` above the client's level: the line `A new release needs INSTALL.NEX`, no banner.
5. Otherwise GET `/nxc/DATE-SHORT/FILES.TXT` (unless `FILES.TXT` in the folder is already it), check length and hash,
   keep it. The banner counts, against the record alone (nothing else on the card is read): **games**, the folders of
   `nxc/` (not one starting with `_`) with a file new, changed (another CRC or size) or gone; **launcher**, `dot/NXC`
   changed; **loader**, `dot/NXCLOAD` or `nextzxos/NXCHAND.BAS` changed; **clips**, any file under
   `nxc/_games/show` changed or gone; and the bytes of the files new or changed.
6. Write STATE.TXT.

The banner: `Update ready: ` then what applies of `N game(s)`, `launcher`, `loader`, `clips`, then `. Press U`; or
`Update ready. Press U` if none applies. U's own screen gives the bytes and the time at about 8 kB/s.

## U: the update

`tools/nxc_update_ref.py`, `update()`, step by step.

1. **Recovery first** (as at every start, below).
2. **The check**, always made (above, steps 1 to 5). A card with no `c:/dot/NXCLOAD` says to use INSTALL.NEX. So
   does one that has only the loader's name until 26.12.03, `c:/dot/NEXCLASH`: its NXC line and menu item call
   `.nexclash`, and only INSTALL.NEX changes those.
   For an external library the launcher first matches the ID on the selected card to the boot card's saved
   preference. It checks again when the player presses U and before committing. Recovery requires the paired
   card too. A filesystem error stops the affected step and preserves the committed plan for retry.
3. **The plan**, worked out before anything is changed: exactly what INSTALL.NEX's UPDATE does
   (`tools/setup_card.py`, `update`), with the list's `c` lines as the release.
   - Every file in `c:/nxc` and each folder in it is looked at (F_OPENDIR, F_READDIR; a folder's `.` and `..` are not
     entries), but `INSTALLED.TXT`, `NEWS.TXT` and `LAUNCH.DAT` in `c:/nxc`, the clips, and the loader's build cache,
     the folder `c:/nxc/_cache`.
   - **Folders not looked into** (since 26.12.31). A folder of `c:/nxc` of whose files, the clips aside, the record and
     the new list say the same (each path, size and CRC) is not opened: NextZXOS searches `c:/nxc` for each folder
     opened, longer the more there are (150 ms each on a card with 280, and that was most of the time U took). Its
     files stay in the record. So a file the player has deleted or changed there stays as the player left it until a
     release changes that game, when the rules below hold. INSTALL.NEX's UPDATE still looks into every folder.
   - **Patch ownership.** When the record and the new list agree on the path, size and CRC, and the card file has
     that size, leave it in place without reading it. Before replacing or deleting a recorded file, read its CRC
     and compare it with the record. A local edit is left in place and omitted from the new record. An unrecorded
     file can also be identified when its
     path, size and CRC-32 are those of a file of the list, or of KNOWN.TXT. KNOWN.TXT lists only `.nxc`, `.nfo`,
     `.nxb` (a patch's picture pack, since 2026-12-16) and `nxc/README.txt` (`make_release.history`), so it is fetched (by its hash, from the list's `r` line, 138K today)
     only if such a file is not decided by the record and the list. On a card that has been updated so far, that
     never happens.
   - For each `c` line but the loader's three and the clips: no file there, it is written (new); the player's file
     there, it is left alone and not recorded; nxc's with the same CRC and size, kept; nxc's otherwise, written over.
   - nxc's files that the list does not have are deleted, and a folder that held only those (its entries counted
     before, each new file in it counted back) is removed once empty.
   - **The loader and its hand-off** are swapped in if the card's are not the list's (size, then CRC), whoever put
     them there; **the launcher** the same, as the last step. A `c:/dot/NEXCLASH` left beside the loader (its name
     until 26.12.03; an UPDATE of INSTALL.NEX cut short can leave one) is deleted just after them, as UPDATE deletes
     it, and is not in the record.
   - UPDATE also sees to browser.cfg's NXC line, the main menu's item and the folders `c:/dot`, `c:/nxc` and
     `c:/tmp`; the client does not. On a card whose launcher has the client, INSTALL.NEX has left them as UPDATE
     would, and a release that needs them changed is signed for a level above every client's.
   - **The clips** (`nxc/_games/SHOW.IDX` and `nxc/_games/SHOW/<letter>/NAME.PAK`) are nxc's own, as the loader is:
     each file the record names that the new list has not is deleted; then, if one was, each folder of
     `nxc/_games/SHOW` named `0` or a letter that holds nothing but files so deleted is removed, then `SHOW` if
     nothing is left in it, as UPDATE removes them (a folder removed so is made again by a clip the list writes into
     it); then each clip whose card file is not the list's is written. "Is the list's" trusts the record's CRC when
     the record has the file at the list's CRC and size and the card's size agrees, so tens of MB of clips are not
     read for their CRC.
   - **The loader's build cache**: if the loader or its hand-off is swapped, or a patch file deleted or written, each
     file in `c:/nxc/_cache` is deleted, then the folder if that leaves it empty, as UPDATE clears it.
   - **The record** (`RECORD.STG`): `NXC installed DATE SHORT`, then the `c` lines' `CRC SIZE PATH` for the loader's
     three, the clips, and each file written or kept, in the list's order. **NEWS.TXT** (`NEWS.STG`): `N FOLDER` or
     `U FOLDER` for each game folder new or updated, in the list's order; not written if there are none, or if it is
     the same.
4. **Room**: the card must have, free, the bytes still to fetch, the bytes the steps write, and 128K more; otherwise
   `The card is nearly full: N K more needed`.
5. **The fetch** (below): every file the steps need, into `c:/nxcupd`. **Until this ends, nothing outside
   `c:/nxcupd` has changed.**
6. **The commit**: `STATE.TXT` written first, its `ready` cleared and `seen` the announcement's, so that no banner
   ever offers an update that a start is finishing; then `RECORD.STG` and `NEWS.STG` written, any old `DONE.TXT` and
   `PLAN.NEW` deleted, the plan written as `PLAN.NEW` and renamed `PLAN.TXT`. That rename is the moment the update is
   decided; from then on it is finished, however often the power goes.
7. **The apply** (below), then the clean-up: `PLAN.TXT` deleted first, then every `.OBJ`, `.PRT` and `.STG`,
   `PLAN.NEW`, `FILES.TXT` and `KNOWN.TXT`, and `DONE.TXT` last, so that a cut during the clean-up leaves `DONE.TXT`
   for the next start to clean up again. `STATE.TXT` and `U1.TXT` stay.
8. **The end**: `Updated to DATE SHORT: N new, N updated, N removed. Open NXC Games again`. U is not offered again in
   this run of the launcher.

### The fetch

For each file the plan needs, check any existing `.OBJ` against the signed list's full length and BLAKE2s digest.
Reuse a matching object. Discard a damaged one and stop before committing the plan. A retry recalculates free
space and fetches the object. For files still needed, in the order of the steps:

- The `.PRT` holds what has come so far. None: `GET /nxc/o/H16` (no Range). Some: `GET` with
  `Range: bytes=HAVE-LAST`. Every piece of the body is written to the `.PRT` as it comes.
- A 206 must have `Content-Range: bytes HAVE-LAST/SIZE`. A 200 to a Range (a server that ignores it) is the whole
  file: the `.PRT` is begun again with it. Any other status, a missing Content-Length, or a Transfer-Encoding: the
  fetch stops with that line (404: the site has moved on; U again starts from the new announcement and keeps every
  `.OBJ` whose hash is still wanted).
- A connection that ends early, or no answer in time: the next GET goes on from the `.PRT`'s length. Three in a row
  that bring nothing: `No answer from updates.fogjaw.com`. A `.PRT` longer than the file is deleted.
- Whole: its BLAKE2s-256 (taken as the bytes come, and on a restart again over what the `.PRT` already held) must be
  the list's. Then the `.PRT` is renamed `.OBJ`. If not, the `.PRT` is deleted and the file fetched once more from its
  start; wrong twice: `The site sent a wrong copy of NAME`, and nothing has changed.
- The Next's UART has a 512-byte receive buffer and the ESP-01 has no flow control, so at 115200 the client must read
  it at least every 40 ms: write the card in pieces of 2K or less (about 8 ms each at the 205K a second INSTALL.NEX
  measured), hash in blocks of 64 bytes between reads. Keep the `.PRT`'s length at the end of each whole `+IPD` piece;
  a piece header that is not where one should be means bytes were lost: cut the `.PRT` back to before the last
  piece and go on with a Range. If the ESP's firmware takes `AT+CIPRECVMODE=1` (passive receive, AT 1.5 and later),
  use it: the client then asks for data when it is ready and nothing can be lost.

### The plan: `PLAN.TXT`

ASCII, CRLF lines. It is checked whole before any step is taken: the first line, each step a letter `D`, `C`, `R`
or `S`, its source (`-` for D and R; for C and S a file in `c:/nxcupd`, `HHHHHHHH.OBJ` or `NAME.STG`) and a path of
printable ASCII (at most 240 characters), and `end` last. Anything else is not a plan: `The plan is not one`, and
nothing is taken.

    NXC plan 1 2026-12-04 abcd123
    S 1A2B3C4D.OBJ dot/NXCLOAD
    D - nxc/Old Game (1984)(X)/Old Game (1984)(X).nxc
    C 5E6F7A8B.OBJ nxc/New Game (1985)(Y)/New Game (1985)(Y).nxc
    R - nxc/Old Game (1984)(X)
    D - nxc/_games/SHOW/O/2468ACE0.PAK
    R - nxc/_games/SHOW/O
    C 9C8D7E6F.OBJ nxc/_games/SHOW/N/13579BDF.PAK
    S NEWS.STG nxc/NEWS.TXT
    S RECORD.STG nxc/INSTALLED.TXT
    S 0F1E2D3C.OBJ dot/NXC
    end

A step is a letter, its source in `c:/nxcupd` (or `-`), and a path on the card: the card's own spelling for a file
that is there, the list's for a new one. In UPDATE's order: the loader and hand-off (then a `c:/dot/NEXCLASH` left
beside them deleted), the deletes, the writes, the folders, the clips gone and the clip folders they leave empty,
the clips written, the build cache, NEWS.TXT, the record, and the launcher last. **Every step can be taken again**
from its start, so after a cut the one that was under way is simply taken again:

| Step | What | Taken again |
|---|---|---|
| `D - PATH` | delete the file, if it is there | gone already: nothing |
| `C SRC PATH` | make any folders missing, then write the file (made again over what is there) from SRC | written again whole |
| `R - PATH` | remove the folder if it is there and empty | gone, or not empty (a file of the player's): nothing |
| `S SRC PATH` | swap in whole: SRC copied to `PATH.NEW` (its extension made NEW: `dot/NXC.NEW`, `nxc/INSTALLED.NEW`), `PATH.OLD` deleted if there, PATH renamed `PATH.OLD`, `PATH.NEW` renamed PATH, `PATH.OLD` deleted (for the launcher, kept: see below) | if PATH is already SRC's bytes, only the leftovers are deleted; otherwise all again |

`DONE.TXT` gets one byte after each step. It may lag (written every few steps, to save card writes): steps are safe
to take again. The swapped file should be given the old one's attributes, as INSTALL.NEX does for browser.cfg.

### Recovery: what the launcher does as it opens

Before anything else, every open:

1. `c:/dot/NXC.OLD` there: delete it (the launcher that was replaced last time; it is not the one running).
2. `PLAN.TXT` there: check it whole (not a plan: `The plan is not one`, nothing changed), take its steps from the one
   `DONE.TXT` counts, then clean up. Say `Finishing the update`.
3. Otherwise `DONE.TXT` there: a clean-up cut short (before a commit there is never a `DONE.TXT`): the whole clean-up
   again, so no `.OBJ` is left behind.
4. Otherwise `PLAN.NEW` there: delete it (a plan that was never committed; the fetched files stay for U).

If the card does not take a step (NextZXOS answers an error), the launcher says so for eight seconds or until a key:
`The update could not be finished`, `Card error N: NAME` (or the error's own line, as `The plan is not one`), `INSTALL.NEX, 2 UPDATE, puts it right`. Then the list opens,
since every file is whole, the old or the new. U and the check behind the list are not there in that run, and `.nxc
check` and `.nxc update` end with `Update card error`: another update would write over the plan. The next open tries
the step again. INSTALL.NEX's INSTALL and UPDATE drop the plan (below). The launchers of 2026-12-07 and 2026-12-08 did
not open at all; that of 2026-12-03 went on and said nothing.

The card is then always one of two things: as it was (the cut came before the commit), or as UPDATE would leave it,
record and all (after it). `tests/test_nxc_update_ref.py` cuts the power at every one of the 140 or so changes an
update makes to a small card and at every step of the owner's card's update, opens the launcher again, and checks
exactly that.

### The launcher's own file

The launcher is running from `c:/dot/NXC` (NextZXOS keeps the file open for it, and it reads its parts from it), so
it is never written over. Its step is the plan's last: `NXC.NEW` written, the running file closed, `NXC` renamed
`NXC.OLD` and opened again under that name, `NXC.NEW` renamed `NXC`. If the second rename is refused, the first is
undone the same way, for this file and for every other swap, so the card is as it was before the step. The rest of this run reads its parts from
`NXC.OLD`; the next open runs the new launcher, which deletes it. After a swap U is not offered again in that run, so
`NXC.OLD` is never deleted while it runs.

**The file must be closed first**: NextZXOS renames no open file. F_RENAME gives error 8 ("Access denied"), and the
handle reads on. Measured on 2026-12-28 in OverSpec with NextZXOS 2.09, 2.10 and 2.10a, with a dot command of 48K that
made the launcher's calls: refused with its own file open, done with it closed, and the file read on correctly once
opened again. The launchers of level 01 did not close it (issue 82). Not tried on a Next yet.

The same goes for every file a step writes: F_OPEN to write over an open file gives error 8 too. The launcher keeps
`SHOW.IDX` open once a clip has played, so U closes it first, and opens it again if the list goes on.

**The one window**: between the two renames there is no `c:/dot/NXC`, so a power cut there leaves a card whose NXC
Games item says the command is missing. The window is two directory writes long. Three ways out, simplest first:
`.nxcload` (whenever a `.nxc` is opened from the Browser) renames `c:/dot/NXC.NEW` to `NXC` if `NXC` is missing and
`NXC.NEW` is there (`rescue_launcher()`; `NXC.NEW` is always whole by then); the player can do that rename in the
Browser; or INSTALL.NEX's UPDATE puts the launcher back from the zip.

## INSTALL.NEX and `c:/nxcupd`

INSTALL.NEX (`firmware/inst_upd.asm`) and `tools/setup_card.py`, its model (`drop_update`), see to what an update over
Wi-Fi leaves:

- **INSTALL and UPDATE**, as their first change (every check passed), delete `PLAN.TXT` first, then every `.OBJ`, `.PRT`
  and `.STG`, `PLAN.NEW`, `FILES.TXT` and `KNOWN.TXT`, and `DONE.TXT` last, in `c:/nxcupd`: an offline update
  supersedes an online one that was not finished, which must never then be taken forward over it. `PLAN.TXT` goes
  before anything else changes, so that a cut later in the job leaves no plan for the next open to take over what the
  job has done (deleted at the job's end, a cut just before it would let the next open take the old plan over the
  new release); a cut in the clean-up leaves `DONE.TXT`, and the next open cleans up again (recovery, step 3). It is
  the launcher's own clean-up, with `PLAN.TXT` deleted untaken. They keep `STATE.TXT` and `U1.TXT` (`seen` is the
  rollback guard; `STATE.OLD` too, while it is being replaced) and anything else, such as a test build's `SITE.TXT`
  and the download test's `DLTEST.TXT`. `FILES.TXT` and `KNOWN.TXT` go: they describe an update that was superseded,
  and a check fetches the list again only for a release newer than the card's. They delete the temporary names of the
  swap where they find them: `c:/dot/NXC.NEW`, `NXC.OLD`, `NXCLOAD.NEW`, `NXCLOAD.OLD`, `c:/nextzxos/NXCHAND.NEW`,
  `NXCHAND.OLD`, `c:/nxc/INSTALLED.NEW`, `INSTALLED.OLD`, `NEWS.NEW`, `NEWS.OLD` (`c:/dot/NXC.OLD` is the launcher
  replaced last time, and no launcher runs while INSTALL.NEX does). UPDATE's scan of `c:/nxc` comes before them, so it
  counts one of `c:/nxc`'s left there among the files it left alone. `STATE.TXT` is not rewritten, so its `ready` can
  still offer the release just installed until the next daily check.
- **REMOVE**: if `PLAN.TXT` is there (an update cut short), it says to open NXC Games once to finish it (`Wi-Fi
  update ... cut short`), and changes nothing. Otherwise, as its first change and whatever the answer to deleting the
  patches, it deletes every file in `c:/nxcupd`, then the folder (left if something else, a folder, is in it), and
  those temporary names, as the launcher is gone. A card whose launcher cannot finish the plan (`The plan is not one`,
  or no `c:/dot/NXC`) is taken off by UPDATE first, which drops the plan, then REMOVE.

## Errors and time limits

Every failure is one line, and the card is as it was before the step that failed:

| Line | When |
|---|---|
| `No record: c:/nxc/INSTALLED.TXT` | no record, or not one |
| `nxc is not set up on this card: use INSTALL.NEX` | no `c:/dot/NXCLOAD` (a card with only the old `c:/dot/NEXCLASH` too) |
| `No answer from updates.fogjaw.com` | no Wi-Fi, no connection, no answer in time, three dropped connections in a row |
| `No update available.` | the announcement, `nxc/u1`, answers 404: none is published yet (shown in the launcher's green, as `Up to date` is) |
| `updates.fogjaw.com says N` | a status other than 200 or 206, but 404 for the announcement |
| `The answer came in pieces`, `The answer has no length`, `A wrong range came back` | an answer the client cannot use |
| `The update is not genuine` | the announcement's form or signature |
| `The site offers an older update` | seq below the largest seen |
| `The file list is not the one signed`, `The file list is not one` | FILES.TXT's hash or form |
| `The site sent a wrong copy of NAME` | a file's hash, twice |
| `The plan is not one` | `PLAN.TXT` not of its form (at a start, or at U) |
| `A new release needs INSTALL.NEX: see github.com/jattree/nxc` | `needs` above the client's level |
| `The card is nearly full: N K more needed` | room (step 4) |
| `Stopped: press U to go on` | BREAK during the fetch (what came is kept) |

Waits, in 50 Hz frames as `firmware/net.asm` counts them: an AT command 100 (2 s); a connection 1,000 (20 s) for U,
250 (5 s) in the background; CIPSEND's prompt 250; between pieces of an answer 500 (10 s) for U, 250 in the
background. BREAK stops any wait. The background check gives up silently after any failure and tries again at the next
open. After power-on the ESP takes some seconds to join the network: a background check that finds no IP waits for
the next open.

## Sizes and times at 115200

Each byte on the UART is 10 bits, so 115200 baud carries at most 11.5 kB a second; the Nexus author measured about
7 kB/s into a Next at 115200 and 23 kB/s at 460800. Each request also costs a connection (a few hundred ms) and
about 700 bytes of answer header. Plan for 8 kB/s:

| What | Bytes | Time at 8 kB/s |
|---|---:|---:|
| The daily check, nothing new | 289 + header | 1 to 2 s |
| With a new release: the list too | 53K today | about 8 s more |
| A typical release: a few patches, GAMES.TXT, loader and launcher | 300K to 500K | 40 s to 1 min |
| One clip chunk | 1 to 3 MB (the pack's 64 KiB/s budget, 27 chunks for tens of MB) | 2 to 6 min |
| The owner's next update, 573c08e to a release with all the clips | tens of MB | 30 min to 2 h |

So: **clips dominate**. A chunk is the unit an update fetches, so smaller chunks make smaller updates; this protocol
allows 8,192 files, so the show pack's 27-file limit (set by the first check's 400-line table) could be lifted. For the
first clips on a card, the zip is quicker (INSTALL.NEX's UPDATE), and U's screen should say the time before it starts.
A faster UART (`AT+UART_CUR` and the Next's prescaler, restored after) multiplies all of this, if the KS3's ESP takes
it: to measure on the KS3 (`AT+GMR`, then a 1 MB file at 115200, 460800 and 921600).

Limits the client enforces: the announcement 289 bytes; FILES.TXT at most 8,192 lines and 2 MB; a file at most
9,999,999,999 bytes by its field (the card is the real limit); a path at most 240 characters. The plan's table takes
18 bytes for each file and folder on the Next, its pages taken as it grows, and stops at 24,576 entries. Short of
memory the client says `Not enough free RAM` and has changed nothing. On the harness, 460 games of which 450 changed
need 31 free pages. FILES.TXT itself is fetched whole for each release and hashed at about 4 ms for 64 bytes: a list of
1.4 MB (some 8,000 files) takes 3 minutes to fetch and 90 seconds to hash, behind the list.

## What it costs on the Z80

Measured: the four kernels a verifier and a hash are made of, written in Z80N assembly (`firmware/crypto/`, MUL D,E
for the field), checked against Python on edge and random values, and their T-states counted on the Z80 emulator
(`tests/test_crypto_kernels.py` prints this table; MUL is 8 T-states). The Next's wiki says core 3.0.5 adds a wait
state to every opcode fetch and memory read at 28 MHz; the harness counted those reads, about 23% more, so real time
is about 1.23 times the nominal.

| Kernel | T-states | 28 MHz | With the waits | Code + tables, RAM |
|---|---:|---:|---:|---|
| fe_mul, GF(2^255-19), 32 bytes | 64,786 to 65,905 | 2.35 ms | 2.89 ms | 1,221 + 512, 262 (the four together) |
| fe_sq | 44,283 to 45,392 | 1.62 ms | 1.99 ms | |
| fe_add, fe_sub | 1,480 to 3,021 | 0.11 ms | 0.13 ms | |
| BLAKE2s, a 64-byte block | 114,275 (1,788 a byte) | 15.3 KB/s | 12.4 KB/s | 2,264 + 352, 172 |
| SHA-256, a 64-byte block | 210,221 (3,285 a byte) | 8.3 KB/s | 6.7 KB/s | 3,763 + 256, 331 |
| SHA-512, a 128-byte block | 727,037 (5,680 a byte) | 4.8 KB/s | 3.9 KB/s | 1,947 + 640, 795 |

**The signature: Ed25519.** One verify, as the Next is to run it (`nxc_sign.next_verify`, the same answers as RFC 8032
on every test, counted with `nxc_sign.py cost`): 1624 multiplies, 1246 squares, 1,452 adds and 841 subtracts, then
2 SHA-512 blocks (R, the key and the 155 signed bytes). That is S and k in 4-bit digits from the top, 252 doublings,
a point from a table of 16 multiples of B and of -A (made on a computer, `nxc_sign.next_tables`, 3,072 bytes) after
each group of four, and one inversion at the end; the key is never decoded on the Next.

| | T-states | 28 MHz | With the waits |
|---|---:|---:|---:|
| 1,624 fe_mul + 1,246 fe_sq | 163.6M | 5.8 s | 7.2 s |
| adds and subtracts, 2 SHA-512 blocks | 8.4M | 0.3 s | 0.4 s |
| the rest (the scalar mod L, table copies, the loop), estimated | about 5M | 0.2 s | 0.2 s |
| **one verify** | **about 177M** | **about 6.3 s** | **about 7.8 s** |

Code: the field (1.7K), SHA-512 (2.6K) and the points, the scalar and the loop (about 2K, estimated): about 6K of
code and tables, the two 16-point tables 3K, about 1.5K of RAM. It fits one 8K part with a page for the tables.

It runs once per new release (a `u1` already verified is kept as `U1.TXT` and compared byte for byte), in the
background, in slices between key reads (a field operation is 2 to 3 ms). So about 8 seconds, once, is acceptable.
If it is not:

- **Faster kernels**: judged from the measured code, about 1.25 times for fe_mul and fe_sq
  (unrolled columns, folding in the last columns, one level of Karatsuba): about 6 s with the waits.
- **Bigger tables**: both points are fixed, so a table of every 16^i multiple (signed digits, 8 points each) needs no
  doublings at all: about 909 multiplies and 254 squares, about 2.8 s (3.4 s with the waits), for 96K of tables read
  from the launcher's file.
- **RSA-2048 with e = 3**: two 2048-bit modular multiplications, about 131,000 byte products each at the measured 47
  T-states a product, about 12.5M T-states, under half a second, with a 256-byte key and signature and much less code;
  e = 65537 is 17 of them, about 4 s. Safe only with the padding checked in full (every byte of the expected block
  compared). Kept in reserve: Ed25519 is the smaller, more common and less error-prone choice.

**The file hash: BLAKE2s-256**, not SHA-256: 1,788 T-states a byte against 3,285. At 115200 the UART brings a byte
every 3,500 T-states or so at the 8 kB/s to plan for (2,430 at the wire's limit), and writing it to the card costs
about 137 (205K a second). BLAKE2s, about 2,200 with the waits, fits in the time between bytes, so each file is
hashed as it comes and the hash adds nothing to the download; SHA-256, about 4,040 with the waits, does not fit even
at 8 kB/s and would make every download CPU-bound at about 6.7 KB/s. Tens of MB of clips are hashed in the time they
take to arrive. Kept in RAM across a dropped connection; after a restart the `.PRT` already on the card is hashed
again (about 70 to 80 s a MB at 28 MHz, rare), or the state can be kept beside it (`HHHHHHHH.HST`: the 32-byte state,
the count and the length it covers; used only if that length is not more than the `.PRT`'s). The list itself, 53K, is
about 4 seconds. Python has BLAKE2s in its standard library (`hashlib.blake2s`), so the computer's side needs nothing more.

## What the Z80 side has to build

The launcher's parts after part 2 go from offset 49,152 in 8K parts, read and run as part 2 is (firmware/README.md,
"The file"), so nothing before them moves.

| Part | What | Size | Days |
|---|---|---|---:|
| Check (part 2, changed) | GET `u1` and FILES.TXT, verify, STATE.TXT, the banner, the daily rule (M_GETDATE) | part 2's 8K | 3 |
| Verifier | Ed25519 on the measured kernels: points, tables, SHA-512, the scalar mod L, in slices | about 6K, tables 3K | 5 |
| Hash | BLAKE2s-256 streaming, on the measured kernel | about 2.5K | 1 |
| Downloader | GET with Range, the `.PRT` and `.OBJ`, resume, the `+IPD` reader with its 40 ms rule | about 4K | 4 |
| Plan | the scan (the launcher's own), ownership (INSTALL.NEX's rules), the steps, RECORD.STG, NEWS.STG | about 6K | 5 |
| Apply and recovery | the four steps, DONE.TXT, clean-up, NXC.OLD; run at every open | about 3K | 3 |
| Harness | a fake ESP serving a site folder with ranges; power cuts on the harness's card | | 3 |
| `.nxcload`, INSTALL.NEX | the launcher rescue; `c:/nxcupd` and the temporary names (and `setup_card.py`) | under 1K | 2 |
| Emulators and the KS3 | OverSpec, JNext, then the owner's KS3 against the live site | | 3 |

**About 29 days of one developer's work, say 5 to 6 weeks**, the verifier and the downloader the largest risks: the
first for its time on a real Next, the second for the UART at 115200 with no flow control.

The tests to pass: `tools/nxc_update_ref.py` is the reference, as `nxc_launcher.py` is for the launcher today. The Z80
client on the repository's Z80 harness (a fake ESP serving a site folder, `tests/nxc_harness.py`), with the same
power cuts, must leave the card byte for byte as the reference leaves it; then OverSpec against a site on the
computer, then JNext, then the KS3 against updates.fogjaw.com.
