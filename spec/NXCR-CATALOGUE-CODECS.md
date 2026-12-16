# Catalogue codecs

These codecs describe assets in released patches and in the `.nxb` packs beside them. Each reads the canonical view in the asset’s `view` field. A span identifies a physical 16K bank and is read in declaration order. Every codec here exports and imports: the reference is [tools/nxcr_codecs.py](../tools/nxcr_codecs.py), which [tools/nxcr_preview.py](../tools/nxcr_preview.py), [tools/nxcr_check_release.py](../tools/nxcr_check_release.py) and the Workbench share. The exceptions are the music codecs and the two scenery sheets marked below, which export for a look and import nothing. New Zealand Story and the core `nxcr.*` codecs keep their contracts in [NXCR-FORMAT.md](NXCR-FORMAT.md).

An import of an unchanged export gives back the stored bytes, so an unchanged patch and pack rebuild byte for byte. A changed import writes only what the codec stores. A recipe can still list an asset with `preview` access; its file then imports only unchanged.

## Graphics exchange

PNG dimensions are measured in native pixels unless a swatch enlargement is specified. Consecutive Next palette bytes `hi, lo` give RGB333 as `(hi << 1) | (lo & 1)`. Expand each three-bit channel with integer `channel * 255 / 7`, rounded down. Palette values index pixels directly.

| Codec | Parameters, storage and export |
| --- | --- |
| `nxc.spectrum-loading-screen@1` | Read 6912 bytes from the bare NEX ULA screen when `source` is `nex-ula`, or from the first original file at byte `offset` when it is `first-original`. Check the target-specific SHA-256 before rendering. `spans` is empty. Export 256 × 192. Bitmap offset is `2048*(y/64) + 256*(y%8) + 32*((y%64)/8) + x/8` with integer divisions. Attribute offset is `6144 + 32*(y/8) + x/8`. Use ink for set bits, paper for clear bits, and normal FLASH phase. Normal and bright channel levels are 205 and 255. |
| `nxc.next-pattern-bytes@1` | A 16-pixel-wide indexed PNG, one pixel per byte with a neutral 0–255 ramp. Each 256 bytes is one row-major 16 × 16 hardware slot. `hardware_slots` gives their recorded slot numbers in order. `sha256` covers the concatenated bytes. Runtime modes and palette offsets remain separate. |
| `nxc.next-patterns-4bpp@1` | A vertical strip of 16 × 16 hardware tiles. Each 128 bytes is a row-major tile. Expand the high nibble first, then the low nibble, with a neutral 0–15 ramp. |
| `nxc.next-palette@1` | Read RGB333 pairs in span order. Export a swatch grid of 16 columns, with each swatch enlarged to 8 × 8 and any final unused cells black. |
| `nxc.ula-plus-palette@1` | As for the swatch grid above, with one GGGRRRBB byte per ULA+ entry. Scale the three-bit and two-bit channels to 0–255 with integer division. |
| `nxc.next-indexed-tiles@1` | Export only. Arrange `columns × rows` consecutive square tiles in row-major order, each `tile_size` pixels on a side. Each byte is an index and each tile is row-major. Read the Next colours from the `palette` span. |
| `nxc.indexed-blocks@1` | Place rectangles stored by scanline using the rules below. This covers native bitmaps, tiled sheets, rectangular HUD items and paintings stored as strips. |
| `nxc.green-beret.scenery@1` | Export only. Split the payload at the specified `packed_lengths`, decode each ZX0 v2 stream and check the corresponding `decoded_lengths`. Concatenate the first `tile_chunks` as row-major 8 × 8 index tiles. The remaining chunks form the map, little-endian 16-bit tile numbers, ordered by column then row. The image is `columns × rows` tiles. Use the Next colours in the `palette` span. |
| `nxc.cobra.scenery@1` | Export only. The first 8192 bytes contain 256 columns of 16 vertical tile references. Each pair is a tile number within a page followed by its physical page. The tile number in the remaining data is `number + 128*(page-first_tile_page)`. Each 64-byte tile is stored by column. The output is 2048 × 128. `palette` holds consecutive RGB333 pairs. Where supplied, `stripe_palette` starts at index 240. The independent ground strip has its own asset. |

Importing reads the same file back:

- **Loading screen.** An indexed PNG 256 × 192 using indices 0–15. A cell that shows what the screen shows now keeps its bytes. A changed cell takes paper from its top left pixel and ink from its other colour; more than two colours, or a bright and a normal colour other than black, are refused.
- **Pattern bytes and 4-bit patterns.** The same size, one index a pixel (0–15 for 4-bit patterns, high nibble first).
- **Palettes.** Each swatch's colour is rounded to the Next's nine bits (`nxc.next-palette@1`) or must be one of the 256 ULA+ colours (`nxc.ula-plus-palette@1`).
- **Indexed blocks.** The indices each run shows are written over the asset's current bytes; bytes no run shows stay as they are, and two blocks that share bytes must be painted alike. Pages packed with `zx0_lengths` import only unchanged: their packed lengths are fixed in the patch.
- **Trainers.** The CSV's rows in order, trainer and poke numbers counting from one; the new table replaces the patch's TRN1 blocks.

