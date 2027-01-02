# Format changes

Each change to the `.nxc` format or to what a reader writes, newest first, so that every reader (the dot command, `tools/nxc.py`,
OverSpec's) can keep in step. Each entry says what changed, what a reader needs (an `OPT1` level or flag bit, or nothing),
whether a stub binary or its hand-off changed, and which test vectors cover it. The vectors in `tests/vectors` carry their
own made-up games, so a reader can be checked without anyone's game files; `tests/test_vectors.py` checks them against
`tools/nxc.py`.

## Proposed: a packed game file (`TGT1` kind 5, `UNP1`, `TAP2`)

- **What:** a target that is any single file, which the patch's own small unpacker turns into a plain tape
  ([NXC-FORMAT.md](NXC-FORMAT.md), "UNP1 and TAP2").
- **Reader needs:** `OPT1` bit 4, set only when every target is a packed file. In any other patch, a loader that does not
  know the blocks skips them and takes the other targets.
- **The dot command, `tools/nxc.py`:** both do it (`nxc.py add-dump --unpack RECIPE`).
- **Stubs, vectors:** none changed. `tests/test_nexclash_unpack.py` has a made-up packed game.

## 26.12.xx: the check mark (`INF1` `mark`)

- **What:** one optional `INF1` key ([NXC-FORMAT.md](NXC-FORMAT.md), "INF1"), `mark=beta|bronze|silver|gold`: how well
  the patch was checked. It changes no build.
- **Reader needs:** nothing: no level, no flag. A loader that does not know it shows nothing for it.
- **The dot command:** may show it on the game's card after the version (for example `v1.1 beta`, or a small star in
  bronze, silver or gold); nothing is needed for the key to be carried.
- **Tools:** `nxc.py set PATCH GAME mark WORD` (any other word refused).
- **Stubs, vectors:** none changed.

## 26.12.xx: a menu in play (G+H), inside the patch

- **What:** `tools/play_menu.py` adds one bank to a build, and a 3-byte jump to it, that shows the patch's cheats when G and H
  are held in play ([MAKING-A-PATCH.md](../docs/MAKING-A-PATCH.md), "Cheats in play: G+H"). To the format these are a bank
  and patch sites like any others.
- **Reader needs:** nothing: no level, no flag, no new block.
- **Stubs:** none changed. `firmware/nxcplay.bin` is new, and no reader needs it.
- **Vectors:** none changed. `tests/test_play_menu.py`, `tests/test_play_menu_run.py`.

## 26.12.16: a menu without its main line, and a toggle line that reads the other way round

- **What:** two optional `INF1` keys ([NXC-FORMAT.md](NXC-FORMAT.md), "INF1"). `main_line=none`: the menu has no main
  line and the rebuilt NexClash game is always the one that starts. `toggle_on_1` to `toggle_on_4`: a name for the line
  of the toggle of that choice, which then reads `[ ON]` with its set not chosen and `[OFF]` with it. Neither changes a
  build. La Abadia del Crimen 1.1 uses both: no "Colour clash fix" line, and `Music [ ON]`.
- **Reader needs:** nothing: no level, no flag. A loader that does not know them shows the main line and the toggle's
  own name, as before.
- **The dot command:** both keys are read by the pack check's part (`nb_names`), which is now read in for every patch.
- **Tools:** `nxc.py make --no-main-line`; `nxc.py set PATCH GAME main_line none` and `toggle_on_N NAME`.
- **Stubs, vectors:** none changed. `tests/test_nxc_main_line.py`, `tests/test_nexclash_main_line.py` and
  `tests/test_nexclash_toggle_on.py`.

## 26.12.16: the release, INSTALL.NEX and the update over Wi-Fi carry the `.nxb`

