; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Arithmetic in GF(2^255-19) for the update verifier: fe_mul, fe_sq, fe_add, fe_sub. A field element is 32 bytes,
; little-endian, any value below 2^256 (weakly reduced); results are below 2^256 and right mod p. Each routine takes
; HL -> a, DE -> b (not fe_sq), BC -> r; r may be a or b. Only public data goes through here (a signature check), so
; the time may depend on the values: only the fold and the carry fix-ups at the end do.
;
; fe_mul and fe_sq scan the product column by column (product scanning): column k adds every a[i]*b[k-i] into a
; 24-bit sum (A:IY), writes its low byte to t[k] and carries the rest on. The 64-byte t is then folded: 2^256 = 38 mod
; p, so r = t_lo + 38 * t_hi. In a column SP walks a (pop gives two bytes) and HL walks a reversed copy of b; each pair
; of products is 94 T-states. A table gives each column its start in a, its start in b and its entry into the 16
; unrolled pairs. Interrupts must be off: SP is borrowed. Every register changes, IX, IY and the alternate set too.
; Uses MUL D,E (Z80N), which leaves the flags alone.
;
; Build alone: sjasmplus --nologo --raw=fe.bin fe.asm (at 0x8000). In a larger build, define CRYPTO_LIB and include it
; where it is to go: its page of work space is aligned to 256 bytes.

        opt     --zxnext
        IFNDEF  CRYPTO_LIB
        org     $8000
        ENDIF

FE_PAIR         equ 17                      ; bytes of code per pair of products

; ---- r = a * b. HL -> a, DE -> b, BC -> r.
fe_mul:
        ld      (fe_r),bc
        push    de
        ld      de,FE_X
        call    fe_copy32                   ; X = a
        pop     hl
        call    fe_load_y                   ; Y = b, reversed
        ld      hl,fe_mul_cols
        ld      (fe_tp),hl
        call    fe_columns                  ; t = a * b
        jp      fe_reduce

; ---- r = a * a. HL -> a, BC -> r. Each a[i]*a[j] with i < j once, doubled, then the squares added.
fe_sq:
        ld      (fe_r),bc
        push    hl
        ld      de,FE_X
        call    fe_copy32
        pop     hl
        call    fe_load_y
        ld      hl,fe_sq_cols
        ld      (fe_tp),hl
        call    fe_columns                  ; t = the sum of a[i]*a[j], i < j
        ld      hl,FE_T                     ; t = 2t
        ld      b,8
        and     a
.double:
        DUP     8
        rl      (hl)
        inc     l
        EDUP
        djnz    .double
        ld      hl,FE_T                     ; t += a[i]^2 at byte 2i
        ld      c,low FE_X
        ld      b,32
        and     a
.square:
        ld      a,l
        ld      l,c
        ld      d,(hl)
        ld      e,d
        mul     d,e
        inc     c
        ld      l,a
        ld      a,(hl)
        adc     a,e
        ld      (hl),a
        inc     l
        ld      a,(hl)
        adc     a,d
        ld      (hl),a
        inc     l
        djnz    .square
        jp      fe_reduce

; ---- The columns the table at fe_tp names, into t. A:IY is the running sum, C stays 0, H the page.
fe_columns:
        ld      (fe_sp),sp
        ld      iy,0
        xor     a
        ld      c,a
        exx
        ld      hl,FE_T                     ; HL' -> t[k]
        ld      b,64                        ; B' = columns
        exx
        ld      h,high FE_PAGE
fe_col:
        ld      sp,(fe_tp)
        pop     ix                          ; where to enter the pairs
        pop     de                          ; E = start in X, D = start in Y
        ld      (fe_tp),sp
        ld      l,e
        ld      sp,hl
        ld      l,d
        jp      (ix)

fe_pairs:
        DUP     16
        pop     de                          ; E = a[i], D = a[i+1]
        ld      b,d
        ld      d,(hl)                      ; b[j]
        inc     l
        mul     d,e
        add     iy,de
        adc     a,c
        ld      e,b
        ld      d,(hl)                      ; b[j-1]
        inc     l
        mul     d,e
        add     iy,de
        adc     a,c
        EDUP
fe_pairs_end:
        ASSERT  fe_pairs_end - fe_pairs == 16 * FE_PAIR
        ld      b,iyl                       ; the column's byte
        ld      iyl,iyh                     ; the rest carries on
        ld      iyh,a
        ld      a,b
        exx
        ld      (hl),a
        inc     l
        dec     b
        exx
        ld      a,c
        jp      nz,fe_col
        ld      sp,(fe_sp)
        ret

; ---- r = t_lo + 38 * t_hi, below 2^256.
fe_reduce:
        ld      hl,FE_T + 32
        ld      c,0                         ; the carry, at most 38
.fold:
        ld      d,(hl)
        ld      e,38
        mul     d,e
        res     5,l                         ; t_hi[k] -> t_lo[k]
        ld      a,(hl)
        add     a,e
        jr      nc,.f1
        inc     d
.f1:    add     a,c
        jr      nc,.f2
        inc     d