For indexed blocks, concatenate the spans. If `zx0_lengths` is present, split by those lengths and decompress each chunk into exactly 8192 bytes. If `packed_nibbles` is true, expand each byte high nibble first. Allocate a zero-filled `width × height` indexed image. For each entry of `runs`, skip `skip` source bytes (default zero) and place `rows × cols` blocks in row-major order. Each block is `w × h` indices read by scanline. Its top left is `(x + col*dx, y + row*dy)`. The defaults for `x,y,dx,dy` are `0,0,w,h`. Advance the source by `stride` indices after each block (default `w*h`). The complete spans must be consumed, including `tail` unused bytes at the end, default zero. Units after nibble expansion are indices.

Start with a black 256-entry palette. Each entry in `palettes` installs the colours from `span` starting at `first`. For `encoding: nextreg-44`, extract the fourth byte from each consecutive four-byte `ED 91 44 value` instruction before decoding RGB333 pairs. Where `ink_markers` is true, index 254 displays opaque black and 255 displays white as a stand-in for the plotter’s current ink. Where `transparent` is present, give that one index a PNG alpha of zero. For example, a 2 × 1 packed block holding byte 0x23 produces indices 2 and 3 from left to right.

## Audio and trainer exchange

Audio CSVs contain decimal columns `frame,R0,…,R13`, starting at frame zero. File order is playback order. Recipes declare the tick rate and any verified loop or transition metadata. A captured 255 in R13 preserves the convention to leave the envelope shape alone on that tick.

| Codec | Decoding |
| --- | --- |
| `nxc.ay-register-frames@1` | Sixteen bytes per frame. Export the first fourteen as register values. The last two are padding. |
| `nxc.commando.ay-packets@1` | Spans follow one traversal of the published packet stream, excluding page jumps and loop or stop instructions. Start the fourteen registers at zero. Each frame resets the R13 marker to 255, applies register/value pairs, and ends at byte 255. Keep other registers across frames. |
| `nxc.wizball.ay-phrases@1` | All words are little endian pointers relative to the song’s `address`. The header has frame count, sequence pointer, fourteen register-dictionary pointers, then loop frame. A sequence entry for sixteen ticks has three pointers to index groups of four, two and eight bytes. Register r at tick t is dictionary[r][16 × group_index[r] + (t mod 16)]. Emit exactly the declared frame count. |
| `nxc.turrican-ii.ay-streams@1` | `segments` gives each segment’s frame count. Eight spans per segment hold three 16-bit period-delta streams, three volume/mixer streams, four noise/envelope bytes per tick, and one drum-event stream. Each uses a zero-initialised 2048-byte ring. Tokens below 128 copy token + 1 literal bytes. Other tokens copy (token AND 127) + 3 bytes at the following little-endian distance, with ring wrap and overlap. Reset the three period accumulators per segment and add the deltas modulo 65536. For each volume/mixer byte, bits 0–4 give volume and bits 5 and 6 give the channel’s tone and noise mixer bits. The four-byte stream fills R6, R11, R12, R13. Append the drum event in a separate CSV column. |
| `nxc.trainers@1` | Read the released NXC’s TRN1 blocks in file order. `spans` is empty. Export UTF-8 CSV with decimal columns `trainer,name,poke,bank,offset,value`. Trainer and poke ordinals start at one. Bank and offset retain their NXC meaning. One row describes one write. Loader compatibility rules still apply when a trainer is selected. |

## Tables, sheets and text

| Codec | Parameters, storage and file |
| --- | --- |
| `nxc.u16-table@1` | Little-endian 16-bit values. CSV `index,value`, decimal, one row a value. Import keeps the count and the indices in order, values 0–65535. |
| `nxc.byte-lines@1` | Records each ending with the byte `terminator`, `lines` of them. UTF-8 text, a record a line, its bytes as two hex digits separated by spaces, the terminator last. Import needs the same number of lines, each ending with the terminator once, and the same total length. |
| `nxc.tilemap-8bit@1` | `columns × rows` bytes, row by row. CSV of decimal tile numbers, a line a row. Import keeps the shape. |
| `nxc.image-4bpp@1` | Consecutive images of `width × height` 4-bit pixels, high nibble first, each `width*height/2` bytes. An indexed PNG sheet, `per_row` images a row (default 16), every image in its `width × height` cell; pixels outside the images are index 255. `colours` (optional, `#rrggbb`) names indices 0–15; otherwise a grey ramp. Import refuses an index above 15 inside an image or anything but 255 outside. |
| `nxc.keep-planes-4bpp@1` | Images of `width` pixels and `rows[i]` lines each. A line is `width/2` colour bytes then `width/2` keep-mask bytes, both high nibble first; a mask nibble is 0 (draw) or 15 (keep the background). The sheet shows a drawn pixel as its colour index and a kept one as 16 + its colour index (shown magenta), cells as for `nxc.image-4bpp@1`, padding 255. |
| `nxc.next-palette-8bit@1` | One byte a colour, RRRGGGBB, as NEXTREG 0x41 takes it; the Next makes the ninth bit the OR of the two blue bits. A swatch grid as for `nxc.next-palette@1`. Import rounds each swatch to nine bits and refuses one an 8-bit write cannot give. |
| `nxc.next-palette-8@1` | The same storage and export. Import also takes the swatch with blue scaled from its two bits, `b*255/3`. |

