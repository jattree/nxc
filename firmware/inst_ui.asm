; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX's screen: Layer 2 at 320x256, 256 colours, in Fogjaw's look (black, lime, ivory), with the art of
; install_art.asm. Its memory is a column at a time, 256 bytes from the top, an 8K page holding 32 columns; each is
; mapped at 0x6000 to be drawn in. Text is Press Start 2P, 8 by 8, in a window of character cells: putc, newline and
; the routines on them keep the same rows and columns the ULA's text had, so that the tests read them the same way.
; Part of install.asm.

; ---- Layer 2

ui_init:
        ld      hl,ui_regs
        call    nextregs
        ld      bc,NR_SELECT                ; the palette: Layer 2's first, from colour 0
        ld      a,$43
        out     (c),a
        inc     b
        ld      a,%00010000
        out     (c),a
        dec     b
        ld      a,$40
        out     (c),a
        inc     b
        xor     a
        out     (c),a
        dec     b
        ld      a,$44
        out     (c),a
        inc     b
        ld      hl,art_palette
        ld      d,ART_COLOURS * 2
.colour:
        ld      a,(hl)
        out     (c),a
        inc     hl
        dec     d
        jr      nz,.colour
        jp      cls

ui_regs:
        db      $12,L2_BANK                 ; Layer 2 from bank 13
        db      $70,%00010000               ; 320x256, palette offset 0
        db      $16,0                       ; unscrolled
        db      $71,0
        db      $17,0
        db      $1c,1                       ; its clip window, all of it
        db      $18,0
        db      $18,159
        db      $18,0
        db      $18,255
        db      $14,$e3                     ; transparent: a colour the art does not use
        db      $4a,0                       ; black round it
        db      $15,0                       ; no sprites, the usual order
        db      $6b,0                       ; no tilemap
        db      $68,$80                     ; the ULA off
        db      $69,$80                     ; Layer 2 on
        db      $ff

; HL: pairs of NextREG and value, ended by $ff.
nextregs:
        ld      bc,NR_SELECT
.reg:
        ld      a,(hl)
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

; Maps the page of Layer 2 that holds column HL (0-319) at 0x6000; H on return: 0x60 + the column within it.
col_map:
        push    bc
        ld      a,l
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
        add     a,L2_PAGE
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
.col:
        ld      a,d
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
.row:
        ld      (hl),a
        inc     l
        djnz    .row
        pop     de
        pop     hl
        inc     hl
        dec     de
        jr      .col

; The whole screen black, the header, the rule and the credits: the frame each screen has.
cls:
        ld      hl,0
        ld      (rx),hl
        ld      hl,320
        ld      (rw),hl
        xor     a
        ld      (ry),a
        ld      (rc),a
        ld      (rh),a                      ; (256 rows: djnz from 0)
        call    fill_rect
        ld      hl,LOGO_X                   ; the Fogjaw logo, small
        ld      a,LOGO_Y
        call    draw_logo
        ld      hl,t_logo_games             ; and its GAMES, in the font: the picture's own was too small to read
        ld      de,LOGO_X + LOGO_GAMES_X
        ld      a,LOGO_Y + LOGO_GAMES_Y
        ld      c,C_IVORY
        call    draw_text_at
        ld      hl,img_title                ; .nxc
        ld      de,TITLE_X
        ld      a,TITLE_Y
        ld      c,R_LIME
        call    draw_image
        ld      hl,RULE_X                   ; a lime rule under the header
        ld      (rx),hl
        ld      hl,RULE_W
        ld      (rw),hl
        ld      a,RULE_Y
        ld      (ry),a
        ld      a,2
        ld      (rh),a
        ld      a,C_LIME
        ld      (rc),a
        call    fill_rect
        ld      a,FOOT_RULE_Y               ; and a dim one over the credits
        ld      (ry),a
        ld      a,1
        ld      (rh),a
        ld      a,C_DIM
        ld      (rc),a
        call    fill_rect
        ld      hl,t_credit1                ; the credits, in the font, centred
        ld      de,160 - (t_credit2 - t_credit1 - 1) * 4
        ld      a,CREDITS_Y
        ld      c,C_IVORY
        call    draw_text_at
        ld      hl,t_credit2
        ld      de,160 - (t_credit_end - t_credit2 - 1) * 4
        ld      a,CREDITS_Y + LINE_H
        ld      c,C_IVORY
        call    draw_text_at
        ld      hl,s_subtitle               ; under the title
        ld      de,TITLE_X + 2
        ld      a,SUBTITLE_Y
        ld      c,C_IVORY
        call    draw_text_at
        jp      log_window

