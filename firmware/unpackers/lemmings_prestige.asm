; An unpacker for an UNP1 recipe (spec/NXC-FORMAT.md, "UNP1 and TAP2"): the Lemmings disk file
; "Lemmings (1991)(Psygnosis)[h Prestige].$b". Written for this; none of it is the game's or the packer's code.
;   sjasmplus --nologo --raw=lemmings_prestige.bin lemmings_prestige.asm       276 bytes
; "start" unpacks one of the file's three packed blocks; "weave" joins the lemming pictures, which the file keeps as all
; left bytes, then all right bytes.
; A: the bits waiting, a 1 after the last; HL: the next byte; DE: where output starts (its top); BC: stop at this address.
        org $4000
start:  ld      (stop+1),bc
next:   ld      bc,(stop+1)
        push    hl
        ld      h,d
        ld      l,e
        or      a               ; (A is kept: only the flags change)
        sbc     hl,bc
        pop     hl
        ret     c
        ret     z
        call    bit
        jr      nc,.lit1
        call    bit
        jr      c,.two
        call    bit
        jr      c,.four
        call    bit
        jr      c,.eight
        ld      bc,$17
.more:  push    bc
        ld      bc,$0100        ; 8 bits
        call    num
        inc     c
        jr      z,.full
        dec     c
        ex      (sp),hl
        add     hl,bc
        ex      (sp),hl
        jr      match
.full:  ex      (sp),hl
        ld      bc,255
        add     hl,bc
        ld      b,h
        ld      c,l
        pop     hl
        jr      .more
.two:   ld      bc,$8000        ; 1 bit
        call    num
        inc     c
        inc     c
        jr      .len
.four:  ld      bc,$4000        ; 2 bits
        call    num
        ld      b,4
.b4:    inc     c
        djnz    .b4
        jr      .len
.eight: ld      bc,$1000        ; 4 bits
        call    num
        bit     3,c
        jr      z,.e8b
        bit     2,c
        jr      z,.e8b
        bit     1,c
        jr      z,.e8b
        bit     0,c
        jr      z,.e8b
        ld      bc,$0800        ; 15: a run of literals, 5 bits and 14
        call    num
        ld      b,14
.b14:   inc     c
        djnz    .b14
        jr      lits
.lit1:  ld      bc,1
        jr      lits
.e8b:   ld      b,8
.b8:    inc     c
        djnz    .b8
.len:   push    bc
match:  call    bit
        jr      c,.far
        call    bit
        jr      c,.near
        ld      bc,$0080        ; 9 bits
        call    num
        push    hl
        ld      hl,$21
        jr      .off
.near:  ld      bc,$0800        ; 5 bits
        call    num
        push    hl
        ld      hl,1
        jr      .off
.far:   ld      bc,$0004        ; 14 bits
        call    num
        push    hl
        ld      hl,$221
.off:   add     hl,bc
        add     hl,de
        pop     bc              ; the stream's pointer
        ld      (.ptr+1),bc
        pop     bc              ; the length
        lddr
.ptr:   ld      hl,0
        jp      next
lits:   push    bc
        ld      bc,$0100
        call    num
        ex      de,hl
        ld      (hl),c
        dec     hl
        ex      de,hl
        pop     bc
        dec     c
        jr      nz,lits
        jp      next
; as many bits as it takes BC's 1 to fall out at the top: their value in BC
num:    call    bit
        rl      c
        rl      b
        jr      nc,num
        ret
bit:    add     a,a
        ret     nz
        ld      a,(hl)          ; carry is 1 here: the mark after the byte's bits
        bit     0,l
        jr      nz,.odd
        inc     hl
        rla
        ret
.odd:   dec     hl
        dec     hl
        dec     hl
        rla
        ret
stop:   nop
        dw      0
; BC pairs: the left bytes at HL, the right ones after them, woven together at DE
weave:  ld      (.n+1),bc
        push    hl
        add     hl,bc
        ld      (.r+1),hl
        pop     hl
.n:     ld      bc,0
.w:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        push    hl
.r:     ld      hl,0
        ld      a,(hl)
        ld      (de),a
        inc     de
        inc     hl
        ld      (.r+1),hl
        pop     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,.w
        ret
end:
