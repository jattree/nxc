# Format changes

Each change to the `.nxc` format or to what a reader writes, newest first, so that every reader (the dot command, `tools/nxc.py`,
OverSpec's) can keep in step. Each entry says what changed, what a reader needs (an `OPT1` level or flag bit, or nothing),
whether a stub binary or its hand-off changed, and which test vectors cover it. The vectors in `tests/vectors` carry their
own made-up games, so a reader can be checked without anyone's game files; `tests/test_vectors.py` checks them against
`tools/nxc.py`.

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