- **What:** no change to the `.nxc` format. A published patch whose `INF1` has the `nxb=` line ships its `.nxb` beside
  it, in the release folder, its zip, `RELEASE.TXT` and `FILES.TXT`. `patches/manifest.tsv` gains a fifth column,
  `pack md5`. `tools/make_release.py` refuses a release when a patch's pack is missing, is not the MD5 the manifest
  gives, fails the menu's check against the `nxb=` line (`nxc.py nxb-check`), fails the checks
  [NXB-FORMAT.md](NXB-FORMAT.md) gives tools on a computer (the table CRC, keys ascending, entries in place, every
  entry's CRC-32, the text fields, the zero bytes), or is not the size and SHA-256 the `.nxcr` beside it records; and
  when a patch with no `nxb=` line has a pack MD5 or a `.nxb` beside it. `KNOWN.TXT` lists each `.nxb` an earlier
  release published. `tools/catalogue_add.py add` brings `PATCH.nxb` along with its MD5.
- **On the card:** `INSTALL.NEX` and `tools/setup_card.py` needed no change: every file `RELEASE.TXT` lists in a patch
  folder is checked before any change, copied, updated and removed with the patch, and its game counted once. The
  update over Wi-Fi fetches a `.nxb` as it fetches any file of the list; the reference client
  (`tools/nxc_update_ref.py`) and the launcher's PLAN part (`firmware/upd_plan.asm`) now take a `.nxb` as a file
  `KNOWN.TXT` may know, as they take a `.nxc` or `.nfo` ([UPDATE-PROTOCOL.md](UPDATE-PROTOCOL.md)). NXC Card Builder
  copies only games and leaves the `.nxb` alone.
- **Reader needs:** nothing.
- **Binaries:** `sdcard/dot/NXC` (the launcher, for its PLAN part) and `firmware/INSTALL.NEX`, which carries it, are
  assembled again. The loader and its hand-off are unchanged.
- **Tests:** `tests/test_make_release.py` (`Packs`), `tests/test_catalogue_add.py` (`AddWithPack`),
  `tests/test_nxc_update_ref.py` (`Packs`) and `tests/test_install_jobs.py` (on the Z80 harness, `INSTALL.NEX`
  against `setup_card.py`) each refuse a missing pack, a damaged one and another patch's, and change nothing.
  `tests/test_upd_plan.py` (`test_picture_packs`) runs the launcher's PLAN part against the reference client, and
  `cardbuilder/src/card.rs` (`a_picture_pack_beside_the_patch_is_left_alone`) finds the pack unread and unchanged.
  End to end in OverSpec under NextZXOS, with a test release (not published) holding 3D Stock Car 1.2 and its pack:
  INSTALL on a card with no nxc, and UPDATE on a card set up from release 2026-12-02 f49f0b3, each put the `.nxb`
  beside the `.nxc` the same as the release's, byte for byte, and listed it in the record; the patch menu then offered
  Painted scenery, the loader wrote the pack's path into the game, and the game showed the painted stadium. The
  update over Wi-Fi was run with the reference client against that release on a local site, not on a Next or in an
  emulator.
- **Vectors:** none changed.

## 26.12.16: recipes describe `.nxb` entries; every recipe asset both ways

- **What:** no change to the `.nxc` format. A recipe can list the packs beside its patch (`packs`) and assets whose
  bytes are a pack entry (`nxcr.pack-entry@1`), and keeps assets older tools could not read in `pending_assets`
  ([NXCR-FORMAT.md](NXCR-FORMAT.md), "Pack entries" and "Pending assets"; the schema takes all three). The catalogue
  codecs all import now, and seventeen are new ([NXCR-CATALOGUE-CODECS.md](NXCR-CATALOGUE-CODECS.md)). `tools/nxb.py`
  reads and writes packs; `tools/nxcr_project.py` exports every asset, reads an export back and rebuilds the patch,
  the pack and the recipe; `tools/nxcr_preview.py export` and `import` do it from the command line, and NXC Workbench
  through the same code. `tools/nxcr_check_release.py` checks pending assets too and reports what stays pending.
  A base edit sets `INF1`'s `nex_md5` to the new base build's, and a set keeps its byte under a base edit where an
  asset it owns holds that byte ([NXCR-FORMAT.md](NXCR-FORMAT.md), "Read, import and save"). With one release's
  files, only the assets of the views that name that release are exported, checked and pending.
- **Reader needs:** nothing. The loader never reads a recipe.
- **Stubs:** none changed.
- **Vectors:** none changed. `tests/test_nxcr_codecs.py` checks the NXB 1.0 vector and each codec on the toolkit's
  selfcheck inputs; `tests/test_nxcr_packs.py` checks released kits with the player's originals
  (`NXCR_KITS`, `NXCR_ORIGINALS`).

## 26.12.16: a picture pack beside the patch (.nxb)

- **What:** one optional `INF1` key, `nxb=GAME_ID FITS CHOICE BANK:OFFSET` (single spaces between, decimal numbers),
  right after the menu's lines and ending within the first 252 bytes of the block, names a picture pack beside the
  patch, `<stem>.nxb` ([NXC-FORMAT.md](NXC-FORMAT.md), "INF1", a picture pack beside the patch). The patch does not name
  the codec: `FITS` changes whenever the codec does, and the game's reader checks it at first use. At its menu the dot
  command checks the pack's first 512 bytes and its length against the key (the menu check of
  [NXB-FORMAT.md](NXB-FORMAT.md), "What is checked, and when"): the magic, the major version, the sizes, the header's
  CRC, the length, the machine, `game_id` and `fits`. The toggle `CHOICE` names reads `[N/A]`, with its help saying why,
  when the pack is missing or fails. When it passes, after the output's CRC, it writes the pack's absolute path into the
  256 bytes at `BANK:OFFSET`: on ENTER with the toggle on, and always in the `.nex` that carries its menu (whose bytes
  are then the bare build's but for those 256). Its build cache puts them back to zeros for its CRC, and writes the path
  again at each start. A packed `.nex` writes that bank whole. `Reserved: L2B1` is superseded by the pack and never to
  be used. The dot command also finds the screen-and-banks place of a chosen POKE in its cache by the banks the file
  lists (it had counted from the position in `.nex` order among banks 0 to 7).
- **Reader needs:** nothing: no level, no flag. A loader that does not know the key offers the toggle as any toggle and
  writes no path, and the game then shows its own scenery. A patch without the key gives the same menu and files as
  before, byte for byte.
- **Tools:** `nxc.py set PATCH GAME nxb VALUE` sets the key, with its checks; `nxc.py nxb-check PATCH.nxc [PACK.nxb]`
  runs the menu's check; `nxc.py PATCH GAME --pack-path PATH` writes the path as the dot command does; listing a patch
  and `tools/make_nfo.py` name the pack.
- **Also:** [NXB-FORMAT.md](NXB-FORMAT.md) is 1.0, frozen 2026-12-16: a change to the layout is a new version. Its
  checks are as above for the menu; the game checks the header's codec at first use.
- **Stubs:** none changed.
- **Vectors:** none changed; `tests/test_nexclash_nxb.py` runs the dot command against made-up packs.

## 26.12.16: how the files fit together; recipes explain everything; the `.nxb` draft

- **What:** no change to the `.nxc` format. [NXC-SYSTEM.md](NXC-SYSTEM.md) is new: how the `.nxc`, `.nfo`, `.nxcr`,
  `.nxb` and the shared ingredients fit together, and what is supported today. [NXCR-FORMAT.md](NXCR-FORMAT.md) gains
  "What a recipe explains": a new or updated patch's recipe explains everything its `.nxc` and `.nxb` add or change,
  works both ways, and has every asset `editable`. [NXB-FORMAT.md](NXB-FORMAT.md) is new: the scenery pack's layout,
  a draft until it is agreed and frozen as 1.0.
- **Reader needs:** nothing. No loader reads a `.nxb` yet; the patch's keys for its pack come with the loader that
  reads them.
- **Stubs:** none changed.
- **Vectors:** none changed.

## Contributor recipes and the reserved plain-game language profile

- The companion [NXCR standard](NXCR-FORMAT.md) records editable assets, feature ownership and verification. Playing an existing patch still requires only its previously supported inputs.
- The NXC snapshot-output section now specifies language choices, game fonts and print hooks on the reserved plain-game base. The released writer and loaders continue to implement base-1 languages. This clarification allocates no new block and changes no loader level, flags or binary.

## 26.12.05: patch files re-saved with the bank blocks last

- **What:** no format change. `tools/nxc.py` now writes every block but `BNK1` first, each group in its own order, then
  the `BNK1` blocks (`writer_order`, in `seal`, so every writer path does it: `make`, `pak`, `add-dump`, `set`, `credit`,
  `help`, `rules`, `reject`, `import-pok`, `tape-maps`, `tools/mods/rtype_gt.py` and `tools/automap_fix.py`). Every published patch was re-saved in that order with its
  own key and nonce, a new check value. Spec, "File layout" already asked a writer to put a menu's blocks first; until now
  a tool that added a block put it at the end, behind the banks, and a loader's walks for its menu's blocks, which stop at
  what they want, stepped over every bank: R-Type 1.2, whose GT mod blocks came after its 89 banks, made 2,317 file
  calls before its menu, and makes 1,071. `PAK1` and `PKS1` go ahead of the banks with the rest: no walk before the menu
  wants them, and after ENTER the loader notes them in its first walk wherever they are, so their place gains or costs
  nothing, and one rule is simpler for another writer to follow.
- **Reader needs:** nothing. A reader takes any order, and every older loader builds each re-saved patch byte for byte as
  before, with every option.
- **Stubs:** none changed.
- **Vectors:** none changed: the vector patches are an older writer's, on purpose (`tests/test_patch_order.py` checks the
  rule catches them, that every writer path puts them right, and that every published patch is in order).

