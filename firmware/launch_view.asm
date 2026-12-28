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
ROW_H           equ 10
ROWS            equ 15
MARK_X          equ 140
LIST_COLS       equ 16                      ; a title with a mark after it
LIST_COLS_BARE  equ 17                      ; and without
SCROLL_X        equ 151
SCROLL_Y        equ 58
SCROLL_H        equ ROWS * ROW_H
FRAME_X         equ 156
FRAME_Y         equ 58
FRAME_W         equ 164
FRAME_H         equ 124
PIC_X           equ 158
PIC_Y           equ 60
PIC_W           equ 160
PIC_H           equ 120
INFO_X          equ 158
INFO_Y          equ 184
INFO_RIGHT      equ 310                     ; text ends by here: clear of a TV's right edge
PANEL_COLS      equ 19
FOOT_RULE_Y     equ 221
KEYS_X          equ 8
KEYS1_Y         equ 224                     ; the keys' last line ends at 240, inside a TV's safe area
KEYS2_Y         equ 233
DATE_RIGHT      equ 310
INFO_TOP        equ 62
INFO_KEYS_Y     equ 229
FOOT_TOP        equ KEYS1_Y - 1             ; the footer's lines, with the row a pad button's cap has over them
FOOT_H          equ KEYS2_Y + 9 - FOOT_TOP
SCAN_Y          equ 150                     ; "Looking at the games...", under the ident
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

