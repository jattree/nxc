; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 4 of c:/dot/NXC, VER1 (spec/UPDATE-PARTS.md): Ed25519 (RFC 8032) of the update's announcement, in slices, in
; slot B at 0x4000. nxc.asm includes it between disp $4000 and ent. VER2 (upd_ver2.asm) does the SHA-512 and the
; scalar mod L, called through lib_call; the rest is here: the field (crypto/fe.asm), the points, the key and its
; tables (upd_key.asm, made from keys/release-public.txt by tools/nxc_sign.py next-key).
;
;   v_start  0x4000  DE = the 289 bytes of an announcement   A = 0: started. Its bytes are copied: not needed again.
;   v_step   0x4003                                          A = V_MORE (0), V_GENUINE (1) or V_FALSE (2); Z: more
;            0x4006  IX = M, BC = its length (at most 1,024), DE = a 64-byte signature: the same for any message
;
; v_start checks bytes 0 to 154 against the signature in bytes 159 to 286 (128 lower-case hex digits; any other
; digit: not genuine). It does not look at the rest of the form. Each v_step does at most ED_BUDGET units of 2,048
; T-states of work, about 13 ms at 28 MHz with the wait state, then returns; once the answer is known every v_step
; gives it again. Every register may change. Interrupts may be on or off: they go off only around a field multiply
; (about 2.9 ms) or a piece of SHA-512 in VER2 (2.8 ms at most), and come back as they were.
;
; The verify, as tools/nxc_sign.py's split_verify has it step for step: S below L, else not genuine; k = SHA-512(R
; || A || M) mod L (VER2); S and k each cut in two 128-bit halves, each half in signed odd digits below 16 (wNAF,
; window 5); from bit 128 down, the sum doubled, then for each half with a digit there the digit's point added from
; its table: odd multiples 1 to 15 of B, 2^128 B, -A and 2^128 -A, as y+x, y-x and 2dxy (96 bytes a point, 3,072 in
; all). Then x and y of the sum, by one inversion, encoded and compared byte for byte with R. The field operations run
; from small programs of 4-byte steps, so a slice can stop between any two of them.

ED_BUDGET       equ 180                     ; units of 2,048 T-states a step: about 369K, 13 ms with the waits

S2_START        equ SLOT_B + 0              ; VER2's entries
S2_STEP         equ SLOT_B + 3
S2_K            equ SLOT_B + 6

        jp      ed_start                    ; v_start
        jp      ed_step                     ; v_step
        jp      ed_begin

; ---- DE -> an announcement: the signature from its hex digits, M its first 155 bytes.
ed_start:
        push    de
        pop     ix
        ld      hl,159
        add     hl,de
        ld      de,ed_r
        ld      b,64
.hex:   call    ed_nib
        jr      c,ed_refuse
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      c,a
        call    ed_nib
        jr      c,ed_refuse
        or      c
        ld      (de),a
        inc     de
        djnz    .hex
        ld      bc,155
        jr      ed_common

; ---- DE -> R and S, 64 bytes; IX -> M; BC = its length.
ed_begin:
        push    bc
        ex      de,hl
        ld      de,ed_r
        ld      bc,64
        ldir
        pop     bc
; IX -> M, BC = its length; ed_r and ed_s set.
ed_common:
        ld      (ed_len),bc
        xor     a
        ld      (ed_result),a
        ld      (ed_phase),a
        ld      (ed_rep),a
        ld      h,a
        ld      l,a
        ld      (ed_pc),hl
        ld      hl,ed_s + 31                ; S below L, from the top byte down
        ld      de,ed_l + 31
        ld      b,32
.cmp:   ld      a,(de)
        cp      (hl)
        jr      c,ed_refuse                 ; S is more
        jr      nz,.below
        dec     hl
        dec     de
        djnz    .cmp
        jr      ed_refuse                   ; S is L
.below: ld      hl,-64                      ; R and A on the stack, for VER2
        add     hl,sp
        ld      sp,hl
        ex      de,hl
        push    de
        ld      hl,ed_r
        ld      bc,32
        ldir
        ld      hl,ed_key
        ld      c,32
        ldir
        pop     de
        ld      bc,(ed_len)
        ld      a,P_VER2
        ld      hl,S2_START
        call    lib_call
        ld      hl,64
        add     hl,sp
        ld      sp,hl
        xor     a
        ret

