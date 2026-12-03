; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; SHA-512 compression of one 128-byte block (FIPS 180-4), for the update verifier. sha512_compress: HL -> the block;
; the state is sha512_h, eight 64-bit words, each little-endian. Padding and the length are the caller's. Interrupts
; must be off: SP reads the block and walks the message schedule. Every register changes, IX, IY and the alternate
; set too.
;
; The same in pieces, for a caller that must stop between them: sha512_begin (HL -> the block: its words in, v = H),
; then sha512_schedule with A = how many of the 64 steps of the schedule, until all 64 are done, then sha512_rounds
; with A = how many of the 80 rounds, until all 80 are done; the last round adds v into H. The block need not be kept
; after sha512_begin.
;
; A word being rotated is in B C D E (its top four bytes) and B' C' D' E' (its bottom four). The 64-bit sums are HL DE
; (top) and HL' DE' (bottom), the carry crossing EXX. Written for size: one round, run 80 times, with the state moved
; down a word after each.
;
; Build alone: sjasmplus --nologo --raw=sha512.bin sha512.asm (at 0x8000). In a larger build, define CRYPTO_LIB and
; include it where it is to go.

        IFNDEF  CRYPTO_LIB
        org     $8000
        ENDIF

; ---- One bit right or left, of the word in the eight registers. Both start and end in the main set.
        MACRO   ROR1
        exx
        ld      a,e                         ; the bottom byte's bit 0 goes to the top
        rra
        exx
        rr      b
        rr      c
        rr      d
        rr      e
        exx
        rr      b
        rr      c
        rr      d
        rr      e
        exx
        ENDM

        MACRO   ROL1
        ld      a,b
        rla
        exx
        rl      e
        rl      d
        rl      c
        rl      b
        exx
        rl      e
        rl      d
        rl      c
        rl      b
        ENDM

        MACRO   LOAD w                      ; the word at w
        ld      de,(w+4)
        ld      bc,(w+6)
        exx
        ld      de,(w)
        ld      bc,(w+2)
        exx
        ENDM

        MACRO   LOADX ir, o                 ; the word at (ir+o)
        ld      e,(ir+o+4)
        ld      d,(ir+o+5)
        ld      c,(ir+o+6)
        ld      b,(ir+o+7)
        exx
        ld      e,(ir+o)
        ld      d,(ir+o+1)
        ld      c,(ir+o+2)
        ld      b,(ir+o+3)
        exx
        ENDM

; dest = (or ^=) the rotated word, a further q bytes right: dest byte i = byte (i+q) mod 8. how: 0 puts, 1 xors.
; top: what to do with byte 7 for a shift: $ff keeps it, 0 leaves it out, anything else masks it.
        MACRO   TERM q, dest, how, top
        ld      h,high dest
        exx
        ld      h,high dest
        exx
x8_bk = 1                                   ; 1: the main set is in
x8_i = 0
        DUP     8
x8_j = (x8_i + q) & 7
        IF (top != 0) || (x8_i != 7)
        IF (x8_j < 4) != (x8_bk == 0)
        exx
x8_bk = 1 - x8_bk
        ENDIF
        ld      l,low (dest + x8_i)
        IF (x8_j & 3) == 0
        ld      a,e
        ELSEIF (x8_j & 3) == 1
        ld      a,d
        ELSEIF (x8_j & 3) == 2
        ld      a,c
        ELSE
        ld      a,b
        ENDIF
        IF (x8_i == 7) && (top != $ff)
        and     top
        ENDIF
        IF how
        xor     (hl)
        ENDIF
        ld      (hl),a
        ENDIF
x8_i = x8_i + 1
        EDUP
        IF x8_bk == 0
        exx
        ENDIF
        ENDM

; ---- The sum in HL DE HL' DE'. These start and end in the alternate set (the bottom half).
        MACRO   SUM_LOAD w
        ld      hl,(w)
        ld      de,(w+2)
        exx
        ld      hl,(w+4)
        ld      de,(w+6)
        exx
        ENDM

        MACRO   SUM_STORE w
        ld      (w),hl
        ld      (w+2),de
        exx
        ld      (w+4),hl
        ld      (w+6),de
        exx
        ENDM

        MACRO   ADD16 src, op                ; HL += src, op is add or adc; then the halves swap
        ld      bc,src
        op      hl,bc
        ex      de,hl
        ENDM

        MACRO   SUM_ADD w
        ADD16   (w), add
        ADD16   (w+2), adc
        exx
        ADD16   (w+4), adc
        ADD16   (w+6), adc
        exx
        ENDM

        MACRO   SUM_ADDX ir, o              ; the word at (ir+o)
        ld      c,(ir+o)
        ld      b,(ir+o+1)
        add     hl,bc
        ex      de,hl
        ld      c,(ir+o+2)
        ld      b,(ir+o+3)
        adc     hl,bc
        ex      de,hl
        exx
        ld      c,(ir+o+4)
        ld      b,(ir+o+5)
        adc     hl,bc
        ex      de,hl
        ld      c,(ir+o+6)
        ld      b,(ir+o+7)
        adc     hl,bc
        ex      de,hl
        exx
        ENDM

        MACRO   SUM_POP                     ; the word SP points to
        pop     bc
        add     hl,bc
        ex      de,hl
        pop     bc
        adc     hl,bc
        ex      de,hl
        exx
        pop     bc
        adc     hl,bc
        ex      de,hl
        pop     bc
        adc     hl,bc
        ex      de,hl
        exx
        ENDM

