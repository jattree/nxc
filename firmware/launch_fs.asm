; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The launcher's files and memory: NextZXOS's esxDOS calls (RST $08), names made short enough for it, and the 8K
; pages it takes, mapped one at a time at 0x6000 (MMU3). Copied from INSTALL.NEX's inst_fs.asm (map3, ide_bank, at,
; same_text, upper, copy_text), with two changes: an address goes to NextZXOS in HL and IX both, as a dot command
; gives it in HL and a program in IX (the API's notes), and every page taken is recorded, to be given back at the
; end. Part of nxc.asm's launcher (launch.asm).

; ---- pages

; Maps page A at 0x6000 (MMU3), unless it is there already. Keeps every register but F.
map3:
        push    af
        push    bc
        ld      c,a
        ld      a,(mmu3)
        cp      c
        jr      z,.same
        ld      a,c
        ld      (mmu3),a
        ld      bc,NR_SELECT
        ld      a,NR_MMU3
        out     (c),a
        ld      b,high NR_ACCESS
        ld      a,(mmu3)
        out     (c),a
.same:  pop     bc
        pop     af
        ret

; IDE_BANK through M_P3DOS: HL the reason, E a page. A: the page it gives (or the count); carry for success, as +3DOS
; answers. M_P3DOS passes the other register set on to the routine. Keeps BC, DE, HL, IX and the other set. On the
; stack in bank 2, never the 8K's (the API's notes).
ide_bank:
        push    bc
        push    de
        push    hl
        push    ix
        exx
        push    bc
        push    de
        push    hl
        exx
        ld      d,0
        call    io_safe
        exx                                 ; HL and E for IDE_BANK in the other set now
        ld      de,IDE_BANK
        ld      c,7
        rst     $08
        db      M_P3DOS
        ld      a,e
        push    af
        ld      a,$ff                       ; (0x6000 mapped again when next wanted)
        ld      (mmu3),a
        pop     af
        pop     hl
        pop     de
        pop     bc
        exx
        pop     ix
        pop     hl
        pop     de
        pop     bc
        ret

; A: a page NextZXOS gives, recorded to be given back. Carry if there is none. Keeps BC, DE, HL.
page_take:
        ld      a,(my_count)                ; (no more than the table holds)
        cp      MY_PAGES_MAX
        ccf
        ret     c
        push    hl
        ld      hl,BANK_ALLOC
        call    ide_bank
        pop     hl
        ccf
        ret     c
page_note:                                  ; A: a page to give back at the end
        push    hl
        push    bc
        ld      hl,my_count
        ld      c,(hl)
        inc     (hl)
        ld      b,0
        ld      hl,my_pages
        add     hl,bc
        ld      (hl),a
        pop     bc
        pop     hl
        or      a
        ret

; Every page taken, given back.
free_mine:
        ld      a,(my_count)
        or      a
        ret     z
        dec     a
        ld      (my_count),a
        ld      e,a
        ld      d,0
        ld      hl,my_pages
        add     hl,de
        ld      e,(hl)
        ld      hl,BANK_FREE
        call    ide_bank
        jr      free_mine

