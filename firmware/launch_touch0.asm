; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The glint along the header's rule, and draw_icon_split for a row the gliding bar covers a part of (launch_touch.asm
; says what both are). Part of nxc.asm's launcher (launch.asm), in bank 0.

; ---- the glint

glint_reset:
        xor     a
        ld      (glint_x),a
        ld      (glint_x + 1),a
        ld      hl,(frames)
        ld      de,GLINT_EVERY
        add     hl,de
        ld      (glint_at),hl
        ret

glint_tick:
        ld      a,(upd_rx)                  ; an answer coming in over Wi-Fi: nothing else meanwhile
        ld      hl,wipe_on                  ; nor while a wipe sweeps, which has a frame's time to itself: one
        or      (hl)                        ; running put away
        jr      z,.free
        ld      hl,(glint_x)
        ld      a,h
        or      l
        ret     z
        ld      c,L_LIME
        call    glint_draw
        jp      glint_reset
.free:
        ld      a,(frames)
        ld      hl,glint_frame
        cp      (hl)
        ret     z
        ld      (hl),a
        ld      hl,(glint_x)
        ld      a,h
        or      l
        jr      nz,.run
        ld      hl,(frames)                 ; not running: due?
        ld      de,(glint_at)
        or      a
        sbc     hl,de
        ret     m
        ld      hl,RULE_X
.run:   push    hl
        ld      c,L_LIME                    ; the rule put back where it was
        call    glint_draw
        pop     hl
        ld      de,GLINT_STEP
        add     hl,de
        ld      (glint_x),hl
        ld      de,RULE_X + RULE_W - GLINT_W
        or      a
        sbc     hl,de
        jp      nc,glint_reset              ; at the end: the rule as it was, the next in GLINT_EVERY frames
        ld      hl,(glint_x)
        ld      c,0                         ; the glint, at its new place
; HL: the glint's left column. C: L_LIME to put the rule back, else 0 for the glint's own colours.
glint_draw:
        ld      de,glint_colours
        ld      b,GLINT_W
.col:   push    bc
        push    de
        push    hl
        ld      a,c
        or      a
        jr      nz,.put
        ld      a,(de)
.put:   push    af
        call    col_map
        ld      l,RULE_Y
        pop     af
        ld      (hl),a
        inc     l
        ld      (hl),a
        pop     hl
        inc     hl
        pop     de
        inc     de
        pop     bc
        djnz    .col
        ret

glint_colours:  db      L_PALE, L_PALE, L_IVORY, L_IVORY, L_IVORY, L_IVORY, L_PALE, L_PALE

; ---- a glyph or an icon across the bar's edge

; DE: 8 bytes, a column each, bit 0 the top row, at (gx), (gy): black on lime on the screen's rows split_top to
; split_end - 1, (gfg) on black on the others. draw_icon comes here while gsplit is set (draw_row, a row the gliding
; bar covers a part of).
draw_icon_split:
        ld      hl,(gx)
        ld      b,8
.col:   push    bc
        push    hl
        call    col_map
        ld      a,(gy)
        ld      l,a
        ld      a,(de)
        inc     de
        push    de
        ld      c,a
        ld      a,(split_top)
        ld      e,a
        ld      a,(split_end)
        ld      b,a
        ld      d,8
.pixel: ld      a,l
        cp      e
        jr      c,.out
        cp      b
        jr      nc,.out
        srl     c
        ld      a,L_LIME
        jr      nc,.put
        ld      a,L_BLACK
        jr      .put
.out:   srl     c
        ld      a,L_BLACK
        jr      nc,.put
        ld      a,(gfg)
.put:   ld      (hl),a
        inc     l
        dec     d
        jr      nz,.pixel
        pop     de
        pop     hl
        inc     hl
        pop     bc
        djnz    .col
        ret
