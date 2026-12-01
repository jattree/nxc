; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The names INSTALL.NEX uses, and what it must be able to say when its text page (inst_say.asm) cannot be read, in
; bank 0. Part of install.asm.

; ---- what it says

t_stopped:      db      "Stopped. Nothing was changed.",0
t_restart:      db      "Press any key or button to restart the Next.",0
s_subtitle:     db      "card setup",0
t_logo_games:   db      "GAMES",0

l_launcher      equ     k_loader3
s_launcher      equ     k_loader3
m_no_files:     db      "INSTALL.NEX is not whole: the files it carries are missing. Copy the whole release"
                db      " folder to the card again, then open INSTALL.NEX inside it.",0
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
