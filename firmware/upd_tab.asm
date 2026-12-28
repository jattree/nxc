; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The table CHECK, PLAN and PLAN2 (parts 6 to 8) keep their facts in, included in each one's MODULE, so each part has
; its own copy: up to PT_MAX entries of 16 bytes, found by a hash. It grows with the release and the card: a data page
; is taken when the first entry in it is made.
;
; An entry: +0 the hash (32 bits) and +4 a second one (16 bits), +6 its type, +7 its flags, +8 and +12 two values.
; upd_dpages: DP_INDEX, the index (HI_SLOTS chains by the hash's low bits: each the number + 1 of its newest entry,
; 0 none) and, after it, the block PLAN hands PLAN2; DP_LINKS and from DP_LINKS2 the links (2 bytes an entry: the next
; of its chain, as in the index); from DP_TABLE the entries, 512 a page.
;
; The part has: d_off, lower, tab_fail (A an E_*: the part's end), hk_a (4 bytes), hk_b (2, straight after it), hk_cs,
; hk_c, pt_slot, pt_i, pf_type and pt_n.

HI_AT           equ $4000                   ; in DP_INDEX: the index,
HI_SLOTS        equ 2048
SH_AT           equ $5e00                   ; and what PLAN hands PLAN2

; Nothing in the table.
tab_init:
        ld      e,DP_INDEX
        call    dp_page
        call    map2
        ld      hl,HI_AT
        ld      de,HI_AT + 1
        ld      bc,HI_SLOTS * 2 - 1
        ld      (hl),0
        ldir
        ld      hl,0
        ld      (pt_n),hl
        jp      d_off

; E: a page's place in upd_dpages. A: the page, taken now if it was not. Keeps HL; page 10 may be at 0x4000 after.
; None left: one of NET's window, which holds nothing between its GETs, while it keeps one; then tab_fail.
dp_page:
        push    hl
        ld      d,0
        ld      hl,upd_dpages
        add     hl,de
        ld      a,(hl)
        or      a
        jr      nz,.had
        call    d_off
        call    page_more                   ; (keeps HL)
        jr      nc,.got
        ld      a,(upd_win)
        cp      2
        ld      a,E_NO_RAM
        jp      c,tab_fail
        ld      a,(upd_win)
        dec     a
        ld      (upd_win),a
        ld      e,a
        push    hl
        ld      hl,upd_win_pages
        add     hl,de
        ld      a,(hl)
        pop     hl
.got:   ld      (hl),a
.had:   pop     hl
        ret

; HL: an entry's number. Its page at 0x4000, HL its place. Keeps BC, DE.
pt_at:  push    de
        ld      a,h                         ; the page: number / 512
        srl     a
        add     a,DP_TABLE
        ld      e,a
        call    dp_page
        call    map2
        ld      a,h
        and     1
        ld      h,a
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        set     6,h                         ; + 0x4000
        pop     de
        ret

; HL: an entry's number. The page of its link at 0x4000, HL the link's place. Keeps BC, DE.
lk_at:  push    de
        ld      a,h                         ; the page: number / 4,096
        and     $f0
        ld      e,DP_LINKS
        jr      z,.page
        rrca
        rrca
        rrca
        rrca
        add     a,DP_LINKS2 - 1
        ld      e,a
.page:  call    dp_page
        call    map2
        ld      a,h
        and     $0f
        ld      h,a
        add     hl,hl
        set     6,h
        pop     de
        ret

; HL: a slot of the index. Its page at 0x4000, HL its place. Keeps BC, DE.
hi_at:  ld      a,(upd_dpages + DP_INDEX)
        call    map2
        add     hl,hl
        set     6,h                         ; (HI_AT)
        ret

; A: a type. Z if the entry of hk_a, hk_b and that type is there: HL its place (its page mapped), pt_i its number.
; NZ if not: pt_slot the chain a new one goes in.
pt_find:
        ld      (pf_type),a
        ld      hl,(hk_a)
        ld      a,h
        and     high (HI_SLOTS - 1)
        ld      h,a
        ld      (pt_slot),hl
        call    hi_at
.link:  ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      e
        jr      z,.none
        dec     de
        ld      (pt_i),de
        ld      h,d
        ld      l,e
        call    pt_at
        push    hl
        push    de
        ld      de,hk_a
        ld      b,6
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        djnz    .cmp
        ld      a,(pf_type)
        cp      (hl)
        jr      nz,.next
        pop     de
        pop     hl
        ret
.next:  pop     hl                          ; its number
        pop     de
        call    lk_at
        jr      .link
.none:  or      1
        ret

; A: a type. After pt_find has not found it: the entry made, its flags and values 0. HL its place, pt_i its
; number. E_NO_RAM if the table is full.
pt_add: ld      (pf_type),a
        ld      hl,(pt_n)
        ld      (pt_i),hl
        ld      a,h
        cp      high (PT_MAX)
        ld      a,E_NO_RAM
        jp      nc,tab_fail
        call    pt_at                       ; (its pages, both, before anything is changed)
        ld      hl,(pt_i)
        call    lk_at
        push    hl
        ld      hl,(pt_slot)                ; the chain's newest is its next, and it the chain's newest
        call    hi_at
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      bc,(pt_i)
        inc     bc
        ld      (pt_n),bc
        ld      (hl),b
        dec     hl
        ld      (hl),c
        ld      hl,(pt_i)
        call    lk_at
        pop     hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      hl,(pt_i)
        call    pt_at
        push    hl
        ex      de,hl
        ld      hl,hk_a
        ld      bc,6
        ldir
        ld      a,(pf_type)
        ld      (de),a
        inc     de
        ld      h,d
        ld      l,e
        ld      (hl),0
        inc     de
        ld      bc,8
        ldir
        pop     hl
        ret

; The type and flags of entry HL (its number): A the type, C the flags, HL its place.
pt_kind:
        call    pt_at
        push    hl
        ld      de,6
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      c,(hl)
        pop     hl
        ret

; ---- the hash of a name

; The hash begun: h x 33 + each byte from 5381 (32 bits), and a second: rotated by 3, each byte XORed in (16 bits).
hash_init:
        ld      hl,5381
        ld      (hk_a),hl
        ld      hl,0
        ld      (hk_a + 2),hl
        ld      (hk_b),hl
        ret

; HL: a text: each character to its 0 added (in lower case, as every hash but T_MARK's). HL at its 0.
hash_text:
        ld      a,(hl)
        or      a
        ret     z
        call    hash_ch
        inc     hl
        jr      hash_text

; HL: a text, B (1 or more) characters of it added. HL after them.
hash_n: ld      a,(hl)
        call    hash_ch
        inc     hl
        djnz    hash_n
        ret

; A: a character added, in lower case unless hk_cs. Keeps BC, DE, HL.
hash_ch:
        push    hl
        push    de
        push    bc
        ld      c,a
        ld      a,(hk_cs)
        or      a
        ld      a,c
        call    z,lower
        ld      (hk_c),a
        ld      hl,(hk_b)
        ld      b,3
.r:     add     hl,hl
        jr      nc,.r0
        inc     l
.r0:    djnz    .r
        xor     l
        ld      l,a
        ld      (hk_b),hl
        ld      hl,(hk_a)
        ld      de,(hk_a + 2)
        ld      b,5
.sh:    add     hl,hl
        rl      e
        rl      d
        djnz    .sh
        ld      bc,(hk_a)
        add     hl,bc
        ex      de,hl
        ld      bc,(hk_a + 2)
        adc     hl,bc
        ex      de,hl
        ld      a,(hk_c)
        ld      c,a
        ld      b,0
        add     hl,bc
        jr      nc,.n
        inc     de
.n:     ld      (hk_a),hl
        ld      (hk_a + 2),de
        pop     bc
        pop     de
        pop     hl
        ret

