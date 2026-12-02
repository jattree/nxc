; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX and the launcher's gameplay clips, by tools/setup_card.py's copy_clips and drop_clips: c:/nxc/_games's
; SHOW.IDX and SHOW/L/NAME.PAK (a file a game, L its folder's first letter or 0), which RELEASE.TXT lists. They are
; nxc's own as the loader is (their R entries and their record lines flagged so): INSTALL and UPDATE copy each one the
; card has not the same, making its folders; UPDATE deletes those the release no longer has, REMOVE deletes them all
; whether the patches go or not, each then deleting the folders SHOW/0 and SHOW/A to Z, and SHOW, that are left empty;
; and the scans pass over them. Part of install.asm.

; Z if the path at HL is a clip file's, nxc/_games/show..., without regard to case. Keeps nothing.
is_clip:
        ld      de,k_clip
        jp      starts_lower

; HL: a path. Z if it is one of the launcher's lists (nxc/_games/ and k_lists' names, in any case): its favourites
; and recently played, its own as NEWS.TXT is (setup_card.py, LISTS).
is_list:
        ld      de,k_games_dir
        call    starts_lower
        ret     nz
        ld      de,k_lists
.name:  push    hl
        call    starts_lower                ; this name, and nothing after it?
        jr      nz,.next
        ld      a,(hl)
        or      a
        jr      z,.yes
.next:  pop     hl
.skip:  ld      a,(de)                      ; DE past this name's 0
        inc     de
        or      a
        jr      nz,.skip
        ld      a,(de)
        or      a
        jr      nz,.name
        inc     a                           ; (none of them: NZ)
        ret
.yes:   pop     hl
        ret

; PC: the path of EB's entry; PA: "c:/" and it. Z if it is a clip file's.
clip_paths:
        ld      ix,EB+E_TEXT
        ld      de,PC
        call    heap_text
        ld      hl,c_drive
        call    set_pa
        ld      hl,PC
        call    copy_text
        ld      hl,PC
        jr      is_clip

