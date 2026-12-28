; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; .NXC, the NXC Games launcher: a NextZXOS dot command (c:/dot/NXC) that lists the games the card has .nxc patches
; for, shows each one's loading picture, and hands the one chosen to the loader (.nxcload) through the main menu's
; "NXC Games" item:
;
;   .nxc            the launcher; %G is 1 when a game was chosen, with c:/tmp/nxcgame.bas written for the item to
;                   MERGE (d$ the game's folder, p$ its patch's name in quotes), and 0 for BREAK or SPACE
;   .nxc info       the credits page, in the same look; any key returns, %G 0
;   .nxc check      the update's check (spec/UPDATE-PROTOCOL.md): whether a newer release is signed; %G 0
;   .nxc update     the update itself, as U in the list does it; %G 0
;
; The list comes from c:/nxc/_games/GAMES.TXT (tools/make_release.py), the NEW and UPDATED marks from
; c:/nxc/NEWS.TXT, the date in the footer from c:/dot/NXCLOAD. A game is ready when its files are in its folder, by
; name and length alone, as the loader finds them. tools/nxc_launcher.py holds every rule as a reference, and
; tests/test_nxc_launcher.py runs this file on a Z80 emulator against it.
;
; Memory. NextZXOS loads the first 8K of this file, the stub, at 0x2000. The stub keeps BASIC as it was: it asks
; NextZXOS (IDE_BANK) for four 8K pages, copies banks 2 and 0 (pages 4, 5, 0, 1, 0x8000-0xFFFF) into them, and reads
; a part of this file, a 32K image, into those pages, where it runs (an esxDOS call made with code at 0xC000 comes back
; with bank 0 there: seen in JNext, so the code lives in banks 2 and 0 themselves). The launcher is part 1. It runs
; with interrupts in the Next's IM2 mode and vectors of its own in bank 2, its stack in bank 2, Layer 2 in ten pages
; of its own, and more pages for the list and the picture, all from IDE_BANK and all given back. At its end the stub
; puts back every NextREG it changed (speed, layers, Layer 2's bank, mode, clip and palette, the MMU, interrupts),
; IM 1 and I, banks 2 and 0 from the copies, the current drive and folder, and frees its pages.
;
; Parts. Part 1, the launcher, is a 32K image for 0x8000-0xFFFF at PART1_AT, read in by the stub. Part 2, the
; network (net.asm: the Wi-Fi chip over the UART, HTTP, `.nxc check`), is 8K at PART2_AT, which the launcher reads
; into a page of its own and runs at 0x6000. Each ends in its tag. Parts to come (the downloader, the signature
; verifier) go after it, from PART3_AT, in 8K pages run the same way, so that nothing here moves.
;
; The loader's own rules (spec/NXC-FORMAT.md, "The keys and streams", "The keyed check") come from the loader
; (firmware/nexclash.asm), whose key-during-the-menu code (pre_*) the picture copies; its ZX0 decoder is derived
; from dzx0_standard by Einar Saukas and Urusergi (BSD-3-Clause, https://github.com/einar-saukas/ZX0). The screen's
; routines and the pages and names code are copied from INSTALL.NEX (inst_ui.asm, inst_fs.asm), and its art
; (install_art.asm) is included as it is.
;
; Build: sjasmplus --nologo --raw=sdcard/dot/NXC firmware/nxc.asm

M_DOSVERSION    equ $88
M_GETSETDRV     equ $89
M_GETHANDLE     equ $8d
M_P3DOS         equ $94
F_OPEN          equ $9a
F_CLOSE         equ $9b
F_READ          equ $9d
F_WRITE         equ $9e
F_SEEK          equ $9f
F_FSTAT         equ $a1
F_OPENDIR       equ $a3
F_READDIR       equ $a4
F_GETCWD        equ $a8
F_CHDIR         equ $a9

IDE_BANK        equ $01bd
IDE_INTEGER_VAR equ $01c9
BANK_TOTAL      equ $0000                   ; ZX memory: how many 8K pages
BANK_ALLOC      equ $0001                   ; allocate
BANK_RESERVE    equ $0002                   ; reserve E
BANK_FREE       equ $0003                   ; give E back
MODE_READ       equ $01
MODE_CREATE     equ $0e                     ; write, create or truncate
DIR_LFN         equ $10                     ; F_OPENDIR: long names

NR_SELECT       equ $243b
NR_ACCESS       equ $253b
NR_SPEED        equ $07
NR_MMU3         equ $53
HANDOFF_VAR     equ 'G' - 'A'               ; %G

JOB_LAUNCH      equ 0
JOB_INFO        equ 1
JOB_NOT_YET     equ 2
JOB_USAGE       equ 3
JOB_CHECK       equ 4
JOB_UPDATE      equ 5
JOB_BACK        equ 6                       ; `.nxc back`: the list again on the game last chosen (NXCHAND.BAS, after
                                            ; the loader's menu was left: NR $7F)
RESULT_BACK     equ 0
RESULT_PLAY     equ 1

; the launcher's sizes, here as the stub's 8K holds some of its buffers
L2_PAGES        equ 10                      ; 320x256: ten 8K pages, five 16K banks in a row
TEXT_PAGES      equ 96                      ; GAMES.TXT's lines without the files they accept, up to 768K, taken as needed
GT_PAGES        equ 4                       ; the games' table: GT_ENTRY bytes a game, 1,024 games a page, taken as needed
GT_ENTRY        equ 8                       ; its line's page (its place in text_pages) and offset (2), its flags, its
GT_FLAGS        equ 3                       ; NEEDS (2: the target it needs least for, its files missing as bits), and
GT_NEEDS        equ 4                       ; VIEW's game at this place (2)
GT_VIEW         equ 6
GAMES_MAX       equ GT_PAGES * 8192 / GT_ENTRY
KEEP_FIRST      equ 4                       ; pages the list leaves: for the launcher's own parts, before it has any;
LIST_FIRST      equ 12                      ; then these are the list's, where there are few;
KEEP_MORE       equ 16                      ; and these left for the clips and the update, before it has more
KEEP_PAGES      equ KEEP_FIRST + LIST_FIRST + KEEP_MORE
LINE_MAX        equ 1023                    ; what is kept of a file's line: of GAMES.TXT's, its first eight fields
LINE_SIZE       equ 3072                    ; and room after them for the files the game accepts, read when wanted
PT_MAX          equ 24576                   ; the check's and the plan's table (upd_tab.asm): entries at most,
DP_INDEX        equ 0                       ; and its places in upd_dpages: the index's page,
DP_LINKS        equ 1                       ; the links' (4,096 entries a page),
DP_TABLE        equ 2                       ; the entries' (512 a page)
DATA_PAGES      equ 3                       ; (these three taken with the parts, the others as the table grows)
DP_LINKS2       equ DP_TABLE + PT_MAX / 512 ; and the links' others
DP_MAX          equ DP_LINKS2 + PT_MAX / 4096 - 1
MY_PAGES_MAX    equ 48 + TEXT_PAGES + GT_PAGES + 1 + DP_MAX     ; the pages the launcher takes: Layer 2's 10, the
                                            ; picture, the list's, its folders' (1), the clips', the update's
PATH_SIZE       equ 600                     ; c:/nxc/, a folder (to 260), /, a name (to 260)
DIR_SIZE        equ 288                     ; F_READDIR's entry: attributes, a long name to 260 and 0, 8 more
TARGETS_MAX     equ 32                      ; a game's targets, and the
ITEMS_MAX       equ 64                      ; files named in one game's targets
ITEM_SIZE       equ 8                       ; target, its file, length (4), name (2)

PART_SIZE       equ $8000                   ; a part: 0x8000-0xFFFF, four pages
PART_TAG_AT     equ $fffc
PART1_AT        equ $2000                   ; the launcher, after the stub
PART2_AT        equ PART1_AT + PART_SIZE    ; the network part (`.nxc check`), 8K, run at 0x6000
PART3_AT        equ PART2_AT + $2000        ; where the next part will go

; =============================================================================================== the stub

        org     $2000

; HL: the arguments, or 0. On BASIC's stack, with BASIC's paging.
dot_start:
        ld      (stub_args),hl
        ld      a,i                         ; P/V = IFF2: were interrupts on?
        ld      a,0
        jp      po,.di
        inc     a
.di:    ld      (entry_ei),a
        ld      a,i
        ld      (entry_i),a
        ld      (entry_sp),sp
        xor     a
        ld      (stub_result),a
        ld      h,a
        ld      l,a
        ld      (stub_msg),hl
        ld      hl,(stub_args)
        call    parse_args
        cp      JOB_USAGE
        jp      z,usage
        cp      JOB_NOT_YET
        jp      z,not_yet
        ld      (stub_job),a
        rst     $08
        db      M_DOSVERSION
        ld      hl,msg_no_os
        jp      c,stub_error
        or      a
        jp      nz,stub_error
        call    save_state                  ; what is changed, read before it is
        call    take_banks                  ; four pages, on BASIC's stack (M_P3DOS)
        ld      hl,msg_ram
        jp      c,stub_error
        di
        ld      sp,stub_stack
        ld      a,NR_SPEED
        ld      e,3                         ; 28 MHz
        call    nr_write
        call    basic_mmu
        call    copy_out                    ; banks 2 and 0 into the four
        ld      hl,parts                    ; part 1: the launcher
        call    load_part
        jr      c,.bad
        ld      a,(stub_job)
        jp      $8000
.bad:   ld      (stub_msg),hl
        jp      stub_back

; The launcher's end: stub_result and stub_msg say how it went. Any stack, any paging of MMU3.
stub_back:
        di
        ld      sp,stub_stack
        im      1
        ld      a,(entry_i)
        ld      i,a
        call    restore_regs
        call    copy_in                     ; BASIC's banks 2 and 0 back from the copies
        call    restore_mmu
        ld      sp,(entry_sp)               ; BASIC's stack again, as it was
        call    give_banks
        call    restore_cwd
        ld      a,(saved_speed)
        ld      e,a
        ld      a,NR_SPEED
        call    nr_write
        ld      a,(stub_result)             ; %G: 1 for a game to play
        ld      e,a
        ld      d,0
        ld      hl,$0100                    ; set, not an array
        ld      bc,HANDOFF_VAR
        exx
        ld      de,IDE_INTEGER_VAR
        ld      c,7
        rst     $08
        db      M_P3DOS
        ld      hl,(stub_msg)
        ld      a,h
        or      l
        jr      nz,stub_error
stub_ok:
        call    stub_ei
        or      a
        ret
stub_error:                                 ; HL: the message, its last character with bit 7 set
        ld      sp,(entry_sp)
        call    stub_ei
        xor     a
        scf
        ret
stub_ei:
        ld      a,(entry_ei)
        or      a
        ret     z
        ei
        ret

usage:
        ld      hl,msg_usage
        call    print
        jr      stub_ok
not_yet:
        ld      hl,msg_not_yet
        call    print
        jr      stub_ok

; The text at HL to the screen through the ROM, its last character with bit 7 set.
print:  ld      a,(hl)
        push    hl
        and     $7f
        rst     $10
        pop     hl
        bit     7,(hl)
        inc     hl
        jr      z,print
        ret

; HL: the arguments, or 0. A: the job. A word, in any case, and nothing after it but spaces.
parse_args:
        ld      a,h
        or      l
        ld      a,JOB_LAUNCH
        ret     z
        call    .space
        call    .end
        ld      a,JOB_LAUNCH
        ret     z
        ld      de,arg_word
        ld      b,8
.char:  ld      a,(hl)
        call    .end
        jr      z,.got
        cp      ' '
        jr      z,.got
        or      $20                         ; lower case
        ld      (de),a
        inc     hl
        inc     de
        djnz    .char
        ld      a,JOB_USAGE
        ret
.got:   xor     a
        ld      (de),a
        call    .space
        call    .end
        ld      a,JOB_USAGE
        ret     nz
        ld      hl,words
.word:  ld      a,(hl)
        or      a
        ld      a,JOB_USAGE
        ret     z
        ld      de,arg_word
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        or      a
        jr      nz,.cmp
        ld      a,(hl)                      ; its job
        ret
.next:  ld      a,(hl)                      ; past this word's 0 and its job
        inc     hl
        or      a
        jr      nz,.next
        inc     hl
        jr      .word
.space: ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        jr      .space
.end:   ld      a,(hl)                      ; Z at the line's end: 0, 13 or ':'
        or      a
        ret     z
        cp      13
        ret     z
        cp      ':'
        ret

words:  db      "info", 0, JOB_INFO
        db      "check", 0, JOB_CHECK
        db      "update", 0, JOB_UPDATE
        db      "back", 0, JOB_BACK
        db      0

; ---- NextREGs

nr_write:                                   ; NextREG A = E
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        out     (c),e
        ret

nr_read:                                    ; A = NextREG A
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        in      a,(c)
        ret

; Every NextREG the launcher changes, its Layer 2 palette and clip window, and the current drive and folder: read
; before anything is changed.
save_state:
        ld      hl,saved_regs
.reg:   ld      a,(hl)
        cp      $ff
        jr      z,.palette
        inc     hl
        push    hl
        call    nr_read
        pop     hl
        ld      (hl),a
        inc     hl
        jr      .reg
.palette:
        ld      a,$43                       ; Layer 2's first palette, to read
        ld      e,%00010000
        call    nr_write
        ld      hl,saved_pal
        ld      d,0
.colour:
        push    de
        ld      a,$40
        ld      e,d
        call    nr_write
        ld      a,$41
        call    nr_read
        ld      (hl),a
        inc     hl
        ld      a,$44
        call    nr_read
        ld      (hl),a
        inc     hl
        pop     de
        inc     d
        jr      nz,.colour
        ld      a,(saved_43)                ; as they were
        ld      e,a
        ld      a,$43
        call    nr_write
        ld      a,(saved_40)
        ld      e,a
        ld      a,$40
        call    nr_write
        ld      a,$1c                       ; the clip window: its index, then each value read and written again,
        call    nr_read                     ; as only writes move the index on
        and     3
        ld      (saved_clip_at),a
        ld      a,$1c
        ld      e,1
        call    nr_write
        ld      hl,saved_clip
        ld      d,4
.clip:  ld      a,$18
        call    nr_read
        ld      (hl),a
        ld      e,a
        ld      a,$18
        call    nr_write
        inc     hl
        dec     d
        jr      nz,.clip
        call    clip_index
        ld      a,(saved_speed_reg)         ; (its low bits: the speed asked for)
        and     3
        ld      (saved_speed),a
        xor     a                           ; the drive and folder
        rst     $08
        db      M_GETSETDRV
        ld      (saved_drive),a
        ld      a,'*'
        ld      hl,saved_cwd
        push    hl
        pop     ix
        rst     $08
        db      F_GETCWD
        ret     nc
        xor     a
        ld      (saved_cwd),a
        ret

; The clip window's index back where it was: its first values written again that many times.
clip_index:
        ld      a,(saved_clip_at)
        or      a
        ret     z
        ld      d,a
        ld      hl,saved_clip
.w:     ld      e,(hl)
        inc     hl
        ld      a,$18
        call    nr_write
        dec     d
        jr      nz,.w
        ret

; Everything save_state read, back. The MMU's slots are put back by restore_mmu, after the banks.
restore_regs:
        ld      a,$43
        ld      e,%00010000
        call    nr_write
        ld      a,$40
        ld      e,0
        call    nr_write
        ld      hl,saved_pal
        ld      d,0
.colour:
        ld      a,$44
        ld      e,(hl)
        inc     hl
        call    nr_write
        ld      a,$44
        ld      e,(hl)
        inc     hl
        call    nr_write                    ; (the index moves on after the second)
        dec     d
        jr      nz,.colour
        ld      a,$1c
        ld      e,1
        call    nr_write
        ld      hl,saved_clip
        ld      d,4
.clip:  ld      e,(hl)
        inc     hl
        ld      a,$18
        call    nr_write
        dec     d
        jr      nz,.clip
        call    clip_index
        ld      hl,saved_regs
.reg:   ld      a,(hl)
        cp      $ff
        ret     z
        inc     hl
        cp      NR_SPEED                    ; (the speed at the very end, the MMU in restore_mmu)
        jr      z,.skip
        cp      NR_MMU3
        jr      c,.put
        cp      NR_MMU3 + 5
        jr      c,.skip
.put:   ld      e,(hl)
        push    hl
        call    nr_write
        pop     hl
.skip:  inc     hl
        jr      .reg

; MMU3 to MMU7 as they were.
restore_mmu:
        ld      hl,saved_mmu
        ld      a,NR_MMU3
.slot:  ld      e,(hl)                      ; (each after its NextREG's number)
        inc     hl
        inc     hl
        push    af
        call    nr_write
        pop     af
        inc     a
        cp      NR_MMU3 + 5
        jr      nz,.slot
        ret

; Banks 2 and 0 at 0x8000 to 0xFFFF, as BASIC normally has them.
basic_mmu:
        ld      hl,basic_pages
        ld      a,NR_MMU3 + 1
.slot:  ld      e,(hl)
        inc     hl
        push    af
        call    nr_write
        pop     af
        inc     a
        cp      NR_MMU3 + 5
        jr      nz,.slot
        ret
basic_pages:    db      4, 5, 0, 1

; ---- the banks

; Four pages from NextZXOS for banks 2 and 0. Carry if there are not four, none kept.
take_banks:
        ld      hl,save_pages
        ld      b,4
.page:  push    bc
        push    hl
        ld      hl,BANK_ALLOC
        call    stub_bank
        pop     hl
        pop     bc
        jr      nc,.none
        ld      (hl),a
        inc     hl
        djnz    .page
        or      a
        ret
.none:  call    give_banks
        scf
        ret

; The four given back (those taken).
give_banks:
        ld      hl,save_pages
        ld      b,4
.page:  ld      a,(hl)
        or      a
        jr      z,.next
        ld      (hl),0
        push    bc
        push    hl
        ld      e,a
        ld      hl,BANK_FREE
        call    stub_bank
        pop     hl
        pop     bc
.next:  inc     hl
        djnz    .page
        ret

; IDE_BANK: HL the reason, E a page. A: the page given; carry for success. Never with the stack in the 8K.
stub_bank:
        exx
        ld      de,IDE_BANK
        ld      c,7
        rst     $08
        db      M_P3DOS
        ld      a,e
        ret

; Pages 4, 5, 0, 1 into the four, through MMU3.
copy_out:
        ld      de,$6000
        ld      hl,$8000
        jr      copy_banks
; And back.
copy_in:
        ld      de,$8000
        ld      hl,$6000
copy_banks:
        ld      ix,save_pages
        ld      b,4
.page:  push    bc
        push    de
        push    hl
        ld      a,NR_MMU3
        ld      e,(ix+0)
        call    nr_write
        pop     hl
        pop     de
        push    de
        push    hl
        ld      bc,$2000
        ldir
        pop     hl
        pop     de
        ld      a,h                         ; the next 8K, at 0x8000's side
        cp      $60
        jr      z,.dst
        add     a,$20
        ld      h,a
        jr      .on
.dst:   ld      a,d
        add     a,$20
        ld      d,a
.on:    inc     ix
        pop     bc
        djnz    .page
        ret

; HL: a part in `parts`. Its 32K, from this file, into pages 4, 5, 0, 1 through MMU3; its tag at its end. Carry and
; HL the message if it cannot be read, or is not the part it should be.
load_part:
        push    hl
        rst     $08
        db      M_GETHANDLE
        pop     hl
        jr      c,.bad
        ld      (own_handle),a
        ld      e,(hl)                      ; its place in the file
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        push    hl
        ld      hl,0                        ; from the start (L, or IXL)
        push    hl
        pop     ix
        rst     $08
        db      F_SEEK
        pop     hl
        jr      c,.bad
        push    hl
        ld      hl,basic_pages
        ld      b,4
.page:  push    bc
        push    hl
        ld      e,(hl)
        ld      a,NR_MMU3
        call    nr_write
        ld      a,(own_handle)
        ld      hl,$6000
        push    hl
        pop     ix
        ld      bc,$2000
        rst     $08
        db      F_READ
        jr      c,.short
        ld      a,b
        cp      $20
        jr      nz,.short
        ld      a,c
        or      a
        jr      nz,.short
        pop     hl
        pop     bc
        inc     hl
        djnz    .page
        pop     hl                          ; its tag
        ld      de,PART_TAG_AT
        ld      b,4
.tag:   ld      a,(de)
        cp      (hl)
        jr      nz,.bad
        inc     hl
        inc     de
        djnz    .tag
        or      a
        ret
.short: pop     hl
        pop     bc
        pop     hl
.bad:   ld      hl,msg_cut
        scf
        ret

; The drive and folder of before.
restore_cwd:
        ld      a,(saved_drive)
        or      a
        jr      z,.folder
        rst     $08
        db      M_GETSETDRV
.folder:
        ld      a,(saved_cwd)
        or      a
        ret     z
        ld      a,'*'
        ld      hl,saved_cwd
        push    hl
        pop     ix
        rst     $08
        db      F_CHDIR
        ret

; ---- the stub's texts and variables

parts:          dd      PART1_AT : db "NXL1"        ; the launcher: where it is, its tag
msg_no_os:      db      "Needs NextZXO", 'S' | $80
msg_ram:        db      "Not enough free RA", 'M' | $80
msg_cut:        db      "NXC cut or mixed: recopy i", 't' | $80
msg_no_list:    db      "No c:/nxc/_games/GAMES.TX", 'T' | $80
msg_handoff:    db      "Cannot write c:/tmp/nxcgame.ba", 's' | $80
msg_not_yet:    db      "Not yet: a later release", 13 | $80
msg_usage:      db      ".nxc         the games", 13
                db      ".nxc info    who made them", 13
                db      ".nxc check   for updates", 13
                db      ".nxc update  update now", 13 | $80

stub_args:      dw      0
entry_sp:       dw      0
entry_ei:       db      0
entry_i:        db      0
stub_job:       db      0
stub_result:    db      0                   ; RESULT_BACK or RESULT_PLAY
stub_msg:       dw      0                   ; an error to end with, or 0
own_handle:     db      0
save_pages:     ds      4                   ; banks 2 and 0 while the launcher is in them
arg_word:       ds      9
saved_speed:    db      0
saved_drive:    db      0
saved_clip_at:  db      0
saved_clip:     ds      4
; each NextREG the launcher writes, then what it held ($ff ends): MMU3 and on last, put back by restore_mmu
saved_regs:
saved_speed_reg equ     $ + 1
        db      NR_SPEED, 0
saved_43        equ     $ + 1
        db      $43, 0
saved_40        equ     $ + 1
        db      $40, 0, $12, 0, $14, 0, $15, 0, $16, 0, $17, 0, $4a, 0, $68, 0, $69, 0, $6b, 0
        db      $70, 0, $71, 0, $c0, 0, $c4, 0, $c5, 0, $c6, 0, $05, 0     ; ($05: joystick 1's mode, pad_mode)
saved_mmu       equ     $ + 1
        db      NR_MMU3, 0, NR_MMU3 + 1, 0, NR_MMU3 + 2, 0, NR_MMU3 + 3, 0, NR_MMU3 + 4, 0
        db      $ff
saved_pal:      ds      512                 ; Layer 2's first palette: each colour's two bytes
saved_cwd:      ds      272

; The launcher's buffers that NextZXOS is never given, here in the dot command's own 8K, which stays at 0x2000
; while it runs: the games list's index and view, a line of it, its targets' files, the names it puts together.
my_pages:       ds      MY_PAGES_MAX        ; every page the launcher takes, to give back
text_pages:     ds      TEXT_PAGES          ; the list's lines,
gt_pages:       ds      GT_PAGES            ; and the games' table (0: not taken)
kept_pages:     ds      KEEP_PAGES          ; taken before the list is read, then given back (0: none)
LINE:           ds      LINE_SIZE
ITEMS:          ds      ITEMS_MAX * ITEM_SIZE
GPATH:          ds      PATH_SIZE
PICK:           ds      264
cwd_now:        ds      PATH_SIZE           ; the folder last made current, as given
STRIPES:        ds      120                 ; loading stripes: each row's colour, 0 to leave it (launch_card.asm)
rv_done:        ds      120                 ; the reveal: each row of the picture loaded
SHOW_E:         ds      48                  ; the clip playing: its entry of SHOW.IDX (launch_show.asm)
show_et:        dw      0                   ; SHOW.IDX's entries' place
show_first:     dw      0                   ; the game's first entry,
show_k:         dw      0                   ; the one playing,
show_types:     ds      4                   ; by type, which it has (from the first; $ff none)
show_then:      db      0                   ; the reel after a wipe shown once ($ff none)
show_flen:      ds      4                   ; the game's file's length
show_rpos:      ds      4                   ; the record read's place
show_fx:        db      0                   ; and its first column
show_lo:        db      0                   ; the columns drawn: from,
show_hi:        db      0                   ; to
wipe_back:      db      0                   ; the wipe's way back,
wipe_rn:        db      0                   ; its record now,
wipe_pos:       ds      WIPE_RECS * 4       ; their places,
wipe_after:     ds      4                   ; and after them
show_pos:       ds      4                   ; the next record's place in the chunk,
show_end:       ds      4                   ; and the entry's end
show_t:         dw      0                   ; when the last frame was shown
show_have:      db      0                   ; a record read, to be drawn
show_cont:      db      0                   ; it goes on with the frame of the one before
show_buf:       db      0                   ; the page its columns are in
show_zn:        dw      0
show_ptr:       dw      0
show_lastx:     db      0
show_ended:     db      0
show_colh:      db      0
show_mmu2:      db      0
show_bgturn:    db      0
wipe_on:        db      0
wipe_x:         db      0
wipe_t:         dw      0
msg_update_card: db "Update card erro",'r'|$80
msg_library_pair: db "Run INSTALL.NEX to pair the library car",'d'|$80
msg_library_cfg: db "Check C:/nextzxos/NXCLIB.DR",'V'|$80
msg_library_missing: db "Insert library card or choose drive in INSTALL.NE",'X'|$80
stub_end:
        ASSERT  stub_end <= $3f00
stub_stack      equ     $4000
        ds      $4000 - $, 0                ; the first 8K, as NextZXOS loads it

        include "upd_defs.asm"

; =============================================================================================== part 1, the launcher

        disp    $8000
        include "launch.asm"
        ent

; =============================================================================================== part 2, the network

        disp    $6000
        include "net.asm"
        ent

; =============================================================================================== the update's parts

        disp    $4000                       ; part 3, HASH
        MODULE  hash
        include "upd_hash.asm"
        ENDMODULE
        ent
        disp    $4000                       ; part 4, VER1
        MODULE  ver1
        include "upd_ver.asm"
        ENDMODULE
        ent
        disp    $4000                       ; part 5, VER2
        MODULE  ver2
        include "upd_ver2.asm"
        ENDMODULE
        ent
        disp    $6000                       ; part 6, CHECK (its labels its own)
        MODULE  check
        include "upd_check.asm"
        ENDMODULE
        ent
        disp    $6000                       ; part 7, PLAN (its labels its own)
        MODULE  plan
        include "upd_plan.asm"
        ENDMODULE
        ent
        disp    $6000                       ; part 8, PLAN2 (its labels its own)
        MODULE  plan2
        include "upd_plan2.asm"
        ENDMODULE
        ent
        disp    $6000                       ; part 9, APPLY (its labels its own)
        MODULE  apply
        include "upd_apply.asm"
        ENDMODULE
        ent
        disp    $6000                       ; part 10, NXD1: the launcher's own (favourites, the views, the card)
        MODULE  det
        include "launch_det.asm"
        ENDMODULE
        ASSERT  $ <= $7ffc, "part 10 is full"
        ds      $7ffc - $, 0
        db      "NXD1"
        ent
        disp    TXT_AT                      ; part 11, NXS1: what the launcher says (launch_txt.asm)
        include "launch_say.asm"
say_end:
        ASSERT  say_end - TXT_AT <= $1ffc, "part 11 is full"
        ds      $1ffc - (say_end - TXT_AT), 0
        db      "NXS1"
        ent
