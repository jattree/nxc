; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; What INSTALL.NEX says, and the names it uses, in bank 0. Part of install.asm.

; ---- what it says

t_intro:        db      "This sets up the card so that the Browser opens .nxc patches. It checks first, and"
                db      " changes nothing unless every check passes.",0
t_update_intro: db      "This brings the card up to this folder's release: new patches added, changed ones"
                db      " replaced, and those it no longer has deleted. Your own files are left alone. It checks"
                db      " first, and changes nothing unless every check passes.",0
t_remove_intro: db      "This takes nxc off the card: the loader, its hand-off and the browser.cfg line. Your own"
                db      " files are left alone.",0
t_ask_patches:  db      "Delete the patch files nxc put on the card too? Press Y, or N to keep them.",0
t_from:         db      "Opened from ",0
t_stopped:      db      "Stopped. Nothing was changed.",0
t_failed:       db      "That step failed: ",0
t_failed2:      db      " The steps above it are done, and browser.cfg is never left half written. Check that the"
                db      " card is not full or locked, then open INSTALL.NEX again.",0
t_error:        db      "NextZXOS error ",0
t_done:         db      "Done. Choose NXC Games in the main menu, or a .nxc in the Browser, to play.",0
t_done_browser: db      "Done. Choose a .nxc in the Browser to play it.",0
t_update:       db      "A NextZXOS update can replace browser.cfg. If .nxc files stop opening after one, open"
                db      " INSTALL.NEX again: it puts the line back.",0
t_restart:      db      "Press any key to restart the Next.",0
t_offer1:       db      "Patch folders here: ",0
t_offer2:       db      ". Copy them to c:/nxc? Each file already there and the same is skipped, and your game files"
                db      " are left alone. Press Y or N.",0
t_not_copied:   db      "The patches were not copied.",0
t_patches:      db      "Patch folders: ",0
t_copied:       db      " copied, ",0
t_updated:      db      " updated, ",0
t_same:         db      " up to date.",0
t_games:        db      "Put your own copy of each game beside its .nxc, as its .nfo says.",0
t_stopped_patches: db   "The patches were not copied.",0
t_estimating:   db      "working out the time left",0
t_few_seconds:  db      "a few seconds left",0
t_about:        db      "about ",0
t_min:          db      " min",0
t_sec:          db      " s",0
t_left:         db      " left",0
t_in:           db      "in ",0
t_copying:      db      "Copying the patches",0
t_checking:     db      "Looking at the card's patch folders",0
t_reading:      db      "Checking files set up before records",0
t_updating:     db      "Updating the patches",0
t_deleting:     db      "Deleting the patch files",0
t_loader:       db      "Loader: ",0
t_launcher:     db      "Launcher: ",0
t_new_games:    db      "New games: ",0
t_updated_games: db     "Updated games: ",0
t_removed_games: db     "Removed games: ",0
t_left_alone:   db      "Left alone, not nxc's: ",0
t_left_alone2:  db      0
t_deleted_files: db     "Patch files deleted: ",0
t_deleted_games: db     "Games removed: ",0
t_removed:      db      "nxc is off the card.",0
t_removed2:     db      "The Browser works as it did before nxc. To put nxc back, open INSTALL.NEX and choose"
                db      " INSTALL.",0
t_this_card:    db      "THIS CARD",0
t_this_folder:  db      "THIS FOLDER",0
t_nxc_label:    db      "nxc     ",0
t_release_label: db     "release ",0
t_release_pad:  db      "        ",0
t_patches_label: db     "patches ",0
t_folders_label: db     "folders ",0
t_installed:    db      "installed",0
t_not_on:       db      "not here",0
t_line_lost:    db      "line lost",0
t_none:         db      "none",0
t_not_recorded: db      "no record",0
t_no_list:      db      "no RELEASE.TXT",0
t_opt_install:  db      "set the card up",0
t_opt_update:   db      "bring it up to date",0
t_opt_remove:   db      "take nxc off it",0
t_opt_quit:     db      "restart the Next",0
t_press:        db      "Press 1, 2, 3 or 4    "
t_press_i:      db      "I info",0                  ; (its I drawn again in lime)
t_key_i:        db      "I",0
t_back:         db      "Press any key to go back",0
t_back_end:
s_subtitle:     db      "card setup",0
t_logo_games:   db      "GAMES",0