.f2:    ld      (hl),a
        ld      c,d
        set     5,l
        inc     l
        jr      nz,.fold                    ; t ends the page
        ld      d,c                         ; what came out of the top is 38 each
        ld      e,38
        mul     d,e
        ld      l,low FE_T
        ld      a,(hl)
        add     a,e
        ld      (hl),a
        inc     l
        ld      a,(hl)
        adc     a,d
        ld      (hl),a
        jr      nc,.out
        ld      b,30
.carry: inc     l
        inc     (hl)
        jr      nz,.out
        djnz    .carry
        ld      l,low FE_T                  ; out of the top again: t is now below 2^11, so 38 more fits
        ld      a,(hl)
        add     a,38
        ld      (hl),a
        jr      nc,.out
        inc     l
        inc     (hl)
.out:   ld      hl,FE_T
        ld      de,(fe_r)
        ; fall into fe_copy32

; ---- 32 bytes from HL to DE.
fe_copy32:
        DUP     32
        ldi
        EDUP
        ret

; ---- Y[t] = b[31-t]: HL -> b.
fe_load_y:
        ld      de,FE_Y + 31
        DUP     32
        ld      a,(hl)
        inc     hl
        ld      (de),a
        dec     e
        EDUP
        ret

; ---- r = a + b. HL -> a, DE -> b, BC -> r.
fe_add:
        push    bc
        pop     ix
        and     a
.k = 0
        DUP     32
        ld      a,(de)
        adc     a,(hl)
        ld      (ix+.k),a
        inc     hl
        inc     de
.k = .k + 1
        EDUP
        ret     nc
        push    ix                          ; 2^256 = 38
        pop     hl
        push    hl
        call    fe_plus38
        pop     hl
        ret     nc
        jp      fe_plus38                   ; at most twice

; ---- r = a - b. HL -> a, DE -> b, BC -> r.
fe_sub:
        push    bc
        pop     ix
        ex      de,hl
        and     a
.k = 0
        DUP     32
        ld      a,(de)
        sbc     a,(hl)
        ld      (ix+.k),a
        inc     hl
        inc     de
.k = .k + 1
        EDUP
        ret     nc
        push    ix                          ; a borrow is 2^256 too many: take 38 off
        pop     hl
        push    hl
        call    fe_minus38
        pop     hl
        ret     nc
        jp      fe_minus38

; HL -> r: r += 38, the carry out of the top in CF.
fe_plus38:
        ld      a,(hl)
        add     a,38
        ld      (hl),a
        ret     nc
        ld      b,31
.next:  inc     hl
        ld      a,(hl)
        add     a,1
        ld      (hl),a
        ret     nc
        djnz    .next
        ret

; HL -> r: r -= 38, the borrow out of the top in CF.
fe_minus38:
        ld      a,(hl)
        sub     38
        ld      (hl),a
        ret     nc
        ld      b,31
.next:  inc     hl
        ld      a,(hl)
        sub     1
        ld      (hl),a
        ret     nc
        djnz    .next
        ret

fe_code_end:

; ---- Column tables: for each of 64 columns, the entry into fe_pairs, then the starts in X and Y (offsets in the
; page). b[j] is at Y + 31 - j. A column of n products runs (n+1)/2 pairs; the extra product of an odd n meets a
; zero pad. fe_mul pads after the end (a[32], b[-1]); fe_sq before the start (a[-1], b[32]).
fe_mul_cols:
.k = 0
        DUP     64
        IF .k < 32
.i0 = 0
.n = .k + 1
        ELSE
.i0 = .k - 31
.n = 63 - .k
        ENDIF
        dw      fe_pairs_end - (.n + 1) / 2 * FE_PAIR
        db      (FE_X & $ff) + .i0, (FE_Y & $ff) + 31 - (.k - .i0)
.k = .k + 1
        EDUP

fe_sq_cols:
.k = 0
        DUP     64
        IF .k < 32
.i0 = 0
        ELSE
.i0 = .k - 31
        ENDIF
        IF .k == 0
.m = 0
        ELSE
.m = (.k - 1) / 2 - .i0 + 1                 ; i from i0 while i < k - i
        ENDIF
        IF .m < 0
.m = 0
        ENDIF
.s = .i0 - (.m & 1)
        dw      fe_pairs_end - (.m + 1) / 2 * FE_PAIR
        db      (FE_X & $ff) + .s, (FE_Y & $ff) + 31 - (.k - .s)
.k = .k + 1
        EDUP
fe_tables_end:

fe_r:   dw      0
fe_tp:  dw      0
fe_sp:  dw      0

; ---- One page: Y (b reversed) and X (a), each with a zero byte either side, and t.
        ALIGN   256
FE_PAGE:
        block   256, 0
FE_Y    equ     FE_PAGE + $01               ; $00 and $21 stay 0
FE_X    equ     FE_PAGE + $41               ; $40 and $61 stay 0
FE_T    equ     FE_PAGE + $C0               ; t_lo, then t_hi at $E0
fe_end:

; What it takes, in bytes: code, constant tables, RAM (variables and the page; the caller's stack: 4 more).
FE_CODE         equ fe_code_end - fe_mul
FE_TABLES       equ fe_tables_end - fe_mul_cols
FE_RAM          equ fe_sp + 2 - fe_r + 256
