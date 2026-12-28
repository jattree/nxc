; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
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
; record lists as the release has it, at the card's size, is not read); its folders made if they are not there.
; clips_copied: how many were written. Nothing if the release has none. The bar and the time left measure the work
; there is to do, in bytes' worth (clip_cost): a file the record lists as the release has it is only looked at
; (CLIP_CHECK), any other is written, its bytes as copy_data writes them and CLIP_FILE for its folders, opening and
; closing. Counting files instead made the many that are only looked at, at no cost, read as the writing being far
; quicker than it is: "a few seconds left" through the files still to write.
copy_clips:
        ld      hl,0
        ld      (clips_copied),hl
        ld      a,(r_clips)
        or      a
        ret     z
        ld      hl,l_clips
        call    step
        call    clip_plan                   ; prog_total: the work, in bytes' worth
        jp      c,failed
        ld      hl,l_clips
        call    progress_start
        xor     a
        ld      (clip_dir),a                ; no folder known to be there yet
        inc     a
        ld      (src_whole),a               ; the sources by their whole names (open_source)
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
        call    clip_cost                   ; where the bar is to be when this file is done
        call    clip_mark_set
        call    clip_recorded               ; the record's, as the release has it, at the card's size: not read
        jr      z,.done
        call    clip_listed                 ; to be looked at only, as planned, but it has to be written: its bytes
        call    z,clip_more                 ; too, in the total and in this file's share
        ld      hl,PA                       ; PB: the card's; PA: the release folder's
        ld      de,PB
        call    copy_text
        ld      hl,PC
        call    src_pa
        call    clip_folders_once
        jr      c,.fail
        call    install_file                ; (copy_data moves the bar as it writes)
        call    c,error_copy_pb
        jr      c,.fail
        or      a
        jr      z,.done
        ld      hl,clips_copied
        call    inc16
.done:
        call    clip_reach
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        push    af
        xor     a
        ld      (src_whole),a
        pop     af
        jp      failed
.said:
        xor     a
        ld      (src_whole),a
        call    progress_end
        ld      hl,(clips_copied)
        ld      a,h
        or      l
        ld      hl,r_same
        jp      z,good
        ld      hl,r_copied
        jp      good

; prog_total: the clip files' work in bytes' worth, each file's clip_cost. Carry and A if an entry cannot be had.
clip_plan:
        ld      hl,0
        ld      (sum32),hl
        ld      (sum32+2),hl
        ld      de,0
.entry:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jp      z,progress_bytes_total
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     RF_LOADER
        jr      z,.next
        call    clip_paths
        jr      nz,.next
        call    clip_cost
        call    clip_sum
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        ret

; clip_c: EB's clip file's work in bytes' worth: CLIP_CHECK if the record lists it as the release has it, or else its
; size and CLIP_FILE.
clip_cost:
        call    clip_listed
        ld      hl,CLIP_CHECK
        ld      de,0
        jr      z,.set
        ld      hl,(EB+E_SIZE)
        ld      bc,CLIP_FILE & $ffff
        add     hl,bc
        ex      de,hl
        ld      hl,(EB+E_SIZE+2)
        ld      bc,CLIP_FILE >> 16
        adc     hl,bc
        ex      de,hl
.set:   ld      (clip_c),hl
        ld      (clip_c+2),de
        ret

; clip_mark: prog_done and clip_c, where the bar is to be once this file is done.
clip_mark_set:
        ld      hl,(prog_done)
        ld      de,(clip_c)
        add     hl,de
        ld      (clip_mark),hl
        ld      hl,(prog_done+2)
        ld      de,(clip_c+2)
        adc     hl,de
        ld      (clip_mark+2),hl
        ret

; This file done: prog_done at clip_mark (what copy_data counted of it, and the rest of its share), the bar drawn.
clip_reach:
        ld      hl,(clip_mark)
        ld      (prog_done),hl
        ld      hl,(clip_mark+2)
        ld      (prog_done+2),hl
        jp      prog_draw

; A file planned as only looked at that has to be written after all (the card's is not at the record's size): its
; size and CLIP_FILE, less CLIP_CHECK, added to prog_total and to clip_mark.
clip_more:
        ld      bc,CLIP_FILE - CLIP_CHECK
more_work:                                  ; EB's size and BC, added so
        ld      hl,(EB+E_SIZE)
        add     hl,bc
        ex      de,hl
        ld      hl,(EB+E_SIZE+2)
        ld      bc,0
        adc     hl,bc
        ex      de,hl
        push    hl
        push    de
        ld      bc,(prog_total)
        add     hl,bc
        ld      (prog_total),hl
        ld      hl,(prog_total+2)
        adc     hl,de
        ld      (prog_total+2),hl
        pop     de
        pop     hl
        ld      bc,(clip_mark)
        add     hl,bc
        ld      (clip_mark),hl
        ld      hl,(clip_mark+2)
        adc     hl,de
        ld      (clip_mark+2),hl
        ret

; Z if the record lists EB's clip file at the CRC and size the release gives.
clip_listed:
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
        ret
.no:    or      1
        ret

; Z if the record has EB's clip file at the CRC and size the release gives, and the card's file (PA) has that size:
; it is taken to be the same unread, as a patch file is, so that UPDATE does not read the clips each time.
clip_recorded:
        call    clip_listed
        ret     nz
        call    stat_pa
        jr      nc,.size
        cp      5
        jp      nz,failed
        jr      .no
.size:  ld      hl,STATBUF+7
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