; ---- pictures

; HL: a picture of install_art.asm, two bits a pixel; DE: its left column; A: its top row; C: the first colour of
; the ramp its four levels are drawn in.
draw_image:
        ld      (ix_y),a
        ld      a,c
        ld      (img_ramp),a
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        ld      (img_w),bc
        ld      a,(hl)
        inc     hl
        ld      (img_h),a
        ex      de,hl                       ; HL: the column, DE: the data
.col:
        ld      bc,(img_w)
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
.quad:
        ld      a,(de)
        inc     de
        ld      c,4
.pixel:
        push    af
        and     3
        push    hl
        ld      hl,img_ramp
        add     a,(hl)
        pop     hl
        ld      (hl),a
        inc     l
        pop     af
        rrca
        rrca
        dec     b
        jr      z,.done
        dec     c
        jr      nz,.pixel
        jr      .quad
.done:
        pop     hl
        inc     hl
        jr      .col

; HL: the logo's left column, A: its top row. Four bits a pixel, its colours from R_LOGO.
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
.col:
        ld      bc,(img_w)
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
.pair:
        ld      a,(de)
        inc     de
        ld      c,a
        and     15
        add     a,R_LOGO
        ld      (hl),a
        inc     l
        dec     b
        jr      z,.done
        ld      a,c
        rrca
        rrca
        rrca
        rrca
        and     15
        add     a,R_LOGO
        ld      (hl),a
        inc     l
        djnz    .pair
.done:
        pop     hl
        inc     hl
        jr      .col

