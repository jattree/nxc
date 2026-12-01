; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The actions box: everything the list does, for a pad with its directions and FIRE alone (the pad's START opens it,
; or FIRE held HOLD_FRAMES), over the picture. A line each: Update now (while an update is ready), Info card, Fav
; (on or off), View (the view shown), Jump to (the marked game's first letter), Credits, Check updates (while none
; is ready), Main menu, Close; each with the key that does the same in the list, which does it here too. Up and down
; choose (round from the last to the first), left and right change a line's value (the list following behind it:
; the letter repeats while held), FIRE or ENTER does the line; C, START or BREAK close it, A (or I) opens the card.
; FIRE acts as it goes down here: one still held from the hold that opened it is no press. Part of nxc.asm's
; launcher, in bank 2 (its drawing, launch_box0.asm, in bank 0).

BX_TEXT_X       equ PIC_X + 8
BX_KEY_RIGHT    equ PIC_X + PIC_W - 8
BX_Y            equ PIC_Y + 9
BX_STEP         equ 13

BL_UPDATE       equ 0                       ; the lines
BL_INFO         equ 1
BL_FAV          equ 2
BL_VIEW         equ 3
BL_JUMP         equ 4
BL_CREDITS      equ 5
BL_CHECK        equ 6
BL_MENU         equ 7
BL_CLOSE        equ 8

; The box, until a line is done or it is closed. A: what the list does then: 0 nothing more (it is drawn again),
; ACT_INFO, ACT_CREDITS, ACT_CHECK or ACT_BACK.
box_run:
        call    pic_close
        ld      a,1
        ld      (box_on),a
        call    box_lines
        xor     a                           ; the first line: Update now while there is one
        ld      (box_at),a
        call    box_draw
        call    scan_keys                   ; (what is down already, as the list has it)
        ld      (held),a
        call    latch_start
.key:   call    key_get
        cp      ACT_LETTER                  ; (C its letter)
        jp      z,.letter
        cp      ACT_DOWN
        jp      z,.down
        cp      ACT_UP
        jp      z,.up
        ld      c,1
        cp      ACT_PGDN
        jp      z,.change
        ld      c,-1
        cp      ACT_PGUP
        jp      z,.change
        cp      ACT_PLAY
        jp      z,.do
        cp      ACT_FAV
        jp      z,.fav
        cp      ACT_ALL
        jp      z,.view
        cp      ACT_CHECK
        jp      z,.check
        cp      ACT_INFO
        jp      z,.out
        cp      ACT_CREDITS
        jp      z,.out
        cp      ACT_BACK
        jp      z,.close
        cp      ACT_MENU
        jp      z,.close
        jp      .key
.down:  ld      a,(box_at)                  ; (round from the last to the first, and back)
        inc     a
        ld      hl,box_n
        cp      (hl)
        jp      c,.mark
        xor     a
        jp      .mark
.up:    ld      a,(box_at)
        or      a
        jp      nz,.less
        ld      a,(box_n)
.less:  dec     a
.mark:  ld      hl,box_at
        ld      c,(hl)
        ld      (hl),a
        ld      a,c                         ; the line it leaves, then the one it is on
        call    box_line
        ld      a,(box_at)
        call    box_line
        jp      .key
.change:
        call    box_id
        cp      BL_FAV
        jp      z,.fav
        cp      BL_VIEW
        jp      z,.step
        cp      BL_JUMP
        jp      nz,.key
        call    box_jump
        jp      .key
.do:    call    box_id
        cp      BL_FAV
        jp      z,.fav
        ld      c,1
        cp      BL_VIEW
        jp      z,.step
        cp      BL_JUMP
        jp      z,.close
        cp      BL_CLOSE
        jp      z,.close
        ld      e,a                         ; the rest: what the list does
        ld      d,0
        ld      hl,box_acts
        add     hl,de
        ld      a,(hl)
        jp      .out
.fav:   call    view_empty
        jp      z,.key
        call    fav_key
        jp      .again
.view:  ld      c,1
.step:  call    view_step
        jp      .again
.letter:
        call    view_empty
        jp      z,.key
        ld      a,c
        call    view_letter
        call    show_cursor
        ld      a,BL_JUMP
        call    box_redraw_id
        jp      .key
