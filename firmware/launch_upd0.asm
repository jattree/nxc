; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part of nxc.asm's launcher, in bank 0: the update's shared area, UPD (spec/UPDATE-PARTS.md). Never given to
; NextZXOS: a part copies a name to NAMEBUF, or data to its own page, before a call.

upd_pages:      ds      P_LAST + 1          ; each part's page once read (0: not yet)
upd_dpages:     ds      DP_MAX              ; the data pages, mapped at 0x4000 by CHECK and PLAN (0: not taken)
upd_win:        db      0                   ; NET's window: how many pages (1 to WIN_PAGES, taken with the data pages),
upd_win_pages:  ds      WIN_PAGES           ; and which
mmu2:           db      BASIC_MMU2          ; what lib_call last put at 0x4000
task_on:        db      0                   ; a task made and not ended
task_cancel:    db      0                   ; the launcher wants it to end
task_sp:        dw      0                   ; its stack, while the launcher runs
task_mmu3:      db      $ff                 ; its 0x6000 then,
task_mmu2:      db      BASIC_MMU2          ; and its 0x4000
main_sp:        dw      0                   ; the launcher's stack, while the task runs
pl_at:          ds      4
pl_mmu3:        db      0                   ; upd_load's: what was at 0x6000,
pl_mmu2:        db      0                   ; and 0x4000

upd_job:        db      0                   ; UJ_*
upd_result:     db      0                   ; E_*
upd_status:     dw      0                   ; the HTTP status, for E_STATUS
upd_num:        ds      4                   ; for E_FULL, and APPLY's E_CARD
upd_name:       ds      64                  ; for E_WRONG_COPY, and APPLY's E_CARD
upd_rx:         db      0                   ; NET: an answer is coming in
upd_url:        ds      48                  ; NET's input: the site's path
upd_file:       ds      32                  ; the card file to fetch into
upd_size:       ds      4                   ; its length
upd_hash:       ds      32                  ; its BLAKE2s-256
upd_got:        ds      4                   ; NET's output: bytes of it on the card
upd_u1:         ds      290                 ; the announcement
upd_ready:      ds      40                  ; STATE.TXT's ready line's fields
upd_seen:       ds      14                  ; STATE.TXT's seen
upd_counts:     ds      6                   ; PLAN's: games new, updated, removed
upd_system_written: ds  4
upd_written:    ds      4                   ; bytes the plan's steps write
upd_staged:     ds      4                   ; bytes still to fetch
upd_done:       ds      4                   ; fetched so far (the objects whole)
upd_phase:      db      0                   ; UP_*: what U is doing
upd_text:       dw      0                   ; PLAN's, PLAN2's and APPLY's, for U's page: a text (part 11's; 0 none),
upd_at:         dw      0                   ; and how far: this many
upd_of:         dw      0                   ; of these