; ---- text drawn where it is put (not the window's): the menu's and the progress's

; HL: a text; DE: its left column; A: its top row; C: its colour. On black.
draw_text_at:
        ld      (gy),a
        ld      (gx),de
        ld      a,c
        ld      (gfg),a
        xor     a
        ld      (gbg),a
.char:
        ld      a,(hl)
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
.same:
        ld      (gx),de
        jr      .char

; A: a character at column (gx), row (gy), in colour (gfg) on (gbg).
draw_glyph:
        cp      32
        jr      c,.odd
        cp      127
        jr      c,.ok
.odd:
        ld      a,'?'
.ok:
        sub     32
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,art_font
        add     hl,de
        ex      de,hl                       ; DE: its columns
        ld      hl,(gx)
        ld      b,8
.col:
        push    bc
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
.pixel:
        rrca
        ld      (hl),c
        jr      nc,.paper
        ld      (hl),b
.paper:
        inc     l
        dec     d
        jr      nz,.pixel
        pop     de
        pop     hl
        inc     hl
        pop     bc
        djnz    .col
        ret

; ---- the text window: the log of a job, or the menu's lines

; The log's window: the middle of the screen, cleared.
log_window:
        ld      hl,LOG_X
        ld      (win_x),hl
        ld      a,LOG_Y
        ld      (win_y),a
        ld      a,LOG_ROWS
        ld      (win_rows),a
        xor     a
        ld      (cur_row),a
        ld      (cur_col),a
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ret

; A window of text: HL its left column, A its top row; one row high and as wide as the window can be, the cursor at
; its start. What is printed there goes to the transcript the tests read like any other line.
win_at:
        ld      (win_x),hl
        ld      (win_y),a
        ld      a,1
        ld      (win_rows),a
        xor     a
        ld      (cur_row),a
        ld      (cur_col),a
        ret

; Prints the character in A at the cursor, 10 for a new line. A line is wrapped when the next character comes.
putc:
        cp      10
        jr      z,newline
        push    hl
        push    de
        push    bc
        push    af
        ld      a,(cur_col)
        cp      COLS
        call    nc,newline
        ld      a,(cur_col)                 ; its column: win_x + 8 x col
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,(win_x)
        add     hl,de
        ld      (gx),hl
        ld      a,(cur_row)                 ; its row: win_y + LINE_H x row
        ld      b,a
        ld      a,(win_y)
        inc     b
        jr      .row_in
.row:
        add     a,LINE_H
.row_in:
        djnz    .row
        ld      (gy),a
        ld      a,(cur_attr)
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        pop     af
        push    af
        call    draw_glyph
        ld      hl,cur_col
        inc     (hl)
        pop     af
        pop     bc
        pop     de
        pop     hl
        ret

newline:
        push    af
        xor     a
        ld      (cur_col),a
        ld      a,(win_rows)
        ld      c,a
        ld      a,(cur_row)
        inc     a
        cp      c
        jr      c,.row
        call    scroll
        ld      a,(win_rows)
        dec     a
.row:
        ld      (cur_row),a
        pop     af
        ret

; Moves the window's rows up one, the last cleared.
scroll:
        push    hl
        push    de
        push    bc
        ld      hl,(win_x)
        ld      b,COLS * 8 / 2              ; 256 columns, two at a time
.col:
        push    bc
        push    hl
        call    .one
        pop     hl
        inc     hl
        push    hl
        call    .one
        pop     hl
        inc     hl
        pop     bc
        djnz    .col
        pop     bc
        pop     de
        pop     hl
        ret
.one:
        call    col_map
        ld      a,(win_rows)                ; rows to move: (win_rows - 1) x LINE_H
        dec     a
        jr      z,.clear
        ld      b,a
        xor     a
.mul:
        add     a,LINE_H
        djnz    .mul
        ld      c,a
        ld      b,0
        ld      a,(win_y)
        ld      e,a
        ld      d,h
        add     a,LINE_H
        ld      l,a
        ldir
        ex      de,hl
        jr      .last
.clear:
        ld      a,(win_y)
        ld      l,a
.last:
        ld      b,LINE_H
        xor     a
.zero:
        ld      (hl),a
        inc     l
        djnz    .zero
        ret

print:                                      ; the text at HL, as it is
        ld      a,(hl)
        or      a
        ret     z
        call    putc
        inc     hl
        jr      print

; The text at HL, a word at a time: a word that would not fit on the line starts the next. 10 is a new line.
wrap_print:
        ld      a,(hl)
        or      a
        ret     z
        cp      10
        jr      nz,.not_nl
        call    newline
        inc     hl
        jr      wrap_print
.not_nl:
        cp      ' '
        jr      nz,.word
        ld      a,(cur_col)                 ; a space, but none at the start of a line
        or      a
        jr      z,.skip
        cp      COLS
        jr      nc,.skip
        ld      a,' '
        call    putc
.skip:
        inc     hl
        jr      wrap_print
.word:
        push    hl
        ld      c,0
.measure:
        ld      a,(hl)
        or      a
        jr      z,.measured
        cp      ' '
        jr      z,.measured
        cp      10
        jr      z,.measured
        inc     hl
        inc     c
        jr      nz,.measure
        dec     c
.measured:
        pop     hl
        ld      a,(cur_col)
        or      a
        jr      z,.chars
        add     a,c
        jr      c,.wrap
        cp      COLS + 1
        jr      c,.chars
.wrap:
        call    newline
.chars:
        ld      a,(hl)
        or      a
        jr      z,wrap_print
        cp      ' '
        jr      z,wrap_print
        cp      10
        jr      z,wrap_print
        call    putc
        inc     hl
        jr      .chars

; A step's line: up to LABEL_W characters of the text at HL, then dots to RESULT_AT, where its result goes.
step:
        call    fresh_line
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ld      b,LABEL_W
.char:
        ld      a,(hl)
        or      a
        jr      z,step_pad
        call    putc
        inc     hl
        djnz    .char
step_pad:
        ld      a,ATTR_DOTS
        ld      (cur_attr),a
        ld      a,(cur_col)
        cp      RESULT_AT - 1
        jr      nc,.end
        ld      a,' '
        call    putc
.dot:
        ld      a,(cur_col)
        cp      RESULT_AT - 1
        jr      nc,.end
        ld      a,'.'
        call    putc
        jr      .dot
.end:
        ld      a,' '
        call    putc
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ret

fresh_line:                                 ; a new line, unless at the start of one
        ld      a,(cur_col)
        or      a
        ret     z
        jp      newline

good:                                       ; a step's result, HL
        ld      a,ATTR_GOOD
        jr      result
bad:
        ld      a,ATTR_BAD
result:
        ld      (cur_attr),a
        call    print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        jp      newline

say_line:                                   ; HL on a line of its own, in the text colour
        call    fresh_line
        call    wrap_print
        jp      newline

print_dec:                                  ; HL, in decimal
        ld      e,0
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
.digit:
        ld      a,'0' - 1
.sub:
        inc     a
        add     hl,bc
        jr      c,.sub
        sbc     hl,bc
        cp      '0'
        jr      nz,.print
        bit     0,e
        ret     z
.print:
        ld      e,1
        jp      putc

; Says what NextZXOS's error A means.
print_error:
        ld      hl,errors
.find:
        ld      c,(hl)
        inc     hl
        inc     c
        jr      z,.number
        dec     c
        cp      c
        jp      z,wrap_print
.skip:
        ld      c,a
        xor     a
.end:
        cp      (hl)
        inc     hl
        jr      nz,.end
        ld      a,c
        jr      .find
.number:
        push    af
        ld      hl,t_error
        call    wrap_print
        pop     af
        ld      l,a
        ld      h,0
        call    print_dec
        ld      a,'.'
        jp      putc

; ---- the job's screen

; HL: the job's name, a picture. The frame, the name at the right of the header in ivory, the log window.
job_screen:
        push    hl
        call    cls
        pop     hl
        push    hl
        ld      e,(hl)                      ; right-aligned: 304 - its width
        inc     hl
        ld      d,(hl)
        ld      hl,JOB_RIGHT
        or      a
        sbc     hl,de
        ex      de,hl
        pop     hl
        ld      a,JOB_Y
        ld      c,R_IVORY
        call    draw_image
        jp      log_window

; ---- progress: a bar, the file at work and the time left, under the log

; HL: what is being done, said over the bar. Starts the clock and clears the panel; prog_total must be set.
progress_start:
        ld      (prog_what),hl
        ld      hl,0
        ld      (prog_done),hl
        ld      (prog_done+2),hl
        call    clock_now
        ld      (prog_t0),hl
        ld      (prog_drawn_t),hl
        ld      hl,$ffff
        ld      (prog_drawn_w),hl
        ld      a,1
        ld      (prog_on),a
        call    prog_clear
        ld      hl,(prog_what)
        ld      de,PROG_X
        ld      a,PROG_WHAT_Y
        ld      c,C_IVORY
        call    draw_text_at
        jp      prog_draw

progress_end:
        xor     a
        ld      (prog_on),a
        ret

prog_clear:
        ld      hl,PROG_X
        ld      (rx),hl
        ld      hl,PROG_W
        ld      (rw),hl
        ld      a,PROG_Y
        ld      (ry),a
        ld      a,PROG_H
        ld      (rh),a
        xor     a
        ld      (rc),a
        jp      fill_rect

; prog_total from sum32 (bytes).
progress_bytes_total:
        ld      hl,(sum32)
        ld      (prog_total),hl
        ld      hl,(sum32+2)
        ld      (prog_total+2),hl
        ret

; BC bytes more done (copied, or read for a CRC), and the bar drawn again.
progress_bytes:
progress_read:
        push    hl
        push    de
        push    bc
        ld      hl,(prog_done)
        add     hl,bc
        ld      (prog_done),hl
        jr      nc,.drawn
        ld      hl,(prog_done+2)
        inc     hl
        ld      (prog_done+2),hl
.drawn:
        call    prog_draw
        pop     bc
        pop     de
        pop     hl
        ret

; HL: how many of prog_total (a count) are done.
progress_count:
        ld      (prog_done),hl
        ld      hl,0
        ld      (prog_done+2),hl
        jp      prog_draw

; A count more: prog_done + HL.
progress_add:
        ld      de,(prog_done)
        add     hl,de
        ld      (prog_done),hl
        ret     nc
        ld      hl,(prog_done+2)
        inc     hl
        ld      (prog_done+2),hl
        ret

; The name at scan_name, or the path in PA without its drive, as the file at work.
progress_name_scan:
        push    hl
        push    de
        push    bc
        ld      hl,scan_name
        jr      prog_name
progress_name_pa:
        push    hl
        push    de
        push    bc
        ld      hl,PA
        ld      a,(hl)                      ; past "c:/" or the release's folder
        inc     hl
        cp      'c'
        jr      z,.drive
        cp      'C'
        jr      nz,.whole
.drive:
        inc     hl
        inc     hl
        jr      prog_name
.whole:
        dec     hl
        jr      prog_name
progress_name_hl:
        push    hl
        push    de
        push    bc
prog_name:
        ld      a,(prog_on)
        or      a
        jr      z,.out
        push    hl
        ld      hl,PROG_X                   ; its line cleared, then the name alone, to NAME_COLS characters
        ld      (rx),hl
        ld      hl,PROG_W
        ld      (rw),hl
        ld      a,PROG_NAME_Y
        ld      (ry),a
        ld      a,8
        ld      (rh),a
        xor     a
        ld      (rc),a
        call    fill_rect
        pop     hl
        ld      d,h                         ; after the last '/'
        ld      e,l
.find:
        ld      a,(hl)
        or      a
        jr      z,.found
        inc     hl
        cp      '/'
        jr      nz,.find
        ld      d,h
        ld      e,l
        jr      .find
.found:
        ex      de,hl
        ld      de,TIMEBUF                  ; (a copy, cut short)
        ld      b,NAME_COLS
.copy:
        ld      a,(hl)
        ld      (de),a
        or      a
        jr      z,.copied
        inc     hl
        inc     de
        djnz    .copy
        xor     a
        ld      (de),a
.copied:
        ld      hl,TIMEBUF
        ld      de,PROG_X
        ld      a,PROG_NAME_Y
        ld      c,C_IVORY
        call    draw_text_at
.out:
        pop     bc
        pop     de
        pop     hl
        ret

; The bar and the time left, drawn again if they have changed (the time at most every half second).
prog_draw:
        ld      a,(prog_on)
        or      a
        ret     z
        call    prog_scaled                 ; HL: done, DE: total, both under 32768
        push    hl
        push    de
        ld      bc,BAR_W                    ; the bar's width: done x BAR_W / total
        call    mul16                       ; DEHL = HL x BC
        pop     bc
        push    bc
        call    div32
        pop     de
        pop     hl
        push    hl
        push    de
        ld      hl,(div_q)
        ld      de,(prog_drawn_w)
        or      a
        sbc     hl,de
        jr      z,.same
        ld      hl,(div_q)
        ld      (prog_drawn_w),hl
        call    .bar
.same:
        pop     de
        pop     hl
        push    hl                          ; the time again once the clock has moved on
        call    clock_now
        ld      b,h
        ld      c,l
        ld      hl,(prog_drawn_t)
        or      a
        sbc     hl,bc
        pop     hl
        ret     z
        ld      (prog_drawn_t),bc
        jp      prog_time
.bar:
        ld      hl,BAR_X                    ; the track, then the lime part
        ld      (rx),hl
        ld      hl,BAR_W
        ld      (rw),hl
        ld      a,BAR_Y
        ld      (ry),a
        ld      a,BAR_H
        ld      (rh),a
        ld      a,C_DARK
        ld      (rc),a
        call    fill_rect
        ld      hl,(prog_drawn_w)
        ld      a,h
        or      l
        ret     z
        ld      (rw),hl
        ld      a,C_LIME
        ld      (rc),a
        jp      fill_rect

; HL: prog_done, DE: prog_total, both shifted right together until the total is under 32768.
prog_scaled:
        ld      hl,(prog_done)
        ld      bc,(prog_done+2)
        ld      de,(prog_total)
        ld      a,(prog_total+2)
        ld      (ps_hi),a
        ld      a,(prog_total+3)
        ld      (ps_hi+1),a
.shift:
        ld      a,(ps_hi)
        push    hl
        ld      hl,(ps_hi)
        ld      a,h
        or      l
        pop     hl
        jr      nz,.more
        bit     7,d
        jr      z,.done
.more:
        srl     b                           ; BCHL >>= 1
        rr      c
        rr      h
        rr      l
        push    hl                          ; ps_hi:DE >>= 1
        ld      hl,(ps_hi)
        srl     h
        rr      l
        ld      (ps_hi),hl
        pop     hl
        rr      d
        rr      e
        jr      .shift
.done:
        ld      a,b                         ; done no more than the total
        or      c
        jr      nz,.cap
        push    hl
        or      a
        sbc     hl,de
        pop     hl
        ret     c
.cap:
        ld      h,d
        ld      l,e
        ret

; "about 1 min 20 s left" from the time since progress_start and how much is done, under the bar. HL: done, DE:
; total, both scaled.
prog_time:
        push    hl
        push    de
        ld      hl,PROG_X
        ld      (rx),hl
        ld      hl,PROG_W
        ld      (rw),hl
        ld      a,PROG_TIME_Y
        ld      (ry),a
        ld      a,8
        ld      (rh),a
        xor     a
        ld      (rc),a
        call    fill_rect
        pop     de
        pop     hl
        call    time_left                   ; HL: the text
        ld      de,PROG_X
        ld      a,PROG_TIME_Y
        ld      c,C_LIME
        jp      draw_text_at

; HL: done, DE: total (scaled). HL: what to say of the time left.
time_left:
        ld      a,h
        or      l
        ld      bc,t_estimating
        jp      z,.said
        push    hl
        push    de
        call    clock_now                   ; the time since the start, in the clock's 0.6 s
        ld      bc,(prog_t0)
        or      a
        sbc     hl,bc
        ld      (pt_elapsed),hl
        ld      bc,2                        ; a second at least before guessing
        sbc     hl,bc
        pop     de
        pop     hl
        ld      bc,t_estimating
        jp      c,.said
        ex      de,hl                       ; left = elapsed x (total - done) / done
        or      a
        sbc     hl,de
        push    de
        ld      bc,(pt_elapsed)
        call    mul16
        pop     bc
        call    div32
        ld      hl,(div_q)
        ld      a,(div_q+2)
        or      a
        jr      z,.units
        ld      hl,$ffff
.units:
        call    units_to_seconds
        ld      bc,t_few_seconds
        ld      de,5
        or      a
        sbc     hl,de
        jr      c,.said
        add     hl,de
        ld      de,TIMEBUF
        push    hl
        ld      hl,t_about
        call    copy_text
        pop     hl
        call    fmt_secs
        ld      hl,t_left
        call    copy_text
        ld      hl,TIMEBUF
        ret
.said:
        ld      h,b
        ld      l,c
        ret

; HL seconds as "N s" (under a minute) or "N min" and "N s" to ten seconds, at DE, DE left on its 0.
fmt_secs:
        ld      bc,60
        or      a
        push    hl
        sbc     hl,bc
        pop     hl
        jr      nc,.minutes
        call    append_dec
        ld      hl,t_sec
        jp      copy_text
.minutes:
        push    de
        ld      de,0
        call    div32                       ; minutes, and the seconds over
        pop     de
        ld      hl,(div_q)
        call    append_dec
        ld      hl,t_min
        call    copy_text
        ld      hl,(div_r)                  ; the seconds, to ten
        push    de
        ld      de,0
        ld      bc,10
        call    div32
        pop     de
        ld      hl,(div_q)
        ld      a,l
        or      a
        ret     z
        add     hl,hl                       ; x10
        push    hl
        add     hl,hl
        add     hl,hl
        pop     bc
        add     hl,bc
        ld      a,' '
        ld      (de),a
        inc     de
        call    append_dec
        ld      hl,t_sec
        jp      copy_text

; "Done", and how long the job took, where the progress was.
say_done:
        call    progress_end
        call    prog_clear
        ld      hl,img_done
        ld      de,PROG_X
        ld      a,PROG_Y + 4
        ld      c,R_LIME
        call    draw_image
        call    clock_now                   ; the time since the job began (the clock starts with it)
        call    units_to_seconds
        ld      de,TIMEBUF
        push    de
        push    hl
        ld      hl,t_in
        call    copy_text
        pop     hl
        call    fmt_secs
        pop     hl
        ld      de,PROG_X + 60
        ld      a,PROG_Y + 10
        ld      c,C_IVORY
        jp      draw_text_at

; HL in decimal at DE, DE left on its 0.
append_dec:
        push    de
        pop     ix
        ld      de,0
        call    dec32
        push    ix
        pop     de
        ret

; ---- the clock: CTC 0 to 2, chained, which run on through esxDOS calls (frame interrupts were lost in them, 28% of
; them in a long copy in JNext): 0 a timer of 65,536 cycles of 28 MHz (2.34 ms), 1 counting 256 of those, 2 counting
; 1's, 0.599 s each. No interrupts.

clock_start:
        ld      hl,clock_ctc
.ch:
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        ld      a,b
        or      a
        jr      z,.done
        ld      a,(hl)
        inc     hl
        out     (c),a
        xor     a                           ; time constant 0: 256
        out     (c),a
        jr      .ch
.done:
        ld      (clk_last),a
        ld      hl,0
        ld      (clk_units),hl
        ret

clock_ctc:
        dw      CTC0 : db %00100111         ; timer, prescaler 256, time constant follows, reset, control word
        dw      CTC1 : db %01010111         ; counter, rising edge, time constant follows, reset, control word
        dw      CTC2 : db %01010111
        dw      0

; HL: the time since clock_start, in 0.599 s, from CTC 2's count (which comes round every 153 s, so this is called
; more often than that: by the progress, and while a key is waited for). Keeps BC, DE.
clock_now:
        push    bc
        push    de
        ld      bc,CTC2
        in      a,(c)
        neg                                 ; counted since it was loaded: 256 less what is left
        ld      e,a
        ld      a,(clk_last)
        ld      d,a
        ld      a,e
        ld      (clk_last),a
        sub     d                           ; counted since the last read, round 256
        ld      e,a
        ld      d,0
        ld      hl,(clk_units)
        add     hl,de
        ld      (clk_units),hl
        pop     de
        pop     bc
        ret

