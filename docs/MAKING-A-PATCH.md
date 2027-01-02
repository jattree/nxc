# Making a patch

This is for people who make patches. To play them, see the [README](../README.md).

`tools/nxc.py` packages a finished NexClash build as a `.nxc`, adds cheats, colour sets, languages, help text and
credits to it, and applies it. [The format](../spec/NXC-FORMAT.md) says exactly what a patch holds; the loader in
[`firmware/`](../firmware/README.md) and the tool must match it byte for byte.

A `.nxc` holds what the build adds, with the game's own banks left out, and only the player's own copy of the game
unlocks it. What it adds includes sprite data derived from the game's graphics, held encrypted, and some of it is
readable to anyone: names, credits, cheats. Anyone who owns the game can read a patch, or forge one. This is not
cryptographic strength: a patch is code from whoever made it. With the patch and the right game file, you get back
exactly the `.nex` that was built, byte for byte; `make` proves that before it writes anything.

Each patch records how it was proven in its `INF1` fields, shown in its `.nfo`: replays of recorded play checked
against the original game, emulator runs, coverage, and hardware runs where there are any. Credits go in the
patch too: `patch_by` and `colours_by` on the menu, and the full `credit` (NexClash and Dean Woodyatt always) in the
`.nfo`.

For every new contributor release, ship the matching `.nxcr` beside the `.nxc` and `.nfo`. A patch whose `INF1` names a
picture pack (`nxb=`, [NXB-FORMAT.md](../spec/NXB-FORMAT.md)) ships its `.nxb` beside it too: `tools/catalogue_add.py
add` brings `PATCH.nxb` along, and `patches/manifest.tsv` gives the pack's MD5 in its fifth column, `pack md5`, which
`tools/make_release.py` checks with the pack itself before it builds a release. Record each verified asset as you map it, including any shared storage and the option that owns the edit. Use the [NXCR standard and release checks](../spec/NXCR-FORMAT.md) and [worked example](../tests/vectors/vector.nxcr) to check that someone else can continue from the release with their own original. A new or updated patch's recipe explains everything the patch adds, every asset can be exported and imported, and taking everything out and putting it back unchanged rebuilds the patch byte for byte (NXCR-FORMAT.md, "What a recipe explains").

## The steps

