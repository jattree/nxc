# The launcher's clips: coverage

Made by `tools/show_batch.py` (spec/SHOW-FORMAT.md). The rule: a patch with an Enhanced colours option has a reel of our build with Enhanced on; any other patch, a reel of our build; the original game is never the reel. A row a published patch: what the rule wants ("Should show"), what its reel shows, its clips and their size, whether its video was made, and a note: the route its reel came by (drift: our build played from its own start on the recording's keys; snapshot: built from the recording's state at a scene change), or why the patch falls short.

- **Meets the rule: 94 of 146** (Enhanced shown 66, our build shown 28). Named exceptions: 52. Failing: 0.
- Still wipes: 58. Live wipes: 22.
- The pack in a release: 10688848 bytes (SHOW.IDX and a file a game).

## What the reviews taught the batch

The owner passes or fails every video on the review page, which keeps each verdict with its reasons
(`review/history.jsonl` beside the videos). Each lesson below became a rule or a check in `tools/show_batch.py`, so the
same failure stops the batch before a video reaches him again.

### First round, 2026-12-01: 57 passed, 32 failed

| Route the video came by | Passed | Menu, title or scores | Dies or stands still | Dull moment | Stray sprite | Wrong look | No loading screen |
|---|---|---|---|---|---|---|---|
| drift, published patch (the stretch chosen from the recording) | 30 | 15 | 3 | 2 | | | |
| drift, toolkit build | 6 | 1 | 1 | | | 1 | |
| snapshot (built from the recording's state) | 20 | 3 | 1 | | 1 | | |
| made before routes were recorded | 1 | 1 | | | | 1 | 2 |

Counted from each video's last verdict and the route videos.json gave it. Some videos were remade after he saw them, so
a few rows may count a video under the route it has now.

What changed because of them:

- **A menu, title or score table instead of play** (20 videos, 15 of them by the drift route). The drift route took the
  stretch from the recording's busiest moments, but a drifting build can be anywhere by then: in Herbert's Dummy Run it
  was still on its menu while the recording played. The stretch is now chosen from our build's own pictures, and must
  pass all of these checks:
  - the picture keeps changing and never holds still for a second and a half;
  - it is not dark;
  - it moves more than 20 cells (a blinking menu line does not);
  - keys are held through a quarter of it (the player is being played);
  - it does not look like the screens the build showed before the recording's first key, or with no keys at all;
  - half of it or more looks like the game's play: it shares half its drawn 8x8 cells with the original's busiest
    moments. Measured on his fails: menus share 0.28 to 0.30, play 0.65 to 0.90.

  Still open: a recording whose busiest moments are themselves a menu (Bubbler's) passes the last check.
- **The player dies or stands still** (5). The "keys held" check above covers part of it: a stretch where nobody plays
  is no longer chosen. Losing a life is not tested yet. The patches' infinite-lives trainers, or the lives counters they
  poke, are how it could be told per game.
- **Not the Enhanced look** (Rainbow Islands, Super Tank Simulator) and **a stray player sprite** (Sabre Wulf):
  - A record's rebuild recipe is not always the build the published patch makes. 65 of 128 records with a game file
    differ (`show/BUILD-DIFFERENCES.md`). The toolkit's build is now used only where its banks are the published
    build's byte for byte, the Enhanced build compared too: Super Tank Simulator's record makes a default build equal to
    the published one, but an Enhanced build that is not the published Enhanced set.
  - Enhanced bytes are laid on another build only where every one of them falls on the same byte.
  - Sabre Wulf's second Sabreman: our build started from the recording's state in the middle of a room keeps the
    player the original had already drawn on the screen, as a picture it never erases. The published build played from
    its own start now comes first. A build from the recording's state starts only just before a scene change, where the
    game draws the new screen itself.
- **No loading screen** (Three Weeks in Paradise, Chase H.Q.). The routes that build our game did not keep the
  patch's screen, and the fallback read `build_screen` offsets but not `build_screen=nex`, the screen inside the
  patch's own build. Now the screen comes from the patch's build, then an offset in the game file, then a screen beside
  its recordings. A video that cannot open on a loading screen fails.
- **No loading picture in the patch** (Manic Miner, and six more). These videos open on the game's own title picture
  (the first settled picture of our build left to run), marked "title picture" for him to judge. The gap is in the
  patches.
- **A passed video remade** (Green Beret, passed twice). A run decided at its start what to make, and he passed it
  while the run was waiting. The verdict is now read again when a game starts and before its video is written. A
  remake that comes out the same keeps the old file, so its stamp and his verdict stay.

### Second round, 2026-12-01: 82 passed, 20 failed, and the same faults came back

Remakes went back to him still carrying the fault he had failed them for. Alien Highway and Beyond the Ice Palace failed
"not play" on three versions each, and nine more on two. The picture-based checks (busy, not like the title, like
the original's play) could not tell a menu, an attract sequence or a score table from play where those screens are busy
or share the play screen's frame. What changed:

- **Play is proven from our build's own state.** OverSpec reads the Next's hardware sprite table every 5 frames. The
  patch's hooks fill it only while the game draws its figures, so a title, menu or score table shows none. The player
  is the sprite slot on screen longest. A stretch counts as play only if all three hold, and the measurement is kept
  with the video (`fixed_check` in videos.json):
  - the player is on screen 90% of it or more (it does not die and vanish);
  - it travels 16 pixels or more (it does not stand still);
  - no gap with no sprites at all is longer than half a second.
- **No third guess.** A video failed on two versions is held. It is not captured again and gets no new video, and it
  is listed with its reasons and what was tried (staging/held.json). It comes back only with a key script or another
  recording in tools/show_picks.json.
- **Remakes arrive together.** New videos go to a staging folder. `--deliver` moves them into the review folder in one
  go. The batch never removes or replaces a video under review.
- **Not Enhanced** (Super Tank Simulator): the reel shows the published patch, 1.0, which has sprite colours only. The
  painted scenery he expects is 1.1, still a test copy. The reel follows the published build. The look comes when 1.1 is
  published.

### Third round, 2026-12-01: the proof itself had to be proven

- **A menu can have sprites too.** Dynamite Dan's menu walks its hero along the side as a hardware sprite, so "a sprite
  on screen that moves" passed a menu. The player must now also answer the keys: the figure's mean move while right is
  held must exceed its mean move while left is held (or down against up) by 1.5 pixels a reading. Directions come from
  the Kempston stick and the usual letters (QAOP, Z/X). Digits are left out, since the cursor and Sinclair layouts
  disagree on them. A figure that walks on its own fails this.
- **Start keys found by script.** For a game whose build never reaches play on its recording's keys, the finder tries
  34 short starts from the build's title (ENTER, SPACE, fire, 0 to 5, S, K, J, each alone and followed by ENTER or
  fire), then a scripted walk. The first start after which the play proof holds becomes the game's `keys` in
  tools/show_picks.json. The reel is then our build from its start, those keys, and the walk, accepted by the same
  proof. 7 of 27 started this way (Cybernoid II, Dynamite Dan, Knight Lore, The New Zealand Story, Olli & Lissa II,
  R-Type, Jack the Nipper II). The other 20 stay held or named, with what was tried, in staging/start-finder.json.
- **"Enhanced" means the whole enhanced look.** Super Tank Simulator failed "not Enhanced" because its "Painted
  scenery" switch was off: the batch turned on only the colours line. Every option that changes only the look is now
  on with it, and videos.json lists them (`options_on`): Painted scenery, Backgrounds, Backdrop(s), Jungle floor, Black
  outline, Smooth scroll(ing), Centred view, McQueen player, Enhanced colours. Options that turn a look back to the
  original's ("Original colours", "Backdrop off"), cheats, speed, sound and keys stay off.

## The patches

| Patch | Should show | Shows | Reel | Still wipe | Live wipe | Size | Video | Note |
|---|---|---|---|---|---|---|---|---|
| 3D Stock Car Championship (1988)(Firebird Software) | Enhanced | Enhanced | yes | yes | no | 106 KB | yes | snapshot; passed by the owner |
| Abu Simbel Profanation (1985)(Dinamic)(ES) | Enhanced | Enhanced | yes | yes | no | 101 KB | yes | snapshot; passed by the owner |
| Alien 8 (1985)(Ultimate Play The Game) | Enhanced | none | no | no | no |  |  | EXCEPTION: the machine-played recording never gets past the menus (no lively reel (patch: no stretch of the recording moves; record: no stretch of the recording moves; snapshot: no stretch of the recording moves)) |
| Alien Highway (1986)(Vortex)[aka Encounter 2] | our build | none | yes | yes | no | 113 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Altered Beast (1988)(Activision)[128K] | Enhanced | Enhanced | yes | yes | yes | 96 KB | yes | drift, published patch; passed by the owner |
| Arc of Yesod, The (1985)(Thor Computer Software)[128K] | Enhanced | Enhanced | yes | yes | no | 70 KB | yes | snapshot; passed by the owner |
| Arkanoid (1987)(Imagine) | Enhanced | Enhanced | yes | no | no | 27 KB | yes | snapshot; passed by the owner |
| Army Moves (1987)(Imagine)(128K)[re-release] | Enhanced | Enhanced | yes | no | no | 104 KB | yes | drift, published patch; passed by the owner |
| Atic Atac (1983)(Ultimate Play The Game) | Enhanced | none | no | no | no |  |  | EXCEPTION: played from its start on the recording's keys, our build never gets past its title or menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away f |
| Atom Ant (1990)(Hi-Tec)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 205 KB | yes | drift, published patch; passed by the owner |
| Auf Wiedersehen Monty (1987)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 96 KB | yes | drift, published patch; passed by the owner; machine-played recording; the record's own build is not the published one |
| Batman (1986)(Ocean)[48-128K] | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the toolkit's engine for it builds only from the record's own start snapshot, not a mid-game state; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played fr |
| Beyond the Ice Palace (1988)(Elite Systems)(128K) | our build | none | yes | yes | no | 40 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Bomb Jack (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, published patch; passed by the owner |
| Booty (1984)(Firebird) | Enhanced | Enhanced | yes | no | yes | 203 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| BraveStarr (1987)(Go!)[128K] | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the toolkit's engine for it builds only from the record's own start snapshot, not a mid-game state; played from its start on the recording's keys, our build never gets past its title or menus (no lively reel |
| Bruce Lee (1985)(U.S. Gold) | Enhanced | Enhanced | yes | no | no | 36 KB | yes | drift, published patch; passed by the owner |
| Bubble Bobble (1987)(Firebird Software)[48-128K] | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Bubbler (1987)(Ultimate Play The Game) | Enhanced | none | yes | yes | yes | 158 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Cabal (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | yes | no | 242 KB | yes | drift, published patch; passed by the owner |
| Castle Master (1990)(Incentive) | our build | none | no | no | no |  |  | EXCEPTION: a tape patch with no record: there is no recording and no start snapshot for the toolkit to build our game from; it needs a record (start snapshot and rebuild recipe) (no recording, and none could be made) |
| Cauldron (1985)(Palace) | Enhanced | Enhanced | yes | no | no | 118 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software) | our build | our build | yes | yes | yes | 62 KB | yes | drift, published patch; passed by the owner |
| Chase H.Q. (1989)(Ocean)(128K) | our build | our build | yes | yes | yes | 171 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Chuckie Egg (1983)(A'n'F) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Cisco Heat (1991)(Image Works)(128K) | our build | our build | yes | no | no | 163 KB | yes | drift, published patch; passed by the owner |
| Cobra (1986)(Ocean) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; from the recording's own state: no lively stretch from the recording's own state: from frame 727: the player sta; the machine-played recording never gets past the menus (no lively reel (patch: no lively stre |
| Comando Quatro (1989)(Zigurat)(ES) | our build | our build | yes | yes | yes | 133 KB | yes | drift, published patch; passed by the owner |
| Comando Tracer (1989)(Dinamic Software)(es) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the toolkit's engine for it builds only from the record's own start snapshot, not a mid-game state; its recordings have no scene change to start our build at (no lively reel (patch: no lively stretch: played |
| Commando (1985)(Elite Systems) | our build | none | no | no | no |  |  | EXCEPTION: the first part of its recordings, all a build played from the start can follow, is under 5 seconds; played from its start on the recording's keys, our build never gets past its title or menus; the record's own build is not the published one, so only the published build was tried (no livel |
| Cookie (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 83 KB | yes | snapshot; passed by the owner |
| Cybernoid - The Fighting Machine (1988)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 124 KB | yes | drift, published patch; passed by the owner |
| Cybernoid II - The Revenge (1988)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 30 KB | yes | start keys and a walk, published patch; machine-played recording |
| Cyberun (1985)(Ultimate Play The Game) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; patch: no stretch of the rec |
| Cyclone (1985)(Vortex) | our build | our build | yes | yes | yes | 69 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Darkman (1991)(Ocean)[128K] | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the toolkit's engine for it builds only from the record's own start snapshot, not a mid-game state; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played fr |
| Dizzy - The Ultimate Cartoon Adventure (1987)(Code Masters) | Enhanced | Enhanced | yes | yes | no | 109 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy 2 - Treasure Island Dizzy (1989)(Code Masters)(128K) | Enhanced | none | no | no | no |  |  | EXCEPTION: played from its start on the recording's keys, our build never gets past its title or menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away f |
| Dizzy 3 - Fantasy World Dizzy (1989)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | no | 105 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy 4 - Magicland Dizzy (1990)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | no | 104 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy 6 - Dizzy, Prince of the YolkFolk (1991)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | yes | 199 KB | yes | drift, published patch; machine-played recording; the record's own build is not the published one |
| Dizzy V - Spellbound Dizzy (1991)(Codemasters) | Enhanced | Enhanced | yes | no | no | 151 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy VII - Crystal Kingdom Dizzy (1992)(Codemasters)[128K] | Enhanced | Enhanced | yes | yes | no | 120 KB | yes | drift, published patch; passed by the owner |
| Double Dragon (1988)(Mastertronic Plus) | our build | our build | yes | no | no | 123 KB | yes | drift, toolkit build; passed by the owner |
| Dynamite Dan (1985)(Mirrorsoft) | Enhanced | Enhanced | yes | no | no | 23 KB | yes | start keys and a walk, published patch; the record's own build is not the published one |
| Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft) | our build | our build | yes | yes | no | 82 KB | yes | snapshot; passed by the owner |
| Elite (1985)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Elite (1985)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Elite (1985)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Everyone's a Wally (1985)(Mikro-Gen) | Enhanced | Enhanced | yes | yes | yes | 102 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Exolon (1987)(Hewson Consultants)(128K) | Enhanced | none | yes | yes | no | 53 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Finders Keepers (1985)(Mastertronic)[Magic Knight 1] | our build | our build | yes | yes | no | 64 KB | yes | drift, published patch; passed by the owner |
| Firelord (1986)(Hewson Consultants) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven)) |
| Flying Shark (1987)(Firebird) | our build | our build | yes | no | no | 199 KB | yes | drift, published patch; passed by the owner |
| Game Over (1987)(Imagine)(128K)[re-release] | Enhanced | Enhanced | yes | yes | no | 110 KB | yes | drift, published patch; passed by the owner |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; its recordings have no scene change to start our build at; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played from its start, our build never shows a spr |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; from the recording's own state: the replay ran past frame -1 before it could be paused; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played from its start |
| Gauntlet (1986)(US Gold) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Ghosts 'n Goblins (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 146 KB | yes | drift, published patch; passed by the owner |
| Great Escape, The (1986)(Ocean) | Enhanced | Enhanced | yes | no | no | 18 KB | yes | drift, published patch; passed by the owner; machine-played recording; the record's own build is not the published one |
| Green Beret (1986)(Imagine) | Enhanced | Enhanced | yes | yes | yes | 131 KB | yes | drift, published patch; passed by the owner |
| Gryzor (1987)(Ocean)(48K-128K) | Enhanced | Enhanced | yes | no | no | 101 KB | yes | drift, published patch; passed by the owner |
| Gunfright (1985)(Ultimate Play The Game) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; patch: no lively stretch: played from its start, our build never shows a sprite, so  |
| Gunrunner (1987)(Hewson Consultants) | Enhanced | Enhanced | yes | yes | no | 66 KB | yes | drift, published patch; passed by the owner |
| Hard Drivin' (1989)(Domark)(128K) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven)) |
| Head over Heels (1987)(Ocean)(128K) | Enhanced | Enhanced | yes | yes | yes | 148 KB | yes | drift, published patch; passed by the owner |
| Heartbroken (1989)(Atlantis Software) | our build | none | no | no | no |  |  | EXCEPTION: played from its start on the recording's keys, our build never gets past its title or menus; its recordings have no scene change to start our build at; no lively stretch: played from its start, our build never shows a sprite, so pla (no lively reel (patch: no lively stretch: played from i |
| Heartland (1986)(Odin Computer Graphics) | our build | our build | yes | no | no | 24 KB | yes | drift, published patch; passed by the owner |
| Herbert's Dummy Run (1985)(Mikro-Gen) | Enhanced | Enhanced | yes | no | no | 51 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Highway Encounter (1985)(Vortex) | Enhanced | Enhanced | yes | no | no | 176 KB | yes | drift, published patch; passed by the owner |
| Hysteria (1987)(Software Projects) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; its recordings have no scene change to start our build at (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; record: no lively stretch |
| Ikari Warriors (1988)(Elite Systems)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 278 KB | yes | snapshot; passed by the owner |
| Impossamole (1990)(Gremlin Graphics Software) | our build | our build | yes | no | no | 112 KB | yes | drift, published patch |
| Incredible Shrinking Fireman, The (1986)(Mastertronic) | our build | our build | yes | yes | yes | 136 KB | yes | drift, published patch; the record's own build is not the published one |
| Inferno (1993)(Proxima Software) | our build | none | no | no | no |  |  | EXCEPTION: a tape patch with no record: there is no recording and no start snapshot for the toolkit to build our game from; it needs a record (start snapshot and rebuild recipe) (no recording, and none could be made) |
| Into the Eagle's Nest (1987)(Pandora)(128K) | Enhanced | Enhanced | yes | no | no | 52 KB | yes | drift, published patch; passed by the owner |
| Jack the Nipper (1986)(Gremlin Graphics Software) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | drift, published patch; passed by the owner |
| Jack the Nipper II - In Coconut Capers (1987)(Gremlin Graphics Software) | Enhanced | Enhanced | yes | no | no | 140 KB | yes | start keys and a walk, published patch |
| Jet Pac (1983)(Ultimate Play The Game)(16K) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| Jet Set Willy (1984)(Software Projects) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the machine-played recording never gets past the menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start |
| Jilly's Farm Volume 1 - SokoBAArn! (2017)(Bob's Stuff) | Enhanced | none | no | no | no |  |  | EXCEPTION: the machine-played recording never gets past the menus; its recordings have no scene change to start our build at (no lively reel (patch: no stretch of the recording moves; record: no stretch of the recording moves; snapshot: no stretch of the recording moves; snapshot: no scene change in |
| Knight Lore (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 182 KB | yes | start keys and a walk, published patch; machine-played recording |
| Knight Tyme (1986)(Mastertronic Added Dimension)(128K) | Enhanced | none | no | no | no |  |  | EXCEPTION: its recordings play only on the Next's own ROM, which SkoolKit (the recording reader) does not model; the machine-played recording never gets past the menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: the recording plays  |
| Kosmos (1989)(Atlantis Software) | our build | our build | yes | yes | no | 77 KB | yes | snapshot; passed by the owner |
| Lode Runner (1984)(Software Projects)(128K) | Enhanced | none | no | no | no |  |  | EXCEPTION: the first part of its recordings, all a build played from the start can follow, is under 5 seconds; the machine-played recording never gets past the menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: the recording plays on |
| Lunar Jetman (1983)(Ultimate Play The Game) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the machine-played recording never gets past the menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start |
| M.O.V.I.E. (1986)(Imagine) | Enhanced | Enhanced | yes | yes | yes | 89 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Mad Mix 2 - en el Castillo de los Fantasmas (1990)(Topo Soft)(128K)(ES) | Enhanced | Enhanced | yes | yes | no | 266 KB | yes | drift, published patch; passed by the owner |
| Manic Miner (1983)(Bug-Byte Software) | our build | our build | yes | yes | no | 49 KB | yes | snapshot; passed by the owner; opens on its title picture (the patch has no loading picture) |
| Martianoids (1987)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, published patch; passed by the owner |
| Match Day (1984)(Ocean) | our build | our build | yes | yes | yes | 162 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Match Day II (1987)(Ocean) | our build | our build | yes | no | no | 73 KB | yes | drift, toolkit build; passed by the owner |
| Metabolis (1985)(Gremlin Graphics Software) | our build | none | no | no | no |  |  | EXCEPTION: the machine-played recording never gets past the menus; the toolkit's engine for it builds only from the record's own start snapshot, not a mid-game state; its recordings have no scene change to start our build at; played from its start on the recording's keys, our build never gets past i |
| Midnight Resistance (1990)(Ocean)(128K) | our build | none | no | no | no |  |  | EXCEPTION: the first part of its recordings, all a build played from the start can follow, is under 5 seconds; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: the recording plays only 250 frames: too short; patch: the recording plays onl |
| Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair) | our build | our build | yes | yes | no | 92 KB | yes | snapshot; passed by the owner; machine-played recording |
| Monty is Innocent (1985)(Gremlin Graphics Software) | our build | our build | yes | no | no | 93 KB | yes | drift, published patch; passed by the owner |
| Monty on the Run (1985)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 72 KB | yes | snapshot; passed by the owner |
| Nemesis the Warlock (1987)(Erbe Software)[re-release] | our build | our build | yes | yes | yes | 168 KB | yes | drift, published patch; passed by the owner; opens on its title picture (the patch has no loading picture) |
| New Zealand Story, The (1989)(Ocean)(48K-128K) | Enhanced | Enhanced | yes | no | no | 34 KB | yes | start keys and a walk, published patch; machine-played recording |
| Nightshade (1985)(Ultimate Play The Game) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; its recordings have no scene change to start our build at; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played from its start, our build never shows a spr |
| Nodes of Yesod (1985)(Odin Computer Graphics)(128K) | Enhanced | Enhanced | yes | no | no | 76 KB | yes | drift, published patch; passed by the owner |
| North Star (1988)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 152 KB | yes | snapshot; passed by the owner |
| Official Father Christmas Game, The (1989)(Alternative) | our build | none | yes | yes | yes | 70 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Olli & Lissa - The Ghost of Shilmoore Castle (1986)(Firebird Software) | Enhanced | none | no | no | no |  |  | EXCEPTION: a tape patch with no record: there is no recording and no start snapshot for the toolkit to build our game from; it needs a record (start snapshot and rebuild recipe) (no recording, and none could be made) |
| Olli & Lissa II - Halloween (1987)(Silverbird Software) | Enhanced | Enhanced | yes | no | no | 65 KB | yes | start keys and a walk, published patch |
| Olli & Lissa III - The Candlelight Adventure (1989)(Codemasters) | Enhanced | none | no | no | no |  |  | EXCEPTION: a tape patch with no record: there is no recording and no start snapshot for the toolkit to build our game from; it needs a record (start snapshot and rebuild recipe) (no recording, and none could be made) |
| Pac-Mania (1988)(Grandslam)(128K) | Enhanced | Enhanced | yes | no | no | 97 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Page and the Curse of the Pharaoh (2015-01-23)(T.D.F. micro-visions)(48K-128K) | Enhanced | Enhanced | yes | no | no | 68 KB | yes | drift, toolkit build; passed by the owner |
| Pentagram (1986)(Ultimate Play The Game) | Enhanced | Enhanced | yes | yes | no | 95 KB | yes | snapshot; passed by the owner |
| Platoon (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | yes | yes | 241 KB | yes | drift, published patch; passed by the owner |
| Pssst (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 74 KB | yes | snapshot; passed by the owner |
| Pyjamarama (1984)(Mikro-Gen) | Enhanced | Enhanced | yes | yes | no | 67 KB | yes | snapshot; passed by the owner |
| Quazatron (1986)(Hewson Consultants) | Enhanced | none | no | no | no |  |  | EXCEPTION: played from its start on the recording's keys, our build never gets past its title or menus; the machine-played recording never gets past the menus (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; patch:  |
| R-Type (1988)(Electric Dreams Software) | our build | none | no | no | no |  |  | EXCEPTION: the walk after the start keys shows no 5 seconds of proven play; played from its start on the recording's keys, our build never gets past its title or menus; the record's own build is not the published one, so only the published build was tried (no lively reel (script: the walk after the  |
| R-Type (1988)(Electric Dreams Software) | our build | our build | yes | no | no | 30 KB | yes | drift, published patch; machine-played recording; the record's own build is not the published one |
| Rainbow Islands - The Story of Bubble Bobble 2 (1990)(Ocean)(128K) | our build | none | yes | yes | yes | 115 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording; the record's own build is not the published one, so only the published build was tried (held: its video failed the owner's revie |
| Rambo - First Blood Part II (1985)(Ocean) | Enhanced | Enhanced | yes | no | no | 196 KB | yes | drift, published patch; passed by the owner |
| Renegade (1987)(Imagine)(128K) | Enhanced | Enhanced | yes | yes | no | 75 KB | yes | drift, toolkit build; passed by the owner |
| Renegade III - The Final Chapter (1989)(Imagine Software)[48-128K] | our build | our build | yes | no | no | 115 KB | yes | drift, toolkit build; passed by the owner |
| Rick Dangerous (1989)(Firebird Software)[48-128K] | Enhanced | Enhanced | yes | yes | no | 187 KB | yes | snapshot; passed by the owner |
| Rick Dangerous 2 (1990)(Micro Style)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 112 KB | yes | snapshot; passed by the owner |
| Road Runner and Wile E. Coyote (1991)(Hi-Tec Software)[48-128K] | Enhanced | Enhanced | yes | yes | yes | 218 KB | yes | drift, published patch |
| Robin of the Wood (1985)(Odin Computer Graphics) | our build | our build | yes | no | no | 101 KB | yes | drift, published patch; passed by the owner |
| Ruff and Reddy in the Space Adventure (1990)(Hi-Tec)(128K) | Enhanced | Enhanced | yes | yes | no | 160 KB | yes | drift, published patch; passed by the owner |
| Sabre Wulf (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | yes | yes | 107 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Scooby Doo in the Castle Mystery (1986)(Elite Systems) | Enhanced | none | yes | yes | yes | 163 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Seymour at the Movies (1991)(Codemasters)[128K] | our build | our build | yes | no | no | 38 KB | yes | drift, published patch; passed by the owner |
| Silkworm (1989)(Virgin Games)(128K) | Enhanced | Enhanced | yes | no | no | 97 KB | yes | drift, published patch; passed by the owner |
| Simpsons - Bart vs the Space Mutants (1991)(Ocean)[128K] | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, toolkit build; passed by the owner |
| Smash TV (1991)(Ocean)(128K) | our build | none | no | no | no |  |  | EXCEPTION: the first part of its recordings, all a build played from the start can follow, is under 5 seconds; no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (pat |
| Solomon's Key (1987)(U.S. Gold) | Enhanced | Enhanced | yes | no | no | 99 KB | yes | drift, published patch; passed by the owner |
| Space Harrier (1986)(Elite Systems) | Enhanced | Enhanced | yes | yes | yes | 304 KB | yes | drift, published patch; machine-played recording |
| Spellbound (1985)(Mastertronic Added Dimension)(128K) | Enhanced | Enhanced | yes | no | no | 62 KB | yes | drift, published patch; passed by the owner |
| Starquake (1985)(Bubble Bus) | our build | our build | yes | yes | no | 181 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Stormbringer (1987)(Mastertronic Added Dimension)[128K][Magic Knight 4] | Enhanced | Enhanced | yes | no | no | 88 KB | yes | drift, published patch; passed by the owner |
| Super Tank Simulator (1989)(Codemasters) | Enhanced | none | yes | yes | no | 64 KB | yes | EXCEPTION: held: its video failed the owner's review on two versions, and the start-key finder found no start that proves play; it needs a key script or another recording (held: its video failed the owner's review twice; it needs a key script or another recording) |
| Target - Renegade (1988)(Imagine)(128K) | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be prov |
| That Sinking Feeling (2017-08-02)(Sunteam)(48K-128K) | Enhanced | Enhanced | yes | no | no | 114 KB | yes | drift, toolkit build; passed by the owner |
| Three Weeks in Paradise (1986)(Mikro-Gen)(128K) | Enhanced | Enhanced | yes | yes | no | 141 KB | yes | snapshot; passed by the owner |
| Trantor - The Last Stormtrooper (1987)(Go!) | our build | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the toolkit's engine for it builds only from the record's own start snapshot, not a mid-game state; its recordings have no scene change to start our build at; played from its start on the recording's keys, o |
| Tranz Am (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 32 KB | yes | snapshot; passed by the owner |
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K] | Enhanced | none | no | no | no |  |  | EXCEPTION: no lively stretch: played from its start, our build never shows a sprite, so pla; the machine-played recording never gets past the menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no lively stretch: played from its start |
| Underwurlde (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 122 KB | yes | drift, published patch; passed by the owner |
| Wanted! Monty Mole (1984)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 55 KB | yes | snapshot; passed by the owner |
| Winter Sports (1985)(Electric Dreams Software) | Enhanced | none | no | no | no |  |  | EXCEPTION: the machine-played recording never gets past the menus; the record's own build is not the published one, so only the published build was tried (no lively reel (patch: no stretch of the recording moves)) |
| Yie Ar Kung-Fu (1985)(Imagine Software) | Enhanced | none | no | no | no |  |  | EXCEPTION: the first part of its recordings, all a build played from the start can follow, is under 5 seconds; its recordings come in parts too short for 5 seconds; no lively stretch: played from its start, our build never shows a sprite, so pla; its recordings have no scene change to start our buil |

## Drift, and the wipes

- A reel no longer needs our build to stay in step with its recording: it starts from the recording's own state at the
  clip's first frame and is accepted when it is lively. Drift (random numbers taken from the Z80's R register or from
  timing, which the patch's hooks move) now only decides where a wipe comes free: a still wipe needs a frame where the
  build's memory matches the recording's, a live wipe 4 seconds of them.
- Port-read replay would make wipes free everywhere: feed our build the recording's own input values (each IN, in
  order) and the original's R at each LD A,R of the game's code, hook code excluded, instead of key states, as the
  toolkit's verifiers do. It needs a replay mode in OverSpec for Next programs.
