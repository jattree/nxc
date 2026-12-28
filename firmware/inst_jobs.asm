; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; INSTALL.NEX's three jobs, INSTALL, UPDATE and REMOVE, each as tools/setup_card.py does them, with the checks they
; share and the ends of each route. Part of install.asm.

; ---- INSTALL

job_install:
        call    clock_start
        ld      a,1
        ld      (job),a
        ld      hl,img_install
        call    job_screen
        ld      hl,t_intro
        call    wrap_print
        call    newline
        call    newline
        call    check_card
        call    check_files
        call    check_cfg
        call    check_folders
        call    newline
        call    load_record_checked

        xor     a                           ; the patches beside it
        ld      (copy_requested),a
        ld      hl,SRC                      ; opened from the card's top folder: its nxc/ is c:/nxc
        ld      ix,c_root
        call    same_text
        jr      z,.plan
        call    count_groups
        ld      a,h
        or      l
        jr      z,.plan
        push    hl
        call    newline
        ld      hl,t_offer1
        call    wrap_print
        pop     hl
        call    print_dec
        ld      hl,t_offer2
        call    wrap_print
        ld      hl,ask_copy
        call    ask
        ld      a,0
        rla
        ld      (copy_requested),a
        call    newline
.plan:  ld      hl,0
        ld      (need),hl
        ld      (need+2),hl
        ld      a,(copy_requested)
        or      a
        call    nz,plan_install
        jp      c,failed
        ld      hl,(need)                   ; the patches' own bytes: what their step has to do (preflight_update
        ld      (patch_need),hl             ; adds the clips' and the loader's to need)
        ld      hl,(need+2)
        ld      (patch_need+2),hl
        call    preflight_update
        jp      c,failed
        call    check_planned_room
        call    pair_library
        jp      c,failed

        xor     a                           ; the changes: first what an update over Wi-Fi left
        call    drop_update
        call    make_folders
        call    copy_loaders
        call    install_readme
        call    backup_cfg
        call    put_line
        call    put_menu
        call    newline
        ld      hl,t_done
        ld      a,(mn_plan)                 ; (NXC Games not in the main menu: the Browser alone)
        cp      MN_FULL
        jr      c,.done
        ld      hl,t_done_browser
.done:
        call    wrap_print
        call    newline
        call    newline
        ld      hl,t_update
        call    wrap_print
        call    newline

        ld      a,(copy_requested)
        or      a
        jr      nz,.copy
        ld      hl,t_not_copied
        call    say_line
        jr      .record
.copy:  call    install_patches
        jp      c,failed
.record:
        call    copy_clips                  ; the launcher's clips, as the loader: whether the patches came or not
        call    mark_install_record
        ld      hl,rel_id
        call    record_step
        call    library_save
        jp      c,failed
        jp      finish

; The number of the release's patch folders, in HL.
count_groups:
        ld      hl,0
        ld      (ent_i),hl
        ld      de,0
.group:
        call    group_next
        jr      c,.done
        ld      hl,(ent_i)
        inc     hl
        ld      (ent_i),hl
        ld      de,(grp_end)
        jr      .group
.done:
        ld      hl,(ent_i)
        ret

; Z if the group's folder (group_next's) is the launcher's games index, a folder whose name starts with '_', which is
; not a game. Keeps DE.
group_index:
        push    de
        call    group_name
        pop     de
        ld      a,(scan_name)
        cp      '_'
        ret

; Z if the F entry in EB is a folder whose name starts with '_'. Keeps DE.
eb_index:
        push    de
        ld      ix,EB+E_TEXT
        ld      de,PC
        call    heap_text
        pop     de
        ld      a,(PC)
        cp      '_'
        ret

; From R entry DE on, the next folder of patch files (RF_PATCH, the same folder hash), with what is in it marked:
; grp_first, grp_end (after its last). With A = RF_README too, nxc/README.txt is a folder of its own. Carry if none.
group_next:
        ld      a,RF_PATCH
group_next_a:
        ld      (grp_kinds),a
.find:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        scf
        ret     z
        ld      hl,rtab
        call    ent_at
        ret     c
        ld      a,(grp_kinds)
        and     (ix+E_FLAGS)
        jr      nz,.first
        inc     de
        jr      .find
.first:
        ld      (grp_first),de
        ld      l,(ix+E_FHASH)
        ld      h,(ix+E_FHASH+1)
        ld      (hash_want),hl
        ld      l,(ix+E_FHASH+2)
        ld      h,(ix+E_FHASH+3)
        ld      (hash_want+2),hl
.more:
        inc     de
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,.end
        ld      hl,rtab
        call    ent_at
        ret     c
        ld      a,(grp_kinds)
        and     (ix+E_FLAGS)
        jr      z,.end
        push    ix
        pop     hl
        push    de
        ld      de,E_FHASH
        add     hl,de
        ld      de,hash_want
        call    same4
        pop     de
        jr      z,.more
.end:
        ld      (grp_end),de
        or      a
        ret

; The group's folder name, from its first entry's path (nxc/FOLDER/NAME), into scan_name; grp_top 1 if it is
; c:/nxc itself (nxc/README.txt).
group_name:
        ld      de,(grp_first)
        ld      hl,rtab
        call    ent_load
        ret     c
        ld      ix,EB+E_TEXT
        ld      de,PC
        call    heap_text
        ld      hl,PC + 4                   ; past nxc/
        ld      de,scan_name
        xor     a
        ld      (grp_top),a
.char:
        ld      a,(hl)
        or      a
        jr      z,.top
        cp      '/'
        jr      z,.end
        ld      (de),a
        inc     hl
        inc     de
        jr      .char
.top:
        ld      a,1
        ld      (grp_top),a
        ld      de,scan_name
.end:
        xor     a
        ld      (de),a
        ret

; The group's F entry, found by its folder hash (in hash_want after group_next): grp_fold, $FFFF if the card has
; no such folder.
group_fold:
        ld      hl,$ffff
        ld      (grp_fold),hl
        ld      a,(grp_top)
        or      a
        ret     nz
        ld      de,(grp_first)
        ld      hl,rtab
        call    ent_at
        ret     c
        ld      l,(ix+E_FHASH)
        ld      h,(ix+E_FHASH+1)
        ld      (hash_want),hl
        ld      l,(ix+E_FHASH+2)
        ld      h,(ix+E_FHASH+3)
        ld      (hash_want+2),hl
        ld      hl,ftab
        ld      bc,(f_count)
        ld      de,0
        call    ent_find
        ccf
        ret     nc
        ld      (grp_fold),de
        or      a
        ret

; INSTALL's patch folders: each file of the release's copied unless the card has it already, the same (by the
; record, or by its CRC). The folders' results in the log. Carry and A if it fails.
install_patches:
        call    count_groups                ; the progress: bytes, and a folder's lookups each
        ld      b,h
        ld      c,l
        ld      hl,(patch_need)
        ld      de,(patch_need+2)
        ld      (sum32),hl
        ld      (sum32+2),de
        call    add_folder_costs
        call    progress_bytes_total
        ld      hl,t_copying
        call    progress_start
        ld      hl,0
        ld      (n_copied),hl
        ld      (n_updated),hl
        ld      (n_same),hl
        ld      de,0
.group:
        call    group_next
        jp      c,.done
        call    group_name
        ret     c
        ld      hl,scan_name
        call    step
        call    group_fold
        ret     c
        call    copy_group
        ret     c
        call    progress_folder
        ld      a,(grp_any)
        or      a
        ld      hl,n_same
        ld      de,r_same
        jr      z,.count
        ld      a,(grp_new)
        or      a
        ld      hl,n_updated
        ld      de,r_updated
        jr      z,.count
        ld      hl,n_copied
        ld      de,r_copied
.count:
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     bc
        ld      (hl),b
        dec     hl
        ld      (hl),c
        ex      de,hl
        call    good
        ld      de,(grp_end)
        jp      .group
.done:
        call    progress_end
        call    newline
        ld      hl,t_patches
        call    wrap_print
        ld      hl,(n_copied)
        call    print_dec
        ld      hl,t_copied
        call    wrap_print
        ld      hl,(n_updated)
        call    print_dec
        ld      hl,t_updated
        call    wrap_print
        ld      hl,(n_same)
        call    print_dec
        ld      hl,t_same
        call    wrap_print
        call    newline
        ld      hl,t_games
        call    wrap_print
        call    newline
        ld      a,1
        ld      (patches_done),a
        or      a
        ret

; sum32 += BC folders' FOLDER_COST.
add_folder_costs:
.one:
        ld      a,b
        or      c
        ret     z
        push    bc
        ld      hl,(sum32)
        ld      de,FOLDER_COST & $ffff
        add     hl,de
        ld      (sum32),hl
        ld      hl,(sum32+2)
        ld      de,FOLDER_COST >> 16
        adc     hl,de
        ld      (sum32+2),hl
        pop     bc
        dec     bc
        jr      .one

