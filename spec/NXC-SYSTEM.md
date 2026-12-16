# How the NXC files fit together

**Status.** What NXC supports on 2026-12-16, and what is being built. Each file's format is in its own document:
[NXC-FORMAT.md](NXC-FORMAT.md) (the patch), [NXCR-FORMAT.md](NXCR-FORMAT.md) (the recipe) and
[NXB-FORMAT.md](NXB-FORMAT.md) (the scenery pack, 1.0). [CHANGES.md](CHANGES.md) records each change.

## The files

A game's patch is a meal. The player gets the meal; anyone with the recipe and their own copy of the game can take it
apart and make their own.

| File | Part | What it is | Read by | Reaches the player |
| --- | --- | --- | --- | --- |
| `Game.nxc` | the entrée | The patch: what a build adds to the game, unlocked only by the player's own copy of the game. | The loader on the Next, `tools/nxc.py`, NXC Card Builder | Yes |
| `Game.nfo` | the menu card | The patch's notes: the exact game file it needs, its options and cheats, how it was tested, who made it. | Players, NXC Card Builder | Yes |
| `Game.nxcr` | the recipe | Where everything the patch adds lives, and how to take it out and put it back. | NXC Workbench, `tools/nxcr_preview.py`, `tools/nxcr_check_release.py` | No: it stays beside the patch in this repository |
| `Game.nxb` | the garnish | The patch's painted scenery, in a file of its own beside the patch. | The game, told where it is by the loader | Yes, beside its patch, once a released patch has one: none does yet |
| ingredients | the ingredients | What is the same for a game on every machine NXC supports. | Each machine's tools | No |

All of a patch's files share its stem: `Game.nxc`, `Game.nfo`, `Game.nxcr`, `Game.nxb`. None of them holds the game.

## Make and unmake

A recipe works both ways.

- **Make:** the recipe, the ingredients and the player's own original give the `.nxc` and its `.nxb`.
- **Unmake:** the recipe, the `.nxc` and `.nxb`, and the same original give back every ingredient.

Taking everything out and putting it all back unchanged rebuilds the same files, byte for byte. A contributor who
changes an ingredient and puts it back gets their own version of the patch, with a new recipe revision, and anyone can
continue from there.

## Every machine has its own meal

A patch changes one machine's version of a game, and its recipe maps that version, so each machine has its own `.nxc`
and `.nxcr`. What is the same on every machine is shared as **ingredients**: the game's ID, its cheats by name, credits,
painted art, palettes, fonts, text and music. The INGREDIENTS standard (0.2, signed 2026-12-15) defines them. It is
kept, with its test vectors and the shared catalogue, in the private `nxc-common` repository.

- **The first machine to do a game** assigns its game ID (`<slug>-<year>`, never changed), does the creative work,
  puts its ingredients in `nxc-common` and builds its own patch.
- **The next machine** builds its own recipe and pulls in only what matches exactly: a painting whose original figure
  has the same frame-shape hash as one of its own, a translation whose normalized source text is identical, cheats by
  name only (each machine finds and tests its own). It makes the rest itself, puts back what it made new, and builds
  its own patch.
- **Nothing derived from a game** (its pixels, text or music, or paintings over them) is published outside the private
  repository, except locked inside a patch to the player's own copy of the game. Metadata (IDs, hashes, references) and
  wholly original work may be public.

## What a recipe explains

Everything in the meal. Every asset a `.nxc` or `.nxb` adds or changes, every option and cheat, and every change to
the game's code is in the recipe, and every asset can be taken out and put back. [NXCR-FORMAT.md](NXCR-FORMAT.md),
"What a recipe explains", has the rule and the check before shipping.

## What is supported, 2026-12-16

| Piece | Status | Notes |
| --- | --- | --- |
| `.nxc` (`NXC1`) | Supported | The loader (the `.nxcload` dot command and NXC Games), `tools/nxc.py`, the release and the update over Wi-Fi, NXC Card Builder. 156 released patches. |
| `.nfo` | Supported | Beside every released patch. The release and the update over Wi-Fi carry it. |
| `.nxcr` 1.0 | Supported for contributors | Beside every released patch (156). The released recipes list 1,202 assets: all can be exported to look at, 6 can be edited and rebuilt (The New Zealand Story's five world sheets, Chuckie Egg's font). The Where Time Stood Still contributor release has its own recipe with 105 editable assets. NXC Workbench 0.1.0 reads recipes. The release does not put recipes on the card. |
| `.nxb` 1.0 | Frozen 2026-12-16; test builds only | A change to the layout is a new version. Test builds of 3D Stock Car read their pictures from a `.nxb` on a ZX Spectrum Next (KS3). The patch's keys for its pack and the loader's check are in: since loader 26.12.16 the `.nxcload` dot command checks the pack at the menu, shows `[N/A]` with the reason when it is missing or does not fit, and writes the pack's path into the game. That loader is tested in the test harness and end to end in OverSpec under NextZXOS, not yet on a Next. The release (`tools/make_release.py`, which refuses a missing, damaged or mismatched pack), `INSTALL.NEX`'s INSTALL and UPDATE, `tools/setup_card.py` and the update over Wi-Fi carry a patch's `.nxb` beside it: tested in the test harness, and INSTALL and UPDATE end to end in OverSpec under NextZXOS with 3D Stock Car 1.2 in a test release that was not published. NXC Card Builder leaves it alone. Not yet: a released patch with a `.nxb`, the update over Wi-Fi with one tried on a Next or in an emulator, NXC Workbench reading them, and a recipe describing their entries. |
| Ingredients (INGREDIENTS 0.2) | Standard signed; repository created | `tools/` neither writes nor reads ingredients yet. |
| "The recipe explains everything" | Rule from 2026-12-16 | New and updated patches meet it before they ship. Older patches meet it as each is next changed. |

## Being built

1. **The loader and `.nxb`:** in loader 26.12.16, still to be tried on a Next.
   - The patch names its pack with one new `INF1` key, `nxb=GAME_ID FITS CHOICE BANK:OFFSET`.
   - The `.nxcload` dot command's menu checks the pack's header and size. When the pack is missing or does not fit,
     the option shows `[N/A]` and its help gives the reason.
   - When the option is on, the loader writes the pack's path into the game, so the game finds the pack from `c:/tmp`.
   - Tested in `tests/test_nexclash_nxb.py`, and end to end in OverSpec under NextZXOS with 3D Stock Car.
2. **The first patches with a `.nxb`:** 3D Stock Car Championship, La Abadía del Crimen and Green Beret, then the
   other patches with painted scenery.
3. **NXC Workbench** reading `.nxb` files. The release, `INSTALL.NEX` and the update over Wi-Fi carry them (above).
4. **Recipes that explain everything** for each patch as it changes, and recipe entries for `.nxb` contents.
5. **Ingredients:** `tools/` writing a patch's ingredients when it is unmade, and reading them when a game is made a
   second time.
