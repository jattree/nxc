; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part 1 of nxc.asm: the launcher, a 32K image for 0x8000-0xFFFF that the stub reads into banks 2 and 0. Bank 2
; (0x8000) holds the code that works with files and the picture's key, its variables, its buffers for NextZXOS, the
; IM2 vectors and the stack; bank 0 (0xC000) the screen's code, its art and texts. Nothing given to NextZXOS lies at
; 0xC000 or above, and its system variables are not touched. Other pages are mapped one at a time at 0x6000 (MMU3):
; Layer 2's, the games list's, and the picture's.

REST            equ 15                      ; frames the cursor rests before its picture is made (0.3 s)
PASS_REST       equ 100                     ; and before the pass over the folders goes on (2 s): NextZXOS keeps the
                                            ; interrupts off through much of a search, and a short press is lost then
RAPID           equ 25                      ; frames between two moves that make the second rapid
REPEAT_DELAY    equ 18
REPEAT_RATE     equ 3
SCAN_PROGRESS   equ 50                      ; frames of looking at folders before the progress is shown
HOLD_FRAMES     equ 25                      ; FIRE held this long in the list: the actions box (0.5 s)
HANDOFF_PAD     equ $50                     ; NextREG $7F as the launcher leaves: 'P', the pad chose the game,
HANDOFF_KEYS    equ $4C                     ; 'L', the keyboard did (the Browser's start leaves it $FF)

GF_READY        equ 1                       ; a game's flags
GF_NEW          equ 2
GF_UPDATED      equ 4
GF_FAV          equ 16                      ; a favourite (launch_det.asm)
GF_KEPT         equ 32                      ; its state is the cache's, from the list before this one (read_cache)

ACT_DOWN        equ 1                       ; key_get's answers
ACT_UP          equ 2
ACT_PGDN        equ 3
ACT_PGUP        equ 4
ACT_ALL         equ 5
ACT_PLAY        equ 6
ACT_INFO        equ 7
ACT_BACK        equ 8
ACT_LETTER      equ 9                       ; the letter in C
ACT_CHECK       equ 10
ACT_FAV         equ 11                      ; F: a favourite, or not
ACT_CREDITS     equ 12                      ; C: the credits
ACT_MENU        equ 13                      ; the pad's START, or FIRE held: the actions box (launch_box.asm)

STACK_TOP       equ $c000

; =============================================================================================== bank 2

launcher:
        jp      launch_main                 ; 0x8000, A: the job

launch_main:
        ld      sp,STACK_TOP
        ld      (job),a
        ld      a,$ff                       ; what is at 0x6000 is not known
        ld      (mmu3),a
        call    int_init
        call    pad_mode
        call    l2_take
        ld      hl,msg_ram
        jp      c,launch_fail
        call    page_take                   ; the picture's page, and scratch
        ld      hl,msg_ram
        jp      c,launch_fail
        ld      (pic_page),a
        call    ui_init
        call    library_launch
        jp      c,launch_fail
        call    upd_at_open                 ; a cut update finished first
        ld      a,(job)                     ; the list: the Fogjaw ident first, while it reads
        or      a
        call    z,ident_start
        call    read_date
        ld      a,(job)
        cp      JOB_INFO
        jr      nz,.check
        call    credits_show
        jp      launch_back
.check: cp      JOB_CHECK
        jr      nz,.update
        call    check_page
        jp      launch_back
.update:
        cp      JOB_UPDATE
        jr      nz,.games
        call    update_page
        jp      launch_back
.games: call    load_games
        jp      c,launch_fail
        call    read_news
        call    folders_key                 ; the cache's key: one pass over c:/nxc
        call    read_cache
        jr      nc,.cached
        call    scan_all                    ; none, or not this card's: every folder it says nothing of, then the
        call    write_cache                 ; cache
        ld      a,(cache_kept)
        or      a
        jr      z,.shown
.cached:
        ld      a,1                         ; from the cache: every folder again, while the cursor rests
        ld      (bg_on),a
        ld      hl,0
        ld      (bg_next),hl
.shown: call    ident_wait                  ; (a cached open: the ident to its end, or a key)
        ld      a,(job)                     ; the counts in the panel first (not on the way back)
        cp      JOB_BACK
        ld      a,(opts)
        jr      nz,.intro
        xor     a
.intro: and     OPT_INTRO
        ld      (intro_on),a
        call    count_ready
        xor     a
        ld      (all_mode),a
        ld      hl,DET_OPEN                 ; favourites, recently played and the view, as they were left
        call    det_call
        call    view_make
        call    view_first
        ld      a,(job)                     ; back from the loader's menu: on the game chosen then
        cp      JOB_BACK
        call    z,view_last
        jp      browse

; ---- the end: back to the stub, which puts BASIC back

; ENTER on a game that is ready: the hand-off file, then %G 1.
launch_play:
        call    write_handoff
        ld      hl,msg_handoff
        jr      c,launch_fail
        ld      a,(dev_pad)                 ; the loader told NXC Games chose the game, and by the pad or not:
        or      a                           ; NextREG $7F, user register 0 (the loader reads it once, then puts $FF
        ld      e,HANDOFF_KEYS              ; back): its menu as the pad left it, and left with no report, back here
        jr      z,.say
        ld      e,HANDOFF_PAD
.say:   ld      a,$7f
        call    nr_write
        ld      a,RESULT_PLAY
        jr      launch_leave
launch_fail:                                ; HL: a message of the stub's
        ld      (stub_msg),hl
launch_back:
        xor     a
launch_leave:
        ld      (stub_result),a
        call    task_stop                   ; a check behind the list ended first
        call    wait_release                ; BASIC must not see BREAK, nor the ENTER that chose
        ld      a,(cache_dirty)             ; what the pass found so far, kept
        or      a
        call    nz,write_cache
        ld      hl,show_fh                  ; SHOW.IDX
        call    close_at
        di
        call    pic_close
        ld      a,$69                       ; nothing shown while its pages go (the stub puts the display back)
        ld      e,0
        call    nr_write
        ld      a,(saved_mmu)               ; BASIC's page at 0x6000 before they go
        call    map3
        call    free_mine
        jp      stub_back

; ---- interrupts: the Next's IM2 mode, the frame counts time

int_init:
        di
        ld      a,high im2_table
        ld      i,a
        ld      hl,int_regs
.reg:   ld      a,(hl)
        inc     hl
        cp      $ff
        jr      z,.on
        ld      e,(hl)
        inc     hl
        push    hl
        call    nr_write
        pop     hl
        jr      .reg
.on:    im      2
        ei
        ret
int_regs:
        db      $c0,%00000001               ; hardware IM2, vectors from 0
        db      $c4,%00000001               ; the ULA's frame interrupt
        db      $c5,0                       ; no CTC interrupts
        db      $c6,0                       ; no UART interrupts
        db      $ff

; Each frame: the count, and while the list is up a key that went down since the frame before latched (key_latch,
; latch_caps), so that a press short enough to start and end inside a long read or decode is still taken once. The
; joystick's buttons each by itself: one that went down is latched, so one held all along (a stuck button) is never
; a press, and does not come again when another is let go. In the list (hold_on) FIRE is timed instead: let go
; within HOLD_FRAMES it is a press (K_FIRE), held that long K_HOLD, and nothing as it is let go then. Which was used
; last, the keyboard or the pad, is kept (dev_pad) for the hints that name keys.
frame_isr:
        push    af
        push    hl
        ld      hl,(frames)
        inc     hl
        ld      (frames),hl
        ld      a,(latch_on)
        or      a
        jp      z,.out
        push    bc
        push    de
        call    scan_board
        ld      hl,isr_prev
        cp      (hl)
        ld      (hl),a
        jr      z,.pad
        or      a
        jr      z,.pad
        ld      (key_latch),a
        ld      a,(caps)
        ld      (latch_caps),a
        xor     a                           ; the keyboard used last
        call    dev_set
.pad:   call    scan_pad
        ld      hl,pad_prev
        ld      c,(hl)
        ld      (hl),a
        ld      b,a                         ; B: the buttons down now
        ld      a,c                         ; the buttons down now and not the frame before
        cpl
        and     b
        jr      z,.fire
        ld      e,a
        ld      a,1                         ; the pad used last
        call    dev_set
        ld      a,(hold_on)                 ; in the list FIRE is timed from now
        or      a
        jr      z,.code
        bit     4,e
        jr      z,.code
        res     4,e
        ld      hl,(frames)
        ld      (fire_t),hl
        ld      a,1
        ld      (fire_st),a
.code:  ld      a,e
        call    pad_code
        call    nz,isr_take
.fire:  ld      a,(fire_st)                 ; 1: FIRE timed, 2: its hold taken
        or      a
        jr      z,.kept
        bit     4,b
        jr      z,.up
        dec     a
        jr      nz,.kept
        ld      hl,(frames)
        ld      de,(fire_t)
        or      a
        sbc     hl,de
        ld      de,HOLD_FRAMES
        sbc     hl,de
        jr      c,.kept
        ld      a,2
        ld      (fire_st),a
        ld      a,K_HOLD
        call    isr_take
        jr      .kept
.up:    ld      c,a                         ; let go: a press unless its hold was taken
        xor     a
        ld      (fire_st),a
        dec     c
        ld      a,K_FIRE
        call    z,isr_take
.kept:  pop     de
        pop     bc
.out:   pop     hl
        pop     af
nop_isr:
        ei
        reti
isr_take:
        ld      (key_latch),a
        xor     a
        ld      (latch_caps),a
        ret

; A: 1 the pad, 0 the keyboard: the one used last. dev_new when it changes. Keeps BC, DE.
dev_set:
        ld      hl,dev_pad
        cp      (hl)
        ret     z
        ld      (hl),a
        ld      a,1
        ld      (dev_new),a
        ret

; ---- the list's loop

browse:
        call    draw_all
        call    glow_tick                   ; set the initial badge colours after the list has been drawn
        call    upd_list_shown              ; the update's banner, and its check behind the list
        call    scan_keys                   ; a key down already (the ENTER that chose the menu's item) waits to
        ld      (held),a                    ; be let go, and is no new press
        call    latch_list
.key:   call    key_get
        push    af                          ; a key ends the counts
        push    bc
        ld      a,(intro_on)
        or      a
        call    nz,intro_stop
        pop     bc
        pop     af
        cp      ACT_MENU
        jr      nz,.act
        call    box_run                     ; the actions box: what it chose, or 0 (closed)
        or      a
        jp      z,browse
.act:   cp      ACT_CHECK
        jp      z,.update
        cp      ACT_FAV
        jr      z,.fav
        cp      ACT_CREDITS
        jr      z,.credits
        dec     a
        jr      z,.down
        dec     a
        jr      z,.up
        dec     a
        jr      z,.pgdn
        dec     a
        jr      z,.pgup
        dec     a
        jr      z,.all
        dec     a
        jr      z,.play
        dec     a
        jr      z,.info
        dec     a
        jp      z,launch_back
        ld      a,c                         ; a letter
        call    view_letter
        jr      .moved
.down:  ld      hl,1
        jr      .by
.up:    ld      hl,-1
        jr      .by
.pgdn:  ld      hl,ROWS
        jr      .by
.pgup:  ld      hl,-ROWS
.by:    call    cursor_by
.moved: call    note_move
        call    show_cursor
        jr      .key
.all:   call    view_next                   ; the next view, the same game where it can be
        jp      .key
.fav:   call    fav_key
        jp      .key
.credits:
        call    pic_close
        call    credits_show
        jp      browse
.play:  call    view_empty
        jp      z,.key
        call    cur_game
        call    game_flags
        and     GF_READY
        jp      z,.key
        call    pic_close                   ; its folder looked at once more: a file gone since is caught
        call    cur_game
        call    recheck
        ld      a,(scan_ready)
        or      a
        jp      z,.key
        call    cur_game                    ; first in recently played
        ex      de,hl
        ld      hl,DET_PLAYED
        call    det_call
        jp      launch_play
.info:  call    pic_close
        call    card_show
        jp      browse
.update:
        ld      a,(upd_updated)             ; (once a run: the launcher may be another now)
        or      a
        jp      nz,.key
        call    task_stop
        call    io_safe
        call    library_guard
        jr      nc,.library_ok
        xor     a
        ld      (cache_dirty),a
        jp      launch_fail
.library_ok:
        call    update_page
        ld      a,(upd_updated)             ; updated: back to the menu, for NXC Games to be opened again
        or      a
        jp      nz,launch_back
        jp      browse

; ---- keys

; Waits for a key, making the picture meanwhile. A: an ACT_ answer (C the letter for ACT_LETTER). The moves repeat
; while their key is held.
key_get:
.again: ld      a,(dev_new)                 ; the other of keyboard and pad used: the hints drawn for it
        or      a
        call    nz,hints_new
        di                                  ; a press the frame latched, taken
        ld      a,(latch_caps)
        ld      b,a
        ld      hl,key_latch
        ld      a,(hl)
        ld      (hl),0
        ei
        or      a
        jr      nz,.press
        call    scan_keys                   ; else a key held: repeated if a move; none: the rest
        or      a
        jr      nz,.down
        ld      (held),a
        call    idle
        jr      .again
.down:  ld      hl,held
        cp      (hl)
        jr      z,.holding
        ld      (hl),a                      ; another, not a press (one the frame latches is taken next time
        ld      hl,(frames)                 ; round; a button held while another is let go never is): held,
        ld      de,REPEAT_DELAY             ; its repeats after the usual wait
        add     hl,de
        ld      (repeat_at),hl
.rest:  call    idle
        jr      .again
.press: ld      (held),a
        ld      a,b                         ; CAPS SHIFT as it was then
        ld      (caps),a
        ld      hl,(frames)
        ld      de,REPEAT_DELAY
        add     hl,de
        ld      (repeat_at),hl
        ld      a,(held)
        jr      .act
.holding:
        call    is_move
        jr      nz,.rest                    ; held, not a move: the picture goes on meanwhile
        ld      hl,(frames)
        ld      de,(repeat_at)
        or      a
        sbc     hl,de
        jp      m,.glide                    ; (the bar glides on while the move's key is down)
        ld      hl,(frames)
        ld      de,REPEAT_RATE
        add     hl,de
        ld      (repeat_at),hl
        ld      a,(held)
.act:   call    key_action
        or      a
        jr      z,.again
        ret
.glide: call    glide_tick
        call    glint_tick
        jp      .again

; NZ unless the key A is a move: 5 6 7 8 or the joystick's directions. A is lost.
is_move:
        or      a
        jr      z,.no
        cp      K_RIGHT + 1
        jr      c,.yes
        cp      '5'
        jr      c,.no
        cp      '9'
        jr      c,.yes
.no:    or      $ff
        ret
.yes:   cp      a
        ret

; The frame's latch from now on: what is down now is no press, and none is waiting. FIRE a press as it goes down;
; latch_list: as it is let go, or K_HOLD held (the list).
latch_list:
        ld      a,1
        jr      latch_mode
latch_start:
        xor     a
latch_mode:
        ld      c,a
        call    scan_board
        ld      b,a
        call    scan_pad
        di
        ld      (pad_prev),a
        ld      a,b
        ld      (isr_prev),a
        ld      a,c
        ld      (hold_on),a
        xor     a
        ld      (key_latch),a
        ld      (fire_st),a
        inc     a
        ld      (latch_on),a
        ei
        ret

; Z if FIRE or C went down on the pad since the page began: the update in the foreground stops, as for BREAK.
stop_pad:
        ld      a,(key_latch)
        cp      K_FIRE
        ret     z
        cp      K_C
        ret

; Waits for a key or a button that goes down from now; one held already, or held all along, is not one.
key_wait:
        call    latch_start
.wait:  ld      a,(key_latch)
        or      a
        jr      z,.wait
        ret

; The key A as an action, or 0. Letters jump, but for I without CAPS SHIFT, which is info, and U,
; the check for updates.
key_action:
        ld      c,a
        or      a
        ret     z
        cp      K_HOLD + 1                  ; the joystick's, by table
        jr      nc,.key
        ld      hl,pad_acts - 1
        ld      e,a
        ld      d,0
        add     hl,de
        ld      a,(hl)
        ret
.key:   cp      '6'
        ld      a,ACT_DOWN
        ret     z
        ld      a,c
        cp      '7'
        ld      a,ACT_UP
        ret     z
        ld      a,c
        cp      '8'
        ld      a,ACT_PGDN
        ret     z
        ld      a,c
        cp      '5'
        ld      a,ACT_PGUP
        ret     z
        ld      a,c
        cp      '0'
        ld      a,ACT_ALL
        ret     z
        ld      a,c
        cp      13
        ld      a,ACT_PLAY
        ret     z
        ld      a,c
        cp      ' '
        ld      a,ACT_BACK
        ret     z
        ld      hl,cmd_keys                 ; I, U, F, C without CAPS SHIFT (with it, they jump)
.cmd:   ld      a,(hl)
        or      a
        jr      z,.ch
        inc     hl
        cp      c
        ld      a,(hl)
        inc     hl
        jr      nz,.cmd
        ld      b,a
        ld      a,(caps)
        or      a
        ld      a,b
        ret     z
.ch:    ld      a,c
.letter:
        cp      'A'
        jr      c,.none
        cp      'Z' + 1
        jr      nc,.none
        ld      a,ACT_LETTER
        ret
.none:  xor     a
        ret

cmd_keys:       db      'I', ACT_INFO, 'U', ACT_CHECK, 'F', ACT_FAV, 'C', ACT_CREDITS, 0

; The joystick's actions, K_UP to K_HOLD: fire plays, as ENTER; left and right page, as 5 and 8; a Mega Drive pad's
; C goes back, as BREAK, its A is I, the detail card, and its START, or FIRE held in the list, opens the actions box.
pad_acts:
        db      ACT_UP, ACT_DOWN, ACT_PGUP, ACT_PGDN, ACT_PLAY, ACT_BACK, ACT_INFO, ACT_MENU, ACT_MENU

; A: the key held now (0: none): a letter in capitals, a digit, 13 ENTER, ' ' SPACE (BREAK too), or else the
; joystick's (pad_code); caps: CAPS SHIFT is held.
K_UP            equ 1
K_DOWN          equ 2
K_LEFT          equ 3
K_RIGHT         equ 4
K_FIRE          equ 5
K_C             equ 6                       ; C on a Mega Drive pad
K_A             equ 7                       ; A
K_START         equ 8                       ; START
K_HOLD          equ 9                       ; FIRE held in the list (frame_isr)
scan_keys:
        call    scan_board
        or      a
        ret     nz
        call    scan_pad
        jr      pad_code

; Joystick 1 in Mega Drive mode while the launcher is up (NextREG $05, mode 101), so that a Mega Drive pad's A and
; START reach port $1F with its directions, FIRE and C, whatever the card's configuration set (Kempston masks the
; port to bits 0 to 5; Sinclair and cursor modes give keys, not the port); the stub puts $05 back as it was, so a game
; and NextZXOS get the owner's mode. In I/O mode (111: its pins another device's) it is left alone, and no pad read.
pad_mode:
        ld      a,$05
        call    nr_read
        ld      e,a
        and     $c8                         ; joystick 1's mode: bits 7 and 6, and bit 3 above them
        cp      $c8
        jr      z,.io
        ld      a,e
        and     $37                         ; joystick 2's, 50/60 Hz and the scandoubler as they are
        or      $48                         ; 101
        ld      e,a
        ld      a,$05
        jp      nr_write
.io:    ld      (pad_off),a
        ret

; A: the joystick's buttons down now, from the Kempston port: bit 0 right, 1 left, 2 down, 3 up, 4 fire, 5 to 7 the
; others of a Mega Drive pad. 0 for a port that reads as no joystick: both of two opposite directions ($FF too), or
; when joystick 1 is in I/O mode (pad_off).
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

; A: buttons. A: the code of the first of them by up, down, left, right, fire, C, A, START (K_UP to K_START), NZ;
; or 0, Z.
pad_code:
        ld      e,a
        ld      hl,pad_bits
.try:   ld      a,(hl)
        or      a
        ret     z
        inc     hl
        and     e
        ld      a,(hl)
        inc     hl
        jr      z,.try
        ret
pad_bits:
        db      8,K_UP, 4,K_DOWN, 2,K_LEFT, 1,K_RIGHT, $10,K_FIRE, $20,K_C, $40,K_A, $80,K_START, 0

; A: the key down on the keyboard now (0: none), as scan_keys. The first found, rows in turn.
scan_board:
        ld      a,$fe                       ; CAPS SHIFT
        in      a,($fe)
        cpl
        and     1
        ld      (caps),a
        ld      hl,key_map
        ld      d,$fe                       ; the row's port, high byte
.row:   ld      a,d
        in      a,($fe)
        cpl
        and     $1f
        ld      e,a
        ld      b,5
.bit:   srl     e
        jr      nc,.next
        ld      a,(hl)
        or      a                           ; a shift: not a key alone
        jr      nz,.got
.next:  inc     hl
        djnz    .bit
        rlc     d
        jr      c,.row                      ; (until the 0 comes round from the top)
        xor     a
.got:   ret
key_map:
        db      0, "ZXCV", "ASDFG", "QWERT", "12345", "09876", "POIUY", 13, "LKJH", " ", 0, "MNB"

; A move: rapid if it came within RAPID frames of the one before (its picture then comes at once).
note_move:
        ld      hl,$ffff                    ; a clip that failed may be tried again
        ld      (show_bad),hl
        ld      hl,(frames)
        ld      de,(last_move)
        ld      (last_move),hl
        or      a
        sbc     hl,de
        ld      de,RAPID
        sbc     hl,de
        ld      a,0
        jr      nc,.slow
        inc     a
.slow:  ld      (rapid),a
        ret

; While no key is down, one thing moving at a time: the counts when the launcher opens; else the cursor's picture,
; a piece at a time once the cursor has rested, then the pass over the folders; NEW and UPDATED glow but while a
; picture is revealed.
; The update's check behind the list a turn after the launcher's own; while an answer comes in, its alone.
idle:
        call    glide_tick                  ; the bar's glide and the rule's glint, a step a frame (launch_touch.asm)
        call    glint_tick
        ld      a,(upd_rx)
        or      a
        jr      nz,.task
        ld      a,(box_on)                  ; (the actions box over the picture: none made meanwhile)
        or      a
        call    z,idle_own
.task:  ld      a,(task_on)
        or      a
        jp      nz,upd_bg_tick
        ld      a,(upd_bg_want)
        or      a
        ret     z
        jp      upd_bg_begin

idle_own:
        ld      a,(intro_on)
        or      a
        jp      nz,intro_step
        ld      a,(pic_state)
        cp      PS_REVEAL
        call    c,glow_tick
        ld      a,(pic_state)               ; a clip at its loop: the pass over the folders a turn
        cp      PS_SHOW
        jr      nz,.rest
        ld      a,(show_bgturn)
        or      a
        jr      z,.rest
        dec     a
        ld      (show_bgturn),a
        ld      a,(bg_on)
        or      a
        jp      nz,bg_step
.rest:  ld      hl,(frames)
        ld      de,(moved_at)
        or      a
        sbc     hl,de
        ld      de,REST
        sbc     hl,de
        ret     c
        ld      a,(pic_state)               ; the cursor's picture first, then the pass over the folders
        or      a
        jp      nz,pic_step
        ld      a,(bg_on)
        or      a
        ret     z
        ld      de,PASS_REST - REST         ; (HL: the rest over REST)
        sbc     hl,de
        ret     c
        jp      bg_step

        include "launch_fs.asm"
        include "launch_games.asm"
        include "launch_cache.asm"
        include "launch_show.asm"
        include "launch_key.asm"

        include "launch_upd.asm"
        include "launch_touch.asm"
        include "launch_box.asm"

TASK_STACK:     ds      TASK_STACK_SIZE     ; the update's task's stack
TASK_STACK_TOP  equ     $

        define LIB_BUF NAMEBUF
        include "library_drive.asm"
code2_end:

; ---- bank 2's data: variables, buffers NextZXOS is given, IM2 vectors, the stack

        include "launch_vars.asm"
b2_end:
        ASSERT  b2_end <= STACK_TOP - 256, "bank 2's data runs into the stack"
        ds      $c000 - $, 0

; =============================================================================================== bank 0

        include "launch_ui.asm"
        include "launch_view.asm"
        include "launch_touch0.asm"
        include "launch_pic.asm"
        include "launch_card.asm"
        include "launch_text.asm"
        include "launcher_art.asm"
        include "launch_upd_ui.asm"
        include "launch_upd0.asm"
        include "launch_txt.asm"
        include "launch_list0.asm"
        include "launch_box0.asm"
        include "pad_art.asm"

        include "launch_library.asm"
code0_end:
        ASSERT  code0_end > $c000 && code0_end <= PART_TAG_AT, "bank 0 is full"     ; (past its end: from 0 again)
        ds      PART_TAG_AT - $, 0
        db      "NXL1"
