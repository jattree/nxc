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
; the footer: 1 lime, 2 ivory
t_keys1:        db      1, "ENTER", 2, " play  ", 1, "0", 2, " all  ", 1, "I", 2, " info  ", 1, "BREAK", 2, " menu", 0
t_keys2:        db      1, "A-Z", 2, " jump  ", 1, "6 7", 2, " move  ", 1, "5 8", 2, " page", 0
t_none_ready:   db      "No game is ready.", 0
t_none_ready2:  db      "0 shows them all.", 0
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

; The info page, as INSTALL.NEX's: each line its column, colour and the gap above it (rows are 10 apart), then its
; text; a column of 0 ends it.
info_lines:
        db      16, L_LIME, 0, ".nxc", 0
        db      32, L_IVORY, 0, "loader, installer, launcher:", 0
        db      48, L_IVORY, 0, "Jon Attree", 0
        db      32, L_IVORY, 0, "each patch: its author, shown on", 0
        db      48, L_IVORY, 0, "its own menu", 0
        db      16, L_LIME, 5, "NexClash toolkit", 0
        db      32, L_IVORY, 0, "Dean Woodyatt (Bleugh.biz),", 0
        db      48, L_IVORY, 0, "with Jon Attree", 0
        db      32, L_IVORY, 0, "bleughb/nexclash, GPL-3.0-or-later", 0
        db      16, L_IVORY, 5, "Font: Press Start 2P", 0
        db      32, L_IVORY, 0, "Copyright 2012 The Press Start 2P", 0
        db      32, L_IVORY, 0, "Project Authors (cody@zone38.net),", 0
        db      32, L_IVORY, 0, "SIL Open Font License 1.1", 0
        db      16, L_LIME, 5, "Fogjaw Games", 0
        db      0

s_games_txt:    db      "c:/nxc/_games/GAMES.TXT", 0
s_games_magic:  db      "NXC games 1", 0
s_news_txt:     db      "c:/nxc/NEWS.TXT", 0
s_loader:       db      "c:/dot/NEXCLASH", 0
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
s_net_tag:      db      "NXN1"
t_checking:     db      "Checking for updates...", 0
t_break_stops:  db      "BREAK stops it", 0
t_up_to_date:   db      "Up to date", 0
t_update_avail: db      "Update available:", 0
t_release_sp:   db      "release ", 0
t_this_card:    db      "This card: release ", 0
t_new_sp:       db      " new, ", 0
t_updated_sp:   db      " updated, ", 0
t_removed:      db      " removed", 0
t_says:         db      "updates.fogjaw.com says ", 0
; what went wrong, by chk_result from C_NO_RECORD
t_check_errors:
        db      "No record: c:/nxc/INSTALLED.TXT", 0
        db      "c:/nxc/INSTALLED.TXT is too long", 0
        db      "c:/nxc/INSTALLED.TXT is not a record", 0
        db      "The Wi-Fi chip does not answer", 0
        db      "Cannot reach updates.fogjaw.com", 0
        db      "No answer from updates.fogjaw.com", 0
        db      0                           ; (C_STATUS: t_says and the number)
        db      "The site does not name a release", 0
        db      "The release list is not one", 0
        db      "Stopped", 0
        db      "The answer came in pieces", 0
        db      "NXC cut or mixed: recopy it", 0
        db      "Not enough free RAM", 0
s_tgt1:         db      "TGT1"
s_chk1:         db      "CHK1"
s_scr1:         db      "SCR1"
s_wrap:         db      "NXC1-KEY"

NEEDS:          ds      GAMES_MAX * 2       ; each game: the target it needs least for, its files missing as bits