.check: ld      a,(upd_updated)             ; (not again in this run, as in the list)
        or      a
        jp      nz,.key
        ld      a,ACT_CHECK
        jp      .out
.again: call    box_id                      ; the lines again (the view may have none now), the same one marked
        push    af
        call    box_lines
        pop     af
        call    box_find
        call    box_draw
        jp      .key
.close: xor     a
.out:   push    af
        xor     a
        ld      (box_on),a
        pop     af
        ret

; The list's action for a line FIRE does, by its BL_.
box_acts:       db      ACT_CHECK, ACT_INFO, 0, 0, 0, ACT_CREDITS, ACT_CHECK, ACT_BACK, 0

; box_ids, box_n: the lines there are now.
box_lines:
        ld      hl,box_ids
        ld      a,(upd_updated)
        or      a
        jr      nz,.games
        ld      a,(upd_banner_on)
        dec     a
        ld      a,BL_UPDATE
        call    z,.put
.games: call    view_empty
        jr      z,.view
        ld      a,BL_INFO
        call    .put
        ld      a,BL_FAV
        call    .put
.view:  ld      a,BL_VIEW
        call    .put
        call    view_empty
        ld      a,BL_JUMP
        call    nz,.put
        ld      a,BL_CREDITS
        call    .put
        ld      a,(upd_updated)
        or      a
        jr      nz,.menu
        ld      a,(upd_banner_on)
        dec     a
        ld      a,BL_CHECK
        call    nz,.put
.menu:  ld      a,BL_MENU
        call    .put
        ld      a,BL_CLOSE
        call    .put
        ld      de,box_ids
        or      a
        sbc     hl,de
        ld      a,l
        ld      (box_n),a
        ret
.put:   ld      (hl),a
        inc     hl
        ret

; A: the marked line's BL_.
box_id: ld      a,(box_at)
; A: line A's BL_.
box_id_of:
        ld      hl,box_ids
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,(hl)
        ret

; A: a BL_: box_at on its line if it is there, else on the line it was on, or the last.
box_find:
        ld      hl,box_ids
        ld      b,0
.look:  cp      (hl)
        jr      z,.at
        inc     hl
        inc     b
        push    af
        ld      a,(box_n)
        cp      b
        jr      z,.none
        pop     af
        jr      .look
.none:  pop     af
        ld      a,(box_n)
        dec     a
        ld      b,a                         ; the last
        ld      a,(box_at)
        cp      b
        jr      nc,.at                      ; (past it: the last)
        ld      b,a
.at:    ld      a,b
        ld      (box_at),a
        ret

; A: a BL_: its line drawn again, if it is there.
box_redraw_id:
        ld      hl,box_ids
        ld      b,0
.look:  cp      (hl)
        jr      z,.at
        inc     hl
        inc     b
        ld      c,a
        ld      a,(box_n)
        cp      b
        ld      a,c
        jr      nz,.look
        ret
.at:    ld      a,b
        jp      box_line

; C: 1 or -1. The marked game the first of the next letter there is, or of the one before (from the first game of
; its own, the letter before's); the list follows, and the line says the letter.
box_jump:
        push    bc
        call    jump_letter
        pop     bc
        dec     c
        jr      nz,.back
        inc     a                           ; the first title from the next letter on (the last if none)
        call    view_letter
        jr      .shown
.back:  ld      hl,(cursor)                 ; the first of its own letter, if the cursor is past it
        ld      (bx_cursor),hl
        call    view_letter
        ld      hl,(bx_cursor)
        ld      de,(cursor)
        or      a
        sbc     hl,de
        jr      nz,.shown
        call    jump_letter                 ; else the letters before, down to '0', until one has titles
.try:   dec     a
        cp      '0'
        jr      c,.first
        push    af
        call    view_letter
        call    jump_letter
        ld      c,a
        pop     af
        cp      c
        jr      nz,.try
        jr      .shown
.first: call    view_first
.shown: call    show_cursor
        ld      a,BL_JUMP
        jp      box_redraw_id

box_n:          db      0
box_at:         db      0
box_ids:        ds      9
bx_y:           db      0
bx_col:         dw      0                   ; the line's colours: words (C), ground (B)
bx_cursor:      dw      0
