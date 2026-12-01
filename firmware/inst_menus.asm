; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX's item in the NextZXOS main menu, menu 0 of c:/nextzxos/enMenus.cfg, by tools/setup_card.py's
; with_menu_item (INSTALL and UPDATE) and without_menu_item (REMOVE), byte for byte. enMenus.cfg is read into a page
; of its own (MENU_PAGE_AT) and the card's enMenus-example.cfg, for the stock menu 0, into another (EX_PAGE_AT); the
; new file is written whole and swapped in by replace_file, as browser.cfg is. Part of install.asm.

MN_NOTHING      equ 0                       ; mn_plan
MN_ADDED        equ 1
MN_REPLACED     equ 2
MN_ALREADY      equ 3
MN_FULL         equ 4                       ; menu 0 has 10 items: left alone
MN_NONE         equ 5                       ; no menu 0 to put it in
MN_BIG          equ 6                       ; enMenus.cfg is over 8K: left alone
MN_TAKEN        equ 7                       ; REMOVE: NXC's item taken out (or all of menu 0, which NXC made)
MN_DELETE       equ 8                       ; REMOVE: the file goes, NXC made it
MENU_MAX        equ $2000
MENU_ITEMS_MAX  equ 10
DROP_OURS       equ 1                       ; mn_drop, em_drop: NXC's items among menu 0's options left out
DROP_MENU       equ 2                       ; all of menu 0 left out

; ---- reading

; enMenus.cfg into its page if it is there (mn_have 1, mn_size, mn_attr), and enMenus-example.cfg into its own
; (ex_size; 0 if it is not there). mn_bak 1 if enMenus.cfg's backup is there. mn_plan MN_BIG if enMenus.cfg is over
; 8K (it is then not read), MN_NOTHING if not. Carry and A if there is no memory or a file cannot be read.
mn_read:
        xor     a
        ld      (mn_have),a
        ld      (mn_plan),a
        ld      (mn_bak),a
        ld      h,a
        ld      l,a
        ld      (mn_size),hl
        ld      (ex_size),hl
        ld      hl,c_menus_bak
        call    set_pa
        call    stat_pa
        jr      c,.file
        ld      a,1
        ld      (mn_bak),a
.file:
        ld      hl,c_menus
        call    set_pa
        call    stat_pa
        jr      c,.example
        ld      a,(STATBUF+2)
        ld      (mn_attr),a
        ld      a,MENU_PAGE_AT
        call    mn_load
        ret     c
        ld      a,MN_BIG
        jr      z,.big
        ld      (mn_size),hl
        ld      a,1
        ld      (mn_have),a
        jr      .example
.big:
        ld      (mn_plan),a
.example:
        ld      hl,c_menus_ex
        call    set_pa
        call    stat_pa
        ccf
        ret     nc
        ld      a,EX_PAGE_AT
        call    mn_load
        ret     c
        ret     z                           ; (over 8K: as if it were not there)
        ld      (ex_size),hl
        ret

; The file named in PA, STATBUF its F_STAT, into single page A. NZ and HL its length if it was read; Z if it is over
; 8K, not read. Carry and A if it cannot be read.
mn_load:
        ld      (mn_page),a
        ld      hl,(STATBUF+9)
        ld      a,h
        or      l
        jr      nz,.big
        ld      hl,(STATBUF+7)
        ld      de,MENU_MAX + 1
        or      a
        sbc     hl,de
        jr      nc,.big
        ld      a,(mn_page)
        call    buf_page
        ret     c
        ld      hl,(STATBUF+7)
        ld      a,h
        or      l
        jr      z,.read                     ; (empty: nothing to read)
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        ret     c
        ld      (handle),a
        ld      a,(mn_page)
        call    buf_page
        ld      a,(handle)
        ld      ix,$6000
        ld      bc,(STATBUF+7)
        rst     8
        db      F_READ
        push    af
        push    bc
        call    close_handle
        pop     de
        pop     af
        ret     c
        ld      hl,(STATBUF+7)              ; all of it?
        or      a
        sbc     hl,de
        ld      a,ERR_DAMAGED
        scf
        ret     nz
        ld      hl,(STATBUF+7)
.read:
        ld      a,1
        or      a                           ; NZ, NC
        ret
.big:
        xor     a                           ; Z, NC
        ret

