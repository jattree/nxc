; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The launcher's screen: Layer 2 at 320x256 in its own ten pages, its memory a column at a time, 256 bytes from the
; top, 32 columns to a page, each mapped at 0x6000 to be drawn in. Copied from INSTALL.NEX's inst_ui.asm (col_map,
; fill_rect, draw_image, draw_logo, draw_text_at, draw_glyph), with one change: the palette is Layer 2's own, each
; index its RGB332 colour, so that a game's picture shows in its own colours, but for 0xFF, made INSTALL.NEX's ivory
; (7, 7, 6), the text's; the art's colours are the indices of the same colours (L_*). Text is Press Start 2P, 8 by
; 8, every glyph one solid colour on one other. Part of nxc.asm's launcher (launch.asm).

L_BLACK         equ $00
L_LIME          equ $bc                     ; #c5f900 as RGB332: 5, 7, 0
L_IVORY         equ $ff                     ; #fff9e6: 7, 7, 6 (the palette's one change)
L_DIM           equ $70                     ; #6d9200: 3, 4, 0
L_RED           equ $e8                     ; #ff4924: 7, 2, (1)
L_DARK          equ $24                     ; #242424: 1, 1, (1)
L_CLEAR         equ $05                     ; the transparent colour: an index no picture makes (no blend of two ULA
                                            ; colours gives 0, 1, 1) and the art never uses, its palette entry made
                                            ; black, so that no pixel is ever transparent and a picture's bright
                                            ; magenta ($E3) shows as itself

ui_init:
        ld      hl,ui_regs
        call    nextregs
        ld      a,(l2_bank)
        ld      e,a
        ld      a,$12
        call    nr_write
        ld      a,$43                       ; the palette: Layer 2's first, from colour 0, each its own RGB332
        ld      e,%00010000
        call    nr_write
        ld      a,$40
        ld      e,0
        call    nr_write
        ld      d,0
.colour:
        ld      a,$44
        ld      e,d
        call    nr_write
        ld      a,d                         ; blue's low bit: either of its two, as the Next's own palette
        and     3
        jr      z,.low
        ld      a,1
.low:   ld      e,a
        ld      a,d
        inc     a
        jr      nz,.put
        ld      e,0                         ; 0xFF: ivory, 7 7 6
.put:   ld      a,$44
        call    nr_write
        inc     d
        jr      nz,.colour
        ld      a,$40                       ; L_CLEAR: black, so that nothing shows it
        ld      e,L_CLEAR
        call    nr_write
        ld      a,$44
        ld      e,0
        call    nr_write
        ld      a,$44
        call    nr_write
        xor     a                           ; NEW's and UPDATED's glow, at its first step
        call    glow_set
        xor     a                           ; all black (each screen draws its own)
        ld      de,0
        call    rect_wide
        ld      a,$69                       ; Layer 2 on, once it is black
        ld      e,$80
        jp      nr_write

ui_regs:
        db      $70,%00010000               ; 320x256, palette offset 0
        db      $16,0                       ; unscrolled
        db      $71,0
        db      $17,0
        db      $1c,1                       ; its clip window, all of it
        db      $18,0
        db      $18,159
        db      $18,0
        db      $18,255
        db      $14,L_CLEAR                 ; transparent: a colour nothing is drawn in,
        db      $4a,0                       ; black round it (the border a TV shows outside the 320x256), as INSTALL.NEX
        db      $15,0                       ; no sprites, the usual order
        db      $6b,0                       ; no tilemap
        db      $68,$80                     ; the ULA off
        db      $ff

; HL: pairs of NextREG and value, ended by $ff.
nextregs:
        ld      bc,NR_SELECT
.reg:   ld      a,(hl)
        inc     hl
        cp      $ff
        ret     z
        out     (c),a
        inc     b
        ld      a,(hl)
        inc     hl
        out     (c),a
        dec     b
        jr      .reg

; Maps the page of Layer 2 that holds column HL (0-319) at 0x6000; H on return: 0x60 + the column within it. A column
; past the screen maps the picture's page, scratch, so that nothing else is ever drawn on.
col_map:
        push    bc
        ld      a,h
        or      a
        jr      z,.in
        dec     a
        jr      nz,.off
        ld      a,l
        cp      320 - 256
        jr      c,.in
.off:   ld      a,(pic_page)
        call    map3
        ld      h,$60
        pop     bc
        ret
.in:    ld      a,l
        rlca
        rlca
        rlca
        and     7
        ld      c,a
        ld      a,h
        add     a,a
        add     a,a
        add     a,a
        or      c
        ld      c,a
        ld      a,(l2_page)
        add     a,c
        call    map3
        ld      a,l
        and     31
        or      $60
        ld      h,a
        pop     bc
        ret

; Fills the rectangle at column (rx), row (ry), (rw) columns wide and (rh) rows high with colour (rc).
fill_rect:
        ld      hl,(rx)
        ld      de,(rw)
.col:   ld      a,d
        or      e
        ret     z
        push    hl
        push    de
        call    col_map
        ld      a,(ry)
        ld      l,a
        ld      a,(rh)
        ld      b,a
        ld      a,(rc)
