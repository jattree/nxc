; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; INSTALL.NEX's files and memory: NextZXOS's esxDOS calls (RST $08), names made short enough for it, and the 8K pages
; the lists, the card's names and the copy buffer live in, mapped one at a time at 0x6000 (MMU3). Part of install.asm.

; ---- pages

; Maps page A at 0x6000 (MMU3), unless it is there already. Keeps every register but F.
map3:
        push    af
        push    bc
        ld      c,a
        ld      a,(mmu3)
        cp      c
        jr      z,.same
        ld      a,c
        ld      (mmu3),a
        ld      bc,NR_SELECT
        ld      a,NR_MMU3
        out     (c),a
        ld      b,high NR_ACCESS
        ld      a,(mmu3)
        out     (c),a
.same:
        pop     bc
        pop     af
        ret

; Puts BASIC's page back at 0x6000, as NextZXOS left it.
unmap3:
        ld      a,BASIC_PAGE
        jr      map3

; A: a page NextZXOS gives, for the rest of the run (the soft reset at the end frees it). Carry if there is none.
page_alloc:
        push    hl
        ld      hl,BANK_ALLOC
        call    ide_bank
        pop     hl
        ccf                                 ; +3DOS: carry is success
        ret

; (After M_P3DOS: what is at 0x6000 is not known; map3 maps it again next time.)

; Asks NextZXOS for page E, the ones INSTALL.NEX's Layer 2 and the ident use, so that it never gives them out. What it
; answers does not matter: these pages lie above the ones NextZXOS keeps for itself (0-23, seen on v2.09).
page_reserve:
        push    hl
        ld      hl,BANK_RESERVE
        call    ide_bank
        pop     hl
        ret

; Gives page E back to NextZXOS. Keeps HL.
page_free:
        push    hl
        ld      hl,BANK_FREE
        call    ide_bank
        pop     hl
        ret

; IDE_BANK through M_P3DOS: HL the reason, E a page. A: the page it gives; carry for success, as +3DOS answers.
; M_P3DOS passes the other register set on to the routine. Keeps BC, DE, HL, IX and the other set.
ide_bank:
        push    bc
        push    de
        push    hl
        push    ix
        exx
        push    bc
        push    de
        push    hl
        exx
        ld      d,0
        exx                                 ; HL and E for IDE_BANK in the other set now
        ld      de,IDE_BANK
        ld      c,7
        rst     8
        db      M_P3DOS
        ld      a,e
        push    af
        ld      a,$ff                       ; (0x6000 mapped again when next wanted)
        ld      (mmu3),a
        pop     af
        pop     hl
        pop     de
        pop     bc
        exx
        pop     ix
        pop     hl
        pop     de
        pop     bc
        ret

; HL: a page table (a byte for each page, 0 for one not had yet), A: a place in it. Maps that page at 0x6000,
; getting it from NextZXOS first if need be. Carry and A = ERR_MEMORY if NextZXOS has no more. Keeps BC, DE, HL.
map_slot:
        push    hl
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,(hl)
        or      a
        jr      nz,.have
        call    page_alloc
        jr      c,.none
        ld      (hl),a
.have:
        call    map3
        pop     hl
        or      a
        ret
.none:
        pop     hl
        ld      a,ERR_MEMORY
        scf
        ret

; A: one of the single pages (COPY_PAGE_AT, STREAM_PAGE_AT, OUT_PAGE_AT, CFG_PAGE_AT): maps it at 0x6000. Carry if
; there is no memory for it.
buf_page:
        push    hl
        ld      hl,pages1
        call    map_slot
        pop     hl
        ret

; Every single page, had from NextZXOS now if it has not been: before the lists, which take what is left, so that a
; job short of memory finds out while it reads them and has changed nothing. (Not every use of a buffer asks whether
; there was a page for it.) Carry and A = ERR_MEMORY if there is not the memory.
bufs_take:
        ld      b,SINGLE_PAGES
