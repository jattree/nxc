; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX with a pad: a Kempston joystick, or a Mega Drive pad in Kempston mode, read as the launcher and the
; loader read it (launch.asm's scan_pad, each button by itself: one counts as it goes down, so one held from before or
; stuck never does, and a port that reads as no joystick has none). With its directions and FIRE alone: the menu (up
; and down move the bar over INSTALL, UPDATE, REMOVE, QUIT and the footer's info, FIRE chooses; A is info), every
; question (up and down between its Yes and No, FIRE answers; C is No) and every "press any key". The bars appear
; from the pad's first touch (dev_pad): the keyboard's screens are as they were, the keys as they were. The hints
; name both. Part of install.asm, in bank 0.

ASK_Y           equ PROG_Y + 2              ; a question's two lines, in the progress's place under the log,
ASK_STEP        equ 12                      ; and the keys that answer it under them
ASK_KEYS_Y      equ PROG_Y + 28
ASK_KEY_X       equ PROG_X + 8
ASK_TEXT_X      equ PROG_X + 32
MENU_FOOT_X     equ (320 - 31 * 8) / 2      ; "1-4 or ^v FIRE choose  I A info", centred
MENU_INFO_X     equ MENU_FOOT_X + 27 * 8    ; its "info", the bar's fifth stop

; ---- the pad

; Joystick 1 in Mega Drive mode while INSTALL.NEX is up (NextREG $05, mode 101, as the launcher's pad_mode), so that a
; Mega Drive pad's A and START reach port $1F whatever the card's configuration set; pad_mode_back puts $05 back as it
; was before the Next restarts. In I/O mode (111: its pins another device's) it is left alone, and no pad read.
pad_mode:
        ld      bc,NR_SELECT
        ld      a,$05
        out     (c),a
        inc     b
        in      a,(c)
        ld      (nr05_was),a
        ld      e,a
        and     $c8                         ; joystick 1's mode: bits 7 and 6, and bit 3 above them
        cp      $c8
        jr      z,.io
        ld      a,e
        and     $37                         ; joystick 2's, 50/60 Hz and the scandoubler as they are
        or      $48                         ; 101
        out     (c),a
        ret
.io:
        ld      (pad_off),a
        ret

pad_mode_back:
        ld      bc,NR_SELECT
        ld      a,$05
        out     (c),a
        inc     b
        ld      a,(nr05_was)
        out     (c),a
        ret

; A: the joystick's buttons down now, from the Kempston port: bit 0 right, 1 left, 2 down, 3 up, 4 FIRE, 5 C, 6 A,
; 7 START. 0 for a port that reads as no joystick: both of two opposite directions ($FF too), or in I/O mode.
scan_pad:
        ld      a,(pad_off)
        or      a
        jr      nz,.none
        in      a,($1f)
        ld      e,a
        and     $03
        cp      $03
        jr      z,.none
        ld      a,e
        and     $0c
        cp      $0c
        ld      a,e
        ret     nz
.none:  xor     a
        ret

; The pad from now: what is down now is no press.
pad_arm:
        call    scan_pad
        ld      (pad_prev),a
        ret

; A: the buttons pressed since the last look (down now, up then), NZ if any (the pad then the one used last).
pad_press:
        call    scan_pad
        ld      hl,pad_prev
        ld      c,(hl)
        ld      (hl),a
        ld      b,a
        ld      a,c
        cpl
        and     b
        ret     z
        ld      hl,dev_pad
        ld      (hl),1
        ret

; ---- press any key

; Until a key or a button goes down: the keys all up first, and a button held from before needs letting go.
wait_key:
        call    pad_arm
.up:
        call    any_key
        jr      nz,.up
.down:
        call    any_key
        jr      nz,.key
        call    pad_press
        jr      z,.down
        ret
.key:
        xor     a
        ld      (dev_pad),a
        ret

; ---- the menu

; A: the menu's choice, 1 to 4 (the keys 1 to 4, or U, R, Q), 5 for I, the info page, or 6 for the library drive; or the pad's: FIRE on the
; bar (from UPDATE when nxc is on the card, else INSTALL), A the info page.
menu_key:
        ld      a,(have_loader)
        or      a
        jr      z,.at
        ld      a,1
.at:    ld      (menu_at),a
        call    pad_arm
        call    menu_bar_shown
.up:
        call    any_key
        jr      nz,.up
.down:
        ld      a,$f7                       ; 1 2 3 4 5
        in      a,($fe)
        cpl
        and     $1f
        jr      z,.letters
        ld      c,1
.bit:
        rrca
        jr      c,.digit
        inc     c
        jr      .bit
.digit: ld      a,c
        cp      5
        jr      nz,.got
        inc     c
.got:
        xor     a
        ld      (dev_pad),a
        ld      a,c
        ret
.letters:
        ld      a,$df                       ; I (the info page): Y U I O P, bit 2; U: bit 3
        in      a,($fe)
        bit     2,a
        ld      c,5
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
        ld      a,(dev_pad)                 ; the pad
        push    af
        call    pad_press
        pop     bc
        jp      z,.down
        ld      c,a
        ld      a,b                         ; its first touch: the bar shown, and only FIRE or A acts
        or      a
        jr      nz,.used
        push    bc
        call    menu_bar_shown
        pop     bc
        ld      a,c
        and     $70
        jp      z,.down
.used:
        bit     5,c                         ; C: cycle mounted library drives
        ld      a,6
        ret     nz
        bit     6,c                         ; A: the info page
        ld      a,5
        ret     nz
        bit     4,c                         ; FIRE: the bar's
        jr      z,.move
        ld      a,(menu_at)
        inc     a
        ret
.move:
        ld      a,(menu_at)
        ld      b,a
        bit     3,c                         ; up
        jr      z,.dn
        or      a
        jp      z,.down
        dec     a
        jr      .to
.dn:
        bit     2,c
        jp      z,.down
        cp      4
        jp      z,.down
        inc     a
.to:
        push    af
        ld      a,b
        call    menu_stop_off
        pop     af
        ld      (menu_at),a
        call    menu_stop_on
        jp      .down

; The bar on menu_at once the pad has been touched.
menu_bar_shown:
        ld      a,(dev_pad)
        or      a
        ret     z
        ld      a,(menu_at)
        jr      menu_stop_on

; A: a stop (0 to 3 the jobs, 4 the footer's info): drawn in the bar, or not.
menu_stop_off:
        ld      bc,C_BLACK << 8 | C_IVORY
        jr      menu_stop
menu_stop_on:
        ld      bc,C_LIME << 8 | C_BLACK
menu_stop:
        ld      (bar_col),bc
        cp      4
        jr      z,.info
        ld      e,a                         ; the job's words: OPT_Y + OPT_STEP x A
        add     a,a
        ld      l,a
        add     a,a
        add     a,a
        add     a,a
        add     a,l
        add     a,l
        add     a,l                         ; 22 x A
        add     a,OPT_Y
        ld      (bar_y),a
        ld      a,e
        add     a,a
        add     a,a
        add     a,2
        ld      e,a
        ld      d,0
        ld      hl,options
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        push    de
        ld      hl,OPT_TEXT_X - 4
        ld      bc,JOB_RIGHT - (OPT_TEXT_X - 4)
        call    bar_ground
        pop     hl
        ld      de,OPT_TEXT_X
        jr      bar_text
.info:
        ld      a,FOOT_Y
        ld      (bar_y),a
        ld      hl,MENU_INFO_X - 4
        ld      bc,4 * 8 + 8
        call    bar_ground
        ld      hl,t_info_word
        ld      de,MENU_INFO_X
; HL: a text, DE its column, at bar_y in bar_col's colours.
bar_text:
        ld      a,(bar_y)
        ld      bc,(bar_col)
        jp      draw_text_on

; HL: its left column, BC its width: the bar's ground, two rows over bar_y to one under its glyphs.
bar_ground:
        ld      (rx),hl
        ld      (rw),bc
        ld      a,(bar_y)
        sub     2
        ld      (ry),a
        ld      a,11
        ld      (rh),a
        ld      a,(bar_col + 1)
        ld      (rc),a
        jp      fill_rect

; The menu's footer: both the keyboard's keys and the pad's.
menu_foot:
        ld      hl,t_menu_keys
        ld      de,MENU_FOOT_X
        ld      a,FOOT_Y
        jp      draw_marked

; ---- a question

; HL: a question's choices (ask_copy, ask_remove, ask_patches). Carry for yes: Y, or the pad's FIRE on Yes; none for
; N, ENTER or the pad's C, or its FIRE on No. Its Yes and No under the log, the keys under them, the bar from the pad's
; first touch on the one its table names first; gone once it is answered.
ask:
        ld      (ask_tab),hl
        ld      de,4
        add     hl,de
        ld      a,(hl)
        ld      (ask_at),a
        call    pad_arm
        call    ask_draw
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
        jr      z,.no
        ld      a,(dev_pad)
        push    af
        call    pad_press
        pop     bc
        jr      z,.down
        ld      c,a
        ld      a,b                         ; its first touch: the bar shown, and only FIRE or C acts
        or      a
        jr      nz,.used
        push    bc
        ld      a,(ask_at)
        call    ask_line
        pop     bc
        ld      a,c
        and     $30
        jr      z,.down
.used:
        bit     5,c                         ; C: no
        jr      nz,.no
        bit     4,c                         ; FIRE: the bar's
        jr      z,.move
        ld      a,(ask_at)
        or      a
        jr      z,.yes
.no:
        call    ask_clear
        or      a
        ret
.yes:
        call    ask_clear
        scf
        ret
.move:
        ld      a,c                         ; up: Yes, down: No
        and     $0c
        jr      z,.down
        and     $04
        ld      a,(ask_at)
        ld      b,a
        ld      a,0
        jr      z,.to
        inc     a
.to:
        cp      b
        jr      z,.down
        ld      (ask_at),a
        ld      a,b
        call    ask_line
        ld      a,(ask_at)
        call    ask_line
        jr      .down

ask_clear:
        jp      prog_clear

ask_draw:
        call    prog_clear
        xor     a
        call    ask_line
        ld      a,1
        call    ask_line
        ld      hl,t_ask_keys
        ld      de,PROG_X
        ld      a,ASK_KEYS_Y
        jp      draw_marked

; A: 0 Yes, 1 No: its line, its key at the left, in the bar if it is ask_at and the pad has been touched.
ask_line:
        ld      c,a
        add     a,a                         ; ASK_Y + 12 x A
        add     a,a
        ld      b,a
        add     a,a
        add     a,b
        add     a,ASK_Y
        ld      (bar_y),a
        ld      a,(dev_pad)
        or      a
        ld      hl,C_BLACK << 8 | C_IVORY
        jr      z,.ground
        ld      a,(ask_at)
        cp      c
        jr      nz,.ground
        ld      hl,C_LIME << 8 | C_BLACK
.ground:
        ld      (bar_col),hl
        push    bc
        ld      hl,PROG_X
        ld      bc,PROG_W
        call    bar_ground
        pop     bc
        ld      a,c                         ; its key: Y or N, lime off the bar
        ld      hl,t_key_y
        or      a
        jr      z,.key
        ld      hl,t_key_n
.key:   push    bc
        ld      de,ASK_KEY_X
        ld      a,(bar_y)
        ld      bc,(bar_col)
        ld      a,c
        cp      C_BLACK
        jr      z,.dark
        ld      c,C_LIME
.dark:  ld      a,(bar_y)
        call    draw_text_on
        pop     bc
        ld      hl,(ask_tab)                ; its words
        ld      a,c
        add     a,a
        ld      e,a
        ld      d,0
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ex      de,hl
        ld      de,ASK_TEXT_X
        jp      bar_text

; The questions: Yes's words, No's words, and the line the pad's bar starts on (0 Yes: they add something; 1 No:
; they take something away).
ask_copy:       dw      t_yes_copy, t_no_copy
                db      0
ask_remove:     dw      t_yes_remove, t_no_remove
                db      1
ask_patches:    dw      t_yes_delete, t_no_keep
                db      1

; ---- text with marks

; HL: a text with marks (1 lime, 2 ivory, 3 dim, 4 a pad's button to the next mark: black on a lime cap, a row over
; its glyphs and a column before them, as they have a blank one after and under); DE its column; A its row. On black,
; from ivory.
draw_marked:
        ld      (gy),a
        ld      (gx),de
        ld      a,C_IVORY
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        call    txt
.char:
        ld      a,(hl)
        or      a
        ret     z
        inc     hl
        cp      5
        jr      nc,.glyph
        cp      4
        jr      z,.cap
        ld      c,C_LIME
        dec     a
        jr      z,.colour
        ld      c,C_IVORY
        dec     a
        jr      z,.colour
        ld      c,C_DIM
.colour:
        ld      a,c
        ld      (gfg),a
        xor     a
        ld      (gbg),a
        jr      .char
.cap:
        push    hl
        ld      bc,1                        ; its width: 8 a glyph to the next mark or the end, and its column
.w:
        ld      a,(hl)
        cp      5
        jr      c,.wide
        inc     hl
        ld      a,c
        add     a,8
        ld      c,a
        jr      nc,.w
        inc     b
        jr      .w
.wide:
        ld      (rw),bc
        ld      hl,(gx)
        dec     hl
        ld      (rx),hl
        ld      a,(gy)
        dec     a
        ld      (ry),a
        ld      a,9
        ld      (rh),a
        ld      a,C_LIME
        ld      (rc),a
        call    fill_rect
        ld      a,C_BLACK
        ld      (gfg),a
        ld      a,C_LIME
        ld      (gbg),a
        pop     hl
        jr      .char
.glyph:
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