You need a finished `.nex`, usually from [NexClash](https://github.com/bleughb/nexclash), and the exact
game file it was built from. This tool packages a build: it doesn't make one, so sprites, a foreground or
a loading screen shown by the build's own start-up code all belong in the build, and carry over as they are.

**1. Package it,** which also proves it rebuilds your `.nex` exactly:

```sh
python tools/nxc.py make Game.nex Game.z80 -o Game.nxc --title "Game" --zxdb 0000123 \
    --publisher "Ocean, 1986" --patch-by "Your Name" --patch-version 1.0 --rom 1 \
    --proof "replay=IDENTICAL on 2 recordings" --proof replay_when=2026-11-03 --proof hardware=none
```

**2. Add cheats,** from a `.pok`, which you can write by hand as it's plain text. `--only` picks which:

```sh
python tools/nxc.py import-pok Game.nxc Game.pok Game.z80 -o Game2.nxc --only "Infinite Lives,Immunity"
```

On a 128K game, a `.pok` line at 0xC000 or above with bank 8 doesn't say which bank the game has paged
there when it reads the byte, and the snapshot only knows the one paged when it was saved. Such a line is
refused until you say which with `--top-bank N`, having watched the game run (or put the bank in the `.pok`).

**3. Add colours or languages** when you package it. Colours follow the [colour standard](COLOUR-STANDARD.md). Each is the same build with that one change applied,
and they can be combined if they don't touch the same bytes:

```sh
python tools/nxc.py make Game.nex Game.z80 -o Game.nxc --title "Game" \
    --colours "Arcade=Game_painted.nex" --colours-by "Their Name" \
    --language "Espanol=Game_es.nex" --language-code "Espanol=es" --game-language en --text-by "Their Name"
```

**4. Check it,** on a PC, then in an emulator or on a Next. Try every cheat in play: a POKE that applies
cleanly can still do nothing, or the wrong thing, in a patched build.

```sh
python tools/nxc.py Game.nxc Game.z80 -o Check.nex --bare --trainer 1 --colours Arcade
```

**5. Share the patch only if it's yours to share.** It holds no copy of the game's code or levels, but a
sprite build's graphics are made from the game's, held encrypted, and a screen or art you add may not be in the
player's file at all. Get the agreement of whoever made the build.

<details>
<summary><b>The details</b></summary>

The game can be `.z80` or `.sna`. It rebuilds the `.nex` from what it wrote before keeping anything, and refuses one it can't package: a `.nex` above `V1.2`, a screen of a later version, anything past the banks, or too much changed from the game for a loader to hold in `SIT1`. A colour or language set has no such limit, and is always a choice on the menu: the plain build stays the default. `--proof-file` takes the proof fields as lines of `KEY=VALUE`, and the [format](../spec/NXC-FORMAT.md) lists them. `--colours NAME=NEX` and `--language NAME=NEX` add sets, each from the same build with it applied, and `--colours-by` credits a colour set.

**Memory.** A loader on a 1MB Next refuses a build that needs more, from the highest bank the `.nex` lists. If your build uses higher banks at run time than it loads, as with Layer 2 buffers, say so with `--highest-bank N`.

**From a tape.** A patch can take the game's banks from its original `.tap` or `.tzx` instead of a snapshot, if the tape holds the
game plainly: give `make` the tape, and with `--start` the `.z80` the build was made from, taken from that tape in an emulator.
What the tape does not hold of that start, such as the screen and variables, the patch carries, encrypted; more than 8,192 bytes
of it is refused, as the sign of a packed or protected tape. `--tape-bank N` names banks of the build that hold a multiload's
blocks. [docs/TAP1-NOTES.md](TAP1-NOTES.md) has the steps.

```sh
python tools/nxc.py make Game.nex "Game (1989)(Ocean).tap" --start Game_start.z80 -o Game.nxc --title "Game"
python tools/nxc.py add-target Game.nxc "Game (1989)(Ocean).tap" "Game (1989)(Ocean).tzx" -o Game2.nxc
```

</details>

## Adding to a patch

```sh
python tools/nxc.py import-pok Game.nxc Game.pok Game.z80 -o Out.nxc --publisher "Ocean, 1986"
python tools/nxc.py credit Game.nxc Game.z80 -o Out.nxc --patch-by "Your Name" --colours-by "Their Name"
python tools/nxc.py version Game.nxc Game.z80 1.1 -o Out.nxc
python tools/nxc.py help Game.nxc Game.z80 -o Out.nxc --line "trainer_1=Lives stay at three." --line "fix=The sprite build."
python tools/nxc.py set Game.nxc Game.z80 notes "No outlines on the figures: my choice for this game." -o Out.nxc
python tools/nxc.py pak Out.nxc Game.z80 -o Out2.nxc
python tools/make_nfo.py Out2.nxc
```

`set` sets any one field of `INF1` or `PRF1`, keeping the patch's key, and refuses one it doesn't know or a value that
breaks a limit: `colours_on` (for a patch whose default is the richer look and whose one colour set is the plainer: the
colours line's name, then reading ON with no set chosen; keep `colours_label` the set's own name for older loaders), `notes`, `enhanced` (what the colour set looks like; `enhanced_N` for set N of several), `changes`
(`1.1: what changed | 1.2: ...`), `fixes` (faults of the game as it was sold that the patch mends, one entry each, ` | ` between them: they get a part of their own in the `.nfo`), `tested` (who played it, where, when), `credit`, the menu's names, and `PRF1`'s proofs,
`pace` among them (`ORIGINAL`, `SLOWDOWN REMOVED` or `TURBO`, with `pace_measured` such as `the first room: +0.15%`).
`''` removes a field. None of them changes what the patch builds. `make_nfo.py` writes the `.nfo` from the patch alone.

`pak` adds `PAK1`, and a `PKS1` for each colour set, language or toggle (and, since 26.12.04, for an option with banks of
its own, such as Enhanced colours, for those banks, and since 26.12.05 for its changes to the patch's own banks too), which let the loader (from 26.12.03) write a
packed `.nex` that unpacks itself, with the chosen options applied by it too, so a game starts sooner the first time;
without them the loader writes more of the `.nex` whole, as before. Run it on every patch you publish, as the last step
once its banks and sets are final (after `make`, and after anything else that makes the banks or sets again). It is safe
to run again: it drops any `PAK1` and `PKS1` the patch has and works them out afresh, so a patch that already has them
comes out byte for byte the same, and running it over a whole folder of patches changes only those without them. A tape set needs its other
tapes with `--also`, as for the other commands. It changes no build.

`version` sets the patch's own version, up to 8 characters such as `1.1`, which the menu shows as `v1.1` at the right
of its `Patch:` row; give it a new one each time you change a published patch. `''` removes it.

`help` sets the menu's help line for each option (`fix`, `colours`, `language`, `trainer_N`, `toggle_N`), up to two rows
of 32 characters, wrapped at a space.

A POKE that lands on a byte the patch changes is refused. Passing that check doesn't prove a cheat
works in the patched build, so try it.

To accept another dump, which must rebuild the same banks or is refused:

```sh
python tools/nxc.py add-dump Game.nxc Game.z80 Other.z80 -o Out.nxc
```

A `.sna` is for this tool alone; the loader on the Next takes the patch's other files. With a `.sna` and no `.z80` among them it
refuses the whole patch, tapes too, so `add-dump` refuses such a file unless you pass `--pc-only`.

A published patch has its recipe beside it, which names the patch's checksum, its version and every file it accepts. After
`add-dump`, `version`, `set`, `credit` or `help`, bring the recipe up to date, or the recipe tools refuse the pair:

```sh
python tools/nxcr_update.py Game.nxc Game.z80 Other.z80
python tools/nxcr_update.py patches path/to/your/games
```

It finds the files by size and MD5, whatever their names, rebuilds the recipe's views with each of them, and says which
accepted files it did not find. Then take the assets out with each file, which it does not do itself:
`python tools/nxcr_check_release.py Game.nxc Other.z80`. Both need jsonschema, as the other recipe tools do.
It also warns when the menu in play (G+H) shows another version than the patch: that text is part of the build, and
`nxc.py version` does not reach it.

A `.nex` with a loading screen is packaged too, in `V1.0` to `V1.2` screen types. Such a screen may be art
the player's file doesn't hold, and the patch then holds it, encrypted.

## Cheats in play: G+H

`tools/play_menu.py` adds a menu that opens in play when G and H are held together: the patch's cheats, up to eight, each
switched on or off there and then. It is part of the patch, so it works on any loader and needs nothing from one.

```sh
python tools/play_menu.py Game.nxc Game.z80 --hook 0x9F1F --expect 237eb7 -o Out.nxc
cp Game.nxcr Out.nxcr
python tools/nxcr_update.py Out.nxc Game.z80 --was Game.nxc
```

- **`--hook`** is where the menu looks at the keys: an instruction that runs about once a frame all through play, with the
  ROM mapped at 0. **`--expect`** is the whole instructions there, 3 to 8 bytes, which the menu runs itself: no jump, call,
  `EI`, `DI` or read of the ROM. The tool refuses what cannot be moved, a hook no build has, and a cheat or option that
  changes those bytes.
- **`--way ADDR`** is for a build with no ROM copy of its own, or with another ROM mapped in play: 27 bytes of zeros that
  the game never uses, for the way in and out. A game without 27 together can have 8 there and 5 at **`--off ADDR`**, if
  the hook only ever runs with interrupts off. **`--low PAGE`** names the 8K page at 0 at the hook when it is not the ROM.
  Zeros in a snapshot prove nothing: 19 patches had their way in where the game came by later, and one of them crashed.
  Play whole recordings of the game twice, once with those bytes in place, and see that it never writes there and never runs
  differently. Then start the finished patch and look at the bytes again in play: its own start-up code can clear them too.
- **`--move-way ADDR [ADDR ADDR]`** moves the way in of a finished patch, or its parts of 16, 6 and 5 bytes to three places;
  two addresses give the short one of 8 and 5. Nothing else in the patch changes. With **`--ints on`** or **`--ints off`**, for
  a hook where interrupts are always on or always off, the way out is six bytes on the game's own stack, and the way in 8
  bytes at one address. With no address at all it is in the hook's own place, and `--expect` is then 8 bytes or more of the
  whole instructions there: nothing in the game may jump into them. Try it with rubbish under the stack pointer first.
- **`--bank N`** picks the menu's bank. The tool takes the highest below 48 that neither the build nor an option uses, but
  it cannot see a bank that the game itself fills in play: look at that bank's memory after some play, and give another if
  it has changed.
- **`--leave N`** leaves cheat N out of the menu in play. The menu writes a cheat only where the game's own bytes or the
  cheat's are, so leave out one whose place holds a counter or something else in play: it can still be chosen at the start.
- **`--free ADDR:WAS:NOW`** is for a game that uses G or H for something else in play, such as a pause on any key from A to
  G: a change of its own bytes, up to 128 in one run, so that it no longer does. Say so in the patch's notes.
- **A game that is not in play where the build has it:** `--moved BANK:OFFSET:LENGTH:ADDR` for a part that the start copies
  elsewhere; `--live N:BANK:OFFSET:WAS:NOW` for cheat N's bytes in play when the game was packed or scrambled, with
  `--late BANK:OFFSET:HEX:GO`, an instruction of the build that runs once it is unpacked and puts the hook in, or
  `--put BANK:OFFSET:WAS:NOW`, a change to a list the patch's own start code works through. `play_menu.py`'s head has them all.
- **Choose the hook from real play,** not the title, a demo or a pause, in more than one place in the game, and not in an
  interrupt routine that can come while the build has another page at 0, nor in memory the build switches.
  A place that never runs before play is best: a routine that also runs at the title or while a level is unpacked can stop
  the game there. Some games unpack with the R register as the key, and one more instruction in their interrupt breaks it.
- **SP has to be the game's stack there.** Every pass writes four bytes below SP, with the menu never opened. Many games
  draw with SP as a pointer into their pictures, and a hook in such a routine writes over the picture just read, for good:
  the game plays on, with a spoilt font or figure. Stop at the hook many times in real play, in the patch without the menu,
  and look at who touches the four bytes below SP next: they have to be written before they are read.
- **Nothing may jump to the hook's second or third byte.** The tool names the jumps it finds in the build, and a hook in a
  run of like instructions. A jump the game works out as it plays is not in the file: Sir Fred changes the distance of a
  `JR` into a row of `ADD HL,HL`, and a hook in that row ended the game a few seconds into play. Operation Wolf keeps
  the address to go on at in a variable, and lost its mission texts before it stopped. Stop at both addresses, in the patch
  without the menu, for some minutes of real play.
- **Nothing may write the instructions the hook takes the place of.** Many games change a number inside their own code:
  Rod-Land writes the chosen pause key into the `LD A,n` that reads it, which was the hook, and after choosing keys the
  menu no longer opened. The tool names the writes it finds, and the addresses inside the hook that the game loads: some
  write the keys through a pointer. Go through every choice of the game's own controls page, own keys included, start a
  game and a new level, then look at the bytes at the hook and press G+H.
- **A few times a frame at most.** Each pass takes about 200 T-states with interrupts off. A hook in a loop that ran 31
  times a frame cost one game a tenth of its speed and one interrupt in seven.
- **Look at what is at 0 there, many times:** a patch's colour engine may map its own pages at 0 while it draws, and an
  interrupt can come just then. It happens in a few passes of a hundred, and the game crashes with the menu never opened.
  Stop at the hook some hundreds of times in real play and read NextREG `$50`: it has to be the same page every time. If
  it is not, the hook goes in the main loop, for example where the game reads its keys.
- **Play it without opening the menu, begun at several moments:** the hook runs all the time, so a fault in it ends the game
  with the menu never opened. Whether it does can hang on the frame at which the game was begun: one build ended in seven of
  ten starts and played well in the other three. Start it five times, some frames apart, play a while, and do the same with
  the patch as it was before.
- **Look at it with every cheat on:** a cheat such as "no enemies" skips the routine it is for, and a hook in that routine
  opens the menu once and never again.
- **Then try it in play:** from the patch's own start, and with H pressed a moment before G and G before H: it
  opens, every cheat goes on and off, the picture and sound come back, and the game goes on. Look at the picture beside the
  patch without the menu: the score, the figures and the scenery have to be the same. Either key alone must do nothing
  that ends or stops the game. A cheat chosen before the start shows as on, unless the game has since written over it; leave
  out a cheat like that.
- **Add it last** but for the recipe: after cheats, colours, languages and help. It works out `PAK1` and `PKS1` again. A new
  cheat later means adding the menu again, to the patch as it was without it.
- **`nxcr_update.py --was`** brings the recipe beside the new patch along when the patch's cheats change, it gains this
  menu, or `nxc.py rules` adds rules between its options (the views they keep apart go): it checks the recipe against the old patch first, and refuses any other change to the build, and a cheat changed or
  gone if the recipe describes the cheats.
- **A new version number** goes in with `play_menu.py Game.nxc Game.z80 --version 1.5 -o Out.nxc`: the menu's text is part of
  the build, so `nxc.py version` alone leaves the old number there. The new one has to be as long as the old.

## Options that undo each other

Where one option makes another do nothing (painted scenery that brings its own figures, and "No figure outlines"), the two are
never on together: `nxc.py rules Game.nxc Game.z80 --excludes "Painted scenery=No figure outlines" -o Out.nxc`, and turning one
on turns the other off. `rules` sets all of a patch's rules, so name the ones it has as well. The names do not settle it: start
the game with neither, each and both, press the same keys, and compare the pictures. Both the same as one alone, and the other
different from neither: that pair needs the rule.

## Backgrounds

There are two ways, neither run on a real machine:

- **Behind any game, with no patch:** [`.bgshow`](../backgrounds/README.md), which makes the game's black see-through. Good on plain black backgrounds, poor on dithered scenery. It doesn't remove clash.
- **In a patch:** a build with its own background in its banks and start-up code is packaged by `make` as it is. A menu choice of backgrounds is reserved in the format as `L2B1`, and isn't built yet.

## Requirements

- **To apply, list, add a dump or target, import cheats, credit, or set help:** Python 3 and nothing else. The tool
  reads `.z80`, `.sna`, `.tap` and `.tzx` itself, and carries its own ZX0 decoder and the menu stub
  (`firmware/nxcstub.bin`).
- **To make a patch,** and to add a tape release that needs a table of its own: [ZX0](https://github.com/einar-saukas/ZX0)'s
  `zx0` compressor, version 2: set `NXC_ZX0_DIR` to its folder. The builds themselves come from
  [NexClash](https://github.com/bleughb/nexclash), but the tool needs no NexClash checkout.
- **To build the loader, the stub or INSTALL.NEX:** [sjasmplus](https://github.com/z00m128/sjasmplus):
  `sjasmplus --nologo --raw=NEXCLASH firmware/nexclash.asm`, and in `firmware/`,
  `sjasmplus --nologo --raw=nxcstub.bin nxcstub.asm` and `sjasmplus --nologo install.asm`. Tests check that the stub
  and `firmware/INSTALL.NEX` in the repository are their sources. `tools/make_release.py` needs only Python 3 (and
  git, for `KNOWN.TXT`). Making `INSTALL.NEX`'s pictures again needs Pillow, and the ident numpy and ffmpeg.
- **To run the tests:** also the Python `z80` package (`pip install z80`); tests needing what is missing skip.

## Tests

```sh
python -m unittest discover -s tests
```

Tests that need real games or builds skip without them. Set `NXC_EVIDENCE` and `NXC_REFERENCE` to your
own folders of those files. None are included. `tests/vectors/` is made only from synthetic bytes, for
checking another implementation.
