# The launcher's clips: coverage

Made by `tools/show_batch.py` (spec/SHOW-FORMAT.md). The rule: a patch with an Enhanced colours option has a reel of our build with Enhanced on; any other patch, a reel of our build; the original game is never the reel. A row a published patch: what the rule wants ("Should show"), what its reel shows, its clips and their size, whether its video was made, and a note: the route its reel came by (drift: our build played from its own start on the recording's keys; snapshot: built from the recording's state at a scene change), or why the patch falls short.

- **Meets the rule: 242 of 299** (Enhanced shown 99, our build shown 143). Named exceptions: 57. Failing: 0.
- Still wipes: 102. Live wipes: 49.
- The pack in a release: 25136299 bytes (SHOW.IDX and a file a game).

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

### For later: reels in step with the recording, by construction (2026-12-01)

The play proofs were guesses about our build's picture. One route needs no guess: run our build through the whole
recording in step with the original, and the frames of any stretch are recorded play. Done once, for Alien Highway:

- The toolkit's `alien_highway_replay` compiles OverSpec's own Next core (the pinned classic source in the reference
  set, `overspec-classic.zip`) with observers. It runs our build, fed the original's port reads, and checks it against
  the original at every frame. The published Alien Highway build is byte for byte the record's verified sprites
  build.
- A frame dump was added to its probe: after each frame, the core's 320x240 frame buffer for the chosen recorded
  frames. All 53,962 recorded frames ran in step (0 register errors, 0 RAM errors, 0 wrong pixels), and the 250 frames
  from frame 2,922 are Alien Highway in play with our sprites. It needs a C compile and a run of a minute or two.
- It does not generalise as it stands. Most records verify a different way: each hook call is paired with the
  original from the same state in SkoolKit's simulator, which never holds our whole build's machine. The records whose
  verifiers use the same compiled core are Alien Highway, BraveStarr, Double Dragon, Comando Tracer, Cauldron II,
  Heartbroken, Hysteria, Impossamole, Kosmos, Renegade III, Turrican II, Trantor, Gunfright, North Star and Hard
  Drivin'. Each needs its own wiring: the patched sites and the hooks' page. A game that takes random numbers from R
  needs the recording's R values too. The probe has no sound yet.
- The driver is kept outside the repository (~/Dev_Projects/nexclash/show-work/stepreplay/ah_reel.py) until this route is taken up.

### The owner's own play, 2026-12-01: what the queue taught the generator

- **A look option left off** (Bubbler). His first take had the Enhanced line off, so the video was not the patch's
  look. Each game's line in the queue names the options to switch on, found by name in the patch's menu.
- **Look lines with no named set** (Chase H.Q., Dynamite Dan II). Their Enhanced line switches a set with no name of
  its own, or a single colour set sits under the Enhanced colours line. The queue names such a set by its line, so the
  line to switch on is always shown.
- **Dark and slow-drawing games fail the cheap checks** (R-Type, Jetpac, Elite). A dark screen or a game that draws
  every few frames reads as "black" or "hardly changes". A take he played is never refused for that: the cut steps
  back to the last five seconds that pass, else keeps his last five seconds and says so in the video's `check_note`.
- **Tape games' loading screens.** A tape patch names its loading screen by `build_screen`, an offset in the tape file.
  The video looks for it there too, as it does for a snapshot patch.
- **The queue ending under its own cuts.** The queue finished while the last cuts were still running, and their
  videos arrived after it said it was done. It now waits for every cut before it ends.
- **Patches sharing a video.** Other releases of one game (Elite [ELITE128] and [ELITEJCV], played as Elite [a]) share
  its video. In the pack they share its clips: show/same-video.json, and each gets index entries naming the game's
  file. Nothing is copied: 48 bytes of SHOW.IDX for each clip.
- **A game whose play is not the point** (Inferno, a type-in). Its clip is its loading picture as a card, at the
  owner's word.
- **Provenance before a release.** Every clip in the pack was checked against the video he passed: the video's play
  frames against the capture they were made from, and the clip against that capture. One was out of step: Martianoids'
  capture had been made again after he passed its video, and the new video was kept back while the clip was replaced.
  Its clip is now made from the passed video itself, its frames read back from the video, 99.99% of pixels exact.

## The patches

