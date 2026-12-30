; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; INSTALL.NEX: sets up a NextZXOS card for .nxc patches, keeps it up to date, or takes nxc off it again, on the Next
; itself, doing what tools/setup_card.py does from a computer, with the same results byte for byte. Opened from the
; Browser in the release folder (tools/make_release.py), it plays the Fogjaw ident (any key skips it), then shows the
; card's state beside the release's and offers:
;
; INSTALL  the setup: checks, writing nothing unless every check passes, that this is NextZXOS, that
;          c:/nextzxos/browser.cfg and c:/machines/next/enNextZX.rom are there, that the release's files and its list
;          (RELEASE.TXT) are as they should be, that browser.cfg can take the NXC line, that c:/dot,
;          c:/nxc and c:/tmp are folders or missing, and that the card has room; then makes those folders, copies
;          the loader to c:/dot/NXCLOAD (deleting c:/dot/NEXCLASH, its name until 26.12.03) and NXCHAND.BAS to
;          c:/nextzxos unless each is already the same, nxc/README.txt to c:/nxc
;          if that has none, keeps browser.cfg as browser.cfg.bak-pre-nxc the first time only, and puts the NXC line
;          in by setup_card.py's rules (in place of the NXC line already there, any others dropped, or else just
;          before the first Z80,SNA line, every other line kept as it was). Then it offers to copy the release's patch
;          folders to c:/nxc, each file that is missing or not the same.
; UPDATE   the same setup, then the card's patch files brought to the release's: new ones copied, changed ones
;          replaced, and those nxc put there that the release no longer has deleted, a folder only once empty; the
;          loader's build cache, c:/nxc/_cache, emptied if the loader or a patch file changed.
; REMOVE   asks whether to delete the patch files too, then takes the NXC line out of browser.cfg (every other line
;          as it was), deletes c:/dot/NXCLOAD (and c:/dot/NEXCLASH), c:/nextzxos/NXCHAND.BAS, the loader's build cache
;          c:/nxc/_cache, and the browser.cfg backup if it is the same as browser.cfg now; with the patch files,
;          those nxc put there, and folders left empty.
; QUIT     restarts the Next.
;
; What an update over Wi-Fi left (inst_upd.asm; ../spec/UPDATE-PROTOCOL.md, "INSTALL.NEX and c:/nxcupd"): INSTALL's
; and UPDATE's first change deletes c:/nxcupd's PLAN.TXT, then its staged files, PLAN.NEW, FILES.TXT and KNOWN.TXT, and
; DONE.TXT last, keeping STATE.TXT, U1.TXT and the rest; REMOVE refuses while PLAN.TXT is there, and otherwise deletes
; all of c:/nxcupd first. Every job deletes the temporary names of the update's swaps (c:/dot/NXC.NEW, NXC.OLD, ...).
;
; Each job keeps a record of the files nxc put on the card, c:/nxc/INSTALLED.TXT: "NXC installed" and the release's
; id, then each file's CRC-32, size and path, as RELEASE.TXT gives them. A file is nxc's if the record lists it at its
; size, or if this release (RELEASE.TXT) or an earlier one (KNOWN.TXT) published a file of its path, size and CRC, so
; that a card set up before there were records is still told apart from the player's own files, which are never
; changed or deleted. Every job checks first and writes nothing if a check fails; browser.cfg is written whole as
; browser.cfg.nxc-new and swapped in; run twice, a job changes nothing the second time. At the end any key restarts
; the Next (a soft reset), as a .nex cannot return to the Browser.
;
; What does not change from one release to the next is in INSTALL.NEX itself, after its banks (the tail, at the end
; of this file): the loader, its hand-off, the nxc folder's README and the ident. The release folder holds only
; INSTALL.NEX, its lists and the patch folders. NEXLOAD leaves the file open and its handle in nex_handle, and the
; tail is read through it (inst_own.asm), so that the ident, more than a 1MB Next could spare, is never all in memory.
;
; Memory: bank 2 (0x8000) holds the code, its variables and the stack, bank 0 (0xC000) the screen's code, its art and
; what it says. Pages from NextZXOS (IDE_BANK) hold the lists, the card's names and the copy buffer, mapped one at a
; time at 0x6000, and while the ident plays its pictures' pages and its sound, given back after it; Layer 2 is in
; banks 13 to 22. An esxDOS call can leave bank 0 at 0xC000 (seen in JNext), so nothing
; there may be mapped over by code that makes one, and the ident maps Layer 2 at 0xE000 each time it draws.
; Nothing given to NextZXOS lies at 0xC000 or above, and its system variables are not touched. No Z80N-only
; instruction is used, so that it runs on a plain Z80 emulator in tests/test_install_nex.py; NextREGs are written
; through their ports.
;
; Build: cd firmware && sjasmplus --nologo install.asm   (writes INSTALL.NEX)

        DEVICE  ZXSPECTRUMNEXT

