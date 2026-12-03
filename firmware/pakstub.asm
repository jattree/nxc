; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The stub of a packed .nex (spec/NXC-FORMAT.md, "A packed .nex"). Its patch's
; BNK1 banks are not in the file whole: each one's ZX0 stream, as the patch holds
; it decrypted, lies in a bank above it, or in M0's second page, followed by the
; stream of a chosen set's chunk for that bank when it has one. A bank a chosen
; SET3 adds has only its chunk's stream, which may lie in the bank itself. The
; stub lies at the start of M0, the header's entry bank, starting at 0xC000. It
; keeps what .nexload left, and for each packed bank, lowest first, decodes its
; chunk, if any, into three pages the build does not list, then its own stream
; into its place, fills the rest of it with zeros and writes the chunk's bytes
; where its bitmap says (the chunk first, since 26.12.04, so that a bank may hold
; its own chunk's stream; a bank with no stream of its own gets the chunk's bytes
; and the zeros between them in one pass, chunkz); then it starts the
; build exactly as .nexload would have started the bare .nex: the same memory,
; registers (but R), interrupts, MMU and stack. Its entry, shadow and handoff are
; firmware/nxcstub.asm's.
;
; Its ZX0 decoder is dzx0_standard by Einar Saukas and Urusergi (BSD-3-Clause,
; https://github.com/einar-saukas/ZX0; see THIRD-PARTY-NOTICES).
;
; Assembled at 0: once its registers are kept it maps M0 at 0x0000-0x3FFF and
; runs there, from its first page alone, so that slots 1 to 7 are free while it
; decodes: a stream's page and the next at 0x2000-0x5FFF, the bank it makes at
; 0x6000-0x9FFF, and the three pages for a chunk at 0xA000-0xFFFF.
;
;   sjasmplus --nologo --raw=firmware/pakstub.bin firmware/pakstub.asm
;
; M0, as seen from 0x0000: the stub, its parameters, the packed banks' list (a
; count, then for each its bank, the first 8K page its stream is in, its offset
; there, 0xFFFF for none, and its chunk's stream's offset there, 0xFFFF for none),
; all before DIR_END; the last-57-bytes buffer; the stack; then, in the second
; page, streams.

        opt     --zxnext
        org     0

DIR_END         equ $1d00
BLOCK           equ $1d00               ; the last 57 bytes, built here
STACK_TOP       equ $1e00
REGS            equ STACK_TOP - 20      ; IY IX HL' DE' BC' AF' HL DE BC AF, as pushed
SHADOW          equ 16                  ; .nexload's bytes below the stack, when it is in the entry bank
VARS            equ STACK_TOP - 64
KEEP_SP         equ VARS
KEEP_IFF        equ VARS + 2
KEEP_SPEED      equ VARS + 6                ; NextREG 7 as .nexload left it
BLOCK_LEN       equ 57
C               equ $c000               ; where M0 is at entry
STREAM_AT       equ $2000               ; while it decodes: a stream's two pages,
BANK_AT         equ $6000               ; the bank it makes,
CHUNK_AT        equ $a000               ; and a chunk's three pages

; ---------------------------------------------------------------- entry, at 0xC000
entry:  ld      (KEEP_SP + C),sp
        ld      sp,STACK_TOP + C
        push    af
        ld      a,i                     ; P/V: IFF2
        di
        ld      a,0
        jp      po,.off + C             ; this part runs at 0xC000
        inc     a
.off:   ld      (KEEP_IFF + C),a
        push    bc
        push    de
        push    hl
        ex      af,af'
        push    af
        ex      af,af'
        exx
        push    bc
        push    de
        push    hl
        exx
        push    ix
        push    iy
        ld      bc,$243b                ; 28 MHz while it decodes; the speed back before the handoff
        ld      a,7
        out     (c),a
        inc     b
        in      a,(c)
        ld      (KEEP_SPEED + C),a
        ld      a,3
        out     (c),a
        ld      a,(P_PAGE + C)          ; M0 at 0x0000 and 0x2000
        ld      e,$50
        call    nr_map + C
        inc     a
        inc     e
        call    nr_map + C
        jp      main