; dest = Ch(e,f,g) = ((f ^ g) & e) ^ g, 16 bits at a time.
        MACRO   CH64 ve, vf, vg, dest
x8_k = 0
        DUP     4
        ld      hl,(vf+x8_k)
        ld      de,(vg+x8_k)
        ld      bc,(ve+x8_k)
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
        ld      (dest+x8_k),hl
x8_k = x8_k + 2
        EDUP
        ENDM

; dest = Maj(a,b,c) = ((a ^ b) & c) | (a & b).
        MACRO   MAJ64 va, vb, vc, dest
x8_k = 0
        DUP     4
        ld      hl,(va+x8_k)
        ld      de,(vb+x8_k)
        ld      bc,(vc+x8_k)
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
        ld      (dest+x8_k),hl
x8_k = x8_k + 2
        EDUP
        ENDM

; ---- HL -> the block.
sha512_compress:
        call    sha512_begin
        ld      a,64
        call    sha512_schedule
        ld      a,80
        jp      sha512_rounds

; ---- HL -> the block: W[0..15], v = H, the schedule and the rounds from their starts.
sha512_begin:
        ld      (s5_sp),sp
        ld      sp,hl                       ; W[0..15]: the block's words are big-endian
        ld      ix,s5_wk
        ld      b,16
s5_load:
        pop     de
        pop     hl
        ld      (ix+7),e
        ld      (ix+6),d
        ld      (ix+5),l
        ld      (ix+4),h
        pop     de
        pop     hl
        ld      (ix+3),e
        ld      (ix+2),d
        ld      (ix+1),l
        ld      (ix+0),h
        ld      de,16                       ; W and K side by side
        add     ix,de
        djnz    s5_load
        ld      sp,(s5_sp)
        ld      hl,s5_wk + 16 * 16          ; W[16..79]: IX -> W[t], IY -> W[t-8]
        ld      (s5_ix),hl
        ld      hl,s5_wk + 8 * 16
        ld      (s5_iy),hl
        ld      hl,s5_wk                    ; the rounds read W and K from the start
        ld      (s5_wp),hl
        ld      a,80
        ld      (s5_left),a
        ld      hl,sha512_h                 ; a..h = H
        ld      de,s5_v
        ld      bc,64
        ldir
        ret

; ---- A = steps of the schedule to do (1 to 64, at most what is left).
sha512_schedule:
        ld      (s5_n),a
        ld      ix,(s5_ix)
        ld      iy,(s5_iy)
s5_sched:
        LOADX   iy, -112                    ; s0(W[t-15]) = ROTR1 ^ ROTR8 ^ SHR7
        ROR1
        TERM    0, s5_tmp, 0, $ff
        LOADX   iy, -112
        TERM    1, s5_tmp, 1, $ff
        ROL1
        TERM    1, s5_tmp, 1, 1             ; ROTL1, 8 right, the top 7 bits 0: SHR7
        LOADX   ix, -32                     ; s1(W[t-2]) = ROTR19 ^ ROTR61 ^ SHR6
        ROR1
        ROR1
        ROR1
        TERM    2, s5_tmp2, 0, $ff          ; ROTR3, 16 more: ROTR19
        LOADX   ix, -32
        ROL1
        ROL1
        TERM    1, s5_tmp2, 1, 3            ; ROTL2, 8 right, the top 6 bits 0: SHR6
        ROL1
        TERM    0, s5_tmp2, 1, $ff          ; ROTL3: ROTR61
        exx                                 ; W[t] = s1 + W[t-7] + s0 + W[t-16]
        SUM_LOAD s5_tmp2
        SUM_ADDX ix, -112
        SUM_ADD s5_tmp
        SUM_ADDX iy, -128
        ld      (ix+0),l
        ld      (ix+1),h
        ld      (ix+2),e
        ld      (ix+3),d
        exx
        ld      (ix+4),l
        ld      (ix+5),h
        ld      (ix+6),e
        ld      (ix+7),d
        ld      bc,16
        add     ix,bc
        add     iy,bc
        ld      hl,s5_n
        dec     (hl)
        jp      nz,s5_sched
        ld      (s5_ix),ix
        ld      (s5_iy),iy
        ret

