; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; What PLAN (part 7, upd_plan.asm) and PLAN2 (part 8, upd_plan2.asm) both use, included in each one's MODULE, so each
; part has its own copy: the table of paths in the data pages, the hash of a path, a file read a line at a time, a
; line of FILES.TXT or of the record taken apart, the walk over c:/nxc as tools/nxc_update_ref.py's scan() makes it,
; and the yield. The block of values PLAN hands PLAN2 (sh_start to sh_end) is laid out the same in both.
;
; The table (two data pages, 1,024 entries of 16 bytes) holds a path's facts by the hash of its name in lower case:
; +0 the hash (32 bits) and +4 a second one (16 bits), +6 its type, +7 its flags, +8 and +12 two values. Data page 3
; holds the index (2,048 slots, each an entry's number + 1, by the hash's low 11 bits), the objects of the plan, and
; the block PLAN hands PLAN2.

PT_MAX          equ 1024
HI_AT           equ $4000                   ; data page 3: the index,
HI_HIGH_MASK    equ 7                       ; (2,048 slots: the hash's low 11 bits)
OT_AT           equ $5000                   ; the objects (PLAN2's), 8 bytes each,
OT_MAX          equ 448
SH_AT           equ $5e00                   ; and what PLAN hands PLAN2

T_FILE          equ 1                       ; a file of c:/nxc or a folder in it, as scan() lists it
T_FOLDER        equ 2                       ; a folder of c:/nxc, or one a new file of the list goes in
T_CLIP          equ 3                       ; a clip the list has
T_GONE          equ 4                       ; a clip of the record the list has not
T_MARK          equ 5                       ; a folder's name as NEWS.TXT has it once

; T_FILE's flags; +8 its size on the card, +12 the list's CRC, then the card's own
FB_INLIST       equ 0                       ; the list has it
FB_LSIZE        equ 1                       ; at the card's size
FB_RSEEN        equ 2                       ; the record's line for it taken
FB_OURS         equ 3                       ; nxc's
FB_CRCEQ        equ 4                       ; its CRC the list's
FB_KIND         equ 5                       ; a .nxc, a .nfo, a .nxb or nxc/README.txt: KNOWN.TXT may know it
FB_TOP          equ 6                       ; in c:/nxc itself
FB_DEL          equ 7                       ; to be deleted
; T_CLIP's; +8 the list's size, +12 its CRC
CB_RSEEN        equ 2
CB_TRUST        equ 3                       ; the record has it at the list's CRC and size
CB_SAME         equ 4                       ; the card's file is the list's
; T_GONE's
GB_DROP         equ 0                       ; the card has it, a file: deleted
; T_FOLDER's; +8 its entries, +10 nxc's files in it, +12 those deleted, +14 files new in it
DB_CARD         equ 0
DB_UNDER        equ 1                       ; its name starts with _
DB_CHG          equ 2                       ; a file of it written
DB_NEW          equ 3
DB_UPD          equ 4

LB_MAX          equ 336                     ; a line kept: a file list's is at most 327
IOB_SIZE        equ 512
F_STAT_         equ $ac
F_UNLINK_       equ $ad
LIST_HASH       equ 0                       ; a list line's fields
LIST_CRC        equ 65
LIST_SIZE       equ 74

; ---- the block PLAN hands PLAN2

sh_start:
fx_on:          ds      3                   ; the loader's three (LOADER) in the list,
fx_same:        ds      3                   ; the card's the same (same()),
fx_crc:         ds      12                  ; their CRCs,
fx_size:        ds      12                  ; sizes
fx_dig:         ds      96                  ; and hashes
pt_n:           dw      0                   ; entries in the table
s1_n:           dw      0                   ; of them the scan's
sh_del:         db      0                   ; a file to delete
sh_end:
SH_SIZE         equ     sh_end - sh_start

; ---- the end and the yield

; A: the result. Every file open closed, from anywhere in the part.
pl_end:
        ld      sp,(pl_sp)
        push    af
        ld      hl,HND
        ld      b,HND_N
.c:     push    bc
        push    hl
        call    hclose
        pop     hl
        pop     bc
        inc     hl
        djnz    .c
        pop     af
        pop     iy
        pop     ix
        ret

card_fail:
        ld      a,E_CARD
        jr      pl_end

; A yield once a frame has gone (task_yield); E_CANCEL if the launcher wants the task to end. Keeps all.
tick:   push    af
        push    hl
        ld      hl,(frames)
        ld      a,(tk_last)
        cp      l
        jr      z,.same
        ld      a,l
        ld      (tk_last),a
        call    task_yield
        jr      c,.stop
.same:  pop     hl
        pop     af
        ret
.stop:  ld      a,E_CANCEL
        jr      pl_end

; Page 10 at 0x4000, for NextZXOS. Keeps all.
d_off:  push    af
        ld      a,BASIC_MMU2
        call    map2
        pop     af
        ret

; HL: a handle's place. Closed if open.
hclose: call    d_off
        jp      close_at

; ---- the table

; HL: an entry's number. Its page at 0x4000, HL its place.
pt_at:  push    de
        push    hl
        ld      a,h                         ; the page: number / 512
        srl     a
        ld      e,a
        ld      d,0
        ld      hl,upd_dpages
        add     hl,de
        ld      a,(hl)
        call    map2
        pop     hl
        ld      a,h
        and     1
        ld      h,a
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,$4000
        add     hl,de
        pop     de
        ret

; HL: a slot of the index. Data page 3 at 0x4000, HL its place.
hi_at:  ld      a,(upd_dpages + 2)
        call    map2
        add     hl,hl
        ld      de,HI_AT
        add     hl,de
        ret

; A: a type. Z if the entry of hk_a, hk_b and that type is there: HL its place (its page mapped), pt_i its number.
; NZ if not: pt_slot the slot a new one takes.
pt_find:
        ld      (pf_type),a
        ld      hl,(hk_a)
        ld      a,h
        and     HI_HIGH_MASK
        ld      h,a
.probe: ld      (pt_slot),hl
        call    hi_at
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      e
        jr      z,.none
        dec     de
        ld      (pt_i),de
        ex      de,hl
        call    pt_at
        push    hl
        ld      de,hk_a
        ld      b,6
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        djnz    .cmp
        ld      a,(pf_type)
        cp      (hl)
        jr      nz,.next
        pop     hl
        ret
.next:  pop     hl
        ld      hl,(pt_slot)
        inc     hl
        ld      a,h
        and     HI_HIGH_MASK
        ld      h,a
        jr      .probe
.none:  or      1
        ret

; A: a type. After pt_find has not found it: the entry made, its flags and values 0. HL its place, pt_i its
; number. E_NO_RAM if the table is full.
pt_add: ld      (pf_type),a
        ld      hl,(pt_n)
        ld      de,PT_MAX
        or      a
        sbc     hl,de
        ld      a,E_NO_RAM
        jp      nc,pl_end
        ld      hl,(pt_slot)
        call    hi_at
        ld      de,(pt_n)
        ld      (pt_i),de
        inc     de
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      (pt_n),de
        ld      hl,(pt_i)
        call    pt_at
        push    hl
        ex      de,hl
        ld      hl,hk_a
        ld      bc,6
        ldir
        ld      a,(pf_type)
        ld      (de),a
        inc     de
        ld      h,d
        ld      l,e
        ld      (hl),0
        inc     de
        ld      bc,8
        ldir
        pop     hl
        ret

; The type and flags of entry HL (its number): A the type, C the flags, HL its place.
pt_kind:
        call    pt_at
        push    hl
        ld      de,6
        add     hl,de
        ld      a,(hl)
        inc     hl
        ld      c,(hl)
        pop     hl
        ret

; ---- the hash of a name

; The hash begun: h x 33 + each byte from 5381 (32 bits), and a second: rotated by 3, each byte XORed in (16 bits).
hash_init:
        ld      hl,5381
        ld      (hk_a),hl
        ld      hl,0
        ld      (hk_a + 2),hl
        ld      (hk_b),hl
        ret

; HL: a text: each character to its 0 added (in lower case, as every hash but T_MARK's). HL at its 0.
hash_text:
        ld      a,(hl)
        or      a
        ret     z
        call    hash_ch
        inc     hl
        jr      hash_text

; HL: a text, B (1 or more) characters of it added. HL after them.
hash_n: ld      a,(hl)
        call    hash_ch
        inc     hl
        djnz    hash_n
        ret

; A: a character added, in lower case unless hk_cs. Keeps BC, DE, HL.
hash_ch:
        push    hl
        push    de
        push    bc
        ld      c,a
        ld      a,(hk_cs)
        or      a
        ld      a,c
        call    z,lower
        ld      (hk_c),a
        ld      hl,(hk_b)
        ld      b,3
.r:     add     hl,hl
        jr      nc,.r0
        inc     l
.r0:    djnz    .r
        xor     l
        ld      l,a
        ld      (hk_b),hl
        ld      hl,(hk_a)
        ld      de,(hk_a + 2)
        ld      b,5
.sh:    add     hl,hl
        rl      e
        rl      d
        djnz    .sh
        ld      bc,(hk_a)
        add     hl,bc
        ex      de,hl
        ld      bc,(hk_a + 2)
        adc     hl,bc
        ex      de,hl
        ld      a,(hk_c)
        ld      c,a
        ld      b,0
        add     hl,bc
        jr      nc,.n
        inc     de
.n:     ld      (hk_a),hl
        ld      (hk_a + 2),de
        pop     bc
        pop     de
        pop     hl
        ret

; HL: a path. The hash of its folder: its text to its second '/', that '/' too (in lower case). Z if it has exactly
; two (nxc/FOLDER/NAME), NZ if not (and no hash made).
hash_folder:
        push    hl
        call    slashes
        pop     hl
        cp      2
        ret     nz
        push    hl
        call    hash_init
        pop     hl
        ld      b,2
.c:     ld      a,(hl)
        inc     hl
        cp      '/'
        push    af
        call    hash_ch
        pop     af
        jr      nz,.c
        djnz    .c
        xor     a
        ret

; HL: a text. A: how many '/' it has (255 at most).
slashes:
        ld      c,0
.c:     ld      a,(hl)
        inc     hl
        or      a
        jr      z,.e
        cp      '/'
        jr      nz,.c
        inc     c
        jr      nz,.c
        dec     c
        jr      .c
.e:     ld      a,c
        ret

; ---- text

; Z if the path at HL is a clip's: it starts with nxc/_games/show, without regard to case (is_clip).
is_clip:
        ld      de,s_clips
; Z if the text at HL starts with DE's (lower case), without regard to case. HL after it.
starts_ci:
.c:     ld      a,(de)
        or      a
        ret     z
        ld      c,a
        ld      a,(hl)
        call    lower
        cp      c
        ret     nz
        inc     hl
        inc     de
        jr      .c

; Z if the text at HL is DE's (lower case), without regard to case.
same_ci:
        call    starts_ci
        ret     nz
        ld      a,(hl)
        or      a
        ret

; Z if the text at HL is DE's exactly.
same_ex:
        ld      a,(de)
        cp      (hl)
        ret     nz
        or      a
        ret     z
        inc     hl
        inc     de
        jr      same_ex

lower:  cp      'A'
        ret     c
        cp      'Z' + 1
        ret     nc
        or      $20
        ret

; Carry if A is a digit.
is_dig: cp      '0'
        ccf
        ret     nc
        cp      '9' + 1
        ret

; A: a character. Its value, no carry, if a lower-case hex digit; carry if not.
hex_val:
        cp      '0'
        ret     c
        cp      '9' + 1
        jr      nc,.l
        sub     '0'
        ret
.l:     cp      'a'
        ret     c
        cp      'f' + 1
        ccf
        ret     c
        sub     'a' - 10
        ret

; HL: two hex digits. A their byte, HL after them. Keeps B, DE.
hex_byte:
        ld      a,(hl)
        call    hex_val
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      c,a
        inc     hl
        ld      a,(hl)
        call    hex_val
        or      c
        inc     hl
        ret

; HL: hex digits, DE: where, B: bytes. Their bytes at DE, in order; HL and DE after.
hex_bytes:
        call    hex_byte
        ld      (de),a
        inc     de
        djnz    hex_bytes
        ret

; HL: 8 lower-case hex digits; DE: 4 bytes for their value, little-endian. Z if they are, HL after them.
hex32:  push    hl
        ld      b,8
.c:     ld      a,(hl)
        call    hex_val
        jr      c,.no
        inc     hl
        djnz    .c
        pop     hl
        inc     de
        inc     de
        inc     de
        ld      b,4
.b:     call    hex_byte
        ld      (de),a
        dec     de
        djnz    .b
        cp      a
        ret
.no:    pop     hl
        or      1
        ret

; HL: digits; DE: 4 bytes for their value (its low 32 bits). Z if there is at least one, HL after them.
number32:
        ld      a,(hl)
        call    is_dig
        jr      nc,.no
        push    de
        ld      de,0
        ld      (n32),de
        ld      (n32 + 2),de
.d:     ld      a,(hl)
        call    is_dig
        jr      nc,.end
        inc     hl
        push    hl
        sub     '0'
        ld      (n32_dig),a
        ld      hl,(n32)                    ; x 10: x 2, kept, then x 8, the two added
        ld      de,(n32 + 2)
        add     hl,hl
        rl      e
        rl      d
        ld      (n32b),hl
        ld      (n32b + 2),de
        add     hl,hl
        rl      e
        rl      d
        add     hl,hl
        rl      e
        rl      d
        ld      bc,(n32b)
        add     hl,bc
        ex      de,hl
        ld      bc,(n32b + 2)
        adc     hl,bc
        ex      de,hl
        ld      a,(n32_dig)                 ; and the digit
        ld      c,a
        ld      b,0
        add     hl,bc
        jr      nc,.nc
        inc     de
.nc:    ld      (n32),hl
        ld      (n32 + 2),de
        pop     hl
        jr      .d
.end:   pop     de
        push    hl
        ld      hl,n32
        ld      bc,4
        ldir
        pop     hl
        cp      a
        ret
.no:    or      1
        ret

; ---- the lines of a file

; HL: a file's name in full; DE: what to call for each line, in LB (0-ended, its CR at the end dropped; lb_over if
; it was longer than LB_MAX), ln_n the lines before it, ln_at where it starts in the file. Lines end in LF, as
; lines_of() takes them. Carry if the file cannot be opened.
lines:  ld      (ln_call),de
        call    d_off
        call    open_read
        ret     c
        ld      (h_in),a
        xor     a
        ld      (lb_over),a
        ld      h,a
        ld      l,a
        ld      (lb_len),hl
        ld      (ln_n),hl
        ld      (ln_base),hl
        ld      (ln_base + 2),hl
        ld      (ln_at),hl
        ld      (ln_at + 2),hl
.chunk: call    tick
        call    d_off
        ld      a,(h_in)
        ld      hl,IOB
        ld      bc,IOB_SIZE
        call    read_to
        jp      c,card_fail
        ld      a,b
        or      c
        jr      z,.end
        ld      (ln_cnt),bc
        ld      hl,IOB
.byte:  ld      a,(hl)
        inc     hl
        push    hl
        push    bc
        cp      10
        jr      z,.lf
        ld      e,a
        ld      hl,(lb_len)
        ld      bc,LB_MAX
        or      a
        sbc     hl,bc
        jr      nc,.over
        add     hl,bc
        ld      bc,LB
        add     hl,bc
        ld      (hl),e
        ld      hl,(lb_len)
        inc     hl
        ld      (lb_len),hl
        jr      .on
.over:  ld      a,1
        ld      (lb_over),a
        jr      .on
.lf:    ld      de,IOB                      ; the next line's place: the piece's, and how far in
        or      a
        sbc     hl,de
        ld      de,(ln_base)
        add     hl,de
        ld      (ln_nx),hl
        ld      hl,(ln_base + 2)
        ld      de,0
        adc     hl,de
        ld      (ln_nx + 2),hl
        call    ln_emit
        ld      hl,ln_nx
        ld      de,ln_at
        ld      bc,4
        ldir
.on:    pop     bc
        pop     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        ld      hl,(ln_base)                ; the piece's length counted
        ld      de,(ln_cnt)
        add     hl,de
        ld      (ln_base),hl
        jp      nc,.chunk
        ld      hl,(ln_base + 2)
        inc     hl
        ld      (ln_base + 2),hl
        jp      .chunk
.end:   ld      hl,(lb_len)
        ld      a,h
        or      l
        call    nz,ln_emit
        ld      hl,h_in
        call    hclose
        or      a
        ret

ln_emit:
        ld      hl,(lb_len)
        ld      a,(lb_over)
        or      a
        jr      nz,.put
        ld      a,h
        or      l
        jr      z,.put
        ld      de,LB - 1
        add     hl,de
        ld      a,(hl)
        cp      13
        jr      nz,.put
        ld      hl,(lb_len)
        dec     hl
        ld      (lb_len),hl
.put:   ld      hl,(lb_len)
        ld      de,LB
        add     hl,de
        ld      (hl),0
        call    .go
        ld      hl,(ln_n)
        inc     hl
        ld      (ln_n),hl
        xor     a
        ld      (lb_over),a
        ld      h,a
        ld      l,a
        ld      (lb_len),hl
        ret
.go:    call    tick
        ld      hl,(ln_call)
        jp      (hl)

; NZ if the line is the file's first or too long: a line routine's first words, so it is passed over.
ln_body:
        ld      a,(lb_over)
        or      a
        ret     nz
        ld      hl,(ln_n)
        ld      a,h
        or      l
        jr      z,.first
        xor     a
        ret
.first: or      1
        ret

; A line of FILES.TXT (CHECK has seen that each is right): rw_crc, rw_size, rw_kind, rw_path.
row_parse:
        ld      hl,LB + LIST_CRC
        ld      de,rw_crc
        call    hex32
        ld      hl,LB + LIST_SIZE
        ld      de,rw_size
        call    number32
        inc     hl
        ld      a,(hl)
        ld      (rw_kind),a
        inc     hl
        inc     hl
        ld      (rw_path),hl
        ret

; A line of the record or of KNOWN.TXT, "CRC SIZE PATH" (the CRC 8 lower-case hex digits, the size digits, the path
; at least a character): Z if it is one, rc_crc, rc_size, rc_path.
rec_parse:
        ld      hl,LB
        ld      de,rc_crc
        call    hex32
        ret     nz
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        ld      de,rc_size
        call    number32
        ret     nz
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        ld      (rc_path),hl
        ld      a,(hl)
        or      a
        jr      z,.no
        cp      a
        ret
.no:    or      1
        ret

; ---- folders

; NAMEBUF: a folder. Opened for F_READDIR (long names): A its handle; carry if it cannot be.
dir_open:
        call    d_off
        ld      hl,NAMEBUF
        ld      a,(NAMEBUF + 3)             ; the card's top: as it is
        or      a
        jr      z,.top
        call    at
        jr      .go
.top:   push    hl
        pop     ix
.go:    ld      a,'*'
        ld      b,DIR_LFN
        rst     $08
        db      F_OPENDIR
        ret

; A: a folder's handle. Its next entry into DIRENT, "." and ".." passed over: NZ, or Z at its end.
dir_next:
        ld      (dn_h),a
.again: call    tick
        call    d_off
        ld      a,(dn_h)
        ld      hl,DIRENT
        push    hl
        pop     ix
        rst     $08
        db      F_READDIR
        jp      c,card_fail
        or      a
        ret     z
        ld      hl,DIRENT + 1
        ld      a,(hl)
        cp      '.'
        jr      nz,.ok
        inc     hl
        ld      a,(hl)
        or      a
        jr      z,.again
        cp      '.'
        jr      nz,.ok
        inc     hl
        ld      a,(hl)
        or      a
        jr      z,.again
.ok:    or      1
        ret

; DIRENT's size, after its name, its 0 and its date, to en_size.
ent_size:
        ld      hl,DIRENT + 1
        xor     a
        ld      bc,0
        cpir
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        ld      de,en_size
        ld      bc,4
        ldir
        ret

; c:/nxc and each folder in it, as scan() looks at them: but c:/nxc/_cache; in a folder every entry counted, and the
; clips (nxc/_games/SHOW...) passed over; at the top INSTALLED.TXT, NEWS.TXT and LAUNCH.DAT passed over. For each
; folder (wk_folder): DIRENT its entry, the hash of "nxc/folder/" made; after its entries (wk_fend): HL their count.
; For each file (wk_file): DIRENT its entry, the hash of its path made, wk_top 1 at the top, NAMEBUF its folder
; ("c:/nxc" or "c:/nxc/FOLDER") and wk_end that name's 0. No c:/nxc: nothing.
walk:   ld      hl,s_nxc_full
        ld      de,NAMEBUF
        call    copy_text
        call    dir_open
        ret     c
        ld      (h_dir),a
.entry: ld      a,(h_dir)
        call    dir_next
        jp      z,.end
        ld      a,(DIRENT)
        and     $10
        jr      nz,.folder
        ld      hl,DIRENT + 1               ; a file at the top
        ld      ix,s_top_skip
.skip:  push    ix
        pop     de
        push    hl
        call    same_ci
        pop     hl
        jr      z,.entry
.past:  ld      a,(ix+0)
        inc     ix
        or      a
        jr      nz,.past
        ld      a,(ix+0)
        or      a
        jr      nz,.skip
        call    hash_init
        ld      hl,s_nxc_slash
        call    hash_text
        ld      hl,DIRENT + 1
        call    hash_text
        ld      a,1
        ld      (wk_top),a
        ld      hl,NAMEBUF + 6              ; its folder: c:/nxc
        ld      (hl),0
        ld      (wk_end),hl
        call    .file
        jr      .entry
.folder:
        ld      hl,DIRENT + 1
        ld      de,s_cache
        call    same_ci
        jr      z,.entry
        call    hash_init
        ld      hl,s_nxc_slash
        call    hash_text
        ld      hl,DIRENT + 1
        call    hash_text
        ld      a,'/'
        call    hash_ch
        ld      hl,hk_a
        ld      de,wk_hash
        ld      bc,6
        ldir
        ld      hl,DIRENT + 1               ; _games: its clips passed over
        ld      de,s_games
        call    same_ci
        ld      a,0
        jr      nz,.g
        inc     a
.g:     ld      (wk_games),a
        ld      hl,(wk_folder)
        call    .go
        ld      de,NAMEBUF + 6              ; c:/nxc/FOLDER
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIRENT + 1
        call    copy_text
        ld      (wk_end),de
        call    dir_open
        ld      hl,0
        ld      (wk_n),hl
        jr      c,.counted
        ld      (h_dir2),a
.in:    ld      a,(h_dir2)
        call    dir_next
        jr      z,.in_end
        ld      hl,(wk_n)
        inc     hl
        ld      (wk_n),hl
        ld      a,(DIRENT)
        and     $10
        jr      nz,.in
        ld      a,(wk_games)
        or      a
        jr      z,.take
        ld      hl,DIRENT + 1
        ld      de,s_show
        call    starts_ci
        jr      z,.in
.take:  ld      hl,wk_hash
        ld      de,hk_a
        ld      bc,6
        ldir
        ld      hl,DIRENT + 1
        call    hash_text
        xor     a
        ld      (wk_top),a
        call    .file
        jr      .in
.in_end:
        ld      hl,h_dir2
        call    hclose
.counted:
        call    .fend
        jp      .entry
.end:   ld      hl,h_dir
        jp      hclose
.fend:  ld      hl,(wk_fend)                ; HL: the count, to wk_fend
        push    hl
        ld      hl,(wk_n)
        ret
.file:  call    ent_size
        ld      hl,(wk_file)
.go:    jp      (hl)

; ---- texts

s_nxc_full:     db      "c:/nxc", 0
s_nxc_slash:    db      "nxc/", 0
s_cache:        db      "_cache", 0
s_games:        db      "_games", 0
s_show:         db      "show", 0
s_clips:        db      "nxc/_games/show", 0
s_top_skip:     db      "installed.txt", 0, "news.txt", 0, "launch.dat", 0, 0
s_files_txt:    db      "c:/nxcupd/FILES.TXT", 0
s_record_txt:   db      "c:/nxc/INSTALLED.TXT", 0
s_fixed:        db      "dot/NXCLOAD", 0, "nextzxos/NXCHAND.BAS", 0, "dot/NXC", 0

; ---- variables

pl_sp:          dw      0
HND:                                        ; the files and folders open, closed at the end (0: none)
h_in:           db      0                   ; lines' file
h_dir:          db      0                   ; walk's c:/nxc,
h_dir2:         db      0                   ; and a folder in it
h_crc:          db      0                   ; a file read for its CRC
h_srch:         db      0                   ; a folder looked through for a name
h_plan:         db      0                   ; PLAN.NEW,
h_rec:          db      0                   ; RECORD.STG,
h_objs:         db      0                   ; OBJS.STG,
h_news:         db      0                   ; NEWS.STG
h_c1:           db      0                   ; two files compared
h_c2:           db      0
HND_N           equ     $ - HND
hk_a:           ds      4                   ; the hash (hk_b straight after it: the 6 bytes an entry starts with)
hk_b:           dw      0
hk_cs:          db      0                   ; the hash as the characters are, not in lower case
hk_c:           db      0
pt_slot:        dw      0
pt_i:           dw      0
pf_type:        db      0
tk_last:        db      0
lb_len:         dw      0
lb_over:        db      0
ln_n:           dw      0
ln_call:        dw      0
ln_base:        ds      4                   ; where the piece read starts in the file,
ln_cnt:         dw      0                   ; its length,
ln_at:          ds      4                   ; where the line starts,
ln_nx:          ds      4                   ; and the next
dn_h:           db      0
wk_hash:        ds      6
wk_games:       db      0
wk_top:         db      0
wk_n:           dw      0
wk_end:         dw      0
wk_folder:      dw      0
wk_file:        dw      0
wk_fend:        dw      0
rw_crc:         ds      4                   ; a list line's CRC,
rw_size:        ds      4                   ; size,
rw_kind:        db      0                   ; c or r,
rw_path:        dw      0                   ; path
rc_crc:         ds      4                   ; a record line's
rc_size:        ds      4
rc_path:        dw      0
en_size:        ds      4                   ; a folder entry's size
n32:            ds      4
n32b:           ds      4
n32_dig:        db      0
STATB:          ds      16
LB:             ds      LB_MAX + 1
IOB:            ds      IOB_SIZE
DIRENT:         ds      DIR_SIZE
