; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; What the launcher says on its screens: part 11 (nxc.asm), a part of its own. Assembled at addresses below 0x2000
; (TXT_AT), where no text is ever read from otherwise; the routines that draw or copy a text give it to txt
; (launch_txt.asm) first, which copies one of these out with the part mapped at 0x4000 for a moment, reading the part
; in first if it is not. The texts the launcher may need before it can be,
; or that code walks a character at a time, stay in its banks (launch_text.asm).

; ---- the list, the panel, the card, the scan
t_games:        db      "games", 0
t_ready:        db      "ready, ", 0
t_need_files:   db      " need files", 0
t_game_needed:  db      "Game needed", 0
t_ready_play:   db      "Ready to play", 0
t_checking_pic: db      "Checking picture", 0
t_looking:      db      "Looking at the games...", 0
t_press_any:    db      "Press any key or button to go back", 0
t_press_any_end:
T_PRESS_ANY_W   equ t_press_any_end - t_press_any - 1
t_original:     db      "Original", 0
t_nexclash:     db      "NexClash", 0
t_checking:     db      "Checking for updates...", 0
t_break_stops:  db      1, "BREAK", 3, ", ", 4, "FIRE", 3, " or ", 4, "C", 3, " stops it", 0
t_break_stops_end:
T_STOPS_W       equ t_break_stops_end - t_break_stops - 1 - 6     ; (its six marks take no room)

; ---- the list's footer, its count, its empty views and the card's footer: 1 lime (a key), 2 ivory, 3 dim, 4 a pad's
; button (black on a lime cap, to the next mark); G_UP to G_RIGHT the arrows (pad_art.asm). The keyboard's first line
; names the view 0 goes to next (list_footer), a space between each key's group, as two would not leave room for the
; longest inside a TV's safe area. The list's footer is the keyboard's or the pad's, whichever was used last; the
; card's has both.
t_keys1:        db      1, "ENTER", 2, " play ", 1, "0", 2, " ", 0
t_keys1b:       db      " ", 1, "F", 2, " fav ", 1, "BREAK", 2, " menu", 0
t_keys2:        db      1, "A-Z", 2, " jump ", 1, "6 7", 2, " move ", 1, "5 8", 2, " page ", 1, "I", 2, " info", 0
t_pkeys1:       db      4, "FIRE", 2, " play  hold ", 4, "FIRE", 2, " or ", 4, "START", 2, " actions", 0
t_pkeys2:       db      4, G_UP, G_DOWN, 2, " move ", 4, G_LEFT, G_RIGHT, 2, " page ", 4, "A", 2, " info ", 4, "C", 2
                db      " menu", 0
t_lost:         db      " games do not fit in memory", 0
t_view_ready:   db      "ready", 0
t_view_all:     db      "all", 0
t_view_favs:    db      "favs", 0
t_view_recent:  db      "recent", 0
t_cnt_favs:     db      "favourites", 0
t_cnt_recent:   db      "played lately", 0
t_none_ready:   db      "No game is ready.", 0
t_none_ready2:  db      "0 shows them all.", 0
t_no_favs:      db      "No favourites yet", 0
t_no_favs2:     db      "F marks a game.", 0
t_no_recent:    db      "Nothing played", 0
t_no_recent2:   db      "from here yet.", 0
t_pnone_ready2: db      "View in actions", 0
t_pno_favs2:    db      "Fav in actions", 0
t_card1:        db      1, "6 7 ", 4, G_UP, G_DOWN, 2, " scroll ", 1, "5 8 ", 4, G_LEFT, G_RIGHT, 2, " page", 0
t_card2:        db      1, "C ", 4, "A", 2, " credits ", 1, "BREAK ", 4, "FIRE", 2, " ", 4, "C", 2, " back", 0

