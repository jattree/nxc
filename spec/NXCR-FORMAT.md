# NXC Contributor Recipe 1.0

**Status.** This is the repository specification for `.nxcr` version 1.0. The [schema](NXCR-1.0.schema.json) defines the JSON structure. The rules below define what the fields mean and what a conforming editor does with them. The [worked recipe](../tests/vectors/vector.nxcr) uses the public synthetic NXC test game. The earlier WTSS prototype reads its own version 1 and 2 JSON recipes. Those numbers belong to that prototype.

## Files a contributor needs

For a contributor release, ship `Game.nxc`, `Game.nfo` and `Game.nxcr` together, and `Game.nxb` when the patch has painted scenery ([NXB-FORMAT.md](NXB-FORMAT.md), a draft). The player can run any existing patch under the [NXC specification](NXC-FORMAT.md). An editor looks for the recipe with the same stem as the selected patch, or lets the contributor select it explicitly. A contributor supplies their own matching original game. The recipe carries metadata, locations and encoding instructions. Game dumps, extracted art, music, dialogue and executable scripts belong outside it.

The editor applies the **selected patch** to the matching original, exports the current assets, imports the contributor's changes and saves a new patch. A contributor who opens a patch with repainted sprites gets those sprites. Opening a derived patch resumes from the saved work. All steps must work offline with the editor and the codecs it advertises.

## What a recipe explains

**Everything in the meal.** Every new or updated patch's recipe explains everything the `.nxc` and its `.nxb` add to
the game or change in it ([NXC-SYSTEM.md](NXC-SYSTEM.md) has the whole picture):

- **Every asset:** sprites, scenery, tiles, palettes, fonts, text, music and effects, and every `.nxb` entry, each with
  what it is, where it lives, what it was made from (`credits`, `catalogue.authoring_references`) and its codec.
- **Every option and cheat**, and **every change to the game's code** as a `feature`: where it patches and what it does.
- **Coverage** `complete` in every category the patch touches, for every view, never left unreported.

**Both ways.** The recipe takes the meal apart and puts it back. With the player's original it exports every asset,
and it imports every asset, changed or not, into a new patch. Every asset in a new or updated recipe is `editable`;
`preview` stays valid in recipes made before this rule (2026-12-16), which reach it when their patch next changes.
Taken apart, the assets are the patch's ingredients: an exporter can write them in the shared INGREDIENTS form, for
the same game on another machine ([NXC-SYSTEM.md](NXC-SYSTEM.md), "Every machine has its own meal").

Recipe 1.0 locates most assets in the reconstructed game's banks. An asset kept in the `.nxb` beside the patch is a
pack entry ("Pack entries" below).

## Encoding, names and versions

Use one UTF-8 JSON object without a BOM. Reject duplicate member names, invalid Unicode and non-JSON numbers. Map keys are case-sensitive stable IDs. A label, filename or translation may change without changing the ID. The file's member order has no meaning. Ordered file lists and span lists are significant. Counts, offsets and indices are integers in decimal.

| Field | Meaning |
| --- | --- |
| `format`, `format_version` | The literal `NXCR` and a major.minor string, initially `1.0`. |
| `recipe_id`, `revision` | A stable ID for this recipe line and a positive integer advanced when the recipe changes. The NXC patch has its own release version. |
| `game` | A stable game ID and display title, with an optional ZXDB entry as digits in a string. Preserve leading zeroes. |
| `targets` | Named releases, each with a machine ID, release description and an ordered list of original files. |
| `engine` | Family identification and independently identified components. A target may override the whole engine record for its release. |
| `views` | Named combinations of original targets, patch options, layout guard and asset coverage. |
| `assets` | The mapped items, their file formats, locations, owners and editing rules. An empty map is valid during discovery. |
| `features` | Optional descriptions of changes to how the game plays, looks or sounds. Each names its NXC owner and affected views. |
| `credits`, `checks` | Contributor roles and verification evidence. Empty lists make no claims. |
| `requires` | Optional list of capabilities required by the whole recipe. Views and assets can also declare local requirements. |
| `packs` | Optional list of the `.nxb` packs the patch reads beside it ("Pack entries"). |
| `pending_assets` | Optional assets in the same form as `assets`, written for tools that may not read them yet ("Pending assets"). |