ed_refuse:
        ld      a,V_FALSE
        ld      (ed_result),a
        xor     a
        ret

; A = the hex digit at HL, HL past it; carry: not one (0-9, a-f). B, C, DE kept.
ed_nib:
        ld      a,(hl)
        inc     hl
        sub     '0'
        cp      10
        ccf
        ret     nc
        sub     'a' - '0'
        cp      6
        ccf
        ret     c
        add     a,10
        ret

; ---- One slice. A = V_MORE, V_GENUINE or V_FALSE.
ed_step:
        ld      a,i                         ; whether interrupts are on: P/V
        jp      pe,.on
        ld      a,i                         ; again: one taken during the first read reads as off
.on:    ld      a,0
        jp      po,.off
        ld      a,$fb
.off:   ld      (ed_irq),a
        ld      a,ED_BUDGET
        ld      (ed_budget),a
.loop:  ld      a,(ed_result)
        or      a
        ret     nz
        ld      hl,(ed_pc)
        ld      a,h
        or      l
        jr      z,.ctl
        call    ed_op
        jr      nc,.loop
        xor     a
        ret
.ctl:   ld      a,(ed_phase)
        add     a,a
        ld      l,a
        ld      h,0
        ld      de,ed_phases
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        call    .go
        jr      nc,.loop
        xor     a
        ret
.go:    jp      (hl)

PH_HASH         equ 0
PH_RECODE       equ 1
PH_LOOP         equ 2
PH_FINAL        equ 3
PH_CHECK        equ 4
ed_phases:
        dw      ed_hash, ed_recode, ed_loop, ed_final, ed_check

; A = the cost of what comes next: carry, and nothing spent, if the step has not that much left.
ed_spend:
        ld      c,a
        ld      a,(ed_budget)
        sub     c
        ret     c
        ld      (ed_budget),a
        ret

; ---- The hash, a piece at a time in VER2; then k.
ed_hash:
        ld      a,31                        ; a piece: 64K T-states at most, the call included
        call    ed_spend
        ret     c
        ld      a,P_VER2
        ld      hl,S2_STEP
        call    lib_call
        or      a
        ret     z
        ld      hl,-32                      ; k, through the stack
        add     hl,sp
        ld      sp,hl
        ex      de,hl
        push    de
        ld      a,P_VER2
        ld      hl,S2_K
        call    lib_call
        pop     hl
        ld      de,ed_k
        ld      bc,32
        ldir
        ld      hl,32
        add     hl,sp
        ld      sp,hl
        ld      a,PH_RECODE
        ld      (ed_phase),a
        xor     a
        ld      (ed_j),a
        ret

; ---- One half of S or k in signed digits: half j (0, 1: S; 2, 3: k) into its row of ed_dig.
ed_recode:
        ld      a,46
        call    ed_spend
        ret     c
        ld      a,(ed_j)
        add     a,a                         ; the half: ed_s + 16j (ed_k follows ed_s)
        add     a,a
        add     a,a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,ed_s
        add     hl,de
        ld      de,ED_W
        ld      bc,16
        ldir
        xor     a
        ld      (de),a                      ; 17 bytes: a digit can carry it past 128 bits
        ld      a,(ed_j)
        call    ed_row
        ex      de,hl                       ; DE -> the row
        ld      b,129
.pos:   ld      a,(ED_W)
        rra
        ld      a,0
        jr      nc,.put
        ld      a,(ED_W)
        and     31
        cp      16
        jr      c,.plus
        sub     32                          ; d = the low 5 bits less 32: w += -d
        ld      c,a
        neg
        ld      hl,ED_W
        add     a,(hl)
        ld      (hl),a
        jr      nc,.done
        push    bc
        ld      b,16
.carry: inc     hl
        inc     (hl)
        jr      nz,.carried
        djnz    .carry
.carried:
        pop     bc
        jr      .done
