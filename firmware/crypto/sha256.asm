; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; SHA-256 compression of one 64-byte block (FIPS 180-4), for the update verifier. sha256_compress: HL -> the block;
; the state is sha256_h, eight 32-bit words, each little-endian (the Z80's order). Padding and the length are the
; caller's. Interrupts must be off: SP walks the message schedule. Every register changes, IX, IY and the alternate
; set too.
;
; Words are rotated in B C D E (B the top byte); a rotation by 8, 16 or 24 is only which register goes where. W and K
; sit side by side (sh_wk: W[t] then K[t]), so a round pops both. Eight rounds are written out, with the state's
; names moved along instead of the words, and run eight times.
;
; Build: sjasmplus --nologo --raw=sha256.bin sha256.asm

        org     $8000

; ---- One bit right or left, of the word in B C D E.
        MACRO   ROR1
        ld      a,e
        rra
        rr      b
        rr      c
        rr      d
        rr      e
        ENDM

        MACRO   ROL1
        ld      a,b
        rla
        rl      e
        rl      d
        rl      c
        rl      b
        ENDM

        MACRO   LOAD w                      ; B C D E = the word at w
        ld      de,(w)
        ld      bc,(w+2)
        ENDM

; tmp = the four registers, byte 0 first; then tmp ^= four more.
        MACRO   PUT4 r0, r1, r2, r3
        ld      hl,sh_tmp
        ld      (hl),r0
        inc     l
        ld      (hl),r1
        inc     l
        ld      (hl),r2
        inc     l
        ld      (hl),r3
        ENDM

        MACRO   XOR4 r0, r1, r2, r3
        ld      hl,sh_tmp
        ld      a,(hl)
        xor     r0
        ld      (hl),a
        inc     l
        ld      a,(hl)
        xor     r1
        ld      (hl),a
        inc     l
        ld      a,(hl)
        xor     r2
        ld      (hl),a
        inc     l
        ld      a,(hl)
        xor     r3
        ld      (hl),a
        ENDM

; With the word rotated by s bits in B C D E: byte order for a further rotation right by 0, 8, 16 or 24 bits is
; e d c b, d c b e, c b e d, b e d c.

; tmp = S0(w) = ROTR2 ^ ROTR13 ^ ROTR22
        MACRO   BIG_S0 w
        LOAD    w
        ROR1
        ROR1
        PUT4    e, d, c, b                  ; ROTR2
        LOAD    w
        ROL1
        ROL1
        XOR4    b, e, d, c                  ; ROTL2, then 24 right: ROTR22
        ROL1
        XOR4    c, b, e, d                  ; ROTL3, then 16 right: ROTR13
        ENDM

; tmp = S1(w) = ROTR6 ^ ROTR11 ^ ROTR25
        MACRO   BIG_S1 w
        LOAD    w
        ROR1
        PUT4    b, e, d, c                  ; ROTR1, 24 more: ROTR25
        ROR1
        ROR1
        XOR4    d, c, b, e                  ; ROTR3, 8 more: ROTR11
        LOAD    w
        ROL1
        ROL1
        XOR4    d, c, b, e                  ; ROTL2, 8 right: ROTR6
        ENDM

; The 32-bit sum is HL (top half) and HL' (bottom half); the carry crosses EXX. ADDW starts and ends in the
; bottom half's set.
        MACRO   ADDW w
        ld      bc,(w)
        add     hl,bc
        exx
        ld      bc,(w+2)
        adc     hl,bc
        exx
        ENDM

        MACRO   ADDPOP
        pop     bc
        add     hl,bc
        exx
        pop     bc
        adc     hl,bc
        exx
        ENDM

; HL = Ch(e,f,g) = ((f ^ g) & e) ^ g, of the halves in BC (e), HL (f), DE (g).
        MACRO   CH16
        ld      a,h
        xor     d
        and     b
        xor     d
        ld      h,a
        ld      a,l
        xor     e
        and     c
        xor     e
        ld      l,a
        ENDM

; HL = Maj(a,b,c) = ((a ^ b) & c) | (a & b), of the halves in HL (a), DE (b), BC (c).
        MACRO   MAJ16
        ld      a,h
        xor     d
        and     b
        ld      b,a
        ld      a,h
        and     d
        or      b
        ld      h,a
        ld      a,l
        xor     e
        and     c
        ld      c,a
        ld      a,l
        and     e
        or      c
        ld      l,a
        ENDM

; One round. va..vh name the state's words for this round; SP -> W[t], K[t].
        MACRO   ROUND va, vb, vc, vd, ve, vf, vg, vh
        BIG_S1  ve
        ld      hl,(vf+2)                   ; T1 = h + S1(e) + Ch(e,f,g) + K[t] + W[t]
        ld      de,(vg+2)
        ld      bc,(ve+2)
        CH16
        exx
        ld      hl,(vf)
        ld      de,(vg)
        ld      bc,(ve)
        CH16
        ADDW    sh_tmp
        ADDW    vh
        ADDPOP
        ADDPOP
        ld      (vh),hl                     ; h = T1, d += T1
        ld      bc,(vd)
        add     hl,bc
        ld      (vd),hl
        exx
        ld      (vh+2),hl
        ld      bc,(vd+2)
        adc     hl,bc
        ld      (vd+2),hl
        BIG_S0  va                          ; h = T1 + S0(a) + Maj(a,b,c)
        ld      hl,(va+2)
        ld      de,(vb+2)
        ld      bc,(vc+2)
        MAJ16
        exx
        ld      hl,(va)
        ld      de,(vb)
        ld      bc,(vc)
        MAJ16
        ADDW    sh_tmp
        ld      bc,(vh)
        add     hl,bc
        ld      (vh),hl
        exx
        ld      bc,(vh+2)
        adc     hl,bc
        ld      (vh+2),hl
        ENDM

V0 equ sh_v
V1 equ sh_v + 4
V2 equ sh_v + 8
V3 equ sh_v + 12
V4 equ sh_v + 16
V5 equ sh_v + 20
V6 equ sh_v + 24
V7 equ sh_v + 28

; ---- HL -> the block.
sha256_compress:
        ld      (sh_sp),sp
        ld      sp,hl                       ; W[0..15]: the block's words are big-endian
        ld      hl,sh_wk
.load:  pop     bc                          ; C, B, E, D = the word's bytes as they come
        pop     de
        ld      (hl),d                      ; W[t] = them the other way round
        inc     l
        ld      (hl),e
        inc     l
        ld      (hl),b
        inc     l
        ld      (hl),c
        ld      a,l
        add     a,5                         ; past K[t]
        ld      l,a
        jp      p,.load                     ; until W[16]
        ld      sp,(sh_sp)
        ld      ix,sh_wk + 16 * 8           ; W[16..63]
        ld      a,48
        ld      (sh_n),a
.sched:
        ld      e,(ix-120)                  ; s0(W[t-15]) = ROTR7 ^ ROTR18 ^ SHR3
        ld      d,(ix-119)
        ld      c,(ix-118)
        ld      b,(ix-117)
        ROL1
        PUT4    d, c, b, e                  ; ROTL1, 8 right: ROTR7
        ld      e,(ix-120)
        ld      d,(ix-119)
        ld      c,(ix-118)
        ld      b,(ix-117)
        ROR1
        ROR1
        XOR4    c, b, e, d                  ; ROTR2, 16 more: ROTR18
        ROR1
        ld      a,b
        and     $1f
        ld      b,a
        XOR4    e, d, c, b                  ; ROTR3 without its top 3 bits: SHR3
        ld      hl,(sh_tmp)
        ld      de,(sh_tmp+2)
        ld      (sh_s0),hl
        ld      (sh_s0+2),de
        ld      e,(ix-16)                   ; s1(W[t-2]) = ROTR17 ^ ROTR19 ^ SHR10
        ld      d,(ix-15)
        ld      c,(ix-14)
        ld      b,(ix-13)
        ROR1
        PUT4    c, b, e, d                  ; ROTR1, 16 more: ROTR17
        ROR1
        ROR1
        XOR4    c, b, e, d                  ; ROTR3, 16 more: ROTR19
        ROL1
        ld      hl,sh_tmp                   ; ROTR2, 8 more, without the top 10 bits: SHR10
        ld      a,(hl)
        xor     d
        ld      (hl),a
        inc     l
        ld      a,(hl)
        xor     c
        ld      (hl),a
        inc     l
        ld      a,b
        and     $3f
        xor     (hl)
        ld      (hl),a
        ld      hl,(sh_tmp)                 ; W[t] = s1 + W[t-7] + s0 + W[t-16]
        ld      de,(sh_tmp+2)
        ld      bc,(sh_s0)
        add     hl,bc
        ex      de,hl
        ld      bc,(sh_s0+2)
        adc     hl,bc
        ex      de,hl
        ld      c,(ix-56)
        ld      b,(ix-55)
        add     hl,bc
        ex      de,hl
        ld      c,(ix-54)
        ld      b,(ix-53)
        adc     hl,bc
        ex      de,hl
        ld      c,(ix-128)
        ld      b,(ix-127)
        add     hl,bc
        ex      de,hl
        ld      c,(ix-126)
        ld      b,(ix-125)
        adc     hl,bc
        ld      (ix+0),e
        ld      (ix+1),d
        ld      (ix+2),l
        ld      (ix+3),h
        ld      bc,8
        add     ix,bc
        ld      hl,sh_n
        dec     (hl)
        jp      nz,.sched

        ld      hl,sha256_h                 ; a..h = H
        ld      de,sh_v
        ld      bc,32
        ldir
        ld      a,8
        ld      (sh_n),a
        ld      sp,sh_wk
.rounds:
        ROUND   V0, V1, V2, V3, V4, V5, V6, V7
        ROUND   V7, V0, V1, V2, V3, V4, V5, V6
        ROUND   V6, V7, V0, V1, V2, V3, V4, V5
        ROUND   V5, V6, V7, V0, V1, V2, V3, V4
        ROUND   V4, V5, V6, V7, V0, V1, V2, V3
        ROUND   V3, V4, V5, V6, V7, V0, V1, V2
        ROUND   V2, V3, V4, V5, V6, V7, V0, V1
        ROUND   V1, V2, V3, V4, V5, V6, V7, V0
        ld      hl,sh_n
        dec     (hl)
        jp      nz,.rounds
        ld      sp,(sh_sp)

        ld      ix,sha256_h                 ; H += a..h
        ld      iy,sh_v
        ld      b,8
.add:   ld      l,(ix+0)
        ld      h,(ix+1)
        ld      e,(iy+0)
        ld      d,(iy+1)
        add     hl,de
        ld      (ix+0),l
        ld      (ix+1),h
        ld      l,(ix+2)
        ld      h,(ix+3)
        ld      e,(iy+2)
        ld      d,(iy+3)
        adc     hl,de
        ld      (ix+2),l
        ld      (ix+3),h
        ld      de,4
        add     ix,de
        add     iy,de
        djnz    .add
        ret
sha256_code_end:

sha256_h:
        dd      $6a09e667, $bb67ae85, $3c6ef372, $a54ff53a, $510e527f, $9b05688c, $1f83d9ab, $5be0cd19
sh_v:   block   32
sh_s0:  block   4
sh_sp:  dw      0
sh_n:   db      0
        ALIGN   4
sh_tmp: block   4

; W[t] and K[t] for each t: 64 x 8 bytes. Aligned so a word never crosses a page.
        ALIGN   256
sh_wk:
        dd      0, $428a2f98, 0, $71374491, 0, $b5c0fbcf, 0, $e9b5dba5
        dd      0, $3956c25b, 0, $59f111f1, 0, $923f82a4, 0, $ab1c5ed5
        dd      0, $d807aa98, 0, $12835b01, 0, $243185be, 0, $550c7dc3
        dd      0, $72be5d74, 0, $80deb1fe, 0, $9bdc06a7, 0, $c19bf174
        dd      0, $e49b69c1, 0, $efbe4786, 0, $0fc19dc6, 0, $240ca1cc
        dd      0, $2de92c6f, 0, $4a7484aa, 0, $5cb0a9dc, 0, $76f988da
        dd      0, $983e5152, 0, $a831c66d, 0, $b00327c8, 0, $bf597fc7
        dd      0, $c6e00bf3, 0, $d5a79147, 0, $06ca6351, 0, $14292967
        dd      0, $27b70a85, 0, $2e1b2138, 0, $4d2c6dfc, 0, $53380d13
        dd      0, $650a7354, 0, $766a0abb, 0, $81c2c92e, 0, $92722c85
        dd      0, $a2bfe8a1, 0, $a81a664b, 0, $c24b8b70, 0, $c76c51a3
        dd      0, $d192e819, 0, $d6990624, 0, $f40e3585, 0, $106aa070
        dd      0, $19a4c116, 0, $1e376c08, 0, $2748774c, 0, $34b0bcb5
        dd      0, $391c0cb3, 0, $4ed8aa4a, 0, $5b9cca4f, 0, $682e6ff3
        dd      0, $748f82ee, 0, $78a5636f, 0, $84c87814, 0, $8cc70208
        dd      0, $90befffa, 0, $a4506ceb, 0, $bef9a3f7, 0, $c67178f2
sha256_end:

; What it takes, in bytes: code, constant tables (K, between the W words), RAM (the state, the variables, W).
SHA256_CODE     equ sha256_code_end - sha256_compress
SHA256_TABLES   equ 64 * 4
SHA256_RAM      equ sh_n + 1 - sha256_h + 4 + 64 * 4