; A folder done: its FOLDER_COST more in the progress.
progress_folder:
        ld      hl,(prog_done)
        ld      de,FOLDER_COST & $ffff
        add     hl,de
        ld      (prog_done),hl
        ld      hl,(prog_done+2)
        ld      de,FOLDER_COST >> 16
        adc     hl,de
        ld      (prog_done+2),hl
        jp      prog_draw

; Identify copies once while the source and destination can still be refused.
plan_install:
        xor     a
        call    scan_top
        ret     c
        ld      de,0
.group: call    group_next
        jr      c,.end
        call    group_name
        ret     c
        call    group_fold
        ret     c
        ld      hl,(grp_fold)
        inc     hl
        ld      a,h
        or      l
        jr      z,.decide
        call    list_group_folder
        ret     c
.decide:
        call    decide_install
        ret     c
        ld      de,(grp_end)
        jr      .group
.end:   or      a
        ret

; Z if the record lists EB's path with EB's CRC and size.
recorded_same:
        ld      hl,(EB+E_HASH)
        ld      (hash_want),hl
        ld      hl,(EB+E_HASH+2)
        ld      (hash_want+2),hl
        ld      hl,itab
        ld      bc,(i_count)
        ld      de,0
        call    ent_find
        jr      c,.no
        ld      hl,itab
        call    ent_at
        jr      c,.no
        call    eb_size_is_ix
        ret     nz
        push    ix
        pop     hl
        ld      de,E_CRC
        add     hl,de
        ld      de,EB+E_CRC
        jp      same4
.no:
        or      1
        ret

; Lists the card's folder of the group (scan_name, in c:/nxc): each of its files the group has gets RF_SEEN and its
; size in E_OSIZE. Carry if it fails.
list_group_folder:
        ld      hl,c_nxc_slash
        call    set_pb
        ld      hl,scan_name
        call    copy_text
        call    pb_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        ret     c
        ld      (dir2),a
.entry:
        ld      a,(dir2)
        ld      ix,DIR2
        rst     8
        db      F_READDIR
        jr      c,.fail
        or      a
        jr      z,.done
        ld      a,(DIR2)
        and     FAT_DIR
        jr      nz,.entry
        ld      de,PC                       ; its hash: nxc/FOLDER/NAME
        ld      hl,k_nxc_slash
        call    copy_text
        ld      hl,scan_name
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIR2+1
        call    copy_text                   ; HL after the name: the date, then the size
        ld      de,4
        add     hl,de
        ld      (ent_size_at),hl
        ld      hl,PC
        call    hash_text
        ld      hl,rtab
        ld      de,(grp_first)
        ld      bc,(grp_end)
        call    ent_find
        jr      c,.entry
        ld      hl,rtab
        call    ent_at
        jr      c,.fail
        ld      a,(ix+E_FLAGS)
        or      RF_SEEN
        ld      (ix+E_FLAGS),a
        ld      hl,(ent_size_at)
        ld      a,(hl)
        ld      (ix+E_OSIZE),a
        inc     hl
        ld      a,(hl)
        ld      (ix+E_OSIZE+1),a
        inc     hl
        ld      a,(hl)
        ld      (ix+E_OSIZE+2),a
        inc     hl
        ld      a,(hl)
        ld      (ix+E_OSIZE+3),a
        jr      .entry
.done:
        ld      a,(dir2)
        rst     8
        db      F_CLOSE
        or      a
        ret
.fail:
        push    af
        ld      a,(dir2)
        rst     8
        db      F_CLOSE
        pop     af
        scf
        ret

; INSTALL: each file of the group RF_ADD (not there) or RF_REP (there but not the same), or neither.
decide_install:
        ld      de,(grp_first)
.entry:
        ld      hl,(grp_end)
        or      a
        sbc     hl,de
        ret     z
        push    de
        ld      hl,rtab
        call    ent_load
        jp      c,.fail
        ld      a,(EB+E_FLAGS)
        and     RF_SEEN
        ld      a,RF_ADD
        jr      z,.mark
        ld      hl,EB+E_OSIZE               ; the card's size
        ld      de,EB+E_SIZE
        call    same4
        ld      a,RF_REP
        jr      nz,.mark
        call    recorded_same
        ld      a,0
        jr      z,.mark
        ld      hl,c_drive                  ; its CRC, read from the card
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    progress_name_pa
        call    crc_file_pa
        jr      c,.fail
        ld      hl,crc_val
        ld      de,EB+E_CRC
        call    same4
        ld      a,0
        jr      z,.mark
        ld      a,RF_REP
.mark:  cp      RF_REP
        jr      nz,.cost
        call    find_in_record
        jr      c,.replace
        push    ix
        pop     hl
        ld      de,E_CRC
        add     hl,de
        ld      de,EB+E_OCRC
        ld      bc,4
        ldir
        ld      hl,c_drive
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    crc_file_pa
        jr      c,.fail
        ld      hl,EB+E_OCRC
        ld      de,crc_val
        call    same4
        jr      z,.replace
        ld      hl,t_changed_file
        call    wrap_print
        ld      hl,PA
        call    wrap_print
        jp      restart
.replace:ld     a,RF_REP
.cost:
        or      a
        jr      z,.keep
        push    af
        call    add_need
        pop     af
.keep:  ld      hl,EB+E_FLAGS
        or      (hl)
        ld      (hl),a
        pop     de
        push    de
        ld      hl,rtab
        call    ent_store
        pop     de
        ret     c
        inc     de
        jp      .entry
.fail:
        pop     de
        scf
        ret

; Copies the group's files marked RF_ADD or RF_REP, GROUP_MAX at a time: those opened in the release's folder first,
; then each written in the card's, so that each folder is made current once. The folder is made first if the card
; has none (grp_fold $FFFF, but not c:/nxc itself). grp_any: 1 if anything was copied; grp_new: 1 if the folder was
; made. Carry and A if it fails.
copy_group:
        xor     a
        ld      (grp_any),a
        ld      (grp_new),a
        ld      de,(grp_first)
.batch:
        xor     a
        ld      (grp_n),a
        ld      ix,grp_files
.collect:
        ld      hl,(grp_end)
        or      a
        sbc     hl,de
        jr      z,.write
        push    ix
        ld      hl,rtab
        call    ent_at
        ld      a,(ix+E_FLAGS)
        pop     ix
        jp      c,.close_all
        and     RF_ADD | RF_REP
        jr      z,.skip
        push    de                          ; open its source: SRC and its path
        push    ix
        ld      hl,rtab
        call    ent_load
        ld      hl,SRC
        ld      de,PA
        call    copy_text
        ld      ix,EB+E_TEXT
        call    heap_text
        call    open_source
        pop     ix
        pop     de
        call    c,error_source_pa
        jp      c,.close_all
        ld      hl,STATBUF+7                ; the size its list gives?
        push    de
        ld      de,EB+E_SIZE
        call    same4
        pop     de
        ld      a,ERR_DAMAGED
        jr      z,.sized
        call    close_source
        ld      a,ERR_DAMAGED
        call    error_source_pa
        jp      .close_all_a
.sized:
        ld      (ix+0),e
        ld      (ix+1),d
        ld      a,(handle2)
        ld      (ix+2),a
        inc     ix
        inc     ix
        inc     ix
        ld      hl,grp_n
        inc     (hl)
        ld      a,(hl)
        inc     de
        cp      GROUP_MAX
        jr      nz,.collect
        jr      .write
.skip:
        inc     de
        jr      .collect
.write:
        ld      (grp_next),de
        ld      a,(grp_n)
        or      a
        ret     z                           ; nothing more
        ld      a,(grp_new)                 ; the folder, if missing
        or      a
        jr      nz,.files
        ld      a,(grp_top)
        or      a
        jr      nz,.files
        ld      hl,(grp_fold)
        inc     hl
        ld      a,h
        or      l
        jr      nz,.files
        ld      hl,c_nxc_slash
        call    set_pb
        ld      hl,scan_name
        call    copy_text
        call    pb_at
        ld      a,'*'
        rst     8
        db      F_MKDIR
        jr      nc,.made
        cp      ERR_EXISTS
        jr      z,.made
        call    error_mkdir_pb
        jp      .close_all_a
.made:
        ld      a,1
        ld      (grp_new),a
.files:
        ld      ix,grp_files