## 26.12.05: M0's second page as the third page for a chunk

- **What:** the stub decodes a chunk into three 8K pages the build does not use. Until now these were the two pages of
  S1 and the first of S2, the two lowest banks from 8 up, on the Next, that the build does not list, besides M0. With no
  S2, no chunk was the stub's.
  - **The rule.** When there is S1 but no S2, the three pages are 2 x S1, 2 x S1 + 1 and 2 x M0 + 1, M0's second page,
    unless the shadow (the entry bank's 16 bytes below the build's stack that M0 carries) lies in M0's second page, that
    is, unless the build's stack is in its entry bank with SP - 16 (modulo 65,536) from 0xE000 to 0xFFFF. With the shadow
    there, no chunk is the stub's, as before.
  - **No streams in that page.** When at least one chosen chunk meets the terms (the only chunk of the chosen sets on its
    bank, a `BNK1` bank or a bank the `SET3` adds, the set's `PKS1` giving it, not the entry bank, no trainer the menu
    offers on it) and the third page is M0's, M0's second page is given no room for streams. This is decided before the
    layout, so it holds even if the layout then writes every such bank whole; the stub's three pages are then zeros.
  - **Byte 8** of the header is set when M0 is above 47, or when the stub applies a chunk and a bank of its three pages
    is (S2, or S1 when the third is M0's).
  - **Effect:** of the published patches, only Chase H.Q.'s builds change, those with a `SET3` option chosen. They list
    every bank to 109, M0 is 110 and 111 is the only bank left. With `Speed` (or `Orig. pace`) chosen, the packed `.nex`
    is 548,096 bytes, from 1,334,528: 78 banks left out (30 before), 65 chunks by the stub (none before), and of the
    patch's own and the `SET3`'s banks only the entry bank written whole (68 before). In JNext, ENTER to the game with
    `Speed`: 33.7 s before, 18.0 s now; started again, 15.9 s and 11.5 s. Every other published build, with no choice,
    each set, each toggle, the first trainer or all together, on a 2MB or a 1MB Next, is as before. Spec: "A packed
    .nex".
- **Reader needs:** no `OPT1` level and no flag. Patches are unchanged. A reader that writes packed `.nex` files picks the
  three pages, and gives M0's second page no streams, this way to write the same bytes. A file written the old way is
  still a valid packed `.nex`.
- **Stubs:** none changed. `pakstub.bin` maps the three pages at 0xA000 to 0xFFFF and runs from M0's first page alone,
  where its stack, parameters and list are; it maps M0's second page again only after the last bank, for the shadow and
  the hand-off, which writes its 57 bytes there afresh.
- **Vectors:** `vectors_pack.json`: `m0_second_page`, `vector_pack_set3.nxc` on a 1MB Next (highest bank 47, M0 46, so
  only 47 to spare), each choice's bare and packed `.nex`, the stub's pages 94, 95 and 93, and M0's second page all
  zeros with `Enhanced`; `m0_second_page_not_with_the_shadow_there`, a new `vector_pack_set3_high.nxc`, the same game
  with its stack at 0xFFFE, so the shadow is in M0's second page, the pages zeros and no chunk the stub's. The earlier
  vectors are unchanged.

## 26.12.05: `PKS1` for a `SET3`'s chunks on `BNK1` banks, and the stub applies them

- **What:** a chosen `SET3`'s chunks on the patch's own `BNK1` banks are packed too, as a `SET2`'s are.
  - **`PKS1` for a `SET3`.** `tools/nxc.py pak` now writes in a `SET3`'s `PKS1` an entry for each `BNK1` bank its chunks
    are on, as well as for each bank it adds. Such an entry is a `SET2`'s: the bank, the term of the bank with the chunk
    applied XOR its term without, and the CRC-32 of the chunk's stream. A `SET3` with chunks on `BNK1` banks and none on
    the banks it adds now has a `PKS1` too. Entries stay in the order of their banks, at most 112. Spec: "PKS1".
  - **The packed `.nex`.** A `BNK1` bank the chosen `SET3`'s chunk is on is left out on the terms a `SET2`'s chunk has:
    the only chunk of the chosen sets there, an entry for the bank in the `SET3`'s `PKS1`, no trainer the menu offers on
    the bank, not the entry bank, and two banks S1 and S2. Its stream lies in a region as before, the chunk's stream after
    it, and the stub applies the chunk. The bank goes into the CRC by its `PAK1` term XOR the entry's. A `SET3`'s chunk on
    a bank of the game's own (from its snapshot or tape) is still written whole. Spec: "A packed .nex".
  - **Effect,** with the `SET3` chosen: of the 111 chunks the 35 published `SET3` options have on `BNK1` banks, 80 are
    now the stub's. Of the other 31, 28 are on the entry bank, two are Chase H.Q.'s (no two banks for a chunk's pages,
    until the entry above), and one is Space Harrier's bank 13, written whole as no region above it has room. Space
    Harrier Enhanced, whose `SET3` adds one bank and colours 32 of the patch's own, goes from 597,248 bytes packed to
    285,952. Dizzy (the Ultimate Cartoon Adventure) Enhanced goes from 367,872 to 236,800. The 35 options' files are
    10,886,144 bytes in all, from 11,787,264. In JNext, ENTER to the game, first start and started again: Space Harrier
    Enhanced 17.2 s and 3.0 s before, 10.5 s and 4.5 s now (the stub's 30 more chunks each start); the 34 patches with
    their heaviest option, first starts 288.0 s in all before, 255.1 s with both 26.12.05 changes, started again 104.6 s
    and 102.4 s.
- **Reader needs:** no `OPT1` level and no flag. Patches with the wider block build the same files, byte for byte, as
  before, with every reader before this one.
  - The 26.12.04 dot command writes a `SET3`'s chunk on a bank of the base whole before it reads `PKS1` (`pk_head`), so
    it takes from the block only the entries for banks the `SET3` adds. 26.12.04's `nxc.py` does the same (`pak_chunks`
    wants a bank the `SET3` adds).
  - The 26.12.03 dot command and `nxc.py` read no `SET3`'s `PKS1` at all. Earlier readers do not know `PKS1`.
  - OverSpec's reader does not know `PKS1` and skips it.
  - Checked on the harness: the loaders of 26.11.30 (`edc82b6`, whose loader is the one release `91dcf66` carries, CRC
    `8ddfe94c`), 26.12.02 (`518c511`), 26.12.03 (`31a413b`) and 26.12.04 (`f9078f7`), each assembled from its own source
    and run on its own `tests/nexclash_harness.py`, given the 34 published patches with a `SET3` before and after they
    were paked again, every target whose game is to hand (41): with no choice, each set alone (each `SET3` option among
    them), each toggle alone, the first trainer and all together, 167 runs each. Each loader wrote the same file both
    times, byte for byte, and refused nothing. The `apply_enter` of 26.12.03's and 26.12.04's `nxc.py` is the same for
    those patches before and after, 168 builds each.
  - A patch paked before 26.12.05 still builds with the new loader: those `BNK1` banks are written whole, as before.
- **Stubs:** none changed.
- **Vectors:** `vectors_pack.json`, `set3`: `vector_pack_set3.nxc` paked again, its `SET3`'s `PKS1` now with entries for
  `BNK1` banks 9 and 20 (`bnk1` lists them) besides the banks it adds, and its `Enhanced` choices' packed digests (banks
  9 and 20 now left out). `vector_pack.nxc` and `vector_pack_m0.nxc` are unchanged.
