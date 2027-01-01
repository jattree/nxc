# Rebuild Fred 1.1

Fred accepts the 1983 Indescomp Spanish TAP and the 1984 Quicksilva English re-release TAP. Either unlocks English and Spanish, with the colour clash fix on or off. English is selected at first launch. G+H opens the in-game menu. Press 2 for Options, 3 to switch infinite energy, and Enter to resume. The trainer starts off.

## Inputs and tools

Use the tape names and MD5s in [Fred.nfo](<../../patches/Fred (1983)(Indescomp)(es)/Fred (1983)(Indescomp)(es).nfo>). The finaliser checks the SHA-256 of each tape and the original bytes under its hooks. Build in a private working directory. The intermediate snapshots and NEX files contain the game.

Install the [NexClash](https://github.com/bleughb/nexclash) Python requirements, sjasmplus, and the ZX0 compressor. Set `NXC_ZX0_DIR` to the ZX0 checkout’s `src` directory containing the compiled `zx0`. Its sibling `z80` directory supplies the standard decoder. Provide your own Next ROM for NexClash. Install jsonschema and Pillow for the final recipe checks.

## Build and check

Set `NEXCLASH` and `NXC` to the two repository roots. Set `WORK` to a new absolute working directory, `SPANISH` and `ENGLISH` to the absolute TAP paths, and `NEXT_ROM` to the ROM path. Use the NexClash Python environment for these commands.

```sh
mkdir -p "$WORK/core"
cd "$NEXCLASH"
python -c 'import sys; from nexclash.fred import start_state; start_state(*sys.argv[1:])' \
  "$SPANISH" "$WORK/Fred.z80"
python nexclash.py auto "$WORK/Fred.z80" --next-rom "$NEXT_ROM" \
  --tape "$SPANISH" --nex --out "$WORK/core"

cd "$NXC"
python contributors/fred/build.py --source "$WORK/core" --start "$WORK/Fred.z80" \
  --spanish "$SPANISH" --english "$ENGLISH" --pause "$NEXCLASH/asm/pause" \
  --work "$WORK/intermediate" --out "$WORK/publish"
python tools/nxcr_check_release.py "$WORK/publish/Fred.nxc" "$SPANISH"
python tools/nxcr_check_release.py "$WORK/publish/Fred.nxc" "$ENGLISH"
```

The first step builds the two native graphics variants. The finaliser reads the commercial English text from the Quicksilva tape, installs the Fred pause adapter, compares all four reconstructed game images with the intended variants for each tape, and writes Fred.nxc and Fred.nxcr. The recipe locates the sprite patterns, UDG font, attract pictures, each release’s loading screen, and selected text slots. These mappings support preview and export.

To verify the engine replay separately, follow [Fred’s NexClash notes](https://github.com/bleughb/nexclash/blob/main/games/fred.md). Its six-level recording uses infinite energy. Death and game-over paths have forced checks; real-hardware raster timing remains open.
