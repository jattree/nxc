; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The panel's motion and cards (tools/nxc_launcher.py has the rules): the tape-style reveal of a picture, the card
; for a game with no picture, the counts ticked up when the launcher opens, the glow of NEW and UPDATED, and the
; Fogjaw ident on start. One thing moves at a time, in the foreground: the interrupt only counts frames. Part of
; nxc.asm's launcher (launch.asm), bank 0.

S_RED           equ $a0                     ; loading stripes: the ULA's red, cyan, blue and yellow as RGB332
S_CYAN          equ $16
S_BLUE          equ $02
S_YELLOW        equ $b4
TWO_COLOUR      equ $38                     ; the bitmap before its attributes: black ink on white paper
PILOT_FRAMES    equ 10
LINES_A_FRAME   equ 4
RAPID_ROWS      equ 6                       ; character rows a frame after a rapid move (else 1)
CARD_X          equ PIC_X + 6
CARD_TEXT_X     equ PIC_X + 44
CARD_COLS       equ 13
CARD_FILE_COLS  equ 18
CARD_FILES_Y    equ PIC_Y + 62
CARD_FILE_ROWS  equ 6
ST_NEEDED       equ 0                       ; what a card says
ST_READY        equ 1
ST_CHECKING     equ 2
COUNT_FRAMES    equ 20
COUNT_HOLD      equ 50
COUNT_END_X     equ PIC_X + 68              ; the counts end before this column
COUNT_LABEL_X   equ PIC_X + 76
G_NEW           equ $b9                     ; NEW's and UPDATED's own palette entries (no picture makes them)
G_UPD           equ $f9
IDENT_FRAMES    equ 100
IDENT_X         equ 108                     ; the ident's logo at its own size (IDENT_LOGO_W) and GAMES: 104 x 88
IDENT_Y         equ 36
RING            equ 10                      ; the ring round it where the stripes run
RING_X          equ IDENT_X - RING
RING_Y          equ IDENT_Y - RING
RING_W          equ 104 + 2 * RING
RING_H          equ 88 + 2 * RING
OPT_IDENT       equ 1                       ; opts
OPT_INTRO       equ 2

; ---- loading stripes

; A: 0 the pilot (red and cyan bands, rolling), 1 data (blue and yellow, 1 to 4 rows each at random); B: rows.
; STRIPES: each row's colour.
stripes_make:
        ld      hl,STRIPES
        or      a
        jr      nz,.data
        ld      a,(st_roll)
        add     a,3
        ld      (st_roll),a
        ld      c,a
.pilot: ld      a,c
        and     8
        ld      a,S_RED
        jr      z,.p
        ld      a,S_CYAN
.p:     ld      (hl),a
        inc     hl
        inc     c
        djnz    .pilot
        ret
.data:  ld      c,1
        ld      e,S_BLUE
.d:     dec     c
        jr      nz,.put
        call    rnd
        and     3
        inc     a
        ld      c,a
        ld      a,e
        xor     S_BLUE ^ S_YELLOW
        ld      e,a
.put:   ld      (hl),e
        inc     hl
        djnz    .d
        ret

; A: a random byte (an 8-bit LFSR). Keeps the rest.
rnd:    ld      a,(st_seed)
        add     a,a
        jr      nc,.n
        xor     $1d
.n:     ld      (st_seed),a
        ret

; STRIPES' rows (st_y) to (st_y) + (st_h) - 1, those not 0, drawn at screen rows (st_org) + each, across columns HL
; to HL + BC - 1: a page of Layer 2 at a time, a row of it with one run of writes.
paint_rows:
.group: ld      a,b
        or      c
        ret     z
        ld      a,l                         ; the page's columns from HL: 32 - HL mod 32, at most BC
        and     31
        neg
        add     a,32
        ld      e,a
        ld      a,b
        or      a
        jr      nz,.n
        ld      a,c
        cp      e
        jr      nc,.n
        ld      e,a
.n:     ld      d,0
        ld      (st_n),de
        push    hl
        push    bc
        call    col_map
        ld      a,h
        ld      (st_hi),a
        ld      hl,unrolled_end             ; the writes entered 2 bytes a column before their end
        ld      de,(st_n)
        or      a
        sbc     hl,de
        sbc     hl,de
        push    hl
        pop     ix
        ld      a,(st_y)
        ld      e,a
        ld      a,(st_h)
        ld      b,a