.page:
        ld      a,b
        dec     a
        call    buf_page
        ret     c
        djnz    .page
        ret

; ---- names

; HL: a name in full, from its drive. Makes that drive the default and the name's folder the current one, and leaves
; IX on the name's last part: NextZXOS refuses a name over 193 characters (error 7, seen on v2.09), and a patch's
; folder and file names together can be longer. If that cannot be done, IX is the whole name, which then fails as it
; would have. Each folder in the name costs NextZXOS a search of the one it is in: among c:/nxc's long names, about
; 80 ms in JNext, which is most of what copying the patches takes, so the jobs make each folder current once.
pa_at:
        ld      hl,PA
        jr      at
pb_at:
        ld      hl,PB
at:
        ld      (at_name),hl
        push    hl
        pop     ix
        ld      a,(hl)                      ; "X:/" first?
        call    upper
        sub     'A'
        cp      16
        ret     nc
        rlca
        rlca
        rlca
        or      1
        ld      c,a
        inc     hl
        ld      a,(hl)
        cp      ':'
        ret     nz
        inc     hl
        ld      a,(hl)
        cp      '/'
        ret     nz
        ld      a,(at_drive)
        cp      c
        jr      z,.drive
        ld      a,c
        push    af
        rst     8
        db      M_GETSETDRV
        ld      ix,(at_name)
        jr      nc,.remember
        pop     bc
        ld      hl,at_drive
        ld      (hl),0
        scf
        ret
.remember:
        pop     af
        ld      (at_drive),a
.drive: ld      hl,(at_name)
        ld      d,h
        ld      e,l
.scan:
        ld      a,(hl)
        or      a
        jr      z,.ended
        inc     hl
        cp      '/'
        jr      nz,.scan
        ld      d,h                         ; DE: just after the last '/'
        ld      e,l
        jr      .scan
.ended:
        ld      (at_leaf),de
        ld      hl,(at_name)                ; the folder ends before the last '/', or after it if that is the top's
        inc     hl
        inc     hl
        inc     hl
        or      a
        sbc     hl,de
        jr      z,.top
        dec     de
.top:
        ld      (at_end),de
        ld      a,(de)
        ld      (at_byte),a
        xor     a
        ld      (de),a
        ld      ix,(at_name)
        ld      hl,cwd_now                  ; already the current folder?
        call    same_text
        jr      z,.current
        ld      ix,(at_name)
        ld      a,'*'
        rst     8
        db      F_CHDIR
        push    af
        jr      c,.failed
        ld      hl,(at_name)                ; remember it
        ld      de,cwd_now
        call    copy_text
        jr      .back
.failed:
        xor     a
        ld      (cwd_now),a
.back:
        ld      hl,(at_end)
        ld      a,(at_byte)
        ld      (hl),a
        pop     af
        ld      ix,(at_name)
        ret     c
        ld      ix,(at_leaf)
        ret
.current:
        ld      hl,(at_end)
        ld      a,(at_byte)
        ld      (hl),a
        ld      ix,(at_leaf)
        or      a
        ret

; Forgets which folder is current: after anything that may change it, or a folder made or removed.
cwd_forget:
        xor     a
        ld      (cwd_now),a
        ret

rename:                                     ; PA to PB, both short, in one folder
        ld      ix,PA
        ld      de,PB
        ld      a,'*'
        rst     8
        db      F_RENAME
        ret

stat_pa:                                    ; carry if PA is not a file; otherwise STATBUF
        call    pa_at
        jr      c,stat_parent_error
        ld      de,STATBUF
        ld      a,'*'
        rst     8
        db      F_STAT
        ret

stat_parent_error:
        cp      17                          ; F_CHDIR: folder does not exist
        scf
        ret     nz
        ld      a,5
        ret
stat_pb:
        call    pb_at
        jr      c,stat_parent_error
        ld      de,STAT2
        ld      a,'*'
        rst     8
        db      F_STAT
        ret