.plus:  ld      c,a                         ; d = the low 5 bits: w -= d
        ld      hl,ED_W
        ld      a,(hl)
        sub     c
        ld      (hl),a
.done:  ld      a,c
.put:   ld      (de),a
        inc     de
        ld      hl,ED_W + 16                ; w >>= 1
        srl     (hl)
        ld      c,16
.shr:   dec     hl
        rr      (hl)
        dec     c
        jr      nz,.shr
        djnz    .pos
        ld      hl,ed_j
        inc     (hl)
        ld      a,(hl)
        cp      4
        jr      nc,.all
        and     a
        ret
.all:   ld      a,PH_LOOP                   ; the sum from zero: x 0, y 1, z 1, t 0
        ld      (ed_phase),a
        xor     a
        ld      (ed_j),a
        ld      (ed_started),a
        ld      a,128
        ld      (ed_pos),a
        ld      hl,ed_fe
        ld      b,4 * 32
.zero:  ld      (hl),0
        inc     hl
        djnz    .zero
        ld      a,1
        ld      (ed_Y),a
        ld      (ed_Z),a
        and     a
        ret

; HL -> row A of ed_dig (129 bytes a row).
ed_row:
        ld      e,a
        ld      d,0
        ld      hl,ed_dig
        ld      b,a
        inc     b
        ld      a,e
        rrca                                ; 128 * row in A:E
        ld      e,0
        rr      e
        and     $7f
        ld      d,a
        add     hl,de
        dec     b
        ret     z
.one:   inc     hl                          ; and the row once more
        djnz    .one
        ret

; ---- The loop: at bit ed_pos, the sum doubled (once started), then each half's digit added.
ed_loop:
        ld      a,(ed_j)
        or      a
        jr      nz,.digit
        inc     a
        ld      (ed_j),a
        ld      a,(ed_started)
        or      a
        jr      z,.digit
        ld      hl,ed_p_dbl
        ld      (ed_pc),hl
        and     a
        ret
.digit: ld      a,(ed_j)
        cp      5
        jr      nc,.bit
        inc     a
        ld      (ed_j),a
        sub     2                           ; the half, 0 to 3
        push    af
        call    ed_row
        ld      a,(ed_pos)
        ld      e,a
        ld      d,0
        add     hl,de
        ld      a,(hl)                      ; the digit
        pop     bc                          ; B = the half
        or      a
        jr      z,.digit
        ld      c,a                         ; C = the digit
        jp      p,.pos
        neg
