; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part 8 of nxc.asm: PLAN2, the update's plan, second half (spec/UPDATE-PARTS.md, "CHECK, PLAN, PLAN2, APPLY"). Slot A,
; at 0x6000, called by PLAN (part 7) with part_call once it has found whose each file is. It writes, in c:/nxcupd,
; what tools/nxc_update_ref.py's make_plan() makes, byte for byte:
;
; - PLAN.NEW, Plan.text(): `NXC plan 1 DATE SHORT`, the steps in UPDATE's order, `end`. A step's path is the card's
;   own spelling for a file that is there (Card.find), the list's for the rest (Card.place): each name looked for in
;   its folder (F_OPENDIR, F_READDIR), the same name first, else one the same without regard to case.
; - RECORD.STG (plan.record), NEWS.STG (plan.news, only if there is news and it is not NEWS.TXT already).
; - OBJS.STG, for CHECK's fetch: "HASH SIZE PATH" for each object of the plan, in the order of its first step.
; - In UPD: upd_counts (games new, updated, removed), upd_written (plan.written), upd_staged (the bytes of the objects
;   not yet in c:/nxcupd as NAME.OBJ).
;
; The steps, in make_plan()'s order: the loader and its hand-off swapped (S) if not the list's; c:/dot/NEXCLASH deleted
; (D); each file of nxc's the list has not (D, as the walk finds it); each file of the list's written (C), new or
; over one of nxc's not the list's, in the list's order, the record's line for it and each kept one; each folder
; deletes leave empty (R); each clip of the record the list has not (D), then, if one went, each folder of
; nxc/_games/SHOW named 0 or a letter left empty, and SHOW if that leaves it so (R); each clip not the list's (C);
; the loader's build cache (D each file, R the folder) if the loader, a delete or a patch says so; NEWS.TXT, the
; record (S); the launcher (S) last.

