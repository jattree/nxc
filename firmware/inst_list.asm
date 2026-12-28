; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; INSTALL.NEX's lists: CRC-32, the release's RELEASE.TXT and KNOWN.TXT, the card's record c:/nxc/INSTALLED.TXT, and
; what is in c:/nxc, each as a table of 32-byte entries in pages mapped at 0x6000, the paths in a heap of pages beside
; them. A file is found by the CRC-32 of its path in lower case (its hash). Part of install.asm.

; ---- CRC-32 (zlib's), with four tables of 256 bytes, a byte of each entry in each

crc_start:                                  ; keeps every register but F
        push    hl
        ld      hl,$ffff
        ld      (crc_val),hl
        ld      (crc_val+2),hl
        pop     hl
        ret

crc_finish:
        ld      hl,crc_val
        ld      b,4
.byte:
        ld      a,(hl)
        cpl
        ld      (hl),a
        inc     hl
        djnz    .byte
        ret

; A: a byte into crc_val. Keeps BC, DE, HL.
crc_byte:
        push    hl
        push    de
        push    bc
        ld      de,(crc_val)
        ld      bc,(crc_val+2)
        call    crc_step
        ld      (crc_val),de
        ld      (crc_val+2),bc
        pop     bc
        pop     de
        pop     hl
        ret

; A: the byte; E, D, C, B the CRC from its low byte. Uses HL.
crc_step:
        xor     e
        ld      l,a
        ld      h,high crc_t0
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
        ret

; HL: data, BC: its length, into crc_val. Uses the other registers too.
crc_block:
        ld      a,b
        or      c
        ret     z
        push    hl
        pop     iy
        push    bc
        exx
        pop     bc
        exx
        ld      de,(crc_val)
        ld      bc,(crc_val+2)
.loop:
        ld      a,(iy+0)
        inc     iy
        xor     e
        ld      l,a
        ld      h,high crc_t0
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
        dec     bc
        ld      a,b
        or      c
        exx
        jp      nz,.loop
        ld      (crc_val),de
        ld      (crc_val+2),bc
        ret

; Z if the four bytes at HL and DE are the same. Keeps BC. Carry is the last compare's, not an error.
same4:
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
        ret

; ---- the heap: the paths, a byte at a time, 24-bit offsets

; A: a byte onto the heap. Carry if there is no more memory.
heap_put:
        push    hl
        push    af
        ld      a,(heap_top+2)              ; its page: bits 13 to 17 of the offset
        ld      h,a
        ld      a,(heap_top+1)
        rlca
        rlca
        rlca
        and     7
        ld      l,a
        ld      a,h
        add     a,a
        add     a,a
        add     a,a
        or      l
        cp      HEAP_PAGES
        jr      nc,.full
        ld      hl,heap_tab
        call    map_slot
        jr      c,.full
        ld      hl,(heap_top)
        ld      a,h
        and     $1f
        or      $60
        ld      h,a
        pop     af
        ld      (hl),a
        ld      hl,(heap_top)
        inc     hl
        ld      (heap_top),hl
        ld      a,h
        or      l
        jr      nz,.done
        ld      hl,heap_top+2
        inc     (hl)
.done:
        pop     hl
        or      a
        ret
.full:
        pop     af
        pop     hl
        ld      a,ERR_MEMORY
        scf
        ret

; HL: a text in bank 2, onto the heap with its 0. heap_at: where it went. Carry if there is no more memory.
heap_add:
        push    de
        ld      de,(heap_top)
        ld      (heap_at),de
        ld      a,(heap_top+2)
        ld      (heap_at+2),a
        pop     de
.char:
        ld      a,(hl)
        call    heap_put
        ret     c
        ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.char
        ret

; The same for a path whose hash is in hash_want: heap_at is where another list has it already, if it does, spelled the
; same: heap_path_r looks in the release's, heap_path_i in the record's. (The release's, the record's and the card's
; are nearly the same paths: three copies of each left a 1MB Next no room for more than some 700 games.)
heap_path_i:
        ld      (hp_text),hl
        ld      ix,hp_i
        ld      hl,itab
        ld      bc,(i_count)
        jr      heap_path
heap_path_r:
        ld      (hp_text),hl
        ld      ix,hp_r
        ld      hl,rtab
        ld      bc,(r_count)
heap_path:
        push    ix
        ld      e,(ix+0)                    ; from the one after the last found: the lists are in the same order
        ld      d,(ix+1)
        push    bc
        call    ent_find
        pop     bc
        jr      nc,.found
        ld      de,0
        call    ent_find
        jr      nc,.found
        pop     hl
        jr      .add
.found:
        pop     hl
        inc     de
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      l,(ix+E_TEXT)
        ld      h,(ix+E_TEXT+1)
        ld      (heap_at),hl
        ld      a,(ix+E_TEXT+2)
        ld      (heap_at+2),a
        ld      ix,heap_at
        ld      de,(hp_text)
        call    heap_is
        ret     z
.add:
        ld      hl,(hp_text)
        jp      heap_add

; Z and NC if the heap's text at the offset in (IX), three bytes, is the one at DE (in bank 2).
heap_is:
        ld      l,(ix+0)
        ld      h,(ix+1)
        ld      a,(ix+2)
        ld      (ht_page),a
.char:
        push    hl
        ld      a,(ht_page)
        call    heap_map
        ld      a,(de)
        cp      (hl)
        pop     hl
        ret     nz
        or      a
        ret     z
        inc     de
        inc     hl
        ld      a,h
        or      l
        jr      nz,.char
        ld      a,(ht_page)
        inc     a
        ld      (ht_page),a
        jr      .char

; A: the top byte of an offset on the heap, HL: the others. Its page mapped, HL its address. Keeps DE.
heap_map:
        add     a,a                         ; the page: bits 13 on
        add     a,a
        add     a,a
        ld      c,a
        ld      a,h
        rlca
        rlca
        rlca
        and     7
        or      c
        push    hl
        ld      hl,heap_tab
        call    map_slot
        pop     hl
        ld      a,h
        and     $1f
        or      $60
        ld      h,a
        ret

; The heap's text at the offset in (IX), three bytes, to DE and its 0. DE is left on the 0.
heap_text:
        ld      l,(ix+0)
        ld      h,(ix+1)
        ld      a,(ix+2)
        ld      (ht_page),a
.char:
        push    hl
        ld      a,(ht_page)
        call    heap_map
        ld      a,(hl)
        ld      (de),a
        pop     hl
        or      a
        ret     z
        inc     de
        inc     hl
        ld      a,h
        or      l
        jr      nz,.char
        ld      a,(ht_page)
        inc     a
        ld      (ht_page),a
        jr      .char

; ---- tables of 32-byte entries

; HL: a table's pages, DE: an entry. Maps it and gives IX its address. Carry if there is no memory for it.
ent_at:
        ld      a,d                         ; 256 to a page
        cp      TAB_PAGES
        jr      nc,.none
        call    map_slot
        ret     c
        ld      a,e
        push    hl
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      a,h
        or      $60
        ld      h,a
        push    hl
        pop     ix
        pop     hl
        or      a
        ret
.none:
        ld      a,ERR_MEMORY
        scf
        ret

; Copies entry DE of table HL into EB. Carry if it cannot be had.
ent_load:
        push    de
        push    bc
        call    ent_at
        jr      c,.out
        push    ix
        pop     hl
        ld      de,EB
        ld      bc,32
        ldir
        or      a
.out:
        pop     bc
        pop     de
        ret

; Copies EB into entry DE of table HL. Carry if there is no memory for it.
ent_store:
        push    de
        push    bc
        call    ent_at
        jr      c,.out
        push    ix
        pop     de
        ld      hl,EB
        ld      bc,32
        ldir
        or      a
.out:
        pop     bc
        pop     de
        ret

; Finds the entry of table HL, among the first BC, whose hash is the four bytes at hash_want, from entry DE on. DE:
; it, NC; carry if there is none. Keeps HL.
ent_find:
        ld      a,b
        or      c
        scf
        ret     z
        push    hl
        ld      (ef_table),hl
        ld      h,b                         ; HL: entries left after DE
        ld      l,c
        or      a
        sbc     hl,de
        jr      c,.none
        jr      z,.none
        ld      (ef_left),hl
.page:
        ld      hl,(ef_table)
        call    ent_at
        jr      c,.none
        ld      a,e                         ; how many of this page: to its end (0: all 256), or as many as are left
        neg
        ld      b,a
        ld      hl,(ef_left)
        ld      a,h
        or      a
        jr      nz,.many
        ld      a,b
        or      a
        jr      z,.left
        cp      l
        jr      c,.many
.left:
        ld      b,l
.many:
        ld      a,b
        ld      (ef_n),a
        push    ix
        pop     hl
        push    de
        ld      de,32
        ld      a,(hash_want)
.entry:                                     ; (its first byte: 40 or so T-states an entry)
        cp      (hl)
        jr      z,.first
.next:
        add     hl,de
        djnz    .entry
        pop     de
        ld      a,(ef_n)
        ld      c,a
        or      a
        jr      nz,.on
        inc     b                           ; (B is 0 here: BC 256)
.on:
        ex      de,hl
        add     hl,bc
        ex      de,hl
        ld      hl,(ef_left)
        or      a
        sbc     hl,bc
        ld      (ef_left),hl
        jr      nz,.page
.none:
        pop     hl
        scf
        ret
.first:                                     ; the other three
        push    hl
        push    de
        push    bc
        ld      de,hash_want
        call    same4
        pop     bc
        pop     de
        pop     hl
        ld      a,(hash_want)
        jr      nz,.next
        push    hl                          ; found: IX on it, DE its number (its place in the page / 32)
        pop     ix
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      a,h
        pop     de
        ld      e,a
        pop     hl
        or      a
        ret

; ---- reading a list a line at a time

; Opens the file named in PA. Carry if it cannot be. The bytes read are counted, and their CRC kept, in lr_len and
; lr_crc, so that a record can be compared with the one there.
lr_open:
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        ret     c
        ld      (lr_handle),a
        ld      hl,0
        ld      (lr_pos),hl
        ld      (lr_end),hl
        ld      (lr_len),hl
        ld      (lr_len+2),hl
        ld      hl,$ffff
        ld      (lr_crc),hl
        ld      (lr_crc+2),hl
        xor     a
        ld      (lr_eof),a
        ret

lr_close:
        ld      a,(lr_handle)
        rst     8
        db      F_CLOSE
        ret

; The next line into LINEBUF, with its 0 and without its CR and LF. Carry at the end of the file, or A an error.
; lr_long is 1 if it was too long for LINEBUF (it is then cut short).
lr_line:
        ld      de,LINEBUF
        xor     a
        ld      (lr_long),a
        ld      (lr_any),a
.byte:
        ld      hl,(lr_pos)
        ld      bc,(lr_end)
        or      a
        sbc     hl,bc
        jr      nz,.have
        call    .refill
        ret     c
        jr      z,.eof
.have:
        ld      a,STREAM_PAGE_AT
        call    buf_page
        ld      hl,(lr_pos)
        ld      a,h
        or      $60
        ld      h,a
        ld      a,(hl)
        ld      hl,(lr_pos)
        inc     hl
        ld      (lr_pos),hl
        ld      c,a
        ld      a,1
        ld      (lr_any),a
        ld      a,c
        cp      10
        jr      z,.end
        cp      13
        jr      z,.byte
        ld      hl,LINEBUF + LINE_MAX
        or      a
        sbc     hl,de
        jr      z,.long
        ld      (de),a
        inc     de
        jr      .byte
.long:
        ld      a,1
        ld      (lr_long),a
        jr      .byte
.eof:
        ld      a,(lr_any)
        or      a
        scf
        ret     z
.end:
        xor     a
        ld      (de),a
        ret
.refill:                                    ; Z and NC: nothing more; NZ: more; carry: an error
        ld      a,(lr_eof)
        or      a
        jr      z,.read
        xor     a
        ret
.read:
        push    de
        ld      a,STREAM_PAGE_AT
        call    buf_page
        jr      c,.fail
        ld      a,(lr_handle)
        ld      ix,$6000
        ld      bc,$2000
        rst     8
        db      F_READ
        jr      c,.fail
        ld      (lr_end),bc
        ld      hl,0
        ld      (lr_pos),hl
        ld      hl,(lr_len)                 ; counted, and into lr_crc
        add     hl,bc
        ld      (lr_len),hl
        jr      nc,.counted
        ld      hl,(lr_len+2)
        inc     hl
        ld      (lr_len+2),hl
.counted:
        push    bc
        ld      hl,(crc_val)
        push    hl
        ld      hl,(crc_val+2)
        push    hl
        ld      hl,(lr_crc)
        ld      (crc_val),hl
        ld      hl,(lr_crc+2)
        ld      (crc_val+2),hl
        ld      hl,$6000
        call    crc_block
        ld      hl,(crc_val)
        ld      (lr_crc),hl
        ld      hl,(crc_val+2)
        ld      (lr_crc+2),hl
        pop     hl
        ld      (crc_val+2),hl
        pop     hl
        ld      (crc_val),hl
        pop     bc
        pop     de
        ld      a,b
        or      c
        jr      nz,.got
        ld      a,1
        ld      (lr_eof),a
        xor     a                           ; Z, NC
        ret
.got:
        or      a                           ; NZ, NC
        ret
.fail:
        pop     de
        scf
        ret

; Parses LINEBUF as a list's line, "CRC SIZE PATH": lp_crc, lp_size, lp_path (in LINEBUF), lp_hash (of the path in
; lower case), lp_fhash (of its first two parts, nxc/FOLDER, if it has three), lp_parts (its count of '/'). Carry if
; the line is not of that form.
parse_line:
        ld      hl,LINEBUF
        ld      a,(lr_long)
        or      a
        scf
        ret     nz
        ld      de,lp_crc + 3               ; eight hex digits, the most significant first
        ld      b,4
