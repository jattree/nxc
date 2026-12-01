; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The actions box drawn (launch_box.asm has what it does): over the picture, a line each, its keys in the footer.
; Part of nxc.asm's launcher, in bank 0.

; The box over the picture: its lines, the marked one in the list's bar; its keys in the footer.
box_draw:
        ld      hl,PIC_X
        ld      a,PIC_Y
        ld      bc,PIC_W
        ld      de,PIC_H << 8 | L_BLACK
        call    rect
        call    foot_clear
        ld      hl,t_bx_keys1
        ld      de,t_bx_keys2
        call    footer
        xor     a
.line:  ld      hl,box_n
        cp      (hl)
        ret     nc
        push    af
        call    box_line
        pop     af
        inc     a
        jr      .line

; A: a line: its words and value at the left, the key that does it at the right; in the bar if it is the marked one.
box_line:
        ld      c,a
        add     a,a                         ; its row: BX_Y + 13 x A
        add     a,a
        ld      b,a
        add     a,a
        add     a,b
        add     a,c
        add     a,BX_Y
        ld      (bx_y),a
        ld      a,(box_at)
        cp      c
        ld      hl,L_BLACK << 8 | L_IVORY   ; (ground, words)
        jr      nz,.ground
        ld      hl,L_LIME << 8 | L_BLACK
.ground:
        ld      (bx_col),hl
        ld      e,h
        push    bc
        ld      hl,PIC_X + 3
        ld      a,(bx_y)
        sub     2
        ld      bc,PIC_W - 6
        ld      d,11
        call    rect
        pop     bc
        ld      a,c
        call    box_id_of
        call    box_text                    ; SBUF, and HL the key
        push    hl
        ld      hl,SBUF
        ld      de,BX_TEXT_X
        ld      a,(bx_y)
        ld      bc,(bx_col)
        call    draw_text_at
        pop     hl
        ld      a,h
        or      l
        ret     z
        call    str_len                     ; the key, ending at BX_KEY_RIGHT: lime, or black in the bar
        sla     c
        sla     c
        sla     c
        push    hl
        ld      hl,BX_KEY_RIGHT
        ld      b,0
        or      a
        sbc     hl,bc
        ex      de,hl
        pop     hl
        ld      bc,(bx_col)
        ld      a,c
        cp      L_BLACK
        jr      z,.key
        ld      c,L_LIME
.key:   ld      a,(bx_y)
        jp      draw_text_at

; A: a BL_. SBUF: its words and value; HL: the key that does it in the list, or 0.
box_text:
        ld      c,a
        ld      b,0
        ld      hl,bx_words
        add     hl,bc
        add     hl,bc
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        ld      de,SBUF
        push    bc
        call    copy_text
        pop     bc
        ld      a,c
        cp      BL_FAV
        jr      z,.fav
        cp      BL_VIEW
        jr      z,.view
        cp      BL_JUMP
        jr      nz,.key
        push    bc                          ; Jump to: the marked game's first letter
        push    de
        call    jump_letter
        pop     de
        pop     bc
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        jr      .key
.fav:   push    bc
        push    de
        call    cur_game
        call    game_flags
        pop     de
        and     GF_FAV
        ld      hl,t_bx_on
        jr      nz,.on
        ld      hl,t_bx_off
.on:    call    copy_text
        pop     bc
        jr      .key
.view:  ld      a,(all_mode)                ; the view shown: the one before the next's
        add     a,3
        and     3
        add     a,a
        ld      l,a
        ld      h,0
        push    de
        ld      de,t_next_view
        add     hl,de
        pop     de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        push    bc
        call    copy_text
        pop     bc
.key:   ld      hl,bx_keys
        add     hl,bc
        add     hl,bc
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        ret

bx_words:       dw      t_bx_update, t_bx_info, t_bx_fav, t_bx_view, t_bx_jump, t_bx_credits, t_bx_check
                dw      t_bx_menu, t_bx_close
bx_keys:        dw      t_bk_u, t_bk_i, t_bk_f, t_bk_0, t_bk_az, t_bk_c, t_bk_u, 0, 0

; A: the marked game's first letter, in capitals.
jump_letter:
        call    cur_game
        call    game_line
        ld      a,(hl)
        jp      upper

