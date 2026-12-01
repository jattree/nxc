# Mods as patch options

A mod of a game, made by other people, can become options on a patch's menu when its authors agree. The builder lays
the authors' own code and data over a NexClash build, with a little glue where the two meet, and writes one build per
option, each the same length and banks as the build it starts from. `nxc.py make` then packages them as toggles, as
any toggle is. Neither the game nor the mod is in this repository: both come from the files the maker has, each checked
by MD5.

## R-Type 1.2: the R-Type GT mod (Goodboy & Tiboh, 2019)

Goodboy & Tiboh's TR-DOS version of R-Type (`RTYPE_GT.SCL`, from `RTYPE_GT.zip`) adds AY music, AY sound effects and a
Kempston mouse to the tape game, with a setup screen that turns each on. They agreed to it going out as an nxc patch.
R-Type 1.2 is Dean Woodyatt's R-Type 1.1 with three toggles more:

| Toggle | What it is | The authors' parts | Where |
|---|---|---|---|
| Music | The music on every level and at the title, each boss, a level done, mission over and the continue screen (16 tunes), with the music's own AY sound effects | the sound bank (player, tunes and effects, 16,286 bytes), 21 effect numbers, the effect hand-over | bank 26; the glue in page 24 |
| AY effects, no music | The mod's other AY sound effects in place of the beeper ones, no music | the effects player (0xF87C-0xFB44), the interrupt's three sound tasks, 2 effect numbers | bank 0 |
| Kempston mouse | The ship follows the mouse; a mouse button starts the game and fires | the driver (0xF618-0xF796) and its hooks | bank 4; banks 0, 2, 5 |

Music and AY effects, no music are never on together (the mod's own switch has those two settings); both off is the
original beeper sound. The mod's cheat is Dean's trainer 1, Infinite lives, byte for byte.

**Where the mod and Dean's build meet.** The mod pages through port 7FFD, which on the Next maps the ROM over slots 0
and 1 and so hides Dean's hook page: every paging here is an MMU write. `rtype_gt.asm`, the glue, sits in Dean's hook
page (8K page 24) from 0x3E40, after the register block his start-up writes at 0x3E00: his hooks end at 0x3A6F and his
flag map and paint buffer take 0x3B00-0x3DBF. It ticks the authors' player from the game's interrupt (0xBE2D), with
bank 26 mapped at 0xC000 as the mod had its bank 7, on a stack of its own, and starts the tunes where the mod's own
hooks start them: a life (the level's tune), the title, a level done, a boss, mission over, the continue screen, and
level 8's boss once a level load. It quietens the AY at the pause, which the game spends with interrupts off. The
mouse's two pagings of bank 4 become MMU7 writes of the same length, in place.

**Bank 26.** Banks 24-27 are Dean's outlined-graphic pages; R-Type's 8 outlined graphics take 16 patterns, all in
page 49, so pages 50-55 (banks 25-27) are listed and empty. In OverSpec, Dean's build played through levels 1-8 (77,000
frames) never mapped them in any slot, and never started Layer 2 in banks 22-27.

**Left out** of the mod, as changes to timing or logic the sound does not need: its longer mission-over wait, interrupts
left on in the pause, its title wait and a 25-byte change to level 8. Also not carried: its own loader and memory map,
the GET READY screen and its tune (Dean's build loads a level from memory with no wait), and the start-up scroll's
mouse setting (Dean's build starts past the scroll).

### Making it

```sh
python3 tools/mods/rtype_gt.py builds --patch11 R-TYPE-1.1.nxc --tape "R-Type (1988)(Electric Dreams)[a2].tap" \
    --scl RTYPE_GT.SCL -o OUT_DIR
python3 tools/mods/rtype_gt.py patch --patch11 R-TYPE-1.1.nxc --tape "R-Type (1988)(Electric Dreams)[a2].tap" \
    --scl RTYPE_GT.SCL --dumps DUMPS_DIR -o "R-Type (1988)(Electric Dreams Software).nxc"
```

`builds` rebuilds Dean's build from R-Type 1.1 and the plain tape (MD5 16e4645e), runs the mod's own Hrust 1 depacker
on the SCL's sound bank and game, and writes `base.nex`, `intro.nex`, `start.z80`, `music.nex`, `effects.nex` and
`mouse.nex`. `patch` remakes the patch with Dean's 1.1 recipe, all read from the 1.1 patch: its 7 tape targets (their
byte maps and names), tape banks 58-61, its known-bad dumps, the Advanced intro screen toggle and its 4 trainers; with
the three toggles as logic toggles and the rule that Music excludes AY effects, no music. `--dumps` is a folder holding
every dump 1.1 accepts or refuses, found by MD5. `rtype_gt.fields` holds the INF1, PRF1 and HLP1 lines that change.

Needs Python 3, sjasmplus, the `z80` package (`pip install z80`) and, for `patch`, the zx0 compressor
(`NXC_ZX0_DIR`). `tests/test_rtype_gt.py` runs the glue on a Z80; with the plain tape and the SCL under
`NXC_REFERENCE` it also checks the builder makes again the builds the published patch rebuilds.
