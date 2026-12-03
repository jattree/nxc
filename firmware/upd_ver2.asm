; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 5 of c:/dot/NXC, VER2 (spec/UPDATE-PARTS.md): the hash half of the Ed25519 verify, for VER1 (upd_ver.asm),
; in slot B at 0x4000. k = SHA-512(R || A || M) mod L, in pieces of at most 64K T-states (2.9 ms at 28 MHz with the
; wait state), so VER1 can fit them into its steps. nxc.asm includes it between disp $4000 and ent. Only VER1 calls
; it, through lib_call.
;
;   0x4000  IX = M, BC = its length (at most S2_MAX), DE = R and A, 64 bytes; all outside 0x4000-0x5FFF. Copies
;           them: they are not needed again. A = 0.
;   0x4003  one piece of the work: A = 0 more to do, 1 k is ready
;   0x4006  DE = 32 bytes: k, little-endian, below L
;
; Every register may change. Interrupts may be on or off: a piece of SHA-512 turns them off while it borrows SP (at
; most 2.4 ms) and puts them back as they were.

S2_MAX          equ 1024                    ; the longest M (the announcement's is 155)

        jp      s2_start
        jp      s2_step
        jp      s2_k

; ---- IX -> M, BC = its length, DE -> R and A.
s2_start:
        push    bc
        ex      de,hl                       ; R || A
        ld      de,s2_msg
        ld      bc,64
        ldir
        pop     bc
        push    bc
        ld      a,b
        or      c
        jr      z,.empty
        push    ix
        pop     hl
        ldir                                ; M
.empty: pop     hl                          ; the length in bits, of 64 + M bytes: (HL + 64) * 8
        ld      bc,64
        add     hl,bc
        push    hl
        ld      a,$80                       ; the padding: $80, zeros, then the 128-bit length
        ld      (de),a
        inc     de
        ld      a,l                         ; the blocks: (bytes + 17 + 127) / 128
        add     a,17 + 127
        ld      c,a
        ld      a,h
        adc     a,0
        rl      c                           ; / 128: the top bit of C into A
        rla
        ld      (s2_blocks),a
        ld      h,a                         ; the padded end: s2_msg + blocks * 128
        ld      l,0
        srl     h
        rr      l
        ld      bc,s2_msg - 16
        add     hl,bc                       ; HL -> where the length goes
        and     a                           ; zeros up to it
        sbc     hl,de
        jr      z,.len0
        ld      b,h
        ld      c,l
        ld      h,d
        ld      l,e
        ld      (hl),0
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      z,.len0
        ldir
.len0:
        ld      b,13                        ; 13 zero bytes, then the length in bits, 24 bits big-endian
        xor     a
.len:   ld      (de),a
        inc     de
        djnz    .len
        pop     hl
        xor     a
        add     hl,hl
        rla
        add     hl,hl
        rla
        add     hl,hl
        rla
        ld      (de),a
        inc     de
        ld      a,h
        ld      (de),a
        inc     de
        ld      a,l
        ld      (de),a
        ld      hl,s2_iv                    ; H = the IV
        ld      de,sha512_h
        ld      bc,64
        ldir
        ld      hl,s2_msg
        ld      (s2_block),hl
        xor     a
        ld      (s2_piece),a
        ld      (s2_done),a
        ld      hl,s2_r                     ; r = 0
        ld      b,32
.r0:    ld      (hl),a
        inc     hl
        djnz    .r0
        ret

; ---- One piece: A = 0 more, 1 k ready.
s2_step:
        ld      a,(s2_done)
        or      a
        ret     nz
        ld      a,(s2_blocks)
        or      a
        jp      z,s2_reduce                 ; every block hashed
        call    s2_irq_off
        ld      a,(s2_piece)
        or      a
        jr      nz,.more
        ld      hl,(s2_block)               ; piece 0: the block's words in, 16 of the schedule
        call    sha512_begin
.sched: ld      a,16
        call    sha512_schedule
        jr      .next
.more:  cp      4
        jr      c,.sched                    ; pieces 1 to 3: 16 more each
        ld      a,10                        ; pieces 4 to 11: 10 rounds each
        call    sha512_rounds
.next:  call    s2_irq_back
        ld      hl,s2_piece
        inc     (hl)
        ld      a,(hl)
        cp      12
        jr      nz,.go
        ld      (hl),0                      ; the block done: the next
        ld      hl,(s2_block)
        ld      bc,128
        add     hl,bc
        ld      (s2_block),hl
        ld      hl,s2_blocks
        dec     (hl)
        jr      nz,.go
        ld      hl,sha512_h                 ; the digest, as a 512-bit number little-endian: each word's bytes
        ld      de,s2_d + 7                 ; big-endian, so each word reversed
        ld      c,8
.word:  ld      b,8
.byte:  ld      a,(hl)
        ld      (de),a
        inc     hl
        dec     de
        djnz    .byte
        ex      de,hl
        ld      a,16
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ex      de,hl
        dec     c
        jr      nz,.word
        ld      hl,s2_d + 63                ; r takes the digest's bits from the top
        ld      (s2_bit),hl
.go:    xor     a
        ret

; ---- r = r * 2 + the digest's next bit, less L if that is not below L: 16 bits a piece, 32 pieces.
s2_reduce:
        ld      hl,(s2_bit)
        ld      c,(hl)
        ld      b,8
.bit:   push    bc
        rl      c                           ; the bit into carry
        ld      hl,s2_r
        ld      b,32
.shl:   rl      (hl)
        inc     hl
        djnz    .shl
        ld      hl,s2_r                     ; r -= L
        ld      de,s2_l
        ld      b,32
        and     a
.sub:   ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .sub
        jr      nc,.kept                    ; r was L or more
        ld      hl,s2_r                     ; it was not: L back
        ld      de,s2_l
        ld      b,32
        and     a
.add:   ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .add
.kept:  pop     bc
        sla     c
        djnz    .bit
        ld      hl,(s2_bit)
        ld      a,l
        cp      low s2_d
        jr      nz,.on
        ld      a,h
        cp      high s2_d
        jr      z,.end
.on:    dec     hl
        ld      (s2_bit),hl
        ld      hl,s2_half                  ; two bytes a piece
        ld      a,(hl)
        xor     1
        ld      (hl),a
        jr      nz,s2_reduce
        xor     a
        ret
.end:   ld      a,1
        ld      (s2_done),a
        ret

; ---- DE -> 32 bytes: k.
s2_k:
        ld      hl,s2_r
        ld      bc,32
        ldir
        ret

; ---- Interrupts off; s2_irq_back puts them back as they were.
s2_irq_off:
        ld      a,i                         ; P/V = interrupts on
        jp      pe,.on
        ld      a,i                         ; again: one taken during the first read reads as off
.on:    di
        ld      a,0
        jp      po,.off
        ld      a,$fb
.off:   ld      (s2_irq),a
        ret

s2_irq_back:
        ld      a,(s2_irq)
        or      a
        ret     z
        ei
        ret

        IFNDEF  CRYPTO_LIB
        DEFINE  CRYPTO_LIB
        ENDIF
        include "crypto/sha512.asm"
s2_code_end:

s2_iv:  dd      $f3bcc908, $6a09e667, $84caa73b, $bb67ae85, $fe94f82b, $3c6ef372, $5f1d36f1, $a54ff53a
        dd      $ade682d1, $510e527f, $2b3e6c1f, $9b05688c, $fb41bd6b, $1f83d9ab, $137e2179, $5be0cd19
s2_l:   db      $ed, $d3, $f5, $5c, $1a, $63, $12, $58, $d6, $9c, $f7, $a2, $de, $f9, $de, $14
        db      0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, $10
s2_consts_end:

s2_done:
        db      0
s2_blocks:
        db      0                           ; blocks left to hash
s2_piece:
        db      0                           ; 0 to 11 in the block
s2_block:
        dw      0
s2_bit: dw      0                           ; -> the digest's byte whose bits r takes next
s2_half:
        db      0
s2_irq: db      0
s2_r:   block   32
s2_d:   block   64
s2_msg: block   64 + S2_MAX + 17 + 127      ; R || A || M, padded to whole blocks
s2_end:

S2_CODE         equ s2_code_end - $4000
S2_CONSTS       equ s2_consts_end - s2_code_end
S2_RAM          equ s2_end - s2_consts_end

        ASSERT  $ <= $5FFC
        block   $5FFC - $, 0
        db      "NXV2"
