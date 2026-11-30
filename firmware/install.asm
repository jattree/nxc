; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX: sets up a NextZXOS card for .nxc patches, on the Next itself, doing what tools/setup_card.py does from a
; computer. Opened from the Browser in the release folder (tools/make_release.py), it:
;
; 1. checks, writing nothing: that this is NextZXOS, that c:/nextzxos/browser.cfg and c:/machines/next/enNextZX.rom
;    are there, that dot/NEXCLASH and nextzxos/NXCHAND.BAS are in the folder it was opened from, that browser.cfg can
;    take the NXC line, that c:/dot, c:/nxc and c:/tmp are folders or missing, and that the card has room;
; 2. makes c:/dot, c:/nxc and c:/tmp if missing;
; 3. copies NEXCLASH to c:/dot and NXCHAND.BAS to c:/nextzxos, unless each is already the same, and nxc/README.txt to
;    c:/nxc if that has none;
; 4. keeps browser.cfg as browser.cfg.bak-pre-nxc, the first time only;
; 5. puts the NXC line in browser.cfg by setup_card.py's rules: in place of the NXC line already there (any others
;    dropped), or else just before the first Z80,SNA line, every other line kept as it was. It writes the new file as
;    browser.cfg.nxc-new, renames browser.cfg to browser.cfg.nxc-old, the new one to browser.cfg, then deletes the old,
;    so browser.cfg is never half written;
; 6. offers to copy the release's nxc/ folders to c:/nxc, skipping each file already there and the same.
;
; Names are matched without regard to case, as FAT does. A file already there is written over in place, so it keeps
; its attributes; a read-only one is made writable for that and read-only again after. Run again, it changes nothing
; that is already right.
; At the end any key restarts the Next (a soft reset), as a .nex cannot return to the Browser.
;
; Memory: everything is in bank 2 (0x8000-0xBFFF), which the .nex holds; nothing given to NextZXOS lies at 0xC000 or
; above. ROM 3's font is read at 0x3D00, as .nexload leaves the 48K ROM paged. No Z80N-only instruction is used, so
; that it runs on a plain Z80 emulator in tests/test_install_nex.py; NextREGs are written through their ports.
;
; Build: sjasmplus --nologo firmware/install.asm   (writes firmware/INSTALL.NEX)

        DEVICE  ZXSPECTRUMNEXT
        org     $8000

M_DOSVERSION    equ $88
M_GETSETDRV     equ $89
F_OPEN          equ $9a
F_CLOSE         equ $9b
F_READ          equ $9d
F_WRITE         equ $9e
F_SEEK          equ $9f
F_FSTAT         equ $a1
F_FTRUNCATE     equ $a2
F_OPENDIR       equ $a3
F_READDIR       equ $a4
F_GETCWD        equ $a8
F_CHDIR         equ $a9
F_MKDIR         equ $aa
F_STAT          equ $ac
F_UNLINK        equ $ad
F_CHMOD         equ $af
F_RENAME        equ $b0
F_GETFREE       equ $b1

MODE_READ       equ $01
MODE_CREATE     equ $0e                     ; write, create or truncate
MODE_NEW        equ $06                     ; write, create only if missing
MODE_OVER       equ $0a                     ; write, open the file there (or create it)
DIR_LFN         equ $10                     ; F_OPENDIR: long names

FAT_RO          equ $01                     ; in F_STAT's and F_READDIR's attributes (MS-DOS format)
FAT_DIR         equ $10
A_WRITE         equ $01                     ; F_CHMOD's bits: A_WRITE set is writable, the opposite of FAT_RO
A_HIDDEN        equ $02
A_SYSTEM        equ $04
A_ARCH          equ $20

ERR_FULL        equ 9                       ; esxDOS's "drive full", also used for a short write
ERR_EXISTS      equ 18

NR_SELECT       equ $243b
NR_ACCESS       equ $253b

FONT            equ $3d00                   ; ROM 3's, for characters 32 to 127
ROWS            equ 24
TOP             equ 2                       ; the first row of text, under the title
LABEL_W         equ 20                      ; a step's label, then dots to RESULT_AT
RESULT_AT       equ 22
ATTR_TEXT       equ $38                     ; black on white
ATTR_TITLE      equ $4f                     ; bright white on blue
ATTR_GOOD       equ $39                     ; blue on white
ATTR_BAD        equ $3a                     ; red on white

FL_NXC          equ 1                       ; a browser.cfg line is for NXC
FL_Z80          equ 2                       ; for Z80
FL_SNA          equ 4                       ; for SNA
FL_SNAP         equ FL_Z80 | FL_SNA

COPY_SIZE       equ 2048
PATH_SIZE       equ 800                     ; a folder (to 260), nxc/, a name (to 260), /, a name (to 260)
DIR_SIZE        equ 288                     ; F_READDIR's entry: attributes, a long name to 260 and 0, 8 more
STACK_TOP       equ $c000
STACK_SIZE      equ 256

start:
        di
        ld      sp,STACK_TOP
        call    hardware
        call    cls
        ld      a,'*'                       ; first, before anything changes it: the folder INSTALL.NEX was
        ld      ix,SRC                      ; opened from, as C:/NAME/
        rst     8
        db      F_GETCWD
        jr      nc,.got_cwd
        xor     a
        ld      (SRC),a                     ; none: refused at "Files to install"
.got_cwd:

; ---- the checks: nothing is written until every one has passed

        ld      hl,t_intro
        call    wrap_print
        call    newline
        call    newline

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
        ld      hl,c_cfg
        call    set_pa
        call    stat_pa
        jr      c,.no_cfg
        ld      a,(STATBUF+2)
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
        call    good
        jr      .card_ok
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

.card_ok:
        ld      a,(SRC)
        or      a
        jr      nz,.cwd
        ld      hl,l_files
        call    step
        ld      hl,r_no
        ld      de,m_no_cwd
        jp      refuse