OUT_MAX         equ 540                     ; a line written: a step's path is at most the card's two names
OB_FIXED        equ $ff                     ; an object's source: the top byte, for one of the loader's three
ND_KEEP_N       equ 12                      ; hk_a to pt_i, which need keeps
RP_MAX          equ 256                     ; a path looked for (the list's are at most 240)

        jp      plan_emit                   ; 0x6000: from PLAN

plan_emit:
        push    ix
        push    iy
        ld      (pl_sp),sp
        ld      hl,HND
        ld      b,HND_N
.h:     ld      (hl),0
        inc     hl
        djnz    .h
        ld      a,(upd_dpages + DP_INDEX)   ; what PLAN found
        call    map2
        ld      hl,SH_AT
        ld      de,sh_start
        ld      bc,SH_SIZE
        ldir
        call    d_off
        ld      hl,p2_vars
        ld      b,P2_VARS_N
.z:     ld      (hl),0
        inc     hl
        djnz    .z
        ld      hl,s_plan_new               ; the files written
        call    create
        ld      (h_plan),a
        ld      hl,s_record_stg
        call    create
        ld      (h_rec),a
        ld      hl,s_objs_stg
        call    create
        ld      (h_objs),a
        ld      hl,s_plan_head              ; NXC plan 1 DATE SHORT
        call    head
        ld      hl,h_plan
        call    out_end
        ld      hl,s_installed              ; NXC installed DATE SHORT
        call    head
        ld      hl,h_rec
        call    out_end
        xor     a                           ; the loader and its hand-off
        call    fixed_step
        ld      a,1
        call    fixed_step
        ld      hl,s_old_loader             ; the loader's old name
        call    resolve
        ld      a,(rp_found)
        or      a
        jr      z,.dels
        ld      a,(rp_dir)
        or      a
        jr      nz,.dels
        ld      a,'D'
        call    st_dash
        ld      hl,RP
        call    copy_text
        call    st_end
.dels:  ld      a,(sh_del)                  ; nxc's files the list has not
        or      a
        call    nz,deletes
        ld      hl,(sh_rows)                 ; the list's files, and the record
        ld      (upd_of),hl
        ld      hl,t_pl_plan
        call    say
        ld      hl,s_files_txt
        ld      de,w_line
        call    lines
        jp      c,card_fail
        ld      a,(sh_del)                  ; the folders left empty
        or      a
        call    nz,folders
        ld      hl,s_record_txt             ; the clips gone
        ld      de,g_line
        call    lines
        jp      c,card_fail
        ld      a,(sd_any)                  ; and if one went, their folders left empty
        or      a
        call    nz,show_dirs
        ld      hl,s_files_txt              ; the clips not the list's
        ld      de,c_line
        call    lines
        jp      c,card_fail
        call    cache
        call    games
        call    news
        ld      hl,h_rec                    ; the record
        call    close_w
        ld      hl,s_record_stg
        ld      de,s_record_txt
        call    same_files
        jr      z,.launcher
        ld      hl,s_nxc_record
        call    resolve
        ld      a,'S'
        ld      hl,s_record_src
        call    st_begin
        ld      hl,RP
        call    copy_text
        call    st_end
.launcher:
        ld      a,2
        call    fixed_step
        ld      de,OUTB
        ld      hl,s_end
        call    copy_text
        ld      hl,h_plan
        call    out_end
        ld      hl,h_plan
        call    close_w
        ld      hl,h_objs
        call    close_w
        ld      hl,cnt_new                  ; what U says, and the room it needs
        ld      de,upd_counts
        ld      bc,6
        ldir
        ld      hl,pw_written
        ld      de,upd_written
        ld      bc,4
        ldir
        ld      hl,pw_system
        ld      de,upd_system_written
        ld      bc,4
        ldir
        ld      hl,pw_staged
        ld      de,upd_staged
        ld      bc,4
        ldir
        xor     a
        jp      pl_end

; HL: a line's first words. Into OUTB with the release (DATE SHORT), DE after.
head:   ld      de,OUTB
        call    copy_text
        ld      hl,upd_u1 + 42
        ld      bc,18
        ldir
        ret

; ---- the loader's three

; A: 0 the loader, 1 its hand-off, 2 the launcher. If the list has it and the card's is not it: S, its object, the
; card's place for it.
fixed_step:
        ld      (fs_i),a
        ld      c,a
        ld      b,0
        ld      hl,fx_on
        add     hl,bc
        ld      a,(hl)
        or      a
        ret     z
        ld      hl,fx_same
        add     hl,bc
        ld      a,(hl)
        or      a
        ret     nz
        ld      a,c
        cp      2
        jr      z,.obj
        ld      a,1
        ld      (loaders),a
.obj:   sla     c
        sla     c
        ld      hl,fx_size
        add     hl,bc
        ld      de,ob_size
        push    bc
        ld      bc,4
        ldir
        pop     bc
        sla     c
        sla     c
        sla     c
        ld      hl,fx_dig
        add     hl,bc
        ld      de,DIG
        ld      bc,32
        ldir
        ld      hl,s_fixed                  ; its path
        ld      a,(fs_i)
        or      a
        jr      z,.p
        ld      b,a
.s:     ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.s
        djnz    .s
.p:     ld      (ob_path),hl
        ld      a,(fs_i)                    ; (its hash in fx_dig)
        ld      l,a
        ld      h,0
        ld      (ob_src),hl
        ld      h,OB_FIXED
        ld      l,h
        ld      (ob_src + 2),hl
        ld      hl,pw_system
        ld      de,ob_size
        call    add32
        call    need
        ld      hl,(ob_path)
        ld      a,'S'
; HL: a path; A: a letter. That step, from the object nm_src, to the card's place for the path.
step_obj:
        push    af
        call    resolve
        pop     af
        ld      hl,nm_src
        call    st_begin
        ld      hl,RP
        call    copy_text
        jp      st_end

; ---- nxc's files the list has not

deletes:
        ld      hl,s_nxc0                   ; c:/nxc as the card spells it
        call    resolve
        ld      hl,RP
        ld      de,TOPB
        ld      bc,4
        ldir
        ld      hl,dl_folder
        ld      (wk_folder),hl
        ld      hl,dl_none
        ld      (wk_fend),hl
        ld      hl,dl_file
        ld      (wk_file),hl
        jp      walk
dl_none:
        ret
; A folder of the walk: passed over (C) if none of its files is to be deleted (+12).
dl_folder:
        ld      a,(sh_dup)
        or      a
        ret     nz
        ld      a,T_FOLDER
        call    pt_find
        jr      nz,.over
        ld      de,12
        add     hl,de
        ld      a,(hl)
        inc     hl
        or      (hl)
        ret     nz                          ; (NC)
.over:  scf
        ret

; A file of the walk: D if it is to be deleted.
dl_file:
        ld      a,T_FILE
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        bit     FB_DEL,(hl)
        ret     z
        ld      a,'D'
        call    st_dash
        ld      hl,TOPB
        call    copy_text
        ld      hl,NAMEBUF + 6              ; nothing, or /FOLDER
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIRENT + 1
        call    copy_text
        jp      st_end

; ---- the list's files

; A line of FILES.TXT: the loader's three and the clips recorded; a file not there, or nxc's and not the list's,
; written (C) and recorded; nxc's and the list's, recorded; the player's left alone.
w_line: call    say_more
        call    ln_body
        ret     nz
        call    row_parse
        ld      a,(rw_kind)
        cp      'c'
        ret     nz
        call    fixed_is
        jp      z,rec_line
        ld      hl,(rw_path)
        call    is_clip
        jp      z,rec_line
        call    hash_init
        ld      hl,(rw_path)
        call    hash_text
        ld      a,T_FILE
        call    pt_find
        jr      nz,.new
        ld      de,7
        add     hl,de
        ld      a,(hl)
        bit     FB_OURS,a
        ret     z
        and     (1 << FB_CRCEQ) | (1 << FB_LSIZE)
        cp      (1 << FB_CRCEQ) | (1 << FB_LSIZE)
        jp      z,rec_line
        call    .write
        ld      hl,(rw_path)                ; its game changed
        call    hash_folder
        jp      nz,rec_line
        ld      a,1
        ld      (patch_w),a
        ld      a,T_FOLDER
        call    pt_find
        call    z,.chg
        jp      rec_line
.new:   ld      hl,(rw_path)
        call    hash_folder
        jr      nz,.new1
        call    q_same                      ; a folder not looked into: as it was
        jp      z,rec_line
.new1:  call    .write
        ld      hl,(rw_path)                ; a file more in its folder
        call    hash_folder
        jp      nz,rec_line
        ld      a,1
        ld      (patch_w),a
        ld      a,T_FOLDER
        call    pt_find
        jr      z,.add
        ld      a,T_FOLDER                  ; (a folder the card has not)
        call    pt_add
        push    hl
        ld      hl,(rw_path)
        ld      de,4
        add     hl,de
        ld      a,(hl)
        pop     hl
        cp      '_'
        jr      nz,.add
        push    hl
        ld      de,7
        add     hl,de
        set     DB_UNDER,(hl)
        pop     hl
.add:   push    hl
        ld      de,14
        add     hl,de
        inc     (hl)
        jr      nz,.a
        inc     hl
        inc     (hl)
.a:     pop     hl
        call    .chg
        jp      rec_line
.chg:   ld      de,7
        add     hl,de
        set     DB_CHG,(hl)
        ret
.write: call    row_need
        ld      hl,(rw_path)
        ld      a,'C'
        jp      step_obj

; Z if rw_path is one of the loader's three, exactly.
fixed_is:
        ld      de,s_fixed
        ld      b,3
.n:     ld      hl,(rw_path)
        push    de
        push    bc
        call    same_ex
        pop     bc
        pop     de
        ret     z
.s:     ld      a,(de)
        inc     de
        or      a
        jr      nz,.s
        djnz    .n
        or      1
        ret

; The list line in LB: its object needed.
row_need:
        ld      hl,LB + LIST_HASH
        ld      de,DIG
        ld      b,32
        call    hex_bytes
        ld      hl,rw_size
        ld      de,ob_size
        ld      bc,4
        ldir
        ld      hl,(rw_path)
        ld      (ob_path),hl
        ld      hl,ln_at                    ; (its line's place in FILES.TXT)
        ld      de,ob_src
        ld      bc,4
        ldir
        ; (on to need)

; The object DIG (its hash), ob_size long, the list's ob_path, from ob_src (its line's place in FILES.TXT, or one of
; the loader's three): needed by a step (Plan.need). nm_src: NAME.OBJ, its name in c:/nxcupd. Its first use: its
; line in OBJS.STG, and its bytes counted in upd_staged if NAME.OBJ is not there yet. An object of that name already:
; the same if its whole hash is (read again from where it came), else E_SAME_NAME. plan.written counts it each time.
; Keeps the hash looked for and the entry found (hk_a to pt_i).
need:   ld      hl,hk_a
        ld      de,nd_keep
        ld      bc,ND_KEEP_N
        ldir
        call    .need
        ld      hl,nd_keep
        ld      de,hk_a
        ld      bc,ND_KEEP_N
        ldir
        ret
.need:  ld      hl,pw_written
        ld      de,ob_size
        call    add32
        ld      hl,DIG
        ld      de,nm_src
        ld      b,4
.n:     ld      a,(hl)
        call    hex2_up
        inc     hl
        djnz    .n
        ld      hl,s_obj_ext
        call    copy_text
        ld      hl,DIG                      ; the objects so far
        ld      de,hk_a
        ld      bc,4
        ldir
        ld      hl,0
        ld      (hk_b),hl
        ld      a,T_OBJ
        call    pt_find
        jr      nz,.new
        call    same_obj
        jp      z,d_off
        ld      a,E_SAME_NAME
        jp      pl_end
.new:   ld      a,T_OBJ
        call    pt_add
        ld      de,8
        add     hl,de
        ex      de,hl
        ld      hl,ob_src
        ld      bc,4
        ldir
        call    d_off
        ld      de,OUTB                     ; HASH SIZE PATH
        ld      hl,DIG
        ld      b,32
.h:     ld      a,(hl)
        call    hex2_low
        inc     hl
        djnz    .h
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,ob_size
        call    dec32
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,(ob_path)
        call    copy_text
        ld      hl,h_objs
        call    out_end
        ld      de,NAMEBUF                  ; NAME.OBJ there already?
        ld      hl,s_stage_slash
        call    copy_text
        ld      hl,nm_src
        call    copy_text
        call    f_stat
        ret     z
        ld      hl,pw_staged
        ld      de,ob_size
        jp      add32

; HL: an object of the table (its name DIG's). Z if its whole hash is DIG's: fx_dig's for one of the loader's three,
; else read again from its line of FILES.TXT.
same_obj:
        ld      de,8
        add     hl,de
        ld      de,so_at
        ld      bc,4
        ldir
        call    d_off
        ld      a,(so_at + 3)
        cp      OB_FIXED
        jr      nz,.list
        ld      a,(so_at)
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,fx_dig
        add     hl,de
        jr      .cmp
.list:  ld      hl,s_files_txt
        call    open_read
        jp      c,card_fail
        ld      (h_c1),a
        ld      hl,so_at
        call    seek_to
        jp      c,card_fail
        ld      a,(h_c1)
        ld      hl,OUTB
        ld      bc,64
        call    read_to
        jp      c,card_fail
        ld      hl,h_c1
        call    hclose
        ld      hl,OUTB
        ld      de,OUTB + 64
        ld      b,32
        call    hex_bytes
        ld      hl,OUTB + 64
.cmp:   ld      de,DIG
        ld      b,32
.c:     ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .c
        ret

; The record's line for the list's line in LB: its CRC, its size, its path.
rec_line:
        ld      hl,LB + LIST_CRC
        ld      de,OUTB
        ld      bc,8
        ldir
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,rw_size
        call    dec32
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,(rw_path)
        call    copy_text
        ld      hl,h_rec
        jp      out_end

; ---- the folders left empty

; Each folder of c:/nxc, as the walk finds them: one with files deleted and none left (its entries, less those, and
; more the new ones) removed (R).
folders:
        ld      hl,s_nxc_full
        ld      de,NAMEBUF
        call    copy_text
        call    dir_open
        ret     c
        ld      (h_dir),a
.e:     ld      a,(h_dir)
        call    dir_next
        jr      z,.end
        ld      a,(DIRENT)
        and     $10
        jr      z,.e
        ld      hl,DIRENT + 1
        ld      de,s_cache
        call    same_ci
        jr      z,.e
        call    hash_init
        ld      hl,s_nxc_slash
        call    hash_text
        ld      hl,DIRENT + 1
        call    hash_text
        ld      a,'/'
        call    hash_ch
        ld      a,T_FOLDER
        call    pt_find
        jr      nz,.e
        ld      de,8
        add     hl,de
        ld      c,(hl)                      ; its entries,
        inc     hl
        ld      b,(hl)
        inc     hl
        inc     hl
        inc     hl
        ld      e,(hl)                      ; those deleted,
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      a,d
        or      e
        jr      z,.e
        ld      a,(hl)                      ; the new
        inc     hl
        ld      h,(hl)
        ld      l,a
        add     hl,bc
        or      a
        sbc     hl,de
        ld      a,h
        or      l
        jr      nz,.e
        ld      a,'R'
        call    st_dash
        ld      hl,TOPB
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIRENT + 1
        call    copy_text
        call    st_end
        jr      .e
.end:   ld      hl,h_dir
        jp      hclose

; ---- the clips

; A line of the record: a clip the list has not, the first line of its path (T_GONE), deleted if the card has it as a
; file (GB_DROP).
g_line: call    ln_body
        ret     nz
        call    rec_parse
        ret     nz
        ld      hl,(rc_path)
        call    is_clip
        ret     nz
        call    hash_init
        ld      hl,(rc_path)
        call    hash_text
        ld      a,T_CLIP
        call    pt_find
        ret     z
        ld      a,T_GONE
        call    pt_find
        ret     z
        ld      a,T_GONE
        call    pt_add
        ld      hl,(pt_i)
        ld      (gl_i),hl
        ld      hl,(rc_path)
        call    resolve
        ld      a,(rp_found)
        or      a
        ret     z
        ld      a,(rp_dir)
        or      a
        ret     nz
        ld      hl,(gl_i)
        call    pt_at
        ld      de,7
        add     hl,de
        set     GB_DROP,(hl)
        ld      a,1
        ld      (sd_any),a
        ld      a,'D'
        call    st_dash
        ld      hl,RP
        call    copy_text
        jp      st_end

; The folders of nxc/_games/SHOW named 0 or a letter that hold nothing but clip files deleted (R), then SHOW if
; nothing else is in it (R), as drop_clips leaves them: a folder made again by a clip written into it later.
show_dirs:
        ld      hl,s_show_path
        call    resolve
        ld      a,(rp_found)
        or      a
        ret     z
        ld      a,(rp_dir)
        or      a
        ret     z
        ld      de,NAMEBUF                  ; c:/ and SHOW as the card spells it
        ld      hl,library_root
        call    copy_text
        ld      hl,RP
        call    copy_text
        ld      (sd_end),de
        call    dir_open
        ret     c
        ld      (h_dir),a
        xor     a
        ld      (sd_left),a
        jr      .e
.keep:  ld      a,1                         ; SHOW keeps something
        ld      (sd_left),a
.e:     ld      a,(h_dir)
        call    dir_next
        jp      z,.end
        ld      a,(DIRENT)
        and     $10
        jr      z,.keep
        ld      a,(DIRENT + 2)              ; one character: 0 or a letter
        or      a
        jr      nz,.keep
        ld      a,(DIRENT + 1)
        cp      '0'
        jr      z,.letter
        or      $20
        cp      'a'
        jr      c,.keep
        cp      'z' + 1
        jr      nc,.keep
.letter:
        ld      de,(sd_end)                 ; NAMEBUF: the folder; the hash of its path and a /
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      a,(DIRENT + 1)
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        call    hash_init
        ld      hl,NAMEBUF + 3
        call    hash_text
        ld      a,'/'
        call    hash_ch
        ld      hl,hk_a
        ld      de,wk_hash
        ld      bc,6
        ldir
        call    dir_open
        jr      c,.keep
        ld      (h_dir2),a
        xor     a
        ld      (sd_full),a
.in:    ld      a,(h_dir2)                  ; each thing in it a clip deleted?
        call    dir_next
        jr      z,.in_end
        ld      a,(DIRENT)
        and     $10
        jr      nz,.busy
        ld      hl,wk_hash
        ld      de,hk_a
        ld      bc,6
        ldir
        ld      hl,DIRENT + 1
        call    hash_text
        ld      a,T_GONE
        call    pt_find
        jr      nz,.busy
        ld      de,7
        add     hl,de
        bit     GB_DROP,(hl)
        jr      nz,.in
.busy:  ld      a,1
        ld      (sd_full),a
        jr      .in
.in_end:
        ld      hl,h_dir2
        call    hclose
        ld      a,(sd_full)
        or      a
        jp      nz,.keep
        ld      a,'R'
        call    st_dash
        ld      hl,NAMEBUF + 3
        call    copy_text
        call    st_end
        jp      .e
.end:   ld      hl,h_dir
        call    hclose
        ld      a,(sd_left)
        or      a
        ret     nz
        ld      a,'R'
        call    st_dash
        ld      hl,RP
        call    copy_text
        jp      st_end

; A line of FILES.TXT: a clip whose card file is not the list's (PLAN found it so) written.
c_line: call    ln_body
        ret     nz
        call    row_parse
        ld      a,(rw_kind)
        cp      'c'
        ret     nz
        ld      hl,(rw_path)
        call    is_clip
        ret     nz
        call    hash_init
        ld      hl,(rw_path)
        call    hash_text
        ld      a,T_CLIP
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        bit     CB_SAME,(hl)
        ret     nz
        call    row_need
        ld      hl,(rw_path)
        ld      a,'C'
        jp      step_obj

; ---- the loader's build cache

; If the loader or its hand-off is swapped, a file deleted or a patch file written: each file of c:/nxc/_cache
; deleted, then the folder removed if that leaves it empty.
cache:  ld      a,(loaders)
        ld      hl,sh_del
        or      (hl)
        ld      hl,patch_w
        or      (hl)
        ret     z
        ld      hl,s_cache_path
        call    resolve
        ld      a,(rp_found)
        or      a
        ret     z
        ld      a,(rp_dir)
        or      a
        ret     z
        ld      de,NAMEBUF
        ld      hl,s_c
        call    copy_text
        ld      hl,RP
        call    copy_text
        call    dir_open
        ret     c
        ld      (h_dir),a
        xor     a
        ld      (ca_dir),a
.e:     ld      a,(h_dir)
        call    dir_next
        jr      z,.end
        ld      a,(DIRENT)
        and     $10
        jr      z,.file
        ld      a,1
        ld      (ca_dir),a
        jr      .e
.file:  ld      a,'D'
        call    st_dash
        ld      hl,RP
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIRENT + 1
        call    copy_text
        call    st_end
        jr      .e
.end:   ld      hl,h_dir
        call    hclose
        ld      a,(ca_dir)
        or      a
        ret     nz
        ld      a,'R'
        call    st_dash
        ld      hl,RP
        call    copy_text
        jp      st_end

; ---- the games and NEWS.TXT

; Each folder not starting with _, as games() counts it: new (none of nxc's before, some after), removed (some
; before, none after), updated (some before, a file of it deleted or written). The counts, and DB_NEW, DB_UPD.
games:  ld      hl,0
.e:     ld      de,(pt_n)
        or      a
        sbc     hl,de
        add     hl,de
        jp      nc,d_off
        call    tick
        push    hl
        call    pt_kind
        cp      T_FOLDER
        jr      nz,.next
        bit     DB_UNDER,c
        jr      nz,.next
        push    hl
        ld      de,10
        add     hl,de
        ld      e,(hl)                      ; before
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      (gm_b),de
        ld      c,(hl)                      ; deleted
        inc     hl
        ld      b,(hl)
        inc     hl
        ld      (gm_d),bc
        ld      a,(hl)                      ; new
        inc     hl
        ld      h,(hl)
        ld      l,a
        add     hl,de
        or      a
        sbc     hl,bc                       ; HL: after
        pop     de                          ; DE: the entry
        ld      bc,(gm_b)
        ld      a,b
        or      c
        jr      nz,.had
        ld      a,h
        or      l
        jr      z,.next
        ld      hl,cnt_new
        ld      b,1 << DB_NEW
        jr      .kind
.had:   ld      a,h
        or      l
        ld      hl,cnt_rem
        ld      b,0
        jr      z,.kind
        ld      bc,(gm_d)
        ld      a,b
        or      c
        jr      nz,.upd
        ld      hl,7
        add     hl,de
        bit     DB_CHG,(hl)
        jr      z,.next
.upd:   ld      hl,cnt_upd
        ld      b,1 << DB_UPD
.kind:  push    hl
        ld      hl,7
        add     hl,de
        ld      a,b
        or      (hl)
        ld      (hl),a
        pop     hl
        inc     (hl)
        jr      nz,.next
        inc     hl
        inc     (hl)
.next:  pop     hl
        inc     hl
        jr      .e

; NEWS.STG: N or U and the folder, for each folder new or updated, once for each name the list gives it, in the
; list's order. Not kept if there is none, or if NEWS.TXT is the same; else S.
news:   ld      hl,s_news_stg
        call    create
        ld      (h_news),a
        ld      hl,s_files_txt
        ld      de,n_line
        call    lines
        jp      c,card_fail
        ld      hl,h_news
        call    close_w
        ld      a,(news_n)
        or      a
        jr      z,.none
        ld      hl,s_news_stg
        ld      de,s_news_txt
        call    same_files
        jr      z,.none
        ld      hl,s_nxc_news
        call    resolve
        ld      a,'S'
        ld      hl,s_news_src
        call    st_begin
        ld      hl,RP
        call    copy_text
        jp      st_end
.none:  ld      hl,s_news_stg
        jp      unlink

n_line: call    ln_body
        ret     nz
        call    row_parse
        ld      a,(rw_kind)
        cp      'c'
        ret     nz
        ld      hl,(rw_path)
        call    hash_folder
        ret     nz
        ld      a,T_FOLDER
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        ld      a,(hl)
        ld      c,'N'
        bit     DB_NEW,a
        jr      nz,.mark
        ld      c,'U'
        bit     DB_UPD,a
        ret     z
.mark:  ld      a,c
        ld      (nw_kind),a
        call    hash_init                   ; this name of it, as the list has it, once
        ld      a,1
        ld      (hk_cs),a
        ld      hl,(rw_path)
.f:     ld      a,(hl)
        inc     hl
        cp      '/'
        jr      nz,.f
        ld      (nw_at),hl
.g:     ld      a,(hl)
        cp      '/'
        jr      z,.h
        call    hash_ch
        inc     hl
        jr      .g
.h:     xor     a
        ld      (hk_cs),a
        ld      a,T_MARK
        call    pt_find
        ret     z
        ld      a,T_MARK
        call    pt_add
        call    d_off
        ld      de,OUTB
        ld      a,(nw_kind)
        ld      (de),a
        inc     de
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,(nw_at)
.c:     ld      a,(hl)
        cp      '/'
        jr      z,.e
        ld      (de),a
        inc     de
        inc     hl
        jr      .c
.e:     ld      a,1
        ld      (news_n),a
        ld      hl,h_news
        jp      out_end

; ---- a path as the card spells it

; HL: a path from the card's top, 0-ended. RP: it with each name the card has as the card spells it, the rest as given
; (Card.place); rp_found 1 if the whole of it is there (Card.find), rp_dir 1 if that is a folder. The last path's
; folder is kept (CF_IN, CF_OUT), so the next in the same folder looks only in that folder.
resolve:
        ld      (rs_in),hl
        xor     a
        ld      (rp_found),a
        ld      (rp_dir),a
        ld      (rs_st),a
        ld      de,0                        ; its length, and its last '/' (BC; $ffff none)
        ld      bc,$ffff
.len:   ld      a,(hl)
        or      a
        jr      z,.lend
        cp      '/'
        jr      nz,.nsl
        ld      b,d
        ld      c,e
.nsl:   inc     hl
        inc     de
        jr      .len
.lend:  ld      (rs_fl),bc
        ld      hl,RP_MAX - 1
        or      a
        sbc     hl,de
        jr      nc,.fits
        xor     a                           ; (longer than any the card has)
        ld      (RP),a
        ret
.fits:  ld      hl,(rs_in)
        ld      de,RP
        call    copy_text
        ld      a,b
        and     c
        inc     a
        jp      z,.leaf                     ; (no '/': the name at the top)
        ld      a,b
        or      c
        jr      nz,.folder
        inc     a                           ; (a '/' first: no name is empty)
        ld      (rs_st),a
        ret
.folder:
        ld      a,(cf_ok)                   ; the last one's folder?
        or      a
        jr      z,.walk
        ld      hl,(cf_len)
        or      a
        sbc     hl,bc
        jr      nz,.walk
        ld      hl,(rs_in)
        ld      de,CF_IN
.cmp:   ld      a,(de)
        cpi
        jr      nz,.walk
        inc     de
        jp      pe,.cmp
        ld      hl,CF_OUT
        ld      de,RP
        ld      bc,(rs_fl)
        ldir
        ld      a,(cf_st)
        ld      (rs_st),a
        jr      .leaf
.walk:  xor     a                           ; each name of its folder
        ld      (rs_st),a
        ld      hl,0
.comp:  ld      (sr_pos),hl
        ld      de,(rs_fl)
        or      a
        sbc     hl,de
        jr      nc,.walked
        ld      hl,(sr_pos)
        ld      de,RP
        add     hl,de
        ld      bc,0
.end:   ld      a,(hl)
        cp      '/'
        jr      z,.ended
        inc     hl
        inc     bc
        jr      .end
.ended: ld      (sr_len),bc
        ld      a,(rs_st)
        or      a
        jr      nz,.on
        call    search
        jr      nz,.stop
        ld      a,(sr_dir)
        or      a
        jr      nz,.on
.stop:  ld      a,1                         ; not there, or a file: nothing below it
        ld      (rs_st),a
.on:    ld      hl,(sr_pos)
        ld      de,(sr_len)
        add     hl,de
        inc     hl
        jr      .comp
.walked:
        ld      bc,(rs_fl)
        ld      (cf_len),bc
        ld      hl,(rs_in)
        ld      de,CF_IN
        ldir
        ld      bc,(rs_fl)
        ld      hl,RP
        ld      de,CF_OUT
        ldir
        ld      a,(rs_st)
        ld      (cf_st),a
        ld      a,1
        ld      (cf_ok),a
.leaf:  ld      hl,(rs_fl)                  ; (no '/': 0, from $ffff)
        inc     hl
        ld      (sr_pos),hl
        ld      a,(rs_st)
        or      a
        ret     nz
        ld      de,RP
        add     hl,de
        ld      bc,0
.ll:    ld      a,(hl)
        or      a
        jr      z,.lle
        inc     hl
        inc     bc
        jr      .ll
.lle:   ld      (sr_len),bc
        call    search
        ret     nz
        ld      a,1
        ld      (rp_found),a
        ld      a,(sr_dir)
        ld      (rp_dir),a
        ret

; The name sr_len long at sr_pos of the path (rs_in), in the folder RP holds before it (the card's top at 0): Z if it
; is there, its spelling written into RP at sr_pos, sr_dir 1 if a folder; NZ if not. The name exactly, else the first
; the same without regard to case (Card.find).
search: ld      de,NAMEBUF
        ld      hl,(rs_in)
        call    library_root_for
        call    copy_text
        ld      bc,(sr_pos)
        ld      a,b
        or      c
        jr      z,.top
        dec     bc
        ld      hl,RP
        ldir
        xor     a
        ld      (de),a
.top:   call    dir_open
        jp      c,.no
        ld      (h_srch),a
        xor     a
        ld      (sr_got),a
.e:     ld      a,(h_srch)
        call    dir_next
        jr      z,.end
        ld      a,(DIRENT)
        and     $08                         ; a volume's label
        jr      nz,.e
        ld      hl,DIRENT + 1               ; as long?
        ld      bc,(sr_len)
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      nz,.e
        ld      hl,(rs_in)
        ld      de,(sr_pos)
        add     hl,de
        ld      de,DIRENT + 1
.x:     ld      a,(de)
        cpi
        jr      nz,.ci
        inc     de
        jp      pe,.x
        ld      a,2                         ; exactly: that one
        ld      (sr_got),a
        call    .take
        jr      .end
.ci:    ld      a,(sr_got)
        or      a
        jr      nz,.e
        ld      hl,(rs_in)                  ; the same but for case: the first, unless one exactly comes
        ld      de,(sr_pos)
        add     hl,de
        ld      de,DIRENT + 1
        ld      bc,(sr_len)
.c:     ld      a,(de)
        call    lower
        push    bc
        ld      c,a
        ld      a,(hl)
        call    lower
        cp      c
        pop     bc
        jr      nz,.e
        inc     hl
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,.c
        ld      a,1
        ld      (sr_got),a
        call    .take
        jr      .e
.end:   ld      hl,h_srch
        call    hclose
        ld      a,(sr_got)
        or      a
        jr      z,.no
        cp      a
        ret
.no:    or      1
        ret
.take:  ld      hl,(sr_pos)                 ; its spelling into RP; a folder or not
        ld      de,RP
        add     hl,de
        ex      de,hl
        ld      hl,DIRENT + 1
        ld      bc,(sr_len)
        ldir
        ld      a,(DIRENT)
        and     $10
        ld      a,0
        jr      z,.f
        inc     a
.f:     ld      (sr_dir),a
        ret

; ---- files

; HL: a name in full. Made again, empty, to write: A its handle. E_CARD if it cannot be.
create: call    d_off
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,NAMEBUF
        call    at
        ld      a,'*'
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        jp      c,card_fail
        ret

; HL: a name in full. Deleted if it is there.
unlink: call    d_off
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,NAMEBUF
        call    at
        ld      a,'*'
        rst     $08
        db      F_UNLINK_
        ret

; HL: the handle of a file written. Closed; E_CARD if its bytes did not reach the card.
close_w:
        call    hclose
        jp      c,card_fail
        ret

; NAMEBUF: Z if a file of that name is there (F_STAT; a folder is not).
f_stat: call    d_off
        ld      hl,NAMEBUF
        call    at
        jr      c,.no
        ld      a,'*'
        ld      de,STATB
        rst     $08
        db      F_STAT_
        jr      c,.no
        ld      a,(STATB + 2)
        and     $10
        ret
.no:    or      1
        ret

; HL, DE: two names in full. Z if both are there and hold the same bytes.
same_files:
        push    de
        call    d_off
        call    open_read
        pop     de
        jr      c,.no
        ld      (h_c1),a
        ex      de,hl
        call    open_read
        jr      c,.differ
        ld      (h_c2),a
.p:     call    tick
        call    d_off
        ld      a,(h_c1)
        ld      hl,IOB
        ld      bc,256
        call    read_to
        jp      c,card_fail
        push    bc
        ld      a,(h_c2)
        ld      hl,IOB + 256
        ld      bc,256
        call    read_to
        jp      c,card_fail
        pop     hl
        or      a
        sbc     hl,bc
        jr      nz,.differ
        ld      a,b
        or      c
        jr      z,.same
        ld      hl,IOB
        ld      de,IOB + 256
.b:     ld      a,(de)
        cpi
        jr      nz,.differ
        inc     de
        jp      pe,.b
        jr      .p
.same:  call    .close
        xor     a
        ret
.differ:
        call    .close
.no:    or      1
        ret
.close: ld      hl,h_c1
        call    hclose
        ld      hl,h_c2
        jp      hclose

; ---- lines written

; A: a step's letter; HL: its source. OUTB begun "L SRC ", DE after it.
st_begin:
        ld      de,OUTB
        ld      (de),a
        inc     de
        ld      a,' '
        ld      (de),a
        inc     de
        call    copy_text
        ld      a,' '
        ld      (de),a
        inc     de
        ret

; A: a step's letter, its source "-".
st_dash:
        ld      hl,s_dash
        jr      st_begin

; DE: the end of a step in OUTB. CR LF, and written to PLAN.NEW.
st_end: ld      hl,h_plan
; DE: the end of a line in OUTB; HL: a file's handle. CR LF, and the line written. E_CARD if it is not.
out_end:
        ld      a,13
        ld      (de),a
        inc     de
        ld      a,10
        ld      (de),a
        inc     de
        ld      a,(hl)
        ex      de,hl
        ld      de,OUTB
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        call    d_off
        ld      hl,OUTB
        push    hl
        pop     ix
        push    bc
        rst     $08
        db      F_WRITE
        pop     hl
        jp      c,card_fail
        or      a
        sbc     hl,bc
        jp      nz,card_fail
        ret

; A: a byte. Two hex digits at DE (hex2_low in lower case), DE after. Keeps B, HL.
hex2_up:
        ld      c,'A' - '9' - 1
        jr      hex2
hex2_low:
        ld      c,'a' - '9' - 1
hex2:   push    af
        rrca
        rrca
        rrca
        rrca
        call    .d
        pop     af
.d:     and     15
        add     a,'0'
        cp      '9' + 1
        jr      c,.s
        add     a,c
.s:     ld      (de),a
        inc     de
        ret

; HL: a 32-bit number. In decimal (no leading zeros) at DE, DE after it.
dec32:  push    de
        ld      de,n32
        ld      bc,4
        ldir
        ld      hl,DECB + 10
        ld      (hl),0
.d:     push    hl
        ld      hl,n32 + 3                  ; n32 / 10, from the top byte
        ld      b,4
        xor     a
.byte:  push    bc
        ld      c,(hl)
        ld      b,8
.bit:   sla     c
        rla
        cp      10
        jr      c,.z
        sub     10
        inc     c
.z:     djnz    .bit
        ld      (hl),c
        dec     hl
        pop     bc
        djnz    .byte
        pop     hl
        dec     hl
        add     a,'0'
        ld      (hl),a
        ld      a,(n32)
        ld      c,a
        ld      a,(n32 + 1)
        or      c
        ld      c,a
        ld      a,(n32 + 2)
        or      c
        ld      c,a
        ld      a,(n32 + 3)
        or      c
        jr      nz,.d
        pop     de
.copy:  ld      a,(hl)
        or      a
        ret     z
        ld      (de),a
        inc     de
        inc     hl
        jr      .copy

        include "upd_plan_lib.asm"

; ---- texts

s_c:            db      "c:/", 0
s_dash:         db      "-", 0
s_end:          db      "end", 0
s_plan_head:    db      "NXC plan 1 ", 0
s_installed:    db      "NXC installed ", 0
s_plan_new:     db      "c:/nxcupd/PLAN.NEW", 0
s_record_stg:   db      "c:/nxcupd/RECORD.STG", 0
s_objs_stg:     db      "c:/nxcupd/OBJS.STG", 0
s_news_stg:     db      "c:/nxcupd/NEWS.STG", 0
s_stage_slash:  db      "c:/nxcupd/", 0
s_news_txt:     db      "c:/nxc/NEWS.TXT", 0
s_record_src:   db      "RECORD.STG", 0
s_news_src:     db      "NEWS.STG", 0
s_obj_ext:      db      ".OBJ", 0
s_old_loader:   db      "dot/NEXCLASH", 0
s_nxc0:         db      "nxc", 0
s_cache_path:   db      "nxc/_cache", 0
s_show_path:    db      "nxc/_games/SHOW", 0
s_nxc_news:     db      "nxc/NEWS.TXT", 0
s_nxc_record:   db      "nxc/INSTALLED.TXT", 0

; ---- variables

p2_vars:                                    ; (0 at the start)
loaders:        db      0                   ; the loader or its hand-off swapped
patch_w:        db      0                   ; a patch file written
news_n:         db      0                   ; a line of news
cf_ok:          db      0                   ; a folder kept
pw_system:      ds      4                   ; bytes written to system files
pw_written:     ds      4                   ; plan.written
pw_staged:      ds      4                   ; the objects' bytes not in c:/nxcupd
cnt_new:        dw      0                   ; games new,
cnt_upd:        dw      0                   ; updated,
cnt_rem:        dw      0                   ; removed
sd_any:         db      0                   ; a clip deleted
P2_VARS_N       equ     $ - p2_vars
fs_i:           db      0
nw_kind:        db      0
nw_at:          dw      0
gm_b:           dw      0
gm_d:           dw      0
ca_dir:         db      0
gl_i:           dw      0
sd_end:         dw      0
sd_left:        db      0
sd_full:        db      0
rs_in:          dw      0                   ; resolve's path,
rs_fl:          dw      0                   ; its last '/',
rs_st:          db      0                   ; a name of its folder not there, or a file
rp_found:       db      0
rp_dir:         db      0
sr_pos:         dw      0
sr_len:         dw      0
sr_got:         db      0
sr_dir:         db      0
cf_len:         dw      0
cf_st:          db      0
ob_size:        ds      4                   ; an object's size,
ob_path:        dw      0                   ; path,
nd_keep:        ds      ND_KEEP_N           ; need's: the hash and entry of whoever called
ob_src:         ds      4                   ; where its hash is,
so_at:          ds      4
DIG:            ds      32                  ; hash
nm_src:         ds      13                  ; and name, NAME.OBJ
TOPB:           ds      4                   ; c:/nxc's name on the card
DECB:           ds      11
OUTB:           ds      OUT_MAX
RP:             ds      RP_MAX + 1
CF_IN:          ds      RP_MAX
CF_OUT:         ds      RP_MAX
plan2_end:
        ASSERT  pf_type - hk_a == ND_KEEP_N
        ASSERT  plan2_end <= $7ffc, "PLAN2 is full"
        ds      $7ffc - $, 0
        db      "NXP2"
