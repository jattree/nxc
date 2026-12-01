# Records whose rebuild is not the published build

Made 2026-12-01 for the launcher clips (tools/show_batch.py uses a record's own build only where its banks are the published build's, byte for byte). The published build is the patch applied to its game file (nxc.py --bare); the record's is `nexclash.py auto --no-nxc` from the record's start snapshot with its rebuild recipe, today's toolkit. Not fixed here: a list for a separate job.

65 of 128 records with a game file differ: 28 only by the loading screen, 28 in size, 9 by some bytes.

- **Only the loading screen differs**: the banks are the same byte for byte; the .nex differs only in front of them. Such a record's build is used.
- **Different size**: a different number of 16K banks: another engine, another version of it, or more banks for a painted option.
- **Another commit**: the same banks, some bytes different: the recipe has moved on since the patch was made.

| Patch | Record | Published build (INF1) | Record makes | What differs |
|---|---|---|---|---|
| 3D Stock Car Championship (1988)(Firebird Software) | 3d_stock_car_championship | 3d_stock_car_championship_v1_0 | 3d_stock_car_championship_sprites.nex | only the loading screen (122112 and 115200 bytes) |
| Abu Simbel Profanation (1985)(Dinamic)(ES) | abu_simbel | abu_simbel v1.0 (NexClash main 102091f + engine abu_simbel, private clone runs/abu_simbel/ | abu_simbel_sprites.nex | only the loading screen (138496 and 131584 bytes) |
| Arkanoid (1987)(Imagine) | arkanoid | arkanoid_sprites | arkanoid_sprites.nex | only the loading screen (204032 and 197120 bytes) |
| Atic Atac (1983)(Ultimate Play The Game) | atic_atac | atic_atac_v14 sprites (room window, catch-up, faster image build; nexclash branch nexttang | Atic_Atac_1983_Ultimate_Play_The_Game_a_sprites.nex | different size: 15 banks published, 14 from the record (253184 and 229888 bytes) |
| Auf Wiedersehen Monty (1987)(Gremlin Graphics Software) | auf_wiedersehen_monty | auf_wiedersehen_monty (NexClash add-auf-wiedersehen-monty, main merged) | auf_wiedersehen_monty_sprites.nex | another commit: 989 bytes differ, in banks 0, 1, 2, 6, 8 of 11 |
| Bomb Jack (1986)(Elite Systems) | bomb_jack | bomb_jack_sprites | bomb_jack_sprites.nex | only the loading screen (105728 and 98816 bytes) |
| Bubble Bobble (1987)(Firebird Software)[48-128K] | bubble_bobble | bubble_bobble_tape_enhanced_loading | bubble_bobble_sprites.nex | different size: 24 banks published, 18 from the record (400640 and 295424 bytes) |
| Bubbler (1987)(Ultimate Play The Game) | bubbler | bubbler (NexClash layer2-transparent-magenta b0c9e35 + bubbler engine) | bubbler_sprites.nex | only the loading screen (466176 and 459264 bytes) |
| Cauldron (1985)(Palace) | cauldron | cauldron_v14_sprites_loading | Cauldron_1985_Palace_Software_a_sprites.nex | different size: 15 banks published, 10 from the record (253184 and 164352 bytes) |
| Chuckie Egg (1983)(A'n'F) | chuckie_egg | chuckie_egg_sprites_rom3fix | chuckie_egg_sprites.nex | another commit: 510 bytes differ, in banks 3 of 6 |
| Cobra (1986)(Ocean) | cobra | cobra_sprites (NexClash main 102091f) | cobra_sprites.nex | only the loading screen (236800 and 229888 bytes) |
| Commando (1985)(Elite Systems) | commando | commando_start128_sprites (NexClash branch nexttang/commando-pace, alt ROM rom3 fill with  | commando_sprites.nex | different size: 11 banks published, 10 from the record (187648 and 164352 bytes) |
| Cybernoid - The Fighting Machine (1988)(Hewson Consultants)(128K) | cybernoid | cybernoid | cybernoid_sprites.nex | only the loading screen (285952 and 279040 bytes) |
| Cyclone (1985)(Vortex) | cyclone | cyclone_sprites (NexClash main 102091f, alt ROM rom3 fill with the v2.10 fix-ups; loading  | cyclone_sprites.nex | different size: 7 banks published, 6 from the record (122112 and 98816 bytes) |
| Dizzy - The Ultimate Cartoon Adventure (1987)(Code Masters) | dizzy1 | dizzy1 rework series (Dizzy series colours; NexClash main 7940c27a) | dizzy1_sprites.nex | different size: 21 banks published, 20 from the record (351488 and 328192 bytes) |
| Dizzy 2 - Treasure Island Dizzy (1989)(Code Masters)(128K) | treasure_island_dizzy | tid128_v11 rework v15_default + v11_enhanced, painted (every picture) | treasure_island_dizzy_sprites.nex | different size: 40 banks published, 5 from the record (662784 and 82432 bytes) |
| Dizzy 3 - Fantasy World Dizzy (1989)(Code Masters)(128K) | fantasy_world_dizzy | fwd128 rework v13 + v14_enhanced, painted (every picture) | fantasy_world_dizzy_sprites.nex | different size: 12 banks published, 6 from the record (204032 and 98816 bytes) |
| Dizzy 4 - Magicland Dizzy (1990)(Code Masters)(128K) | magicland_dizzy | magicland128 rework v13 + v14_enhanced, painted (every picture) | magicland_dizzy_sprites.nex | different size: 14 banks published, 6 from the record (236800 and 98816 bytes) |
| Dizzy 6 - Dizzy, Prince of the YolkFolk (1991)(Code Masters)(128K) | dizzy6 | yolk128 rework v13 + v14_enhanced, painted (every picture) | Dizzy6_sprites.nex | different size: 14 banks published, 6 from the record (236800 and 98816 bytes) |
| Dizzy V - Spellbound Dizzy (1991)(Codemasters) | dizzy5 | dizzy5 rework v11 (Dizzy series colours) | dizzy5_sprites.nex | another commit: 1 bytes differ, in banks 3 of 6 |
| Dizzy VII - Crystal Kingdom Dizzy (1992)(Codemasters)[128K] | crystal_kingdom_dizzy | crystal_kingdom_dizzy_sprites 1.3 (screen-wipe hook) + rework v13_enhanced (Dizzy series c | crystal_kingdom_dizzy_sprites.nex | only the loading screen (187648 and 180736 bytes) |
| Dynamite Dan (1985)(Mirrorsoft) | dynamite_dan | dynamite_dan_sprites (NexClash refactor-final f6b8ac0 + dynamite_dan e5f00b4) + the v1.1 d | dynamite_dan_sprites.nex | another commit: 246 bytes differ, in banks 2 of 7 |
| Elite (1985)(Firebird) | elite | Elite_t1_loading | elite_sprites.nex | different size: 6 banks published, 12 from the record (105728 and 197120 bytes) |
| Elite (1985)(Firebird) | elite | Elite_e128_loading | elite_sprites.nex | different size: 6 banks published, 12 from the record (105728 and 197120 bytes) |
| Elite (1985)(Firebird) | elite | Elite_t8_loading | elite_sprites.nex | different size: 6 banks published, 12 from the record (105728 and 197120 bytes) |
| Everyone's a Wally (1985)(Mikro-Gen) | everyones_a_wally_updated | everyones_a_wally_updated_sprites (pace limiter on the pixel copy, nexclash branch nexttan | everyones_a_wally_updated_sprites.nex | different size: 25 banks published, 24 from the record (417024 and 393728 bytes) |
| Finders Keepers (1985)(Mastertronic)[Magic Knight 1] | finders_keepers | finders_keepers_sprites | finders_keepers_sprites.nex | only the loading screen (105728 and 98816 bytes) |
| Flying Shark (1987)(Firebird) | flying_shark | flying_shark v1.0 (NexClash main c086e2b + engine flying_shark, private clone) | flying_shark_sprites.nex | only the loading screen (122112 and 115200 bytes) |
| Gauntlet (1986)(US Gold) | gauntlet_tape | Gauntlet 1.5 test | gauntlet_start_sprites.nex | another commit: 5413 bytes differ, in banks 8, 28, 29, 30, 32, 34, 35, 38, 39, 40, 41 of 45 |
| Heartland (1986)(Odin Computer Graphics) | heartland | heartland_sprites | heartland_sprites.nex | different size: 7 banks published, 26 from the record (122112 and 426496 bytes) |
| Ikari Warriors (1988)(Elite Systems)(48K-128K) | ikari_warriors | ikari_warriors_sprites | ikari_warriors_sprites.nex | only the loading screen (138496 and 131584 bytes) |
| Incredible Shrinking Fireman, The (1986)(Mastertronic) | incredible_shrinking_fireman | incredible_shrinking_fireman (NexClash main 102091f, alt ROM rom3 fill wi | incredible_shrinking_fireman_sprites.nex | different size: 25 banks published, 30 from the record (417024 and 492032 bytes) |
| Into the Eagle's Nest (1987)(Pandora)(128K) | into_the_eagles_nest | into_the_eagles_nest v1.0 (NexClash main c086e2b + engine into_the_eagles_nest, private cl | into_the_eagles_nest_enhanced.nex | another commit: 2154 bytes differ, in banks 1, 9 of 19 |
| Jack the Nipper (1986)(Gremlin Graphics Software) | jack_the_nipper | jack_the_nipper_sprites | jack_the_nipper_sprites.nex | only the loading screen (89344 and 82432 bytes) |
| Jack the Nipper II - In Coconut Capers (1987)(Gremlin Graphics Software) | jack_the_nipper_2 | jack_the_nipper_2_sprites | jack_the_nipper_2_sprites.nex | only the loading screen (89344 and 82432 bytes) |
| Jet Pac (1983)(Ultimate Play The Game)(16K) | jetpac | jetpac_sprites (NexClash branch nexttang/jetpac-pace, engine jetpac_v11: whole alt ROM ima | jetpac_sprites.nex | different size: 7 banks published, 6 from the record (122112 and 98816 bytes) |
| Jet Set Willy (1984)(Software Projects) | jet_set_willy | jet_set_willy (NexClash main + #287) | jet_set_willy_sprites.nex | another commit: 1135 bytes differ, in banks 1, 3, 4 of 9 |
| Knight Tyme (1986)(Mastertronic Added Dimension)(128K) | knight_tyme | knight_tyme_sprites_loading | knight_tyme_sprites.nex | different size: 19 banks published, 20 from the record (318720 and 328192 bytes) |
| Lode Runner (1984)(Software Projects)(128K) | lode_runner | lode_runner_v3 (NexClash fdfbc23, local) | lode_runner_sprites.nex | different size: 15 banks published, 5 from the record (253184 and 82432 bytes) |
| Lunar Jetman (1983)(Ultimate Play The Game) | lunar_jetman | lunar_jetman_sprites (NexClash lunar-jetman-play-area 0ea57262) | lunar_jetman_sprites.nex | different size: 18 banks published, 17 from the record (302336 and 279040 bytes) |
| Martianoids (1987)(Ultimate Play The Game) | martianoids | martianoids (NexClash main 682f749 + martianoids engine 4181ac1) | martianoids_sprites.nex | only the loading screen (367872 and 360960 bytes) |
| Match Day (1984)(Ocean) | match_day | match_day_v21_sprites | match_day_sprites.nex | different size: 9 banks published, 8 from the record (154880 and 131584 bytes) |
| Midnight Resistance (1990)(Ocean)(128K) | midnight_resistance | midnight_resistance_sprites (NexClash main ce4b083) | midnight_resistance_sprites.nex | different size: 17 banks published, 16 from the record (285952 and 262656 bytes) |
| Monty is Innocent (1985)(Gremlin Graphics Software) | monty_is_innocent | monty_is_innocent (NexClash main 3ade046) | monty_is_innocent_sprites.nex | only the loading screen (105728 and 98816 bytes) |
| Monty on the Run (1985)(Gremlin Graphics Software) | monty_on_the_run | monty_on_the_run (NexClash main 3ade046) | monty_on_the_run_sprites.nex | only the loading screen (105728 and 98816 bytes) |
| New Zealand Story, The (1989)(Ocean)(48K-128K) | new_zealand_story | new_zealand_story_colour | new_zealand_story_sprites.nex | only the loading screen (662784 and 655872 bytes) |
| Nightshade (1985)(Ultimate Play The Game) | nightshade | nightshade_sprites_loading (catch-up; nexclash branch nexttang/nightshade-pace) | nightshade_sprites.nex | only the loading screen (171264 and 164352 bytes) |
| Official Father Christmas Game, The (1989)(Alternative) | father_christmas | father_christmas v1.0 (NexClash main c086e2b + engine father_christmas, private clone) | father_christmas_sprites.nex | only the loading screen (122112 and 115200 bytes) |
| Pyjamarama (1984)(Mikro-Gen) | pyjamarama | pyjamarama | pyjamarama_sprites.nex | only the loading screen (138496 and 131584 bytes) |
| R-Type (1988)(Electric Dreams Software) | r_type | r_type_sprites_loading | r_type_sprites.nex | another commit: 18 bytes differ, in banks 9 of 97 |
| Rainbow Islands - The Story of Bubble Bobble 2 (1990)(Ocean)(128K) | rainbow | rainbow_z80n_sprites_skyfix (rainbow_z80n_sprites with the sky palette fix: ULA blue-paper | rainbow_sprites.nex | different size: 12 banks published, 11 from the record (204032 and 180736 bytes) |
| Rambo - First Blood Part II (1985)(Ocean) | rambo | rambo_sprites (NexClash main 102091f; loading screen) | rambo_sprites.nex | only the loading screen (220416 and 213504 bytes) |
| Renegade (1987)(Imagine)(128K) | renegade | renegade128_sprites.nex | renegade_sprites.nex | only the loading screen (351488 and 344576 bytes) |
| Rick Dangerous (1989)(Firebird Software)[48-128K] | rick_dangerous | rick1-start_sprites_loading | rick_dangerous_sprites.nex | only the loading screen (302336 and 295424 bytes) |
| Robin of the Wood (1985)(Odin Computer Graphics) | robin_of_the_wood | robin_of_the_wood (NexClash main + #289) | robin_of_the_wood_sprites.nex | another commit: 487 bytes differ, in banks 1, 2, 8, 9, 10 of 32 |
| Sabre Wulf (1984)(Ultimate Play The Game) | sabre_wulf | sabre_wulf_sprites (NexClash refactor-final f6b8ac0 + sabre_wulf f797b53) | sabre_wulf_sprites.nex | only the loading screen (187648 and 180736 bytes) |
| Smash TV (1991)(Ocean)(128K) | smash_tv | smash_tv_sprites | smash_tv_sprites.nex | different size: 7 banks published, 6 from the record (122112 and 98816 bytes) |
| Solomon's Key (1987)(U.S. Gold) | solomons_key | solomons_key_sprites (NexClash refactor-final f6b8ac0 + solomons_key 963614d) | solomons_key_sprites.nex | different size: 9 banks published, 8 from the record (154880 and 131584 bytes) |
| Spellbound (1985)(Mastertronic Added Dimension)(128K) | spellbound_magic_knight | spellbound_sprites | spellbound_magic_knight_sprites.nex | only the loading screen (318720 and 311808 bytes) |
| Starquake (1985)(Bubble Bus) | starquake | starquake_sprites_loading (NexClash branch nexttang/starquake-pace) | starquake_sprites.nex | different size: 13 banks published, 12 from the record (220416 and 197120 bytes) |
| Stormbringer (1987)(Mastertronic Added Dimension)[128K][Magic Knight 4] | stormbringer | stormbringer_sprites | stormbringer_sprites.nex | only the loading screen (318720 and 311808 bytes) |
| Target - Renegade (1988)(Imagine)(128K) | target_renegade | target_renegade_sprites | target_renegade_sprites.nex | different size: 18 banks published, 17 from the record (302336 and 279040 bytes) |
| Three Weeks in Paradise (1986)(Mikro-Gen)(128K) | three_weeks | three_weeks_128_sprites (NexClash main 102091f, alt ROM rom3 fill with the v2.10 fix-ups) | three_weeks_128_sprites.nex | only the loading screen (564480 and 557568 bytes) |
| Underwurlde (1984)(Ultimate Play The Game) | underwurlde | underwurlde_sprites (NexClash main 102091f + underwurlde engine 9f277d99) | underwurlde_sprites.nex | only the loading screen (154880 and 147968 bytes) |
| Winter Sports (1985)(Electric Dreams Software) | winter_sports | winter_sports_nxc_sprites | winter_sports_sprites.nex | different size: 22 banks published, 23 from the record (360960 and 384256 bytes) |
