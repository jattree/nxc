; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The G+H menu in play: one 16K bank that tools/play_menu.py adds to a patch's
; build, with the menu's lines and the cheats' POKEs in it. It is menu.asm's menu
; again, with the cheats only, and every patch carries the same code.
;
; The way in. Three bytes of the game, at an instruction that runs every frame, are
; JP PLAY_X. PLAY_X is in the ROM copy the patch already puts in the alternate ROM,
; over the ROM's COPY routine (the ZX Printer's), which no loaded game calls. The
; bytes there map this bank at 0x0000, and the next instruction is fetched from it.
; With G and H not both down it does the instructions the JP took the place of and
; goes on in the game. The way out maps the ROM again just before a JP in the ROM copy,
; which goes back to the game. If interrupts were on, an EI comes before the NEXTREG:
; none is taken until that has been done.
;
; The game's stack is used for one PUSH, two bytes, at the hook and for nothing after it: the
; rest is on a stack of this bank's own. A game's interrupt can come while its stack, or
; a patch's, has room for no more than its own routine pushes.
;
; A patch without a ROM copy has the way in and out in 24 bytes of memory the game leaves
; alone instead (tools/play_menu.py --way): the same instructions, a JP to the first byte
; after play_page, and the way out, which this bank's own is then a JP to. That maps what the
; game had at 0, which is the ROM or, with --low, a page of its own.
;
; Nothing of the menu is kept in the game's memory. A line reads ON when the game's
; memory holds its POKEs, whoever put them there, so that a cheat chosen at the start
; is ON here too. On the way out the lines the player changed are written: a POKE's
; value, or the game's own byte.
;
;   sjasmplus --nologo --raw=firmware/nxcplay.bin --sym=... firmware/nxcplay.asm
;
; The bank: its first 8K page holds the code, the parameters and the description; the
; second keeps the screen while the menu is up, the font (from the patch's ROM copy, put
; there by the tool), the variables and the stack.

        opt     --zxnext
        define  MENU_PLAY
        org     0

PLAY_AT         equ $0eac               ; the ROM's COPY routine
PLAY_BACK       equ $0ef4               ; JP to the game in the ROM copy
PLAY_RET        equ $0efc               ; RET there, for --late only
PLAY_OFF        equ $0f0e               ; the bank's own
DESC_END        equ $2000
SCRSAVE         equ $2000               ; 6,912
FONT            equ $3b00               ; 768
VARS            equ $3e00
STACK_TOP       equ $4000
MENU_RAM        equ VARS                ; 13
G_SP            equ VARS + $10
G_AY            equ VARS + $13          ; 3
G_CLIPI         equ VARS + $16
G_CLIP          equ VARS + $17          ; 4
G_LINE          equ VARS + $1b
G_REGS          equ VARS + $20          ; g_count
G_WAS           equ VARS + $38          ; 10: each line as the menu found it
G_PAL           equ VARS + $50          ; 64

; ---------------------------------------------------------------- the parameters
        db      "NXPM"                  ; what this bank is, and its layout's version
        db      1
P_PAGE: db      0                       ; the bank's first 8K page
P_DESC: dw      desc
P_FONT: db      0                       ; 0: the font is in this bank; 1: it is read from the ROM in place
P_HOOK: dw      0                       ; where the JP is, for the tools
P_FREE: dw      0                       ; and what of the game's was changed so that G or H does nothing else
        db      0                       ; how many bytes
P_SITE: db      $ff                     ; where the build has the JP: its bank ($FF: each ROM copy, at P_HOOK)
        dw      0                       ; and the offset in it
P_LATE: dw      late_data               ; for a game that unpacks itself: below
        dw      play_late
P_OFF:  dw      0, 0                    ; the short way in and out, if that is what the build has
P_PUT:  db      0                       ; what the game's own start code puts the JP in from: the bank,
        dw      0                       ; the offset in it
        db      0                       ; and how many bytes, 0 for none

        include "menu.asm"

; ---------------------------------------------------------------- in and out
        assert  $ <= PLAY_AT
        ds      PLAY_AT - $, 0
