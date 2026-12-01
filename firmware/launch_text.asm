; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; What the launcher says, and the names it uses. The names are copied into bank 2 before NextZXOS is given them.
; Part of nxc.asm's launcher (launch.asm).

t_games_caps:   db      "GAMES", 0
t_of_space:     db      " of ", 0                    ; (drawn for each folder the scan looks at: kept here, not copied out)
t_count_labels: db      "games", 0, 0, "patches", 0, 0, "Enhanced", 0, "colours", 0, "cheats", 0, 0
t_new:          db      "NEW", 0
t_updated:      db      "UPDATED", 0
t_upd:          db      "UPD", 0
t_strip:        db      " :,;-/.", 0
t_strip_pub:    db      " :,;-/", 0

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
s_cache_magic:  db      "NXCLDAT1"
s_handoff:      db      "c:/tmp/nxcgame.bas", 0
s_plus3dos:     db      "PLUS3DOS", $1a, 1, 0
s_sna:          db      ".SNA"
s_sna_end:
s_nxc1:         db      "NXC1"
s_tgt1:         db      "TGT1"
s_chk1:         db      "CHK1"
s_scr1:         db      "SCR1"
s_wrap:         db      "NXC1-KEY"

det_foot:       ds      40                  ; the credits page's first footer line: the loader's date, the release
                                            ; (DET_CREDITS writes it)
NEEDS:          ds      GAMES_MAX * 2       ; each game: the target it needs least for, its files missing as bits

; (tables of the list's texts, which are in part 10: launch_say.asm; and a favourite's mark)
t_next_view:    dw      t_view_all, t_view_favs, t_view_recent, t_view_ready  ; by all_mode, the next
t_counts:       dw      t_games, t_cnt_favs, t_cnt_recent                    ; the count's word, all_mode 1 to 3
t_empty:        dw      t_none_ready, t_none_ready2, t_none_ready, t_none_ready2, t_no_favs, t_no_favs2
                dw      t_no_recent, t_no_recent2                             ; an empty view's two lines
t_pempty:       dw      t_none_ready, t_pnone_ready2, t_none_ready, t_pnone_ready2, t_no_favs, t_pno_favs2
                dw      t_no_recent, t_no_recent2                             ; the same, the pad's
icon_fav:       db      $0e, $1f, $3f, $7e, $7e, $3f, $1f, $0e     ; a heart: a favourite's mark