.cwd:
        ld      hl,SRC                      ; make sure it ends in /
        xor     a
        ld      bc,0
        cpir
        dec     hl
        dec     hl
        ld      a,(hl)
        inc     hl
        cp      '/'
        jr      z,.slashed
        ld      (hl),'/'
        inc     hl
        ld      (hl),0
.slashed:
        ld      hl,t_from
        call    wrap_print
        ld      hl,SRC
        call    wrap_print
        call    newline

        ld      hl,l_files
        call    step
        ld      hl,s_nexclash
        call    src_pa
        call    stat_pa
        jr      c,.no_files
        ld      hl,s_hand
        call    src_pa
        call    stat_pa
        jr      c,.no_files
        ld      hl,r_ok
        call    good
        jr      .files_ok
.no_files:
        ld      hl,r_missing
        ld      de,m_no_files
        jp      refuse

.files_ok:
        ld      hl,l_cfg
        call    step
        ld      hl,(cfg_size+2)             ; small enough for its buffer?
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
        ld      hl,c_cfg
        call    set_pa
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        jr      c,.unreadable
        ld      (handle),a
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
        jr      z,.read
.unreadable:
        ld      hl,r_no
        ld      de,m_cfg_read
        jp      refuse
.read:
        ld      hl,CFG
        ld      de,(cfg_size)
        add     hl,de
        ld      (cfg_end),hl
        call    plan_cfg
        jr      nc,.planned
        ld      hl,r_no
        ld      de,m_no_line
        jp      refuse
.planned:
        ld      hl,r_ok
        call    good

        ld      hl,c_dot                    ; c:/dot, c:/nxc and c:/tmp: each a folder, or missing
        ld      a,1
        call    folder_check
        ld      hl,c_nxc
        ld      a,2
        call    folder_check
        ld      hl,c_tmp
        ld      a,4
        call    folder_check

        ld      hl,l_room
        call    step
        ld      a,'$'
        rst     8
        db      F_GETFREE
        jr      c,.full
        ld      a,b
        or      c
        jr      nz,.room
        ld      hl,255                      ; 128K, in 512-byte blocks
        or      a
        sbc     hl,de
        jr      c,.room
.full:
        ld      hl,r_no
        ld      de,m_full
        jp      refuse
.room:
        ld      hl,r_ok
        call    good
        call    newline

; ---- the changes

        ld      hl,c_dot
        ld      a,1
        call    make_folder
        ld      hl,c_nxc
        ld      a,2
        call    make_folder
        ld      hl,c_tmp
        ld      a,4
        call    make_folder

        ld      hl,l_nexclash
        call    step
        ld      hl,s_nexclash
        call    src_pa
        ld      hl,c_nexclash
        call    set_pb
        call    install_file
        call    install_result

        ld      hl,l_hand
        call    step
        ld      hl,s_hand
        call    src_pa
        ld      hl,c_hand
        call    set_pb
        call    install_file
        call    install_result

        ld      hl,s_readme                 ; the nxc folder's README, if it has none
        call    src_pa
        call    stat_pa
        jr      c,.no_readme
        ld      hl,c_readme
        call    set_pb
        call    stat_pb
        jr      nc,.no_readme
        ld      hl,l_readme
        call    step
        call    copy_file
        jp      c,failed
        ld      hl,r_copied
        call    good
.no_readme:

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
        ld      hl,CFG
        ld      de,(cfg_end)
        call    write_span
        jp      c,failed_close
        call    close_handle
        jp      c,failed
        ld      hl,r_made
.backed:
        call    good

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
        call    good

        call    newline
        ld      hl,t_done
        call    wrap_print
        call    newline

; ---- the patches beside INSTALL.NEX

        ld      hl,SRC                      ; opened from the card's top folder: its nxc/ is c:/nxc
        ld      de,c_root
        call    same_text
        jp      z,finish
        call    count_patches
        ld      hl,(folders)
        ld      a,h
        or      l
        jp      z,finish
        call    newline
        ld      hl,t_offer1
        call    wrap_print
        ld      hl,(folders)
        call    print_dec
        ld      hl,t_offer2
        call    wrap_print
        call    ask_yn
        push    af
        call    newline
        call    newline
        pop     af
        jr      c,.copy
        ld      hl,t_not_copied
        call    wrap_print
        call    newline
        jr      finish
.copy:
        call    copy_patches
        jp      c,failed

finish:
        call    newline
        ld      hl,t_update
        call    wrap_print
        jp      restart

; ---- the end of each route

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

; A change failed with NextZXOS's error A, after the steps above it were done.
failed_close:
        push    af
        call    close_handle
        pop     af
failed:
        push    af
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

restart:
        call    newline
        call    newline
        ld      hl,t_restart
        call    wrap_print
        call    wait_key
        ld      bc,NR_SELECT                ; NextREG 2, bit 0: soft reset
        ld      a,$02
        out     (c),a
        ld      b,high NR_ACCESS
        ld      a,$01
        out     (c),a
.hang:
        jr      .hang

; ---- browser.cfg

; Finds where the NXC line goes. Sets cfg_plan: 0 if browser.cfg already has it as the only NXC line, 1 to add it
; before the first Z80,SNA line (cfg_snap), 2 to replace the first NXC line and drop any others; and cfg_out, the new
; file's length. Carry if there is neither an NXC line nor a Z80,SNA line.
plan_cfg:
        xor     a
        ld      (nxc_count),a
        ld      h,a
        ld      l,a
        ld      (cfg_snap),hl
        ld      (nxc_bytes),hl
        ld      hl,CFG
.line:
        call    next_line
        jr      c,.lines_done
        ld      (ln_next),hl
        bit     0,a                         ; FL_NXC
        jr      z,.not_nxc
        or      a                           ; its length
        sbc     hl,de
        push    hl
        ld      bc,(nxc_bytes)
        add     hl,bc
        ld      (nxc_bytes),hl
        pop     bc
        ld      a,(nxc_count)               ; counted to 2: one, or more than one
        cp      2
        jr      nc,.next
        inc     a
        ld      (nxc_count),a
        dec     a
        jr      nz,.next
        ld      (nxc_first),de              ; the first: is it the line, exactly?
        ld      (nxc_first_len),bc
        jr      .next