play_x: push    af                      ; as far as the NEXTREG these bytes are the ROM copy's
        ld      a,i                     ; P/V: interrupts on; asked twice, as an interrupt during it says off
        jp      pe,.on
        ld      a,i
.on:    di
        db      $ed,$91,$50             ; NEXTREG $50,page: the next byte is this bank's
play_page: db   0
play_x_end:
        ld      (play_sp),sp
        ld      sp,play_stack
        push    af
        ld      a,$bf                   ; H
        in      a,($fe)
        and     $10
        jr      nz,play_out
        ld      a,$fd                   ; G
        in      a,($fe)
        and     $10
        jp      z,play_open
play_out:
        pop     af
        ld      sp,(play_sp)
        jp      pe,play_ei
        pop     af
play_d1: ds     8,0                     ; the instructions the JP took the place of
        jp      PLAY_BACK - 4
play_ei: pop    af
play_d2: ds     8,0
        assert  $ == PLAY_BACK - 5
        ei                              ; in force after the next instruction
        db      $ed,$91,$50,$ff         ; the ROM again: JP there
        assert  $ == PLAY_BACK
        ds      PLAY_RET - 5 - $, 0
        ei
        db      $ed,$91,$50,$ff         ; and RET, for the first JP of --late
        assert  $ == PLAY_RET
play_sp: dw     0
        ds      16,0
play_stack:                             ; the deepest is play_late's: 8

; A game without 24 bytes together has a short way in, if its hook never runs with interrupts
; on: DI, NEXTREG $50,page, JP PLAY_OFF, and the way out elsewhere: NEXTREG $50,page, JP.
        assert  $ == PLAY_OFF
        push    af
        xor     a                       ; P/V clear: interrupts off
        inc     a
        jp      play_x_end

; ---------------------------------------------------------------- the hook, put in late
; A game that unpacks itself has no place for the hook in the build. The tool then puts the
; JP at an instruction that runs after that (play_menu.py --late), and a JP to here at
; play_x_end. Each time it runs, the place of the real hook is looked at. Once its bytes are
; there the hook is put in, and the first JP and the one at play_x_end are taken out.
late_data:
late_page: db   0                       ; the hook's 8K page, its address with that page at 0xE000, how many bytes it takes
late_at: dw     0
late_n: db      0
late_way: dw    0                       ; where its JP goes
late_page1: db  0                       ; and the first JP's page and address
late_at1: dw    0
        dw      play_late.d1, play_late.d2
play_late:
        ld      (play_sp),sp
        ld      sp,play_stack
        push    af                      ; as at play_x_end: P/V is the interrupts
        push    bc
        push    de
        push    hl
        ld      bc,$243b
        in      a,(c)
        ld      (.sel),a
        ld      a,$57
        out     (c),a
        inc     b
        in      a,(c)
        ld      (.was),a
        ld      a,(late_page)
        db      $ed,$92,$57             ; NEXTREG $57,A
        ld      hl,(late_at)
        ld      de,play_d1
        ld      a,(late_n)
        ld      b,a
.c:     ld      a,(de)
        cp      (hl)
        jr      nz,.no
        inc     hl
        inc     de
        djnz    .c
        ld      hl,(late_at)
        ld      (hl),$c3
        inc     hl
        ld      de,(late_way)
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      a,(late_page1)
        db      $ed,$92,$57
        ld      de,(late_at1)
        ld      hl,.d1
        ld      bc,3
        ldir
        ld      hl,.first
        ld      de,play_x_end
        ld      bc,3
        ldir
.no:    db      $ed,$91,$57             ; NEXTREG $57: what the game had
.was:   db      0
        ld      bc,$243b
        ld      a,(.sel)
        out     (c),a
        pop     hl
        pop     de
        pop     bc
        pop     af
        ld      sp,(play_sp)
        jp      pe,.ei
        pop     af
.d1:    ds      8,0                     ; the instructions the first JP took the place of
        db      $ed,$8a
        db      0,0
        jp      PLAY_RET - 4
