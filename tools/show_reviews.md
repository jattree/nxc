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