; NextREG E = A, through the ports. Keeps everything.
nr_map: push    bc
        ld      bc,$243b
        out     (c),e
        inc     b
        out     (c),a
        pop     bc
        ret

main:   ld      hl,-C
        add     hl,sp
        ld      sp,hl
        ld      hl,P_SCRATCH            ; the chunk's three pages at 0xA000
        ld      e,$55
.scr:   ld      a,(hl)
        call    nr_map
        inc     hl
        inc     e
        bit     3,e
        jr      z,.scr
        ld      ix,dir + 1
        ld      a,(dir)
        or      a
        jr      z,.done
        ld      b,a
.bank:  push    bc
        ld      a,(ix+0)                ; the bank, at 0x6000
        add     a,a
        ld      e,$53
        call    nr_map
        inc     a
        inc     e
        call    nr_map
        ld      a,(ix+1)                ; its stream's page and the next, at 0x2000
        ld      e,$51
        call    nr_map
        inc     a
        inc     e
        call    nr_map
        ld      l,(ix+4)                ; its chunk first, if any, to the three pages
        ld      a,(ix+5)
        ld      de,CHUNK_AT
        call    .dzx0
        ld      l,(ix+2)                ; then its stream
        ld      a,(ix+3)
        ld      de,BANK_AT
        cp      $ff
        jr      nz,.own
        ld      a,(ix+5)                ; none, but a chunk: its bytes over zeros, the zeros
        inc     a                       ; written as it goes
        jr      z,.zeros
        call    chunkz
        jr      .next
.own:   call    .dzx0
.zeros: ld      hl,BANK_AT + $4000      ; the rest of the bank zeros
        or      a
        sbc     hl,de
        jr      z,.chunk
        ld      b,h
        ld      c,l
        ld      h,d
        ld      l,e
        ld      (hl),0
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      z,.chunk
        ldir
.chunk: ld      a,(ix+5)                ; its chunk's bytes, if any
        inc     a
        call    nz,chunk
.next:  ld      bc,6
        add     ix,bc
        pop     bc
        djnz    .bank
.done:  ld      a,(P_PAGE)              ; M0's second page at 0x2000 again
        inc     a
        ld      e,$51
        call    nr_map
        call    shadow
        ld      a,(KEEP_SPEED)
        and     3
        ld      e,7
        call    nr_map
        jp      handoff

; The stream at L, A - high STREAM_AT, decoded to DE; none for A = 0xFF.
.dzx0:  cp      $ff
        ret     z
        add     a,high STREAM_AT
        ld      h,a
        jp      dzx0

; A chunk, decoded in the three pages: a bitmap of 2,048 bytes, a bit for each byte of the bank,
; the top bit of the first being its first byte; then, for each bit set, in order, the byte to write
; there.
chunk:  push    ix
        ld      ix,CHUNK_AT             ; IX: the bitmap
        ld      hl,CHUNK_AT + 2048      ; HL: its bytes
        ld      de,BANK_AT              ; DE: the bank
.byte:  ld      a,(ix+0)
        inc     ix
        or      a
        jr      z,.none
        inc     a                       ; all eight set: copied at once
        jr      z,.all
        dec     a
        scf                             ; a bit to mark the end of the eight
        rla
.bit:   jr      nc,.skip
        ldi
        add     a,a
        jr      nz,.bit
        jr      .more
.skip:  inc     de
        add     a,a
        jr      nz,.bit
        jr      .more
.none:  ex      de,hl
        ld      bc,8
        add     hl,bc
        ex      de,hl
        jr      .more
.all:   ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
.more:  ld      a,d
        cp      high (BANK_AT + $4000)
        jr      nz,.byte
        pop     ix
        ret

; The same over a bank of zeros not yet written: each byte the bitmap leaves clear written 0 too.
chunkz: push    ix
        ld      ix,CHUNK_AT
        ld      hl,CHUNK_AT + 2048
        ld      de,BANK_AT