.hex:
        call    .digit
        ret     c
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      c,a
        call    .digit
        ret     c
        or      c
        ld      (de),a
        dec     de
        djnz    .hex
        ld      a,(hl)
        cp      ' '
        scf
        ret     nz
        inc     hl
        ld      ix,lp_size                  ; decimal
        xor     a
        ld      (ix+0),a
        ld      (ix+1),a
        ld      (ix+2),a
        ld      (ix+3),a
        ld      a,(hl)
        sub     '0'
        cp      10
        ccf
        ret     c
.dec:
        ld      a,(hl)
        sub     '0'
        cp      10
        jr      nc,.dec_end
        inc     hl
        push    hl
        push    af
        call    size_times_10
        pop     af
        ld      hl,(lp_size)
        ld      e,a
        ld      d,0
        add     hl,de
        ld      (lp_size),hl
        ld      hl,(lp_size+2)
        ld      de,0
        adc     hl,de
        ld      (lp_size+2),hl
        pop     hl
        jr      .dec
.dec_end:
        ld      a,(hl)
        cp      ' '
        scf
        ret     nz
        inc     hl
        ld      a,(hl)
        or      a
        scf
        ret     z
        ld      (lp_path),hl
        xor     a
        ld      (lp_parts),a
        ld      (lp_fhash),a                ; none yet
        ld      (lp_fhash+1),a
        ld      (lp_fhash+2),a
        ld      (lp_fhash+3),a
        call    crc_start