## Identify the release and engine

Each target file gives its media `kind` (NXC v1 uses `z80`, `sna`, `tap` and `tzx`), byte length and lowercase whole-file SHA-256. Optional `name` and `tosec` strings are catalogue hints. A renamed file with the same bytes matches. For a multi-file release, match every file in the supplied order. Run the patch's normal target and integrity checks too. A recipe may cover fewer targets than the patch accepts. The game ID, ZXDB entry, engine claim and filename alone never select byte offsets.

In `engine.family`, give `status` as `unknown`, `suspected` or `verified`. A known or suspected identity includes a stable `id`, human-readable `name` and `evidence` explaining the observation. Add `variant` when known. A valid first record is:

```json
{"family": {"status": "unknown"}, "components": {}}
```

The components map uses role keys such as `sprite-renderer`, `map-format`, `text-system`, `compression` and `music-driver`. Its values use the same claim structure. Matching a sound driver can identify that component while the engine family remains unknown. Ingress may use claims to suggest codecs. A released asset identifies its codec explicitly.

## Select a view and verify its layout

A view lists its target IDs and chooses base `enhanced` (the NXC main build) or `plain` (the selected original). Each selected NXC set is identified by its stream index, kind and exact name. Resolve all three against the patch, apply NXC option rules, and require the resulting set selection to agree. All unlisted optional sets and trainers are off. A reader must decline a view it cannot materialise under the applicable NXC version. Options, compatibility and memory limits remain governed by NXC.

The view is the game's initial bank image before execution. For an enhanced view use the bare reconstructed build's listed banks after applying its options. For a plain view use only the original RAM banks supplied by the NXC target reconstruction, followed by any supported plain-game sets. Exclude runtime changes and menu, carrier or emulator scratch banks. Layouts with different bank contents or assignments can have separate views.

Check `banks_sha256` as follows:

1. Copy the resulting bank images. A span uses a physical 16,384-byte bank number, a zero-based byte offset and a byte count. Every referenced bank must exist and every span must end within that bank.
2. In the copies, zero the union of the view's `mask` spans. Mask only bytes that may vary through supported edits, including duplicate screen copies and other known derived bytes. Apply the mask to copies used for hashing only.
3. In ascending **numeric** bank order, hash each bank's single unsigned number byte followed by all 16,384 bytes. Use one SHA-256 over the concatenation, with no prefix or padding between banks. Compare the lowercase hexadecimal digest.

The guard tests the bank layout and the fixed bytes the recipe relies on. Other material, such as a separate loading-screen block or patch metadata, needs its own locator and guard in the codec or owner capability. Every editable bank footprint must be covered by its view's mask. If a legal edit is visible in another supported view, that view must mask the affected bytes too. Hashing the released patch itself is useful for evidence but would reject a contributor's next edit as a different release.

## Functional changes and playfields

Use the optional `features` map for smooth camera movement, a timing fix, a replacement soundtrack, an input mode or another identifiable patch feature. A feature's `binding` names the `base` build or an existing set by stream, kind and name. Its `views` list identifies where it is active. All IDs must resolve. A bound set must be selected in every listed view. A base feature applies to the listed base selections. Validate the binding against the actual NXC. Treat the effect classification as a description. Execution and option dependencies come from NXC.

Give the feature a `description` and a `verification` procedure. The latter tells a tester what to check. Record results separately in `checks`. Optional `source` identifies the implementation or build input; a source reference is informational and editors never execute it. List any editable or preview `assets` by stable ID. A feature can have no exposed assets: editing a sprite still preserves camera code. Expose a tuning parameter only when its codec, range and owner are verified.

Catalogue a game's painted backdrop under **playfields**. The NXC menu can still call the option **Backdrops**. A world sheet shared by two supported option combinations can appear once in its canonical view; the feature lists both views and every affected view masks the shared editable bytes. In release checks, exercise the feature alone and with interacting options, and check the output with it disabled. Camera verification distinguishes logical game updates from intermediate display frames.

### Backfilling a released patch

Start with the exact supported originals and the unmodified released NXC. Read target identities, named options, trainers and existing proof, reconstruct each advertised view, and derive its layout hash. Use build sources, engine records or verified extraction to identify individual assets and their owners. Record missing coverage explicitly. Keep historic playtest proof attributed to its original build. A recipe or catalogue update by itself never changes what an old patch runs.

