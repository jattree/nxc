; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part of nxc.asm's launcher, in bank 0: the update as the player sees it (spec/UPDATE-PROTOCOL.md, "What the player
; sees"). The work is the parts' (spec/UPDATE-PARTS.md), run as the task.

; At each open, before anything else ("Recovery: what the launcher does as it opens"): with a plan left by a cut,
; "Finishing the update" while APPLY finishes it; with only the launcher replaced last time, or a plan never
; committed, APPLY clears them, saying nothing. Nothing there: nothing done, no part read. If the card does not take a
; step, or the plan is not one, or APPLY cannot be read in, that is said, with INSTALL.NEX's UPDATE as the way out (it
; drops the plan), and the list opens: every file is whole, the old or the new, and the next open tries again. (On
; 2026-12-07 and 08 the launcher did not open.) No other update is begun in this run: it would write over the plan.
upd_at_open:
        ld      hl,s_upd_plan
        call    file_there
        jp      c,.unread
        ld      a,1
        jr      z,.run
        ld      hl,s_upd_nxc_old
        call    file_there
        jp      c,.unread
        jr      z,.quiet
        ld      hl,s_upd_done
        call    file_there
        jp      c,.unread
        jr      z,.quiet
        ld      hl,s_upd_plan_new
        call    file_there
        jp      c,.unread
        ret     nz
.quiet: xor     a
.run:   ld      (upd_say),a
        ld      a,UJ_RECOVER
        call    task_start
        jr      c,.not_begun                ; (no page, or APPLY not whole)
        ld      a,(upd_say)
        or      a
        jr      z,.go
        ld      hl,t_upd_finishing
        ld      de,(320 - 20 * 8) / 2
        ld      a,CHECK_Y
        ld      bc,L_IVORY
        call    draw_text_at
.go:    call    task_resume
        jr      nc,.go
        ld      a,(upd_result)
        cp      E_CARD
        jp      z,.error
        or      a
        jr      nz,.not_begun
        ld      a,(upd_say)
        or      a
        ret     z
        ld      a,CHECK_Y                   ; its words gone
        ld      de,8 << 8 | L_BLACK
        jp      rect_wide

.not_begun:                                 ; A: why not (E_*). Only a clean-up: the list as ever
        ld      (upd_result),a
        ld      a,(upd_say)
        or      a
        ret     z
        call    .head
        call    upd_line
        jr      .named
.unread:                                    ; A: why a file could not be looked for
        ld      l,a
        ld      h,0
        ld      (upd_num),hl
        xor     a
        ld      (upd_name),a
.error: call    .head
        ld      hl,t_upd_error              ; "Card error N: NAME"
        ld      de,UBUF
        call    copy_text
        ld      hl,(upd_num)
        call    dec_text
        ld      a,(upd_name)
        or      a
        jr      z,.named
        ld      hl,t_colon
        call    copy_text
        ld      hl,upd_name
        call    copy_text