.path:
        ld      a,(hl)
        or      a
        jr      z,.path_end
        cp      '/'
        jr      nz,.char
        ld      a,(lp_parts)
        inc     a
        ld      (lp_parts),a
        cp      2
        jr      nz,.slash
        push    hl                          ; the folder's hash: the CRC so far, finished
        ld      hl,(crc_val)
        ld      a,l
        cpl
        ld      (lp_fhash),a
        ld      a,h
        cpl
        ld      (lp_fhash+1),a
        ld      hl,(crc_val+2)
        ld      a,l
        cpl
        ld      (lp_fhash+2),a
        ld      a,h
        cpl
        ld      (lp_fhash+3),a
        pop     hl
.slash:
        ld      a,'/'
.char:
        call    lower
        call    crc_byte
        inc     hl
        jr      .path
.path_end:
        call    crc_finish
        ld      hl,(crc_val)
        ld      (lp_hash),hl
        ld      hl,(crc_val+2)
        ld      (lp_hash+2),hl
        or      a
        ret
.digit:                                     ; a hex digit at HL, 0-9 a-f A-F: A its value; carry if not one
        ld      a,(hl)
        inc     hl
        call    upper
        sub     '0'
        cp      10
        jr      c,.digit_ok
        sub     'A' - '0'
        cp      6
        ccf
        ret     c
        add     a,10
.digit_ok:
        or      a
        ret

size_times_10:                              ; lp_size *= 10: 8x + 2x
        ld      hl,(lp_size)
        ld      de,(lp_size+2)
        call    .double
        ld      (st_tmp),hl
        ld      (st_tmp+2),de
        call    .double
        call    .double
        ld      bc,(st_tmp)
        add     hl,bc
        ex      de,hl
        ld      bc,(st_tmp+2)
        adc     hl,bc
        ex      de,hl
        ld      (lp_size),hl
        ld      (lp_size+2),de
        ret
.double:
        add     hl,hl
        ex      de,hl
        adc     hl,hl
        ex      de,hl
        ret

; Z if the text at HL starts with the text at DE (exactly); HL is then just after it.
starts_with:
        ld      a,(de)
        or      a
        ret     z
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        jr      starts_with

; HL: a text. hash_want: the CRC-32 of it in lower case. Keeps HL.
hash_text:
        push    hl
        call    crc_start
.char:
        ld      a,(hl)
        or      a
        jr      z,.end
        call    lower
        call    crc_byte
        inc     hl
        jr      .char
.end:
        call    crc_finish
        ld      hl,(crc_val)
        ld      (hash_want),hl
        ld      hl,(crc_val+2)
        ld      (hash_want+2),hl
        pop     hl
        ret

; Z if the path in LINEBUF from lp_path is the text at DE, without regard to case.
path_is:
        ld      ix,(lp_path)
        ex      de,hl
        jp      same_text

; ---- the lists

; Clears EB, its links none.
eb_clear:
        ld      hl,EB
        ld      b,32
.zero:
        ld      (hl),0
        inc     hl
        djnz    .zero
        ld      hl,$ffff
        ld      (EB+E_LINK),hl
        ld      (EB+E_FOLD),hl
        ret

; EB from the line just parsed: hash, CRC, size, folder hash, and the path onto the heap. Carry if there is no memory.
eb_from_line:
        call    eb_clear
        ld      hl,(lp_hash)
        ld      (EB+E_HASH),hl
        ld      hl,(lp_hash+2)
        ld      (EB+E_HASH+2),hl
        ld      hl,(lp_crc)
        ld      (EB+E_CRC),hl
        ld      hl,(lp_crc+2)
        ld      (EB+E_CRC+2),hl
        ld      hl,(lp_size)
        ld      (EB+E_SIZE),hl
        ld      hl,(lp_size+2)
        ld      (EB+E_SIZE+2),hl
        ld      hl,(lp_fhash)
        ld      (EB+E_FHASH),hl
        ld      hl,(lp_fhash+2)
        ld      (EB+E_FHASH+2),hl
        ld      hl,(lp_hash)
        ld      (hash_want),hl
        ld      hl,(lp_hash+2)
        ld      (hash_want+2),hl
        ld      hl,(lst_add)                ; the record: as the release has it, if it is read; the release: as the
        ld      de,add_record               ; record has
        or      a
        sbc     hl,de
        ld      hl,(lp_path)
        jr      nz,.release
        call    heap_path_r
        jr      .text
.release:
        call    heap_path_i
.text:
        ret     c
        call    eb_text
        or      a
        ret

; Reads the list named in PA, whose first line must start with the text at DE (its rest kept, to ID_MAX characters,
; at HL), into the table whose pages are at IX's... (see load_release and load_record). Each line is parsed and given
; to (lst_add). Carry and A: LIST_NONE if it is not there, LIST_BAD if its first line is wrong, or an error.
load_list:
        ld      (lst_head),de
        ld      (lst_id),hl
        call    lr_open
        jr      nc,.open
        cp      17
        jr      z,.none
        cp      5
        scf
        ret     nz
.none:  ld      a,LIST_NONE
        scf
        ret
.open:  call    lr_line
        jr      nc,.header
        or      a
        jr      nz,.fail
        jr      .bad
.header:
        ld      hl,LINEBUF
        ld      de,(lst_head)
        call    starts_with
        jr      nz,.bad
        ld      de,(lst_id)                 ; the rest of the first line: the release's id
        ld      b,ID_MAX
.id:
        ld      a,(hl)
        ld      (de),a
        or      a
        jr      z,.lines
        inc     hl
        inc     de
        djnz    .id
        xor     a
        ld      (de),a
