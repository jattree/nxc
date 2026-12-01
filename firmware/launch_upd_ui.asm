; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part of nxc.asm's launcher, in bank 0: the update as the player sees it (spec/UPDATE-PROTOCOL.md, "What the player
; sees"). The work is the parts' (spec/UPDATE-PARTS.md), run as the task.

; At each open, before anything else ("Recovery: what the launcher does as it opens"): with a plan left by a cut,
; "Finishing the update" while APPLY finishes it; with only the launcher replaced last time, or a plan never
; committed, APPLY clears them, saying nothing. Nothing there: nothing done, no part read.
upd_at_open:
        ld      hl,s_upd_plan
        call    file_there
        ld      a,1
        jr      z,.run
        ld      hl,s_upd_nxc_old
        call    file_there
        jr      z,.quiet
        ld      hl,s_upd_done
        call    file_there
        jr      z,.quiet
        ld      hl,s_upd_plan_new
        call    file_there
        ret     nz
.quiet: xor     a
.run:   ld      (upd_say),a
        ld      a,UJ_RECOVER
        call    task_start
        ret     c                           ; (no page, or APPLY not whole: the list as ever)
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
        ld      a,(upd_say)
        or      a
        ret     z
        ld      hl,0                        ; its words gone
        ld      a,CHECK_Y
        ld      bc,320
        ld      de,8 << 8 | L_BLACK
        jp      rect

; HL: a name in full. Z if there is a file of that name (it is opened, then closed).
file_there:
        call    open_read
        jr      c,.no
        ld      (upd_fh),a
        ld      hl,upd_fh
        call    close_at
        xor     a
        ret
.no:    or      1
        ret

s_upd_plan:     db      "c:/nxcupd/PLAN.TXT", 0
s_upd_plan_new: db      "c:/nxcupd/PLAN.NEW", 0
s_upd_done:     db      "c:/nxcupd/DONE.TXT", 0
s_upd_nxc_old:  db      "c:/dot/NXC.OLD", 0
t_upd_finishing: db     "Finishing the update", 0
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
        ld      b,a                         ; the A'th line of t_upd_lines
        ld      hl,t_upd_lines
        or      a
        jr      z,.put
.skip:  ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.skip
        djnz    .skip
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
        ld      hl,t_press_u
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

t_u_ready:        db      "Update ready", 0
t_colon:        db      ": ", 0
t_comma:        db      ", ", 0
t_u_game:         db      " game", 0
t_u_games:        db      " games", 0
t_launcher_w:   db      "launcher", 0
t_loader_w:     db      "loader", 0
t_clips_w:      db      "clips", 0
t_press_u:      db      ". Press U", 0
t_says:         db      "updates.fogjaw.com says ", 0
t_full:         db      "The card is nearly full: ", 0
t_k_more:       db      " K more needed", 0
t_wrong_copy:   db      "The site sent a wrong copy of ", 0
; by E_*, from E_OK
t_upd_lines:
        db      0                                           ; E_OK
        db      "No record: c:/nxc/INSTALLED.TXT", 0
        db      "No answer from updates.fogjaw.com", 0
        db      0                                           ; E_STATUS
        db      "The answer came in pieces", 0
        db      "The answer has no length", 0
        db      "A wrong range came back", 0
        db      "The update is not genuine", 0
        db      "The site offers an older update", 0
        db      "The file list is not the one signed", 0
        db      "The file list is not one", 0
        db      0                                           ; E_WRONG_COPY
        db      "A new release needs INSTALL.NEX: see github.com/jattree/nxc", 0
        db      0                                           ; E_FULL
        db      "Stopped: press U to go on", 0
        db      "The card could not be written", 0
        db      "nxc is not set up on this card: use INSTALL.NEX", 0
        db      "NXC cut or mixed: recopy it", 0
        db      "Not enough free RAM", 0
        db      0                                           ; E_CANCEL
        db      "Up to date", 0
        db      0                                           ; E_READY
        db      "The answer is too long", 0
        db      "The plan is not one", 0
        db      "Two files of the release have one name in c:/nxcupd", 0
        db      0                                           ; E_UPDATED
        db      "Not in this build yet", 0
        db      "No update available.", 0                    ; E_NO_UPDATE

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
        ld      de,SBUF
        ld      a,(upd_banner_on)
        cp      2
        jr      nz,.ready
        ld      hl,t_needs_line
        call    copy_text
        jr      .drawn
.ready: call    upd_banner
.drawn:
        ld      hl,0
        ld      a,KEYS1_Y
        ld      bc,320
        ld      de,(KEYS2_Y + 9 - KEYS1_Y) << 8 | L_BLACK
        call    rect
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
t_needs_line:   db      "A new release needs INSTALL.NEX: see github.com/jattree/nxc", 0
upd_bg_done:    db      0
upd_bg_want:    db      0

; ---- U: the update, as a page of its own

; The task UJ_UPDATE in the foreground: what it is doing, and once the plan is made how much is fetched of how much;
; then its line. Any key returns. Updated: upd_updated, so U is not offered again in this run.
update_page:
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
        ld      hl,0
        ld      (upd_staged),hl
        ld      (upd_staged + 2),hl
        ld      (upd_done),hl
        ld      (upd_done + 2),hl
        ld      (upd_got),hl
        ld      (upd_got + 2),hl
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
.end:   ld      hl,0                        ; its words gone
        ld      a,CHECK_Y
        ld      bc,320
        ld      de,(8 + 12) << 8 | L_BLACK
        call    rect
        ld      hl,0
        ld      a,INFO_KEYS_Y
        ld      bc,320
        ld      de,8 << 8 | L_BLACK
        call    rect
        ld      a,(upd_result)
        cp      E_UPDATED
        jr      nz,.line
        ld      (upd_updated),a
.line:  call    upd_banner_set
        call    upd_line
        ld      c,a
        ld      a,CHECK_Y
        call    upd_draw
        ld      hl,t_press_any
        ld      de,(320 - 24 * 8) / 2
        ld      a,INFO_KEYS_Y
        ld      bc,L_IVORY
        call    draw_text_at
        call    wait_release
.down:  call    scan_keys
        or      a
        jr      z,.down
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
        ld      hl,0
        ld      a,CHECK_Y
        ld      bc,320
        ld      de,8 << 8 | L_BLACK
        call    rect
        pop     hl
        ld      de,CHECK_X
        ld      a,CHECK_Y
        ld      bc,L_IVORY
        jp      draw_text_at
t_phases:       dw      t_checking, t_working_out, t_fetching, t_putting
t_working_out:  db      "Working out what to fetch...", 0
t_fetching:     db      "Fetching the update...", 0
t_putting:      db      "Putting it in place...", 0
up_shown:       db      0

; "Fetched N K of M K", once the plan has said how much (upd_staged), at CHECK_Y + 12.
upd_progress:
        ld      hl,upd_staged
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        ret     z
        ld      de,SBUF
        ld      hl,t_fetched
        call    copy_text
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
        ld      hl,0
        ld      a,CHECK_Y + 12
        ld      bc,320
        push    de
        ld      de,8 << 8 | L_BLACK
        call    rect
        pop     de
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
upd_updated:    db      0
s_zero32:       dd      0
t_fetched:      db      "Fetched ", 0
t_k_of:         db      " K of ", 0
t_k_about:      db      " K, about ", 0
t_min:          db      " min", 0
up_n:           dw      0
up_m:           dw      0
t_updated_to:   db      "Updated to ", 0
t_upd_new:      db      " new, ", 0
t_upd_updated:  db      " updated, ", 0
t_upd_removed:  db      " removed. Open NXC Games again", 0
