; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX's menu: what the card has (nxc or not, the release its record names, its patches) beside what this
; folder offers, and the four jobs. Part of install.asm.

; Forgets the lists: the heap from its start, every table empty. The pages stay to be used again.
lists_reset:
        ld      hl,0
        ld      (heap_top),hl
        xor     a
        ld      (heap_top+2),a
        ld      (r_count),hl
        ld      (i_count),hl
        ld      (c_count),hl
        ld      (f_count),hl
        ld      (inst_have),a
        ret

; The card's state and the release's, quietly: have_loader, have_line (0 none, 1 an NXC line not ours, 2 ours),
; the record (inst_have, inst_id, i_nxc), the release (rel_ok, rel_id, r_nxc), and without a record the folders in
; c:/nxc (f_count).
read_state:
        call    lists_reset
        xor     a
        ld      (have_loader),a
        ld      (have_line),a
        ld      (rel_ok),a
        ld      hl,c_nexclash
        call    set_pa
        call    stat_pa
        jr      nc,.loader
        ld      hl,c_loader_old             ; (or under its old name)
        call    set_pa
        call    stat_pa
        jr      c,.cfg
.loader:
        ld      a,1
        ld      (have_loader),a
.cfg:
        ld      hl,c_cfg
        call    set_pa
        call    stat_pa
        jr      c,.record
        ld      hl,(STATBUF+9)
        ld      a,h
        or      l
        jr      nz,.record
        ld      hl,(STATBUF+7)
        ld      (cfg_size),hl
        ld      de,CFG_MAX + 1
        or      a
        sbc     hl,de
        jr      nc,.record
        call    cfg_read_quiet
        jr      c,.record
        call    plan_cfg
        ld      a,(nxc_count)
        or      a
        jr      z,.record
        ld      a,(cfg_plan)
        or      a
        ld      a,1
        jr      nz,.line
        inc     a
.line:
        ld      (have_line),a
.record:
        call    load_record
        call    load_release
        jr      c,.folders
        ld      a,1
        ld      (rel_ok),a
.folders:
        ld      a,(inst_have)
        or      a
        ret     nz
        xor     a
        jp      scan_top

; Reads browser.cfg (cfg_size known) into its page. Carry if it cannot be.
cfg_read_quiet:
        call    cfg_map
        ret     c
        ld      hl,c_cfg
        call    set_pa
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        ret     c
        ld      (handle),a
        call    cfg_map
        ld      a,(handle)
        ld      ix,CFG
        ld      bc,(cfg_size)
        rst     8
        db      F_READ
        push    af
        push    bc
        call    close_handle
        pop     de
        pop     af
        ret     c
        ld      hl,(cfg_size)
        or      a
        sbc     hl,de
        scf
        ret     nz
        ld      hl,CFG
        ld      de,(cfg_size)
        add     hl,de
        ld      (cfg_end),hl
        or      a
        ret

draw_menu:
        call    cls
        ld      hl,MENU_L
        ld      (menu_x),hl
        ld      a,ATTR_HEAD                 ; the card
        ld      (cur_attr),a
        ld      hl,MENU_L
        ld      a,MENU_Y
        call    win_at
        ld      hl,t_this_card
        call    print
        ld      a,MENU_Y + 12
        call    menu_line
        ld      hl,t_nxc_label
        call    print
        ld      a,(have_loader)                 ; installed in lime, not here in ivory, the line lost in red
        or      a
        ld      hl,t_not_on
        ld      c,ATTR_TEXT
        jr      z,.said
        ld      a,(have_line)
        cp      2
        ld      hl,t_installed
        ld      c,ATTR_GOOD
        jr      z,.said
        ld      hl,t_line_lost
        ld      c,ATTR_BAD