.lines:
        call    lr_line
        jr      c,.end
        call    parse_line
        jr      c,.lines
        call    eb_from_line
        jr      c,.fail
        ld      hl,(lst_add)
        call    .call
        jr      c,.fail
        jr      .lines
.end:                                       ; carry from lr_line: the end if A is 0, an error if not
        push    af
        call    lr_close
        pop     af
        or      a
        scf
        ret     nz
        xor     a
        ret
.bad:
        call    lr_close
        ld      a,LIST_BAD
        scf
        ret
.fail:
        push    af
        call    lr_close
        pop     af
        scf
        ret
.call:
        jp      (hl)

; RELEASE.TXT, beside INSTALL.NEX, into the R table: rel_id, r_count, r_nxc (its patches), r_bytes (what its nxc
; folder holds). Carry and A as load_list's, or LIST_BAD if it lacks the loader or its hand-off.
load_release:
        ld      hl,0
        ld      (r_count),hl
        ld      (r_nxc),hl
        ld      (r_bytes),hl
        ld      (r_bytes+2),hl
        xor     a
        ld      (r_loaders),a
        ld      (r_readme),a
        ld      (r_clips),a
        ld      hl,s_list
        call    src_pa
        ld      hl,add_release
        ld      (lst_add),hl
        ld      de,k_release
        ld      hl,rel_id
        call    load_list
        ret     c
        ld      hl,(lr_len)
        ld      (release_bytes),hl
        ld      hl,(lr_len+2)
        ld      (release_bytes+2),hl
        ld      a,(r_loaders)
        cp      3
        ret     z
        ld      a,LIST_BAD
        scf
        ret

add_release:
        ld      hl,(lp_path)                ; a clip file: nxc's own, as the loader is (inst_clips.asm)
        call    is_clip
        jr      nz,.not_clip
        ld      a,RF_LOADER
        ld      (EB+E_FLAGS),a
        ld      hl,r_clips
        ld      (hl),1
        jp      .store
.not_clip:
        ld      de,k_loader1
        call    path_is
        ld      a,RF_LOADER
        jr      z,.flag
        ld      de,k_loader2
        call    path_is
        ld      a,RF_LOADER
        jr      z,.flag
        ld      de,k_loader3
        call    path_is
        ld      a,RF_LOADER
        jr      z,.flag
        ld      de,k_readme
        call    path_is
        ld      a,RF_README
        jr      z,.flag
        ld      a,(lp_parts)
        cp      2
        ld      a,0
        jr      nz,.flag
        ld      hl,(lp_path)
        ld      de,k_nxc_slash
        call    starts_lower
        ld      a,0
        jr      nz,.flag
        ld      a,RF_PATCH
.flag:
        ld      (EB+E_FLAGS),a
        cp      RF_LOADER
        jr      nz,.not_loader
        ld      hl,r_loaders
        inc     (hl)
.not_loader:
        cp      RF_README
        jr      nz,.not_readme
        ld      (r_readme),a
.not_readme:
        and     RF_PATCH | RF_README
        jr      z,.store
        ld      hl,(r_bytes)                ; what the nxc folder takes
        ld      de,(EB+E_SIZE)
        add     hl,de
        ld      (r_bytes),hl
        ld      hl,(r_bytes+2)
        ld      de,(EB+E_SIZE+2)
        adc     hl,de
        ld      (r_bytes+2),hl
        ld      a,(EB+E_FLAGS)
        and     RF_PATCH
        jr      z,.store
        call    is_nxc
        jr      nz,.store
        ld      hl,(r_nxc)
        inc     hl
        ld      (r_nxc),hl
.store:
        ld      hl,rtab
        ld      de,(r_count)
        ld      a,d
        cp      TAB_PAGES
        ld      a,ERR_MEMORY
        ccf
        ret     c
        call    ent_store
        ret     c
        inc     de
        ld      (r_count),de
        ret

; Z if the path at lp_path ends in .nxc, without regard to case.
is_nxc:
        ld      hl,(lp_path)
.end:
        ld      a,(hl)
        or      a
        jr      z,.ended
        inc     hl
        jr      .end
.ended:
        ld      de,-4
        add     hl,de
        push    hl
        pop     ix
        ld      hl,k_dot_nxc
        jp      same_text

; Z if the text at HL starts with the text at DE, without regard to case (DE in lower case).
starts_lower:
        ld      a,(de)
        or      a
        ret     z
        ld      a,(hl)
        call    lower
        ex      de,hl
        cp      (hl)
        ex      de,hl
        ret     nz
        inc     hl
        inc     de
        jr      starts_lower

; The card's record, c:/nxc/INSTALLED.TXT, into the I table: inst_have 1 if there is one, inst_id, i_count, i_nxc,
; and its length and CRC (rec_len, rec_crc) to tell later whether a new one is the same. Carry only for want of memory.
load_record:
        xor     a
        ld      (inst_have),a
        ld      hl,0
        ld      (i_count),hl
        ld      (i_nxc),hl
        ld      hl,c_record
        call    set_pa
        ld      hl,add_record
        ld      (lst_add),hl
        ld      de,k_installed
        ld      hl,inst_id
        call    load_list
        jr      nc,.have
        cp      LIST_NONE
        jr      z,.none
        cp      LIST_BAD
        scf
        ret     nz
.none:  ld      hl,0                        ; none, or not a record: as if there were none
        ld      (i_count),hl
        ld      (i_nxc),hl
        or      a
        ret
.have:
        ld      a,1
        ld      (inst_have),a
        ld      hl,(lr_len)
        ld      (rec_len),hl
        ld      hl,(lr_len+2)
        ld      (rec_len+2),hl
        ld      hl,(lr_crc)
        ld      (rec_crc),hl
        ld      hl,(lr_crc+2)
        ld      (rec_crc+2),hl
        or      a
        ret

add_record:
        ld      hl,(lp_path)
        call    is_clip
        jr      z,.loader
        ld      de,k_loader1
        call    path_is
        jr      z,.loader
        ld      de,k_loader2
        call    path_is
        jr      z,.loader
        ld      de,k_loader3
        call    path_is
        jr      z,.loader
        ld      de,k_loader_old             ; the loader's old name: neither kept nor the player's
        call    path_is
        jr      nz,.other
        ld      a,IF_LOADER | IF_GONE
        ld      (EB+E_FLAGS),a
        jr      .other
.loader:
        ld      a,IF_LOADER
        ld      (EB+E_FLAGS),a
.other:
        ld      a,(lp_parts)
        cp      2
        jr      nz,.store
        call    is_nxc
        jr      nz,.store
        ld      hl,(i_nxc)
        inc     hl
        ld      (i_nxc),hl
.store:
        ld      hl,itab
        ld      de,(i_count)
        ld      a,d
        cp      TAB_PAGES
        ld      a,ERR_MEMORY
        ccf
        ret     c
        call    ent_store
        ret     c
        inc     de
        ld      (i_count),de
        ret