; ---- lines

; One line from HL, as Python's bytes.splitlines(keepends=True) splits the text up to ml_end. Carry if HL is at the
; end; otherwise DE is its start, BC the end of its text (its CR, LF or CR LF after), HL the next line's start.
ml_line:
        ld      de,(ml_end)
        call    cp_hl_de
        ccf
        ret     c
        push    hl
.scan:
        call    cp_hl_de
        jr      nc,.end
        ld      a,(hl)
        cp      10
        jr      z,.lf
        cp      13
        jr      z,.cr
        inc     hl
        jr      .scan
.cr:
        ld      b,h
        ld      c,l
        inc     hl
        call    cp_hl_de
        jr      nc,.ended
        ld      a,(hl)
        cp      10
        jr      nz,.ended
        inc     hl
        jr      .ended
.lf:
        ld      b,h
        ld      c,l
        inc     hl
        jr      .ended
.end:
        ld      b,h
        ld      c,l
.ended:
        pop     de
        or      a
        ret

cp_hl_de:                                   ; carry if HL < DE. Keeps every register but A, F.
        or      a
        sbc     hl,de
        add     hl,de
        ret

hl_at_bc:                                   ; Z if HL = BC. Keeps every register but A.
        ld      a,h
        cp      b
        ret     nz
        ld      a,l
        cp      c
        ret

; What the line DE..BC is, as menu_section reads it (stripped of spaces, tabs, VT and FF at both ends): A 2 for menu
; 0's "=0" line ("=00" too), 1 for another menu's, 0 for neither; ml_blank 1 if nothing is left. Keeps BC, DE, HL.
ml_kind:
        push    hl
        push    de
        push    bc
        call    ml_trim
        call    hl_at_bc
        ld      a,1
        jr      z,.blank
        xor     a
        ld      (ml_blank),a
        ld      a,(hl)
        cp      '='
        jr      nz,.none
        inc     hl
        call    hl_at_bc
        jr      z,.none                     ; "=" alone
        ld      e,2                         ; 2 while every digit is 0
.digit:
        ld      a,(hl)
        sub     '0'
        cp      10
        jr      nc,.none
        or      a
        jr      z,.zero
        ld      e,1
.zero:
        inc     hl
        call    hl_at_bc
        jr      nz,.digit
        ld      a,e
        jr      .out
.blank:
        ld      (ml_blank),a
.none:
        xor     a
.out:
        pop     bc
        pop     de
        pop     hl
        ret

; HL..BC: the line DE..BC without spaces, tabs, VT and FF at either end.
ml_trim:
        ex      de,hl
.lead:
        call    hl_at_bc
        ret     z
        ld      a,(hl)
        call    is_space
        jr      nz,.trail
        inc     hl
        jr      .lead
.trail:                                     ; (a character that is not one is at HL: this stops there at most)
        dec     bc
        ld      a,(bc)
        call    is_space
        jr      z,.trail
        inc     bc
        ret

is_space:                                   ; Z for a space, tab, VT or FF
        cp      ' '
        ret     z
        cp      9
        ret     z
        cp      11
        ret     z
        cp      12
        ret

; Z if the option line DE..BC's action (what follows its first ':', without spaces, in lower case) is the word at HL,
; alone or followed by ':', as setup_card.py's action_is reads it. Keeps BC, DE.
ml_action:
        push    de
.colon:
        ld      a,d
        cp      b
        jr      nz,.c1
        ld      a,e
        cp      c
        jr      z,.no
.c1:
        ld      a,(de)
        inc     de
        cp      ':'
        jr      nz,.colon
.word:
        ld      a,(hl)
        or      a
        jr      z,.end
        call    ac_next
        jr      c,.no
        cp      (hl)
        jr      nz,.no
        inc     hl
        jr      .word
.end:
        call    ac_next
        jr      c,.yes
        cp      ':'
        jr      z,.yes
.no:
        or      1
        pop     de
        ret
.yes:
        xor     a
        pop     de
        ret

; A: the next character from DE up to BC that is not a space, in lower case, DE after it. Carry at the end.
ac_next:
        ld      a,d
        cp      b
        jr      nz,.get
        ld      a,e
        cp      c
        scf
        ret     z
.get:
        ld      a,(de)
        inc     de
        cp      ' '
        jr      z,ac_next
        call    lower
        or      a
        ret

