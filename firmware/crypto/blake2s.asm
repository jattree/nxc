; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; BLAKE2s compression of one 64-byte block (RFC 7693), for the update verifier. blake2s_compress: HL -> the block.
; The state: blake2s_h (eight 32-bit words), blake2s_t (the byte count so far, this block's bytes included: two 32-bit
; words, low first) and blake2s_f (not 0 for the last block). All words little-endian, as BLAKE2s has them. The caller
; sets h from the IV and the parameter block, pads the last block with zeros and keeps t. Interrupts must be off: SP
; walks the table of message words. IX, IY and the alternate set are left alone.
;
; The rotations by 16 and 8 are only where the bytes are stored; by 12 is 8 that way and 4 with RRD in place; by 7 is
; 8 that way and one bit back left. One round's eight G steps are written out and run ten times.
;
; Build: sjasmplus --nologo --raw=blake2s.bin blake2s.asm

        org     $8000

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

V0 equ bl_v
V1 equ bl_v + 4
V2 equ bl_v + 8
V3 equ bl_v + 12
V4 equ bl_v + 16
V5 equ bl_v + 20
V6 equ bl_v + 24
V7 equ bl_v + 28
V8 equ bl_v + 32
V9 equ bl_v + 36
V10 equ bl_v + 40
V11 equ bl_v + 44
V12 equ bl_v + 48
V13 equ bl_v + 52
V14 equ bl_v + 56
V15 equ bl_v + 60

; ---- HL -> the block.
blake2s_compress:
        ld      de,bl_m                     ; the block where the table points
        ld      bc,64
        ldir
        ld      hl,blake2s_h                ; v = h, IV
        ld      de,bl_v
        ld      bc,32
        ldir
        ld      hl,bl_iv
        ld      c,32
        ldir
        ld      hl,blake2s_t                ; v12, v13 ^= t
        ld      de,V12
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
        ld      hl,V14
        ld      b,4
.f:     ld      a,(hl)
        cpl
        ld      (hl),a
        inc     l
        djnz    .f
.rounds_start:
        ld      (bl_sp),sp
        ld      sp,bl_sigma
        ld      a,10
        ld      (bl_n),a
.round:
        G       V0, V4, V8, V12
        G       V1, V5, V9, V13
        G       V2, V6, V10, V14
        G       V3, V7, V11, V15
        G       V0, V5, V10, V15
        G       V1, V6, V11, V12
        G       V2, V7, V8, V13
        G       V3, V4, V9, V14
        ld      hl,bl_n
        dec     (hl)
        jp      nz,.round
        ld      sp,(bl_sp)
        ld      hl,bl_v                     ; h ^= v[0..7] ^ v[8..15]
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

blake2s_h:
        dd      $6b08e647, $bb67ae85, $3c6ef372, $a54ff53a, $510e527f, $9b05688c, $1f83d9ab, $5be0cd19
blake2s_t:
        dd      0, 0
blake2s_f:
        db      0
bl_sp:  dw      0
bl_n:   db      0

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
bl_m:   block   64
blake2s_end:

; What it takes, in bytes: code, constant tables (the IV and the message order), RAM (the state, the variables, v and
; the block).
BLAKE2S_CODE    equ blake2s_code_end - blake2s_compress
BLAKE2S_TABLES  equ blake2s_tables_end - bl_iv
BLAKE2S_RAM     equ bl_n + 1 - blake2s_h + 128
