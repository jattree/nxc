; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; BLAKE2s-256 (RFC 7693), unkeyed, streaming: the file hash of the update protocol (spec/UPDATE-PROTOCOL.md).
;
;   blake2s_init                        a new hash
;   blake2s_update  HL -> data, BC = its length (0 to 65535); any lengths, over any number of calls. HL comes back
;                   just past the data.
;   blake2s_final   DE -> 32 bytes for the hash. Then blake2s_init again before the next.
;
; Every register but IX, IY and the alternate set may change. Interrupts may be on or off: the compression turns them
; off while it borrows SP, a round at a time (10K T-states, under 0.5 ms at 28 MHz), and puts them back as they were.
; An update compresses one block (115K T-states, 4.1 ms, 5.1 ms with the 28 MHz wait state) for each 64 bytes, so a
; call with 64 bytes or fewer compresses at most once. All of the hash's state is the 106 bytes at
; blake2s_state (BLAKE2S_STATE_SIZE), which can be saved and put back to go on later: h, the 64-bit count of the bytes
; compressed, the last-block flag, the count in the buffer and the buffer.
;
; blake2s_compress, the kernel: HL -> a 64-byte block; blake2s_h, blake2s_t (the byte count, this block's included)
; and blake2s_f (not 0 for the last block) set by the caller. The rotations by 16 and 8 are only where the bytes are
; stored; by 12 is 8 that way and 4 with RRD in place; by 7 is 8 that way and one bit back left. One round's eight G
; steps are written out and run ten times.
;
; Build alone: sjasmplus --nologo --raw=blake2s.bin blake2s.asm (at 0x8000). In a larger build, define CRYPTO_LIB and
; include it where it is to go.

        IFNDEF  CRYPTO_LIB
        org     $8000
        ENDIF

; DE:HL += the word at BC (BC a multiple of 4).
        MACRO   ADDBC
        ld      a,(bc)
        add     a,l
        ld      l,a
        inc     c
        ld      a,(bc)
        adc     a,h
        ld      h,a
        inc     c
        ld      a,(bc)
        adc     a,e
        ld      e,a
        inc     c
        ld      a,(bc)
        adc     a,d
        ld      d,a
        ENDM

; a = a + b + m: DE:HL = the new a. SP -> the address of m.
        MACRO   ADD_ABM va, vb
        ld      hl,(va)
        ld      de,(va+2)
        ld      bc,(vb)
        add     hl,bc
        ex      de,hl
        ld      bc,(vb+2)
        adc     hl,bc
        ex      de,hl
        pop     bc
        ADDBC
        ld      (va),hl
        ld      (va+2),de
        ENDM

; E D L H = the bytes of (the word at w) ^ (DE:HL... as c's halves, DE low, HL top).
        MACRO   XOR_C w
        ld      bc,(w)
        ld      a,c
        xor     e
        ld      e,a
        ld      a,b
        xor     d
        ld      d,a
        ld      bc,(w+2)
        ld      a,c
        xor     l
        ld      l,a
        ld      a,b
        xor     h
        ld      h,a
        ENDM

; One G step on the words va, vb, vc, vd.
        MACRO   G va, vb, vc, vd
        ADD_ABM va, vb                      ; a = a + b + x
        ld      bc,(vd)                     ; d = ROTR16(d ^ a)
        ld      a,c
        xor     l
        ld      l,a
        ld      a,b
        xor     h
        ld      h,a
        ld      bc,(vd+2)
        ld      a,c
        xor     e
        ld      e,a
        ld      a,b
        xor     d
        ld      d,a
        ld      (vd),de                     ; the halves change places
        ld      (vd+2),hl
        ex      de,hl                       ; c = c + d
        ld      bc,(vc)
        add     hl,bc
        ld      (vc),hl
        ex      de,hl
        ld      bc,(vc+2)
        adc     hl,bc
        ld      (vc+2),hl                   ; c: DE low, HL top
        XOR_C   vb                          ; b = ROTR12(b ^ c); y0..y3 in E D L H
        ld      c,d                         ; ROTR8: y1 y2 y3 y0
        ld      b,l
        ld      (vb),bc
        ld      c,h
        ld      b,e
        ld      (vb+2),bc
        ld      hl,vb+3                     ; ROTR4 in place, from the top byte down
        ld      a,d                         ; the bottom byte's low half goes to the top
        rrd
        dec     l
        rrd
        dec     l
        rrd
        dec     l
        rrd
        ADD_ABM va, vb                      ; a = a + b + y
        ld      bc,(vd)                     ; d = ROTR8(d ^ a)
        ld      a,c
        xor     l
        ld      c,a                         ; y0
        ld      a,b
        xor     h
        ld      b,a                         ; y1
        ld      hl,(vd+2)
        ld      a,l
        xor     e
        ld      l,a                         ; y2
        ld      a,h
        xor     d
        ld      h,a                         ; y3
        ld      e,b                         ; y1 y2 y3 y0
        ld      d,l
        ld      (vd),de
        ld      l,h
        ld      h,c
        ld      (vd+2),hl
        ex      de,hl                       ; c = c + d
        ld      bc,(vc)
        add     hl,bc
        ld      (vc),hl
        ex      de,hl
        ld      bc,(vc+2)
        adc     hl,bc
        ld      (vc+2),hl
        XOR_C   vb                          ; b = ROTR7(b ^ c)
        ld      a,h                         ; ROTL1 of H L D E
        rla
        rl      e
        rl      d
        rl      l
        rl      h
        ld      c,d                         ; then ROTR8
        ld      b,l
        ld      (vb),bc
        ld      c,h
        ld      b,e
        ld      (vb+2),bc
        ENDM

BV0 equ bl_v
BV1 equ bl_v + 4
BV2 equ bl_v + 8
BV3 equ bl_v + 12
BV4 equ bl_v + 16
BV5 equ bl_v + 20
BV6 equ bl_v + 24
BV7 equ bl_v + 28
BV8 equ bl_v + 32
BV9 equ bl_v + 36
BV10 equ bl_v + 40
BV11 equ bl_v + 44
BV12 equ bl_v + 48
BV13 equ bl_v + 52
BV14 equ bl_v + 56
BV15 equ bl_v + 60

; ---- A new hash: h from the IV and the parameter block (32-byte digest, no key), nothing counted or buffered.
blake2s_init:
        ld      hl,bl_iv
        ld      de,blake2s_h
        ld      bc,32
        ldir
        ld      hl,blake2s_h                ; h0 ^= $01010020: digest length 32, no key, fanout 1, depth 1
        ld      a,(hl)
        xor     $20
        ld      (hl),a
        inc     hl
        inc     hl
        ld      a,(hl)
        xor     $01
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        xor     $01
        ld      (hl),a
        xor     a
        ld      b,8 + 1 + 1                 ; t, f and the buffer's count
        ld      hl,blake2s_t
.z:     ld      (hl),a
        inc     hl
        djnz    .z
        ret

; ---- HL -> data, BC = its length. A full buffer is compressed only when more data comes, as the last block is
; compressed differently.
blake2s_update:
        ld      a,b
        or      c
        ret     z
        ld      a,(bl_n)
        cp      64
        jr      c,.room
        push    hl
        push    bc
        ld      hl,blake2s_t                ; t += 64
        ld      a,(hl)
        add     a,64
        ld      (hl),a
        ld      b,7
.t:     inc     hl
        ld      a,(hl)
        adc     a,0
        ld      (hl),a
        djnz    .t
        call    bl_compress
        pop     bc
        pop     hl
        xor     a
        ld      (bl_n),a
.room:  ld      e,a                         ; DE -> the buffer's first free byte
        ld      d,0
        push    hl
        ld      hl,bl_m
        add     hl,de
        ex      de,hl
        pop     hl
        neg                                 ; take = min(64 - n, BC)
        add     a,64
        push    bc
        inc     b
        dec     b
        jr      nz,.all
        cp      c
        jr      c,.all
        ld      a,c
.all:   ld      c,a
        ld      b,0
        ld      a,(bl_n)
        add     a,c
        ld      (bl_n),a
        ex      (sp),hl                     ; BC = length - take
        and     a
        sbc     hl,bc
        ex      (sp),hl
        ldir
        pop     bc
        jr      blake2s_update

; ---- DE -> 32 bytes: the hash of all the data given since blake2s_init.
blake2s_final:
        push    de
        ld      a,(bl_n)
        ld      c,a
        ld      hl,blake2s_t                ; t += the bytes in the buffer
        add     a,(hl)
        ld      (hl),a
        ld      b,7
.t:     inc     hl
        ld      a,(hl)
        adc     a,0
        ld      (hl),a
        djnz    .t
        ld      a,64                        ; the rest of the buffer 0
        sub     c
        jr      z,.full
        ld      b,a
        ld      hl,bl_m
        ld      a,c
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        xor     a
.z:     ld      (hl),a
        inc     hl
        djnz    .z
.full:  ld      a,$ff
        ld      (blake2s_f),a
        call    bl_compress
        ld      hl,blake2s_h
        pop     de
        ld      bc,32
        ldir
        ret

; ---- The kernel: HL -> the block.
blake2s_compress:
        ld      de,bl_m                     ; the block where the table points
        ld      bc,64
        ldir
; The block in bl_m.
bl_compress:
        ld      hl,blake2s_h                ; v = h, IV
        ld      de,bl_v
        ld      bc,32
        ldir
        ld      hl,bl_iv
        ld      c,32
        ldir
        ld      hl,blake2s_t                ; v12, v13 ^= t
        ld      de,BV12
        ld      b,8
.t:     ld      a,(de)
        xor     (hl)
        ld      (de),a
        inc     hl
        inc     e
        djnz    .t
        ld      a,(blake2s_f)               ; v14 ^= ~0 for the last block
        or      a
        jr      z,.rounds_start
        ld      hl,BV14
        ld      b,4
.f:     ld      a,(hl)
        cpl
        ld      (hl),a
        inc     l
        djnz    .f
.rounds_start:
        ld      a,i                         ; P/V = interrupts on
        jp      pe,.on
        ld      a,i                         ; again: one taken during the first read reads as off
.on:    di
        ld      a,0
        jp      po,.off
        ld      a,$fb                       ; EI
.off:   ld      (bl_irq),a
        ld      (bl_sp),sp
        ld      sp,bl_sigma
        ld      a,10
        ld      (bl_rounds),a
.round:
        G       BV0, BV4, BV8, BV12
        G       BV1, BV5, BV9, BV13
        G       BV2, BV6, BV10, BV14
        G       BV3, BV7, BV11, BV15
        G       BV0, BV5, BV10, BV15
        G       BV1, BV6, BV11, BV12
        G       BV2, BV7, BV8, BV13
        G       BV3, BV4, BV9, BV14
        ld      hl,bl_rounds
        dec     (hl)
        jr      z,.last
        ld      (bl_sigp),sp                ; between rounds a waiting interrupt is taken, on the real stack
        ld      sp,(bl_sp)
        ld      a,(bl_irq)
        or      a
        jr      z,.still
        ei
        nop
        di
.still: ld      sp,(bl_sigp)
        jp      .round
.last:  ld      sp,(bl_sp)
        ld      a,(bl_irq)                  ; interrupts back as they were
        or      a
        jr      z,.di
        ei
.di:    ld      hl,bl_v                     ; h ^= v[0..7] ^ v[8..15]
        ld      de,blake2s_h
        ld      b,32
.h:     ld      a,(hl)
        set     5,l
        xor     (hl)
        res     5,l
        ex      de,hl
        xor     (hl)
        ld      (hl),a
        ex      de,hl
        inc     l
        inc     de
        djnz    .h
        ret
blake2s_code_end:

bl_iv:  dd      $6a09e667, $bb67ae85, $3c6ef372, $a54ff53a, $510e527f, $9b05688c, $1f83d9ab, $5be0cd19

; For each round, the addresses of its 16 message words in the order the G steps take them.
bl_sigma:
        dw      bl_m+0, bl_m+4, bl_m+8, bl_m+12, bl_m+16, bl_m+20, bl_m+24, bl_m+28, bl_m+32, bl_m+36, bl_m+40, bl_m+44, bl_m+48, bl_m+52, bl_m+56, bl_m+60
        dw      bl_m+56, bl_m+40, bl_m+16, bl_m+32, bl_m+36, bl_m+60, bl_m+52, bl_m+24, bl_m+4, bl_m+48, bl_m+0, bl_m+8, bl_m+44, bl_m+28, bl_m+20, bl_m+12
        dw      bl_m+44, bl_m+32, bl_m+48, bl_m+0, bl_m+20, bl_m+8, bl_m+60, bl_m+52, bl_m+40, bl_m+56, bl_m+12, bl_m+24, bl_m+28, bl_m+4, bl_m+36, bl_m+16
        dw      bl_m+28, bl_m+36, bl_m+12, bl_m+4, bl_m+52, bl_m+48, bl_m+44, bl_m+56, bl_m+8, bl_m+24, bl_m+20, bl_m+40, bl_m+16, bl_m+0, bl_m+60, bl_m+32
        dw      bl_m+36, bl_m+0, bl_m+20, bl_m+28, bl_m+8, bl_m+16, bl_m+40, bl_m+60, bl_m+56, bl_m+4, bl_m+44, bl_m+48, bl_m+24, bl_m+32, bl_m+12, bl_m+52
        dw      bl_m+8, bl_m+48, bl_m+24, bl_m+40, bl_m+0, bl_m+44, bl_m+32, bl_m+12, bl_m+16, bl_m+52, bl_m+28, bl_m+20, bl_m+60, bl_m+56, bl_m+4, bl_m+36
        dw      bl_m+48, bl_m+20, bl_m+4, bl_m+60, bl_m+56, bl_m+52, bl_m+16, bl_m+40, bl_m+0, bl_m+28, bl_m+24, bl_m+12, bl_m+36, bl_m+8, bl_m+32, bl_m+44
        dw      bl_m+52, bl_m+44, bl_m+28, bl_m+56, bl_m+48, bl_m+4, bl_m+12, bl_m+36, bl_m+20, bl_m+0, bl_m+60, bl_m+16, bl_m+32, bl_m+24, bl_m+8, bl_m+40
        dw      bl_m+24, bl_m+60, bl_m+56, bl_m+36, bl_m+44, bl_m+12, bl_m+0, bl_m+32, bl_m+48, bl_m+8, bl_m+52, bl_m+28, bl_m+4, bl_m+16, bl_m+40, bl_m+20
        dw      bl_m+40, bl_m+8, bl_m+32, bl_m+16, bl_m+28, bl_m+24, bl_m+4, bl_m+20, bl_m+60, bl_m+44, bl_m+36, bl_m+56, bl_m+12, bl_m+48, bl_m+52, bl_m+0
blake2s_tables_end:

        ALIGN   64
bl_v:   block   64
; The state, 106 bytes, in this order (a hash can be saved and put back whole).
blake2s_state:
blake2s_h:
        dd      $6b08e647, $bb67ae85, $3c6ef372, $a54ff53a, $510e527f, $9b05688c, $1f83d9ab, $5be0cd19
blake2s_t:
        dd      0, 0
blake2s_f:
        db      0
bl_n:   db      0                           ; the bytes in the buffer, 0 to 64
bl_m:   block   64                          ; the buffer, and the block the kernel compresses
blake2s_state_end:
bl_sp:  dw      0
bl_sigp:
        dw      0
bl_irq: db      0
bl_rounds:
        db      0
blake2s_end:

BLAKE2S_STATE_SIZE equ blake2s_state_end - blake2s_state

; What it takes, in bytes: code, constant tables (the IV and the message order), RAM (v, the state, the variables).
BLAKE2S_CODE    equ blake2s_code_end - blake2s_init
BLAKE2S_TABLES  equ blake2s_tables_end - bl_iv
BLAKE2S_RAM     equ blake2s_end - bl_v