.not_nxc:
        and     FL_SNAP
        cp      FL_SNAP
        jr      nz,.next
        ld      hl,(cfg_snap)
        ld      a,h
        or      l
        jr      nz,.next
        ld      (cfg_snap),de
.next:
        ld      hl,(ln_next)
        jr      .line
.lines_done:
        ld      hl,(cfg_size)               ; the new length: with the line, without the NXC lines there were
        ld      de,NXC_LINE_LEN
        add     hl,de
        ld      de,(nxc_bytes)
        or      a
        sbc     hl,de
        ld      (cfg_out),hl
        ld      a,(nxc_count)
        or      a
        jr      z,.no_nxc
        ld      a,2
        ld      (cfg_plan),a
        call    .is_line
        jr      nz,.planned
        xor     a                           ; already right
        ld      (cfg_plan),a
.planned:
        or      a
        ret
.is_line:                                   ; Z if the only NXC line is exactly the line
        ld      a,(nxc_count)
        dec     a
        ret     nz                          ; more than one: they become one
        ld      hl,(nxc_first_len)
        ld      de,NXC_LINE_LEN
        or      a
        sbc     hl,de
        ret     nz
        ld      hl,(nxc_first)
        ld      de,nxc_line
        ld      b,NXC_LINE_LEN
.same:
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .same
        ret
.no_nxc:
        ld      hl,(cfg_snap)
        ld      a,h
        or      l
        scf
        ret     z
        ld      a,1
        ld      (cfg_plan),a
        or      a
        ret

; Writes the new browser.cfg to (handle), by cfg_plan, straight from the old one's bytes and nxc_line.
emit_cfg:
        xor     a
        ld      (nxc_count),a
        ld      hl,CFG
        ld      (run_start),hl
.line:
        call    next_line
        jr      c,.end
        ld      (ln_next),hl
        ld      c,a
        ld      a,(cfg_plan)
        cp      2
        jr      nz,.adding
        bit     0,c                         ; replacing: an NXC line ends the run before it
        jr      z,.next
        call    flush_run                   ; DE: up to this line
        ret     c
        ld      hl,(ln_next)
        ld      (run_start),hl
        ld      a,(nxc_count)
        or      a
        jr      nz,.next
        inc     a
        ld      (nxc_count),a
        call    write_line
        ret     c
        jr      .next
.adding:
        ld      hl,(cfg_snap)               ; adding: the line goes before this one
        or      a
        sbc     hl,de
        jr      nz,.next
        call    flush_run
        ret     c
        ld      hl,(cfg_snap)
        ld      (run_start),hl
        call    write_line
        ret     c
.next:
        ld      hl,(ln_next)
        jr      .line
.end:
        ld      de,(cfg_end)
flush_run:                                  ; writes from run_start to DE
        ld      hl,(run_start)
        jp      write_span

write_line:
        ld      hl,nxc_line
        ld      de,nxc_line + NXC_LINE_LEN
        jp      write_span

; Replaces browser.cfg with the new one: written whole as browser.cfg.nxc-new and checked, then browser.cfg renamed to
; browser.cfg.nxc-old and the new one to browser.cfg, given the old one's attributes, and the old one deleted. Carry
; and A, NextZXOS's error, if it fails; browser.cfg is then as it was.
write_cfg:
        ld      hl,c_new                    ; anything left from a run cut short
        call    set_pa
        call    remove_pa
        ld      hl,c_old
        call    set_pa
        call    remove_pa
        ld      hl,c_new
        call    set_pa
        call    pa_at
        ld      b,MODE_NEW
        call    fopen
        ret     c
        ld      (handle),a
        call    emit_cfg
        jr      c,.cut
        call    close_handle
        jr      c,.drop
        call    stat_pa                     ; all of it there?
        jr      c,.drop
        ld      hl,(STATBUF+9)
        ld      a,h
        or      l
        jr      nz,.wrong
        ld      hl,(STATBUF+7)
        ld      de,(cfg_out)
        or      a
        sbc     hl,de
        jr      nz,.wrong
        ld      hl,c_cfg                    ; browser.cfg to browser.cfg.nxc-old
        call    set_pa
        ld      hl,c_old
        call    set_pb
        call    rename
        jr      c,.drop_new
        ld      hl,c_new                    ; browser.cfg.nxc-new to browser.cfg
        call    set_pa
        ld      hl,c_cfg
        call    set_pb
        call    rename
        jr      c,.undo
        ld      hl,c_cfg
        call    set_pa
        ld      hl,PA
        ld      a,(cfg_attr)
        call    put_attributes
        ret     c
        ld      hl,c_old
        call    set_pa
        call    remove_pa
        or      a
        ret
.undo:                                      ; put the old one back
        push    af
        ld      hl,c_old
        call    set_pa
        ld      hl,c_cfg
        call    set_pb
        call    rename
        pop     af
        jr      .drop_new_af
.wrong:
        ld      a,ERR_FULL
        jr      .drop_new_af
.cut:
        push    af
        call    close_handle
        pop     af
.drop:
.drop_new_af:
        push    af
        ld      hl,c_new
        call    set_pa
        call    remove_pa
        pop     af
        scf
        ret
.drop_new:
        jr      .drop_new_af

; One line of browser.cfg as Python's bytes.splitlines(keepends=True) splits it: ended by LF, CR LF, a CR alone, or
; the end of the file. HL: its start. Carry if none is left; otherwise DE is its start, HL the next line's, and A its
; flags (FL_NXC, FL_Z80, FL_SNA), from the comma-separated names before its first ':', each with spaces, tabs, VT and
; FF stripped from both ends and a-z in capitals, as setup_card.py's extensions() reads them. A line without ':' has none.
next_line:
        ld      (ln_start),hl
        ex      de,hl
        ld      hl,(cfg_end)
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ex      de,hl
        ld      a,b
        or      c
        scf
        ret     z
        xor     a
        ld      (ln_flags),a
        ld      (tok_flags),a
        inc     a
        ld      (in_head),a
        call    tok_reset