.byte:  ld      a,(ix+0)
        inc     ix
        or      a
        jr      z,.none
        inc     a
        jr      z,.all
        dec     a
        scf
        rla
.bit:   jr      nc,.zero
        ldi
        add     a,a
        jr      nz,.bit
        jr      .more
.zero:  ex      de,hl
        ld      (hl),0
        inc     hl
        ex      de,hl
        add     a,a
        jr      nz,.bit
        jr      .more
.none:  ex      de,hl                   ; (A 0)
        rept    8
        ld      (hl),a
        inc     hl
        endr
        ex      de,hl
        jr      .more
.all:   ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
.more:  ld      a,d
        cp      high (BANK_AT + $4000)
        jr      nz,.byte
        pop     ix
        ret

; dzx0_standard (ZX0 v2), Einar Saukas and Urusergi: HL the stream, DE where it goes.
dzx0:   ld      bc,$ffff
        push    bc
        inc     bc
        ld      a,$80
.literals:
        call    .elias
        ldir
        add     a,a
        jr      c,.new_offset
        call    .elias
.copy:  ex      (sp),hl
        push    hl
        add     hl,de
        ldir
        pop     hl
        ex      (sp),hl
        add     a,a
        jr      nc,.literals
.new_offset:
        pop     bc
        ld      c,$fe
        call    .elias_loop
        inc     c
        ret     z
        ld      b,c
        ld      c,(hl)
        inc     hl
        rr      b
        rr      c
        push    bc
        ld      bc,1
        call    nc,.elias_backtrack
        inc     bc
        jr      .copy
.elias: inc     c
.elias_loop:
        add     a,a
        jr      nz,.elias_skip
        ld      a,(hl)
        inc     hl
        rla
.elias_skip:
        ret     c
.elias_backtrack:
        add     a,a
        rl      c
        rl      b
        jr      .elias_loop

; With the build's stack in the entry bank, what .nexload wrote just below it
; went into M0, which the writer filled there with the entry bank's own bytes:
; they go to the entry bank, so it holds what .nexload would have left.
shadow: ld      a,(P_SHADOW)
        or      a
        ret     z
        ld      a,(P_ENTRY)
        rrca
        call    map_bank
        ld      hl,(KEEP_SP)
        ld      de,-SHADOW
        add     hl,de
        ex      de,hl                   ; DE: in the entry bank, at 0xC000
        ld      hl,-C
        add     hl,de                   ; HL: the same in M0, at 0x0000
        ld      bc,SHADOW
        ldir
        ret

; Bank A at 0xC000.
map_bank:
        push    de
        add     a,a
        ld      e,$56
        call    nr_map
        inc     a
        inc     e
        call    nr_map
        pop     de
        ret

; ---------------------------------------------------------------- the handoff

; The last 57 bytes go in M0's second page, mapped at the slot or two holding
; the 57 bytes before P; every other slot is put back as .nexload leaves it, and
; the stub jumps there. Its last instruction gives back P's own slot.
handoff:
        ld      hl,REGS
        ld      de,BLOCK
        ld      bc,20
        ldir
        ld      hl,blk_code
        ld      bc,BLOCK_LEN - 20
        ldir
        ld      hl,(P_PC)               ; start = P - 57
        ld      de,-BLOCK_LEN
        add     hl,de
        ld      (BLOCK + 21),hl         ; LD SP,start
        ld      de,(KEEP_SP)
        ld      (BLOCK + 38),de         ; LD SP,as .nexload left it
        ld      a,h                     ; lo, the slot of start; hi, of P - 1
        rlca
        rlca
        rlca
        and     7
        ld      d,a
        ld      hl,(P_PC)
        dec     hl
        ld      a,h
        rlca
        rlca
        rlca
        and     7
        ld      e,a
        ld      (VARS + 4),de
        cp      d
        jr      z,.one
        ld      a,d                     ; two slots: lo first, then hi last
        add     a,$50
        ld      (BLOCK + 50),a
        ld      a,d
        call    game_page
        ld      (BLOCK + 51),a
        jr      .last
