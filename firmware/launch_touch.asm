; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Two touches on the list: the lime bar glides from row to row, and a glint runs along the header's rule now and
; then. Part of nxc.asm's launcher (launch.asm): the glide here, in bank 2; the glint and draw_icon_split in
; launch_touch0.asm, in bank 0.
;
; The glide: the cursor itself moves at once, as ever (the panel, the picture and the keys all go by it); only the
; bar is drawn where it has got to. bar_y is the bar's top row on the screen, bar_to the cursor's row's; a frame's
; step is half the way, at least GLIDE_MIN rows, so a held key's repeat (every REPEAT_RATE frames) is kept up with.
; A move of more than GLIDE_ROWS rows, a page or a new view snaps, as the list is drawn whole then. draw_row draws
; a row with the bar wherever bar_y puts it: all of it, none, or a part (draw_icon_split).
;
; The glint: every GLINT_EVERY frames, a short highlight runs left to right along the header's lime rule (2 rows at
; RULE_Y), GLINT_STEP columns a frame, cream at its middle and a pale lime either side; the rule is put back behind
; it. It touches no other pixel, and stops while an answer comes in over Wi-Fi.
GLIDE_MIN       equ 3
GLIDE_ROWS      equ 2                       ; rows a move may glide over; more snaps
GLINT_EVERY     equ 300                     ; frames from one glint's end to the next's start (6 s)
GLINT_STEP      equ 6
GLINT_W         equ 8                       ; its columns: 2 pale, 4 cream, 2 pale
L_PALE          equ $dd                     ; #dbff55 as RGB332: 6, 7, 1

; A: a row of the list (0 to ROWS - 1). A: its bar's top row on the screen.
bar_of: ld      b,a
        add     a,a
        add     a,a
        add     a,b
        add     a,a                         ; x 10
        add     a,LIST_Y - 1
        ret

; The bar where the cursor is, at once (the list is drawn whole after).
bar_snap:
        ld      hl,(cursor)
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,l
        call    bar_of
        ld      (bar_y),a
        ld      (bar_to),a
        ret

; After a move on the same page: the bar sent to the cursor's row; a long move snaps (the two rows drawn).
bar_move:
        ld      hl,(cursor)
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,l
        call    bar_of
        ld      (bar_to),a
        ld      b,a
        ld      a,(bar_y)
        sub     b
        jr      nc,.abs
        neg
.abs:   cp      GLIDE_ROWS * ROW_H + 1
        jp      c,glide_step                ; the first step now: the move shows at once
        ld      hl,(drawn_cursor)           ; far: the old row without the bar, the new one with it
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,(bar_to)
        ld      (bar_y),a
        ld      a,l
        call    draw_row
        ld      hl,(cursor)
        ld      (drawn_cursor),hl
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,l
        jp      draw_row

; A frame's step of the glide, if there is one to make and this frame has not had it. The rows the bar leaves and
; enters drawn again.
glide_tick:
        ld      a,(frames)
        ld      hl,glide_frame
        cp      (hl)
        ret     z
        ld      (hl),a
glide_step:
        ld      a,(bar_to)
        ld      hl,bar_y
        sub     (hl)
        ret     z
        ld      c,a                         ; the way, signed
        jr      nc,.pos
        neg
.pos:   ld      b,a                         ; its length
        srl     a                           ; half of it, at least GLIDE_MIN, at most all of it
        cp      GLIDE_MIN
        jr      nc,.most
        ld      a,GLIDE_MIN
.most:  cp      b
        jr      c,.go
        ld      a,b
.go:    bit     7,c
        jr      z,.down
        neg
.down:  ld      b,(hl)                      ; B: the bar's top before, A: the step
        add     a,b
        ld      (hl),a                      ; bar_y
        cp      b                           ; the rows from the higher top to the lower one's bottom
        jr      c,.lo
        ld      a,b
.lo:    call    row_at_y
        ld      (glide_row),a
        ld      a,(bar_y)
        cp      b
        jr      nc,.hi
        ld      a,b
.hi:    add     a,ROW_H - 1
        call    row_at_y
        ld      hl,glide_row
        sub     (hl)
        inc     a
        ld      b,a                         ; rows to draw: 2, or 3
.row:   push    bc
        ld      a,(glide_row)
        cp      ROWS
        jr      nc,.next
        call    draw_row
.next:  ld      hl,glide_row
        inc     (hl)
        pop     bc
        djnz    .row
        ld      hl,(cursor)                 ; the row the bar is bound for is the one drawn
        ld      (drawn_cursor),hl
        ret

; A: a row on the screen. A: the list's row there (from the bar's top, LIST_Y - 1, ROW_H rows each).
row_at_y:
        sub     LIST_Y - 1
        ld      c,-1
.sub:   inc     c
        sub     ROW_H
        jr      nc,.sub
        ld      a,c
        ret