; The footer: HL, DE its two lines (with colour marks). (The loader's date is on the credits page, C.)
footer: push    de
        ld      de,KEYS_X
        ld      a,KEYS1_Y
        call    draw_marked
        pop     hl
        ld      de,KEYS_X
        ld      a,KEYS2_Y
        jp      draw_marked

; The list's footer, for the keyboard or the pad, whichever was used last: the keyboard's first line names the view 0
; goes to next. None while the actions box is up (its own). A list too long for the Next's memory says how many games
; are left out, in its second line.
list_footer:
        ld      a,(box_on)
        or      a
        ret     nz
        call    foot_clear                  ; (both lines cleared: the first's length changes)
        ld      a,(dev_pad)
        or      a
        jr      z,.keys
        ld      hl,t_pkeys1
        ld      de,t_pkeys2
        jr      .both
.keys:  ld      de,SBUF
        ld      hl,t_keys1
        call    copy_text
        ld      a,(all_mode)
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,t_next_view
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        ld      de,SBUF
.end:   ld      a,(de)                      ; (after what is there)
        or      a
        jr      z,.add
        inc     de
        jr      .end
.add:   call    copy_text
        ld      hl,t_keys1b
        call    copy_text
        ld      hl,SBUF
        ld      de,t_keys2
.both:  push    hl                          ; games there was no memory for: that, in place of the second line
        ld      hl,(games_lost)
        ld      a,h
        or      l
        jr      z,.all
        ld      de,TBUF
        ld      a,2
        ld      (de),a
        inc     de
        call    dec_text
        ld      hl,t_lost
        call    copy_text
        ld      de,TBUF
.all:   pop     hl
        jr      footer

foot_clear:
        ld      hl,0
        ld      a,FOOT_TOP
        ld      bc,320
        ld      de,FOOT_H << 8 | L_BLACK
        jp      rect

; The other of keyboard and pad used, in the list (key_get): its footer, or the update's banner, and an empty view's
; hint, drawn for it.
hints_new:
        xor     a
        ld      (dev_new),a
        ld      a,(box_on)
        or      a
        ret     nz
        ld      a,(upd_banner_on)
        or      a
        jr      z,.foot
        call    upd_draw_banner
        jr      .empty
.foot:  call    list_footer
.empty: call    view_empty
        ret     nz
        jp      draw_list

; The count, big, and what it counts under it: the ready view's "of N ready", the others' the games they list.
draw_count:
        ld      hl,COUNT_CLEAR_X            ; (what was there cleared: the view may have changed)
        ld      a,COUNT_Y
        ld      bc,320 - COUNT_CLEAR_X
        ld      de,(OF_Y + 8 - COUNT_Y) << 8 | L_BLACK
        call    rect
        ld      a,(all_mode)
        or      a
        ld      hl,(ready_count)
        jr      z,.big
        ld      hl,(view_n)
.big:   ld      de,COUNT_RIGHT
        ld      a,COUNT_Y
        call    big_number
        ld      a,(all_mode)
        or      a
        jr      nz,.word
        ld      de,SBUF                     ; "of N ready"
        ld      hl,t_of
        call    copy_text
        ld      hl,(game_count)
        call    dec_text
        ld      hl,t_ready
        call    copy_text
        ld      hl,SBUF
        jr      .say
.word:  add     a,a                         ; "games", "favourites", "played lately"
        ld      e,a
        ld      d,0
        ld      hl,t_counts - 2
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
.say:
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
        call    glint_reset
        call    draw_count
        call    list_footer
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
        call    bar_snap                    ; the list drawn whole: the bar where the cursor is (no glide)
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
        add     a,b                         ; x 10
        add     a,LIST_Y
        ld      (row_y),a
        ld      e,c
        ld      d,0
        ld      hl,(top)
        add     hl,de
        ld      (row_at),hl
        xor     a                           ; the bar where bar_y has it: all of the row, none, or a part
        ld      (row_split),a
        call    view_empty
        ld      a,L_BLACK
        jr      z,.bar                      ; (no game in the view: no bar)
        ld      a,(row_y)
        dec     a
        ld      b,a                         ; the row's top, as a bar's
        ld      a,(bar_y)
        sub     b
        ld      a,L_LIME
        jr      z,.bar
        ld      a,(bar_y)
        sub     b
        jr      nc,.below
        neg                                 ; the bar above the row's top: its last rows in it
        cp      ROW_H
        ld      a,L_BLACK
        jr      nc,.bar
        ld      a,b
        ld      (split_top),a
        ld      a,(bar_y)
        add     a,ROW_H
        ld      (split_end),a
        jr      .split
.below: cp      ROW_H                       ; below it: its first rows in the row
        ld      a,L_BLACK
        jr      nc,.bar
        ld      a,(bar_y)
        ld      (split_top),a
        ld      a,b
        add     a,ROW_H
        ld      (split_end),a
.split: ld      a,1
        ld      (row_split),a
        xor     a                           ; (L_BLACK)
.bar:   ld      (row_bg),a
        ld      e,a
        ld      a,(row_split)
        or      a
        jr      nz,.parts
        ld      d,ROW_H
        ld      hl,BAR_X
        ld      a,(row_y)
        dec     a
        ld      bc,BAR_W
        call    rect
        jr      .whole
.parts: ld      a,(split_end)               ; the bar's part lime, the rest black: each pixel written once
        ld      hl,split_top
        sub     (hl)
        ld      d,a
        ld      e,L_LIME
        ld      hl,BAR_X
        ld      a,(split_top)
        ld      bc,BAR_W
        call    rect
        ld      a,(row_y)
        dec     a
        ld      b,a                         ; the row's top
        ld      a,(split_top)
        cp      b
        jr      z,.under
        sub     b                           ; black above the bar's part
        ld      d,a
        ld      a,b
        jr      .black
.under: ld      a,b                         ; black under it
        add     a,ROW_H
        ld      hl,split_end
        sub     (hl)
        ld      d,a
        ld      a,(split_end)
.black: ld      e,L_BLACK
        ld      hl,BAR_X
        ld      bc,BAR_W
        call    rect
.whole:
        ld      hl,(row_at)                 ; a game there?
        ld      de,(view_n)
        or      a
        sbc     hl,de
        jr      c,.game
        call    view_empty                  ; none: the view's two lines (nothing ready, no favourites, none played)
        ret     nz
        ld      a,(row_at)
        cp      2
        ret     nc
        ld      b,a
        ld      a,(all_mode)
        add     a,a
        add     a,b
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,t_empty
        ld      a,(dev_pad)                 ; the pad's second lines say where in the actions box
        or      a
        jr      z,.lines
        ld      hl,t_pempty
.lines: add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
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
        ld      a,(row_flags)               ; a column less for NEW's or UPDATED's mark; two for a favourite's,
        ld      b,LIST_COLS_BARE - 2        ; left of where NEW's goes, with it or not
        bit     4,a                         ; GF_FAV
        jr      nz,.cols
        ld      b,LIST_COLS_BARE
        and     GF_NEW | GF_UPDATED
        jr      z,.cols
        dec     b
.cols:  ld      a,b
        ld      hl,TBUF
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
        ld      a,(row_split)               ; across the bar's edge: draw_icon_split, glyph by glyph
        ld      (gsplit),a
        ld      hl,SBUF
        ld      de,LIST_X
        ld      a,(row_bg)
        ld      b,a
        ld      a,(row_y)
        call    draw_text_at
        xor     a
        ld      (gsplit),a
        ld      a,(row_flags)               ; a favourite: its mark, lime (black on the bar), left of NEW's place
        and     GF_FAV
        jr      z,.news
        ld      a,(row_bg)
        ld      b,a
        or      a
        ld      c,L_LIME
        jr      z,.fc
        ld      c,L_BLACK
.fc:    ld      a,(row_split)
        ld      (gsplit),a
        ld      de,icon_fav
        ld      hl,MARK_X - 8
        ld      a,(row_y)
        call    icon_at
        xor     a
        ld      (gsplit),a
.news:  ld      a,(row_flags)               ; its mark: NEW's glow or UPDATED's, black on the bar
        and     GF_NEW | GF_UPDATED
        ret     z
        ld      de,icon_new
        ld      c,G_NEW
        and     GF_NEW
        jr      nz,.mark
        ld      de,icon_upd
        ld      c,G_UPD
.mark:  ld      a,(row_bg)
        or      a
        jr      z,.put
        ld      c,L_BLACK
.put:   ld      b,a
        ld      a,(row_split)
        ld      (gsplit),a
        ld      hl,MARK_X
        ld      a,(row_y)
        call    icon_at
        xor     a
        ld      (gsplit),a
        ret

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
.rows:  call    bar_move                    ; the same page: the bar glides there (launch_touch.asm)
        jp      draw_panel

; ---- the view: the games the list shows

; VIEW: every game, or those ready; view_n how many.
view_make:
        ld      a,(all_mode)                ; favourites, recent: the detail part's
        cp      2
        jr      c,.list
        ld      hl,DET_VIEW
        jp      det_call
.list:  ld      hl,0
        ld      (view_n),hl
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
.in:    push    hl
        ld      hl,(view_n)
        ld      a,GT_VIEW
        call    entry_at
        pop     de
        ld      (hl),e
        inc     l
        ld      (hl),d
        ld      hl,(view_n)
        inc     hl
        ld      (view_n),hl
        ex      de,hl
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

; The cursor on the game played last (recently played's first) if the view has it, at the top of its page.
view_last:
        ld      hl,DET_LAST
        call    det_call
        ld      hl,0
.find:  push    hl
        ld      de,(view_n)
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        push    hl
        call    view_game
        ld      de,(last_game)
        or      a
        sbc     hl,de
        pop     hl
        jr      z,.at
        inc     hl
        jr      .find
.at:    ld      (cursor),hl
        ld      (top),hl
        jp      fix_top

; HL: a place in the view. HL: its game.
view_game:
        ld      a,GT_VIEW
        jp      entry_word

; HL: the cursor's game.
cur_game:
        ld      hl,(cursor)
        jr      view_game

; With all_mode changed: the view made again, the cursor on the same game, or the next one there, or the last (from
; an empty view, the game the cursor was on before it).
view_keep:
        call    view_empty                  ; (an empty view: the game kept from the view before it)
        jr      z,.kept
        call    cur_game
        ld      (keep_game),hl
.kept:  call    view_make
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
        ld      a,(intro_on)                ; the counts when the launcher opens, first
        or      a
        jp      nz,intro_panel
        ld      hl,(view_n)
        ld      a,h
        or      l
        jr      nz,.game
        ld      a,(box_on)                  ; (the actions box over the picture: what is under it only)
        or      a
        ret     nz
        jp      pic_blank
.game:  call    cur_game
        ld      (pic_game),hl
        call    game_flags
        ld      (row_flags),a
        ld      hl,(pic_game)
        call    fetch_line
        call    targets_prepare
        ld      a,(box_on)
        or      a
        jp      nz,draw_info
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
        call    draw_info                   ; not ready: its card says what it needs
        ld      a,ST_NEEDED
        jp      draw_card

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
        ld      a,PANEL_COLS
        call    publisher_line
        ld      hl,SBUF
        ld      a,INFO_Y + 18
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
        ld      a,INFO_Y + 27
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
.st:    ld      a,INFO_Y + 27
        ld      bc,L_LIME
        call    draw_text_at
        ld      hl,(gx)
        ld      (text_x),hl
.tag:   ld      a,G_NEW                     ; NEW, or UPDATED (UPD where that would not fit), in its glow
        ld      (tag_col),a
        ld      a,(row_flags)
        ld      hl,t_new
        and     GF_NEW
        jr      nz,.tagged
        ld      a,(row_flags)
        and     GF_UPDATED
        ret     z
        ld      a,G_UPD
        ld      (tag_col),a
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
        ld      a,INFO_Y + 26
        ld      d,10
        ld      a,(tag_col)
        ld      e,a
        ld      a,INFO_Y + 26
        call    rect
        pop     de
        inc     de
        pop     hl
        ld      a,(tag_col)
        ld      b,a
        ld      c,L_BLACK
        ld      a,INFO_Y + 27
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
        ld      a,INFO_Y + 27
        ld      b,L_BLACK
        call    icon_at
        pop     hl
        ld      de,10
        add     hl,de
        ld      (text_x),hl
        ret

; What a game not ready needs, on its card: each file the folder's scan found missing (NEEDS: the target with the
; fewest, and which of its files), wrapped to CARD_FILE_COLS, at most CARD_FILE_ROWS lines.
needs_walk:
        xor     a
        ld      (needs_rows),a
        ld      a,CARD_FILE_COLS
        ld      (nl_w),a
        ld      hl,(pic_game)               ; (the cursor's game)
        ld      a,GT_NEEDS
        call    entry_word
        ld      a,l
        ld      (needs_t),a
        ld      a,h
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
        ld      l,(ix+6)                    ; its name, to its '*' (NAMEBUF: a name may be longer than a title,
        ld      h,(ix+7)                    ; and the card has room for 6 lines of it)
        ld      de,NAMEBUF
        ld      b,255
.c:     ld      a,(hl)
        cp      '*'
        jr      z,.named
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
.named: xor     a
        ld      (de),a
        ld      hl,NAMEBUF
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

; HL: a line, C its colour: drawn at the card's next file row, if there is one.
needs_line:
        ld      a,(needs_rows)
        cp      CARD_FILE_ROWS
        ret     nc
        ld      b,a
        inc     a
        ld      (needs_rows),a
        ld      a,b                         ; CARD_FILES_Y + 9 x row
        add     a,a
        add     a,a
        add     a,a
        add     a,b
        add     a,CARD_FILES_Y
        ld      de,CARD_X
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


; ---- looking at the folders

draw_scanning:
        ld      a,(ident_shown)             ; under the ident, or on the frame every screen has
        or      a
        call    z,cls
        ld      hl,t_looking
        ld      de,RULE_X
        ld      a,SCAN_Y
        ld      bc,L_IVORY
        jp      draw_text_at

; HL: folders looked at so far: a bar, and how many.
draw_scan_bar:
        ld      (scan_done),hl
        ld      hl,RULE_X
        ld      a,SCAN_Y + 14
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
        ld      a,SCAN_Y + 14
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
        ld      a,SCAN_Y + 24
        ld      bc,RULE_W
        ld      de,8 << 8 | L_BLACK
        call    rect
        ld      hl,SBUF
        ld      de,RULE_X
        ld      a,SCAN_Y + 24
        ld      bc,L_DIM
        jp      draw_text_at

; ---- the detail card (I) and the credits (C): lines the detail part (launch_det.asm) makes, drawn here

PG_BOTTOM       equ FOOT_RULE_Y - 9         ; the last row a line may start on
PG_ROWS         equ 13                      ; lines a page moves (5, 8)

; HL: an entry of the detail part (DET_*), DE: a game. The part read in the first time. Carry if it cannot be. While
; an answer comes in over Wi-Fi it waits, the update's task running meanwhile (idle), as the picture does.
det_call:
        push    hl
        push    de
.rx:    ld      a,(upd_rx)
        or      a
        jr      z,.go
        call    idle
        jr      .rx
.go:    ld      hl,det_parts
        or      a
        call    upd_load
        pop     de
        pop     hl
        jr      nc,.call
        cp      E_CUT                       ; cut, or its tag not there: what the launcher says is in it too
        scf
        ret     nz
        ld      hl,msg_cut
        jp      launch_fail
.call:  ld      a,P_DET
        jp      part_call
det_parts:      db      P_DET, 0

; The detail part's two pages, taken once (a part in slot A takes none, spec/UPDATE-PARTS.md): det_page for the
; lines of the card or the credits, det_vpage for a patch's values. Carry if there is not the memory.
det_pages:
        ld      hl,det_page
        call    .one
        ret     c
        ld      hl,det_vpage
.one:   ld      a,(hl)
        or      a
        ret     nz
        call    page_take
        ret     c
        ld      (hl),a
        ret
det_vpage:      db      0

; I, or the pad's A (or the actions box's Info card): the cursor's game's card.
card_show:
        call    view_empty
        ret     z
        call    det_pages
        ret     c
        call    cur_game
        push    hl
        call    fetch_line                  ; the files it accepts, for the card
        call    accepts_read
        pop     de
        ld      hl,DET_CARD
        call    det_call
        ret     c
        xor     a
        jr      page_show

; C (or the actions box's Credits), or `.nxc info`: the credits.
credits_show:
        call    det_pages
        ret     c
        ld      hl,DET_CREDITS
        call    det_call
        ret     c
        ld      a,1
; A: 0 the card, 1 the credits: det_page's lines, a page of them; the card's scroll (6 7, the pad's up and down),
; page (5 8, left and right) and go to the credits (C, the pad's A); any other key or button goes back (BREAK, the
; pad's FIRE or C), and any at all from the credits.
page_show:
        ld      (pg_mode),a
        ld      hl,0
        ld      (pg_first),hl
        call    cls
        ld      a,(pg_mode)
        or      a
        jr      nz,.cfoot
        ld      hl,t_card1
        ld      de,t_card2
        call    footer
        jr      .lines
.cfoot: ld      hl,det_foot
        ld      de,KEYS_X
        ld      a,KEYS1_Y
        ld      bc,L_DIM
        call    draw_text_at
        ld      hl,t_press_any
        ld      de,(320 - T_PRESS_ANY_W * 8) / 2
        ld      a,KEYS2_Y
        ld      bc,L_IVORY
        call    draw_text_at
.lines: ld      hl,0                        ; the lines' place cleared
        ld      a,INFO_TOP - 1
        ld      bc,320
        ld      de,(FOOT_RULE_Y - INFO_TOP) << 8 | L_BLACK
        call    rect
        ld      a,(det_page)
        call    map2
        ld      hl,$4000
        ld      bc,(pg_first)
.skip:  ld      a,b                         ; past pg_first of them
        or      c
        jr      z,.drawn
        ld      a,(hl)
        or      a
        jr      z,.done
        inc     hl
        inc     hl
        inc     hl
        xor     a
        push    bc
        ld      bc,0
        cpir
        pop     bc
        dec     bc
        jr      .skip
.drawn: ld      a,INFO_TOP
        ld      (text_y),a
.line:  ld      e,(hl)                      ; its column (0: the end), colour and the gap before it
        ld      a,e
        or      a
        jr      z,.done
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      a,(text_y)
        add     a,(hl)
        cp      PG_BOTTOM + 1
        jr      nc,.done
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
.done:  ld      a,BASIC_MMU2
        call    map2
.key:   call    key_wait
        di                                  ; the key, as key_get takes it
        ld      a,(latch_caps)
        ld      (caps),a
        ld      hl,key_latch
        ld      a,(hl)
        ld      (hl),0
        ei
        call    key_action
        ld      b,a
        ld      a,(pg_mode)
        or      a
        ret     nz                          ; the credits: any key back
        ld      a,b
        ld      hl,(pg_first)
        ld      de,1
        cp      ACT_DOWN
        jr      z,.down
        cp      ACT_PGDN
        ld      de,PG_ROWS
        jr      z,.down
        ld      de,-1
        cp      ACT_UP
        jr      z,.up
        cp      ACT_PGUP
        ld      de,-PG_ROWS
        jr      z,.up
        cp      ACT_INFO
        jr      z,.credits
        cp      ACT_CREDITS
        ret     nz
.credits:
        call    credits_show
        ret
.down:  add     hl,de                       ; not past the last line
        ex      de,hl
        ld      hl,(det_count)
        dec     hl
        or      a
        sbc     hl,de
        jr      nc,.to
        add     hl,de
        ex      de,hl
        jr      .to
.up:    add     hl,de
        ex      de,hl
        bit     7,d
        jr      z,.to
        ld      de,0
.to:    ld      (pg_first),de
        jp      .lines

; F, or the actions box's Fav: the cursor's game a favourite, or not. In the favourites view it goes from it at once, the cursor
; on the game after it there, or the last.
fav_key:
        call    view_empty
        ret     z
        call    cur_game
        ex      de,hl
        ld      hl,DET_FAV
        call    det_call
        ret     c
        ld      a,(all_mode)
        cp      2
        jr      z,.view
        ld      hl,(cursor)                 ; its row, with its mark or without
        ld      de,(top)
        or      a
        sbc     hl,de
        ld      a,l
        jp      draw_row
.view:  call    view_keep
        call    draw_count
        call    draw_list
        jp      draw_panel

; 0, or the actions box's View: the next view (ready, all, favourites, recent), kept in RECENT.TXT for the next
; time; view_step, C 1 or -1: the next or the one before.
view_next:
        ld      c,1
view_step:
        ld      a,(all_mode)
        add     a,c
        and     3
        ld      (all_mode),a
        call    view_keep
        call    draw_count
        call    list_footer
        call    draw_list
        call    draw_panel
        ld      hl,DET_SAVE
        jp      det_call

; ---- the check for updates (U, or `.nxc check`)

CHECK_X         equ 16
CHECK_Y         equ 80

; The check, as a page of its own (spec/UPDATE-PROTOCOL.md, "The daily check", always made): the task UJ_CHECK in
; the foreground, then its line; any key returns.
check_page:
        call    pic_close
        call    cls
        ld      hl,t_checking
        ld      de,CHECK_X
        ld      a,CHECK_Y
        ld      bc,L_IVORY
        call    draw_text_at
        call    stops_hint
        call    latch_start                 ; (BREAK, or the pad's FIRE or C, pressed from now stops it)
        ld      a,UJ_CHECK
        call    upd_run
        ld      hl,0                        ; its words gone
        ld      a,CHECK_Y
        ld      bc,320
        ld      de,8 << 8 | L_BLACK
        call    rect
        call    stops_clear
        call    upd_banner_set
        call    upd_line                    ; its line, in SBUF; A its colour
        ld      c,a
        ld      a,CHECK_Y
        call    upd_draw
        call    press_any
        jp      key_wait

; What stops the check or the update, under it.
stops_hint:
        ld      hl,t_break_stops
        ld      de,(320 - T_STOPS_W * 8) / 2
        ld      a,INFO_KEYS_Y
        jp      draw_marked

stops_clear:
        ld      hl,0
        ld      a,INFO_KEYS_Y - 1           ; (with its caps' row above it)
        ld      bc,320
        ld      de,9 << 8 | L_BLACK
        jp      rect

; Press any key or button to go back, under the page.
press_any:
        ld      hl,t_press_any
        ld      de,(320 - T_PRESS_ANY_W * 8) / 2
        ld      a,INFO_KEYS_Y
        ld      bc,L_IVORY
        jp      draw_text_at

check_line:
        ld      de,CHECK_X
        ld      b,L_BLACK
        jp      draw_text_at

; Until no key is down on the keyboard (BASIC reads no joystick).
wait_release:
        call    scan_board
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

; HL: a publisher and year, A: the columns. SBUF: it whole if it fits; else without the comma before the year; else its
; last words dropped before ", year"; else cut as shorten cuts.
publisher_line:
        ld      (pub_w),a
        ld      (pub_src),hl
        ld      de,SBUF
        call    copy_max
        ld      hl,SBUF
        call    str_len
        ld      a,(pub_w)
        cp      c
        ret     nc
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
        call    .over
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
        call    .over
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
        ld      a,(pub_w)
        jp      shorten
.over:  push    hl                          ; A: a length. No carry if it is over pub_w.
        ld      hl,pub_w
        dec     a
        cp      (hl)
        pop     hl
        ret

; HL: a file's name, or what is left of it. SBUF: its next line of nl_w, broken before the last ( or [, or after
; the last space, that leaves something on the line, else at nl_w; HL: the rest.
name_line:
        push    hl
        call    str_len
        pop     hl
        ld      a,(nl_w)
        cp      c
        jr      c,.long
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
        ld      a,(nl_w)
        inc     a
        cp      b
        jr      nz,.i
        ld      a,e
        or      a
        jr      nz,.cut
        ld      a,(nl_w)
        ld      e,a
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
