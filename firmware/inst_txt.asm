; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The text page: what INSTALL.NEX says (inst_say.asm), read from its tail into a page of its own at the start, so that
; bank 0 has room. Its texts have the addresses 0x2000 to 0x3FFF, the ROM's, where no text is ever read from
; otherwise; the routines that print give each text to txt first, which copies one of those to TXTBUF (bank 2) with
; the page mapped at 0x6000 for a moment, and leaves any other as it is. If the page cannot be read (no handle, a cut
; file, no page) txt_fail says so with what bank 0 holds itself and stops. Part of install.asm, in bank 0.

TXT_AT          equ $2000                   ; the texts' addresses
TXT_MAX         equ 255                     ; a text's characters at most (the longest is 222)

; The page read: carry if it cannot be (txt_page then 0).
txt_load:
        ld      a,(nex_handle)              ; (none given: still $FF)
        inc     a
        scf
        ret     z
        call    page_alloc
        ret     c
        ld      (txt_page),a
        call    map3
        ld      hl,own_text
        call    nex_seek
        jr      c,.bad
        ld      a,(nex_handle)
        ld      ix,$6000
        ld      bc,tl_text_len
        rst     8
        db      F_READ
        jr      c,.bad
        ld      hl,tl_text_len              ; all of it, its tag last
        or      a
        sbc     hl,bc
        jr      nz,.bad
        ld      hl,$6000 + tl_text_len - 4
        ld      de,txt_tag
        ld      b,4
.tag:   ld      a,(de)
        cp      (hl)
        jr      nz,.bad
        inc     hl
        inc     de
        djnz    .tag
        call    unmap3
        or      a
        ret
.bad:   call    unmap3
        xor     a
        ld      (txt_page),a
        scf
        ret
txt_tag:        db      "NXT1"

; HL: a text. One of the text page's: copied to TXTBUF with its 0, HL then TXTBUF; any other as it is. Keeps BC, DE,
; and what is at 0x6000.
txt:    ld      a,h
        sub     high TXT_AT
        cp      $20
        ret     nc
        push    bc
        push    de
        ld      bc,NR_SELECT                ; what is at 0x6000 now
        ld      a,NR_MMU3
        out     (c),a
        ld      b,high NR_ACCESS
        in      a,(c)
        push    af
        ld      a,(txt_page)
        out     (c),a
        ld      de,$6000 - TXT_AT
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
.end:   pop     af                          ; put back (NextREG $53 still selected)
        ld      bc,NR_ACCESS
        out     (c),a
        pop     de
        pop     bc
        ld      hl,TXTBUF
        ret

; HL: a block of the text page, DE: where to, BC: its length (not 0). Copied there, as txt copies a text.
txt_copy:
        push    de
        push    bc
        ld      bc,NR_SELECT
        ld      a,NR_MMU3
        out     (c),a
        ld      b,high NR_ACCESS
        in      a,(c)
        ld      d,a                         ; what is at 0x6000 now
        ld      a,(txt_page)
        out     (c),a
        ld      a,d
        ld      de,$6000 - TXT_AT
        add     hl,de
        pop     bc
        pop     de
        push    af
        ldir
        pop     af
        ld      bc,NR_ACCESS
        out     (c),a
        ret

; The text page could not be read: said in what bank 0 holds, nothing done, then any key restarts the Next.
txt_fail:
        call    ui_init
        ld      hl,m_no_files
        call    say_line
        call    stopped
        jp      restart