.named: xor     a
        ld      (UBUF + 38),a               ; (a line's worth)
        ld      hl,UBUF
        ld      a,CHECK_Y + 12
        call    .line
        ld      hl,t_upd_way
        ld      a,CHECK_Y + 24
        call    .line
        call    latch_start                 ; eight seconds, or a key
        ld      hl,(frames)
        ld      (up_t),hl
.wait:  ld      a,(key_latch)
        or      a
        jr      nz,.go_on
        ld      hl,(frames)
        ld      de,(up_t)
        or      a
        sbc     hl,de
        ld      de,400
        sbc     hl,de
        jr      c,.wait
.go_on: call    .clear
        ld      a,(job)
        cp      JOB_CHECK
        jr      z,.no
        cp      JOB_UPDATE
        jr      z,.no
        ld      a,1
        ld      (upd_updated),a
        ld      (upd_bg_done),a
        jp      wait_release
.no:    ld      hl,msg_update_card
        jp      launch_fail
.head:  call    .clear
        ld      hl,t_upd_not
        ld      a,CHECK_Y
.line:  ld      de,CHECK_X
        ld      bc,L_RED
        jp      draw_text_at
.clear: ld      a,CHECK_Y
        ld      de,(8 + 24) << 8 | L_BLACK
        jp      rect_wide

; HL: a name in full. Z if there is a file of that name (it is opened, then closed).
file_there:
        call    open_read
        jr      c,.no
        ld      (upd_fh),a
        ld      hl,upd_fh
        call    close_at
        ret     c
        xor     a
        ret
.no:    cp      17
        jr      z,.absent
        cp      5
        scf
        ret     nz
.absent:or      1
        ret

s_upd_plan:     db      "c:/nxcupd/PLAN.TXT", 0
s_upd_plan_new: db      "c:/nxcupd/PLAN.NEW", 0
s_upd_done:     db      "c:/nxcupd/DONE.TXT", 0
s_upd_nxc_old:  db      "c:/dot/NXC.OLD", 0
upd_say:        db      0
upd_fh:         db      0

; A: a job (UJ_CHECK, UJ_UPDATE), run in the foreground to its end: upd_result how it went.
upd_run:
        call    task_start
        jr      nc,.go
        ld      (upd_result),a              ; (no page, or a part not whole)
        ret
.go:    call    task_resume
        jr      nc,.go
        ret

; upd_result as its line (spec/UPDATE-PROTOCOL.md, "Errors and time limits"), in UBUF. A: its colour.
upd_line:
        ld      de,UBUF
        ld      a,(upd_result)
        cp      E_READY
        jr      z,.ready
        cp      E_STATUS
        jr      z,.status
        cp      E_FULL
        jr      z,.full
        cp      E_WRONG_COPY
        jr      z,.copy
        cp      E_UPDATED
        jr      z,.updated
        cp      E_STOPPED                   ; (the pad's: Stopped: Update in actions goes on)
        jr      nz,.nth
        ld      hl,dev_pad
        bit     0,(hl)
        ld      hl,t_stopped_pad
        jr      nz,.put
.nth:   ld      b,a                         ; the A'th line of t_upd_lines (part 11's)
        ld      hl,t_upd_lines
        or      a
        call    nz,txt_nth
.put:   call    copy_text
        ld      a,(upd_result)
        cp      E_UP_TO_DATE
        ld      a,L_LIME
        ret     z
        ld      a,(upd_result)
        cp      E_NO_UPDATE
        ld      a,L_LIME
        ret     z
        ld      a,L_RED
        ret
.status:
        ld      hl,t_says                   ; updates.fogjaw.com says N
        call    copy_text
        ld      hl,(upd_status)
        call    dec_text
        ld      a,L_RED
        ret
.full:  ld      hl,t_full                   ; The card is nearly full: N K more needed
        call    copy_text
        ld      hl,(upd_num)
        call    dec_text
        ld      hl,t_k_more
        call    copy_text
        ld      a,L_RED
        ret
.copy:  ld      hl,t_wrong_copy             ; The site sent a wrong copy of NAME
        call    copy_text
        ld      hl,upd_name
        ld      b,24
.c:     ld      a,(hl)
        ld      (de),a
        or      a
        jr      z,.cut
        inc     hl
        inc     de
        djnz    .c
        xor     a
        ld      (de),a
.cut:   ld      a,L_RED
        ret
.ready: call    upd_banner
        ld      a,L_LIME
        ret
.updated:                                   ; Updated to DATE SHORT: N new, N updated, N removed. Open NXC Games again
        ld      hl,t_updated_to
        call    copy_text
        ld      hl,upd_u1 + 42
        ld      bc,18
        ldir
        ld      a,':'
        ld      (de),a
        inc     de
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,(upd_counts)
        call    dec_text
        ld      hl,t_upd_new
        call    copy_text
        ld      hl,(upd_counts + 2)
        call    dec_text
        ld      hl,t_upd_updated
        call    copy_text
        ld      hl,(upd_counts + 4)
        call    dec_text
        ld      hl,t_upd_removed
        call    copy_text
        ld      a,L_LIME
        ret

; The banner, from upd_ready, to DE: "Update ready: 3 games, launcher. Press U", or "Update ready. Press U".
upd_banner:
        ld      hl,t_u_ready
        call    copy_text
        ld      a,1
        ld      (ub_first),a
        ld      hl,(upd_ready + UR_GAMES)
        ld      a,h
        or      l
        jr      z,.launcher
        call    .sep
        push    hl
        call    dec_text
        pop     hl
        dec     hl
        ld      a,h
        or      l
        ld      hl,t_u_game
        jr      z,.one
        ld      hl,t_u_games
.one:   call    copy_text
.launcher:
        ld      a,(upd_ready + UR_LAUNCHER)
        or      a
        ld      hl,t_launcher_w
        call    nz,.word
        ld      a,(upd_ready + UR_LOADER)
        or      a
        ld      hl,t_loader_w
        call    nz,.word
        ld      hl,(upd_ready + UR_CLIPS)
        ld      a,h
        or      l
        ld      hl,t_clips_w
        call    nz,.word
        ld      hl,t_press_u            ; ". Press U", or the pad's ". Actions: Update"
        ld      a,(dev_pad)
        or      a
        jp      z,copy_text
        ld      hl,t_pad_u
        jp      copy_text
.word:  call    .sep
        jp      copy_text
.sep:   ld      a,(ub_first)                ; ": " before the first, ", " between
        or      a
        push    hl
        ld      hl,t_comma
        jr      z,.s
        ld      hl,t_colon
.s:     call    copy_text
        pop     hl
        xor     a
        ld      (ub_first),a
        ret

UR_GAMES        equ 19                      ; upd_ready, as CHECK fills it: the release and its 0,
UR_LAUNCHER     equ 21                      ; then the games, launcher, loader, clips, bytes
UR_LOADER       equ 22
UR_CLIPS        equ 23
UR_BYTES        equ 25
ub_first:       db      0


; UBUF drawn at CHECK_X, row A, colour C; a line longer than the screen has room for broken at spaces, the rest on
; the rows below.
UPD_COLS        equ (320 - CHECK_X) / 8 - 1
upd_draw:
        ld      (ud_y),a
        ld      a,c
        ld      (ud_c),a
        ld      hl,UBUF
.line:  ld      (ud_at),hl
        call    str_len
        ld      a,c
        cp      UPD_COLS + 1
        jr      c,.last
        ld      de,UPD_COLS                 ; the last space that fits
        add     hl,de
.back:  ld      a,(hl)
        cp      ' '
        jr      z,.cut
        dec     hl
        push    hl
        ld      de,(ud_at)
        or      a
        sbc     hl,de
        pop     hl
        jr      nz,.back
        jr      .last                       ; (no space: as it is)
.cut:   ld      (hl),0
        inc     hl
        push    hl
        call    .draw
        pop     hl
        ld      a,(ud_y)
        add     a,12
        ld      (ud_y),a
        jr      .line
.last:
.draw:  ld      hl,(ud_at)
        ld      de,CHECK_X
        ld      a,(ud_c)
        ld      c,a
        ld      b,L_BLACK
        ld      a,(ud_y)
        jp      draw_text_at
ud_at:          dw      0
UBUF:           ds      128
ud_y:           db      0
ud_c:           db      0

; ---- the check behind the list, and its banner

; The list just drawn: the banner over the footer if an update is ready; the first time, the check behind it begun
; (CHECK decides whether it is due).
upd_list_shown:
        ld      a,(upd_banner_on)
        or      a
        call    nz,upd_draw_banner
        ld      a,(job)
        or      a                           ; JOB_LAUNCH only
        ret     nz
        ld      a,(upd_bg_done)             ; begun once the list has rested a second (upd_bg_begin)
        or      a
        ret     nz
        inc     a
        ld      (upd_bg_done),a
        ld      (upd_bg_want),a
        ret

; From idle, while the check behind the list is wanted and not begun: begun once the cursor has rested a second, so
; the list, its first picture and the keys come first.
upd_bg_begin:
        ld      hl,(frames)
        ld      de,(moved_at)
        or      a
        sbc     hl,de
        ld      de,50
        sbc     hl,de
        ret     c
        xor     a
        ld      (upd_bg_want),a
        ld      a,UJ_CHECK_BG
        jp      task_start                  ; (no page, or a part not whole: no check, nothing said)

; From idle: the check a turn. NZ while an answer is coming in (the launcher then does nothing else); at its end the
; banner if an update is ready, nothing said on a failure.
upd_bg_tick:
        call    task_resume
        jr      c,.ended
        ld      a,(upd_rx)
        or      a
        ret
.ended: call    upd_banner_set
        ld      a,(upd_banner_on)
        or      a
        call    nz,upd_draw_banner
        xor     a
        ret

; upd_banner_on from upd_result: 1 for E_READY, 2 for E_NEEDS (its line in the banner's place), 0 for up to date.
upd_banner_set:
        ld      a,(upd_result)
        cp      E_READY
        ld      b,1
        jr      z,.set
        cp      E_UP_TO_DATE
        ld      b,0
        jr      z,.set
        cp      E_NEEDS
        ld      b,2
        ret     nz
.set:   ld      a,b
        ld      (upd_banner_on),a
        ret

; The banner in the footer's place, lime: its first line where the keys were, the rest under it.
BANNER_COLS     equ 37
upd_draw_banner:
        ld      a,(box_on)                  ; (the actions box's keys there: drawn when it closes)
        or      a
        ret     nz
        ld      de,SBUF
        ld      a,(upd_banner_on)
        cp      2
        jr      nz,.ready
        ld      hl,t_needs_line
        call    copy_text
        jr      .drawn
.ready: call    upd_banner
.drawn:
        call    foot_clear
        ld      hl,SBUF
        call    str_len
        ld      a,c
        cp      BANNER_COLS + 1
        ld      de,0
        jr      c,.one
        ld      hl,SBUF + BANNER_COLS       ; the last space that fits
.back:  ld      a,(hl)
        cp      ' '
        jr      z,.cut
        dec     hl
        jr      .back
.cut:   ld      (hl),0
        inc     hl
        ex      de,hl                       ; DE: the rest
.one:   push    de
        ld      hl,SBUF
        ld      de,KEYS_X
        ld      a,KEYS1_Y
        ld      bc,L_LIME
        call    draw_text_at
        pop     hl
        ld      a,h
        or      l
        ret     z
        ld      de,KEYS_X
        ld      a,KEYS2_Y
        ld      bc,L_LIME
        jp      draw_text_at

upd_banner_on:  db      0
upd_bg_done:    db      0
upd_bg_want:    db      0

; ---- U: the update, as a page of its own

; The task UJ_UPDATE in the foreground: what it is doing, and once the plan is made how much is fetched of how much;
; then its line. Any key returns. Once files are being put in place, whether they all were or not: upd_updated, so U is
; not offered again in this run (the next open goes on with a plan that is not done). SHOW.IDX is closed meanwhile, as
; NextZXOS writes over no open file (error 8), and opened again if the list goes on.
update_page:
        call    pic_close
        ld      hl,show_fh
        call    close_at
        call    cls
        ld      hl,t_checking
        ld      de,CHECK_X
        ld      a,CHECK_Y
        ld      bc,L_IVORY
        call    draw_text_at
        call    stops_hint
        call    latch_start                 ; (BREAK, or the pad's FIRE or C, pressed from now stops it)
        ld      hl,0
        ld      (upd_staged),hl
        ld      (upd_staged + 2),hl
        ld      (upd_done),hl
        ld      (upd_done + 2),hl
        ld      (upd_got),hl
        ld      (upd_got + 2),hl
        ld      (upd_text),hl
        xor     a                           ; (UP_CHECK)
        ld      (upd_phase),a
        ld      (up_shown),a
        ld      a,UJ_UPDATE
        call    task_start
        jr      nc,.go
        ld      (upd_result),a
        jr      .end
.go:    ld      hl,(frames)
        ld      (up_t),hl
.run:   call    task_resume
        jr      c,.end
        ld      a,(upd_phase)               ; a new phase: its heading
        ld      hl,up_shown
        cp      (hl)
        call    nz,upd_heading
        ld      hl,(frames)                 ; the progress, twice a second
        ld      de,(up_t)
        or      a
        sbc     hl,de
        ld      de,25
        sbc     hl,de
        jr      c,.run
        ld      hl,(frames)
        ld      (up_t),hl
        call    upd_progress
        jr      .run
.end:   ld      a,CHECK_Y                   ; its words gone
        ld      de,(8 + 12) << 8 | L_BLACK
        call    rect_wide
        call    stops_clear
        ld      a,(upd_phase)
        cp      UP_APPLY
        jr      nz,.go_on
        ld      (upd_updated),a
        jr      .line
.go_on: ld      a,(show_ok)
        dec     a
        jr      nz,.line
        ld      hl,s_show_idx
        call    open_read
        jr      c,.shut
        ld      (show_fh),a
        jr      .line
.shut:  call    show_shut
.line:  call    upd_banner_set
        call    upd_line
        ld      c,a
        ld      a,CHECK_Y
        call    upd_draw
        call    press_any
        call    wait_release
        call    key_wait                    ; (a key or button pressed from now: the FIRE that stopped it is not)
        jp      wait_release

; A: U's phase (UP_*), shown as its heading in place of the one before.
upd_heading:
        ld      (up_shown),a
        ld      e,a
        ld      d,0
        ld      hl,t_phases
        add     hl,de
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        push    hl
        ld      a,CHECK_Y
        ld      de,8 << 8 | L_BLACK
        call    rect_wide
        pop     hl
        ld      de,CHECK_X
        ld      a,CHECK_Y
        ld      bc,L_IVORY
        jp      draw_text_at
t_phases:       dw      t_checking, t_working_out, t_fetching, t_putting
up_shown:       db      0

; What a step says it is at, "TEXT N of M" (upd_text, upd_at, upd_of: PLAN, PLAN2 and APPLY); while it is fetched
; "N K of M K, about T min", once the plan has said how much (upd_staged); and a sign that turns. At CHECK_Y + 12.
upd_progress:
        ld      hl,(upd_text)
        ld      a,h
        or      l
        jr      z,.bytes
        ld      de,SBUF
        call    copy_text
        ld      hl,(upd_at)
        call    dec_text
        ld      hl,t_n_of
        call    copy_text
        ld      hl,(upd_of)
        call    dec_text
        jr      .draw
.bytes:
        ld      hl,upd_staged
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        ld      de,SBUF
        jr      z,.draw                     ; (nothing to say yet)
        ld      hl,upd_done                 ; the objects whole, and of the one coming
        ld      bc,upd_got
        call    k_of_sum
        ld      (up_n),hl
        call    dec_text
        ld      hl,t_k_of
        call    copy_text
        ld      hl,upd_staged
        ld      bc,s_zero32
        call    k_of_sum
        ld      (up_m),hl
        call    dec_text
        ld      hl,t_k_about                ; " K, about T min": what is left at 10K a second, 600K a minute (the
                                            ; owner's KS3 fetched 1.1 MB at 11.5K a second, every GET a little more)
        call    copy_text
        push    de
        ld      hl,(up_m)
        ld      de,(up_n)
        or      a
        sbc     hl,de
        jr      nc,.left
        ld      hl,0
.left:  ld      de,600
        call    div16
        inc     hl
        pop     de
        call    dec_text
        ld      hl,t_min
        call    copy_text
.draw:  ld      hl,SBUF + UP_SIGN           ; written over the line before, never cleared first: spaces to its end, and
        or      a                           ; there a sign that turns, for as long as the task comes back
        sbc     hl,de
        jr      c,.sign
        jr      z,.sign
        ld      b,l
        ld      a,' '
.pad:   ld      (de),a
        inc     de
        djnz    .pad
.sign:  ld      hl,up_turn
        ld      a,(hl)
        add     a,2
        and     6
        ld      (hl),a
        ld      e,a
        ld      d,0
        ld      hl,t_turn
        add     hl,de
        ld      de,SBUF + UP_SIGN           ; (what is longer is cut here)
        call    copy_text
        ld      hl,SBUF
        ld      de,CHECK_X
        ld      a,CHECK_Y + 12
        ld      bc,L_DIM
        jp      draw_text_at

; HL, BC: two 32-bit numbers. HL: their sum / 1024 (16 bits: to 64 MB). Keeps DE.
k_of_sum:
        push    de
        push    hl
        ld      h,b
        ld      l,c
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)                      ; BCDE: the second
        pop     hl
        ld      a,(hl)
        add     a,e
        inc     hl
        ld      a,(hl)                      ; (the low byte only carries)
        adc     a,d
        ld      d,a
        inc     hl
        ld      a,(hl)
        adc     a,c
        ld      c,a
        inc     hl
        ld      a,(hl)
        adc     a,b
        ld      b,a                         ; BCD: the sum's top three bytes, / 256
        srl     b
        rr      c
        rr      d
        srl     b
        rr      c
        rr      d                           ; / 1024: CD
        ld      h,c
        ld      l,d
        pop     de
        ret

up_t:           dw      0
up_turn:        db      0
UP_SIGN         equ     (304 - CHECK_X) / 8 - 1     ; the line's last place, under the end of the header's
upd_updated:    db      0
s_zero32:       dd      0
up_n:           dw      0
up_m:           dw      0