.row:   ld      d,0
        ld      hl,STRIPES
        add     hl,de
        ld      a,(hl)
        or      a
        jr      z,.next
        ld      c,a
        ld      a,(st_org)
        add     a,e
        ld      l,a
        ld      a,(st_hi)
        ld      h,a
        ld      a,c
        call    .go
.next:  inc     e
        djnz    .row
        pop     bc
        pop     hl
        ld      de,(st_n)
        add     hl,de
        ld      a,c
        sub     e
        ld      c,a
        ld      a,b
        sbc     a,d
        ld      b,a
        jr      .group
.go:    jp      (ix)
        DUP     32
        ld      (hl),a
        inc     h
        EDUP
unrolled_end:
        ret

; ---- the tape-style reveal

; The screen in the picture's page, revealed from the start: the pilot's stripes, the bitmap in two colours a pixel
; line at a time in a tape's order, then the attributes a character row at a time. After a rapid move, the rows in
; their own colours at once, RAPID_ROWS a frame. A frame's work at a time (reveal_step).
reveal_begin:
        xor     a
        ld      (rv_attr),a
        ld      hl,rv_done                  ; no row of pixels loaded
        ld      de,rv_done + 1
        ld      bc,PIC_H - 1
        ld      (hl),a
        ldir
        ld      a,(rapid)
        or      a
        ld      a,PILOT_FRAMES
        ld      b,0
        jr      z,.slow
        xor     a
        ld      b,192
.slow:  ld      (rv_pilot),a
        ld      a,b
        ld      (rv_line),a
        ld      a,(frames)
        ld      (rv_t),a
        ld      a,PS_REVEAL
        ld      (pic_state),a
        ret

reveal_step:
        ld      a,(frames)
        ld      hl,rv_t
        cp      (hl)
        ret     z                           ; once a frame
        ld      (hl),a
        ld      a,(rv_pilot)
        or      a
        jr      z,.lines
        dec     a
        ld      (rv_pilot),a
        xor     a                           ; red and cyan over it all
        jr      .stripes
.lines: ld      a,(rv_line)
        cp      192
        jr      nc,.attrs
        ld      b,LINES_A_FRAME
.l:     push    bc
        call    reveal_line
        pop     bc
        djnz    .l
        ld      a,1                         ; blue and yellow in the rows still to come
.stripes:
        ld      b,PIC_H
        call    stripes_make
        ld      hl,STRIPES                  ; the rows loaded left as they are
        ld      de,rv_done
        ld      b,PIC_H
.keep:  ld      a,(de)
        or      a
        jr      z,.k
        ld      (hl),0
.k:     inc     hl
        inc     de
        djnz    .keep
        xor     a
        ld      (st_y),a
        ld      a,PIC_H
        ld      (st_h),a
        ld      a,PIC_Y
        ld      (st_org),a
        ld      hl,PIC_X
        ld      bc,PIC_W
        jp      paint_rows
.attrs: ld      a,(rapid)
        or      a
        ld      b,1
        jr      z,.a
        ld      b,RAPID_ROWS
.a:     ld      a,(rv_attr)
        cp      24
        jr      nc,.done
        ld      (cell_y),a
        inc     a
        ld      (rv_attr),a
        push    bc
        ld      a,$1f
        ld      (cell_mask),a
        call    cell_row
        call    draw_cells
        pop     bc
        djnz    .a
        ret
.done:  jp      show_after                  ; the picture shown: then its clip, if it has one

; The next pixel line of the bitmap, in a tape's order (rv_line: the third in bits 6-7, the line in a character row
; in 3-5, the row in the third in 0-2). If it is the last a row of a cell's five pixels is made of, that row of its
; character row drawn in two colours from the lines so far, and marked loaded.
reveal_line:
        ld      a,(rv_line)
        cp      192
        ret     nc
        ld      c,a
        inc     a
        ld      (rv_line),a
        ld      a,c
        rrca
        rrca
        rrca
        and     7
        ld      (rv_p),a
        ld      e,a
        ld      d,0
        ld      hl,row_done_tab
        add     hl,de
        ld      a,(hl)
        cp      5
        ret     nc                          ; it completes no row of pixels
        ld      (rv_k),a
        ld      b,a                         ; that row alone: 1 << k
        inc     b
        ld      a,1
        jr      .s
