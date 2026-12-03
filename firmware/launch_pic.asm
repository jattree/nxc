; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The picture drawn: the ULA screen in the picture's page, box-filtered to 160x120 into the frame in Layer 2's own
; colours, byte for byte as tools/nxc_launcher.py's picture: each 8x8 cell becomes 5x5 pixels, each covering 1.6 x
; 1.6 of the cell's, weighted in fifths (64 to a whole pixel); N of 64 is how much of it is ink, and each channel is
; (paper x (64 - N) + ink x N + 32) >> 6, the ULA's levels 0, 5 and 7 (bright), blue kept to its top two bits. A cell
; row at a time is copied to bank 2, as Layer 2 is drawn through the same 0x6000; draw_cells draws a cell row, or
; only some of each cell's five rows (the tape-style reveal, launch_card.asm). Part of nxc.asm's launcher.

pic_draw:
        ld      a,$1f
        ld      (cell_mask),a
        xor     a
        ld      (cell_y),a
.row:   call    cell_row
        call    draw_cells
        ld      a,(cell_y)
        inc     a
        ld      (cell_y),a
        cp      24
        jr      nz,.row
        ret

; The 32 cells of the cell row in CELLROW drawn: of each, the rows of its 5 that cell_mask has (bit 0 the top).
draw_cells:
        xor     a
.cell:  push    af
        call    draw_cell
        pop     af
        inc     a
        cp      32
        jr      nz,.cell
        ret

; Cell row (cell_y) of the picture's page: its 8 lines of 32 bytes, then its 32 attributes, into CELLROW.
cell_row:
        ld      a,(pic_page)
        call    map3
        ld      a,(cell_y)
        ld      c,a
        and     $18                         ; its first line: 0x6000 | (y & 0x18) << 8 | (y & 7) << 5
        or      $60
        ld      h,a
        ld      a,c
        and     7
        rrca
        rrca
        rrca
        ld      l,a
        ld      de,CELLROW
        ld      b,8
.line:  push    bc
        push    hl
        ld      bc,32
        ldir
        pop     hl
        inc     h
        pop     bc
        djnz    .line
        ld      l,c                         ; its attributes: 0x7800 + y x 32
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      bc,$7800
        add     hl,bc
        ld      bc,32
        ldir
        ret

; A: a cell's column. Its 5x5 pixels drawn.
draw_cell:
        ld      (cell_cx),a
        ld      hl,CELLROW                  ; its 8 bytes
        ld      e,a
        ld      d,0
        add     hl,de
        ld      de,cellb
        ld      b,8
.b:     ld      a,(hl)
        ld      (de),a
        inc     de
        ld      a,l
        add     a,32
        ld      l,a
        jr      nc,.bn
        inc     h
.bn:    djnz    .b
        ld      a,(cell_cx)                 ; its attribute: each channel's blend row
        ld      hl,CELLROW + 256
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      c,(hl)
        ld      b,1                         ; the level of a channel on: 1, or bright 2
        bit     6,c
        jr      z,.dim
        inc     b
.dim:   ld      a,c
        rrca                                ; red: ink bit 1, paper bit 4
        call    chan_base
        ld      (cb_r),hl
        ld      a,c
        rrca
        rrca                                ; green: 2 and 5
        call    chan_base
        ld      (cb_g),hl
        ld      a,c                         ; blue: 0 and 3
        call    chan_base
        ld      (cb_b),hl
        ld      a,(cell_cx)                 ; its place: x PIC_X + cx x 5, y PIC_Y + cy x 5
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        ld      l,a
        ld      h,0
        ld      de,PIC_X
        add     hl,de
        ld      (cell_x),hl
        ld      a,(cell_y)
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        add     a,PIC_Y
        ld      (cell_py),a
        xor     a