.file:
        ld      a,(grp_n)
        or      a
        jr      z,.next_batch
        dec     a
        ld      (grp_n),a
        ld      e,(ix+0)
        ld      d,(ix+1)
        ld      a,(ix+2)
        ld      (handle2),a
        push    ix
        ld      hl,rtab
        call    ent_load
        ld      hl,c_drive                  ; PB: c:/ and its path
        call    set_pb
        ld      ix,EB+E_TEXT
        call    heap_text
        ld      hl,PB
        call    set_pa_from
        call    progress_name_pa
        ld      hl,(EB+E_SIZE)              ; its length, for cutting a file written over
        ld      (STATBUF+7),hl
        ld      hl,(EB+E_SIZE+2)
        ld      (STATBUF+9),hl
        xor     a
        ld      (dst_had),a
        ld      a,(EB+E_FLAGS)
        and     RF_REP
        jr      z,.open
        call    stat_pb                     ; there: written over, its attributes kept
        jr      c,.open
        ld      a,1
        ld      (dst_had),a
        ld      a,(STAT2+2)
        ld      (dst_attr),a
.open:
        call    copy_open
        pop     ix
        call    c,error_copy_pb
        jr      c,.close_rest
        ld      a,1
        ld      (grp_any),a
        inc     ix
        inc     ix
        inc     ix
        jr      .file
.next_batch:
        ld      de,(grp_next)
        jp      .batch
.close_rest:                                ; this one is closed; the rest of the batch
        push    af
        inc     ix
        inc     ix
        inc     ix
        jr      .closing
.close_all:                                 ; carry: those collected, closed
.close_all_a:
        push    af
        ld      ix,grp_files
.closing:
        ld      a,(grp_n)
        or      a
        jr      z,.closed
        dec     a
        ld      (grp_n),a
        ld      a,(ix+2)
        call    close_a
        inc     ix
        inc     ix
        inc     ix
        jr      .closing
.closed:
        pop     af
        scf
        ret

