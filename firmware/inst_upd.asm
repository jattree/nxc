; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX and what an update over Wi-Fi leaves on the card (../spec/UPDATE-PROTOCOL.md, "INSTALL.NEX and
; c:/nxcupd"), by tools/setup_card.py's drop_update and plan_cut_short. Part of install.asm.

; REMOVE's check: an update cut short (c:/nxcupd/PLAN.TXT) is the launcher's to finish, so nothing is changed.
check_plan:
        ld      hl,k_plan
        call    upd_pa
        call    stat_pa
        jr      nc,.present
        cp      5
        ret     z
        jp      failed
.present:ld     hl,l_upd
        call    step
        ld      hl,r_unfinished
        ld      de,m_unfinished
        jp      refuse

; "Wi-Fi update". A 0, INSTALL's and UPDATE's first change: c:/nxcupd's PLAN.TXT deleted first, so that an update cut
; short is never taken forward over this job's, then every .OBJ, .PRT and .STG, PLAN.NEW, FILES.TXT and KNOWN.TXT, and
; DONE.TXT last, so that a cut leaves it for the launcher to clean up again; STATE.TXT, U1.TXT and the rest stay.
; A 1, REMOVE's: every file in c:/nxcupd, then the folder if that leaves it empty. Then the temporary names of the
; update's swaps, each deleted if it is a file there. Each file is found by opening the folder afresh, so that
; nothing is deleted from a folder being read. The step only if something is deleted.
drop_update:
        ld      (upd_all),a
        xor     a
        ld      (upd_said),a
        ld      hl,k_plan
        call    upd_delete
.next:
        ld      hl,c_upd
        call    set_pa
        call    pa_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        jr      nc,.opened
        cp      17
        jr      z,.temps
        cp      5
        jp      nz,failed
        jr      .temps
.opened:
        ld      (dir1),a
.entry:
        ld      a,(dir1)
        ld      ix,DIR1
        rst     8
        db      F_READDIR
        jr      c,.shut
        or      a
        jr      z,.shut                     ; (A 0: none left to delete)
        ld      a,(DIR1)
        and     FAT_DIR
        jr      nz,.entry                   ; (. and .. too)
        call    upd_dropped
        jr      nz,.entry
        or      1                           ; (A 1, no carry: this one)
.shut:
        push    af
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
        pop     af
        jr      c,.fail
        or      a
        jr      z,.last
        ld      hl,DIR1+1
        call    upd_pa
        call    stat_pa                     ; (one it cannot find would be found again forever)
        jr      c,.fail
        call    upd_delete_pa
        jr      .next
.fail:
        push    af
        call    upd_say
        pop     af
        jp      failed
.last:
        ld      hl,k_done
        ld      a,(upd_all)
        or      a
        jr      z,.done
        ld      hl,c_upd                    ; REMOVE's: the folder
        call    set_pa
        call    pa_at
        ld      a,'*'
        rst     8
        db      F_RMDIR
        ld      hl,cwd_now                  ; (cwd_forget, keeping the carry)
        ld      (hl),0
        call    nc,upd_say
        jr      .temps
.done:
        call    upd_delete
.temps:
        ld      hl,swapped
.file:
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      a,d
        or      a
        jr      z,.said
        push    hl
        push    de
        ld      bc,k_new
        call    .temp
        pop     de
        ld      bc,k_old
        call    .temp
        pop     hl
        jr      .file
.temp:                                      ; the path at DE, its extension made the three letters at BC
        ex      de,hl
        ld      de,PA
.char:
        ld      a,(hl)
        or      a
        jr      z,.ext
        cp      '.'
        jr      z,.ext
        ld      (de),a
        inc     hl
        inc     de
        jr      .char
.ext:
        ld      a,'.'
        ld      (de),a
        inc     de
        ld      h,b
        ld      l,c
        call    copy_text
        jr      upd_delete_pa
.said:
        ld      a,(upd_said)
        or      a
        ret     z
        ld      hl,r_deleted
        jp      good

; PA = c:/nxcupd/ and the name at HL.
upd_pa:
        push    hl
        ld      hl,c_upd
        call    set_pa
        ld      a,'/'
        ld      (de),a
        inc     de
        pop     hl
        jp      copy_text

; c:/nxcupd/ and the name at HL deleted if it is a file there, the step said first. A failure is the job's.
upd_delete:
        call    upd_pa
upd_delete_pa:
        call    stat_pa
        jr      nc,.present
        cp      5
        ret     z
        jp      failed
.present:
        call    upd_say
        call    remove_pa
        ret     nc
        jp      failed

upd_say:                                    ; "Wi-Fi update", once
        ld      a,(upd_said)
        or      a
        ret     nz
        inc     a
        ld      (upd_said),a
        ld      hl,l_upd
        jp      step

; Z if the file named at DIR1+1 is one drop_update deletes in the folder's loop: any for REMOVE; for INSTALL and
; UPDATE, PLAN.NEW, FILES.TXT, KNOWN.TXT, or a name whose extension (after its last '.') is OBJ, PRT or STG, without
; regard to case.
upd_dropped:
        ld      a,(upd_all)
        dec     a
        ret     z
        ld      ix,DIR1+1
        ld      hl,upd_names
        call    any_text
        ret     z
        ld      hl,DIR1+1
        ld      ix,upd_kinds_end - 1        ; (a 0: no extension)
.dot:
        ld      a,(hl)
        inc     hl
        or      a
        jr      z,.kind
        cp      '.'
        jr      nz,.dot
        push    hl
        pop     ix
        jr      .dot
.kind:
        ld      hl,upd_kinds
; Z if the text at IX is one of the list at HL (texts, each with its 0, then a 0), without regard to case.
any_text:
        ld      a,(hl)
        or      a
        jr      z,.none
        call    same_text
        ret     z
.skip:
        ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.skip
        jr      any_text
.none:
        inc     a
        ret
