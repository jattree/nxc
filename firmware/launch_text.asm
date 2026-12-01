; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; What the launcher says, and the names it uses. The names are copied into bank 2 before NextZXOS is given them.
; Part of nxc.asm's launcher (launch.asm).

t_games_caps:   db      "GAMES", 0
t_games:        db      "games", 0
t_of:           db      "of ", 0
t_ready:        db      " ready", 0
t_of_space:     db      " of ", 0
t_game_needed:  db      "Game needed", 0
t_ready_play:   db      "Ready to play", 0
t_checking_pic: db      "Checking picture", 0
t_count_labels: db      "games", 0, 0, "patches", 0, 0, "Enhanced", 0, "colours", 0, "cheats", 0, 0
t_new:          db      "NEW", 0
t_updated:      db      "UPDATED", 0
t_upd:          db      "UPD", 0
t_strip:        db      " :,;-/.", 0
t_strip_pub:    db      " :,;-/", 0
t_looking:      db      "Looking at the games...", 0
t_press_any:    db      "Press any key to go back", 0

s_games_txt:    db      "c:/nxc/_games/GAMES.TXT", 0
s_games_magic:  db      "NXC games 1", 0
s_news_txt:     db      "c:/nxc/NEWS.TXT", 0
s_loader:       db      "c:/dot/NXCLOAD", 0
s_nxc_slash:    db      "c:/nxc/", 0
s_nxc_dir:      db      "c:/nxc", 0
s_cache:        db      "c:/nxc/LAUNCH.DAT", 0
s_show_idx:     db      "c:/nxc/_games/SHOW.IDX", 0
s_show_pak:     db      "c:/nxc/_games/SHOW/0/00000000.PAK", 0
s_show_magic:   db      "NXSH"
t_original:     db      "Original", 0
t_nexclash:     db      "NexClash", 0
s_cache_magic:  db      "NXCLDAT1"
s_handoff:      db      "c:/tmp/nxcgame.bas", 0
s_plus3dos:     db      "PLUS3DOS", $1a, 1, 0
s_sna:          db      ".SNA"
s_sna_end:
s_nxc1:         db      "NXC1"
t_checking:     db      "Checking for updates...", 0
t_break_stops:  db      "BREAK stops it", 0
s_tgt1:         db      "TGT1"
s_chk1:         db      "CHK1"
s_scr1:         db      "SCR1"
s_wrap:         db      "NXC1-KEY"

NEEDS:          ds      GAMES_MAX * 2       ; each game: the target it needs least for, its files missing as bits