Run the catalogue converter against a patch folder and one or more directories of original games. It requires Python 3 and the `jsonschema` package.

```sh
python tools/nxcr_catalogue.py patches "/path/to/original games"
```

The converter checks original filenames, sizes and the NXC keyed identity, including ordered tape sets. It tries alternate local copies when names collide. It reconstructs the legal enhanced option combinations with trainers off and records plain layouts where the original machine's RAM directly represents them. Multiload launches with extra banks get enhanced views only. A new companion is written only after every target for that patch succeeds. Existing companions are schema-checked and preserved. Use `--dry-run` to run the discovery checks for missing companions without writing them.

The optional `catalogue` object records the source patch fingerprint and version, named sets, trainer numbers and names, option rules, and a digest of the patch's proof block when present. Its `unassessed_categories` lists categories the scanner has yet to investigate. Known categories with no editable or preview entries are recorded in view coverage. Engine identification and editable asset mapping can be added in later recipe revisions.

The [release audit and per-game coverage](../docs/NXCR-CATALOGUE.md) list the verified exports. The [catalogue preview codec reference](NXCR-CATALOGUE-CODECS.md) defines the optional PNG and CSV representations.

## Catalogue assets and coverage

Report coverage **per view and category**. The core category IDs are `sprites`, `masks`, `animations`, `tiles`, `maps`, `playfields`, `palettes`, `hud`, `inventory`, `title`, `menus`, `fonts`, `text`, `translations`, `music`, `sfx`, `trainers` and `options`. A missing category means coverage has not been reported. Explicit values are:

| Value | Claim |
| --- | --- |
| `unmapped` | Known category with no exposed items. |
| `partial` | Some items are exposed. Others may still need research. |
| `complete` | All known items in that category and view are exposed. Each item's access field says whether it can be edited; in a new or updated recipe, every item is `editable` ("What a recipe explains"). |
| `not-applicable` | The category is absent in this view. |

An asset has a stable ID, label, category (`kind`), one view, `editable` or `preview` access, a portable export filename, a versioned codec, parameters and ordered spans. Every listed asset's category must have `partial` or `complete` coverage. A codec can export a sheet containing many poses. Use separate asset IDs for distinct languages or option-specific copies. `language` is an optional BCP 47 tag such as `en`, `es`, `ru` or `pl`. Glyph maps and text limits belong to the asset's codec. A recipe can declare dependencies on a font and on a print routine.

A batch exporter uses `<view>/<kind>/<file>` under the chosen output directory. The schema restricts filenames to lowercase ASCII basenames. Reject colliding destinations and platform-reserved names (including Windows device stems); report the offending asset. Never interpret a recipe-provided name as a command or an absolute path.

`depends_on` lists other asset IDs required to interpret or update the item. References must resolve and dependencies must be acyclic. Shared spans denote aliases and may also occur without a dependency. Validate an asset's codec and owner independently. A codec may expose the footprint through its declared spans or through parameters with documented addressing semantics. A custom owner must define its own guard and its interaction with other views whenever it writes outside the guarded banks. List shared-tile propagation, mask semantics, duplicated data and editing limits in `notes` for the artist. Put enforceable rules and derived writes in the versioned codec contract.

## Read, import and save

An asset belongs to the targets its view names. Opened with one target's original files, a reader exports, imports and checks only that target's assets: another release's are neither exported nor pending there, and a save keeps their entries as the recipe has them. Read all spans from the selected view in declaration order. `owner` identifies where an editable change is recorded. Use `"base"` for the NXC base output and an integer for the stream of one selected set. Never write into an original file. An owner object names a versioned feature and parameters for other storage, for example an NXC trainer definition. A preview has no owner. An unimplemented owner or codec makes that item unavailable for import.