- **Patches:** the 34 published patches with a `SET3`, run through `nxc.py pak` again: each `SET3`'s `PKS1` gains its
  `BNK1` banks. `PAK1`, every `SET2`'s `PKS1` and the `SET3`'s entries for the banks it adds are unchanged. Every build is
  byte for byte as before (168 builds checked), and so is every `.nfo` and menu description.

## 26.12.04: `PKS1` for a `SET3`, and the stub applies a chosen `SET3`'s chunks on the banks it adds

- **What:** four changes, so that a chosen `SET3` (usually Enhanced colours) is packed too.
  - **`PKS1` for a `SET3`.** `tools/nxc.py pak` now also writes a `PKS1` block for each `SET3` with a chunk on a bank it
    adds. Its entries are those banks only, never a bank of the base. The bank without the chunk is 16,384 zeros, whose
    term is 0, so an entry's term is the term of the bank as built with the set. The block's form is unchanged.
    Spec: "PKS1".
  - **The stub's order.** For each bank the stub now decodes the chunk, if any, into its three pages first, and then
    the bank's own stream, the zeros and the chunk's bytes. Until now it decoded the chunk last.
  - **A bank a chosen `SET3` adds** is packed when the stub can apply its chunk, on the same terms as a `SET2`'s chunk:
    the only chunk on the bank, an entry in the `SET3`'s `PKS1`, no trainer the menu offers on the bank, and two banks
    S1 and S2. The bank has no stream of its own (list offset 0xFFFF), only its chunk's. It goes into the CRC by its
    `PKS1` term, as it has no `PAK1` entry. A bank a `SET3` adds with no chunk (zeros), and a `SET3`'s chunk on a bank
    of the base, are still written whole. Spec: "A packed .nex".
  - **A bank may hold its own chunk's stream.** A bank of P with no stream of its own whose chunk's stream no region
    opened has room for, and which is at most 16,384 bytes, is opened as a region itself and holds that stream. The stub
    decodes the chunk before the bank, so the stream is read before the bank is written over. The bank is kept in the
    file, so the file is no smaller, but the dot command copies the stream instead of decoding the bank. Spec: "A packed
    .nex", "Where the streams go".
  - **Effect,** with the `SET3` chosen: of the 620 banks the 35 published `SET3` options add, 391 are now the stub's, 47
    of them holding their own chunk's stream. Knight Lore Enhanced goes from 662,784 bytes (bare) to 187,648 packed.
    3D Stock Car Championship with Backgrounds goes from 1,318,144 to 1,268,992, with 23 of its 73 added banks by the
    stub; its other 50 have chunk streams of 16,401 to 16,593 bytes, more than a region holds, and are still written
    whole. Chase H.Q.'s builds leave no two banks for a chunk's pages. In JNext, ENTER to the game, first start and
    started again: Dynamite Dan Enhanced 11.1 s and 2.4 s before, 5.4 s and 2.2 s now; Stock Car with Backgrounds
    35.5 s and 16.1 s before, 33.8 s and 16.7 s now (`.nexload` and the stub take 0.9 s more each start, for the stub's
    23 more banks).