; ---- the actions box (launch_box.asm): its lines, the key that does the same in the list, and its own keys
t_bx_update:    db      "Update now", 0
t_bx_info:      db      "Info card", 0
t_bx_fav:       db      "Fav: ", 0
t_bx_view:      db      "View: ", 0
t_bx_jump:      db      "Jump to: ", 0
t_bx_credits:   db      "Credits", 0
t_bx_check:     db      "Check updates", 0
t_bx_menu:      db      "Main menu", 0
t_bx_close:     db      "Close", 0
t_bx_on:        db      "on", 0
t_bx_off:       db      "off", 0
t_bk_u:         db      "U", 0
t_bk_i:         db      "I", 0
t_bk_f:         db      "F", 0
t_bk_0:         db      "0", 0
t_bk_az:        db      "A-Z", 0
t_bk_c:         db      "C", 0
t_bx_keys1:     db      1, "6 7 ", 4, G_UP, G_DOWN, 2, " choose ", 1, "5 8 ", 4, G_LEFT, G_RIGHT, 2, " change", 0
t_bx_keys2:     db      1, "ENTER ", 4, "FIRE", 2, " do ", 1, "BREAK ", 4, "C", 2, " close", 0

; ---- the update (launch_upd_ui.asm)
t_upd_finishing: db     "Finishing the update", 0
t_upd_not:      db      "The update could not be finished", 0
t_upd_error:    db      "Card error ", 0
t_upd_way:      db      "INSTALL.NEX, 2 UPDATE, puts it right", 0
t_u_ready:        db      "Update ready", 0
t_colon:        db      ": ", 0
t_comma:        db      ", ", 0
t_u_game:         db      " game", 0
t_u_games:        db      " games", 0
t_launcher_w:   db      "launcher", 0
t_loader_w:     db      "loader", 0
t_clips_w:      db      "clips", 0
t_press_u:      db      ". Press U", 0
t_pad_u:        db      ". Actions: Update", 0
t_stopped_pad:  db      "Stopped: Update in actions goes on", 0
t_says:         db      "updates.fogjaw.com says ", 0
t_full:         db      "The card is nearly full: ", 0
t_k_more:       db      " K more needed", 0
t_wrong_copy:   db      "The site sent a wrong copy of ", 0
; by E_*, from E_OK
t_upd_lines:
        db      0                                           ; E_OK
        db      "No record: c:/nxc/INSTALLED.TXT", 0
        db      "No answer from updates.fogjaw.com", 0
        db      0                                           ; E_STATUS
        db      "The answer came in pieces", 0
        db      "The answer has no length", 0
        db      "A wrong range came back", 0
        db      "The update is not genuine", 0
        db      "The site offers an older update", 0
        db      "The file list is not the one signed", 0
        db      "The file list is not one", 0
        db      0                                           ; E_WRONG_COPY
        db      "A new release needs INSTALL.NEX: see github.com/jattree/nxc", 0
        db      0                                           ; E_FULL
        db      "Stopped: press U to go on", 0
        db      "The card could not be written", 0
        db      "nxc is not set up on this card: use INSTALL.NEX", 0
        db      "NXC cut or mixed: recopy it", 0
        db      "Not enough free RAM", 0
        db      0                                           ; E_CANCEL
        db      "Up to date", 0
        db      0                                           ; E_READY
        db      "The answer is too long", 0
        db      "The plan is not one", 0
        db      "Two files of the release have one name in c:/nxcupd", 0
        db      0                                           ; E_UPDATED
        db      "Not in this build yet", 0
        db      "No update available.", 0                    ; E_NO_UPDATE
t_needs_line:   db      "A new release needs INSTALL.NEX: see github.com/jattree/nxc", 0
t_working_out:  db      "Working out what to fetch...", 0
t_pl_games:     db      "Looking at your games: ", 0
t_pl_list:      db      "Reading the new list: ", 0
t_pl_files:     db      "Comparing the files: ", 0
t_pl_other:     db      "Looking at other files: ", 0
t_pl_older:     db      "Fetching the older versions: ", 0
t_pl_plan:      db      "Making the plan: ", 0
t_ap_steps:     db      "Step ", 0
t_turn:         db      "|", 0, "/", 0, "-", 0, 92, 0      ; upd_progress's sign, two bytes each
t_n_of:         db      " of ", 0
t_fetching:     db      "Fetching the update...", 0
t_putting:      db      "Putting it in place...", 0
t_k_of:         db      " K of ", 0
t_k_about:      db      " K, about ", 0
t_min:          db      " min", 0
t_updated_to:   db      "Updated to ", 0
t_upd_new:      db      " new, ", 0
t_upd_updated:  db      " updated, ", 0
t_upd_removed:  db      " removed. Open NXC Games again", 0