.char:
        ld      a,(hl)
        inc     hl
        dec     bc
        cp      10
        jr      z,.done
        cp      13
        jr      z,.cr
        ld      e,a
        ld      a,(in_head)
        or      a
        jr      z,.more
        ld      a,e
        cp      ':'
        jr      z,.colon
        cp      ','
        jr      z,.comma
        call    tok_char
        jr      .more
.colon:
        call    tok_end
        xor     a
        ld      (in_head),a
        ld      a,(tok_flags)
        ld      (ln_flags),a
        jr      .more
.comma:
        call    tok_end
.more:
        ld      a,b
        or      c
        jr      nz,.char
        jr      .done
.cr:
        ld      a,b
        or      c
        jr      z,.done
        ld      a,(hl)
        cp      10
        jr      nz,.done
        inc     hl
.done:
        ld      de,(ln_start)
        ld      a,(ln_flags)
        or      a
        ret

tok_reset:
        xor     a
        ld      (tok_len),a
        ld      (tok_ws),a
        ld      (tok_bad),a
        ret

; One character of a name, in A (not a comma, colon or line end).
tok_char:
        cp      ' '
        jr      z,.space
        cp      9
        jr      z,.space
        cp      11
        jr      z,.space
        cp      12
        jr      z,.space
        ld      e,a
        ld      a,(tok_len)
        or      a
        jr      z,.keep
        ld      a,(tok_ws)                  ; a space inside the name: it can be none of ours
        or      a
        jr      z,.keep
        ld      a,1
        ld      (tok_bad),a
.keep:
        ld      a,(tok_len)
        cp      3
        jr      c,.store
        ld      a,1                         ; longer than three: none of ours
        ld      (tok_bad),a
        ret
.store:
        push    hl
        ld      hl,tok
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,e
        cp      'a'
        jr      c,.upper
        cp      'z' + 1
        jr      nc,.upper
        sub     32
.upper:
        ld      (hl),a
        pop     hl
        ld      a,(tok_len)
        inc     a
        ld      (tok_len),a
        xor     a
        ld      (tok_ws),a
        ret
.space:
        ld      a,(tok_len)
        or      a
        ret     z                           ; leading: stripped
        ld      a,1
        ld      (tok_ws),a
        ret

; The end of a name: adds its flag to tok_flags if it is NXC, Z80 or SNA.
tok_end:
        ld      a,(tok_bad)
        or      a
        jr      nz,tok_reset
        ld      a,(tok_len)
        cp      3
        jr      nz,tok_reset
        push    hl
        ld      hl,k_nxc
        ld      e,FL_NXC
        call    tok_is
        jr      z,.set
        ld      hl,k_z80
        ld      e,FL_Z80
        call    tok_is
        jr      z,.set
        ld      hl,k_sna
        ld      e,FL_SNA
        call    tok_is
        jr      nz,.none
.set:
        ld      a,(tok_flags)
        or      e
        ld      (tok_flags),a
.none:
        pop     hl
        jp      tok_reset

tok_is:                                     ; Z if tok is the three letters at HL
        ld      a,(tok)
        cp      (hl)
        ret     nz
        inc     hl
        ld      a,(tok+1)
        cp      (hl)
        ret     nz
        inc     hl
        ld      a,(tok+2)
        cp      (hl)
        ret

; ---- folders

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

; ---- files

install_result:                             ; install_file's result as a step's
        jp      c,failed
        ld      hl,r_same
        or      a
        jr      z,.said
        ld      hl,r_copied
.said:
        jp      good

; Copies PA to PB unless PB already has the same bytes. A: 0 if it was the same, 1 if copied. Carry and A, the error,
; if it fails. Each file is opened once and its length taken from its handle: each name NextZXOS is given costs a
; search of its folder, which among c:/nxc's long names is most of the time a copy takes.
install_file:
        call    open_source                 ; PA, as handle2, its length in STATBUF
        ret     c
        call    pb_at
        ld      b,MODE_READ
        call    fopen
        jp      c,copy_open                 ; PB is not there
        ld      (handle),a
        ld      ix,STAT2
        rst     8
        db      F_FSTAT
        jr      c,.differ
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
        ld      a,(handle2)
        ld      ix,COPYBUF
        ld      bc,COPY_SIZE / 2
        rst     8
        db      F_READ
        jr      c,.differ
        push    bc
        ld      a,(handle)
        ld      ix,COPYBUF + COPY_SIZE / 2
        ld      bc,COPY_SIZE / 2
        rst     8
        db      F_READ
        pop     de
        jr      c,.differ
        ld      a,b                         ; the same count from both
        cp      d
        jr      nz,.differ
        ld      a,c
        cp      e
        jr      nz,.differ
        or      b
        jr      z,.same
        ld      hl,COPYBUF
        ld      de,COPYBUF + COPY_SIZE / 2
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
.differ:
        call    close_handle
        ld      a,(handle2)                 ; the source from its start again
        ld      bc,0
        ld      de,0
        ld      ix,0                        ; IXL: from the start
        rst     8
        db      F_SEEK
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

; Copies the open source to PB. A PB already there (dst_had) is written over in place and cut to the new length, so
; that its entry, and with it its attributes, stay: only a read-only attribute is in the way, and that is cleared and
; then put back, one bit to a call, as NextZXOS's F_CHMOD does not apply several at once as asked. A: 1. Carry and A,
; the error, if it fails.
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
.chunk:
        ld      a,(handle2)
        ld      ix,COPYBUF
        ld      bc,COPY_SIZE
        rst     8
        db      F_READ
        jr      c,.close_both
        ld      a,b
        or      c
        jr      z,.end
        ld      hl,COPYBUF
        ld      d,h
        ld      e,l
        add     hl,bc
        ex      de,hl
        call    write_span
        jr      c,.close_both
        jr      .chunk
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