.row:   ld      (hl),a
        inc     l
        djnz    .row
        pop     de
        pop     hl
        inc     hl
        dec     de
        jr      .col

; A row, D height, E colour: the screen's whole width.
rect_wide:
        ld      hl,0
        ld      bc,320
; HL column, A row, BC width, D height, E colour: fill_rect.
rect:   ld      (rx),hl
        ld      (ry),a
        ld      (rw),bc
        ld      a,d
        ld      (rh),a
        ld      a,e
        ld      (rc),a
        jp      fill_rect

; HL: a picture of install_art.asm or launcher_art.asm, two bits a pixel; DE: its left column; A: its top row; C: its
; colour, for every pixel that is not 0 (they are 0 or 3: one solid colour on black).
draw_image:
        ld      (ix_y),a
        ld      a,c
        ld      (img_col),a
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        ld      (img_w),bc
        ld      a,(hl)
        inc     hl
        ld      (img_h),a
        ex      de,hl                       ; HL: the column, DE: the data
.col:   ld      bc,(img_w)
        ld      a,b
        or      c
        ret     z
        dec     bc
        ld      (img_w),bc
        push    hl
        call    col_map
        ld      a,(ix_y)
        ld      l,a
        ld      a,(img_h)
        ld      b,a
.quad:  ld      a,(de)
        inc     de
        ld      c,4
.pixel: push    af
        and     3
        jr      z,.black
        ld      a,(img_col)
.black: ld      (hl),a
        inc     l
        pop     af
        rrca
        rrca
        dec     b
        jr      z,.done
        dec     c
        jr      nz,.pixel
        jr      .quad
.done:  pop     hl
        inc     hl
        jr      .col

; HL: the logo's left column, A: its top row. Four bits a pixel: 0 black, 1 lime, 2 ivory (install_art.py's logo).
draw_logo:
        ld      (ix_y),a
        ld      de,img_logo
        ex      de,hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        ld      (img_w),bc
        ld      a,(hl)
        inc     hl
        ld      (img_h),a
        ex      de,hl
.col:   ld      bc,(img_w)
        ld      a,b
        or      c
        ret     z
        dec     bc
        ld      (img_w),bc
        push    hl
        call    col_map
        ld      a,(ix_y)
        ld      l,a
        ld      a,(img_h)
        ld      b,a
.pair:  ld      a,(de)
        inc     de
        ld      c,a
        call    .colour
        ld      (hl),a
        inc     l
        dec     b
        jr      z,.done
        ld      a,c
        rrca
        rrca
        rrca
        rrca
        call    .colour
        ld      (hl),a
        inc     l
        djnz    .pair
.done:  pop     hl
        inc     hl
        jr      .col
.colour:
        and     15
        cp      1
        ld      a,L_LIME
        ret     z
        jr      c,.blk
        ld      a,c                         ; (2 low or high: ivory; anything else black)
        ld      a,L_IVORY
        ret
.blk:   xor     a
        ret

