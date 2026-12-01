; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The stub of a packed .nex (spec/NXC-FORMAT.md, "A packed .nex"). Its patch's
; BNK1 banks are not in the file whole: each one's ZX0 stream, as the patch holds
; it decrypted, lies in a bank above it, or in M0's second page. The stub lies at
; the start of M0, the header's entry bank, starting at 0xC000. It keeps what
; .nexload left, decodes each packed bank into its place, lowest first, fills the
; rest of it with zeros, and starts the build exactly as .nexload would have
; started the bare .nex: the same memory, registers (but R), interrupts, MMU and
; stack. Its entry, shadow and handoff are firmware/nxcstub.asm's.
;
; Its ZX0 decoder is dzx0_standard by Einar Saukas and Urusergi (BSD-3-Clause,
; https://github.com/einar-saukas/ZX0; see THIRD-PARTY-NOTICES).
;
; Assembled at 0: once its registers are kept it maps M0 at 0x0000-0x3FFF and
; runs there, so that slots 2 to 7 are free: a stream's bank at 0x4000-0x7FFF, the
; bank it makes at 0x8000-0xBFFF.
;
;   sjasmplus --nologo --raw=firmware/pakstub.bin firmware/pakstub.asm
;
; M0, as seen from 0x0000: the stub, its parameters, the packed banks' list (a
; count, then for each its bank, the first 8K page its stream is in, and its offset
; there, 0xFFFF for none), all before DIR_END; the last-57-bytes buffer; the stack;
; then, in the second page, streams.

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
        ld      ix,dir + 1
        ld      a,(dir)
        or      a
        jr      z,.done
        ld      b,a
.bank:  push    bc
        ld      a,(ix+0)                ; the bank, at 0x8000
        add     a,a
        ld      e,$54
        call    nr_map
        inc     a
        inc     e
        call    nr_map
        ld      a,(ix+1)                ; its stream's page and the next, at 0x4000
        ld      e,$52
        call    nr_map
        inc     a
        inc     e
        call    nr_map
        ld      l,(ix+2)
        ld      a,(ix+3)
        ld      de,$8000
        cp      $ff                     ; none: all zeros
        jr      z,.zeros
        or      $40
        ld      h,a
        call    dzx0
.zeros: ld      hl,$c000                ; the rest of the bank zeros
        or      a
        sbc     hl,de
        jr      z,.next
        ld      b,h
        ld      c,l
        ld      h,d
        ld      l,e
        ld      (hl),0
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      z,.next
        ldir
.next:  ld      bc,4
        add     ix,bc
        pop     bc
        djnz    .bank
.done:  call    shadow
        ld      a,(KEEP_SPEED)
        and     3
        ld      e,7
        call    nr_map
        jp      handoff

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
dir:
        assert  dir + 1 + 4 * 112 <= DIR_END
        assert  VARS + 7 <= REGS
        display "packed stub: ", /d, dir, " bytes"