; Opens PA for reading as handle2, its length in STATBUF; dst_had cleared.
open_source:
        xor     a
        ld      (dst_had),a
        call    pa_at
        ld      b,MODE_READ
        call    fopen
        ret     c
        ld      (handle2),a
        ld      ix,STATBUF
        rst     8
        db      F_FSTAT
        ret     nc
        jr      close_source_error

close_source:
        ld      a,(handle2)
        rst     8
        db      F_CLOSE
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

; F_CHMOD on the file named at HL: B the values, C the one bit to change.
chmod:
        push    bc
        call    at
        pop     bc
        ld      a,'*'
        rst     8
        db      F_CHMOD
        ret

; Deletes the file named in PA if it is there, read-only or not.
remove_pa:
        call    stat_pa
        ret     c
        ld      hl,PA
        ld      bc,A_WRITE * 256 + A_WRITE
        call    chmod
        call    pa_at
        ld      a,'*'
        rst     8
        db      F_UNLINK
        ret

; HL: a name in full, from its drive. Makes that drive the default and the name's folder the current one, and leaves
; IX on the name's last part: NextZXOS refuses a name over 193 characters (error 7, seen on v2.09), and a patch's
; folder and file names together can be longer. If that cannot be done, IX is the whole name, which then fails as it
; would have.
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
        ld      a,c
        rst     8
        db      M_GETSETDRV
        ld      ix,(at_name)
        ret     c
        ld      hl,(at_name)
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
        ld      a,'*'
        rst     8
        db      F_CHDIR
        push    af
        ld      hl,(at_end)
        ld      a,(at_byte)
        ld      (hl),a
        pop     af
        ld      ix,(at_name)
        ret     c
        ld      ix,(at_leaf)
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
        ld      de,STATBUF
        ld      a,'*'
        rst     8
        db      F_STAT
        ret

stat_pb:
        call    pb_at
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
        ld      a,(hl)
        ld      (de),a
        inc     hl
        or      a
        ret     z
        inc     de
        jr      copy_text

; Z if the texts at HL and DE are the same, without regard to case.
same_text:
        ld      a,(de)
        call    upper
        ld      c,a
        ld      a,(hl)
        call    upper
        cp      c
        ret     nz
        or      a
        ret     z
        inc     hl
        inc     de
        jr      same_text

upper:
        cp      'a'
        ret     c
        cp      'z' + 1
        ret     nc
        sub     32
        ret

; ---- the patches

; folders: how many folders the release's nxc/ holds.
count_patches:
        ld      hl,0
        ld      (folders),hl
        ld      hl,s_nxc
        call    src_pa
        call    pa_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        ret     c
        ld      (dir1),a
.entry:
        ld      a,(dir1)
        ld      ix,DIR1
        rst     8
        db      F_READDIR
        jr      c,.done
        or      a
        jr      z,.done
        ld      hl,DIR1
        call    is_folder
        jr      nz,.entry
        ld      hl,(folders)
        inc     hl
        ld      (folders),hl
        jr      .entry
.done:
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
        ret

; NZ unless the entry at HL is a folder other than . and ..
is_folder:
        ld      a,(hl)
        and     FAT_DIR
        xor     FAT_DIR
        ret     nz
        inc     hl
        ld      a,(hl)
        cp      '.'
        jr      nz,.yes
        inc     hl
        ld      a,(hl)
        or      a
        jr      z,.dots
        cp      '.'
        jr      nz,.yes
        inc     hl
        ld      a,(hl)
        or      a
        jr      z,.dots
.yes:
        xor     a
        ret
.dots:
        or      1
        ret

; Copies each folder of the release's nxc/ to c:/nxc, file by file, skipping each file already there and the same.
; Carry and A if it fails.
copy_patches:
        ld      hl,0
        ld      (n_copied),hl
        ld      (n_updated),hl
        ld      (n_same),hl
        ld      hl,s_nxc
        call    src_pa
        call    pa_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        ret     c
        ld      (dir1),a
.folder:
        ld      a,(dir1)
        ld      ix,DIR1
        rst     8
        db      F_READDIR
        jp      c,.fail1
        or      a
        jp      z,.done
        ld      hl,DIR1
        call    is_folder
        jr      nz,.folder
        ld      hl,DIR1+1
        call    step
        ld      hl,c_nxc_slash              ; c:/nxc/NAME
        call    set_pb
        ld      hl,DIR1+1
        call    copy_text
        call    pb_at
        ld      a,'*'
        rst     8
        db      F_MKDIR
        ld      c,1                         ; 1: a new folder
        jr      nc,.made
        cp      ERR_EXISTS
        jp      nz,.fail1
        ld      c,0
.made:
        ld      a,c
        ld      (new_folder),a
        xor     a
        ld      (files_copied),a
        call    folder_pa                   ; SRC nxc/NAME
        call    pa_at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        jp      c,.fail1
        ld      (dir2),a
.file:
        ld      a,(dir2)
        ld      ix,DIR2
        rst     8
        db      F_READDIR
        jp      c,.fail2
        or      a
        jr      z,.files_done
        ld      a,(DIR2)
        and     FAT_DIR
        jr      nz,.file
        call    folder_pa                   ; SRC nxc/NAME/FILE
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIR2+1
        call    copy_text
        ld      hl,c_nxc_slash              ; c:/nxc/NAME/FILE
        call    set_pb
        ld      hl,DIR1+1
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
        ld      hl,DIR2+1
        call    copy_text
        ld      a,(new_folder)
        or      a
        jr      z,.compare
        call    copy_file                   ; in a folder just made: nothing to compare with
        jp      c,.fail2
        jr      .copied