.sh:    add     a,a
.s:     djnz    .sh
        ld      (cell_mask),a
        ld      a,c                         ; the character row: third x 8 + row in it
        and     7
        ld      b,a
        ld      a,c
        rrca
        rrca
        rrca
        and     $18
        or      b
        ld      (cell_y),a
        call    cell_row
        ld      a,(rv_p)                    ; the lines after it not loaded: paper
        inc     a
        cp      8
        jr      z,.attr
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,CELLROW
        add     hl,de
.zero:  ld      (hl),0
        inc     hl
        ld      a,l
        cp      low (CELLROW + 256)
        jr      nz,.zero
        ld      a,h
        cp      high (CELLROW + 256)
        jr      nz,.zero
.attr:  ld      hl,CELLROW + 256
        ld      b,32
.t:     ld      (hl),TWO_COLOUR
        inc     hl
        djnz    .t
        call    draw_cells
        ld      a,(cell_y)                  ; its row of pixels loaded: y x 5 + k
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        ld      hl,rv_k
        add     a,(hl)
        ld      e,a
        ld      d,0
        ld      hl,rv_done
        add     hl,de
        ld      (hl),1
        ret

row_done_tab:   db      $ff, 0, $ff, 1, 2, $ff, 3, 4

; ---- the card

; A: what it says (ST_*). The card in the frame for the game in LINE: its initial big, its title and publisher beside
; it, a rule, then what it says, and for a game not ready (ITEMS, NEEDS) the files it needs.
draw_card:
        ld      (card_st),a
        call    pic_blank
        ld      a,F_TITLE
        call    field
        call    initial_of
        ld      hl,CARD_X
        ld      (gx),hl
        ld      c,a
        ld      a,PIC_Y + 6
        ld      (gy),a
        ld      a,4
        ld      (gscale),a
        ld      a,L_LIME
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        ld      a,c
        call    big_glyph
        ld      a,F_TITLE
        call    field
        ld      a,CARD_COLS
        call    split_line                  ; SBUF its first line, LBUF the rest
        ld      hl,SBUF
        ld      a,PIC_Y + 7
        call    .text
        ld      a,(LBUF)
        or      a
        jr      z,.pub
        ld      hl,LBUF
        ld      a,CARD_COLS
        call    shorten
        ld      hl,SBUF
        ld      a,PIC_Y + 16
        call    .text
.pub:   ld      a,F_PUBLISHER
        call    field
        ld      a,CARD_COLS
        call    publisher_line
        ld      hl,SBUF
        ld      de,CARD_TEXT_X
        ld      a,PIC_Y + 28
        ld      bc,L_DIM
        call    draw_text_at
        ld      hl,CARD_X                   ; a rule
        ld      a,PIC_Y + 44
        ld      bc,PIC_W - 12
        ld      de,1 << 8 | L_DIM
        call    rect
        ld      a,(card_st)                 ; what it says
        ld      hl,t_game_needed
        ld      c,L_RED
        or      a
        jr      z,.say
        ld      hl,t_ready_play
        ld      c,L_LIME
        dec     a
        jr      z,.say
        ld      hl,t_checking_pic
        ld      c,L_IVORY
.say:   ld      de,CARD_X
        ld      a,PIC_Y + 50
        ld      b,L_BLACK
        call    draw_text_at
        ld      a,(card_st)
        or      a
        ret     nz
        jp      needs_walk
.text:  ld      de,CARD_TEXT_X
        ld      bc,L_IVORY
        jp      draw_text_at

; HL: a title. A: its first letter or digit, in capitals; ? with none.
initial_of:
        ld      a,(hl)
        or      a
        jr      z,.none
        inc     hl
        call    upper
        cp      '0'
        jr      c,initial_of
        cp      '9' + 1
        ret     c
        cp      'A'
        jr      c,initial_of
        cp      'Z' + 1
        ret     c
        jr      initial_of
.none:  ld      a,'?'
        ret

; A: a character, drawn at (gx), (gy), each pixel (gscale) square: (gfg) on (gbg).
big_glyph:
        sub     32
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,art_font
        add     hl,de
        ex      de,hl                       ; DE: its 8 columns, bit 0 the top
        ld      hl,(gx)
        ld      b,8
.col:   push    bc
        ld      a,(gscale)
        ld      b,a
.rep:   push    bc
        push    hl
        call    col_map
        ld      a,(gy)
        ld      l,a
        ld      a,(de)
        ld      c,8
