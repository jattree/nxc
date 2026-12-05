# Where Time Stood Still asset editor

Put your own matching Ocean 128K snapshot beside the three WTSS release files. Open the editor and choose a category, then an asset. Export it, edit the file, import it and save a new NXC. Several imports can go into the same patch. Reopen that patch for the next round. **Export all** writes an editable copy of every mapped asset into an empty directory. Your matching Ocean 128K snapshot supplies the original art and sound data.

## What to edit

| Folder | Editable material |
| --- | --- |
| playfields | Twelve 2048 × 1024 background PNGs. Region 13 contains the starting wreck. |
| tiles, maps | Thirty-three sheets of 32 × 32 scenery blocks, twelve base-region grids and one CSV for 128 placement stamps. |
| sprites, masks | Ten sprite sheets and ten matching wide-sprite mask sheets. The sheets include the four party animation banks, a flying reptile, the tyrannosaur, items, other animals and tribesmen. Party A–D identify data tables. |
| hud | The permanent HUD copy of each portrait and a sheet of 120 other graphics including the border, digits and indicators. |
| inventory | The four separately drawn inventory portraits. |
| text, fonts | The font sheet, 13 control-menu strings and a dialogue file with 36 different message bodies and nine name or phrase entries. |
| music, sfx | The title/in-game music phrases, completion cue and 23 sound effect records as CSVs. |

### Artwork and maps

Use opaque black and white PNGs at their exported size. Sprites are arranged in original frame-table order with black padding. Narrow poses use the original narrow-sprite draw routine. The mask sheets contain the wider poses in their original relative order. A white mask bit retains background ink. A sprite can share a pose, part of a pose or a mask.

Painting a full playfield edits the underlying 8 × 8 tiles. A tile shared by a mountain or tree elsewhere changes there too. Paint one occurrence, save and reopen to see all uses. The importer rejects contradictory edits to one source byte. Use the CSV layouts to move existing scenery. Each base grid has 32 rows of 64 numeric IDs. It has to fit its original packed slot. Stamp rows have fixed widths. Gameplay collision rules remain separate.

Regions 01–11 and 13 have playfield PNGs and base-grid CSVs. Region 12's base stream points outside snapshot RAM. Region 14's base stream runs past its RAM bank. Their scenery tiles and shared stamps can still be painted on the smaller sheets. The twelve full fields were checked against the maps assembled by the game in OverSpec. Those checks do not establish story progression through every region.

### Text

Use the stock uppercase glyphs. Menu labels and dialogue segments must fit the original character slots. Keep dialogue IDs, tabs and braced game control markers. Shorter dialogue segments receive trailing spaces. O and zero use the same glyph. Editing a title-menu label updates both the saved startup screen and the source used when the menu redraws.

### Sound

The music CSVs contain driver steps as decimal bytes. Rows name the phrase or channel and its starting step. Zero holds the previous state. Channel A uses packed effect and note values. Channels B and C also use the top bit to change how pitch moves. The effect CSV contains 16 native parameter bytes per effect. Copying a complete row's values is one way to audition one effect in another slot.

The local previews folder contains a playable two-track ZXAYEMUL file and stock WAV excerpts. The WAVs are listening references. Import the CSV to change the game. Effect 01 produced silence when triggered on its own.

## Recipe and editor

[WTSS.nxcr](WTSS.nxcr) follows [NXCR 1.0](../../spec/NXCR-FORMAT.md). Its single view, `base`, is the released main build with the stock monochrome graphics. The engine family is unknown. The region and stamp layout is a verified component. Every category with mapped assets is marked partial. The recipe targets the snapshot by length and SHA-256, including when it is renamed.

The editor finds the same-stem companion beside the NXC. **Save NXC as** puts an identical companion beside the new patch. Keep that pair together. The original file and previous contributor saves can be used again. The earlier prototype JSON formats can still be opened explicitly with `--recipe`.

