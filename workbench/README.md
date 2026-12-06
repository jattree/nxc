# NXC Workbench 0.1.0

NXC Workbench lets a contributor take a mapped asset out of a game, work on it in their own art or text editor, and build an updated NXC. The desktop, command line and local MCP server all use the same offline codecs. The original game belongs on the contributor’s computer. Any compatible NXC player can use the resulting patch.

## Try The New Zealand Story

1. Extract the whole archive. On Windows open **NXC Workbench.exe**. On Linux run **NXC Workbench**. On Apple silicon open **NXC Workbench.app**. The Windows build is unsigned. The Apple silicon build is ad-hoc signed and has no Apple notarization.
2. The workbench opens on The New Zealand Story. Choose **Find originals in folder…** and select the folder containing your unpacked Ocean tapes. Use either recognised Side A together with Side B. Expand **Accepted original media** to see the names. Matching uses size and SHA-256, so renaming a tape is fine.
3. Select **World 1 backdrop tiles**. The preview arranges the tiles in rows for browsing. **Export original asset…** writes the full indexed PNG as a vertical strip of 16-pixel tiles. Pick a fresh filename.
4. Open the PNG in Aseprite or another indexed editor. Change a few pixels using the existing palette indices and save the PNG at the original dimensions.
5. Choose **Import edit…**. Check the preview, changed byte count and affected views. You can stage more than one sheet. **Build NXC…** writes a new patch and a matching recipe. Choose a new basename for each build. Keep your edited PNGs when you close Workbench.
6. Try the new NXC with your original game. Turn **Backdrops** on. Also try **Backdrops** with **Smooth scrolling**. To resume editing later, open your newly saved NXCR with the same original tapes.

**Where Time Stood Still** is the second editable example. Filter the list by its name or WTSS, then locate your Ocean 128K snapshot. Its recipe exposes 105 entries across artwork, scenery, maps, fonts and text. The asset selector shows the access mode. The catalogue also offers preview exports for mapped sprites, scenery, music, sound effects and trainer tables. The asset selector shows which entries can be imported. See [coverage by game](../docs/NXCR-CATALOGUE.md).

## Terminal and MCP

The terminal program is named `nxc-workbench` (Windows adds `.exe`). On Mac it lives inside the app at `Contents/MacOS/nxc-workbench`. Run it with `--help` for argument syntax. Paths may be absolute or relative to the calling process. Examples below use shell variables for the paths to a recipe, the two original tapes and your working directory.

```sh
nxc-workbench scan --recipe "$recipe" --folder "$games"
nxc-workbench inspect --recipe "$recipe" --original "$side_a" --original "$side_b"
nxc-workbench export --recipe "$recipe" --original "$side_a" --original "$side_b" --asset world-1 --file "$work/world-1.png"
nxc-workbench preview-import --recipe "$recipe" --original "$side_a" --original "$side_b" --asset world-1 --file "$work/world-1.png"
nxc-workbench build --recipe "$recipe" --original "$side_a" --original "$side_b" --edit "world-1=$work/world-1.png" --output "$work/painted.nxc"
```

For an MCP client, set the stdio server command to the full path of the terminal program and its argument list to `["mcp"]`. The six tools are `inspect`, `scan`, `thumbnail`, `export`, `preview_import` and `build`. Paths refer to files on the computer running Workbench. Opening the desktop or using the CLI requires neither an MCP client nor a network connection.

## NZS coordinates for emulator integration

A consumer can identify art by recipe ID, revision, matched view, asset ID and zero-based byte offset within its span. For the NZS backdrop codec, offset *o* gives tile index `o / 128` (integer division), tile column `(o % 128) / 8`, and first tile row `2 * (o % 8)`. The high nibble is the first row, the low nibble is the next row. Add 16 times the tile index to get the row in the exported PNG. A layout hash confirms the layout of a view. Evidence linking a live screen pixel to that original byte is supplied by the emulator.

## Source build

Build from the repository root with `cargo build --release --locked --manifest-path workbench/Cargo.toml`. For a Unix development build, set `NXC_WORKBENCH_ENGINE` to the absolute path of `workbench/packaging/source-codec` and `NXC_WORKBENCH_PYTHON` to a Python interpreter with Pillow and jsonschema. Set `NXC_ZX0_DIR` to the directory containing the ZX0 compressor for edits. You can pass a recipe path when running from source.

For a distributable build, install the Python dependencies from `workbench/packaging/requirements.txt`, build ZX0, then run `python workbench/packaging/package.py --zx0 PATH --zx0-license LICENSE --output OUTPUT_DIRECTORY` on the target platform. This builds both Rust binaries, freezes the worker and includes the catalogue. The [build workflow](../.github/workflows/workbench.yml) gives the pinned ZX0 revision and native compiler command. The application uses its bundled worker when the development overrides are unset.

The regression driver in `workbench/packaging/check_roundtrip.py` takes the packaged terminal binary, a recipe, a mapped graphic asset ID and the required originals. It compares CLI and MCP outputs and reopens the result.
