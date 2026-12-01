; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The launcher's screens, as the agreed mock-up has them (320x256): INSTALL.NEX's header, with the count of ready
; games at its right; the titles at the left, a lime bar on the chosen one, a scroll bar; the chosen game's picture,
; framed, and under it its title, publisher and year, version, badges and NEW or UPDATED; the keys and the loader's
; date in the footer. A game not ready says what it needs. The texts are cut to fit by tools/nxc_launcher.py's
; rules. Part of nxc.asm's launcher (launch.asm).

LOGO_X          equ 16
LOGO_Y          equ 7
TITLE_X         equ 76
TITLE_Y         equ 9
SUBTITLE_Y      equ 39
RULE_X          equ 16
RULE_W          equ 288
RULE_Y          equ 52
COUNT_RIGHT     equ 304
COUNT_Y         equ 12
COUNT_CLEAR_X   equ 168                     ; the count's place, to the header's right edge
OF_Y            equ 38
BAR_X           equ 8
BAR_W           equ 140
LIST_X          equ 10
LIST_Y          equ 59
ROW_H           equ 11
ROWS            equ 15
MARK_X          equ 140
LIST_COLS       equ 16                      ; a title with a mark after it
LIST_COLS_BARE  equ 17                      ; and without
SCROLL_X        equ 151
SCROLL_Y        equ 58
SCROLL_H        equ 164
FRAME_X         equ 156
FRAME_Y         equ 58
FRAME_W         equ 164
FRAME_H         equ 124
PIC_X           equ 158
PIC_Y           equ 60
PIC_W           equ 160
PIC_H           equ 120
INFO_X          equ 158
INFO_Y          equ 185
INFO_RIGHT      equ 318
PANEL_COLS      equ 20
FOOT_RULE_Y     equ 230
KEYS_X          equ 8
KEYS1_Y         equ 234
KEYS2_Y         equ 245
DATE_RIGHT      equ 312
INFO_TOP        equ 62
INFO_KEYS_Y     equ 236
ELLIPSIS        equ 127

; ---- the frame every screen has

cls:    ld      hl,0                        ; black, all 256 rows
        xor     a
        ld      bc,320
        ld      de,0
        call    rect
        ld      hl,LOGO_X
        ld      a,LOGO_Y
        call    draw_logo
        ld      hl,t_games_caps             ; GAMES under the logo, in the font
        ld      de,LOGO_X + LOGO_GAMES_X
        ld      a,LOGO_Y + LOGO_GAMES_Y
        ld      bc,L_IVORY
        call    draw_text_at
        ld      hl,img_title                ; .nxc
        ld      de,TITLE_X
        ld      a,TITLE_Y
        ld      c,L_LIME
        call    draw_image
        ld      hl,t_games
        ld      de,TITLE_X + 2
        ld      a,SUBTITLE_Y
        ld      bc,L_IVORY
        call    draw_text_at
        ld      hl,RULE_X                   ; a lime rule under the header, a dim one over the footer
        ld      a,RULE_Y
        ld      bc,RULE_W
        ld      de,2 << 8 | L_LIME
        call    rect
        ld      hl,RULE_X
        ld      a,FOOT_RULE_Y
        ld      bc,RULE_W
        ld      de,1 << 8 | L_DIM
        jp      rect

; The footer: HL, DE its two lines (with colour marks), the loader's date at the right of the second.
footer: push    de
        ld      de,KEYS_X
        ld      a,KEYS1_Y
        call    draw_marked
        pop     hl
        ld      de,KEYS_X
        ld      a,KEYS2_Y
        call    draw_marked
        ld      hl,loader_date
        ld      a,(hl)
        or      a
        ret     z
        ld      de,DATE_RIGHT
        ld      a,KEYS2_Y
        ld      c,L_DIM
        jp      text_right

; The count of ready games, big, and "of N ready" under it.
draw_count:
        ld      hl,(ready_count)
        ld      de,num_buf
        call    dec_text
        ld      hl,0                        ; its width
        ld      (text_x),hl
        ld      hl,num_buf
.w:     ld      a,(hl)
        or      a
        jr      z,.drawn
        inc     hl
        push    hl
        call    digit_image
        ld      e,(hl)
        ld      d,0
        ld      hl,(text_x)
        add     hl,de
        ld      (text_x),hl
        pop     hl
        jr      .w
.drawn: ld      hl,COUNT_RIGHT
        ld      de,(text_x)
        or      a
        sbc     hl,de
        ld      (text_x),hl
        ld      hl,num_buf
.d:     ld      a,(hl)
        or      a
        jr      z,.of
        inc     hl
        push    hl
        call    digit_image
        push    hl
        ld      e,(hl)
        ld      d,0
        ld      hl,(text_x)
        push    hl
        add     hl,de
        ld      (text_x),hl
        pop     de
        pop     hl
        ld      a,COUNT_Y
        ld      c,L_LIME
        call    draw_image
        pop     hl
        jr      .d
.of:    ld      de,SBUF                     ; "of N ready"
        ld      hl,t_of
        call    copy_text
        ld      hl,(game_count)
        call    dec_text
        ld      hl,t_ready
        call    copy_text
        ld      hl,SBUF
        ld      de,COUNT_RIGHT
        ld      a,OF_Y
        ld      c,L_IVORY
        jp      text_right