; "Clips": the release's clip files, each copied unless the card's is already the same, whoever put it there (one the
; record lists as the release has it, at the card's size, is not read); the bar a file at a time;
; its folders made if they are not there. clips_copied: how many were written. Nothing if the release has none.
copy_clips:
        ld      hl,0
        ld      (clips_copied),hl
        ld      a,(r_clips)
        or      a
        ret     z
        ld      hl,l_clips
        call    step
        ld      a,(r_clips)                 ; the bar: a clip file at a time
        ld      l,a
        ld      h,0
        ld      (prog_total),hl
        ld      l,h
        ld      (prog_total+2),hl
        ld      (clip_i),hl
        ld      hl,l_clips
        call    progress_start
        ld      de,0
.entry:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,.said
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     RF_LOADER
        jr      z,.next
        call    clip_paths
        jr      nz,.next
        ld      hl,(clip_i)
        inc     hl
        ld      (clip_i),hl
        call    progress_count
        call    clip_recorded               ; the record's, as the release has it, at the card's size: not read
        jr      z,.next
        ld      hl,PA                       ; PB: the card's; PA: the release folder's
        ld      de,PB
        call    copy_text
        ld      hl,PC
        call    src_pa
        call    clip_folders
        jr      c,.fail
        call    install_file
        jr      c,.fail
        or      a
        jr      z,.next
        ld      hl,clips_copied
        call    inc16
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        jp      failed
.said:
        call    progress_end
        ld      hl,(clips_copied)
        ld      a,h
        or      l
        ld      hl,r_same
        jp      z,good
        ld      hl,r_copied
        jp      good

; Z if the record has EB's clip file at the CRC and size the release gives, and the card's file (PA) has that size:
; it is taken to be the same unread, as a patch file is, so that UPDATE does not read the clips each time.
clip_recorded:
        call    find_in_record
        jr      c,.no
        ld      de,EB+E_CRC                 ; (E_CRC then E_SIZE, 8 bytes)
        ld      b,8
.cmp:   ld      a,(de)
        cp      (ix+E_CRC)
        ret     nz
        inc     de
        inc     ix
        djnz    .cmp
        call    stat_pa
        jr      c,.no
        ld      hl,STATBUF+7
        ld      de,EB+E_SIZE
        jp      same4
.no:    or      1
        ret

; The clip files the record names (and, A nonzero, the release too: REMOVE) deleted, but with A 0 (UPDATE) those the
; release still lists. clips_gone: how many. Carry and A if one cannot be.
drop_clips:
        ld      (dc_all),a
        ld      hl,0
        ld      (clips_gone),hl
        ld      de,0
.record:
        ld      hl,(i_count)
        or      a
        sbc     hl,de
        jr      z,.release
        push    de
        ld      hl,itab
        call    ent_load
        jr      c,.fail
        call    clip_paths
        jr      nz,.next
        ld      a,(dc_all)
        or      a
        jr      nz,.delete
        ld      hl,EB+E_HASH                ; UPDATE: still the release's?
        ld      de,hash_want
        ld      bc,4
        ldir
        ld      hl,rtab
        ld      bc,(r_count)
        ld      de,0
        call    ent_find
        jr      nc,.next
.delete:
        call    .gone
        jr      c,.fail
.next:
        pop     de
        inc     de
        jr      .record
.release:
        ld      a,(dc_all)
        or      a
        jr      nz,.all
        ld      hl,(clips_gone)             ; UPDATE: the folders only if a clip file went (each try costs a call)
        ld      a,h
        or      l
        ret     z
        jr      drop_clip_folders
.all:
        ld      de,0
.rel:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,drop_clip_folders
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     RF_LOADER
        jr      z,.rel_next
        call    clip_paths
        jr      nz,.rel_next
        call    .gone
        jr      c,.fail
.rel_next:
        pop     de
        inc     de
        jr      .rel
.fail:
        pop     de
        scf
        ret
.gone:                                      ; PA deleted if it is there, and counted
        call    stat_pa
        ccf
        ret     nc
        call    remove_pa
        ret     c
        ld      hl,clips_gone
        call    inc16
        or      a
        ret

; The clips' folders c:/nxc/_games/SHOW/0 and A to Z, then SHOW, each deleted if it is empty: none of them if there is
; no SHOW. NC.
drop_clip_folders:
        ld      hl,c_show_dir
        call    set_pb
        call    pb_at
        ld      a,'*'
        ld      b,0
        rst     8
        db      F_OPENDIR
        ccf
        ret     nc                          ; (no SHOW)
        rst     8
        db      F_CLOSE
        ld      a,'0'
.letter:
        push    af
        ld      hl,c_show_dir
        call    set_pb                      ; (DE on its 0)
        ld      a,'/'
        ld      (de),a
        inc     de
        pop     af
        push    af
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        call    pb_rmdir
        pop     af
        cp      '0'
        jr      nz,.next
        ld      a,'A' - 1
.next:  inc     a
        cp      'Z' + 1
        jr      nz,.letter
        ld      hl,c_show_dir
        call    set_pb
pb_rmdir:                                   ; the folder named at PB deleted if it is there and empty; NC
        call    pb_at
        ld      a,'*'
        rst     8
        db      F_RMDIR
        call    cwd_forget
        or      a
        ret

; The folders of the path at PB, after its "c:/", each made if it is not there. Carry and A if one cannot be.
clip_folders:
        ld      hl,PB + 3
.scan:  ld      a,(hl)
        or      a
        ret     z
        inc     hl
        cp      '/'
        jr      nz,.scan
        dec     hl
        ld      (hl),0
        push    hl
        call    pb_folder
        pop     hl
        ld      (hl),'/'
        ret     c
        inc     hl
        jr      .scan

pb_folder:                                  ; the folder named at PB made if it is not there
        call    pb_at
        ld      a,'*'
        ld      b,0
        rst     8
        db      F_OPENDIR
        jr      c,.make
        rst     8
        db      F_CLOSE
        or      a
        ret
.make:  call    pb_at
        ld      a,'*'
        rst     8
        db      F_MKDIR
        push    af
        call    cwd_forget
        pop     af
        ret

; "Clips" in REMOVE: every clip file the record or the release names deleted, whether the patches go or not.
remove_clips:
        ld      a,1
        call    drop_clips
        jp      c,failed
        ld      hl,(clips_gone)
        ld      a,h
        or      l
        ret     z
        ld      hl,l_clips
        call    step
        ld      hl,r_deleted
        jp      good