; ---- A = rounds to do (1 to 80, at most what is left). The last adds v into H.
sha512_rounds:
        ld      (s5_n),a
        ld      hl,s5_left
        neg
        add     a,(hl)
        ld      (hl),a
        ld      (s5_sp),sp
        ld      sp,(s5_wp)
s5_round:
        LOAD    V4                          ; S1(e) = ROTR14 ^ ROTR18 ^ ROTR41
        ROR1
        TERM    5, s5_tmp, 0, $ff           ; ROTR1, 40 more: ROTR41
        ROR1
        TERM    2, s5_tmp, 1, $ff           ; ROTR2, 16 more: ROTR18
        LOAD    V4
        ROL1
        ROL1
        TERM    2, s5_tmp, 1, $ff           ; ROTL2, 16 right: ROTR14
        CH64    V4, V5, V6, s5_tmp2
        exx                                 ; T1 = h + S1(e) + Ch(e,f,g) + W[t] + K[t]
        SUM_LOAD s5_tmp
        SUM_ADD s5_tmp2
        SUM_ADD V7
        SUM_POP
        SUM_POP
        SUM_STORE s5_t1
        exx
        ld      hl,s5_v + 55                ; h = g, g = f, ... b = a
        ld      de,s5_v + 63
        ld      bc,56
        lddr
        ld      hl,(V4)                     ; e = d + T1
        ld      bc,(s5_t1)
        add     hl,bc
        ld      (V4),hl
x8_k = 2
        DUP     3
        ld      hl,(V4+x8_k)
        ld      bc,(s5_t1+x8_k)
        adc     hl,bc
        ld      (V4+x8_k),hl
x8_k = x8_k + 2
        EDUP
        LOAD    V1                          ; S0(a) = ROTR28 ^ ROTR34 ^ ROTR39, a now at V1
        ROR1
        ROR1
        TERM    4, s5_tmp, 0, $ff           ; ROTR2, 32 more: ROTR34
        ROR1
        ROR1
        TERM    3, s5_tmp, 1, $ff           ; ROTR4, 24 more: ROTR28
        LOAD    V1
        ROL1
        TERM    5, s5_tmp, 1, $ff           ; ROTL1, 40 right: ROTR39
        MAJ64   V1, V2, V3, s5_tmp2
        exx                                 ; a = T1 + S0(a) + Maj(a,b,c)
        SUM_LOAD s5_tmp
        SUM_ADD s5_tmp2
        SUM_ADD s5_t1
        SUM_STORE V0
        exx
        ld      hl,s5_n
        dec     (hl)
        jp      nz,s5_round
        ld      (s5_wp),sp
        ld      sp,(s5_sp)
        ld      a,(s5_left)
        or      a
        ret     nz

        ld      ix,sha512_h                 ; H += a..h
        ld      iy,s5_v
        ld      b,8
s5_add:
        and     a
x8_k = 0
        DUP     4
        ld      l,(ix+x8_k)
        ld      h,(ix+x8_k+1)
        ld      e,(iy+x8_k)
        ld      d,(iy+x8_k+1)
        adc     hl,de
        ld      (ix+x8_k),l
        ld      (ix+x8_k+1),h
x8_k = x8_k + 2
        EDUP
        ld      de,8
        add     ix,de
        add     iy,de
        djnz    s5_add
        ret
sha512_code_end:

sha512_h:
        dd      $f3bcc908, $6a09e667, $84caa73b, $bb67ae85, $fe94f82b, $3c6ef372, $5f1d36f1, $a54ff53a
        dd      $ade682d1, $510e527f, $2b3e6c1f, $9b05688c, $fb41bd6b, $1f83d9ab, $137e2179, $5be0cd19
s5_v:   block   64
V0 equ s5_v
V1 equ s5_v + 8
V2 equ s5_v + 16
V3 equ s5_v + 24
V4 equ s5_v + 32
V5 equ s5_v + 40
V6 equ s5_v + 48
V7 equ s5_v + 56
s5_t1:  block   8
s5_sp:  dw      0
s5_n:   db      0
s5_left:
        db      0                           ; rounds left
s5_wp:  dw      0                           ; where the rounds are in W and K
s5_ix:  dw      0                           ; where the schedule is
s5_iy:  dw      0
        ALIGN   16
s5_tmp: block   8
s5_tmp2:
        block   8