.ei:    pop     af
.d2:    ds      8,0
        db      $ed,$8a
        db      0,0
        jp      PLAY_RET - 5
.sel:   db      0
.first: db      $ed,$73,low play_sp     ; what is at play_x_end

; ---------------------------------------------------------------- the menu, up
play_open:
        push    bc                      ; Layer 2's memory mapping off first: it would take every write below 0x4000
        ld      bc,$123b
        in      a,(c)
        db      $ed,$71                 ; OUT (C),0
        ld      (play_l2),a
        ld      bc,$243b                ; the NextREG the game had selected (NEXTREG leaves it), and what is at 0x2000
        in      a,(c)
        ld      (play_sel),a
        ld      a,$51
        out     (c),a
        inc     b
        in      a,(c)
        ld      (play_slot1),a
        pop     bc
        db      $ed,$91,$51             ; the second page
play_page1: db  1
        ld      (G_SP),sp
        ld      sp,STACK_TOP
        push    bc
        push    de
        push    hl
        push    ix
        push    iy
        exx
        push    bc
        push    de
        push    hl
        exx
        ex      af,af'
        push    af
        ex      af,af'
        ld      hl,g_regs
        ld      de,G_REGS
        ld      b,g_count
.s:     ld      a,(hl)
        call    nr_get
        ld      (de),a
        inc     hl
        inc     de
        djnz    .s
        ld      a,$06                   ; no NMI button: its memory would cover this bank's stack
        call    nr_get
        and     $e7
        ld      e,a
        ld      a,$06
        call    nr_put
        ld      a,$07                   ; 28 MHz while the menu is up
        ld      e,3
        call    nr_put
        ld      hl,G_AY                 ; the sound chip's three volumes
        ld      e,8
.ay:    ld      bc,$fffd
        out     (c),e
        in      a,(c)
        ld      (hl),a
        ld      b,$bf
        xor     a
        out     (c),a
        inc     hl
        inc     e
        ld      a,e
        cp      11
        jr      nz,.ay
        call    lines_state
        ld      a,10                    ; bank 5's screen, kept
        ld      e,$52
        call    nr_page
        ld      a,11
        ld      e,$53
        call    nr_page
        ld      hl,$4000
        ld      de,SCRSAVE
        ld      bc,6912
        ldir
        ld      hl,g_off                ; the ULA off while it is drawn, then layers, sprites, scrolls and the Copper
.o:     ld      a,(hl)
        or      a
        jr      z,.od
        inc     hl
        ld      e,(hl)
        inc     hl
        call    nr_put
        jr      .o
.od:    call    clip_open
        call    pal_open
        ld      a,(P_FONT)
        or      a
        jr      z,.fd
        ld      a,$8c                   ; the 48K ROM, whichever the game has: the others hold no font
        call    nr_get
        ld      (play_rom),a
        ld      a,$8c
        ld      e,$30
        call    nr_put
        db      $ed,$91,$51,$ff         ; the ROM's own font, by way of the screen's memory, which is kept: no stack till then
        ld      hl,$3d00
        ld      de,$4000
        ld      bc,768
        ldir
        ld      a,(play_page1)
        db      $ed,$92,$51             ; NEXTREG $51,A
        ld      a,(play_rom)
        ld      e,a
        ld      a,$8c
        call    nr_put
        ld      hl,$4000
        ld      de,FONT
        ld      bc,768
        ldir
.fd:    ld      hl,(P_DESC)
        ld      de,FONT
        call    menu_run_shown
        push    af                      ; carry: BREAK, nothing is changed
        ld      a,$68
        ld      e,$80
        call    nr_put
        ld      a,10
        ld      e,$52
        call    nr_page
        ld      hl,SCRSAVE
        ld      de,$4000
        ld      bc,6912
        ldir
        pop     af
        call    nc,lines_write          ; after the screen, as a POKE may be in it
        call    pal_shut
        call    clip_shut
        ld      hl,G_AY
        ld      e,8
