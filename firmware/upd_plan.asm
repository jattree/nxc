; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part 7 of nxc.asm: PLAN, the update's plan, first half (spec/UPDATE-PARTS.md, "CHECK, PLAN, PLAN2, APPLY"). Slot A:
; runs at 0x6000 in a page of its own, on the task's stack, called by CHECK during U with part_call. Its second half,
; PLAN2 (part 8, upd_plan2.asm), writes the plan; this one finds out, as tools/nxc_update_ref.py's make_plan() does,
; whose each file on the card is, and hands what it found to PLAN2 in the data pages:
;
; 1. c:/nxc and each folder in it (scan()): a table entry for each folder (its entries counted) and each file (its
;    size, whether it is a .nxc, a .nfo, a .nxb or nxc/README.txt).
; 2. FILES.TXT (the list, which CHECK has checked): each file of the card's the list has, at its size or not, and its
;    CRC; the loader's three (dot/NXCLOAD, nextzxos/NXCHAND.BAS, dot/NXC) kept aside; an entry for each clip.
; 3. The record (c:/nxc/INSTALLED.TXT): a file it has at the card's size is nxc's, its CRC the record's; a clip it has
;    at the list's CRC and size need not be read.
; 4. A file the record does not decide: its CRC read if the list has it at that size, or if KNOWN.TXT may know it; and
;    then, if one may, KNOWN.TXT fetched (NET) into c:/nxcupd and read (candidates()).
; 5. The loader's three and each clip: the card's the list's or not (same()).
; 6. Each file of nxc's the list has not: to be deleted; each folder's files of nxc's and those deleted counted.
;
; Names go to NextZXOS through NAMEBUF (launch_fs.asm's at: a folder made the current one, for long names); data
; through this page; the table in the data pages, page 10 put back at 0x4000 before each call to NextZXOS.

CB_SIZE         equ 512                     ; a piece of a file read for its CRC

        jp      plan_make                   ; 0x6000: from CHECK, during U

plan_make:
        push    ix
        push    iy
        ld      (pl_sp),sp
        ld      hl,HND
        ld      b,HND_N
.h:     ld      (hl),0
        inc     hl
        djnz    .h
        ld      hl,sh_start                 ; nothing known yet
        ld      b,SH_SIZE
.s:     ld      (hl),0
        inc     hl
        djnz    .s
        xor     a
        ld      (kn_on),a
        ld      (hk_cs),a
        call    crc_make
        call    tab_init                    ; the table empty
        ld      hl,t_pl_list                ; 0. the folders nothing has changed in
        call    say
        ld      (upd_of),hl                 ; (0)
        ld      hl,s_files_txt
        ld      de,q_list
        call    lines
        jp      c,card_fail
        ld      hl,(upd_of)
        ld      (sh_rows),hl
        ld      hl,s_record_txt
        ld      de,q_rec
        call    lines
        ld      a,E_NO_RECORD
        jp      c,pl_end
        ld      hl,s1_folder                ; 1. the card
        ld      (wk_folder),hl
        ld      hl,s1_fend
        ld      (wk_fend),hl
        ld      hl,s1_file
        ld      (wk_file),hl
        ld      hl,(game_count)
        ld      (upd_of),hl
        ld      hl,t_pl_games
        call    say
        call    walk
        ld      hl,(pt_n)
        ld      (s1_n),hl
        ld      hl,(sh_rows)                ; 2. the list
        ld      (upd_of),hl
        ld      hl,t_pl_files
        call    say
        ld      hl,s_files_txt
        ld      de,l1_line
        call    lines
        jp      c,card_fail
        ld      hl,s_record_txt             ; 3. the record
        ld      de,r1_line
        call    lines
        ld      a,E_NO_RECORD
        jp      c,pl_end
        call    undecided                   ; 4. what it does not decide
        ld      a,(nd_crc)
        or      a
        jr      z,.known
        ld      hl,(game_count)
        ld      (upd_of),hl
        ld      hl,t_pl_other
        call    say
        ld      hl,s2_folder
        ld      (wk_folder),hl
        ld      hl,s2_none
        ld      (wk_fend),hl
        ld      hl,s2_file
        ld      (wk_file),hl
        call    walk
.known: call    known
        call    fixed                       ; 5. the loader's three, the clips
        ld      hl,s_files_txt
        ld      de,l2_line
        call    lines
        jp      c,card_fail
        call    decide                      ; 6.
        ld      a,(upd_dpages + DP_INDEX)   ; on to PLAN2
        call    map2
        ld      hl,sh_start
        ld      de,SH_AT
        ld      bc,SH_SIZE
        ldir
        call    d_off
        ld      a,P_PLAN2
        ld      hl,SLOT_A
        call    part_call
        jp      pl_end

; ---- 0. the folders nothing has changed in

; A line of FILES.TXT, then of the record: a file in a folder of c:/nxc, but a clip, into its folder's sums. NextZXOS
; searches c:/nxc for each folder opened, longer the more there are, so one of which the list and the record say the same
; is not opened at all.
q_list: call    ln_body
        ret     nz
        ld      hl,(upd_of)                 ; (how many there are is known once they are read)
        inc     hl
        ld      (upd_of),hl
        ld      (upd_at),hl
        call    row_parse
        ld      a,(rw_kind)
        cp      'c'
        ret     nz
        ld      hl,(rw_path)
        ld      de,rw_size
        ld      bc,rw_crc
        xor     a
        jr      q_sum
q_rec:  call    ln_body
        ret     nz
        call    rec_parse
        ret     nz
        ld      hl,(rc_path)
        ld      de,rc_size
        ld      bc,rc_crc
        ld      a,1
; HL: a path, DE: its size, BC: its CRC; A: 1 to take away. The CRC with the path's hash over it, so that two files
; whose contents have changed places are not the same.
q_sum:  ld      (q_neg),a
        push    bc
        push    de
        push    hl
        call    is_clip
        pop     hl
        jr      z,.out
        push    hl
        call    hash_init
        pop     hl
        push    hl
        call    hash_text
        ld      hl,(hk_a)
        ld      (q_x),hl
        ld      hl,(hk_a + 2)
        ld      (q_x + 2),hl
        pop     hl
        call    hash_folder
        jr      nz,.out
        ld      a,T_SUM
        call    pt_find
        ld      a,T_SUM
        call    nz,pt_add
        ld      de,8
        add     hl,de
        pop     de
        call    .four
        pop     de
        push    hl
        ld      hl,q_x
        ld      b,4
.x:     ld      a,(de)
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .x
        pop     hl
        ld      de,q_x
.four:  ld      b,4                         ; the 32 bits at HL and those at DE; HL after them
        ld      a,(q_neg)
        or      a                           ; (NC)
        jr      nz,.less
.more:  ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .more
        ret
.less:  ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .less
        ret
.out:   pop     de
        pop     bc
        ret

; ---- 1. the card

; A folder: its entry (a name twice, as a card in another system may have it: the first). C if it is passed over.
s1_folder:
        call    q_same
        scf
        ret     z
        ld      a,T_FOLDER
        call    pt_find
        jr      z,.dup
        ld      a,T_FOLDER
        call    pt_add
        ld      de,7
        add     hl,de
        ld      a,(DIRENT + 1)
        cp      '_'
        ld      a,1 << DB_CARD
        jr      nz,.f
        or      1 << DB_UNDER
.f:     ld      (hl),a
        ld      hl,(pt_i)
        jr      .is
.dup:   ld      a,1
        ld      (sh_dup),a
        ld      hl,$ffff
.is:    ld      (s1_fold),hl
        or      a                           ; (NC: looked in)
        ret

; HL: its entries.
s1_fend:
        ex      de,hl
        ld      hl,(s1_fold)
        ld      a,h
        and     l
        inc     a
        ret     z
        call    pt_at
        ld      bc,8
        add     hl,bc
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ret

; A file: its entry, its size; a .nxc, a .nfo, a .nxb, or nxc/README.txt (KNOWN_KINDS, README) of the kind KNOWN.TXT
; lists.
s1_file:
        ld      a,T_FILE
        call    pt_find
        ret     z
        ld      a,T_FILE
        call    pt_add
        push    hl
        ld      de,8
        add     hl,de
        ex      de,hl
        ld      hl,en_size
        ld      bc,4
        ldir
        pop     hl
        ld      de,7
        add     hl,de
        ld      a,(wk_top)
        or      a
        jr      z,.ext
        set     FB_TOP,(hl)
        push    hl
        ld      hl,DIRENT + 1
        ld      de,s_readme
        call    same_ci
        pop     hl
        jr      z,.kind
.ext:   push    hl
        ld      hl,DIRENT + 1               ; its last four characters
        xor     a
        ld      bc,0
        cpir
        ld      de,DIRENT + 1 + 4 + 1
        or      a
        sbc     hl,de
        add     hl,de
        jr      c,.not
        ld      de,-5
        add     hl,de
        push    hl
        ld      de,s_nxc_ext
        call    same_ci
        pop     hl
        jr      z,.yes
        push    hl
        ld      de,s_nfo_ext
        call    same_ci
        pop     hl
        jr      z,.yes
        ld      de,s_nxb_ext
        call    same_ci
        jr      z,.yes
.not:   pop     hl
        ret
.yes:   pop     hl
.kind:  set     FB_KIND,(hl)
        ret

; ---- 2. the list

; A line of FILES.TXT.
l1_line:
        call    ln_body
        ret     nz
        call    row_parse
        ld      a,(rw_kind)
        cp      'r'
        jp      z,.r
        call    fixed_i
        jr      nc,.fixed
        ld      hl,(rw_path)
        call    is_clip
        jr      z,.clip
        call    hash_init                   ; a file of the card's: the list has it
        ld      hl,(rw_path)
        call    hash_text
        ld      a,T_FILE
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        set     FB_INLIST,(hl)
        inc     hl
        push    hl
        ld      de,rw_size                  ; at its size?
        call    same4
        pop     hl
        jr      nz,.crc
        dec     hl
        set     FB_LSIZE,(hl)
        inc     hl
.crc:   ld      de,4                        ; the list's CRC
        add     hl,de
        ex      de,hl
        ld      hl,rw_crc
        ld      bc,4
        ldir
        ret
.clip:  call    hash_init                   ; a clip: its CRC and size
        ld      hl,(rw_path)
        call    hash_text
        ld      a,T_CLIP
        call    pt_find
        ret     z
        ld      a,T_CLIP
        call    pt_add
        ld      de,8
        add     hl,de
        ex      de,hl
        ld      hl,rw_size
        ld      bc,4
        ldir
        ld      hl,rw_crc
        ld      bc,4
        ldir
        ret
.fixed: ld      c,a                         ; the loader's three: on, CRC, size, hash
        ld      b,0
        ld      hl,fx_on
        add     hl,bc
        ld      (hl),1
        sla     c
        sla     c
        ld      hl,fx_crc
        add     hl,bc
        ex      de,hl
        ld      hl,rw_crc
        push    bc
        ld      bc,4
        ldir
        pop     bc
        ld      hl,fx_size
        add     hl,bc
        ex      de,hl
        ld      hl,rw_size
        push    bc
        ld      bc,4
        ldir
        pop     bc
        sla     c                           ; x 32
        sla     c
        sla     c
        ld      hl,fx_dig
        add     hl,bc
        ex      de,hl
        ld      hl,LB + LIST_HASH
        ld      b,32
        jp      hex_bytes
.r:     ld      hl,(rw_path)                ; KNOWN.TXT's line (kind r)
        ld      de,s_known_name
        call    same_ex
        ret     nz
        ld      a,1
        ld      (kn_on),a
        ld      hl,rw_size
        ld      de,kn_size
        ld      bc,4
        ldir
        ld      hl,LB + LIST_HASH
        ld      de,kn_hex
        ld      bc,16
        ldir
        ld      hl,LB + LIST_HASH
        ld      de,kn_dig
        ld      b,32
        jp      hex_bytes

; Carry if rw_path is not one of the loader's three (exactly, as LOADER has them); else A which.
fixed_i:
        ld      de,s_fixed
        ld      c,0
.n:     ld      hl,(rw_path)
        push    de
        push    bc
        call    same_ex
        pop     bc
        pop     de
        ld      a,c
        ret     z
.skip:  ld      a,(de)
        inc     de
        or      a
        jr      nz,.skip
        inc     c
        ld      a,c
        cp      3
        jr      c,.n
        scf
        ret

; ---- 3. the record

; A line of the record: the first of a path only (read_record).
r1_line:
        call    say_more
        call    ln_body
        ret     nz
        call    rec_parse
        ret     nz
        call    hash_init
        ld      hl,(rc_path)
        call    hash_text
        ld      a,T_FILE
        call    pt_find
        jr      nz,.clip
        ld      de,7
        add     hl,de
        bit     FB_RSEEN,(hl)
        ret     nz
        set     FB_RSEEN,(hl)
        push    hl                          ; at the card's size: nxc's, its CRC the record's
        inc     hl
        ld      de,rc_size
        call    same4
        pop     hl
        ret     nz
        bit     FB_INLIST,(hl)
        jr      z,.verify
        bit     FB_LSIZE,(hl)
        jr      z,.verify
        push    hl
        ld      de,5
        add     hl,de
        ld      de,rc_crc
        call    same4
        pop     hl
        jr      nz,.verify
        set     FB_CRCEQ,(hl)
        set     FB_OURS,(hl)
        ret
.verify:ld      hl,library_root
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,(rc_path)
        call    copy_text
        call    crc_file
        jp      c,card_fail
        ld      hl,cr_val
        ld      de,rc_crc
        call    same4
        push    af
        ld      hl,(pt_i)
        call    pt_at
        ld      de,7
        add     hl,de
        pop     af
        jr      nz,.theirs
        set     FB_OURS,(hl)
        ret
.theirs:res     FB_KIND,(hl)                ; the player's own now: not asked about again
        res     FB_LSIZE,(hl)
        ret
.clip:  ld      a,T_CLIP                    ; a clip the list has
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        bit     CB_RSEEN,(hl)
        ret     nz
        set     CB_RSEEN,(hl)
        push    hl
        inc     hl
        ld      de,rc_size
        call    same4
        jr      nz,.no
        ld      de,rc_crc
        call    same4
.no:    pop     hl
        ret     nz
        set     CB_TRUST,(hl)
        ret

; ---- 4. what the record does not decide

; nd_crc: a file the record does not decide whose CRC is wanted: the list has it at its size, or it is of KNOWN.TXT's
; kind; nd_known: one of that kind (candidates() fetches KNOWN.TXT for it). DB_OPEN for its folder (in the table before
; its files).
undecided:
        xor     a
        ld      (nd_known),a
        ld      (nd_crc),a
        ld      hl,0
        ld      (ud_fold),hl
.e:     ld      de,(s1_n)
        or      a
        sbc     hl,de
        add     hl,de
        jp      nc,d_off
        call    tick
        push    hl
        call    pt_kind
        pop     hl
        cp      T_FOLDER
        jr      nz,.file
        ld      (ud_fold),hl
.file:  inc     hl
        cp      T_FILE
        jr      nz,.e
        bit     FB_OURS,c
        jr      nz,.e
        bit     FB_KIND,c
        jr      z,.list
        ld      a,1
        ld      (nd_known),a
.crc:   ld      a,1
        ld      (nd_crc),a
        bit     FB_TOP,c
        jr      nz,.e
        push    hl
        ld      hl,(ud_fold)
        call    pt_at
        ld      de,7
        add     hl,de
        set     DB_OPEN,(hl)
        pop     hl
        jr      .e
.list:  ld      a,c
        and     (1 << FB_INLIST) | (1 << FB_LSIZE)
        cp      (1 << FB_INLIST) | (1 << FB_LSIZE)
        jr      nz,.e
        jr      .crc

; A folder of the second walk: passed over (C) if the record decides each file in it.
s2_folder:
        ld      a,(sh_dup)
        or      a
        ret     nz
        ld      a,T_FOLDER
        call    pt_find
        jr      nz,.over
        ld      de,7
        add     hl,de
        bit     DB_OPEN,(hl)
        ret     nz                          ; (NC, from pt_find's Z)
.over:  scf
        ret
s2_none:
        ret

; A file of the walk: if the record does not decide it and its CRC is wanted, read. The list's at its size and CRC:
; nxc's; else its CRC kept, for KNOWN.TXT.
s2_file:
        ld      a,T_FILE
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        ld      a,(hl)
        bit     FB_OURS,a
        ret     nz
        ld      c,a
        and     (1 << FB_INLIST) | (1 << FB_LSIZE)
        cp      (1 << FB_INLIST) | (1 << FB_LSIZE)
        ld      a,0
        jr      nz,.k
        inc     a
.k:     ld      (s2_list),a
        or      a
        jr      nz,.crc
        bit     FB_KIND,c
        ret     z
.crc:   ld      hl,(pt_i)
        ld      (s2_i),hl
        ld      de,(wk_end)                 ; NAMEBUF: the file
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIRENT + 1
        call    copy_text
        call    crc_file
        ld      hl,(wk_end)
        ld      (hl),0
        ret     c
        ld      hl,(s2_i)
        call    pt_at
        ld      de,7
        add     hl,de
        ld      a,(s2_list)
        or      a
        jr      z,.keep
        push    hl
        ld      de,5
        add     hl,de
        ld      de,cr_val
        call    same4
        pop     hl
        jr      nz,.keep
        set     FB_OURS,(hl)
        set     FB_CRCEQ,(hl)
        ret
.keep:  ld      de,5
        add     hl,de
        ex      de,hl
        ld      hl,cr_val
        ld      bc,4
        ldir
        ret

; KNOWN.TXT, if a file of its kind is not decided by the record and the list has its line: fetched into c:/nxcupd
; (NET), then each of its lines that is such a file at its size and CRC makes it nxc's.
known:  ld      a,(nd_known)
        or      a
        ret     z
        ld      a,(kn_on)
        or      a
        ret     z
        ld      hl,2                        ; (its two halves: fetched, then compared)
        ld      (upd_of),hl
        ld      hl,t_pl_older
        call    say
        call    say_more
        ld      hl,s_obj_url
        ld      de,upd_url
        call    copy_text
        ld      hl,kn_hex
        ld      bc,16
        ldir
        xor     a
        ld      (de),a
        ld      hl,s_known_file
        ld      de,upd_file
        call    copy_text
        ld      hl,kn_size
        ld      de,upd_size
        ld      bc,4
        ldir
        ld      hl,kn_dig
        ld      de,upd_hash
        ld      bc,32
        ldir
        call    d_off
        ld      a,P_NET
        ld      hl,net_fetch
        call    part_call
        or      a
        jr      z,.read
        cp      E_WRONG_COPY
        jp      nz,pl_end
        ld      hl,s_known_name
        ld      de,upd_name
        call    copy_text
        ld      a,E_WRONG_COPY
        jp      pl_end
.read:  call    say_more
        ld      hl,s_known_file
        ld      de,k_line
        call    lines
        jp      c,card_fail
        ret

k_line: call    ln_body
        ret     nz
        call    rec_parse
        ret     nz
        call    hash_init
        ld      hl,(rc_path)
        call    hash_text
        ld      a,T_FILE
        call    pt_find
        ret     nz
        ld      de,7
        add     hl,de
        ld      a,(hl)
        and     (1 << FB_OURS) | (1 << FB_KIND)
        cp      1 << FB_KIND
        ret     nz
        push    hl
        inc     hl
        ld      de,rc_size
        call    same4
        jr      nz,.no
        ld      de,rc_crc
        call    same4
.no:    pop     hl
        ret     nz
        set     FB_OURS,(hl)
        ret

; ---- 5. the loader's three and the clips

; fx_same: each of the loader's three the list has, the card's the same (same(): there, its size, its CRC).
fixed:  ld      bc,0
        ld      hl,s_fixed
.i:     push    bc
        push    hl
        ld      b,0
        ld      hl,fx_on
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      z,.next
        ld      de,NAMEBUF
        ld      hl,s_c
        call    copy_text
        pop     hl
        push    hl
        call    copy_text
        pop     hl
        pop     bc
        push    bc
        push    hl
        sla     c
        sla     c
        ld      hl,fx_size
        add     hl,bc
        ld      (sm_size),hl
        ld      hl,fx_crc
        add     hl,bc
        ld      (sm_crc),hl
        call    same_nb
        jr      nz,.next
        pop     hl
        pop     bc
        push    bc
        push    hl
        ld      b,0
        ld      hl,fx_same
        add     hl,bc
        ld      (hl),1
.next:  pop     hl
.skip:  ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.skip
        pop     bc
        inc     c
        ld      a,c
        cp      3
        jr      c,.i
        ret

; A line of FILES.TXT: a clip's file the list's or not (same(), the record's CRC trusted at the card's size).
l2_line:
        call    ln_body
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
        ld      hl,(pt_i)
        ld      (s2_i),hl
        ld      de,NAMEBUF
        ld      hl,library_root
        call    copy_text
        ld      hl,(rw_path)
        call    copy_text
        call    f_stat
        ret     nz
        ld      hl,(s2_i)
        call    pt_at
        push    hl
        ld      de,8
        add     hl,de
        ld      de,STATB + 7
        call    same4
        pop     hl
        ret     nz
        ld      de,7
        add     hl,de
        bit     CB_TRUST,(hl)
        jr      nz,.same
        call    crc_file
        ret     c
        ld      hl,(s2_i)
        call    pt_at
        push    hl
        ld      de,12
        add     hl,de
        ld      de,cr_val
        call    same4
        pop     hl
        ret     nz
        ld      de,7
        add     hl,de
.same:  set     CB_SAME,(hl)
        ret

; NAMEBUF: a file; sm_size and sm_crc: the list's size and CRC. Z if the card's file is that one.
same_nb:
        call    f_stat
        ret     nz
        ld      hl,STATB + 7
        ld      de,(sm_size)
        call    same4
        ret     nz
        call    crc_file
        jr      c,.no
        ld      hl,cr_val
        ld      de,(sm_crc)
        jp      same4
.no:    or      1
        ret

; NAMEBUF: Z if a file of that name is there (F_STAT; a folder is not): STATB, its size at +7.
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

; ---- 6. what is deleted

; Each file of nxc's the list has not: FB_DEL (sh_del); each folder's files of nxc's (+10) and those deleted (+12).
decide: ld      hl,$ffff
        ld      (dc_cur),hl
        ld      hl,0
        ld      (dc_bef),hl
        ld      (dc_del),hl
.e:     ld      de,(s1_n)
        or      a
        sbc     hl,de
        add     hl,de
        jr      nc,.flush
        push    hl
        call    tick
        call    pt_kind
        cp      T_FOLDER
        jr      z,.folder
        bit     FB_OURS,c
        jr      z,.next
        bit     FB_TOP,c
        jr      nz,.top
        push    hl
        ld      hl,(dc_bef)
        inc     hl
        ld      (dc_bef),hl
        pop     hl
.top:   bit     FB_INLIST,c
        jr      nz,.next
        ld      de,7
        add     hl,de
        set     FB_DEL,(hl)
        ld      a,1
        ld      (sh_del),a
        bit     FB_TOP,c
        jr      nz,.next
        ld      hl,(dc_del)
        inc     hl
        ld      (dc_del),hl
        jr      .next
.folder:
        call    .flush
        pop     hl
        push    hl
        ld      (dc_cur),hl
        ld      hl,0
        ld      (dc_bef),hl
        ld      (dc_del),hl
.next:  pop     hl
        inc     hl
        jr      .e
.flush: ld      hl,(dc_cur)                 ; the counts into the folder before
        ld      a,h
        and     l
        inc     a
        ret     z
        call    pt_at
        ld      de,10
        add     hl,de
        ld      de,(dc_bef)
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        ld      de,(dc_del)
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ret

; ---- CRC-32 (zlib's)

; CT: its table, a byte of each value a page of 256.
crc_make:
        xor     a
.i:     push    af
        ld      e,a
        ld      d,0
        ld      hl,0
        ld      b,8
.bit:   srl     h
        rr      l
        rr      d
        rr      e
        jr      nc,.nx
        ld      a,h
        xor     $ed
        ld      h,a
        ld      a,l
        xor     $b8
        ld      l,a
        ld      a,d
        xor     $83
        ld      d,a
        ld      a,e
        xor     $20
        ld      e,a
.nx:    djnz    .bit
        pop     af
        push    af
        push    hl
        ld      l,a
        ld      h,high CT
        ld      (hl),e
        inc     h
        ld      (hl),d
        pop     bc
        inc     h
        ld      (hl),c
        inc     h
        ld      (hl),b
        pop     af
        inc     a
        jr      nz,.i
        ret

; NAMEBUF: a file. cr_val its CRC-32; carry if it cannot be read.
crc_file:
        call    d_off
        ld      hl,NAMEBUF
        call    at
        ld      a,'*'
        ld      b,MODE_READ
        rst     $08
        db      F_OPEN
        ret     c
        ld      (h_crc),a
        ld      hl,$ffff
        ld      (cr_val),hl
        ld      (cr_val + 2),hl
.piece: call    tick
        call    d_off
        ld      a,(h_crc)
        ld      hl,CB
        ld      bc,CB_SIZE
        call    read_to
        jp      c,card_fail
        ld      a,b
        or      c
        jr      z,.end
        push    bc
        exx
        pop     bc
        ld      hl,CB
        exx
        ld      de,(cr_val)
        ld      bc,(cr_val + 2)
.byte:  exx
        ld      a,(hl)
        inc     hl
        dec     bc
        exx
        xor     e
        ld      l,a
        ld      h,high CT
        ld      a,(hl)
        xor     d
        ld      e,a
        inc     h
        ld      a,(hl)
        xor     c
        ld      d,a
        inc     h
        ld      a,(hl)
        xor     b
        ld      c,a
        inc     h
        ld      b,(hl)
        exx
        ld      a,b
        or      c
        exx
        jr      nz,.byte
        ld      (cr_val),de
        ld      (cr_val + 2),bc
        jr      .piece
.end:   ld      hl,h_crc
        call    hclose
        ld      hl,cr_val
        ld      b,4
.x:     ld      a,(hl)
        cpl
        ld      (hl),a
        inc     hl
        djnz    .x
        or      a
        ret

        include "upd_plan_lib.asm"

; ---- texts

s_c:            db      "c:/", 0
s_readme:       db      "readme.txt", 0
s_nxc_ext:      db      ".nxc", 0
s_nfo_ext:      db      ".nfo", 0
s_nxb_ext:      db      ".nxb", 0
s_known_name:   db      "KNOWN.TXT", 0
s_known_file:   db      "c:/nxcupd/KNOWN.TXT", 0
s_obj_url:      db      "/nxc/o/", 0

; ---- variables

kn_on:          db      0                   ; the list has KNOWN.TXT:
kn_size:        ds      4                   ; its size,
kn_hex:         ds      16                  ; its hash's first 16 hex digits,
kn_dig:         ds      32                  ; its hash
q_neg:          db      0
q_x:            ds      4
nd_known:       db      0
nd_crc:         db      0
ud_fold:        dw      0                   ; undecided's: the folder of the files looked at
s1_fold:        dw      0
s2_list:        db      0
s2_i:           dw      0
cr_val:         ds      4
sm_size:        dw      0
sm_crc:         dw      0
dc_cur:         dw      0
dc_bef:         dw      0
dc_del:         dw      0
CB:             ds      CB_SIZE
        ds      (256 - ($ & 255)) & 255
CT:             ds      1024
plan_end:
        ASSERT  plan_end <= $7ffc, "PLAN is full"
        ds      $7ffc - $, 0
        db      "NXP1"
