# Contributor coverage of the released NXC catalogue

This pass checked 300 released patches against 2,390 supported original file sets. It reconstructed 9,122 target and view combinations. The 7,294 asset entries include 2,292 with verified edit footprints. The other 5,002 can be exported for inspection. An entry may represent a whole stage, an individual pose, a bank of hardware patterns or a table containing several trainers. Counts measure recipe entries rather than distinct pictures.

110 games have mapped gameplay art, a title, a menu, a palette or audio. The other 190 currently expose loading pictures or trainer tables. Many of those games have enhanced graphics in the playable patch. They still need mappings for contributors to reach that work. The table below lists what the recipes expose for each release.

## Using a recipe

The repository includes a standalone Python reader. Install Pillow and jsonschema in a Python environment. Pass the original files in recipe order, including both sides for a target that specifies two. The reader reconstructs the chosen view through NXC and checks its masked layout hash before accessing the asset. It works offline.

```sh
python tools/nxcr_preview.py "$PATCH" world-1 "$ORIGINAL" --output world-1.png
python tools/nxcr_preview.py export "$PATCH" "$ORIGINAL" --to assets
python tools/nxcr_preview.py import "$PATCH" "$ORIGINAL" --from assets --output "My Game.nxc"
python tools/nxcr_check_release.py "$PATCH" "$ORIGINAL"
```

The first example exports Wizball’s first-zone sky when used with its patch and tape. Use an asset ID from the recipe’s `assets` or `pending_assets` object. The second exports every asset into an empty folder, with a copy of the recipe; the third reads the folder back and writes `My Game.nxc` with its `.nxcr`, `.nfo` and, when the patch has one, its `.nxb`. An unchanged folder gives the same files byte for byte. An `.nxb` beside the patch with the patch’s stem is found by itself. The check command exports every asset in every compatible view, reads each back, rebuilds the release byte for byte and reports how many assets remain pending; it warns about an editable asset whose bytes a view does not mask, because an editor refuses to change it there. The reader handles the codecs described in [the codec reference](../spec/NXCR-CATALOGUE-CODECS.md). The playable game still uses the original and its NXC patch.

The five existing New Zealand Story world sheets retain their IDs, owners and masks for compatibility with the existing NXC Workbench. Chuckie Egg’s A–Z glyph sheet uses the standard `nxcr.mono@1` codec. All newly mapped scenery, colour streams, hardware patterns and audio have preview access. Preview support in a particular Workbench build depends on its installed codecs. The standalone reader exports these files now.

## Evidence for a mapping

- **Release settings and history.** The catalogue includes the patch’s own INF1 information and PRF1 test notes, with machine-local paths omitted. These are the patch author’s historical statements. The current backfill checks are listed separately here. A menu label identifies an option. A mapped asset identifies the bytes a contributor can export.
- **Originals and builds.** Each target carries the original file hashes. Each view carries its own guarded bank hash. Where a reconstructed NEX matches an upstream build record, the recipe also names the record, its output and the SHA-256 of the complete NEX; for a patch with the cheat menu in play that is the NEX as it was before the menu was added, and the recipe says so. A shared original or a verified upstream artwork input can also lead a contributor back to a source sheet. `catalogue.authoring_references` records the distinction, the upstream revision and the SHA-256 of each located input. A shared original alone does not establish that the release used that artwork.
- **Hardware sprites.** An optional OverSpec pass sampled all 385 distinct enhanced-main views after 100 emulated frames. For each nonempty 256-byte hardware slot, every byte had to trace to a consecutive byte in the loaded NEX and equal the byte at that offset. This recovered 70 view-specific pattern sheets in 17 games. The sheet preserves the raw bytes and slot numbers. Scenes reached later, dynamic drawing, composite poses and live palette choices can require more investigation. Reading the resulting recipe needs no emulator.
- **Game-specific graphics.** Green Beret’s four stage maps and four intros were decompressed and checked against the native paintings. Match Day’s pitch and crowd were checked against the painter’s pages and tile order. Cobra’s three playfields and ground strips were compared with the artist pictures and its cached figure patterns with the builder. Renegade III’s four tile sheets were checked against their corresponding paintings at Next palette precision. The Army Moves and Game Over colour streams were compared with the output of the game-specific Spec256 converters. Their original mask and ink semantics are retained.
- **Music and effects.** The register exports cover ten Commando songs and sixteen effects, fourteen Turrican II cues, five Wizball cues and Dragon Ninja’s opening cue. The register values were compared with the respective build inputs after clock conversion and game-specific adjustments. Turrican includes the drum-event index. Sample waveforms and standalone music-project import remain outside those exports.
- **Edits.** The New Zealand Story tests cover both original tape sets, rebuilding with backdrops alone and with smooth scrolling. A separate Chuckie Egg check exported the font, flipped one pixel, and rebuilt both the base and Enhanced NEX from the original. Each differed by one bit and the trainer table was preserved.

## Per-game coverage

“Gameplay and audio” lists exportable categories other than the launcher’s loading picture and the trainer table. A dash means those categories still need mapping. “Editable” counts recipe entries with a declared write owner. The total also includes read-only assets.