| Patch | Should show | Shows | Reel | Still wipe | Live wipe | Size | Video | Note |
|---|---|---|---|---|---|---|---|---|
| 3D Stock Car Championship (1988)(Firebird Software) | Enhanced | Enhanced | yes | yes | no | 106 KB | yes | snapshot; passed by the owner |
| Abu Simbel Profanation (1985)(Dinamic)(ES) | Enhanced | Enhanced | yes | yes | no | 101 KB | yes | snapshot; passed by the owner |
| Action Force II (1988)(Virgin Games) | our build | our build | yes | no | no | 155 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Alien 8 (1985)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 41 KB | yes | played by the owner; passed by the owner |
| Alien Highway (1986)(Vortex)[aka Encounter 2] | our build | our build | yes | no | no | 131 KB | yes | played by the owner; passed by the owner |
| Alter Ego (2011)(RetroSouls)(RU) | our build | our build | yes | yes | yes | 81 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Altered Beast (1988)(Activision)[128K] | Enhanced | Enhanced | yes | yes | yes | 96 KB | yes | drift, published patch; passed by the owner |
| Amaurote (1987)(Mastertronic Added Dimension) | our build | our build | yes | yes | no | 68 KB | yes | drift, published patch |
| Anarchy (1987)(Rack-It) | our build | our build | yes | no | no | 81 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture) |
| Ant Attack (1983)(Quicksilva) | our build | our build | yes | yes | yes | 58 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Antiquity Jones (2012)(Paul Jenkinson) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (0 of 4 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the buil |
| Arc of Yesod, The (1985)(Thor Computer Software)[128K] | Enhanced | Enhanced | yes | yes | no | 70 KB | yes | snapshot; passed by the owner |
| Arkanoid (1987)(Imagine) | Enhanced | Enhanced | yes | no | no | 27 KB | yes | snapshot; passed by the owner |
| Arkanoid - Revenge of Doh (1988)(Imagine) | our build | our build | yes | no | no | 155 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Army Moves (1987)(Imagine)(128K)[re-release] | Enhanced | Enhanced | yes | no | no | 104 KB | yes | drift, published patch; passed by the owner |
| Atic Atac (1983)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 55 KB | yes | played by the owner; passed by the owner |
| Atom Ant (1990)(Hi-Tec)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 205 KB | yes | drift, published patch; passed by the owner |
| Auf Wiedersehen Monty (1987)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 96 KB | yes | drift, published patch; passed by the owner; machine-played recording; the record's own build is not the published one |
| Avenger (1986)(Gremlin Graphics)(128K) | our build | our build | yes | yes | yes | 179 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| B.C. Bill (1984)(Imagine Software) | our build | our build | yes | no | no | 42 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Barbarian - The Ultimate Warrior (1987)(Palace) | Enhanced | none | no | no | no |  |  | EXCEPTION: 2.0 (2026-12-31) has Painted scenery: no clip yet, until its take is made for the show pack (not captured yet) |
| Barbarian II - The Dungeon of Drax (1988)(Palace) | our build | our build | yes | yes | no | 157 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); machine-played recording; the record's own build is not the published one |
| Batman (1986)(Ocean)[48-128K] | Enhanced | Enhanced | yes | no | no | 93 KB | yes | played by the owner; passed by the owner |
| Batman - The Caped Crusader - A Fete Worse than Death (1988)(Ocean) | our build | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no stretch of the recording moves; synced: the recording has no stretch played with keys held; record: no stretch of the recording moves; snapshot: no stretch of the recording moves)) |
| Batman - The Movie (1989)(Ocean)(128K) | our build | our build | yes | yes | yes | 141 KB | yes | drift, published patch; the record's own build is not the published one |
| Battlecar Marauder (1988)(Hewson Consultants)(128K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: led by the recording's pictures, the stretches from frames 665, 945, 1225: the p |
| Batty (1987)(Hit-Pak) | our build | our build | yes | yes | no | 133 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Beyond the Ice Palace (1988)(Elite Systems)(128K) | our build | our build | yes | no | no | 57 KB | yes | played by the owner; passed by the owner |
| Bomb Jack (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, published patch; passed by the owner |
| Booty (1984)(Firebird) | Enhanced | Enhanced | yes | no | yes | 203 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Bounder (1986)(Gremlin Graphics) | our build | our build | yes | no | no | 196 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Bounty Bob Strikes Back (1985)(US Gold) | our build | our build | yes | no | no | 40 KB | yes | led by the recording's pictures, published patch; machine-played recording |
| BraveStarr (1987)(Go!)[128K] | our build | our build | yes | no | no | 113 KB | yes | played by the owner; passed by the owner |
| Brian Bloodaxe (1985)(Edge, The) | our build | our build | yes | yes | yes | 44 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Bruce Lee (1985)(U.S. Gold) | Enhanced | Enhanced | yes | no | no | 36 KB | yes | drift, published patch; passed by the owner |
| Bubble Bobble (1987)(Firebird Software)[48-128K] | Enhanced | Enhanced | yes | no | no | 105 KB | yes | played by the owner; passed by the owner |
| Bubbler (1987)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 106 KB | yes | played by the owner; passed by the owner |
| Bugaboo the Flea (1983)(Quicksilva) | our build | our build | yes | yes | yes | 148 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Cabal (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | yes | no | 242 KB | yes | drift, published patch; passed by the owner |
| Carlos Sainz - Campeonato del Mundo de Rallies (1990)(Zigurat)(48K-128K)(ES) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: no lively stretch: led by the recording's pictures (0 of 3 not met), it shows no |
| Castle Master (1990)(Incentive) | our build | our build | yes | no | no | 62 KB | yes | played by the owner; passed by the owner; opens on its title picture (the patch has no loading picture) |
| Cauldron (1985)(Palace) | Enhanced | Enhanced | yes | no | no | 118 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software) | our build | our build | yes | yes | yes | 62 KB | yes | drift, published patch; passed by the owner |
| Chase H.Q. (1989)(Ocean)(128K) | Enhanced | our build | yes | yes | yes | 171 KB | yes | EXCEPTION: 2.1 (2026-12-31) has Painted scenery; its reel is of the build without it, until a new take is made (not captured yet) |
| Chuckie Egg (1983)(A'n'F) | Enhanced | Enhanced | yes | no | no | 19 KB | yes | played by the owner; passed by the owner |
| Chuckie Egg 2 (1985)(A'n'F) | our build | our build | yes | yes | yes | 50 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Cisco Heat (1991)(Image Works)(128K) | our build | our build | yes | no | no | 163 KB | yes | drift, published patch; passed by the owner |
| City Connection (1988)(Lemos, Manuel) | our build | our build | yes | no | no | 66 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture) |
| Cobra (1986)(Ocean) | Enhanced | Enhanced | yes | no | no | 261 KB | yes | played by the owner; passed by the owner |
| Comando Quatro (1989)(Zigurat)(ES) | our build | our build | yes | yes | yes | 133 KB | yes | drift, published patch; passed by the owner |
| Comando Tracer (1989)(Dinamic Software)(es) | our build | our build | yes | no | no | 172 KB | yes | played by the owner; passed by the owner |
| Commando (1985)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 326 KB | yes | played by the owner |
| Contact Sam Cruise (1986)(Microsphere) | our build | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; patch: no lively stretch: played from its start, our build never shows a sprite, so play |
| Cookie (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 83 KB | yes | snapshot; passed by the owner |
| Corona Encantada, La (2009)(Karoshi Corporation - RELEVO Videogames)(48K-128K)(ES) | our build | our build | yes | no | no | 51 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Curse of Sherwood, The (1987)(Mastertronic) | our build | our build | yes | yes | no | 43 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Cybernoid - The Fighting Machine (1988)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 124 KB | yes | drift, published patch; passed by the owner |
| Cybernoid II - The Revenge (1988)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 30 KB | yes | start keys and a walk, published patch; passed by the owner; machine-played recording |
| Cyberun (1985)(Ultimate Play The Game) | our build | our build | yes | no | no | 74 KB | yes | played by the owner; passed by the owner |
| Cyclone (1985)(Vortex) | our build | our build | yes | yes | yes | 69 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dan Dare - Pilot of the Future (1986)(Virgin Games) | our build | none | no | no | no |  |  | EXCEPTION: new in this release (1.0, 2026-12-02): no clip yet, until the owner's take comes in from the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (1 of 14 not met), it shows no 5 seconds of play away from its title and menus; synced: no lively stretch: led |
| Dan Dare II - Mekon's Revenge (1988)(Virgin Games) | our build | our build | yes | yes | yes | 175 KB | yes | drift, published patch |
| Darkman (1991)(Ocean)[128K] | our build | our build | yes | no | no | 47 KB | yes | played by the owner; passed by the owner |
| Deathchase (1983)(Micromega) | our build | our build | yes | no | no | 31 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Denizen (1988)(Players) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-29): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: no lively stretch: led by the recording's pictures (0 of 7 not met), i |
| Dizzy - The Ultimate Cartoon Adventure (1987)(Code Masters) | Enhanced | Enhanced | yes | yes | no | 109 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy 2 - Treasure Island Dizzy (1989)(Code Masters)(128K) | Enhanced | Enhanced | yes | no | no | 231 KB | yes | played by the owner; passed by the owner |
| Dizzy 3 - Fantasy World Dizzy (1989)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | no | 105 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy 4 - Magicland Dizzy (1990)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | no | 104 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy 6 - Dizzy, Prince of the YolkFolk (1991)(Code Masters)(128K) | Enhanced | Enhanced | yes | no | no | 43 KB | yes | played by the owner; passed by the owner |
| Dizzy V - Spellbound Dizzy (1991)(Codemasters) | Enhanced | Enhanced | yes | no | no | 151 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Dizzy VII - Crystal Kingdom Dizzy (1992)(Codemasters)[128K] | Enhanced | Enhanced | yes | yes | no | 120 KB | yes | drift, published patch; passed by the owner |
| Double Dragon (1988)(Mastertronic Plus) | our build | our build | yes | no | no | 123 KB | yes | drift, toolkit build; passed by the owner |
| Draconus (1988)(Zeppelin Games) | our build | our build | yes | no | no | 80 KB | yes | drift, published patch; the record's own build is not the published one |
| Dragon Ninja (1988)(Imagine Software)[128K] | Enhanced | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-03): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; record a recording: the toolkit recorder failed: ges/skoolkit/simutils.py", line 97, in  |
| Dragonia (1988)(Astros Productions) | our build | our build | yes | no | no | 19 KB | yes | led by the recording's pictures, published patch; machine-played recording |
| Dragontorc (1985)(Hewson Consultants) | our build | our build | yes | no | no | 85 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Druid (1986)(Firebird) | our build | our build | yes | yes | yes | 89 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Dun Darach (1985)(Gargoyle Games) | our build | our build | yes | yes | yes | 162 KB | yes | drift, published patch; the record's own build is not the published one |
| Dustin (1987)(Dinamic)(ES) | our build | our build | yes | no | no | 46 KB | yes | start keys and a walk, published patch; the record's own build is not the published one |
| Dynamite Dan (1985)(Mirrorsoft) | Enhanced | Enhanced | yes | no | no | 49 KB | yes | played by the owner; passed by the owner |
| Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft) | Enhanced | Enhanced | yes | no | no | 65 KB | yes | played by the owner; passed by the owner |
| Elevator Action (1987)(Quicksilva) | our build | our build | yes | no | no | 38 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture) |
| Elite (1985)(Firebird) | our build | our build | yes | no | no | 12 KB | yes | played by the owner; passed by the owner |
| Elite (1985)(Firebird) | our build | our build | yes | no | no | 43 KB | yes | played by the owner |
| Elite (1985)(Firebird) | our build | our build | yes | no | no | 20 KB | yes | played by the owner |
| Enduro Racer (1987)(Activision) | Enhanced | none | no | no | no |  |  | EXCEPTION: new (1.5, 2026-12-31): no clip yet, until its take is made for the show pack (not captured yet) |
| Enigma Force (1985)(Beyond) | our build | our build | yes | no | no | 113 KB | yes | led by the recording's pictures, published patch |
| Espada Sagrada, La (1990)(Topo Soft) | our build | our build | yes | no | no | 13 KB | yes | start keys and a walk, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Eugene - Lord of the Bathroom (1999)(Manic Miner Technologies) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (0 of 14 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the bui |
| Everyone's a Wally (1985)(Mikro-Gen) | Enhanced | Enhanced | yes | yes | yes | 102 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Exolon (1987)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 54 KB | yes | played by the owner; passed by the owner |
| Fairlight (1985)(The Edge)(128K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (1 of 14 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, our bui |
| Fantastic Voyage (1984)(Quicksilva) | our build | our build | yes | yes | yes | 94 KB | yes | drift, published patch; the record's own build is not the published one |
| Fat Worm Blows a Sparky (1986)(Durell) | our build | our build | yes | no | no | 30 KB | yes | led by the recording's pictures, published patch |
| Finders Keepers (1985)(Mastertronic)[Magic Knight 1] | our build | our build | yes | yes | no | 64 KB | yes | drift, published patch; passed by the owner |
| Firelord (1986)(Hewson Consultants) | our build | our build | yes | no | no | 167 KB | yes | played by the owner; passed by the owner |
| Flying Shark (1987)(Firebird) | our build | our build | yes | no | no | 199 KB | yes | drift, published patch; passed by the owner |
| Frank N Stein Re-booted (2011)(Colin Stewart) | our build | our build | yes | yes | no | 29 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); machine-played recording; the record's own build is not the published one |
| Frankie Goes to Hollywood (1985)(Ocean)[aka Frankie - The Computer Game] | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-30): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: no lively stretch: led by the recording's pictures (0 of 14 not met),  |
| Fred (1983)(Indescomp)(es) | our build | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-06): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (1 of 4 not met), it hardly changes its picture (it does not get into play on the recording's keys); patch: no lively stretch: played fr |
| Freddy Hardest (1987)(Dinamic Software) | our build | our build | yes | yes | yes | 228 KB | yes | drift, published patch; the record's own build is not the published one |
| Galaxians (1982)(Artic Computing) | our build | none | no | no | no |  | failed | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no video with its loading screen (no loading screen and no title picture found)) |
| Game Over (1987)(Imagine)(128K)[re-release] | Enhanced | Enhanced | yes | yes | no | 110 KB | yes | drift, published patch; passed by the owner |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | Enhanced | Enhanced | yes | no | no | 46 KB | yes | played by the owner; passed by the owner |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | our build | our build | yes | no | no | 7 KB | yes | played by the owner; passed by the owner |
| Gauntlet (1986)(US Gold) | Enhanced | our build | yes | no | no | 68 KB | yes | EXCEPTION: 1.7 (2026-12-16) has Painted scenery; its reel, played by the owner, is of the build without it, until a new take is made (not captured yet) |
| Ghosts 'n Goblins (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 146 KB | yes | drift, published patch; passed by the owner |
| Ghouls 'n' Ghosts (1989)(U.S. Gold) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: led by the recording's pictures, the stretches from frames 5860, 5175, 5490: the |
| Great Escape, The (1986)(Ocean) | Enhanced | Enhanced | yes | no | no | 18 KB | yes | drift, published patch; passed by the owner; machine-played recording; the record's own build is not the published one |
| Green Beret (1986)(Imagine) | Enhanced | Enhanced | yes | no | no | 279 KB | yes | played by the owner; passed by the owner |
| Gryzor (1987)(Ocean)(48K-128K) | Enhanced | Enhanced | yes | no | no | 101 KB | yes | drift, published patch; passed by the owner |
| Gunfright (1985)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 38 KB | yes | played by the owner; passed by the owner |
| Gunrunner (1987)(Hewson Consultants) | Enhanced | Enhanced | yes | yes | no | 66 KB | yes | drift, published patch; passed by the owner |
| Gyroscope (1985)(Melbourne House) | our build | our build | yes | yes | yes | 215 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| H.A.T.E. (1989)(Gremlin Graphics) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (1 of 14 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the bui |
| H.E.R.O. (1984)(Activision) | our build | our build | yes | yes | yes | 79 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Halls of the Things (1983)(Crystal Computing) | our build | our build | yes | yes | no | 19 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Hard Drivin' (1989)(Domark)(128K) | our build | our build | yes | no | no | 64 KB | yes | played by the owner; passed by the owner |
| Harrier Attack! (1983)(Durell) | our build | our build | yes | yes | yes | 62 KB | yes | drift, published patch; the record's own build is not the published one |
| Head over Heels (1987)(Ocean)(128K) | Enhanced | Enhanced | yes | yes | yes | 148 KB | yes | drift, published patch; passed by the owner |
| Heartbroken (1989)(Atlantis Software) | our build | our build | yes | no | no | 166 KB | yes | played by the owner; passed by the owner |
| Heartland (1986)(Odin Computer Graphics) | our build | our build | yes | no | no | 24 KB | yes | drift, published patch; passed by the owner |
| Herbert's Dummy Run (1985)(Mikro-Gen) | Enhanced | Enhanced | yes | no | no | 51 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Hero Quest (1991)(Gremlin Graphics) | our build | our build | yes | yes | yes | 44 KB | yes | drift, published patch; machine-played recording |
| Highway Encounter (1985)(Vortex) | Enhanced | Enhanced | yes | no | no | 176 KB | yes | drift, published patch; passed by the owner |
| Hobgoblin (1991)(Atlantis) | our build | our build | yes | no | no | 159 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Hop 'n' Chop v1 (1995)(Redwood Designs)(48K-128K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: Unsupported machine type; patch: Unsupported machine type; synced: no lively stretch: led by the recording's pictures (1 of 14 not met), it shows no 5 seconds of play away from its title  |
| How to be a Complete Bastard (1987)(Virgin Games) | our build | our build | yes | no | no | 25 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture) |
| Hudson Hawk (1991)(Ocean)(128K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (0 of 14 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the bui |
| Hydrofool (1987)(Faster Than Light) | our build | our build | yes | no | no | 114 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Hyper Sports (1985)(Imagine) | our build | our build | yes | no | no | 36 KB | yes | led by the recording's pictures, published patch; machine-played recording |
| Hysteria (1987)(Software Projects) | Enhanced | Enhanced | yes | no | no | 206 KB | yes | played by the owner; passed by the owner |
| Ikari Warriors (1988)(Elite Systems)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 278 KB | yes | snapshot; passed by the owner |
| Impossaball (1987)(Hewson Consultants)(48K-128K) | our build | our build | yes | no | no | 91 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); machine-played recording; the record's own build is not the published one |
| Impossamole (1990)(Gremlin Graphics Software) | our build | our build | yes | no | no | 40 KB | yes | played by the owner; passed by the owner |
| Incredible Shrinking Fireman, The (1986)(Mastertronic) | our build | our build | yes | no | no | 57 KB | yes | played by the owner; passed by the owner |
| Inferno (1993)(Proxima Software) | our build | our build | yes | no | no | 26 KB | yes | played by the owner |
| Inside Outing (1988)(The Edge) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: no lively stretch: led by the recording's pictures (0 of 14 not met), it shows n |
| International Karate (1985)(System 3) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no stretch of the recording moves; synced: the recording has no stretch played with keys held)) |
| Into the Eagle's Nest (1987)(Pandora)(128K) | Enhanced | Enhanced | yes | no | no | 52 KB | yes | drift, published patch; passed by the owner |
| Jack the Nipper (1986)(Gremlin Graphics Software) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | drift, published patch; passed by the owner |
| Jack the Nipper II - In Coconut Capers (1987)(Gremlin Graphics Software) | Enhanced | Enhanced | yes | no | no | 127 KB | yes | played by the owner; passed by the owner |
| Jason's Gem (1985)(Mastertronic) | our build | our build | yes | yes | yes | 58 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Jet Pac (1983)(Ultimate Play The Game)(16K) | Enhanced | Enhanced | yes | no | no | 50 KB | yes | played by the owner; passed by the owner |
| Jet Set Willy (1984)(Software Projects) | our build | our build | yes | no | no | 27 KB | yes | played by the owner; passed by the owner |
| Jet Set Willy II (1985)(Software Projects) | our build | our build | yes | yes | yes | 71 KB | yes | drift, published patch; machine-played recording; the record's own build is not the published one |
| Jilly's Farm Volume 1 - SokoBAArn! (2017)(Bob's Stuff) | Enhanced | Enhanced | yes | no | no | 58 KB | yes | played by the owner; passed by the owner |
| Karnov (1988)(Electric Dreams) | our build | our build | yes | yes | no | 127 KB | yes | drift, published patch |
| Knight Lore (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 145 KB | yes | start keys and a walk, published patch; passed by the owner; machine-played recording |
| Knight Tyme (1986)(Mastertronic Added Dimension)(128K) | Enhanced | Enhanced | yes | no | no | 98 KB | yes | played by the owner; passed by the owner |
| Kokotoni Wilf (1984)(Elite Systems)(48K) | our build | our build | yes | yes | no | 63 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Kosmos (1989)(Atlantis Software) | our build | our build | yes | yes | no | 77 KB | yes | snapshot; passed by the owner |
| La Abadia del Crimen (1988)(Opera Soft)(es) | Enhanced | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-08): no clip yet, until its take is made for the show pack (not captured yet) |
| Laser Squad (1988)(Target Games) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (12 of 14 not met), it hardly changes its picture (it does not get into play on the recording's key; synced: no lively stretch: led by t |
| Last Ninja 2 (1988)(System 3) | our build | our build | yes | yes | no | 110 KB | yes | drift, published patch |
| Legend of Avalon, The (1984)(Hewson Consultants) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build hardly changes its picture (it does not get into play on the recording's keys); synced: the recording has no stretch played with keys he |
| Lemmings (1991)(Psygnosis) | our build | our build | yes | yes | yes | 129 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); machine-played recording |
| Light Force (1986)(Faster Than Light) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-07): no clip yet, until its take is made for the show pack (no lively reel (script: the walk's stretch from frame 1965: the picture goes black; synced: led by the recording's pictures, the stretch from frame 1035: the picture goes black; patch: no lively stretch: played  |
| Lode Runner (1984)(Software Projects)(128K) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | played by the owner; passed by the owner |
| Lunar Jetman (1983)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 57 KB | yes | played by the owner; passed by the owner |
| M.O.V.I.E. (1986)(Imagine) | Enhanced | Enhanced | yes | yes | yes | 89 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Mad Mix 2 - en el Castillo de los Fantasmas (1990)(Topo Soft)(128K)(ES) | Enhanced | Enhanced | yes | yes | no | 266 KB | yes | drift, published patch; passed by the owner |
| Mad Mix Game (1988)(Topo Soft)(ES) | our build | our build | yes | no | no | 127 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Magnetron (1988)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: Unsupported machine type; synced: Unsupported machine type; record: Unsupported machine type; snapshot: Unsupported machine type; patch: no lively stretch: played from its start, our build |
| Majikazo (2012)(RetroWorks) | our build | none | no | no | no |  | failed | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no video with its loading screen (no loading screen and no title picture found)) |
| Manic Miner (1983)(Bug-Byte Software) | our build | our build | yes | yes | no | 49 KB | yes | snapshot; passed by the owner |
| Marsport (1985)(Gargoyle Games) | our build | our build | yes | yes | yes | 123 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Martianoids (1987)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, published patch; passed by the owner |
| Match Day (1984)(Ocean) | Enhanced | our build | yes | yes | yes | 162 KB | yes | EXCEPTION: 2.3 adds Enhanced colours (2026-12-02): its clip is still the build before, until the owner's Enhanced take comes in from the show pack (not captured yet) |
| Match Day II (1987)(Ocean) | our build | our build | yes | no | no | 73 KB | yes | drift, toolkit build; passed by the owner |
| Match Point (1984)(Sinclair Research) | our build | our build | yes | yes | no | 79 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Mercenary - Escape from Targ (1987)(Novagen) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: the recording has no stretch played with keys held; record: no lively stretch: p |
| Metabolis (1985)(Gremlin Graphics Software) | our build | our build | yes | no | no | 57 KB | yes | played by the owner; passed by the owner |
| Midnight Resistance (1990)(Ocean)(128K) | our build | our build | yes | no | no | 146 KB | yes | played by the owner; passed by the owner |
| Mikie (1985)(Imagine) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (0 of 14 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the bui |
| Misterio del Nilo, El (1987)(Zigurat Software) | our build | our build | yes | no | no | 78 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair) | our build | our build | yes | yes | no | 92 KB | yes | snapshot; passed by the owner; machine-played recording |
| Monty is Innocent (1985)(Gremlin Graphics Software) | our build | our build | yes | no | no | 93 KB | yes | drift, published patch; passed by the owner |
| Monty on the Run (1985)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 72 KB | yes | snapshot; passed by the owner |
| Motos (1987)(Mastertronic Added Dimension) | our build | our build | yes | no | no | 47 KB | yes | led by the recording's pictures, published patch |
| Ms. Pac-Man (1984)(Atarisoft)(128K) | our build | our build | yes | yes | yes | 60 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Navy Moves (1988)(Dinamic Software)(Part 1) | our build | none | no | no | no |  | failed | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no video with its loading screen (no loading screen and no title picture found)) |
| Navy SEALs (1991)(Ocean)(128K) | our build | our build | yes | no | no | 124 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Nebulus (1987)(Hewson Consultants) | our build | our build | yes | yes | no | 51 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Nemesis the Warlock (1987)(Erbe Software)[re-release] | our build | our build | yes | yes | yes | 168 KB | yes | drift, published patch; passed by the owner; opens on its title picture (the patch has no loading picture) |
| Nether Earth (1987)(Argus Press Software) | our build | none | no | no | no |  | failed | EXCEPTION: new (1.1, 2026-12-28): no clip yet, until its take is made for the show pack (no video with its loading screen (no loading screen and no title picture found)) |
| New Zealand Story, The (1989)(Ocean)(48K-128K) | Enhanced | Enhanced | yes | no | no | 34 KB | yes | start keys and a walk, published patch; passed by the owner; machine-played recording |
| Nightshade (1985)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 33 KB | yes | played by the owner; passed by the owner |
| Nodes of Yesod (1985)(Odin Computer Graphics)(128K) | Enhanced | Enhanced | yes | no | no | 76 KB | yes | drift, published patch; passed by the owner |
| North Star (1988)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 152 KB | yes | snapshot; passed by the owner |
| Nosferatu the Vampyre (1986)(Piranha) | our build | our build | yes | yes | yes | 35 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Oddi The Viking (2010)(Digital Brains) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: the recording has no stretch played with keys held; patch: no stretch  |
| Official Father Christmas Game, The (1989)(Alternative) | our build | our build | yes | no | no | 84 KB | yes | played by the owner; passed by the owner |
| Olli & Lissa - The Ghost of Shilmoore Castle (1986)(Firebird Software) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | played by the owner; passed by the owner |
| Olli & Lissa II - Halloween (1987)(Silverbird Software) | Enhanced | Enhanced | yes | no | no | 65 KB | yes | start keys and a walk, published patch; passed by the owner |
| Olli & Lissa III - The Candlelight Adventure (1989)(Codemasters) | Enhanced | Enhanced | yes | no | no | 40 KB | yes | played by the owner; passed by the owner |
| Operation Wolf (1988)(Ocean) | our build | our build | yes | no | no | 277 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Outcast (1987)(CRL Group) | our build | our build | yes | no | no | 153 KB | yes | led by the recording's pictures, published patch |
| Pac-Mania (1988)(Grandslam)(128K) | Enhanced | Enhanced | yes | no | no | 97 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Page and the Curse of the Pharaoh (2015-01-23)(T.D.F. micro-visions)(48K-128K) | Enhanced | Enhanced | yes | no | no | 68 KB | yes | drift, toolkit build; passed by the owner |
| Pang (1990)(Ocean)(128K) | Enhanced | none | no | no | no |  |  | EXCEPTION: new (1.3, 2026-12-30): no clip yet, until its take is made for the show pack (not captured yet) |
| Paperboy (1986)(Elite Systems) | our build | our build | yes | no | no | 129 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Pentagram (1986)(Ultimate Play The Game) | Enhanced | Enhanced | yes | yes | no | 95 KB | yes | snapshot; passed by the owner |
| Phantomas (1986)(Dinamic)(ES) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: the recording has no stretch played with keys held; patch: no stretch  |
| Pinball Wizard (1983)(CP)(16K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (0 of 9 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the buil |
| Pippo (1986)(Mastertronic) | our build | our build | yes | no | no | 22 KB | yes | led by the recording's pictures, published patch; machine-played recording; the record's own build is not the published one |
| Platoon (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | yes | yes | 241 KB | yes | drift, published patch; passed by the owner |
| Pogo (1984)(Ocean Software) | our build | our build | yes | yes | yes | 59 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Power Drift (1989)(Activision) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: led by the recording's pictures, the stretches from frames 460: the picture does |
| Preliminary Monty (2009)(Zhiglov, Andrew) | our build | our build | yes | yes | yes | 81 KB | yes | drift, published patch; machine-played recording |
| Pssst (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 74 KB | yes | snapshot; passed by the owner |
| Pyjamarama (1984)(Mikro-Gen) | Enhanced | Enhanced | yes | yes | no | 67 KB | yes | snapshot; passed by the owner |
| Quadrax (1994)(Ultrasoft) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: the recording has no stretch played with keys held; synced: no lively stretch: l |
| Quazatron (1986)(Hewson Consultants) | Enhanced | Enhanced | yes | no | no | 158 KB | yes | played by the owner; passed by the owner |
| R-Type (1988)(Electric Dreams Software) | our build | our build | yes | no | no | 161 KB | yes | played by the owner; passed by the owner |
| R-Type (1988)(Electric Dreams Software) | our build | our build | yes | no | no | 156 KB | yes | played by the owner; passed by the owner |
| Rainbow Islands - The Story of Bubble Bobble 2 (1990)(Ocean)(128K) | Enhanced | our build | yes | no | no | 64 KB | yes | EXCEPTION: 2.1 (2026-12-31) has Painted scenery and Atari ST music; its reel is of the build without them, until a new take is made (not captured yet) |
| Rambo - First Blood Part II (1985)(Ocean) | Enhanced | Enhanced | yes | no | no | 196 KB | yes | drift, published patch; passed by the owner |
| Rampage (1987)(Activision) | our build | our build | yes | no | no | 59 KB | yes | led by the recording's pictures, published patch |
| Ranarama (1987)(Hewson Consultants) | our build | our build | yes | yes | yes | 23 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); machine-played recording |
| Rastan Saga (1988)(Imagine) | Enhanced | none | no | no | no |  |  | EXCEPTION: new (1.5, 2026-12-30): no clip yet, until its take is made for the show pack (not captured yet) |
| Rebelstar - 1 Player (1986)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: the recording has no stretch played with keys held; patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: no lively stretch: l |
| Renegade (1987)(Imagine)(128K) | Enhanced | Enhanced | yes | yes | no | 75 KB | yes | drift, toolkit build; passed by the owner |
| Renegade III - The Final Chapter (1989)(Imagine Software)[48-128K] | Enhanced | our build | yes | no | no | 115 KB | yes | EXCEPTION: 1.3 adds Enhanced colours (the painted scenery, 2026-12-03): its clip is still the clash fix's, until an Enhanced take is made for the show pack (not captured yet) |
| Rex (1988)(Martech)(128K) | our build | our build | yes | yes | yes | 58 KB | yes | drift, published patch; the record's own build is not the published one |
| Rick Dangerous (1989)(Firebird Software)[48-128K] | Enhanced | Enhanced | yes | yes | no | 187 KB | yes | snapshot; passed by the owner |
| Rick Dangerous 2 (1990)(Micro Style)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 112 KB | yes | snapshot; passed by the owner |
| Road Runner and Wile E. Coyote (1991)(Hi-Tec Software)[48-128K] | Enhanced | Enhanced | yes | no | no | 130 KB | yes | played by the owner; passed by the owner |
| Robin of the Wood (1985)(Odin Computer Graphics) | our build | our build | yes | no | no | 101 KB | yes | drift, published patch; passed by the owner |
| Robocop (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | no | no | 124 KB | yes | played by the owner; passed by the owner |
| RoboCop 2 (1990)(Ocean) | our build | our build | yes | no | no | 245 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Rocky Horror Show, The (1985)(CRL Group) | our build | our build | yes | yes | no | 41 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Rod-Land (1991)(Storm) | our build | our build | yes | yes | yes | 78 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Roller Coaster (1986)(Elite Systems) | our build | our build | yes | no | no | 70 KB | yes | led by the recording's pictures, published patch; machine-played recording |
| Ruff and Reddy in the Space Adventure (1990)(Hi-Tec)(128K) | Enhanced | Enhanced | yes | yes | no | 160 KB | yes | drift, published patch; passed by the owner |
| Saboteur II (1987)(Durell) | our build | our build | yes | no | no | 22 KB | yes | led by the recording's pictures, published patch |
| Saboteur! (1985)(Durell) | our build | our build | yes | yes | yes | 75 KB | yes | drift, published patch |
| Sabre Wulf (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | yes | yes | 107 KB | yes | drift, published patch; passed by the owner; machine-played recording |
| Sacred Armour of Antiriad, The (1986)(Palace) | our build | our build | yes | yes | yes | 119 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Sai Combat (1986)(Mirrorsoft) | Enhanced | Enhanced | yes | no | no | 75 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Scooby Doo in the Castle Mystery (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 111 KB | yes | played by the owner; passed by the owner |
| Scuba Dive (1983)(Durell) | our build | our build | yes | no | no | 24 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture) |
| Sentinel, The (1987)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: no lively stretch: led by the recording's pictures (9 of 14 not met), it hardly  |
| Seymour at the Movies (1991)(Codemasters)[128K] | our build | our build | yes | no | no | 38 KB | yes | drift, published patch; passed by the owner |
| Shadow Warriors (1990)(Ocean)(128K) | Enhanced | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-30): no clip yet, until its take is made for the show pack (not captured yet) |
| Silkworm (1989)(Virgin Games)(128K) | Enhanced | Enhanced | yes | no | no | 97 KB | yes | drift, published patch; passed by the owner |
| Simpsons - Bart vs the Space Mutants (1991)(Ocean)[128K] | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, toolkit build; passed by the owner |
| Sir Fred (1986)(Made in Spain) | our build | our build | yes | yes | no | 51 KB | yes | drift, published patch; the record's own build is not the published one |
| Sir Lancelot (1984)(Melbourne House) | our build | our build | yes | yes | yes | 96 KB | yes | drift, published patch; the record's own build is not the published one |
| Smash TV (1991)(Ocean)(128K) | our build | our build | yes | no | no | 56 KB | yes | played by the owner; passed by the owner |
| Snare (1992)(Beyond Belief)(128K) | our build | our build | yes | yes | yes | 167 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Soldier of Fortune (1988)(Firebird) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: no lively stretch: led by the recording's pictures (0 of 14 not met),  |
| Solomon's Key (1987)(U.S. Gold) | Enhanced | Enhanced | yes | no | no | 99 KB | yes | drift, published patch; passed by the owner |
| Space Harrier (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 266 KB | yes | played by the owner; passed by the owner |
| Spellbound (1985)(Mastertronic Added Dimension)(128K) | Enhanced | Enhanced | yes | no | no | 62 KB | yes | drift, published patch; passed by the owner |
| Spindizzy (1986)(Electric Dreams) | our build | our build | yes | yes | no | 81 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); machine-played recording |
| Starquake (1985)(Bubble Bus) | our build | our build | yes | yes | no | 181 KB | yes | drift, published patch; passed by the owner; the record's own build is not the published one |
| Stormbringer (1987)(Mastertronic Added Dimension)[128K][Magic Knight 4] | Enhanced | Enhanced | yes | no | no | 88 KB | yes | drift, published patch; passed by the owner |
| Stormlord (1989)(Hewson Consultants) | Enhanced | Enhanced | yes | no | no | 187 KB | yes | played by the owner; passed by the owner |
| Strike Force Cobra (1986)(Piranha) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: no lively stretch: led by the recording's pictures (0 of 14 not met), it shows n |
| Super Tank Simulator (1989)(Codemasters) | Enhanced | Enhanced | yes | yes | no | 75 KB | yes | drift, published patch; passed by the owner |
| Switchblade (1991)(Gremlin Graphics) | our build | none | no | no | no |  | failed | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no video with its loading screen (no loading screen and no title picture found)) |
| Target - Renegade (1988)(Imagine)(128K) | Enhanced | Enhanced | yes | no | no | 94 KB | yes | played by the owner; passed by the owner |
| Technician Ted (1984)(Hewson Consultants) | our build | our build | yes | yes | no | 68 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Teenage Mutant Hero Turtles (1990)(Image Works) | our build | our build | yes | yes | no | 104 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Terra Cresta (1986)(Imagine)(128K) | our build | our build | yes | no | no | 208 KB | yes | start keys and a walk, published patch; the record's own build is not the published one |
| Terramex (1987)(Grandslam Entertainments)(128K) | our build | our build | yes | yes | no | 99 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| That Sinking Feeling (2017-08-02)(Sunteam)(48K-128K) | Enhanced | Enhanced | yes | no | no | 114 KB | yes | drift, toolkit build; passed by the owner |
| Three Weeks in Paradise (1985)(Mikro-Gen)(48K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (not captured yet) |
| Three Weeks in Paradise (1986)(Mikro-Gen)(128K) | Enhanced | Enhanced | yes | yes | no | 141 KB | yes | snapshot |
| Throne of Fire (1987)(Melbourne House) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2027-01-01): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: no lively stretch: led by the recording's pictures (0 of 14 not met),  |
| Through the Trap Door (1987)(Piranha) | our build | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; patch: no lively stretch: played from its start, our build never shows a sprite, so play |
| Thrust (1986)(Firebird) | our build | none | no | no | no |  | failed | EXCEPTION: new (1.2, 2026-12-28): no clip yet, until its take is made for the show pack (no video with its loading screen (no loading screen and no title picture found)) |
| Thunderbirds (1989)(Grandslam)(128K) | our build | none | no | no | no |  |  | EXCEPTION: new (1.2, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: led by the recording's pictures, the stretches from frames 2895: the picture doe |
| Tir Na Nog (1984)(Gargoyle Games) | our build | our build | yes | yes | no | 111 KB | yes | drift, published patch |
| Trantor - The Last Stormtrooper (1987)(Go!) | our build | our build | yes | no | no | 68 KB | yes | played by the owner; passed by the owner |
| Tranz Am (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 32 KB | yes | snapshot; passed by the owner |
| Trashman (1984)(New Generation) | our build | none | no | no | no |  |  | EXCEPTION: new (1.1, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, the build shows no 5 seconds of play away from its title and menus; synced: led by the recording's pictures, the stretches from frames 3455, 2475: |
| Turmoil (1984)(Bug-Byte) | our build | our build | yes | no | no | 23 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K] | Enhanced | Enhanced | yes | no | no | 96 KB | yes | played by the owner; passed by the owner |
| Under Ground (1988)(System 4)(ES) | our build | our build | yes | yes | no | 72 KB | yes | drift, published patch; machine-played recording; the record's own build is not the published one |
| Underwurlde (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 122 KB | yes | drift, published patch; passed by the owner |
| Untouchables, The (1989)(Ocean) | our build | our build | yes | yes | yes | 208 KB | yes | drift, published patch |
| Uridium (1985)(Hewson Consultants) | our build | our build | yes | no | no | 80 KB | yes | played by the owner; passed by the owner |
| Uridium Plus (1987)(Andrew Braybrook - Dominic Robinson) | our build | our build | yes | yes | no | 128 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Venturama (1992)(Your Sinclair) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-28): no clip yet, until its take is made for the show pack (no lively reel (synced: no lively stretch: led by the recording's pictures (0 of 14 not met), it shows no 5 seconds of play away from its title and menus; patch: no lively stretch: played from its start, the bui |
| Video Pool (1985)(Oxford Computer Publishing) | our build | our build | yes | yes | yes | 85 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Wanted! Monty Mole (1984)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 55 KB | yes | snapshot; passed by the owner |
| Way of the Tiger (1986)(Kixx) | our build | our build | yes | no | no | 16 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Wheelie (1983)(Microsphere) | our build | our build | yes | yes | yes | 82 KB | yes | drift, published patch |
| Where Time Stood Still (1988)(Ocean) | our build | our build | yes | no | no | 67 KB | yes | led by the recording's pictures, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |
| Who Dares Wins II (1986)(Alligata Software) | our build | our build | yes | no | no | 172 KB | yes | led by the recording's pictures, published patch; the record's own build is not the published one |
| Winter Sports (1985)(Electric Dreams Software) | Enhanced | Enhanced | yes | no | no | 44 KB | yes | played by the owner; passed by the owner |
| Wizball (1987)(Ocean)[48-128K] | Enhanced | Enhanced | yes | yes | yes | 430 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| WWF WrestleMania (1991)(Ocean) | our build | none | no | no | no |  |  | EXCEPTION: new (1.0, 2026-12-31): no clip yet, until its take is made for the show pack (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; synced: the recording has no stretch played with keys held; record: no lively stretch: p |
| Yie Ar Kung-Fu (1985)(Imagine Software) | Enhanced | Enhanced | yes | no | no | 36 KB | yes | played by the owner; passed by the owner |
| Zombie Calavera Prologue (2010)(Ubhres Productions) | our build | our build | yes | yes | yes | 54 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| Zynaps (1987)(Hewson Consultants) | our build | our build | yes | yes | no | 113 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture); the record's own build is not the published one |

## Drift, and the wipes

- A reel no longer needs our build to stay in step with its recording: it starts from the recording's own state at the
  clip's first frame and is accepted when it is lively. Drift (random numbers taken from the Z80's R register or from
  timing, which the patch's hooks move) now only decides where a wipe comes free: a still wipe needs a frame where the
  build's memory matches the recording's, a live wipe 4 seconds of them.
- Port-read replay would make wipes free everywhere: feed our build the recording's own input values (each IN, in
  order) and the original's R at each LD A,R of the game's code, hook code excluded, instead of key states, as the
  toolkit's verifiers do. It needs a replay mode in OverSpec for Next programs.