; A: a digit's character. HL: its image.
digit_image:
        sub     '0'
        add     a,a
        ld      l,a
        ld      h,0
        ld      de,img_digits
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        ret

; ---- the list's screen

draw_all:
        call    cls
        call    draw_count
        ld      hl,t_keys1
        ld      de,t_keys2
        call    footer
        ld      hl,FRAME_X                  ; the picture's frame
        ld      a,FRAME_Y
        ld      bc,FRAME_W
        ld      de,FRAME_H << 8 | L_LIME
        call    rect
        call    pic_blank
        call    draw_list
        jp      draw_panel

; Every row of the list, and its scroll bar.
draw_list:
        ld      b,0
.row:   push    bc
        ld      a,b
        call    draw_row
        pop     bc
        inc     b
        ld      a,b
        cp      ROWS
        jr      c,.row
        ld      hl,(top)
        ld      (drawn_top),hl
        ld      hl,(cursor)
        ld      (drawn_cursor),hl
        jp      draw_scroll

; A: a row of the list (0 to ROWS - 1), drawn: the bar lime on the cursor's, a title, its mark.
draw_row:
        ld      c,a                         ; its top: LIST_Y + row x ROW_H
        add     a,a
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        add     a,c                         ; x 11
        add     a,LIST_Y
        ld      (row_y),a
        ld      e,c
        ld      d,0
        ld      hl,(top)
        add     hl,de
        ld      (row_at),hl
        ld      de,(cursor)
        or      a
        sbc     hl,de
        ld      a,L_BLACK
        jr      nz,.bar
        call    view_empty
        ld      a,L_LIME
        jr      nz,.bar
        xor     a
.bar:   ld      (row_bg),a
        ld      e,a
        ld      d,10
        ld      hl,BAR_X
        ld      a,(row_y)
        dec     a
        ld      bc,BAR_W
        call    rect
        ld      hl,(row_at)                 ; a game there?
        ld      de,(view_n)
        or      a
        sbc     hl,de
        jr      c,.game
        call    view_empty                  ; none: with nothing ready, say how to see them all
        ret     nz
        ld      a,(row_at)
        ld      hl,t_none_ready
        or      a
        jr      z,.say
        dec     a
        ret     nz
        ld      hl,t_none_ready2
.say:   ld      de,LIST_X
        ld      a,(row_y)
        ld      bc,L_DIM
        jp      draw_text_at
.game:  ld      hl,(row_at)
        call    view_game
        ld      (row_game),hl
        call    game_flags
        ld      (row_flags),a
        ld      hl,(row_game)
        call    fetch_title
        ld      a,(row_flags)
        and     GF_NEW | GF_UPDATED
        ld      a,LIST_COLS_BARE
        jr      z,.cols
        dec     a
.cols:  ld      hl,TBUF
        call    shorten
        ld      a,(row_bg)                  ; black on the bar; ivory if ready, dim if not
        or      a
        ld      c,L_BLACK
        jr      nz,.fg
        ld      a,(row_flags)
        and     GF_READY
        ld      c,L_IVORY
        jr      nz,.fg
        ld      c,L_DIM
.fg:    ld      a,c
        ld      (row_fg),a
        ld      hl,SBUF
        ld      de,LIST_X
        ld      a,(row_bg)
        ld      b,a
        ld      a,(row_y)
        call    draw_text_at
        ld      a,(row_flags)               ; its mark: lime for new, ivory for updated, black on the bar
        and     GF_NEW | GF_UPDATED
        ret     z
        ld      de,icon_new
        ld      c,L_LIME
        and     GF_NEW
        jr      nz,.mark
        ld      de,icon_upd
        ld      c,L_IVORY
.mark:  ld      a,(row_bg)
        or      a
        jr      z,.put
        ld      c,L_BLACK
.put:   ld      b,a
        ld      hl,MARK_X
        ld      a,(row_y)
        jp      icon_at

; The scroll bar: a dark track, a lime thumb its share of it, where the page is.
draw_scroll:
        ld      hl,SCROLL_X
        ld      a,SCROLL_Y
        ld      bc,2
        ld      de,SCROLL_H << 8 | L_DARK
        call    rect
        ld      hl,(view_n)
        ld      a,h
        or      l
        ret     z
        ld      de,ROWS + 1
        sbc     hl,de                       ; (no carry from OR)
        jr      nc,.part
        ld      hl,SCROLL_X                 ; all of it shows
        ld      a,SCROLL_Y
        ld      bc,2
        ld      de,SCROLL_H << 8 | L_LIME
        jp      rect
.part:  ld      a,ROWS                      ; its height: SCROLL_H x ROWS / n, at least 8
        ld      de,SCROLL_H
        call    mul8
        ld      de,(view_n)
        call    div16
        ld      a,l
        cp      8
        jr      nc,.h
        ld      a,8
.h:     ld      (bar_w),a
        ld      b,a                         ; its place: (SCROLL_H - height) x top / (n - ROWS)
        ld      a,SCROLL_H
        sub     b
        ld      de,(top)
        call    mul8
        push    hl
        ld      hl,(view_n)
        ld      de,ROWS
        or      a
        sbc     hl,de
        ex      de,hl
        pop     hl
        call    div16
        ld      a,l
        add     a,SCROLL_Y
        ld      hl,SCROLL_X
        ld      bc,2
        push    af
        ld      a,(bar_w)
        ld      d,a
        ld      e,L_LIME
        pop     af
        jp      rect