1. Validate the recipe, original, option selection, layout, references, dependencies and codec parameters before using an address. Enforce the codec's size and palette or character constraints on import.
2. Decode current data and compare imports with what this patch currently exports. Merge actual changes to shared storage. Repeated writes of the same value agree. Report conflicting changes together with the assets involved. Treat the edit batch atomically.
3. Save changes in the declared owners. Update derived copies, NXC checksums, option tables and other affected patch structures as required, including `INF1`'s `nex_md5` when the base build changes: the MD5 of the new base build. Preserve unrelated assets, options and compatibility with other advertised targets. If the writer cannot preserve them, decline the save.
   A set stores only the bytes where its build differs from the base build, so a base edit also reaches every byte a set leaves as the base has it. Where such a byte belongs to an asset the set owns (a shared span), the set keeps its byte: write the old value into the set, so its asset is unchanged. Elsewhere the edit shows in the set's views, which must mask it ("Select a view and verify its layout").
4. An unchanged import must produce the input `.nxc` **byte for byte**, including its nonce, block order and proof records. If imported content equals the previous decoded content, reuse its original storage encoding, including padding and alternate compressed representations. For an edited patch, reopen it against the original and verify the intended result before replacing an output file. Prior play-test evidence applies to the build that was tested.

## Pack entries

A patch with painted scenery reads its pictures from a `.nxb` pack beside it ([NXB-FORMAT.md](NXB-FORMAT.md)). The
patch ties itself to the pack only by INF1's `nxb` value (game ID, fits ID, option and reader path), never by the pack's
bytes, so a repaint changes the `.nxb` and leaves the `.nxc` alone.