; Layer 2's ten pages, five 16K banks in a row, reserved from the highest NextZXOS will give: l2_page the first.
; Carry if there is no such run.
l2_take:
        ld      hl,BANK_TOTAL
        call    ide_bank
        jr      c,.total
        ld      a,96                        ; (not said: a 1MB Next's)
.total: sub     L2_PAGES
        and     $fe                         ; the first page of the run, even
.run:   cp      24                          ; (NextZXOS's own are below 24)
        ret     c
        ld      (l2_page),a
        ld      e,a
        ld      b,L2_PAGES
.page:  push    bc
        push    de
        ld      hl,BANK_RESERVE
        call    ide_bank
        pop     de
        pop     bc
        jr      nc,.taken
        ld      a,e
        call    page_note
        inc     e
        djnz    .page
        ld      a,(l2_page)
        rrca
        ld      (l2_bank),a
        or      a
        ret
.taken: ld      a,L2_PAGES                  ; that one is someone's: those reserved back, two lower
        sub     b
        ld      b,a
        jr      z,.none
.back:  ld      a,(my_count)
        dec     a
        ld      (my_count),a
        push    bc
        ld      hl,my_pages
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      e,(hl)
        ld      hl,BANK_FREE
        call    ide_bank
        pop     bc
        djnz    .back
.none:  ld      a,(l2_page)
        sub     2
        jr      .run

; ---- names

; HL: a name in full, from its drive. Makes that drive the default and the name's folder the current one, and leaves
; HL and IX on the name's last part: NextZXOS refuses a name over 193 characters (error 7, seen on v2.09), and a
; folder and file name together can be longer. If that cannot be done, HL and IX are the whole name, which then fails
; as it would have. A folder made current is remembered (cwd_now), as each costs NextZXOS a search. (inst_fs.asm's)
at:
        call    io_safe
        ld      (at_name),hl
        push    hl
        pop     ix
        ld      a,(hl)                      ; "X:/" first?
        call    upper
        sub     'A'
        cp      16
        ret     nc
        rlca
        rlca
        rlca
        or      1
        ld      c,a
        inc     hl
        ld      a,(hl)
        cp      ':'
        ret     nz
        inc     hl
        ld      a,(hl)
        cp      '/'
        ret     nz
        ld      a,(at_drive)                ; the default drive, unless it is already
        cp      c
        jr      z,.drive
        ld      a,c
        ld      (at_drive),a
        rst     $08
        db      M_GETSETDRV
        ld      hl,(at_name)
        push    hl
        pop     ix
        jr      nc,.drive
        ld      hl,at_drive
        ld      (hl),0                      ; preserve the operating system error
        scf
        ret
.drive: ld      hl,(at_name)
        ld      d,h
        ld      e,l
.scan:  ld      a,(hl)
        or      a
        jr      z,.ended
        inc     hl
        cp      '/'
        jr      nz,.scan
        ld      d,h                         ; DE: just after the last '/'
        ld      e,l
        jr      .scan
.ended: ld      (at_leaf),de
        ld      hl,(at_name)                ; the folder ends before the last '/', or after it if that is the top's
        inc     hl
        inc     hl
        inc     hl
        or      a
        sbc     hl,de
        jr      z,.top
        dec     de
.top:   ld      (at_end),de
        ld      a,(de)
        ld      (at_byte),a
        xor     a
        ld      (de),a
        ld      ix,(at_name)
        ld      hl,cwd_now                  ; already the current folder?
        call    same_text
        jr      z,.current
        ld      hl,(at_name)
        push    hl
        pop     ix
        ld      a,'*'
        rst     $08
        db      F_CHDIR
        push    af
        jr      c,.failed
        ld      hl,(at_name)                ; remember it
        ld      de,cwd_now
        call    copy_text
        jr      .back
.failed:
        xor     a
        ld      (cwd_now),a
.back:
        ld      hl,(at_end)
        ld      a,(at_byte)
        ld      (hl),a
        pop     af
        ld      hl,(at_name)
        jr      c,.ix
        ld      hl,(at_leaf)
.ix:    push    hl
        pop     ix
        ret
.current:
        ld      hl,(at_end)
        ld      a,(at_byte)
        ld      (hl),a
        ld      hl,(at_leaf)
        push    hl
        pop     ix
        or      a
        ret

; HL: a name in full (copied to NAMEBUF, in bank 2). Opens it for reading. A: its handle; carry if it cannot be.
open_read:
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,NAMEBUF
        call    at
        ld      a,'*'
        ld      b,MODE_READ
        rst     $08
        db      F_OPEN
        ret

; Before a call to NextZXOS: no page of Layer 2 at 0x6000, as NextZXOS may use a little of what is there for a
; while (it builds names in it, and puts it back after, but a TV shows it meanwhile): the picture's page, scratch,
; instead. Keeps all but F.
io_safe:
        push    af
        push    bc
        ld      a,(l2_page)
        ld      b,a
        ld      a,(mmu3)
        sub     b
        cp      L2_PAGES
        jr      nc,.ok
        ld      a,(pic_page)
        call    map3
.ok:    pop     bc
        pop     af
        ret

; Closes the handle at HL, if it is open, and marks it closed.
close_at:
        ld      a,(hl)
        or      a
        ret     z
        ld      (hl),0
        call    io_safe
        rst     $08
        db      F_CLOSE
        ret

; BC bytes of handle A to HL (HL and IX). BC: how many came. Carry if it failed.
read_to:
        call    io_safe
        push    hl
        pop     ix
        rst     $08
        db      F_READ
        ret

; Seeks handle A to the 32 bits at HL, from the file's start. Carry if it failed.
seek_to:
        call    io_safe
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        ld      hl,0                        ; from the start: L, or IXL
        push    hl
        pop     ix
        rst     $08
        db      F_SEEK
        ret

; The length of handle A into the 4 bytes at DE. Carry if it failed.
length_of:
        call    io_safe
        push    de
        ld      hl,STATBUF
        push    hl
        pop     ix
        rst     $08
        db      F_FSTAT
        pop     de
        ret     c
        ld      hl,STATBUF + 7
        ld      bc,4
        ldir
        ret

copy_text:                                  ; HL's text to DE and its 0; DE left on the 0, HL after it
        call    txt                         ; (one of part 10's: from its copy)
.c:     ld      a,(hl)
        ld      (de),a
        inc     hl
        or      a
        ret     z
        inc     de
        jr      .c

; Z if the texts at HL and IX are the same, without regard to case.
same_text:
        push    hl
        push    ix
.char:  ld      a,(ix)
        call    upper
        ld      c,a
        ld      a,(hl)
        call    upper
        cp      c
        jr      nz,.end
        or      a
        jr      z,.end
        inc     hl
        inc     ix
        jr      .char
.end:   pop     ix
        pop     hl
        ret

upper:
        cp      'a'
        ret     c
        cp      'z' + 1
        ret     nc
        sub     32
        ret

; ---- 32 bits

; (HL) += (DE).
add32:  ld      b,4
        or      a
.byte:  ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .byte
        ret

; (HL) -= (DE); carry when it went below zero.
sub32:  ld      b,4
        or      a
.byte:  ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .byte
        ret

; Z when the 32 bits at HL are 0.
is_zero32:
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        ret

; Z when the 4 bytes at HL and DE are the same. Keeps BC.
same4:  push    bc
        ld      b,4
.byte:  ld      a,(de)
        cp      (hl)
        jr      nz,.end
        inc     hl
        inc     de
        djnz    .byte
.end:   pop     bc
        ret

; (HL) = the 16 bits BC, 32 bits.
set32:  ld      (hl),c
        inc     hl
        ld      (hl),b
        inc     hl
        ld      (hl),0
        inc     hl
        ld      (hl),0
        ret