; After the cursor has moved: the rows that changed (all if the page moved), and the panel.
show_cursor:
        ld      hl,(top)
        ld      de,(drawn_top)
        or      a
        sbc     hl,de
        jr      z,.rows
        call    draw_list
        jp      draw_panel
.rows:  ld      hl,(drawn_cursor)
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,l
        call    draw_row
        ld      hl,(cursor)
        ld      (drawn_cursor),hl
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,l
        call    draw_row
        jp      draw_panel

; ---- the view: the games the list shows

; VIEW: every game, or those ready; view_n how many.
view_make:
        ld      hl,0
        ld      (view_n),hl
        ld      ix,VIEW
.game:  push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        call    game_flags
        and     GF_READY
        jr      nz,.in
        ld      a,(all_mode)
        or      a
        jr      z,.next
.in:    ld      (ix+0),l
        ld      (ix+1),h
        inc     ix
        inc     ix
        push    hl
        ld      hl,(view_n)
        inc     hl
        ld      (view_n),hl
        pop     hl
.next:  inc     hl
        jr      .game

; Z if the view has no game. Keeps BC, DE, HL.
view_empty:
        push    hl
        ld      hl,(view_n)
        ld      a,h
        or      l
        pop     hl
        ret

view_first:
        ld      hl,0
        ld      (cursor),hl
        ld      (top),hl
        ret

; HL: a place in the view. HL: its game.
view_game:
        add     hl,hl
        ld      de,VIEW
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        ret

; HL: the cursor's game.
cur_game:
        ld      hl,(cursor)
        jr      view_game

; With all_mode changed: the view made again, the cursor on the same game, or the next one there, or the last.
view_keep:
        ld      hl,$ffff
        call    view_empty
        call    nz,cur_game
        ld      (keep_game),hl
        call    view_make
        ld      hl,0
.find:  push    hl
        ld      de,(view_n)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.last
        push    hl
        call    view_game
        ld      de,(keep_game)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.at
        inc     hl
        jr      .find
.last:  ld      a,h
        or      l
        jr      z,.at
        dec     hl
.at:    ld      (cursor),hl
        ld      de,-6                       ; a few rows above it, where there are
        add     hl,de
        jr      c,.top
        ld      hl,0
.top:   ld      (top),hl
        jp      fix_top

; HL: how far to move the cursor (a page moves the page too).
cursor_by:
        ld      a,(view_n)
        ld      b,a
        ld      a,(view_n + 1)
        or      b
        ret     z
        push    hl
        ld      de,(cursor)
        add     hl,de
        bit     7,h
        jr      z,.not_below
        ld      hl,0
.not_below:
        ld      de,(view_n)
        push    hl
        or      a
        sbc     hl,de
        pop     hl
        jr      c,.in
        ex      de,hl
        dec     hl
.in:    ld      (cursor),hl
        pop     hl                          ; a page: the page too
        ld      a,l
        cp      ROWS
        jr      z,.page
        cp      -ROWS & $ff
        jr      nz,fix_top
.page:  ld      de,(top)
        add     hl,de
        bit     7,h
        jr      z,.top
        ld      hl,0
.top:   ld      (top),hl
; top no more than n - ROWS, nor below 0, and the cursor on the page.
fix_top:
        ld      hl,(view_n)                 ; the most: n - ROWS, or 0
        ld      de,ROWS
        or      a
        sbc     hl,de
        jr      nc,.most
        ld      hl,0
.most:  ld      de,(top)
        ex      de,hl
        push    de
        or      a
        sbc     hl,de
        pop     de
        jr      c,.low
        ld      (top),de
.low:   ld      hl,(cursor)                 ; the cursor above the page: the page up to it
        ld      de,(top)
        or      a
        sbc     hl,de
        jr      nc,.below
        ld      hl,(cursor)
        ld      (top),hl
        ret
.below: ld      de,ROWS                     ; below it: the page down to it
        sbc     hl,de                       ; (no carry)
        ret     c
        ld      hl,(cursor)
        ld      de,-(ROWS - 1)
        add     hl,de
        ld      (top),hl
        ret

; A: a letter. The cursor on the first title in the view that starts with it, or else the first after it, or the last;
; that title at the top of the page where it can be.
view_letter:
        ld      c,a
        ld      hl,(view_n)
        ld      a,h
        or      l
        ret     z
        ld      hl,0
.find:  push    hl
        ld      de,(view_n)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.last
        push    hl
        push    bc
        call    view_game
        call    game_line
        ld      a,(hl)
        call    upper
        pop     bc
        pop     hl
        cp      c
        jr      nc,.at
        inc     hl
        jr      .find
.last:  dec     hl
.at:    ld      (cursor),hl
        ld      (top),hl
        jp      fix_top

count_ready:
        ld      hl,0
        ld      (ready_count),hl
.game:  push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        call    game_flags
        and     GF_READY
        jr      z,.next
        push    hl
        ld      hl,(ready_count)
        inc     hl
        ld      (ready_count),hl
        pop     hl
.next:  inc     hl
        jr      .game

; ---- the panel: the chosen game's picture and what the patch says