ml_ours:                                    ; Z if the line DE..BC is NXC's item (runs .nxc). Keeps BC, DE.
        ld      hl,w_nxc
        jr      ml_action
ml_browser:                                 ; Z if it is the Browser
        ld      hl,w_browser
        jr      ml_action

; ---- menu 0

; Maps page A (MENU_PAGE_AT or EX_PAGE_AT, mn_src), its text's end in ml_end, and finds menu 0 in it: mz_first (its
; "=0" line), mz_end (after its last line: the next menu's or the text's end), mz_opts (its first option, after the
; title), mz_title (0: no title line; 1: a title with no line ending; 2: a title). Carry if there is no menu 0.
mn_find0:
        ld      (mn_src),a
        call    buf_page
        ret     c
        ld      hl,(mn_size)
        ld      a,(mn_src)
        cp      MENU_PAGE_AT
        jr      z,.size
        ld      hl,(ex_size)
.size:
        ld      de,$6000
        add     hl,de
        ld      (ml_end),hl
        ex      de,hl
.line:
        call    ml_line
        ret     c
        call    ml_kind
        cp      2
        jr      nz,.line
        ld      (mz_first),de
        ld      (mz_end),hl
        ld      (mz_opts),hl
        xor     a
        ld      (mz_title),a
        call    ml_line                     ; the title
        jr      c,.found
        call    ml_kind
        or      a
        jr      nz,.found                   ; another menu straight after: none
        push    hl
        or      a
        sbc     hl,bc
        pop     hl
        ld      a,1
        jr      z,.titled
        inc     a
.titled:
        ld      (mz_title),a
        ld      (mz_opts),hl
.rest:
        ld      (mz_end),hl
        call    ml_line
        jr      c,.found
        call    ml_kind
        or      a
        jr      z,.rest
.found:
        or      a
        ret

; Menu 0's options, mz_opts to mz_end (its page mapped): mz_items (the lines with something on them), mz_ours (NXC's
; items) and mz_ours_at (the first one), mz_at (where an item after the Browser goes; 0 if there is no Browser).
mz_look:
        xor     a
        ld      (mz_items),a
        ld      (mz_ours),a
        ld      h,a
        ld      l,a
        ld      (mz_at),hl
        ld      hl,(mz_end)
        ld      (ml_end),hl
        ld      hl,(mz_opts)
.line:
        call    ml_line
        jr      c,.done
        call    ml_kind
        ld      a,(ml_blank)
        or      a
        jr      nz,.line
        ld      a,(mz_items)
        inc     a
        ld      (mz_items),a
        push    hl
        call    ml_ours
        pop     hl
        jr      nz,.browser
        ld      a,(mz_ours)
        or      a
        jr      nz,.counted
        ld      (mz_ours_at),de
.counted:
        inc     a
        ld      (mz_ours),a
        jr      .line
.browser:
        ld      a,(mz_at+1)                 ; (the first Browser only)
        or      a
        jr      nz,.line
        push    hl
        call    ml_browser
        pop     hl
        jr      nz,.line
        ld      (mz_at),hl                  ; after it
        call    hl_at_bc
        jr      nz,.line
        ld      (mz_at),de                  ; (with no line ending, it is the last line: before it)
        jr      .line
.done:
        or      a
        ret

; The line ending of the first line from HL that has one, up to ml_end, into mn_ending and mn_end_len: LF if none has.
mn_ending_from:
        ld      a,10
        ld      (mn_ending),a
        ld      a,1
        ld      (mn_end_len),a
.line:
        call    ml_line
        ret     c
        push    hl
        or      a
        sbc     hl,bc
        ld      a,l
        pop     hl
        jr      z,.line
        ld      (mn_end_len),a
        ld      a,(bc)
        ld      (mn_ending),a
        inc     bc
        ld      a,(bc)
        ld      (mn_ending+1),a
        ret

; mn_hdr: where enMenus.cfg's first menu starts, or its end (MENU_PAGE_AT mapped, ml_end set by mn_find0). Carry if
; there is none and its last line has no line ending: nothing can go after it.
mn_first_menu:
        ld      hl,$6000
        ld      c,1                         ; (an empty file: as if ended)