.said:
        ld      a,c
        ld      (cur_attr),a
        call    print
        ld      a,(inst_have)
        or      a
        jr      z,.no_record
        ld      hl,inst_id
        ld      a,MENU_Y + 22
        call    release_lines
        ld      a,MENU_Y + 42
        call    menu_line
        ld      hl,t_patches_label
        call    print
        ld      hl,(i_nxc)
        call    value_dec
        jr      .folder
.no_record:
        ld      a,MENU_Y + 22
        call    menu_line
        ld      hl,t_release_label
        call    print
        ld      a,(have_loader)
        or      a
        ld      hl,t_none
        jr      z,.unknown
        ld      hl,t_not_recorded
.unknown:
        call    print_value
        ld      a,(nxc_there)
        or      a
        jr      z,.folder
        ld      a,MENU_Y + 42
        call    menu_line
        ld      hl,t_folders_label
        call    print
        ld      hl,(f_count)
        call    value_dec
.folder:
        ld      a,ATTR_HEAD                 ; this folder's release
        ld      (cur_attr),a
        ld      hl,MENU_R
        ld      a,MENU_Y
        call    win_at
        ld      hl,t_this_folder
        call    print
        ld      a,(rel_ok)
        or      a
        jr      nz,.release
        ld      a,ATTR_BAD
        ld      (cur_attr),a
        ld      hl,MENU_R
        ld      a,MENU_Y + 12
        call    win_at
        ld      hl,t_no_list
        call    print
        jr      .options
.release:
        ld      hl,MENU_R
        ld      (menu_x),hl
        ld      hl,rel_id
        ld      a,MENU_Y + 12
        call    release_lines
        ld      a,MENU_Y + 32
        call    menu_line
        ld      hl,t_patches_label
        call    print
        ld      hl,(r_nxc)
        call    value_dec
.options:
        ld      a,OPT_Y
        ld      (opt_y),a
        ld      hl,options
        ld      b,0
.option:
        push    bc
        push    hl
        ld      a,(opt_y)                   ; its key: a lime box, the digit in black
        sub     3
        ld      (ry),a
        ld      hl,OPT_KEY_X
        ld      (rx),hl
        ld      hl,14
        ld      (rw),hl
        ld      a,14
        ld      (rh),a
        ld      a,C_LIME
        ld      (rc),a
        call    fill_rect
        ld      a,(opt_y)
        ld      (gy),a
        ld      de,OPT_KEY_X + 3
        ld      (gx),de
        ld      a,C_BLACK
        ld      (gfg),a
        ld      a,C_LIME
        ld      (gbg),a
        pop     hl
        pop     bc
        push    bc
        push    hl
        ld      a,b
        add     a,'1'
        call    draw_glyph
        pop     hl
        push    hl
        ld      e,(hl)                      ; its name, a picture
        inc     hl
        ld      d,(hl)
        ex      de,hl
        ld      de,OPT_NAME_X
        ld      a,(opt_y)
        sub     5
        ld      c,R_IVORY
        call    draw_image
        pop     hl
        push    hl
        inc     hl
        inc     hl
        ld      e,(hl)                      ; what it does
        inc     hl
        ld      d,(hl)
        ex      de,hl
        ld      de,OPT_TEXT_X
        ld      a,(opt_y)
        ld      c,C_IVORY
        call    draw_text_at
        pop     hl
        ld      de,4
        add     hl,de
        ld      a,(opt_y)
        add     a,OPT_STEP
        ld      (opt_y),a
        pop     bc
        inc     b
        ld      a,b
        cp      4
        jr      c,.option
        call    foot_rule                   ; the key help, under a dim rule
        ld      hl,t_press
        ld      de,FOOT_X
        ld      a,FOOT_Y
        ld      c,C_IVORY
        call    draw_text_at
        ld      hl,t_key_i
        ld      de,FOOT_X + (t_press_i - t_press) * 8
        ld      a,FOOT_Y
        ld      c,C_LIME
        jp      draw_text_at