**Export all** now uses `base/<kind>/<file>`. The filenames and editable contents match the old exports. For example, the crash site is `base/playfields/playfield-13.png`, Jarret's inventory portrait is `base/inventory/jarret.png`, and the title score is `base/music/music-title-game.csv`. Existing artist files can be imported directly.

From the repo root, use Python with Pillow, jsonschema and Tk:

```sh
python tools/asset_editor.py --original "/path/to/WTSS.z80" --patch contributors/wtss/WTSS.nxc
python tools/asset_editor.py export-all --original "/path/to/WTSS.z80" --patch contributors/wtss/WTSS.nxc --out exported
python tools/asset_editor.py import --original "/path/to/WTSS.z80" --patch contributors/wtss/WTSS.nxc --asset jarret --file portrait.png --out My-WTSS.nxc
```

The standalone Linux editor reads the recipe beside the patch and includes the schema and codecs. Its dependencies are bundled. To package from a Python environment with PyInstaller and working Tcl/Tk, use `pyinstaller --onefile --name "NXC Asset Editor" --add-data "spec/NXCR-1.0.schema.json:spec" tools/asset_editor.py`. The WTSS profile supports single-target base patches as used in this release.

### WTSS codec contracts

Every ID below has prefix `nxc.wtss.` and immutable suffix `@1`. Offsets and lengths are NXCR bank spans in file order. Preview geometry and packing are implemented in [asset_formats.py](../../tools/asset_formats.py). The masks and any repeated art spans refer to shared source storage.

| Codec | Parameters and behaviour |
| --- | --- |
| `tiles1` | Each span supplies eight bytes, one MSB-first row of eight pixels per byte. Place tiles left-to-right in `columns` columns, then top-to-bottom. Unused cells stay black. |
| `frames` | One span per pose. `sizes` gives its width and height, `cell` the sheet cell size, and `columns` the row length. Place the MSB-first image at each cell's top left. Pixels outside a pose stay black. |
| `text` | The byte indexes the Unicode characters in `alphabet` from zero. Export uppercase UTF-8 with LF and strip trailing spaces. Import pads with the stock space glyph. With `leading_zero`, the shared O/0 glyph in the first position prints as the digit zero. Optional `screen_offset` activates the startup-screen copy described below. |
| `dialogue` | Each message has a stable ID and ordered parts. An integer consumes the next span of exactly that length, decoded through `alphabet`. A string is a visible control marker. Export one tab-separated ID and body per line. Preserve markers, order and fragment slot limits on import. |
| `table` | One span per row. The first CSV row starts with `row` followed by `headings`. Each data row starts with its corresponding label from `rows` followed by one decimal number per source byte. Keep the label and width of each row. |
| `map` | One packed span yields 2,048 cells in 32 CSV rows of 64. Byte 255 introduces a count and value. Count zero means 256. Other bytes are literal cells. Preserve the previous encoding on unchanged import. On edit encode runs of three or more, and any literal 255, and preserve unused trailing storage. `max_tile` and the packed span length bound the edit. |
| `field` | An indirect 2048 × 1024 PNG, with no direct input spans. `map` names the base map asset and `region` selects the dictionaries in bank 0 and placement stamps in bank 6. The [versioned resolver](../../tools/wtss_scenery.py) composes the region and resolves bank 4 artwork to individual eight-byte 8 × 8 tiles. Imports write those same tile bytes inside the verified mask. |

The view capability `nxc.wtss.start-screen@1` points to the contiguous glyph sheet named `font` in bank 2. When a control-menu glyph or its text changes, update only the affected pixels in the snapshot's bank 5 startup screen. For text cell `c` and glyph row `r`, the destination byte offset is `screen_offset + c + 256*r`.

To rebuild the base, run the NexClash converter from its package root. Then use the NXC reference writer with ZX0 available.

```sh
python -m nexclash.z80tonex "$original" -o baseline.nex
python "$nxc_repo/tools/nxc.py" make baseline.nex "$original" -o WTSS.nxc \
  --file WTSS.z80 --title "Where Time Stood Still" --publisher "Ocean, 1988" \
  --zxdb 0005671 --fix-label "Contributor edits"
```