; W[t] and K[t] for each t: 80 x 16 bytes.
s5_wk:
        dd      0, 0, $d728ae22, $428a2f98, 0, 0, $23ef65cd, $71374491
        dd      0, 0, $ec4d3b2f, $b5c0fbcf, 0, 0, $8189dbbc, $e9b5dba5
        dd      0, 0, $f348b538, $3956c25b, 0, 0, $b605d019, $59f111f1
        dd      0, 0, $af194f9b, $923f82a4, 0, 0, $da6d8118, $ab1c5ed5
        dd      0, 0, $a3030242, $d807aa98, 0, 0, $45706fbe, $12835b01
        dd      0, 0, $4ee4b28c, $243185be, 0, 0, $d5ffb4e2, $550c7dc3
        dd      0, 0, $f27b896f, $72be5d74, 0, 0, $3b1696b1, $80deb1fe
        dd      0, 0, $25c71235, $9bdc06a7, 0, 0, $cf692694, $c19bf174
        dd      0, 0, $9ef14ad2, $e49b69c1, 0, 0, $384f25e3, $efbe4786
        dd      0, 0, $8b8cd5b5, $0fc19dc6, 0, 0, $77ac9c65, $240ca1cc
        dd      0, 0, $592b0275, $2de92c6f, 0, 0, $6ea6e483, $4a7484aa
        dd      0, 0, $bd41fbd4, $5cb0a9dc, 0, 0, $831153b5, $76f988da
        dd      0, 0, $ee66dfab, $983e5152, 0, 0, $2db43210, $a831c66d
        dd      0, 0, $98fb213f, $b00327c8, 0, 0, $beef0ee4, $bf597fc7
        dd      0, 0, $3da88fc2, $c6e00bf3, 0, 0, $930aa725, $d5a79147
        dd      0, 0, $e003826f, $06ca6351, 0, 0, $0a0e6e70, $14292967
        dd      0, 0, $46d22ffc, $27b70a85, 0, 0, $5c26c926, $2e1b2138
        dd      0, 0, $5ac42aed, $4d2c6dfc, 0, 0, $9d95b3df, $53380d13
        dd      0, 0, $8baf63de, $650a7354, 0, 0, $3c77b2a8, $766a0abb
        dd      0, 0, $47edaee6, $81c2c92e, 0, 0, $1482353b, $92722c85
        dd      0, 0, $4cf10364, $a2bfe8a1, 0, 0, $bc423001, $a81a664b
        dd      0, 0, $d0f89791, $c24b8b70, 0, 0, $0654be30, $c76c51a3
        dd      0, 0, $d6ef5218, $d192e819, 0, 0, $5565a910, $d6990624
        dd      0, 0, $5771202a, $f40e3585, 0, 0, $32bbd1b8, $106aa070
        dd      0, 0, $b8d2d0c8, $19a4c116, 0, 0, $5141ab53, $1e376c08
        dd      0, 0, $df8eeb99, $2748774c, 0, 0, $e19b48a8, $34b0bcb5
        dd      0, 0, $c5c95a63, $391c0cb3, 0, 0, $e3418acb, $4ed8aa4a
        dd      0, 0, $7763e373, $5b9cca4f, 0, 0, $d6b2b8a3, $682e6ff3
        dd      0, 0, $5defb2fc, $748f82ee, 0, 0, $43172f60, $78a5636f
        dd      0, 0, $a1f0ab72, $84c87814, 0, 0, $1a6439ec, $8cc70208
        dd      0, 0, $23631e28, $90befffa, 0, 0, $de82bde9, $a4506ceb
        dd      0, 0, $b2c67915, $bef9a3f7, 0, 0, $e372532b, $c67178f2
        dd      0, 0, $ea26619c, $ca273ece, 0, 0, $21c0c207, $d186b8c7
        dd      0, 0, $cde0eb1e, $eada7dd6, 0, 0, $ee6ed178, $f57d4f7f
        dd      0, 0, $72176fba, $06f067aa, 0, 0, $a2c898a6, $0a637dc5
        dd      0, 0, $bef90dae, $113f9804, 0, 0, $131c471b, $1b710b35
        dd      0, 0, $23047d84, $28db77f5, 0, 0, $40c72493, $32caab7b
        dd      0, 0, $15c9bebc, $3c9ebe0a, 0, 0, $9c100d4c, $431d67c4
        dd      0, 0, $cb3e42b6, $4cc5d4be, 0, 0, $fc657e2a, $597f299c
        dd      0, 0, $3ad6faec, $5fcb6fab, 0, 0, $4a475817, $6c44198c
sha512_end:

; What it takes, in bytes: code, constant tables (K, between the W words), RAM (the state, the variables, W).
SHA512_CODE     equ sha512_code_end - sha512_compress
SHA512_TABLES   equ 80 * 8
SHA512_RAM      equ s5_iy + 2 - sha512_h + 16 + 80 * 8