; HL: the clock's units (0.599 s) to seconds: x 3 / 5.
units_to_seconds:
        ld      b,h
        ld      c,l
        add     hl,hl
        add     hl,bc
        ld      de,0
        ld      bc,5
        call    div32
        ld      hl,(div_q)
        ret

; Z if the Next is at 50 Hz (NextREG 5, bit 2 clear).
is_60hz:
        push    bc
        ld      bc,NR_SELECT
        ld      a,$05
        out     (c),a
        inc     b
        in      a,(c)
        pop     bc
        and     4
        ret

; DEHL = HL x BC.
mul16:
        ld      de,0
        ld      a,16
        push    hl
        pop     ix                          ; the multiplicand in IX
        ld      hl,0
.bit:
        add     hl,hl
        ex      de,hl
        adc     hl,hl
        ex      de,hl
        sla     c
        rl      b
        jr      nc,.next
        push    bc
        push    ix
        pop     bc
        add     hl,bc
        jr      nc,.no_carry
        inc     de
.no_carry:
        pop     bc
.next:
        dec     a
        jr      nz,.bit
        ret

; div_q (32 bits) = DEHL / BC, div_r the rest. BC nonzero.
div32:
        ld      (div_q),hl
        ld      (div_q+2),de
        ld      hl,0                        ; the rest
        ld      a,32