draw_panel:
        call    pic_close
        ld      hl,(frames)                 ; the cursor rests from now
        ld      (moved_at),hl
        ld      hl,FRAME_X                  ; under the frame, cleared
        ld      a,INFO_Y - 2
        ld      bc,FRAME_W
        ld      de,(FOOT_RULE_Y - INFO_Y + 1) << 8 | L_BLACK
        call    rect
        ld      hl,(view_n)
        ld      a,h
        or      l
        jp      z,pic_blank
        call    cur_game
        ld      (pic_game),hl
        call    game_flags
        ld      (row_flags),a
        ld      hl,(pic_game)
        call    fetch_line
        call    targets_prepare
        ld      a,(row_flags)
        and     GF_READY
        jr      z,.missing
        call    pic_dots                    ; ready: its picture, once the cursor rests
        call    draw_info
        ld      a,PS_START
        ld      (pic_state),a
        ld      hl,(frames)
        ld      (moved_at),hl
        ret
.missing:
        xor     a                           ; what it needs: under the frame if it fits, else in it
        ld      (needs_draw),a
        call    needs_walk
        ld      a,(needs_rows)
        cp      6
        jr      nc,.inside
        call    pic_dots
        ld      hl,t_no_game
        ld      de,PIC_X + (PIC_W - 7 * 8) / 2
        call    pic_word
        ld      a,INFO_Y
        ld      (needs_y),a
        ld      a,9
        ld      (needs_step),a
        ld      a,5
        jr      .needs
.inside:
        call    pic_blank
        call    draw_info
        ld      a,PIC_Y + 2
        ld      (needs_y),a
        ld      a,10
        ld      (needs_step),a
        ld      a,PIC_H / 10
.needs: ld      (needs_most),a
        ld      a,1
        ld      (needs_draw),a
        jp      needs_walk

; Game rc_game has changed (recheck): the count, the list and the panel put right. Ready or not changed: in the list of
; those ready the view is made again, the cursor on its game (or the next, or the last) at the same row. The panel
; again if the cursor's game is another now, or is the one that changed.
bg_changed:
        call    cur_game_or_none
        ld      (rc_before),hl
        ld      a,(scan_ready)
        ld      hl,rc_ready
        cp      (hl)
        jr      z,.panel
        call    count_ready
        ld      hl,COUNT_CLEAR_X
        ld      a,COUNT_Y
        ld      bc,320 - COUNT_CLEAR_X
        ld      de,(OF_Y + 8 - COUNT_Y) << 8 | L_BLACK
        call    rect
        call    draw_count
        ld      a,(all_mode)
        or      a
        jr      nz,.list
        ld      hl,(cursor)                 ; its row
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      (rc_row),hl
        call    view_keep
        ld      hl,(cursor)
        ld      de,(rc_row)
        or      a
        sbc     hl,de
        jr      nc,.top
        ld      hl,0
.top:   ld      (top),hl
        call    fix_top
.list:  call    draw_list
.panel: call    cur_game_or_none
        ld      de,(rc_before)
        or      a
        sbc     hl,de
        jp      nz,draw_panel
        ld      hl,(rc_game)
        or      a
        sbc     hl,de
        jp      z,draw_panel
        ret

; HL: the cursor's game, or $FFFF with none.
cur_game_or_none:
        ld      hl,$ffff
        call    view_empty
        ret     z
        jp      cur_game

; Under the frame, from LINE: the title in two lines, the publisher and year, the version, badges and trainers, and
; NEW or UPDATED at the right.
draw_info:
        ld      a,F_TITLE
        call    field
        ld      a,PANEL_COLS
        call    split_line
        ld      hl,SBUF
        ld      a,INFO_Y
        ld      c,L_LIME
        call    info_text
        ld      a,(LBUF)
        or      a
        jr      z,.publisher
        ld      hl,LBUF
        ld      a,PANEL_COLS
        call    shorten
        ld      hl,SBUF
        ld      a,INFO_Y + 9
        ld      c,L_LIME
        call    info_text
.publisher:
        ld      a,F_PUBLISHER
        call    field
        call    publisher_line
        ld      hl,SBUF
        ld      a,INFO_Y + 19
        ld      c,L_IVORY
        call    info_text
        ld      hl,INFO_X                   ; the version: v and up to 8 characters
        ld      (text_x),hl
        ld      a,F_VERSION
        call    field
        ld      a,(hl)
        or      a
        jr      z,.badges
        ld      de,SBUF
        ld      a,'v'
        ld      (de),a
        inc     de
        ld      b,8
.v:     ld      a,(hl)
        ld      (de),a
        or      a
        jr      z,.vend
        inc     hl
        inc     de
        djnz    .v
        xor     a
        ld      (de),a
.vend:  ld      hl,SBUF
        call    str_len
        push    bc
        ld      a,INFO_Y + 29
        ld      c,L_IVORY
        call    info_text
        pop     bc
        ld      hl,(text_x)
        sla     c
        sla     c
        sla     c
        add     hl,bc
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        ld      (text_x),hl
.badges:
        ld      a,F_BADGES
        call    field
.badge: ld      a,(hl)
        or      a
        jr      z,.trainers
        inc     hl
        push    hl
        ld      de,icon_palette
        ld      c,L_LIME
        cp      'E'
        jr      z,.icon
        ld      de,icon_frame
        ld      c,L_IVORY
        cp      'B'
        jr      z,.icon
        ld      de,icon_note
        cp      'L'
        jr      nz,.no_icon
.icon:  call    info_icon
.no_icon:
        pop     hl
        jr      .badge