; Gives each line of KNOWN.TXT, beside INSTALL.NEX, to the routine at HL, parsed (lp_hash, lp_size, lp_crc). Nothing
; if it is not there. Carry and A if it fails. The bar and the time left measure its bytes: it has a line for every
; version of every file nxc has had, and grows with each release.
known_pass:
        ld      (lst_add),hl
        ld      hl,s_known
        call    src_pa
        call    stat_pa
        ccf
        ret     nc
        ld      hl,(STATBUF+7)
        ld      (sum32),hl
        ld      hl,(STATBUF+9)
        ld      (sum32+2),hl
        call    sum_total
        ld      hl,t_known
        call    nz,progress_start
        call    lr_open
        ccf
        ret     nc
        call    lr_line
        jr      c,.end
        ld      hl,LINEBUF
        ld      de,k_known
        call    starts_with
        jr      nz,.end
.line:
        call    lr_line
        jr      c,.end
        ld      hl,(lr_len)                 ; as far as it has been read, 8K at a time
        ld      de,(prog_done)
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        call    nz,progress_read
        call    parse_line
        jr      c,.line
        ld      hl,(lst_add)
        call    .call
        jr      c,.fail
        jr      .line
.end:
        call    lr_close
        or      a
        ret
.fail:
        push    af
        call    lr_close
        pop     af
        scf
        ret
.call:
        jp      (hl)

; ---- c:/nxc

; Reads c:/nxc: its folders into the F table (f_count), and nxc_entries, what it holds but . and ..; with A nonzero,
; its files too into the C table (c_count), but the record. NC with f_count 0 if there is no c:/nxc. Carry and A
; if it fails.
scan_top:
        ld      (scan_files),a
        xor     a
        ld      (nxc_there),a
        ld      hl,0
        ld      (f_count),hl
        ld      (c_count),hl
        ld      (nxc_entries),hl
        ld      hl,c_nxc
        call    set_pa
        call    pa_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        ccf
        ret     nc                          ; no c:/nxc
        ld      (dir1),a
        ld      a,1
        ld      (nxc_there),a
.entry:
        ld      a,(dir1)
        ld      ix,DIR1
        rst     8
        db      F_READDIR
        jp      c,.fail
        or      a
        jp      z,.done
        ld      hl,DIR1
        call    is_dots
        jr      z,.entry
        ld      hl,(nxc_entries)
        inc     hl
        ld      (nxc_entries),hl
        ld      a,(DIR1)
        and     FAT_DIR
        jr      z,.file
        ld      ix,DIR1+1                   ; the loader's build cache: not a game's, nobody's files
        ld      hl,k_cache_name
        call    same_text
        jp      z,.entry
        ld      hl,PC                       ; a folder: nxc/NAME, its hash
        ld      de,k_nxc_slash
        ex      de,hl
        call    copy_text
        ld      hl,DIR1+1
        call    copy_text
        ld      hl,PC
        call    hash_text
        call    eb_clear
        ld      hl,(hash_want)
        ld      (EB+E_HASH),hl
        ld      (EB+E_FHASH),hl
        ld      hl,(hash_want+2)
        ld      (EB+E_HASH+2),hl
        ld      (EB+E_FHASH+2),hl
        ld      hl,DIR1+1                   ; its name alone on the heap
        call    heap_add
        jr      c,.fail
        call    eb_text
        ld      hl,ftab
        ld      de,(f_count)
        ld      a,d
        cp      F_PAGES
        ld      a,ERR_MEMORY
        jr      nc,.fail
        call    ent_store
        jr      c,.fail
        inc     de
        ld      (f_count),de
        jp      .entry