.ay2:   ld      bc,$fffd
        out     (c),e
        ld      b,$bf
        ld      a,(hl)
        out     (c),a
        inc     hl
        inc     e
        ld      a,e
        cp      11
        jr      nz,.ay2
        ld      hl,g_regs
        ld      de,G_REGS
        ld      b,g_count
.r:     ld      a,(de)
        push    de
        ld      e,a
        ld      a,(hl)
        call    nr_put
        pop     de
        inc     hl
        inc     de
        djnz    .r
        ld      bc,$243b
        ld      a,(play_sel)
        out     (c),a
        ld      bc,$123b
        ld      a,(play_l2)
        out     (c),a
        ex      af,af'
        pop     af
        ex      af,af'
        exx
        pop     hl
        pop     de
        pop     bc
        exx
        pop     iy
        pop     ix
        pop     hl
        pop     de
        pop     bc
        ld      sp,(G_SP)
        db      $ed,$91,$51             ; what the game had at 0x2000
play_slot1: db  $ff
        jp      play_out
play_sel: db    0
play_l2: db     0
play_rom: db    0

; The menu, the ULA on again only when it is drawn: menu_run draws and then waits.
menu_run_shown:
        push    hl
        push    de
        ld      a,$68
        ld      e,0
        call    nr_put
        pop     de
        pop     hl
        jp      menu_run

; A = NextREG A. Keeps BC, DE, HL.
nr_get: push    bc
        ld      bc,$243b
        out     (c),a
        inc     b
        in      a,(c)
        pop     bc
        ret
; NextREG A = E. Keeps BC, DE, HL.
nr_put: push    bc
        ld      bc,$243b
        out     (c),a
        inc     b
        out     (c),e
        pop     bc
        ret
; NextREG E = A, an MMU's page. Keeps BC, DE, HL.
nr_page:
        push    bc
        ld      bc,$243b
        out     (c),e
        inc     b
        out     (c),a
        pop     bc
        ret

; Kept and put back. $07 reads back the speed asked for in its low bits; $68 is last, the ULA as it was.
g_regs: db      $06,$14,$62,$15,$6b,$69,$43,$40,$26,$27,$52,$53,$54,$55,$56,$57,$07,$68
g_count equ     $ - g_regs
        assert  G_REGS + g_count <= G_WAS
g_off:  db      $68,$80, $14,$e3, $62,0, $15,0, $6b,0, $69,0, $26,0, $27,0, 0

clip_open:
        ld      a,$1c
        call    nr_get
        swapnib
        and     3
        ld      (G_CLIPI),a
        ld      a,$1c
        ld      e,4
        call    nr_put
        ld      hl,G_CLIP
        ld      b,4
.c:     ld      a,$1a
        call    nr_get
        ld      (hl),a
        ld      e,a
        ld      a,$1a
        call    nr_put
        inc     hl
        djnz    .c
        ld      hl,.all
        jr      clip_put
.all:   db      0,255,0,191
clip_shut:
        ld      hl,G_CLIP
        call    clip_put
        ld      a,(G_CLIPI)
        or      a
        ret     z
        ld      hl,G_CLIP
        ld      b,a
        jr      clip_put.n
clip_put:
        ld      b,4
.n:     ld      e,(hl)
        ld      a,$1a
        call    nr_put
        inc     hl
        djnz    .n
        ret

; The second ULA palette's first 32 entries kept, and the Spectrum's colours there while the menu is up.
pal_open:
        ld      a,$43
        ld      e,$c2
        call    nr_put
        ld      hl,G_PAL
        ld      d,0
.g:     ld      a,$40
        ld      e,d
        call    nr_put
        ld      a,$41
        call    nr_get
        ld      (hl),a
        inc     hl
        ld      a,$44
        call    nr_get
        ld      (hl),a
        inc     hl
        inc     d
        bit     5,d
        jr      z,.g
        ld      d,0
.p:     ld      a,$40
        ld      e,d
        call    nr_put
        ld      a,d
        and     15
        ld      hl,pal_std
        add     hl,a
        ld      e,(hl)
        ld      a,$41
        call    nr_put
        inc     d
        bit     5,d
        jr      z,.p
        ret