foot_rule:                                  ; a dim rule over the footer
        ld      hl,RULE_X
        ld      (rx),hl
        ld      hl,RULE_W
        ld      (rw),hl
        ld      a,FOOT_RULE_Y
        ld      (ry),a
        ld      a,1
        ld      (rh),a
        ld      a,C_DIM
        ld      (rc),a
        jp      fill_rect

; The info page: who made what, in the font, a line a row; any key goes back to the menu.
info_page:
        call    cls
        ld      a,INFO_Y
        ld      (opt_y),a
        ld      hl,info_lines
.line:
        ld      a,(hl)                      ; the rows down from the line before, $FF at the end
        cp      $ff
        jr      z,.end
        ld      b,a
        ld      a,(opt_y)
        add     a,b
        ld      (opt_y),a
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        push    hl
        ld      a,(opt_y)
        call    draw_text_at
        pop     hl
.skip:
        ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.skip
        jr      .line
.end:
        call    foot_rule
        ld      hl,t_back
        ld      de,160 - (t_back_end - t_back - 1) * 4
        ld      a,FOOT_Y
        ld      c,C_IVORY
        call    draw_text_at
        jp      wait_key

; Each line: the rows down from the line before, its colour, its left column, its text. The words are the owner's;
; a line too long for the screen goes on in the next, further in, its words as they were.
info_lines:
        db      0, C_LIME
        dw      16
        db      ".nxc",0
        db      LINE_H, C_IVORY
        dw      32
        db      "loader, installer, launcher:",0
        db      LINE_H, C_IVORY
        dw      48
        db      "Jon Attree",0
        db      LINE_H, C_IVORY
        dw      32
        db      "each patch: its author, shown on",0
        db      LINE_H, C_IVORY
        dw      48
        db      "its own menu",0
        db      LINE_H + 5, C_LIME
        dw      16
        db      "NexClash toolkit",0
        db      LINE_H, C_IVORY
        dw      32
        db      "Dean Woodyatt (Bleugh.biz),",0
        db      LINE_H, C_IVORY
        dw      48
        db      "with Jon Attree",0
        db      LINE_H, C_IVORY
        dw      32
        db      "bleughb/nexclash, GPL-3.0-or-later",0
        db      LINE_H + 5, C_IVORY
        dw      16
        db      "Font: Press Start 2P",0
        db      LINE_H, C_IVORY
        dw      32
        db      "Copyright 2012 The Press Start 2P",0
        db      LINE_H, C_IVORY
        dw      32
        db      "Project Authors (cody@zone38.net),",0
        db      LINE_H, C_IVORY
        dw      32
        db      "SIL Open Font License 1.1",0
        db      LINE_H + 5, C_LIME
        dw      16
        db      "Fogjaw Games",0
        db      $ff

options:
        dw      img_install, t_opt_install
        dw      img_update, t_opt_update
        dw      img_remove, t_opt_remove
        dw      img_quit, t_opt_quit

; A: a row: the menu's window there, at menu_x, its label in the label colour.
menu_line:
        push    af
        ld      a,ATTR_LABEL
        ld      (cur_attr),a
        pop     af
        ld      hl,(menu_x)
        jp      win_at

print_value:                                ; HL in the text colour
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        jp      print

value_dec:                                  ; HL in decimal, in the text colour
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        jp      print_dec

; HL: a release's id ("DATE HASH"); A: a row. "release  DATE" there, "         HASH" under it.
release_lines:
        push    hl
        push    af
        call    menu_line
        ld      hl,t_release_label
        call    print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        pop     af
        pop     hl
        push    af
.date:
        ld      a,(hl)
        or      a
        jr      z,.end
        inc     hl
        cp      ' '
        jr      z,.hash
        call    putc
        jr      .date
.hash:
        pop     af
        add     a,10
        push    hl
        call    menu_line
        ld      hl,t_release_pad
        call    print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        pop     hl
        jp      print
.end:
        pop     af
        ret