.one:   xor     a                       ; one: four NOPs where lo's would be
        ld      hl,BLOCK + 48
        ld      (hl),a
        inc     hl
        ld      (hl),a
        inc     hl
        ld      (hl),a
        inc     hl
        ld      (hl),a
.last:  ld      a,e
        add     a,$50
        ld      (BLOCK + 55),a
        ld      a,e
        call    game_page
        ld      (BLOCK + 56),a
        ld      a,(KEEP_IFF)
        or      a
        jr      z,.di
        ld      a,$fb                   ; EI
        ld      (BLOCK + 52),a
.di:    ld      de,(VARS + 4)           ; M0's second page at lo and hi
        ld      a,(P_PAGE)
        inc     a
        push    de
        ld      e,d
        ld      d,a
        ld      a,e
        add     a,$50
        ld      e,a
        ld      a,d
        call    nr_map
        pop     de
        push    de
        ld      a,e
        add     a,$50
        ld      e,a
        ld      a,(P_PAGE)
        inc     a
        call    nr_map
        ld      hl,(P_PC)               ; the 57 bytes to their place
        ld      de,-BLOCK_LEN
        add     hl,de
        ex      de,hl
        ld      hl,BLOCK
        ld      bc,BLOCK_LEN
        ldir
        pop     de                      ; every slot from 2 to 7 but lo and hi
        ld      b,2
.s:     ld      a,b
        cp      d
        jr      z,.ns
        cp      e
        jr      z,.ns
        push    bc
        push    de
        call    game_page
        ld      e,b
        push    af
        ld      a,e
        add     a,$50
        ld      e,a
        pop     af
        call    nr_map
        pop     de
        pop     bc
.ns:    inc     b
        ld      a,b
        cp      8
        jr      nz,.s
        ld      hl,(P_PC)
        ld      de,-BLOCK_LEN + 20
        add     hl,de
        jp      (hl)

; A: the page slot A has when the build starts. Keeps BC, DE, HL.
game_page:
        cp      2
        jr      nc,.ram
        ld      a,$ff
        ret
.ram:   push    hl
        ld      hl,slot_pages - 2
        add     a,l
        ld      l,a
        jr      nc,.nc
        inc     h
.nc:    ld      a,(hl)
        cp      $ee                     ; the entry bank's pages
        jr      c,.got
        sub     $ee
        ld      l,a
        ld      a,(P_ENTRY)
        add     a,l
.got:   pop     hl
        ret

slot_pages:     db 10, 11, 4, 5, $ee, $ef

; The last 57 bytes after the registers: they run at P - 37.
blk_code:
        ld      sp,0                    ; start, the registers
        pop     iy
        pop     ix
        pop     hl
        pop     de
        pop     bc
        pop     af
        exx
        ex      af,af'
        pop     hl
        pop     de
        pop     bc
        pop     af
        ld      sp,0                    ; as .nexload left it
        nextreg $50,$ff
        nextreg $51,$ff
        nextreg $50,0                   ; lo's slot, or four NOPs
        nop                             ; EI if interrupts were on
        nextreg $50,0                   ; P's slot, ending at P
blk_end:
        assert  blk_end - blk_code == BLOCK_LEN - 20

; The parameters, filled in by the writer, then the list.
params:
P_PAGE: db      0                       ; M0's first 8K page
P_PC:   dw      0                       ; the build's start address
P_SP:   dw      0                       ; and stack pointer
P_ENTRY: db     0                       ; its entry bank's first 8K page
P_SHADOW: db    0                       ; 1: the build's stack is in its entry bank
P_SCRATCH: db   0, 0, 0                 ; the pages a chunk is decoded to, which the build does not list
dir:
        assert  dir + 1 + 6 * 112 <= DIR_END
        assert  VARS + 7 <= REGS
        display "packed stub: ", /d, dir, " bytes"