.bit:   rrca
        push    af
        ld      a,(gfg)
        jr      c,.ink
        ld      a,(gbg)
.ink:   ld      b,a
        ld      a,(gscale)
.px:    ld      (hl),b
        inc     l
        dec     a
        jr      nz,.px
        pop     af
        dec     c
        jr      nz,.bit
        pop     hl
        inc     hl
        pop     bc
        djnz    .rep
        inc     de
        pop     bc
        djnz    .col
        ret

; HL: a text, drawn from (gx), (gy) as big_glyph draws.
big_text:
        ld      a,(hl)
        or      a
        ret     z
        inc     hl
        push    hl
        call    big_glyph
        ld      a,(gscale)                  ; (gx) past it
        add     a,a
        add     a,a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,(gx)
        add     hl,de
        ld      (gx),hl
        pop     hl
        jr      big_text

; HL: a number; DE: the column it ends before; A: its top row. In the count's big digits, lime on black.
big_number:
        ld      (bn_y),a
        ld      (bn_x),de
        ld      de,num_buf
        call    dec_text
        ld      hl,(bn_x)                   ; its left: the end less every digit's width
        ld      de,num_buf
.w:     ld      a,(de)
        or      a
        jr      z,.d
        inc     de
        push    de
        push    hl
        call    digit_image
        ld      e,(hl)
        ld      d,0
        pop     hl
        or      a
        sbc     hl,de
        pop     de
        jr      .w
.d:     ld      (bn_x),hl
        ld      hl,num_buf
.digit: ld      a,(hl)
        or      a
        ret     z
        inc     hl
        push    hl
        call    digit_image
        ld      e,(hl)
        ld      d,0
        push    de
        ld      de,(bn_x)
        ld      a,(bn_y)
        ld      c,L_LIME
        call    draw_image
        pop     de
        ld      hl,(bn_x)
        add     hl,de
        ld      (bn_x),hl
        pop     hl
        jr      .digit

; ---- the counts when the launcher opens

; The panel while they run: black, the first count's label.
intro_panel:
        call    pic_blank
        ld      hl,(frames)
        ld      (intro_tk),hl
        xor     a
        ld      (intro_k),a
        ld      hl,$ffff
        ld      (intro_v),hl
        jp      intro_label

; The counts ticked up, one after another, COUNT_FRAMES each, then held COUNT_HOLD; then the cursor's panel.
intro_step:
        ld      a,(intro_k)
        cp      4
        jr      nc,.hold
        ld      hl,(frames)
        ld      de,(intro_tk)
        or      a
        sbc     hl,de                       ; frames into this count
        ld      a,h
        or      a
        jr      nz,.whole
        ld      a,l
        cp      COUNT_FRAMES
        jr      nc,.whole
        push    af
        call    intro_value
        pop     af
        ld      bc,COUNT_FRAMES
        call    muldiv                      ; value x frames / COUNT_FRAMES
        jr      .show
.whole: call    intro_value
        ex      de,hl
        call    .show
        ld      hl,intro_k
        inc     (hl)
        ld      hl,(intro_tk)
        ld      de,COUNT_FRAMES
        add     hl,de
        ld      (intro_tk),hl
        ld      hl,$ffff
        ld      (intro_v),hl
        ld      a,(intro_k)
        cp      4
        ret     nc
        jp      intro_label
.show:  ld      de,(intro_v)                ; drawn if it is another
        or      a
        sbc     hl,de
        add     hl,de
        ret     z
        ld      (intro_v),hl
        push    hl
        ld      a,(frames)                  ; begun just after a frame's tick, so that the clear and the digits are
        ld      b,a                         ; done well inside one frame and the count is never shown blank
.sync:  ld      a,(frames)
        cp      b
        jr      z,.sync
        call    intro_y
        push    af
        ld      hl,PIC_X
        ld      bc,COUNT_END_X + 2 - PIC_X
        ld      de,DIGIT_H << 8 | L_BLACK
        call    rect
        pop     af
        pop     hl
        push    hl                          ; five digits, up to 70 pixels, end 2 further right: clear of the frame
        ld      de,-10000
        add     hl,de
        pop     hl
        ld      de,COUNT_END_X
        jp      nc,big_number
        ld      de,COUNT_END_X + 2
        jp      big_number
