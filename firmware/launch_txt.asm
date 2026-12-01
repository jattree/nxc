; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; What the launcher says is in part 11 (launch_say.asm), at addresses below 0x2000, where no text is ever read from
; otherwise. The routines that draw or copy a text (draw_text_at, draw_marked, str_len, copy_text) give
; it to txt first: one of those is copied to TXTBUF with the part mapped at 0x4000 for a moment, the part read in
; first if it is not; if it cannot be the launcher ends with the stub's own message, as no text can be drawn:
; msg_cut (a cut NXC, or its part 11's tag not there), or msg_ram. Part of nxc.asm's launcher, in bank 0.

TXT_MAX         equ 63                      ; a text's characters at most (the longest, t_needs_line, is 59)

; HL: a text. One of part 11's: copied to TXTBUF with its 0, HL then TXTBUF; any other as it is. Keeps BC, DE, and
; what is at 0x4000.
txt:    ld      a,h
        cp      high $2000
        ret     nc
        push    bc
        push    de
        call    txt_map
        push    af
        ld      de,$4000
        add     hl,de
        ld      de,TXTBUF
        ld      b,TXT_MAX
.c:     ld      a,(hl)
        ld      (de),a
        or      a
        jr      z,.end
        inc     hl
        inc     de
        djnz    .c
        xor     a
        ld      (de),a
.end:   pop     af
        call    map2
        pop     de
        pop     bc
        ld      hl,TXTBUF
        ret

; HL: texts one after another in part 11, B: how many to pass (not 0). HL: the next one, as a text's address.
txt_nth:
        push    de
        call    txt_map
        push    af
        ld      de,$4000
        add     hl,de
.skip:  ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.skip
        djnz    .skip
        ld      de,-$4000
        add     hl,de
        pop     af
        call    map2
        pop     de
        ret

; Part 11 mapped at 0x4000, read in first if it is not. A: the page that was there. Keeps BC, HL.
txt_map:
        ld      a,(upd_pages + P_TXT)
        or      a
        jr      nz,.in
        push    bc
        push    hl
        ld      hl,txt_parts
        or      a
        call    upd_load
        pop     hl
        pop     bc
        jr      nc,txt_map
        ld      hl,msg_ram                  ; (no text can be drawn: the stub's own words)
        cp      E_NO_RAM
        jp      z,launch_fail
        ld      hl,msg_cut
        jp      launch_fail
.in:    push    bc
        ld      b,a
        ld      a,(mmu2)
        ld      c,a
        ld      a,b
        call    map2
        ld      a,c
        pop     bc
        ret

txt_parts:      db      P_TXT, 0
TXTBUF:         ds      TXT_MAX + 1