fopen:                                      ; IX: the name, B: the mode
        ld      a,'*'
        rst     8
        db      F_OPEN
        ret

close_handle:
        ld      a,(handle)
        rst     8
        db      F_CLOSE
        ret

; Writes HL up to DE to (handle). Carry and A if it fails, A = ERR_FULL if not all of it was written.
write_span:
        ex      de,hl
        or      a
        sbc     hl,de
        ret     z
        ld      b,h
        ld      c,l
        push    bc
        push    de
        pop     ix
        ld      a,(handle)
        rst     8
        db      F_WRITE
        pop     de
        ret     c
        ld      a,b
        cp      d
        jr      nz,.short
        ld      a,c
        cp      e
        ret     z
.short:
        ld      a,ERR_FULL
        scf
        ret

set_pa:                                     ; PA = the text at HL
        ld      de,PA
        jr      copy_text
set_pb:
        ld      de,PB
        jr      copy_text
src_pa:                                     ; PA = SRC and the text at HL
        push    hl
        ld      hl,SRC
        ld      de,PA
        call    copy_text
        pop     hl
copy_text:                                  ; HL's text to DE and its 0; DE left on the 0, HL after it
        call    txt                         ; (one of the text page's: from its copy)
.c:     ld      a,(hl)
        ld      (de),a
        inc     hl
        or      a
        ret     z
        inc     de
        jr      .c

; Z if the texts at HL and IX are the same, without regard to case.
same_text:
        push    hl
        push    ix
.char:
        ld      a,(ix)
        call    upper
        ld      c,a
        ld      a,(hl)
        call    upper
        cp      c
        jr      nz,.end
        or      a
        jr      z,.end
        inc     hl
        inc     ix
        jr      .char
.end:
        pop     ix
        pop     hl
        ret

upper:
        cp      'a'
        ret     c
        cp      'z' + 1
        ret     nc
        sub     32
        ret

lower:
        cp      'A'
        ret     c
        cp      'Z' + 1
        ret     nc
        add     a,32
        ret

; F_CHMOD on the file named at HL: B the values, C the one bit to change.
chmod:
        push    bc
        call    at
        pop     bc
        ld      a,'*'
        rst     8
        db      F_CHMOD
        ret

; Deletes the file named in PA if it is there, read-only or not. Carry and A if it is there and cannot be.
remove_pa:
        call    stat_pa
        jr      nc,.exists
        cp      5                           ; only ENOENT means there is nothing to remove
        ret     z
        scf
        ret
.exists:
        ld      a,(STATBUF+2)
        and     FAT_RO
        jr      z,.unlink
        ld      hl,PA
        ld      bc,A_WRITE * 256 + A_WRITE
        call    chmod
.unlink:
        call    pa_at
        ld      a,'*'
        rst     8
        db      F_UNLINK
        ret

; Gives the file named at HL, a new one (archive only), the FAT attributes in A, one bit to a call: hidden and system
; are one attribute to NextZXOS, so either gives both.
put_attributes:
        ld      (attr_name),hl
        ld      (attr_want),a
        and     A_HIDDEN | A_SYSTEM
        jr      z,.ro
        ld      bc,A_SYSTEM * 256 + A_SYSTEM
        call    .chmod
        ret     c
.ro:
        ld      a,(attr_want)
        and     FAT_RO
        jr      z,.archive
        ld      bc,A_WRITE                  ; B 0: not writable
        call    .chmod
        ret     c
.archive:
        ld      a,(attr_want)
        and     A_ARCH
        ret     nz
        ld      bc,A_ARCH                   ; B 0: no archive bit
.chmod:
        ld      hl,(attr_name)
        jp      chmod

; NC if the folder named in PA is there.
dir_exists_pa:
        call    pa_at
        ld      a,'*'
        ld      b,0
        rst     8
        db      F_OPENDIR
        ret     c
        rst     8
        db      F_CLOSE
        or      a
        ret

; ---- copying

; Copies PA to PB unless PB already has the same bytes. A: 0 if it was the same, 1 if copied. Carry and A, the error,
; if it fails. Each file is opened once and its length taken from its handle.
install_file:
        call    open_source                 ; PA, as handle2, its length in STATBUF
        ret     c
        call    pb_at
        ld      b,MODE_READ
        call    fopen
        jr      nc,.opened
        cp      5
        jp      z,copy_open
        jp      close_source_error
.opened:
        ld      (handle),a
        ld      ix,STAT2
        rst     8
        db      F_FSTAT
        jr      c,.read_failed
        ld      hl,STATBUF+7
        ld      de,STAT2+7
        ld      b,4
.size:
        ld      a,(de)
        cp      (hl)
        jr      nz,.differ
        inc     hl
        inc     de
        djnz    .size
.chunk:
        ld      a,COPY_PAGE_AT
        call    buf_page
        ld      ix,$6000
        ld      bc,4096
        call    src_read
        jr      c,.read_failed
        push    bc
        ld      a,(handle)
        ld      ix,$7000
        ld      bc,4096
        rst     8
        db      F_READ
        pop     de
        jr      c,.read_failed
        ld      a,b                         ; the same count from both
        cp      d
        jr      nz,.differ
        ld      a,c
        cp      e
        jr      nz,.differ
        or      b
        jr      z,.same
        ld      hl,$6000
        ld      de,$7000
.byte:
        ld      a,(de)
        cp      (hl)
        jr      nz,.differ
        inc     hl
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        jr      .chunk
.same:
        call    close_handle
        call    close_source
        xor     a
        ret
.read_failed:
        push    af
        call    close_handle
        pop     af
        jp      close_source_error
.differ:
        call    close_handle
        call    src_rewind                  ; the source from its start again
        jp      c,close_source_error
        call    stat_pb                     ; PB's attributes, to get past and put back
        jp      c,close_source_error
        ld      a,1
        ld      (dst_had),a
        ld      a,(STAT2+2)
        ld      (dst_attr),a
        jr      copy_open

; Copies PA to PB, which is not there. Carry and A, the error, if it fails.
copy_file:
        call    open_source
        ret     c

; Copies the open source (handle2, its length in STATBUF) to PB. A PB already there (dst_had) is written over in place
; and cut to the new length, so that its entry, and with it its attributes, stay: only a read-only attribute is in the
; way, and that is cleared and then put back, one bit to a call, as NextZXOS's F_CHMOD does not apply several at once
; as asked. A: 1. Carry and A, the error, if it fails. 8K at a time, through the copy page at 0x6000.
copy_open:
        ld      b,MODE_CREATE
        ld      a,(dst_had)
        or      a
        jr      z,.open
        ld      a,(dst_attr)
        and     FAT_RO
        jr      z,.over
        ld      hl,PB
        ld      bc,A_WRITE * 256 + A_WRITE  ; writable
        call    chmod
        jr      c,close_source_error
.over:
        ld      b,MODE_OVER
.open:
        push    bc
        call    pb_at
        pop     bc
        call    fopen
        jr      c,close_source_error
        ld      (handle),a
        call    copy_data
        jr      c,.close_both
.end:
        ld      a,(dst_had)                 ; written over: cut to the source's length
        or      a
        jr      z,.close
        ld      de,(STATBUF+7)
        ld      bc,(STATBUF+9)
        ld      a,(handle)
        rst     8
        db      F_FTRUNCATE
        jr      c,.close_both
.close:
        call    close_handle
        jr      c,close_source_error
        call    close_source
        ld      a,(dst_had)
        or      a
        jr      z,.done
        ld      a,(dst_attr)
        and     FAT_RO
        jr      z,.archive
        ld      hl,PB
        ld      bc,A_WRITE                  ; read-only again: B 0, not writable
        call    chmod
        ret     c
.archive:
        ld      a,(dst_attr)                ; writing may have set the archive bit
        and     A_ARCH
        jr      nz,.done
        ld      hl,PB
        ld      bc,A_ARCH                   ; cleared: B 0, C A_ARCH
        call    chmod
        ret     c
.done:
        ld      a,1
        or      a
        ret
.close_both:
        push    af
        call    close_handle
        pop     af
close_source_error:                         ; closes the source, keeping A, with carry
        push    af
        call    close_source
        pop     af
        scf
        ret

; Copies handle2 to handle, 8K at a time through the copy page, to the source's end, counting what it writes in
; prog_done and drawing the progress after each piece. Carry and A if it fails.
copy_data:
        ld      a,COPY_PAGE_AT
        call    buf_page
        ret     c
        ld      ix,$6000
        ld      bc,$2000
        call    src_read
        ret     c
        ld      a,b
        or      c
        ret     z
        push    bc
        ld      hl,$6000
        ld      d,h
        ld      e,l
        add     hl,bc
        ex      de,hl
        call    write_span
        pop     bc
        ret     c
        call    progress_bytes
        jr      copy_data

; Opens PA for reading as handle2, its length in STATBUF; dst_had cleared. A file INSTALL.NEX carries (the loader,
; its hand-off, the nxc folder's README) is read from INSTALL.NEX itself (inst_own.asm), as there is no such file
; beside it; it is alone in what copy_group opens at once, as nxc/README.txt is a group of its own.
open_source:
        xor     a
        ld      (dst_had),a
        ld      (src_own),a
        call    own_find
        jp      nc,open_own
        ld      ix,PA                       ; src_whole: by its whole name, the current folder left as it is
        ld      a,(src_whole)               ; (the clips: their folder on the card stays current, and only
        or      a                           ; the source's name is looked for, once)
        call    z,pa_at
        ld      b,MODE_READ
        call    fopen
        ret     c
        ld      (handle2),a
        ld      ix,STATBUF
        rst     8
        db      F_FSTAT
        ret     nc
        jp      close_source_error

close_source:
        ld      a,(handle2)

; Closes handle A, unless it is INSTALL.NEX's own, which stays open to the end. Keeps BC.
close_a:
        push    bc
        ld      b,a
        ld      a,(tail_ok)
        or      a
        jr      z,.close
        ld      a,(nex_handle)
        cp      b
        jr      z,.kept
.close:
        ld      a,b
        pop     bc
        rst     8
        db      F_CLOSE
        ret
.kept:
        pop     bc
        or      a
        ret

; The CRC-32 of the file named in PA, in crc; its length in STATBUF. Carry and A if it cannot be read.
crc_file_pa:
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        ret     c
        ld      (handle2),a
        ld      ix,STATBUF
        rst     8
        db      F_FSTAT
        jp      c,close_source_error
        xor     a
        ld      (src_own),a
crc_open_source:
        call    crc_start
.chunk:
        ld      a,COPY_PAGE_AT
        call    buf_page
        ld      a,(handle2)
        ld      ix,$6000
        ld      bc,$2000
        call    src_read
        jp      c,close_source_error
        ld      a,b
        or      c
        jr      z,.end
        push    bc
        ld      hl,$6000
        call    crc_block
        pop     bc
        call    progress_read
        jr      .chunk
.end:
        call    crc_finish
        jp      close_source

; Save and compare the FAT metadata of files read while drawing the installer menu.
snapshot_stamp:
        push    de
        call    stat_pa
        pop     de
        jr      c,.invalid
        call    save_stamp
        ld      a,1
        ret
.invalid:xor    a
        ret
save_stamp:
        ld      hl,STATBUF+2
        ld      bc,9
        ldir
        ret
; Z if PA still describes the file for which DE holds a stamp.
matches_stamp:
        push    de
        call    stat_pa
        pop     de
        jr      nc,match_stat
        or      1
        ret
match_stat:
        ld      hl,STATBUF+2
        ld      b,9
.byte:  ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .byte
        ret