M_DOSVERSION    equ $88
M_GETSETDRV     equ $89
M_P3DOS         equ $94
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
F_RMDIR         equ $ab
F_STAT          equ $ac
F_UNLINK        equ $ad
F_CHMOD         equ $af
F_RENAME        equ $b0
F_GETFREE       equ $b1

IDE_BANK        equ $01bd
BANK_ALLOC      equ $0001                   ; ZX memory: allocate
BANK_RESERVE    equ $0002                   ; ZX memory: reserve E
BANK_FREE       equ $0003                   ; ZX memory: give E back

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
ERR_MEMORY      equ $f0                     ; our own: NextZXOS has no more pages
ERR_DAMAGED     equ $f1                     ; our own: a release file is not the size its list gives

NR_SELECT       equ $243b
CTC0            equ $183b
CTC1            equ $193b
CTC2            equ $1a3b
NR_ACCESS       equ $253b
NR_MMU3         equ $53
NR_MMU6         equ $56
NR_MMU7         equ $57
BASIC_PAGE      equ 11                      ; what NextZXOS has at 0x6000

L2_BANK         equ 13                      ; the screen's Layer 2: 16K banks 13 to 17 (8K pages 26 to 35)
L2_PAGE         equ L2_BANK * 2
L2_BANK2        equ 18                      ; the ident's second buffer: banks 18 to 22 (pages 36 to 45)
RESERVED_FIRST  equ 24
RESERVED_LAST   equ 45

HEAP_PAGES      equ 128                     ; the paths: up to 1 MB. These, and the tables', are taken as needed
TAB_PAGES       equ 32                      ; a table: up to 8,192 entries of 32 bytes
F_PAGES         equ 16                      ; the card's folders: up to 4,096
COPY_PAGE_AT    equ 0                       ; the single pages, in pages1
STREAM_PAGE_AT  equ 1
OUT_PAGE_AT     equ 2
CFG_PAGE_AT     equ 3
MENU_PAGE_AT    equ 4                       ; enMenus.cfg
EX_PAGE_AT      equ 5                       ; enMenus-example.cfg
SINGLE_PAGES    equ 6
GROUP_MAX       equ 6                       ; files of a folder open at once while it is copied