.compare:
        call    install_file
        jr      c,.fail2
        or      a
        jr      z,.file
.copied:
        ld      (files_copied),a
        jr      .file
.files_done:
        ld      a,(dir2)
        rst     8
        db      F_CLOSE
        ld      a,(files_copied)
        or      a
        ld      hl,n_same
        ld      de,r_same
        jr      z,.count
        ld      a,(new_folder)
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
        jp      .folder
.done:
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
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
        or      a
        ret
.fail2:
        push    af
        ld      a,(dir2)
        rst     8
        db      F_CLOSE
        pop     af
.fail1:
        push    af
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
        pop     af
        scf
        ret

folder_pa:                                  ; PA = SRC nxc/NAME, DE on its 0
        ld      hl,s_nxc_slash
        call    src_pa
        ld      hl,DIR1+1
        jp      copy_text

; ---- the screen

hardware:
        ld      bc,NR_SELECT
        ld      hl,regs
.reg:
        ld      a,(hl)
        inc     hl
        cp      $ff
        jr      z,.border
        out     (c),a
        inc     b
        ld      a,(hl)
        inc     hl
        out     (c),a
        dec     b
        jr      .reg
.border:
        ld      a,7
        out     ($fe),a
        ret
regs:
        db      $07,3                       ; 28 MHz
        db      $15,0                       ; sprites off, the usual layer order
        db      $68,0                       ; the ULA on, as it starts
        db      $69,0                       ; Layer 2 off, the ULA's own screen, no Timex mode
        db      $6b,0                       ; no tilemap
        db      $ff

cls:
        ld      hl,$4000
        ld      de,$4001
        ld      bc,$17ff
        ld      (hl),0
        ldir
        ld      hl,$5800
        ld      de,$5801
        ld      bc,$2ff
        ld      (hl),ATTR_TEXT
        ldir
        ld      hl,$5800
        ld      de,$5801
        ld      bc,31
        ld      (hl),ATTR_TITLE
        ldir
        xor     a
        ld      (cur_row),a
        ld      (cur_col),a
        ld      a,ATTR_TITLE
        ld      (cur_attr),a
        ld      hl,t_title
        call    print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        call    newline
        jp      newline                     ; to row TOP

; Prints the character in A at the cursor, 10 for a new line. A line is wrapped when the next character comes.
putc:
        cp      10
        jr      z,newline
        push    hl
        push    de
        push    bc
        cp      32
        jr      c,.odd
        cp      128
        jr      c,.ok
.odd:
        ld      a,'?'
.ok:
        push    af
        ld      a,(cur_col)
        cp      32
        call    nc,newline
        pop     af
        sub     32
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,FONT
        add     hl,de
        ld      a,(cur_row)
        call    row_addr
        ld      a,(cur_col)
        or      e
        ld      e,a
        ld      b,8
.pixels:
        ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     d
        djnz    .pixels
        ld      a,(cur_row)
        call    attr_addr
        ld      a,(cur_col)
        add     a,l
        ld      l,a
        ld      a,(cur_attr)
        ld      (hl),a
        ld      hl,cur_col
        inc     (hl)
        pop     bc
        pop     de
        pop     hl
        ret

newline:
        push    af
        xor     a
        ld      (cur_col),a
        ld      a,(cur_row)
        inc     a
        cp      ROWS
        jr      c,.row
        call    scroll
        ld      a,ROWS - 1
.row:
        ld      (cur_row),a
        pop     af
        ret

row_addr:                                   ; DE = the screen address of row A's first pixel line
        ld      d,a
        and     $18
        or      $40
        ld      e,a
        ld      a,d
        and     7
        rrca
        rrca
        rrca
        ld      d,e
        ld      e,a
        ret

attr_addr:                                  ; HL = row A's first attribute
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,$5800
        add     hl,de
        ret

; Moves the text rows up one, the title staying.
scroll:
        push    hl
        push    de
        push    bc
        ld      b,TOP
.row:
        push    bc
        ld      a,b
        inc     a
        call    row_addr
        push    de
        ld      a,b
        call    row_addr
        pop     hl
        ld      c,8
.line:
        push    hl
        push    de
        push    bc
        ld      bc,32
        ldir
        pop     bc
        pop     de
        pop     hl
        inc     h
        inc     d
        dec     c
        jr      nz,.line
        pop     bc
        push    bc
        ld      a,b
        call    attr_addr
        ld      d,h
        ld      e,l
        ld      bc,32
        add     hl,bc
        ldir
        pop     bc
        inc     b
        ld      a,b
        cp      ROWS - 1
        jr      c,.row
        ld      a,ROWS - 1                  ; clear the last
        call    row_addr
        ld      c,8
.clear:
        ld      h,d
        ld      l,e
        push    de
        inc     de
        ld      (hl),0
        ld      b,0
        push    bc
        ld      bc,31
        ldir
        pop     bc
        pop     de
        inc     d
        dec     c
        jr      nz,.clear
        ld      a,ROWS - 1
        call    attr_addr
        ld      d,h
        ld      e,l
        inc     de
        ld      (hl),ATTR_TEXT
        ld      bc,31
        ldir
        pop     bc
        pop     de
        pop     hl
        ret

print:                                      ; the text at HL, as it is
        ld      a,(hl)
        or      a
        ret     z
        call    putc
        inc     hl
        jr      print

; The text at HL, a word at a time: a word that would not fit on the line starts the next. 10 is a new line.
wrap_print:
        ld      a,(hl)
        or      a
        ret     z
        cp      10
        jr      nz,.not_nl
        call    newline
        inc     hl
        jr      wrap_print
.not_nl:
        cp      ' '
        jr      nz,.word
        ld      a,(cur_col)                 ; a space, but none at the start of a line
        or      a
        jr      z,.skip
        cp      32
        jr      nc,.skip
        ld      a,' '
        call    putc
.skip:
        inc     hl
        jr      wrap_print
.word:
        push    hl
        ld      c,0
