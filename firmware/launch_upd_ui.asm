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