.line:
        push    bc
        call    ml_line
        jr      c,.end
        call    ml_kind
        or      a
        jr      nz,.menu
        pop     af                          ; (drop the flag kept)
        call    hl_at_bc                    ; NZ: this line is ended
        ld      c,0
        jr      z,.line
        inc     c
        jr      .line
.menu:
        pop     af
        ld      (mn_hdr),de
        or      a
        ret
.end:
        pop     bc
        ld      (mn_hdr),hl
        ld      a,c
        sub     1                           ; carry if the last line had no ending
        ret

mn_item_line:                               ; LINEBUF: the item and its line ending, DE after them
        ld      hl,menu_item
        ld      de,LINEBUF
        ld      bc,MENU_ITEM_LEN
        ldir
        ld      hl,mn_ending
        ld      a,(mn_end_len)
        ld      c,a
        ldir
        ret

; Z if the line at mz_ours_at, its ending too, is the item and its line ending (its page mapped, ml_end set).
mn_is_item:
        call    mn_item_line
        push    de
        ld      hl,(mz_ours_at)
        call    ml_line                     ; DE..HL: the line
        or      a
        sbc     hl,de
        ld      b,h                         ; BC: its length
        ld      c,l
        pop     hl
        push    de
        ld      de,LINEBUF
        or      a
        sbc     hl,de                       ; the item's
        pop     de
        or      a
        sbc     hl,bc
        ret     nz
        ld      hl,LINEBUF
.byte:
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     de
        inc     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        ret

; ---- INSTALL and UPDATE

; mn_plan by with_menu_item: MN_ADDED or MN_REPLACED (mn_at: where the item goes, in mn_src's page; NXC's other items
; dropped), MN_ALREADY, MN_FULL, MN_NONE; MN_BIG from mn_read. mn_src: MENU_PAGE_AT if menu 0 is enMenus.cfg's,
; EX_PAGE_AT for the stock one, which then goes before all of enMenus.cfg. Carry for want of memory.
mn_plan_add:
        ld      a,DROP_OURS
        ld      (mn_drop),a
        ld      a,(mn_plan)
        cp      MN_BIG
        ret     z
        ld      a,MN_NONE
        ld      (mn_plan),a
        ld      a,(mn_have)
        or      a
        jr      z,.stock
        ld      a,MENU_PAGE_AT
        call    mn_find0
        jr      nc,.found
        call    mn_first_menu               ; none: the stock menu 0 before its first menu
        ccf
        ret     nc
.stock:
        ld      a,EX_PAGE_AT
        call    mn_find0
        ccf
        ret     nc
.found:
        ld      a,(mz_title)
        or      a
        ret     z
        ld      hl,(mz_first)               ; the item's line ending: the "=0" line's
        call    mn_ending_from
        call    mz_look
        ld      a,(mz_ours)
        or      a
        jr      z,.not_in
        dec     a
        jr      nz,.replace
        call    mn_is_item
        ld      a,MN_ALREADY
        jr      z,.plan
.replace:
        ld      hl,(mz_ours_at)
        ld      a,MN_REPLACED
        jr      .at
.not_in:
        ld      a,(mz_items)
        cp      MENU_ITEMS_MAX
        ld      a,MN_FULL
        jr      nc,.plan
        ld      hl,(mz_at)
        ld      a,h
        or      l
        jr      nz,.add
        ld      a,(mz_title)
        cp      2
        ld      a,MN_NONE
        jr      nz,.plan
        ld      hl,(mz_opts)
.add:
        ld      a,MN_ADDED
.at:
        ld      (mn_at),hl
.plan:
        ld      (mn_plan),a
        or      a
        ret

; ---- writing