.trainers:
        ld      a,F_TRAINERS
        call    field
        ld      a,(hl)
        or      a
        jr      z,.tag
        cp      '0'
        jr      nz,.star
        inc     hl
        ld      a,(hl)
        dec     hl
        or      a
        jr      z,.tag
.star:  push    hl
        ld      de,icon_star
        ld      c,L_LIME
        call    info_icon
        pop     hl
        ld      de,(text_x)
        ld      a,e
        sub     1
        ld      e,a
        jr      nc,.st
        dec     d
.st:    ld      a,INFO_Y + 29
        ld      bc,L_LIME
        call    draw_text_at
        ld      hl,(gx)
        ld      (text_x),hl
.tag:   ld      a,(row_flags)               ; NEW, or UPDATED (UPD where that would not fit)
        ld      hl,t_new
        and     GF_NEW
        jr      nz,.tagged
        ld      a,(row_flags)
        and     GF_UPDATED
        ret     z
        ld      hl,t_updated
        ld      de,(text_x)
        push    hl
        ld      hl,INFO_RIGHT - 7 * 8 - 2 - 4
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.tagged
        ld      hl,t_upd
.tagged:
        push    hl
        call    str_len
        sla     c                           ; its box: 8 a letter and 2
        sla     c
        sla     c
        inc     c
        inc     c
        ld      hl,INFO_RIGHT
        or      a
        sbc     hl,bc
        push    hl
        ld      a,INFO_Y + 28
        ld      de,10 << 8 | L_LIME
        call    rect
        pop     de
        inc     de
        pop     hl
        ld      a,INFO_Y + 29
        ld      bc,L_LIME << 8 | L_BLACK
        jp      draw_text_at

; HL: a text, A its row, C its colour: at INFO_X, on black.
info_text:
        ld      de,INFO_X
        ld      b,L_BLACK
        jp      draw_text_at

; DE: an icon, C its colour: at text_x on the version's row, text_x on past it.
info_icon:
        ld      hl,(text_x)
        push    hl
        ld      a,INFO_Y + 29
        ld      b,L_BLACK
        call    icon_at
        pop     hl
        ld      de,10
        add     hl,de
        ld      (text_x),hl
        ret