.pos:   and     $0e                         ; the point: |d| >> 1, 96 bytes each
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl                       ; 32 * idx
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,de                       ; 96 * idx
        ld      a,b                         ; + 768 * the half
        add     a,a
        add     a,b
        add     a,h
        ld      h,a
        ld      de,ed_tab
        add     hl,de                       ; HL -> y+x, then y-x, then 2dxy
        ld      (ed_slots + S_PB),hl        ; plus: (y+x) of the sum times y+x, (y-x) times y-x
        ld      de,64
        add     hl,de
        ld      (ed_slots + S_P2D),hl
        ld      de,-32
        add     hl,de
        ld      (ed_slots + S_PA),hl
        ld      hl,ed_F
        ld      de,ed_G
        bit     7,c
        jr      z,.sign
        ld      hl,(ed_slots + S_PB)        ; minus: y+x and y-x change places, and F and G (2dxy's sign)
        ld      de,(ed_slots + S_PA)
        ld      (ed_slots + S_PA),hl
        ld      (ed_slots + S_PB),de
        ld      hl,ed_G
        ld      de,ed_F
.sign:  ld      (ed_slots + S_FD),hl
        ld      (ed_slots + S_GD),de
        ld      hl,ed_p_madd                ; from zero T is known (0); after a step it is made first
        ld      a,(ed_started)
        or      a
        jr      z,.madd
        ld      hl,ed_p_madd_t
.madd:  ld      (ed_pc),hl
        ld      a,1
        ld      (ed_started),a
        and     a
        ret
.bit:   ld      a,(ed_pos)                  ; the bit done
        or      a
        jr      z,.end
        dec     a
        ld      (ed_pos),a
        xor     a
        ld      (ed_j),a
        ret
.end:   ld      a,PH_FINAL
        ld      (ed_phase),a
        and     a
        ret

ed_final:
        ld      hl,ed_p_inv
        ld      (ed_pc),hl
        ld      a,PH_CHECK
        ld      (ed_phase),a
        and     a
        ret

; ---- x and y made canonical, y with x's low bit at the top: R or not.
ed_check:
        ld      a,2
        call    ed_spend
        ret     c
        ld      hl,ed_TA
        call    ed_canon
        ld      hl,ed_TC
        call    ed_canon
        ld      a,(ed_TA)
        rrca
        and     $80
        ld      hl,ed_TC + 31
        or      (hl)
        ld      (hl),a
        ld      hl,ed_TC
        ld      de,ed_r
        ld      b,32
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.no
        inc     hl
        inc     de
        djnz    .cmp
        ld      a,V_GENUINE
        jr      .set
.no:    ld      a,V_FALSE
.set:   ld      (ed_result),a
        and     a
        ret

; HL -> a field element below 2^256: made below p, in place. ed_TD is free by then.
ed_canon:
        push    hl
        ld      de,31
        add     hl,de
        ld      a,(hl)
        add     a,a                         ; bit 255: 2^255 = 19
        jr      nc,.low
        srl     a
        ld      (hl),a
        pop     hl
        push    hl
        ld      a,(hl)
        add     a,19
        ld      (hl),a
        ld      b,31
.c1:    inc     hl
        ld      a,(hl)
        adc     a,0
        ld      (hl),a
        djnz    .c1
.low:   pop     hl                          ; below 2^255 + 19: less p if v + 19 reaches 2^255
        push    hl
        ld      de,ed_TD
        ld      a,(hl)
        add     a,19
        ld      (de),a
        ld      b,31
.c2:    inc     hl
        inc     de
        ld      a,(hl)
        adc     a,0
        ld      (de),a
        djnz    .c2
        ld      a,(de)
        pop     de
        add     a,a
        ret     nc
        srl     a
        ld      (ed_TD + 31),a
        ld      hl,ed_TD
        ld      bc,32
        ldir
        ret

; ---- The field programs: one step, at ed_pc. Carry: the step has not the budget for it (nothing done).
O_END           equ 0
O_MUL           equ 1                       ; d = a * b
O_SQ            equ 2                       ; d = a * a
O_ADD           equ 3                       ; d = a + b
O_SUB           equ 4                       ; d = a - b
O_COPY          equ 5                       ; d = a
O_SQN           equ 6                       ; d = d^(2^n), n the last byte: resumed until done

ed_op:
        ld      a,(hl)
        or      a
        jr      nz,.op
        ld      h,a                         ; the program's end
        ld      l,a
        ld      (ed_pc),hl
        ret
.op:    ld      e,a
        ld      d,0
        push    hl
        ld      hl,ed_cost
        add     hl,de
        ld      a,(hl)
        call    ed_spend
        pop     hl
        ret     c
        inc     hl
        ld      a,(hl)
        call    ed_slot
        ld      (ed_pd),bc
        ld      a,(hl)
        call    ed_slot
        ld      (ed_pa),bc
        ld      a,(hl)
        ld      (ed_n),a
        call    ed_slot
        ld      (ed_pb),bc
        ld      hl,(ed_pc)
        ld      a,(hl)
        dec     a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,.ops
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        call    .go
        ld      hl,(ed_pc)                  ; the next step
        ld      de,4
        add     hl,de
        ld      (ed_pc),hl
        and     a
        ret
.go:    jp      (hl)
.ops:   dw      .mul, .sq, .add, .sub, .copy, .sqn
.mul:   call    ed_args
        di
        call    fe_mul
        jr      ed_irq_back
.sq:    ld      hl,(ed_pa)
        ld      bc,(ed_pd)
        di
        call    fe_sq
        jr      ed_irq_back
.add:   call    ed_args
        jp      fe_add
.sub:   call    ed_args
        jp      fe_sub
.copy:  ld      hl,(ed_pa)
        ld      de,(ed_pd)
        jp      fe_copy32
.sqn:   ld      a,(ed_rep)                  ; the squares left, or 0 at the start
        or      a
        jr      nz,.again
        ld      a,(ed_n)
.again: dec     a
        ld      (ed_rep),a
        ld      hl,(ed_pd)
        ld      b,h
        ld      c,l
        di
        call    fe_sq
        call    ed_irq_back
        ld      a,(ed_rep)
        or      a
        ret     z
        pop     hl                          ; not done: the same step again
        and     a
        ret

ed_args:
        ld      hl,(ed_pa)
        ld      de,(ed_pb)
        ld      bc,(ed_pd)
        ret

; Interrupts back on if they were on when the step began.
ed_irq_back:
        ld      a,(ed_irq)
        or      a
        ret     z
        ei
        ret

; A = a slot, HL -> it: BC = the slot's address, HL past it.
ed_slot:
        push    hl
        ld      e,a
        ld      d,0
        ld      hl,ed_slots
        add     hl,de
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        pop     hl
        inc     hl
        ret

; What each operation costs, in units of 2,048 T-states (the step's own work included).
ed_cost:
        db      0, 33, 23, 2, 2, 1, 23

; The slots: field elements and table points, by their place in ed_slots.
S_X     equ 0
S_Y     equ 2
S_Z     equ 4
S_T     equ 6
S_E     equ 8
S_F     equ 10
S_G     equ 12
S_H     equ 14
S_TA    equ 16
S_TB    equ 18
S_TC    equ 20
S_TD    equ 22
S_PA    equ 24                              ; the table point's numbers: y-x for a plus, y+x for a minus
S_PB    equ 26                              ; y+x for a plus, y-x for a minus
S_P2D   equ 28                              ; 2dxy
S_FD    equ 30                              ; where D - C goes: F for a plus, G for a minus
S_GD    equ 32                              ; where D + C goes

; Doubling (dbl-2008-hwcd, a = -1): 4 squares, 3 multiplies; T is E * H, made only if an addition follows.
ed_p_dbl:
        db      O_SQ, S_TA, S_X, 0
        db      O_SQ, S_TB, S_Y, 0
        db      O_SQ, S_TC, S_Z, 0
        db      O_ADD, S_TC, S_TC, S_TC
        db      O_ADD, S_H, S_TA, S_TB
        db      O_ADD, S_TD, S_X, S_Y
        db      O_SQ, S_TD, S_TD, 0
        db      O_SUB, S_E, S_H, S_TD
        db      O_SUB, S_G, S_TA, S_TB
        db      O_ADD, S_F, S_TC, S_G
        db      O_MUL, S_X, S_E, S_F
        db      O_MUL, S_Y, S_G, S_H
        db      O_MUL, S_Z, S_F, S_G
        db      O_END

; Plus a table point: T first, then 6 multiplies.
ed_p_madd_t:
        db      O_MUL, S_T, S_E, S_H
ed_p_madd:
        db      O_SUB, S_TA, S_Y, S_X
        db      O_MUL, S_TA, S_TA, S_PA
        db      O_ADD, S_TB, S_Y, S_X
        db      O_MUL, S_TB, S_TB, S_PB
        db      O_MUL, S_TC, S_T, S_P2D
        db      O_ADD, S_TD, S_Z, S_Z
        db      O_SUB, S_E, S_TB, S_TA
        db      O_SUB, S_FD, S_TD, S_TC
        db      O_ADD, S_GD, S_TD, S_TC
        db      O_ADD, S_H, S_TB, S_TA
        db      O_MUL, S_X, S_E, S_F
        db      O_MUL, S_Y, S_G, S_H
        db      O_MUL, S_Z, S_F, S_G
        db      O_END

; 1/Z = Z^(p-2) (254 squares, 11 multiplies), then x = X/Z in TA and y = Y/Z in TC.
ed_p_inv:
        db      O_SQ, S_TA, S_Z, 0                  ; z^2
        db      O_SQ, S_TB, S_TA, 0
        db      O_SQ, S_TB, S_TB, 0
        db      O_MUL, S_TB, S_TB, S_Z              ; z^9
        db      O_MUL, S_TC, S_TB, S_TA             ; z^11
        db      O_SQ, S_TD, S_TC, 0
        db      O_MUL, S_TD, S_TD, S_TB             ; z^(2^5 - 1)
        db      O_COPY, S_E, S_TD, 0
        db      O_SQN, S_E, 0, 5
        db      O_MUL, S_E, S_E, S_TD               ; z^(2^10 - 1)
        db      O_COPY, S_F, S_E, 0
        db      O_SQN, S_F, 0, 10
        db      O_MUL, S_F, S_F, S_E                ; z^(2^20 - 1)
        db      O_COPY, S_T, S_F, 0
        db      O_SQN, S_T, 0, 20
        db      O_MUL, S_T, S_T, S_F                ; z^(2^40 - 1)
        db      O_SQN, S_T, 0, 10
        db      O_MUL, S_G, S_T, S_E                ; z^(2^50 - 1)
        db      O_COPY, S_T, S_G, 0
        db      O_SQN, S_T, 0, 50
        db      O_MUL, S_H, S_T, S_G                ; z^(2^100 - 1)
        db      O_COPY, S_T, S_H, 0
        db      O_SQN, S_T, 0, 100
        db      O_MUL, S_T, S_T, S_H                ; z^(2^200 - 1)
        db      O_SQN, S_T, 0, 50
        db      O_MUL, S_T, S_T, S_G                ; z^(2^250 - 1)
        db      O_SQN, S_T, 0, 5
        db      O_MUL, S_TB, S_T, S_TC              ; z^(2^255 - 21) = 1/z
        db      O_MUL, S_TA, S_X, S_TB
        db      O_MUL, S_TC, S_Y, S_TB
        db      O_END

ed_l:   db      $ed, $d3, $f5, $5c, $1a, $63, $12, $58, $d6, $9c, $f7, $a2, $de, $f9, $de, $14
        db      0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, $10

        IFNDEF  CRYPTO_LIB
        DEFINE  CRYPTO_LIB
        ENDIF
        include "crypto/fe.asm"
ed_code_end:

; The key, then its tables: 4 x 8 points x 96 bytes.
ed_key:
        include "upd_key.asm"
ed_tab  equ     ed_key + 32
        ASSERT  ED_KEY_SPLIT == 2
        ASSERT  $ == ed_tab + 4 * 8 * 96
ed_key_end:

; ---- RAM
ed_slots:
        dw      ed_X, ed_Y, ed_Z, ed_T, ed_E, ed_F, ed_G, ed_H, ed_TA, ed_TB, ed_TC, ed_TD
        dw      0, 0, 0, ed_F, ed_G
ed_result:
        db      V_FALSE                     ; not genuine until v_start
ed_phase:
        db      0
ed_pc:  dw      0                           ; the field program's step, 0: none
ed_rep: db      0
ed_n:   db      0
ed_pd:  dw      0
ed_pa:  dw      0
ed_pb:  dw      0
ed_irq: db      0
ed_budget:
        db      0
ed_len: dw      0
ed_j:   db      0
ed_pos: db      0
ed_started:
        db      0
ed_r:   block   32                          ; R
ed_s:   block   32                          ; S
ed_k:   block   32                          ; k: just after S
ed_fe:                                      ; the sum (X Y Z T), then the work space
ed_X:   block   32
ed_Y:   block   32
ed_Z:   block   32
ed_T:   block   32
ed_E:   block   32
ed_F:   block   32
ed_G:   block   32
ed_H:   block   32
ed_TA:  block   32
ed_TB:  block   32
ed_TC:  block   32
ed_TD:  block   32
ED_W    equ     ed_TA                       ; the half being cut into digits, 17 bytes, before the loop
ed_dig: block   4 * 129                     ; the digits, from bit 0 up: a row a half
ed_end:

ED_CODE         equ ed_code_end - $4000
ED_TABLES       equ ed_key_end - ed_key
ED_RAM          equ ed_end - ed_key_end

        ASSERT  $ <= $5FFC
        block   $5FFC - $, 0
        db      "NXV1"