## Pack entries (`.nxb`)

These assets require `nxcr.pack-entry@1` ([NXCR-FORMAT.md](NXCR-FORMAT.md), "Pack entries"): their bytes are one entry of a pack, found by `params.key`, never in the patch's banks. Where a palette lives in the patch, `params.palette` is a span in the asset's view. A PNG's text chunk `nxc-next-palette` keeps the palette's own bytes in hex, so an index whose colour is unchanged keeps both bytes, priority bit included; a changed colour is rounded to nine bits. ZX0 is version 2, standard. A stream must end within the 8K page after the one it starts in, where a reader maps two pages. An entry is at most 65,535 bytes.

| Codec | Entry and file |
| --- | --- |
| `nxc.layer2-320x256-zx0@1` | 512 palette bytes (two a colour, NEXTREG 0x44 order), ten u16 lengths, ten ZX0 streams of 8K each: 81,920 pixels a column at a time. An indexed PNG 320 × 256 with that palette. |
| `nxc.layer2-256x160-zx0@1` | Five u16 lengths then the streams: five 8K strips, row by row. A length of 0 is a strip of `params.fill`. An indexed PNG 256 × 160 coloured by `params.palette`; import reads the indices only (the palette is its own asset). |
| `nxc.layer2-256x192-zx0@1` | As above with six strips: a whole screen, 256 × 192. The PNG carries no palette text chunk. |
| `nxc.layer2-256x128@1` | 32,768 indices, row by row, stored as they are. An indexed PNG 256 × 128 coloured by `params.palette`; import reads the indices only. |
| `nxc.layer2-blocks8-zx0@1` | Green Beret's stages: rows of blocks (u8), columns (u16), block pages (u8), map pages (u8), a u16 length a stream, then the streams. Blocks are 8 × 8 indices in order of first use, column by column; the map is a u16 block number a cell, column by column, never splitting a column over a page. The palette is its own entry (key kind 2): a count (mod 256), then two bytes a colour, index 0 the transparent 0xE3. An RGB PNG of the stage, and the palette as a strip of 8 × 8 swatches. A picture may use only the palette's colours (or one a changed swatch had); a recoloured swatch recolours every picture. A stage (key kind 0) holds at most 7 block pages and 3 map pages, an intro picture (kind 1) 2 and 1. |
| `nxc.cobra-stage-zx0@1` | A page count (2–6), 0, six u16 lengths, the streams: the tile map (256 columns of 16 cells, a tile number and its page each), the ground and palette page, then tile pages of 64-byte tiles stored by column. An RGB PNG 2048 × 144: the scenery (at most 239 colours) above the 48 × 16 ground (at most 15 colours) repeated along the bottom. Cells the stage's stripe shows keep one shared stripe. Tiles are found again from the picture, deduplicated. |
| `nxc.match-day-pitch-zx0@1` | A colour count n, n colours (two bytes each), 34 u16 lengths, 34 streams of 8K: 32 pages of 32 pitch columns (184 rows each, 256 bytes a column) and two pages of 24 × 32 crowd tiles. An indexed PNG 1024 × 208: the pitch above the twelve crowd tiles along x 0–383; the rest of the bottom rows stays index 0. At most 255 colours. |
| `nxc.super-tank-simulator-scenery-zx0@1` | A page count n, the game's 1,936 bytes of tables (tile index, level sections, a 64-colour palette), n records of page, offset and length (u8, u16, u16), the streams; pages alike share a stream. An indexed PNG 256 × 448: the panel (both Layer 2 buffers, which must match) above eight pages of 128 8 × 8 slots. The PNG keeps the palette in `nxc-next-palette` and the tables' layout as JSON in the text chunk `nxc-sts-layout`; import needs both. Indices 0–63. |
| `nxc.nodes-of-yesod-backdrop-zx0@1` | 16 colours (32 bytes), the page count 6, six records of page, offset and length (u8, u16, u16; pages consecutive, streams in order), the six streams: the 256 × 192 plane, row by row. An indexed PNG 256 × 192 whose pixels are palette numbers `params.first` to `params.first + 15`, with the entry's colours at those numbers and kept in `nxc-next-palette`. Import keeps the page numbers. |