.measure:
        ld      a,(hl)
        or      a
        jr      z,.measured
        cp      ' '
        jr      z,.measured
        cp      10
        jr      z,.measured
        inc     hl
        inc     c
        jr      nz,.measure
        dec     c
.measured:
        pop     hl
        ld      a,(cur_col)
        or      a
        jr      z,.chars
        add     a,c
        jr      c,.wrap
        cp      33
        jr      c,.chars
.wrap:
        call    newline
.chars:
        ld      a,(hl)
        or      a
        jr      z,wrap_print
        cp      ' '
        jr      z,wrap_print
        cp      10
        jr      z,wrap_print
        call    putc
        inc     hl
        jr      .chars

; A step's line: up to LABEL_W characters of the text at HL, then dots to RESULT_AT, where its result goes.
step:
        call    fresh_line
        ld      b,LABEL_W
.char:
        ld      a,(hl)
        or      a
        jr      z,step_pad
        call    putc
        inc     hl
        djnz    .char
step_pad:
        ld      a,(cur_col)
        cp      RESULT_AT - 1
        jr      nc,.end
        ld      a,' '
        call    putc
.dot:
        ld      a,(cur_col)
        cp      RESULT_AT - 1
        jr      nc,.end
        ld      a,'.'
        call    putc
        jr      .dot
.end:
        ld      a,' '
        jp      putc
fresh_line:                                 ; a new line, unless at the start of one
        ld      a,(cur_col)
        or      a
        ret     z
        jp      newline

good:                                       ; a step's result, HL
        ld      a,ATTR_GOOD
        jr      result
bad:
        ld      a,ATTR_BAD
result:
        ld      (cur_attr),a
        call    print
        ld      a,ATTR_TEXT
        ld      (cur_attr),a
        jp      newline

print_dec:                                  ; HL, in decimal
        ld      e,0
        ld      bc,-10000
        call    .digit
        ld      bc,-1000
        call    .digit
        ld      bc,-100
        call    .digit
        ld      bc,-10
        call    .digit
        ld      e,1
        ld      bc,-1
.digit:
        ld      a,'0' - 1
.sub:
        inc     a
        add     hl,bc
        jr      c,.sub
        sbc     hl,bc
        cp      '0'
        jr      nz,.print
        bit     0,e
        ret     z
.print:
        ld      e,1
        jp      putc

; Says what NextZXOS's error A means.
print_error:
        ld      hl,errors
.find:
        ld      c,(hl)
        inc     hl
        inc     c
        jr      z,.number
        dec     c
        cp      c
        jp      z,wrap_print
.skip:
        ld      c,a
        xor     a
.end:
        cp      (hl)
        inc     hl
        jr      nz,.end
        ld      a,c
        jr      .find
.number:
        push    af
        ld      hl,t_error
        call    wrap_print
        pop     af
        ld      l,a
        ld      h,0
        call    print_dec
        ld      a,'.'
        jp      putc

; ---- the keyboard

any_key:                                    ; NZ while a key is down
        xor     a
        in      a,($fe)
        cpl
        and     $1f
        ret

wait_key:
.up:
        call    any_key
        jr      nz,.up
.down:
        call    any_key
        jr      z,.down
        ret

ask_yn:                                     ; carry for Y, none for N
.up:
        call    any_key
        jr      nz,.up
.down:
        ld      a,$df
        in      a,($fe)
        bit     4,a
        jr      z,.yes
        ld      a,$7f
        in      a,($fe)
        bit     3,a
        jr      nz,.down
        or      a
        ret
.yes:
        scf
        ret

; ---- what it says

t_title:        db      " NXC card setup for .nxc patches",0
t_intro:        db      "This sets up the card so that the Browser opens .nxc patches. It checks first, and"
                db      " changes nothing unless every check passes.",0
t_from:         db      "Opened from ",0
t_stopped:      db      "Stopped. Nothing was changed.",0
t_failed:       db      "That step failed: ",0
t_failed2:      db      " The steps above it are done, and browser.cfg is never left half written. Check that the"
                db      " card is not full or locked, then open INSTALL.NEX again.",0
t_error:        db      "NextZXOS error ",0
t_done:         db      "Done. Choose a .nxc in the Browser to play it.",0
t_update:       db      "A NextZXOS update can replace browser.cfg. If .nxc files stop opening after one, open"
                db      " INSTALL.NEX again: it puts the line back.",0
t_restart:      db      "Press any key to restart the Next.",0
t_offer1:       db      "Patch folders here: ",0
t_offer2:       db      ". Copy them to c:/nxc? Each file already there and the same is skipped, and your game files"
                db      " are left alone. Press Y or N.",0
t_not_copied:   db      "The patches were not copied.",0
t_patches:      db      "Patch folders: ",0
t_copied:       db      " copied, ",0
t_updated:      db      " updated, ",0
t_same:         db      " up to date.",0
t_games:        db      "Put your own copy of each game beside its .nxc, as its .nfo says.",0

l_card:         db      "NextZXOS card",0
l_files:        db      "Files to install",0
l_cfg:          db      "browser.cfg",0
l_room:         db      "Room on the card",0
l_folder:       db      "Folder ",0
l_nexclash:     db      "dot/NEXCLASH",0
l_hand:         db      "nextzxos/NXCHAND.BAS",0
l_readme:       db      "nxc/README.txt",0
l_backup:       db      "browser.cfg backup",0
l_line:         db      "NXC line",0

r_ok:           db      "OK",0
r_no:           db      "no",0
r_missing:      db      "missing",0
r_there:        db      "there",0
r_made:         db      "made",0
r_kept:         db      "kept",0
r_same:         db      "up to date",0
r_copied:       db      "copied",0
r_updated:      db      "updated",0
r_already:      db      "already in",0
r_added:        db      "added",0
r_replaced:     db      "replaced",0
r_failed:       db      "FAILED",0