l_card:         db      "NextZXOS card",0
l_files:        db      "Files to install",0
l_cfg:          db      "browser.cfg",0
l_room:         db      "Room on the card",0
l_folder:       db      "Folder ",0
l_nexclash:     db      "dot/NXCLOAD",0
l_hand:         db      "nextzxos/NXCHAND.BAS",0
l_launcher      equ     k_loader3
s_launcher      equ     k_loader3
l_readme:       db      "nxc/README.txt",0
l_backup:       db      "browser.cfg backup",0
l_line:         db      "NXC line",0
l_menu:         db      "Main menu",0
l_menu_bak:     db      "enMenus.cfg backup",0
l_record:       db      "Record",0
l_installed:    db      "nxc on the card",0
l_scan:         db      "Patch files",0
l_lists:        db      "Release lists",0
l_room_patches: db      "Room for patches",0

r_ok:           db      "OK",0
r_no:           db      "no",0
r_missing:      db      "missing",0
r_there:        db      "there",0
r_made:         db      "made",0
r_kept:         db      "kept",0
r_same:         db      "up to date",0
r_copied:       db      "copied",0
r_updated:      db      "updated",0
r_already:      db      "already in",0
r_added:        db      "added",0
r_replaced:     db      "replaced",0
r_failed:       db      "FAILED",0
r_found:        db      " found",0
r_yes:          db      "The patch files will be deleted.",0
r_keep:         db      "The patch files will be kept.",0
r_not_there:    db      "not there",0
r_taken_out:    db      "taken out",0
r_deleted:      db      "deleted",0
r_not_added:    db      "not added",0

m_not_os:       db      "This needs NextZXOS. Start the Next in NextZXOS mode, then open INSTALL.NEX from the Browser.",0
m_no_cfg:       db      "c:/nextzxos/browser.cfg is missing, so this is not a standard NextZXOS card. Use a card"
                db      " made from the NextZXOS distribution.",0
m_no_cfg_old:   db      "c:/nextzxos/browser.cfg is missing, but a copy kept while it was being replaced is there:"
                db      " c:/nextzxos/browser.cfg.nxc-old. Rename it browser.cfg (R in the Browser), then open"
                db      " INSTALL.NEX again.",0
m_no_rom:       db      "c:/machines/next/enNextZX.rom is missing, so this is not a standard NextZXOS card. Use a"
                db      " card made from the NextZXOS distribution.",0
m_no_cwd:       db      "NextZXOS could not say which folder INSTALL.NEX is in. Open it from the Browser, inside"
                db      " the folder it came in.",0
m_no_files:     db      "INSTALL.NEX is not whole: the files it carries are missing. Copy the whole release"
                db      " folder to the card again, then open INSTALL.NEX inside it.",0
m_not_same:     db      "INSTALL.NEX and RELEASE.TXT beside it are not from the same release. Copy the whole"
                db      " release folder to the card again, then open INSTALL.NEX inside it.",0
m_cfg_big:      db      "browser.cfg is too big for this to edit. Set the card up on a computer with"
                db      " tools/setup_card.py, or by hand (README.md, One-time card setup).",0
m_cfg_read:     db      "browser.cfg could not be read. Check the card on a computer.",0
m_no_line:      db      "browser.cfg has no Z80,SNA line to put the NXC line before. Add it by hand: see"
                db      " README.md, One-time card setup.",0
m_in_way1:      db      "A file is in the way of the folder ",0
m_in_way2:      db      ". Rename or delete that file, then open INSTALL.NEX again.",0
m_full:         db      "The card is nearly full. Make some room on it, then open INSTALL.NEX again.",0
m_full_patches: db      "The card has not room for the patches. Make some, then open INSTALL.NEX again.",0
m_not_installed: db     "nxc is not on this card yet. Choose INSTALL first.",0
m_no_list:      db      "RELEASE.TXT is missing or damaged beside INSTALL.NEX. Copy the whole release folder to"
                db      " the card, then open INSTALL.NEX inside it.",0
m_menu_full:    db      "The NextZXOS main menu has 10 items, the most it takes, so NXC Games is not in it. Open the"
                db      " games from the Browser as before.",0
m_menu_none:    db      "enMenus.cfg has no main menu, and the card has no enMenus-example.cfg to start one from, so"
                db      " NXC Games is not in it. Open the games from the Browser as before.",0
m_menu_big:     db      "enMenus.cfg is too big for this to edit, so NXC Games is not in the main menu. Open the games"
                db      " from the Browser as before.",0
m_memory:       db      "The Next has not enough free memory for this. Restart it, then open INSTALL.NEX again.",0