pal_shut:
        ld      hl,G_PAL
        ld      d,0
.p:     ld      a,$40
        ld      e,d
        call    nr_put
        ld      a,$44
        ld      e,(hl)
        inc     hl
        call    nr_put
        ld      a,$44
        ld      e,(hl)
        inc     hl
        call    nr_put
        inc     d
        bit     5,d
        jr      z,.p
        ret
pal_std: db     $00,$02,$a0,$a2,$14,$16,$b4,$b6, $00,$03,$e0,$e7,$1c,$1f,$fc,$ff

; ---------------------------------------------------------------- the cheats

; Each line's state from the game's memory: ON when every POKE's value is there.
lines_state:
        ld      hl,(P_DESC)
        ld      (MV_DESC),hl
        xor     a
.l:     ld      (G_LINE),a
        ld      c,a
        call    md_count
        cp      c
        ret     z
        call    line_data               ; DE: its data; HL: its state
        push    hl
        ld      a,(de)
        ld      b,a
        inc     de
        ld      c,1
.p:     call    poke_at
        cp      (hl)
        jr      z,.y
        ld      c,0
.y:     inc     de                      ; past the game's own byte
        djnz    .p
        pop     hl
        ld      (hl),c
        ld      a,(G_LINE)
        ld      hl,G_WAS
        add     hl,a
        ld      (hl),c
        inc     a
        jr      .l

; The lines the player changed: first those now off get the game's own bytes back, then
; every line that is on is written, so that one going off never undoes another. A line is
; written only where every byte is the game's own or the POKE's already: a game can have
; other code or data there at that moment.
lines_write:
        ld      c,0
        call    .pass
        ld      c,1
.pass:  xor     a
.l:     ld      (G_LINE),a
        push    bc
        ld      c,a
        call    md_count
        cp      c
        pop     bc
        ret     z
        push    bc
        call    line_data
        pop     bc
        ld      a,(hl)
        cp      c
        jr      nz,.n
        or      a
        jr      nz,.do
        ld      hl,G_WAS                ; off now: only if the menu found it on
        ld      a,(G_LINE)
        add     hl,a
        ld      a,(hl)
        or      a
        jr      z,.n
.do:    push    de
        bit     0,c
        jr      z,.w
        ld      a,(de)
        ld      b,a
        inc     de
.f:     call    poke_at
        cp      (hl)
        jr      z,.g
        ld      a,(de)
        cp      (hl)
        jr      nz,.no                  ; neither the value nor the game's own byte: something else is there now
.g:     inc     de
        djnz    .f
.w:     pop     de
        ld      a,(de)
        ld      b,a
        inc     de
.p:     call    poke_at                 ; A: the value; DE: at the game's own byte
        bit     0,c
        jr      nz,.v
        ld      a,(de)
.v:     ld      (hl),a
        inc     de
        djnz    .p
        jr      .n
.no:    pop     de
.n:     ld      a,(G_LINE)
        inc     a
        jr      .l

; Line G_LINE: HL at its state, DE at its data (a count, then each POKE: page, offset in it, value, the game's byte).
line_data:
        call    md_count
        call    md_line                 ; past the last line: the lines' addresses, 3 bytes each
        ld      a,(G_LINE)
        ld      e,a
        add     a,a
        add     a,e
        add     hl,a
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        push    de
        ld      a,(G_LINE)
        call    md_line
        inc     hl
        pop     de
        ret

; The POKE at DE: HL its address, its page mapped at 0xE000; A its value; DE past it. Keeps BC.
poke_at:
        ld      a,(de)
        inc     de
        push    de
        ld      e,$57
        call    nr_page
        pop     de
        ld      a,(de)
        ld      l,a
        inc     de
        ld      a,(de)
        or      $e0
        ld      h,a
        inc     de
        ld      a,(de)
        inc     de
        ret

desc:
        display "play: ", /d, desc, " bytes, menu.asm ends before ", /h, PLAY_AT
        assert  desc <= DESC_END - 1024