; What a game not ready needs: "needs:", then each file the folder's scan found missing (NEEDS: the target with the
; fewest, and which of its files), wrapped. needs_draw 0 counts the rows in needs_rows; 1 draws them from needs_y,
; needs_step apart, at most needs_most.
needs_walk:
        xor     a
        ld      (needs_rows),a
        ld      hl,t_needs
        ld      c,L_RED
        call    needs_line
        ld      hl,(pic_game)               ; (the cursor's game)
        add     hl,hl
        ld      de,NEEDS
        add     hl,de
        ld      a,(hl)
        ld      (needs_t),a
        inc     hl
        ld      a,(hl)
        ld      (needs_mask),a
        ld      ix,ITEMS
        ld      a,(item_n)
        or      a
        ret     z
        ld      b,a
.item:  push    bc
        ld      a,(needs_t)
        cp      (ix+0)
        jr      nz,.next
        ld      b,(ix+1)                    ; one of the files missing?
        inc     b
        ld      a,(needs_mask)
.bit:   rrca
        djnz    .bit
        jr      nc,.next
        ld      l,(ix+6)                    ; its name, to its '*'
        ld      h,(ix+7)
        ld      de,TBUF
        ld      b,TITLE_MAX
.c:     ld      a,(hl)
        cp      '*'
        jr      z,.named
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
.named: xor     a
        ld      (de),a
        ld      hl,TBUF
.wrap:  push    ix
        call    name_line                   ; SBUF: a line; HL: the rest
        push    hl
        ld      hl,SBUF
        ld      c,L_IVORY
        call    needs_line
        pop     hl
        pop     ix
        ld      a,(hl)
        or      a
        jr      nz,.wrap
.next:  ld      de,ITEM_SIZE
        add     ix,de
        pop     bc
        djnz    .item
        ret

; HL: a line, C its colour: counted, or drawn at the next row if there is room.
needs_line:
        ld      a,(needs_rows)
        ld      b,a
        inc     a
        ld      (needs_rows),a
        ld      a,(needs_draw)
        or      a
        ret     z
        ld      a,(needs_most)              ; row B: only below needs_most
        dec     a
        cp      b
        ret     c
        ld      a,(needs_step)
        ld      e,a
        ld      a,(needs_y)
        inc     b
.row:   dec     b
        jr      z,.at
        add     a,e
        jr      .row
.at:    ld      de,INFO_X
        ld      b,L_BLACK
        jp      draw_text_at

; ---- the picture's places

; The frame's inside black.
pic_blank:
        ld      hl,PIC_X
        ld      a,PIC_Y
        ld      bc,PIC_W
        ld      de,PIC_H << 8 | L_BLACK
        jp      rect

; Black, with dark dots every 4 pixels: a picture to come, or none.
pic_dots:
        call    pic_blank
        ld      hl,PIC_X + 2
        ld      b,PIC_W / 4
.col:   push    bc
        push    hl
        call    col_map
        ld      l,PIC_Y + 2
        ld      b,PIC_H / 4
        ld      a,L_DARK
.dot:   ld      (hl),a
        inc     l
        inc     l
        inc     l
        inc     l
        djnz    .dot
        pop     hl
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        pop     bc
        djnz    .col
        ret

; HL: a word, DE: its column: in the middle of the frame, dim on black.
pic_word:
        ld      a,PIC_Y + PIC_H / 2 - 4
        ld      bc,L_DIM
        jp      draw_text_at

; No picture for this game.
pic_nothing:
        call    pic_dots
        ld      hl,t_no_picture
        ld      de,PIC_X + (PIC_W - 10 * 8) / 2
        jr      pic_word

; ---- looking at the folders

draw_scanning:
        call    cls
        ld      hl,t_looking
        ld      de,RULE_X
        ld      a,120
        ld      bc,L_IVORY
        jp      draw_text_at

; HL: folders looked at so far: a bar, and how many.
draw_scan_bar:
        ld      (scan_done),hl
        ld      hl,RULE_X
        ld      a,134
        ld      bc,RULE_W
        ld      de,5 << 8 | L_DARK
        call    rect
        ld      de,(scan_done)              ; done x RULE_W / count: (done x 72 / count) x 4
        ld      a,RULE_W / 4
        call    mul8
        ld      de,(game_count)
        ld      a,d
        or      e
        jr      z,.text
        call    div16
        add     hl,hl
        add     hl,hl
        ld      a,h
        or      l
        jr      z,.text
        ld      b,h
        ld      c,l
        ld      hl,RULE_X
        ld      a,134
        ld      de,5 << 8 | L_LIME
        call    rect
.text:  ld      hl,(scan_done)
        ld      de,SBUF
        call    dec_text
        ld      hl,t_of_space
        call    copy_text
        ld      hl,(game_count)
        call    dec_text
        ld      hl,RULE_X
        ld      a,144
        ld      bc,RULE_W
        ld      de,8 << 8 | L_BLACK
        call    rect
        ld      hl,SBUF
        ld      de,RULE_X
        ld      a,144
        ld      bc,L_DIM
        jp      draw_text_at

; ---- the info page

; The credits, as INSTALL.NEX's info page has them; any key returns.
info_page:
        call    cls
        ld      hl,t_press_any
        ld      de,(320 - 24 * 8) / 2
        ld      a,INFO_KEYS_Y
        ld      bc,L_IVORY
        call    draw_text_at
        ld      hl,info_lines
        ld      a,INFO_TOP
        ld      (text_y),a
.line:  ld      e,(hl)                      ; its column (0: the end), colour and the gap before it
        ld      a,e
        or      a
        jr      z,.wait
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      a,(text_y)
        add     a,(hl)
        ld      (text_y),a
        inc     hl
        ld      d,0
        ld      b,L_BLACK
        call    draw_text_at
        inc     hl                          ; past its 0
        ld      a,(text_y)
        add     a,10
        ld      (text_y),a
        jr      .line
.wait:  call    wait_release
.down:  call    scan_keys
        or      a
        jr      z,.down
        jp      wait_release

; ---- the check for updates (U, or `.nxc check`)

CHECK_X         equ 16
CHECK_Y         equ 80

; The check, as a page of its own: what the network part found, or what went wrong; any key returns.
check_page:
        call    pic_close
        call    cls
        ld      hl,t_checking
        ld      de,CHECK_X
        ld      a,CHECK_Y
        ld      bc,L_IVORY
        call    draw_text_at
        ld      hl,t_break_stops
        ld      de,(320 - 14 * 8) / 2
        ld      a,INFO_KEYS_Y
        ld      bc,L_DIM
        call    draw_text_at
        call    net_run
        ld      hl,0                        ; its words gone
        ld      a,CHECK_Y
        ld      bc,320
        ld      de,8 << 8 | L_BLACK
        call    rect
        ld      hl,0
        ld      a,INFO_KEYS_Y
        ld      bc,320
        ld      de,8 << 8 | L_BLACK
        call    rect
        ld      a,(chk_result)
        cp      C_UPDATE + 1
        jr      nc,.error
        ld      hl,t_up_to_date
        or      a
        jr      z,.head
        ld      hl,t_update_avail
.head:  ld      a,CHECK_Y                   ; Up to date, or Update available:
        ld      c,L_LIME
        call    check_line
        ld      de,SBUF                     ; release DATE SHORT
        ld      hl,t_release_sp
        call    copy_text
        ld      hl,chk_id
        call    copy_text
        ld      hl,SBUF
        ld      a,CHECK_Y + 12
        ld      c,L_IVORY
        call    check_line
        ld      a,(chk_result)
        or      a
        jr      z,.card
        ld      de,SBUF                     ; N new, N updated, N removed
        ld      hl,(chk_new)
        call    dec_text
        ld      hl,t_new_sp
        call    copy_text
        ld      hl,(chk_upd)
        call    dec_text
        ld      hl,t_updated_sp
        call    copy_text
        ld      hl,(chk_rem)
        call    dec_text
        ld      hl,t_removed
        call    copy_text
        ld      hl,SBUF
        ld      a,CHECK_Y + 24
        ld      c,L_IVORY
        call    check_line
        jr      .card
.error: cp      C_STATUS
        jr      nz,.said
        ld      de,SBUF                     ; updates.fogjaw.com says 404
        ld      hl,t_says
        call    copy_text
        ld      hl,(chk_status)
        call    dec_text
        ld      hl,SBUF
        jr      .red
.said:  sub     C_NO_RECORD                 ; the A'th line of t_check_errors
        ld      b,a
        ld      hl,t_check_errors
        jr      z,.red
        xor     a
.skip:  push    bc
        ld      bc,0
        cpir
        pop     bc
        djnz    .skip
.red:   ld      a,CHECK_Y
        ld      c,L_RED
        call    check_line
.card:  ld      a,(chk_rec)                 ; and the card's own release, if its record was read
        or      a
        jr      z,.keys
        ld      de,SBUF
        ld      hl,t_this_card
        call    copy_text
        ld      hl,chk_rec
        call    copy_text
        ld      hl,SBUF
        ld      a,CHECK_Y + 48
        ld      c,L_DIM
        call    check_line
.keys:  ld      hl,t_press_any
        ld      de,(320 - 24 * 8) / 2
        ld      a,INFO_KEYS_Y
        ld      bc,L_IVORY
        call    draw_text_at
        call    wait_release
.down:  call    scan_keys
        or      a
        jr      z,.down
        jp      wait_release

; HL: a line of the check's page, A its row, C its colour: at CHECK_X, on black.
check_line:
        ld      de,CHECK_X
        ld      b,L_BLACK
        jp      draw_text_at

; Until no key is down.
wait_release:
        call    scan_keys
        or      a
        jr      nz,wait_release
        ret

; ---- texts cut to fit (tools/nxc_launcher.py: shorten, split_line, publisher_line, wrap_name)

; HL: a text, A: columns. SBUF: the text, without its bracketed ends while it is too long, then cut at a word with
; an ellipsis if it still is.
shorten:
        ld      (sh_w),a
        ld      de,SBUF
        call    copy_max
.fit:   ld      hl,SBUF
        call    str_len
        ld      a,(sh_w)
        cp      c
        ret     nc
        call    drop_bracket
        jr      nc,.fit
; SBUF longer than sh_w: its words that fit in sh_w - 1 columns, without the punctuation they end in, then the
; ellipsis; or the first sh_w - 1 characters if no word fits.
cut_words:
        ld      a,(sh_w)
        dec     a
        ld      c,a                         ; n
        ld      b,0
        ld      hl,SBUF
        add     hl,bc
        ld      a,(hl)                      ; the character after: a space ends the words there
        ld      e,c                         ; the end, so far n
        cp      ' '
        jr      z,.strip
.space: dec     hl                          ; else the last space before it
        ld      a,l
        cp      low SBUF
        jr      nz,.look
        ld      a,h
        cp      high SBUF
        jr      z,.first
.look:  ld      a,(hl)
        dec     e
        cp      ' '
        jr      nz,.space
        jr      .strip
.first: ld      a,(hl)                      ; (a space first)
        cp      ' '
        ld      e,0
        jr      z,.strip
        ld      e,c
.strip: ld      a,e                         ; drop ' :,;-/.' at its end
        or      a
        jr      z,.none
        ld      hl,SBUF - 1
        ld      d,0
        add     hl,de
        ld      a,(hl)
        push    hl
        ld      hl,t_strip
        call    in_set
        pop     hl
        jr      nz,.cut
        dec     e
        jr      .strip
.none:  ld      e,c                         ; nothing left: the first n
.cut:   ld      d,0
        ld      hl,SBUF
        add     hl,de
        ld      (hl),ELLIPSIS
        inc     hl
        ld      (hl),0
        ret

; Z if A is in the text at HL.
in_set: cp      (hl)
        ret     z
        inc     hl
        push    af
        ld      a,(hl)
        or      a
        jr      z,.no
        pop     af
        jr      in_set
.no:    pop     af
        or      1
        ret

; SBUF, C long (2 or more): without a bracketed part at its end, nor the spaces before it, if there is something but
; spaces before it. Carry if it has none.
drop_bracket:
        ld      b,0
        ld      hl,SBUF - 1
        add     hl,bc
        ld      a,(hl)
        ld      d,'('
        cp      ')'
        jr      z,.open
        ld      d,'['
        cp      ']'
        scf
        ret     nz
.open:  ld      e,c                         ; E: the place HL is at, from the last
        dec     e
.back:  dec     e                           ; its last opening, after the first character
        jr      z,.none
        dec     hl
        ld      a,(hl)
        cp      d
        jr      nz,.back
        push    hl                          ; something but spaces before it?
        ld      b,e
        ld      hl,SBUF
.word:  ld      a,(hl)
        inc     hl
        cp      ' '
        jr      nz,.some
        djnz    .word
        pop     hl
.none:  scf
        ret
.some:  pop     hl
.cut:   ld      (hl),0
        dec     hl
        ld      a,(hl)
        cp      ' '
        jr      z,.cut
        or      a
        ret

; HL's text to DE, at most TITLE_MAX characters, and a 0.
copy_max:
        ld      b,TITLE_MAX
.c:     ld      a,(hl)
        ld      (de),a
        or      a
        ret     z
        inc     hl
        inc     de
        djnz    .c
        xor     a
        ld      (de),a
        ret

; HL: a text, A: columns. SBUF: its first line, at the last space that fits (or cut at the columns if none does,
; or the space is first); LBUF: the rest, without the spaces it starts with.
split_line:
        ld      (sh_w),a
        ld      de,SBUF
        call    copy_max
        xor     a
        ld      (LBUF),a
        ld      hl,SBUF
        call    str_len
        ld      a,(sh_w)
        cp      c
        ret     nc
        ld      c,a                         ; the last space at w or before, after the first character
        ld      b,0
        ld      hl,SBUF
        add     hl,bc
        ld      e,c
.look:  ld      a,(hl)
        cp      ' '
        jr      z,.at
        dec     hl
        dec     e
        jr      nz,.look
        ld      e,c                         ; none: cut at w
        ld      hl,SBUF
        add     hl,bc
.at:    push    hl                          ; the rest, without its spaces
.lead:  ld      a,(hl)
        cp      ' '
        jr      nz,.rest
        inc     hl
        jr      .lead
.rest:  ld      de,LBUF
        call    copy_text
        pop     hl
.cut:   ld      (hl),0                      ; the line, without its spaces at the end
        dec     hl
        ld      a,(hl)
        cp      ' '
        jr      z,.cut
        ret

; HL: a publisher and year. SBUF: it whole if it fits PANEL_COLS; else without the comma before the year; else its
; last words dropped before ", year"; else cut as shorten cuts.
publisher_line:
        ld      (pub_src),hl
        ld      de,SBUF
        call    copy_max
        ld      hl,SBUF
        call    str_len
        ld      a,c
        cp      PANEL_COLS + 1
        ret     c
        ld      hl,SBUF                     ; its last ", "
        add     hl,bc
.find:  dec     hl
        ld      a,l
        cp      low SBUF
        jr      nz,.f
        ld      a,h
        cp      high SBUF
        jp      z,.whole
.f:     ld      a,(hl)
        cp      ','
        jr      nz,.find
        inc     hl
        ld      a,(hl)
        dec     hl
        cp      ' '
        jr      nz,.find
        ld      (hl),0                      ; SBUF: the name; LBUF: the year, 1 to 4 digits
        inc     hl
        inc     hl
        ld      de,LBUF
        call    copy_text
        ld      hl,LBUF
        call    str_len
        ld      a,c
        or      a
        jp      z,.whole
        cp      5
        jp      nc,.whole
        ld      b,c
        ld      hl,LBUF
.d:     ld      a,(hl)
        call    is_digit
        jp      nc,.whole
        inc     hl
        djnz    .d
        ld      (pub_year),a                ; (C: the year's length)
        ld      a,c
        ld      (pub_year),a
        ld      hl,SBUF                     ; "name year" if that fits
        call    str_len
        ld      a,(pub_year)
        add     a,c
        inc     a
        cp      PANEL_COLS + 1
        jr      nc,.words
        ld      a,' '
        jr      .join
.words: ld      hl,SBUF                     ; a word off the name: the last space, then ' :,;-/' before it
        call    str_len
        ld      a,c
        or      a
        jp      z,.whole
        add     hl,bc
.sp:    dec     hl
        ld      a,(hl)
        cp      ' '
        jr      z,.drop
        ld      a,l
        cp      low SBUF
        jr      nz,.sp
        ld      a,h
        cp      high SBUF
        jr      nz,.sp
        jr      .whole                      ; one word left
.drop:  ld      (hl),0
        ld      a,l
        cp      low SBUF
        jr      nz,.ds
        ld      a,h
        cp      high SBUF
        jr      z,.words                    ; (nothing left: tried again, and found none)
.ds:    dec     hl
        ld      a,(hl)
        push    hl
        ld      hl,t_strip_pub
        call    in_set
        pop     hl
        jr      z,.drop
        ld      hl,SBUF
        call    str_len
        ld      a,c
        or      a
        jr      z,.words
        ld      a,(pub_year)
        add     a,c
        add     a,2
        cp      PANEL_COLS + 1
        jr      nc,.words
        ld      a,','
.join:  ld      hl,SBUF                     ; SBUF: the name, then ", " or " ", then the year
        add     hl,bc
        cp      ','
        jr      nz,.sp1
        ld      (hl),a
        inc     hl
.sp1:   ld      (hl),' '
        inc     hl
        ex      de,hl
        ld      hl,LBUF
        jp      copy_text
.whole: ld      hl,(pub_src)
        ld      a,PANEL_COLS
        jp      shorten

; HL: a file's name, or what is left of it. SBUF: its next line of PANEL_COLS, broken before the last ( or [, or after
; the last space, that leaves something on the line, else at PANEL_COLS; HL: the rest.
name_line:
        push    hl
        call    str_len
        pop     hl
        ld      a,c
        cp      PANEL_COLS + 1
        jr      nc,.long
        ld      de,SBUF                     ; the last line
        call    copy_text
        dec     hl
        ret
.long:  ld      e,0                         ; the cut
        ld      b,1
.i:     push    hl
        ld      a,l
        add     a,b
        ld      l,a
        jr      nc,.n
        inc     h
.n:     ld      a,(hl)
        cp      '('
        jr      z,.yes
        cp      '['
        jr      z,.yes
        dec     hl
        ld      a,(hl)
        cp      ' '
        jr      nz,.no
.yes:   ld      e,b
.no:    pop     hl
        inc     b
        ld      a,b
        cp      PANEL_COLS + 1
        jr      nz,.i
        ld      a,e
        or      a
        jr      nz,.cut
        ld      e,PANEL_COLS
.cut:   ld      b,e                         ; the line, without the spaces it ends in
        ld      de,SBUF
.c:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
        xor     a
        ld      (de),a
.trim:  dec     de
        ld      a,(de)
        cp      ' '
        ret     nz
        xor     a
        ld      (de),a
        jr      .trim