errors:         db      5,"no such file or folder.",0
                db      6,"the card could not be read or written.",0
                db      8,"access denied.",0
                db      ERR_FULL,"the card is full.",0
                db      24,"a file is read-only.",0
                db      ERR_MEMORY,"not enough free memory.",0
                db      ERR_DAMAGED,"a file in the release folder is not the one RELEASE.TXT lists. Copy the"
                db      " whole release folder again.",0
                db      $ff

k_nxc:          db      "NXC"
k_z80:          db      "Z80"
k_sna:          db      "SNA"


c_cfg:          db      "c:/nextzxos/browser.cfg",0
c_menus:        db      "c:/nextzxos/enMenus.cfg",0
c_menus_ex:     db      "c:/nextzxos/enMenus-example.cfg",0
c_menus_bak:    db      "c:/nextzxos/enMenus.cfg.bak-pre-nxc",0
c_menus_new:    db      "c:/nextzxos/enMenus.cfg.nxc-new",0
c_menus_old:    db      "c:/nextzxos/enMenus.cfg.nxc-old",0
c_rom:          db      "c:/machines/next/enNextZX.rom",0
c_bak:          db      "c:/nextzxos/browser.cfg.bak-pre-nxc",0
c_new:          db      "c:/nextzxos/browser.cfg.nxc-new",0
c_old:          db      "c:/nextzxos/browser.cfg.nxc-old",0
c_dot:          db      "c:/dot",0
c_nxc:          db      "c:/nxc",0
c_tmp:          db      "c:/tmp",0
c_nexclash:     db      "c:/dot/NXCLOAD",0
c_loader_old:   db      "c:/dot/NEXCLASH",0     ; the loader's name until 26.12.03
c_hand:         db      "c:/nextzxos/NXCHAND.BAS",0
c_launcher:     db      "c:/dot/NXC",0
c_readme:       db      "c:/nxc/README.txt",0
c_nxc_slash:    db      "c:/nxc/",0
c_root:         db      "C:/",0
s_nexclash:     db      "dot/NXCLOAD",0
s_hand:         db      "nextzxos/NXCHAND.BAS",0
s_readme:       db      "nxc/README.txt",0
s_nxc:          db      "nxc",0
s_nxc_slash:    db      "nxc/",0

c_record:       db      "c:/nxc/INSTALLED.TXT",0
c_news:         db      "c:/nxc/NEWS.TXT",0
c_launch:       db      "c:/nxc/LAUNCH.DAT",0
c_show_dir:     db      "c:/nxc/_games/SHOW",0
c_cache:        db      "c:/nxc/_cache",0
c_cache_slash:  db      "c:/nxc/_cache/",0
k_cache_name:   db      "_cache",0
l_cache:        db      "Build cache",0
l_clips:        db      "Clips",0
t_clips:        db      "Clips: ",0
c_drive:        db      "c:/",0
s_list:         db      "RELEASE.TXT",0
s_known:        db      "KNOWN.TXT",0
k_release:      db      "NXC release ",0
k_installed:    db      "NXC installed ",0
k_known:        db      "NXC known",0
k_loader1:      db      "dot/NXCLOAD",0
k_loader_old:   db      "dot/NEXCLASH",0
k_loader2:      db      "nextzxos/NXCHAND.BAS",0
k_loader3:      db      "dot/NXC",0
k_readme:       db      "nxc/README.txt",0
k_nxc_slash:    db      "nxc/",0
k_dot_nxc:      db      ".nxc",0
k_record_name:  db      "INSTALLED.TXT",0
k_news_name:    db      "NEWS.TXT",0
k_launch_name:  db      "LAUNCH.DAT",0
k_clip:         db      "nxc/_games/show",0
k_games_dir:    db      "nxc/_games/",0

c_upd:          db      "c:/nxcupd",0          ; the Wi-Fi update's folder (inst_upd.asm)
k_plan:         db      "PLAN.TXT",0
k_done:         db      "DONE.TXT",0
k_new:          db      "NEW",0
k_old:          db      "OLD",0
upd_names:      db      "PLAN.NEW",0,"FILES.TXT",0,"KNOWN.TXT",0,0
upd_kinds:      db      "OBJ",0,"PRT",0,"STG",0,0
upd_kinds_end:
swapped:        dw      c_launcher, c_nexclash, c_hand, c_record, c_news, 0    ; each beside its .NEW and .OLD
l_upd:          db      "Wi-Fi update",0
r_unfinished:   db      "cut short",0
m_unfinished:   db      "An update over Wi-Fi was cut short. Open NXC Games once to finish it, then open INSTALL.NEX"
                db      " again.",0
