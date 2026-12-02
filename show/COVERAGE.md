# The launcher's clips: coverage

Made by `tools/show_batch.py` (spec/SHOW-FORMAT.md). The rule: a patch with an Enhanced colours option has a reel of our build with Enhanced on; any other patch, a reel of our build; the original game is never the reel. A row a published patch: what the rule wants ("Should show"), what its reel shows, its clips and their size, whether its video was made, and a note: the route its reel came by (drift: our build played from its own start on the recording's keys; snapshot: built from the recording's state at a scene change), or why the patch falls short.

- **Meets the rule: 144 of 149** (Enhanced shown 94, our build shown 50). Named exceptions: 5. Failing: 0.
- Still wipes: 45. Live wipes: 13.
- The pack in a release: 14756344 bytes (SHOW.IDX and a file a game).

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
- The driver is kept outside the repository (~/nxc-show-work/stepreplay/ah_reel.py) until this route is taken up.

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
| 3D Stock Car Championship (1988)(Firebird Software) | Enhanced | Enhanced | yes | yes | no | 106 KB | yes | snapshot |
| Abu Simbel Profanation (1985)(Dinamic)(ES) | Enhanced | Enhanced | yes | yes | no | 101 KB | yes | snapshot |
| Alien 8 (1985)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 41 KB | yes | played by the owner |
| Alien Highway (1986)(Vortex)[aka Encounter 2] | our build | our build | yes | no | no | 131 KB | yes | played by the owner |
| Altered Beast (1988)(Activision)[128K] | Enhanced | Enhanced | yes | yes | yes | 96 KB | yes | drift, published patch |
| Arc of Yesod, The (1985)(Thor Computer Software)[128K] | Enhanced | Enhanced | yes | yes | no | 70 KB | yes | snapshot |
| Arkanoid (1987)(Imagine) | Enhanced | Enhanced | yes | no | no | 27 KB | yes | snapshot |
| Army Moves (1987)(Imagine)(128K)[re-release] | Enhanced | Enhanced | yes | no | no | 104 KB | yes | drift, published patch |
| Atic Atac (1983)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 55 KB | yes | played by the owner |
| Atom Ant (1990)(Hi-Tec)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 205 KB | yes | drift, published patch |
| Auf Wiedersehen Monty (1987)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 96 KB | yes | drift, published patch; machine-played recording; the record's own build is not the published one |
| Batman (1986)(Ocean)[48-128K] | Enhanced | Enhanced | yes | no | no | 93 KB | yes | played by the owner |
| Beyond the Ice Palace (1988)(Elite Systems)(128K) | our build | our build | yes | no | no | 57 KB | yes | played by the owner |
| Bomb Jack (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, published patch |
| Booty (1984)(Firebird) | Enhanced | Enhanced | yes | no | yes | 203 KB | yes | drift, published patch; the record's own build is not the published one |
| BraveStarr (1987)(Go!)[128K] | our build | our build | yes | no | no | 113 KB | yes | played by the owner |
| Bruce Lee (1985)(U.S. Gold) | Enhanced | Enhanced | yes | no | no | 36 KB | yes | drift, published patch |
| Bubble Bobble (1987)(Firebird Software)[48-128K] | Enhanced | none | no | no | no |  |  | EXCEPTION: no video: the one he passed came from a build that was not the published one, and it was lost when a re-make failed; it needs his take (no lively reel (patch: no lively stretch: played from its start, our build never shows a sprite, so play cannot be proven; patch: no lively stretch: play |
| Bubbler (1987)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 106 KB | yes | played by the owner |
| Cabal (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | yes | no | 242 KB | yes | drift, published patch |
| Castle Master (1990)(Incentive) | our build | our build | yes | no | no | 62 KB | yes | played by the owner; opens on its title picture (the patch has no loading picture) |
| Cauldron (1985)(Palace) | Enhanced | Enhanced | yes | no | no | 119 KB | yes | drift, published patch; the record's own build is not the published one |
| Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software) | our build | our build | yes | yes | yes | 63 KB | yes | drift, published patch |
| Chase H.Q. (1989)(Ocean)(128K) | our build | our build | yes | yes | yes | 171 KB | yes | drift, published patch; machine-played recording |
| Chuckie Egg (1983)(A'n'F) | Enhanced | Enhanced | yes | no | no | 19 KB | yes | played by the owner |
| Cisco Heat (1991)(Image Works)(128K) | our build | our build | yes | no | no | 163 KB | yes | drift, published patch |
| Cobra (1986)(Ocean) | our build | our build | yes | no | no | 199 KB | yes | played by the owner |
| Comando Quatro (1989)(Zigurat)(ES) | our build | our build | yes | yes | yes | 133 KB | yes | drift, published patch |
| Comando Tracer (1989)(Dinamic Software)(es) | our build | our build | yes | no | no | 173 KB | yes | played by the owner |
| Commando (1985)(Elite Systems) | our build | our build | yes | no | no | 82 KB | yes | played by the owner |
| Cookie (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 83 KB | yes | snapshot |
| Cybernoid - The Fighting Machine (1988)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 124 KB | yes | drift, published patch |
| Cybernoid II - The Revenge (1988)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 30 KB | yes | start keys and a walk, published patch; machine-played recording |
| Cyberun (1985)(Ultimate Play The Game) | our build | our build | yes | no | no | 74 KB | yes | played by the owner |
| Cyclone (1985)(Vortex) | our build | our build | yes | yes | yes | 69 KB | yes | drift, published patch; the record's own build is not the published one |
| Darkman (1991)(Ocean)[128K] | our build | our build | yes | no | no | 48 KB | yes | played by the owner |
| Dizzy - The Ultimate Cartoon Adventure (1987)(Code Masters) | Enhanced | Enhanced | yes | yes | no | 109 KB | yes | drift, published patch; the record's own build is not the published one |
| Dizzy 2 - Treasure Island Dizzy (1989)(Code Masters)(128K) | Enhanced | Enhanced | yes | no | no | 231 KB | yes | played by the owner |
| Dizzy 3 - Fantasy World Dizzy (1989)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | no | 105 KB | yes | drift, published patch; the record's own build is not the published one |
| Dizzy 4 - Magicland Dizzy (1990)(Code Masters)(128K) | Enhanced | Enhanced | yes | yes | no | 104 KB | yes | drift, published patch; the record's own build is not the published one |
| Dizzy 6 - Dizzy, Prince of the YolkFolk (1991)(Code Masters)(128K) | Enhanced | Enhanced | yes | no | no | 43 KB | yes | played by the owner |
| Dizzy V - Spellbound Dizzy (1991)(Codemasters) | Enhanced | Enhanced | yes | no | no | 151 KB | yes | drift, published patch; the record's own build is not the published one |
| Dizzy VII - Crystal Kingdom Dizzy (1992)(Codemasters)[128K] | Enhanced | Enhanced | yes | yes | no | 120 KB | yes | drift, published patch |
| Double Dragon (1988)(Mastertronic Plus) | our build | our build | yes | no | no | 123 KB | yes | drift, toolkit build |
| Dynamite Dan (1985)(Mirrorsoft) | Enhanced | Enhanced | yes | no | no | 49 KB | yes | played by the owner |
| Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft) | Enhanced | Enhanced | yes | no | no | 65 KB | yes | played by the owner |
| Elite (1985)(Firebird) | our build | our build | yes | no | no | 12 KB | yes | played by the owner |
| Elite (1985)(Firebird) | our build | none | no | no | no |  | yes | EXCEPTION: another release of Elite: it plays the clips of Elite (1985)(Firebird)[a].nxc (show/same-video.json) (not captured yet) |
| Elite (1985)(Firebird) | our build | none | no | no | no |  | yes | EXCEPTION: another release of Elite: it plays the clips of Elite (1985)(Firebird)[a].nxc (show/same-video.json) (not captured yet) |
| Everyone's a Wally (1985)(Mikro-Gen) | Enhanced | Enhanced | yes | yes | yes | 102 KB | yes | drift, published patch; the record's own build is not the published one |
| Exolon (1987)(Hewson Consultants)(128K) | Enhanced | Enhanced | yes | no | no | 54 KB | yes | played by the owner |
| Finders Keepers (1985)(Mastertronic)[Magic Knight 1] | our build | our build | yes | yes | no | 64 KB | yes | drift, published patch |
| Firelord (1986)(Hewson Consultants) | our build | our build | yes | no | no | 167 KB | yes | played by the owner |
| Flying Shark (1987)(Firebird) | our build | our build | yes | no | no | 199 KB | yes | drift, published patch |
| Game Over (1987)(Imagine)(128K)[re-release] | Enhanced | Enhanced | yes | yes | no | 110 KB | yes | drift, published patch |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | Enhanced | Enhanced | yes | no | no | 46 KB | yes | played by the owner |
| Game Over 2 (1988)(Dinamic)(ES)(en)[re-release] | our build | our build | yes | no | no | 7 KB | yes | played by the owner |
| Gauntlet (1986)(US Gold) | our build | our build | yes | no | no | 68 KB | yes | played by the owner; opens on its title picture (the patch has no loading picture) |
| Ghosts 'n Goblins (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 146 KB | yes | drift, published patch |
| Great Escape, The (1986)(Ocean) | Enhanced | Enhanced | yes | no | no | 18 KB | yes | drift, published patch; machine-played recording; the record's own build is not the published one |
| Green Beret (1986)(Imagine) | Enhanced | Enhanced | yes | no | no | 279 KB | yes | played by the owner |
| Gryzor (1987)(Ocean)(48K-128K) | Enhanced | Enhanced | yes | no | no | 101 KB | yes | drift, published patch |
| Gunfright (1985)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 38 KB | yes | played by the owner |
| Gunrunner (1987)(Hewson Consultants) | Enhanced | Enhanced | yes | yes | no | 66 KB | yes | drift, published patch |
| Hard Drivin' (1989)(Domark)(128K) | our build | our build | yes | no | no | 64 KB | yes | played by the owner |
| Head over Heels (1987)(Ocean)(128K) | Enhanced | Enhanced | yes | yes | yes | 149 KB | yes | drift, published patch |
| Heartbroken (1989)(Atlantis Software) | our build | our build | yes | no | no | 166 KB | yes | played by the owner |
| Heartland (1986)(Odin Computer Graphics) | our build | our build | yes | no | no | 24 KB | yes | drift, published patch |
| Herbert's Dummy Run (1985)(Mikro-Gen) | Enhanced | Enhanced | yes | no | no | 51 KB | yes | drift, published patch; machine-played recording |
| Highway Encounter (1985)(Vortex) | Enhanced | Enhanced | yes | no | no | 176 KB | yes | drift, published patch |
| Hysteria (1987)(Software Projects) | Enhanced | Enhanced | yes | no | no | 206 KB | yes | played by the owner |
| Ikari Warriors (1988)(Elite Systems)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 278 KB | yes | snapshot |
| Impossamole (1990)(Gremlin Graphics Software) | our build | our build | yes | no | no | 40 KB | yes | played by the owner |
| Incredible Shrinking Fireman, The (1986)(Mastertronic) | our build | our build | yes | no | no | 57 KB | yes | played by the owner |
| Inferno (1993)(Proxima Software) | our build | none | no | no | no | 7 KB | yes | EXCEPTION: a type-in: its clip is its loading picture as a card, at the owner's word (2026-12-01) (not captured yet) |
| Into the Eagle's Nest (1987)(Pandora)(128K) | Enhanced | Enhanced | yes | no | no | 52 KB | yes | drift, published patch |
| Jack the Nipper (1986)(Gremlin Graphics Software) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | drift, published patch |
| Jack the Nipper II - In Coconut Capers (1987)(Gremlin Graphics Software) | Enhanced | Enhanced | yes | no | no | 127 KB | yes | played by the owner |
| Jet Pac (1983)(Ultimate Play The Game)(16K) | Enhanced | Enhanced | yes | no | no | 50 KB | yes | played by the owner |
| Jet Set Willy (1984)(Software Projects) | our build | our build | yes | no | no | 27 KB | yes | played by the owner |
| Jilly's Farm Volume 1 - SokoBAArn! (2017)(Bob's Stuff) | Enhanced | Enhanced | yes | no | no | 58 KB | yes | played by the owner |
| Knight Lore (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 145 KB | yes | start keys and a walk, published patch; machine-played recording |
| Knight Tyme (1986)(Mastertronic Added Dimension)(128K) | Enhanced | Enhanced | yes | no | no | 98 KB | yes | played by the owner |
| Kosmos (1989)(Atlantis Software) | our build | our build | yes | yes | no | 77 KB | yes | snapshot |
| Lode Runner (1984)(Software Projects)(128K) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | played by the owner |
| Lunar Jetman (1983)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 57 KB | yes | played by the owner |
| M.O.V.I.E. (1986)(Imagine) | Enhanced | Enhanced | yes | yes | yes | 89 KB | yes | drift, published patch; the record's own build is not the published one |
| Mad Mix 2 - en el Castillo de los Fantasmas (1990)(Topo Soft)(128K)(ES) | Enhanced | Enhanced | yes | yes | no | 266 KB | yes | drift, published patch |
| Manic Miner (1983)(Bug-Byte Software) | our build | our build | yes | yes | no | 49 KB | yes | snapshot |
| Martianoids (1987)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 107 KB | yes | drift, published patch |
| Match Day (1984)(Ocean) | our build | our build | yes | yes | yes | 162 KB | yes | drift, published patch; the record's own build is not the published one |
| Match Day II (1987)(Ocean) | our build | our build | yes | no | no | 73 KB | yes | drift, toolkit build |
| Metabolis (1985)(Gremlin Graphics Software) | our build | our build | yes | no | no | 57 KB | yes | played by the owner |
| Midnight Resistance (1990)(Ocean)(128K) | our build | our build | yes | no | no | 146 KB | yes | played by the owner |
| Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair) | our build | our build | yes | yes | no | 92 KB | yes | snapshot; machine-played recording |
| Monty is Innocent (1985)(Gremlin Graphics Software) | our build | our build | yes | no | no | 93 KB | yes | drift, published patch |
| Monty on the Run (1985)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 72 KB | yes | snapshot |
| Nemesis the Warlock (1987)(Erbe Software)[re-release] | our build | our build | yes | yes | yes | 168 KB | yes | drift, published patch; opens on its title picture (the patch has no loading picture) |
| New Zealand Story, The (1989)(Ocean)(48K-128K) | Enhanced | Enhanced | yes | no | no | 34 KB | yes | start keys and a walk, published patch; machine-played recording |
| Nightshade (1985)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 33 KB | yes | played by the owner |
| Nodes of Yesod (1985)(Odin Computer Graphics)(128K) | Enhanced | Enhanced | yes | no | no | 76 KB | yes | drift, published patch |
| North Star (1988)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 152 KB | yes | snapshot |
| Official Father Christmas Game, The (1989)(Alternative) | our build | our build | yes | no | no | 84 KB | yes | played by the owner |
| Olli & Lissa - The Ghost of Shilmoore Castle (1986)(Firebird Software) | Enhanced | Enhanced | yes | no | no | 46 KB | yes | played by the owner |
| Olli & Lissa II - Halloween (1987)(Silverbird Software) | Enhanced | Enhanced | yes | no | no | 65 KB | yes | start keys and a walk, published patch |
| Olli & Lissa III - The Candlelight Adventure (1989)(Codemasters) | Enhanced | Enhanced | yes | no | no | 40 KB | yes | played by the owner |
| Pac-Mania (1988)(Grandslam)(128K) | Enhanced | Enhanced | yes | no | no | 98 KB | yes | drift, published patch; machine-played recording |
| Page and the Curse of the Pharaoh (2015-01-23)(T.D.F. micro-visions)(48K-128K) | Enhanced | Enhanced | yes | no | no | 68 KB | yes | drift, toolkit build |
| Pentagram (1986)(Ultimate Play The Game) | Enhanced | Enhanced | yes | yes | no | 95 KB | yes | snapshot |
| Platoon (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | yes | yes | 241 KB | yes | drift, published patch |
| Pssst (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 74 KB | yes | snapshot |
| Pyjamarama (1984)(Mikro-Gen) | Enhanced | Enhanced | yes | yes | no | 67 KB | yes | snapshot |
| Quazatron (1986)(Hewson Consultants) | Enhanced | Enhanced | yes | no | no | 159 KB | yes | played by the owner |
| R-Type (1988)(Electric Dreams Software) | our build | our build | yes | no | no | 161 KB | yes | played by the owner |
| R-Type (1988)(Electric Dreams Software) | our build | our build | yes | no | no | 156 KB | yes | played by the owner |
| Rainbow Islands - The Story of Bubble Bobble 2 (1990)(Ocean)(128K) | our build | our build | yes | no | no | 64 KB | yes | played by the owner |
| Rambo - First Blood Part II (1985)(Ocean) | Enhanced | Enhanced | yes | no | no | 196 KB | yes | drift, published patch |
| Renegade (1987)(Imagine)(128K) | Enhanced | Enhanced | yes | yes | no | 75 KB | yes | drift, toolkit build |
| Renegade III - The Final Chapter (1989)(Imagine Software)[48-128K] | our build | our build | yes | no | no | 115 KB | yes | drift, toolkit build |
| Rick Dangerous (1989)(Firebird Software)[48-128K] | Enhanced | Enhanced | yes | yes | no | 187 KB | yes | snapshot |
| Rick Dangerous 2 (1990)(Micro Style)(48K-128K) | Enhanced | Enhanced | yes | yes | no | 112 KB | yes | snapshot |
| Road Runner and Wile E. Coyote (1991)(Hi-Tec Software)[48-128K] | Enhanced | Enhanced | yes | no | no | 130 KB | yes | played by the owner |
| Robin of the Wood (1985)(Odin Computer Graphics) | our build | our build | yes | no | no | 101 KB | yes | drift, published patch |
| Robocop (1988)(Ocean)[128K] | Enhanced | Enhanced | yes | no | no | 124 KB | yes | played by the owner |
| Ruff and Reddy in the Space Adventure (1990)(Hi-Tec)(128K) | Enhanced | Enhanced | yes | yes | no | 160 KB | yes | drift, published patch |
| Sabre Wulf (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | yes | yes | 107 KB | yes | drift, published patch; machine-played recording |
| Scooby Doo in the Castle Mystery (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 111 KB | yes | played by the owner |
| Seymour at the Movies (1991)(Codemasters)[128K] | our build | our build | yes | no | no | 38 KB | yes | drift, published patch |
| Silkworm (1989)(Virgin Games)(128K) | Enhanced | Enhanced | yes | no | no | 97 KB | yes | drift, published patch |
| Simpsons - Bart vs the Space Mutants (1991)(Ocean)[128K] | Enhanced | Enhanced | yes | no | no | 112 KB | yes | drift, toolkit build |
| Smash TV (1991)(Ocean)(128K) | our build | our build | yes | no | no | 56 KB | yes | played by the owner |
| Solomon's Key (1987)(U.S. Gold) | Enhanced | Enhanced | yes | no | no | 99 KB | yes | drift, published patch |
| Space Harrier (1986)(Elite Systems) | Enhanced | Enhanced | yes | no | no | 266 KB | yes | played by the owner |
| Spellbound (1985)(Mastertronic Added Dimension)(128K) | Enhanced | Enhanced | yes | no | no | 62 KB | yes | drift, published patch |
| Starquake (1985)(Bubble Bus) | our build | our build | yes | yes | no | 181 KB | yes | drift, published patch; the record's own build is not the published one |
| Stormbringer (1987)(Mastertronic Added Dimension)[128K][Magic Knight 4] | Enhanced | Enhanced | yes | no | no | 88 KB | yes | drift, published patch |
| Stormlord (1989)(Hewson Consultants) | Enhanced | Enhanced | yes | no | no | 187 KB | yes | played by the owner |
| Super Tank Simulator (1989)(Codemasters) | Enhanced | Enhanced | yes | yes | no | 75 KB | yes | drift, published patch |
| Target - Renegade (1988)(Imagine)(128K) | Enhanced | Enhanced | yes | no | no | 94 KB | yes | played by the owner |
| That Sinking Feeling (2017-08-02)(Sunteam)(48K-128K) | Enhanced | Enhanced | yes | no | no | 114 KB | yes | drift, toolkit build |
| Three Weeks in Paradise (1986)(Mikro-Gen)(128K) | Enhanced | Enhanced | yes | yes | no | 141 KB | yes | snapshot |
| Trantor - The Last Stormtrooper (1987)(Go!) | our build | our build | yes | no | no | 68 KB | yes | played by the owner |
| Tranz Am (1983)(Ultimate Play The Game)[16K] | Enhanced | Enhanced | yes | yes | no | 32 KB | yes | snapshot |
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K] | Enhanced | Enhanced | yes | no | no | 96 KB | yes | played by the owner |
| Underwurlde (1984)(Ultimate Play The Game) | Enhanced | Enhanced | yes | no | no | 122 KB | yes | drift, published patch |
| Uridium (1985)(Hewson Consultants) | our build | none | no | no | no |  |  | EXCEPTION: no video yet: published on 2026-12-01 (Uridium 1.0), its clip to come from the owner's take (not captured yet) |
| Wanted! Monty Mole (1984)(Gremlin Graphics Software) | our build | our build | yes | yes | no | 55 KB | yes | snapshot |
| Winter Sports (1985)(Electric Dreams Software) | Enhanced | Enhanced | yes | no | no | 44 KB | yes | played by the owner |
| Yie Ar Kung-Fu (1985)(Imagine Software) | Enhanced | Enhanced | yes | no | no | 37 KB | yes | played by the owner |

## Drift, and the wipes

- A reel no longer needs our build to stay in step with its recording: it starts from the recording's own state at the
  clip's first frame and is accepted when it is lively. Drift (random numbers taken from the Z80's R register or from
  timing, which the patch's hooks move) now only decides where a wipe comes free: a still wipe needs a frame where the
  build's memory matches the recording's, a live wipe 4 seconds of them.
- Port-read replay would make wipes free everywhere: feed our build the recording's own input values (each IN, in
  order) and the original's R at each LD A,R of the game's code, hook code excluded, instead of key states, as the
  toolkit's verifiers do. It needs a replay mode in OverSpec for Next programs.