- **Reader needs:** no `OPT1` level and no flag. Patches with the new block build the same files, byte for byte, as before.
  A reader that writes packed `.nex` files packs a chosen `SET3`'s banks and lays the streams out this way to write the
  same bytes.
  - Older readers ignore the new block. The 26.12.03 and 26.12.04 dot commands read `PKS1` only for a chosen set that is
    not the `SET3` (`pk_sets` skips the `SET3`'s slot), so they never decrypt it.
  - `tools/nxc.py` of those dates reads it for a chosen `SET3` (`pks_of`). It finds the form it accepts (1 + 9n bytes,
    banks below 112, each once), and `pak_chunks` then ignores it for a `SET3`.
  - OverSpec's reader does not know `PKS1` and skips it.
  - Checked on the harness: the 26.12.03 and 26.12.04 loaders, given the new made-up `SET3` patch and Dynamite Dan with
    the `SET3` chosen, write what their own `nxc.py` writes, the same file as without the new block.
  - A packed `.nex` laid out the old way is still valid, and the new stub reads it.
- **Stubs:** `firmware/pakstub.bin` changed (806 bytes, was 676). The chunk is decoded before the bank. A byte of the
  bitmap with all bits set copies eight bytes at once. A bank with no stream of its own gets its chunk's bytes and the
  zeros between them in one pass, not zeros first. Its parameters, its list and its hand-off are unchanged. A packed
  `.nex` written before carries its own stub and starts as it did.
- **Vectors:** `vectors_pack.json`. Every packed digest changed (the stub). New: `set3`, with `vector_pack_set3.nxc`,
  the made-up game with Enhanced, a `SET3` adding banks 40 to 45, in place of Red. It has the `SET3`'s `PKS1` in plain
  and four choices; bank 45 holds its own chunk's stream. `vector_pack.nxc` and `vector_pack_m0.nxc` are unchanged.
- **Patches:** the 34 published patches with a `SET3`, run through `nxc.py pak` again so each has its `SET3`'s `PKS1`.
  Every build is byte for byte as before (168 builds checked), and so is every `.nfo`.

## 26.12.04: spare banks keep streams, and a stream goes in the first region with room

- **What:** two changes to where a packed `.nex` puts the streams.
  - **Spare banks.** The packed `.nex` may now keep streams in the build's spare banks. These are the banks from 8,
    below the highest bank the build lists, that the build does not list. M0 is excluded, and so are the two lowest
    others, where a chunk's pages may go. Spare banks are opened as regions after M0's second page and before the banks
    of P, highest first. A stream of any bank may go in a spare bank, because no stream is decoded into one. A spare
    bank that holds streams is listed and written in its own place in `.nex` order.
  - **First region with room.** A stream now goes in the first region opened that has room for it, not only in the last
    one opened. A new region is opened only when none has room. A bank of P is still written whole when the next region
    would be that bank or one below it.
  - **Packing refused.** A build that keeps as many spare banks as it leaves banks out is not packed.
  - **Effect:** R-Type's packed `.nex` goes from 958K, with 21 banks written whole and decoded by the dot command, to
    843K with none written whole. Hysteria's goes from 335K to 319K. Spec: "A packed .nex".
- **Reader needs:** no `OPT1` level and no flag. Patches are unchanged. A reader that writes packed `.nex` files lays
  them out this way to write the same bytes. A file laid out the old way is still a valid packed `.nex`, and the stub
  reads either.
- **Stubs:** none changed. A list entry's page can already name any bank.
- **Vectors:** `vectors_pack.json`. Every packed digest changed. `m0_in_a_bank_not_listed`, with `vector_pack_m0.nxc`,
  now also leaves bank 27 out of the build, so streams are kept in it as a spare bank.

## 26.12.04: M0 in a bank the build does not list

- **What:** M0, the packed `.nex`'s stub bank, is the bank after the most the game needs when the Next has that bank. When
  it does not (a build that needs bank 111, such as R-Type, or a 1MB Next), M0 is now the lowest bank from 8 that the
  build does not list. When the shadow is used, that bank must come after the entry bank in `.nex` order. M0 is written in
  its own place in `.nex` order. The layout is unchanged: M0's second page is the first region, above every bank.
  Spec: "A packed .nex".
- **Reader needs:** no `OPT1` level and no flag. A reader that writes packed `.nex` files picks M0 this way.
- **Stubs:** none changed. `pakstub.bin` already ran from any bank.
- **Vectors:** `vectors_pack.json`, `m0_in_a_bank_not_listed`, with `vector_pack_m0.nxc` (the same made-up game, with
  banks 14, 15 and 21 not in the build, and since the entry above, 27, on a Next whose highest bank is 39, so M0 is bank
  14).

## 26.12.03: the colours line that starts ON (`INF1` `colours_on`)

- **What:** an optional `INF1` key, `colours_on`, 1 to 16 characters, for a patch whose colours line offers exactly one
  set (a `SET2`, not a `SET3`). With it the line takes that name and reads `[ ON]` with no set chosen and `[OFF]` with the
  set chosen. The builds do not change: the set is still the line's state 1. An optional `HLP1` key, also `colours_on`, is
  the line's help under the new name (the `colours` help otherwise). In the menu's description the colours line's string
  for no set chosen (flags bit 3) is the single byte 1, which `menu.asm` with `MENU_LANG` shows this way round.
  Spec: "INF1" (`colours_on`), "HLP1", "The menu" (the description).
- **Reader needs:** no `OPT1` level and no flag. A reader that does not know the key shows `colours_label`'s name the
  usual way round. A writer gives `colours_label` the set's own name (Bubble Bobble: `One colour`), so an older reader
  reads `One colour [OFF]`, which is true.
- **Stubs:** `firmware/nxcstub3.bin` changed (`menu.asm`'s `md_value` reads the byte 1). The description's form and the
  hand-off did not change. `nxcstub.bin` and `nxcstub2.bin` are byte for byte as before.
- **Vectors:** `vectors_pack.json` (`description`, `menu_nex`), with `vector_pack.nxc` and `pack_game.z80`.
- **Patches:** Bubble Bobble 1.0 re-saved with `colours_on=Enhanced colours` and its help. Every build is byte for byte
  as before.

## 26.12.03: the clash-fix-off plain `.nex`'s stub turns DivMMC automap off in NextReg `$0A`

- **What:** the plain `.nex` (spec, "Clash fix off") now clears NextReg `$0A` bit 4 as well as `$06` bit 4. `$0A` bit 4 is
  DivMMC automap from core 3.01.10, and NextZXOS leaves it on. The other bits of each register are kept.
  Spec: "Clash fix off", step 1.
- **Reader needs:** nothing new to read. A reader that writes the plain `.nex` writes the new stub bytes.
- **Stubs:** `firmware/plain_stub.bin` changed (463 bytes, was 453), and so did `tools/nxc.py`'s `PLAIN_STUB`. Its place,
  its header at 0x200 and its hand-off (the tail) are unchanged.
- **Vectors:** `vectors_tape.json` and `vectors_tapeset.json`, `fix off` digests (with `tape.tap`, `tape.tzx`,
  `tapeset_a.tap`, `tapeset_b.tzx`).

## 26.12.03: `PKS1`, and the packed `.nex`'s stub applies a chosen set

- **What:** an optional block, `PKS1`, one for each `SET2` with a chunk on a `BNK1` bank: the stream index in the clear,
  then, encrypted under `PKS1` with that index, a count and 9 bytes for each such chunk (the bank, the term of the bytes
  the chunk changes, and the CRC-32 of its decrypted stream). In a packed `.nex` a bank whose only chosen chunk has an
  entry is left out too. Its chunk's stream follows the bank's stream, and the stub decodes it into two banks from 8 up
  that the build does not list, then writes its bytes where its bitmap says. Spec: "PKS1", "A packed .nex".
- **Reader needs:** no `OPT1` level and no flag. A reader that does not know `PKS1` skips it and writes that bank whole,
  as it did before. `tools/nxc.py pak` adds `PKS1` with `PAK1`.
- **Stubs:** `firmware/pakstub.bin` changed (676 bytes). It now has 10 parameter bytes, the last three being the chunk's
  pages, and its list has 6 bytes per entry (bank, page, stream offset, chunk offset). Its hand-off is unchanged.
- **Vectors:** `vectors_pack.json` (`PKS1` plaintext, and the `Red` and `Smooth` choices).

## 26.12.03: `PAK1` and the packed `.nex`

- **What:** an optional block, `PAK1`: for each `BNK1` bank, its CRC term and its stream's CRC-32. On ENTER with the fix on,
  the dot command writes a packed `.nex`. Each `BNK1` bank that no offered trainer changes (and that is not the entry
  bank) is left out of it, and the bank's stream lies in a bank above it or in M0, whose stub decodes the streams and
  starts the build as `.nexload` would. Every bank a trainer the menu offers changes, chosen or not, is written whole.
  Spec: "PAK1", "A packed .nex". `tools/nxc.py PATCH GAME --bare --packed` writes the same file.
- **Reader needs:** no `OPT1` level and no flag. The bare `.nex` is still a correct output. A reader that writes the
  packed one must write exactly the layout the spec gives.
- **Stubs:** new, `firmware/pakstub.asm` / `pakstub.bin`. Its entry, shadow and hand-off are `nxcstub`'s.
- **Vectors:** `vectors_pack.json` (`PAK1` plaintext, and each choice's bare and packed `.nex`), with `vector_pack.nxc`
  and `pack_game.z80`.