.bit:
        push    af
        push    hl
        ld      hl,(div_q)                  ; div_q <<= 1, its top bit into the rest
        add     hl,hl
        ld      (div_q),hl
        ld      hl,(div_q+2)
        adc     hl,hl
        ld      (div_q+2),hl
        pop     hl
        adc     hl,hl
        jr      c,.sub                      ; (over 16 bits: certainly not less than BC)
        or      a
        sbc     hl,bc
        jr      nc,.one
        add     hl,bc
        jr      .zero
.sub:
        or      a
        sbc     hl,bc
.one:
        push    hl
        ld      hl,div_q
        inc     (hl)
        pop     hl
.zero:
        pop     af
        dec     a
        jr      nz,.bit
        ld      (div_r),hl
        ret

; ---- the keyboard

any_key:                                    ; NZ while a key is down
        xor     a
        in      a,($fe)
        cpl
        and     $1f
        ret

wait_key:
.up:
        call    any_key
        jr      nz,.up
.down:
        call    any_key
        jr      z,.down
        ret

ask_yn:                                     ; carry for Y, none for N or ENTER
.up:
        call    any_key
        jr      nz,.up
.down:
        call    clock_now
        ld      a,$df
        in      a,($fe)
        bit     4,a
        jr      z,.yes
        ld      a,$7f
        in      a,($fe)
        bit     3,a
        jr      z,.no
        ld      a,$bf
        in      a,($fe)
        bit     0,a
        jr      nz,.down
.no:
        or      a
        ret
.yes:
        scf
        ret

; A: the menu's choice, 1 to 4 (the keys 1 to 4, or I, U, R, Q).
menu_key:
.up:
        call    any_key
        jr      nz,.up
.down:
        ld      a,$f7                       ; 1 2 3 4 5
        in      a,($fe)
        cpl
        and     $0f
        jr      z,.letters
        ld      c,1
.bit:
        rrca
        jr      c,.got
        inc     c
        jr      .bit
.got:
        ld      a,c
        ret
.letters:
        ld      a,$df                       ; I: Y U I O P, bit 2; U: bit 3
        in      a,($fe)
        bit     2,a
        ld      c,1
        jr      z,.got
        bit     3,a
        ld      c,2
        jr      z,.got
        ld      a,$fb                       ; R: Q W E R T, bit 3; Q: bit 0
        in      a,($fe)
        bit     3,a
        ld      c,3
        jr      z,.got
        bit     0,a
        ld      c,4
        jr      z,.got
        jr      .down