.hold:  ld      hl,(frames)
        ld      de,(intro_tk)
        or      a
        sbc     hl,de
        ld      de,COUNT_HOLD
        sbc     hl,de
        ret     c
; The counts' end (or a key): the cursor's panel.
intro_stop:
        xor     a
        ld      (intro_on),a
        jp      draw_panel

; DE: count intro_k's value (cat_games, cat_patches, cat_enhanced, cat_cheats).
intro_value:
        ld      a,(intro_k)
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,cat_games
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ret

; A: count intro_k's top row, PIC_Y + 8 + 28 k.
intro_y:
        ld      a,(intro_k)
        add     a,a
        add     a,a
        ld      b,a
        add     a,a
        add     a,a
        add     a,a
        sub     b
        add     a,PIC_Y + 8
        ret

; Count intro_k's label: one line by the middle of its digits, or two lines by them.
intro_label:
        ld      hl,t_count_labels
        ld      a,(intro_k)
        or      a
        jr      z,.at
        ld      b,a
.skip:  push    bc
        call    .past
        call    .past
        pop     bc
        djnz    .skip
.at:    push    hl
        call    .past
        ld      c,(hl)                      ; a second line?
        pop     hl
        call    intro_y
        inc     c
        dec     c
        jr      nz,.two
        add     a,(DIGIT_H - 8) / 2
        jr      .line
.two:   push    af
        call    .line
        inc     hl
        pop     af
        add     a,9
.line:  ld      de,COUNT_LABEL_X
        ld      bc,L_IVORY
        jp      draw_text_at
.past:  ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.past
        ret

; ---- NEW and UPDATED glow

; Their entries stepped on, a step every 4 frames, 8 up and 8 down.
glow_tick:
        ld      a,(frames)
        rrca
        rrca
        and     15
        ld      hl,glow_at
        cp      (hl)
        ret     z
        ld      (hl),a
; A: a step, 0 to 15: both entries set to it.
glow_set:
        cp      8
        jr      c,.up
        cpl
        and     15
.up:    add     a,a
        ld      e,a
        ld      d,0
        push    de
        ld      hl,glow_new
        add     hl,de
        ld      a,G_NEW
        call    .put
        pop     de
        ld      hl,glow_upd
        add     hl,de
        ld      a,G_UPD
.put:   ld      e,a
        ld      a,$40
        call    nr_write
        ld      e,(hl)
        ld      a,$44
        call    nr_write
        inc     hl
        ld      e,(hl)
        ld      a,$44
        jp      nr_write

; RGB333 as the palette takes it: RRRGGGBB, then blue's last bit.
        MACRO   RGB333 r, g, b
        db      (r << 5) | (g << 2) | (b >> 1), b & 1
        ENDM
glow_new:
        RGB333  5, 7, 0
        RGB333  5, 7, 0
        RGB333  5, 7, 1
        RGB333  6, 7, 1
        RGB333  6, 7, 2
        RGB333  6, 7, 3
        RGB333  7, 7, 3
        RGB333  7, 7, 4
glow_upd:
        RGB333  5, 5, 4
        RGB333  5, 5, 4
        RGB333  6, 6, 4
        RGB333  6, 6, 5
        RGB333  7, 7, 5
        RGB333  7, 7, 6
        RGB333  7, 7, 6
        RGB333  7, 7, 7

; ---- the Fogjaw ident

; The ident on a black screen: its logo, drawn at that size, and GAMES under it in the font, each letter under the
; picture's own. ident_tick runs it on.
ident_start:
        ld      a,(opts)
        and     OPT_IDENT
        ret     z
        ld      hl,IDENT_X
        ld      a,IDENT_Y
        call    logo_runs
        ld      a,1
        ld      (gscale),a
        ld      a,L_IVORY
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        ld      a,IDENT_Y + IDENT_GAMES_Y
        ld      (gy),a
        ld      hl,ident_games_x
        ld      de,t_games_caps
.games: ld      a,(de)
        or      a
        jr      z,.drawn
        push    de
        push    hl
        ld      c,(hl)
        ld      b,0
        ld      hl,IDENT_X
        add     hl,bc
        ld      (gx),hl
        call    big_glyph
        pop     hl
        pop     de
        inc     hl
        inc     de
        jr      .games
.drawn:
        ld      a,1
        ld      (ident_on),a
        ld      (ident_shown),a
        ld      hl,(frames)
        ld      (ident_t0),hl
        ld      a,$ff
        ld      (ident_last),a
        call    scan_keys
        ld      (ident_held),a
        ret