; clip_folders for PB, unless the folder before its name is the one the last file was in (clip_dir), which is there
; then: the clips come folder by folder, and looking at each of a file's four folders again cost NextZXOS a search of
; c:/nxc's long names for each. Carry and A if one cannot be made.
clip_folders_once:
        ld      hl,PB                       ; cf_at: PB's last '/'
        ld      d,h
        ld      e,l
.last:  ld      a,(hl)
        or      a
        jr      z,.cut
        cp      '/'
        jr      nz,.next
        ld      d,h
        ld      e,l
.next:  inc     hl
        jr      .last
.cut:   ld      (cf_at),de
        ld      hl,PB + 23                  ; a folder too long for clip_dir: looked at each time
        or      a
        sbc     hl,de
        jp      c,clip_folders
        call    .alone                      ; PB's folder alone: the one before?
        ld      hl,clip_dir
        ld      ix,PB
        call    same_text
        push    af
        call    .whole
        pop     af
        ret     z
        call    clip_folders
        ret     c
        call    .alone                      ; there now: remembered
        ld      hl,PB
        ld      de,clip_dir
        call    copy_text
        call    .whole
        or      a
        ret
.alone: ld      hl,(cf_at)
        ld      a,(hl)
        ld      (cf_byte),a
        ld      (hl),0
        ret
.whole: ld      hl,(cf_at)
        ld      a,(cf_byte)
        ld      (hl),a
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

; Verify every source UPDATE may copy before it changes either card.
; Embedded system files are checked by own_check. Skipped clips need no source. The bar and the time left measure the
; bytes to read (pf_cost): a release that changes most files is read for a minute and more here.
preflight_update:
        ld      hl,(cfg_size)                ; browser.cfg backup and replacement
        add     hl,hl
        ld      (boot_need),hl
        ld      hl,0
        ld      (boot_need+2),hl
        ld      hl,(need)                    ; new record can include lines from both lists
        ld      bc,(release_bytes)
        add     hl,bc
        ld      (need),hl
        ld      hl,(need+2)
        ld      bc,(release_bytes+2)
        adc     hl,bc
        ld      (need+2),hl
        ld      a,(inst_have)
        or      a
        jr      z,.start
        ld      hl,(need)
        ld      bc,(rec_len)
        add     hl,bc
        ld      (need),hl
        ld      hl,(need+2)
        ld      bc,(rec_len+2)
        adc     hl,bc
        ld      (need+2),hl
.start: call    pf_total
        ret     c
        ld      hl,t_preflight
        call    nz,progress_start
        ld      de,0
.loop:  ld      hl,(r_count)
        or      a
        sbc     hl,de
        jp      z,.end
        push    de
        ld      hl,rtab
        call    ent_load
        jp      c,.done
        call    pf_cost
        ld      (pf_work),a
        call    nz,clip_mark_set
        ld      a,(EB+E_FLAGS)
        and     RF_ADD | RF_REP
        jr      nz,.check
        ld      a,(EB+E_FLAGS)
        and     RF_LOADER
        jp      z,.next
        call    clip_paths
        jr      z,.clip
        ld      hl,system_prefix
        call    set_pa
        ld      hl,PC
        call    copy_text
        call    stat_pa
        jr      nc,.growth
        cp      5
        jr      nz,.problem
        ld      hl,0
        ld      (STATBUF+7),hl
        ld      (STATBUF+9),hl
.growth:ld      hl,(EB+E_SIZE)
        ld      bc,(STATBUF+7)
        or      a
        sbc     hl,bc
        ex      de,hl
        ld      hl,(EB+E_SIZE+2)
        ld      bc,(STATBUF+9)
        sbc     hl,bc
        jr      c,.next
        ld      bc,(boot_need)
        ex      de,hl
        add     hl,bc
        ld      (boot_need),hl
        ex      de,hl
        ld      bc,(boot_need+2)
        adc     hl,bc
        ld      (boot_need+2),hl
        jr      .next
.clip:  call    clip_recorded
        jr      z,.next
        call    clip_listed                 ; the record's, but the card's is gone or another: read after all
        ld      bc,READ_FILE - READ_LOOK
        call    z,more_work
        call    add_need
.check: ld      hl,SRC
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    progress_name_pa
        call    open_source
        jr      c,.problem
        call    crc_open_source
        jr      c,.problem
        ld      hl,crc_val
        ld      de,EB+E_CRC
        call    same4
        jr      nz,.damaged
        ld      hl,STATBUF+7
        ld      de,EB+E_SIZE
        call    same4
        jr      z,.next
.damaged: ld    a,ERR_DAMAGED
.problem:
        push    af
        call    progress_end
        call    prog_clear
        call    stopped
        pop     af
        call    print_error
        call    newline
        ld      hl,t_verify_source
        call    wrap_print
        call    newline
        ld      hl,PA
        call    wrap_print
        jp      restart
.done:  pop     de
        ret
.next:  ld      a,(pf_work)
        or      a
        call    nz,clip_reach
        pop     de
        inc     de
        jp      .loop
.end:   call    progress_end
        call    prog_clear
        or      a
        ret

; Keep the NextZXOS error in A while recording the operation that failed.
error_source_pa:
        ld      hl,t_verify_source
        ld      de,PA
        jr      error_context
error_copy_pb:
        ld      hl,t_copy_path
        ld      de,PB
        jr      error_context
error_mkdir_pb:
        ld      hl,t_make_path
        ld      de,PB
        jr      error_context
error_delete_pa:
        ld      de,PA
        jr      error_delete
error_delete_pb:
        ld      de,PB
error_delete:
        ld      hl,t_delete_path
error_context:
        ld      (error_label),hl
        ld      (error_path),de
        scf
        ret