; HL: a text; DE: its left column; A: its top row; C: its colour; B: the colour behind it.
draw_text_at:
        ld      (gy),a
        ld      (gx),de
        ld      a,c
        ld      (gfg),a
        ld      a,b
        ld      (gbg),a
        call    txt                         ; (one of part 10's: copied out first)
.char:  ld      a,(hl)
        or      a
        ret     z
        inc     hl
        push    hl
        call    draw_glyph
        pop     hl
        ld      de,(gx)
        ld      a,e
        add     a,8
        ld      e,a
        jr      nc,.same
        inc     d
.same:  ld      (gx),de
        jr      .char

; A: a character at column (gx), row (gy), in colour (gfg) on (gbg); 127 the ellipsis, G_UP to G_RIGHT the pad's
; arrows (pad_art.asm).
draw_glyph:
        cp      127
        ld      de,icon_ellipsis
        jr      z,draw_icon
        jr      nc,.arrow
        cp      32
        jr      nc,.ok
.odd:   ld      a,'?'
.ok:    sub     32
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,art_font
        add     hl,de
        ex      de,hl
        jr      draw_icon
.arrow: cp      G_RIGHT + 1
        jr      nc,.odd
        sub     G_UP
        add     a,a
        add     a,a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,icon_arrows
        add     hl,de
        ex      de,hl
; DE: 8 bytes, a column each, bit 0 the top row, drawn at (gx), (gy) in (gfg) on (gbg).
draw_icon:
        ld      a,(gsplit)                  ; a row the gliding bar covers a part of (launch_touch.asm)
        or      a
        jp      nz,draw_icon_split
        ld      hl,(gx)
        ld      b,8
.col:   push    bc
        push    hl
        call    col_map
        ld      a,(gy)
        ld      l,a
        ld      a,(gfg)
        ld      b,a
        ld      a,(gbg)
        ld      c,a
        ld      a,(de)
        inc     de
        push    de
        ld      d,8
.pixel: rrca
        ld      (hl),c
        jr      nc,.paper
        ld      (hl),b
.paper: inc     l
        dec     d
        jr      nz,.pixel
        pop     de
        pop     hl
        inc     hl
        pop     bc
        djnz    .col
        ret

; DE: an icon, HL its column, A its row, C its colour, B behind it.
icon_at:
        ld      (gx),hl
        ld      (gy),a
        ld      a,c
        ld      (gfg),a
        ld      a,b
        ld      (gbg),a
        jr      draw_icon

; HL: a text with marks (1 lime, 2 ivory, 3 dim, 4 a pad's button to the next mark: black on a lime cap, which
; has a row over its glyphs and a column before them, as they have a blank one after and under); DE its column; A
; its row. On black, from ivory.
draw_marked:
        ld      (gy),a
        ld      (gx),de
        ld      a,L_IVORY
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        call    txt
.char:  ld      a,(hl)
        or      a
        ret     z
        inc     hl
        cp      5
        jr      nc,.glyph
        cp      4
        jr      z,.cap
        push    hl
        ld      hl,mark_colours - 1
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,(hl)
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        pop     hl
        jr      .char
.cap:   push    hl
        ld      bc,1                        ; its width: 8 a glyph to the next mark or the end, and its column
.w:     ld      a,(hl)
        cp      5
        jr      c,.wide
        inc     hl
        ld      a,c
        add     a,8
        ld      c,a
        jr      nc,.w
        inc     b
        jr      .w
.wide:  ld      hl,(gx)
        dec     hl
        ld      a,(gy)
        dec     a
        ld      de,9 << 8 | L_LIME
        call    rect
        ld      a,L_BLACK
        ld      (gfg),a
        ld      a,L_LIME
        ld      (gbg),a
        pop     hl
        jr      .char
.glyph: push    hl
        call    draw_glyph
        pop     hl
        ld      de,(gx)
        ld      a,e
        add     a,8
        ld      e,a
        jr      nc,.same
        inc     d
.same:  ld      (gx),de
        jr      .char
mark_colours:   db      L_LIME, L_IVORY, L_DIM

; The length of the text at HL: BC (to 255). Keeps HL.
str_len:
        push    hl
        call    txt
        ld      bc,0
.c:     ld      a,(hl)
        or      a
        jr      z,.end
        inc     hl
        inc     c
        jr      nz,.c
        dec     c
.end:   pop     hl
        ret

; HL: a text, DE: the column it ends before, A its row, C its colour: drawn to end there, on black.
text_right:
        push    af
        push    bc
        call    str_len
        ex      de,hl                       ; HL: the right, DE: the text
        sla     c                           ; x 8
        rl      b
        sla     c
        rl      b
        sla     c
        rl      b
        or      a
        sbc     hl,bc
        ex      de,hl
        pop     bc
        pop     af
        ld      b,L_BLACK
        jp      draw_text_at

; ---- numbers

; HL in decimal at DE, ended by 0. DE left on the 0.
dec_text:
        push    de
        pop     ix
        ld      e,0                         ; nothing yet
        ld      bc,-10000
        call    .digit
        ld      bc,-1000
        call    .digit
        ld      bc,-100
        call    .digit
        ld      bc,-10
        call    .digit
        ld      e,1
        ld      bc,-1
        call    .digit
        ld      (ix+0),0
        push    ix
        pop     de
        ret
.digit: ld      a,'0' - 1
.sub:   inc     a
        add     hl,bc
        jr      c,.sub
        sbc     hl,bc
        cp      '0'
        jr      nz,.put
        bit     0,e
        ret     z
.put:   ld      e,1
        ld      (ix+0),a
        inc     ix
        ret

; HL = A x DE, its low 16 bits.
mul8:   ld      hl,0
        ld      b,8
.bit:   add     hl,hl
        rla
        jr      nc,.next
        add     hl,de
.next:  djnz    .bit
        ret

; HL = A x DE / BC, the product kept whole (24 bits): BC not 0, and the answer below 65,536.
muldiv: push    bc
        ld      hl,0
        ld      bc,8 << 8                   ; C: the product's top byte
.bit:   add     hl,hl
        rl      c
        rla
        jr      nc,.no
        add     hl,de
        jr      nc,.no
        inc     c
.no:    djnz    .bit
        ex      de,hl
        ld      l,c
        ld      h,b                         ; (0)
        pop     bc
        ld      a,16
.div:   sla     e
        rl      d
        adc     hl,hl
        jr      c,.over
        sbc     hl,bc
        jr      nc,.one
        add     hl,bc
        jr      .next
.over:  or      a
        sbc     hl,bc
.one:   inc     e
.next:  dec     a
        jr      nz,.div
        ex      de,hl
        ret

; HL = HL / DE (DE not 0).
div16:  ld      a,h
        ld      c,l
        ld      hl,0
        ld      b,16
.bit:   sla     c
        rla
        adc     hl,hl
        or      a
        sbc     hl,de
        jr      nc,.one
        add     hl,de
        jr      .next
.one:   inc     c
.next:  djnz    .bit
        ld      h,a
        ld      l,c
        ret
