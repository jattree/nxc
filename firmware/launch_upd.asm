; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part of nxc.asm's launcher, in bank 2: what the update's parts need of it (spec/UPDATE-PARTS.md). The parts after
; part 1 read into pages of their own, each checked by its tag; part_call and lib_call to run one at 0x6000 (slot A)
; or 0x4000 (slot B); and the task, a second stack on which the update runs, so the list answers keys while the
; check works behind it.

TASK_STACK_SIZE equ 320
WIN_PAGES       equ 8                       ; NET's window, 64K, mapped at 0x4000 a page at a time (upd_win_pages)

; ---- the parts

; HL: parts (P_NET to P_LAST), a 0 after them; carry set to take the data pages too. Each read in from this file
; the first time, into a page of its own; carry and A = E_NO_RAM or E_CUT if one cannot be. From the launcher or from
; the task (a part that runs while it does so is put back: 0x6000 and 0x4000 as they were).
upd_load:
        push    af
        ld      a,(mmu3)
        ld      (pl_mmu3),a
        ld      a,(mmu2)
        ld      (pl_mmu2),a
        ld      a,BASIC_MMU2                ; (NextZXOS's page there for its calls)
        call    map2
        pop     af
        push    af
.part:  ld      a,(hl)
        or      a
        jr      z,.data
        inc     hl
        push    hl
        call    part_read
        pop     hl
        jr      nc,.part
        pop     hl                          ; (the flag for the data pages, dropped)
        jr      .back
.data:  pop     af
        jr      nc,.back                    ; (NC: none asked for)
        ld      hl,upd_dpages
        ld      b,DATA_PAGES
.page:  ld      a,(hl)
        or      a
        jr      nz,.had
        call    page_take                   ; (keeps BC, HL)
        jr      nc,.took
        ld      a,E_NO_RAM
        jr      .back
.took:  ld      (hl),a
.had:   inc     hl
        djnz    .page
        ld      a,(upd_win)                 ; NET's window: up to WIN_PAGES, as many as there are (one at least)
        or      a
        jr      nz,.done
        ld      hl,upd_win_pages
        ld      b,WIN_PAGES
.win:   call    page_take
        jr      c,.wend
        ld      (hl),a
        inc     hl
        ld      a,(upd_win)
        inc     a
        ld      (upd_win),a
        djnz    .win
.wend:  ld      a,(upd_win)
        or      a
        jr      nz,.done
        ld      a,E_NO_RAM
        scf
        jr      .back
.done:  or      a
.back:  push    af                          ; the pages as they were
        ld      a,(pl_mmu2)
        call    map2
        ld      a,(pl_mmu3)
        inc     a
        jr      z,.unknown
        dec     a
        call    map3
        pop     af
        ret
.unknown:
        dec     a
        ld      (mmu3),a
        pop     af
        ret

; A page more, for a part running at 0x6000 (page_take leaves that unmapped); page 10 at 0x4000. A: the page; carry if
; there is none. Keeps HL.
page_more:
        push    hl
        ld      a,(mmu3)
        ld      h,a
        call    page_take                   ; (keeps HL)
        push    af
        ld      a,h
        call    map3
        pop     af
        pop     hl
        ret

; A: a part. Read in if it is not (upd_load's work, without its care for the pages mapped).
part_read:
        ld      c,a
        ld      b,0
        ld      hl,upd_pages
        add     hl,bc
        ld      a,(hl)
        or      a
        ret     nz
        push    hl
        push    bc
        call    page_take
        pop     bc
        pop     hl
        jr      nc,.got
        ld      a,E_NO_RAM
        ret
.got:   ld      (hl),a
        push    hl
        call    map3
        ld      hl,$a000 - $2000 * 2        ; its place: PART2_AT + (N - 2) * 8K, as 32 bits
        ld      de,$2000
        xor     a
        ld      b,c
.at:    add     hl,de
        adc     a,0
        djnz    .at
        ld      (pl_at),hl
        ld      (pl_at + 2),a
        xor     a
        ld      (pl_at + 3),a
        push    bc
        ld      a,(own_handle)
        ld      hl,pl_at
        call    seek_to
        pop     bc
        jr      c,.cut
        push    bc
        ld      a,(own_handle)
        ld      hl,$6000
        ld      bc,$2000
        call    read_to
        ld      a,b
        pop     bc
        jr      c,.cut
        cp      $20
        jr      nz,.cut
        push    bc
        ld      a,c                         ; its tag
        sub     P_NET
        add     a,a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,part_tags
        add     hl,de
        ex      de,hl
        ld      hl,$7ffc
        call    same4
        pop     bc
        jr      nz,.cut
        call    part_library
        pop     hl
        ld      a,(hl)
        or      a
        ret
.cut:   pop     hl                          ; read again next time (the page stays taken, given back at the end)
        ld      (hl),0
        ld      a,E_CUT
        scf
        ret

part_tags:      db      "NXN2", "NXH1", "NXV1", "NXV2", "NXK1", "NXP1", "NXP2", "NXA1", "NXD1", "NXS1"

; A: a slot A part, HL: an entry in it. Maps it at 0x6000, calls HL, maps back what was there. BC, DE, IX, IY go in
; as they are; AF, BC, DE, HL come back as the callee leaves them. The part must have been loaded (task_start).
part_call:
        ld      (.go + 1),hl
        push    de
        ld      e,a
        ld      d,0
        ld      hl,upd_pages
        add     hl,de
        ld      a,(mmu3)                    ; to put back
        ld      d,a
        ld      a,(hl)
        call    map3
        ld      a,d
        pop     de
        push    af
.go:    call    0
        ex      (sp),hl                     ; H: the page to put back
        push    af
        ld      a,h
        inc     a
        jr      z,.unknown
        dec     a
        call    map3
        jr      .back
.unknown:
        dec     a                           ; (none known: the launcher maps 0x6000 when it next wants it)
        ld      (mmu3),a
.back:  pop     af
        pop     hl
        ret

; A: a slot B part, HL: an entry in it. The same for 0x4000: maps it, calls HL, puts back what was there (page 10, or
; the slot B part that called).
lib_call:
        ld      (.go + 1),hl
        push    de
        ld      e,a
        ld      d,0
        ld      hl,upd_pages
        add     hl,de
        ld      a,(mmu2)
        ld      d,a
        ld      a,(hl)
        call    map2
        ld      a,d
        pop     de
        push    af
.go:    call    0
        ex      (sp),hl
        push    af
        ld      a,h
        call    map2
        pop     af
        pop     hl
        ret

; A: the page for 0x4000 (MMU2). Keeps all.
map2:   push    af
        push    bc
        ld      (mmu2),a
        ld      bc,NR_SELECT
        ld      a,NR_MMU2
        out     (c),a
        inc     b
        ld      a,(mmu2)
        out     (c),a
        pop     bc
        pop     af
        ret

; ---- the task

; A: the job (UJ_*). Its parts read in, the task made, to start at the first task_resume. Carry and A = E_NO_RAM or
; E_CUT if a part cannot be had. On the launcher's stack.
task_start:
        ld      (upd_job),a
        ld      hl,job_parts_bg             ; behind the list: CHECK alone, which asks for the rest when it is due
        or      a                           ; (NC: no data pages)
        jr      z,.load
        ld      hl,job_parts_recover
        cp      UJ_RECOVER
        jr      z,.load
        ld      hl,job_parts_update
        scf                                 ; and the data pages
.load:  call    upd_load
        ret     c
.made:  xor     a
        ld      (task_cancel),a
        ld      (upd_result),a
        ld      hl,TASK_STACK_TOP - 2 * 7   ; as task_yield leaves it: its six registers' worth, then where to go
        ld      (task_sp),hl
        ld      de,task_main
        ld      (TASK_STACK_TOP - 2),de
        ld      a,$ff                       ; (task_main maps what it needs)
        ld      (task_mmu3),a
        ld      a,BASIC_MMU2
        ld      (task_mmu2),a
        ld      a,1
        ld      (task_on),a
        or      a
        ret
job_parts_bg:           db      P_CHECK, 0
job_parts_update:       db      P_NET, P_HASH, P_VER1, P_VER2, P_CHECK, P_PLAN, P_PLAN2, P_APPLY, 0
job_parts_recover:      db      P_APPLY, 0
job_parts_net:          db      P_NET, P_HASH, P_VER1, P_VER2, 0

; From CHECK, once the check behind the list is due: the parts it needs and the data pages, a yield after each part
; (8K read: two frames). Carry and A an E_* if not (E_CANCEL if the launcher wants the task to end).
upd_need:
        ld      hl,job_parts_net
.part:  ld      a,(hl)
        or      a
        jr      z,.data
        inc     hl
        push    hl
        ld      hl,un_one                   ; a list of that one
        ld      (hl),a
        or      a                           ; (NC: no data pages yet)
        call    upd_load
        pop     hl
        ret     c
        call    task_yield
        jr      nc,.part
        ld      a,E_CANCEL
        ret
.data:  ld      hl,un_none
        scf
        jp      upd_load
un_one:         db      0
un_none:        db      0

; The task's first frame: the job's part, then the end.
task_main:
        ld      a,(upd_job)
        cp      UJ_RECOVER
        ld      a,P_CHECK                   ; CHECK's first entry (it reads upd_job), or APPLY's
        jr      nz,.go
        ld      a,P_APPLY
.go:    ld      hl,SLOT_A
        call    part_call
task_end:                                   ; A: the result
        ld      (upd_result),a
        xor     a
        ld      (task_on),a
        ld      a,BASIC_MMU2
        call    map2
        ld      sp,(main_sp)
        ld      a,(pic_page)                ; the picture's page at 0x6000 for the launcher (never Layer 2's,
        call    map3                        ; which the task's part_call may have put back)
        call    task_back
        scf
        ret

; The launcher: the task runs until it yields or ends. NC: it yielded; carry: it ended (or there is none), its
; result in upd_result.
task_resume:
        ld      a,(task_on)
        or      a
        scf
        ret     z
        push    ix
        push    iy
        exx
        push    bc
        push    de
        push    hl
        exx
        ex      af,af'
        push    af
        ex      af,af'
        ld      (main_sp),sp
        ld      a,(task_mmu2)
        call    map2
        ld      a,(task_mmu3)
        inc     a
        jr      z,.sp
        dec     a
        call    map3
.sp:    ld      sp,(task_sp)
        pop     iy
        pop     ix
        pop     hl
        pop     de
        pop     bc
        pop     af
        ld      a,(task_cancel)             ; the yield's answer: carry to stop
        rra
        ret

; A part, on the task's stack: back to the launcher, which resumes it later. Keeps BC, DE, HL, IX, IY and the
; alternate set; 0x6000 and 0x4000 as they were. NC: go on; carry: the launcher wants the task to end (from then on
; at once, without leaving the task).
task_yield:
        ld      a,(task_cancel)
        rra
        ret     c
        push    af
        push    bc
        push    de
        push    hl
        push    ix
        push    iy
        ld      (task_sp),sp
        ld      a,(mmu3)
        ld      (task_mmu3),a
        ld      a,(mmu2)                    ; (a data page there: page 10 for the launcher meanwhile)
        ld      (task_mmu2),a
        ld      a,BASIC_MMU2
        call    map2
        ld      sp,(main_sp)
        ld      a,(pic_page)                ; (as at the task's end)
        call    map3
        call    task_back
        or      a
        ret

; The launcher's registers back, as task_resume kept them.
task_back:
        pop     hl                          ; (where to return)
        ex      af,af'
        pop     af
        ex      af,af'
        exx
        pop     hl
        pop     de
        pop     bc
        exx
        pop     iy
        pop     ix
        jp      (hl)

; The launcher: the task asked to end, and run until it has.
task_stop:
        ld      a,(task_on)
        or      a
        ret     z
        ld      a,1
        ld      (task_cancel),a
.run:   call    task_resume
        jr      nc,.run
        ret