m_not_os:       db      "This needs NextZXOS. Start the Next in NextZXOS mode, then open INSTALL.NEX from the Browser.",0
m_no_cfg:       db      "c:/nextzxos/browser.cfg is missing, so this is not a standard NextZXOS card. Use a card"
                db      " made from the NextZXOS distribution.",0
m_no_cfg_old:   db      "c:/nextzxos/browser.cfg is missing, but a copy kept while it was being replaced is there:"
                db      " c:/nextzxos/browser.cfg.nxc-old. Rename it browser.cfg (R in the Browser), then open"
                db      " INSTALL.NEX again.",0
m_no_rom:       db      "c:/machines/next/enNextZX.rom is missing, so this is not a standard NextZXOS card. Use a"
                db      " card made from the NextZXOS distribution.",0
m_no_cwd:       db      "NextZXOS could not say which folder INSTALL.NEX is in. Open it from the Browser, inside"
                db      " the folder it came in.",0
m_no_files:     db      "dot/NEXCLASH or nextzxos/NXCHAND.BAS is not beside INSTALL.NEX. Copy the whole release"
                db      " folder to the card, then open INSTALL.NEX inside it.",0
m_cfg_big:      db      "browser.cfg is too big for this to edit. Set the card up on a computer with"
                db      " tools/setup_card.py, or by hand (README.md, One-time card setup).",0
m_cfg_read:     db      "browser.cfg could not be read. Check the card on a computer.",0
m_no_line:      db      "browser.cfg has no Z80,SNA line to put the NXC line before. Add it by hand: see"
                db      " README.md, One-time card setup.",0
m_in_way1:      db      "A file is in the way of the folder ",0
m_in_way2:      db      ". Rename or delete that file, then open INSTALL.NEX again.",0
m_full:         db      "The card is nearly full. Make some room on it, then open INSTALL.NEX again.",0

errors:         db      5,"no such file or folder.",0
                db      6,"the card could not be read or written.",0
                db      8,"access denied.",0
                db      ERR_FULL,"the card is full.",0
                db      24,"a file is read-only.",0
                db      $ff

k_nxc:          db      "NXC"
k_z80:          db      "Z80"
k_sna:          db      "SNA"

; The browser.cfg line, as tools/setup_card.py's NXC_LINE, and CRLF: each 0x7F is replaced by the Browser with
; c:/nextzxos/.
nxc_line:       db      "NXC:clear 65367:load ",'"',$7f,"snapload.bas",'"',":f$=",'"',"c:/tmp/nexclash.z80",'"'
                db      ":adj=0:merge ",'"',$7f,"nxchand.bas",'"',":.nexclash ",'"',"|",'"',":cd ",'"',"c:/tmp",'"'
                db      ":goto 0",13,10
NXC_LINE_LEN    equ     $ - nxc_line
        ASSERT  NXC_LINE_LEN < 256

c_cfg:          db      "c:/nextzxos/browser.cfg",0
c_rom:          db      "c:/machines/next/enNextZX.rom",0
c_bak:          db      "c:/nextzxos/browser.cfg.bak-pre-nxc",0
c_new:          db      "c:/nextzxos/browser.cfg.nxc-new",0
c_old:          db      "c:/nextzxos/browser.cfg.nxc-old",0
c_dot:          db      "c:/dot",0
c_nxc:          db      "c:/nxc",0
c_tmp:          db      "c:/tmp",0
c_nexclash:     db      "c:/dot/NEXCLASH",0
c_hand:         db      "c:/nextzxos/NXCHAND.BAS",0
c_readme:       db      "c:/nxc/README.txt",0
c_nxc_slash:    db      "c:/nxc/",0
c_root:         db      "C:/",0
s_nexclash:     db      "dot/NEXCLASH",0
s_hand:         db      "nextzxos/NXCHAND.BAS",0
s_readme:       db      "nxc/README.txt",0
s_nxc:          db      "nxc",0
s_nxc_slash:    db      "nxc/",0

; ---- variables

cur_row:        db      0
cur_col:        db      0
cur_attr:       db      ATTR_TEXT
handle:         db      0
handle2:        db      0
dir1:           db      0
dir2:           db      0
missing:        db      0
cfg_attr:       db      0
cfg_size:       dd      0
cfg_end:        dw      0
cfg_plan:       db      0
cfg_snap:       dw      0
cfg_out:        dw      0
nxc_count:      db      0
nxc_bytes:      dw      0
nxc_first:      dw      0
nxc_first_len:  dw      0
run_start:      dw      0
ln_start:       dw      0
ln_next:        dw      0
ln_flags:       db      0
in_head:        db      0
tok_flags:      db      0
tok_len:        db      0
tok_ws:         db      0
tok_bad:        db      0
tok:            ds      3
dst_had:        db      0
dst_attr:       db      0
folders:        dw      0
new_folder:     db      0
files_copied:   db      0
n_copied:       dw      0
n_updated:      dw      0
n_same:         dw      0
at_name:        dw      0
at_leaf:        dw      0
at_end:         dw      0
at_byte:        db      0
attr_name:      dw      0
attr_want:      db      0

code_end:

; ---- buffers, which the .nex does not need to hold

SRC             equ     code_end            ; the folder INSTALL.NEX was opened from
PA              equ     SRC + 272
PB              equ     PA + PATH_SIZE
DIR1            equ     PB + PATH_SIZE
DIR2            equ     DIR1 + DIR_SIZE
STATBUF         equ     DIR2 + DIR_SIZE
STAT2           equ     STATBUF + 16
COPYBUF         equ     STAT2 + 16
CFG             equ     COPYBUF + COPY_SIZE
CFG_MAX         equ     STACK_TOP - STACK_SIZE - CFG

        ASSERT  CFG_MAX >= 4096

        SAVENEX OPEN "INSTALL.NEX", start, STACK_TOP
        SAVENEX CORE 3, 0, 0
        SAVENEX CFG 7, 0, 0, 0
        SAVENEX AUTO
        SAVENEX CLOSE
