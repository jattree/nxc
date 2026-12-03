; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The files INSTALL.NEX carries after its banks (install.asm, "the tail"): the loader, its hand-off, the launcher and
; the nxc folder's README, which it puts on the card, and the Fogjaw ident. NEXLOAD leaves INSTALL.NEX open, its handle in
; nex_handle, and they are read through that handle: one of them is a copy's source as a file of the release folder
; would be (open_source finds it by its path), and the handle is never closed. Part of install.asm, in bank 0.

; The files a job copies from INSTALL.NEX itself: each its path in the release, as RELEASE.TXT gives it, then its
; place in the tail and its length.
own_files:
        dw      k_loader1
        dd      tl_nexclash_at, tl_nexclash_len
        dw      k_loader2
        dd      tl_hand_at, tl_hand_len
        dw      k_loader3
        dd      tl_launcher_at, tl_launcher_len
        dw      k_readme
        dd      tl_readme_at, tl_readme_len
        dw      0
own_text:       dd      tl_text_at
own_gms:        dd      tl_gms_at
own_gin:        dd      tl_gin_at
own_start:      dd      0
own_length:     dd      TAIL_AT + tail_len
own_magic:      db      "NXC tail",0

; Is INSTALL.NEX whole? tail_ok 1 if NEXLOAD gave its handle, its length is what was assembled, and its tail starts
; as it should: if not, nothing is read from it and the jobs refuse at "Files to install".
tail_check:
        xor     a
        ld      (tail_ok),a
        ld      a,(nex_handle)
        inc     a
        ret     z                           ; none given: still $FF
        dec     a
        ld      ix,STATBUF
        rst     8
        db      F_FSTAT
        ret     c
        ld      hl,STATBUF+7
        ld      de,own_length
        call    same4
        ret     nz
        ld      hl,own_start
        call    nex_seek
        ret     c
        ld      a,(nex_handle)
        ld      ix,STATBUF
        ld      bc,9
        rst     8
        db      F_READ
        ret     c
        ld      ix,STATBUF
        ld      hl,own_magic
        call    same_text
        ret     nz
        ld      a,1
        ld      (tail_ok),a
        ret

; INSTALL.NEX to the place in its tail in the four bytes at HL. Carry and A if NextZXOS refuses.
nex_seek:
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        ex      de,hl
        ld      de,TAIL_AT
        add     hl,de
        ex      de,hl
        jr      nc,.seek
        inc     bc
.seek:
        ld      a,(nex_handle)
        ld      ix,0                        ; IXL 0: from the file's start
        rst     8
        db      F_SEEK
        ret

; NC, and own_ptr on its entry in own_files, if PA, past SRC, is the path of a file INSTALL.NEX carries; carry if not.
own_find:
        ld      hl,SRC
        ld      ix,PA
.past:
        ld      a,(hl)
        or      a
        jr      z,.name
        inc     hl
        inc     ix
        jr      .past
.name:
        ld      hl,own_files
.entry:
        ld      (own_ptr),hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      e
        scf
        ret     z
        ex      de,hl
        call    same_text
        jr      z,.found
        ld      hl,(own_ptr)
        ld      de,10
        add     hl,de
        jr      .entry
.found:
        or      a
        ret

; handle2 is INSTALL.NEX at the start of the file at own_ptr, its length in STATBUF and src_left. Carry and A if
; INSTALL.NEX is not whole, or NextZXOS refuses.
open_own:
        ld      a,(tail_ok)
        or      a
        ld      a,5                         ; (not whole: as if the file were not there)
        scf
        ret     z
own_rewind:
        ld      hl,(own_ptr)
        inc     hl
        inc     hl
        push    hl
        call    nex_seek
        pop     hl
        ret     c
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        push    hl
        ld      de,src_left
        ld      bc,4
        ldir
        pop     hl
        ld      de,STATBUF+7
        ld      bc,4
        ldir
        ld      a,(nex_handle)
        ld      (handle2),a
        ld      a,1
        ld      (src_own),a
        or      a
        ret

; Reads up to BC bytes of the source (handle2) to IX. BC: what was read, 0 at its end. Carry and A if it fails. One of
; INSTALL.NEX's own files ends at its length, not at the end of INSTALL.NEX.
src_read:
        ld      a,(src_own)
        or      a
        jr      z,.read
        ld      hl,(src_left+2)             ; less left than BC: only that
        ld      a,h
        or      l
        jr      nz,.read
        ld      hl,(src_left)
        or      a
        sbc     hl,bc
        jr      nc,.read
        ld      bc,(src_left)
        ld      a,b
        or      c
        ret     z
.read:
        ld      a,(handle2)
        rst     8
        db      F_READ
        ret     c
        ld      a,(src_own)
        or      a
        ret     z
        ld      hl,(src_left)               ; what is left, less what was read
        or      a
        sbc     hl,bc
        ld      (src_left),hl
        ret     nc
        ld      hl,(src_left+2)
        dec     hl
        ld      (src_left+2),hl
        or      a
        ret

; The source (handle2) from its start again. Carry and A if it fails.
src_rewind:
        ld      a,(src_own)
        or      a
        jr      nz,own_rewind
        ld      a,(handle2)
        ld      bc,0
        ld      de,0
        ld      ix,0                        ; IXL 0: from the start
        rst     8
        db      F_SEEK
        ret

; Carry if a file INSTALL.NEX carries is not the one RELEASE.TXT lists, by its length and CRC-32 (A: ERR_DAMAGED):
; INSTALL.NEX and RELEASE.TXT from two releases, which would make the record wrong. One it does not list is not put
; on the card (load_release has refused a list without the loader). Carry and A if one cannot be read.
own_check:
        ld      hl,own_files
.file:
        ld      (own_ptr),hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      e
        ret     z
        ex      de,hl
        call    hash_text
        ld      hl,rtab
        ld      bc,(r_count)
        ld      de,0
        call    ent_find
        jr      c,.next
        ld      hl,rtab
        call    ent_load
        ret     c
        call    own_rewind
        ret     c
        ld      hl,STATBUF+7
        ld      de,EB+E_SIZE
        call    same4
        jr      nz,.damaged
        call    crc_start
.chunk:
        ld      a,COPY_PAGE_AT
        call    buf_page
        ret     c
        ld      ix,$6000
        ld      bc,$2000
        call    src_read
        ret     c
        ld      a,b
        or      c
        jr      z,.sum
        ld      hl,$6000
        call    crc_block
        jr      .chunk
.sum:
        call    crc_finish
        ld      hl,crc_val
        ld      de,EB+E_CRC
        call    same4
        jr      nz,.damaged
.next:
        ld      hl,(own_ptr)
        ld      de,10
        add     hl,de
        jr      .file
.damaged:
        ld      a,ERR_DAMAGED
        scf
        ret