.file:
        ld      a,(scan_files)
        or      a
        jp      z,.entry
        ld      ix,DIR1+1
        ld      hl,k_record_name
        call    same_text
        jp      z,.entry
        ld      hl,k_news_name              ; (NEWS.TXT and LAUNCH.DAT too: nxc's own, as the record is)
        call    same_text
        jp      z,.entry
        ld      hl,k_launch_name
        call    same_text
        jp      z,.entry
        ld      hl,$ffff                    ; in c:/nxc itself
        ld      (scan_folder),hl
        ld      hl,DIR1
        call    add_card_file
        jr      c,.fail
        jp      .entry
.done:
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
        or      a
        ret
.fail:
        push    af
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
        pop     af
        scf
        ret

eb_text:                                    ; EB's text: heap_at
        ld      hl,(heap_at)
        ld      (EB+E_TEXT),hl
        ld      a,(heap_at+2)
        ld      (EB+E_TEXT+2),a
        ret

; Z if the directory entry at HL is . or ..
is_dots:
        inc     hl
        ld      a,(hl)
        cp      '.'
        ret     nz
        inc     hl
        ld      a,(hl)
        or      a
        ret     z
        cp      '.'
        ret     nz
        inc     hl
        ld      a,(hl)
        or      a
        ret

; HL: a directory entry, a file, in F entry scan_folder ($FFFF: c:/nxc itself, whose name is then not wanted; else
; its name in scan_name). Into the C table, its path nxc/[FOLDER/]NAME, hash and size. Carry if there is no memory.
add_card_file:
        push    hl
        ld      de,PC
        ld      hl,k_nxc_slash
        call    copy_text
        ld      hl,(scan_folder)
        inc     hl
        ld      a,h
        or      l
        jr      z,.top
        ld      hl,scan_name
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
.top:
        pop     hl
        push    hl
        inc     hl
        call    copy_text                   ; the name; HL after its 0: the date, then the size
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        push    hl
        call    eb_clear
        pop     hl
        ld      de,EB+E_SIZE
        ld      bc,4
        ldir
        pop     hl
        ld      hl,PC
        call    hash_text
        ld      hl,(hash_want)
        ld      (EB+E_HASH),hl
        ld      hl,(hash_want+2)
        ld      (EB+E_HASH+2),hl
        ld      hl,PC                       ; (a clip file: the jobs see to those as the loader's; the launcher's
        call    is_clip                     ; lists, REMOVE as it takes the launcher)
        jr      z,.own
        ld      hl,PC
        call    is_list
        jr      nz,.card
.own:   or      a
        ret
.card:
        ld      hl,(scan_folder)
        ld      (EB+E_FOLD),hl
        ld      hl,PC
        call    heap_path_r
        ret     c
        call    eb_text
        ld      hl,ctab
        ld      de,(c_count)
        ld      a,d
        cp      TAB_PAGES
        ld      a,ERR_MEMORY
        ccf
        ret     c
        call    ent_store
        ret     c
        inc     de
        ld      (c_count),de
        ret

; Reads F entry DE's folder: how many entries it holds (F_COUNT), and its files into the C table. Carry if it fails.
scan_folder_de:
        ld      (scan_folder),de
        ld      hl,ftab
        call    ent_load
        ret     c
        ld      ix,EB+E_TEXT
        ld      de,scan_name
        call    heap_text
        ld      hl,c_nxc_slash              ; PB: c:/nxc/NAME
        call    set_pb
        ld      hl,scan_name
        call    copy_text
        call    progress_name_scan
        call    pb_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        ret     c
        ld      (dir2),a
        ld      hl,0
        ld      (scan_count),hl
.entry:
        ld      a,(dir2)
        ld      ix,DIR2
        rst     8
        db      F_READDIR
        jr      c,.fail
        or      a
        jr      z,.done
        ld      hl,DIR2
        call    is_dots
        jr      z,.entry
        ld      hl,(scan_count)
        inc     hl
        ld      (scan_count),hl
        ld      a,(DIR2)
        and     FAT_DIR
        jr      nz,.entry
        ld      hl,DIR2
        call    add_card_file
        jr      c,.fail
        jr      .entry
.done:
        ld      a,(dir2)
        rst     8
        db      F_CLOSE
        ld      de,(scan_folder)
        ld      hl,ftab
        call    ent_load
        ret     c
        ld      hl,(scan_count)
        ld      (EB+F_COUNT),hl
        ld      hl,ftab
        jp      ent_store
.fail:
        push    af
        ld      a,(dir2)
        rst     8
        db      F_CLOSE
        pop     af
        scf
        ret

; The whole of c:/nxc: its folders and every file in them, in the C table. Carry if it fails.
scan_card:
        ld      a,1
        call    scan_top
        ret     c
        ld      hl,(f_count)
        ld      (prog_total),hl
        ld      de,0
.folder:
        ld      hl,(f_count)
        or      a
        sbc     hl,de
        ret     z
        push    de
        call    scan_folder_de
        pop     de
        ret     c
        inc     de
        push    de
        ex      de,hl
        call    progress_count
        pop     de
        jr      .folder

; ---- whose files they are

; Marks each card file nxc's (CF_OURS, its CRC in E_OCRC) if the record lists it at its size, or if this release or an
; earlier one published a file of its path, size and CRC. Reads only the files that need it. Carry if it fails.
own_card:
        xor     a
        ld      (own_cands),a
        ld      hl,0                        ; sum32: what own_read has to read, in bytes' worth
        ld      (sum32),hl
        ld      (sum32+2),hl
        ld      de,0
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        jp      z,.known
        push    de
        ld      hl,ctab
        call    ent_load
        jp      c,.fail_de
        ld      hl,(EB+E_HASH)
        ld      (hash_want),hl
        ld      hl,(EB+E_HASH+2)
        ld      (hash_want+2),hl
        ld      hl,itab                     ; the record
        ld      bc,(i_count)
        ld      de,0
        call    ent_find
        jr      c,.release
        ld      hl,itab
        call    ent_at
        call    eb_size_is_ix
        jr      nz,.release
        ld      l,(ix+E_CRC)
        ld      h,(ix+E_CRC+1)
        ld      (EB+E_OCRC),hl
        ld      l,(ix+E_CRC+2)
        ld      h,(ix+E_CRC+3)
        ld      (EB+E_OCRC+2),hl
        ld      a,(job)
        cp      3
        jr      z,.verify
        ld      hl,rtab
        ld      bc,(r_count)
        ld      de,0
        call    ent_find
        jr      c,.verify
        ld      hl,rtab
        call    ent_at
        call    eb_size_is_ix
        jr      nz,.verify
        push    ix
        pop     hl
        ld      de,E_CRC
        add     hl,de
        ld      de,EB+E_OCRC
        call    same4
        jr      z,.owned
.verify:
        ld      a,(EB+E_FLAGS)
        or      CF_READ
        ld      (EB+E_FLAGS),a
        ld      bc,READ_FILE
        call    size_work
        call    clip_sum
        jr      .store
.owned: ld      a,(EB+E_FLAGS)
        or      CF_OURS
        ld      (EB+E_FLAGS),a
        jr      .store
.release:
        ld      hl,rtab                     ; this release
        ld      bc,(r_count)
        ld      de,0
        call    ent_find
        jr      c,.store
        ld      (EB+E_LINK),de
        ld      hl,rtab
        call    ent_at
        call    eb_size_is_ix
        jr      nz,.store
        ld      a,(EB+E_FLAGS)
        or      CF_CAND
        ld      (EB+E_FLAGS),a
        ld      a,1
        ld      (own_cands),a
.store:
        pop     de
        push    de
        ld      hl,ctab
        call    ent_store
        pop     de
        ret     c
        inc     de
        jp      .entry
.fail_de:
        pop     de
        scf
        ret
.known:
        call    own_read
        ret     c
        call    any_unowned                 ; earlier releases' files of their size: candidates too
        jr      z,.crcs
        ld      hl,known_cand
        call    known_pass
        ret     c
.crcs:
        call    crc_candidates
        ret     c
        ld      a,(own_needk)
        or      a
        ret     z
        ld      hl,known_match
        jp      known_pass

; Reads each card file marked CF_READ for its CRC: nxc's if it is as the record has it (E_OCRC). Carry if one cannot
; be read.
own_read:
        call    sum_total
        ret     z
        ld      hl,t_own_read
        call    progress_start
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
        and     CF_READ
        jr      z,.next
        ld      bc,READ_FILE
        call    size_work
        call    clip_mark_set
        ld      hl,c_drive
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    progress_name_pa
        call    crc_file_pa
        jr      c,.fail
        call    clip_reach
        ld      a,(EB+E_FLAGS)
        and     ~CF_READ
        ld      (EB+E_FLAGS),a
        ld      hl,crc_val
        ld      de,EB+E_OCRC
        call    same4
        jr      nz,.store
        ld      a,(EB+E_FLAGS)
        or      CF_OURS
        ld      (EB+E_FLAGS),a
.store:
        pop     de
        push    de
        ld      hl,ctab
        call    ent_store
        jr      c,.fail
.next:
        pop     de
        inc     de
        jr      .entry
.fail:
        pop     de
        scf
        ret

; sum32 += clip_c.
clip_sum:
        ld      hl,(sum32)
        ld      de,(clip_c)
        add     hl,de
        ld      (sum32),hl
        ld      hl,(sum32+2)
        ld      de,(clip_c+2)
        adc     hl,de
        ld      (sum32+2),hl
        ret

; clip_c: EB's size and BC.
size_work:
        ld      hl,(EB+E_SIZE)
        add     hl,bc
        ld      (clip_c),hl
        ld      hl,(EB+E_SIZE+2)
        ld      bc,0
        adc     hl,bc
        ld      (clip_c+2),hl
        ret

; prog_total: what preflight_update has to read, in bytes' worth. Z if nothing. Carry and A if an entry cannot be had.
pf_total:
        ld      hl,0
        ld      (sum32),hl
        ld      (sum32+2),hl
        ld      de,0
.entry: ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,sum_total
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        call    pf_cost
        call    nz,clip_sum
        pop     de
        inc     de
        jr      .entry
.fail:  pop     de
        ret

; prog_total from sum32. Z if it is 0. NC.
sum_total:
        call    progress_bytes_total        ; (HL: its high word)
        ld      a,h
        or      l
        ld      hl,(sum32)
        or      h
        or      l
        ret

; clip_c: what checking EB's release file is worth, in bytes read: its size and READ_FILE if UPDATE may copy it,
; READ_LOOK for a clip the record lists as the release has it. A 0 and Z if it is not checked.
pf_cost:
        ld      a,(EB+E_FLAGS)
        and     RF_ADD | RF_REP
        jr      nz,.read
        ld      a,(EB+E_FLAGS)
        and     RF_LOADER
        ret     z
        call    clip_paths
        jr      nz,.none
        call    clip_listed
        jr      nz,.read
        ld      hl,READ_LOOK
        ld      (clip_c),hl
        ld      hl,0
        ld      (clip_c+2),hl
        jr      .some
.read:  ld      bc,READ_FILE
        call    size_work
.some:  or      1
        ret
.none:  xor     a
        ret

; NZ if any card file is not yet nxc's.
any_unowned:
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
        and     CF_OURS | CF_CAND
        jr      z,.yes
        inc     de
        jr      .entry
.yes:
        or      1
        ret

; Z if EB's size is that of the entry at IX. Carry is the last compare's, not an error.
eb_size_is_ix:
        ld      a,(ix+E_SIZE)
        ld      hl,EB+E_SIZE
        cp      (hl)
        ret     nz
        ld      a,(ix+E_SIZE+1)
        inc     hl
        cp      (hl)
        ret     nz
        ld      a,(ix+E_SIZE+2)
        inc     hl
        cp      (hl)
        ret     nz
        ld      a,(ix+E_SIZE+3)
        inc     hl
        cp      (hl)
        ret

; Z if lp_size is the size of the entry at IX. Carry is the last compare's, not an error.
lp_size_is_ix:
        ld      a,(ix+E_SIZE)
        ld      hl,lp_size
        cp      (hl)
        ret     nz
        ld      a,(ix+E_SIZE+1)
        inc     hl
        cp      (hl)
        ret     nz
        ld      a,(ix+E_SIZE+2)
        inc     hl
        cp      (hl)
        ret     nz
        ld      a,(ix+E_SIZE+3)
        inc     hl
        cp      (hl)
        ret

; A KNOWN.TXT line: the card file of its path and size, if not nxc's yet, is a candidate.
known_cand:
        ld      hl,(lp_hash)
        ld      (hash_want),hl
        ld      hl,(lp_hash+2)
        ld      (hash_want+2),hl
        ld      hl,ctab
        ld      bc,(c_count)
        ld      de,0
        call    ent_find
        ccf
        ret     nc
        ld      hl,ctab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     CF_OURS
        ret     nz
        call    lp_size_is_ix
        jr      nz,known_no
        ld      a,(ix+E_FLAGS)
        or      CF_CAND
        ld      (ix+E_FLAGS),a
        ld      a,1
        ld      (own_cands),a
        or      a
        ret

; A KNOWN.TXT line: the card file of its path, size and CRC, read and not yet nxc's, is nxc's.
known_match:
        ld      hl,(lp_hash)
        ld      (hash_want),hl
        ld      hl,(lp_hash+2)
        ld      (hash_want+2),hl
        ld      hl,ctab
        ld      bc,(c_count)
        ld      de,0
        call    ent_find
        ccf
        ret     nc
        ld      hl,ctab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     CF_NEEDK
        ret     z
        call    lp_size_is_ix
        jr      nz,known_no
        push    ix
        pop     hl
        ld      de,E_OCRC
        add     hl,de
        ld      de,lp_crc
        call    same4
        jr      nz,known_no
        ld      a,(ix+E_FLAGS)
        and     ~CF_NEEDK
        or      CF_OURS
        ld      (ix+E_FLAGS),a
        or      a
        ret

; Not this card file. NC: to known_pass, carry is a failure, and the compare's own carry (a byte below the other) is
; not one. Returning it stopped UPDATE and REMOVE with "NextZXOS error" and a size byte, on a card with no record
; that had a file KNOWN.TXT lists at another size.
known_no:
        or      a
        ret

; Reads each candidate card file for its CRC: nxc's if this release's file of its path has it; otherwise KNOWN.TXT is
; asked (own_needk). Carry if one cannot be read.
crc_candidates:
        xor     a
        ld      (own_needk),a
        ld      a,(own_cands)
        or      a
        ret     z
        call    count_candidates            ; for the progress: the bytes to read
        ld      hl,t_reading
        call    progress_start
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
        and     CF_CAND
        jr      z,.next
        ld      hl,c_drive                  ; PA: c:/ and its path
        call    set_pa
        ld      ix,EB+E_TEXT
        call    heap_text
        call    progress_name_pa
        call    crc_file_pa
        jr      c,.fail
        ld      hl,(crc_val)
        ld      (EB+E_OCRC),hl
        ld      hl,(crc_val+2)
        ld      (EB+E_OCRC+2),hl
        ld      a,(EB+E_FLAGS)
        and     ~CF_CAND
        or      CF_NEEDK
        ld      (EB+E_FLAGS),a
        ld      de,(EB+E_LINK)              ; this release's file of that path, if any
        ld      a,d
        and     e
        inc     a
        jr      z,.ask
        ld      hl,rtab
        call    ent_at
        jr      c,.fail
        push    ix
        pop     hl
        ld      de,E_CRC
        add     hl,de
        ld      de,EB+E_OCRC
        call    same4
        jr      nz,.ask
        call    eb_size_is_ix
        jr      nz,.ask
        ld      a,(EB+E_FLAGS)
        and     ~CF_NEEDK
        or      CF_OURS
        ld      (EB+E_FLAGS),a
        jr      .stored
.ask:
        ld      a,1
        ld      (own_needk),a
.stored:
        pop     de
        push    de
        ld      hl,ctab
        call    ent_store
        jr      c,.fail
.next:
        pop     de
        inc     de
        jp      .entry
.fail:
        pop     de
        scf
        ret

; prog_total: the bytes of the candidates, read for their CRCs.
count_candidates:
        ld      hl,0
        ld      (sum32),hl
        ld      (sum32+2),hl
        ld      de,0
.entry:
        ld      hl,(c_count)
        or      a
        sbc     hl,de
        jr      z,.done
        ld      hl,ctab
        call    ent_at
        ret     c
        ld      a,(ix+E_FLAGS)
        and     CF_CAND
        call    nz,add_size_ix
        inc     de
        jr      .entry
.done:
        jp      progress_bytes_total

; sum32 += the size of the entry at IX. Keeps DE.
add_size_ix:
        push    de
        ld      hl,(sum32)
        ld      e,(ix+E_SIZE)
        ld      d,(ix+E_SIZE+1)
        add     hl,de
        ld      (sum32),hl
        ld      hl,(sum32+2)
        ld      e,(ix+E_SIZE+2)
        ld      d,(ix+E_SIZE+3)
        adc     hl,de
        ld      (sum32+2),hl
        pop     de
        ret

; ---- the record

; Writes c:/nxc/INSTALLED.TXT from the entries marked to be in it, unless the one there is the same. Its first line
; is "NXC installed " and the text at rec_id_ptr. R entries marked RF_OUT give a line of their path with E_OCRC and
; E_OSIZE, in the release's order; then I entries marked IF_OUT their own line. A: 0 if it was the same, 1 if
; written. Carry and A if it fails.
write_record:
        xor     a
        ld      (out_write),a
        call    emit_record                 ; first only measured
        ret     c
        ld      a,(inst_have)
        or      a
        jr      z,.write
        ld      hl,rec_len
        ld      de,out_len
        call    same4
        jr      nz,.write
        ld      hl,rec_crc
        ld      de,out_crc
        call    same4
        jr      nz,.write
        xor     a
        ret
.write:
        ld      hl,c_record
        call    set_pa
        call    pa_at
        ld      b,MODE_CREATE
        call    fopen
        ret     c
        ld      (handle),a
        ld      a,1
        ld      (out_write),a
        call    emit_record
        jr      c,.close_fail
        call    out_flush
        jr      c,.close_fail
        call    close_handle
        ret     c
        ld      a,1
        or      a
        ret
.close_fail:
        push    af
        call    close_handle
        pop     af
        scf
        ret

emit_record:
        ld      hl,0
        ld      (out_pos),hl
        ld      (out_len),hl
        ld      (out_len+2),hl
        call    crc_start
        ld      hl,k_installed
        call    out_text
        ret     c
        ld      hl,(rec_id_ptr)
        call    out_text
        ret     c
        call    out_crlf
        ret     c
        ld      de,0
.release:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        jr      z,.record
        push    de
        ld      hl,rtab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     RF_OUT
        call    nz,out_entry
        jr      c,.fail
        pop     de
        inc     de
        jr      .release
.record:
        ld      de,0
.rec:
        ld      hl,(i_count)
        or      a
        sbc     hl,de
        jr      z,.end
        push    de
        ld      hl,itab
        call    ent_load
        jr      c,.fail
        ld      a,(EB+E_FLAGS)
        and     IF_OUT
        jr      z,.skip
        ld      hl,(EB+E_CRC)               ; its own CRC and size
        ld      (EB+E_OCRC),hl
        ld      hl,(EB+E_CRC+2)
        ld      (EB+E_OCRC+2),hl
        ld      hl,(EB+E_SIZE)
        ld      (EB+E_OSIZE),hl
        ld      hl,(EB+E_SIZE+2)
        ld      (EB+E_OSIZE+2),hl
        call    out_entry
        jr      c,.fail
.skip:
        pop     de
        inc     de
        jr      .rec
.fail:
        pop     de
        scf
        ret
.end:
        ld      hl,(crc_val)                ; as lr_crc keeps it: not finished
        ld      (out_crc),hl
        ld      hl,(crc_val+2)
        ld      (out_crc+2),hl
        or      a
        ret

; A record line from EB: E_OCRC in hex, E_OSIZE in decimal, its path.
out_entry:
        ld      hl,EB+E_OCRC+3
        ld      b,4
.hex:
        ld      a,(hl)
        rrca
        rrca
        rrca
        rrca
        call    .nibble
        ret     c
        ld      a,(hl)
        call    .nibble
        ret     c
        dec     hl
        djnz    .hex
        ld      a,' '
        call    out_byte
        ret     c
        ld      hl,(EB+E_OSIZE)
        ld      de,(EB+E_OSIZE+2)
        ld      ix,NUMBUF
        call    dec32
        ld      hl,NUMBUF
        call    out_text
        ret     c
        ld      a,' '
        call    out_byte
        ret     c
        ld      ix,EB+E_TEXT
        ld      de,PC
        call    heap_text
        ld      hl,PC
        call    out_text
        ret     c
        jp      out_crlf
.nibble:
        and     15
        add     a,'0'
        cp      '9' + 1
        jr      c,.digit
        add     a,'a' - '9' - 1
.digit:
        jp      out_byte

out_crlf:
        ld      a,13
        call    out_byte
        ret     c
        ld      a,10
        jp      out_byte

out_text:
        ld      a,(hl)
        or      a
        ret     z
        call    out_byte
        ret     c
        inc     hl
        jr      out_text

; A onto the record: counted and into crc_val (emit_record's own), and, writing, into the out page, written out
; when full. Keeps BC, DE, HL.
out_byte:
        push    hl
        push    de
        push    bc
        push    af
        call    crc_byte
        pop     af
        ld      c,a
        ld      hl,(out_len)
        inc     hl
        ld      (out_len),hl
        ld      a,h
        or      l
        jr      nz,.counted
        ld      hl,(out_len+2)
        inc     hl
        ld      (out_len+2),hl
.counted:
        ld      a,(out_write)
        or      a
        jr      z,.done
        ld      a,OUT_PAGE_AT
        call    buf_page
        jr      c,.fail
        ld      hl,(out_pos)
        ld      a,h
        or      $60
        ld      h,a
        ld      (hl),c
        ld      hl,(out_pos)
        inc     hl
        ld      (out_pos),hl
        ld      a,h
        cp      $20
        jr      c,.done
        call    out_flush
        jr      c,.fail
.done:
        pop     bc
        pop     de
        pop     hl
        or      a
        ret
.fail:
        pop     bc
        pop     de
        pop     hl
        scf
        ret

out_flush:
        ld      a,OUT_PAGE_AT
        call    buf_page
        ret     c
        ld      hl,$6000
        ld      de,(out_pos)
        ld      a,d
        add     a,$60                       ; (out_pos may be $2000: added, not or'd)
        ld      d,a
        call    write_span
        ret     c
        ld      hl,0
        ld      (out_pos),hl
        ret

; DE:HL in decimal, with its 0, at IX. IX is left on the 0.
dec32:
        ld      (d32),hl
        ld      (d32+2),de
        ld      iy,pow10
        ld      b,10                        ; the powers, 10^9 down to 1
        ld      c,0                         ; 1 once a digit is written
.power:
        ld      a,'0'
        ld      (d32_digit),a
.sub:
        ld      hl,(d32)                    ; d32 - 10^n, while that is not below 0
        ld      e,(iy+0)
        ld      d,(iy+1)
        or      a
        sbc     hl,de
        push    hl
        ld      hl,(d32+2)
        ld      e,(iy+2)
        ld      d,(iy+3)
        sbc     hl,de
        jr      c,.under
        ld      (d32+2),hl
        pop     hl
        ld      (d32),hl
        ld      hl,d32_digit
        inc     (hl)
        jr      .sub
.under:
        pop     hl
        ld      a,(d32_digit)
        cp      '0'
        jr      nz,.put
        ld      a,c
        or      a
        jr      nz,.put_zero
        ld      a,b                         ; the last power always gives a digit
        dec     a
        jr      nz,.next
.put_zero:
        ld      a,'0'
.put:
        ld      (ix),a
        inc     ix
        ld      c,1
.next:
        inc     iy
        inc     iy
        inc     iy
        inc     iy
        djnz    .power
        ld      (ix),0
        ret

pow10:  dd      1000000000, 100000000, 10000000, 1000000, 100000, 10000, 1000, 100, 10, 1
