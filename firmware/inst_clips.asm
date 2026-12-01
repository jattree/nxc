; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX and the launcher's gameplay clips, by tools/setup_card.py's copy_clips and drop_clips: c:/nxc/_games's
; SHOW.IDX and SHOWnn.PAK, which RELEASE.TXT lists. They are nxc's own as the loader is (their R entries and their
; record lines flagged so): INSTALL and UPDATE copy each one the card has not the same, UPDATE deletes those the
; release no longer has, REMOVE deletes them all whether the patches go or not, and the scans pass over them. Part of
; install.asm.

; Z if the path at HL is a clip file's, nxc/_games/show..., without regard to case. Keeps nothing.
is_clip:
        ld      de,k_clip
        jp      starts_lower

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

; "Clips": the release's clip files, each copied unless the card's is already the same, whoever put it there;
; c:/nxc/_games made first if it is not there. clips_copied: how many were written. Nothing if the release has none.
copy_clips:
        ld      hl,0
        ld      (clips_copied),hl
        ld      a,(r_clips)
        or      a
        ret     z
        ld      hl,l_clips
        call    step
        ld      hl,c_games_dir              ; c:/nxc/_games, if it is not there
        call    set_pa
        call    dir_exists_pa
        jr      nc,.there
        call    pa_at
        ld      a,'*'
        rst     8
        db      F_MKDIR
        jp      c,failed
.there:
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
        ld      hl,PA                       ; PB: the card's; PA: the release folder's
        ld      de,PB
        call    copy_text
        ld      hl,PC
        call    src_pa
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
        ld      hl,(clips_copied)
        ld      a,h
        or      l
        ld      hl,r_same
        jp      z,good
        ld      hl,r_copied
        jp      good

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
        ret     z
        ld      de,0
.rel:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        ret     z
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
