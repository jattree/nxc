; The plain .nex's start-up stub: the clash fix off for a tape target whose TAP1 makes banks
; above 7. spec/NXC-FORMAT.md, "Clash fix off", says what it does. It is the same for every
; game: what differs is the start state's .z80 header, which a writer puts at STUB_HEAD in the
; stub's bank, after these bytes. Nothing of a game is in it.
;
; The .nex loader runs it at 0xC000 with its bank there and banks 5 and 2 at 0x4000 and 0x8000.
; It sets the Next up as the original machine, then builds a tail in the start state's memory,
; at 0x5B00 if the TAIL_LEN bytes there are all zero, else TAIL_LEN + 16 bytes below the start's
; SP. The tail pages the ROM and the start's bank in at 0xC000, which takes this bank away, sets
; the machine's timing, restores every register, and jumps to the start's PC. Its bytes stay in
; memory once the game runs, which a writer allows for (see the spec).
;
; Assemble: sjasmplus --nologo --raw=plain_stub.bin plain_stub.asm. tools/nxc.py holds the same
; bytes as PLAIN_STUB, and tests/test_nxc_tape.py checks they are equal.

        opt     --zxnext
        device  NOSLOT64K
        org     $C000

STUB_HEAD       equ $C000 + $0200          ; the start state's 55-byte .z80 version 2 header
STUB_SP         equ $DFFE
HD              equ STUB_HEAD

stub:   di
        ld      sp,STUB_SP
        nextreg 7,0                         ; 3.5MHz
        ld      a,$0A                       ; DivMMC automap off: NextReg $0A bit 4 from core
        call    nr_get                      ; 3.01.10, which NextZXOS leaves on,
        and     $EF
        nextreg $0A,a
        ld      a,6                         ; and $06 bit 4, its place before; its memory out
        call    nr_get
        and     $EF
        nextreg 6,a
        xor     a
        out     ($E3),a
        ld      a,5                         ; 50Hz
        call    nr_get
        and     $FB
        nextreg 5,a
        nextreg $15,0                       ; sprites off
        ld      bc,$123B                    ; Layer 2 off
        xor     a
        out     (c),a
        nextreg $C0,0                       ; hardware IM2 off
        ld      a,(HD+34)
        cp      3
        jr      nz,.k48
        ld      hl,HD+39                     ; 128K: the AY's registers, then the last one selected
        ld      d,0
.ay:    ld      bc,$FFFD
        out     (c),d
        ld      b,$BF
        ld      a,(hl)
        out     (c),a
        inc     hl
        inc     d
        bit     4,d
        jr      z,.ay
        ld      a,(HD+38)
        ld      b,$FF
        out     (c),a
.k48:
; Where the tail goes: DE.
        ld      hl,$5B00
        ld      b,TAIL_LEN
.zero:  ld      a,(hl)
        or      a
        jr      nz,.below
        inc     hl
        djnz    .zero
        ld      de,$5B00
        jr      .at
.below: ld      hl,(HD+8)
        ld      de,-(TAIL_LEN + 16) & $FFFF
        add     hl,de
        ex      de,hl
.at:    push    de
        ld      hl,tail
        ld      bc,TAIL_LEN
        ldir
        pop     ix                          ; IX: the tail
        push    ix
        pop     hl
        ld      de,t_data - tail
        add     hl,de
        ld      (ix+t_sp0 - tail),l         ; its own stack, at its data
        ld      (ix+t_sp0 - tail + 1),h
; Its data: paging, NextReg 8, NextReg 3, border and I, each as A in a POP AF.
        ld      a,(HD+35)                    ; 128K: 7FFD, and 1FFD's ROM bit from 7FFD's
        ld      c,a
        and     $10
        rrca
        rrca
        ld      b,a
        ld      a,(HD+34)
        cp      3
        jr      z,.k128
        ld      bc,$0430                    ; 48K: the 48K ROM, paging locked
.k128:  ld      (ix+t_data - tail + 1),b
        ld      (ix+t_data - tail + 3),c
        ld      a,8
        call    nr_get
        and     $30
        ld      e,a
        ld      a,(HD+29)                    ; issue 2
        rrca
        rrca
        and     1
        or      e
        ld      e,a
        ld      a,(HD+34)
        cp      3
        ld      d,$93                       ; NextReg 3: 48K timing
        jr      nz,.nr8
        ld      d,$A3                       ; 128K timing
        bit     5,c                         ; and contention on unless 7FFD is locked
        jr      nz,.nr8
        set     7,e