Each `packs` record describes one pack: `file` (its name as it ships, the patch's stem with `.nxb`), `size`, `sha256`,
`format` (`NXBP 1.0`), `game_id`, `fits` and `codec` as in its header, and `entries`. Each entry gives `key` (eight hex
digits after `0x`), `offset`, `length` and `crc32` (eight upper-case hex digits) as in the pack's table, with `kind`,
`number`, `what` and `sources` describing it. `option`, `path` and `rebuild` say which option shows the pack and how its
builder makes it. An editor finds the pack beside the patch: with one record, the patch's own stem first, then the
record's `file`. It runs the tool checks of NXB-FORMAT.md, and the pack must match the record's size, SHA-256, game ID,
fits ID and codec, or the recipe is not opened.

An asset whose bytes are a pack entry requires `nxcr.pack-entry@1`. Its `spans` list is empty. Its `params` give `pack`
(the record's `file`), `key`, `offset`, `length` and `crc32`, which must agree with the record and the pack's table; the
entry must pass its CRC-32 before the codec reads it. `owner` is the stream of the option that shows the pack, for the
reader's information: the bytes are stored in the pack. Saving a changed entry writes a new pack with the same header
fields, its entries in key order at the same alignment, a new table, table CRC and header CRC, and the next `revision`;
the patch is unchanged. The recipe saved with it records the pack's new size and SHA-256, every entry's new place and
CRC, and the next recipe `revision`. Saved under a new name, the pack takes the new patch's stem.

## Pending assets

`pending_assets` holds assets a writer could not yet describe to every tool, for example pack entries before
`nxcr.pack-entry@1` was defined, or a codec newer than the tools of the day. Each has every field of an asset, view
included, and an ID unique across both maps. A reader that supports an asset's codec and requirements treats it as an
asset: it exports it, imports it and checks it like any other. A release check refuses a recipe while any pending
asset is one it cannot export.

## Codec contracts

A codec ID ends with an immutable positive version, such as `nxcr.mono@1`. The codec defines export and import together. The following core formats allow independent implementations to exchange simple graphics and text.

| Codec | Contract |
| --- | --- |
| `nxcr.mono@1` | Concatenate the span bytes. `width` is a positive multiple of eight. Total bytes must equal `width / 8 × height`. Rows go top to bottom, bytes left to right, most significant bit first. Zero is opaque black, one opaque white. Export a PNG. Accept a same-size PNG whose decoded pixels are all exactly opaque black or white. PNG compression and metadata are immaterial. |
| `nxcr.text@1` | A fixed-width slot of one byte per glyph. Byte `first + i` denotes the Unicode scalar at zero-based position `i` in `glyphs`. Glyphs must be unique, exclude CR/LF and fit through byte 255. `pad` must be one listed glyph. Export the concatenated spans as UTF-8 without BOM, stripping trailing pad characters and appending one LF. Accept UTF-8 with zero or one final LF or CRLF, with no other line breaks or normalization. Reject unlisted characters or overlong text. Right-pad to the slot length and write the encoded bytes back in span order. |
| `nxcr.text-slot@1` | A bounded, variable-length single-line string. Uses the glyph mapping and UTF-8 exchange rules of `nxcr.text@1`. `params.end` selects `length-u8` (one unsigned prefix byte counts payload bytes) or `terminator` (one trailing byte given by `params.terminator` outside the glyph mapping). No pad glyph. Read exactly the counted payload or through the first terminator. Reject a missing terminator or a count outside the slot. Preserve all unused bytes after the new logical end. The spans in order cover the whole verified writable slot, including its one byte of overhead. |

### Translating for any game

The translator owns the wording and the final visual fit. The editor owns encoding, placement data and safe storage. Use the following rules for menu labels, dialogue, captions and other player-visible text in any language.

- **Capacity.** Measure after encoding through the selected game's font and control-code mapping. Derive the limit from the verified writable slot or shared pool. The length of the previous phrase is useful context only. For `nxcr.text-slot@1`, payload capacity is total span length minus one byte, capped at 255 for `length-u8`. Empty text has a zero prefix or an immediate terminator. Validate the existing record before replacing it.
- **Shorter text.** Use the game's verified end convention. For a counted or terminated string, update the count or terminator and leave remaining storage alone. Intentional trailing spaces inside the payload are visible text and round-trip. Use the existing fixed-width pad codec only for fields known to consume the whole slot with those fill semantics.
- **Shared storage.** A pointer-table game can use a versioned pool codec. It must describe the writable pool, encoding, pointer locations and addressing rules, shared strings, alignment and any per-entry or renderer limits. Repack and update references as one operation. Show remaining bytes for the whole pool. If pointers or boundaries are unverified, offer only the edits the known layout supports.
- **Visual fit.** When known, a recipe may supply `text_box` with `width_px`, `lines` and `align` for the selected asset and view. These are advisory display measurements. Use the game's glyph metrics, spacing, wrapping and explicit breaks when estimating fit. Label unknown measurements as unknown. Centred or right-aligned previews measure the visible payload, and should reproduce the game's actual anchor, background drawing and rounding. A game-specific codec can update a verified stored origin or length when the game requires it. Writing any such field requires a declared footprint.
- **Give the translator the decision.** Show encoded usage and display fit separately, for example **11/15 bytes · 70/64 pixels wide**. Warn when a storage-safe edit clips, wraps awkwardly or could leave a visible background box. Let the translator revise or explicitly keep the wording. Keep intentional line breaks and spaces. Never silently shorten, reword, add display spaces to centre a phrase, or write outside verified storage. Reject an unencodable glyph or a true storage/renderer safety violation and explain the limiting field. Test the short and long cases against the game's renderer when claiming in-game verification.

**Portable example.** With four slot bytes, `first=0` and `glyphs=" АБВ"`, the UTF-8 translation `АБВ` uses three game bytes. In terminated mode with end byte 255, changing `01 ff 77 66` to that phrase yields `01 02 03 ff`. Shortening it to `Б` yields `02 ff 03 ff`. The final two bytes are outside the printed string. In counted mode the three-letter result is `03 01 02 03` and the one-letter result is `01 02 02 03`. In both modes a fourth glyph exceeds the verified capacity.

Driver-specific music, compressed maps, pointer tables, indexed palettes, shaped sprites and translations needing hooks can use additional published codecs. Give each one a namespaced ID, stable version, documented parameters, address and write footprints, constraints, file representation and conformance examples. Reserve `nxcr.*` for formats specified by this repository. Editors ship their supported codecs locally. A recipe contains data only. A WAV rendered for listening can have preview access while an editable score or effect table has a different asset ID.

## Compatibility and release checks

1.x readers retain the meaning of 1.0 fields and codec versions. Additive informational fields can be ignored on read and must be preserved on rewrite. A field that changes how an edit works needs a versioned capability in `requires` at the narrowest affected scope. A new codec or owner feature is itself a requirement for its asset. Unknown requirements at recipe scope block the recipe, at view scope block that view, and at asset scope block that asset and its dependants. Other edits may proceed only where their effect is known to be independent and the writer preserves the unknown data. Reject unsupported major versions. Adding a game, identifying an engine or mapping a new level normally advances only the recipe revision.

The [JSON Schema](NXCR-1.0.schema.json) checks the exact 1.0 structure, using [Draft 2020-12](https://json-schema.org/draft/2020-12). For a newer 1.x minor, a compatible reader checks the major, known fields and capabilities as described above. Schema checks alone cannot establish references, bank bounds, option ownership, codec reversibility or game coverage. ID maps and references always resolve within their own recipe. A check's target must belong to its view, and any assets listed in a check must belong to that view.

In `credits`, record who did which work, optionally scoped to assets. In `checks`, record the target, view, check kind, result, tester and evidence. Omitted asset lists cover the whole view. Include the tested patch's SHA-256 when reporting a release check, so evidence stays attributable after edits.

Before shipping an editable recipe, export and reimport every advertised editable item unchanged for each supported view and target. Compare the resulting patch byte for byte. For a new or updated patch that is every asset in the recipe, pending assets included, and the rebuilt `.nxb` too when there is one. `tools/nxcr_check_release.py PATCH ORIGINAL...` does this and reports what is still pending; it also warns about an editable asset whose bytes a view shows but does not mask, which an editor must refuse to change. Exercise an actual edit in each supported codec/owner path, reopen the new patch, check unrelated choices and record what was verified in-game separately. Keep evidence of incomplete coverage. Published recipes and codec vectors should continue to run against later editor releases.

## Worked example

Open the [vector recipe](../tests/vectors/vector.nxcr) beside `vector.nxc` with either listed snapshot in the same directory. The illustration exports eight source bytes from bank 5 as an 8 × 8 monochrome image. The second view exports the language option's four-byte slot as `Text` followed by LF. The base game has four zeros at the same location. Replacing the language text with `Next` must change only the language option and preserve the colour option and trainer. Both snapshots and the patch were made from synthetic data for this repository.

For the bitmap, the eight rows in MSB-first hex are `58 79 ce 4e ad b0 ab 87`. The first row reads black, white, black, white, white, black, black, black. A test runner can compare decoded samples across PNG encoders. The text file exports as hex `54 65 78 74 0a`.

Run the fixture checks from the repository root:

```sh
python -m unittest discover -s tests -p test_nxcr.py -v
```

Install the Python `jsonschema` package for schema checks and set `NXC_ZX0_DIR` to the folder containing the ZX0 executable for the edited-patch test. The runner reports either missing dependency as a skipped check.

### Released patch examples

The [New Zealand Story recipe](<../patches/New Zealand Story, The (1989)(Ocean)(48K-128K)/New Zealand Story, The (1989)(Ocean)(48K-128K).nxcr>) describes the base timing fix, the Smooth scrolling option and the Backdrops option. Each of the five worlds has a sheet of editable playfield tiles. A single Backdrops edit is inherited by the combination with Smooth scrolling. The timing and scrolling code stays in the patch. The sheets contain the tile artwork used to draw the scenery. Reconstructing a complete level map also requires its layout.

The game-specific codec `nxc.nzs.backdrop-tiles@1` uses one bank span of consecutive 128-byte tiles. Export the 16 × 16 tiles in source order as a single vertical strip in an indexed PNG. Within a tile, byte `8*x + floor(y/2)` holds the palette index for even y in its high nibble and odd y in its low nibble. For the preview, read 16 consecutive two-byte Next colours starting at `palette_offset` in `palette_bank` of the reconstructed view. Decode each as `(first << 1) | (second & 1)` in RRRGGGBBB order and expand each channel as `floor(channel*255/7)`. This is the world's first stage palette. On import require the original dimensions and indices 0–15. Write only the tile span. Colours in the PNG palette describe the indices for painting and do not update the game's palettes.

Run [the released-patch test](../tests/test_nxcr_nzs.py) with `NZS_ORIGINALS` pointing to the folder containing the three tape files named in the recipe, Pillow installed and ZX0 available. It checks both tape sets, a byte-identical round trip and a one-pixel edit across all four option combinations.

[The Abu Simbel Profanation test](../tests/test_nxc_plain_language_profile.py) uses `ABU_ORIGINAL` pointing to the accepted Spanish snapshot. It checks the released English translation with both colour settings, then compares its entire change set with original RAM and constructs a plain translated snapshot for byte-level verification. In-game display and loader selection on the reserved base require separate checks.