; The ident on, once a frame: stripes round it for a moment, its end after IDENT_FRAMES, or a key (not one held
; from the start) ends it at once.
ident_tick:
        ld      a,(ident_on)
        or      a
        ret     z
        call    scan_keys
        or      a
        jr      nz,.key
        ld      (ident_held),a              ; all let go
        jr      .time
.key:   ld      hl,ident_held
        cp      (hl)
        jr      nz,ident_stop
.time:  ld      hl,(frames)
        ld      de,(ident_t0)
        or      a
        sbc     hl,de
        ld      a,h
        or      a
        jr      nz,ident_stop
        ld      a,l
        cp      IDENT_FRAMES
        jr      nc,ident_stop
        ld      hl,ident_last
        cp      (hl)
        ret     z
        ld      (hl),a
        cp      IDENT_DATA_END
        jr      nc,ring_black
        cp      IDENT_PILOT
        ret     c
        cp      IDENT_DATA
        ld      a,0
        jr      c,.paint
        inc     a
.paint: ld      b,RING_H
        call    stripes_make
        ld      a,1
        ld      (ident_ring),a
        ld      a,RING_Y
        ld      (st_org),a
        ld      hl,RING_X                   ; its four sides
        ld      bc,RING_W
        xor     a
        ld      d,RING
        call    .side
        ld      hl,RING_X
        ld      bc,RING_W
        ld      a,RING_H - RING
        ld      d,RING
        call    .side
        ld      hl,RING_X
        ld      bc,RING
        ld      a,RING
        ld      d,RING_H - 2 * RING
        call    .side
        ld      hl,RING_X + RING_W - RING
        ld      bc,RING
        ld      a,RING
        ld      d,RING_H - 2 * RING
.side:  ld      (st_y),a
        ld      a,d
        ld      (st_h),a
        jp      paint_rows
IDENT_PILOT     equ 8
IDENT_DATA      equ 28
IDENT_DATA_END  equ 48

; The ident over: the ring black again.
ident_stop:
        xor     a
        ld      (ident_on),a
; The ring black, if stripes were drawn in it.
ring_black:
        ld      a,(ident_ring)
        or      a
        ret     z
        xor     a
        ld      (ident_ring),a
        ld      hl,RING_X
        ld      a,RING_Y
        ld      bc,RING_W
        ld      de,RING << 8 | L_BLACK
        call    rect
        ld      hl,RING_X
        ld      a,RING_Y + RING_H - RING
        ld      bc,RING_W
        ld      de,RING << 8 | L_BLACK
        call    rect
        ld      hl,RING_X
        ld      a,RING_Y + RING
        ld      bc,RING
        ld      de,(RING_H - 2 * RING) << 8 | L_BLACK
        call    rect
        ld      hl,RING_X + RING_W - RING
        ld      a,RING_Y + RING
        ld      bc,RING
        ld      de,(RING_H - 2 * RING) << 8 | L_BLACK
        jp      rect

; The ident run to its end (or a key), a frame at a time.
ident_wait:
        ld      a,(ident_on)
        or      a
        ret     z
        ld      a,(frames)                  ; the next frame
.frame: ld      hl,frames
        cp      (hl)
        jr      z,.frame
        call    ident_tick
        jr      ident_wait

; HL: a column, A: a row. The ident's logo there (launcher_art.asm's img_logo_ident: a column at a time, a byte a run,
; its colour in bits 6 and 7, 0 black, 1 lime, 2 ivory, and its length below).
logo_runs:
        ld      (ix_y),a
        ld      de,img_logo_ident
        ld      a,IDENT_LOGO_W
.col:   push    af
        push    hl
        call    col_map
        ld      a,(ix_y)
        ld      l,a
        ld      c,IDENT_LOGO_H              ; rows left
.run:   ld      a,(de)
        inc     de
        push    de
        ld      d,a
        and     63
        ld      b,a                         ; its length
        ld      a,c
        sub     b
        ld      c,a
        ld      a,d
        rlca
        rlca
        and     3
        call    draw_logo.colour
        pop     de
.px:    ld      (hl),a
        inc     l
        djnz    .px
        ld      a,c
        or      a
        jr      nz,.run
        pop     hl
        inc     hl
        pop     af
        dec     a
        jr      nz,.col
        ret