.kx:    ld      (cell_kx),a
        add     a,high mx_tab               ; each row's share of this column: Mx
        ld      h,a
        ld      de,cellb
        ld      bc,mbuf
        DUP     8
        ld      a,(de)
        ld      l,a
        ld      a,(hl)
        ld      (bc),a
        inc     de
        inc     bc
        EDUP
        ld      hl,mbuf                     ; N of each of its five pixels down
        ld      a,(hl)
        ld      c,a
        add     a,a
        add     a,a
        add     a,c
        ld      b,a                         ; 5 M0
        inc     hl
        ld      a,(hl)
        ld      c,a
        add     a,a
        add     a,c
        add     a,b
        ld      (nbuf),a                    ; + 3 M1
        ld      a,(hl)
        add     a,a
        ld      b,a                         ; 2 M1
        inc     hl
        ld      a,(hl)
        ld      c,a
        add     a,a
        add     a,a
        add     a,c
        add     a,b
        ld      b,a                         ; + 5 M2
        inc     hl
        ld      a,(hl)
        add     a,b
        ld      (nbuf + 1),a                ; + M3
        ld      a,(hl)
        add     a,a
        add     a,a
        ld      b,a                         ; 4 M3
        inc     hl
        ld      a,(hl)
        add     a,a
        add     a,a
        add     a,b
        ld      (nbuf + 2),a                ; + 4 M4
        ld      b,(hl)                      ; M4
        inc     hl
        ld      a,(hl)
        ld      c,a
        add     a,a
        add     a,a
        add     a,c
        add     a,b
        ld      b,a                         ; + 5 M5
        inc     hl
        ld      a,(hl)
        add     a,a
        add     a,b
        ld      (nbuf + 3),a                ; + 2 M6
        ld      a,(hl)
        ld      c,a
        add     a,a
        add     a,c
        ld      b,a                         ; 3 M6
        inc     hl
        ld      a,(hl)
        ld      c,a
        add     a,a
        add     a,a
        add     a,c
        add     a,b
        ld      (nbuf + 4),a                ; + 5 M7
        ld      hl,(cell_x)                 ; its column of Layer 2
        ld      a,(cell_kx)
        add     a,l
        ld      l,a
        jr      nc,.col
        inc     h
.col:   call    col_map
        ld      a,(cell_py)
        ld      l,a
        ld      de,nbuf
        ld      a,(cell_mask)
        ld      (cell_rm),a
        ld      b,5
.ky:    ld      a,(cell_rm)                 ; this row of the five wanted?
        rrca
        ld      (cell_rm),a
        jr      c,.want
        inc     de
        inc     l
        djnz    .ky
        jr      .kyend
.want:  ld      a,(de)
        inc     de
        push    de
        push    hl
        ld      e,a                         ; the pixel: R << 5 | G << 2 | B >> 1
        ld      d,0
        ld      hl,(cb_r)
        add     hl,de
        ld      a,(hl)
        rrca
        rrca
        rrca
        ld      c,a
        ld      hl,(cb_g)
        add     hl,de
        ld      a,(hl)
        add     a,a
        add     a,a
        or      c
        ld      c,a
        ld      hl,(cb_b)
        add     hl,de
        ld      a,(hl)
        srl     a
        or      c
        pop     hl
        ld      (hl),a
        inc     l
        pop     de
        djnz    .ky
.kyend: ld      a,(cell_kx)
        inc     a
        cp      5
        jp      nz,.kx
        ret

; A: the attribute, shifted so that a channel's ink is bit 0 and its paper bit 3; B: the level of on. HL: that
; channel's row of blend_tab, for paper's level x 3 + ink's.
chan_base:
        ld      e,a
        and     1
        jr      z,.ink
        ld      a,b
.ink:   ld      d,a
        ld      a,e
        and     8
        jr      z,.paper
        ld      a,b
.paper: ld      e,a
        add     a,a
        add     a,e
        add     a,d
        ld      l,a
        ld      h,0
        ld      e,a
        ld      d,h
        add     hl,hl                       ; x 65
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      de,blend_tab
        add     hl,de
        ret

; A channel's three bits for each paper level (0, 5, 7) and ink level, then N from 0 to 64.
blend_tab:
lp = 0
        DUP     3
li = 0
        DUP     3
pv = ((lp == 1) & 5) | ((lp == 2) & 7)       ; (a comparison is -1 when true)
iv = ((li == 1) & 5) | ((li == 2) & 7)
n = 0
        DUP     65
        db      (pv * (64 - n) + iv * n + 32) >> 6
n = n + 1
        EDUP
li = li + 1
        EDUP
lp = lp + 1
        EDUP

; Mx: for each of the five columns a cell's 8 pixels make, and each byte of the cell, the weight of its ink in that
; column (fifths: 5 3 | 2 5 1 | 4 4 | 1 5 2 | 3 5, bit 7 first).
        ALIGN   256
mx_tab:
n = 0
        DUP     256
        db      5 * ((n >> 7) & 1) + 3 * ((n >> 6) & 1)
n = n + 1
        EDUP
n = 0
        DUP     256
        db      2 * ((n >> 6) & 1) + 5 * ((n >> 5) & 1) + ((n >> 4) & 1)
n = n + 1
        EDUP
n = 0
        DUP     256
        db      4 * ((n >> 4) & 1) + 4 * ((n >> 3) & 1)
n = n + 1
        EDUP
n = 0
        DUP     256
        db      ((n >> 3) & 1) + 5 * ((n >> 2) & 1) + 2 * ((n >> 1) & 1)
n = n + 1
        EDUP
n = 0
        DUP     256
        db      3 * ((n >> 1) & 1) + 5 * (n & 1)
n = n + 1
        EDUP