| Release | Targets | Views | Assets | Editable | Gameplay and audio | Loading picture | Trainer table |
| --- | ---: | ---: | ---: | ---: | --- | :---: | :---: |
| 3D Stock Car Championship (1988)(Firebird Software) | 11 | 17 | 6 | 6 | palettes, sprites | Yes | Yes |
| Abu Simbel Profanation (1985)(Dinamic)(ES) | 22 | 10 | 2 | 0 | — | Yes | Yes |
| Action Force II (1988)(Virgin Games) | 9 | 8 | 1 | 0 | palettes | — | — |
| Alien 8 (1985)(Ultimate Play The Game) | 6 | 4 | 2 | 0 | — | Yes | Yes |
| Alien Highway (1986)(Vortex)[aka Encounter 2] | 6 | 5 | 4 | 0 | — | Yes | Yes |
| Alter Ego (2011)(RetroSouls)(RU) | 4 | 10 | 33 | 33 | sprites | — | — |
| Altered Beast (1988)(Activision)[128K] | 12 | 5 | 2 | 0 | — | Yes | Yes |
| Amaurote (1987)(Mastertronic Added Dimension) | 6 | 4 | 24 | 0 | sprites | — | — |
| Anarchy (1987)(Rack-It) | 5 | 8 | 1 | 0 | palettes | — | — |
| Ant Attack (1983)(Quicksilva) | 12 | 5 | 0 | 0 | — | — | — |
| Antiquity Jones (2012)(Paul Jenkinson) | 2 | 2 | 1 | 0 | sprites | — | — |
| Arc of Yesod, The (1985)(Thor Computer Software)[128K] | 6 | 5 | 2 | 0 | — | Yes | Yes |
| Arkanoid (1987)(Imagine) | 11 | 3 | 2 | 0 | — | Yes | Yes |
| Arkanoid - Revenge of Doh (1988)(Imagine) | 2 | 12 | 57 | 0 | palettes, sprites | — | — |
| Army Moves (1987)(Imagine)(128K)[re-release] | 5 | 4 | 160 | 160 | palettes, sprites, tiles | Yes | Yes |
| Atic Atac (1983)(Ultimate Play The Game) | 7 | 11 | 2 | 0 | — | Yes | Yes |
| Atom Ant (1990)(Hi-Tec)(48K-128K) | 2 | 3 | 2 | 0 | — | Yes | Yes |
| Auf Wiedersehen Monty (1987)(Gremlin Graphics Software) | 11 | 2 | 2 | 0 | — | Yes | Yes |
| Avenger (1986)(Gremlin Graphics)(128K) | 17 | 12 | 0 | 0 | — | — | — |
| B.C. Bill (1984)(Imagine Software) | 7 | 5 | 0 | 0 | — | — | — |
| Barbarian - The Ultimate Warrior (1987)(Palace) | 7 | 7 | 0 | 0 | — | — | — |
| Barbarian II - The Dungeon of Drax (1988)(Palace) | 5 | 4 | 0 | 0 | — | — | — |
| Batman (1986)(Ocean)[48-128K] | 18 | 17 | 10 | 0 | — | Yes | Yes |
| Batman - The Caped Crusader - A Fete Worse than Death (1988)(Ocean) | 4 | 4 | 52 | 45 | sprites | — | — |
| Batman - The Movie (1989)(Ocean)(128K) | 14 | 5 | 0 | 0 | — | — | — |
| Battlecar Marauder (1988)(Hewson Consultants)(128K) | 10 | 5 | 144 | 25 | sprites | — | — |
| Batty (1987)(Hit-Pak) | 5 | 7 | 62 | 0 | sprites | — | — |
| Beyond the Ice Palace (1988)(Elite Systems)(128K) | 8 | 2 | 2 | 0 | — | Yes | Yes |
| Bomb Jack (1986)(Elite Systems) | 5 | 9 | 2 | 0 | — | Yes | Yes |
| Booty (1984)(Firebird) | 12 | 10 | 2 | 0 | — | Yes | Yes |
| Bounder (1986)(Gremlin Graphics) | 9 | 5 | 1 | 0 | palettes | — | — |
| Bounty Bob Strikes Back (1985)(US Gold) | 6 | 3 | 23 | 0 | sprites | — | — |
| BraveStarr (1987)(Go!)[128K] | 1 | 2 | 2 | 0 | — | Yes | Yes |
| Brian Bloodaxe (1985)(Edge, The) | 7 | 10 | 0 | 0 | — | — | — |
| Bruce Lee (1985)(U.S. Gold) | 8 | 4 | 4 | 0 | sprites | Yes | Yes |
| Bubble Bobble (1987)(Firebird Software)[48-128K] | 3 | 2 | 4 | 0 | sprites | Yes | Yes |
| Bubbler (1987)(Ultimate Play The Game) | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Bugaboo the Flea (1983)(Quicksilva) | 9 | 3 | 14 | 0 | sprites | — | — |
| Cabal (1988)(Ocean)[128K] | 12 | 4 | 4 | 0 | sprites | Yes | Yes |
| Carlos Sainz - Campeonato del Mundo de Rallies (1990)(Zigurat)(48K-128K)(ES) | 8 | 5 | 0 | 0 | — | — | — |
| Castle Master (1990)(Incentive) | 7 | 10 | 6 | 0 | — | Yes | Yes |
| Cauldron (1985)(Palace) | 11 | 7 | 2 | 0 | — | Yes | Yes |
| Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software) | 13 | 14 | 8 | 0 | — | Yes | Yes |
| Chase H.Q. (1989)(Ocean)(128K) | 20 | 28 | 2 | 0 | — | Yes | Yes |
| Chuckie Egg (1983)(A'n'F) | 16 | 8 | 6 | 1 | fonts, sprites | Yes | Yes |
| Chuckie Egg 2 (1985)(A'n'F) | 8 | 3 | 153 | 0 | palettes, sprites | — | — |
| Cisco Heat (1991)(Image Works)(128K) | 1 | 6 | 2 | 0 | — | Yes | Yes |
| City Connection (1988)(Lemos, Manuel) | 4 | 6 | 2 | 0 | palettes, sprites | — | — |
| Cobra (1986)(Ocean) | 13 | 8 | 95 | 4 | hud, palettes, sprites | Yes | Yes |
| Comando Quatro (1989)(Zigurat)(ES) | 9 | 6 | 2 | 0 | — | Yes | Yes |
| Comando Tracer (1989)(Dinamic Software)(es) | 15 | 6 | 2 | 0 | — | Yes | Yes |
| Commando (1985)(Elite Systems) | 11 | 12 | 28 | 0 | music, sfx | Yes | Yes |
| Contact Sam Cruise (1986)(Microsphere) | 10 | 9 | 0 | 0 | — | — | — |
| Cookie (1983)(Ultimate Play The Game)[16K] | 14 | 11 | 3 | 0 | — | Yes | Yes |
| Corona Encantada, La (2009)(Karoshi Corporation - RELEVO Videogames)(48K-128K)(ES) | 3 | 3 | 65 | 64 | palettes, sprites | — | — |
| Curse of Sherwood, The (1987)(Mastertronic) | 7 | 7 | 162 | 0 | sprites | — | — |
| Cybernoid - The Fighting Machine (1988)(Hewson Consultants)(128K) | 8 | 3 | 4 | 0 | sprites | Yes | Yes |
| Cybernoid II - The Revenge (1988)(Hewson Consultants)(128K) | 8 | 3 | 2 | 0 | — | Yes | Yes |
| Cyberun (1985)(Ultimate Play The Game) | 3 | 4 | 2 | 0 | — | Yes | Yes |
| Cyclone (1985)(Vortex) | 18 | 12 | 2 | 0 | — | Yes | Yes |
| Dan Dare - Pilot of the Future (1986)(Virgin Games) | 8 | 2 | 3 | 0 | sprites | Yes | Yes |
| Dan Dare II - Mekon's Revenge (1988)(Virgin Games) | 4 | 6 | 62 | 0 | sprites | — | — |
| Darkman (1991)(Ocean)[128K] | 1 | 1 | 2 | 0 | — | Yes | Yes |
| Deathchase (1983)(Micromega) | 14 | 5 | 0 | 0 | — | — | — |
| Denizen (1988)(Players) | 4 | 3 | 34 | 0 | palettes, sprites | — | — |
| Dizzy - The Ultimate Cartoon Adventure (1987)(Code Masters) | 11 | 8 | 2 | 0 | — | Yes | Yes |
| Dizzy 2 - Treasure Island Dizzy (1989)(Code Masters)(128K) | 7 | 5 | 2 | 0 | — | Yes | Yes |
| Dizzy 3 - Fantasy World Dizzy (1989)(Code Masters)(128K) | 6 | 5 | 2 | 0 | — | Yes | Yes |
| Dizzy 4 - Magicland Dizzy (1990)(Code Masters)(128K) | 4 | 5 | 2 | 0 | — | Yes | Yes |
| Dizzy 6 - Dizzy, Prince of the YolkFolk (1991)(Code Masters)(128K) | 5 | 5 | 2 | 0 | — | Yes | Yes |
| Dizzy V - Spellbound Dizzy (1991)(Codemasters) | 4 | 4 | 4 | 0 | sprites | Yes | Yes |
| Dizzy VII - Crystal Kingdom Dizzy (1992)(Codemasters)[128K] | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Double Dragon (1988)(Mastertronic Plus) | 3 | 4 | 4 | 0 | — | Yes | Yes |
| Draconus (1988)(Zeppelin Games) | 11 | 3 | 132 | 0 | palettes, sprites | — | — |
| Dragon Ninja (1988)(Imagine Software)[128K] | 12 | 8 | 3 | 0 | music, palettes | Yes | — |
| Dragonia (1988)(Astros Productions) | 2 | 3 | 1 | 0 | sprites | — | — |
| Dragontorc (1985)(Hewson Consultants) | 7 | 3 | 0 | 0 | — | — | — |
| Druid (1986)(Firebird) | 4 | 4 | 0 | 0 | — | — | — |
| Dun Darach (1985)(Gargoyle Games) | 15 | 8 | 0 | 0 | — | — | — |
| Dustin (1987)(Dinamic)(ES) | 19 | 6 | 1 | 0 | palettes | — | — |
| Dynamite Dan (1985)(Mirrorsoft) | 14 | 11 | 6 | 0 | sprites | Yes | Yes |
| Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft) | 15 | 16 | 7 | 0 | — | Yes | Yes |
| Elevator Action (1987)(Quicksilva) | 12 | 3 | 1 | 0 | sprites | — | — |
| Elite (1985)(Firebird) | 4 | 2 | 1 | 0 | — | Yes | — |
| Elite (1985)(Firebird) | 5 | 6 | 1 | 0 | — | Yes | — |
| Elite (1985)(Firebird) | 6 | 7 | 1 | 0 | — | Yes | — |
| Enduro Racer (1987)(Activision) | 9 | 17 | 0 | 0 | — | — | — |
| Enigma Force (1985)(Beyond) | 7 | 11 | 0 | 0 | — | — | — |
| Espada Sagrada, La (1990)(Topo Soft) | 7 | 2 | 0 | 0 | — | — | — |
| Eugene - Lord of the Bathroom (1999)(Manic Miner Technologies) | 4 | 2 | 0 | 0 | — | — | — |
| Everyone's a Wally (1985)(Mikro-Gen) | 9 | 9 | 2 | 0 | — | Yes | Yes |
| Exolon (1987)(Hewson Consultants)(128K) | 9 | 4 | 4 | 0 | sprites | Yes | Yes |
| Fairlight (1985)(The Edge)(128K) | 3 | 3 | 0 | 0 | — | — | — |
| Fantastic Voyage (1984)(Quicksilva) | 9 | 3 | 2 | 0 | palettes, sprites | — | — |
| Fat Worm Blows a Sparky (1986)(Durell) | 5 | 10 | 0 | 0 | — | — | — |
| Finders Keepers (1985)(Mastertronic)[Magic Knight 1] | 15 | 8 | 2 | 0 | — | Yes | Yes |
| Firelord (1986)(Hewson Consultants) | 10 | 5 | 2 | 0 | — | Yes | Yes |
| Flying Shark (1987)(Firebird) | 2 | 2 | 2 | 0 | — | Yes | Yes |
| Frank N Stein Re-booted (2011)(Colin Stewart) | 2 | 5 | 852 | 852 | sprites | — | — |
| Frankie Goes to Hollywood (1985)(Ocean)[aka Frankie - The Computer Game] | 4 | 3 | 0 | 0 | — | — | — |
| Fred (1983)(Indescomp)(es) | 14 | 13 | 37 | 0 | fonts, sprites, text, title | Yes | — |
| Freddy Hardest (1987)(Dinamic Software) | 19 | 2 | 0 | 0 | — | — | — |
| Galaxians (1982)(Artic Computing) | 12 | 6 | 0 | 0 | — | — | — |
| Game Over (1987)(Imagine)(128K)[re-release] | 4 | 5 | 195 | 195 | fonts, palettes, sprites | Yes | Yes |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | 7 | 4 | 2 | 0 | — | Yes | Yes |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | 9 | 3 | 2 | 0 | — | Yes | Yes |
| Gauntlet (1986)(US Gold) | 6 | 4 | 4 | 4 | palettes | — | Yes |
| Ghosts 'n Goblins (1986)(Elite Systems) | 3 | 5 | 2 | 0 | — | Yes | Yes |
| Ghouls 'n' Ghosts (1989)(U.S. Gold) | 2 | 3 | 0 | 0 | — | — | — |
| Great Escape, The (1986)(Ocean) | 11 | 4 | 5 | 0 | sprites | Yes | Yes |
| Green Beret (1986)(Imagine) | 13 | 10 | 5 | 5 | palettes | Yes | Yes |
| Gryzor (1987)(Ocean)(48K-128K) | 10 | 4 | 2 | 0 | — | Yes | Yes |
| Gunfright (1985)(Ultimate Play The Game) | 1 | 3 | 2 | 0 | — | Yes | Yes |
| Gunrunner (1987)(Hewson Consultants) | 10 | 5 | 2 | 0 | — | Yes | Yes |
| Gyroscope (1985)(Melbourne House) | 4 | 5 | 2 | 0 | palettes, sprites | — | — |
| H.A.T.E. (1989)(Gremlin Graphics) | 3 | 4 | 58 | 47 | sprites | — | — |
| H.E.R.O. (1984)(Activision) | 11 | 8 | 0 | 0 | — | — | — |
| Halls of the Things (1983)(Crystal Computing) | 6 | 3 | 30 | 0 | sprites | — | — |
| Hard Drivin' (1989)(Domark)(128K) | 8 | 7 | 2 | 0 | — | Yes | Yes |
| Harrier Attack! (1983)(Durell) | 12 | 10 | 24 | 0 | sprites | — | — |
| Head over Heels (1987)(Ocean)(128K) | 10 | 7 | 2 | 0 | — | Yes | Yes |
| Heartbroken (1989)(Atlantis Software) | 8 | 10 | 3 | 0 | — | Yes | Yes |
| Heartland (1986)(Odin Computer Graphics) | 6 | 2 | 2 | 0 | — | Yes | Yes |
| Herbert's Dummy Run (1985)(Mikro-Gen) | 5 | 6 | 2 | 0 | — | Yes | Yes |
| Hero Quest (1991)(Gremlin Graphics) | 7 | 4 | 58 | 0 | palettes, sprites | — | — |
| Highway Encounter (1985)(Vortex) | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Hobgoblin (1991)(Atlantis) | 4 | 3 | 1 | 0 | sprites | — | — |
| Hop 'n' Chop v1 (1995)(Redwood Designs)(48K-128K) | 5 | 7 | 1 | 0 | sprites | — | — |
| How to be a Complete Bastard (1987)(Virgin Games) | 5 | 5 | 0 | 0 | — | — | — |
| Hudson Hawk (1991)(Ocean)(128K) | 2 | 5 | 0 | 0 | — | — | — |
| Hydrofool (1987)(Faster Than Light) | 11 | 5 | 1 | 0 | palettes | — | — |
| Hyper Sports (1985)(Imagine) | 15 | 6 | 204 | 0 | palettes, sprites | — | — |
| Hysteria (1987)(Software Projects) | 22 | 9 | 2 | 0 | — | Yes | Yes |
| Ikari Warriors (1988)(Elite Systems)(48K-128K) | 12 | 7 | 2 | 0 | title | — | Yes |
| Impossaball (1987)(Hewson Consultants)(48K-128K) | 10 | 5 | 0 | 0 | — | — | — |
| Impossamole (1990)(Gremlin Graphics Software) | 12 | 8 | 8 | 0 | — | Yes | Yes |
| Incredible Shrinking Fireman, The (1986)(Mastertronic) | 13 | 8 | 2 | 0 | — | Yes | Yes |
| Inferno (1993)(Proxima Software) | 4 | 8 | 1 | 0 | — | Yes | — |
| Inside Outing (1988)(The Edge) | 3 | 4 | 0 | 0 | — | — | — |
| International Karate (1985)(System 3) | 9 | 3 | 0 | 0 | — | — | — |
| Into the Eagle's Nest (1987)(Pandora)(128K) | 1 | 3 | 3 | 0 | sprites | Yes | Yes |
| Jack the Nipper (1986)(Gremlin Graphics Software) | 10 | 7 | 2 | 0 | — | Yes | Yes |
| Jack the Nipper II - In Coconut Capers (1987)(Gremlin Graphics Software) | 9 | 5 | 2 | 0 | — | Yes | Yes |
| Jason's Gem (1985)(Mastertronic) | 5 | 4 | 38 | 0 | palettes, sprites | — | — |
| Jet Pac (1983)(Ultimate Play The Game)(16K) | 9 | 5 | 2 | 0 | — | Yes | Yes |
| Jet Set Willy (1984)(Software Projects) | 21 | 11 | 2 | 0 | — | Yes | Yes |
| Jet Set Willy II (1985)(Software Projects) | 15 | 7 | 0 | 0 | — | — | — |
| Jilly's Farm Volume 1 - SokoBAArn! (2017)(Bob's Stuff) | 1 | 3 | 1 | 0 | — | Yes | — |
| Karnov (1988)(Electric Dreams) | 6 | 3 | 69 | 0 | sprites | — | — |
| Knight Lore (1984)(Ultimate Play The Game) | 5 | 3 | 2 | 0 | — | Yes | Yes |
| Knight Tyme (1986)(Mastertronic Added Dimension)(128K) | 6 | 5 | 2 | 0 | — | Yes | Yes |
| Kokotoni Wilf (1984)(Elite Systems)(48K) | 12 | 5 | 0 | 0 | — | — | — |
| Kosmos (1989)(Atlantis Software) | 9 | 5 | 2 | 0 | — | Yes | Yes |
| La Abadia del Crimen (1988)(Opera Soft)(es) | 4 | 27 | 176 | 174 | fonts, hud, menus, palettes, sprites, text, tiles, title | Yes | Yes |
| Laser Squad (1988)(Target Games) | 7 | 4 | 1 | 0 | sprites | — | — |
| Last Ninja 2 (1988)(System 3) | 1 | 2 | 407 | 0 | sprites | — | — |
| Legend of Avalon, The (1984)(Hewson Consultants) | 8 | 9 | 214 | 0 | palettes, sprites | — | — |
| Lemmings (1991)(Psygnosis) | 1 | 3 | 2 | 0 | palettes, sprites | — | — |
| Lemmings (1991)(Psygnosis) | 2 | 16 | 298 | 0 | sprites | — | — |
| Light Force (1986)(Faster Than Light) | 17 | 10 | 105 | 0 | fonts, masks, menus, sprites, text, tiles | Yes | — |
| Lode Runner (1984)(Software Projects)(128K) | 2 | 4 | 3 | 0 | playfields | Yes | Yes |
| Lunar Jetman (1983)(Ultimate Play The Game) | 7 | 3 | 2 | 0 | — | Yes | Yes |
| M.O.V.I.E. (1986)(Imagine) | 16 | 9 | 2 | 0 | — | Yes | Yes |
| Mad Mix 2 - en el Castillo de los Fantasmas (1990)(Topo Soft)(128K)(ES) | 5 | 3 | 2 | 0 | — | Yes | Yes |
| Mad Mix Game (1988)(Topo Soft)(ES) | 10 | 3 | 64 | 41 | palettes, sprites | — | — |
| Magnetron (1988)(Firebird) | 6 | 4 | 0 | 0 | — | — | — |
| Majikazo (2012)(RetroWorks) | 2 | 2 | 1 | 0 | sprites | — | — |
| Manic Miner (1983)(Bug-Byte Software) | 26 | 13 | 2 | 0 | sprites | — | Yes |
| Marsport (1985)(Gargoyle Games) | 11 | 6 | 0 | 0 | — | — | — |
| Martianoids (1987)(Ultimate Play The Game) | 3 | 3 | 2 | 0 | — | Yes | Yes |
| Match Day (1984)(Ocean) | 10 | 7 | 8 | 8 | palettes, sprites | Yes | — |
| Match Day II (1987)(Ocean) | 14 | 10 | 9 | 0 | sprites | Yes | Yes |
| Match Point (1984)(Sinclair Research) | 10 | 8 | 0 | 0 | — | — | — |
| Mercenary - Escape from Targ (1987)(Novagen) | 9 | 9 | 0 | 0 | — | — | — |
| Metabolis (1985)(Gremlin Graphics Software) | 9 | 5 | 2 | 0 | — | Yes | Yes |
| Midnight Resistance (1990)(Ocean)(128K) | 8 | 3 | 2 | 0 | — | Yes | Yes |
| Mikie (1985)(Imagine) | 9 | 3 | 0 | 0 | — | — | — |
| Misterio del Nilo, El (1987)(Zigurat Software) | 10 | 5 | 0 | 0 | — | — | — |
| Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair) | 6 | 4 | 2 | 0 | — | Yes | Yes |
| Monty is Innocent (1985)(Gremlin Graphics Software) | 9 | 5 | 2 | 0 | — | Yes | Yes |
| Monty on the Run (1985)(Gremlin Graphics Software) | 15 | 6 | 2 | 0 | — | Yes | Yes |
| Motos (1987)(Mastertronic Added Dimension) | 5 | 5 | 200 | 0 | sprites | — | — |
| Ms. Pac-Man (1984)(Atarisoft)(128K) | 3 | 2 | 0 | 0 | — | — | — |
| Navy Moves (1988)(Dinamic Software)(Part 1) | 7 | 7 | 0 | 0 | — | — | — |
| Navy SEALs (1991)(Ocean)(128K) | 11 | 4 | 0 | 0 | — | — | — |
| Nebulus (1987)(Hewson Consultants) | 11 | 7 | 0 | 0 | — | — | — |
| Nemesis the Warlock (1987)(Erbe Software)[re-release] | 3 | 4 | 3 | 0 | — | Yes | Yes |
| Nether Earth (1987)(Argus Press Software) | 9 | 6 | 0 | 0 | — | — | — |
| New Zealand Story, The (1989)(Ocean)(48K-128K) | 5 | 4 | 25 | 25 | palettes, sprites | Yes | Yes |
| Nightshade (1985)(Ultimate Play The Game) | 3 | 5 | 2 | 0 | — | Yes | Yes |
| Nodes of Yesod (1985)(Odin Computer Graphics)(128K) | 5 | 7 | 5 | 5 | palettes, sprites | Yes | Yes |
| North Star (1988)(Gremlin Graphics Software) | 11 | 5 | 2 | 0 | — | Yes | Yes |
| Nosferatu the Vampyre (1986)(Piranha) | 10 | 3 | 0 | 0 | — | — | — |
| Oddi The Viking (2010)(Digital Brains) | 4 | 4 | 1 | 0 | palettes | — | — |
| Official Father Christmas Game, The (1989)(Alternative) | 8 | 4 | 2 | 0 | — | Yes | Yes |
| Olli & Lissa - The Ghost of Shilmoore Castle (1986)(Firebird Software) | 3 | 3 | 2 | 0 | — | Yes | Yes |
| Olli & Lissa II - Halloween (1987)(Silverbird Software) | 10 | 8 | 2 | 0 | — | Yes | Yes |
| Olli & Lissa III - The Candlelight Adventure (1989)(Codemasters) | 7 | 5 | 2 | 0 | — | Yes | Yes |
| Operation Wolf (1988)(Ocean) | 23 | 10 | 0 | 0 | — | — | — |
| Outcast (1987)(CRL Group) | 7 | 6 | 60 | 0 | palettes, sprites | — | — |
| Pac-Mania (1988)(Grandslam)(128K) | 9 | 4 | 4 | 0 | sprites | Yes | Yes |
| Page and the Curse of the Pharaoh (2015-01-23)(T.D.F. micro-visions)(48K-128K) | 1 | 3 | 2 | 0 | — | Yes | Yes |
| Pang (1990)(Ocean)(128K) | 2 | 14 | 0 | 0 | — | — | — |
| Paperboy (1986)(Elite Systems) | 14 | 9 | 38 | 38 | sprites | — | — |
| Pentagram (1986)(Ultimate Play The Game) | 3 | 3 | 2 | 0 | — | Yes | Yes |
| Phantomas (1986)(Dinamic)(ES) | 9 | 5 | 0 | 0 | — | — | — |
| Pinball Wizard (1983)(CP)(16K) | 8 | 5 | 1 | 0 | sprites | — | — |
| Pippo (1986)(Mastertronic) | 4 | 12 | 0 | 0 | — | — | — |
| Platoon (1988)(Ocean)[128K] | 1 | 3 | 2 | 0 | — | Yes | Yes |
| Pogo (1984)(Ocean Software) | 10 | 11 | 0 | 0 | — | — | — |
| Power Drift (1989)(Activision) | 6 | 3 | 86 | 0 | sprites | — | — |
| Preliminary Monty (2009)(Zhiglov, Andrew) | 2 | 2 | 0 | 0 | — | — | — |
| Pssst (1983)(Ultimate Play The Game)[16K] | 10 | 8 | 3 | 0 | — | Yes | Yes |
| Pyjamarama (1984)(Mikro-Gen) | 1 | 3 | 2 | 0 | — | Yes | Yes |
| Quadrax (1994)(Ultrasoft) | 2 | 7 | 1 | 0 | palettes | — | — |
| Quazatron (1986)(Hewson Consultants) | 11 | 16 | 2 | 0 | palettes | — | Yes |
| R-Type (1988)(Electric Dreams Software) | 8 | 12 | 2 | 0 | — | Yes | Yes |
| R-Type (1988)(Electric Dreams Software) | 1 | 3 | 2 | 0 | — | Yes | Yes |
| Rainbow Islands - The Story of Bubble Bobble 2 (1990)(Ocean)(128K) | 16 | 11 | 2 | 0 | — | Yes | Yes |
| Rambo - First Blood Part II (1985)(Ocean) | 14 | 5 | 2 | 0 | — | Yes | Yes |
| Rampage (1987)(Activision) | 12 | 8 | 165 | 0 | palettes, sprites | — | — |
| Ranarama (1987)(Hewson Consultants) | 4 | 4 | 1 | 0 | palettes | — | — |
| Rastan Saga (1988)(Imagine) | 6 | 3 | 0 | 0 | — | — | — |
| Rebelstar - 1 Player (1986)(Firebird) | 9 | 6 | 1 | 0 | sprites | — | — |
| Renegade (1987)(Imagine)(128K) | 2 | 5 | 2 | 0 | — | Yes | Yes |
| Renegade III - The Final Chapter (1989)(Imagine Software)[48-128K] | 9 | 3 | 6 | 0 | playfields | Yes | Yes |
| Rex (1988)(Martech)(128K) | 8 | 2 | 0 | 0 | — | — | — |
| Rick Dangerous (1989)(Firebird Software)[48-128K] | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Rick Dangerous 2 (1990)(Micro Style)(48K-128K) | 4 | 4 | 3 | 0 | — | Yes | Yes |
| Road Runner and Wile E. Coyote (1991)(Hi-Tec Software)[48-128K] | 4 | 6 | 4 | 0 | — | Yes | Yes |
| Robin of the Wood (1985)(Odin Computer Graphics) | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Robocop (1988)(Ocean)[128K] | 11 | 3 | 2 | 0 | — | Yes | Yes |
| RoboCop 2 (1990)(Ocean) | 10 | 4 | 0 | 0 | — | — | — |
| Rocky Horror Show, The (1985)(CRL Group) | 4 | 5 | 0 | 0 | — | — | — |
| Rod-Land (1991)(Storm) | 7 | 12 | 317 | 244 | palettes, sprites | — | — |
| Roller Coaster (1986)(Elite Systems) | 13 | 7 | 182 | 0 | sprites | — | — |
| Ruff and Reddy in the Space Adventure (1990)(Hi-Tec)(128K) | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Saboteur II (1987)(Durell) | 9 | 3 | 57 | 0 | sprites | — | — |
| Saboteur! (1985)(Durell) | 23 | 3 | 109 | 0 | palettes, sprites | — | — |
| Sabre Wulf (1984)(Ultimate Play The Game) | 6 | 7 | 2 | 0 | — | Yes | Yes |
| Sacred Armour of Antiriad, The (1986)(Palace) | 14 | 7 | 0 | 0 | — | — | — |
| Sai Combat (1986)(Mirrorsoft) | 12 | 10 | 57 | 13 | palettes, sprites | — | — |
| Scooby Doo in the Castle Mystery (1986)(Elite Systems) | 15 | 3 | 2 | 0 | — | Yes | Yes |
| Scuba Dive (1983)(Durell) | 13 | 7 | 284 | 0 | sprites | — | — |
| Sentinel, The (1987)(Firebird) | 5 | 5 | 0 | 0 | — | — | — |
| Seymour at the Movies (1991)(Codemasters)[128K] | 1 | 8 | 1 | 0 | — | Yes | — |
| Shadow Warriors (1990)(Ocean)(128K) | 4 | 7 | 0 | 0 | — | — | — |
| Silkworm (1989)(Virgin Games)(128K) | 1 | 3 | 2 | 0 | — | Yes | Yes |
| Simpsons - Bart vs the Space Mutants (1991)(Ocean)[128K] | 1 | 2 | 2 | 0 | — | Yes | Yes |
| Sir Fred (1986)(Made in Spain) | 15 | 6 | 0 | 0 | — | — | — |
| Sir Lancelot (1984)(Melbourne House) | 12 | 7 | 0 | 0 | — | — | — |
| Smash TV (1991)(Ocean)(128K) | 8 | 4 | 2 | 0 | — | Yes | Yes |
| Snare (1992)(Beyond Belief)(128K) | 3 | 2 | 0 | 0 | — | — | — |
| Soldier of Fortune (1988)(Firebird) | 4 | 4 | 0 | 0 | — | — | — |
| Solomon's Key (1987)(U.S. Gold) | 6 | 5 | 2 | 0 | — | Yes | Yes |
| Space Harrier (1986)(Elite Systems) | 6 | 4 | 2 | 0 | — | Yes | Yes |
| Spellbound (1985)(Mastertronic Added Dimension)(128K) | 2 | 3 | 2 | 0 | — | Yes | Yes |
| Spindizzy (1986)(Electric Dreams) | 7 | 3 | 0 | 0 | — | — | — |
| Starquake (1985)(Bubble Bus) | 17 | 9 | 2 | 0 | — | Yes | Yes |
| Stormbringer (1987)(Mastertronic Added Dimension)[128K][Magic Knight 4] | 6 | 4 | 2 | 0 | — | Yes | Yes |
| Stormlord (1989)(Hewson Consultants) | 7 | 5 | 3 | 0 | — | Yes | Yes |
| Strike Force Cobra (1986)(Piranha) | 3 | 6 | 0 | 0 | — | — | — |
| Super Tank Simulator (1989)(Codemasters) | 3 | 34 | 5 | 3 | palettes, sprites | Yes | — |
| Switchblade (1991)(Gremlin Graphics) | 6 | 2 | 1 | 0 | palettes | — | — |
| Target - Renegade (1988)(Imagine)(128K) | 9 | 3 | 2 | 0 | — | Yes | Yes |
| Technician Ted (1984)(Hewson Consultants) | 6 | 8 | 195 | 0 | palettes, sprites | — | — |
| Teenage Mutant Hero Turtles (1990)(Image Works) | 9 | 6 | 73 | 0 | palettes, sprites | — | — |
| Terra Cresta (1986)(Imagine)(128K) | 5 | 3 | 0 | 0 | — | — | — |
| Terramex (1987)(Grandslam Entertainments)(128K) | 11 | 9 | 0 | 0 | — | — | — |
| That Sinking Feeling (2017-08-02)(Sunteam)(48K-128K) | 1 | 4 | 7 | 7 | fonts, palettes, sprites, tiles | Yes | Yes |
| Three Weeks in Paradise (1985)(Mikro-Gen)(48K) | 13 | 9 | 0 | 0 | — | — | — |
| Three Weeks in Paradise (1986)(Mikro-Gen)(128K) | 6 | 4 | 2 | 0 | — | Yes | Yes |
| Throne of Fire (1987)(Melbourne House) | 4 | 5 | 105 | 0 | sprites | — | — |
| Through the Trap Door (1987)(Piranha) | 14 | 8 | 0 | 0 | — | — | — |
| Thrust (1986)(Firebird) | 9 | 11 | 0 | 0 | — | — | — |
| Thunderbirds (1989)(Grandslam)(128K) | 6 | 2 | 0 | 0 | — | — | — |
| Tir Na Nog (1984)(Gargoyle Games) | 11 | 12 | 180 | 174 | palettes, sprites | — | — |
| Trantor - The Last Stormtrooper (1987)(Go!) | 7 | 2 | 2 | 0 | — | Yes | Yes |
| Tranz Am (1983)(Ultimate Play The Game)[16K] | 8 | 8 | 3 | 0 | — | Yes | Yes |
| Trashman (1984)(New Generation) | 6 | 6 | 60 | 60 | sprites | — | — |
| Turmoil (1984)(Bug-Byte) | 6 | 5 | 60 | 59 | palettes, sprites | — | — |
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K] | 3 | 8 | 15 | 0 | music | — | Yes |
| Under Ground (1988)(System 4)(ES) | 8 | 6 | 1 | 0 | sprites | — | — |
| Underwurlde (1984)(Ultimate Play The Game) | 6 | 3 | 2 | 0 | — | Yes | Yes |
| Untouchables, The (1989)(Ocean) | 14 | 2 | 215 | 0 | palettes, sprites | — | — |
| Uridium (1985)(Hewson Consultants) | 11 | 6 | 2 | 0 | — | Yes | Yes |
| Uridium Plus (1987)(Andrew Braybrook - Dominic Robinson) | 3 | 3 | 1 | 0 | sprites | — | — |
| Venturama (1992)(Your Sinclair) | 6 | 9 | 1 | 0 | sprites | — | — |
| Video Pool (1985)(Oxford Computer Publishing) | 8 | 5 | 1 | 0 | sprites | — | — |
| Wanted! Monty Mole (1984)(Gremlin Graphics Software) | 13 | 13 | 9 | 0 | — | Yes | Yes |
| Way of the Tiger (1986)(Kixx) | 12 | 4 | 0 | 0 | — | — | — |
| Wheelie (1983)(Microsphere) | 15 | 8 | 127 | 0 | palettes, sprites | — | — |
| Where Time Stood Still (1988)(Ocean) | 14 | 11 | 107 | 0 | fonts, hud, inventory, maps, masks, menus, music, playfields, sfx, sprites, text, tiles | Yes | — |
| Who Dares Wins II (1986)(Alligata Software) | 12 | 5 | 0 | 0 | — | — | — |
| Winter Sports (1985)(Electric Dreams Software) | 4 | 8 | 4 | 0 | — | Yes | Yes |
| Wizball (1987)(Ocean)[48-128K] | 6 | 5 | 15 | 0 | hud, music, playfields, sprites | — | Yes |
| WWF WrestleMania (1991)(Ocean) | 2 | 2 | 0 | 0 | — | — | — |
| Yie Ar Kung-Fu (1985)(Imagine Software) | 2 | 4 | 2 | 0 | — | Yes | Yes |
| Zombie Calavera Prologue (2010)(Ubhres Productions) | 5 | 6 | 1 | 0 | sprites | — | — |
| Zynaps (1987)(Hewson Consultants) | 11 | 4 | 1 | 0 | palettes | — | — |