.nr8:   ld      (ix+t_data - tail + 5),e
        ld      (ix+t_data - tail + 7),d
        ld      a,(HD+12)
        cp      $FF
        jr      nz,.b
        ld      a,1
.b:     ld      e,a                         ; bit 0: R's top bit
        rrca
        and     7
        ld      (ix+t_data - tail + 9),a
        ld      a,(HD+10)
        ld      (ix+t_data - tail + 11),a
        ld      a,(HD+29)                    ; IM
        and     3
        ld      e,a
        ld      d,0
        ld      hl,im_ops
        add     hl,de
        ld      a,(hl)
        ld      (ix+t_im - tail),a
; The registers, from the header by im_order, then R and AF.
        push    ix
        pop     hl
        ld      bc,t_regs - tail
        add     hl,bc
        ex      de,hl                       ; DE: where they go; E kept in C' for R
        ld      a,(HD+11)
        and     $7F
        ld      c,a
        ld      a,(HD+12)
        cp      $FF
        jr      nz,.r7
        ld      a,1
.r7:    rrca
        and     $80
        or      c
        ld      c,a                         ; C: R
        ld      hl,reg_order
        ld      b,REGS
.reg:   push    bc
        ld      a,(hl)
        inc     hl
        push    hl
        ld      hl,HD
        add     a,l
        ld      l,a
        ld      a,(hl)
        ld      (de),a
        inc     de
        pop     hl
        pop     bc
        djnz    .reg
        ld      a,c                         ; R less the 4 instructions after LD R,A
        sub     4
        and     $7F
        ld      b,a
        ld      a,c
        and     $80
        or      b
        inc     de
        ld      (de),a
        inc     de
        ld      a,(HD+1)
        ld      (de),a
        inc     de
        ld      a,(HD+0)
        ld      (de),a
        ld      hl,(HD+8)                    ; SP, EI or not, and PC
        ld      (ix+t_sp1 - tail),l
        ld      (ix+t_sp1 - tail + 1),h
        ld      a,(HD+27)
        or      a
        jr      z,.di
        ld      a,$FB
.di:    ld      (ix+t_ei - tail),a
        ld      hl,(HD+32)
        ld      (ix+t_pc - tail),l
        ld      (ix+t_pc - tail + 1),h
        jp      (ix)

nr_get: ld      bc,$243B
        out     (c),a
        inc     b
        in      a,(c)
        ret

im_ops: db      $46, $56, $5E, $5E
; From the .z80 header: C' B' E' D' L' H', F' A', IX, IY, C B E D L H.
reg_order:
        db      15, 16, 17, 18, 19, 20, 22, 21, 25, 26, 23, 24, 2, 3, 13, 14, 4, 5
REGS    equ     $ - reg_order

; The tail, built where it goes: it may not refer to its own addresses, but through SP.
tail:
t_sp0   equ     $ + 1
        ld      sp,0
        pop     af
        ld      bc,$1FFD
        out     (c),a
        pop     af
        ld      b,$7F
        out     (c),a
        pop     af
        nextreg 8,a
        pop     af
        nextreg 3,a
        pop     af
        out     ($FE),a
        pop     af
        ld      i,a
t_im    equ     $ + 1
        im      1
        pop     bc
        pop     de
        pop     hl
        exx
        pop     af
        ex      af,af'
        pop     ix
        pop     iy
        pop     bc
        pop     de
        pop     hl
        pop     af
        ld      r,a
        pop     af
t_sp1   equ     $ + 1
        ld      sp,0
t_ei:   nop
t_pc    equ     $ + 1
        jp      0
t_data: ds      12                          ; x, 1FFD; x, 7FFD; x, NextReg 8; x, NextReg 3; x, border; x, I
t_regs: ds      REGS
        ds      2                           ; x, R
        ds      2                           ; F, A
TAIL_LEN equ    $ - tail

        assert  $ <= STUB_HEAD, "the stub runs into the header"
        savebin "plain_stub.bin", stub, $ - stub
        display "stub: ", /d, $ - stub, " bytes, tail: ", /d, TAIL_LEN