; an entry of a table
E_HASH          equ 0                       ; the CRC-32 of its path in lower case
E_CRC           equ 4
E_SIZE          equ 8
E_TEXT          equ 12                      ; its path on the heap (3 bytes); a folder's name alone
E_FLAGS         equ 15
E_LINK          equ 16                      ; R: the card's file there; C: the release's
E_FOLD          equ 18                      ; R and C: the folder's F entry ($FFFF: none, or c:/nxc itself)
E_FHASH         equ 20                      ; R and F: the hash of nxc/FOLDER
E_OCRC          equ 24                      ; R: the CRC to record; C: the CRC read
E_OSIZE         equ 28                      ; R: the size to record (and, while INSTALL looks, the card's)
F_COUNT         equ 24                      ; F: what the folder holds; nxc's files in it before; deleted; added
F_BEFORE        equ 26
F_DEL           equ 28
F_ADD           equ 30

RF_LOADER       equ 1                       ; R flags: dot/NXCLOAD, nextzxos/NXCHAND.BAS, dot/NXC, a clip file
RF_README       equ 2                       ; nxc/README.txt
RF_PATCH        equ 4                       ; nxc/FOLDER/NAME
RF_OUT          equ 8                       ; in the record
RF_ADD          equ 16                      ; to be copied, new
RF_REP          equ 32                      ; to be copied over the one there
RF_SEEN         equ 64                      ; the card has a file there
RF_NEWDIR       equ 128                     ; its folder is to be made
CF_OURS         equ 1                       ; C flags: nxc's
CF_CAND         equ 2                       ; its CRC to be read
CF_NEEDK        equ 4                       ; read, and KNOWN.TXT to be asked
CF_DEL          equ 8                       ; to be deleted
CF_WANT         equ 16                      ; the release has a file there
CF_READ         equ 32                      ; the record's: to be read, whether it is still as nxc put it
IF_LOADER       equ 1                       ; I flags
IF_GONE         equ 2                       ; dot/NEXCLASH, the loader's old name: never kept
IF_OUT          equ 8
FF_TOUCHED      equ 1                       ; F flags: something deleted in it

LIST_NONE       equ $f8                     ; load_list's answers
LIST_BAD        equ $f9
ID_MAX          equ 40
LINE_MAX        equ 400

ROWS            equ 24
COLS            equ 32                      ; the text window's columns: 256 pixels
LINE_H          equ 10
LABEL_W         equ 20                      ; a step's label, then dots to RESULT_AT
RESULT_AT       equ 22
LOG_X           equ 32
LOG_Y           equ 64
LOG_ROWS        equ 12

LOGO_X          equ 16
LOGO_Y          equ 7
TITLE_X         equ 76
TITLE_Y         equ 9
SUBTITLE_Y      equ 39
RULE_X          equ 16
RULE_W          equ 288
RULE_Y          equ 52
FOOT_RULE_Y     equ 230
FOOT_Y          equ 236                     ; the key help under it
JOB_RIGHT       equ 304
MENU_L          equ 16
MENU_R          equ 168
MENU_Y          equ 62
OPT_Y           equ 128
OPT_STEP        equ 22
OPT_KEY_X       equ 20
OPT_NAME_X      equ 42
OPT_TEXT_X      equ 136
INFO_Y          equ 62
JOB_Y           equ 20

PROG_X          equ 16
PROG_W          equ 288
PROG_Y          equ 190
PROG_H          equ 38
PROG_WHAT_Y     equ 190
PROG_NAME_Y     equ 200
BAR_X           equ 16
BAR_W           equ 288
BAR_Y           equ 211
BAR_H           equ 5
PROG_TIME_Y     equ 219
NAME_COLS       equ 36
FOLDER_COST     equ 110000                  ; a folder's making, searches, opens and closes, in bytes' worth of
                                            ; time (JNext: 0.57 s a new folder of two files; 205K/s of data)
        define  INSTALL_DATE "26.12.30"     ; INSTALL.NEX's own version, year.month.day as the loader's LOADER_DATE:
                                            ; raise it with every change. The menu shows it under THIS FOLDER and the
                                            ; end of each job under "Done"; tools/make_release.py reads it from here
                                            ; for README-INSTALL.txt, and the package scripts for the zips' names
CLIP_CHECK      equ 4000                    ; the Clips step's work in bytes' worth: a clip file only looked at
CLIP_FILE       equ 60000                   ; and a clip file's folders, opening and closing, besides its bytes
READ_FILE       equ 40000                   ; a file read and not written: its opening and closing, in bytes read
READ_LOOK       equ 13000                   ; and one only looked at
                                            ; (OverSpec: 0.67 s a clip file and 230K/s of data, 154K; the owner's
                                            ; KS3, 13.1 MB in 127 files in about 300 s: 30K to 75K)

STACK_TOP       equ $c000
STACK_SIZE      equ 256

ATTR_TEXT       equ C_IVORY                 ; the text's colours: solid, on black, every glyph one colour, as a TV
ATTR_LABEL      equ C_IVORY                 ; blurs thin or grey-edged text after the Next's scaling
ATTR_DOTS       equ C_DIM                   ; the dots from a step to its result: not text
ATTR_GOOD       equ C_LIME
ATTR_BAD        equ C_RED
ATTR_HEAD       equ C_LIME

FL_NXC          equ 1                       ; a browser.cfg line is for NXC
FL_Z80          equ 2                       ; for Z80
FL_SNA          equ 4                       ; for SNA
FL_SNAP         equ FL_Z80 | FL_SNA

; =============================================================================================== bank 2

        org     $8000

im2_table:                                  ; (page aligned) the Next's vectors 0 to 15
        dw      nop_isr, nop_isr, nop_isr, ctc_isr, nop_isr, nop_isr, nop_isr, nop_isr
        dw      nop_isr, nop_isr, nop_isr, frame_isr, nop_isr, nop_isr, nop_isr, nop_isr

start:
        di
        ld      sp,STACK_TOP
        ld      hl,start_regs
        call    nextregs
        ld      a,7
        out     ($fe),a
        call    int_init
        call    pad_mode                    ; (joystick 1 in Mega Drive mode until the Next restarts)
        xor     a
        ld      (cwd_now),a
        ld      a,'*'                       ; first, before anything changes it: the folder INSTALL.NEX was
        ld      ix,SRC                      ; opened from, as C:/NAME/
        rst     8
        db      F_GETCWD
        jr      nc,.got_cwd
        xor     a
        ld      (SRC),a                     ; none: refused at "Files to install"
.got_cwd:
        call    slash_src
        call    tail_check                  ; INSTALL.NEX whole: what it carries can be read
        call    reserve_pages
        call    txt_load                    ; what it says (inst_txt.asm): without it, only that it cannot
        jp      c,txt_fail
        call    ident_play
        call    ui_init
        call    library_init

; ---- the menu

menu:
        call    read_state
        call    draw_menu
        call    menu_key
        dec     a
        jp      z,job_install
        dec     a
        jp      z,job_update
        dec     a
        jp      z,job_remove
        dec     a
        jp      z,reset
        cp      2
        jr      nz,.info
        call    library_next
        jr      menu
.info:  call    info_page
        jr      menu

start_regs:
        db      $07,3                       ; 28 MHz
        db      $15,0                       ; sprites off, the usual layer order
        db      $6b,0                       ; no tilemap
        db      $ff

; SRC ends in /, unless there is none.
slash_src:
        ld      a,(SRC)
        or      a
        ret     z
        ld      hl,SRC
        xor     a
        ld      bc,0
        cpir
        dec     hl
        dec     hl
        ld      a,(hl)
        inc     hl
        cp      '/'
        ret     z
        ld      (hl),'/'
        inc     hl
        ld      (hl),0
        ret

; Pages 24 to 45 (Layer 2's, and spare) asked of NextZXOS, so that it never gives them for the lists.
reserve_pages:
        ld      e,RESERVED_FIRST
.page:
        push    de
        call    page_reserve
        pop     de
        inc     e
        ld      a,e
        cp      RESERVED_LAST + 1
        jr      c,.page
        ret

; ---- interrupts: IM2, the Next's own vectors; the frame counts time, CTC 0 plays the ident's sound

int_init:
        ld      a,high im2_table
        ld      i,a
        ld      hl,int_regs
        call    nextregs
        im      2
        ei
        ret
int_regs:
        db      $c0,%00000001               ; hardware IM2, vectors from 0
        db      $c4,%00000001               ; the ULA's frame interrupt
        db      $c5,0                       ; no CTC interrupts yet
        db      $c6,0
        db      $ff

frame_isr:
        push    af
        push    hl
        ld      hl,(frames)
        inc     hl
        ld      (frames),hl
        ld      a,1
        ld      (frame_flag),a
        pop     hl
        pop     af
        ei
        reti

; one sample of the ident's sound to the DACs, from the ring at 0x4000 (4K)
ctc_isr:
        push    af
        push    hl
        ld      hl,(ring_r)
        ld      a,(hl)
        inc     hl
        res     4,h
        ld      (ring_r),hl
        out     ($df),a
        out     ($b3),a
        pop     hl
        pop     af
nop_isr:
        ei
        reti

; ---- the ident

; Plays the ident, IDENT.GIN, with its sound, IDENT.GMS, both from INSTALL.NEX's tail, Layer 2 mapped at 0xE000 as
; it is drawn. The sound is read into pages first, as the file is read on for the pictures while it plays. Nothing if
; INSTALL.NEX is not whole; silent if there is not the memory for the sound. Its pages are given back after it.
ident_play:
        ld      a,(tail_ok)
        or      a
        ret     z
        ld      hl,in_pages                 ; its pages: a chunk's, then the palette stream's
        ld      b,1 + IN_PAL_PAGES
.page:
        call    page_alloc
        jr      nc,.had
        xor     a
.had:
        ld      (hl),a
        inc     hl
        djnz    .page
        call    snd_load
        ld      hl,own_gin
        call    nex_seek
        jr      c,.free
        ld      a,(nex_handle)
        ld      (in_handle),a
        call    ident_main
        di
        ld      bc,NR_SELECT
        ld      a,NR_MMU7
        out     (c),a
        inc     b
        ld      a,1
        out     (c),a
        ei
        ld      a,$ff                       ; (MMU3 is the ident's: map BASIC's back)
        ld      (mmu3),a
        call    unmap3
.free:
        ld      hl,in_pages                 ; its pages back to NextZXOS, for the lists
        ld      b,1 + IN_PAL_PAGES + SND_PAGES
.give:
        ld      a,(hl)
        or      a
        jr      z,.given
        ld      e,a
        call    page_free
        ld      (hl),0
.given:
        inc     hl
        djnz    .give
        ret

        include "inst_fs.asm"
        include "inst_cfg.asm"
        include "inst_list.asm"
        include "inst_jobs.asm"
        include "inst_ident.asm"

code2_end:

; ---- variables and buffers, in bank 2's last part, then the rest of the code

VARS:
        include "inst_vars.asm"
vars_end:
code2b_end:
        ASSERT  code2b_end <= STACK_TOP - STACK_SIZE

; =============================================================================================== bank 0

        org     $c000
crc_t0:
n = 0
        DUP 256
c = n
        DUP 8
        IF c & 1
c = ((c >>> 1) ^ $EDB88320) & $FFFFFFFF
        ELSE
c = (c >>> 1) & $FFFFFFFF
        ENDIF
        EDUP
        db c & $ff
n = n + 1
        EDUP
n = 0
        DUP 256
c = n
        DUP 8
        IF c & 1
c = ((c >>> 1) ^ $EDB88320) & $FFFFFFFF
        ELSE
c = (c >>> 1) & $FFFFFFFF
        ENDIF
        EDUP
        db (c >>> 8) & $ff
n = n + 1
        EDUP
n = 0
        DUP 256
c = n
        DUP 8
        IF c & 1
c = ((c >>> 1) ^ $EDB88320) & $FFFFFFFF
        ELSE
c = (c >>> 1) & $FFFFFFFF
        ENDIF
        EDUP
        db (c >>> 16) & $ff
n = n + 1
        EDUP
n = 0
        DUP 256
c = n
        DUP 8
        IF c & 1
c = ((c >>> 1) ^ $EDB88320) & $FFFFFFFF
        ELSE
c = (c >>> 1) & $FFFFFFFF
        ENDIF
        EDUP
        db (c >>> 24) & $ff
n = n + 1
        EDUP

        include "inst_own.asm"
        include "inst_ui.asm"
        include "inst_menu.asm"
        include "inst_clips.asm"
        include "inst_cache.asm"
        include "inst_upd.asm"
        include "inst_txt.asm"
        include "inst_pad.asm"
        include "inst_menus.asm"            ; (code too, after them)
        include "inst_library.asm"
        include "inst_text.asm"
        include "pad_art.asm"
        include "install_art.asm"

code0_end:
        ASSERT  code0_end <= $10000

        SAVENEX OPEN "INSTALL.NEX", start, STACK_TOP, 0
        SAVENEX CORE 3, 0, 0
        SAVENEX CFG 7, nex_handle, 0, 0     ; NEXLOAD leaves the file open, its handle at nex_handle
        SAVENEX BANK 2, 0
        SAVENEX CLOSE

; =============================================================================================== the tail

; What INSTALL.NEX carries after its banks, read through nex_handle (inst_own.asm), never loaded as banks: the files
; it puts on the card, as they are in ../sdcard/, and the Fogjaw ident. It starts with a list of them, for
; tools/make_release.py and tools/setup_card.py: "NXC tail" and its 0, then for each its place from the tail's start
; (4 bytes), its length (4) and its path, with its 0; one with an empty path ends it. The ident's pictures come last, as they
; are read to their end. It is assembled in sjasmplus's own pages from TAIL_PAGE, which are no banks of the .nex,
; for the places and lengths, and the same bytes are added to the end of INSTALL.NEX as they are made.
TAIL_PAGE       equ     96
TAIL_AT         equ     512 + 2 * $4000     ; in INSTALL.NEX: after its header and banks 2 and 0

        OUTPUT  "INSTALL.NEX", a
        MMU     7 n, TAIL_PAGE
        org     $e000
tail:
        db      "NXC tail", 0
        dd      tl_nexclash_at, tl_nexclash_len
        db      "dot/NXCLOAD", 0                ; (sdcard/dot/NEXCLASH, installed as .nxcload)
        dd      tl_hand_at, tl_hand_len
        db      "nextzxos/NXCHAND.BAS", 0
        dd      tl_launcher_at, tl_launcher_len
        db      "dot/NXC", 0
        dd      tl_readme_at, tl_readme_len
        db      "nxc/README.txt", 0
        dd      tl_gms_at, tl_gms_len
        db      "fogjaw/IDENT.GMS", 0
        dd      tl_gin_at, tl_gin_len
        db      "fogjaw/IDENT.GIN", 0
        dd      0, 0
        db      0
tl_text:                                    ; what it says (inst_say.asm), at the ROM's addresses (inst_txt.asm)
        DISP    TXT_AT
        include "inst_say.asm"
        ASSERT  $ <= TXT_AT + $2000 - 4, "the text page is full"
        ds      TXT_AT + $2000 - 4 - $, 0   ; (8K in all, so that the files after it keep their places in the card's
        db      "NXT1"                      ; clusters, as before it was there); its tag last
txt_disp_end:
        ENT
tl_nexclash:    incbin  "../sdcard/dot/NEXCLASH"
tl_hand:        incbin  "../sdcard/nextzxos/NXCHAND.BAS"
tl_launcher:    incbin  "../sdcard/dot/NXC"
tl_readme:      incbin  "../sdcard/nxc/README.txt"
tl_gms:         incbin  "fogjaw/IDENT.GMS"
tl_gin:         incbin  "fogjaw/IDENT.GIN"
tail_end:
        OUTEND

tl_text_at      equ     ((($$tl_text) - TAIL_PAGE) << 13) + tl_text - $e000
tl_nexclash_at  equ     ((($$tl_nexclash) - TAIL_PAGE) << 13) + tl_nexclash - $e000
tl_hand_at      equ     ((($$tl_hand) - TAIL_PAGE) << 13) + tl_hand - $e000
tl_launcher_at  equ     ((($$tl_launcher) - TAIL_PAGE) << 13) + tl_launcher - $e000
tl_readme_at    equ     ((($$tl_readme) - TAIL_PAGE) << 13) + tl_readme - $e000
tl_gms_at       equ     ((($$tl_gms) - TAIL_PAGE) << 13) + tl_gms - $e000
tl_gin_at       equ     ((($$tl_gin) - TAIL_PAGE) << 13) + tl_gin - $e000
tail_len        equ     ((($$tail_end) - TAIL_PAGE) << 13) + tail_end - $e000
tl_text_len     equ     tl_nexclash_at - tl_text_at
        ASSERT  tl_text_len <= $2000 && txt_disp_end <= TXT_AT + $2000
tl_nexclash_len equ     tl_hand_at - tl_nexclash_at
tl_hand_len     equ     tl_launcher_at - tl_hand_at
tl_launcher_len equ     tl_readme_at - tl_launcher_at
tl_readme_len   equ     tl_gms_at - tl_readme_at
tl_gms_len      equ     tl_gin_at - tl_gms_at
tl_gin_len      equ     tail_len - tl_gin_at
SND_NEED        equ     (tl_gms_len + $1fff) >> 13      ; the ident's sound: its pages
        ASSERT  SND_NEED <= SND_PAGES