; The new enMenus.cfg by mn_src, mn_at and mn_drop, to (handle); or with cfg_dry set only its length and CRC-32
; (cfg_len, crc_val, not finished). Carry and A if a write fails.
emit_menus:
        ld      hl,0
        ld      (cfg_len),hl
        call    crc_start
        ld      a,(mn_drop)
        ld      (em_drop),a
        ld      hl,(mn_at)
        ld      (em_at),hl
        ld      a,(mn_src)
        cp      EX_PAGE_AT
        jr      nz,.file
        xor     a                           ; (nothing of NXC's in any part)
        ld      (em_drop),a
        ld      hl,0                        ; enMenus.cfg up to its first menu
        ld      (em_at),hl
        ld      a,(mn_have)
        or      a
        jr      z,.stock
        ld      a,MENU_PAGE_AT
        ld      hl,$6000
        ld      de,(mn_hdr)
        call    mn_emit
        ret     c
.stock:
        ld      hl,(mn_at)                  ; the stock menu 0 (mz_* are the example's), the item in it
        ld      (em_at),hl
        ld      a,EX_PAGE_AT
        ld      hl,(mz_first)
        ld      de,(mz_end)
        call    mn_emit
        ret     c
        ld      a,(mn_have)                 ; then the rest of enMenus.cfg
        or      a
        ret     z
        ld      hl,0
        ld      (em_at),hl
        ld      a,MENU_PAGE_AT
        ld      hl,(mn_size)
        ld      de,$6000
        add     hl,de
        ex      de,hl
        ld      hl,(mn_hdr)
        jr      mn_emit
.file:
        ld      a,(mn_have)                 ; then enMenus.cfg
        or      a
        ret     z
        ld      a,MENU_PAGE_AT
        ld      hl,(mn_size)
        ld      de,$6000
        add     hl,de
        ex      de,hl
        ld      hl,$6000

; The lines from HL to DE of page A, mapped here, to (handle), or with cfg_dry only measured (cfg_len and crc_val go
; on): the item and its line ending before the line at em_at (or at DE, the end); the lines mn_drop_it says left out.
mn_emit:
        ld      (ml_end),de
        call    buf_page
        ret     c
.line:
        push    hl
        ld      de,(em_at)
        or      a
        sbc     hl,de
        pop     hl
        jr      nz,.no_item
        push    hl
        call    mn_item_line
        ld      hl,LINEBUF
        call    cfg_span
        pop     hl
        ret     c
.no_item:
        call    ml_line
        jr      c,.done
        push    hl
        call    mn_drop_it
        pop     hl
        jr      c,.line
        push    hl
        ex      de,hl
        call    cfg_span
        pop     hl
        ret     c
        jr      .line
.done:
        or      a
        ret

; Carry if the line DE..BC is to be left out, by em_drop: all of menu 0 (DROP_MENU), or NXC's items among its options
; (DROP_OURS). Keeps BC, DE.
mn_drop_it:
        ld      a,(em_drop)
        and     DROP_MENU
        jr      z,.ours
        ld      hl,(mz_first)
        call    .in
        ret     c
.ours:
        ld      a,(em_drop)
        and     DROP_OURS
        ret     z
        ld      hl,(mz_opts)
        call    .in
        ret     nc
        call    ml_ours
        scf
        ret     z
        or      a
        ret
.in:                                        ; carry if HL <= DE < mz_end
        ex      de,hl
        call    cp_hl_de
        ex      de,hl
        ccf
        ret     nc
        ld      hl,(mz_end)
        ex      de,hl
        call    cp_hl_de
        ex      de,hl
        ret

; ---- REMOVE

; mn_plan by without_menu_item: MN_NOTHING, MN_TAKEN (NXC's items out of menu 0; or, DROP_MENU in mn_drop, all of
; menu 0, which NXC made: it is the stock one without them, and the rest is the file before INSTALL, the backup or
; nothing), MN_DELETE (that leaves nothing and there was no file before). mn_len, mn_crc: the new file's length and
; finished CRC-32; bk_len, bk_crc: the backup's. Carry and A if a file cannot be read.
mn_plan_remove:
        xor     a
        ld      (mn_drop),a
        ld      (mz_ours),a
        ld      (st_have),a
        ld      h,a
        ld      l,a
        ld      (mn_at),hl
        ld      a,(mn_have)
        or      a
        ret     z
        ld      a,(mn_bak)                  ; the backup's length and CRC
        or      a
        jr      z,.stock
        ld      hl,c_menus_bak
        call    set_pa
        call    crc_file_pa
        ret     c
        ld      hl,(STATBUF+7)
        ld      de,(STATBUF+9)
        ld      a,d
        or      e
        jr      z,.small
        ld      hl,$ffff                    ; (over 64K: never the same)
.small:
        ld      (bk_len),hl
        ld      hl,crc_val
        ld      de,bk_crc
        ld      bc,4
        ldir
.stock:
        ld      a,EX_PAGE_AT                ; the stock menu 0's length and CRC
        call    mn_find0
        jr      c,.file
        xor     a
        ld      (em_drop),a
        ld      a,EX_PAGE_AT
        ld      hl,(mz_first)
        ld      de,(mz_end)
        call    mn_measure
        ret     c
        ld      hl,(cfg_len)
        ld      (st_len),hl
        ld      hl,crc_val
        ld      de,st_crc
        ld      bc,4
        ldir
        ld      a,1
        ld      (st_have),a
.file:
        ld      a,MENU_PAGE_AT
        call    mn_find0
        jr      c,.measure
        call    mz_look
        ld      a,DROP_OURS
        ld      (mn_drop),a
        ld      a,(st_have)
        or      a
        jr      z,.measure
        ld      a,DROP_OURS                 ; menu 0 without NXC's items: the stock one?
        ld      (em_drop),a
        ld      a,MENU_PAGE_AT
        ld      hl,(mz_first)
        ld      de,(mz_end)
        call    mn_measure
        ret     c
        ld      hl,(cfg_len)
        ld      de,(st_len)
        or      a
        sbc     hl,de
        jr      nz,.measure
        ld      hl,crc_val
        ld      de,st_crc
        call    same4
        jr      nz,.measure
        ld      a,DROP_MENU                 ; and the file without menu 0: as before INSTALL?
        ld      (em_drop),a
        ld      a,MENU_PAGE_AT
        ld      hl,(mn_size)
        ld      de,$6000
        add     hl,de
        ex      de,hl
        ld      hl,$6000
        call    mn_measure
        ret     c
        call    crc_finish
        ld      hl,(cfg_len)
        ld      a,(mn_bak)
        or      a
        jr      nz,.vs_backup
        ld      a,h
        or      l
        jr      nz,.measure
        jr      .made
.vs_backup:
        ld      de,(bk_len)
        or      a
        sbc     hl,de
        jr      nz,.measure
        ld      hl,crc_val
        ld      de,bk_crc
        call    same4
        jr      nz,.measure
.made:
        ld      a,DROP_MENU
        ld      (mn_drop),a
.measure:
        ld      a,1                         ; the new file
        ld      (cfg_dry),a
        ld      a,MENU_PAGE_AT
        ld      (mn_src),a
        call    emit_menus
        ret     c
        call    crc_finish
        ld      hl,(cfg_len)
        ld      (mn_len),hl
        ld      hl,crc_val
        ld      de,mn_crc
        ld      bc,4
        ldir
        ld      hl,(mn_len)                 ; nothing left, and no file before: it goes
        ld      a,h
        or      l
        jr      nz,.left
        ld      a,(mn_bak)
        or      a
        ld      a,MN_DELETE
        jr      z,.plan
.left:
        ld      a,(mn_drop)
        cp      DROP_MENU
        ld      a,MN_TAKEN
        jr      z,.plan
        ld      a,(mz_ours)
        or      a
        ld      a,MN_TAKEN
        jr      nz,.plan
        xor     a
.plan:
        ld      (mn_plan),a
        or      a
        ret

; Measures the lines HL to DE of page A by em_drop (nothing put in): cfg_len, crc_val from the start.
mn_measure:
        push    hl
        ld      hl,0
        ld      (cfg_len),hl
        ld      (em_at),hl
        pop     hl
        call    crc_start
        push    af
        ld      a,1
        ld      (cfg_dry),a
        pop     af
        jp      mn_emit

; Z if enMenus.cfg as REMOVE leaves it (mn_len, mn_crc) is its backup (bk_len, bk_crc).
mn_same_as_backup:
        ld      hl,(mn_len)
        ld      de,(bk_len)
        or      a
        sbc     hl,de
        ret     nz
        ld      hl,mn_crc
        ld      de,bk_crc
        jp      same4

; enMenus.cfg kept as it is now as enMenus.cfg.bak-pre-nxc. Carry and A if it fails.
mn_backup:
        ld      hl,c_menus_bak
        call    set_pa
        call    pa_at
        ld      b,MODE_NEW
        call    fopen
        ret     c
        ld      (handle),a
        ld      a,MENU_PAGE_AT
        call    buf_page
        ld      hl,(mn_size)
        ld      de,$6000
        add     hl,de
        ex      de,hl
        ld      hl,$6000
        call    write_span
        jp      nc,close_handle
        push    af
        call    close_handle
        pop     af
        ret

; ---- the steps

; "Main menu" (INSTALL, UPDATE): NXC's item in menu 0 of enMenus.cfg, by mn_plan, enMenus.cfg kept first as
; enMenus.cfg.bak-pre-nxc the first time it is changed; a full menu, or none, said on screen and left as it is.
put_menu:
        ld      hl,l_menu
        call    step
        call    mn_read
        jp      c,failed
        call    mn_plan_add
        jp      c,failed
        ld      a,(mn_plan)
        ld      hl,r_already
        cp      MN_ALREADY
        jr      z,.said
        ld      de,m_menu_full
        cp      MN_FULL
        jr      z,.left
        ld      de,m_menu_none
        cp      MN_NONE
        jr      z,.left
        ld      de,m_menu_big
        cp      MN_BIG
        jr      z,.left
        ld      a,(mn_have)                 ; the player's file kept first, the first time
        or      a
        jr      z,.write
        ld      a,(mn_bak)
        or      a
        jr      nz,.write
        call    mn_backup
        jp      c,failed
.write:
        ld      a,1
        ld      (cfg_dry),a
        call    emit_menus
        jp      c,failed
        call    menus_replace
        jp      c,failed
        ld      a,(mn_plan)
        ld      hl,r_added
        cp      MN_ADDED
        jr      z,.said
        ld      hl,r_replaced
.said:
        jp      good
.left:
        push    de
        ld      hl,r_not_added
        call    bad
        pop     hl
        jp      say_line

; "Main menu" (REMOVE): NXC's item taken out of enMenus.cfg, or the file deleted, NXC's; then its backup deleted if it
; is the same as enMenus.cfg now, and kept if not.
take_menu:
        ld      hl,l_menu
        call    step
        call    mn_read
        jp      c,failed
        ld      a,(mn_have)
        or      a
        ld      hl,r_not_there
        jp      z,good
        call    mn_plan_remove
        jp      c,failed
        ld      a,(mn_plan)
        cp      MN_DELETE
        jr      z,.delete
        cp      MN_TAKEN
        ld      hl,r_not_there
        jr      nz,.said
        ld      hl,(mn_len)
        ld      (cfg_len),hl
        call    menus_replace
        jp      c,failed
        ld      hl,r_taken_out
        jr      .said
.delete:
        ld      hl,c_menus
        call    set_pa
        call    remove_pa
        jp      c,failed
        ld      hl,r_deleted
.said:
        call    good
        ld      a,(mn_bak)
        or      a
        ret     z
        ld      hl,l_menu_bak
        call    step
        call    mn_same_as_backup
        ld      hl,r_kept
        jp      nz,good
        ld      hl,c_menus_bak
        call    set_pa
        call    remove_pa
        jp      c,failed
        ld      hl,r_deleted
        jp      good

; enMenus.cfg replaced by the one emit_menus writes, cfg_len long.
menus_replace:
        ld      hl,(cfg_len)
        ld      (rf_len),hl
        ld      a,(mn_attr)
        ld      (rf_attr),a
        ld      a,(mn_have)
        ld      (rf_have),a
        ld      hl,rf_menus
        jp      replace_file

rf_menus:       dw      c_menus, c_menus_new, c_menus_old, emit_menus

w_nxc:          db      "b.nxc",0
w_browser:      db      "i10",0
; The item, as tools/setup_card.py's MENU_ITEM: .nxc sets %g to 1 when a game is chosen and writes c:/tmp/nxcgame.bas
; (its folder in d$, its patch in p$); the rest is browser.cfg's NXC line with them. Both IFs are 0x83 (IFELSE).
menu_item:      db      "NX_C Games:b.nxc:",$83,"%g=0 then %g=0:else clear 65367:merge ",'"',"c:/tmp/nxcgame.bas",'"'
                db      ":cd d$:.$ nexclash p$:cd ",'"',"c:/tmp",'"',":",$83,"%x=1 then cls:.nexload nexclash.nex"
                db      ":else load ",'"',"c:/nextzxos/snapload.bas",'"',":f$=",'"',"c:/tmp/nexclash.z80",'"',":adj=0:goto 1"
MENU_ITEM_LEN   equ     $ - menu_item
        ASSERT  MENU_ITEM_LEN + 2 <= LINE_MAX