; PA = the text at HL (for the progress's name).
set_pa_from:
        ld      de,PA
        jp      copy_text

; INSTALL's record: the loader and its hand-off; README.txt if it was copied, or the record has it at its size, or
; it is the release's; the patch files if they were copied, or else as the record has them; then the record's other
; files, as they were.
mark_install_record:
        ld      de,0
.entry:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jp      z,.others
        push    de
        ld      hl,rtab
        call    ent_load
        jp      c,.fail
        ld      a,(EB+E_FLAGS)
        and     ~RF_OUT
        ld      (EB+E_FLAGS),a
        ld      c,a
        and     RF_LOADER
        jr      nz,.release
        ld      a,c
        and     RF_README
        jr      nz,.readme
        ld      a,c
        and     RF_PATCH
        jr      z,.store
        ld      a,(patches_done)
        or      a
        jr      nz,.release
        jr      .as_recorded
.readme:
        ld      a,(readme_copied)
        or      a
        jr      nz,.release
        ld      a,(readme_there)
        or      a
        jr      z,.store
        call    find_in_record              ; the record's, at the size the card has
        jr      c,.readme_crc
        ld      hl,readme_size
        push    ix
        pop     de
        push    de
        ex      de,hl
        ld      bc,E_SIZE
        add     hl,bc
        ex      de,hl
        call    same4
        pop     ix
        jr      z,.from_record
.readme_crc:
        ld      hl,readme_size              ; or the release's, if it is that
        ld      de,EB+E_SIZE
        call    same4
        jr      nz,.store
        ld      hl,c_readme
        call    set_pa
        call    crc_file_pa
        jr      c,.store
        ld      hl,crc_val
        ld      de,EB+E_CRC
        call    same4
        jr      nz,.store
        jr      .release
.as_recorded:
        call    find_in_record
        jr      c,.store
.from_record:
        call    out_from_ix
        jr      .store
.release:
        call    out_from_release
.store:
        pop     de
        push    de
        ld      hl,rtab
        call    ent_store
        jr      c,.fail
        pop     de
        inc     de
        jp      .entry
.fail:
        pop     de
        ret
.others:
        jp      mark_record_others

; EB marked to be in the record with its own CRC and size.
out_from_release:
        ld      hl,(EB+E_CRC)
        ld      (EB+E_OCRC),hl
        ld      hl,(EB+E_CRC+2)
        ld      (EB+E_OCRC+2),hl
        ld      hl,(EB+E_SIZE)
        ld      (EB+E_OSIZE),hl
        ld      hl,(EB+E_SIZE+2)
        ld      (EB+E_OSIZE+2),hl
        ld      a,(EB+E_FLAGS)
        or      RF_OUT
        ld      (EB+E_FLAGS),a
        ret

; EB marked to be in the record with the CRC and size of the record's entry at IX.
out_from_ix:
        ld      a,(ix+E_CRC)
        ld      (EB+E_OCRC),a
        ld      a,(ix+E_CRC+1)
        ld      (EB+E_OCRC+1),a
        ld      a,(ix+E_CRC+2)
        ld      (EB+E_OCRC+2),a
        ld      a,(ix+E_CRC+3)
        ld      (EB+E_OCRC+3),a
        ld      a,(ix+E_SIZE)
        ld      (EB+E_OSIZE),a
        ld      a,(ix+E_SIZE+1)
        ld      (EB+E_OSIZE+1),a
        ld      a,(ix+E_SIZE+2)
        ld      (EB+E_OSIZE+2),a
        ld      a,(ix+E_SIZE+3)
        ld      (EB+E_OSIZE+3),a
        ld      a,(EB+E_FLAGS)
        or      RF_OUT
        ld      (EB+E_FLAGS),a
        ret

; The record's entry for EB's path: IX on it, mapped. Carry if the record has none.
find_in_record:
        ld      hl,(EB+E_HASH)
        ld      (hash_want),hl
        ld      hl,(EB+E_HASH+2)
        ld      (hash_want+2),hl
        ld      hl,itab
        ld      bc,(i_count)
        ld      de,0
        call    ent_find
        ret     c
        ld      hl,itab
        jp      ent_at

; The record's entries whose paths the release does not have: IF_OUT, to be kept as they are.
mark_record_others:
        ld      de,0
.entry:
        ld      hl,(i_count)
        or      a
        sbc     hl,de
        ret     z
        push    de
        ld      hl,itab
        call    ent_load
        jr      c,.fail
        ld      hl,(EB+E_HASH)
        ld      (hash_want),hl
        ld      hl,(EB+E_HASH+2)
        ld      (hash_want+2),hl
        ld      hl,rtab
        ld      bc,(r_count)
        ld      de,0
        call    ent_find
        ld      a,(EB+E_FLAGS)
        res     3,a                         ; (~IF_OUT, keeping ent_find's carry)
        ASSERT  IF_OUT == 1 << 3
        jr      nc,.flag
        bit     1,a                         ; IF_GONE: the loader's old name, never kept
        jr      nz,.flag
        or      IF_OUT
.flag:
        ld      (EB+E_FLAGS),a
        pop     de
        push    de
        ld      hl,itab
        call    ent_store
        jr      c,.fail
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        scf
        ret

; "Record": writes it (rec_id_ptr = HL, the id for its first line) unless the one there is the same.
record_step:
        ld      (rec_id_ptr),hl
        ld      hl,l_record
        call    step
        call    write_record
        jp      c,failed
        or      a
        ld      hl,r_same
        jr      z,.said
        ld      a,(inst_have)
        or      a
        ld      hl,r_made
        jr      z,.said
        ld      hl,r_updated
.said:
        jp      good

; ---- UPDATE

job_update:
        call    clock_start
        ld      a,2
        ld      (job),a
        ld      hl,img_update
        call    job_screen
        ld      hl,t_update_intro
        call    wrap_print
        call    newline
        call    newline
        call    check_card
        call    check_files
        call    check_cfg
        call    check_folders
        ld      hl,l_installed              ; nxc on the card already?
        call    step
        ld      hl,c_nexclash
        call    set_pa
        call    stat_pa
        jr      nc,.installed
        ld      hl,c_loader_old             ; (or under its old name)
        call    set_pa
        call    stat_pa
        jr      nc,.installed
        ld      hl,r_no
        ld      de,m_not_installed
        jp      refuse
.installed:
        ld      hl,r_ok
        call    good
        call    load_record_checked
        call    scan_step                   ; the card's patch files, and whose they are
        call    plan_update
        jp      c,failed
        call    preflight_update
        jp      c,failed
        call    check_planned_room
        call    pair_library
        jp      c,failed
        call    newline

        xor     a                           ; the changes: first what an update over Wi-Fi left
        call    drop_update
        call    make_folders
        call    copy_loaders
        call    backup_cfg
        call    put_line
        call    put_menu
        call    update_patches
        jp      c,failed
        xor     a                           ; the launcher's clips: those the release no longer has, then its own
        call    drop_clips
        jp      c,failed
        call    copy_clips
        call    update_cache                ; the loader's build cache, if the loader or a patch changed
        call    mark_update_record
        ld      hl,rel_id
        call    record_step
        call    write_news
        jp      c,failed
        call    newline
        call    library_save
        jp      c,failed
        call    update_summary
        call    say_done
        jp      restart

check_planned_room:
        ld      hl,l_room
        call    step
        call    room_for_need
        jr      nc,.room
        ld      hl,r_no
        ld      de,m_full
        jp      refuse
.room:
        ld      hl,r_ok
        call    good
        ret

; REMOVE of the patches too, before it deletes anything: a card with so many files that the memory may not hold their
; list (SCAN_AHEAD in the record) has it made once now, to stop here if it does not. The list proper is made after the
; launcher's own files are gone, in the same pages: the text of this one is dropped.
SCAN_AHEAD      equ 1024
scan_ahead:
        ld      a,(del_patches)
        or      a
        ret     z
        ld      hl,(i_count)
        ld      de,SCAN_AHEAD
        or      a
        sbc     hl,de
        ret     c
        ld      hl,(heap_top)
        push    hl
        ld      a,(heap_top+2)
        push    af
        ld      hl,l_scan_ahead
        call    step
        call    scan_listed
        call    progress_end
        call    prog_clear
        ld      hl,0
        ld      (c_count),hl
        ld      (f_count),hl
        pop     af
        ld      (heap_top+2),a
        pop     hl
        ld      (heap_top),hl
        ld      hl,r_ok
        jp      good

; "Patch files": c:/nxc read, every file in it, and each marked nxc's or not, with the progress.
scan_step:
        ld      hl,l_scan
        call    step
        call    scan_listed
        call    own_card
        jp      c,failed
        call    progress_end
        call    prog_clear
        call    count_owned                 ; "N found": nxc's files on the card
        call    print_dec
        ld      hl,r_found
        jp      good

scan_listed:
        ld      hl,1
        ld      (prog_total),hl
        dec     hl
        ld      (prog_total+2),hl
        ld      hl,t_checking
        call    progress_start
        call    scan_card
        ret     nc
        jp      failed

; HL: the number of card files that are nxc's.
count_owned:
        ld      hl,0
        ld      (ent_i),hl
        ld      de,0
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        jr      z,.done
        ld      hl,ctab
        call    ent_at
        jr      c,.done
        ld      a,(ix+E_FLAGS)
        and     CF_OURS
        jr      z,.next
        ld      hl,(ent_i)
        inc     hl
        ld      (ent_i),hl
.next:
        inc     de
        jr      .entry
.done:
        ld      hl,(ent_i)
        ret

; UPDATE's plan. Each release file in nxc/: RF_ADD if the card has none there, RF_REP if it has nxc's of another
; CRC or size, nothing if it has nxc's the same or one of the player's (left alone). Each card file of nxc's that the
; release has no file at is CF_DEL. The F entries count what goes, comes and was there; need is what will be
; written. Carry if it fails.
plan_update:
        ld      hl,0
        ld      (need),hl
        ld      (need+2),hl
        call    count_before                ; F_BEFORE: nxc's files in each folder
        ret     c
        ld      de,0
.release:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,.card
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     RF_PATCH | RF_README
        jr      z,.store
        call    plan_release_file
        jr      c,.fail
.store:
        pop     de
        push    de
        ld      hl,rtab
        call    ent_store
        jr      c,.fail
        pop     de
        inc     de
        jr      .release
.fail:
        pop     de
        scf
        ret
.card:
        ld      de,0                        ; the card's files of nxc's that the release has not
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        ret     z
        push    de
        ld      hl,ctab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     CF_OURS | CF_WANT
        cp      CF_OURS
        jr      nz,.keep
        ld      a,(EB+E_FLAGS)
        or      CF_DEL
        ld      (EB+E_FLAGS),a
        ld      hl,F_DEL
        call    fold_count
        jr      c,.fail
.keep:
        pop     de
        push    de
        ld      hl,ctab
        call    ent_store
        jr      c,.fail
        pop     de
        inc     de
        jr      .entry

; EB, a release file: what UPDATE does with it.
plan_release_file:
        ld      hl,(EB+E_HASH)
        ld      (hash_want),hl
        ld      hl,(EB+E_HASH+2)
        ld      (hash_want+2),hl
        call    rel_fold                    ; its folder's F entry, in E_FOLD
        ret     c
        ld      hl,ctab
        ld      bc,(c_count)
        ld      de,0
        call    ent_find
        jr      nc,.there
        ld      a,(EB+E_FLAGS)              ; not there: new
        or      RF_ADD
        ld      (EB+E_FLAGS),a
        call    add_need
        ld      de,(EB+E_FOLD)              ; one more in its folder
        ld      a,d
        and     e
        inc     a
        ret     z
        ld      hl,ftab
        call    ent_at
        ret     c
        ld      l,(ix+F_ADD)
        ld      h,(ix+F_ADD+1)
        inc     hl
        ld      (ix+F_ADD),l
        ld      (ix+F_ADD+1),h
        or      a
        ret
.there:
        ld      hl,ctab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        or      CF_WANT
        ld      (ix+E_FLAGS),a
        and     CF_OURS
        ret     z                           ; the player's: left alone
        push    ix                          ; nxc's: the same?
        pop     hl
        ld      de,E_OCRC
        add     hl,de
        ld      de,EB+E_CRC
        call    same4
        jr      nz,.replace
        call    eb_size_is_ix
        jr      nz,.replace
        ld      a,(EB+E_FLAGS)              ; the same: kept, and recorded
        or      RF_SEEN
        ld      (EB+E_FLAGS),a
        or      a
        ret
.replace:
        ld      a,(EB+E_FLAGS)
        or      RF_REP
        ld      (EB+E_FLAGS),a
        ld      a,(ix+E_FOLD)               ; its folder changed
        ld      e,a
        ld      a,(ix+E_FOLD+1)
        ld      d,a
        and     e
        inc     a
        jr      z,add_need
        push    de
        ld      hl,ftab
        call    ent_at
        pop     de
        ret     c
        ld      a,(ix+E_FLAGS)
        or      FF_TOUCHED
        ld      (ix+E_FLAGS),a
add_need:                                   ; need += EB's size
        ld      hl,(need)
        ld      bc,(EB+E_SIZE)
        add     hl,bc
        ld      (need),hl
        ld      hl,(need+2)
        ld      bc,(EB+E_SIZE+2)
        adc     hl,bc
        ld      (need+2),hl
        or      a
        ret

; EB's E_FOLD: the F entry of its folder, by its folder hash ($FFFF if none, or nxc/README.txt).
rel_fold:
        ld      hl,$ffff
        ld      (EB+E_FOLD),hl
        ld      a,(EB+E_FLAGS)
        and     RF_PATCH
        ret     z
        ld      hl,(hash_want)              ; (kept)
        push    hl
        ld      hl,(hash_want+2)
        push    hl
        ld      hl,(EB+E_FHASH)
        ld      (hash_want),hl
        ld      hl,(EB+E_FHASH+2)
        ld      (hash_want+2),hl
        ld      hl,ftab
        ld      bc,(f_count)
        ld      de,0
        call    ent_find
        jr      c,.none
        ld      (EB+E_FOLD),de
.none:
        pop     hl
        ld      (hash_want+2),hl
        pop     hl
        ld      (hash_want),hl
        or      a
        ret

; F_BEFORE of each folder: its files of nxc's.
count_before:
        ld      de,0
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        ret     z
        push    de
        ld      hl,ctab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     CF_OURS
        jr      z,.next
        ld      hl,F_BEFORE
        call    fold_count
        jr      c,.fail
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        scf
        ret

; One more in the counter at offset HL of EB's folder's F entry (none if EB is in c:/nxc itself).
fold_count:
        ld      de,(EB+E_FOLD)
        ld      a,d
        and     e
        inc     a
        ret     z
        push    hl
        ld      hl,ftab
        call    ent_at
        pop     bc
        ret     c
        push    ix
        pop     hl
        add     hl,bc
        inc     (hl)
        ret     nz
        inc     hl
        inc     (hl)
        or      a
        ret

; UPDATE's changes in c:/nxc: nxc's files the release has not deleted, then each folder's new and changed files
; copied, then the folders left empty deleted, with the progress over all of it. Carry and A if it fails.
update_patches:
        ld      hl,(need)                   ; the progress: bytes, and a folder's worth for each folder touched
        ld      (sum32),hl
        ld      hl,(need+2)
        ld      (sum32+2),hl
        call    count_changed_groups
        ld      b,h
        ld      c,l
        call    add_folder_costs
        call    progress_bytes_total
        ld      hl,t_updating
        call    progress_start
        ld      hl,0
        ld      (cnt_deleted),hl
        ld      de,0
.delete:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        jr      z,.copy
        push    de
        ld      hl,ctab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     CF_DEL
        jr      z,.kept
        ld      hl,c_drive
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    progress_name_pa
        call    remove_pa
        call    c,error_delete_pa
        jr      c,.fail
        ld      hl,(cnt_deleted)
        inc     hl
        ld      (cnt_deleted),hl
.kept:
        pop     de
        inc     de
        jr      .delete
.fail:
        pop     de
        scf
        ret
.copy:
        ld      de,0
.group:
        ld      a,RF_PATCH | RF_README
        call    group_next_a
        jr      c,.folders
        call    group_name
        ret     c
        call    group_fold_from_entry
        call    copy_group
        ret     c
        ld      a,(grp_any)
        or      a
        call    nz,progress_folder
        ld      de,(grp_end)
        jr      .group
.folders:
        call    remove_empty_folders
        ret     c
        call    progress_end
        jp      prog_clear                  ; (so that it does not stay up over the steps after it)

; HL: how many of the release's folders (and nxc/README.txt) have a file to copy, RF_ADD or RF_REP.
count_changed_groups:
        ld      hl,0
        ld      (ent_i),hl
        ld      de,0
.group:
        ld      a,RF_PATCH | RF_README
        call    group_next_a
        jr      c,.done
        ld      de,(grp_first)
.entry:
        ld      hl,(grp_end)
        or      a
        sbc     hl,de
        jr      z,.next
        ld      hl,rtab
        call    ent_at
        jr      c,.done
        ld      a,(ix+E_FLAGS)
        and     RF_ADD | RF_REP
        jr      nz,.changed
        inc     de
        jr      .entry
.changed:
        ld      hl,(ent_i)
        inc     hl
        ld      (ent_i),hl
.next:
        ld      de,(grp_end)
        jr      .group
.done:
        ld      hl,(ent_i)
        ret

; grp_fold: the E_FOLD of the group's first entry (UPDATE's plan found it).
group_fold_from_entry:
        ld      de,(grp_first)
        ld      hl,rtab
        call    ent_at
        ret     c
        ld      l,(ix+E_FOLD)
        ld      h,(ix+E_FOLD+1)
        ld      (grp_fold),hl
        ret

; Deletes each folder in c:/nxc something was deleted from that holds nothing now: F_COUNT - F_DEL + F_ADD = 0.
; cnt_folders: how many. Carry and A if one cannot be deleted.
remove_empty_folders:
        ld      hl,0
        ld      (cnt_folders),hl
        ld      de,0
.entry:
        ld      hl,(f_count)
        or      a
        sbc     hl,de
        ret     z
        push    de
        ld      hl,ftab
        call    ent_load
        jr      c,.fail
        ld      hl,(EB+F_DEL)
        ld      a,h
        or      l
        jr      z,.next
        ld      hl,(EB+F_COUNT)
        ld      bc,(EB+F_DEL)
        or      a
        sbc     hl,bc
        ld      bc,(EB+F_ADD)
        add     hl,bc
        ld      a,h
        or      l
        jr      nz,.next
        ld      ix,EB+E_TEXT                ; c:/nxc/NAME
        ld      de,scan_name
        call    heap_text
        ld      hl,c_nxc_slash
        call    set_pb
        ld      hl,scan_name
        call    copy_text
        call    pb_at
        ld      a,'*'
        rst     8
        db      F_RMDIR
        call    c,error_delete_pb
        jr      c,.fail
        call    cwd_forget
        ld      hl,(cnt_folders)
        inc     hl
        ld      (cnt_folders),hl
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        scf
        ret

; UPDATE's record: the loader and its hand-off, and each release file in nxc/ that is nxc's on the card now (kept,
; replaced or new); nothing else.
mark_update_record:
        ld      de,0
.entry:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,.others
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     ~RF_OUT
        ld      (EB+E_FLAGS),a
        and     RF_LOADER | RF_ADD | RF_REP | RF_SEEN
        call    nz,out_from_release
        pop     de
        push    de
        ld      hl,rtab
        call    ent_store
        jr      c,.fail
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        scf
        ret
.others:
        ld      de,0                        ; none of the record's own
.rec:
        ld      hl,(i_count)
        or      a
        sbc     hl,de
        ret     z
        ld      hl,itab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     ~IF_OUT
        ld      (ix+E_FLAGS),a
        inc     de
        jr      .rec

; New, updated and removed games, and the files left alone.
update_summary:
        ld      hl,0
        ld      (cnt_new),hl
        ld      (cnt_updated),hl
        ld      (cnt_removed),hl
        ld      de,0
.fold:
        ld      hl,(f_count)
        or      a
        sbc     hl,de
        jr      z,.groups
        push    de
        ld      hl,ftab
        call    ent_load
        pop     de
        ret     c
        inc     de
        call    eb_index                    ; (the games index's folder is not a game)
        jr      z,.fold
        ld      hl,(EB+F_BEFORE)            ; after = before - deleted + added
        ld      bc,(EB+F_DEL)
        or      a
        sbc     hl,bc
        ld      bc,(EB+F_ADD)
        add     hl,bc
        ld      b,h
        ld      c,l
        ld      hl,(EB+F_BEFORE)
        ld      a,h
        or      l
        jr      nz,.before
        ld      a,b                         ; none before: new if some after
        or      c
        jr      z,.fold
        ld      hl,cnt_new
        call    inc16
        jr      .fold
.before:
        ld      a,b
        or      c
        jr      nz,.after
        ld      hl,cnt_removed
        call    inc16
        jr      .fold
.after:
        ld      hl,(EB+F_DEL)               ; changed?
        ld      a,h
        or      l
        ld      hl,(EB+F_ADD)
        or      h
        or      l
        ld      c,a
        ld      a,(EB+E_FLAGS)
        and     FF_TOUCHED
        or      c
        jr      z,.fold
        ld      hl,cnt_updated
        call    inc16
        jr      .fold
.groups:
        ld      de,0                        ; new folders: a group with no F entry and something new
.group:
        call    group_next
        jr      c,.print
        call    group_fold_from_entry
        ld      hl,(grp_fold)
        inc     hl
        ld      a,h
        or      l
        jr      nz,.next_group
        call    group_index
        jr      z,.next_group
        ld      hl,cnt_new
        call    inc16
.next_group:
        ld      de,(grp_end)
        jr      .group
.print:
        call    count_left
        call    fresh_line                  ; what became of the loader, first: "Loader: updated" or "up to date"
        ld      hl,t_loader
        call    wrap_print
        ld      a,ATTR_GOOD
        ld      (cur_attr),a
        ld      hl,r_updated
        ld      a,(loader_copied)
        or      a
        jr      nz,.loader
        ld      hl,r_same
.loader:
        call    wrap_print
        call    fresh_line                  ; and the launcher's
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ld      hl,t_launcher
        call    wrap_print
        ld      a,ATTR_GOOD
        ld      (cur_attr),a
        ld      hl,r_updated
        ld      a,(launcher_copied)
        or      a
        jr      nz,.launcher
        ld      hl,r_same
.launcher:
        call    wrap_print
        ld      a,(r_clips)                 ; and the clips', if the release has any
        or      a
        jr      z,.no_clips
        call    fresh_line
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ld      hl,t_clips
        call    wrap_print
        ld      a,ATTR_GOOD
        ld      (cur_attr),a
        ld      hl,(clips_copied)
        ld      a,h
        or      l
        ld      hl,r_updated
        jr      nz,.clips
        ld      hl,r_same
.clips:
        call    wrap_print
.no_clips:
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ld      hl,t_new_games
        ld      de,(cnt_new)
        call    say_count
        ld      hl,t_updated_games
        ld      de,(cnt_updated)
        call    say_count
        ld      hl,t_removed_games
        ld      de,(cnt_removed)
        call    say_count
        ld      hl,t_left_alone
        ld      de,(cnt_left)
        call    say_count
        ld      hl,t_left_alone2
        call    wrap_print
        jp      newline

inc16:
        inc     (hl)
        ret     nz
        inc     hl
        inc     (hl)
        ret

; HL: a label, DE: a number: "label N" on a line of its own, the number in lime.
say_count:
        push    de
        call    fresh_line
        call    wrap_print
        ld      a,ATTR_GOOD
        ld      (cur_attr),a
        pop     hl
        call    print_dec
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ret

; cnt_left: the card files that are not nxc's.
count_left:
        ld      hl,0
        ld      (cnt_left),hl
        ld      de,0
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        ret     z
        ld      hl,ctab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     CF_OURS
        jr      nz,.next
        ld      hl,cnt_left
        call    inc16
.next:
        inc     de
        jr      .entry

; ---- REMOVE

job_remove:
        call    clock_start
        ld      a,3
        ld      (job),a
        ld      hl,img_remove
        call    job_screen
        ld      hl,t_remove_intro
        call    wrap_print
        call    newline
        call    newline
        ld      hl,t_ask_remove             ; asked once more, the pad's bar on No: back to the menu
        call    wrap_print
        ld      hl,ask_remove
        call    ask
        jp      nc,menu
        call    newline
        call    newline
        ld      hl,t_ask_patches
        call    wrap_print
        ld      hl,ask_patches
        call    ask
        ld      a,0
        rla
        ld      (del_patches),a
        call    newline
        ld      hl,r_yes
        or      a
        jr      nz,.answer
        ld      hl,r_keep
.answer:
        call    say_line
        call    newline
        call    check_card
        ld      hl,l_lists                  ; the release's lists, to know nxc's files by
        call    step
        call    release_checked
        jp      c,list_refused
        ld      hl,r_ok
        call    good
        call    check_cfg_remove
        call    load_record_checked
        call    check_plan                  ; (an update over Wi-Fi cut short: the launcher's to finish)
        call    scan_ahead
        ld      a,1                         ; c:/nxcupd and the update's temporary names, as the launcher goes
        call    drop_update
        call    remove_clips                ; the launcher's clips, as the loader: whether the patches go or not
        call    drop_cache                  ; the loader's build cache, the same
        call    drop_lists                  ; the launcher's favourites and recently played, the same
        ld      a,(del_patches)
        or      a
        call    nz,scan_step
        call    newline

        ld      hl,l_line                   ; the changes: the line
        call    step
        ld      a,(cfg_plan)
        or      a
        ld      hl,r_not_there
        jr      z,.lined
        call    write_cfg
        jp      c,failed
        ld      hl,r_taken_out
.lined:
        call    good
        call    take_menu
        ld      hl,l_nexclash               ; the loader and its hand-off
        ld      de,c_nexclash
        call    delete_step
        ld      hl,c_loader_old             ; (and the loader under its old name)
        call    set_pa
        call    remove_pa
        jp      c,failed
        ld      hl,l_hand
        ld      de,c_hand
        call    delete_step
        ld      hl,l_launcher
        ld      de,c_launcher
        call    delete_step
        call    remove_backup
        ld      a,(del_patches)
        or      a
        jr      z,.keep
        call    remove_patches
        jp      c,failed
        jr      .said
.keep:
        ld      a,(inst_have)               ; the patches stay: the record without the loader
        or      a
        jr      z,.said
        call    mark_remove_record
        ld      hl,inst_id
        call    record_step
.said:
        call    library_forget
        jp      c,failed
        call    newline
        ld      hl,t_removed
        call    say_line
        ld      a,(del_patches)
        or      a
        jr      z,.finish
        ld      hl,t_deleted_files
        ld      de,(cnt_deleted)
        call    say_count
        ld      hl,t_deleted_games
        ld      de,(cnt_removed)
        call    say_count
        call    count_left
        ld      hl,t_left_alone
        ld      de,(cnt_left)
        call    say_count
        ld      hl,t_left_alone2
        call    wrap_print
        call    newline
.finish:
        jp      finish_removed

; REMOVE: the launcher's lists, c:/nxc/_games/ and each of k_lists' names, deleted where they are there.
drop_lists:
        ld      de,k_lists
.name:  push    de
        ld      hl,c_drive
        call    set_pa
        ld      hl,k_games_dir
        call    copy_text
        pop     hl
        call    copy_text                   ; (HL after the name's 0: the next)
        push    hl
        call    remove_pa
        pop     de
        jp      c,failed
        ld      a,(de)
        or      a
        jr      nz,.name
        ret
k_lists:        db      "favs.txt",0,"favs.new",0,"recent.txt",0,"recent.new",0,0    ; (is_list's too)

; A step that deletes the file named at DE (HL its label): "deleted", or "not there".
delete_step:
        push    de
        call    step
        pop     hl
        call    set_pa
        call    stat_pa
        ld      hl,r_not_there
        jr      c,.said
        call    remove_pa
        jp      c,failed
        ld      hl,r_deleted
.said:
        jp      good

; The backup of browser.cfg, if there, deleted if it is the same as browser.cfg now; kept otherwise.
remove_backup:
        ld      hl,c_bak
        call    set_pa
        call    stat_pa
        ret     c
        ld      hl,l_backup
        call    step
        ld      hl,(STATBUF+7)              ; the same length as the new browser.cfg?
        ld      de,(cfg_out)
        or      a
        sbc     hl,de
        jr      nz,.kept
        ld      hl,(STATBUF+9)
        ld      a,h
        or      l
        jr      nz,.kept
        call    crc_file_pa                 ; and the same CRC
        jp      c,failed
        call    cfg_new_crc
        ld      hl,crc_val
        ld      de,cfg_crc
        call    same4
        jr      nz,.kept
        ld      hl,c_bak
        call    set_pa
        call    remove_pa
        jp      c,failed
        ld      hl,r_deleted
        jp      good
.kept:
        ld      hl,r_kept
        jp      good

; cfg_crc: the finished CRC-32 of browser.cfg as it is now on the card (REMOVE has written it, or left it).
cfg_new_crc:
        ld      a,'*'                       ; (read again, from the card)
        ld      hl,c_cfg
        call    set_pa
        ld      hl,(crc_val)
        push    hl
        ld      hl,(crc_val+2)
        push    hl
        call    crc_file_pa
        ld      hl,(crc_val)
        ld      (cfg_crc),hl
        ld      hl,(crc_val+2)
        ld      (cfg_crc+2),hl
        pop     hl
        ld      (crc_val+2),hl
        pop     hl
        ld      (crc_val),hl
        ret

; REMOVE's patch files: every one of nxc's deleted, the folders left empty, the record, and c:/nxc if it holds
; nothing then. cnt_deleted, cnt_removed (games). Carry and A if it fails.
remove_patches:
        call    count_owned
        ld      (prog_total),hl
        ld      hl,0
        ld      (prog_total+2),hl
        ld      hl,t_deleting
        call    progress_start
        ld      hl,0
        ld      (cnt_deleted),hl
        ld      (cnt_top),hl
        ld      de,0
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        jr      z,.folders
        push    de
        ld      hl,ctab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     CF_OURS
        jr      z,.next
        ld      hl,c_drive
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    progress_name_pa
        call    remove_pa
        jr      c,.fail
        ld      hl,F_DEL
        call    fold_count
        jr      c,.fail
        ld      de,(EB+E_FOLD)              ; one in c:/nxc itself
        ld      a,d
        and     e
        inc     a
        jr      nz,.counted
        ld      hl,cnt_top
        call    inc16
.counted:
        ld      hl,(cnt_deleted)
        inc     hl
        ld      (cnt_deleted),hl
        call    progress_count
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        scf
        ret
.folders:
        call    count_removed_games
        call    remove_empty_folders
        ret     c
        ld      hl,c_record                 ; the record
        call    set_pa
        call    stat_pa
        jr      c,.no_record
        call    remove_pa
        ret     c
        ld      hl,cnt_top
        call    inc16
.no_record:
        ld      hl,c_news                   ; the news, and the launcher's cache
        call    delete_top
        ret     c
        ld      hl,c_launch
        call    delete_top
        ret     c
        ld      hl,(nxc_entries)            ; c:/nxc, if nothing is left in it
        ld      bc,(cnt_top)
        or      a
        sbc     hl,bc
        ld      bc,(cnt_folders)
        sbc     hl,bc
        ld      a,h
        or      l
        jr      nz,.done
        ld      a,(nxc_there)               ; (none if there was no c:/nxc)
        or      a
        jr      z,.done
        ld      hl,c_nxc
        call    set_pb
        call    pb_at
        ld      a,'*'
        rst     8
        db      F_RMDIR
        ret     c
        call    cwd_forget
.done:
        call    progress_end
        or      a
        ret

; The file named at HL, in c:/nxc itself, deleted if it is there, and counted in cnt_top. Carry and A if it cannot be.
delete_top:
        call    set_pa
        call    stat_pa
        ccf
        ret     nc
        call    remove_pa
        ret     c
        ld      hl,cnt_top
        call    inc16
        or      a
        ret

; cnt_removed: the folders with files of nxc's deleted.
count_removed_games:
        ld      hl,0
        ld      (cnt_removed),hl
        ld      de,0
.entry:
        ld      hl,(f_count)
        or      a
        sbc     hl,de
        ret     z
        ld      hl,ftab
        call    ent_at
        ret     c
        ld      a,(ix+F_DEL)
        or      (ix+F_DEL+1)
        jr      z,.next
        push    de
        ld      hl,ftab
        call    ent_load
        call    nc,eb_index
        pop     de
        jr      z,.next
        ld      hl,cnt_removed
        call    inc16
.next:
        inc     de
        jr      .entry

; REMOVE, the patches kept: the record's entries, but the loader's and its hand-off's.
mark_remove_record:
        ld      de,0                        ; none of the release's
.release:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,.record
        ld      hl,rtab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     ~RF_OUT
        ld      (ix+E_FLAGS),a
        inc     de
        jr      .release
.record:
        ld      de,0
.rec:
        ld      hl,(i_count)
        or      a
        sbc     hl,de
        ret     z
        ld      hl,itab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     ~IF_OUT
        bit     0,a                         ; IF_LOADER
        jr      nz,.flag
        or      IF_OUT
.flag:
        ld      (ix+E_FLAGS),a
        inc     de
        jr      .rec

; ---- the checks, shared: nothing is written until every one has passed

check_card:
        call    library_check
        ld      hl,l_card
        call    step
        rst     8
        db      M_DOSVERSION
        jr      c,.not_os
        ld      a,b
        cp      'N'
        jr      nz,.not_os
        ld      a,c
        cp      'X'
        jr      z,.os
.not_os:
        ld      hl,r_no
        ld      de,m_not_os
        jp      refuse
.os:
        call    bufs_take
        ld      hl,r_no
        ld      de,m_memory
        jp      c,refuse
        ld      hl,c_cfg
        call    set_pa
        call    stat_pa
        jr      c,.no_cfg
        ld      de,cfg_stamp
        call    match_stat
        jr      z,.cfg_ok
        xor     a
        ld      (cfg_cached),a
.cfg_ok:ld      a,(STATBUF+2)
        ld      (cfg_attr),a
        ld      hl,(STATBUF+7)
        ld      (cfg_size),hl
        ld      hl,(STATBUF+9)
        ld      (cfg_size+2),hl
        ld      hl,c_rom
        call    set_pa
        call    stat_pa
        jr      c,.no_rom
        ld      hl,r_ok
        jp      good
.no_cfg:
        ld      hl,c_old                    ; a copy left by a replace that was cut short
        call    set_pa
        call    stat_pa
        ld      de,m_no_cfg
        jr      c,.not_card
        ld      de,m_no_cfg_old
        jr      .not_card
.no_rom:
        ld      de,m_no_rom
.not_card:
        ld      hl,r_missing
        jp      refuse

; "Opened from", and "Files to install": INSTALL.NEX whole, with the files it carries, and RELEASE.TXT beside it,
; listing those files as they are.
check_files:
        ld      a,(SRC)
        or      a
        jr      nz,.cwd
        ld      hl,l_files
        call    step
        ld      hl,r_no
        ld      de,m_no_cwd
        jp      refuse
.cwd:
        ld      hl,t_from
        call    wrap_print
        ld      hl,SRC
        call    wrap_print
        call    newline
        ld      hl,l_files
        call    step
        ld      a,(tail_ok)
        or      a
        jr      z,.no_files
        call    release_checked
        jr      c,list_refused
.checked:
        call    own_check
        jr      c,.not_same
        ld      hl,r_ok
        jp      good
.no_files:
        ld      hl,r_missing
        ld      de,m_no_files
        jp      refuse
.not_same:                                  ; not those it lists, or INSTALL.NEX could not be read
        ld      de,m_not_same
        cp      ERR_DAMAGED
        jr      z,.said
        ld      de,m_memory
        cp      ERR_MEMORY
        jr      z,.said
        ld      de,m_no_files
.said:
        ld      hl,r_no
        jp      refuse

release_checked:
        ld      a,(rel_ok)
        or      a
        jr      z,.reload
        ld      a,(rel_cached)
        or      a
        jr      z,.reload
        ld      hl,s_list
        call    src_pa
        ld      de,rel_stamp
        call    matches_stamp
        ret     z
.reload:jp      load_release

list_refused:                               ; A: load_release's answer
        cp      ERR_MEMORY
        ld      de,m_memory
        jr      z,.said
        ld      de,m_no_list
.said:
        ld      hl,r_no
        jp      refuse

; "browser.cfg": small enough, read, and able to take the line (REMOVE: its NXC lines found).
check_cfg:
        call    read_cfg
        call    plan_cfg
        jr      nc,cfg_planned
        ld      hl,r_no
        ld      de,m_no_line
        jp      refuse
check_cfg_remove:
        call    read_cfg
        call    plan_remove
cfg_planned:
        ld      hl,r_ok
        jp      good

read_cfg:
        ld      hl,l_cfg
        call    step
        ld      hl,(cfg_size+2)             ; small enough for its page?
        ld      a,h
        or      l
        jr      nz,.too_big
        ld      hl,(cfg_size)
        ld      de,CFG_MAX + 1
        or      a
        sbc     hl,de
        jr      c,.fits
.too_big:
        ld      hl,r_no
        ld      de,m_cfg_big
        jp      refuse
.fits:
        call    cfg_map
        jr      c,.no_memory
        ld      a,(cfg_cached)
        or      a
        ret     nz
        ld      hl,c_cfg
        call    set_pa
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        jr      c,.unreadable
        ld      (handle),a
        call    cfg_map
        ld      a,(handle)
        ld      ix,CFG
        ld      bc,(cfg_size)
        rst     8
        db      F_READ
        push    af
        push    bc
        ld      a,(handle)
        rst     8
        db      F_CLOSE
        pop     de
        pop     af
        jr      c,.unreadable
        ld      hl,(cfg_size)
        or      a
        sbc     hl,de
        jr      nz,.unreadable
        ld      hl,CFG
        ld      de,(cfg_size)
        add     hl,de
        ld      (cfg_end),hl
        ret
.unreadable:
        ld      hl,r_no
        ld      de,m_cfg_read
        jp      refuse
.no_memory:
        ld      hl,r_no
        ld      de,m_memory
        jp      refuse

; c:/dot, c:/nxc and c:/tmp: each a folder, or missing.
check_folders:
        xor     a
        ld      (missing),a
        ld      a,(c_drive)
        cp      'C'
        jr      z,.system
        ld      hl,c_system_nxc
        ld      a,8
        call    folder_check
.system:
        ld      hl,c_dot
        ld      a,1
        call    folder_check
        ld      hl,c_nxc
        ld      a,2
        call    folder_check
        ld      hl,c_tmp
        ld      a,4
        jp      folder_check

; HL: c:/dot, c:/nxc or c:/tmp; A: its bit in missing. Refuses if a file of that name is in the way.
folder_check:
        push    af
        call    set_pa
        call    dir_exists_pa
        pop     bc
        ret     nc
        ld      a,(missing)
        or      b
        ld      (missing),a
        call    stat_pa
        ret     c
        call    folder_step                 ; a file: the folder cannot be made
        ld      hl,r_no
        call    bad
        call    stopped
        ld      hl,m_in_way1
        call    wrap_print
        ld      hl,PA
        call    wrap_print
        ld      hl,m_in_way2
        call    wrap_print
        jp      restart

folder_step:                                ; "Folder" and PA as a step
        call    fresh_line
        ld      hl,l_folder
        call    print
        ld      hl,PA
        call    print
        jp      step_pad

; The record, if the card has one (a check that never refuses but for want of memory).
load_record_checked:
        ld      a,(inst_have)
        or      a
        jr      z,.reload
        ld      a,(rec_cached)
        or      a
        jr      z,.reload
        ld      hl,c_record
        call    set_pa
        ld      de,rec_stamp
        call    matches_stamp
        ret     z
.reload:call    load_record
        ret     nc
        cp      ERR_MEMORY
        jp      nz,failed
        ld      hl,l_record
        call    step
        ld      hl,r_no
        ld      de,m_memory
        jp      refuse

; ---- the changes shared by INSTALL and UPDATE

make_folders:
        ld      a,(c_drive)
        cp      'C'
        jr      z,.system
        ld      hl,c_system_nxc             ; the loader creates /nxc/_cache on the system drive
        ld      a,8
        call    make_folder
.system:
        ld      hl,c_dot
        ld      a,1
        call    make_folder
        ld      hl,c_nxc
        ld      a,2
        call    make_folder
        ld      hl,c_tmp
        ld      a,4

; HL: the folder; A: its bit in missing. Makes it if it was missing, saying so either way.
make_folder:
        push    af
        call    set_pa
        call    folder_step
        pop     bc
        ld      a,(missing)
        and     b
        ld      hl,r_there
        jr      z,.said
        call    pa_at
        ld      a,'*'
        rst     8
        db      F_MKDIR
        jp      c,failed
        ld      hl,r_made
.said:
        jp      good

; The loader and its hand-off, each copied unless the card's is already the same, whoever put it there: they are
; nxc's, and a copy of either made by hand is brought to the release's. loader_copied: 1 if either was written.
copy_loaders:
        xor     a
        ld      (loader_copied),a
        ld      hl,l_nexclash
        call    step
        ld      hl,s_nexclash
        call    src_pa
        ld      hl,c_nexclash
        call    set_pb
        call    install_file
        call    install_result
        ld      hl,c_loader_old             ; c:/dot/NEXCLASH, the loader's name until 26.12.03: gone
        call    set_pa
        call    remove_pa
        jp      c,failed
        ld      hl,l_hand
        call    step
        ld      hl,s_hand
        call    src_pa
        ld      hl,c_hand
        call    set_pb
        call    install_file
        call    install_result
        ld      a,(loader_copied)           ; the launcher, said apart
        push    af
        xor     a
        ld      (loader_copied),a
        ld      hl,l_launcher
        call    step
        ld      hl,s_launcher
        call    src_pa
        ld      hl,c_launcher
        call    set_pb
        call    install_file
        call    install_result
        ld      a,(loader_copied)
        ld      (launcher_copied),a
        pop     af
        ld      (loader_copied),a
        ret

install_result:                             ; install_file's result as a step's, and loader_copied
        jp      c,failed
        ld      hl,r_same
        or      a
        jr      z,.said
        ld      (loader_copied),a           ; (A is 1)
        ld      hl,r_copied
.said:
        jp      good

; nxc/README.txt, which INSTALL.NEX carries, to c:/nxc if that has none and RELEASE.TXT lists it (readme_copied);
; readme_there and readme_size: the one there.
install_readme:
        xor     a
        ld      (readme_copied),a
        ld      (readme_there),a
        ld      a,(r_readme)
        or      a
        ret     z
        ld      hl,s_readme
        call    src_pa
        ld      hl,c_readme
        call    set_pb
        call    stat_pb
        jr      c,.copy
        ld      a,1
        ld      (readme_there),a
        ld      hl,(STAT2+7)
        ld      (readme_size),hl
        ld      hl,(STAT2+9)
        ld      (readme_size+2),hl
        ret
.copy:
        ld      hl,l_readme
        call    step
        call    copy_file
        jp      c,failed
        ld      a,1
        ld      (readme_copied),a
        ld      hl,r_copied
        jp      good

; browser.cfg kept as browser.cfg.bak-pre-nxc, the first time only.
backup_cfg:
        ld      hl,l_backup
        call    step
        ld      hl,c_bak
        call    set_pa
        call    stat_pa
        ld      hl,r_kept
        jr      nc,.backed
        call    pa_at
        ld      b,MODE_NEW
        call    fopen
        jp      c,failed
        ld      (handle),a
        call    cfg_map
        ld      hl,CFG
        ld      de,(cfg_end)
        call    write_span
        jp      c,failed_close
        call    close_handle
        jp      c,failed
        ld      hl,r_made
.backed:
        jp      good

; The NXC line, by cfg_plan.
put_line:
        ld      hl,l_line
        call    step
        ld      a,(cfg_plan)
        or      a
        ld      hl,r_already
        jr      z,.lined
        call    write_cfg
        jp      c,failed
        ld      a,(cfg_plan)
        ld      hl,r_added
        dec     a
        jr      z,.lined
        ld      hl,r_replaced
.lined:
        jp      good

; c:/nxc/NEWS.TXT, for the launcher's NEW and UPDATED marks, by setup_card.py's write_news: "N FOLDER" or "U FOLDER"
; and CR LF for each of the release's game folders UPDATE made or changed, in the release's order; written unless the
; one there is the same. An UPDATE that brings no game leaves it as it is. Carry and A if it cannot be written.
write_news:
        ld      a,1                         ; measured first
        ld      (cfg_dry),a
        call    news_emit
        ret     c
        call    crc_finish
        ld      hl,(cfg_len)
        ld      a,h
        or      l
        ret     z
        ld      (st_len),hl
        ld      hl,crc_val
        ld      de,st_crc
        ld      bc,4
        ldir
        ld      hl,c_news                   ; the same as the one there?
        call    set_pa
        call    stat_pa
        jr      c,.write
        ld      hl,(STATBUF+9)
        ld      a,h
        or      l
        jr      nz,.write
        ld      hl,(STATBUF+7)
        ld      de,(st_len)
        or      a
        sbc     hl,de
        jr      nz,.write
        call    crc_file_pa
        ret     c
        ld      hl,crc_val
        ld      de,st_crc
        call    same4
        ret     z
.write:
        ld      hl,c_news
        call    set_pa
        call    pa_at
        ld      b,MODE_CREATE
        call    fopen
        ret     c
        ld      (handle),a
        xor     a
        ld      (cfg_dry),a
        call    news_emit
        jp      nc,close_handle
        push    af
        call    close_handle
        pop     af
        ret

; NEWS.TXT's lines to (handle) by cfg_span, or with cfg_dry only measured: cfg_len, crc_val.
news_emit:
        ld      hl,0
        ld      (cfg_len),hl
        call    crc_start
        ld      de,0
.group:
        call    group_next
        jr      c,.end
        call    group_index
        jr      z,.next
        call    group_fold_from_entry
        ld      c,'N'
        ld      hl,(grp_fold)               ; a folder the card did not have: new
        inc     hl
        ld      a,h
        or      l
        jr      z,.mark
        dec     hl
        ex      de,hl
        ld      hl,ftab
        call    ent_load
        ret     c
        ld      hl,(EB+F_BEFORE)            ; after = before - deleted + added
        ld      bc,(EB+F_DEL)
        or      a
        sbc     hl,bc
        ld      bc,(EB+F_ADD)
        add     hl,bc
        ld      a,h
        or      l
        jr      z,.next                     ; none after: removed
        ld      hl,(EB+F_BEFORE)
        ld      a,h
        or      l
        ld      c,'N'
        jr      z,.mark                     ; none before: new
        ld      hl,(EB+F_DEL)               ; changed?
        ld      a,h
        or      l
        ld      hl,(EB+F_ADD)
        or      h
        or      l
        ld      c,a
        ld      a,(EB+E_FLAGS)
        and     FF_TOUCHED
        or      c
        jr      z,.next
        ld      c,'U'
.mark:
        ld      hl,LINEBUF
        ld      (hl),c
        inc     hl
        ld      (hl),' '
        inc     hl
        ex      de,hl
        ld      hl,scan_name
        call    copy_text
        ex      de,hl
        ld      (hl),13
        inc     hl
        ld      (hl),10
        inc     hl
        ex      de,hl
        ld      hl,LINEBUF
        call    cfg_span
        ret     c
.next:
        ld      de,(grp_end)
        jr      .group
.end:
        or      a
        ret

; ---- the end of each route

finish:
        call    say_done
        jp      restart

finish_removed:
        call    say_done
        call    newline
        ld      hl,t_removed2
        call    wrap_print
        jp      restart

; A check failed: HL is the step's result, DE what is wrong and what to do. Nothing has been written.
refuse:
        push    de
        call    bad
        call    stopped
        pop     hl
        call    wrap_print
        jp      restart

stopped:
        call    newline
        ld      a,ATTR_BAD
        ld      (cur_attr),a
        ld      hl,t_stopped
        call    wrap_print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        jp      newline

stopped_patches:
        call    newline
        ld      a,ATTR_BAD
        ld      (cur_attr),a
        ld      hl,t_stopped_patches
        call    wrap_print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        jp      newline

; A change failed with NextZXOS's error A, after the steps above it were done.
failed_close:
        push    af
        call    close_handle
        pop     af
failed:
        push    af
        call    progress_end
        ld      hl,r_failed
        call    bad
        call    newline
        ld      a,ATTR_BAD
        ld      (cur_attr),a
        ld      hl,t_failed
        call    wrap_print
        pop     af
        call    print_error
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        ld      hl,t_failed2
        call    wrap_print
        ld      hl,(error_label)
        ld      a,h
        or      l
        jr      z,restart
        call    newline
        call    wrap_print
        call    newline
        ld      hl,(error_path)
        call    wrap_print

restart:
        call    progress_end
        call    newline
        call    newline
        ld      hl,t_restart
        call    wrap_print
        call    wait_key
reset:
        call    pad_mode_back               ; (joystick 1's mode as the card's configuration had it)
        di
        ld      bc,NR_SELECT                ; NextREG 2, bit 0: soft reset
        ld      a,$02
        out     (c),a
        ld      b,high NR_ACCESS
        ld      a,$01
        out     (c),a
.hang:
        jr      .hang
