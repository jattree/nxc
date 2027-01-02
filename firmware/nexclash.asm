; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; .NEXCLASH "GAME.nxc" - rebuild a NexClash .nex from a patch and the
; player's own copy of the game, with a menu for trainers, the colour clash fix
; and the patch's sets, one choice of each kind.
; See spec/NXC-FORMAT.md; tools/nxc.py is the reference this matches byte
; for byte. The format comes from Dean Woodyatt's NexClash (bleughb/nexclash,
; GPL-3.0-or-later). The structure of this command follows our .SPEC256; its
; ZX0 decoder is derived from dzx0_standard by Einar Saukas and Urusergi
; (BSD-3-Clause, https://github.com/einar-saukas/ZX0), rewritten to read from a
; file through the key stream and to check every copy against its buffers.
;
; NexClash chosen: the game is absorbed into a key state once, each target entry
; of its length tried from a copy of that state for the master key, the patch's
; keyed check made over the whole file, all before anything is decompressed. The
; .z80 is decoded a bank at a time, SIT1 and the trainers applied, and the header
; and banks written in .nex order as /tmp/NEXCLASH.NEX, whose CRC and length must
; match OUT1 or it is deleted. %X is left as 1.
;
; Sets chosen (SET2, at most one of each kind, and toggles; a SET3 with any of them):
; as above, with each applied to each bank, the CRC run over the result, the POKEs
; after that. A set is held a bank at a time, so its size is not limited by memory:
; each chunk is decoded and checked once, as its bank is written, and one that is
; damaged, overlaps another, or is left over at the end deletes the file. As sets
; chosen together touch different bytes, the CRC that result must have comes from
; OUT1's and theirs (with a SET3, from its table). It and the length must match, or
; the file is deleted.
;
; Clash fix off: the game is copied unchanged to /tmp/NEXCLASH.Z80. With a
; trainer on, the key and check are made as above and the file is written as
; a .z80 with whole pages and the POKEs in place. %X is left as 2. A tape
; whose table makes a bank above 7 is written instead as the plain .nex to
; /tmp/NEXCLASH.NEX (the spec's "Clash fix off"), and %X is 1.
;
; A dot command cannot run another, so a line in browser.cfg starts the result
; according to %X. See firmware/README.md for the line, and what is assumed.
; A patch is named .nxc: NextZXOS's Browser goes by the 8.3 short name, so a longer
; extension such as .nexclash would be ~1.NEX to it, and go to .nexload.
;
; The file is longer than 8K, which NextZXOS allows: it loads the first 8K at
; $2000 and leaves the file open just after it. That first part is the resident
; code, then all that is only used up to the menu. After the menu the rest is read
; through M_GETHANDLE over the menu's code, so only the resident part and the overlay
; are there from then on. Nothing else is needed on the card.
;
; Memory. Up to the menu this runs on the caller's stack with the caller's
; paging, as RST $10 needs. After it, with interrupts off, it moves its stack
; into its own 8K and pages six allocated 8K pages in at 0x6000-0xBFFF, so
; never touching MMU6 and MMU7 (NextZXOS's own calls page there):
;
;   0x6000-0x9FFF  WORK: the bank being built, 16K (two pages)
;   0xA000-0xBFFF  IOPAGE: header, POKEs, bank index, CRC tables, file buffer
;                  (one page), or one of the pages of a table
;
; SIT1, and each chunk of each chosen SET2, are decoded with their three pages each
; at 0x6000-0xBFFF: SIT1 reading through the small buffer in the 8K, a chunk 4K at a
; time through its own pages, after the most it decodes to. A set's three pages hold
; one chunk at a time, and are allocated only when it is chosen. All addresses
; given to NextZXOS lie below 0xC000.
;
; No Z80N-only instruction is used, so that it runs on a plain Z80 emulator in
; tests/test_nexclash_dot.py; NextREGs are written through their ports.

        opt     --zxnext
        org     $2000

M_DOSVERSION    equ $88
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
F_UNLINK        equ $ad
F_MKDIR         equ $aa
F_STAT          equ $ac
F_RENAME        equ $b0
FA_READ         equ $01
FA_CREATE       equ $0f                     ; read and write, create or truncate

IDE_BANK        equ $01bd
IDE_INTEGER_VAR equ $01c9
IDE_MODE        equ $01d5
BANK_ALLOC      equ $0001                   ; ZX memory, allocate
BANK_FREE       equ $0003                   ; ZX memory, free E

NR_SELECT       equ $243b
NR_ACCESS       equ $253b
NR_SPEED        equ $07
NR_MMU2         equ $52
NR_MMU3         equ $53
NR_MMU4         equ $54
NR_MMU5         equ $55

LOADER_LEVEL    equ 2                       ; 1: .z80; 2: and a loading screen; 3 adds .sna only
        define  LOADER_DATE "27.01.02"      ; this command's own date, year.month.day: raise it with every change. The
                                            ; menu shows it at the end of the footer's upper bar, and the refusal
                                            ; for a newer loader names it
OPT_TAPE        equ 1                       ; OPT1's flag for a patch only a tape can play: this loader reads tapes
OPT_TAPE_SET    equ 2                       ; and for one whose targets are all sets of tape files: it reads those too
OPT_RULES       equ 4                       ; and for one whose OPR1 a reader without it could break: it keeps to OPR1
OPT_TAPE_MAPS   equ 8                       ; and for one whose tape table has byte maps: it reads them
OPT_UNPACK      equ 16                      ; and for one whose targets are all packed files: it unpacks them
MAP_STEPS_MAX   equ 8                       ; a byte map's steps: XOR 1, ADD 2, rotate left 3
KIND_SET        equ $80                     ; a target's kind with this bit: a set of tape files, the first of that kind
SET_FILES_MAX   equ 8
KIND_Z80        equ 1                       ; the containers this loader reads: .z80,
KIND_TAP        equ 3                       ; .tap
KIND_TZX        equ 4                       ; and .tzx
KIND_FILE       equ 5                       ; and any other file, which the patch's UNP1 makes a plain .tap of
KIND_MADE       equ 6                       ; game_kind only: that .tap, made and open, its name in game_a
TAPE_PAGES      equ 3                       ; for a tape's table, after all the others
TAPE_FIXED      equ 2                       ; TAP1's stream index and count of targets
START_SIZE      equ 55                      ; the start state in a tape table, a .z80 v2 header
COPIES_AT       equ START_SIZE + 6          ; then its CRC and the count of copies
COPY_SIZE       equ 10
TAPE_BLOCKS_MAX equ 1024
TARGETS_MAX     equ 32
FILE_NAME_MAX   equ 127
KEY_ROUNDS      equ 16
FILE_HEADER     equ 38
TARGET_FIXED    equ 30
BANK_SIZE       equ 16384
PAGES           equ 6
SET_PAGES       equ 3                       ; more, for each set chosen
KINDS           equ 2                       ; colours, language
SLOTS           equ KINDS + TOGGLES_MAX     ; what can be chosen at once: a set of each kind, each toggle
RULES_MAX       equ 32                      ; OPR1's rules, 5 bytes each after their count
KIND_TOGGLE     equ 3                       ; a toggle: 3 display only, 4 changes the logic
TOGGLES_MAX     equ 5                       ; 4 until 26.12.30; six leave a tape's third part no room (vars)
SET_FIXED       equ 5                       ; stream index, kind, choice, base, name's length
SET_CRC_INDEX   equ 255                     ; the stream of a set's CRC; a chunk's is its bank
BIG_TABLE_INDEX equ 253                     ; and of a SET3's table of CRCs, with each SET2
BITMAP          equ 2048                    ; a chunk's first part: one bit for each byte of a bank
REC             equ 9                       ; a chosen set's cursor: position 4, left 4, stream 1
SET_END         equ WORK + BITMAP + BANK_SIZE ; a chunk is decoded no further than this,
ACC             equ TABLE_END - BITMAP      ; so this, in the same pages, is free for the bits taken so far
SETBUF_SIZE     equ ACC - SET_END           ; and between them the source buffer while a chunk decodes
SETBUF_END_HI   equ high ACC
        assert  SETBUF_SIZE == $1000 && (ACC & $ff) == 0, "a chunk's source buffer is 4K, ending on a page"
BASE_SPRITE     equ 1                       ; the sprite build: the one base a set here may have
CREDIT_NAME     equ 32                      ; of a name, as "Colours: " leaves 32
COLOURS_LABEL_MAX equ 16                    ; INF1's colours_label: as long as "Enhanced colours", which it replaces
FIX_LABEL_MAX   equ 25                      ; INF1's fix_label: a toggle's name's length, so [ON] keeps its column
TRAINERS_SHOWN  equ 8
TRAINER_SIZE    equ 7                       ; on, name's length, count, position
POKES_HELD      equ 128
HANDOFF_VAR     equ 'X' - 'A'
HANDOFF_BACK    equ 3                       ; %X after BREAK at the menu of a game NXC Games started: back to it
NR_LAST_PAD     equ $7F                     ; user register 0: NXC Games' word, as it starts a game, on how it was chosen:
LAST_PAD        equ $50                     ; 'P', with the joystick (the menu opens in the joystick's view),
LAST_KEYS       equ $4C                     ; 'L', with the keyboard; anything else: not from NXC Games
DEBOUNCE        equ 3000

; Allocated memory, while mapped.
WORK            equ $6000
WORK_END        equ $A000
TABLE_END       equ $C000
HDR             equ $A000                   ; 512: the .nex header, or the .z80's
POKES           equ $A200                   ; POKES_HELD x 4
BANK_INDEX      equ $A400                   ; 112 x (position 4, length 4, plain 2)
; Variables used only with the I/O page mapped, none of them once the .nex is
; being written, so that the 8K holds the code. Cleared with the index up to here:
game_pages      equ $A860                   ; 8 x 6: per bank: position 4, length 2;
                                            ; length 0: none
z80_128         equ $A890
z80_v1          equ $A891
z80_packed      equ $A892
poke_mode       equ $A893
poke_count      equ $A894
z80_head_len    equ $A895                   ; 2
sit_len         equ $A897                   ; 2: each table's length, 0: none
cache_on        equ $A899                   ; the bare .nex is being built for the cache (c_look)
pak_page        equ $A89A                   ; the packed .nex's part's page (pak_call); 0: none
fcrc_on         equ $A89B                   ; a packed .nex: the cache keeps it with its CRC not yet known
IO_CLEAR_END    equ $A89C
v1_end          equ $A89C                   ; 4
head            equ $A8A0                   ; the .z80's first 32 bytes
tgt_buf         equ $A8C0                   ; a target entry: index, kind, length, wrap: 30
tgt_key         equ tgt_buf + 6 + 8         ; the master key, unwrapped: 16
check_buf       equ $A8E0                   ; the check field: 16
out_buf         equ $A8F0                   ; OUT1, decrypted: CRC, length: 8
CRC_T0          equ $AC00                   ; four 256-byte tables, one per byte
IOBUF           equ $B000                   ; 4096, ending on a page
IOBUF_END_HI    equ $C0
IOBUF_SIZE      equ $1000

; Fixed memory at the top of the 8K, not part of what the code may use.
PATH_SIZE       equ 224
smallbuf        equ $3E00                   ; 256, ending on a page
SMALLBUF_END_HI equ $3F
SMALLBUF_SIZE   equ $0100
TEXT_MAX        equ 252
stack_top       equ $4000
stack_floor     equ $3F79                   ; 135 of stack (64 the most measured)
rc4_s           equ $3D00                   ; aligned
statbuf         equ smallbuf                ; read at once, and nothing else is there
rc4_base        equ $AA00                   ; in the I/O page

; File A (from 0) of the set the game is, open as gh, its length in gsize and its kind in
; game_kind; the names are in patch_path, each ended by a zero, and the folder in game_a. One copy
; in each tape part, as no part can call another. Closes the one open before.
        macro   OPEN_FI name
name:   ld      hl,cur_fi
        cp      (hl)
        ret     z
        ld      (hl),a
        push    af
        ld      hl,gh
        call    close_at
        pop     af
        push    af
        ld      hl,patch_path
        or      a
        jr      z,.got
        ld      b,a
.skip:  push    bc
        xor     a
        ld      bc,PATH_SIZE
        cpir
        pop     bc
        djnz    .skip
.got:   ld      de,(game_a_file)
.cp:    ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.cp
        ld      hl,game_a
        call    try_open
        ld      hl,msg_game_bad
        jp      c,fail_hl
        pop     af
        ld      b,a
        inc     b
        ld      a,(set_kinds)
.k:     rrca
        djnz    .k
        ld      a,KIND_TAP
        adc     a,0
        ld      (game_kind),a
        ret
        endm

; Variables, downwards from the key state, cleared at the start.
        macro   VAR vname, vsize
vname   equ     var_at
var_at  =       var_at + vsize
        endm
vars            equ $3A17
var_at          =   vars
        VAR     patch_path, PATH_SIZE
game_b          equ patch_path              ; once open, its extension becomes .z80
        VAR     game_a, PATH_SIZE
        VAR     trainer_table, TRAINERS_SHOWN * TRAINER_SIZE
        VAR     entry_sp, 2
        VAR     interrupts, 1
        VAR     speed, 1                    ; bit 7: saved
        VAR     mmu3, 1                     ; three in a row, as page_list starts
        VAR     mmu4, 1
        VAR     mmu5, 1
        VAR     mapped, 1
        VAR     page_count, 1               ; with the menu's page, all_pages[0]
        VAR     all_pages, 1
        VAR     page_list, PAGES + SET_PAGES + TAPE_PAGES + 2 ; WORK x 2, I/O, sites x 3, the sets' x 3, a tape's x 3,
                                            ; then the packed .nex's, when it was had; then the look's,
                                            ; while its part is read in (big_look)
        VAR     menu_route, 1               ; 1: the .nex written carries its menu
        VAR     ph, 1                       ; handles; 0: not open
        VAR     gh, 1
        VAR     oh, 1
        VAR     oh_done, 1                  ; the output is complete and checked
        VAR     out_name, 2                 ; set only once the output exists
        VAR     msg_ptr, 2
        VAR     need_name, 1                ; print TGT1's file with the error
        VAR     game_which, 1               ; the next name to try: targets, then the patch's own; past them all,
                                            ; SCANNED_Z80 or SCANNED_TAPE for a file found by the folder's scan
        VAR     seen_wrong, 1               ; a file was there, and was not the game
        VAR     target_count, 1
        VAR     target_kinds, 1             ; not 0 if a target is one this loader reads; after the menu, the game's kind
game_kind       equ target_kinds
        VAR     scan_pos, 4                 ; where the search for a game has got to; 0: start
        VAR     open_path, 2
        VAR     handoff, 1
        VAR     game_a_file, 2              ; TGT1's file name within game_a
        VAR     trainer_count, 1
        VAR     ver_original, 1             ; the clash fix is off
        VAR     set_counts, KINDS           ; how many sets each kind offers
        VAR     set_choices, SLOTS          ; slot 0 colours, 1 language, 2 on the toggles: 0 off; n: its nth
        VAR     slot_kinds, SLOTS + 1       ; the SET2 kind each slot holds; [SLOTS] for the menu
        VAR     set_recs, REC * SLOTS       ; each one's next chunk
        VAR     set_crc_too, 1
        VAR     set_tag, 4                  ; a set's streams: "SEB", then its stream index
        VAR     mode_changed, 1
        VAR     mode_old_layer, 1
        VAR     mode_old_sub, 1
        VAR     out_rec, 8                  ; position, length of OUT1
        VAR     nex_rec, 8                  ; of NEX1
        VAR     sit_rec, 8                  ; and of SIT1
        VAR     src_chunk, 2
        VAR     src_left, 4
        VAR     src_handle, 1
        VAR     src_crypt, 1
        VAR     src_bad, 2                  ; message when the source runs out
        VAR     s_i, 1
        VAR     s_j, 1
        VAR     crc, 4
        VAR     want, 8                     ; the CRC and length the output must have
        VAR     out_len, 4
        VAR     zx_start, 2
        VAR     zx_end, 2
        VAR     zx_last, 2
        VAR     t_len, 2                    ; the table being walked: its length,
        VAR     t_base, 2                   ; and its pages in page_list
        VAR     t_off, 2
        VAR     t_count, 2
        VAR     t_page, 1
        VAR     t_room, 2
        VAR     cur_site, 1
        VAR     site_bank, 1
        VAR     site_off, 2
        VAR     site_len, 2
        VAR     unpack_stop, 1
        VAR     cur_bank, 1
        VAR     v1_pos, 4
        VAR     run_n, 1
        VAR     run_v, 1
        VAR     scr_left, 4                 ; what is left of the screen
        VAR     scr_chunks, 1
        VAR     scr_mask, 1
        VAR     scr_now, 1
        VAR     scr_show, 1                 ; INF1's build_screen: the game file's own screen from ENTER
        VAR     scr_at, 4                   ; where it is in the game file
        VAR     scr_dots, 1                 ; and its dots so far, 24 when the last bank is made
        VAR     scr_acc, 1                  ; 24 for each bank made, less the header's bank count per dot
        VAR     pre_done, 1                 ; the key was made during the menu: its target's index + 1
        VAR     cur_kind, 1
        VAR     ram_bank, 1                 ; OPT1's highest 16K bank
        VAR     page_goal, 1
        VAR     cur_n, 1
        VAR     cur_stream, 1
        VAR     look_page, 1                ; the patching look's page (lk_*); 0: none
        display "variables end ", /h, var_at
        assert  var_at == rc4_s, "the variables must end where the key state starts"
; Only up to the menu, or scratch until a key state is made, so these can lie in it.
        VAR     seen, 5                     ; how many of each required block
        VAR     text_len, 2
        VAR     col, 1
        VAR     pal_seen, 32                ; a bit per colour-set index
        VAR     opt_level, 1
        VAR     scr_seen, 1
        VAR     opt_flags, 1
        VAR     snap_seen, 1                ; a .z80 or .sna target
        VAR     tapes_listed, 4             ; a bit for each tape target
        VAR     tapes_served, 4             ; and for each a TAP1 names
        VAR     tap_streams, 32             ; a bit for each TAP1 stream index
        VAR     single_seen, 1              ; a target of one game file this loader reads
        VAR     set_seen, 1                 ; a target that is a set of tapes
        VAR     set_key, 8                  ; "file_K=", for a set's Kth file
        VAR     set_tab, 1 + 5 * (SET_FILES_MAX - 1) ; a set's n, then each further file's kind and length
        VAR     set_kind1, 1                ; and kind, with KIND_SET
        VAR     set_cmp, 4                  ; a name being compared: where, how long
        VAR     tg_count, 1                 ; toggles offered, at most TOGGLES_MAX
        VAR     tg_on, 1                    ; a bit for each, on
        VAR     tg_kind, TOGGLES_MAX        ; each one's kind, 3 or 4
        VAR     tg_rank, TOGGLES_MAX        ; and its place among the toggles of that kind, from 1
        VAR     tg_seen, 2                  ; how many of kind 3, and of 4, so far
        VAR     dir_h, 1                    ; the folder being scanned for the game
        VAR     opr_seen, 1                 ; OPR1: there is one,
        VAR     opr_rec, 8                  ; and its place and length
; SET3 (an option that needs more memory, with banks of its own): what the walk and the menu found.
; Copied, in this order, into the menu's page (mp_bigv), where the big part reads them after the menu.
        VAR     big_seen, 1                 ; the first SET3 this loader offers: there is one
        VAR     big_kind, 1                 ; its slot: 0 colours, 1 language
        VAR     big_top, 1                  ; its need: the highest 16K bank the game needs with it on
        VAR     big_k, 1                    ; how many banks it adds
        VAR     big_m, 1                    ; and entries in its table
        VAR     big_nlen, 1                 ; its name's length
        VAR     big_stream, 1
        VAR     big_off, 1                  ; the machine has too little memory: its line cannot be chosen
        VAR     ram_total, 1                ; NextZXOS's 8K banks of ZX memory; 255 if it would not say
        VAR     big_pos, 4                  ; its block's data, and length
        VAR     big_len, 4
BIG_VARS        equ 17
        VAR     big_count, 1                ; alternatives of its kind after the first (not copied)
        VAR     nxc_said, 1                 ; NextREG $7F as the command started (NR_LAST_PAD), up to the menu's end
vars_end        equ var_at
        assert  vars_end <= smallbuf, "the menu's variables run into the small buffer"
; These need no clearing, and lie below the stack.
var_at          =   $3F00
        VAR     psize, 4
        VAR     gsize, 4
        VAR     pos, 4
        VAR     blk_pos, 4
        VAR     blk_len, 4                  ; must follow blk_pos
        VAR     left, 4
        VAR     work32, 4
        VAR     tagbuf, 8
        VAR     nonce, 16
        VAR     tmp5, 5
        VAR     src_end_hi, 1
        VAR     base_i, 1
        VAR     base_j, 1
        VAR     set_n, 1                    ; the game is a set of this many tapes; 0: one file
        VAR     set_kinds, 1                ; a bit for each file of the set that is a .tzx
        VAR     cur_fi, 1                   ; which of them gh has open
        VAR     readable_kind, 1            ; KIND_Z80; the set's kind once a set is the game
        VAR     set_len1, 4                 ; before the menu: a set's first file's length
        VAR     text_at, 4                  ; and where its text starts in the patch
        VAR     fix_label, FIX_LABEL_MAX + 1 ; up to the menu: INF1's name for the main line; 0: "Colour clash fix"
        VAR     colours_label, COLOURS_LABEL_MAX + 1 ; and for the colours line; 0: "Enhanced colours"
        VAR     pre_step, 1                 ; the key during the menu (pre_alloc sets it): how far
        VAR     pre_page, 1                 ; its page
        VAR     pre_caller, 2               ; the caller's stack, while on the 8K's (pre_call)
        VAR     walk_tag, 1                 ; 0: walks read the file; $FF: the packed part notes the
                                            ; blocks; a tag's second byte: it walks those it noted
        VAR     no_main, 1                  ; INF1's main_line=none: the menu has no main line, the fix always on
        assert  var_at <= stack_floor, "the variables run into the stack"

; ================================================================= resident

start:  jp      start_menu                  ; all up to the menu is read over later
after_menu:
        call    load_overlay
        jp      chosen

; The rest of this command, over the code that is only used up to the menu. The
; file must be there as the first part expects, or nothing can follow.
load_overlay:
        ld      hl,ov_start
        ld      bc,ov_size
; BC bytes of this file, from where the last read left it, to HL. Short, or not ending in the
; tag, it was cut or mixed with another, and nothing can follow. A tape's parts come this way.
load_part:
        push    bc
        push    hl
        rst     $08
        db      M_GETHANDLE
        pop     hl
        pop     bc
        jr      c,.bad
        push    bc
        push    hl
        rst     $08
        db      F_READ
        pop     hl
        pop     de
        jr      c,.bad
        ex      de,hl
        or      a
        sbc     hl,bc                       ; all of it
        jr      nz,.bad
        ex      de,hl
        add     hl,bc
        ld      de,-4
        add     hl,de
        ld      de,ov_tag_want
        call    same_tag
        ret     z
.bad:   ld      hl,msg_overlay
        jp      fail_hl

; Z when A is a kind this loader reads.
kind_readable:
        ld      hl,readable_kind            ; .z80, or once a set is the game, that set's kind
        cp      (hl)
        ret     z
        cp      KIND_TAP
        ret     z
        cp      KIND_TZX
        ret     z
        cp      KIND_FILE
        ret

; ------------------------------------------------------------------ reading

; Carry when the 32 bits at HL are below BC:DE.
below32:
        ld      a,(hl)
        sub     e
        inc     hl
        ld      a,(hl)
        sbc     a,d
        inc     hl
        ld      a,(hl)
        sbc     a,c
        inc     hl
        ld      a,(hl)
        sbc     a,b
        ret

; Start a walk over the blocks.
walk_begin:
        ld      hl,FILE_HEADER
        ld      (pos),hl
        ld      hl,0
        ld      (pos+2),hl
        ret

; The next block's tag and length into tagbuf, its place into blk_pos and
; blk_len, the file at its data. Z at the end of the file. Anything that does
; not fit in the file is damage. Since 26.12.04 the packed part notes the blocks
; the bank index's walk finds, and later walks for SCR1, PAK1 or PKS1 go through
; its notes (pk_walk), as each step here is a seek and a read, about 6 ms.
walk_next:
        ld      a,(walk_tag)
        or      a
        jr      z,walk_file
        ld      ix,PK_AT+15                 ; (IX not kept)
        jp      pak_call
walk_file:
        ld      hl,psize
        ld      de,left
        call    copy4
        ld      hl,left
        ld      de,pos
        call    sub32
        ld      hl,left
        call    is_zero32
        ret     z
        ld      hl,left                     ; a tag and a length, at least
        ld      de,eight
        call    sub32
        jp      c,bad_patch
        ld      hl,pos
        call    seek_patch
        ld      hl,tagbuf
        ld      bc,8
        call    read_patch
        ld      hl,left                     ; the data must fit
        ld      de,tagbuf+4
        call    sub32
        jp      c,bad_patch
        ld      hl,pos
        ld      de,eight
        call    add32
        ld      hl,pos
        ld      de,blk_pos
        call    copy4
        ld      hl,tagbuf+4
        ld      de,blk_len
        call    copy4
        ld      hl,pos
        ld      de,tagbuf+4
        call    add32
        or      1                           ; NZ
        ret

; Up to TEXT_MAX bytes of a text block into the small buffer, text_len their count.
read_text:
        ld      hl,(blk_len+2)
        ld      a,h
        or      l
        ld      bc,TEXT_MAX
        jr      nz,.read
        ld      hl,(blk_len)
        or      a
        sbc     hl,bc
        jr      nc,.read
        ld      bc,(blk_len)
.read:  ld      (text_len),bc
        ld      a,b
        or      c
        ret     z
        ld      hl,smallbuf
        jp      read_patch

; DE: a key with its '=', zero-terminated. HL its value in the text, BC its
; length; carry when there is no such line, or it is cut off by the buffer.
text_find:
        ld      hl,smallbuf
        ld      bc,(text_len)
.line:  ld      a,b
        or      c
        scf
        ret     z
        push    de
.cmp:   ld      a,(de)
        or      a
        jr      z,.match
        ld      a,b
        or      c
        jr      z,.absent
        ld      a,(de)
        cp      (hl)
        jr      nz,.other
        inc     hl
        dec     bc
        inc     de
        jr      .cmp
.absent:
        pop     de
        scf
        ret
.other: pop     de
.skip:  ld      a,b
        or      c
        scf
        ret     z
        ld      a,(hl)
        inc     hl
        dec     bc
        cp      10
        jr      nz,.skip
        jr      .line
.match: pop     de
        push    hl
        ld      de,0
.value: ld      a,b
        or      c
        jr      z,.cut
        ld      a,(hl)
        cp      10
        jr      z,.found
        inc     hl
        inc     de
        dec     bc
        jr      .value
.cut:   pop     hl
        scf
        ret
.found: pop     hl
        ld      b,d
        ld      c,e
        or      a
        ret

; A target's fixed part into the small buffer, and its length taken off blk_len, so
; that the text comes next. Too short is damage.
target_fixed:
        ld      hl,blk_len
        ld      bc,0
        ld      de,TARGET_FIXED
        call    below32
        jp      c,bad_patch
        ld      hl,smallbuf
        ld      bc,TARGET_FIXED
        call    read_patch
        ld      hl,blk_len
        ld      de,target_size
        jp      sub32

; The next target in the file, from scan_pos: game_a its path. Carry when it is a
; kind this loader cannot read. They were all checked before this.
target_name:
        ld      hl,scan_pos
        ld      de,pos
        call    copy4
        ld      hl,scan_pos
        call    is_zero32
        call    z,walk_begin
.next:  call    walk_next
        jp      z,bad_patch
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.next
        ld      hl,pos
        ld      de,scan_pos
        call    copy4
        call    target_fixed
        ld      a,(smallbuf+1)
        call    kind_readable
        scf
        ret     nz
        call    read_text
        ld      de,key_file
        call    text_find
        jp      c,bad_patch
        call    build_game_a
        or      a
        ret

; The file at the (cur_n)th set of kind (cur_kind) this loader can apply, from 1, past its
; fixed part: tagbuf holds that, blk_pos and blk_len its name and stream.
find_set:
        call    walk_begin
.next:  call    walk_next
        jp      z,bad_patch
        ld      de,magic_set2
        call    tag_is
        jr      nz,.next
        ld      hl,tagbuf
        ld      bc,SET_FIXED
        call    read_patch
        ld      a,(tagbuf+3)
        cp      BASE_SPRITE
        jr      nz,.next
        ld      a,(cur_kind)            ; the kind that slot holds
        ld      hl,slot_kinds
        add     a,l
        ld      l,a
        ld      a,(hl)
        ld      hl,tagbuf+1
        cp      (hl)
        jr      nz,.next
        ld      hl,cur_n
        dec     (hl)
        jr      nz,.next
        ld      a,(tagbuf)
        ld      (cur_stream),a
        ret

; Open the next file that could be the game: each target's name, then the patch's own
; with .z80. One that is not there is passed over, as is one no target has the length
; of, which is noted. One that is an output name is refused. Carry when none is left.
next_game:
.again: ld      a,(game_which)
        ld      hl,target_count
        cp      (hl)
        jr      c,.listed
        scf
        ret     nz                          ; past the patch's own
        inc     a
        ld      (game_which),a
        ld      hl,game_b
        ld      a,(hl)
        or      a
        jr      nz,.have
        scf
        ret
.listed:
        inc     a
        ld      (game_which),a
        call    target_name
        jr      c,.again
        ld      hl,game_a
.have:  ld      (open_path),hl
        call    try_open
        jr      c,.again
        ld      hl,(open_path)
        call    check_alias
        call    length_wanted
        ret     z                           ; carry clear from the compare
        ld      a,1
        ld      (seen_wrong),a
        ld      hl,gh
        call    close_at
        call    after_os
        jr      .again

; Z, carry clear, when a target this loader reads has the game's length.
length_wanted:
        call    walk_begin
.next:  call    walk_next
        jr      z,.none
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.next
        ld      hl,tagbuf
        ld      bc,6
        call    read_patch
        ld      a,(tagbuf+1)
        call    kind_readable
        jr      nz,.next
        ld      hl,tagbuf+2
        ld      de,gsize
        call    same_tag
        jr      nz,.next
        xor     a
        ret
.none:  or      1
        ret

; No file was the game: say which is needed, from the first target this loader reads.
refuse_game:
        ld      hl,0
        ld      (scan_pos),hl
        ld      (scan_pos+2),hl
.find:  call    target_name
        jr      c,.find
        ld      a,1
        ld      (need_name),a
; Every refusal of the game file ends here: the known-dumps part (REJ1), read over whatever part
; is in, as it never goes back to it. It names a known dump's fault if one is in the patch's folder,
; and otherwise refuses as before: "Wrong game file" if seen_wrong, else "Game not beside the patch".
rej_go: rst     $08
        db      M_GETHANDLE
        ld      hl,file_rej_at
        call    seek_file
        ld      hl,z80_part_at
        ld      bc,rej_size
        call    load_part
        jp      z80_part_at
file_rej_at:    dd FILE_REJ_AT

; An input must not be one of the two names this command writes, or making the output
; would destroy it. NextZXOS resolves the file's folder for us, F_GETCWD with A=$FF
; giving "C:/TMP/" for /tmp/x, c:\tmp\x, tmp/x from the root or x from /tmp, whatever
; the case or any ".." (found by trying it). The name itself is compared without regard
; to case, as FAT is, and to dots and spaces at its end, which FAT drops. A folder it cannot
; resolve is refused too, as nothing then says the file is safe. HL: the file's path.
check_alias:
        push    hl
        xor     a
        ld      (smallbuf+1),a
        ld      d,h
        ld      e,l
        ld      hl,smallbuf
        ld      a,$ff
        rst     $08
        db      F_GETCWD
        call    after_os
        pop     hl
        ld      a,(smallbuf+1)
        cp      ':'
        jr      nz,.refuse
        ld      a,(smallbuf+2)
        cp      '/'
        jr      nz,.refuse
        push    hl
        ld      hl,smallbuf
        ld      de,str_tmp
        call    same_name
        pop     hl
        ret     nz                          ; not the output's folder
        call    name_in
        push    hl
        ld      de,nex_out_name+5
        call    same_name
        pop     hl
        jr      z,.refuse
        ld      de,z80_out_name+5
        call    same_name
        ret     nz
.refuse:
        ld      hl,msg_alias
        jp      fail_hl

; Z when the string at HL is the capitals at DE, whatever the case, then dots or spaces.
same_name:
.c:     ld      a,(de)
        or      a
        jr      z,.end
        cp      (hl)
        jr      z,.ok
        or      $20
        cp      (hl)
        ret     nz
.ok:    inc     hl
        inc     de
        jr      .c
.end:   ld      a,(hl)
        inc     hl
        or      a
        ret     z
        cp      '.'
        jr      z,.end
        cp      ' '
        jr      z,.end
        ret

; HL = where the patch's name starts after its folder.
name_start:
        ld      hl,patch_path
; HL = where the name in the path at HL starts.
name_in:
        ld      d,h
        ld      e,l
.c:     ld      a,(hl)
        or      a
        jr      z,.end
        inc     hl
        cp      '/'
        jr      z,.mark
        cp      92
        jr      z,.mark
        cp      ':'
        jr      nz,.c
.mark:  ld      d,h
        ld      e,l
        jr      .c
.end:   ex      de,hl
        ret

; game_a: the patch's folder, then TGT1's file (HL, BC long). That it does not fit is
; a refusal: a name cut short could be another file.
build_game_a:
        push    hl
        push    bc
        call    name_start
        ld      de,patch_path
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l                         ; BC = the folder's length (<255)
        ld      hl,patch_path
        ld      de,game_a
        ld      a,b
        or      c
        jr      z,.none
        ldir
.none:  ld      (game_a_file),de
        pop     bc
        pop     hl
        ld      a,low (game_a + PATH_SIZE - 1)      ; room left, the zero apart
        sub     e
        cp      c
        jr      c,.long
        ldir
        xor     a
        ld      (de),a
        ret
.long:  ld      hl,msg_long
        jp      fail_hl

; IX = the entry of trainer A (from 0). BC kept.
trainer_entry:
        ld      e,a
        add     a,a
        add     a,a
        add     a,a
        sub     e
        ld      e,a
        ld      d,0
        ld      ix,trainer_table
        add     ix,de
        ret

; Z when the tag in tagbuf is the one at DE. Keeps BC.
tag_is: ld      hl,tagbuf
same_tag:
        push    bc
        ld      b,4
.byte:  ld      a,(de)
        cp      (hl)
        jr      nz,.end
        inc     hl
        inc     de
        djnz    .byte
.end:   pop     bc
        ret

bad_patch:
        ld      hl,msg_damaged
        jp      fail_hl

; Seek the patch file to the position at HL.
seek_patch:
        ld      a,(ph)
; Seek the file A to the 32-bit position at HL. A failure is a read error.
seek_file:
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        ld      l,0
        rst     $08
        db      F_SEEK
        jr      c,bad_patch
after_os:
        ld      a,(mapped)
        or      a
        ret     z
        di
        jp      look_end                    ; each call to NextZXOS a step for the patching look

; Exactly BC bytes from the patch to HL.
read_patch:
        ld      a,(ph)
        ld      de,msg_damaged
        jr      read_exact

; Exactly BC bytes from the game to HL.
read_game:
        ld      a,(gh)
        ld      de,msg_game_bad
; Exactly BC bytes from file A to HL; otherwise the message at DE.
read_exact:
        push    de
        push    bc
        rst     $08
        db      F_READ
        pop     de
        jr      c,.bad
        ld      a,b
        cp      d
        jr      nz,.bad
        ld      a,c
        cp      e
        jr      nz,.bad
        pop     de
        jr      after_os
.bad:   pop     hl
        jp      fail_hl

; Open HL for reading, as the game. Carry when it cannot be.
try_open:
        ld      a,'*'
        ld      b,FA_READ
        rst     $08
        db      F_OPEN
        ret     c
        ld      (gh),a
        ld      hl,statbuf
        rst     $08
        db      F_FSTAT
        ld      hl,msg_game_bad
        jp      c,fail_hl
        ld      hl,statbuf+7
        ld      de,gsize
        call    copy4
        or      a
        ret

; Print the zero-terminated string at HL, counting columns.
put_z:  ld      a,(hl)
        or      a
        ret     z
        push    hl
        call    put
        pop     hl
        inc     hl
        jr      put_z

put:    ld      hl,col
        inc     (hl)
        rst     $10
        ret

mode_off:
        ld      a,(mode_changed)
        or      a
        ret     z
        xor     a
        ld      (mode_changed),a
        ld      a,(mode_old_sub)
        ld      c,a
        ld      a,(mode_old_layer)
        ld      b,a
        ld      a,1
        call    call_mode
        ld      a,14                        ; the window, which the menu drew over
        rst     $10
        ret

call_mode_bc0:
        ld      bc,0
call_mode:
        exx
        ld      de,IDE_MODE
p3dos:  ld      c,7
        rst     $08
        db      M_P3DOS
        ret
; IDE_BANK through M_P3DOS: HL the reason, E the page to free, as M_P3DOS takes them in the other set.
ide_bank:
        exx
        ld      de,IDE_BANK
        jr      p3dos

; The three slots from the three bytes at HL.
map3:   ld      a,NR_MMU3
.slot:  ld      e,(hl)
        inc     hl
        push    af
        call    nr_write
        pop     af
        inc     a
        cp      NR_MMU5 + 1
        jr      nz,.slot
        ret

unmap:  ld      a,(mapped)
        or      a
        ret     z
        xor     a
        ld      (mapped),a
        ld      hl,mmu3
        jr      map3

; Close the file whose handle is at HL, if it is open.
close_at:
        ld      a,(hl)
        or      a
        ret     z
        ld      (hl),0
        rst     $08
        db      F_CLOSE
        ret

; Close everything, delete an unfinished output, free the pages, put the
; display and speed back.
finish: call    look_end                    ; the patching look's sprites put away, its page freed
        ld      hl,gh
        call    close_at
        ld      hl,ph
        call    close_at
        ld      hl,oh
        call    close_at
        ld      a,(oh_done)
        or      a
        jr      nz,.keep
        ld      hl,(out_name)
        ld      a,h
        or      l
        call    nz,.unlink
.keep:  ld      a,(game_kind)               ; the plain tape made of a packed file, closed by now
        cp      KIND_MADE
        ld      hl,game_a
        call    z,.unlink
.pages: ld      a,(page_count)
        or      a
        jr      z,.free_done
        dec     a
        ld      (page_count),a
        ld      e,a
        ld      d,0
        ld      hl,all_pages
        add     hl,de
        ld      e,(hl)
        ld      d,0
        ld      hl,BANK_FREE
        call    ide_bank
        jr      .pages
.unlink:
        ld      a,'$'
        rst     $08
        db      F_UNLINK
        ret
.free_done:
        call    mode_off
        ld      a,(speed)
        or      a
        ret     z
        and     3
        ld      e,a
        ld      a,NR_SPEED
        jr      nr_write

; Errors: HL is the message, whose last character has bit 7 set. Any state.
fail_de:
        ex      de,hl
fail_hl:
        ld      (msg_ptr),hl
        di
        call    unmap
        ld      sp,(entry_sp)
        call    finish
        ld      a,(need_name)
        or      a
        jr      z,.plain
        ld      hl,msg_needs
        call    print
        ld      hl,(game_a_file)
        call    put_z
        ld      a,13
        rst     $10
.plain: ld      a,(interrupts)
        or      a
        jr      z,.di
        ei
.di:    ld      hl,(msg_ptr)
        xor     a
        scf
        ret

; Print a message whose last character has bit 7 set.
print:  ld      a,(hl)
        push    hl
        and     $7f
        rst     $10
        pop     hl
        bit     7,(hl)
        inc     hl
        jr      z,print
        ret

; ------------------------------------------------------------------ NextREG

nr_write:
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        out     (c),e
        ret

; ------------------------------------------------------------ arithmetic

; (HL) += (DE), 32 bits.
add32:  ld      b,4
        or      a
.byte:  ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .byte
        ret

; (HL) -= (DE), 32 bits; carry when it went below zero.
sub32:  ld      b,4
        or      a
.byte:  ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .byte
        ret

; Four bytes from HL to DE.
copy4:  ld      bc,4
        ldir
        ret

; Z when the 32 bits at HL are 0.
is_zero32:
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        ret

first_tags:
magic_opt1:     db "OPT1"
magic_inf1:     db "INF1"
magic_out1:     db "OUT1"
magic_nex1:     db "NEX1"
magic_sit1:     db "SIT1"
magic_tgt1:     db "TGT1"
magic_set2:     db "SET2"
ov_tag_want:    db "NXQ1"
key_file:       db "file=",0
str_tmp:        db "C:/TMP/",0
nex_out_name:   db "/tmp/NEXCLASH.NEX",0
z80_out_name:   db "/tmp/NEXCLASH.Z80",0
eight:          dd 8
target_size:    dd TARGET_FIXED
msg_no_os:      db "Needs NextZXO", 'S' | $80
msg_damaged:    db "Patch damaged: get it agai", 'n' | $80
msg_no_game:    db "Game not beside the patc", 'h' | $80
msg_needs:      db "Needs this game file:",13 | $80
msg_game_bad:   db "Game file is damage", 'd' | $80
msg_long:       db "File name too lon", 'g' | $80
msg_alias:      db "Input has the /tmp output's nam", 'e' | $80
msg_overlay:    db ".nxcload cut or mixed: recopy i", 't' | $80
msg_level:      db "Needs a .nxcload after "     ; 31 characters with the date, as NextZXOS shows no more than 32
                dc LOADER_DATE

ov_start_at:

; ================================================ only up to the menu

        ret                                 ; look_end, as the overlay has it here: no look before the menu

; Everything before the menu, on the caller's stack and paging.
start_menu:
        ld      a,i                         ; P/V = IFF2: were interrupts on?
        ld      a,0
        jp      po,.di
        inc     a
.di:    push    af
        push    hl
        ld      hl,vars
        ld      de,vars+1
        ld      bc,vars_end - vars - 1
        ld      (hl),0
        ldir
        pop     hl
        pop     af
        ld      (interrupts),a
        ld      (entry_sp),sp
        xor     a                           ; one game file, until a set is found
        ld      (set_n),a
        ld      (walk_tag),a                ; walks read the file
        ld      a,KIND_Z80
        ld      (readable_kind),a
        ld      a,1                         ; slot 0 colours, slot 1 language, until the menu says
        ld      (slot_kinds),a              ; (HL is the argument line: kept)
        inc     a
        ld      (slot_kinds+1),a
        ld      a,h
        or      l
        jp      z,usage
        call    parse_name
        jp      c,usage

        rst     $08
        db      M_DOSVERSION
        ld      hl,msg_no_os
        jp      c,fail_hl
        or      a
        jp      nz,fail_hl

        ld      a,NR_SPEED                  ; 28 MHz while it works
        call    nr_read
        and     3
        or      $80
        ld      (speed),a
        ld      a,NR_SPEED
        ld      e,3
        call    nr_write
        ld      a,NR_LAST_PAD               ; NXC Games' word (the menu's BREAK, pad_first), taken: $FF put back
        call    nr_read
        ld      (nxc_said),a
        ld      a,$ff
        out     (c),a
        ld      hl,mmu3
        ld      b,3
        ld      a,NR_MMU3
.mmu:   push    bc
        push    af
        call    nr_read
        ld      (hl),a
        inc     hl
        pop     af
        inc     a
        pop     bc
        djnz    .mmu

        ld      a,'*'
        ld      hl,patch_path
        ld      b,FA_READ
        rst     $08
        db      F_OPEN
        ld      hl,msg_no_patch
        jp      c,fail_hl
        ld      (ph),a
        ld      hl,patch_path               ; never read what would be written over
        call    check_alias
        ld      a,(ph)
        ld      hl,statbuf
        rst     $08
        db      F_FSTAT
        jp      c,bad_patch
        ld      hl,statbuf+7
        ld      de,psize
        call    copy4

        call    read_header
        call    walk_first
        call    menu_page                   ; before the path changes (build_game_b, set_list)
        call    build_game_b
        call    next_game
        call    c,scan_game
        call    c,set_game
        call    menu
        jp      after_menu

; 38 bytes: magic, version, flags, nonce, check. Flags must be 0: this reader knows of none.
read_header:
        ld      bc,0
        ld      de,FILE_HEADER
        ld      hl,psize
        call    below32
        ld      hl,msg_not_patch
        jp      c,fail_hl
        ld      hl,smallbuf
        ld      bc,FILE_HEADER
        call    read_patch
        ld      hl,smallbuf
        ld      de,magic_nxc1
        call    same_tag
        ld      hl,msg_not_patch
        jp      nz,fail_hl
        ld      a,(smallbuf+4)
        cp      1
        jp      nz,fail_hl
        ld      a,(smallbuf+5)
        or      a
        jp      nz,fail_hl
        ld      hl,smallbuf+6
        ld      de,nonce
        ld      bc,16
        ldir
        ret

; Every block before the menu: the required ones once each, OPT1's level, each
; target's shape and name, INF1's text, the trainers and the sets' shape.
walk_first:
        call    walk_begin
.next:  call    walk_next
        jp      z,.end
        ld      de,first_tags
        ld      hl,seen
        ld      b,5
.tag:   push    hl
        push    de
        call    tag_is
        pop     de
        pop     hl
        jr      z,.known
        inc     hl
        inc     de
        inc     de
        inc     de
        inc     de
        djnz    .tag
        ld      de,magic_tgt1
        call    tag_is
        call    z,first_tgt1
        ld      de,magic_trn1
        call    tag_is
        call    z,note_trainer
        ld      de,magic_set2
        call    tag_is
        call    z,note_set
        ld      de,magic_set3
        call    tag_is
        call    z,note_big
        ld      de,magic_tap1_p
        call    tag_is
        call    z,note_tape
        ld      de,magic_opr1
        call    tag_is
        call    z,note_rules
        ld      de,magic_scr1_p
        call    tag_is
        jr      nz,.next
        ld      a,1
        ld      (scr_seen),a
        jr      .next
.known: ld      a,(hl)                      ; a second one is damage, whatever follows
        or      a
        jp      nz,bad_patch
        inc     (hl)
        ld      a,b                         ; 5 for the first
        ld      hl,.next
        push    hl
        cp      5
        jp      z,first_opt1
        cp      4
        jp      z,first_inf1
        ld      de,out_rec
        cp      3
        jp      z,first_out1
        ld      de,nex_rec
        cp      2
        jr      z,.rec
        ld      de,sit_rec
.rec:   ld      hl,blk_pos
        ld      bc,8
        ldir
        ret
.end:   ld      hl,seen
        ld      b,5
.req:   ld      a,(hl)
        or      a
        jp      z,bad_patch
        inc     hl
        djnz    .req
        ld      a,(target_count)
        or      a
        jp      z,bad_patch
        ld      a,(scr_seen)                ; a screen must say level 2, or a level 1
        or      a                           ; loader would write a wrong file
        jr      z,.level_ok
        ld      a,(opt_level)
        cp      2
        jp      c,bad_patch
.level_ok:
        call    big_line
        ld      b,10                        ; ten lines have keys: each kind, each toggle, the fix if there
                                            ; is one (known only in the menu: nb_menu takes a trainer back),
        ld      a,(set_counts)              ; and trainers in what is left
        or      a
        jr      z,.k1
        dec     b
.k1:    ld      a,(set_counts+1)
        or      a
        jr      z,.k2
        dec     b
.k2:    ld      a,(tg_count)
        neg
        add     a,b
        ld      b,a
        ld      a,(trainer_count)
        cp      b
        jr      c,.lines
        ld      a,b
        ld      (trainer_count),a
.lines: ld      hl,tapes_listed             ; every tape target in exactly one TAP1
        ld      de,tapes_served
        call    same_tag
        jp      nz,bad_patch
        ld      hl,tapes_listed             ; only tapes: OPT1 must say so
        call    is_zero32
        jr      z,.flag_ok
        ld      a,(snap_seen)
        or      a
        jr      nz,.flag_ok
        ld      a,(opt_flags)
        and     OPT_TAPE
        jp      z,bad_patch
.flag_ok:
        ld      a,(set_seen)                ; only sets: OPT1 must say that too
        or      a
        jr      z,.sets_ok
        ld      a,(single_seen)
        or      a
        jr      nz,.sets_ok
        ld      a,(opt_flags)
        and     OPT_TAPE_SET
        jp      z,bad_patch
.sets_ok:
        ld      a,(opr_seen)                ; OPT1's rules flag only with an OPR1
        or      a
        jr      nz,.opr_ok
        ld      a,(opt_flags)
        and     OPT_RULES
        jp      nz,bad_patch
.opr_ok:
        ld      a,(target_kinds)            ; targets, and none this loader can read
        or      a
        ret     nz
        jp      level_fail

; OPR1: once. Its place is kept for the menu, which reads and checks it.
note_rules:
        ld      hl,opr_seen
        ld      a,(hl)
        or      a
        jp      nz,bad_patch
        inc     (hl)
        ld      hl,blk_pos
        ld      de,opr_rec
        ld      bc,8
        ldir
        ret

; A TAP1's clear head: its stream index unique, 1 to 32 targets, each named once, and a table
; after them. Whether each is a tape target is known at the end.
note_tape:
        ld      hl,blk_len
        ld      bc,0
        ld      de,TAPE_FIXED + 1
        call    below32
        jp      c,bad_patch
        ld      hl,smallbuf
        ld      bc,TAPE_FIXED
        call    read_patch
        ld      a,(smallbuf)
        ld      hl,tap_streams
        call    bit_at
        ld      c,a
        and     (hl)
        jp      nz,bad_patch
        ld      a,c
        or      (hl)
        ld      (hl),a
        ld      a,(smallbuf+1)
        dec     a
        cp      32
        jp      nc,bad_patch
        inc     a
        ld      c,a
        ld      b,0
        push    bc
        inc     bc                          ; the targets, and a table
        inc     bc
        inc     bc
        ld      d,b
        ld      e,c
        ld      bc,0
        ld      hl,blk_len
        call    below32
        jp      c,bad_patch
        pop     bc
        ld      hl,smallbuf
        push    bc
        call    read_patch
        pop     bc
        ld      b,c
        ld      de,smallbuf
.t:     ld      a,(de)
        inc     de
        cp      32
        jp      nc,bad_patch
        ld      hl,tapes_served
        call    bit_at
        ld      c,a
        and     (hl)
        jp      nz,bad_patch
        ld      a,c
        or      (hl)
        ld      (hl),a
        djnz    .t
        ret

; HL at the byte of the bitmap at HL that holds bit A, and A that bit. Keeps B, DE.
bit_at: push    bc
        ld      c,a
        rrca
        rrca
        rrca
        and     31
        add     a,l
        ld      l,a
        ld      a,0
        adc     a,h
        ld      h,a
        ld      a,c
        and     7
        ld      b,a
        inc     b
        ld      a,$80
.r:     rlca
        djnz    .r
        pop     bc
        ret
; ------------------------------------------------------------ sets of tapes (before the menu)

; A set's head, after its fixed part: n, 2 to SET_FILES_MAX, then each further file's kind (a
; tape) and length, into set_tab; the first file's kind (in A, with KIND_SET) must be a tape too.
; Its length is taken off blk_len, so that the text comes next. Anything else is damage.
set_head:
        ld      (set_kind1),a
        and     $7f
        call    is_tape_kind
        ld      hl,smallbuf+2
        ld      de,set_len1
        call    copy4
        ld      hl,blk_len                  ; n, at least
        ld      bc,0
        ld      de,1
        call    below32
        jp      c,bad_patch
        ld      hl,set_tab
        ld      bc,1
        call    read_patch
        ld      a,(set_tab)
        sub     2
        cp      SET_FILES_MAX - 1
        jp      nc,bad_patch
        inc     a                           ; n - 1
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        ld      c,a                         ; 5(n - 1)
        ld      b,0
        push    bc
        ld      d,b
        ld      e,c
        inc     de
        ld      hl,blk_len
        push    de
        ld      bc,0
        call    below32
        jp      c,bad_patch
        pop     de
        ld      hl,work32
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        xor     a
        ld      (hl),a
        inc     hl
        ld      (hl),a
        ld      hl,blk_len
        ld      de,work32
        call    sub32
        pop     bc
        ld      hl,set_tab+1
        push    bc
        call    read_patch
        pop     bc
        ld      a,(set_tab)
        dec     a
        ld      b,a
        ld      hl,set_tab+1
.k:     ld      a,(hl)
        call    is_tape_kind
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        djnz    .k
        ret

; A kind of tape, 3 or 4, or damage.
is_tape_kind:
        cp      KIND_TAP
        jp      c,bad_patch
        cp      KIND_TZX + 1
        jp      nc,bad_patch
        ret

; DE at the key for file K (A, from 2) of a set: "file_K=".
set_key_for:
        ld      hl,set_key
        ld      de,key_file
        ld      bc,4
        ex      de,hl
        ldir
        ex      de,hl
        ld      (hl),'_'
        inc     hl
        add     a,'0'
        ld      (hl),a
        inc     hl
        ld      (hl),'='
        inc     hl
        ld      (hl),0
        ld      de,set_key
        ret

; Each further file of a set, named in its text (as read): a name as file's, no two alike
; whatever the case. Nothing for one file.
set_names:
        ld      a,(set_tab)
        or      a
        ret     z
        ld      b,a
        ld      a,2
.f:     push    af
        push    bc
        call    set_key_for
        call    text_find
        jp      c,bad_patch
        push    hl
        push    bc
        call    check_name
        pop     bc
        pop     hl
        pop     de                          ; D: files left, E: unused
        pop     af
        push    af
        push    de
        call    name_twice                  ; against file and each before it
        pop     bc
        pop     af
        inc     a
        cp      b
        jr      c,.f
        jr      z,.f
        ret

; HL, BC: the name of file A (from 2). Damage if file or file_2 .. file_(A-1) is the same name.
name_twice:
        ld      (set_cmp),hl
        ld      (set_cmp+2),bc
        dec     a
        ld      b,a                         ; how many before it
.e:     push    bc
        ld      a,b
        ld      de,key_file
        cp      1
        call    nz,set_key_for
        call    text_find
        jp      c,bad_patch
        ld      a,(set_cmp+2)           ; lengths: below 128, so one byte says it
        cp      c
        jr      nz,.diff
        ld      de,(set_cmp)
.c:     ld      a,(de)
        call    lower
        ld      (set_cmp+3),a               ; the length's high byte is 0: names are short
        ld      a,(hl)
        call    lower
        push    hl
        ld      hl,set_cmp+3
        cp      (hl)
        pop     hl
        jr      nz,.diff
        inc     hl
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,.c
        jp      bad_patch
.diff:  pop     bc
        djnz    .e
        ret

lower:  cp      'A'
        ret     c
        cp      'Z' + 1
        ret     nc
        or      $20
        ret

; Seek the patch to the set's text and read it again: opening a file uses the small buffer.
set_text:
        ld      hl,text_at
        call    seek_patch
        jp      read_text

; No target of one file had its file there. Try each set: its first file there, with its length,
; then every other with its own; the first that is all there is the game, its first file left
; open as gh. Without sets, as before. A set's further file missing or of another length is
; refused, naming it; no set's first file there is refused as for one file, naming the first set's.
set_game:
        ld      a,(set_seen)
        or      a
        jp      z,refuse_game
        call    walk_begin
.next:  call    walk_next
        jp      z,.none
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.next
        ld      hl,pos                      ; where the walk goes on from
        ld      de,scan_pos
        call    copy4
        call    target_fixed
        ld      a,(smallbuf+1)
        bit     7,a
        jp      z,.again
        call    set_head
        ld      hl,blk_pos                  ; the text: after the fixed part and the head
        ld      de,text_at
        call    copy4
        ld      a,(set_tab)
        dec     a
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        add     a,TARGET_FIXED + 1
        ld      hl,work32
        ld      (hl),a
        inc     hl
        xor     a
        ld      (hl),a
        inc     hl
        ld      (hl),a
        inc     hl
        ld      (hl),a
        ld      hl,text_at
        ld      de,work32
        call    add32
        ld      de,key_file                 ; its first file
        call    set_open
        jr      c,.again
        ld      hl,gsize
        ld      de,set_len1
        call    same_tag
        jr      z,.first
        ld      a,1
        ld      (seen_wrong),a
        ld      hl,gh
        call    close_at
        jr      .again
.first: ld      hl,gh
        call    close_at
        ld      a,(set_tab)                 ; each other file: there, with its length
        ld      b,a
        dec     b
        ld      a,2
        ld      hl,set_tab+2
.f:     push    af
        push    bc
        push    hl
        call    set_key_for
        call    set_open
        ld      a,1
        ld      (need_name),a
        ld      hl,msg_no_game
        jp      c,fail_hl
        pop     hl
        push    hl
        ld      de,gsize
        call    same_tag
        jr      z,.same
        ld      a,1
        ld      (seen_wrong),a
        jp      rej_go
.same:  xor     a
        ld      (need_name),a
        ld      hl,gh
        call    close_at
        pop     hl
        ld      de,5
        add     hl,de
        pop     bc
        pop     af
        inc     a
        djnz    .f
        jr      .found
.again: ld      hl,scan_pos
        ld      de,pos
        call    copy4
        jp      .next
.found: ld      a,(set_tab)                 ; the game: its kinds, and the names after the menu
        ld      (set_n),a
        ld      b,a
        dec     b
        ld      hl,set_tab+1
        ld      c,0
        ld      d,2                         ; bit for file 1
.kb:    ld      a,(hl)
        cp      KIND_TZX
        jr      nz,.kt
        ld      a,c
        or      d
        ld      c,a
.kt:    sla     d
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        djnz    .kb
        ld      a,(set_kind1)
        and     $7f
        cp      KIND_TZX
        jr      nz,.k0
        set     0,c
.k0:    ld      a,c
        ld      (set_kinds),a
        xor     a
        ld      (cur_fi),a
        call    set_list                    ; the names, over patch_path
        ld      de,key_file                 ; and the first file open again, as the game
        call    set_open_listed
        ld      a,(set_kind1)               ; from now on that set's kind is one this loader reads
        ld      (readable_kind),a
        or      a
        ret
.none:  ld      a,(single_seen)             ; no set there: as for one file, or naming the first set's
        or      a
        jp      nz,refuse_game
        call    walk_begin
.n1:    call    walk_next
        jp      z,bad_patch
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.n1
        call    target_fixed
        ld      a,(smallbuf+1)
        call    set_head
        call    read_text
        ld      de,key_file
        call    text_find
        call    build_game_a
        ld      a,1
        ld      (need_name),a
        jp      rej_go

; No file under a name the patch gives, nor its own with .z80, has a listed length: then any file in
; the patch's folder with the length of a target of one file this loader reads, the first in the
; folder's own order, opened by its 8.3 name, which every FAT file has and which always fits in a
; directory entry of 22 bytes. A file found so is the game only if it unlocks the patch, as any other
; is: game_which says it was found this way, so that it is checked even with the clash fix off and no
; trainer, and so that nothing is tried after it. The lengths are first put in game_a, free until
; then, so that the folder is read without going back to the patch for each entry. A file that
; is an output's name is refused, as one under a listed name is. Carry when there is none.
SCANNED_Z80     equ $ff
SCANNED_TAPE    equ $fe
SCAN_ENTRY      equ 5                       ; a target's kind, then its length
scan_game:
        ld      hl,str_dot                  ; the folder: "x/." becomes "x", "/." and "C:/." stay
        ld      bc,1                        ; the root, as "/" and "C:/"; no folder is "."
        call    build_game_a
        ld      hl,(game_a_file)
        ld      de,game_a
        or      a
        sbc     hl,de
        jr      z,.open
        add     hl,de
        dec     hl
        ld      a,(hl)
        cp      '/'
        jr      z,.slash
        cp      92
        jr      nz,.open
.slash: ex      de,hl                       ; DE at the slash
        ld      hl,game_a
        or      a
        sbc     hl,de
        jr      z,.root
        dec     de
        ld      a,(de)
        inc     de
        cp      ':'
        jr      z,.root
        xor     a
        ld      (de),a
        jr      .open
.root:  ld      hl,(game_a_file)
        ld      (hl),0
.open:  ld      a,'*'
        ld      hl,game_a
        ld      b,0                         ; 8.3 names only
        rst     $08
        db      F_OPENDIR
        ret     c                           ; no folder to read: none
        ld      (dir_h),a
        call    walk_begin                  ; the lengths, into game_a
        ld      de,game_a
.tl:    push    de
        call    walk_next
        pop     de
        jr      z,.tend
        push    de
        ld      de,magic_tgt1
        call    tag_is
        pop     de
        jr      nz,.tl
        push    de
        ld      hl,tagbuf
        ld      bc,6
        call    read_patch
        pop     de
        ld      a,(tagbuf+1)
        push    de
        call    kind_readable
        pop     de
        jr      nz,.tl
        ld      hl,tagbuf+1
        ld      bc,SCAN_ENTRY
        ldir
        jr      .tl
.tend:  xor     a                           ; ended by a kind of 0
        ld      (de),a
.entry: ld      a,(dir_h)
        ld      hl,smallbuf
        rst     $08
        db      F_READDIR
        jr      c,.none
        or      a
        jr      z,.none
        ld      a,(smallbuf)
        and     $18                         ; a folder, or the volume's label
        jr      nz,.entry
        ld      hl,smallbuf + 1
        xor     a
        ld      bc,32
        cpir                                ; past the name, then its time and date
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        ex      de,hl                       ; DE at its length
        ld      hl,game_a
.match: ld      a,(hl)
        or      a
        jr      z,.entry                    ; no target has it
        inc     hl
        push    hl
        push    de
        ex      de,hl
        call    same_tag
        pop     de
        pop     hl
        jr      z,.found
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        jr      .match
.found: dec     hl
        ld      a,(hl)
        cp      KIND_TAP
        ld      a,SCANNED_Z80
        jr      c,.z80
        dec     a
.z80:   push    af
        ld      hl,dir_h
        call    close_at
        ld      hl,smallbuf + 1             ; game_a: the folder, then the 8.3 name
        push    hl
        xor     a
        ld      bc,32
        cpir
        pop     de
        or      a
        sbc     hl,de
        dec     hl
        ld      b,h
        ld      c,l
        ex      de,hl
        call    build_game_a
        ld      hl,game_a
        call    try_open
        pop     de
        ret     c
        ld      a,d
        ld      (game_which),a
        ld      hl,game_a
        call    check_alias
        or      a
        ret
.none:  ld      hl,dir_h
        call    close_at
        scf
        ret

; The set's file named by the key at DE, beside the patch: open as gh, its length in gsize, and
; never an output's name. Carry when it is not there.
set_open:
        push    de
        call    set_text
        pop     de
        call    text_find
        jp      c,bad_patch
        call    build_game_a
        ld      hl,game_a
        call    try_open
        ret     c
        ld      hl,game_a
        call    check_alias
        or      a
        ret

; The first file again, from the names now in patch_path (the folder is still in game_a).
set_open_listed:
        ld      hl,patch_path
        ld      de,(game_a_file)
.c:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.c
        ld      hl,game_a
        call    try_open
        ld      hl,msg_no_game
        jp      c,fail_hl
        ret

; Every name of the set, each ended by a zero, over patch_path (no longer needed once the files
; are found): what opens them after the menu. Too long for it is refused, as a long path is.
set_list:
        ld      de,patch_path
        ld      a,1
.n:     push    af
        push    de
        ld      de,key_file
        cp      1
        call    nz,set_key_for
        push    de
        call    set_text
        pop     de
        call    text_find
        pop     de
        push    hl
        ld      hl,patch_path + PATH_SIZE - 1
        or      a
        sbc     hl,de
        sbc     hl,bc
        pop     hl
        jr      c,.long
        ldir
        xor     a
        ld      (de),a
        inc     de
        pop     af
        inc     a
        ld      hl,set_tab
        cp      (hl)
        jr      c,.n
        jr      z,.n
        ret
.long:  ld      hl,msg_long
        jp      fail_hl

; Exactly 3 bytes: a level this loader has, no flags, the highest 16K bank needed.
first_opt1:
        ld      hl,blk_len
        ld      de,opt_size
        call    same_tag
        jp      nz,bad_patch
        ld      hl,smallbuf
        ld      bc,3
        call    read_patch
        ld      a,(smallbuf+2)
        cp      112
        jp      nc,bad_patch
        ld      (ram_bank),a
        ld      a,(smallbuf+1)
        ld      (opt_flags),a
        and     ~(OPT_TAPE | OPT_TAPE_SET | OPT_UNPACK | OPT_RULES | OPT_TAPE_MAPS) & $ff
        jr      nz,level_fail
        ld      a,(smallbuf)
        ld      (opt_level),a
        cp      LOADER_LEVEL + 1
        ret     c
; A patch for a newer loader: where to get one, on the screen, then the 32 characters NextZXOS shows.
level_fail:
        ld      hl,msg_level_long
        call    print
        ld      hl,msg_level
        jp      fail_hl
msg_level_long: db "This patch needs a newer loader.",13,"NXC Games: U, or actions: Update",13 | $80
; Exactly 8 bytes.
first_out1:
        push    de
        ld      hl,blk_len
        ld      de,eight
        call    same_tag
        pop     de
        jp      nz,bad_patch
        ld      hl,blk_pos
        ld      bc,8
        ldir
        ret
first_inf1:
        xor     a                           ; below the stack, so not cleared with the rest
        ld      (fix_label),a
        ld      (colours_label),a
        call    read_text
        ld      de,key_fix_label
        call    text_find
        jr      c,.cl
        ld      de,fix_label
        ld      a,FIX_LABEL_MAX
        call    copy_text
.cl:    ld      de,key_colours_label
        call    text_find
        ld      de,colours_label
        ld      a,COLOURS_LABEL_MAX
        call    nc,copy_text
        ld      de,key_build_screen
        call    text_find
        ret     c
        ld      a,b                         ; nex: the patch's own loading screen (pre_screen)
        or      c
        jr      z,.num
        ld      a,(hl)
        cp      'n'
        jr      nz,.num
        ld      a,2
        ld      (scr_show),a
        ret
.num:   ld      de,0                        ; its value: decimal, below 65536
.dig:   ld      a,b
        or      c
        jr      z,.got
        ld      a,(hl)
        sub     '0'
        cp      10
        jr      nc,.got
        push    hl
        ld      h,d
        ld      l,e
        add     hl,hl
        add     hl,hl
        add     hl,de
        add     hl,hl
        ld      e,a
        ld      d,0
        add     hl,de
        ex      de,hl
        pop     hl
        inc     hl
        dec     bc
        jr      .dig
.got:   ld      (scr_at),de
        ld      a,1
        ld      (scr_show),a
        ret
; A target entry. Its index says its place; its file must be a bare name, for any kind.
first_tgt1:
        xor     a
        ld      (set_tab),a                 ; one file, unless set_head says otherwise
        call    target_fixed
        ld      a,(target_count)
        cp      TARGETS_MAX
        jp      nc,bad_patch
        ld      c,a
        ld      a,(smallbuf)
        cp      c
        jp      nz,bad_patch
        inc     c
        ld      a,c
        ld      (target_count),a
        ld      a,(smallbuf+1)
        bit     7,a
        jr      z,.one
        call    set_head                    ; a set of tapes: its head, checked
        ld      a,1
        ld      (set_seen),a
        ld      (target_kinds),a
        jr      .tape
.one:   cp      KIND_TAP                    ; a tape, or a snapshot
        jr      c,.snap
        cp      KIND_TZX + 1
        jr      nc,.kind
.tape:  ld      a,(smallbuf)
        ld      hl,tapes_listed
        call    bit_at
        or      (hl)
        ld      (hl),a
        jr      .kind
.snap:  ld      (snap_seen),a
.kind:  ld      a,(smallbuf+1)
        call    kind_readable
        jr      nz,.other
        ld      (target_kinds),a
        ld      (single_seen),a
.other: call    read_text
        ld      de,key_file
        call    text_find
        jp      c,bad_patch
        call    check_name
        jp      set_names
; HL, BC: a file name. 1 to FILE_NAME_MAX bytes, printable, none of / \ : * ? " < > |,
; no "..", no space first, no space or dot last: never a path. Otherwise damage.
check_name:
        ld      a,b
        or      a
        jp      nz,bad_patch
        ld      a,c
        or      a
        jp      z,bad_patch
        cp      FILE_NAME_MAX + 1
        jp      nc,bad_patch
        ld      a,(hl)
        cp      ' '
        jp      z,bad_patch
        ld      b,c
        ld      d,0                         ; the byte before
.c:     ld      a,(hl)
        inc     hl
        cp      ' '
        jp      c,bad_patch
        cp      $7f
        jp      nc,bad_patch
        ld      c,a
        cp      d
        jr      nz,.not_two
        cp      '.'
        jp      z,bad_patch
.not_two:
        ld      d,a
        push    hl
        push    bc
        ld      hl,bad_chars
        ld      b,9
.bad:   cp      (hl)
        jp      z,bad_patch
        inc     hl
        djnz    .bad
        pop     bc
        pop     hl
        djnz    .c
        ld      a,d
        cp      '.'
        jp      z,bad_patch
        cp      ' '
        jp      z,bad_patch
        ret
bad_chars:
        db      "/\\:*?",34,"<>|"
; BC bytes from HL to DE, at most A of them, then a zero. Anything unprintable
; becomes '?'.
copy_text:
        ex      af,af'
        ld      a,b
        or      a
        jr      nz,.cap
        ex      af,af'
        cp      c
        jr      c,.capped
        ld      a,c
        jr      .capped
.cap:   ex      af,af'
.capped:
        ld      b,a
        or      a
        jr      z,.end
.byte:  ld      a,(hl)
        inc     hl
        cp      ' '
        jr      c,.bad
        cp      $7f
        jr      c,.ok
.bad:   ld      a,'?'
.ok:    ld      (de),a
        inc     de
        djnz    .byte
.end:   xor     a
        ld      (de),a
        ret

; game_b: the patch's whole path with its extension changed to .z80, in place,
; as nothing needs that name once the patch is open.
build_game_b:
        call    name_start
        ex      de,hl                       ; DE = the name
        ld      bc,0
.dot:   ld      a,(de)                      ; find the last '.' in the name
        or      a
        jr      z,.end
        cp      '.'
        jr      nz,.nx
        ld      b,d
        ld      c,e
.nx:    inc     de
        jr      .dot
.end:   ld      a,b
        or      c
        jr      nz,.has
        ld      b,d                         ; no extension: at the end
        ld      c,e
.has:   ld      h,b
        ld      l,c
        ld      de,patch_path
        or      a
        sbc     hl,de
        ld      a,l
        cp      PATH_SIZE - 5
        jr      nc,.none                    ; no room
        ld      d,b
        ld      e,c
        ld      hl,ext_z80
        ld      bc,5
        ldir
        ret
.none:  xor     a
        ld      (game_b),a
        ret

; A TRN1 block: where its name and POKEs are. Those past the menu's room are
; left alone, as an unknown block is, once checked. Length = 3 + name + 4 x count.
; The flags must be 0: every menu starts with its trainers off, and no other is defined.
note_trainer:
        ld      hl,blk_len+2
        ld      a,(hl)
        inc     hl
        or      (hl)
        jp      nz,bad_patch                ; far longer than any trainer can be
        ld      bc,(blk_len)
        ld      hl,28                       ; up to 28 bytes: to the POKE count
        or      a
        sbc     hl,bc
        jr      nc,.short
        ld      bc,28
.short: ld      hl,smallbuf
        call    read_patch
        ld      a,(smallbuf)
        or      a
        jp      nz,bad_patch
        ld      a,(smallbuf+1)              ; the name: 1 to 25
        dec     a
        cp      25
        jp      nc,bad_patch
        add     a,4
        ld      c,a
        ld      b,0                         ; BC = bytes to the end of the count
        ld      hl,(blk_len)
        or      a
        sbc     hl,bc
        jp      c,bad_patch                 ; the count lies past the block
        ld      hl,smallbuf-1
        add     hl,bc
        ld      a,(hl)                      ; the count
        or      a
        jp      z,bad_patch
        ld      e,a
        ld      d,0
        ex      de,hl
        add     hl,hl
        add     hl,hl
        add     hl,bc
        ld      de,(blk_len)
        or      a
        sbc     hl,de
        jp      nz,bad_patch
        ld      (left),bc                   ; every POKE is in range, chosen or not
        push    bc
        ld      hl,blk_pos
        ld      de,work32
        call    copy4
        ld      hl,0
        ld      (left+2),hl
        ld      hl,work32
        ld      de,left
        call    add32
        ld      hl,work32
        call    seek_patch
        pop     bc
        push    bc
        ld      hl,smallbuf-1
        add     hl,bc
        ld      b,(hl)
.poke:  push    bc
        ld      hl,work32
        ld      bc,4
        call    read_patch
        pop     bc
        ld      a,(work32)
        cp      112
        jp      nc,bad_patch
        ld      a,(work32+2)
        cp      $40
        jp      nc,bad_patch
        djnz    .poke
        pop     bc
        ld      a,(trainer_count)
        cp      TRAINERS_SHOWN
        ret     nc
        push    bc
        call    trainer_entry
        ld      hl,trainer_count
        inc     (hl)
        ld      a,(smallbuf+1)
        ld      (ix+1),a                    ; the name's length
        ld      c,a
        ld      b,0
        ld      hl,smallbuf+2
        add     hl,bc
        ld      a,(hl)
        ld      (ix+2),a                    ; the count
        pop     bc
        ld      hl,(blk_pos)                ; where the POKEs start
        add     hl,bc
        ld      (ix+3),l
        ld      (ix+4),h
        ld      hl,(blk_pos+2)
        ld      bc,0
        adc     hl,bc
        ld      (ix+5),l
        ld      (ix+6),h
        ret

; MENU_FIX_KEY (menu.asm): Z for the line of a pack's toggle, its pack not there or not right, which
; reads N/A whatever the main line says. Keeps HL, BC.
mp_pack_there:
        ld      de,(mp_nb_rec)
        ld      a,d
        or      e
        jr      z,.yes
        push    hl
        sbc     hl,de                       ; (carry clear from the or)
        pop     hl
        ret
.yes:   inc     a
        ret

; A SET2 block, the file at its data: stream index, kind, choice, base, a name of 1 to
; 25, which must fit. A stream index given twice would use one stream twice. A kind or
; base this loader cannot apply is not offered, but is checked all the same.
note_set:
        call    note_set_head
        jr      note_set_kind
; A SET2's or SET3's fixed part into smallbuf, its name fitting, its stream index not seen before.
note_set_head:
        ld      hl,blk_len
        ld      bc,0
        ld      de,SET_FIXED
        call    below32
        jp      c,bad_patch
        ld      hl,smallbuf
        ld      bc,SET_FIXED
        call    read_patch
        ld      a,(smallbuf+4)
        dec     a
        cp      25
        jp      nc,bad_patch
        add     a,SET_FIXED+1
        ld      e,a
        ld      d,0
        ld      bc,0
        ld      hl,blk_len
        call    below32
        jp      c,bad_patch
        ld      a,(smallbuf)
        ld      c,a
        and     7
        ld      b,a
        inc     b
        ld      a,$80
.bit:   rlca
        djnz    .bit
        ld      d,a
        ld      a,c
        rrca
        rrca
        rrca
        and     31
        ld      c,a
        ld      b,0
        ld      hl,pal_seen
        add     hl,bc
        ld      a,d
        and     (hl)
        jp      nz,bad_patch
        ld      a,d
        or      (hl)
        ld      (hl),a
        ret
note_set_kind:
        ld      a,(smallbuf+3)
        cp      BASE_SPRITE
        ret     nz
        ld      a,(smallbuf+1)
        cp      KIND_TOGGLE
        jr      c,.set
        cp      KIND_TOGGLE + 2
        ret     nc
        ld      c,a                         ; a toggle: its rank among its kind, and a line if room
        ld      hl,tg_seen - KIND_TOGGLE
        ld      b,0
        add     hl,bc
        inc     (hl)
        ld      e,(hl)
        ld      a,(tg_count)
        cp      TOGGLES_MAX
        ret     nc
        ld      hl,tg_kind
        ld      d,b
        push    af
        ld      a,l
        pop     af
        push    af
        ld      l,a
        ld      h,0
        ld      bc,tg_kind
        add     hl,bc
        ld      a,(smallbuf+1)
        ld      (hl),a
        ld      bc,TOGGLES_MAX
        add     hl,bc
        ld      (hl),e
        pop     af
        inc     a
        ld      (tg_count),a
        ret
.set:   dec     a
        cp      KINDS
        ret     nc
        ld      c,a
        ld      b,0
        ld      hl,set_counts
        add     hl,bc
        inc     (hl)
        ret     nz
        jp      bad_patch                   ; 256 of a kind: more than there are streams

; A SET3 block, the file at its data: as a SET2 (note_set_head), then its need, its added banks,
; rising from 8 to its need, and its table, which must all fit, with its three CRCs and table's
; CRCs after them. The first with base 1 and kind 1 or 2 is offered; any other is checked and passed over.
note_big:
        call    note_set_head
        ld      a,(big_seen)
        or      a
        jr      z,.first
        ld      a,(smallbuf+3)              ; a later one: an alternative on the line if of its kind
        cp      BASE_SPRITE
        ret     nz
        ld      a,(smallbuf+1)
        dec     a
        ld      hl,big_kind
        cp      (hl)
        ret     nz
        ld      hl,big_count
        inc     (hl)
        ret
.first: ld      a,(smallbuf+3)
        cp      BASE_SPRITE
        ret     nz
        ld      a,(smallbuf+1)
        dec     a
        cp      KINDS
        ret     nc
        ld      (big_kind),a
        ld      a,(smallbuf)
        ld      (big_stream),a
        ld      a,(smallbuf+4)
        ld      (big_nlen),a
        add     a,SET_FIXED
        ld      l,a
        ld      h,0
        ld      (work32),hl
        ld      l,h
        ld      (work32+2),hl
        ld      hl,blk_pos                  ; its need and how many banks it adds
        ld      de,big_pos
        call    copy4
        ld      hl,big_pos
        ld      de,work32
        call    add32
        ld      hl,big_pos
        call    seek_patch
        ld      hl,(work32)
        inc     hl
        inc     hl
        call    big_fits
        ld      hl,smallbuf+8
        ld      bc,2
        call    read_patch
        ld      a,(smallbuf+8)
        ld      (big_top),a
        cp      112
        jp      nc,bad_patch
        ld      a,(smallbuf+9)
        ld      (big_k),a
        cp      105
        jp      nc,bad_patch
        ld      e,a                         ; its banks and m
        ld      d,0
        ld      hl,(work32)
        add     hl,de
        inc     hl
        inc     hl
        inc     hl
        call    big_fits
        ld      c,e
        ld      b,0
        inc     c
        ld      hl,smallbuf+16
        call    read_patch
        ld      a,(smallbuf+9)              ; each added bank: 8 to its need, rising
        ld      b,a
        ld      c,7
        ld      hl,smallbuf+16
        or      a
        jr      z,.table
.bank:  ld      a,(hl)
        cp      c
        jp      c,bad_patch
        jp      z,bad_patch
        ld      c,a
        ld      a,(big_top)
        cp      c
        jp      c,bad_patch
        inc     hl
        djnz    .bank
.table: ld      a,(hl)                      ; m: its stream indices, three CRCs, then m CRCs
        ld      (big_m),a
        ld      l,a
        ld      h,0
        ld      e,l
        ld      d,h
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      de,8
        add     hl,de
        ld      de,(work32)
        add     hl,de
        ld      a,(big_k)
        ld      e,a
        ld      d,0
        add     hl,de
        inc     hl
        inc     hl
        inc     hl
        call    big_fits
        ld      hl,blk_pos
        ld      de,big_pos
        call    copy4
        ld      hl,blk_len
        ld      de,big_len
        call    copy4
        ld      a,1
        ld      (big_seen),a
        ret

; Damage unless the block (blk_len) holds HL bytes at least. Keeps DE.
big_fits:
        push    de
        ex      de,hl
        ld      hl,blk_len
        ld      bc,0
        call    below32
        pop     de
        jp      c,bad_patch
        ret

; After the walk: a SET3 offered has its kind's line to itself, so a SET2 of that kind is damage;
; its need is at least OPT1's.
big_line:
        ld      a,(big_seen)
        or      a
        ret     z
        ld      a,(big_kind)
        ld      e,a
        ld      d,0
        ld      hl,set_counts
        add     hl,de
        ld      a,(hl)
        or      a
        jp      nz,bad_patch
        ld      a,(big_count)
        inc     a
        ld      (hl),a
        ld      a,(ram_bank)
        ld      hl,big_top
        cp      (hl)
        ret     c
        ret     z
        jp      bad_patch

; A: the highest 16K bank the game needs with what is chosen: a SET3's need with it on, otherwise
; OPT1's. Keeps DE.
need_top:
        ld      a,(big_seen)
        or      a
        jr      z,.base
        ld      a,(big_kind)
        ld      c,a
        ld      b,0
        ld      hl,set_choices
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      z,.base
        ld      a,(big_top)
        ret
.base:  ld      a,(ram_bank)
        ret

; ----------------------------------------------------------------- the menu

; The menu's page, taken before anything changes the patch's path, which is kept in it as given
; (NB_KEPT), for the menu part's check of a picture pack beside the patch (nb_*).
menu_page:
        ld      hl,BANK_ALLOC
        call    ide_bank
        ld      hl,msg_ram_menu
        jp      nc,fail_hl
        ld      a,e
        ld      (all_pages),a
        ld      a,1
        ld      (page_count),a
        di
        ld      a,NR_MMU5
        call    nr_write
        ld      hl,patch_path
        ld      de,NB_KEPT
        ld      bc,PATH_SIZE
        ldir
        ld      a,(mmu5)
        ld      e,a
        ld      a,NR_MMU5
        call    nr_write
        ld      a,(interrupts)
        or      a
        ret     z
        ei
        ret

; The menu is firmware/menu.asm, read with what draws it from this file's menu part into a page of
; its own, mapped at 0xA000 while it runs, with interrupts off. The page stays the first in the
; list, so that the .nex writer can take the stub and the description from it, and is freed with
; the rest. Carry from the part: BREAK.
menu:   ld      hl,0                        ; ZX memory, total: a SET3 needing more is shown, not offered
        call    ide_bank
ram_answer:
        ld      a,e
        jr      c,.known
        ld      a,$ff
.known: ld      (ram_total),a
        ld      a,(big_top)
        inc     a
        add     a,a
        ld      hl,ram_total
        cp      (hl)
        jr      c,.fits
        jr      z,.fits
        ld      a,1
        ld      (big_off),a
.fits:  call    pre_alloc                   ; with the menu's own (menu_page), one for the key, made during the menu
        call    mode_on
        di
        ld      a,1
        ld      (mapped),a
        ld      a,(all_pages)
        ld      e,a
        ld      a,NR_MMU5
        call    nr_write
        rst     $08
        db      M_GETHANDLE
        ld      hl,file_menu_at
        call    seek_file
        ld      hl,MP_AT
        ld      bc,mp_size
        call    load_part
        call    MP_AT
        push    af
        call    nc,pre_enter                ; the rest of the key, and any screen from the patch
        call    nc,menu_busy                ; not after BREAK, nor over that screen
        rst     $08
        db      M_GETHANDLE
        ld      hl,file_overlay_at
        call    seek_file
        call    unmap
        ld      a,(interrupts)
        or      a
        jr      z,.di
        ei
.di:    pop     af
        jr      nc,.go
        ld      a,(nxc_said)                ; BREAK: Cancelled, but for a game NXC Games started
        cp      LAST_PAD
        jr      z,.back
        cp      LAST_KEYS
        ld      hl,msg_cancelled
        jp      nz,fail_hl
.back:  ld      (handoff),a                 ; back to NXC Games, quietly, once the overlay is in (chosen;
        ret                                 ; handoff is 0 until done, and survives the key state)
.go:
        call    check_ram
        call    pre_keep
        ret                                 ; the menu stays up, saying so, until finish puts the display back

file_menu_at:   dd FILE_MENU_AT
file_overlay_at: dd FIRST_PART

; Layer 0, the ULA screen the menu draws on, if the caller has another; mode_off puts it back.
mode_on:
        xor     a
        call    call_mode_bc0
        ld      hl,msg_no_os
        jp      nc,fail_hl
        ld      d,a
        and     3
        ld      (mode_old_layer),a
        ld      b,a
        ld      a,d
        rrca
        rrca
        and     3
        ld      (mode_old_sub),a
        or      b
        ret     z
        ld      a,1
        ld      bc,0
        call    call_mode
        ld      hl,msg_no_os
        jp      nc,fail_hl
        ld      a,1
        ld      (mode_changed),a
        ret

nr_read:
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        in      a,(c)
        ret

check_ram:
        ld      a,(ver_original)
        or      a
        ret     nz
        ld      hl,0                        ; ZX memory, total
        call    ide_bank
        ret     nc
        call    need_top
        inc     a
        add     a,a
        cp      e
        ret     c
        ret     z
        ld      hl,msg_ram_small
        jp      fail_hl

; Until no key is down, steadily.

; The line of kind A, if it offers any. Colours with one set is [ON] or [OFF]; otherwise it
; says [OFF] or the name, from the patch, at most 17 characters, ending in the last column.
usage:  ld      hl,msg_usage
        call    print
        or      a
        ret

; ---------------------------------------------------------------- the name

; The file name from HL: quoted, or up to a space, ':' or the line's end.
parse_name:
.skip:  ld      a,(hl)
        cp      ' '
        jr      nz,.first
        inc     hl
        jr      .skip
.first: ld      de,patch_path
        ld      b,0
        cp      '"'
        jr      nz,.char
        inc     hl
        ld      b,'"'
.char:  ld      a,(hl)
        or      a
        jr      z,.end
        cp      13
        jr      z,.end
        cp      b
        jr      z,.end
        inc     b
        dec     b
        jr      nz,.keep                    ; quoted: spaces and ':' are part
        cp      ' '
        jr      z,.end
        cp      ':'
        jr      z,.end
.keep:  ld      (de),a
        inc     de
        inc     hl
        ld      a,e
        cp      low (patch_path + PATH_SIZE - 1)
        jr      nz,.char
        ld      hl,msg_long
        jp      fail_hl
.end:   xor     a
        ld      (de),a
        ld      a,(patch_path)
        or      a
        ret     nz
        scf
        ret

magic_trn1:     db "TRN1"
magic_scr1_p:   db "SCR1"
magic_set3:     db "SET3"
magic_opr1:     db "OPR1"
magic_tap1_p:   db "TAP1"
key_title:      db "title=",0
key_publisher:  db "publisher=",0
key_patch_by:   db "patch_by=",0
key_fix_label:  db "fix_label=",0
key_colours_label: db "colours_label=",0
key_build_screen: db "build_screen=",0
key_colours_by: db "colours_by=",0
key_version:    db "version=",0
ext_z80:        db ".z80",0
str_dot:        db ".",0
str_fix:        db "Colour clash fix",0
str_enhanced:   db "Enhanced colours",0
str_language:   db "Language",0
msg_usage:      db ".nxcload ",34,"GAME.nxc",34,13
                db "Rebuilds NexClash's game from a",13
                db "patch and your own copy.",13
                db "Built with NexClash by Dean",13
                db "Woodyatt (Bleugh.biz,",13
                db "bleughb/nexclash, GPL-3.0+).",13
                db "ZX0: Einar Saukas.",13 | $80
msg_not_patch:  db "Not a .nxc fil", 'e' | $80
msg_cancelled:  db "Cancelle", 'd' | $80
msg_ram_menu:   db "Not enough free RAM for the men", 'u' | $80
msg_rom:        db "Needs NEXT/enNextZX.rom: no fon", 't' | $80   ; the menu part's, here as it is unmapped first
msg_big:        db "Too much for the men", 'u' | $80
msg_no_patch:   db "Cannot open the .nx", 'c' | $80
magic_nxc1:     db "NXC1"
opt_size:       dd 3
msg_ram_small:  db "Needs more RAM: turn fix of", 'f' | $80

; ---------------------------------------------------------------- the key, during the menu
; While the menu waits for a key (menu.asm's MENU_IDLE), the game and the patch are absorbed a
; small piece at a time, exactly as unlock and check_file do after it: the game's key state, the
; target whose wrap it opens, the master key's state, and the keyed check over the whole patch.
; A piece is one read of at most 4K (1K until 26.12.04), about 16 ms at 28 MHz, so the keys still answer at once. At ENTER or SPACE whatever is left is done at once, and only then, with the check made,
; is anything decompressed: INF1's build_screen=nex, the patch's own loading screen, goes straight
; to the display. At the end of the menu the master key's state becomes unlock's (pre_done), so
; neither the game nor the patch is read again for it. Anything that does not go as expected
; leaves it all to unlock, which then refuses what it should. Not for a game that is a set of
; tapes. Its states and buffer are in a page of their own, taken with the menu's and freed at its
; end, mapped at 0x8000 only while a piece is done, on the stack in the 8K (pre_call), as the
; caller's stack may be anywhere below 0xC000; no allocation, and it is all left to unlock.
PRE_WORK        equ $8000                       ; the state being made
PRE_BASE        equ $8100                       ; a key state kept: the game's, then the master key's
PRE_BUF         equ $8200                       ; a loading screen's stream, and the check field
PRE_CHUNK       equ $0400                       ; a loading screen's stream, and the check field, at most
PRE_IDLE        equ $1000                       ; at most, at a time, while the menu waits (until 26.12.04, 1K)
PRE_BUF_END     equ PRE_BUF + PRE_CHUNK
PRE_BIG         equ $8800                       ; a piece of the game or the patch as it is read: at most
PRE_BIG_SIZE    equ $A000 - PRE_BIG             ; PRE_IDLE while the menu waits, all of this at ENTER
PS_START        equ 0
PS_GAME         equ 1
PS_FIND         equ 2
PS_CHECK        equ 3
PS_DONE         equ 4                           ; the key is made and the patch checked
PS_OFF          equ 5                           ; not done here: unlock does it all

; The rest of its variables, in the page after the buffer:
pre_part        equ PRE_BUF_END                 ; the check: 0 up to the field, 1 after it
pre_fh          equ pre_part + 1
pre_pos         equ pre_fh + 1                  ; 4
pre_left        equ pre_pos + 4                 ; 4
pre_wi          equ pre_left + 4                ; PRE_WORK's i and j, in this order
pre_wj          equ pre_wi + 1
pre_bi          equ pre_wj + 1                  ; PRE_BASE's
pre_bj          equ pre_bi + 1
pre_idx         equ pre_bj + 1
pre_sp          equ pre_idx + 1                 ; 2
pre_tgt         equ pre_sp + 2                  ; TARGET_FIXED: the target whose wrap opened
pre_most        equ pre_tgt + TARGET_FIXED      ; 2: the most a piece reads
        assert  pre_most + 2 <= PRE_BIG, "the key's variables run into its read buffer"
pre_zero:       dd 0
file_header_p:  dd FILE_HEADER
check_at_p:     dd 22
three_p:        dd 3
pre_chk1:       db "CHK1"
pre_wrap:       db "NXC1-KEY"

; From the menu's wait for a key: one piece, if there is one to do. Keeps IX.
pre_idle:
        ld      a,(pre_step)
        cp      PS_DONE
        ret     nc
        push    ix
        ld      hl,pre_slice
        call    pre_call
        pop     ix
        ret

; The routine at HL with the page mapped at 0x8000 and the stack in the 8K; then the caller's
; again. AF comes back from the routine.
pre_call:
        ld      (pre_caller),sp
        ld      sp,stack_top
        push    hl
        ld      a,(pre_page)
        ld      e,a
        ld      a,NR_MMU4
        call    nr_write
        pop     hl
        call    .go
        push    af
        ld      a,(mmu4)
        ld      e,a
        ld      a,NR_MMU4
        call    nr_write
        pop     af
        ld      sp,(pre_caller)
        ret
.go:    jp      (hl)

; With the menu's page: one more for this. None to be had: unlock does it all.
pre_alloc:
        ld      hl,BANK_ALLOC
        call    ide_bank
        ld      a,PS_OFF
        jr      nc,.none
        ld      a,e
        ld      (pre_page),a
        ld      (all_pages+1),a
        ld      a,2
        ld      (page_count),a
        xor     a
.none:  ld      (pre_step),a
        ret

pre_slice:
        ld      a,(pre_step)
        or      a
        jr      z,.start
        dec     a
        jp      z,.game
        dec     a
        jp      z,.find
        call    pre_chunk                   ; PS_CHECK
        jr      c,.off
        ret     nz
        ld      hl,pre_part
        ld      a,(hl)
        or      a
        jr      nz,.checked
        inc     (hl)                        ; on past the field to the end
        ld      hl,file_header_p
        ld      de,pre_pos
        call    copy4
        ld      hl,psize
        ld      de,pre_left
        call    copy4
        ld      hl,pre_left
        ld      de,file_header_p
        jp      sub32
.checked:
        call    pre_drop
        ld      hl,check_at_p
        call    seek_patch
        ld      hl,PRE_BUF
        ld      bc,16
        call    read_patch
        ld      hl,PRE_BUF
        ld      bc,16
        call    pre_xor
        ld      hl,PRE_BUF
        ld      b,16
.cmp:   ld      a,(hl)
        or      a
        jr      nz,.off
        inc     hl
        djnz    .cmp
        ld      a,PS_DONE
        jr      .step
.off:   ld      a,PS_OFF
.step:  ld      (pre_step),a
        ret

.start: ld      hl,PRE_IDLE                 ; a piece at a time while the menu waits
        ld      (pre_most),hl
        ld      a,(set_n)                   ; one game file, open
        ld      hl,gh
        or      a
        jr      nz,.off
        or      (hl)
        jr      z,.off
        ld      (pre_fh),a
        call    pre_new
        call    pre_nonce
        ld      hl,pre_zero
        ld      de,pre_pos
        call    copy4
        ld      hl,gsize
        ld      de,pre_left
        call    copy4
        ld      a,PS_GAME
        jr      .step

.game:  call    pre_chunk
        jr      c,.off
        ret     nz
        call    pre_nonce
        call    pre_save                    ; the game's key state
        call    pre_rewind
        call    walk_begin
        ld      a,PS_FIND
        jr      .step

.find:  call    walk_next                   ; a block at a time
        jr      z,.off                      ; no target opens: unlock says so
        ld      de,magic_tgt1
        call    tag_is
        ret     nz
        ld      hl,pre_tgt
        ld      bc,TARGET_FIXED
        call    read_patch
        ld      a,(pre_tgt+1)
        call    kind_readable
        ret     nz
        ld      hl,pre_tgt+2
        ld      de,gsize
        call    same_tag
        ret     nz
        ld      de,magic_tgt1
        ld      a,(pre_tgt)
        ld      c,a
        call    pre_stream
        ld      hl,pre_tgt+6
        ld      bc,24
        call    pre_xor
        ld      hl,pre_tgt+6
        ld      de,pre_wrap
        ld      b,8
.wrap:  ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .wrap
        call    pre_new                     ; the master key's state, as make_master
        ld      b,KEY_ROUNDS
.round: push    bc
        call    pre_nonce
        ld      hl,pre_tgt+6+8
        ld      bc,16
        call    pre_absorb
        call    pre_nonce
        pop     bc
        djnz    .round
        call    pre_save
        ld      de,pre_chk1                 ; the check: CHK1 0, then the patch up to its field
        ld      c,0
        call    pre_use
        ld      a,(ph)
        ld      (pre_fh),a
        ld      hl,pre_zero
        ld      de,pre_pos
        call    copy4
        ld      hl,check_at_p
        ld      de,pre_left
        call    copy4
        xor     a
        ld      (pre_part),a
        ld      a,PS_CHECK
        jp      .step

; Up to pre_most bytes more of pre_fh, absorbed. Z: there were none left. Carry: it could not be read.
pre_chunk:
        ld      hl,pre_left
        call    is_zero32
        jr      nz,.more
        xor     a
        ret
.more:  ld      a,(pre_fh)
        ld      hl,pre_pos
        call    seek_file
        call    pre_size
        push    bc
        ld      hl,PRE_BIG
        ld      a,(pre_fh)
        rst     $08
        db      F_READ
        pop     de
        call    after_os                    ; keeps the carry
        ret     c
        ld      a,b
        cp      d
        scf
        ret     nz
        ld      a,c
        cp      e
        scf
        ret     nz
        push    bc
        ld      hl,PRE_BIG
        call    pre_absorb
        pop     bc
        call    pre_less
        ld      hl,pre_pos
        ld      de,work32
        call    add32
        or      1                           ; NZ, no carry
        ret

; BC = pre_most, or what is left if less (not 0).
pre_size:
        ld      bc,(pre_most)
        ld      hl,(pre_left+2)
        ld      a,h
        or      l
        ret     nz
        ld      hl,(pre_left)
        sbc     hl,bc                       ; no carry from OR
        ret     nc
        ld      bc,(pre_left)
        ret

; BC less of pre_left; work32 = BC.
pre_less:
        ld      (work32),bc
        ld      hl,0
        ld      (work32+2),hl
        ld      hl,pre_left
        ld      de,work32
        jp      sub32

; The game back at its start, where the clash fix off reads it from.
pre_rewind:
        ld      a,(gh)
        or      a
        ret     z
        ld      hl,pre_zero
        jp      seek_file

pre_nonce:
        ld      hl,nonce
        ld      bc,16
        jr      pre_absorb

; PRE_WORK: s[n] = n.
pre_new:
        ld      hl,PRE_WORK
        xor     a
.fill:  ld      (hl),a
        inc     l
        inc     a
        jr      nz,.fill
        ld      (pre_wi),a
        ld      (pre_wj),a
        ret

; PRE_WORK kept in PRE_BASE.
pre_save:
        ld      hl,PRE_WORK
        ld      de,PRE_BASE
        ld      bc,256
        ldir
        ld      hl,(pre_wi)
        ld      (pre_bi),hl
        ret

; A use of PRE_BASE in PRE_WORK: tag DE, index C. pre_stream drops its first 256 too.
pre_stream:
        call    pre_use
pre_drop:
        ld      hl,PRE_BUF
        ld      bc,256
        jr      pre_xor
pre_use:
        push    de
        ld      a,c
        ld      (pre_idx),a
        ld      hl,PRE_BASE
        ld      de,PRE_WORK
        ld      bc,256
        ldir
        ld      hl,(pre_bi)
        ld      (pre_wi),hl
        pop     hl
        ld      bc,4
        call    pre_absorb
        ld      hl,pre_idx
        ld      bc,1
; Absorb BC bytes at HL into PRE_WORK, as rc4_absorb: the bytes through HL', counted in rounds of
; 256 by B and B', 78 T-states each.
pre_absorb:
        ld      a,b
        or      c
        ret     z
        push    hl
        ld      a,c                         ; B' rounds, B the first one's count (0: 256)
        or      a
        jr      z,.even
        inc     b
.even:  push    bc
        exx
        pop     bc
        pop     hl
        exx
        ld      b,a
        ld      a,(pre_wi)
        ld      e,a
        ld      d,high PRE_WORK
        ld      a,(pre_wj)
        ld      l,a
        ld      h,d
.byte:  inc     e
        ld      a,(de)
        ld      c,a
        add     a,l
        exx
        add     a,(hl)
        inc     hl
        exx
        ld      l,a
        ld      a,(hl)
        ld      (de),a
        ld      (hl),c
        djnz    .byte
        exx
        dec     b
        exx
        jr      nz,.byte
        ld      a,e
        ld      (pre_wi),a
        ld      a,l
        ld      (pre_wj),a
        ret

; BC bytes at HL through PRE_WORK's stream, as rc4_xor.
pre_xor:
        ld      a,b
        or      c
        ret     z
        push    hl
        pop     ix
        ld      a,(pre_wi)
        ld      e,a
        ld      d,high PRE_WORK
        ld      a,(pre_wj)
        ld      l,a
        ld      h,d
.byte:  inc     e
        ld      a,(de)
        add     a,l
        ld      l,a
        push    bc
        ld      a,(de)
        ld      c,a
        ld      b,(hl)
        ld      (hl),c
        ld      a,b
        ld      (de),a
        add     a,c
        ld      c,a
        ld      b,d
        ld      a,(bc)
        xor     (ix+0)
        ld      (ix+0),a
        inc     ix
        pop     bc
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        ld      a,e
        ld      (pre_wi),a
        ld      a,l
        ld      (pre_wj),a
        ret

; After ENTER or SPACE, the menu's page still mapped: with the clash fix on, the rest of the key,
; then build_screen=nex. Carry: the screen is up, so the menu's Patching... is not wanted.
pre_enter:
        ld      a,(pre_step)
        cp      PS_OFF
        jr      z,pre_enter_off
        ld      hl,pre_enter_body
        jp      pre_call
pre_enter_off:
        ld      a,(scr_show)                ; no screen from the patch: no dots either
        cp      2
        jr      nz,.no
        xor     a
        ld      (scr_show),a
.no:    or      a
        ret
pre_enter_body:
        ld      a,(ver_original)
        or      a
        jr      nz,.none
.rest:  ld      hl,PRE_BIG_SIZE             ; what is left, 6K at a time: fewer calls to NextZXOS
        ld      (pre_most),hl
        ld      a,(pre_step)
        cp      PS_DONE
        jr      nc,.made
        call    pre_slice
        jr      .rest
.made:  ld      hl,PRE_CHUNK                ; a loading screen's stream is read 1K at a time into PRE_BUF
        ld      (pre_most),hl
        jr      nz,.none                    ; PS_OFF
        ld      a,(scr_show)
        cp      2
        jr      nz,.none
        call    pre_screen
        jr      c,.keep
.none:  ld      a,(scr_show)                ; no screen from the patch: no dots either
        cp      2
        jr      nz,.no
        xor     a
        ld      (scr_show),a
.no:    or      a
.keep:  push    af
        call    pre_rewind
        pop     af
        ret

; SCR1's one piece, a ULA screen of at most 6912 bytes, decoded to the display: build_screen=nex.
; Carry: it is up.
pre_screen:
        call    walk_begin
.find:  call    walk_next
        jp      z,.no
        ld      de,magic_scr1_p
        call    tag_is
        jr      nz,.find
        ld      hl,tagbuf
        ld      bc,3
        call    read_patch
        ld      a,(tagbuf)
        or      a
        jr      nz,.find
        ld      hl,(tagbuf+1)
        ld      a,h
        or      l
        jr      z,.no
        ld      de,6913
        sbc     hl,de                       ; no carry from OR
        jr      nc,.no                      ; more than a ULA screen
        ld      hl,blk_pos                  ; its data, past the 3 clear bytes
        ld      de,pre_pos
        call    copy4
        ld      hl,blk_len
        ld      de,pre_left
        call    copy4
        ld      hl,pre_pos
        ld      de,three_p
        call    add32
        ld      hl,pre_left
        ld      de,three_p
        call    sub32
        ld      a,(ph)
        ld      (pre_fh),a
        ld      hl,pre_pos
        call    seek_file
        ld      de,magic_scr1_p
        ld      c,0
        call    pre_stream
        xor     a                           ; the border black, BASIC's colours white on black
        out     ($fe),a
        ld      a,7
        ld      ($5c8d),a
        ld      ($5c48),a
        ld      hl,$5800                    ; the menu's colours off first, so none of it shows
        ld      de,$5801
        ld      bc,767
        ld      (hl),0
        ldir
        ld      (pre_sp),sp
        ld      de,$4000
        call    pre_zx0
        ex      de,hl                       ; what the stream left: zeros, as the piece's trailing ones
.zero:  ld      a,h
        cp      $5b
        ccf
        ret     c
        ld      (hl),0
        inc     hl
        jr      .zero
.no:    or      a
        ret
pre_fail:                                   ; a stream that does not fit the screen: not shown
        di
        ld      sp,(pre_sp)
        ld      hl,$4000
        ld      de,$4001
        ld      bc,6911
        ld      (hl),0
        ldir
        or      a
        ret

; A = the next byte of the stream, through PRE_WORK; HL its place. BC and DE are kept. A short
; last read is put at the buffer's end, so that the stream ends where the file does.
pre_get:
        ld      a,h
        cp      high PRE_BUF_END
        jr      nz,.have
        push    bc
        push    de
        ld      hl,pre_left
        call    is_zero32
        jr      z,pre_fail
        ld      a,(pre_fh)
        ld      hl,pre_pos
        call    seek_file
        call    pre_size
        ld      hl,PRE_BUF_END
        or      a
        sbc     hl,bc
        push    hl
        push    bc
        ld      a,(pre_fh)
        rst     $08
        db      F_READ
        pop     de
        call    after_os
        jr      c,pre_fail
        ld      a,b
        cp      d
        jr      nz,pre_fail
        ld      a,c
        cp      e
        jr      nz,pre_fail
        pop     hl
        push    hl
        push    bc
        call    pre_xor
        pop     bc
        call    pre_less
        ld      hl,pre_pos
        ld      de,work32
        call    add32
        pop     hl
        pop     de
        pop     bc
.have:  ld      a,(hl)
        inc     hl
        ret

; ZX0, standard format version 2, as zx0_decode, from pre_get to DE, never off the screen.
pre_zx0:
        ld      hl,$ffff
        ld      (zx_last),hl
        ld      hl,PRE_BUF_END              ; empty: the first byte reads
        ld      bc,0
        ld      a,$80
.literals:
        call    .elias
        call    .room
        push    af
.lit:   call    pre_get
        ld      (de),a
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,.lit
        pop     af
        add     a,a
        jr      c,.new_offset
        ld      bc,0
        call    .elias
.copy:  call    .room
        push    af
        push    hl
        ld      hl,-$4000                   ; produced + (negative offset) must carry
        add     hl,de
        push    de
        ld      de,(zx_last)
        add     hl,de
        pop     de
        jp      nc,pre_fail
        ld      hl,(zx_last)
        add     hl,de
        ldir
        pop     hl
        pop     af
        add     a,a
        ld      bc,0
        jr      nc,.literals
.new_offset:
        ld      c,$fe
.msb:   add     a,a
        jr      nz,.msb1
        call    pre_get
        scf
        rla
.msb1:  jr      c,.msb_end
        add     a,a
        rl      c
        jr      .msb
.msb_end:
        inc     c
        ret     z                           ; the end marker
        ld      b,c
        push    af
        call    pre_get
        ld      c,a
        pop     af
        rr      b
        rr      c
        ld      (zx_last),bc
        ld      bc,1
        call    nc,.back
        inc     bc
        jr      .copy
.elias: inc     c
.loop:  add     a,a
        jr      nz,.skip
        call    pre_get
        scf
        rla
.skip:  ret     c
.back:  add     a,a
        rl      c
        rl      b
        jr      nc,.loop
        jp      pre_fail
; BC more bytes at DE must stay on the screen, and BC not be 0.
.room:  push    af
        ld      a,b
        or      c
        jp      z,pre_fail
        push    hl
        ld      hl,-$5b00
        add     hl,de
        add     hl,bc
        jr      nc,.fits
        ld      a,h                         ; exactly to its end is all right
        or      l
        jp      nz,pre_fail
.fits:  pop     hl
        pop     af
        ret

; At the end of the menu, its scratch no longer needed: a key made here becomes unlock's. The
; page is given back.
pre_keep:
        ld      a,(pre_step)
        cp      PS_DONE
        ld      hl,.copy
        call    z,pre_call
        ld      a,(page_count)
        cp      2
        ret     nz
        dec     a
        ld      (page_count),a
        ld      a,(pre_page)
        ld      e,a
        ld      d,0
        ld      hl,BANK_FREE
        call    ide_bank
        ret
.copy:  ld      hl,PRE_BASE
        ld      de,rc4_s
        ld      bc,256
        ldir
        ld      hl,(pre_bi)
        ld      (s_i),hl                    ; s_j follows s_i
        ld      a,(pre_tgt)
        inc     a
        ld      (pre_done),a
        ret

first_end:
        assert  first_end <= vars, "the first part runs into the variables"
        ds      $4000 - $, 0                ; the first 8K, as NextZXOS loads it

; ================================================ read in after the menu

        disp    ov_start_at
ov_start:

; The patching look's one entry (lk_go), when it has a page: from after_os, a step of the build;
; from finish, the end. At the overlay's start, where the part before the menu has a RET. Keeps BC,
; DE, HL and IX; A 1, NZ, NC, as after_os leaves them.
look_end:
        ld      a,(look_page)
        or      a
        jr      nz,.go
        inc     a
        ret
.go:    push    bc
        push    ix
        ld      ix,LK_AT
        call    big_call_a
        pop     ix
        pop     bc
        ret

; ------------------------------------------------------------ the routes

chosen:
        ld      a,(handoff)                 ; BREAK at the menu of a game NXC Games started: no error, and %X 3,
        or      a                           ; which its hand-off takes to start NXC Games again
        ld      a,HANDOFF_BACK
        jp      nz,done
        call    length_wanted               ; one length, one kind, so this says which
        ld      a,(tagbuf+1)
        ld      (game_kind),a
        cp      KIND_TAP
        ld      hl,z80_part_at
        ld      bc,tape1_size
        call    nc,load_part                ; a tape's first part over the snapshot's
        ld      a,(ver_original)
        or      a
        jr      z,nexclash_chosen
        xor     a                           ; with the fix off, no set applies
        ld      (set_choices),a
        ld      (set_choices+1),a
        call    any_trainer_on
        jr      nz,original_with_trainers
        ld      a,(game_which)              ; found by its length alone under another name: the game
        inc     a                           ; only if it unlocks the patch (a tape always does)
        jr      nz,.plain
        call    work_begin
        call    unlock
        ld      a,(gh)
        ld      hl,zero32
        call    seek_file
.plain: call    part_plain
        ld      a,2
        jp      done

; NZ when a trainer is on.
any_trainer_on:
        ld      a,(trainer_count)
        or      a
        ret     z
.t:     dec     a
        push    af
        call    trainer_entry
        ld      c,(ix+0)
        pop     af
        inc     c
        dec     c
        ret     nz
        or      a
        jr      nz,.t
        ret

; Clash fix off with a trainer on, or any tape: proved against the patch, then rebuilt by the
; part that reads the game.
original_with_trainers:
        call    work_begin
        call    unlock
        call    part_parse
        jp      part_fix_off

; NexClash: the checks, the header, the site table, then each bank.
nexclash_chosen:
        ld      ix,big_scr_first
        call    big_call
        call    work_begin
        call    unlock
        call    decode_nex_header
        ld      ix,big_prepare
        call    big_call
        xor     a
        call    load_pokes
        ld      ix,big_cache                ; the cache: a build kept from before starts from here,
        call    big_call                    ; once the patch is checked; otherwise on to the build
        ld      ix,load_bank_index
        call    big_call
        call    part_parse
        call    decode_sites
        ld      a,$ff
        call    sites_walk                  ; check the whole table
        call    map_iopage
        ld      ix,all_banks_available      ; and check_screen after it
        call    big_call
        call    check_sets
        ld      ix,PK_AT                    ; packed, if it can be
        call    pak_call
        ld      hl,nex_out_name
        call    create_out
        ld      hl,$ffff
        ld      (crc),hl
        ld      (crc+2),hl
        ld      hl,HDR
        ld      bc,512
        call    crc_update
        ld      hl,HDR
        ld      bc,512
        call    write_out
        call    write_screen

        ld      b,0                         ; .nex order: 5,2,0,1,3,4,6,7,8...
.order: push    bc
        call    order_bank
        ld      a,(z80_v1)                  ; a v1 file is one stream: 5, 2, 0
        or      a
        jr      z,.not_v1
        pop     bc
        push    bc
        ld      a,b
        cp      3
        call    c,part_bank
.not_v1:
        ld      a,(cur_bank)
        call    header_has
        jr      z,.m0
        ld      ix,PK_AT+3                  ; packed, and done with already
        call    pak_call
        jr      c,.next
        ld      ix,big_has                  ; a bank a SET3 adds: zeros, then its chunk
        call    big_call
        jr      nz,.zero
        call    bank_index_entry            ; IX at the patch's bank, if any
        jr      nz,.patch
        ld      a,(z80_v1)
        or      a
        call    z,part_bank
        ld      a,(cur_bank)
        call    sites_walk
        call    map_iopage
        jr      .emit
.zero:  ld      de,WORK
        call    fill_zeros
        jr      .emit
.patch: call    decode_patch_bank
        jr      .emit
.m0:    ld      ix,PK_AT+12                 ; not listed: M0, or a spare bank with streams
        call    pak_call
        jr      .next
.emit:  ld      a,1
        call    bank_sets
        ld      hl,WORK
        ld      bc,BANK_SIZE
        call    crc_update
        call    scr_bank
        call    apply_pokes
        call    pak_put
.next:  pop     bc
        inc     b
        ld      a,b
        cp      112
        jr      c,.order
        call    sets_left                   ; every chunk of every chosen set taken
        ld      ix,PK_AT+9                  ; packed: M0, and the header put right
        call    pak_call

        ld      a,(menu_route)              ; the menu, its stub and data after them
        or      a
        call    nz,menu_nex
        call    close_out                   ; length and CRC, or no file
        ld      ix,C_AT+3                   ; checked, and kept for the next start with these choices
        call    big_call                    ; (c_done; A 1)
        jp      done

; The bank in WORK into the file: or, packed, nothing, or what its region holds.
pak_put:
        ld      ix,PK_AT+6
        call    pak_call
        ld      hl,WORK
        ld      bc,BANK_SIZE
        jp      nc,write_out
        ret

; The part that writes the menu banks, read in over the game's part, which is done with.
menu_nex:
        rst     $08
        db      M_GETHANDLE
        ld      hl,file_mnx_at
        call    seek_file
        ld      hl,z80_part_at
        ld      bc,mnx_size
        call    load_part
        jp      z80_part_at
file_mnx_at:    dd FILE_MNX_AT

; Each bank made adds a dot to the build screen (big_scr_first, scr_say): only without the patching
; look, whose Fogjaw says it all on the border. The picture stays as the game's own then.
scr_bank:
        ld      a,(look_page)
        or      a
        ret     nz
        ld      a,(scr_show)
        or      a
        ret     z
        ld      a,(HDR+9)                   ; the .nex's banks: the 24 dots spread over them
        ld      c,a
        ld      hl,scr_dots
        ld      a,(scr_acc)
        add     a,24
.dot:   cp      c
        jr      c,.acc
        sub     c
        inc     (hl)
        jr      .dot
.acc:   ld      (scr_acc),a
.say:   ld      a,NR_MMU5                   ; the menu's page where the menu ran it, for its text
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        in      a,(c)
        push    af
        ld      a,(all_pages)
        ld      e,a
        ld      a,NR_MMU5
        call    nr_write
        call    scr_say
        pop     af
        ld      e,a
        ld      a,NR_MMU5
        jp      nr_write

; The Bth bank in .nex order into cur_bank, and A. Keeps BC.
order_bank:
        ld      a,b
        ld      (cur_bank),a
        cp      8
        ret     nc
        ld      e,a
        ld      d,0
        ld      hl,nex_order
        add     hl,de
        ld      a,(hl)
        ld      (cur_bank),a
        ret
nex_order:
        db      5, 2, 0, 1, 3, 4, 6, 7

; ---------------------------------------------------------------- the loading screen

; What lies between a .nex's header and its banks, by the header's byte 10, as
; .nexload reads it: a palette of 512 unless bit 7 is set or a ULA, hi-res or hi-colour
; screen is there; then Layer 2, 49152; ULA, 6912; lo-res, hi-res, hi-colour, 12288 each.
; Bits 5 and 6 are V1.3's screens, which this format does not hold. scr_left: the size.
screen_size:
        ld      hl,0
        ld      (scr_left),hl
        ld      (scr_left+2),hl
        ld      a,(HDR+10)
        or      a
        ret     z
        ld      c,a
        and     $60
        ld      hl,msg_level                ; the same words as the resident message
        jp      nz,fail_hl
        ld      a,c
        and     $9a
        jr      nz,.no_palette
        ld      hl,512
        ld      (scr_left),hl
.no_palette:
        ld      hl,screen_sizes
        ld      b,5
.flag:  ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        rrc     c
        jr      nc,.absent
        push    hl
        ld      hl,(scr_left)
        add     hl,de
        ld      (scr_left),hl
        jr      nc,.no_carry
        ld      hl,scr_left+2
        inc     (hl)
.no_carry:
        pop     hl
.absent:
        djnz    .flag
        ret
screen_sizes:
        dw      49152, 6912, 12288, 12288, 12288

; Every SCR1 block before any file is made: one for each 16K of the screen, in range,
; no index given twice, and none at all if the header lists no screen.
; The screen into the file, 16K at a time through WORK, under both CRCs. Each is
; decoded as a BNK1 is, its stream SCR1 with its index.
write_screen:
        ld      a,(scr_chunks)
        or      a
        ret     z
        xor     a
.chunk: ld      (scr_now),a
        call    walk_begin
        ld      ix,PK_AT+18                 ; the SCR1 blocks the first walk noted (none walk after)
        call    pak_call
.find:  call    walk_next
        jp      z,bad_patch
        ld      de,magic_scr1
        call    tag_is
        jr      nz,.find
        ld      hl,tagbuf
        ld      bc,3
        call    read_patch
        ld      a,(scr_now)
        ld      c,a
        ld      a,(tagbuf)
        cp      c
        jr      nz,.find
        ld      hl,blk_pos
        ld      de,three
        call    add32                       ; (HL then at blk_len, which follows blk_pos)
        ld      de,three
        call    sub32
        ld      de,WORK
        ld      hl,(tagbuf+1)
        ld      a,h
        or      l
        jr      z,.zeros
        add     hl,de
        call    zx_bounds
        call    src_patch
        ld      de,magic_scr1
        ld      a,(scr_now)
        ld      c,a
        ld      hl,blk_pos
        call    block_decode
        ld      hl,(zx_end)
        or      a
        sbc     hl,de
        jp      nz,bad_patch
.zeros: call    fill_zeros
        ld      bc,BANK_SIZE                ; this much of it is the screen
        ld      hl,(scr_left+2)
        ld      a,h
        or      l
        jr      nz,.full
        ld      hl,(scr_left)
        or      a
        sbc     hl,bc
        jr      nc,.full
        ld      bc,(scr_left)
.full:  ld      hl,(tagbuf+1)               ; no more than the screen has room for
        or      a
        sbc     hl,bc
        jr      c,.fits
        jp      nz,bad_patch
.fits:  ld      hl,scr_left
        ld      a,(hl)
        sub     c
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,b
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,0
        ld      (hl),a
        push    bc
        ld      hl,WORK
        call    crc_update
        pop     bc
        ld      hl,WORK
        call    write_out
        ld      a,(scr_chunks)
        ld      c,a
        ld      a,(scr_now)
        inc     a
        cp      c
        jp      c,.chunk
        ret

; NZ when the header lists bank A.
header_has:
        ld      e,a
        ld      d,0
        ld      hl,HDR+18
        add     hl,de
        ld      a,(hl)
        or      a
        ret

; Run the big part's routine at IX (SET3, and checks made once before any file), from the menu's
; page, mapped at 0x6000 for it: WORK holds nothing at these points. The page that was there is put
; back. AF, DE and HL come back from the routine.
; The packed .nex's routine at IX, from its page at 0x6000 the same way; nothing (NC) without one.
pak_call:
        ld      a,(pak_page)
        or      a
        ret     z
        jr      big_call_a
big_call:
        ld      a,(all_pages)
big_call_a:
        push    af
        ld      bc,NR_SELECT
        ld      a,NR_MMU3
        out     (c),a
        inc     b
        in      a,(c)
        pop     bc                          ; B: the page
        push    af
        push    de
        ld      e,b
        ld      a,NR_MMU3
        call    nr_write
        pop     de
        call    .go
        pop     bc
        push    af
        push    de
        ld      e,b
        ld      a,NR_MMU3
        call    nr_write
        pop     de
        pop     af
        ret
.go:    jp      (ix)

; Create the output on the system drive.
create_out:
        push    hl
        ld      a,'$'
        ld      b,FA_CREATE
        rst     $08
        db      F_OPEN
        pop     hl
        jr      c,.none
        ld      (oh),a
        ld      (out_name),hl               ; only now is there a file to delete
        jp      after_os
.none:  ld      hl,msg_write
        jp      fail_hl

; Write BC bytes from HL, counting them; anything less is an error.
write_out:
        push    bc
        ld      a,(oh)
        rst     $08
        db      F_WRITE
        pop     de
        jr      c,create_out.none
        ld      a,b
        cp      d
        jr      nz,create_out.none
        ld      a,c
        cp      e
        jr      nz,create_out.none
        ld      hl,(out_len)                ; (an output is below 16MB: its top byte stays 0)
        add     hl,de
        ld      (out_len),hl
        jr      nc,.added
        ld      hl,out_len+2
        inc     (hl)
.added: jp      after_os

; Close the output, keeping its name for a delete if something later fails.
close_out:
        ld      a,(oh)
        rst     $08
        db      F_CLOSE
        jr      c,create_out.none
        xor     a
        ld      (oh),a
        ld      a,(ver_original)            ; a .nex is not done until checked
        ld      (oh_done),a
        jp      after_os

; ------------------------------------------------------------------ memory

; Pages, the 8K's stack, 0x6000-0xBFFF mapped: the key state, CRC tables.
work_begin:
        call    any_set                     ; three pages for the sets, however many
        ld      b,PAGES
        jr      z,.tape
        ld      b,PAGES + SET_PAGES
.tape:  ld      a,(game_kind)               ; a tape's table, after all the others
        cp      KIND_TAP
        jr      c,.alloc
        ld      a,b
        add     a,TAPE_PAGES
        ld      b,a
.alloc: ld      a,b
        ld      (page_goal),a
.more:  call    .one
        jr      nc,.none
        djnz    .more
        ld      a,(ver_original)            ; the bare .nex with the fix on: one more, to pack it, if there is one
        ld      hl,menu_route
        or      (hl)
        call    z,.one
        pop     hl                          ; the return address, to the new stack
        di
        ld      sp,stack_top
        push    hl
        ld      a,1
        ld      (mapped),a
        call    map_std
        ld      hl,BANK_INDEX
        ld      de,BANK_INDEX+1
        ld      bc,IO_CLEAR_END-BANK_INDEX-1
        ld      (hl),0
        ldir
        call    crc_make
        ld      ix,big_look                 ; the patching look, in a page of its own if there is one
        jp      big_call
.none:  ld      a,(page_goal)               ; 6, 9, 12 or 15 pages: the message for that many
        sub     PAGES
        ld      e,a
        ld      d,0
        ld      hl,ram_msgs
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ex      de,hl
        jp      fail_hl
.one:   push    bc
        ld      hl,BANK_ALLOC
        call    ide_bank
        ld      a,e
        pop     bc
        ret     nc
        ld      hl,page_count
        ld      e,(hl)
        inc     (hl)
        ld      d,0
        ld      hl,all_pages
        add     hl,de
        ld      (hl),a
        scf
        ret
ram_msgs:       dw msg_ram                  ; 3 bytes apart, as the pages go up in threes
                db 0
                dw msg_ram_set
                db 0
                dw msg_ram_two
                db 0
                dw msg_ram_tape2            ; a tape and two sets: only with a tape's first part in

; ---- page_list: W0, W1, IO, sites x 3, set x 3.


map_std:
        ld      hl,page_list
        jp      map3

map_iopage:
        ld      a,(page_list+2)
map_slot5:
        ld      e,a
        ld      a,NR_MMU5
        jp      nr_write

; The caller's paging, its stack and all done with. A is what %X becomes.
done:   ld      (handoff),a
        di
        call    unmap
        ld      sp,(entry_sp)
        call    finish
        ld      hl,$5c3b                    ; FLAGS: the Enter that chose is spent
        res     5,(hl)
        ld      a,(handoff)
        ld      e,a
        ld      d,0
        ld      hl,$0100                    ; set, not an array
        ld      bc,HANDOFF_VAR
        exx
        ld      de,IDE_INTEGER_VAR
        call    p3dos
        push    af
        ld      a,(interrupts)
        or      a
        jr      z,.di
        ei
.di:    pop     af
        ld      hl,msg_no_os
        ccf                                 ; carry was success: now it is failure
        ld      a,0
        ret     c
        or      a
        ret

; ----------------------------------------------------------------- the checks

; The right game and an undamaged patch, before anything is decompressed. The game is
; absorbed once, and each target of its length tried from a copy of that state, so that
; it is never read again for another entry. A wrong game: on to the next file there is.
unlock:
        ld      a,(pre_done)                ; made during the menu (pre_keep): the key state as it left it
        or      a
        jr      z,.full
        dec     a
        ld      (tgt_buf),a
        call    state_keep
        jp      check_out1
.full:  call    absorb_game
        call    walk_begin
.next:  call    walk_next
        jr      z,.wrong
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.next
        ld      hl,tgt_buf
        ld      bc,TARGET_FIXED
        call    read_patch
        ld      a,(tgt_buf+1)
        call    kind_readable
        jr      nz,.next
        ld      hl,tgt_buf+2
        ld      de,gsize
        call    same_tag
        jr      nz,.next
        ld      de,magic_tgt1
        ld      a,(tgt_buf)
        ld      c,a
        call    stream_open
        ld      hl,tgt_buf+6
        ld      bc,24
        call    rc4_xor
        ld      hl,tgt_buf+6
        ld      de,wrap_check
        ld      b,8
.chk:   ld      a,(de)
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        djnz    .chk
        call    make_master
        jp      check_file
.wrong: ld      hl,gh
        call    close_at
        di
        ld      a,1
        ld      (seen_wrong),a
        call    next_game
        di
        jr      nc,unlock
        jp      refuse_game

; s[n] = n.
state_new:
        ld      hl,rc4_s
        xor     a
.fill:  ld      (hl),a
        inc     hl
        inc     a
        jr      nz,.fill
        ld      (s_i),a
        ld      (s_j),a
        ret

; The state made so far becomes the base that streams start from.
state_keep:
        ld      hl,rc4_s
        ld      de,rc4_base
        ld      bc,256
        ldir
        ld      a,(s_i)
        ld      (base_i),a
        ld      a,(s_j)
        ld      (base_j),a
        ret

; Keyed by the master key: nonce, key, nonce, KEY_ROUNDS times.
make_master:
        call    state_new
        ld      b,KEY_ROUNDS
.round: push    bc
        ld      hl,nonce
        ld      bc,16
        call    rc4_absorb
        ld      hl,tgt_key
        ld      bc,16
        call    rc4_absorb
        ld      hl,nonce
        ld      bc,16
        call    rc4_absorb
        pop     bc
        djnz    .round
        jr      state_keep

; Keyed by the game: nonce, the whole file, nonce.
absorb_game:
        call    state_new
        ld      hl,nonce
        ld      bc,16
        call    rc4_absorb
        call    src_game
        ld      a,(gh)
        ld      hl,zero32
        ld      de,gsize
        call    absorb_range
        call    part_more                   ; a set's further files, in order
        ld      hl,nonce
        ld      bc,16
        call    rc4_absorb
        jr      state_keep

; Absorb file A from the position at HL, for the length at DE. The source is plain.
absorb_range:
        ld      (src_handle),a
        push    de
        call    seek_file
        pop     hl
        ld      de,src_left
        call    copy4
.chunk: ld      hl,src_left
        call    is_zero32
        ret     z
        call    src_refill
        call    src_avail
        call    rc4_absorb
        jr      .chunk

; The keyed check: under the master state, CHK1 and 0, then the file but for the check
; field; 256 dropped; the next 16 must be the field. Then OUT1, which is all right to read.
check_file:
        ld      de,magic_chk1
        ld      c,0
        call    stream_start
        call    use_iobuf
        xor     a
        ld      (src_crypt),a
        ld      hl,msg_damaged
        ld      (src_bad),hl
        ld      a,(ph)
        ld      hl,zero32
        ld      de,check_at
        call    absorb_range
        ld      hl,psize
        ld      de,left
        call    copy4
        ld      hl,left
        ld      de,file_header
        call    sub32
        ld      a,(ph)
        ld      hl,file_header
        ld      de,left
        call    absorb_range
        call    stream_drop
        ld      hl,check_at
        call    seek_patch
        ld      hl,check_buf
        ld      bc,16
        call    read_patch
        ld      hl,check_buf
        ld      bc,16
        call    rc4_xor
        ld      hl,check_buf
        ld      b,16
.cmp:   ld      a,(hl)
        or      a
        jp      nz,bad_patch
        inc     hl
        djnz    .cmp
check_out1:
        ld      de,magic_out1
        ld      c,0
        call    stream_open
        ld      hl,out_rec
        call    seek_patch
        ld      hl,out_buf
        ld      bc,8
        call    read_patch
        ld      hl,out_buf
        ld      bc,8
        call    rc4_xor
        ld      hl,out_buf
        ld      de,want
        ld      bc,8
        ldir
        ret

; BC = what is in the buffer from HL.
src_avail:
        ld      a,(src_end_hi)
        ld      b,a
        ld      c,0
        push    hl
        ex      de,hl
        ld      h,b
        ld      l,c
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        pop     hl
        ret

; Encrypted, from the patch, with damage reported as the patch's.
src_patch:
        call    use_iobuf
src_patch_crypt:
        ld      a,1
        ld      hl,msg_damaged
        jr      src_kind
; Plain, from the game, with damage reported as the game's.
src_game:
        call    use_iobuf
        xor     a
        ld      hl,msg_game_bad
src_kind:
        ld      (src_crypt),a
        ld      (src_bad),hl
        ret

use_smallbuf:
        ld      a,SMALLBUF_END_HI
        ld      hl,SMALLBUF_SIZE
        jr      use_buf
use_iobuf:
        ld      a,IOBUF_END_HI
        ld      hl,IOBUF_SIZE
use_buf:
        ld      (src_end_hi),a
        ld      (src_chunk),hl
        ret

; ------------------------------------------------------------------- key stream

; The stream for one use: DE a tag, C its index.
stream_open:
        call    stream_start
stream_drop:
        ld      hl,smallbuf                 ; the first 256 go nowhere that matters
        ld      bc,256
        jr      rc4_xor

; A copy of the base with the tag and index absorbed.
stream_start:
        ld      hl,tmp5
        ex      de,hl
        push    bc
        call    copy4
        pop     bc
        ld      a,c
        ld      (de),a
        ld      hl,rc4_base
        ld      de,rc4_s
        ld      bc,256
        ldir
        ld      a,(base_i)
        ld      (s_i),a
        ld      a,(base_j)
        ld      (s_j),a
        ld      hl,tmp5
        ld      bc,5
        jr      rc4_absorb

; XOR BC bytes at HL with the stream: the bytes through HL', counted in rounds of 256 by B and
; B', 108 T-states each. Uses BC' and HL'.
rc4_xor:
        ld      a,b
        or      c
        ret     z
        push    hl
        ld      a,c                         ; B' rounds, B the first one's count (0: 256)
        or      a
        jr      z,.even
        inc     b
.even:  push    bc
        exx
        pop     bc
        pop     hl
        exx
        ld      b,a
        ld      a,(s_i)
        ld      e,a
        ld      d,high rc4_s
        ld      a,(s_j)
        ld      l,a
        ld      h,d
.byte:  inc     e
        ld      a,(de)                      ; s[i]
        ld      c,a
        add     a,l
        ld      l,a
        ld      a,(hl)                      ; s[j]
        ld      (de),a
        ld      (hl),c
        add     a,c
        ld      c,l
        ld      l,a
        ld      a,(hl)                      ; s[s[i] + s[j]]
        ld      l,c
        exx
        xor     (hl)
        ld      (hl),a
        inc     hl
        exx
        djnz    .byte
        exx
        dec     b
        exx
        jr      nz,.byte
        ld      a,e
        ld      (s_i),a
        ld      a,l
        ld      (s_j),a
        ret

; Absorb BC bytes at HL into the state.
rc4_absorb:
        ld      a,b
        or      c
        ret     z
        push    hl
        pop     ix
        ld      a,(s_i)
        ld      e,a
        ld      d,high rc4_s
        ld      a,(s_j)
        ld      l,a
        ld      h,d
.byte:  inc     e
        ld      a,(de)
        add     a,l
        add     a,(ix+0)
        ld      l,a
        inc     ix
        ld      a,(de)                      ; swap s[i], s[j]
        ex      af,af'
        ld      a,(hl)
        ld      (de),a
        ex      af,af'
        ld      (hl),a
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        ld      a,e
        ld      (s_i),a
        ld      a,l
        ld      (s_j),a
        ret

; -------------------------------------------------------------------- CRC-32

; The tables, in the I/O page.
crc_make:
        ld      c,0
.n:     ld      e,c
        ld      d,0
        ld      l,d
        ld      h,d
        ld      b,8
.bit:   srl     h
        rr      l
        rr      d
        rr      e
        jr      nc,.skip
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
.skip:  djnz    .bit
        push    hl                          ; bytes 2, 3
        ld      l,c
        ld      h,high CRC_T0
        ld      (hl),e
        inc     h
        ld      (hl),d
        pop     de
        inc     h
        ld      (hl),e
        inc     h
        ld      (hl),d
        inc     c
        jr      nz,.n
        ret

; Run BC bytes at HL through the CRC at crc: the bytes through HL', counted in rounds of 256 by
; B' and C', 119 T-states each.
crc_update:
        ld      a,b
        or      c
        ret     z
        ld      a,c                         ; B' the first round's count (0: 256), C' the rounds
        ld      c,b
        or      a
        jr      z,.even
        inc     c
.even:  ld      b,a
        push    hl
        push    bc
        exx
        pop     bc
        pop     hl
        exx
        ld      de,(crc)
        ld      bc,(crc+2)
        exx
.byte:  ld      a,(hl)
        inc     hl
        exx
        xor     e
        ld      l,a
        ld      h,high CRC_T0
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
        djnz    .byte
        dec     c
        jr      nz,.byte
        exx
        ld      (crc),de
        ld      (crc+2),bc
        ret

; ------------------------------------------------------------------ the source

; Bytes from a file, through the key stream if src_crypt, in chunks that end
; at the end of the buffer. HL is the read pointer; a buffer it has reached the
; end of is refilled. src_get is what all the decoders use.

; Start reading: A the file, the record at HL (position, length) as the source.
; HL comes back at the end of the empty buffer.
src_open:
        ld      (src_handle),a
        push    hl
        call    seek_file
        pop     hl
        ld      de,4
        add     hl,de
        ld      de,src_left
        call    copy4
src_empty:
        ld      a,(src_end_hi)
        ld      h,a
        ld      l,0
        ret

; A = the next byte; HL moves on. BC and DE are kept.
src_get:
        ld      a,(src_end_hi)
        cp      h
        jr      z,.refill
        ld      a,(hl)
        inc     hl
        ret
.refill:
        call    src_refill
        ld      a,(hl)
        inc     hl
        ret

; Fill the buffer's end with up to a chunk; HL at its start, A kept. Nothing
; left is the source's damage.
src_refill:
        push    af
        push    bc
        push    de
        ld      hl,(src_left+2)
        ld      a,h
        or      l
        ld      bc,(src_chunk)
        jr      nz,.got
        ld      hl,(src_left)
        ld      a,h
        or      l
        jr      nz,.some
        ld      hl,(src_bad)
        jp      fail_hl
.some:  or      a
        sbc     hl,bc
        jr      nc,.got
        ld      bc,(src_left)
.got:   ld      hl,src_left                 ; what is left comes down
        ld      a,(hl)
        sub     c
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,b
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,0
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,0
        ld      (hl),a
        ld      a,(src_end_hi)
        ld      h,a
        ld      l,0
        or      a
        sbc     hl,bc                       ; HL = the chunk's start
        push    hl
        push    bc
        ld      a,(src_handle)
        ld      de,(src_bad)
        call    read_exact
        pop     bc
        pop     hl
        push    hl
        ld      a,(src_crypt)
        or      a
        call    nz,rc4_xor
        pop     hl
        pop     de
        pop     bc
        pop     af
        ret

; Copy BC bytes from the source to DE, across as many refills as it takes.
src_copy:
        push    af
.more:  ld      a,b
        or      c
        jr      z,.end
        ld      a,(src_end_hi)
        cp      h
        call    z,src_refill
        push    bc                          ; wanted
        push    de                          ; destination
        ld      d,a                         ; the buffer's end (A kept by the refill)
        ld      e,0
        ex      de,hl
        or      a
        sbc     hl,de                       ; HL = what there is
        ex      de,hl                       ; DE = that, HL = the source
        push    hl
        ld      h,b
        ld      l,c
        or      a
        sbc     hl,de
        jr      nc,.part
        ld      d,b                         ; all that is wanted is there
        ld      e,c
.part:  pop     hl
        ld      b,d
        ld      c,e                         ; BC = this time's count
        pop     de
        ex      (sp),hl                     ; HL = wanted; stack = the source
        or      a
        sbc     hl,bc
        ex      (sp),hl                     ; stack = wanted now; HL = the source
        ldir
        pop     bc
        jr      .more
.end:   pop     af
        ret

; ------------------------------------------------------------------- ZX0

; Decode a stream from the source to DE, which must stay below zx_end. A ZX0
; stream that is longer, that copies from before zx_start, that runs out, or
; that leaves bytes over, is damage: nothing reaches outside the buffer.
; Standard format, version 2. DE comes back after the last byte.
zx0_decode:
        ld      hl,$ffff
        ld      (zx_last),hl
        call    src_empty
        ld      bc,0
        ld      a,$80
.literals:
        call    .elias
        call    .room
        call    src_copy
        add     a,a
        jr      c,.new_offset
        ld      bc,0
        call    .elias
.copy:  call    .room
        push    af
        push    hl
        ld      h,d                         ; produced + (negative offset) must carry
        ld      l,e
        push    de
        ld      de,(zx_start)
        or      a
        sbc     hl,de
        ld      de,(zx_last)
        add     hl,de
        pop     de
        jr      nc,.bad
        ld      hl,(zx_last)
        add     hl,de
        ldir
        pop     hl
        pop     af
        add     a,a
        ld      bc,0
        jr      nc,.literals
.new_offset:
        ld      c,$fe
.msb:   add     a,a
        jr      nz,.msb1
        call    src_get
        scf
        rla
.msb1:  jr      c,.msb_end
        add     a,a
        rl      c
        jr      .msb
.msb_end:
        inc     c
        jr      z,.end
        ld      b,c
        push    af
        call    src_get
        ld      c,a
        pop     af
        rr      b
        rr      c
        ld      (zx_last),bc
        ld      bc,1
        call    nc,.back
        inc     bc
        jr      .copy
.end:   ; the marker: nothing may be left over
        ld      a,(src_end_hi)
        cp      h
        jr      nz,.bad
        ld      a,l
        or      a
        jr      nz,.bad
        ld      hl,src_left
        call    is_zero32
        ret     z
.bad:   ld      hl,msg_damaged
        jp      fail_hl
.elias: inc     c
.loop:  add     a,a
        jr      nz,.skip
        call    src_get
        scf
        rla
.skip:  ret     c
.back:  add     a,a
        rl      c
        rl      b
        jr      nc,.loop
        jr      .bad
; BC bytes more at DE must be possible, and BC not zero. Keeps all but flags.
.room:  push    af
        ld      a,b
        or      c
        jr      z,.bad
        push    hl
        ld      h,d
        ld      l,e
        add     hl,bc
        jr      c,.bad
        push    de
        ld      de,(zx_end)
        or      a
        sbc     hl,de
        pop     de
        jr      z,.fits
        jr      nc,.bad
.fits:  pop     hl
        pop     af
        ret

; Where a decode is bounded: from DE, up to HL.
zx_bounds:
        ld      (zx_end),hl
        ld      (zx_start),de
        ret

; A block from the patch, tag DE, index C, place HL, through its key stream
; into the bounds set by zx_bounds; DE comes back after the last byte.
block_decode:
        push    hl
        call    stream_open
        pop     hl
; The same with the stream already open.
block_decode_open:
        ld      a,(ph)
        call    src_open
        ld      de,(zx_start)
        jp      zx0_decode

; NEX1 into HDR: exactly 512 bytes.
decode_nex_header:
        call    src_patch
        ld      de,HDR
        ld      hl,HDR+512
        call    zx_bounds
        ld      de,magic_nex1
        ld      c,0
        ld      hl,nex_rec
        call    block_decode
        ld      hl,HDR+512
        or      a
        sbc     hl,de
        jp      nz,bad_patch
        ld      hl,HDR
        ld      de,nex_magic
        call    same_tag
        ret     z
        jp      bad_patch

; A table into its three pages (page_list at t_base): the record at HL, tag DE,
; index C. HL comes back with its length, the pages still mapped.
decode_table:
        ld      a,high TABLE_END
; The same, ending no later than A x 256.
decode_to:
        push    hl
        push    af
        push    de
        push    bc
        cp      high SET_END                ; a set's chunk: read 4K at a time, into its pages after what
        ld      a,SETBUF_END_HI             ; it decodes to, not 256 into the 8K
        ld      hl,SETBUF_SIZE
        call    z,use_buf
        call    nz,use_smallbuf
        call    src_patch_crypt
        pop     bc
        pop     de
        call    stream_open                 ; before the table's pages cover the base
        ld      hl,(t_base)
        call    map3
        pop     af
        ld      h,a
        ld      l,0
        ld      de,WORK
        call    zx_bounds
        pop     hl
        call    block_decode_open
        ex      de,hl
        ld      de,WORK
        or      a
        sbc     hl,de
        ret

; SIT1. sit_len: its length, 0 if the block is empty.
decode_sites:
        ld      hl,sit_rec+4
        call    is_zero32
        ret     z
        ld      hl,page_list+3
        ld      (t_base),hl
        ld      hl,sit_rec
        ld      de,magic_sit1
        ld      c,0
        call    decode_table
        push    hl
        call    map_std
        pop     hl
        ld      (sit_len),hl
        ld      de,2                        ; a count, at least
        or      a
        sbc     hl,de
        ret     nc
        jp      bad_patch

; NZ when a set or toggle is chosen.
any_set:
        ld      hl,set_choices
        ld      b,SLOTS
        xor     a
.o:     or      (hl)
        inc     hl
        djnz    .o
        or      a
        ret

; After the last bank: nothing left of any chosen set. A chunk in the wrong order, or for a bank
; the header does not list, is never reached, and being left over is damage.
sets_left:
        ld      hl,set_recs+4
        ld      b,SLOTS
.left:  push    hl
        call    is_zero32
        pop     hl
        jp      nz,bad_patch
        ld      de,REC
        add     hl,de
        djnz    .left
        ret

; The chosen sets, before any file is made: each one's CRC taken into what the output must be,
; and its cursor at its first chunk. Each chunk is decoded and checked once, as its bank is
; written (bank_sets), and what is left of any after the last bank is damage (sets_left). As they
; touch different bytes and the file's length and layout are the same:
; CRC(all) = CRC(base) XOR each (CRC(set) XOR CRC(base)).
check_sets:
        call    any_set
        ret     z
        ld      a,1
; Each chosen set's cursor at its first chunk, the others' at none. A not 0: its CRC taken in too.
sets_open:
        ld      (set_crc_too),a
        ld      hl,'S' + 'E' * 256
        ld      (set_tag),hl
        ld      a,'B'
        ld      (set_tag+2),a
        ld      hl,set_recs
        ld      b,REC * SLOTS
.clr:   ld      (hl),0
        inc     hl
        djnz    .clr
        xor     a
.kind:  ld      (cur_kind),a
        ld      c,a
        ld      b,0
        ld      hl,set_choices
        add     hl,bc
        ld      a,(hl)
        or      a
        jp      z,.none
        ld      (cur_n),a
        ld      ix,big_find_any
        call    big_call
        ld      a,(tagbuf+4)                ; past its fixed part and name
        add     a,SET_FIXED
        ld      l,a
        ld      h,0
        ld      ix,big_extras               ; and a SET3's need, banks and table's indices
        call    big_call
        ld      (left),hl
        ld      l,h
        ld      (left+2),hl
        ld      hl,blk_pos
        ld      de,left
        call    add32
        ld      hl,blk_len
        ld      de,left
        call    sub32
        ld      hl,blk_len                  ; a CRC, at least
        ld      de,four
        call    sub32
        jp      c,bad_patch
        ld      a,(set_crc_too)
        or      a
        jr      z,.past
        ld      a,(cur_stream)
        ld      (set_tag+3),a
        ld      de,set_tag
        ld      c,SET_CRC_INDEX
        call    stream_open
        ld      hl,blk_pos
        call    seek_patch
        ld      hl,tmp5
        ld      bc,4
        call    read_patch
        ld      hl,tmp5
        ld      bc,4
        call    rc4_xor
        ld      ix,big_term                 ; with a SET3 chosen, its table's term
        call    big_call
        ld      hl,want
        ld      de,tmp5
        ld      bc,out_buf
        ld      a,4
.xor:   push    af
        ld      a,(bc)
        ex      de,hl
        xor     (hl)
        ex      de,hl
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        inc     bc
        pop     af
        dec     a
        jr      nz,.xor
.past:  ld      hl,blk_pos
        ld      de,four
        call    add32
        ld      ix,big_past                 ; and a SET3's carrier CRC and table
        call    big_call
        call    rec_of_kind
        ex      de,hl
        ld      hl,blk_pos
        ld      bc,8
        ldir
        ld      a,(cur_stream)
        ld      (de),a
.none:  ld      a,(cur_kind)
        inc     a
        cp      SLOTS
        jp      c,.kind
        ret

; HL at slot (cur_kind)'s cursor.
rec_of_kind:
        ld      a,(cur_kind)
        ld      l,a
        add     a,a
        add     a,a
        add     a,a
        add     a,l
        ld      l,a
        ld      h,0
        ld      de,set_recs
        add     hl,de
        ret

; Bank (cur_bank): each chosen set's chunk for it, if it has one, decoded and checked one at a
; time in the same three pages, and with A not 0 applied to WORK as it comes. Sets chosen together
; must touch different bytes, even if they write the same: that is what lets their CRCs be
; combined. So no bit may be set in two: the bits taken so far are kept at ACC, after the most a
; chunk decodes to. t_len is the last one's length, 0 for none, for the .nex writer.
bank_sets:
        ld      (set_crc_too),a
        call    any_set
        ret     z
        ld      hl,page_list+3+SET_PAGES
        ld      (t_base),hl
        call    map3
        ld      hl,ACC
        ld      de,ACC+1
        ld      bc,BITMAP-1
        xor     a
        ld      (hl),a
        ldir
.slot:  ld      (cur_kind),a
        call    map_std
        ld      ix,big_slot                 ; chosen, and on a bank a SET3 adds only the SET3
        call    big_call
        jr      z,.next
        call    next_chunk
        ld      hl,(t_len)
        ld      a,h
        or      l
        jr      z,.next
        ld      hl,(t_base)
        call    map3
        ld      hl,WORK
        ld      de,ACC
.both:  ld      a,(de)
        and     (hl)
        jp      nz,bad_patch
        ld      a,(de)
        or      (hl)
        ld      (de),a
        inc     hl
        inc     de
        ld      a,d
        cp      high TABLE_END
        jr      nz,.both
        call    map_std
        ld      a,(set_crc_too)
        or      a
        call    nz,apply_chunk
.next:  ld      a,(cur_kind)
        inc     a
        cp      SLOTS
        jr      c,.slot
        jp      map_std

; Slot (cur_kind)'s next chunk, if it is for bank (cur_bank), into the sets' pages: 1 byte bank,
; 2 bytes stream length, the stream. It must be a bitmap and exactly as many bytes as the bitmap
; has bits, at least one. Its length goes in t_len, or 0 if none.
next_chunk:
        ld      hl,0
        ld      (t_len),hl
        call    rec_of_kind
        ld      de,blk_pos
        ld      bc,8
        ldir
        ld      a,(hl)
        ld      (set_tag+3),a
        ld      hl,blk_len
        call    is_zero32
        ret     z
        ld      hl,blk_len
        ld      de,three
        call    sub32
        jp      c,bad_patch
        ld      hl,blk_pos
        call    seek_patch
        ld      hl,tagbuf
        ld      bc,3
        call    read_patch
        ld      a,(cur_bank)
        ld      hl,tagbuf
        cp      (hl)
        ret     nz
        ld      hl,blk_pos
        ld      de,three
        call    add32
        ld      hl,(tagbuf+1)
        ld      (work32),hl
        ld      hl,0
        ld      (work32+2),hl
        ld      hl,blk_len                  ; it must fit in what is left of the block
        ld      de,work32
        call    sub32
        jp      c,bad_patch
        ld      hl,blk_pos                  ; the cursor goes past it
        ld      de,work32
        call    add32
        call    rec_of_kind
        ex      de,hl
        ld      hl,blk_pos
        ld      bc,8
        ldir
        ld      hl,blk_pos                  ; and the stream is the source
        ld      de,work32
        call    sub32
        ld      hl,work32
        ld      de,blk_len
        call    copy4
        ld      a,(cur_bank)
        ld      c,a
        ld      hl,blk_pos
        ld      de,set_tag
        ld      a,high SET_END
        call    decode_to
        push    hl
        ld      de,BITMAP+1
        or      a
        sbc     hl,de
        jp      c,bad_patch
        ex      de,hl
        inc     de                          ; DE: the bytes after the bitmap
        ld      hl,WORK
.byte:  ld      a,(hl)
        inc     a
        jr      nz,.some
        ld      a,e                         ; all eight bits: 8 at once
        sub     8
        ld      e,a
        jr      nc,.on
        dec     d
        jr      .on
.some:  dec     a
.bit:   add     a,a
        jr      nc,.clear
        dec     de
.clear: jr      nz,.bit
.on:    inc     hl
        ld      a,h
        cp      high (WORK+BITMAP)
        jr      nz,.byte
        ld      a,d
        or      e
        jp      nz,bad_patch
        call    map_std
        pop     hl
        ld      (t_len),hl
        ret

; The chunk in the sets' pages (t_base) onto the bank in WORK: for each bit of its bitmap set, the
; next of its bytes. MMU5 holds its first page, the bitmap at 0xA000 and its bytes from 0xA800;
; MMU4 its second page, then its third, for the bytes after those, from 0x8000; MMU3 a half of the
; bank at a time. A bitmap byte with all eight bits set copies eight at once. map_std after.
apply_chunk:
        ld      hl,(t_base)
        ld      a,(hl)
        inc     hl
        ld      e,(hl)
        push    af
        ld      a,NR_MMU4
        call    nr_write
        pop     af
        call    map_slot5
        ld      ix,$a000
        ld      hl,$a800
        call    .half                       ; WORK's first page at 0x6000, as map_std left it
        push    hl
        ld      a,(page_list+1)
        ld      e,a
        ld      a,NR_MMU3
        call    nr_write
        pop     hl
.half:  ld      de,WORK
.byte:  ld      a,(ix+0)
        inc     ix
        or      a
        jr      z,.none
        ld      c,a
        inc     a
        jr      nz,.bits
        ld      a,l                         ; all eight, unless they reach the end of a page
        cp      $f8
        jr      nc,.bits
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        jr      .next
.bits:  ld      b,8
.bit:   sla     c
        jr      nc,.keep
        ld      a,(hl)
        ld      (de),a
        inc     l
        call    z,.page
.keep:  inc     de
        djnz    .bit
        jr      .next
.none:  ld      a,e
        add     a,8
        ld      e,a
        jr      nc,.next
        inc     d
.next:  ld      a,d
        cp      high (WORK + $2000)
        jr      nz,.byte
        ret
; L has wrapped: on past 0xBFFF to the second page at 0x8000, or past it to the third, there too.
.page:  inc     h
        ld      a,h
        cp      $c0
        jr      z,.at
        cp      $a0
        ret     nz
        push    bc
        push    de
        ld      hl,(t_base)
        inc     hl
        inc     hl
        ld      e,(hl)
        ld      a,NR_MMU4
        call    nr_write
        pop     de
        pop     bc
.at:    ld      hl,$8000
        ret

; ---------------------------------------------------------------- the patch's banks

; IX at bank (cur_bank)'s entry in the index; Z when the patch has no such bank.
bank_index_entry:
        ld      a,(cur_bank)
        ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,de
        add     hl,hl                       ; x 10
        ld      de,BANK_INDEX
        add     hl,de
        push    hl
        pop     ix
        ld      a,(ix+0)
        or      (ix+1)
        or      (ix+2)
        or      (ix+3)
        ret

; Bank (cur_bank) from the patch into WORK, zeros to its end.
decode_patch_bank:
        call    bank_index_entry
        ld      l,(ix+8)
        ld      h,(ix+9)
        ld      a,h
        or      l
        ld      de,WORK
        jr      z,fill_zeros
        add     hl,de
        call    zx_bounds
        call    src_patch
        ld      de,magic_bnk1
        ld      a,(cur_bank)
        ld      c,a
        push    ix
        pop     hl
        call    block_decode
        ld      hl,(zx_end)
        or      a
        sbc     hl,de
        jp      nz,bad_patch
; Zeros from DE to the end of WORK.
fill_zeros:
        ld      hl,WORK_END
        or      a
        sbc     hl,de
        ld      a,h
        or      l
        ret     z
        ld      b,h
        ld      c,l
        ld      h,d
        ld      l,e
        ld      (hl),0
        inc     de
        dec     bc
        ld      a,b
        or      c
        ret     z
        ldir
        ret

; ------------------------------------------------------------- site table

; Map the table's byte t_off at 0xA000-0xBFFF; HL its address.
t_seek: ld      hl,(t_off)
        ld      a,h
        rlca
        rlca
        rlca
        and     7
        ld      (t_page),a
        call    t_map
        ld      hl,(t_off)
        ld      a,h
        and     $1f
        or      $a0
        ld      h,a
        ret

; Page A of the table at 0xA000.
t_map:  ld      e,a
        ld      d,0
        ld      hl,(t_base)
        add     hl,de
        ld      a,(hl)
        jp      map_slot5

; A = the table's next byte at HL, into the next page if need be. Keeps BC, DE.
t_get:  ld      a,(hl)
.inc:   inc     hl
        bit     6,h
        ret     z
        push    af
        push    bc
        push    de
        ld      a,(t_page)
        cp      2
        jr      nc,.last                    ; past the table: nothing more is read
        inc     a
        ld      (t_page),a
        call    t_map
.last:  ld      hl,$a000
        pop     de
        pop     bc
        pop     af
        ret

; Walk the sites. A=$FF: check every entry. Otherwise apply the entries of bank A
; to WORK. Leaves a table page mapped; the caller maps the I/O page again.
sites_walk:
        ld      (cur_site),a
        ld      hl,(sit_len)
        ld      (t_len),hl
        ld      hl,page_list+3
        ld      (t_base),hl
        ld      hl,(t_len)
        ld      a,h
        or      l
        ret     z
        ld      hl,0
        ld      (t_off),hl
        call    t_seek
        call    t_get
        ld      (t_count),a
        call    t_get
        ld      (t_count+1),a
        ld      hl,2
table_walk:
        ld      (t_off),hl
.site:  ld      hl,(t_count)
        ld      a,h
        or      l
        jp      z,.end
        dec     hl
        ld      (t_count),hl
        ld      hl,(t_len)                  ; five bytes, at least
        ld      de,(t_off)
        or      a
        sbc     hl,de
        ld      de,5
        or      a
        sbc     hl,de
        jp      c,bad_patch
        ld      (t_room),hl
        call    t_seek
        call    t_get
        ld      (site_bank),a
        call    t_get
        ld      (site_off),a
        call    t_get
        ld      (site_off+1),a
        call    t_get
        ld      (site_len),a
        call    t_get
        ld      (site_len+1),a
        push    hl
        ld      a,(cur_site)                ; its bank, in the checking walk
        inc     a
        jr      nz,.bank_done
        call    map_iopage
        ld      a,(site_bank)
        call    part_has
        jp      nc,bad_patch
        ld      a,(site_bank)               ; a site is in a bank the build takes from the game
        call    header_has
        jp      z,bad_patch
        ld      a,(site_bank)
        ld      (cur_bank),a
        call    bank_index_entry
        jp      nz,bad_patch
.remap: ld      a,(t_page)
        call    t_map
.bank_done:
        ld      hl,(t_room)                 ; its data must be there
        ld      de,(site_len)
        or      a
        sbc     hl,de
        jp      c,bad_patch
        ld      hl,(site_off)               ; and within a bank
        add     hl,de
        jp      c,bad_patch
        ld      bc,BANK_SIZE+1
        or      a
        sbc     hl,bc
        jp      nc,bad_patch
        pop     hl
        ld      a,(cur_site)
        ld      c,a
        ld      a,(site_bank)
        cp      c
        jr      nz,.skip
        ld      de,(site_off)
        ld      a,d
        add     a,high WORK
        ld      d,a
        ld      bc,(site_len)
.byte:  ld      a,b
        or      c
        jr      z,.skip
        call    t_get
        ld      (de),a
        inc     de
        dec     bc
        jr      .byte
.skip:  ld      hl,(t_off)
        ld      de,5
        add     hl,de
        ld      de,(site_len)
        add     hl,de
        ld      (t_off),hl
        jp      .site
.end:   ld      a,(cur_site)                ; nothing may be left over
        inc     a
        ret     nz
        ld      hl,(t_len)
        ld      de,(t_off)
        or      a
        sbc     hl,de
        ret     z
        jp      bad_patch

; -------------------------------------------------------------- the POKEs

; The chosen trainers' POKEs into POKES, in the file's order. A=0: each must be
; in a bank the header lists (a .nex); A=1: in a bank the game has (a .z80).
load_pokes:
        ld      (poke_mode),a
        xor     a
        ld      (poke_count),a
        ld      a,(trainer_count)
        or      a
        ret     z
        ld      b,a
        ld      c,0
.t:     push    bc
        ld      a,c
        call    trainer_entry
        ld      a,(ix+0)
        or      a
        jr      z,.next
        ld      a,(poke_count)              ; room?
        ld      e,a
        add     a,(ix+2)
        ld      hl,msg_too_many
        jp      c,fail_hl
        cp      POKES_HELD + 1
        jp      nc,fail_hl
        ld      (poke_count),a
        ld      l,e                         ; to POKES + 4 x old count
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,POKES
        add     hl,de
        push    hl
        push    ix
        pop     hl
        ld      de,3
        add     hl,de
        call    seek_patch
        ld      l,(ix+2)                    ; 4 bytes each
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      b,h
        ld      c,l
        pop     hl
        call    read_patch
.next:  pop     bc
        inc     c
        djnz    .t
        ld      a,(poke_count)              ; check them all
        or      a
        ret     z
        ld      b,a
        ld      hl,POKES
.check: ld      c,(hl)
        ld      a,c
        cp      112
        jp      nc,bad_patch
        inc     hl
        inc     hl
        ld      a,(hl)                      ; offset below 16384
        cp      $40
        jp      nc,bad_patch
        inc     hl
        inc     hl
        push    bc
        push    hl
        ld      a,(poke_mode)
        or      a
        ld      a,c
        jr      nz,.game
        call    header_has
        jp      z,bad_patch
        jr      .fine
.game:  call    part_has
        ld      hl,msg_poke_fix             ; only the rebuilt game has that bank
        jp      nc,fail_hl
.fine:  pop     hl
        pop     bc
        djnz    .check
        ret

; The POKEs of bank (cur_bank) into WORK, over any sets: once for each bank, as each call swaps.
apply_pokes:
        ld      a,(poke_count)
        or      a
        ret     z
        ld      b,a
        ld      hl,POKES
.p:     ld      a,(cur_bank)
        cp      (hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        jr      nz,.no
        ld      a,d
        add     a,high WORK
        ld      d,a
        ld      c,(hl)                      ; the table keeps the byte it replaces, for the cache
        ld      a,(de)                      ; (so a second call puts them back)
        ld      (hl),a
        ld      a,c
        ld      (de),a
.no:    inc     hl
        djnz    .p
        ret

magic_bnk1:     db "BNK1"
magic_scr1:     db "SCR1"
magic_chk1:     db "CHK1"
wrap_check:     db "NXC1-KEY"
zero32:         dd 0
three:          dd 3
four:           dd 4
check_at:       dd 22
file_header:    dd FILE_HEADER
msg_ram:        db "Needs 48K free RA", 'M' | $80
msg_ram_set:    db "Needs 72K free RA", 'M' | $80
msg_ram_two:    db "Needs 96K free RA", 'M' | $80
msg_write:      db "Cannot write to /tm", 'p' | $80
msg_bad_result: db "Rebuild failed: patch damage", 'd' | $80
msg_too_many:   db "Too many trainers o", 'n' | $80
msg_poke_fix:   db "Cheat needs fix O", 'N' | $80
nex_magic:      db "Next"

; ============================================== the game's own part, at the end

; What reads the game: the snapshot's, here, or for a tape one of the tape's two parts, read
; in over it from this file. Each starts with these four entries in this order.
z80_part_at:
part_parse:     jp      parse_game          ; after unlock: where the game's banks are
part_bank:      jp      decode_game_bank    ; bank (cur_bank) of the game into WORK
part_has:       jp      game_has            ; carry when the game has bank A; keeps BC
part_plain:     jp      original_plain      ; the clash fix off with no trainer
part_fix_off:   jp      z80_fix_off         ; and with one, from after unlock and part_parse
part_more:      ret                         ; nothing more to key: one file

; The clash fix off's .z80: the POKEs checked, the header, then each page, the POKEs in place.
z80_fix_off:
        ld      a,1
        call    load_pokes
        ld      hl,z80_out_name
        call    create_out
        call    write_z80_head
        ld      a,(z80_128)
        or      a
        jr      nz,.k128
        ld      hl,pages_48k
        ld      b,3
        jr      .pages
.k128:  ld      hl,pages_128k
        ld      b,8
.pages: ld      a,(hl)
        inc     hl
        ld      e,(hl)                      ; the bank
        inc     hl
        push    bc
        push    hl
        ld      hl,HDR
        ld      (hl),$ff
        inc     hl
        ld      (hl),$ff
        inc     hl
        ld      (hl),a
        ld      a,e
        ld      (cur_bank),a
        ld      hl,HDR
        ld      bc,3
        call    write_out
        call    decode_game_bank
        call    apply_pokes
        ld      hl,WORK
        ld      bc,BANK_SIZE
        call    write_out
        pop     hl
        pop     bc
        djnz    .pages
        call    close_out
        ld      a,2
        jp      done

pages_48k:
        db      8, 5, 4, 2, 5, 0
pages_128k:
        db      3, 0, 4, 1, 5, 2, 6, 3, 7, 4, 8, 5, 9, 6, 10, 7

bad_game:
        ld      hl,msg_game_bad
        jp      fail_hl

; Clash fix off, no trainer: the same bytes, under a fixed name.
original_plain:
        ld      hl,z80_out_name
        call    create_out
.chunk: ld      hl,smallbuf
        ld      bc,SMALLBUF_SIZE
        ld      a,(gh)
        rst     $08
        db      F_READ
        ld      hl,msg_game_bad
        jp      c,fail_hl
        ld      a,b
        or      c
        jr      z,.end
        ld      hl,smallbuf
        call    write_out
        jr      .chunk
.end:   jp      close_out

; The .z80's header, made version 2 if it was version 1.
write_z80_head:
        ld      hl,head
        ld      de,HDR
        ld      bc,32
        ldir
        ld      a,(z80_v1)
        or      a
        jr      z,.keep
        ld      a,(HDR+12)                  ; 255 means 1; no compression flag
        cp      255
        jr      nz,.f
        ld      a,1
.f:     and     $df
        ld      (HDR+12),a
        ld      hl,(HDR+6)
        ld      (HDR+32),hl
        ld      hl,0
        ld      (HDR+6),hl
        ld      hl,23
        ld      (HDR+30),hl
        ld      hl,HDR+34                   ; hardware mode and the rest 0
        ld      de,HDR+35
        ld      bc,20
        ld      (hl),0
        ldir
        ld      hl,HDR
        ld      bc,55
        jp      write_out
.keep:  ld      hl,head_pos
        ld      a,(gh)
        call    seek_file
        ld      hl,(z80_head_len)
        ld      bc,32
        or      a
        sbc     hl,bc
        ld      b,h
        ld      c,l
        ld      a,b
        or      c
        jr      z,.write
        ld      hl,HDR+32
        call    read_game
.write: ld      hl,HDR
        ld      bc,(z80_head_len)
        jp      write_out

head_pos:
        dd      32

; ------------------------------------------------------------- the snapshot

; The .z80's header, where its pages are. The same rules as NexClash's reader,
; as tools/nxc.py uses it: version 1 is PC not 0, a 48K block; otherwise the
; extended header, then pages. Hardware modes say 48K or 128K.
parse_game:
        ld      hl,zero32
        ld      a,(gh)
        call    seek_file
        ld      bc,0
        ld      de,30
        ld      hl,gsize
        call    below32
        jp      c,bad_game
        ld      hl,head
        ld      bc,30
        call    read_game
        ld      hl,(head+6)
        ld      a,h
        or      l
        jp      z,.v2
        ld      a,1                         ; version 1
        ld      (z80_v1),a
        ld      hl,30
        ld      (z80_head_len),hl
        ld      a,(head+12)
        cp      255
        jr      nz,.f
        ld      a,1
.f:     and     $20
        ld      (z80_packed),a
        ; v1: from offset 30, to the file's end (without the end marker)
        ld      hl,30
        ld      (v1_pos),hl
        ld      l,h
        ld      (v1_pos+2),hl
        ld      hl,gsize
        ld      de,v1_end
        call    copy4
        ld      a,(z80_packed)
        or      a
        jr      z,.v1_end
        ld      bc,0
        ld      de,34
        ld      hl,gsize
        call    below32
        jr      c,.v1_end
        ld      hl,gsize
        ld      de,work32
        call    copy4
        ld      hl,work32
        ld      de,four
        call    sub32
        ld      hl,work32
        ld      a,(gh)
        call    seek_file
        ld      hl,tmp5
        ld      bc,4
        call    read_game
        ld      hl,tmp5
        ld      de,z80_marker
        call    same_tag
        jr      nz,.v1_end
        ld      hl,work32
        ld      de,v1_end
        call    copy4
.v1_end:
        ld      a,1                         ; banks 5, 2, 0 by flag, in the v1 order
        ld      (game_pages+5*6+4),a
        ld      (game_pages+2*6+4),a
        ld      (game_pages+0*6+4),a
        ret
.v2:    ld      hl,tmp5                     ; the extended header's length
        ld      bc,2
        call    read_game
        ld      hl,head+30
        ld      de,(tmp5)
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      hl,32                       ; 32 + length, bounded
        add     hl,de
        ld      (z80_head_len),hl
        ld      bc,128 + 32 + 1
        or      a
        sbc     hl,bc
        jp      nc,bad_game
        ld      a,d
        or      a
        jp      nz,bad_game
        ld      a,e
        cp      3
        jp      c,bad_game                  ; no PC, no mode
        ld      hl,smallbuf                 ; PC, hardware mode, ...
        ld      b,0
        ld      c,e
        call    read_game
        ld      a,(smallbuf+2)
        ld      c,a
        ld      a,(tmp5)
        cp      23
        ld      a,c
        jr      nz,.v3
        ld      hl,table_128k_v2
        ld      b,6
        jr      .is128
.v3:    ld      hl,table_128k_v3
        ld      b,7
.is128: cp      (hl)
        jr      z,.yes
        inc     hl
        djnz    .is128
        jr      .pages
.yes:   ld      a,1
        ld      (z80_128),a
.pages: ld      hl,(z80_head_len)           ; walk the pages
        ld      (pos),hl
        ld      hl,0
        ld      (pos+2),hl
.page:  ld      hl,gsize
        ld      de,left
        call    copy4
        ld      hl,left
        ld      de,pos
        call    sub32
        ld      hl,left
        call    is_zero32
        jr      z,.walked
        ld      hl,left
        ld      de,three
        call    sub32
        jp      c,bad_game
        ld      hl,pos
        ld      a,(gh)
        call    seek_file
        ld      hl,tmp5
        ld      bc,3
        call    read_game
        ld      hl,pos
        ld      de,three
        call    add32
        ld      hl,(tmp5)                   ; 0xFFFF: 16384 raw
        ld      (work32),hl
        ld      hl,0
        ld      (work32+2),hl
        ld      hl,(tmp5)
        ld      a,h
        and     l
        inc     a
        jr      nz,.len
        ld      hl,BANK_SIZE
        ld      (work32),hl
.len:   ld      hl,left
        ld      de,work32
        call    sub32
        jp      c,bad_game
        call    .note_page
        ld      hl,pos
        ld      de,work32
        call    add32
        jr      .page
.walked:
        ld      a,(z80_128)                 ; all the banks it must have
        or      a
        ld      hl,pages_48k+1
        ld      b,3
        jr      z,.need
        ld      hl,pages_128k+1
        ld      b,8
.need:  ld      a,(hl)
        push    hl
        call    game_has
        pop     hl
        jp      nc,bad_game
        inc     hl
        inc     hl
        djnz    .need
        ret
; tmp5: length, page. pos: its data. The bank it holds, if any, in game_pages.
.note_page:
        ld      a,(tmp5+2)
        ld      c,a
        ld      a,(z80_128)
        or      a
        jr      z,.p48
        ld      a,c
        sub     3
        ret     c
        cp      8
        ret     nc
        jr      .store
.p48:   ld      a,c
        cp      8
        ld      a,5
        jr      z,.store
        ld      a,c
        cp      4
        ld      a,2
        jr      z,.store
        ld      a,c
        cp      5
        ret     nz
        xor     a
.store: call    page_entry
        ex      de,hl
        ld      hl,pos
        call    copy4
        ex      de,hl
        ld      bc,(tmp5)
        ld      (hl),c
        inc     hl
        ld      (hl),b                      ; (a length of 0 reads as no bank:
        ret                                 ;  it can never make one)
table_128k_v2:
        db      3, 4, 7, 9, 12, 13
table_128k_v3:
        db      4, 5, 6, 7, 9, 12, 13

; HL at bank A's entry in game_pages.
page_entry:
        add     a,a
        ld      l,a
        add     a,a
        add     a,l
        ld      l,a
        ld      h,0
        ld      de,game_pages
        add     hl,de
        ret

; Carry when the snapshot has bank A. Keeps BC.
game_has:
        cp      8
        ret     nc
        push    bc
        call    page_entry
        ld      de,4
        add     hl,de
        ld      a,(hl)
        inc     hl
        or      (hl)
        pop     bc
        ret     z                           ; none: carry clear from the OR
        scf
        ret


; Bank (cur_bank) of the game into WORK.
decode_game_bank:
        call    src_game
        ld      a,(z80_v1)
        or      a
        jr      nz,.v1
        ld      a,(cur_bank)
        call    page_entry
        ld      a,(gh)
        ld      (src_handle),a
        push    hl
        call    seek_file
        pop     hl
        ld      de,4
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d                         ; 0xFFFF: 16384 raw
        and     e
        inc     a
        jr      z,.raw
        ld      (src_left),de
        ld      hl,0
        ld      (src_left+2),hl
        call    src_empty
        ld      de,WORK
        xor     a
        ld      (run_n),a
        call    unpack                      ; the whole page, exactly 16K
        ld      hl,WORK_END
        or      a
        sbc     hl,de
        ret     z
        jp      bad_game
.raw:   ld      hl,BANK_SIZE
        ld      (src_left),hl
        ld      hl,0
        ld      (src_left+2),hl
        call    src_empty
        ld      de,WORK
        ld      bc,BANK_SIZE
        jp      src_copy
.v1:    ; one stream: on from where the last bank stopped
        ld      hl,v1_pos
        ld      a,(gh)
        ld      (src_handle),a
        call    seek_file
        ld      hl,v1_end
        ld      de,src_left
        call    copy4
        ld      hl,src_left
        ld      de,v1_pos
        call    sub32
        call    src_empty
        ld      de,WORK
        ld      a,(z80_packed)
        or      a
        jr      nz,.v1_packed
        ld      bc,BANK_SIZE
        call    src_copy
        jr      .v1_stop
.v1_packed:
        call    unpack_to_full
        ld      a,d                         ; a full bank, or the file was short
        cp      high WORK_END
        jp      nz,bad_game
.v1_stop:
        ; v1_pos = v1_end - what is unread - what is in the buffer
        push    hl
        call    src_avail
        pop     hl
        ld      (work32),bc
        ld      bc,0
        ld      (work32+2),bc
        ld      hl,work32
        ld      de,src_left
        call    add32
        ld      hl,v1_end
        ld      de,v1_pos
        call    copy4
        ld      hl,v1_pos
        ld      de,work32
        jp      sub32

; Carry clear, Z, when nothing is left in the source. HL is kept.
src_exhausted:
        ld      a,(src_end_hi)
        cp      h
        ret     nz
        ld      a,l
        or      a
        ret     nz
        push    hl
        ld      hl,src_left
        call    is_zero32
        pop     hl
        ret

; Carry when fewer than three bytes remain in the source.
few_left:
        push    hl
        push    de
        push    bc
        ld      a,(src_left+3)
        ld      c,a
        ld      a,(src_left+2)
        or      c
        ld      c,a
        ld      a,(src_left+1)
        or      c
        jr      nz,.end                     ; carry clear from the OR
        call    src_avail
        ld      a,(src_left)
        ld      l,a
        ld      h,0
        add     hl,bc
        ld      de,3
        or      a
        sbc     hl,de
.end:   pop     bc
        pop     de
        pop     hl
        ret

; A .z80 page's run-length data, into DE. unpack takes the whole source, and
; more output than the bank holds is refused. unpack_to_full stops when the
; bank is full, keeping a run that continues for the next.
unpack_to_full:
        ld      a,1
        jr      unpack_go
unpack: xor     a
unpack_go:
        ld      (unpack_stop),a
.next:  ld      a,(run_n)
        or      a
        jr      nz,.run
        ld      a,(unpack_stop)
        or      a
        jr      z,.src
        ld      a,d                         ; full?
        cp      high WORK_END
        ret     z
.src:   call    src_exhausted
        ret     z
        call    src_get
        cp      $ed
        jr      nz,.lit
        call    few_left                    ; ED ED n v takes three bytes more
        ld      a,$ed
        jr      c,.lit
        call    src_get
        cp      $ed
        jr      z,.pair
        ld      (run_v),a                   ; a lone ED, then a plain byte
        ld      a,1
        ld      (run_n),a
        ld      a,$ed
        jr      .lit
.pair:  call    src_get
        ld      (run_n),a
        call    src_get
        ld      (run_v),a
        jr      .next
.lit:   ld      c,a
        ld      a,d
        cp      high WORK_END
        jp      z,bad_game
        ld      a,c
        ld      (de),a
        inc     de
        jr      .next
.run:   ld      a,d                         ; a full bank with more to come
        cp      high WORK_END
        jr      nz,.fill
        ld      a,(unpack_stop)
        or      a
        ret     nz                          ; left for the next bank
        jp      bad_game
.fill:  ld      a,(run_v)
        ld      (de),a
        inc     de
        ld      a,(run_n)
        dec     a
        ld      (run_n),a
        jr      .next

z80_marker:     db 0, $ed, $ed, 0
ov_tag:         db "NXQ1"
ov_end:
        ent
ov_size         equ ov_end - ov_start
        assert  ov_start_at + ov_size <= patch_path, "the code runs into the fixed memory"
        display "resident: ", /d, ov_start_at - $2000, ", up to the menu: ", /d, first_end - ov_start_at, ", overlay: ", /d, ov_size, ", code room: ", /d, vars - $2000

; ============================================== a tape's two parts, read in after the menu

; Neither is read for a snapshot. For a tape, the first is read over the snapshot's part once the
; menu is done, and the second over the first once the table is ready. Their variables are the
; snapshot part's, and scratch the snapshot route never has in use at the same time.
tap_len         equ v1_pos                  ; the table's length
tap_sites       equ v1_pos + 2              ; where its sites start
tap_count       equ run_n                   ; its copies (run_n, run_v: two bytes)
unresolved      equ scr_left                ; copies not yet given a place in the file
blk_index       equ scr_left + 2            ; the data block being walked
last_ord        equ cur_n                   ; the place in .nex order of the bank before
last_end        equ open_path               ; and where the entry before ended (no file is opened in the walk)
tape_banks      equ nonce                   ; a bit for each bank the table writes, once unlocked
tap_maps        equ nonce + 14              ; where its byte maps start; 0: it has none
map_steps       equ smallbuf + 32           ; a copy's steps, then 0
tzx_head        equ tmp5                    ; a TZX block's head and count
tzx_count       equ tmp5 + 1
tape_mode       equ tmp5 + 4                ; the start state's hardware mode
headbuf         equ smallbuf + 16           ; a block's head
ebuf            equ smallbuf                ; a copy, as the table has it

        disp    z80_part_at
tape1_start:
        jp      tape_parse
        jp      bad_patch
        jp      bad_patch
        jp      original_with_trainers      ; with the fix off a tape is always rebuilt and checked
        jp      bad_patch
        jp      absorb_more                 ; part_more: a set's further files keyed

; The TAP1 that serves this target into its pages, and the whole of it checked; the tape walked as
; far as the highest block a copy names, and each copy given its place in the file. Then the
; second part, over this one, goes on from its first entry.
tape_parse:
        call    tape_base1
        ld      a,(game_kind)
        cp      KIND_FILE
        ld      hl,magic_tap1
        jr      nz,.table
        ld      hl,magic_unp1               ; a packed file: its recipe, run by the unpacking part, which
        call    tape_table                  ; leaves a plain tape open as the game
        call    unp_load
        ld      hl,magic_tap2
.table: call    tape_table
        jp      tape_read_in

; HL: a tag. Its block that serves the target that unlocked the patch, decoded into the table's
; pages, with the 8K's own paging back; its length in tap_len.
tape_table:
        ld      (t_magic),hl
        call    walk_begin
.find:  call    walk_next
        jp      z,bad_patch
        ld      de,(t_magic)
        call    tag_is
        jr      nz,.find
        ld      hl,smallbuf
        ld      bc,TAPE_FIXED
        call    read_patch
        ld      a,(smallbuf+1)              ; 1 to 32, as checked before the menu
        ld      c,a
        ld      b,0
        push    bc
        ld      hl,smallbuf+TAPE_FIXED
        call    read_patch
        pop     bc
        ld      a,(tgt_buf)                 ; the target that unlocked it
        ld      hl,smallbuf+TAPE_FIXED
        push    bc
        cpir
        pop     bc
        jr      nz,.find
        ld      a,c                         ; its stream, past the head
        add     a,TAPE_FIXED
        ld      hl,work32
        ld      (hl),a
        inc     hl
        xor     a
        ld      (hl),a
        inc     hl
        ld      (hl),a
        inc     hl
        ld      (hl),a
        ld      hl,blk_pos
        ld      de,work32
        call    add32
        ld      hl,blk_len
        ld      de,work32
        call    sub32
        ld      a,(smallbuf)
        ld      c,a
        ld      de,(t_magic)
        ld      hl,blk_pos
        call    decode_table
        ld      (tap_len),hl
        jp      map_std

; The unpacking part into a page of its own, the one the look's was read by, and run there.
unp_load:
        call    work_begin.one
        jp      nc,work_begin.none
        ld      (unp_page),a
        call    map_slot5
        rst     $08
        db      M_GETHANDLE
        ld      hl,t1_unp_at
        call    seek_file
        ld      hl,UNP_AT+$4000
        ld      bc,unp_size
        call    load_part
        call    map_iopage
        ld      a,(unp_page)
        ld      ix,UNP_AT
        call    big_call_a                  ; only if it all went well: then its page is done with too
        ld      hl,page_count
        dec     (hl)
        ld      a,(unp_page)
        ld      e,a
        ld      d,0
        ld      hl,BANK_FREE
        jp      ide_bank

tape_read_in:
        ld      hl,(tap_len)                ; a header, a CRC and two counts at least
        ld      de,COPIES_AT + 2
        or      a
        sbc     hl,de
        jp      c,bad_patch

        ld      hl,0                        ; the header: no PC, version 2, 48K or 128K
        ld      (t_off),hl
        call    t_seek
        ld      de,6
        add     hl,de
        ld      a,(hl)
        inc     hl
        or      (hl)
        jp      nz,bad_patch
        ld      de,30 - 7
        add     hl,de
        ld      a,(hl)
        cp      23
        jp      nz,bad_patch
        inc     hl
        ld      a,(hl)
        or      a
        jp      nz,bad_patch
        inc     hl
        inc     hl
        inc     hl
        ld      a,(hl)
        ld      (tape_mode),a
        or      a
        jr      z,.mode
        cp      3
        jp      nz,bad_patch
.mode:  ld      de,COPIES_AT - 2 - 34
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      (tap_count),de
        ld      (unresolved),de
        ld      (t_count),de
        ld      hl,COPIES_AT
        ld      (t_off),hl
        ld      hl,tape_banks               ; the machine's banks, and no other yet
        ld      de,tape_banks+1
        ld      bc,13
        ld      (hl),0
        ldir
        ld      a,(tape_mode)
        or      a
        ld      a,%00100101                 ; 48K: 0, 2, 5
        jr      z,.m48
        ld      a,$ff
.m48:   ld      (tape_banks),a
        call    order_reset
.copy:  ld      hl,(t_count)                ; each copy: a block of the first 1,024, a length of
        ld      a,h                         ; 1 to 16,384, in a bank, in order
        or      l
        jr      z,.sites
        dec     hl
        ld      (t_count),hl
        ld      b,COPY_SIZE
        call    entry_get
        ld      a,(ebuf+1)              ; bits 10, 11 and 15 clear; the file one the target has
        ld      c,a
        and     $8c
        jp      nz,bad_patch
        ld      a,c
        rrca
        rrca
        rrca
        rrca
        and     7
        ld      hl,set_n
        cp      (hl)
        jr      c,.fi
        or      a
        jp      nz,bad_patch
.fi:
        ld      bc,(ebuf+5)
        ld      a,b
        or      c
        jp      z,bad_patch
        ld      a,(ebuf+7)
        ld      hl,(ebuf+8)
        call    place
        jr      .copy
.sites: ld      hl,(t_off)
        ld      (tap_sites),hl
        call    order_reset
        ld      b,2
        call    entry_get
        ld      hl,(ebuf)
        ld      (t_count),hl
.site:  ld      hl,(t_count)                ; each site: in a bank, in order, its bytes in the table
        ld      a,h
        or      l
        jr      z,.checked
        dec     hl
        ld      (t_count),hl
        ld      b,5
        call    entry_get
        ld      bc,(ebuf+3)
        ld      a,b
        or      c
        jp      z,bad_patch
        ld      hl,(tap_len)
        ld      de,(t_off)
        or      a
        sbc     hl,de
        sbc     hl,bc
        jp      c,bad_patch
        ld      hl,(t_off)
        add     hl,bc
        ld      (t_off),hl
        ld      a,(ebuf)
        ld      hl,(ebuf+1)
        call    place
        jr      .site
.checked:
        ld      hl,0
        ld      (tap_maps),hl
        ld      hl,(tap_len)                ; more: byte maps
        ld      de,(t_off)
        or      a
        sbc     hl,de
        jr      z,.ended
        ld      (tap_maps),de
        ld      b,2
        call    entry_get
        ld      hl,(ebuf)                   ; at least one
        ld      a,h
        or      l
        jp      z,bad_patch
        ld      (t_count),hl
        ld      hl,0
        ld      (last_end),hl               ; the lowest copy the next may name
.map:   ld      hl,(t_count)                ; each: a copy above the last one's and below the
        ld      a,h                         ; count, 1 to 8 steps, each one there is
        or      l
        jr      z,.ended
        dec     hl
        ld      (t_count),hl
        ld      b,3
        call    entry_get
        ld      hl,(ebuf)
        ld      de,(last_end)
        or      a
        sbc     hl,de
        jp      c,bad_patch
        add     hl,de
        ld      de,(tap_count)
        or      a
        sbc     hl,de
        jp      nc,bad_patch
        add     hl,de
        inc     hl
        ld      (last_end),hl
        ld      a,(ebuf+2)
        dec     a
        cp      MAP_STEPS_MAX
        jp      nc,bad_patch
        inc     a
        ld      c,a
.step:  ld      b,2                         ; entry_get keeps C
        call    entry_get
        ld      a,(ebuf)                    ; XOR, ADD, or a rotation by 1 to 7
        dec     a
        cp      3
        jp      nc,bad_patch
        cp      2
        jr      nz,.op
        ld      a,(ebuf+1)
        dec     a
        cp      7
        jp      nc,bad_patch
.op:    dec     c
        jr      nz,.step
        jr      .map
.ended: ld      hl,(tap_len)                ; and nothing after them
        ld      de,(t_off)
        or      a
        sbc     hl,de
        jp      nz,bad_patch
        call    map_iopage
        ld      a,(tape_mode)
        or      a
        jr      z,.walk_start
        ld      a,1
        ld      (z80_128),a
.walk_start:
        call    extra_listed
        rst     $08                         ; the second part, from its place in the file (the cache's
        db      M_GETHANDLE                 ; parts may have been read since the first), then on into it
        ld      hl,t1_tape2_at
        call    seek_file
        ld      hl,z80_part_at
        ld      bc,tape2_size
        ld      de,z80_part_at
        push    de
        jp      load_part

; B bytes of the table at t_off into ebuf, which must be there; t_off past them.
entry_get:
        ld      hl,(tap_len)
        ld      de,(t_off)
        or      a
        sbc     hl,de
        ld      e,b
        ld      d,0
        sbc     hl,de
        jp      c,bad_patch
        push    bc                          ; t_seek does not keep BC
        call    t_seek
        ld      de,ebuf
.g:     call    t_get
        ld      (de),a
        inc     de
        djnz    .g
        pop     bc
        ld      hl,(t_off)
        ld      e,b
        ld      d,0
        add     hl,de
        ld      (t_off),hl
        ret

; A bank (A), offset (HL) and length (BC) of a copy or site: within the bank, and after the one
; before it in .nex order. Its bank is marked as one the table writes.
place:  cp      112
        jp      nc,bad_patch
        push    af
        push    hl
        add     hl,bc
        jp      c,bad_patch
        ld      de,BANK_SIZE + 1
        or      a
        sbc     hl,de
        jp      nc,bad_patch
        add     hl,de
        ex      de,hl                       ; DE = its end
        pop     hl
        pop     af
        push    af
        push    de
        cp      8
        jr      nc,.ord
        ld      e,a
        ld      d,0
        push    hl
        ld      hl,ord_of
        add     hl,de
        ld      a,(hl)
        pop     hl
.ord:   ld      c,a
        ld      a,(last_ord)
        cp      c
        jr      c,.later
        jp      nz,bad_patch
        ld      de,(last_end)
        or      a
        sbc     hl,de
        jp      c,bad_patch
.later: ld      a,c
        ld      (last_ord),a
        pop     de
        ld      (last_end),de
        pop     af
        ld      c,a
        rrca
        rrca
        rrca
        and     15
        ld      e,a
        ld      d,0
        ld      hl,tape_banks
        add     hl,de
        ld      a,c
        and     7
        ld      b,a
        inc     b
        ld      a,$80
.bit:   rlca
        djnz    .bit
        or      (hl)
        ld      (hl),a
        ret

; Building the .nex, each extra bank the table writes one its header lists.
extra_listed:
        ld      a,(ver_original)            ; the .nex's header is there only for the .nex
        or      a
        ret     nz
        ld      c,0
.x:     ld      a,c
        call    tape_has1
        jr      nc,.next
        ld      a,(z80_128)                 ; the machine's own banks are always there
        or      a
        ld      a,c
        jr      z,.k48
        cp      8
        jr      c,.next
        jr      .listed
.k48:   or      a
        jr      z,.next
        cp      2
        jr      z,.next
        cp      5
        jr      z,.next
.listed:
        call    header_has
        jp      z,bad_patch
.next:  inc     c
        ld      a,c
        cp      112
        jr      c,.x
        ret

; Carry when the table writes bank A. Keeps BC.
tape_has1:
        push    bc
        ld      c,a
        rrca
        rrca
        rrca
        and     15
        ld      e,a
        ld      d,0
        ld      hl,tape_banks
        add     hl,de
        ld      a,c
        and     7
        ld      b,a
        inc     b
        ld      a,(hl)
.r:     rrca
        djnz    .r
        pop     bc
        ret

order_reset:
        xor     a
        ld      (last_ord),a
        ld      h,a
        ld      l,a
        ld      (last_end),hl
        ret

tape_base1:
        ld      a,(page_goal)               ; the last of the pages asked for (the menu's is all_pages[0])
        sub     TAPE_PAGES - 1
        ld      e,a
        ld      d,0
        ld      hl,all_pages
        add     hl,de
        ld      (t_base),hl
        ret

; The place in .nex order of banks 0 to 7.
ord_of:         db 2, 3, 1, 4, 5, 0, 6, 7
magic_tap1:     db "TAP1"
magic_tap2:     db "TAP2"                   ; the same, for a packed file's plain tape
magic_unp1:     db "UNP1"
t_magic         equ open_path               ; the tag being looked for (last_end comes after)
unp_page        equ zx_last
t1_unp_at:      dd FILE_UNP_AT

; A set's files after the first, keyed in order after it (from absorb_game, before the last nonce);
; then the first open again. The key is finished here, the last nonce and all, and a set whose
; files unlock no target of theirs is refused as the wrong game: unlock's search for another file
; is for one file. Otherwise back to unlock, past the rest of absorb_game, to find the key again.
absorb_more:
        ld      a,(set_n)
        or      a
        ret     z
        ld      a,1
.f:     ld      hl,set_n
        cp      (hl)
        jr      nc,.done
        push    af
        call    open_fi_1
        call    src_game
        ld      a,(gh)
        ld      hl,zero32
        ld      de,gsize
        call    absorb_range
        pop     af
        inc     a
        jr      .f
.done:  xor     a
        call    open_fi_1
        ld      hl,nonce
        ld      bc,16
        call    rc4_absorb
        call    state_keep
        call    walk_begin
.next:  call    walk_next
        jr      z,.wrong
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.next
        ld      hl,tgt_buf
        ld      bc,TARGET_FIXED
        call    read_patch
        ld      a,(tgt_buf+1)
        call    kind_readable
        jr      nz,.next
        ld      hl,tgt_buf+2
        ld      de,gsize
        call    same_tag
        jr      nz,.next
        ld      de,magic_tgt1
        ld      a,(tgt_buf)
        ld      c,a
        call    stream_open
        ld      hl,tgt_buf+6
        ld      bc,24
        call    rc4_xor
        ld      hl,tgt_buf+6
        ld      de,wrap_check
        ld      b,8
.chk:   ld      a,(de)
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        djnz    .chk
        pop     hl                          ; past absorb_game's last nonce: done here
        ret
.wrong: ld      a,1
        ld      (seen_wrong),a
        jp      rej_go

        OPEN_FI open_fi_1
msg_ram_tape2:  db "Needs 120K free RA", 'M' | $80
t1_tape2_at:    dd FIRST_PART + ov_size + tape1_size
        db      "NXQ1"
tape1_end:
        ent
tape1_size      equ tape1_end - tape1_start

; ---------------------------------------------------------------- the second

        disp    z80_part_at
tape2_start:
        jp      tape_walk
        jp      bad_patch
        jp      bad_patch
        jp      bad_patch
        jp      bad_patch

; The tape, from its start, walked as far as the highest block a copy names: each copy given its
; place in the file. Then the CRC.
tape_walk:
        ld      a,(set_n)                   ; a set: from its first file
        or      a
        ld      a,0
        call    nz,open_fi_2
        ld      hl,0
        ld      (pos),hl
        ld      (pos+2),hl
        ld      (blk_index),hl
.start: ld      a,(game_kind)
        cp      KIND_TZX
        jr      nz,.walk
        ld      b,10                        ; ZXTape!, 0x1A, major version 1
        call    tape_read
        ld      hl,headbuf
        ld      de,tzx_magic
        call    same_tag
        jp      nz,tape_bad_w
        ld      de,tzx_magic+4
        call    same_tag
        jp      nz,tape_bad_w
        ld      a,(headbuf+8)
        dec     a
        jp      nz,tape_bad_w
.walk:  ld      hl,(unresolved)             ; until every copy has its place
        ld      a,h
        or      l
        jp      z,.walked
        ld      a,(blk_index+1)             ; past a file's 1,024th, or the end, one is missing
        and     $0c                         ; (the file's index is above them, in bits 12 to 14)
        jp      nz,bad_patch
        ld      hl,gsize
        ld      de,left
        call    copy4
        ld      hl,left
        ld      de,pos
        call    sub32
        ld      hl,left
        call    is_zero32
        jp      z,next_file
        ld      a,(game_kind)
        cp      KIND_TZX
        jr      z,.tzx
        ld      b,2                         ; a .tap block: its length, then it
        call    tape_read
        ld      hl,(headbuf)
        ld      (blk_len),hl
        ld      hl,0
        ld      (blk_len+2),hl
        ld      a,$80
        ld      (tzx_head),a
        jp      .body
.tzx:   ld      b,1                         ; a .tzx block: its ID, its head, its count
        call    tape_read
        ld      a,(headbuf)
        ld      hl,tzx_ids
.id:    ld      c,(hl)
        inc     hl
        inc     c
        dec     c
        jp      z,tape_bad_w
        cp      c
        jr      z,.known
        inc     hl
        inc     hl
        jr      .id
.known: ld      a,(hl)
        ld      (tzx_head),a
        inc     hl
        ld      a,(hl)
        ld      (tzx_count),a
        ld      a,(tzx_head)
        and     31
        ld      b,a
        call    tape_read
        ld      hl,0
        ld      (blk_len),hl
        ld      (blk_len+2),hl
        ld      a,(tzx_count)
        ld      c,a
        and     31
        ld      e,a
        ld      d,0
        ld      hl,headbuf
        add     hl,de
        ld      a,c
        rlca
        rlca
        rlca
        and     7
        jr      z,.body
        ld      b,a
        ld      de,blk_len
.n:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        djnz    .n
        ld      a,(tzx_head)                ; bytes for each of the count
        rlca
        rlca
        rlca
        and     3
        cp      2
        jr      c,.body
        push    af
        ld      hl,blk_len
        ld      de,work32
        call    copy4
        ld      hl,blk_len
        ld      de,work32
        call    add32
        pop     af
        cp      3
        jr      nz,.body
        ld      hl,blk_len
        ld      de,work32
        call    add32
.body:  ld      hl,gsize                    ; what follows must be in the file
        ld      de,left
        call    copy4
        ld      hl,left
        ld      de,pos
        call    sub32
        ld      hl,left
        ld      de,blk_len
        call    sub32
        jp      c,tape_bad_w
        ld      hl,pos
        ld      de,blk_pos
        call    copy4
        ld      hl,pos
        ld      de,blk_len
        call    add32
        ld      a,(tzx_head)
        rla
        jp      nc,.walk                    ; not a data block
        call    resolve
        ld      hl,(blk_index)
        inc     hl
        ld      (blk_index),hl
        jp      .walk
.walked:                                    ; the third part, over this one, from its first entry
        rst     $08
        db      M_GETHANDLE
        ld      hl,t2_tape3_at
        call    seek_file
        ld      hl,z80_part_at
        ld      bc,tape3_size
        ld      de,z80_part_at
        push    de
        jp      load_part

; The end of a file with copies still to place: a set's next file, walked from its start; its
; blocks are named with its index in bits 12 to 14. For one file, or past a set's last, damage.
next_file:
        ld      a,(set_n)
        or      a
        jp      z,bad_patch
        ld      a,(blk_index+1)
        rrca
        rrca
        rrca
        rrca
        and     7
        inc     a
        ld      hl,set_n
        cp      (hl)
        jp      nc,bad_patch
        push    af
        call    open_fi_2
        pop     af
        rlca
        rlca
        rlca
        rlca
        ld      h,a
        ld      l,0
        ld      (blk_index),hl
        ld      hl,0
        ld      (pos),hl
        ld      (pos+2),hl
        jp      tape_walk.start

; Each copy not yet placed that names this block: within it, and then its place in the file. Most
; do not: only their first two bytes and the placed bit are looked at where they lie (since
; 26.12.04: a tape of 68 blocks and 404 copies took 3.3 s), each one that does, or that crosses the
; end of the table's page, read as before. tape_parse saw every copy is in the table.
resolve:
        ld      hl,(unresolved)             ; all placed
        ld      a,h
        or      l
        ret     z
        ld      hl,(tap_count)
        ld      (t_count),hl
        ld      hl,COPIES_AT
        ld      (t_off),hl
.again: call    t_seek                      ; HL at copy t_off, its page mapped
.r:     ld      bc,(t_count)
        ld      a,b
        or      c
        ret     z
        dec     bc
        ld      (t_count),bc
        ld      a,h                         ; it crosses the page's end: read as before
        cp      $bf
        jr      nz,.quick
        ld      a,l
        cp      $100 - COPY_SIZE + 1
        jr      nc,.full
.quick: ld      de,(blk_index)
        ld      a,(hl)
        cp      e
        jr      nz,.next
        inc     hl
        ld      a,(hl)
        dec     hl
        cp      d
        jr      nz,.next
        push    hl
        ld      bc,6
        add     hl,bc
        bit     7,(hl)                      ; placed already
        pop     hl
        jr      z,.full
.next:  ld      bc,COPY_SIZE
        add     hl,bc
        bit     6,h
        jr      z,.r
        ld      a,h                         ; into the next page
        sub     $20
        ld      h,a
        push    hl
        ld      a,(t_page)
        inc     a
        ld      (t_page),a
        call    t_map
        pop     hl
        jr      .r
.full:  ld      a,h                         ; t_off from where it is
        sub     $a0
        ld      h,a
        ld      a,(t_page)
        rrca
        rrca
        rrca
        add     a,h
        ld      h,a
        ld      (t_off),hl
        ld      b,COPY_SIZE
        call    entry_get2
        ld      a,(ebuf+6)                  ; placed already
        rla
        jr      c,.again
        ld      hl,(ebuf)
        ld      de,(blk_index)
        or      a
        sbc     hl,de
        jr      nz,.again
        ld      hl,(ebuf+2)                 ; its offset and length within the block
        ld      (work32),hl
        ld      a,(ebuf+4)
        ld      (work32+2),a
        xor     a
        ld      (work32+3),a
        ld      hl,(ebuf+5)
        ld      (left),hl
        ld      hl,0
        ld      (left+2),hl
        ld      hl,work32
        ld      de,left
        call    add32
        ld      de,(work32)
        ld      bc,(work32+2)
        ld      hl,blk_len
        call    below32
        jp      c,bad_patch
        ld      hl,(ebuf+2)                 ; where that is in the file
        ld      (work32),hl
        ld      a,(ebuf+4)
        ld      (work32+2),a
        xor     a
        ld      (work32+3),a
        ld      hl,work32
        ld      de,blk_pos
        call    add32
        ld      hl,work32
        ld      de,ebuf
        call    copy4
        ld      a,(blk_index+1)             ; and which file: kept in the place's top byte
        rrca
        rrca
        rrca
        rrca
        and     7
        ld      (ebuf+3),a
        ld      hl,ebuf+6
        set     7,(hl)
        ld      hl,(t_off)
        ld      de,-COPY_SIZE
        add     hl,de
        ld      (t_off),hl
        call    t_seek
        ld      de,ebuf
        ld      b,COPY_SIZE
.w:     ld      a,(de)
        ld      (hl),a
        call    t_get.inc
        inc     de
        djnz    .w
        ld      hl,(t_off)
        ld      de,COPY_SIZE
        add     hl,de
        ld      (t_off),hl
        ld      hl,(unresolved)
        dec     hl
        ld      (unresolved),hl
        jp      .again

; As the first part's entry_get.
entry_get2:
        ld      hl,(tap_len)
        ld      de,(t_off)
        or      a
        sbc     hl,de
        ld      e,b
        ld      d,0
        sbc     hl,de
        jp      c,bad_patch
        push    bc                          ; t_seek does not keep BC
        call    t_seek
        ld      de,ebuf
.g:     call    t_get
        ld      (de),a
        inc     de
        djnz    .g
        pop     bc
        ld      hl,(t_off)
        ld      e,b
        ld      d,0
        add     hl,de
        ld      (t_off),hl
        ret

; B bytes of the tape at pos into headbuf, which must be in the file; pos past them.
tape_read:
        ld      a,b
        or      a
        ret     z
        push    bc
        ld      hl,gsize
        ld      de,left
        call    copy4
        ld      hl,left
        ld      de,pos
        call    sub32
        pop     bc
        push    bc
        ld      e,b
        ld      d,0
        ld      bc,0
        ld      hl,left
        call    below32
        jr      c,tape_bad_w
        ld      hl,pos
        ld      a,(gh)
        call    seek_file
        pop     bc
        push    bc
        ld      c,b
        ld      b,0
        ld      hl,headbuf
        call    read_game
        pop     bc
        ld      hl,work32
        ld      (hl),b
        inc     hl
        xor     a
        ld      (hl),a
        inc     hl
        ld      (hl),a
        inc     hl
        ld      (hl),a
        ld      hl,pos
        ld      de,work32
        jp      add32

tzx_magic:      db "ZXTape!", $1a
; The TZX blocks a tape target may hold: the ID; its head's length, with bytes for each of the count
; in bits 5 and 6, and bit 7 for a data block; where the count is in the head, and in bits 5 to 7
; how many bytes it has. The spec's tables, and nothing else.
tzx_ids:
        db      $10, 4 | 1 << 5 | $80, 2 | 2 << 5
        db      $11, 18 | 1 << 5 | $80, 15 | 3 << 5
        db      $14, 10 | 1 << 5 | $80, 7 | 3 << 5
        db      $12, 4, 0
        db      $13, 1 | 2 << 5, 1 << 5
        db      $15, 8 | 1 << 5, 5 | 3 << 5
        db      $18, 4 | 1 << 5, 4 << 5
        db      $19, 4 | 1 << 5, 4 << 5
        db      $20, 2, 0
        db      $21, 1 | 1 << 5, 1 << 5
        db      $22, 0, 0
        db      $23, 2, 0
        db      $24, 2, 0
        db      $25, 0, 0
        db      $26, 2 | 2 << 5, 2 << 5
        db      $27, 0, 0
        db      $28, 2 | 1 << 5, 2 << 5
        db      $2a, 4 | 1 << 5, 4 << 5
        db      $2b, 4 | 1 << 5, 4 << 5
        db      $30, 1 | 1 << 5, 1 << 5
        db      $31, 2 | 1 << 5, 1 | 1 << 5
        db      $32, 2 | 1 << 5, 2 << 5
        db      $33, 1 | 3 << 5, 1 << 5
        db      $35, 20 | 1 << 5, 16 | 4 << 5
        db      $5a, 9, 0
        db      0
tape_bad_w:
        ld      hl,msg_game_bad
        jp      fail_hl

        OPEN_FI open_fi_2
t2_tape3_at:    dd FIRST_PART + ov_size + tape1_size + tape2_size
        db      "NXQ1"
tape2_end:
        ent
tape2_size      equ tape2_end - tape2_start

; ---------------------------------------------------------------- the third

        disp    z80_part_at
tape3_start:
        jp      tape_check
        jp      tape_bank
        jp      tape_has
        jp      bad_patch
        jp      tape_fix_off

; The start state's CRC, from the banks the table makes, before any is used; and building the
; .nex, each extra bank one its header lists.
tape_check:
        ld      hl,$ffff
        ld      (crc),hl
        ld      (crc+2),hl
        call    tape_head
        ld      hl,smallbuf+START_SIZE
        ld      de,blk_pos
        call    copy4
        ld      hl,smallbuf
        ld      bc,START_SIZE
        call    crc_update
        call    tape_pages
.p:     push    bc
        ld      a,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        push    hl
        push    af
        ld      a,e
        ld      (cur_bank),a
        call    tape_bank
        pop     af
        call    page_head
        ld      hl,smallbuf
        ld      bc,3
        call    crc_update
        ld      hl,WORK
        ld      bc,BANK_SIZE
        call    crc_update
        pop     hl
        pop     bc
        djnz    .p
        ld      hl,crc
        ld      de,blk_pos
        ld      b,4
.c:     ld      a,(de)
        cpl
        cp      (hl)
        jp      nz,bad_patch
        inc     hl
        inc     de
        djnz    .c
        ret

; Bank (cur_bank) as the table makes it: zeros, its copies from the tape, then its sites.
tape_bank:
        ld      de,WORK
        call    fill_zeros
        call    tape_base2
        ld      hl,(tap_count)
        ld      (t_count),hl
        ld      hl,COPIES_AT
        ld      (t_off),hl
.c:     ld      hl,(t_count)
        ld      a,h
        or      l
        jr      z,.sites
        dec     hl
        ld      (t_count),hl
        call    t_seek
        ld      de,ebuf
        ld      b,COPY_SIZE
.g:     call    t_get
        ld      (de),a
        inc     de
        djnz    .g
        ld      hl,(t_off)
        ld      de,COPY_SIZE
        add     hl,de
        ld      (t_off),hl
        ld      a,(cur_bank)
        ld      hl,ebuf+7
        cp      (hl)
        jr      nz,.c
        ld      a,(set_n)                   ; a set: the copy's file open
        or      a
        call    nz,bank_switch
        ld      hl,ebuf                     ; its place in the file, found by the first part
        ld      a,(gh)
        call    seek_file
        ld      bc,(ebuf+5)
        res     7,b
        ld      hl,(ebuf+8)
        ld      a,h
        add     a,high WORK
        ld      h,a
        push    hl
        push    bc
        call    read_game
        pop     bc
        pop     hl
        call    copy_map
        jr      .c
.sites: ld      a,(cur_bank)
        ld      (cur_site),a
        ld      hl,(tap_len)
        ld      (t_len),hl
        ld      hl,(tap_sites)
        ld      (t_off),hl
        call    t_seek
        call    t_get
        ld      (t_count),a
        call    t_get
        ld      (t_count+1),a
        ld      hl,(tap_sites)
        inc     hl
        inc     hl
        call    table_walk
        jp      map_iopage

; The copy just read, BC bytes at HL, through its byte map if the table gives it one: the maps
; are by rising copy number, and this one's is tap_count - t_count - 1. t_off is kept.
copy_map:
        ld      de,(tap_maps)
        ld      a,d
        or      e
        ret     z
        push    hl
        push    bc
        ld      hl,(t_off)
        push    hl
        ld      (t_off),de
        ld      hl,(tap_count)
        ld      de,(t_count)
        scf
        sbc     hl,de
        push    hl                          ; the copy's number
        call    t_seek
        call    t_get
        ld      c,a
        call    t_get
        ld      b,a                         ; the maps, at least one
.map:   call    t_get
        ld      e,a
        call    t_get
        ld      d,a
        call    t_get                       ; its steps
        ex      (sp),hl
        or      a
        sbc     hl,de                       ; Z: this copy's; carry: past it, so it has none
        add     hl,de
        ex      (sp),hl
        jr      c,.none
        jr      z,.this
        add     a,a
        ld      e,a
.skip:  call    t_get
        dec     e
        jr      nz,.skip
        dec     bc
        ld      a,b
        or      c
        jr      nz,.map
.none:  pop     hl
        pop     hl
        ld      (t_off),hl
        pop     bc
        pop     hl
        ret
.this:  add     a,a
        ld      b,a
        ld      de,map_steps
.read:  call    t_get
        ld      (de),a
        inc     de
        djnz    .read
        xor     a
        ld      (de),a
        pop     hl
        pop     hl
        ld      (t_off),hl
        pop     bc
        pop     de
        push    ix
        ld      ix,map_steps
.step:  ld      a,(ix+0)                    ; each step over all the bytes, in order
        or      a
        jr      z,.done
        push    de
        push    bc
        ld      l,(ix+1)
        cp      2
        jr      z,.add
        jr      nc,.rol
.xor:   ld      a,(de)
        xor     l
        call    .put
        jr      nz,.xor
        jr      .next
.add:   ld      a,(de)
        add     a,l
        call    .put
        jr      nz,.add
        jr      .next
.rol:   ld      a,(de)
        ld      h,l
.r:     rlca
        dec     h
        jr      nz,.r
        call    .put
        jr      nz,.rol
.next:  pop     bc
        pop     de
        inc     ix
        inc     ix
        jr      .step
.done:  pop     ix
        ret
.put:   ld      (de),a                      ; NZ while bytes are left
        inc     de
        dec     bc
        ld      a,b
        or      c
        ret

; Carry when the table writes bank A. Keeps BC.
tape_has:
        cp      112
        ret     nc
        push    bc
        push    hl
        ld      c,a
        rrca
        rrca
        rrca
        and     15
        ld      e,a
        ld      d,0
        ld      hl,tape_banks
        add     hl,de
        ld      a,c
        and     7
        ld      b,a
        inc     b
        ld      a,(hl)
.r:     rrca
        djnz    .r
        pop     hl
        pop     bc
        ret

; The clash fix off: the POKEs checked; for a 128K start with a bank above 7 and a place for the
; stub's tail the plain .nex, otherwise the start state's header, then each page, the POKEs in place.
tape_fix_off:
        ld      a,1
        call    load_pokes
        ld      hl,HDR                      ; the plain .nex's header, zeros until plain_scan
        ld      b,0
        xor     a
.z:     ld      (hl),a
        inc     hl
        ld      (hl),a
        inc     hl
        djnz    .z
        call    map_iopage
        ld      a,(z80_128)                 ; a 48K start keeps the .z80 (the spec's "Clash fix off")
        or      a
        jr      z,.z80
        call    plain_scan
        jr      nc,.z80
        push    af
        call    p_room
        pop     bc                          ; B: the highest bank listed
        jr      nc,.z80                     ; no place: the .z80, as a loader before the plain .nex
        ld      a,b
        call    p_ram
        jr      plain_fix_off
.z80:   ld      hl,z80_out_name
        call    create_out
        call    tape_head
        ld      hl,smallbuf
        ld      bc,START_SIZE
        call    write_out
        call    tape_pages
.p:     push    bc
        ld      a,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        push    hl
        push    af
        ld      a,e
        ld      (cur_bank),a
        call    tape_bank
        pop     af
        call    page_head
        ld      hl,smallbuf
        ld      bc,3
        call    write_out
        call    apply_pokes
        ld      hl,WORK
        ld      bc,BANK_SIZE
        call    write_out
        pop     hl
        pop     bc
        djnz    .p
        call    close_out
        ld      a,2
        jp      done

; The plain .nex (the spec's "Clash fix off"): its header, then each bank it lists in .nex order,
; the stub's bank its stub, read from this file, with the start state's header at 0x200.
plain_fix_off:
        call    tape_head                   ; the start header in smallbuf, the I/O page mapped
        ld      hl,p_magic
        ld      de,HDR
        ld      bc,8
        ldir
        ld      a,(smallbuf+12)             ; the border, 255 read as 1
        inc     a
        jr      nz,.b
        ld      a,2
.b:     dec     a
        rrca
        and     7
        ld      (HDR+11),a
        ld      hl,PLAIN_SP
        ld      (HDR+12),hl
        ld      hl,PLAIN_PC
        ld      (HDR+14),hl
        ld      a,3
        ld      (HDR+135),a
        ld      c,0                         ; each bank listed, and the count
        ld      b,c
.f:     ld      a,c
        push    bc
        call    p_listed
        pop     bc
        jr      nc,.nf
        ld      hl,HDR+18
        ld      e,c
        ld      d,0
        add     hl,de
        ld      (hl),1
        inc     b
.nf:    inc     c
        ld      a,c
        cp      112
        jr      c,.f
        ld      a,b
        ld      (HDR+9),a
        ld      hl,nex_out_name             ; the header is done before the file is made
        call    create_out
        ld      hl,HDR
        ld      bc,512
        call    write_out
        ld      c,0                         ; the banks: 5, 2, 0, 1, 3, 4, 6, 7, then 8 up
.w:     push    bc
        ld      a,c
        cp      8
        jr      nc,.n
        ld      hl,p_order
        ld      e,a
        ld      d,0
        add     hl,de
        ld      a,(hl)
.n:     ld      (cur_bank),a
        call    p_listed
        call    c,p_write
        pop     bc
        inc     c
        ld      a,c
        cp      112
        jr      c,.w
        call    close_out
        ld      a,1
        jp      done

p_write:
        ld      a,(cur_bank)
        ld      hl,HDR+139
        cp      (hl)
        jr      z,.stub
        call    tape_bank
        call    apply_pokes
.out:   ld      hl,WORK
        ld      bc,BANK_SIZE
        jp      write_out
.stub:  ld      de,WORK
        call    fill_zeros
        rst     $08
        db      M_GETHANDLE
        ld      hl,file_pstub_at
        call    seek_file
        ld      hl,WORK
        ld      bc,PSTUB_LEN + 4
        call    load_part
        ld      hl,0                        ; its tag out
        ld      (WORK+PSTUB_LEN),hl
        ld      (WORK+PSTUB_LEN+2),hl
        call    tape_head
        ld      hl,smallbuf
        ld      de,WORK+PSTUB_HEAD
        ld      bc,START_SIZE
        ldir
        jr      .out

; Carry when the plain .nex lists bank A: the stub's, a machine bank, or one the table writes.
p_listed:
        ld      hl,HDR+139
        cp      (hl)
        scf
        ret     z
        ld      e,a
        ld      a,(z80_128)
        or      a
        ld      a,e
        jr      z,.k48
        cp      8
        ret     c
        jp      tape_has
.k48:   or      a
        scf
        ret     z
        cp      2
        scf
        ret     z
        cp      5
        scf
        ret     z
        jp      tape_has

; Carry when the table writes a bank above 7: then the header's entry bank (139) is the stub's,
; 10 or the lowest from 8 the table does not write, and byte 8 is 1 if the highest bank listed is
; above 47; that bank, in A, is at most OPT1's (p_ram checks the machine has it).
plain_scan:
        ld      bc,0                        ; B: the lowest free from 8; C: the highest written
        ld      a,111
.l:     push    af
        call    tape_has
        jr      nc,.free
        inc     c
        dec     c
        jr      nz,.next
        pop     af
        push    af
        ld      c,a
        jr      .next
.free:  pop     af
        push    af
        ld      b,a
.next:  pop     af
        dec     a
        cp      8
        jr      nc,.l
        ld      a,c
        or      a
        ret     z
        ld      a,10
        call    tape_has
        jr      c,.low
        ld      b,10
.low:   ld      a,b
        or      a
        jp      z,bad_patch                 ; no bank left for the stub
        ld      (HDR+139),a
        cp      c
        jr      nc,.top
        ld      a,c
.top:   cp      48                          ; above a 1MB Next's
        jr      c,.k1
        ld      hl,HDR+8
        ld      (hl),1
.k1:    ld      hl,ram_bank                 ; OPT1 may not say less
        cp      (hl)
        jr      z,.top_ok
        jp      nc,bad_patch
.top_ok:
        scf
        ret

; Carry when the start leaves the stub's tail a place (the spec's "Clash fix off"): the 88 bytes
; at 0x5B00 all zero as the game starts, POKEs in, or a tail 104 bytes below the start's SP that
; starts at or above 0x5B00 and ends by 0xBFFF. As nxc.py's plain_room.
p_room:
        ld      a,5
        ld      (cur_bank),a
        call    tape_bank
        call    apply_pokes
        ld      hl,WORK+$1B00
        ld      b,PLAIN_TAIL_LEN
        xor     a
.z:     or      (hl)
        inc     hl
        djnz    .z
        push    af
        call    apply_pokes                 ; again: the POKEs' table as it was (each call swaps)
        pop     af
        scf
        ret     z
.sp:    call    tape_head                   ; the start's SP at smallbuf+8
        ld      hl,(smallbuf+8)
        ld      de,$5B00 + PLAIN_TAIL_LEN + PLAIN_TAIL_GAP
        or      a
        sbc     hl,de
        ccf
        ret     nc                          ; the tail would start below 0x5B00
        ld      hl,(smallbuf+8)
        ld      de,$C000 + PLAIN_TAIL_GAP + 1
        or      a
        sbc     hl,de                       ; carry: it ends by 0xBFFF
        ret

; The machine has bank A, the highest the plain .nex lists, or Needs more RAM.
p_ram:  inc     a
        add     a,a
        push    af
        ld      hl,0                        ; ZX memory, total, as check_ram asks
        call    ide_bank
        di
        pop     bc
        jr      nc,.fits                    ; it would not say
        ld      a,b
        cp      e
        jr      c,.fits
        jr      z,.fits
        ld      hl,msg_p_ram
        jp      fail_hl
.fits:  ret

p_magic:        db      "NextV1.2"
p_order:        db      5, 2, 0, 1, 3, 4, 6, 7
file_pstub_at:  dd      FILE_PSTUB_AT
msg_p_ram:      db      "Needs more RA", 'M' | $80

; 0xFFFF and page A, a page's head, in smallbuf.
page_head:
        ld      hl,smallbuf
        ld      (hl),$ff
        inc     hl
        ld      (hl),$ff
        inc     hl
        ld      (hl),a
        ret

; HL at the pages the start state has, B how many.
tape_pages:
        ld      a,(z80_128)
        or      a
        ld      hl,tpages_48k
        ld      b,3
        ret     z
        ld      hl,tpages_128k
        ld      b,8
        ret

; The start state's header and the CRC after it, into smallbuf. The I/O page is mapped after.
tape_head:
        call    tape_base2
        ld      hl,0
        ld      (t_off),hl
        call    t_seek
        ld      de,smallbuf
        ld      bc,START_SIZE + 4
        ldir
        jp      map_iopage

tape_base2:
        ld      a,(page_goal)
        sub     TAPE_PAGES - 1
        ld      e,a
        ld      d,0
        ld      hl,all_pages
        add     hl,de
        ld      (t_base),hl
        ret

tape_bad:
        ld      hl,msg_game_bad
        jp      fail_hl

tpages_48k:
        db      8, 5, 4, 2, 5, 0
tpages_128k:
        db      3, 0, 4, 1, 5, 2, 6, 3, 7, 4, 8, 5, 9, 6, 10, 7

; The file a copy is in (the top byte of its place) open, the copy kept on the stack: opening a
; file uses smallbuf, where the copy is.
bank_switch:
        ld      hl,(ebuf)
        push    hl
        ld      a,(ebuf+2)
        push    af
        ld      hl,(ebuf+5)
        push    hl
        ld      hl,(ebuf+8)
        push    hl
        ld      a,(ebuf+3)
        call    open_fi_3
        pop     hl
        ld      (ebuf+8),hl
        pop     hl
        ld      (ebuf+5),hl
        pop     af
        ld      (ebuf+2),a
        pop     hl
        ld      (ebuf),hl
        xor     a
        ld      (ebuf+3),a
        ret

        OPEN_FI open_fi_3
        db      "NXQ1"
tape3_end:
        ent
tape3_size      equ tape3_end - tape3_start
        assert  z80_part_at + tape1_size <= patch_path, "a tape's first part runs into the fixed memory"
        assert  z80_part_at + tape2_size <= patch_path, "a tape's second part runs into the fixed memory"
        assert  z80_part_at + tape3_size <= patch_path, "a tape's third part runs into the fixed memory"
        display "snapshot part: ", /d, ov_end - z80_part_at, ", tape parts: ", /d, tape1_size, ", ", /d, tape2_size, " and ", /d, tape3_size, ", room for a part: ", /d, patch_path - z80_part_at

; ============================================== the menu's part, read into a page of its own
; firmware/menu.asm and what builds its description from the patch, as the spec's "The
; description" has it, so that it is the same as a .nex's (tools/nxc.py menu_description); and
; the stub, for the .nex writer. Run at 0xA000 with interrupts off, before the menu, from menu.

FIRST_PART      equ 8192
MP_AT           equ $A000
HELP_READ       equ 1024
MENU_TITLE      equ 54                      ; two bar rows of 27
MENU_TEXT       equ 32                      ; a publisher, a name in the credits
HELP_MAX        equ 64
NAME_MAX        equ 25
VERSION_MAX     equ 8                       ; INF1's version, shown after a v
LANG_NAME_MAX   equ 12                      ; INF1's game_language_name, the Language line's value with no set chosen

        disp    MP_AT
mp_start:
        jp      mp_main
mp_desc_len:    dw 0                        ; for the .nex writer: the description's length,
mp_ptrs_off:    dw 0                        ; and where its lines' data offsets go in it
mp_tg:          ds 2 + 2 * TOGGLES_MAX      ; and the toggles (count, on, kinds, ranks), kept here, as the key state takes their memory
mp_rom_name:    db "C:/MACHINES/NEXT/ENNEXTZX.ROM",0
mp_rom_at:      dd $FD00                    ; its ROM 3's font
mp_hlp1:        db "HLP1"
mp_k_trainer:   db "trainer_",0
mp_k_toggle:    db "toggle_",0
mp_k_fix:       db "fix=",0
mp_k_colours:   db "colours=",0
mp_k_language:  db "language=",0
mp_k_own:       db "game_language_name=",0
mp_k_con:       db "colours_on=",0

mp_main:
        call    mp_rescue
        ld      hl,big_seen                 ; what the walk found of a SET3, for the big part after the menu
        ld      de,mp_bigv
        ld      bc,BIG_VARS
        ldir
        call    nb_menu                     ; a picture pack beside the patch, before HLP1 takes MP_HELP
        ld      hl,0                        ; HLP1, its first 1,024 bytes, if there is one
        ld      (mp_help_len),hl
        call    walk_begin
.h:     call    walk_next
        jr      z,.hd
        ld      de,mp_hlp1
        call    tag_is
        jr      nz,.h
        ld      bc,HELP_READ
        ld      hl,(blk_len+2)
        ld      a,h
        or      l
        jr      nz,.hc
        ld      hl,(blk_len)
        or      a
        sbc     hl,bc
        jr      nc,.hc
        ld      bc,(blk_len)
.hc:    ld      (mp_help_len),bc
        ld      a,b
        or      c
        jr      z,.hd
        ld      hl,MP_HELP
        call    read_patch
.hd:    call    mp_stock_init
; The description: flags, N, the number of lines, then the strings.
        ld      de,MP_DESC
        xor     a
        ld      (de),a
        inc     de
        ld      a,255                       ; no limit on how many are on: until 26.12.30 it was two without an OPR1
        ld      (de),a
        inc     de
        call    mp_lines
        ld      (de),a
        inc     de
        push    de                          ; the title: of the first target that has one
        call    walk_begin
.t:     call    walk_next
        jr      z,.not
        ld      de,magic_tgt1
        call    tag_is
        jr      nz,.t
        call    target_fixed
        ld      a,(smallbuf+1)
        bit     7,a
        jr      z,.text
        ld      hl,smallbuf                 ; a set of tapes: past its head, n then 5 each after the first
        ld      bc,1
        call    read_patch
        ld      a,(smallbuf)
        dec     a
        ld      c,a
        add     a,a
        add     a,a
        add     a,c
        ld      c,a
        ld      b,0
        inc     a
        ld      l,a
        ld      h,b
        ld      (work32),hl
        ld      (work32+2),bc
        ld      a,c
        or      a
        jr      z,.past
        ld      hl,smallbuf
        call    read_patch
.past:  ld      hl,blk_len
        ld      de,work32
        call    sub32
.text:  call    read_text
        ld      de,key_title
        call    text_find
        jr      c,.t
        pop     de
        push    de
        ld      a,MENU_TITLE
        call    copy_text
        pop     hl                          ; in capitals
.up:    ld      a,(hl)
        or      a
        jr      z,.upd
        cp      'a'
        jr      c,.un
        cp      'z' + 1
        jr      nc,.un
        sub     'a' - 'A'
        ld      (hl),a
.un:    inc     hl
        jr      .up
.not:   pop     hl
        ld      (hl),0
.upd:   inc     hl
        push    hl                          ; INF1: the publisher, colours_by with a colour set, patch_by
        call    walk_begin
.i:     call    walk_next
        jp      z,bad_patch
        ld      de,magic_inf1
        call    tag_is
        jr      nz,.i
        call    read_text
        pop     de
        ld      hl,key_publisher
        call    mp_inf
        ld      a,(set_counts)
        or      a
        jr      nz,.col
        ld      (de),a
        inc     de
        jr      .pby
.col:   ld      hl,key_colours_by
        call    mp_inf
.pby:   ld      hl,key_patch_by
        call    mp_inf
        call    mp_version
        call    mp_own_in
        call    mp_con_in
; Each line: kind, state, sets, name, help, the sets' names, and with the flags' bit 3 a kind of set's name
; for no set chosen.
        ld      a,(trainer_count)
        or      a
        jr      z,.fix
        ld      b,a
        ld      c,0
.tr:    push    bc
        xor     a
        call    mp_head
        pop     bc
        push    bc
        push    de
        ld      a,c
        call    trainer_entry
        push    ix                          ; the name lies before the count and the POKEs
        pop     hl
        ld      de,3
        add     hl,de
        ld      de,work32
        call    copy4
        ld      a,(ix+1)
        inc     a
        neg
        ld      e,a
        ld      d,$ff
        ld      (left),de
        ld      hl,$ffff
        ld      (left+2),hl
        ld      hl,work32
        ld      de,left
        call    add32
        ld      hl,work32
        call    seek_patch
        ld      c,(ix+1)
        ld      b,0
        ld      hl,smallbuf
        call    read_patch
        pop     de
        ld      c,(ix+1)
        ld      b,0
        ld      hl,smallbuf
        call    mp_name
        pop     bc
        push    bc
        ld      a,c
        inc     a
        ld      hl,mp_k_trainer
        call    mp_numbered
        pop     bc
        inc     c
        djnz    .tr
.fix:   ld      a,(no_main)                 ; INF1's main_line=none: no main line
        or      a
        jr      nz,.nofix
        ld      a,1                         ; the main line: off, as every line starts: ENTER plays the original
        call    mp_head
        ld      hl,fix_label
        ld      a,(hl)
        or      a
        jr      nz,.fl
        ld      hl,str_fix
.fl:    call    mp_copyz
        ld      hl,mp_k_fix
        call    mp_help
.nofix: xor     a                           ; each kind of set offered
.kd:    ld      (cur_kind),a
        cp      1
        jr      nz,.kind_line
        ld      (mp_lang_record),de
.kind_line:
        ld      c,a
        ld      b,0
        ld      hl,set_counts
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      z,.kn
        push    af
        ld      a,2
        call    mp_head
        dec     de
        pop     af
        call    mp_big_off                  ; Z: a SET3 this machine has too little memory for
        jr      nz,.ks
        xor     a                           ; no set: menu.asm shows N/A, and its key does nothing
.ks:    ld      (de),a
        inc     de
        ld      a,(cur_kind)
        or      a
        ld      hl,str_language
        jr      nz,.kl
        ld      hl,mp_con                   ; INF1's name for the colours line, if it has one:
        ld      a,(hl)                      ; colours_on's, then colours_label's
        or      a
        jr      nz,.kl
        ld      hl,colours_label
        ld      a,(hl)
        or      a
        jr      nz,.kl
        ld      hl,str_enhanced
.kl:    call    mp_copyz
        call    mp_big_off
        jr      nz,.kq
        ld      hl,mp_s_needs
        call    mp_copyz_help
        jr      .kx
.kq:    ld      a,(cur_kind)
        or      a
        ld      hl,mp_k_language
        jr      nz,.kh
        ld      a,(mp_con)                  ; colours_on: HLP1's help for it, if there is one
        or      a
        jr      z,.kc
        push    de
        ld      hl,mp_k_con
        call    mp_help
        pop     hl
        ld      a,(hl)
        or      a
        jr      nz,.kg
        ex      de,hl
.kc:    ld      hl,mp_k_colours
.kh:    call    mp_help
.kg:
        ld      a,(cur_kind)
        ld      c,a
        ld      b,0
        ld      hl,set_counts
        add     hl,bc
        ld      b,(hl)
        ld      c,1
.sn:    push    bc
        ld      a,c
        ld      (cur_n),a
        push    de
        call    mp_find_any
        call    mp_setname
        pop     bc
        inc     c
        djnz    .sn
.kx:    call    mp_own_out
.kn:    ld      a,(cur_kind)
        inc     a
        cp      KINDS
        jp      c,.kd
        call    mp_lines                    ; the first toggle line's number, for mp_ton_line
        ld      hl,tg_count
        sub     (hl)
        ld      (mp_tbase),a
        ld      a,(hl)                      ; each toggle
        or      a
        jr      z,.ptrs
        ld      b,a
        ld      c,0
.tg:    push    bc
        call    nb_na                       ; the pack's toggle, its pack not there or not right: its line,
        jr      nz,.tgh                     ; for mp_kind_allowed
        ld      (mp_nb_rec),de
.tgh:   ld      a,3
        call    mp_head
        pop     bc
        push    bc
        ld      a,c
        push    de
        call    toggle_find
        call    mp_ton_note
        call    mp_setname
        pop     bc
        push    bc
        call    nb_na                       ; and why, as its help
        ld      hl,mp_nb_help
        jr      nz,.tgk
        call    mp_copyz_help
        jr      .tgn
.tgk:   ld      a,c
        inc     a
        ld      hl,mp_k_toggle
        call    mp_numbered
.tgn:   pop     bc
        inc     c
        djnz    .tg
.ptrs:  ld      hl,-MP_DESC                 ; then 3 bytes for each line, filled in by the writer
        add     hl,de
        ld      (mp_ptrs_off),hl
        call    mp_lines
        ld      b,a
        add     a,a
        add     a,b
        ld      b,a
        xor     a
.z:     ld      (de),a
        inc     de
        djnz    .z
        ld      a,(opr_seen)
        or      a
        call    nz,mp_rules
        ld      hl,-MP_DESC
        add     hl,de
        ld      (mp_desc_len),hl
        ld      bc,MP_DESC_ROOM
        ld      a,(mp_nb)
        dec     a
        jr      nz,.room
        ld      bc,NB_PATH - MP_DESC        ; the pack's path, at NB_PATH, kept
.room:  or      a
        sbc     hl,bc
        ld      hl,msg_big
        jp      nc,fail_hl
        ld      hl,tg_count                 ; the toggles for the writer: count, on, kinds, ranks
        ld      de,mp_tg
        ld      bc,2 + 2 * TOGGLES_MAX
        ldir
; Help strings are now copied into the description. Reuse its scratch area for the font.
        ld      a,'*'                       ; the font, from the card's ROM file
        ld      hl,mp_rom_name
        ld      b,FA_READ
        rst     $08
        db      F_OPEN
        ld      hl,msg_rom
        jp      c,fail_hl
        push    af
        ld      hl,mp_rom_at
        call    seek_file
        pop     af
        push    af
        ld      hl,MP_FONT
        ld      bc,768
        ld      de,msg_rom
        call    read_exact
        pop     af
        rst     $08
        db      F_CLOSE
; The menu, then what it chose, in the command's own terms.
        call    mp_cache_in
        ld      hl,MP_DESC
        ld      de,MP_FONT
        call    menu_run
        call    mp_cache_out
        call    mp_chosen
        ret     c                           ; BREAK
        call    toggles_to_slots
        or      a
        ret
mp_chosen:
        ret     c                           ; BREAK
        ld      (mp_key),a                  ; 0 for ENTER
        ld      a,(trainer_count)
        or      a
        jr      z,.af
        ld      b,a
        ld      c,0
.at:    push    bc
        ld      a,c
        call    md_line
        inc     hl
        ld      a,(hl)
        pop     bc
        push    bc
        push    af
        ld      a,c
        call    trainer_entry
        pop     af
        ld      (ix+0),a
        pop     bc
        inc     c
        djnz    .at
.af:    ld      a,(trainer_count)
        ld      c,a
        push    bc
        call    md_count                    ; is the line after the trainers the main line? (no_main
        pop     bc                          ; from the menu itself: a start from the cache reads no INF1)
        cp      c
        jr      z,.afn
        ld      a,c
        push    bc
        call    md_line
        pop     bc
        ld      a,(hl)
        cp      1
        jr      nz,.afn
        inc     hl
        ld      a,(hl)
        xor     1
        ld      (ver_original),a
        inc     c
        xor     a
        jr      .afk
.afn:   xor     a                           ; none: the fix on, and the kinds' lines start here
        ld      (ver_original),a
        inc     a
.afk:   ld      (no_main),a
        xor     a
.ak:    ld      (cur_kind),a
        ld      e,a
        ld      d,0
        ld      hl,set_counts
        add     hl,de
        ld      a,(hl)
        or      a
        jr      z,.akn
        push    bc
        push    de
        ld      a,c
        call    md_line
        inc     hl
        ld      a,(hl)
        pop     de
        ld      hl,set_choices
        add     hl,de
        ld      (hl),a
        pop     bc
        inc     c
.akn:   ld      a,(cur_kind)
        inc     a
        cp      KINDS
        jr      c,.ak
        xor     a
        ld      (tg_on),a
        ld      a,(tg_count)
        or      a
        jr      z,.check_stock
        ld      b,a
        ld      e,1
.atg:   push    bc
        push    de
        ld      a,c
        call    md_line
        inc     hl
        ld      a,(hl)
        pop     de
        or      a
        jr      z,.atn
        ld      a,(tg_on)
        or      e
        ld      (tg_on),a
.atn:   sla     e
        pop     bc
        inc     c
        djnz    .atg
; ENTER, or the fix off: the choices fixed in what is written, so the game starts straight after
; its title, with no second menu. SPACE with the clash fix on: the .nex that carries its menu,
; starting with these choices, over a build with none (a file to keep, not to play from here).
.check_stock:
        ld      a,(mp_stock_rank)
        or      a
        jr      z,.route
        ld      b,a
        ld      a,(ver_original)
        or      a
        jr      z,.route
        xor     a
        ld      (ver_original),a
        ld      a,b
        ld      (set_counts),a
        ld      (set_choices),a
        xor     a                       ; write the exact selected stock build on ENTER or SPACE
        ret
.route: ld      a,(mp_key)
        or      a
        ret     z
        ld      a,(big_seen)                ; this loader writes no menu .nex for a patch with a SET3
        or      a
        ret     nz
        ld      a,(ver_original)
        or      a
        ret     nz
        inc     a
        ld      (menu_route),a
        xor     a
        ld      (set_choices),a
        ld      (set_choices+1),a
        ld      (tg_on),a
        ld      a,(trainer_count)
        or      a
        ret     z
        ld      b,a
.off:   ld      a,b
        dec     a
        push    bc
        call    trainer_entry
        ld      (ix+0),0
        pop     bc
        djnz    .off
        or      a
        ret

; OPR1, after the lines' offsets at DE: its count, then each rule as the menu takes it, its type,
; then each option's line and the state that is it on; DE past them. The flags say so, and N is
; no limit. Damage: a block not 1 + 5 x its count long, more than RULES_MAX, a type not 1 or 2
; (bit 7 is for readers without OPR1), or an option the menu does not offer, or two on one line.
mp_rules:
        ld      hl,MP_DESC
        set     2,(hl)
        ld      hl,opr_rec
        ld      bc,8
        push    de
        ld      de,blk_pos
        ldir
        ld      hl,blk_pos
        call    seek_patch
        pop     de
        ld      hl,(blk_len+2)
        ld      a,h
        or      l
        jp      nz,bad_patch
        ld      hl,(blk_len)
        ld      bc,1 + 5 * RULES_MAX + 1
        or      a
        sbc     hl,bc
        jp      nc,bad_patch
        ld      bc,(blk_len)
        ld      a,b
        or      c
        jp      z,bad_patch
        push    de
        ex      de,hl
        call    read_patch                  ; into the description, then made the menu's
        pop     hl
        ld      a,(hl)
        ld      b,a
        add     a,a
        add     a,a
        add     a,b
        inc     a
        ld      c,a
        ld      a,(blk_len)
        cp      c
        jp      nz,bad_patch
        inc     b
.r:     inc     hl
        dec     b
        jr      z,.end
        ld      a,(hl)
        and     $7c
        jp      nz,bad_patch
        ld      a,(hl)
        and     3
        jp      z,bad_patch
        cp      3
        jp      z,bad_patch
        ld      (hl),a
        inc     hl
        push    bc
        call    mp_option
        call    mp_option
        dec     hl
        dec     hl
        ld      a,(hl)                      ; line B
        dec     hl
        dec     hl
        cp      (hl)                        ; line A
        jp      z,bad_patch                 ; two options on one line
        inc     hl
        inc     hl
        inc     hl
        pop     bc
        jr      .r
.end:   ex      de,hl
        ret

; The option at HL, its kind and choice, made its line and state; HL past them.
mp_option:
        ld      (mp_optp),hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      (mp_ok),de
        ld      a,e
        dec     a
        cp      4
        jp      nc,bad_patch                ; kinds 1 to 4
        ld      c,0
        call    walk_begin
.w:     push    bc
        call    walk_next
        pop     bc
        jp      z,bad_patch                 ; none such
        ld      de,magic_set2
        call    tag_is
        jr      nz,.w
        push    bc
        ld      hl,tagbuf
        ld      bc,SET_FIXED
        call    read_patch
        pop     bc
        ld      a,(tagbuf+3)
        cp      BASE_SPRITE
        jr      nz,.w
        ld      de,(mp_ok)
        ld      a,(tagbuf+1)
        cp      e
        jr      nz,.w
        inc     c                           ; C: its place among those of its kind
        ld      a,(tagbuf+2)
        cp      d
        jr      nz,.w
        ld      a,(no_main)
        ld      b,a
        ld      a,(trainer_count)           ; the first kind's line: after the main line, if there is one
        inc     a
        sub     b
        ld      b,a
        ld      a,e
        cp      KIND_TOGGLE
        jr      nc,.tg
        dec     a
        jr      z,.put                      ; colours
        ld      a,(set_counts)              ; language: after colours, if offered
        or      a
        jr      z,.put
        inc     b
        jr      .put
.tg:    ld      hl,set_counts               ; past the kinds' lines
        ld      a,(hl)
        or      a
        jr      z,.t1
        inc     b
.t1:    inc     hl
        ld      a,(hl)
        or      a
        jr      z,.t2
        inc     b
.t2:    ld      hl,tg_kind                  ; the toggle of that kind and place
        ld      a,(tg_count)
        or      a
        jp      z,bad_patch
        ld      d,a
.ti:    ld      a,(hl)
        cp      e
        jr      nz,.tn
        push    hl
        push    de
        ld      de,TOGGLES_MAX
        add     hl,de
        ld      a,(hl)
        pop     de
        pop     hl
        cp      c
        jr      z,.tf
.tn:    inc     hl
        inc     b
        dec     d
        jr      nz,.ti
        jp      bad_patch                   ; one the menu does not offer
.tf:    ld      c,1
.put:   ld      hl,(mp_optp)
        ld      (hl),b
        inc     hl
        ld      (hl),c
        inc     hl
        ret

; A: how many lines the menu has.
mp_lines:
        ld      a,(trainer_count)
        inc     a
        ld      hl,no_main                  ; the main line, if there is one
        sub     (hl)
        ld      hl,set_counts
        ld      b,KINDS
.k:     inc     (hl)
        dec     (hl)
        jr      z,.n
        inc     a
.n:     inc     hl
        djnz    .k
        ld      hl,tg_count
        add     a,(hl)
        ret

; A line's head at DE: kind A, its state, off, 0 sets.
mp_head:
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        inc     de
        ld      (de),a
        inc     de
        ret

; INF1's value for the key at HL, at most MENU_TEXT characters, at DE, then a zero; DE past it.
mp_inf: ex      de,hl
        push    hl
        call    text_find
        pop     de
        jr      c,.none
        ld      a,MENU_TEXT
        call    copy_text
        inc     de
        ret
.none:  xor     a
        ld      (de),a
        inc     de
        ret

; INF1's version, if it has one: at most VERSION_MAX characters at DE, then a zero, DE
; past it, and the description's flags bit 1 set; nothing without one, or with it empty.
mp_version:
        push    de
        ld      de,key_version
        call    text_find
        pop     de
        ret     c
        ld      a,b
        or      c
        ret     z
        ld      a,VERSION_MAX
        call    copy_text
        inc     de
        ld      hl,MP_DESC
        set     1,(hl)
        ret

; INF1's game_language_name, with a language line offered: at most LANG_NAME_MAX characters at mp_own,
; then a zero, and the description's flags bit 3 set; mp_own empty without it, or with it empty.
mp_own_in:
        xor     a
        ld      (mp_own),a
        ld      a,(set_counts+1)
        or      a
        ret     z
        push    de
        ld      de,mp_k_own
        call    text_find
        jr      c,.no
        ld      a,b
        or      c
        jr      z,.no
        ld      de,mp_own
        ld      a,LANG_NAME_MAX
        call    copy_text
        ld      hl,MP_DESC
        set     3,(hl)
.no:    pop     de
        ret

; The launcher, if a power cut came between NXC Games' update's two renames of it: c:/dot/NXC not
; there and c:/dot/NXC.NEW there (whole, as the update wrote it before the first rename), it is
; renamed NXC (tools/nxc_update_ref.py's rescue_launcher, on the system drive as INSTALL.NEX puts it).
mp_rescue:
        ld      hl,mp_r_nxc
        call    .there
        ret     nc
        ld      hl,mp_r_new
        call    .there
        ret     c
        ld      hl,mp_r_new
        ld      de,mp_r_nxc
        ld      a,'$'
        rst     $08
        db      F_RENAME
        jp      after_os
; Carry when the file at HL is not there.
.there: ld      a,'$'
        ld      b,$01
        rst     $08
        db      F_OPEN
        jr      c,.os
        rst     $08
        db      F_CLOSE
        or      a
.os:    push    af
        call    after_os
        pop     af
        ret
mp_r_nxc:       db "/dot/NXC",0
mp_r_new:       db "/dot/NXC.NEW",0

; ---- the build cache's check during the menu (ci_*), once the key is made: a page of its own, if
; there is one, its part read in; a piece each time the menu waits; freed when the menu ends. What it
; finds goes at MP_HELP, read already for the description (C_IDLE: 1 when done, the .KEY's own CRC,
; the .nex's CRC, and while it reads the .nex its handle).
mp_cache_in:
        xor     a
        ld      (MP_HELP),a
        ld      (MP_HELP+9),a
        ld      (mp_cpage),a
        ld      a,(page_count)              ; the menu's page and the key's
        cp      2
        ret     nz
        ld      hl,BANK_ALLOC
        call    ide_bank
        ret     nc
        ld      a,e
        ld      (mp_cpage),a
        ld      (all_pages+2),a
        ld      a,3
        ld      (page_count),a
        ld      ix,.load
        ld      hl,mp_cmap
        jp      pre_call
.load:  rst     $08
        db      M_GETHANDLE
        ld      hl,mp_ci_at
        call    seek_file
        ld      hl,CI_AT
        ld      bc,ci_size
        jp      load_part

; The menu drawn (MENU_PAD), then the joystick's marker and keys over it (pad_drawn).
mp_draw:
        call    menu_draw
        ld      de,pad_drawn
        jr      mp_pad
; The menu's idle: the key's piece, then in the check's page the cache's and the joystick's (pad_idle).
; A: the joystick's key for the menu (mp_key), or 0.
mp_idle:
        call    pre_idle
        ld      de,pad_idle
; The routine at DE in the check's page, if there is one (none: A 0). Keeps IX.
mp_pad: ld      a,(mp_cpage)
        or      a
        ret     z
        push    ix
        push    de
        pop     ix
        ld      hl,mp_cmap
        call    pre_call
        pop     ix
        ld      a,(mp_key)
        ret

; The routine at IX with the check's page at 0x6000 (from pre_call: the stack in the 8K).
mp_cmap:
        ld      a,NR_MMU3
        call    nr_read
        push    af
        ld      a,(mp_cpage)
        call    .set
        call    .go
        pop     af
.set:   ld      e,a
        ld      a,NR_MMU3
        jp      nr_write
.go:    jp      (ix)

; At the menu's end: the joystick's marker and keys taken off (pad_end), its .nex closed, if still
; open, and its page given back. Keeps AF.
mp_cache_out:
        push    af
        ld      de,pad_end
        call    mp_pad
        ld      a,(MP_HELP+9)
        or      a
        jr      z,.f
        rst     $08
        db      F_CLOSE
        call    after_os
.f:     ld      a,(mp_cpage)
        or      a
        jr      z,.e
        ld      e,a
        ld      d,0
        ld      hl,BANK_FREE
        call    ide_bank
        call    after_os
        ld      a,2
        ld      (page_count),a
.e:     pop     af
        ret
mp_ci_at:       dd FILE_CIDLE_AT

; INF1's colours_on, with a colours line of one set (spec, "INF1"): its name for that line at mp_con,
; which then reads [ ON] with no set chosen and [OFF] with its set, and the flags' bit 3 set; mp_con
; empty without it, or with it empty.
mp_con_in:
        xor     a
        ld      (mp_con),a
        ld      a,(set_counts)
        dec     a
        ret     nz
        push    de
        ld      de,mp_k_con
        call    text_find
        jr      c,.no
        ld      a,b
        or      c
        jr      z,.no
        ld      de,mp_con
        ld      a,COLOURS_LABEL_MAX
        call    copy_text
        ld      hl,MP_DESC
        set     3,(hl)
.no:    pop     de
        ret

; The toggle find_set has just found (tagbuf): its choice into mp_tch, at its place among the toggles
; (C of the BC the line loop pushed, under its DE), when INF1 names it (mp_ton_in).
mp_ton_note:
        ld      a,(tagbuf+2)
        dec     a
        cp      4
        ret     nc
        call    mp_ton_at
        ld      a,(hl)
        or      a
        ret     z
        ld      hl,4
        add     hl,sp
        ld      c,(hl)
        ld      b,0
        ld      hl,mp_tch
        add     hl,bc
        ld      a,(tagbuf+2)
        ld      (hl),a
        ret

; HL at the name for the toggle of choice A + 1 (mp_ton). Keeps BC, DE.
mp_ton_at:
        ld      hl,mp_ton
        or      a
        ret     z
        push    de
        ld      de,COLOURS_LABEL_MAX + 1
.a:     add     hl,de
        dec     a
        jr      nz,.a
        pop     de
        ret

; MENU_TOGGLE_ON (menu.asm): A a line's number: NZ with HL at its name when it is a toggle's that
; INF1's toggle_on_N names, the line then reading the other way round; Z otherwise. Keeps BC, DE.
mp_ton_line:
        ld      hl,mp_tbase
        sub     (hl)
        cp      TOGGLES_MAX
        jr      nc,.no
        push    bc
        ld      c,a
        ld      b,0
        ld      hl,mp_tch
        add     hl,bc
        pop     bc
        ld      a,(hl)
        or      a
        ret     z
        dec     a
        call    mp_ton_at
        or      1
        ret
.no:    xor     a
        ret

; With the flags' bit 3, the line of kind cur_kind's name for no set chosen at DE: the game's
; language for the language line, empty for colours, or the byte 1 with colours_on; DE past its zero.
mp_own_out:
        ld      a,(MP_DESC)
        bit     3,a
        ret     z
        ld      a,(cur_kind)
        or      a
        ld      hl,mp_own
        jr      nz,.c
        ld      a,(mp_con)                  ; colours: empty, or 1 for colours_on's line
        or      a
        jr      z,.z
        ld      a,1
        ld      (de),a
        inc     de
        xor     a
.z:     ld      (de),a
        inc     de
        ret
.c:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.c
        ret

; BC bytes at HL as a name, at most NAME_MAX, at DE; DE past its zero.
mp_name:
        ld      a,NAME_MAX
        call    copy_text
        inc     de
        ret

; The zero-terminated string at HL as a name.
mp_copyz:
        push    hl
        ld      bc,0
.l:     ld      a,(hl)
        or      a
        jr      z,.e
        inc     hl
        inc     bc
        jr      .l
.e:     pop     hl
        jr      mp_name

; A set's name, the patch at it (tagbuf+4 its length), at the DE on the stack; DE past it.
mp_setname:
        ld      a,(tagbuf+4)
        ld      c,a
        ld      b,0
        ld      hl,smallbuf
        call    read_patch
        pop     hl                          ; the return address
        pop     de
        push    hl
        ld      a,(tagbuf+4)
        ld      c,a
        ld      b,0
        ld      hl,smallbuf
        jr      mp_name

; The key at HL, then the digit A, then '=', as the help key.
mp_numbered:
        push    de
        ld      de,mp_keybuf
.c:     ld      c,a
        ld      a,(hl)
        or      a
        jr      z,.d
        ld      (de),a
        inc     hl
        inc     de
        ld      a,c
        jr      .c
.d:     ld      a,c
        add     a,'0'
        ld      (de),a
        inc     de
        ld      a,'='
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        pop     de
        ld      hl,mp_keybuf
; The help for the key at HL (with its '='), from HLP1's whole lines, the first with a value, at
; most HELP_MAX, at DE, then a zero; DE past it.
mp_help:
        ld      (mp_keyp),hl
        push    de
        ld      hl,MP_HELP
        ld      bc,(mp_help_len)
.line:  ld      a,b
        or      c
        jr      z,.none
        push    hl
        push    bc
        ld      a,10
        cpir
        jr      nz,.cut                     ; no line end: a line cut off counts as absent
        ld      (mp_next),hl
        ld      (mp_left),bc
        pop     bc
        pop     hl
        ld      de,(mp_keyp)
.cmp:   ld      a,(de)
        or      a
        jr      z,.match
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        jr      .cmp
.match: ld      de,(mp_next)
        dec     de
        ex      de,hl
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ex      de,hl
        ld      a,b
        or      c
        jr      z,.next
        pop     de
        ld      a,HELP_MAX
        call    copy_text
        inc     de
        ret
.next:  ld      hl,(mp_next)
        ld      bc,(mp_left)
        jr      .line
.cut:   pop     bc
        pop     hl
.none:  pop     de
        xor     a
        ld      (de),a
        inc     de
        ret

; Z when the line of kind cur_kind is a SET3's that the machine has too little memory for; A kept.
mp_big_off:
        ld      c,a
        ld      a,(big_seen)
        and     a
        jr      z,.nz
        ld      a,(big_off)
        and     a
        jr      z,.nz
        ld      a,(big_kind)
        ld      hl,cur_kind
        cp      (hl)
        ld      a,c
        ret
.nz:    xor     a
        inc     a
        ld      a,c
        ret

; The help at HL, a fixed string, at DE as mp_help puts one; DE past it.
mp_copyz_help:
        push    hl
        ld      bc,0
.l:     ld      a,(hl)
        or      a
        jr      z,.e
        inc     hl
        inc     bc
        jr      .l
.e:     pop     hl
        ld      a,HELP_MAX
        call    copy_text
        inc     de
        ret

; find_set, or for kind cur_kind's SET3 its block: tagbuf its fixed part, blk_pos and blk_len it.
mp_find_any:
        ld      a,(big_seen)
        or      a
        jp      z,find_set
        ld      a,(big_kind)
        ld      hl,cur_kind
        cp      (hl)
        jp      nz,find_set
        call    walk_begin                  ; the (cur_n)th SET3 of its kind
.n:     call    walk_next
        jp      z,bad_patch
        ld      de,magic_set3
        call    tag_is
        jr      nz,.n
        ld      hl,tagbuf
        ld      bc,SET_FIXED
        call    read_patch
        ld      a,(tagbuf+3)
        cp      BASE_SPRITE
        jr      nz,.n
        ld      a,(tagbuf+1)
        dec     a
        ld      hl,big_kind
        cp      (hl)
        jr      nz,.n
        ld      hl,cur_n
        dec     (hl)
        jr      nz,.n
        ld      a,(tagbuf)
        ld      (cur_stream),a
        ret

; Optional stock-graphics Next build. Confirm the marker AND the last colour
; stream's name. Older patches and unknown profiles keep their normal semantics.
mp_stock_init:
        xor     a
        ld      (mp_stock_rank),a
        ld      a,(tg_count)
        or      a
        ret     nz
        ld      a,(opr_seen)
        or      a
        ret     nz
        ld      a,(set_counts)
        or      a
        ret     z
        ld      a,(big_seen)
        or      a
        ret     nz
        call    walk_begin
.find:  call    walk_next
        ret     z
        ld      de,magic_inf1
        call    tag_is
        jr      nz,.find
        call    read_text
        ld      de,mp_stock_key
        call    text_find
        ret     c
        ld      a,b
        or      a
        ret     nz
        ld      a,c
        cp      mp_stock_len
        ret     nz
        call    mp_stock_equal
        ret     nz
        xor     a
        ld      (cur_kind),a
        ld      a,(set_counts)
        ld      (cur_n),a
        call    find_set
        ld      a,(tagbuf+4)
        cp      mp_stock_len
        ret     nz
        ld      bc,mp_stock_len
        ld      hl,smallbuf
        call    read_patch
        ld      hl,smallbuf
        call    mp_stock_equal
        ret     nz
        ld      hl,set_counts
        ld      a,(hl)
        ld      (mp_stock_rank),a
        dec     (hl)
        ret
mp_stock_equal:
        ld      b,mp_stock_len
        ld      de,mp_stock_name
.loop:  ld      a,(de)
        cp      (hl)
        ret     nz
        inc     de
        inc     hl
        djnz    .loop
        ret
mp_stock_key: db "stock_graphics=",0
mp_stock_name: db "Original graphics"
mp_stock_len equ $-mp_stock_name
mp_kind_allowed:
        call    mp_pack_there
        ret     z
        ld      a,(mp_stock_rank)
        or      a
        jp      z,md_fix_on
        ld      de,(mp_lang_record)
        or      a
        sbc     hl,de
        jp      nz,md_fix_on
        or      1
        ret

; Toggle A's block found (find_set): its kind and rank into the menu's slot, SLOTS. In the menu part,
; from 26.12.16, as are toggle_bit and toggles_to_slots, called at its end.
toggle_find:
        ld      e,a
        ld      d,0
        ld      hl,tg_kind
        add     hl,de
        ld      a,(hl)
        ld      (slot_kinds+SLOTS),a
        ld      hl,tg_rank
        add     hl,de
        ld      a,(hl)
        ld      (cur_n),a
        ld      a,SLOTS
        ld      (cur_kind),a
        jp      find_set

; HL at tg_on, A the bit of toggle A.
toggle_bit:
        ld      b,a
        inc     b
        ld      a,$80
.r:     rlca
        djnz    .r
        ld      hl,tg_on
        ret

; Each toggle on into its slot, KINDS + its number, with the fix on.
toggles_to_slots:
        ld      a,(ver_original)
        or      a
        ret     nz
        ld      a,(tg_count)
        or      a
        ret     z
        ld      b,a
        ld      c,0
.t:     push    bc
        ld      a,c
        call    toggle_bit
        and     (hl)
        jr      z,.n
        ld      b,0                         ; toggle C on: slot KINDS + C, its kind and rank
        ld      hl,tg_kind
        add     hl,bc
        ld      a,(hl)
        ld      de,TOGGLES_MAX
        add     hl,de
        ld      e,(hl)
        ld      hl,slot_kinds+KINDS
        add     hl,bc
        ld      (hl),a
        ld      hl,set_choices+KINDS
        add     hl,bc
        ld      (hl),e
.n:     pop     bc
        inc     c
        djnz    .t
        ret

; A picture pack beside the patch (spec, "INF1", a picture pack): checked before the description is
; made, by the nb part, read in at MP_HELP (free until HLP1 is read) and run with the key's page at
; 0x8000 for its buffers, as that page is free until the menu waits (pre_call: on the 8K's stack).
; Without the key's page there is no check, and the keys are skipped, as a loader that does not know
; them skips them.
nb_menu:
        xor     a
        ld      (mp_nb),a
        ld      h,a
        ld      l,a
        ld      (mp_nb_rec),hl
        dec     a
        ld      (mp_nb_bank),a
        rst     $08
        db      M_GETHANDLE
        ld      hl,nb_file_at
        call    seek_file
        ld      hl,NB_AT
        ld      bc,nb_size
        call    load_part
        call    nb_names                    ; INF1's main_line and toggle_on_N, for any patch
        call    mp_lines                    ; with a main line, one trainer fewer if that makes eleven lines
        cp      MENU_LINES_MAX + 1
        jr      c,.fits
        ld      hl,trainer_count
        dec     (hl)
.fits:
        ld      a,(pre_step)
        cp      PS_OFF
        ret     z
        ld      hl,NB_AT
        jp      pre_call
nb_file_at:     dd FILE_NXB_AT

; Z when toggle C is the pack's, its pack not there or not right (its line N/A).
nb_na:  ld      a,(mp_nb)
        cp      2
        ret     nz
        ld      a,(mp_nb_tg)
        cp      c
        ret

mp_s_needs:     db "Needs a 2MB Next",0
mp_loader:      db LOADER_DATE,0

        define  MENU_RULES
        define  MENU_LOADER mp_loader
        define  MENU_NEEDS
        define  MENU_STOCK_PROFILE
        define  MENU_FIX_KEY mp_pack_there
        define  MENU_IDLE mp_idle
        define  MENU_PAD mp_draw
        define  MENU_LANG
        define  MENU_TOGGLE_ON mp_ton_line
        include "menu.asm"

; After ENTER or SPACE, while the menu is still up: its keys' row, found by its green ENTER (the only
; row whose first cell is A_ON), says the rebuild has started, flashing, as some take a few seconds.
; The ULA's own FLASH keeps it going while the command is busy with interrupts off.
A_BUSY          equ $c6                     ; FLASH, BRIGHT, paper black, ink yellow
menu_busy:
        ld      hl,$5800
        ld      de,32
        ld      b,0
.find:  ld      a,(hl)
        cp      A_ON
        jr      z,.got
        add     hl,de
        inc     b
        ld      a,b
        cp      24
        jr      c,.find
        ret
.got:   ld      a,b
        ld      c,0
        call    at
        ld      a,A_BUSY
        ld      (MV_ATTR),a
        ld      hl,s_patching
        ld      a,(ver_original)
        or      a
        jr      z,.say
        ld      hl,s_loading
.say:   ld      b,23
        jp      puts_max
s_patching:     db "Patching...            ",0
; build_screen without the patching look: Patching and a dot for each bank so far, on the last line
; of the game's screen.
scr_say:
        ld      a,23
        ld      c,0
        call    at
        ld      a,$47
        ld      (MV_ATTR),a
        ld      hl,s_patching
        ld      b,8
        call    puts_max
        ld      a,(scr_dots)
        or      a
        ret     z
        ld      b,a
.dot:   ld      a,'.'
        call    putc
        djnz    .dot
        ret
s_loading:      db "Loading...             ",0

mp_bigv:        ds      BIG_VARS + 15               ; the walk's SET3 state, then B_CUR and B_MAP
mp_big_at:
        ent
        disp    mp_big_at - MP_AT + WORK
BIGV            equ mp_bigv - MP_AT + WORK
big_start:
; ---------------------------------------------------------------- the big part
; Run from the menu's page mapped at 0x6000 (big_call), after the menu: SET3, an option that needs
; more memory and adds banks of its own, and two checks made once before any file is made, moved
; here for room. Its variables are the menu's copy of what the walk found (mp_bigv); once the SET3
; is chosen, B_NLEN, B_STREAM, B_POS and B_LEN are the chosen one's (big_prepare).
B_SEEN          equ BIGV
B_KIND          equ BIGV + 1
B_TOP           equ BIGV + 2
B_K             equ BIGV + 3
B_M             equ BIGV + 4
B_NLEN          equ BIGV + 5
B_STREAM        equ BIGV + 6
B_RAM           equ BIGV + 8                ; ram_total, as the walk found it
B_POS           equ BIGV + 9
B_LEN           equ BIGV + 13
B_CUR           equ BIGV + 17               ; the set find_any found is the SET3
B_MAP           equ BIGV + 18               ; a bit for each bank it adds, 14

; NZ when the SET3 is chosen.
big_on:
        ld      a,(B_SEEN)
        or      a
        ret     z
        ld      a,(B_KIND)
        ld      e,a
        ld      d,0
        ld      hl,set_choices
        add     hl,de
        ld      a,(hl)
        or      a
        ret

; find_set, or for the SET3's kind its block, as find_set leaves one.
big_find_any:
        xor     a
        ld      (B_CUR),a
        ld      a,(B_SEEN)
        or      a
        jp      z,find_set
        ld      a,(B_KIND)
        ld      hl,cur_kind
        cp      (hl)
        jp      nz,find_set
        ld      a,1
        ld      (B_CUR),a
        call    walk_begin                  ; the (cur_n)th SET3 of its kind: alternatives share banks
.n:     call    walk_next
        jp      z,bad_patch
        ld      de,big_tag
        call    tag_is
        jr      nz,.n
        ld      hl,tagbuf
        ld      bc,SET_FIXED
        call    read_patch
        ld      a,(tagbuf+3)
        cp      BASE_SPRITE
        jr      nz,.n
        ld      a,(tagbuf+1)
        dec     a
        ld      hl,B_KIND
        cp      (hl)
        jr      nz,.n
        ld      hl,cur_n
        dec     (hl)
        jr      nz,.n
        ld      a,(tagbuf)
        ld      (cur_stream),a
        ret
big_tag:        db "SET3"

; HL, past a set's fixed part and name: for the SET3, past its need, banks and table's indices too.
big_extras:
        ld      a,(B_CUR)
        or      a
        ret     z
        ld      a,(B_K)
        add     a,3
        ld      e,a
        ld      d,0
        add     hl,de
        ld      a,(B_M)
        ld      e,a
        add     hl,de
        ret

; Past the SET3's own CRC (done): its carrier's CRC, which this loader does not need, and its
; table, which big_term reads.
big_past:
        ld      a,(B_CUR)
        or      a
        ret     z
        ld      a,(B_M)
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,4
        add     hl,de
        ld      (work32),hl
        ld      hl,0
        ld      (work32+2),hl
        ld      hl,blk_pos
        ld      de,work32
        call    add32
        ld      hl,blk_len
        ld      de,work32
        call    sub32
        jp      c,bad_patch
        ret

; With the SET3 chosen, with any SET2 or toggle besides (big_term, big_slot): the chosen one of
; its alternatives, which must fit its block and have the first's need and counts of banks and
; table entries, as a writer gives alternatives one need, one set of banks and one table; its
; banks added to the header, each above 7, rising, to its need and not listed before (byte 8 if
; one is above 47); 16K more in the output for each; and its need for OPT1's.
big_prepare:
        call    big_on
        ret     z
        ld      (cur_n),a
        ld      a,(B_KIND)
        ld      (cur_kind),a
        call    big_find_any
        ld      hl,blk_pos                  ; its place and length, kept in place of the first's
        ld      de,B_POS
        ld      bc,8
        ldir
        ld      a,(tagbuf+4)
        ld      (B_NLEN),a
        ld      a,(cur_stream)
        ld      (B_STREAM),a
        ld      hl,0                        ; its need, k, its banks and m
        call    big_seek
        ld      a,(B_K)
        ld      c,a
        ld      b,0
        inc     bc
        inc     bc
        inc     bc
        ld      hl,smallbuf
        call    read_patch
        ld      hl,(smallbuf)
        ld      a,(B_TOP)
        cp      l
        jp      nz,bad_patch
        ld      a,(B_K)
        cp      h
        jp      nz,bad_patch
        ld      e,a
        ld      d,0
        ld      hl,smallbuf+2
        add     hl,de
        ld      a,(B_M)
        cp      (hl)
        jp      nz,bad_patch
        ld      l,a                         ; and all of them, its CRCs and its table, in the block:
        ld      h,d                         ; 3 + k + 5m + 8 after its name
        ld      c,l
        ld      b,h
        add     hl,hl
        add     hl,hl
        add     hl,bc
        ld      a,(B_NLEN)
        add     a,SET_FIXED + 11
        ld      c,a
        add     hl,bc
        add     hl,de
        ex      de,hl
        ld      hl,B_LEN
        ld      bc,0
        call    below32
        jp      c,bad_patch
        ld      a,(B_K)
        or      a
        jr      z,.len
        ld      b,a
        ld      c,7
        ld      hl,smallbuf+2
.bank:  ld      a,(hl)
        cp      c
        jp      c,bad_patch
        jp      z,bad_patch
        ld      c,a
        push    hl
        push    bc
        ld      a,(B_TOP)
        cp      c
        jp      c,bad_patch
        ld      a,c
        call    header_has
        jp      nz,bad_patch
        ld      (hl),1
        ld      hl,HDR+9
        inc     (hl)
        ld      a,c
        cp      48
        jr      c,.low
        ld      a,1
        ld      (HDR+8),a
.low:   ld      a,c
        call    big_bit
        or      (hl)
        ld      (hl),a
        pop     bc
        pop     hl
        inc     hl
        djnz    .bank
.len:   ld      a,(B_K)                     ; 16K x k more: k << 14
        ld      c,a
        rrca
        rrca
        and     $c0
        ld      (work32+1),a
        ld      a,c
        srl     a
        srl     a
        ld      (work32+2),a
        xor     a
        ld      (work32),a
        ld      (work32+3),a
        ld      hl,want+4
        ld      de,work32
        call    add32
        ld      a,(B_TOP)
        ld      (ram_bank),a
        ret

; HL at bank A's byte of B_MAP, A its bit. Keeps C.
big_bit:
        ld      e,a
        rrca
        rrca
        rrca
        and     31
        ld      l,a
        ld      h,0
        ld      a,e
        ld      de,B_MAP
        add     hl,de
        and     7
        ld      b,a
        inc     b
        ld      a,1
.r:     rrca
        djnz    .r
        ret

; NZ when bank cur_bank is one the chosen SET3 adds.
big_has:
        call    big_on
        ret     z
        ld      a,(cur_bank)
        call    big_bit
        and     (hl)
        ret

; The patch at the chosen SET3's data, HL bytes past its name.
big_seek:
        ld      a,(B_NLEN)
        add     a,SET_FIXED
        ld      e,a
        ld      d,0
        add     hl,de
        ld      (left),hl
        ld      hl,0
        ld      (left+2),hl
        ld      hl,left
        ld      de,B_POS
        call    add32
        ld      hl,left
        jp      seek_patch

; From sets_open, with slot cur_kind's CRC decrypted in tmp5, which it then takes in as
; want ^= tmp5 ^ OUT1's CRC. With the SET3 chosen the output's CRC is its own, and for each other
; set chosen its table's entry for that set XOR its own (spec, "SET3", "The check"). So another
; set's tmp5 becomes its entry XOR OUT1's CRC; the SET3's own stays when an even number of others
; are chosen, so that it counts once in all, and is 0 when an odd number are, so that OUT1's cancels.
big_term:
        call    big_on
        ret     z
        ld      a,(B_CUR)
        or      a
        jr      z,.other
        ld      hl,set_choices              ; how many are chosen, the SET3 among them
        ld      bc,SLOTS * 256
.count: ld      a,(hl)
        or      a
        jr      z,.off
        inc     c
.off:   inc     hl
        djnz    .count
        bit     0,c
        ret     nz
        ld      hl,tmp5
        ld      b,4
.zero:  ld      (hl),0
        inc     hl
        djnz    .zero
        ret
.other: ld      a,(B_M)                     ; this set's place in the table's indices: once, or damage
        or      a
        jp      z,bad_patch
        ld      a,(B_K)
        add     a,3
        ld      l,a
        ld      h,0
        call    big_seek
        ld      a,(B_M)
        ld      c,a
        ld      b,0
        ld      hl,smallbuf
        call    read_patch
        ld      a,(B_M)
        ld      b,a
        ld      c,0
        ld      e,$ff
        ld      hl,smallbuf
.find:  ld      a,(cur_stream)
        cp      (hl)
        jr      nz,.not
        inc     e
        jp      nz,bad_patch
        ld      e,c
.not:   inc     hl
        inc     c
        djnz    .find
        inc     e
        jp      z,bad_patch
        dec     e
        push    de
        ld      a,(B_STREAM)                ; its entry: the table's stream, past the entries before it
        ld      (set_tag+3),a
        ld      de,set_tag
        ld      c,BIG_TABLE_INDEX
        call    stream_open
        pop     de
        push    de
        ld      a,e
        or      a
        jr      z,.at
.skip:  push    af
        ld      hl,work32
        ld      bc,4
        call    rc4_xor
        pop     af
        dec     a
        jr      nz,.skip
.at:    pop     hl
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      a,(B_M)
        ld      e,a
        ld      d,0
        add     hl,de
        ld      a,(B_K)
        add     a,3 + 8                     ; past m's indices and the SET3's two CRCs
        ld      e,a
        add     hl,de
        call    big_seek
        ld      hl,tmp5
        ld      bc,4
        call    read_patch
        ld      hl,tmp5
        ld      bc,4
        call    rc4_xor
        ld      hl,tmp5
        ld      de,out_buf
        ld      b,4
.out:   ld      a,(de)
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .out
        ret

; From bank_sets: NZ when slot cur_kind is chosen and may have a chunk for bank cur_bank. On a
; bank the chosen SET3 adds only its slot may: another set's chunk there is never taken, and so
; is left over, which is damage, as a SET2's chunks are for the banks the base lists.
big_slot:
        ld      a,(cur_kind)
        ld      e,a
        ld      d,0
        ld      hl,set_choices
        add     hl,de
        ld      a,(hl)
        or      a
        ret     z
        call    big_has
        jr      z,.yes
        ld      a,(B_KIND)
        ld      hl,cur_kind
        cp      (hl)
        jr      z,.yes
        xor     a
        ret
.yes:   or      1
        ret

; Walk the file again for its BNK1 blocks: refuse bad lengths, bad banks, a
; bank given twice. Nothing is decompressed. Here for room, through big_call.
load_bank_index:
        call    walk_begin
.next:  call    walk_next
        ret     z
        ld      de,magic_bnk1
        call    tag_is
        jr      nz,.next
        ld      hl,blk_len                  ; bank number and length, at least
        ld      bc,0
        ld      de,3
        call    below32
        jp      c,bad_patch
        ld      hl,tagbuf
        ld      bc,3
        call    read_patch
        ld      a,(tagbuf)
        cp      112
        jp      nc,bad_patch
        ld      (cur_bank),a
        ld      hl,(tagbuf+1)               ; at most a bank
        ld      de,BANK_SIZE+1
        or      a
        sbc     hl,de
        jp      nc,bad_patch
        call    bank_index_entry
        jp      nz,bad_patch                ; given twice
        ld      hl,(tagbuf+1)
        ld      (ix+8),l
        ld      (ix+9),h
        ld      hl,blk_len                  ; the stream's length: the rest
        ld      de,three
        call    sub32
        ld      a,(ix+8)
        or      (ix+9)
        jr      nz,.has
        ld      hl,blk_len                  ; no data: none may follow
        call    is_zero32
        jp      nz,bad_patch
.has:   ld      hl,blk_pos
        ld      de,three
        call    add32
        ld      hl,blk_pos
        push    ix
        pop     de
        ld      bc,8
        ldir
        jr      .next

; All banks the header lists must come from somewhere, before any file is made.
all_banks_available:
        ld      b,112
        ld      c,0
.b:     push    bc
        ld      a,c
        ld      (cur_bank),a
        call    bank_index_entry
        push    af
        ld      a,(cur_bank)
        call    header_has
        jr      nz,.listed
        pop     af                          ; a BNK1 for a bank not listed is damage
        jp      nz,bad_patch
        jr      .ok
.listed:
        ld      a,(ram_bank)                ; OPT1 may say more than the header lists, not less
        ld      hl,cur_bank
        cp      (hl)
        jp      c,bad_patch
        pop     af
        jr      nz,.ok
        call    big_has                     ; a bank the chosen SET3 adds: from zeros
        jr      nz,.ok
        ld      a,(cur_bank)
        call    part_has
        jp      nc,bad_patch
.ok:    pop     bc
        inc     c
        djnz    .b
                                            ; on into check_screen
check_screen:
        call    screen_size
        ld      a,(scr_left+2)              ; chunks = size / 16384, rounded up
        ld      h,a
        ld      a,(scr_left+1)
        ld      l,a
        ld      a,(scr_left)
        or      a
        jr      z,.even
        inc     hl                          ; (a palette: 512 is $200, not a low byte)
.even:  ld      de,$3f
        add     hl,de
        add     hl,hl
        add     hl,hl
        ld      a,h
        ld      (scr_chunks),a
        xor     a
        ld      (scr_mask),a
        call    walk_begin
        ld      ix,PK_AT+18                 ; the SCR1 blocks the first walk noted
        call    pak_call
.next:  call    walk_next
        jr      z,.end
        ld      de,magic_scr1
        call    tag_is
        jr      nz,.next
        ld      hl,blk_len
        ld      bc,0
        ld      de,3
        call    below32
        jp      c,bad_patch
        ld      hl,tagbuf
        ld      bc,3
        call    read_patch
        ld      a,(scr_chunks)
        ld      c,a
        ld      a,(tagbuf)
        cp      c
        jp      nc,bad_patch
        ld      b,a
        inc     b
        ld      a,$80
.bit:   rlca
        djnz    .bit
        ld      c,a
        ld      a,(scr_mask)
        ld      b,a
        and     c
        jp      nz,bad_patch
        ld      a,b
        or      c
        ld      (scr_mask),a
        ld      hl,(tagbuf+1)               ; at most 16K, and data if it says so
        ld      de,BANK_SIZE+1
        or      a
        sbc     hl,de
        jp      nc,bad_patch
        ld      hl,(tagbuf+1)
        ld      a,h
        or      l
        jr      nz,.next
        ld      hl,blk_len
        ld      de,three
        call    same_tag
        jp      nz,bad_patch
        jr      .next
.end:   ld      a,(scr_chunks)              ; all of them there
        ld      b,a
        xor     a
        inc     b
.count: dec     b
        jr      z,.counted
        scf
        rla
        jr      .count
.counted:
        ld      c,a
        ld      a,(scr_mask)
        cp      c
        jp      nz,bad_patch
        ret

; INF1's build_screen: a screen the player's own game file holds as it is, 6912 bytes at the
; offset given, such as a tape's SCREEN$ block. It is read straight to the display at ENTER,
; before the game is checked. Without the patching look, Patching comes on its last line, with a dot
; for each bank made (scr_bank). BASIC's CLS before .nexload then clears to black. (Here for room.)
big_scr_first:
        ld      a,(scr_show)                ; 1 only: 2 (nex) is put up at the end of the menu
        dec     a
        ret     nz
        xor     a
        out     ($fe),a
        ld      a,7                         ; ATTR_P and BORDCR: white on black
        ld      ($5c8d),a
        ld      ($5c48),a
        ld      a,(gh)
        ld      hl,scr_at
        call    seek_file
        ld      hl,$4000
        ld      bc,6912
        ld      a,(gh)                      ; what there is of it: a short file is for unlock to refuse
        rst     $08
        db      F_READ
        call    after_os
        xor     a
        ret

; The patching look (lk_*): one more page, the last taken, its part read into it at 0xA000 and
; started at 0x6000 (lk_init), which notes the page in look_page; with none to be had, no look.
; (Here for room.)
big_look:
        call    work_begin.one              ; in all_pages while its part is read in, so that a refusal
big_look_got:                               ; frees it
        ret     nc
        push    af
        call    map_slot5
        rst     $08
        db      M_GETHANDLE
        ld      hl,b_look_at
        call    seek_file
        ld      hl,LK_AT+$4000
        ld      bc,look_size
        call    load_part
        call    map_iopage
        ld      hl,page_count               ; then the look's own (look_page), which it frees itself
        dec     (hl)
        pop     af
        ld      ix,LK_AT+3
        jp      big_call_a
b_look_at:      dd FILE_LOOK_AT

; The cache's part read into this page over the menu's code, which is done with, and run (c_look).
big_cache:
        rst     $08
        db      M_GETHANDLE
        ld      hl,b_cache_at
        call    seek_file
        ld      hl,C_AT
        ld      bc,cache_size
        call    load_part
        jp      C_AT
b_cache_at:     dd FILE_CACHE_AT

big_end:
        ent
        disp    mp_big_at + big_end - big_start
        db      "NXQ1"
mp_end:
mp_size         equ mp_end - mp_start
; Not read from the file: the page's memory after the part.
mp_help_len     equ mp_end                  ; 2
mp_next         equ mp_end + 2
mp_left         equ mp_end + 4
mp_keyp         equ mp_end + 6
mp_key          equ mp_end + 8
mp_keybuf       equ mp_end + 9              ; 12
mp_ok           equ mp_end + 21             ; 2: a rule's option, its kind and choice
mp_optp         equ mp_end + 23             ; 2: and where it is
mp_own          equ mp_end + 25             ; LANG_NAME_MAX + 1: the game's language, for the language line
mp_con          equ mp_own + LANG_NAME_MAX + 1 ; COLOURS_LABEL_MAX + 1: colours_on's name for the colours line
mp_cpage        equ mp_con + COLOURS_LABEL_MAX + 1 ; the cache's check's page; 0: none
mp_stock_rank   equ mp_cpage + 1
mp_lang_record  equ mp_stock_rank + 1
mp_nb           equ mp_lang_record + 2      ; a picture pack beside the patch (nb_*): 0 none, 1 good, 2 not
mp_nb_tg        equ mp_nb + 1               ; its toggle, from 0
mp_nb_bank      equ mp_nb + 2               ; pack_path's bank; 255: no pack keys
mp_nb_off       equ mp_nb + 3               ; 2: and offset
mp_nb_rec       equ mp_nb + 5               ; 2: its toggle's line in the description, when it is N/A; 0: none
mp_nb_help      equ mp_nb + 7               ; HELP_MAX + 1: why, as that line's help
mp_ton          equ mp_nb_help + HELP_MAX + 1 ; TON_SIZE: INF1's toggle_on_1 to 4, each a toggle line's name (mp_ton_in)
TON_SIZE        equ 4 * (COLOURS_LABEL_MAX + 1)
mp_tch          equ mp_ton + TON_SIZE       ; TOGGLES_MAX: each toggle line's choice when INF1 names it; 0: not
mp_tbase        equ mp_tch + TOGGLES_MAX    ; the first toggle line's number
MENU_RAM        equ mp_tbase + 1            ; MENU_RAM_SIZE
MP_HELP         equ MENU_RAM + MENU_RAM_SIZE ; HELP_READ, used while constructing the lines
MP_FONT         equ MP_HELP + 256            ; after construction, first bytes reserved for cache feedback
MP_DESC         equ MP_HELP + HELP_READ
MP_DESC_ROOM    equ $C000 - MP_DESC
        assert  MP_DESC_ROOM >= 1024, "the menu's page has too little room for its description"
        display "menu part: ", /d, mp_size, ", room for the description: ", /d, MP_DESC_ROOM
        ent

; ============================================== the menu .nex's writer, read in after the bare banks
; Over the game's part, which is done with by then. See the spec's "A .nex that carries its menu":
; the bare file is written; this writes M0 (the stub, its parameters, the description, the shadow
; below the build's stack) and the data (each line's trainer POKEs or decoded set chunks), then
; puts the header, the stub's count of banks and the lines' offsets in place, as tools/nxc.py
; apply_menu writes them, byte for byte.

STUB_BLOCK      equ 57
STUB_DESC_END   equ $1D00

        disp    z80_part_at
mnx_start:
        ld      hl,HDR+4                    ; what a build must be to carry its menu
        ld      de,mnx_v12
        call    same_tag
        jp      nz,mnx_refuse
        ld      hl,(HDR+140)                ; no file handle passed on
        ld      a,h
        or      l
        jp      nz,mnx_refuse
        ld      hl,(HDR+14)                 ; a start the last 57 bytes can reach
        ld      (mnx_pc),hl
        ld      de,$4000 + STUB_BLOCK
        or      a
        sbc     hl,de
        jp      c,mnx_refuse
        ld      a,(mnx_pc+1)
        and     $1f
        jr      nz,.pc
        ld      a,(mnx_pc)
        or      a
        jr      z,.pc
        cp      5
        jp      c,mnx_refuse
.pc:    ld      hl,(HDR+12)
        ld      (mnx_sp),hl
        ld      a,(HDR+139)
        ld      (mnx_entry),a
        ld      a,(ram_bank)                ; M0: above all the build needs
        inc     a
        ld      (mnx_m0),a
        ld      hl,out_len                  ; M0's place: just after the bare file
        ld      de,mnx_m0pos
        call    copy4
        ld      a,(all_pages)               ; the description's size, from the menu's page
        call    map_slot5
        ld      hl,(mp_desc_len)
        ld      (mnx_desc_len),hl
        ld      hl,(mp_ptrs_off)
        ld      (mnx_ptrs_off),hl
        ld      hl,mp_tg
        ld      de,mnx_tg
        ld      bc,2 + 2 * TOGGLES_MAX
        ldir
        ld      a,(MP_DESC)                 ; the stub: with the game's language named, the third;
        ld      hl,STUB3_LEN                ; otherwise the one with rules for a patch with OPR1
        ld      de,file_stub3_at
        bit     3,a
        jr      nz,.st
        and     4
        ld      hl,STUB1_LEN
        ld      de,file_stub1_at
        jr      z,.st
        ld      hl,STUB2_LEN
        ld      de,file_stub2_at
.st:    ld      (mnx_stub_len),hl
        ld      (mnx_stub_at),de
        call    map_iopage
        ld      de,(mnx_desc_len)
        add     hl,de
        ld      (mnx_desc_end),hl
        ld      de,STUB_DESC_END + 1
        or      a
        sbc     hl,de
        jr      nc,mnx_refuse
        xor     a
        ld      (mnx_shadow),a
        ld      (mnx_line),a
        ld      (mnx_paged),a
        ld      hl,(mnx_sp)                 ; the shadow: 16 below SP, if that is in the entry bank
        ld      de,-16
        add     hl,de
        ld      a,h
        cp      $c0
        jr      c,.ns
        sub     $c0
        ld      h,a
        ld      (mnx_lo),hl
        call    mnx_room
        jr      c,mnx_refuse
        ld      a,1
        ld      (mnx_shadow),a
        call    mnx_shadow_read
.ns:    call    mnx_write_m0
        call    mnx_data
        jp      mnx_fix

mnx_refuse:
        ld      hl,msg_no_menu
        jp      fail_hl

; NC when the shadow's 16 bytes lie in M0's free room.
mnx_room:
        ld      hl,(mnx_lo)
        ld      de,$3f80
        or      a
        sbc     hl,de
        ret     nc
        ld      hl,(mnx_lo)
        ld      de,$1d40
        or      a
        sbc     hl,de
        jr      c,.low
        ld      hl,(mnx_lo)
        ld      de,$2000 - 16 + 1
        or      a
        sbc     hl,de
        ccf
        ret
.low:   ld      hl,(mnx_lo)                 ; or after the stub and description, to 0x1D00
        ld      de,STUB_DESC_END - 16 + 1
        or      a
        sbc     hl,de
        ccf
        ret     c
        ld      hl,(mnx_lo)
        ld      de,(mnx_desc_end)
        or      a
        sbc     hl,de
        ret

; The entry bank's 16 bytes below SP as the bare file holds them, read back from it.
mnx_shadow_read:
        ld      hl,0
        ld      (work32),hl
        ld      (work32+2),hl
        ld      b,0                         ; its place among the listed banks, x 16K
.o:     push    bc
        call    order_bank
        call    header_has
        jr      z,.n
        ld      a,(cur_bank)
        ld      hl,mnx_entry
        cp      (hl)
        jr      z,.got
        ld      hl,work32+1
        ld      a,(hl)
        add     a,$40
        ld      (hl),a
        jr      nc,.n
        inc     hl
        inc     (hl)
.n:     pop     bc
        inc     b
        ld      a,b
        cp      112
        jr      c,.o
        jp      bad_patch
.got:   pop     bc
        ld      hl,(mnx_lo)                 ; + lo + 512 + the screen
        ld      de,512
        add     hl,de
        ld      (left),hl
        ld      hl,0
        ld      (left+2),hl
        ld      hl,work32
        ld      de,left
        call    add32
        call    screen_size
        ld      hl,work32
        ld      de,scr_left
        call    add32
        ld      a,(oh)
        ld      hl,work32
        call    seek_file
        ld      a,(oh)
        ld      hl,mnx_sh
        ld      bc,16
        ld      de,msg_write
        call    read_exact
        ld      a,(oh)                      ; back to the end
        ld      hl,mnx_m0pos
        jp      seek_file

; M0: the stub with its parameters, the description from the menu's page, the shadow.
mnx_write_m0:
        ld      de,WORK
        call    fill_zeros
        rst     $08                         ; the stub, from this command's own file, with its tag,
        db      M_GETHANDLE                 ; which the description then covers
        ld      hl,(mnx_stub_at)
        call    seek_file
        ld      bc,(mnx_stub_len)
        inc     bc
        inc     bc
        inc     bc
        inc     bc
        ld      hl,WORK
        call    load_part
        ld      a,(all_pages)
        call    map_slot5
        ld      hl,WORK
        ld      de,(mnx_stub_len)
        add     hl,de
        ex      de,hl
        ld      hl,MP_DESC
        ld      bc,(mnx_desc_len)
        ldir
        call    map_iopage
        ld      ix,WORK - 8                 ; the parameters
        ld      de,(mnx_stub_len)
        add     ix,de
        ld      a,(mnx_m0)
        add     a,a
        ld      (ix+0),a
        ld      hl,(mnx_pc)
        ld      (ix+1),l
        ld      (ix+2),h
        ld      hl,(mnx_sp)
        ld      (ix+3),l
        ld      (ix+4),h
        ld      a,(mnx_entry)
        add     a,a
        ld      (ix+5),a
        ld      a,(mnx_shadow)
        ld      (ix+7),a
        set     0,(ix+8)                    ; the description's flags: the main line fixed on
        or      a
        jr      z,.w
        ld      hl,(mnx_lo)
        ld      de,WORK
        add     hl,de
        ex      de,hl
        ld      hl,mnx_sh
        ld      bc,16
        ldir
.w:     ld      hl,WORK
        ld      bc,BANK_SIZE
        jp      write_out

; The data, from M0 + 1, in the lines' order, each line's offset kept.
mnx_data:
        ld      hl,out_len
        ld      de,mnx_dstart
        call    copy4
        ld      a,(trainer_count)
        or      a
        jr      z,.fix
        ld      b,a
        ld      c,0
.tr:    push    bc
        call    mnx_mark
        pop     bc
        push    bc
        ld      a,c
        call    trainer_entry
        ld      a,(ix+2)                    ; its count, then its POKEs as TRN1 has them
        ld      (mnx_one),a
        ld      hl,mnx_one
        ld      bc,1
        call    write_out
        pop     bc
        push    bc
        ld      a,c
        call    trainer_entry
        push    ix
        pop     hl
        ld      de,3
        add     hl,de
        call    seek_patch
        ld      a,(mnx_one)
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      (mnx_n),hl
        ld      b,h
        ld      c,l
        ld      hl,IOBUF
        call    read_patch
        ld      hl,IOBUF                    ; none may change the shadow
        ld      a,(mnx_one)
.pk:    push    af
        ld      a,(mnx_shadow)
        or      a
        jr      z,.pn
        ld      a,(mnx_entry)
        cp      (hl)
        jr      nz,.pn
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        dec     hl
        dec     hl
        call    mnx_in_shadow
        jp      nc,mnx_refuse
.pn:    inc     hl
        inc     hl
        inc     hl
        inc     hl
        pop     af
        dec     a
        jr      nz,.pk
        ld      hl,IOBUF
        ld      bc,(mnx_n)
        call    write_out
        pop     bc
        inc     c
        djnz    .tr
.fix:   ld      a,(no_main)                 ; INF1's main_line=none: no main line
        or      a
        jr      nz,.nofx
        ld      hl,mnx_line                 ; the main line: no data
        ld      a,(hl)
        inc     (hl)
        call    mnx_ptr
        ld      (hl),$ff
        inc     hl
        ld      (hl),$ff
        inc     hl
        ld      (hl),$ff
.nofx:  xor     a
.kd:    ld      (mnx_kind),a                ; each kind of set: all its sets, in turn
        ld      e,a
        ld      d,0
        ld      hl,set_counts
        add     hl,de
        ld      a,(hl)
        or      a
        jr      z,.kn
        push    af
        call    mnx_mark
        pop     bc
        ld      c,1
.sn:    push    bc
        ld      a,(mnx_kind)
        inc     a
        ld      b,c
        call    mnx_set
        pop     bc
        inc     c
        djnz    .sn
.kn:    ld      a,(mnx_kind)
        inc     a
        cp      KINDS
        jr      c,.kd
        ld      a,(mnx_tg)                  ; each toggle
        or      a
        ret     z
        ld      b,a
        ld      c,0
.tg:    push    bc
        call    mnx_mark
        pop     bc
        push    bc
        ld      b,0
        ld      hl,mnx_tg + 2
        add     hl,bc
        ld      a,(hl)
        ld      de,TOGGLES_MAX
        add     hl,de
        ld      b,(hl)
        call    mnx_set
        pop     bc
        inc     c
        djnz    .tg
        ret

; NC when DE, an offset in the entry bank, is in the shadow.
mnx_in_shadow:
        push    hl
        ld      hl,(mnx_lo)
        ex      de,hl
        or      a
        sbc     hl,de                       ; offset - lo
        jr      c,.r
        ld      de,16
        sbc     hl,de
        ccf
.r:     pop     hl
        ret

; Line (mnx_line)'s data offset: where the output has got to, from the data's start.
mnx_mark:
        ld      hl,out_len
        ld      de,work32
        call    copy4
        ld      hl,work32
        ld      de,mnx_dstart
        call    sub32
        ld      hl,mnx_line
        ld      a,(hl)
        inc     (hl)
        call    mnx_ptr
        ex      de,hl
        ld      hl,work32
        ld      bc,3
        ldir
        ret

; HL at line A's 3 bytes in the offsets' table.
mnx_ptr:
        ld      l,a
        ld      h,0
        ld      e,l
        ld      d,h
        add     hl,hl
        add     hl,de
        ld      de,mnx_ptrs
        add     hl,de
        ret

; The set of SET2 kind A and choice B, decoded a chunk at a time in its three pages, each written
; as its bank, its length and the chunk; then 0xFF.
mnx_set:
        ld      (slot_kinds),a
        ld      a,b
        ld      (set_choices),a
        xor     a
        ld      (set_choices+1),a
        ld      a,(mnx_paged)               ; three pages for it, once: a tape's, done with, or new ones
        or      a
        jr      nz,.open
        inc     a
        ld      (mnx_paged),a
        ld      a,(page_count)
        cp      1 + PAGES + SET_PAGES
        jr      nc,.open
        ld      b,SET_PAGES
.al:    push    bc
        ld      hl,BANK_ALLOC
        call    ide_bank
        ld      a,e
        pop     bc
        jr      c,.got
        ld      a,(look_page)               ; none: the patching look's page given up for it, if it has one
        or      a
        ld      hl,msg_ram_set
        jp      z,fail_hl
        push    bc
        ld      ix,LK_AT+6
        call    big_call_a
        pop     bc
        jr      .al
.got:   ld      hl,page_count
        ld      e,(hl)
        inc     (hl)
        ld      d,0
        ld      hl,all_pages
        add     hl,de
        ld      (hl),a
        djnz    .al
.open:  xor     a
        call    sets_open
        ld      b,0
.o:     push    bc
        call    order_bank
        call    header_has
        jr      z,.n
        xor     a
        call    bank_sets
        ld      hl,(t_len)
        ld      a,h
        or      l
        jr      z,.n
        ld      (mnx_head+1),hl
        ld      a,(cur_bank)
        ld      (mnx_head),a
        ld      hl,mnx_head
        ld      bc,3
        call    write_out
        ld      hl,(t_base)
        call    map3
        ld      a,(mnx_shadow)
        or      a
        call    nz,mnx_chunk_shadow
        ld      hl,WORK
        ld      bc,(t_len)
        call    write_out
        call    map_std
.n:     pop     bc
        inc     b
        ld      a,b
        cp      112
        jr      c,.o
        ld      hl,set_recs+4
        call    is_zero32
        jp      nz,bad_patch
        ld      a,$ff
        ld      (mnx_one),a
        ld      hl,mnx_one
        ld      bc,1
        jp      write_out

; With the chunk at WORK for the entry bank, no bit of the shadow may be set.
mnx_chunk_shadow:
        ld      a,(cur_bank)
        ld      hl,mnx_entry
        cp      (hl)
        ret     nz
        ld      de,(mnx_lo)
        ld      b,16
.b:     push    bc
        push    de
        ld      a,e                         ; the bit for offset DE
        and     7
        ld      b,a
        inc     b
        ld      a,$01
.r:     rrca
        djnz    .r
        ld      c,a
        srl     d
        rr      e
        srl     d
        rr      e
        srl     d
        rr      e
        ld      hl,WORK
        add     hl,de
        ld      a,(hl)
        and     c
        jp      nz,mnx_refuse
        pop     de
        inc     de
        pop     bc
        djnz    .b
        ret

; The padding, then what goes back in place: the header, the stub's count of banks, the lines'
; offsets. The output's expected length grows by the menu banks'.
mnx_fix:
        ld      hl,out_len                  ; the menu banks' length, so far
        ld      de,work32
        call    copy4
        ld      hl,work32
        ld      de,mnx_m0pos
        call    sub32
        ld      hl,(work32)
        ld      a,h
        and     $3f
        ld      h,a
        or      l
        jr      z,.full
        ex      de,hl
        ld      hl,BANK_SIZE
        or      a
        sbc     hl,de
        push    hl
        ld      de,WORK
        call    fill_zeros
        pop     bc
        ld      hl,WORK
        call    write_out
        jr      mnx_fix
.full:  ld      a,(work32+1)                ; banks: the length / 16K
        rlca
        rlca
        and     3
        ld      b,a
        ld      a,(work32+2)
        add     a,a
        add     a,a
        or      b
        ld      (mnx_count),a
        ld      b,a
        ld      a,(mnx_m0)
        add     a,b
        dec     a
        cp      112
        jp      nc,mnx_refuse
        cp      48
        jr      c,.mb
        ld      a,1
        ld      (HDR+8),a
.mb:    ld      hl,HDR+18                   ; each menu bank listed
        ld      a,(mnx_m0)
        ld      e,a
        ld      d,0
        add     hl,de
.f:     ld      (hl),1
        inc     hl
        djnz    .f
        ld      hl,HDR+9
        ld      a,(mnx_count)
        add     a,(hl)
        ld      (hl),a
        ld      hl,$c000
        ld      (HDR+14),hl
        ld      a,(mnx_m0)
        ld      (HDR+139),a
        ld      hl,want+4                   ; the length the output must have
        ld      de,work32
        call    add32
        ld      hl,out_len
        ld      de,mnx_end
        call    copy4
        ld      hl,0
        ld      (work32),hl
        ld      (work32+2),hl
        ld      hl,HDR
        ld      bc,512
        call    mnx_put
        ld      hl,(mnx_stub_len)           ; the stub's count of banks
        dec     hl
        dec     hl
        ld      a,(mnx_count)
        ld      (mnx_one),a
        call    mnx_at_m0
        ld      hl,mnx_one
        ld      bc,1
        call    mnx_put
        ld      hl,(mnx_ptrs_off)           ; the lines' offsets
        ld      de,(mnx_stub_len)
        add     hl,de
        call    mnx_at_m0
        ld      a,(mnx_line)
        ld      l,a
        ld      h,0
        ld      e,l
        ld      d,h
        add     hl,hl
        add     hl,de
        ld      b,h
        ld      c,l
        ld      hl,mnx_ptrs
        call    mnx_put
        ld      hl,mnx_end
        ld      de,out_len
        jp      copy4

; work32 = M0's place + HL.
mnx_at_m0:
        ld      (left),hl
        ld      hl,0
        ld      (left+2),hl
        ld      hl,mnx_m0pos
        ld      de,work32
        call    copy4
        ld      hl,work32
        ld      de,left
        jp      add32

; BC bytes from HL, at the output's place work32.
mnx_put:
        push    hl
        push    bc
        ld      a,(oh)
        ld      hl,work32
        call    seek_file
        pop     bc
        pop     hl
        jp      write_out

msg_no_menu:    db "No menu .nex: press ENTE", 'R' | $80
mnx_v12:        db "V1.2"
file_stub1_at:  dd FILE_STUB1_AT
file_stub2_at:  dd FILE_STUB2_AT
file_stub3_at:  dd FILE_STUB3_AT
        db      "NXQ1"
mnx_end_code:
mnx_size        equ mnx_end_code - mnx_start
; Not read from the file.
mnx_pc          equ mnx_end_code
mnx_sp          equ mnx_end_code + 2
mnx_entry       equ mnx_end_code + 4
mnx_m0          equ mnx_end_code + 5
mnx_m0pos       equ mnx_end_code + 6        ; 4
mnx_desc_len    equ mnx_end_code + 10
mnx_ptrs_off    equ mnx_end_code + 12
mnx_desc_end    equ mnx_end_code + 14
mnx_shadow      equ mnx_end_code + 16
mnx_lo          equ mnx_end_code + 17
mnx_sh          equ mnx_end_code + 19       ; 16
mnx_dstart      equ mnx_end_code + 35       ; 4
mnx_line        equ mnx_end_code + 39
mnx_one         equ mnx_end_code + 40
mnx_n           equ mnx_end_code + 41
mnx_kind        equ mnx_end_code + 43
mnx_paged       equ mnx_end_code + 44
mnx_head        equ mnx_end_code + 45       ; 3
mnx_count       equ mnx_end_code + 48
mnx_end         equ mnx_end_code + 49       ; 4
mnx_ptrs        equ mnx_end_code + 53       ; 30
mnx_tg          equ mnx_end_code + 83       ; 2 + 2 * TOGGLES_MAX, as mp_tg
mnx_stub_len    equ mnx_tg + 2 + 2 * TOGGLES_MAX ; 2
mnx_stub_at     equ mnx_stub_len + 2        ; 2
mnx_vars_end    equ mnx_stub_at + 2
; It may run on over the paths, which nothing needs once the banks are written; not the trainers'.
        assert  mnx_vars_end <= trainer_table, "the menu .nex's writer runs into the trainers' table"
        display "menu .nex part: ", /d, mnx_size, ", with its variables: ", /d, mnx_vars_end - z80_part_at, " of ", /d, trainer_table - z80_part_at
        ent

FILE_MENU_AT    equ FIRST_PART + ov_size + tape1_size + tape2_size + tape3_size
FILE_MNX_AT     equ FILE_MENU_AT + mp_size

; The three stubs of a .nex that carries its menu, each with a part's tag: the one a .nex for a
; patch without OPR1 has always carried, the one that keeps to OPR1's rules, and that one with a
; name for the language line's no set chosen (INF1's game_language_name).
stub1_file:     incbin "nxcstub.bin"
STUB1_LEN       equ $ - stub1_file
        db      "NXQ1"
stub2_file:     incbin "nxcstub2.bin"
STUB2_LEN       equ $ - stub2_file
        db      "NXQ1"
stub3_file:     incbin "nxcstub3.bin"
STUB3_LEN       equ $ - stub3_file
        db      "NXQ1"
FILE_STUB1_AT   equ FILE_MNX_AT + mnx_size
FILE_STUB2_AT   equ FILE_STUB1_AT + STUB1_LEN + 4
FILE_STUB3_AT   equ FILE_STUB2_AT + STUB2_LEN + 4

; The plain .nex's stub (firmware/plain_stub.asm), for the clash fix off of a tape target whose
; table makes a bank above 7.
pstub_file:     incbin "plain_stub.bin"
PSTUB_LEN       equ $ - pstub_file
        db      "NXQ1"
FILE_PSTUB_AT   equ FILE_STUB3_AT + STUB3_LEN + 4
PSTUB_HEAD      equ $0200                   ; where the start header goes in its bank
PLAIN_SP        equ $DFFE
PLAIN_TAIL_LEN  equ 88                      ; the stub's tail, and its gap below the start's SP (nxc.py's)
PLAIN_TAIL_GAP  equ 16
PLAIN_PC        equ $C000
        assert  PSTUB_LEN <= PSTUB_HEAD, "the plain .nex's stub runs into its header"

; ============================================= the known-dumps part (REJ1), read only to refuse
; Read by rej_go over whatever part is in, from before the menu to a tape's last part, so it calls
; only what is always there. REJ1 is read, every rule of it checked (damage is refused as any is),
; and each file in the patch's folder whose length an entry has is opened by its 8.3 name and its
; CRC-32 worked out once: one whose CRC is an entry's, of that length, is a dump known not to work,
; and its message is shown above the refusal. A file is read only if its length is an entry's; a
; 128-bit filter of the lengths spares walking the entries for most files.
REJ_N_MAX       equ 32
REJ_FIXED       equ 26                      ; kind, length, CRC-32, MD5, the message's length
REJ_TEXT_MAX    equ 64
        disp    z80_part_at
rej_start:
        xor     a
        ld      (rej_dh),a
        call    rej_load
        jp      z,rej_plain                 ; no REJ1
        ld      hl,gh                       ; one game file open at a time
        call    close_at
        ld      hl,(game_a_file)            ; the folder, as scan_game opens it, in smallbuf
        ld      de,game_a
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      hl,game_a
        ld      de,smallbuf
        ld      a,b
        or      c
        jr      z,.dot
        ldir
        dec     de
        ld      a,(de)
        cp      '/'
        jr      z,.slash
        cp      92
        jr      nz,.keep
.slash: push    de                          ; "/" and "C:/" stay; "x/" becomes "x"
        ld      hl,smallbuf
        ex      de,hl
        or      a
        sbc     hl,de
        pop     de
        jr      z,.keep
        dec     de
        ld      a,(de)
        inc     de
        cp      ':'
        jr      z,.keep
        xor     a
        ld      (de),a
        jr      .open
.keep:  inc     de
        jr      .end
.dot:   ld      a,'.'
        ld      (de),a
        inc     de
.end:   xor     a
        ld      (de),a
.open:  ld      a,'*'
        ld      hl,smallbuf
        ld      b,0                         ; 8.3 names only
        rst     $08
        db      F_OPENDIR
        push    af
        call    after_os
        pop     af
        jr      c,rej_plain
        ld      (rej_dh),a
.entry: ld      a,(rej_dh)
        ld      hl,smallbuf
        rst     $08
        db      F_READDIR
        push    af
        call    after_os
        pop     af
        jr      c,.done
        or      a
        jr      z,.done
        ld      a,(smallbuf)
        and     $18                         ; a folder, or the volume's label
        jr      nz,.entry
        ld      hl,smallbuf + 1             ; the 8.3 name, kept
        ld      de,rej_name
        ld      b,REJ_NAME
.cp:    ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      z,.named
        djnz    .cp
        jr      .entry                      ; not an 8.3 name
.named: ld      de,4                        ; past its time and date
        add     hl,de
        ld      de,rej_size_v
        call    copy4
        ld      hl,rej_size_v
        call    rej_bit
        and     (hl)
        jr      z,.entry                    ; no entry has its length
        call    rej_file                    ; a known dump does not come back
        ld      hl,gh
        call    close_at
        jr      .entry
.done:  ld      hl,rej_dh
        call    close_at
rej_plain:
        ld      a,(seen_wrong)
        or      a
        ld      hl,msg_no_game
        jp      z,fail_hl
        ld      hl,msg_wrong_game
        jp      fail_hl

; NZ when the patch has a REJ1, every rule of it kept: rej_at its data, rej_n its entries' count,
; rej_lens their lengths. A second is damage.
rej_load:
        ld      hl,rej_n                    ; and the lengths' filter
        ld      b,rej_vars_end - rej_n
.z:     ld      (hl),0
        inc     hl
        djnz    .z
        call    walk_begin
.w:     call    walk_next
        jp      z,.ended
        ld      de,rej_tag
        call    tag_is
        jr      nz,.w
        ld      a,(rej_n)
        or      a
        jp      nz,bad_patch
        ld      hl,(blk_len+2)
        ld      a,h
        or      l
        jp      nz,bad_patch
        ld      hl,(blk_len)
        ld      (rej_left),hl
        ld      hl,blk_pos
        ld      de,rej_at
        call    copy4
        ld      hl,smallbuf
        ld      bc,1
        call    rej_take
        ld      a,(smallbuf)                ; 1 to 32 entries
        dec     a
        cp      REJ_N_MAX
        jp      nc,bad_patch
        inc     a
        ld      (rej_n),a
        ld      b,a
.e:     push    bc
        ld      hl,smallbuf
        ld      bc,REJ_FIXED
        call    rej_take
        ld      a,(smallbuf)                ; a kind 1 to 4
        dec     a
        cp      4
        jp      nc,bad_patch
        ld      a,(smallbuf+25)             ; 1 to 64 characters
        dec     a
        cp      REJ_TEXT_MAX
        jp      nc,bad_patch
        inc     a
        ld      c,a
        ld      b,0
        push    bc
        ld      hl,smallbuf+32
        call    rej_take
        pop     bc
        ld      hl,smallbuf+32
.c:     ld      a,(hl)                      ; printable ASCII
        sub     $20
        cp      $5f
        jp      nc,bad_patch
        inc     hl
        dec     c
        jr      nz,.c
        ld      hl,smallbuf+1               ; its length, for the folder's filter
        call    rej_bit
        or      (hl)
        ld      (hl),a
        pop     bc
        djnz    .e
        ld      hl,(rej_left)               ; nothing after the last
        ld      a,h
        or      l
        jp      nz,bad_patch
        jp      .w
.ended: ld      a,(rej_n)
        or      a
        ret

; BC bytes of REJ1 to HL; past its end is damage.
rej_take:
        push    hl
        ld      hl,(rej_left)
        or      a
        sbc     hl,bc
        jp      c,bad_patch
        ld      (rej_left),hl
        pop     hl
        jp      read_patch

; The lengths' filter's bit for the length at HL: HL its byte, A its mask.
rej_bit:
        ld      a,(hl)
        inc     hl
        xor     (hl)
        and     127
        ld      c,a
        rrca
        rrca
        rrca
        and     15
        ld      e,a
        ld      d,0
        ld      hl,rej_bits
        add     hl,de
        ld      a,c
        and     7
        inc     a
        ld      b,a
        ld      a,$80
.s:     rlca
        djnz    .s
        ret

; The file rej_name in the folder, its length rej_size_v: if an entry has that length and its
; CRC-32, its message is shown and the game refused; otherwise back. The file is opened, as gh,
; and its CRC worked out at the first entry of its length, and the entries walked again.
rej_file:
        xor     a
        ld      (rej_crc_done),a
.again: ld      hl,rej_at
        call    seek_patch
        ld      hl,smallbuf
        ld      bc,1
        call    read_patch
        ld      a,(rej_n)
        ld      b,a
.e:     push    bc
        ld      hl,smallbuf
        ld      bc,REJ_FIXED
        call    read_patch
        ld      a,(smallbuf+25)
        ld      c,a
        ld      b,0
        ld      hl,smallbuf+32
        call    read_patch
        ld      hl,smallbuf+1
        ld      de,rej_size_v
        call    same_tag
        jr      nz,.next
        ld      a,(rej_crc_done)
        or      a
        jr      nz,.have
        pop     bc
        call    rej_crc
        ret     c                           ; it cannot be opened
        jr      .again
.have:  ld      hl,smallbuf+5
        ld      de,rej_crc_v
        call    same_tag
        jr      z,rej_show
.next:  pop     bc
        djnz    .e
        ret

; The entry in smallbuf names this file: its message above the refusal, two rows of 32 as they
; are. The files are closed and the display put back first, as fail_hl does.
rej_show:
        ld      hl,rej_dh
        call    close_at
        ld      hl,msg_rej_known
        ld      (msg_ptr),hl
        xor     a                           ; not "needs" a name: it is the file
        ld      (need_name),a
        di
        call    unmap
        ld      sp,(entry_sp)
        ld      hl,smallbuf+25              ; its length and message, out of the buffer, to the
        ld      de,game_a                   ; folder's name, which no one needs now
        ld      bc,REJ_FIXED - 25 + 6 + REJ_TEXT_MAX
        ldir
        call    finish
        ld      hl,game_a+7
        ld      a,(game_a)
        ld      b,a
.p:     ld      a,(hl)
        push    hl
        push    bc
        rst     $10
        pop     bc
        pop     hl
        inc     hl
        djnz    .p
        ld      a,(game_a)
        and     31                          ; a row left part-filled
        jr      z,.x
        ld      a,13
        rst     $10
.x:     jp      fail_hl.plain

; rej_name in the folder opened as gh (carry when it cannot be), and the CRC-32 of the whole of
; it into rej_crc_v. Its path is put together in smallbuf: the folder is at most PATH_SIZE.
rej_crc:
        ld      hl,(game_a_file)
        ld      de,game_a
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      hl,game_a
        ld      de,smallbuf
        ld      a,b
        or      c
        jr      z,.name
        ldir
.name:  ld      hl,rej_name
        ld      bc,REJ_NAME
        ldir
        ld      hl,smallbuf
        call    try_open
        ret     c
        ld      hl,$ffff                    ; DE:HL, DE the high half
        ld      d,h
        ld      e,l
.r:     push    de
        push    hl
        ld      a,(gh)
        ld      hl,smallbuf+128
        ld      bc,128
        rst     $08
        db      F_READ
        ld      hl,msg_game_bad
        jp      c,fail_hl
        push    bc
        call    after_os
        pop     bc
        pop     hl
        pop     de
        ld      a,b
        or      c
        jr      z,.end
        ld      ix,smallbuf+128
.b:     ld      a,(ix+0)
        inc     ix
        push    bc
        xor     l
        ld      l,a
        ld      b,8
.bit:   srl     d
        rr      e
        rr      h
        rr      l
        jr      nc,.z
        ld      a,d
        xor     $ed
        ld      d,a
        ld      a,e
        xor     $b8
        ld      e,a
        ld      a,h
        xor     $83
        ld      h,a
        ld      a,l
        xor     $20
        ld      l,a
.z:     djnz    .bit
        pop     bc
        dec     bc
        ld      a,b
        or      c
        jr      nz,.b
        jr      .r
.end:   ld      a,l
        cpl
        ld      (rej_crc_v),a
        ld      a,h
        cpl
        ld      (rej_crc_v+1),a
        ld      a,e
        cpl
        ld      (rej_crc_v+2),a
        ld      a,d
        cpl
        ld      (rej_crc_v+3),a
        ld      a,1
        ld      (rej_crc_done),a
        ret

rej_tag:        db "REJ1"
msg_wrong_game: db "Wrong game file for this patc", 'h' | $80
msg_rej_known:  db "This dump is known not to wor", 'k' | $80
        db      "NXQ1"
rej_end:
rej_size        equ rej_end - rej_start
        assert  rej_end <= patch_path, "the known-dumps part runs into the fixed memory"
        display "known-dumps part: ", /d, rej_size, " of ", /d, patch_path - z80_part_at
        ent
; Its variables, in the trainers' table, which nothing needs once the game is refused (the part's
; own room is code, never written).
REJ_NAME        equ 13                      ; an 8.3 name and its zero
rej_at          equ trainer_table           ; 4
rej_left        equ rej_at + 4              ; 2
rej_n           equ rej_left + 2            ; from here cleared by rej_load
rej_dh          equ rej_n + 1
rej_crc_done    equ rej_dh + 1
rej_crc_v       equ rej_crc_done + 1        ; 4
rej_size_v      equ rej_crc_v + 4           ; 4
rej_name        equ rej_size_v + 4          ; REJ_NAME
rej_bits        equ rej_name + REJ_NAME     ; 16: 128 bits, one per (length's byte 0 xor byte 1) & 127
rej_vars_end    equ rej_bits + 16
        assert  rej_vars_end <= trainer_table + TRAINERS_SHOWN * TRAINER_SIZE, "the known-dumps part's variables overrun the trainers' table"
FILE_REJ_AT     equ FILE_PSTUB_AT + PSTUB_LEN + 4

; ============================================= the build cache, read in at ENTER and after a build
; The last bare .nex built for each patch is kept, so that the next start with the same choices loads
; it at once (c_look, at ENTER, once every check of the build has passed: the keyed check, the
; header, the sites, the sets' CRCs, the POKEs). It lives on the system drive, as /tmp does, in
; /nxc/_cache: NNNNNNNN.NEX, the .nex as built without the trainers' POKEs, and NNNNNNNN.KEY, what it
; was built from, NNNNNNNN being the CRC-32 of the patch's file name in capitals. The key is this
; loader's date, the patch's length, nonce and check field, the game's length and target, and every
; choice but the trainers: a new patch, game, choice or loader builds again. The trainers are applied
; to the file at each start, and the .KEY lists the bytes they replaced, so that the next start puts
; them back for its CRC, which must be OUT1's (and the sets'), and the length OUT1's, as a build's;
; anything else, or a .KEY that is not whole, and the entry is dropped and the game built again.
; The .nex last started is not in the folder but at /tmp/NEXCLASH.NEX, where .nexload reads it: a
; start of another patch moves it back (F_RENAME), and a start of the same one finds it there, so a
; cached start copies nothing. INDEX.DAT lists the entries, the last started first, each with its
; length and whether it is at /tmp; past CACHE_CAP of .nex files, or CACHE_ENTRIES, the last started
; longest ago are deleted. Only with /nxc on the card: the folder is made in it, never /nxc itself.
CACHE_ENTRIES   equ 64
CACHE_CAP       equ $2000000                ; 32MB of .nex files at most
KEY_SIZE        equ 8 + 4 + 32 + 4 + 1 + SLOTS
C_ENT           equ 9                       ; an index entry: name 4, length 4, flags 1 (bit 0: at /tmp, bit 1: gone)
C_IDX_MOST      equ 5 + C_ENT * CACHE_ENTRIES + 4
C_UNDO          equ 4 + KEY_SIZE + 8        ; a .KEY: "NXK2", the key, the .nex's length and CRC, then the POKEs' count,
C_KF_MOST       equ C_UNDO + 1 + 4 * POKES_HELD + 4 ; each (chunk, offset 2, byte as built), its CRC
; In the I/O page's file buffer, which nothing else uses while this part runs.
C_IDX           equ IOBUF                   ; INDEX.DAT as read
C_KF            equ IOBUF + $300            ; a .KEY as read
C_KEY           equ IOBUF + $600            ; the key now
C_PX            equ IOBUF + $640            ; each chosen POKE: its 16K chunk of the file, its offset there (2),
                                            ; the byte there, the byte as built
C_UC            equ IOBUF + $8C0            ; each POKE the .KEY lists: the byte there
C_PATH          equ IOBUF + $940
C_NEW           equ IOBUF + $960            ; the entry being started, as written
c_n             equ IOBUF + $970            ; 2: its entry, in C_IDX or C_NEW; 0: none
c_l             equ c_n + 2                 ; 2: the entry at /tmp; 0: none
c_fh            equ c_n + 4
c_dirty         equ c_n + 5                 ; INDEX.DAT is to be written again
c_count         equ c_n + 6
c_pos           equ c_n + 7                 ; the 16K chunk being read
c_total         equ c_n + 8                 ; 4
c_len           equ c_n + 12                ; 4
c_tmp           equ c_n + 16                ; 4
c_fl            equ c_n + 20                ; 4: the .nex's length, as the .KEY gives it
c_fc            equ c_n + 24                ; 4: and its CRC, without the trainers' POKEs
c_bless         equ c_n + 28                ; the menu's check gave a packed one's .KEY its CRC
c_nbc           equ c_n + 29                ; the picture pack's 256 bytes: their 8K chunk (c_nbat),
c_nbo           equ c_n + 30                ; 2: and offset there
C_HSAVE         equ IOBUF + $A00            ; 512: HDR, while the entry's own header is there
        assert  C_IDX + C_IDX_MOST <= C_KF && C_KF + C_KF_MOST <= C_KEY && C_KEY + KEY_SIZE <= C_PX
        assert  C_PX + 5 * POKES_HELD <= C_UC && C_UC + POKES_HELD <= C_PATH && c_nbo + 2 <= C_HSAVE && C_HSAVE + 512 <= IOBUF + IOBUF_SIZE
C_AT            equ WORK + mp_rom_name - MP_AT ; in the menu's page, mapped at 0x6000 (big_call), over its menu
C_END           equ WORK + md_line - MP_AT  ; code, which is done with once ENTER is pressed
C_BUF           equ WORK + $2000            ; the .nex read 8K at a time into WORK's second page
C_CHUNK         equ $2000
C_NB            equ mp_nb - MP_AT + WORK    ; the menu's check of a picture pack (nb_*), as this part sees it
C_NB_TG         equ mp_nb_tg - MP_AT + WORK
C_NB_BANK       equ mp_nb_bank - MP_AT + WORK
C_NB_OFF        equ mp_nb_off - MP_AT + WORK
C_NB_PATH       equ NB_PATH - MP_AT + WORK

        disp    C_AT
cache_start:
        jp      c_look
        jp      c_done

; After the build, its file closed: the running CRC and out_len against the CRC and length OUT1 and
; the sets give, then kept for the cache, and done. A 1, for %X.
c_done: ld      hl,crc
        ld      de,want
        ld      b,4
.crc:   ld      a,(de)
        cpl
        cp      (hl)
        jr      nz,.wrong
        inc     hl
        inc     de
        djnz    .crc
        ld      hl,out_len
        ld      b,4
.len:   ld      a,(de)
        cp      (hl)
        jr      nz,.wrong
        inc     hl
        inc     de
        djnz    .len
        call    c_keep
        call    c_pack                      ; the picture pack's path, if it is wanted
        ld      a,1
        ld      (oh_done),a
        ret
.wrong: ld      hl,msg_bad_result
        jp      fail_hl

; At ENTER. A hit: the .nex at /tmp, its trainers in, %X 1. Otherwise on into the build (cache_on:
; apply_pokes keeps the bytes the trainers replace, for the .KEY).
c_look: call    c_setup
        ld      a,(menu_route)              ; the .nex that carries its menu is not kept: any at /tmp goes back
        or      a
        jr      z,.bare
        ld      hl,0
        ld      (c_n),hl
        jr      .park
.bare:
        inc     a
        ld      (cache_on),a
        ld      hl,(c_n)
        ld      a,h
        or      l
        jr      z,.park
        ld      hl,HDR                      ; the build's header kept, should the entry not stand
        ld      de,C_HSAVE
        ld      bc,512
        ldir
        call    c_read_key
        jr      c,.drop
        call    c_open_nex
        jr      c,.drop_close
        call    c_head
        jr      c,.drop_close
        call    c_cidle                   ; read through during the menu (ci_*): only the trainers'
        jr      nz,.check                   ; bytes now
        call    c_cnotes
        jr      c,.drop_close
        jr      .poke
.check: call    c_verify                    ; not: checked now, or a packed build's CRC, not known
        jr      c,.drop_close               ; yet, worked out now
        jr      c,.drop_close
.poke:  call    c_poke
        jr      c,.drop_close
        call    c_close
        ld      hl,(c_n)
        call    c_flags
        jr      nz,.there
        call    c_park
        call    c_unpark
        jr      c,.drop
.there: call    c_same_undo                 ; the trainers' bytes as before: the .KEY stands, unless the
        jr      nz,.put                     ; menu's check gave it its CRC
        ld      a,(c_bless)
        or      a
.put:   call    nz,c_put_key
        call    c_pack                      ; the picture pack's path, as now, if it is wanted
        call    c_write_idx
        ld      a,1
        jp      done
.drop_close:
        call    c_close
.drop:  ld      hl,C_HSAVE
        ld      de,HDR
        ld      bc,512
        ldir
        ld      hl,(c_n)
        call    c_drop
.park:  call    c_park
        call    c_write_idx
; The packed .nex's part into its page (work_begin's one more), when the build is the bare .nex and
; the page was had, with M0, the bank after the most the game needs, if this Next has it.
        ld      a,(menu_route)
        or      a
        ret     nz
        ld      a,(page_goal)
        add     a,2
        ld      hl,page_count
        cp      (hl)
        ret     nz
        ld      a,(ram_bank)                ; OPT1's, or a chosen SET3's need
        ld      c,a
        ld      a,(B_SEEN)
        or      a
        jr      z,.top
        ld      a,(B_KIND)
        ld      e,a
        ld      d,0
        ld      hl,set_choices
        add     hl,de
        ld      a,(hl)
        or      a
        jr      z,.top
        ld      a,(B_TOP)
        cp      c
        jr      c,.top
        ld      c,a
.top:   inc     c                           ; M0, as the packed part takes it (pk_plan)
        ld      hl,page_count
        ld      a,(hl)
        dec     a
        ld      e,a
        ld      d,0
        ld      hl,all_pages
        add     hl,de
        ld      a,(hl)
        push    bc
        push    af
        ld      e,a                         ; at 0x8000 while it is read in
        ld      a,NR_MMU4
        call    nr_write
        rst     $08
        db      M_GETHANDLE
        ld      hl,c_pak_at
        call    seek_file
        ld      hl,PK_AT+$2000
        ld      bc,pak_size
        call    load_part
        pop     af
        pop     bc
        ld      (pak_page),a
        ld      a,c
        ld      (pk_m0+$2000),a
        ld      a,(B_RAM)
        ld      (pk_ram+$2000),a
        call    big_on                      ; the chosen SET3's slot, or 255
        ld      a,$ff
        jr      z,.nb
        ld      a,(B_KIND)
.nb:    ld      (pk_bigk+$2000),a
        ld      a,(C_NB_BANK)               ; pack_path's bank, written whole (255: none)
        ld      (pk_nbank+$2000),a
        ld      hl,B_MAP                    ; and the banks it adds (none when it is not chosen)
        ld      de,pk_bmap+$2000
        ld      bc,14
        ldir
        xor     a                           ; the next walk, the bank index's, noted (pk_walk)
        ld      (pk_nok+$2000),a
        ld      (pk_nn+$2000),a
        ld      (pk_nfull+$2000),a
        dec     a
        ld      (walk_tag),a
        ld      a,(page_list+1)
        ld      e,a
        ld      a,NR_MMU4
        jp      nr_write

; After a build for the cache, checked: its .KEY and the index. The POKEs are in, as built; their
; table holds the bytes they replaced (apply_pokes).
c_keep: ld      a,(cache_on)
        or      a
        ret     z
        call    c_setup
        ld      hl,nex_out_name             ; its length, and its CRC: OUT1's (and the sets'), or a packed
        ld      de,statbuf                  ; packed one 0
        ld      a,'$'
        rst     $08
        db      F_STAT
        call    c_di
        ret     c
        ld      hl,statbuf+7
        ld      de,c_fl
        call    copy4
        ld      hl,want
        ld      a,(fcrc_on)                 ; a packed one's: 0, not known until a later start's menu
        or      a                           ; works it out (ci_*)
        jr      z,.crc
        ld      hl,zero32
.crc:   call    copy4
        call    c_offsets
        ld      a,(poke_count)
        or      a
        jr      z,.none
        ld      b,a
        ld      hl,POKES+3
        ld      de,C_PX+4
.b:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        inc     de
        inc     de
        inc     de
        inc     de
        inc     de
        djnz    .b
        ld      a,(poke_count)              ; at the place of one before it, its byte as built is that one's
        ld      b,a                         ; (apply_pokes kept what the one before had written)
        ld      hl,C_PX
.n:     ld      de,C_PX
.m:     ld      a,e
        cp      l
        jr      z,.nx                       ; (the table is within a page)
        call    c_same3
        jr      nz,.mn
        push    hl
        push    de
        ld      a,4
        call    c_add_a
        ex      de,hl
        ld      a,4
        call    c_add_a
        ld      a,(hl)
        ld      (de),a
        pop     de
        pop     hl
        jr      .nx
.mn:    ex      de,hl
        ld      a,5
        call    c_add_a
        ex      de,hl
        jr      .m
.nx:    ld      a,5
        call    c_add_a
        djnz    .n
.none:  ld      hl,(c_n)                    ; one of this name from before goes
        ld      a,h
        or      l
        call    nz,c_drop
        ld      hl,(c_l)                    ; and any that says it is at /tmp, which this has written over
        ld      a,h
        or      l
        call    nz,c_drop
        ld      hl,c_fl
        ld      de,C_NEW+4
        call    copy4
        ld      a,1
        ld      (de),a
        ld      (c_dirty),a
        ld      hl,C_NEW
        ld      (c_n),hl
        call    c_put_key
        jp      c_write_idx

; The entry's name, the key, INDEX.DAT read (or an empty one, and the folder made), the entry of this
; name in it (c_n) and the one at /tmp (c_l).
c_setup:
        ld      hl,0
        ld      (c_n),hl
        ld      (c_l),hl
        xor     a
        ld      (c_dirty),a
        ld      (c_fh),a
        ld      (c_bless),a
        call    name_start                  ; the name: the patch's file name in capitals, its CRC
        ld      de,smallbuf
        push    de
.nc:    ld      a,(hl)
        cp      'a'
        jr      c,.nu
        cp      'z' + 1
        jr      nc,.nu
        sub     32
.nu:    ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.nc
        ex      de,hl
        pop     de
        scf
        sbc     hl,de
        ld      b,h
        ld      c,l
        ex      de,hl
        call    c_crc
        ld      hl,crc
        ld      de,C_NEW
        call    copy4
        ld      hl,c_date                   ; the key
        ld      de,C_KEY
        ld      bc,8
        ldir
        ld      hl,psize
        call    copy4
        push    de
        ld      hl,c_six                    ; the nonce and the check field
        call    seek_patch
        pop     hl
        push    hl
        ld      bc,32
        call    read_patch
        pop     hl
        ld      bc,32
        add     hl,bc
        ex      de,hl
        ld      hl,gsize
        call    copy4
        ld      a,(tgt_buf)
        ld      (de),a
        inc     de
        ld      hl,set_choices
        ld      bc,SLOTS
        ldir
        call    c_idx_path
        ld      de,C_IDX
        ld      bc,C_IDX_MOST
        call    c_read_file
        jr      c,.new
        push    bc
        ld      hl,C_IDX
        ld      de,c_magic_i
        call    same_tag
        pop     bc
        jr      nz,.new
        ld      a,(C_IDX+4)
        cp      CACHE_ENTRIES + 1
        jr      nc,.new
        ld      l,a                         ; its length is 9 (count + 1)
        ld      h,0
        inc     hl
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        or      a
        sbc     hl,bc
        jr      nz,.new
        dec     bc
        dec     bc
        dec     bc
        dec     bc
        ld      hl,C_IDX
        call    c_check
        jr      nz,.new
        ld      a,(C_IDX+4)
        or      a
        ret     z
        ld      b,a
        ld      hl,C_IDX+5
.find:  push    hl
        ld      de,C_NEW
        call    same_tag
        pop     hl
        jr      nz,.not_n
        ld      (c_n),hl
.not_n: push    hl
        call    c_flags
        pop     hl
        jr      z,.not_l
        ld      (c_l),hl
.not_l: ld      de,C_ENT
        add     hl,de
        djnz    .find
        ret
.new:   ld      hl,c_magic_i
        ld      de,C_IDX
        call    copy4
        xor     a
        ld      (de),a
        call    c_folder                    ; there already, it is refused, as it should be
        dec     de
        xor     a
        ld      (de),a
        ld      hl,C_PATH
        ld      a,'$'
        rst     $08
        db      F_MKDIR
        jp      c_di

; NZ when the entry at HL is at /tmp. Keeps BC.
c_flags:
        ld      de,8
        add     hl,de
        bit     0,(hl)
        ret

; The entry's .KEY into C_KF: carry unless it is whole and of this key; its .nex's length and CRC into
; c_fl and c_fc.
c_read_key:
        ld      hl,(c_n)
        ld      de,c_key_ext
        call    c_path
        ld      de,C_KF
        ld      bc,C_KF_MOST
        call    c_read_file
        ret     c
        push    bc
        ld      hl,C_KF
        ld      de,c_magic_k
        call    same_tag
        pop     bc
        jr      nz,c_bad
        ld      a,(C_KF+C_UNDO)
        cp      POKES_HELD + 1
        jr      nc,c_bad
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,C_UNDO + 1 + 4
        add     hl,de
        or      a
        sbc     hl,bc
        jr      nz,c_bad
        dec     bc
        dec     bc
        dec     bc
        dec     bc
        ld      hl,C_KF
        call    c_check
        jr      nz,c_bad
        ld      hl,C_KF+4
        ld      de,C_KEY
        ld      b,KEY_SIZE
.k:     ld      a,(de)
        cp      (hl)
        jr      nz,c_bad
        inc     hl
        inc     de
        djnz    .k
        ld      de,c_fl                     ; the .nex's length and CRC
        ld      bc,8
        ldir
        or      a
        ret
c_bad:  scf
        ret

; The entry's .nex open for reading and writing, at /tmp or in the folder: carry unless it is there,
; of the .KEY's length.
c_open_nex:
        ld      hl,(c_n)
        push    hl
        call    c_flags
        pop     hl
        ld      de,c_nex_ext
        call    z,c_path
        jr      z,.open
        ld      hl,nex_out_name
.open:  ld      a,'$'
        ld      b,$03
        rst     $08
        db      F_OPEN
        call    c_di
        ret     c
        ld      (c_fh),a
        ld      hl,statbuf
        rst     $08
        db      F_FSTAT
        call    c_di
        ret     c
        ld      hl,statbuf+7
        ld      de,c_fl
        call    same_tag
        ret     z
        scf
        ret

; The .nex's own header into HDR (a packed one's is not the build's: it lists whole each bank a
; trainer changes, as the key holds the patch, so any chosen now), the file at its start again.
c_head: ld      a,(c_fh)
        ld      hl,HDR
        ld      bc,512
        rst     $08
        db      F_READ
        call    c_di
        ret     c
        ld      a,(c_fh)
        ld      bc,0
        ld      d,b
        ld      e,b
        ld      l,b
        rst     $08
        db      F_SEEK
        jp      c_di

; Where each chosen POKE lies in the .nex: after the header, the screen and the banks the header lists
; before its own in .nex order. C_PX: its 8K chunk of the file and its offset there.
c_offsets:
        call    screen_size
        ld      a,(poke_count)
        or      a
        ret     z
        ld      b,a
        ld      hl,POKES
        ld      ix,C_PX
.p:     push    bc
        push    hl
        ld      c,(hl)                      ; its bank and offset
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        call    c_place
        ld      (ix+0),a
        ld      (ix+1),l
        ld      (ix+2),h
        ld      de,5
        add     ix,de
        pop     hl
        ld      de,4
        add     hl,de
        pop     bc
        djnz    .p
        ret

; Byte DE of bank C in the .nex whose header is in HDR, screen_size run: A its 8K chunk of the file, HL
; the offset there. After the header, the screen and the 16K of each bank the header lists before C in
; .nex order. (Until 26.12.16, c_offsets counted every bank before the eighth as listed.)
c_place:
        push    de
        ld      b,0
        ld      d,b                         ; the banks listed before it
.r:     push    de
        call    order_bank
        pop     de
        cp      c
        jr      z,.at
        push    de
        call    header_has
        pop     de
        jr      z,.nr
        inc     d
.nr:    inc     b
        jr      .r
.at:    ld      c,d
        ld      hl,(scr_left)
        ld      de,512
        add     hl,de
        pop     de
        add     hl,de
        ld      a,0                         ; carry: 64K
        rla
        sla     h
        rla
        sla     h
        rla
        sla     h
        rla
        srl     h
        srl     h
        srl     h
        add     a,c
        add     a,c
        ret

; Where the picture pack's 256 bytes are in the .nex whose header is in HDR, screen_size run: c_nbc
; its 8K chunk (255: none, without a pack or with its bank not listed), c_nbo the offset there.
c_nbat: ld      a,$ff
        ld      (c_nbc),a
        ld      a,(C_NB_BANK)
        cp      $ff
        ret     z
        ld      c,a
        call    header_has
        ret     z
        ld      de,(C_NB_OFF)
        call    c_place
        ld      (c_nbc),a
        ld      (c_nbo),hl
        ret

; Those bytes zero where they fall in the chunk read, as built: the path c_pack writes there is not
; in OUT1's CRC. As ci_nbz does for the menu's check.
c_zero: ld      a,(c_nbc)
        cp      $ff
        ret     z
        ld      hl,c_pos
        sub     (hl)
        ld      de,(c_nbo)
        jr      z,.here
        inc     a                           ; the chunk after it: what runs over
        ret     nz
        ld      hl,PACK_AREA - C_CHUNK
        add     hl,de
        ret     nc
        ld      b,h
        ld      c,l
        ld      hl,C_BUF
        jr      .z
.here:  ld      hl,C_CHUNK
        or      a
        sbc     hl,de
        ld      bc,PACK_AREA
        push    hl
        sbc     hl,bc
        pop     hl
        jr      nc,.n
        ld      b,h
        ld      c,l
.n:     ld      hl,C_BUF
        add     hl,de
.z:     ld      a,b
        or      c
        ret     z
        ld      (hl),0
        inc     hl
        dec     bc
        jr      .z

; The picture pack's path into the .nex at /tmp, at pack_path, when the menu's check of the pack
; passed and its toggle is on, or the .nex carries its menu, whose own menu may turn it on. After the
; header, the screen and the banks the .nex's own header lists before it. Not when the header does not
; list its bank. A write that fails: Cannot write to /tmp.
c_pack: ld      a,(C_NB)
        dec     a
        ret     nz
        ld      a,(menu_route)
        or      a
        jr      nz,.go
        ld      a,(C_NB_TG)
        ld      e,a
        ld      d,0
        ld      hl,set_choices+KINDS
        add     hl,de
        ld      a,(hl)
        or      a
        ret     z
.go:    ld      hl,nex_out_name
        ld      a,'$'
        ld      b,$03
        rst     $08
        db      F_OPEN
        call    c_di
        jr      c,.fail
        ld      (c_fh),a
        ld      hl,HDR
        ld      bc,512
        rst     $08
        db      F_READ
        call    c_di
        jr      c,.shut
        call    screen_size
        ld      a,(C_NB_BANK)
        ld      c,a
        call    header_has
        jr      z,.done
        ld      de,(C_NB_OFF)
        call    c_place                     ; A x 8K + HL
        ld      e,l
        rrca
        rrca
        rrca
        ld      b,a
        and     $e0
        or      h
        ld      d,a
        ld      a,b
        and     $1f
        ld      c,a
        ld      b,0
        ld      l,b
        ld      a,(c_fh)
        rst     $08
        db      F_SEEK
        call    c_di
        jr      c,.shut
        ld      a,(c_fh)
        ld      hl,C_NB_PATH
        ld      bc,PACK_AREA
        rst     $08
        db      F_WRITE
        call    c_di
        jr      c,.shut
.done:  ld      a,(c_fh)
        rst     $08
        db      F_CLOSE
        call    c_di
        ret     nc
.fail:  ld      hl,msg_write
        jp      fail_hl
.shut:  ld      a,(c_fh)
        rst     $08
        db      F_CLOSE
        call    c_di
        jr      .fail

; The .nex read whole, 8K at a time into C_BUF, its CRC run with the bytes at the .KEY's POKEs put
; back as built, the bytes at the chosen POKEs noted before and after, and the picture pack's path,
; if any, as zeros (c_zero). Carry: not the .KEY's CRC.
c_verify:
        call    c_offsets
        call    c_nbat
        ld      hl,$ffff
        ld      (crc),hl
        ld      (crc+2),hl
        ld      hl,c_fl
        ld      de,c_len
        call    copy4
        xor     a
        ld      (c_pos),a
.chunk: ld      hl,c_len
        call    is_zero32
        jp      z,.end
        ld      bc,C_CHUNK
        ld      hl,(c_len+2)
        ld      a,h
        or      l
        jr      nz,.full
        ld      hl,(c_len)
        or      a
        sbc     hl,bc
        jr      nc,.full
        ld      bc,(c_len)
.full:  ld      (c_tmp),bc
        ld      a,(c_fh)
        ld      hl,C_BUF
        rst     $08
        db      F_READ
        call    c_di
        ret     c
        ld      hl,(c_tmp)
        or      a
        sbc     hl,bc
        jp      nz,c_bad
        ld      a,3                         ; the chosen: the bytes there
        call    c_note
        ld      a,(C_KF+C_UNDO)             ; the .KEY's: the bytes there noted
        or      a
        jr      z,.clean
        ld      b,a
        ld      hl,C_KF+C_UNDO+1
        ld      ix,C_UC
.u:     call    c_addr
        jr      nz,.un
        ld      a,(de)
        ld      (ix+0),a
.un:    inc     ix
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        djnz    .u
        ld      a,(C_KF+C_UNDO)             ; and put back, the last first
        ld      b,a
.back:  dec     hl
        dec     hl
        dec     hl
        dec     hl
        call    c_addr
        jr      nz,.bn
        push    hl
        inc     hl
        inc     hl
        inc     hl
        ld      a,(hl)
        ld      (de),a
        pop     hl
.bn:    djnz    .back
.clean: ld      a,4                         ; the chosen: the bytes as built
        call    c_note
        call    c_zero
        ld      bc,(c_tmp)
        ld      hl,C_BUF
        call    crc_update
        ld      hl,0
        ld      (c_tmp+2),hl
        ld      hl,c_len
        ld      de,c_tmp
        call    sub32
        ld      hl,c_pos
        inc     (hl)
        jp      .chunk
.end:   ld      hl,c_fc                     ; not known (a packed build's): it is the running one,
        call    is_zero32                   ; inverted, from now on
        ld      hl,crc
        ld      de,c_fc
        ld      b,4
        jr      nz,.c
.w:     ld      a,(hl)
        cpl
        ld      (de),a
        inc     hl
        inc     de
        djnz    .w
        ld      a,1
        ld      (c_bless),a
        or      a
        ret
.c:     ld      a,(de)                      ; the .KEY's CRC is the running one, inverted
        cpl
        cp      (hl)
        jp      nz,c_bad
        inc     hl
        inc     de
        djnz    .c
        ret

; The menu's check of the cached .nex (ci_*) in the menu's page, where the help was read for the
; description: 1 when it read the .nex through, then the .KEY's own CRC and the .nex's CRC.
C_IDLE          equ MP_HELP - MP_AT + WORK

; Z when the menu's check read this .nex through, with this .KEY (its own CRC the same), and its
; CRC is the .KEY's; a .KEY whose CRC is not known (0, a packed build's) takes the menu's, and
; c_bless says the .KEY is to be written again.
c_cidle:
        ld      a,(C_IDLE)
        dec     a
        ret     nz
        ld      a,(C_KF+C_UNDO)
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,C_KF+C_UNDO+1
        add     hl,de
        ld      de,C_IDLE+1
        call    same_tag
        ret     nz
        ld      hl,c_fc
        call    is_zero32
        ld      hl,C_IDLE+5
        ld      de,c_fc
        jp      nz,same_tag
        call    copy4
        ld      a,1
        ld      (c_bless),a
        xor     a
        ret

; Without the .nex read through: what c_verify notes, read a byte at a time. The byte at each of
; the .KEY's POKEs (C_UC); at each chosen POKE (C_PX) the byte there, and the byte as built: the
; .KEY's first for that place, or the byte there. Carry: a read failed.
c_cnotes:
        call    c_offsets
        ld      a,(C_KF+C_UNDO)
        or      a
        jr      z,.ch
        ld      b,a
        ld      hl,C_KF+C_UNDO+1
        ld      ix,C_UC
.u:     call    c_cread
        ret     c
        ld      (ix+0),a
        inc     ix
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        djnz    .u
.ch:    ld      a,(poke_count)
        or      a
        ret     z
        ld      b,a
        ld      hl,C_PX
.p:     call    c_cread
        ret     c
        push    bc
        ld      c,a
        ld      a,(C_KF+C_UNDO)
        or      a
        ld      b,a
        ld      de,C_KF+C_UNDO+1
        ld      a,c
        jr      z,.put
.k:     call    c_same3
        jr      z,.kf
        inc     de
        inc     de
        inc     de
        inc     de
        djnz    .k
        ld      a,c
        jr      .put
.kf:    inc     de
        inc     de
        inc     de
        ld      a,(de)
.put:   push    hl
        inc     hl
        inc     hl
        inc     hl
        ld      (hl),c
        inc     hl
        ld      (hl),a
        pop     hl
        pop     bc
        ld      de,5
        add     hl,de
        djnz    .p
        or      a
        ret

; A = the .nex's byte at the place at HL (8K chunk, offset 2). Carry: it failed. Keeps BC, DE, HL.
c_cread:
        push    hl
        push    de
        push    bc
        ld      a,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      c,a                         ; chunk x 8K + offset
        rrca
        rrca
        rrca
        and     $e0
        or      d
        ld      d,a
        srl     c
        srl     c
        srl     c
        ld      b,0
        ld      a,(c_fh)
        ld      l,b
        rst     $08
        db      F_SEEK
        call    c_di
        jr      c,.out
        ld      a,(c_fh)
        ld      hl,c_tmp
        ld      bc,1
        rst     $08
        db      F_READ
        call    c_di
        jr      c,.out
        ld      a,c
        dec     a
        or      b
        scf
        jr      nz,.out
        ld      a,(c_tmp)
        or      a
.out:   pop     bc
        pop     de
        pop     hl
        ret

; Z when the place at HL (chunk, offset 2) is in the chunk read, DE its address in C_BUF. Keeps BC, HL.
c_addr: ld      a,(c_pos)
        cp      (hl)
        ret     nz
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      a,(hl)
        add     a,high C_BUF
        ld      d,a
        dec     hl
        dec     hl
        xor     a
        ret

; Each chosen POKE in the chunk read: the byte there into its entry's byte A.
c_note: ld      c,a
        ld      a,(poke_count)
        or      a
        ret     z
        ld      b,a
        ld      hl,C_PX
.p:     call    c_addr
        jr      nz,.n
        push    hl
        ld      a,l
        add     a,c
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,(de)
        ld      (hl),a
        pop     hl
.n:     ld      de,5
        add     hl,de
        djnz    .p
        ret

; The trainers into the .nex: each POKE the .KEY lists that is not chosen now back as built, and each
; chosen, the last at its place, its value; only bytes not already so are written. Carry: a write failed.
c_poke: ld      a,(C_KF+C_UNDO)
        or      a
        jr      z,.now
        ld      b,a
        ld      hl,C_KF+C_UNDO+1
        ld      ix,C_UC
.u:     push    bc
        ld      a,(poke_count)              ; one chosen now at that place: it is written below
        ld      b,a
        inc     b
        ld      de,C_PX
        jr      .q
.qn:    call    c_same3
        jr      z,.un
        ld      a,5
        add     a,e
        ld      e,a
        adc     a,d
        sub     e
        ld      d,a
.q:     djnz    .qn
        push    hl
        inc     hl
        inc     hl
        inc     hl
        ld      a,(ix+0)
        cp      (hl)
        ld      a,(hl)
        pop     hl
        call    nz,c_write1
        jr      c,.fail
.un:    inc     ix
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        pop     bc
        djnz    .u
.now:   ld      a,(poke_count)
        or      a
        ret     z
        ld      b,a
        ld      hl,C_PX
        ld      ix,POKES
.p:     push    bc
        push    hl                          ; a later one at the same place: that one is written
        ld      d,h
        ld      e,l
        jr      .l
.ln:    ld      a,5
        add     a,e
        ld      e,a
        adc     a,d
        sub     e
        ld      d,a
        call    c_same3
        jr      z,.skip
.l:     djnz    .ln
        ld      a,(ix+3)                    ; its value, if the byte there is not that
        inc     hl
        inc     hl
        inc     hl
        cp      (hl)
        pop     hl
        push    hl
        call    nz,c_write1
        jr      c,.fail2
.skip:  pop     hl
        ld      de,5
        add     hl,de
        ld      de,4
        add     ix,de
        pop     bc
        djnz    .p
        ret
.fail2: pop     hl
.fail:  pop     bc
        ret

; Z when the 3 bytes at HL and DE are the same. Keeps BC, DE, HL.
c_same3:
        push    hl
        push    de
        ld      a,(de)
        cp      (hl)
        jr      nz,.out
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
        jr      nz,.out
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
.out:   pop     de
        pop     hl
        ret

; HL += A.
c_add_a:
        add     a,l
        ld      l,a
        ret     nc
        inc     h
        ret

; A into the .nex at the place at HL (chunk, offset 2). Carry: it failed. Keeps BC, DE, HL.
c_write1:
        push    hl
        push    de
        push    bc
        ld      (c_tmp),a
        ld      a,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      c,a                         ; chunk x 8K + offset
        rrca
        rrca
        rrca
        and     $e0
        or      d
        ld      d,a
        srl     c
        srl     c
        srl     c
        ld      b,0
        ld      a,(c_fh)
        ld      l,b
        rst     $08
        db      F_SEEK
        call    c_di
        jr      c,.out
        ld      a,(c_fh)
        ld      hl,c_tmp
        ld      bc,1
        rst     $08
        db      F_WRITE
        call    c_di
.out:   pop     bc
        pop     de
        pop     hl
        ret

; Z when the chosen POKEs are the .KEY's, place for place, with the same bytes as built.
c_same_undo:
        ld      a,(poke_count)
        ld      hl,C_KF+C_UNDO
        cp      (hl)
        ret     nz
        or      a
        ret     z
        ld      b,a
        inc     hl
        ld      de,C_PX
.e:     call    c_same3
        ret     nz
        inc     hl
        inc     hl
        inc     hl
        inc     de
        inc     de
        inc     de
        inc     de
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .e
        ret

; The entry's .KEY: the key, the .nex's length and CRC, each chosen POKE's place and byte as built, the
; .KEY's CRC.
c_put_key:
        ld      hl,c_magic_k
        ld      de,C_KF
        call    copy4
        ld      hl,C_KEY
        ld      bc,KEY_SIZE
        ldir
        ld      hl,c_fl
        ld      bc,8
        ldir
        ld      a,(poke_count)
        ld      (de),a
        inc     de
        or      a
        jr      z,.crc
        ld      b,a
        ld      hl,C_PX
.e:     push    bc
        ld      bc,3
        ldir
        inc     hl
        ldi
        pop     bc
        djnz    .e
.crc:   push    de
        ld      hl,(c_n)
        ld      de,c_key_ext
        call    c_path
        pop     de
        ld      hl,C_KF
        jr      c_write_crc

; INDEX.DAT again: the entry started first, then the rest as they were; any gone, past CACHE_ENTRIES,
; or past CACHE_CAP of .nex files with those before, dropped. Not written when nothing changed.
c_write_idx:
        ld      hl,(c_n)
        ld      a,(c_dirty)
        or      a
        jr      nz,.go
        ld      a,h
        or      l
        ret     z
        ld      de,C_IDX+5
        sbc     hl,de                       ; (carry clear from the or)
        ret     z
        add     hl,de
.go:    ld      de,C_BUF+5
        xor     a
        ld      (c_count),a
        ld      (c_total),a
        ld      (c_total+1),a
        ld      (c_total+2),a
        ld      (c_total+3),a
        ld      a,h
        or      l
        call    nz,c_keep_ent
        ld      a,(C_IDX+4)
        or      a
        jr      z,.end
        ld      b,a
        ld      hl,C_IDX+5
.e:     push    bc
        push    hl
        ld      bc,(c_n)
        or      a
        sbc     hl,bc
        pop     hl
        call    nz,c_keep_ent
        ld      bc,C_ENT
        add     hl,bc
        pop     bc
        djnz    .e
.end:   ld      a,(c_count)
        ld      (C_BUF+4),a
        ld      hl,c_magic_i
        push    de
        ld      de,C_BUF
        call    copy4
        call    c_idx_path
        pop     de
        ld      hl,C_BUF
; The CRC after the bytes from HL to DE, then them all written to the file C_PATH.
c_write_crc:
        push    hl
        ex      de,hl
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        pop     hl
        push    hl
        push    bc
        call    c_crc
        pop     bc
        pop     hl
        push    hl
        add     hl,bc
        ex      de,hl
        ld      hl,crc
        push    bc
        call    copy4
        pop     bc
        inc     bc
        inc     bc
        inc     bc
        inc     bc
        pop     de
        ld      hl,C_PATH
        push    de
        push    bc
        ld      a,'$'
        ld      b,FA_CREATE
        rst     $08
        db      F_OPEN
        call    c_di
        pop     bc
        pop     hl
        ret     c
        push    af
        rst     $08
        db      F_WRITE
        call    c_di
        pop     af
        jp      c_close_a

; The entry at HL into the index at DE, unless it is gone, or past the most or the cap: then dropped.
; Keeps BC, HL; DE moves on.
c_keep_ent:
        push    bc
        push    hl
        push    de
        call    c_flags
        bit     1,(hl)
        pop     de
        pop     hl
        push    hl
        jr      nz,.out
        push    de
        push    hl
        ld      hl,c_total
        ld      de,c_tmp
        call    copy4
        pop     de
        push    de
        ld      hl,4
        add     hl,de
        ex      de,hl
        ld      hl,c_tmp
        call    add32
        pop     hl
        pop     de
        ld      a,(c_count)
        or      a
        jr      z,.take                     ; the first is kept, whatever its length
        cp      CACHE_ENTRIES
        jr      nc,.drop
        push    hl
        push    de
        ld      de,(c_tmp)
        ld      bc,(c_tmp+2)
        ld      hl,c_cap
        call    below32
        pop     de
        pop     hl
        jr      c,.drop
.take:  ld      bc,C_ENT
        ldir
        ld      hl,c_count
        inc     (hl)
        ld      hl,c_tmp
        push    de
        ld      de,c_total
        call    copy4
        pop     de
.out:   pop     hl
        pop     bc
        ret
.drop:  call    c_drop
        jr      .out

; The entry at HL dropped: its .KEY deleted, and its .nex if in the folder (at /tmp it is written over).
c_drop: push    hl
        push    de
        push    bc
        push    hl
        ld      de,c_key_ext
        call    c_path
        call    c_unlink
        pop     hl
        push    hl
        call    c_flags
        pop     hl
        push    hl
        ld      de,c_nex_ext
        call    z,c_path
        call    z,c_unlink
        pop     hl
        ld      de,8
        add     hl,de
        ld      (hl),2                      ; gone
        ld      a,1
        ld      (c_dirty),a
        sbc     hl,de                       ; (carry clear)
        ld      de,(c_l)
        sbc     hl,de
        jr      nz,.out
        ld      (c_l),hl
.out:   pop     bc
        pop     de
        pop     hl
        ret

; The entry at /tmp, if another's, back into the folder, unless /tmp/NEXCLASH.NEX is not its length
; any more (written over since): then dropped.
c_park: ld      hl,(c_l)
        ld      a,h
        or      l
        ret     z
        ld      de,(c_n)
        sbc     hl,de                       ; (carry clear from the or)
        ret     z
        add     hl,de
        push    hl
        ld      hl,nex_out_name
        ld      de,statbuf
        ld      a,'$'
        rst     $08
        db      F_STAT
        call    c_di
        pop     hl
        jr      c,c_drop
        push    hl
        ld      de,4
        add     hl,de
        ld      de,statbuf+7
        call    same_tag
        pop     hl
        jr      nz,c_drop
        push    hl
        ld      de,c_nex_ext
        call    c_path
        call    c_unlink                    ; none there, as it should be
        ld      hl,nex_out_name
        ld      de,C_PATH
        ld      a,'$'
        rst     $08
        db      F_RENAME
        call    c_di
        pop     hl
        jp      c,c_drop
        ld      de,8
        add     hl,de
        res     0,(hl)
        ld      hl,0
        ld      (c_l),hl
c_dirty1:
        ld      a,1
        ld      (c_dirty),a
        ret

; The entry started, from the folder to /tmp/NEXCLASH.NEX. Carry: it could not be moved.
c_unpark:
        ld      hl,nex_out_name
        call    c_unlink
        ld      hl,(c_n)
        ld      de,c_nex_ext
        call    c_path
        ld      de,nex_out_name
        ld      a,'$'
        rst     $08
        db      F_RENAME
        call    c_di
        ret     c
        ld      hl,(c_n)
        call    c_flags
        set     0,(hl)
        jr      c_dirty1

; The file at HL into DE, BC at most: BC what was read. Carry when it cannot be read.
c_read_file:
        push    de
        push    bc
        ld      a,'$'
        ld      b,FA_READ
        rst     $08
        db      F_OPEN
        call    c_di
        pop     bc
        pop     hl
        ret     c
        push    af
        rst     $08
        db      F_READ
        call    c_di
        pop     de
        push    af
        ld      a,d
        push    bc
        rst     $08
        db      F_CLOSE
        call    c_di
        pop     bc
        pop     af
        ret

c_close:
        ld      hl,c_fh
        ld      a,(hl)
        or      a
        ret     z
        ld      (hl),0
c_close_a:
        rst     $08
        db      F_CLOSE
        jr      c_di

c_unlink:
        ld      a,'$'
        rst     $08
        db      F_UNLINK
; After a call to NextZXOS: interrupts off again, as after_os, keeping the flags.
c_di:   push    af
        call    after_os
        pop     af
        ret

; The CRC of BC bytes at HL into crc, as it runs (not inverted).
c_crc:  ld      de,$ffff
        ld      (crc),de
        ld      (crc+2),de
        jp      crc_update

; Z when the 4 bytes after the BC bytes at HL are their CRC.
c_check:
        push    hl
        push    bc
        call    c_crc
        pop     bc
        pop     hl
        add     hl,bc
        ld      de,crc
        jp      same_tag

; C_PATH: the folder, the name at HL in hex, the extension at DE. HL comes back at C_PATH; Z kept.
c_path: push    af
        push    de
        push    hl
        call    c_folder
        pop     hl
        ld      b,4
.h:     ld      a,(hl)
        rrca
        rrca
        rrca
        rrca
        call    .x
        ld      a,(hl)
        call    .x
        inc     hl
        djnz    .h
        pop     hl
        ld      bc,5
        ldir
        ld      hl,C_PATH
        pop     af
        ret
.x:     and     15
        add     a,'0'
        cp      '9' + 1
        jr      c,.d
        add     a,7
.d:     ld      (de),a
        inc     de
        ret

c_idx_path:
        call    c_folder
        ld      hl,c_idx_tail
        ld      bc,10
        ldir
        ld      hl,C_PATH
        ret

; C_PATH = the folder, with its "/"; DE after it.
c_folder:
        ld      hl,c_dir
        ld      de,C_PATH
        ld      bc,12
        ldir
        ret

c_date:         db LOADER_DATE
c_pak_at:       dd FILE_PAK_AT
c_six:          dd 6
c_cap:          dd CACHE_CAP
c_magic_i:      db "NXI1"
c_magic_k:      db "NXK2"
c_nex_ext:      db ".NEX",0
c_key_ext:      db ".KEY",0
c_dir:          db "/nxc/_cache/"
c_idx_tail:     db "INDEX.DAT",0
        db      "NXQ1"
cache_end:
cache_size      equ cache_end - cache_start
        assert  cache_end <= C_END, "the cache's part runs into the menu's page's code that is still used"
        display "cache part: ", /d, cache_size, " of ", /d, C_END - C_AT
        ent
FILE_CACHE_AT   equ FILE_REJ_AT + rej_size

; ============================================= the packed .nex, read at ENTER into a page of its own
; With the clash fix on and ENTER, the .nex is written packed when it can be (spec, "A packed .nex"):
; each BNK1 bank that no chosen trainer changes, and that is not the entry bank, is left out of the
; file, its ZX0 stream lying instead, decrypted, whole, in a bank above it (one the file keeps) or in
; M0's second page, M0 being the bank after the most the game needs; M0's stub
; (firmware/pakstub.asm) decodes them before it starts the build as .nexload would. A bank a chosen
; set changes is left out too when the stub can apply the set's chunk itself: the only chunk on it,
; with a PKS1 entry, and two banks the build does not list to decode it into (pk_head, pk_sets); the
; chunk's stream, decrypted, follows the bank's, and goes into the CRC by the term PKS1 gives (a
; SET3's chunk on such a bank since 26.12.05). Since 26.12.04 so is a bank the chosen SET3 adds,
; with its chunk and no stream of its own; such a bank may hold its chunk's stream itself when no region opened has
; room, as the stub decodes a chunk before its bank. The streams are
; placed from the top down, each in the first room above its own bank (pk_layout, as nxc.py's
; pak_layout), so the file is still written in .nex order and nothing waits in memory. The build's
; CRC is still the bare .nex's, checked against OUT1's as always: a bank left out goes into it by its
; term from PAK1 (the CRC register after the bank from 0) through a fixed step for 16K, or, without
; PAK1, by decoding it as before; and with PAK1 each stream written has the CRC-32 PAK1 gives. The
; page is the one more that work_begin takes when it can; with none, or a build that cannot be
; packed, the bare .nex is written as before.
PK_AT           equ WORK                    ; run from its page at 0x6000 (pak_call)
PK_BUF          equ WORK + $2000            ; a region, or M0, made 8K at a time in WORK's second page
PK_TAIL         equ $2000                   ; M0's second page: streams
PK_LIST_END     equ $1D00                   ; M0's first: the stub, its parameters and the list end by here,
PK_ROOM         equ $1E00                   ; then from here to its end is free
PK_PARAMS       equ 10
        disp    PK_AT
pak_start:
        jp      pk_plan
        jp      pk_bank
        jp      pk_put
        jp      pk_end
        jp      pk_m0turn
        jp      pk_walk
        jp      pk_wscr
        jp      pk_count

; For the patching look (lk_arm), as the file is made: the packed .nex's count of banks, or 0 when the
; .nex is not packed. PK_BUF is free then.
pk_count:
        ld      a,(pk_on)
        or      a
        ret     z
        call    pk_header
        ld      a,(PK_BUF+9)
        ret

; Whether this build is packed, and how: the banks left out, the regions, the list.
pk_plan:
        xor     a
        ld      (pk_on),a
        ld      (pk_pak),a
        ld      a,(pk_m0)                   ; set by the cache's part: 0, no M0 on this machine
        or      a
        ret     z
        ld      a,(menu_route)
        or      a
        ret     nz
        ld      hl,HDR+4                    ; as a menu .nex: V1.2, no handle, room for the handoff,
        ld      de,pk_v12                   ; and its start in the entry bank
        call    same_tag
        ret     nz
        ld      hl,(HDR+140)
        ld      a,h
        or      l
        ret     nz
        ld      hl,(HDR+14)
        ld      a,h
        cp      $c0
        ret     c
        and     $1f
        jr      nz,.pc
        ld      a,l
        dec     a
        cp      4
        ret     c
.pc:    ld      hl,(HDR+12)                 ; the shadow: what .nexload writes below a stack in the entry bank
        ld      de,-16
        add     hl,de
        ld      de,$2000                    ; the room for streams in M0's second page
        ld      c,0
        ld      a,h
        sub     $c0
        jr      c,.noshd
        ld      h,a                         ; lo, in M0
        inc     c
        cp      $20
        jr      c,.noshd
        sub     $20                         ; in its second page: the streams below it
        ld      d,a
        ld      e,l
.noshd: ld      (pk_lo),hl
        ld      (pk_tail_end),de
        ld      a,c
        ld      (pk_shd),a
        call    pk_m0pick                   ; M0: none on this Next, the bare .nex
        ret     nc
        ld      hl,pk_s1                    ; the bitmaps, the places and the chunks clear
        ld      bc,pk_shadow - pk_s1
.clr:   ld      (hl),0
        inc     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,.clr
        ld      b,8                         ; the two banks a chunk is decoded to, S1 and S2: from 8
.sc:    ld      a,(pk_ram)                  ; up, on this Next, not listed, not M0
        inc     a
        ld      a,b
        jr      nz,.known
        cp      48
        jr      nc,.scd
        jr      .in
.known: add     a,a
        inc     a
        ld      hl,pk_ram
        cp      (hl)
        jr      nc,.scd
.in:    ld      a,b
        ld      hl,pk_m0
        cp      (hl)
        jr      z,.sn
        ld      hl,HDR+18
        ld      e,b
        ld      d,0
        add     hl,de
        ld      a,(hl)
        or      a
        jr      nz,.sn
        ld      hl,pk_s1
        ld      a,(hl)
        or      a
        jr      z,.s
        inc     hl
.s:     ld      (hl),b
        jr      nz,.scd
.sn:    inc     b
        ld      a,b
        cp      112
        jr      c,.sc
.scd:   ld      hl,pk_s2                    ; its third page: S2's first; or (since 26.12.05) with S1
        ld      a,(hl)                      ; alone, M0's second, unless the shadow is there (and then
        add     a,a                         ; no streams there, .layout); none without S1
        jr      nz,.s3
        ld      a,(pk_s1)
        or      a
        jr      z,.s4
        ld      a,(pk_shd)
        or      a
        jr      z,.m0p
        ld      a,(pk_lo+1)
        cp      $20
        jr      nc,.s4
.m0p:   ld      a,(pk_m0)
        add     a,a
        inc     a
.s3:    ld      (hl),a
.s4:
        ld      a,(HDR+139)                 ; the entry bank, written whole
        call    pk_mark
        ld      a,(pk_nbank)                ; and pack_path's, as the picture pack's path is written
        cp      $ff                         ; into it after (c_pack)
        call    nz,pk_mark
        ld      a,(trainer_count)           ; each bank a trainer the menu offers changes, chosen or not,
        or      a                           ; so that the cache can put any of them in later
        jr      z,.sets
        ld      b,a
        ld      c,0
.t:     push    bc
        ld      a,c
        call    trainer_entry
        ld      a,(ix+2)
        or      a
        jr      z,.tn
        push    af
        push    ix
        pop     hl
        ld      de,3
        add     hl,de
        call    seek_patch
        pop     af
        push    af
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      b,h
        ld      c,l
        ld      hl,PK_BUF
        call    read_patch
        pop     bc
        ld      hl,PK_BUF
.p:     ld      a,(hl)
        push    hl
        push    bc
        call    pk_mark
        pop     bc
        pop     hl
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        djnz    .p
.tn:    pop     bc
        inc     c
        djnz    .t
.sets:  xor     a                           ; each chosen set's chunks' banks, from their heads
.slot:  ld      (cur_kind),a
        call    rec_of_kind
        ld      de,blk_pos
        ld      bc,8
        ldir
.chunk: ld      hl,blk_len
        call    is_zero32
        jr      z,.ns
        ld      hl,blk_pos
        call    seek_patch
        ld      hl,tagbuf
        ld      bc,3
        call    read_patch
        call    pk_head
        ld      hl,(tagbuf+1)
        ld      de,3
        add     hl,de
        ld      (work32),hl
        ld      hl,0
        ld      (work32+2),hl
        ld      hl,blk_pos
        ld      de,work32
        call    add32
        ld      hl,blk_len
        ld      de,work32
        call    sub32
        jp      c,bad_patch
        jr      .chunk
.ns:    ld      a,(cur_kind)
        inc     a
        cp      SLOTS
        jr      c,.slot
        call    walk_begin                  ; PAK1
        ld      hl,pk_tag
        call    pk_wbeg
.w:     call    walk_next
        jr      z,.layout
        ld      de,pk_tag
        call    tag_is
        jr      nz,.w
        ld      hl,(blk_len+2)
        ld      a,h
        or      l
        jr      nz,.layout
        ld      bc,(blk_len)
        ld      hl,1 + 9 * 112
        or      a
        sbc     hl,bc
        jr      c,.layout
        push    bc
        ld      hl,pk_table
        call    read_patch
        ld      de,pk_tag
        ld      c,0
        call    stream_open
        pop     bc
        push    bc
        ld      hl,pk_table
        call    rc4_xor
        pop     bc
        ld      a,(pk_table)                ; 1 + 9 n
        ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        inc     hl
        sbc     hl,bc
        jr      nz,.layout
        ld      a,1
        ld      (pk_pak),a                  ; (made 0 again below if a bank left out has no entry)
.layout:                                    ; pk_layout: from the top down, M0's room first
        xor     a                           ; (the PAK1 walk may have stopped at it)
        ld      (walk_tag),a
        call    pk_sets
        ld      a,(pk_s2)                   ; M0's second page a chunk's (odd), with a chunk the stub's:
        rra                                 ; no streams there
        jr      nc,.tl
        ld      hl,pk_cks+8
        ld      de,13
        ld      b,112
.tk:    bit     7,(hl)
        jr      nz,.t0
        add     hl,de
        djnz    .tk
        jr      .tl
.t0:    ld      h,d                         ; (D 0)
        ld      l,d
        ld      (pk_tail_end),hl
.tl:
        ld      hl,HDR+18+111               ; the highest bank the build lists
        ld      a,111
.tp:    ld      b,(hl)
        inc     b
        dec     b
        jr      nz,.tpd
        dec     hl
        dec     a
        jr      nz,.tp
.tpd:   ld      (pk_top),a
        ld      hl,pk_res                   ; the two lowest it does not list but M0, as a chunk's
        ld      (hl),$ff                    ; pages may be there: not spare
        inc     hl
        ld      (hl),$ff
        dec     hl
        ld      c,2
        ld      a,8
.rs:    call    pk_unl
        jr      nz,.rn
        ld      (hl),a
        inc     hl
        dec     c
        jr      z,.rsd
.rn:    inc     a
        cp      112
        jr      c,.rs
.rsd:   ld      a,1                         ; after M0's room, the spare banks (since 26.12.04)
        ld      (pk_sp),a
        ld      a,112                       ; M0's second page, above every bank, wherever M0 is:
        ld      (pk_r),a                    ; the first region opened
        ld      hl,pk_open
        ld      (hl),a
        inc     hl
        ld      de,(pk_tail_end)
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      a,1
        ld      (pk_nopen),a
        ld      b,112
.lb:    ld      a,b
        dec     a
        ld      (cur_bank),a
        push    bc
        call    pk_cand
        jp      z,.lnext
        call    bank_index_entry
        ld      c,(ix+4)
        ld      b,(ix+5)
        call    pk_plus                     ; and its chunk's after it
        ld      a,b
        or      c
        jp      z,.lnext                    ; no stream: nothing to place
        ld      hl,pk_open                  ; the first region opened with the room (since 26.12.04;
        ld      a,(pk_nopen)                ; before, only the last)
        ld      d,a
.fo:    push    hl
        inc     hl
        ld      a,(hl)
        inc     hl
        ld      h,(hl)
        ld      l,a
        or      a
        sbc     hl,bc
        jr      nc,.put
        pop     hl
        inc     hl
        inc     hl
        inc     hl
        dec     d
        jr      nz,.fo
        call    bank_index_entry
        ld      a,(ix+4)                    ; none: with no stream of its own (since 26.12.04), the bank
        or      (ix+5)                      ; itself, its chunk's stream at most 16K, as the stub decodes
        jr      nz,.nxt                     ; a chunk before its bank
        ld      hl,BANK_SIZE
        sbc     hl,bc
        ld      a,(cur_bank)
        jr      nc,.open
.nxt:   ld      a,(pk_r)                    ; or the next opened, unless that is this bank or one
        ld      (pk_r0),a                   ; below it (none left: 0)
        ld      a,(pk_sp)
        ld      (pk_sp0),a
        call    .below
        ld      a,(pk_sp)
        or      a
        jr      nz,.new
        ld      a,(cur_bank)
        ld      hl,pk_r
        cp      (hl)
        jr      nc,.raw
.new:   ld      a,(pk_r)
.open:  push    af                          ; region A at the list's end, 16K
        ld      a,(pk_nopen)
        ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,de
        ld      de,pk_open
        add     hl,de
        inc     a
        ld      (pk_nopen),a
        pop     af
        ld      (hl),a
        inc     hl
        ld      (hl),low BANK_SIZE
        inc     hl
        ld      (hl),high BANK_SIZE
        dec     hl
        dec     hl
        ld      d,1
        jr      .fo
.put:   ex      de,hl                       ; placed: DE its offset, the room left
        pop     hl
        ld      a,(hl)
        inc     hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        cp      112
        jr      c,.rg
        ld      a,(pk_m0)
.rg:    push    af
        push    de
        call    pk_place
        pop     de
        pop     af
        ld      (hl),a                      ; its region and offset
        inc     hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      hl,pk_m0                    ; a region of its own banks is kept in the file
        cp      (hl)
        call    nz,pk_mark_region
        jr      .lnext
.raw:   ld      a,(pk_sp0)                  ; written whole, and that region not opened
        ld      (pk_sp),a
        ld      a,(pk_r0)
        ld      (pk_r),a
        ld      a,(cur_bank)
        call    pk_mark
.lnext: pop     bc
        dec     b
        jp      nz,.lb
        ld      hl,pk_list                  ; the list, lowest first: those still to be had, and those left out
        ld      (hl),0
        inc     hl
        xor     a
        ld      (pk_nleft),a
        ld      b,112
        ld      c,0
.li:    push    bc
        ld      a,c
        ld      (cur_bank),a
        push    hl
        call    pk_cand
        pop     hl
        jp      z,.lin
        ld      a,(pk_list)
        inc     a
        ld      (pk_list),a
        ld      a,(cur_bank)
        ld      (hl),a
        inc     hl
        push    hl
        call    pk_place
        ld      a,(hl)                      ; its region; none: no stream
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        pop     hl
        or      a
        jr      nz,.st
        ld      (hl),a
        inc     hl
        ld      b,4
.ff:    ld      (hl),$ff
        inc     hl
        djnz    .ff
        jr      .pd
.st:    ld      b,a
        add     a,a
        ld      c,a                         ; its region's first page,
        ld      a,(pk_m0)
        cp      b
        ld      a,c
        jr      nz,.pg
        inc     a                           ; or M0's second
.pg:    ld      (hl),a
        inc     hl
        push    hl
        push    de
        call    bank_index_entry            ; its stream's offset, 0xFFFF for none
        ld      c,(ix+4)
        ld      b,(ix+5)
        pop     de
        pop     hl
        ld      a,b
        or      c
        jr      nz,.has
        ld      (hl),$ff
        inc     hl
        ld      (hl),$ff
        jr      .co
.has:   ld      (hl),e
        inc     hl
        ld      (hl),d
.co:    inc     hl
        ex      de,hl                       ; its chunk's, after it, 0xFFFF for none
        add     hl,bc
        ex      de,hl
        push    hl
        call    pk_has
        pop     hl
        jr      z,.noc
        ld      a,1
        ld      (pk_ckon),a
        jr      .cw
.noc:   ld      de,$ffff
.cw:    ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
.pd:    push    hl
        ld      a,(cur_bank)
        call    pk_is_region
        jr      nz,.term
        ld      hl,pk_nleft
        inc     (hl)
        ld      a,(cur_bank)                ; left out
        ld      hl,pk_left
        call    pk_set
.term:  ld      a,(cur_bank)                ; left out or holding streams, with PAK1 it must have an
        call    pk_entry                    ; entry (a bank the SET3 adds, its own: pk_take)
        jr      z,.kept
        xor     a
        ld      (pk_pak),a
.kept:  pop     hl
.lin:   pop     bc
        inc     c
        dec     b
        jp      nz,.li
        ld      (pk_lend),hl
        ld      a,(pk_nleft)                ; nothing left out: not worth it
        or      a
        ret     z
        call    pk_nspare                   ; nor as many spare banks written as left out
        ld      hl,pk_nleft
        cp      (hl)
        ret     nc
        ld      (pk_nsp),a
        ld      hl,(pk_lend)
        ld      de,PAKSTUB_LEN - pk_list    ; (the list follows the stub in M0)
        add     hl,de                       ; HL: the list's end in M0
        ld      (pk_lend),hl
        ld      hl,(HDR+14)                 ; the jump to the stub, at the start address in M0
        ld      a,h
        and     $3f
        ld      h,a
        or      l
        jr      z,.nojump
        ld      b,3
        call    pk_free
        ret     nc
.nojump:
        ld      a,(pk_shd)                  ; and the shadow, if in M0's first page
        or      a
        jr      z,.ok
        ld      hl,(pk_lo)
        ld      a,h
        cp      $20
        jr      nc,.ok
        ld      b,16
        call    pk_free
        ret     nc
        ld      hl,(HDR+14)                 ; not on the jump: lo + 16 <= jump, or jump + 3 <= lo
        ld      a,h
        and     $3f
        ld      d,a
        ld      e,l
        or      l
        jr      z,.ok
        ld      hl,(pk_lo)
        ld      bc,16
        add     hl,bc
        or      a
        sbc     hl,de
        jr      c,.ok
        jr      z,.ok
        ex      de,hl
        inc     hl
        inc     hl
        inc     hl
        ld      de,(pk_lo)
        or      a
        sbc     hl,de
        jr      c,.ok
        ret     nz
.ok:    ld      a,1
        ld      (pk_on),a
        ld      (fcrc_on),a                 ; for the cache: its CRC is not known until a later start's
        ret                                 ; menu works it out (ci_*)

; The next region below the one at pk_r: the next spare bank down, then from the top the next bank
; down that can be packed and is not its own region already. Keeps BC, cur_bank.
.below: push    bc
        ld      a,(cur_bank)
        push    af
        ld      hl,BANK_SIZE
        ld      (pk_room),hl
        ld      a,(pk_sp)
        or      a
        ld      a,(pk_r)
        jr      z,.bl
.sp:    dec     a
        cp      8
        jr      c,.spd
        call    pk_spare
        jr      nz,.sp
        jr      .none
.spd:   xor     a                           ; no more: the banks from the top
        ld      (pk_sp),a
        ld      a,112
.bl:    or      a
        jr      z,.none
        dec     a
        ld      (cur_bank),a
        push    af
        call    pk_cand
        jr      z,.bz
        ld      a,(cur_bank)
        call    pk_is_region
        sub     1
        sbc     a,a                         ; Z: holding streams, its own
.bz:    pop     bc
        ld      a,b
        jr      z,.bl
.none:  ld      (pk_r),a
        pop     af
        ld      (cur_bank),a
        pop     bc
        ret

; A chosen set's chunk head in tagbuf (bank, length), at blk_pos, of slot cur_kind. The stub may
; apply it when it is the only chunk on its bank, of any chosen set on a bank the base lists (the
; SET3's too since 26.12.05), or of the SET3 on a bank it adds (since 26.12.04), and there are banks
; to decode it into: its stream's place and length, and the slot, are kept for pk_sets. Otherwise its
; bank is written whole (and another set's chunk on a bank the SET3 adds refused by the build,
; bank_sets).
pk_head:
        ld      a,(tagbuf)
        cp      112
        ret     nc                          ; (the build refuses it)
        ld      hl,pk_bmap
        call    pk_bit                      ; NZ: a bank the SET3 adds, the SET3's alone
        jr      z,.keep
        ld      a,(pk_bigk)
        ld      hl,cur_kind
        cp      (hl)
        jr      nz,.whole
.keep:  ld      a,(pk_s2)
        or      a
        jr      z,.whole
        ld      a,(tagbuf)
        call    pk_ck
        push    hl
        ld      de,4
        add     hl,de
        call    is_zero32
        pop     de
        jr      nz,.whole                   ; a second chunk there
        push    de
        ld      hl,blk_pos                  ; its stream: past the head
        call    copy4
        ex      de,hl
        ld      de,(tagbuf+1)
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        ld      (hl),0
        inc     hl
        ld      (hl),0
        inc     hl
        ld      a,(cur_kind)
        ld      (hl),a
        pop     hl
        ld      de,three
        jp      add32
.whole: ld      a,(tagbuf)
        jp      pk_mark

; Each PKS1 block, the first for each chosen set's stream, the SET3's too (since 26.12.04): for each
; entry, a bank and its chunk's term and stream's CRC-32, the chunk pk_head kept for that bank and set
; is the stub's to apply, its CRC kept and its term XORed into the bank's in PAK1, or for a bank the
; SET3 adds, which PAK1 does not have, put in the table as its own. A block of another length than
; 1 + 1 + 9n is taken as none; a bank of 112 or above, or twice in a block, is damage. A chunk kept
; with no entry is written whole.
pk_sets:
        ld      hl,pk_got
        ld      b,SLOTS
.c:     ld      (hl),0
        inc     hl
        djnz    .c
        ld      hl,pk_cks+4                 ; no chunk kept (no set chosen, or no room for a chunk):
        ld      b,112                       ; no walk over the patch for PKS1
        ld      de,13
.any:   ld      a,(hl)                      ; (its stream's length)
        inc     hl
        or      (hl)
        dec     hl
        jr      nz,.walk
        add     hl,de
        djnz    .any
        ret
.walk:  call    walk_begin
        ld      hl,pks_tag
        call    pk_wbeg
.w:     call    walk_next
        jp      z,.end
        ld      de,pks_tag
        call    tag_is
        jr      nz,.w
        ld      hl,(blk_len+2)              ; 2 to 2 + 9 x 112 bytes
        ld      a,h
        or      l
        jr      nz,.w
        ld      bc,(blk_len)
        ld      hl,2 + 9 * 112
        or      a
        sbc     hl,bc
        jr      c,.w
        ld      a,b
        or      a
        jr      nz,.rd
        ld      a,c
        cp      2
        jr      c,.w
.rd:    push    bc
        ld      hl,PK_BUF
        call    read_patch
        pop     bc
        xor     a                           ; its set: chosen, first
.k:     ld      (cur_kind),a
        push    bc
        ld      c,a
        ld      b,0
        ld      hl,set_choices
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      z,.kn
        ld      hl,pk_got
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      nz,.kn
        push    hl
        call    rec_of_kind
        ld      de,8
        add     hl,de
        ld      a,(PK_BUF)
        cp      (hl)
        pop     hl
        jr      z,.found
.kn:    pop     bc
        ld      a,(cur_kind)
        inc     a
        cp      SLOTS
        jr      c,.k
        jr      .w
.found: ld      (hl),1
        pop     bc
        dec     bc
        push    bc
        ld      a,(PK_BUF)
        ld      c,a
        ld      de,pks_tag
        call    stream_open
        pop     bc
        push    bc
        ld      hl,PK_BUF+1
        call    rc4_xor
        pop     bc
        ld      a,(PK_BUF+1)                ; 1 + 9n
        ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        inc     hl
        or      a
        sbc     hl,bc
        jp      nz,.w
        ld      hl,pk_seen
        ld      b,14
.cs:    ld      (hl),0
        inc     hl
        djnz    .cs
        ld      a,(PK_BUF+1)
        or      a
        jp      z,.w
        ld      b,a
        ld      ix,PK_BUF+2
.e:     push    bc
        ld      a,(ix+0)
        cp      112
        jp      nc,bad_patch
        ld      hl,pk_seen
        call    pk_bit
        jp      nz,bad_patch
        ld      a,(ix+0)
        ld      hl,pk_seen
        call    pk_set
        call    pk_take
        ld      bc,9
        add     ix,bc
        pop     bc
        djnz    .e
        jp      .w
.end:   ld      c,0                         ; a chunk kept with no entry: written whole
.u:     ld      a,c
        call    pk_ck
        push    hl
        ld      de,4
        add     hl,de
        call    is_zero32
        pop     hl
        jr      z,.un
        ld      de,8
        add     hl,de
        bit     7,(hl)
        jr      nz,.un
        ld      a,c
        call    pk_mark
.un:    inc     c
        ld      a,c
        cp      112
        jr      c,.u
        ret

; The PKS1 entry at IX, of set cur_kind: the chunk pk_head kept for its bank, if of this set and the
; bank is not written whole, is the stub's: its stream's CRC-32 kept, its term into PAK1's; for a bank
; the SET3 adds, an entry of its own at the table's end, its term over zeros (PAK1 has no entry for it;
; a full table: none, and then nothing is taken by its term, pk_plan).
pk_take:
        ld      a,(ix+0)
        call    pk_ck
        push    hl
        ld      de,4
        add     hl,de
        call    is_zero32
        pop     hl
        ret     z
        ld      de,8
        add     hl,de
        ld      a,(cur_kind)
        cp      (hl)
        ret     nz
        push    hl
        ld      a,(ix+0)
        ld      hl,pk_touch
        call    pk_bit
        pop     hl
        ret     nz
        set     7,(hl)
        inc     hl
        ex      de,hl
        push    ix
        pop     hl
        ld      bc,5
        add     hl,bc
        call    copy4
        ld      a,(pk_pak)
        or      a
        ret     z
        ld      a,(ix+0)
        call    pk_entry
        jr      nz,.own
        push    ix
        pop     de
        inc     de
        ld      b,4
.x:     ld      a,(de)
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .x
        ret
.own:   ld      a,(cur_kind)                ; HL: past the table's last entry
        ld      c,a
        ld      a,(pk_bigk)
        cp      c
        ret     nz
        ld      a,(pk_table)
        cp      112
        ret     nc
        inc     a
        ld      (pk_table),a
        ld      a,(ix+0)
        ld      (hl),a
        inc     hl
        ex      de,hl
        push    ix
        pop     hl
        inc     hl
        ld      bc,4
        ldir
        ret

; HL at bank A's chunk record: its stream's place (4) and length (4), its slot (bit 7: the stub's to
; apply), its stream's CRC-32 (4).
pk_ck:  ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,de
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      de,pk_cks
        add     hl,de
        ret

; NZ when bank (cur_bank) has a chunk the stub applies, HL at its record's slot. Keeps BC, DE.
pk_has: push    de
        ld      a,(cur_bank)
        call    pk_ck
        ld      de,8
        add     hl,de
        pop     de
        bit     7,(hl)
        ret

; BC, a bank's stream's length: its chunk's added, if the stub applies one.
pk_plus:
        call    pk_has
        ret     z
        ld      de,-4
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ex      de,hl
        add     hl,bc
        ld      b,h
        ld      c,l
        ret

; A chunk the stub applies to bank (cur_bank): its set's cursor moved past it, as bank_sets would.
pk_skip:
        call    pk_has
        ret     z
        ld      a,(hl)
        and     $7f
        ld      (cur_kind),a
        ld      de,-8
        add     hl,de
        push    hl
        ld      de,work32                   ; work32: the end of its stream
        call    copy4
        pop     hl
        ld      de,4
        add     hl,de
        ex      de,hl
        ld      hl,work32
        call    add32
        call    rec_of_kind                 ; the cursor's length + place - that end, its place that end
        push    hl
        ld      de,4
        add     hl,de
        pop     de
        push    de
        call    add32
        pop     hl
        push    hl
        ld      de,4
        add     hl,de
        ld      de,work32
        call    sub32
        pop     de
        ld      hl,work32
        jp      copy4

; M0: the bank after the most the game needs (pk_m0, from the cache's part), if this Next has it;
; otherwise the lowest from 8 the build does not list, after the entry bank in .nex order when the
; shadow is used, as its bytes are the entry bank's and M0 is written in its own place. Carry when
; there is one, in pk_m0.
; walk_next while walk_tag is not 0. $FF: the file's next block, a SCR1, PAK1 or PKS1 noted, and at
; the end the notes whole unless there were too many; otherwise the next noted block with that tag.
pk_walk:
        ld      a,(walk_tag)
        inc     a
        jr      nz,.noted
        call    walk_file
        jr      z,.end
        ld      hl,pk_ntags
        ld      b,3
.t:     push    bc
        push    hl
        ld      de,tagbuf
        call    same_tag
        pop     hl
        pop     bc
        jr      z,.note
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        djnz    .t
.nz:    or      1
        ret
.note:  ld      a,(pk_nn)
        cp      PK_NOTES
        jr      c,.room
        ld      (pk_nfull),a
        jr      .nz
.room:  inc     a
        ld      (pk_nn),a
        dec     a
        ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      de,pk_notes
        add     hl,de
        ex      de,hl
        ld      a,(tagbuf+1)
        ld      (de),a
        inc     de
        ld      hl,blk_pos                  ; and blk_len after it
        ld      bc,8
        ldir
        jr      .nz
.end:   ld      (walk_tag),a                ; (0)
        ld      a,(pk_nfull)
        or      a
        ld      a,1
        jr      z,.ok
        xor     a
.ok:    ld      (pk_nok),a
        xor     a
        ret
.noted: ld      hl,(pk_nat)
.e:     ld      a,(pk_nlt)
        or      a
        jr      z,.over
        dec     a
        ld      (pk_nlt),a
        ld      a,(walk_tag)
        cp      (hl)
        inc     hl
        jr      z,.this
        ld      de,8
        add     hl,de
        jr      .e
.this:  ld      de,blk_pos
        ld      bc,8
        ldir
        ld      (pk_nat),hl
        ld      hl,(pk_ntp)                 ; as walk_file leaves it: the tag and length, the place
        ld      de,tagbuf                   ; after it, the file at its data
        ld      bc,4
        ldir
        ld      hl,blk_len
        ld      bc,4
        ldir
        ld      hl,blk_pos
        ld      de,pos
        ld      bc,4
        ldir
        ld      hl,pos
        ld      de,blk_len
        call    add32
        ld      hl,blk_pos
        call    seek_patch
        or      1
        ret
.over:  xor     a
        ld      (walk_tag),a
        ret

; After walk_begin: a walk over the noted SCR1 blocks, if the notes are whole (for check_screen and
; write_screen, through pak_call).
pk_wscr:
        ld      hl,magic_scr1
; The same for the tag at HL.
pk_wbeg:
        ld      a,(pk_nok)
        or      a
        ret     z
        ld      (pk_ntp),hl
        inc     hl
        ld      a,(hl)
        ld      (walk_tag),a
        ld      a,(pk_nn)
        ld      (pk_nlt),a
        ld      hl,pk_notes
        ld      (pk_nat),hl
        ret

pk_ntags:       db "SCR1PAK1PKS1"

; Z when bank A is one the build does not list, and not M0. Keeps A, BC, DE.
pk_unl: push    hl
        push    de
        ld      e,a
        ld      d,0
        ld      hl,HDR+18
        add     hl,de
        ld      d,(hl)
        ld      hl,pk_m0
        cp      (hl)
        jr      z,.no
        inc     d
        dec     d
        jr      .out
.no:    or      a                           ; (A from 8: NZ)
.out:   pop     de
        pop     hl
        ret

; Z when bank A (from 8) is spare: below the highest the build lists, not listed, not M0 nor one of
; the two lowest others (pk_res). Keeps A, BC, DE.
pk_spare:
        push    hl
        ld      hl,pk_top
        cp      (hl)
        jr      nc,.no
        ld      hl,pk_res
        cp      (hl)
        jr      z,.no
        inc     hl
        cp      (hl)
        jr      z,.no
        pop     hl
        jr      pk_unl
.no:    pop     hl
        or      a
        ret

; A = how many spare banks hold streams.
pk_nspare:
        ld      bc,$6808                    ; 104 banks from 8
        ld      d,0
.n:     ld      a,c
        call    pk_spare
        jr      nz,.x
        ld      a,c
        call    pk_is_region
        jr      z,.x
        inc     d
.x:     inc     c
        djnz    .n
        ld      a,d
        ret

pk_m0pick:
        ld      a,(pk_m0)
        call    pk_on_next
        ret     c
        ld      b,8
.h:     ld      a,b
        call    pk_on_next
        ret     nc
        ld      hl,HDR+18
        ld      e,b
        ld      d,0
        add     hl,de
        ld      a,(hl)
        or      a
        jr      nz,.n
        ld      a,(pk_shd)
        or      a
        jr      z,.got
        ld      a,(HDR+139)
        cp      8
        jr      c,.got
        cp      b
        jr      c,.got
.n:     inc     b
        jr      .h
.got:   ld      a,b
        ld      (pk_m0),a
        scf
        ret

; Carry when bank A is on this Next: below 112, and its second page within ram_total (or, with 255,
; below 48). Keeps A, B, DE, HL.
pk_on_next:
        cp      112
        ret     nc
        ld      c,a
        ld      a,(pk_ram)
        inc     a
        ld      a,c
        jr      nz,.known
        cp      48
        ret
.known: add     a,a
        inc     a
        push    hl
        ld      hl,pk_ram
        cp      (hl)
        pop     hl
        ld      a,c
        ret

; Carry when the B bytes at M0 offset HL lie in its free room: after the list to PK_LIST_END, or
; from PK_ROOM to the page's end.
pk_free:
        push    hl
        ld      c,b
        ld      b,0
        add     hl,bc
        ex      de,hl                       ; DE: the end
        pop     hl
        push    hl
        ld      bc,PK_ROOM
        or      a
        sbc     hl,bc
        pop     hl
        jr      c,.first
        ld      hl,PK_TAIL                  ; end <= 0x2000
        or      a
        sbc     hl,de
        ccf
        ret
.first: ld      bc,(pk_lend)                ; lo >= the list's end, and end <= PK_LIST_END
        or      a
        sbc     hl,bc
        ccf
        ret     nc
        ld      hl,PK_LIST_END
        or      a
        sbc     hl,de
        ccf
        ret

; NZ when bank (cur_bank) can be packed, not marked: a BNK1 block (IX at its entry), or (since
; 26.12.04) a bank the SET3 adds whose chunk the stub applies.
pk_cand:
        ld      a,(cur_bank)
        ld      hl,pk_touch
        call    pk_bit
        jr      nz,.no
        call    bank_index_entry
        ret     nz
        ld      a,(cur_bank)
        ld      hl,pk_bmap
        call    pk_bit
        jp      nz,pk_has
.no:    xor     a
        ret

; Marked: not packed. A: the bank.
pk_mark:
        ld      hl,pk_touch
        jr      pk_set
pk_mark_region:
        ld      hl,pk_regs
; Bit A of the bitmap at HL set.
pk_set: call    pk_addr
        or      (hl)
        ld      (hl),a
        ret
pk_is_region:
        ld      hl,pk_regs
; NZ when bit A of the bitmap at HL is set.
pk_bit: call    pk_addr
        and     (hl)
        ret
pk_addr:
        push    bc
        ld      c,a
        rrca
        rrca
        rrca
        and     15
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,c
        and     7
        ld      b,a
        ld      a,$80
        jr      z,.got
.sh:    rrca
        djnz    .sh
.got:   pop     bc
        ret

; HL at bank (cur_bank)'s place: region (0: none), offset. Keeps BC.
pk_place:
        ld      a,(cur_bank)
        ld      l,a
        ld      h,0
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,de
        ld      de,pk_places
        add     hl,de
        ret

; Z, HL at its term, when PAK1 has bank A; NZ when not. Keeps C.
pk_entry:
        ld      hl,pk_table
        ld      b,(hl)
        inc     b
        inc     hl
        jr      .n
.e:     cp      (hl)
        inc     hl
        ret     z
        ld      de,8
        add     hl,de
.n:     djnz    .e
        or      1
        ret

; In the bank loop, bank (cur_bank) listed: carry when it is done here. With PAK1 a bank left out,
; or holding streams, is not built at all: its term from PAK1 goes into the CRC, and the streams of
; a region are written. Otherwise it is built as before, and pk_put then decides.
pk_bank:
        ld      a,(pk_on)
        or      a
        ret     z
        ld      a,(pk_pak)
        or      a
        ret     z
        call    pk_left_or_region
        ret     z
        ld      a,(cur_bank)
        call    pk_entry
        call    pk_term
        call    pk_skip
        ld      a,(scr_dots)                ; a dot for it, on the build screen
        cp      24
        call    c,scr_bank
        ld      a,(cur_bank)
        call    pk_is_region
        ld      a,(cur_bank)
        call    nz,pk_region
        scf
        ret

; In the bank loop, the bank built in WORK, its CRC run: carry when it is not to be written as it is
; (left out, or written as its region), NC to write it. The entry bank's bytes below the stack are
; kept for M0.
pk_put:
        ld      a,(pk_on)
        or      a
        ret     z
        ld      a,(cur_bank)
        ld      hl,HDR+139
        cp      (hl)
        call    z,pk_keep_shadow
        call    pk_left_or_region
        ret     z
        ld      a,(cur_bank)
        call    pk_is_region
        ld      a,(cur_bank)
        call    nz,pk_region
        scf
        ret

; NZ when bank (cur_bank) is left out or holds streams.
pk_left_or_region:
        ld      a,(cur_bank)
        ld      hl,pk_left
        call    pk_bit
        ret     nz
        ld      a,(cur_bank)
        jp      pk_is_region

; The entry bank's 16 bytes at the shadow's place, from WORK, as built.
pk_keep_shadow:
        ld      a,(pk_shd)
        or      a
        ret     z
        ld      hl,(pk_lo)
        ld      a,h
        cp      $20
        jr      nc,.second
        ld      a,(page_list)               ; WORK's first page, under this one: at 0x8000 for this
        call    pk_map4
        ld      de,$8000
        add     hl,de
        call    .copy
        ld      a,(page_list+1)
        jr      pk_map4
.second:
        ld      de,WORK
        add     hl,de
.copy:  ld      de,pk_shadow
        ld      bc,16
        ldir
        ret
pk_map4:
        ld      e,a
        ld      a,NR_MMU4
        jp      nr_write

; crc = its 16K step, then XOR the 4 bytes at HL: a bank's term after the CRC so far.
pk_term:
        push    hl
        ld      hl,0
        ld      (pk_t),hl
        ld      (pk_t+2),hl
        ld      hl,crc
        ld      de,pk_cols
        ld      c,4
.byte:  ld      a,(hl)
        inc     hl
        ld      b,8
.bit:   rrca
        jr      nc,.skip
        push    af
        push    hl
        ld      hl,pk_t
        ld      a,(de)
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        ld      a,(de)
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        ld      a,(de)
        xor     (hl)
        ld      (hl),a
        inc     hl
        inc     de
        ld      a,(de)
        xor     (hl)
        ld      (hl),a
        dec     de
        dec     de
        dec     de
        pop     hl
        pop     af
.skip:  inc     de
        inc     de
        inc     de
        inc     de
        djnz    .bit
        dec     c
        jr      nz,.byte
        pop     de                          ; the term
        ld      hl,crc
        ld      bc,pk_t
        ld      a,4
.x:     push    af
        ld      a,(bc)
        ex      de,hl
        xor     (hl)
        ex      de,hl
        ld      (hl),a
        inc     hl
        inc     de
        inc     bc
        pop     af
        dec     a
        jr      nz,.x
        ret

; The region A (a bank, or M0 for its second page): zeros, and each stream the list puts there at
; its offset, decrypted from its BNK1 block (with PAK1, its CRC-32 checked), written 8K at a time.
; Each byte is a stream's (pk_copy) or a gap's (pk_gap), in order, so the buffer needs no zeroing.
pk_region:
        ld      (pk_reg),a
        ld      a,(cur_bank)
        push    af
        call    .go
        pop     af
        ld      (cur_bank),a
        ret
.go:    ld      a,(pk_reg)
        ld      b,a
        add     a,a
        ld      c,a
        ld      a,(pk_m0)
        cp      b
        ld      a,c
        ld      hl,BANK_SIZE
        jr      nz,.bank
        inc     a
        ld      hl,$2000
.bank:  ld      (pk_page),a
        ld      (pk_rend),hl
        ld      hl,0
        ld      (pk_at),hl
        ld      hl,pk_list
        ld      b,(hl)
        inc     hl
.e:     push    bc
        ld      a,(hl)                      ; its bank,
        ld      (pk_cur),a
        inc     hl
        ld      a,(pk_page)                 ; in this region?
        cp      (hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        push    hl
        jr      nz,.n
        ld      a,d                         ; its stream's place,
        inc     a
        jr      nz,.at
        ld      d,b                         ; or with none its chunk's
        ld      e,c
        ld      a,d
        inc     a
        jr      z,.n                        ; (0xFFFF: neither)
.at:    call    pk_stream
.n:     pop     hl
        pop     bc
        djnz    .e
        ld      hl,(pk_rend)                ; zeros to its end
        ld      (pk_to),hl
        call    pk_gap
        ld      hl,(pk_at)                  ; and the rest written
        ld      a,h
        and     $1f
        or      l
        ret     z
        jp      pk_flush

; Stream of bank (pk_cur) at offset DE of the region, and its chunk's after it (pk_has), each with its
; CRC-32 checked (the bank's with PAK1).
pk_stream:
        ld      (pk_to),de
        call    pk_gap
        ld      a,(pk_cur)
        ld      (cur_bank),a
        call    bank_index_entry
        ld      a,(ix+4)
        ld      (pk_n),a
        ld      a,(ix+5)
        ld      (pk_n+1),a
        or      (ix+4)
        jr      z,.chunk                    ; no stream of its own
        push    ix
        call    src_patch
        ld      de,magic_bnk1
        ld      a,(pk_cur)
        ld      c,a
        call    stream_open
        pop     hl
        ld      a,(ph)
        call    src_open
        ld      (pk_src),hl
        ld      hl,0
        ld      a,(pk_pak)
        or      a
        jr      z,.copy
        ld      a,(pk_cur)
        call    pk_entry
        inc     hl
        inc     hl
        inc     hl
        inc     hl
.copy:  call    pk_copy
.chunk: call    pk_has
        ret     z
        ld      a,(hl)                      ; its set's stream, the last letter of set_tag
        and     $7f
        ld      (cur_kind),a
        push    hl
        call    rec_of_kind
        ld      de,8
        add     hl,de
        ld      a,(hl)
        ld      (set_tag+3),a
        call    src_patch
        ld      de,set_tag
        ld      a,(pk_cur)
        ld      c,a
        call    stream_open
        pop     hl
        ld      de,-8
        add     hl,de
        push    hl
        ld      a,(ph)
        call    src_open
        ld      (pk_src),hl
        pop     hl
        ld      de,4
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      (pk_n),de
        ld      de,4                        ; its CRC-32
        add     hl,de

; pk_n bytes from the source (pk_src) to the region at (pk_at), 8K at a time; with HL not 0, their
; CRC-32 must be the 4 bytes there. The build's CRC is kept.
pk_copy:
        push    hl
        ld      hl,crc
        ld      de,pk_s
        call    copy4
        ld      hl,$ffff
        ld      (crc),hl
        ld      (crc+2),hl
.piece: ld      hl,(pk_n)
        ld      a,h
        or      l
        jr      z,.done
        ld      de,(pk_at)                  ; as much as the buffer has room for
        ld      a,d
        and     $1f
        ld      d,a
        ld      hl,$2000
        or      a
        sbc     hl,de
        ld      bc,(pk_n)
        or      a
        sbc     hl,bc
        jr      nc,.all
        add     hl,bc
        ld      b,h
        ld      c,l
.all:   ld      hl,PK_BUF
        add     hl,de
        ex      de,hl
        push    de
        push    bc
        ld      hl,(pk_src)
        call    src_copy
        ld      (pk_src),hl
        pop     bc
        pop     hl
        push    bc
        call    crc_update
        pop     bc
        ld      hl,(pk_n)
        or      a
        sbc     hl,bc
        ld      (pk_n),hl
        ld      hl,(pk_at)
        add     hl,bc
        ld      (pk_at),hl
        ld      a,h
        and     $1f
        or      l
        call    z,pk_flush
        jr      .piece
.done:  pop     hl
        ld      a,h
        or      l
        jr      z,.back
        ld      de,crc
        ld      b,4
.c:     ld      a,(de)
        cpl
        cp      (hl)
        jp      nz,bad_patch
        inc     hl
        inc     de
        djnz    .c
.back:  ld      hl,pk_s
        ld      de,crc
        jp      copy4

; Zeros up to offset (pk_to) of the region, into the buffer, flushed at each 8K. Only the gaps are
; zeroed (since 26.12.04): a region a stream nearly fills is not zeroed whole first.
pk_gap: ld      hl,(pk_to)
        ld      de,(pk_at)
        or      a
        sbc     hl,de
        ret     z
        ld      a,d                         ; to the end of this 8K, or less
        and     $e0
        add     a,$20
        ld      b,a
        ld      c,0
        ld      hl,(pk_to)
        or      a
        sbc     hl,bc
        jr      nc,.end
        ld      bc,(pk_to)
.end:   ld      (pk_at),bc
        push    bc
        ld      h,b                         ; BC: how many, from DE
        ld      l,c
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      a,d
        and     $1f
        add     a,high PK_BUF
        ld      h,a
        ld      l,e
        ld      (hl),0
        dec     bc
        ld      a,b
        or      c
        jr      z,.one
        ld      d,h
        ld      e,l
        inc     de
        ldir
.one:   pop     hl
        ld      a,h
        and     $1f
        or      l
        call    z,pk_flush
        jr      pk_gap

; The buffer's 8K written, M0's shadow in it if this is M0's second page.
pk_flush:
        ld      a,(pk_reg)
        ld      hl,pk_m0
        cp      (hl)
        jr      nz,.w
        ld      a,(pk_shd)
        or      a
        jr      z,.w
        ld      hl,(pk_lo)
        ld      a,h
        sub     $20
        jr      c,.w
        ld      h,a
        ld      de,PK_BUF
        add     hl,de
        ex      de,hl
        ld      hl,pk_shadow
        ld      bc,16
        ldir
.w:     ld      hl,PK_BUF
        ld      bc,$2000
        jp      write_out
pk_zero:
        ld      hl,PK_BUF
        ld      de,PK_BUF+1
        ld      bc,$1fff
        ld      (hl),0
        ldir
        ret

; In the bank loop, a bank the build does not list: if it is M0, M0 now, in its place in .nex order
; (pk_m0pick put it after the entry bank when the shadow is used): its stub and list, then the
; streams of its second page.
pk_m0turn:
        ld      a,(pk_on)
        or      a
        ret     z
        ld      a,(cur_bank)
        ld      hl,pk_m0
        cp      (hl)
        jr      z,.m0
        call    pk_is_region                ; a spare bank: its streams
        ret     z
        ld      a,(cur_bank)
        jp      pk_region
.m0:    call    pk_zero
        rst     $08
        db      M_GETHANDLE
        ld      hl,pk_stub_at
        call    seek_file
        ld      hl,PK_BUF
        ld      bc,PAKSTUB_LEN + 4
        call    load_part
        ld      hl,PK_BUF+PAKSTUB_LEN       ; the list, over the stub's tag
        ld      de,pk_list
        ex      de,hl
        ld      bc,1 + 6 * 112
        ldir
        ld      ix,PK_BUF+PAKSTUB_LEN-PK_PARAMS ; the parameters
        ld      a,(pk_m0)
        add     a,a
        ld      (ix+0),a
        ld      hl,(HDR+14)
        ld      (ix+1),l
        ld      (ix+2),h
        ld      de,(HDR+12)
        ld      (ix+3),e
        ld      (ix+4),d
        ld      a,(HDR+139)
        add     a,a
        ld      (ix+5),a
        ld      a,(pk_shd)
        ld      (ix+6),a
        ld      a,(pk_ckon)                 ; the pages a chunk is decoded to
        or      a
        jr      z,.nsc
        ld      a,(pk_s1)
        add     a,a
        ld      (ix+7),a
        inc     a
        ld      (ix+8),a
        ld      a,(pk_s2)                   ; (a page)
        ld      (ix+9),a
.nsc:   ld      a,(pk_list)                 ; past the list: zeros (the list's copy took 673)
        ld      l,a
        ld      h,0
        add     hl,hl
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,de
        inc     hl
        ld      de,PK_BUF+PAKSTUB_LEN
        add     hl,de
        ld      bc,PK_BUF+PAKSTUB_LEN+1+6*112
.z:     ld      a,l
        cp      c
        jr      nz,.zz
        ld      a,h
        cp      b
        jr      z,.zd
.zz:    ld      (hl),0
        inc     hl
        jr      .z
.zd:    ld      hl,(HDR+14)                 ; the jump to the stub, at the start address
        ld      a,h
        and     $3f
        ld      h,a
        or      l
        jr      z,.nj
        ld      de,PK_BUF
        add     hl,de
        ld      (hl),$c3
        inc     hl
        ld      (hl),low $c000
        inc     hl
        ld      (hl),high $c000
.nj:    ld      a,(pk_shd)                  ; the shadow, if in the first page
        or      a
        jr      z,.ns
        ld      hl,(pk_lo)
        ld      a,h
        cp      $20
        jr      nc,.ns
        ld      de,PK_BUF
        add     hl,de
        ex      de,hl
        ld      hl,pk_shadow
        ld      bc,16
        ldir
.ns:    ld      hl,PK_BUF
        ld      bc,$2000
        call    write_out
        ld      a,(pk_m0)                   ; the second page: its streams
        jp      pk_region

; After the last bank: the header put right, and the length the check sees the bare .nex's.
pk_end: ld      a,(pk_on)
        or      a
        ret     z
        call    pk_header
        ld      a,(oh)                      ; at the file's start
        ld      hl,zero32
        call    seek_file
        ld      a,(oh)
        ld      hl,PK_BUF
        ld      bc,512
        rst     $08
        db      F_WRITE
        ld      hl,msg_write
        jp      c,fail_hl
        call    after_os
        ld      hl,PK_BUF                   ; and as HDR, for the cache's places of the POKEs
        ld      de,HDR
        ld      bc,512
        ldir
        ld      a,(pk_nsp)                  ; the length the check sees: the bare .nex's, those
        ld      b,a                         ; left out and not M0 nor the spare banks written
        ld      a,(pk_nleft)
        dec     a
        sub     b
        ld      h,a
        ld      l,0
        srl     h
        rr      l
        srl     h
        rr      l                           ; (n - 1) x 16K, as 24 bits: H:L x 256 ...
        ld      (work32+1),hl
        xor     a
        ld      (work32),a
        ld      (work32+3),a
        ld      hl,out_len
        ld      de,work32
        jp      add32

; The packed .nex's header into PK_BUF: the bare one's, but those left out not listed, M0 listed and
; the entry, byte 8 for M0 or the banks for a chunk above 47, and the count.
pk_header:
        ld      hl,PK_BUF
        ld      de,HDR
        ex      de,hl
        ld      bc,512
        ldir
        ld      a,(pk_m0)
        ld      hl,PK_BUF+18
        ld      e,a
        ld      d,0
        add     hl,de
        ld      (hl),1
        ld      (PK_BUF+139),a
        cp      48
        jr      nc,.big
        ld      a,(pk_ckon)                 ; or the banks for a chunk
        or      a
        jr      z,.mb
        ld      a,(pk_s1)
        cp      48
        jr      nc,.big
        ld      a,(pk_s2)                   ; (a page: S2's, or M0's second)
        cp      96
        jr      c,.mb
.big:   ld      a,1
        ld      (PK_BUF+8),a
.mb:    ld      b,112
        ld      c,0                         ; and the count
        ld      d,c
        ld      hl,PK_BUF+18
.cnt:   push    hl
        ld      a,d
        ld      hl,pk_left
        call    pk_bit
        pop     hl
        jr      z,.reg
        ld      (hl),0
        jr      .lst
.reg:   push    hl                          ; a region, a spare bank's too, listed
        ld      a,d
        call    pk_is_region
        pop     hl
        jr      z,.lst
        ld      (hl),1
.lst:   ld      a,(hl)
        or      a
        jr      z,.nl
        inc     c
.nl:    inc     hl
        inc     d
        djnz    .cnt
        ld      a,c
        ld      (PK_BUF+9),a
        ret

pk_v12:         db "V1.2"
pk_tag:         db "PAK1"
pks_tag:        db "PKS1"
pk_stub_at:     dd FILE_PAKSTUB_AT
; The CRC register's step over 16,384 zero bytes, a linear map: the register after them for each
; bit alone (nxc.py: crc_term(bytes(16384), 1 << k)).
pk_cols:
        dd      $9D9129BF, $E053553F, $1BD7AC3F, $37AF587E
        dd      $6F5EB0FC, $DEBD61F8, $660BC5B1, $CC178B62
        dd      $435E1085, $86BC210A, $D6094455, $77638EEB
        dd      $EEC71DD6, $06FF3DED, $0DFE7BDA, $1BFCF7B4
        dd      $37F9EF68, $6FF3DED0, $DFE7BDA0, $64BE7D01
        dd      $C97CFA02, $4988F245, $9311E48A, $FD52CF55
        dd      $21D498EB, $43A931D6, $875263AC, $D5D5C119
        dd      $70DA8473, $E1B508E6, $181B178D, $30362F1A
        db      "NXQ1"
pak_end:
pak_size        equ pak_end - pak_start
; Not read from the file: the page's memory after the part.
pk_on           equ pak_end
pk_pak          equ pak_end + 1
pk_m0           equ pak_end + 2             ; M0, written by the cache's part when it read this in
pk_shd          equ pak_end + 3
pk_nleft        equ pak_end + 4
pk_r            equ pak_end + 5
pk_reg          equ pak_end + 6
pk_page         equ pak_end + 7
pk_cur          equ pak_end + 8
pk_lo           equ pak_end + 9             ; 2
pk_tail_end     equ pak_end + 11            ; 2
pk_room         equ pak_end + 13            ; 2
pk_lend         equ pak_end + 15            ; 2
pk_at           equ pak_end + 17            ; 2
pk_to           equ pak_end + 19            ; 2
pk_rend         equ pak_end + 21            ; 2
pk_n            equ pak_end + 23            ; 2
pk_src          equ pak_end + 25            ; 2
pk_s            equ pak_end + 27            ; 4
pk_t            equ pak_end + 31            ; 4
pk_r0           equ pak_end + 35
pk_ram          equ pak_end + 38            ; ram_total, from the cache's part
pk_bigk         equ pak_end + 39            ; the chosen SET3's slot, or 255, from the cache's part
pk_bmap         equ pak_end + 40            ; 14: a bit for each bank it adds (B_MAP), from the cache's part
pk_nbank        equ pak_end + 54            ; pack_path's bank, or 255, from the cache's part
pk_got          equ pak_end + 55            ; SLOTS: a PKS1 taken for each
pk_s1           equ pk_got + SLOTS          ; S1, the first bank a chunk is decoded to; from here to
pk_s2           equ pk_s1 + 1               ; pk_shadow cleared by pk_plan. The third page: S2's first,
                                            ; or M0's second (odd), or 0 for none
pk_ckon         equ pk_s1 + 2               ; a bank the stub applies a chunk to is in the list
pk_left         equ pk_s1 + 3               ; 14: a bit for each bank left out
pk_regs         equ pk_left + 14            ; 14: and each holding streams
pk_touch        equ pk_regs + 14            ; 14: and each not packed
pk_places       equ pk_touch + 14           ; 3 x 112: each bank's stream's region and offset
pk_cks          equ pk_places + 3 * 112     ; 13 x 112: each bank's chunk (pk_ck)
pk_shadow       equ pk_cks + 13 * 112       ; 16
pk_list         equ pk_shadow + 16          ; 1 + 6 x 112: the list, as the stub takes it
pk_table        equ pk_list + 1 + 6 * 112   ; 1 + 9 x 112: PAK1, decrypted
pk_seen         equ pk_table + 1 + 9 * 112  ; 14: the banks a PKS1 block has given
pk_top          equ pk_seen + 14            ; the highest bank the build lists
pk_res          equ pk_top + 1              ; 2: the two lowest it does not list but M0 (255: none)
pk_sp           equ pk_res + 2              ; the regions are still the spare banks (pk_spare)
pk_sp0          equ pk_sp + 1
pk_nsp          equ pk_sp + 2               ; how many spare banks hold streams
pk_nopen        equ pk_nsp + 1
pk_open         equ pk_nopen + 1            ; 3 x 113: the regions opened, in order: bank (112: M0's), room
pk_nok          equ pk_open + 3 * 113       ; the notes are whole (pk_walk)
pk_nfull        equ pk_nok + 1              ; there were more than PK_NOTES
pk_nn           equ pk_nok + 2              ; how many
pk_ntp          equ pk_nok + 3              ; 2: a noted walk's tag,
pk_nlt          equ pk_nok + 5              ; the notes still to look at,
pk_nat          equ pk_nok + 6              ; 2: and the next
pk_notes        equ pk_nok + 8              ; PK_NOTES x 9: the tag's second byte, the data's place, its length
PK_NOTES        equ 48
pk_vars_end     equ pk_notes + 9 * PK_NOTES
        assert  pk_vars_end <= PK_AT + $2000, "the packed part's tables run out of its page"
        display "packed part: ", /d, pak_size, ", with its tables: ", /d, pk_vars_end - PK_AT, " of 8192"
        ent
pakstub_file:   incbin "pakstub.bin"
PAKSTUB_LEN     equ $ - pakstub_file
        db      "NXQ1"

; ============================================= the build cache's check, during the menu
; Once the key is made, while the menu waits for a key, the cached .nex of this patch, if any, is
; read a piece at a time (4K, about 18 ms at 28 MHz with its CRC, and the card's time) and its CRC run, with the bytes its
; .KEY's POKEs replaced put back as built, as c_verify does at ENTER. At the end, what it found goes
; into the menu's page (CI_RES, C_IDLE as the cache's part sees it): 1, the .KEY's own CRC, the .nex's
; CRC. A packed .nex's CRC is first worked out here, on a start after the one that built it, or at
; that start's ENTER if the menu had not finished (c_verify). In a page of its own (mp_cache_in),
; mapped at 0x6000 while it works (mp_cmap), with its own CRC tables, as the I/O page's are not made
; until ENTER. Its name and paths as the cache's part makes them (c_setup, c_path).
CI_AT           equ $6000
CI_T0           equ CI_AT + $0800           ; its CRC tables: four of 256, one for each byte (after the joystick's code)
CI_BUF          equ CI_T0 + $400            ; 4K of the .nex at a time
CI_CHUNK        equ $1000
CI_KF           equ CI_BUF + CI_CHUNK       ; the .KEY as read
CI_PATH         equ CI_KF + C_KF_MOST
CI_RES          equ MP_HELP                 ; the menu's page, at 0xA000 while the menu runs
        disp    CI_AT
ci_start:
; One step: begin, a piece, or nothing once it is over.
ci_step:
        ld      a,(ci_state)
        or      a
        jr      z,ci_begin
        dec     a
        jp      z,ci_piece
        ret

; The tables, the name, the .KEY (whole: its magic, length and CRC), the .nex open and of the
; .KEY's length; anything else and it is over, with nothing found.
ci_begin:
        ld      a,2
        ld      (ci_state),a
        call    ci_tables
        call    ci_crc0
        call    name_start                  ; the name: the CRC of the patch's file name in capitals
.n:     ld      a,(hl)
        or      a
        jr      z,.nd
        cp      'a'
        jr      c,.u
        cp      'z' + 1
        jr      nc,.u
        sub     32
.u:     push    hl
        ld      hl,ci_tmp
        ld      (hl),a
        ld      bc,1
        call    ci_crcu
        pop     hl
        inc     hl
        jr      .n
.nd:    ld      hl,ci_crc
        ld      de,ci_name
        call    copy4
        ld      de,ci_key_ext
        call    ci_path
        call    ci_open
        ret     c
        push    af
        ld      hl,CI_KF
        ld      bc,C_KF_MOST
        rst     $08
        db      F_READ
        call    ci_os
        pop     de
        push    af
        push    bc
        ld      a,d
        rst     $08
        db      F_CLOSE
        call    after_os
        pop     bc
        pop     af
        ret     c
        ld      hl,CI_KF
        ld      de,ci_magic
        call    same_tag
        ret     nz
        ld      a,(CI_KF+C_UNDO)
        cp      POKES_HELD + 1
        ret     nc
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,C_UNDO + 1 + 4
        add     hl,de
        or      a
        sbc     hl,bc
        ret     nz
        dec     bc
        dec     bc
        dec     bc
        dec     bc
        push    bc
        call    ci_crc0
        ld      hl,CI_KF
        call    ci_crcu
        pop     bc
        ld      hl,CI_KF
        add     hl,bc
        ld      (ci_kc),hl
        ld      de,ci_crc
        call    same_tag
        ret     nz
        ld      de,ci_nex_ext               ; the .nex: in the folder, or at /tmp
        call    ci_path
        call    ci_open
        jr      nc,.op
        ld      hl,nex_out_name
        call    ci_open_hl
        ret     c
.op:    ld      (CI_RES+9),a
        ld      hl,CI_BUF
        rst     $08
        db      F_FSTAT
        call    ci_os
        jr      c,ci_fail
        ld      hl,CI_BUF+7
        ld      de,CI_KF+4+KEY_SIZE         ; the .KEY's length
        call    same_tag
        jr      nz,ci_fail
        ld      hl,CI_KF+4+KEY_SIZE
        ld      de,ci_left
        call    copy4
        ld      hl,0
        ld      (ci_k),hl
        call    ci_crc0
        ld      a,1
        ld      (ci_state),a
        ret

; Over, with nothing found: the .nex closed.
ci_fail:
        ld      a,2
        ld      (ci_state),a
ci_close:
        ld      a,(CI_RES+9)
        or      a
        ret     z
        rst     $08
        db      F_CLOSE
        call    after_os
        xor     a
        ld      (CI_RES+9),a
        ret

; One piece: up to 4K read, the .KEY's POKEs' bytes in it put back as built, the last first (so the
; first for a place stands), its CRC run; after the last, the result.
ci_piece:
        ld      bc,CI_CHUNK
        ld      hl,(ci_left+2)
        ld      a,h
        or      l
        jr      nz,.full
        ld      hl,(ci_left)
        or      a
        sbc     hl,bc
        jr      nc,.full
        ld      bc,(ci_left)
.full:  ld      (ci_n),bc
        ld      a,(CI_RES+9)
        ld      hl,CI_BUF
        rst     $08
        db      F_READ
        call    ci_os
        jr      c,ci_fail
        ld      hl,(ci_n)
        or      a
        sbc     hl,bc
        jr      nz,ci_fail
        ld      a,(CI_KF+C_UNDO)
        or      a
        jr      z,.crc
        ld      b,a
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,CI_KF+C_UNDO+1-4
        add     hl,de                       ; the last entry: its 8K chunk, offset 2, byte as built
.u:     push    bc
        push    hl
        ld      a,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        ld      l,a                         ; its 4K: chunk x 2 + offset / 4K
        ld      h,0
        add     hl,hl
        ld      a,d
        rrca
        rrca
        rrca
        rrca
        and     1
        add     a,l
        ld      l,a
        push    de
        ld      de,(ci_k)
        or      a
        sbc     hl,de
        pop     de
        jr      nz,.un
        ld      a,d
        and     $0f
        add     a,high CI_BUF
        ld      d,a
        ld      a,c
        ld      (de),a
.un:    pop     hl
        ld      de,-4
        add     hl,de
        pop     bc
        djnz    .u
.crc:   call    ci_nbz
        ld      bc,(ci_n)
        ld      hl,CI_BUF
        call    ci_crcu
        ld      hl,(ci_k)
        inc     hl
        ld      (ci_k),hl
        ld      hl,(ci_n)
        ld      (ci_tmp),hl
        ld      hl,0
        ld      (ci_tmp+2),hl
        ld      hl,ci_left
        ld      de,ci_tmp
        call    sub32
        ld      hl,ci_left
        call    is_zero32
        ret     nz
        call    ci_close                    ; the end: the .KEY's own CRC, and the .nex's, inverted as
        ld      hl,(ci_kc)                  ; a CRC is given
        ld      de,CI_RES+1
        call    copy4
        ld      hl,ci_crc
        ld      b,4
.inv:   ld      a,(hl)
        cpl
        ld      (de),a
        inc     hl
        inc     de
        djnz    .inv
        ld      a,1
        ld      (CI_RES),a
        inc     a
        ld      (ci_state),a
        ret

; The picture pack's 256 bytes zero where they fall in the piece read, as c_zero does at ENTER: the
; path written into the .nex after its build (c_pack) is not in its CRC. Where they are is found at
; the first piece, from the .nex's own header (ci_nbat).
ci_nbz: ld      hl,(ci_k)
        ld      a,h
        or      l
        call    z,ci_nbat
        ld      a,(ci_nbon)
        or      a
        ret     z
        ld      hl,(ci_k)
        ld      de,(ci_np)
        or      a
        sbc     hl,de
        ld      de,(ci_no)
        jr      z,.here
        dec     hl                          ; the piece after it: what runs over
        ld      a,h
        or      l
        ret     nz
        ld      hl,PACK_AREA - CI_CHUNK
        add     hl,de
        ret     nc
        ld      b,h
        ld      c,l
        ld      hl,CI_BUF
        jr      .z
.here:  ld      hl,CI_CHUNK
        or      a
        sbc     hl,de
        ld      bc,PACK_AREA
        push    hl
        sbc     hl,bc
        pop     hl
        jr      nc,.n
        ld      b,h
        ld      c,l
.n:     ld      hl,CI_BUF
        add     hl,de
.z:     ld      a,b
        or      c
        ret     z
        ld      (hl),0
        inc     hl
        dec     bc
        jr      .z

; From the first piece, the .nex's header: ci_np the 4K piece the pack's bytes start in, ci_no the
; offset there, after the header, the screen and the banks it lists before pack_path's in .nex order
; (c_place); ci_nbon 0 without a pack, or with its bank not listed.
ci_nbat:
        xor     a
        ld      (ci_nbon),a
        ld      a,(mp_nb_bank)
        cp      $ff
        ret     z
        ld      c,a
        ld      hl,CI_BUF+18
        call    ci_hl_a
        ld      a,(hl)
        or      a
        ret     z
        ld      b,0
        ld      e,b
.r:     ld      a,b
        cp      8
        jr      nc,.hi
        ld      hl,ci_order
        call    ci_hl_a
        ld      a,(hl)
.hi:    cp      c
        jr      z,.at
        ld      hl,CI_BUF+18
        call    ci_hl_a
        ld      a,(hl)
        or      a
        jr      z,.nr
        inc     e
.nr:    inc     b
        jr      .r
.at:    ld      a,e
        ld      (ci_np),a
        ld      hl,0                        ; the screen, as screen_size
        ld      a,(CI_BUF+10)
        or      a
        jr      z,.sd
        ld      c,a
        and     $60
        ret     nz
        ld      a,c
        and     $9a
        jr      nz,.np
        ld      hl,512
.np:    ld      de,ci_scr
        ld      b,5
.f:     rrc     c
        jr      nc,.fa
        ld      a,(de)
        add     a,l
        ld      l,a
        inc     de
        ld      a,(de)
        adc     a,h
        ld      h,a
        jr      .fb
.fa:    inc     de
.fb:    inc     de
        djnz    .f
.sd:    ld      de,512
        add     hl,de
        ld      de,(mp_nb_off)
        add     hl,de
        ld      a,0
        rla                                 ; A: 64K
        ld      b,h
        ld      c,a
        ld      a,h
        and     $0f
        ld      h,a
        ld      (ci_no),hl
        ld      a,b
        rrca
        rrca
        rrca
        rrca
        and     $0f
        ld      l,a
        ld      a,c
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        or      l
        ld      e,a
        ld      d,0
        ld      a,(ci_np)
        ld      l,a
        ld      h,d
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      (ci_np),hl
        ld      a,1
        ld      (ci_nbon),a
        ret
ci_hl_a:
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ret
ci_order:       db 5, 2, 0, 1, 3, 4, 6, 7
ci_scr:         dw 49152, 6912, 12288, 12288, 12288

; CI_PATH: /nxc/_cache/, the name in hex (as c_path), the extension at DE.
ci_path:
        push    de
        ld      hl,ci_dir
        ld      de,CI_PATH
        ld      bc,12
        ldir
        ld      hl,ci_name
        ld      b,4
.h:     ld      a,(hl)
        rrca
        rrca
        rrca
        rrca
        call    .x
        ld      a,(hl)
        call    .x
        inc     hl
        djnz    .h
        pop     hl
        ld      bc,5
        ldir
        ret
.x:     and     15
        add     a,'0'
        cp      '9' + 1
        jr      c,.d
        add     a,7
.d:     ld      (de),a
        inc     de
        ret

; Open CI_PATH, or the path at HL, to read: A its handle, carry if not.
ci_open:
        ld      hl,CI_PATH
ci_open_hl:
        ld      a,'$'
        ld      b,$01
        rst     $08
        db      F_OPEN
ci_os:  push    af
        call    after_os
        pop     af
        ret

ci_crc0:
        ld      hl,$ffff
        ld      (ci_crc),hl
        ld      (ci_crc+2),hl
        ret

; The CRC tables: for each byte, the register after it from 0, a byte of it in each table.
ci_tables:
        ld      l,0
.i:     ld      e,l
        ld      d,0
        ld      bc,0
        ld      a,8
.b:     ex      af,af'
        srl     b
        rr      c
        rr      d
        rr      e
        jr      nc,.n
        ld      a,e
        xor     $20
        ld      e,a
        ld      a,d
        xor     $83
        ld      d,a
        ld      a,c
        xor     $b8
        ld      c,a
        ld      a,b
        xor     $ed
        ld      b,a
.n:     ex      af,af'
        dec     a
        jr      nz,.b
        ld      h,high CI_T0
        ld      (hl),e
        inc     h
        ld      (hl),d
        inc     h
        ld      (hl),c
        inc     h
        ld      (hl),b
        inc     l
        jr      nz,.i
        ret

; BC bytes at HL into ci_crc, as crc_update does with the I/O page's tables.
ci_crcu:
        ld      a,b
        or      c
        ret     z
        ld      a,c
        ld      c,b
        or      a
        jr      z,.even
        inc     c
.even:  ld      b,a
        push    hl
        push    bc
        exx
        pop     bc
        pop     hl
        exx
        ld      de,(ci_crc)
        ld      bc,(ci_crc+2)
        exx
.byte:  ld      a,(hl)
        inc     hl
        exx
        xor     e
        ld      l,a
        ld      h,high CI_T0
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
        djnz    .byte
        dec     c
        jr      nz,.byte
        exx
        ld      (ci_crc),de
        ld      (ci_crc+2),bc
        ret


; ---- The joystick in the menu, in the same page, mapped at 0x6000 the same way (mp_pad, mp_cmap).
; Up and down move a marker over the numbered lines, then PLAY and under it BACK, round again; fire
; does what the marked line's number key does, on PLAY what ENTER does, on BACK what BREAK does;
; left and right step a line of more than two values (sets, languages) back and on, and on any other
; line do what fire does; START plays, C goes back, A shows the marked line's help as its key does,
; changing nothing. The menu does the rest from the key left at mp_key, as for the keyboard. A button
; counts only when it goes down after being seen up, so one held as the menu starts (the fire that
; chose the game in NXC Games) or stuck counts for nothing. Read as NXC Games and the installer read
; it (firmware/launch.asm, scan_pad and pad_code: the same code, with C, A and START each a code of
; its own here): a port reading both of two opposite directions ($FF, $1F) is no joystick, and
; nothing on it acts. The marker, PLAY and BACK show from the first press, or from the start when
; NXC Games says (NextREG $7F) that its last key was the joystick's or fire is still held; until then
; the menu is the keyboard's, its keys' row naming the joystick's buttons too once the port reads as
; one. The joystick's buttons are named in black on green, the keyboard's keys as before.
K_UP            equ 1
K_DOWN          equ 2
K_LEFT          equ 3
K_RIGHT         equ 4
K_FIRE          equ 5
K_C             equ 6
K_A             equ 7
K_START         equ 8
A_PAD           equ $60                     ; BRIGHT, paper green, ink black: a joystick's button
NR_JOY          equ $05                     ; the joysticks' modes: 1's in bits 7-6 with bit 3 above them; 2's, 50/60 Hz,
JOY1_BITS       equ $C8                     ; the scandoubler in the rest. Joystick 1 111: I/O mode, its pins another
JOY1_MD         equ $48                     ; device's; 101: a Mega Drive pad, all 8 bits on port $1F (MD 1)

; From the menu's idle: the cache's piece once the key is made, then the joystick. mp_key: its key
; for the menu, or 0.
pad_idle:
        ld      a,(pre_step)
        cp      PS_DONE
        call    z,ci_step
        xor     a
        ld      (mp_key),a
        call    pad_port
        jr      z,.look                     ; no joystick: no button down
        ld      c,a
        ld      a,(pad_seen)
        or      a
        jr      nz,.seen
        inc     a                           ; a joystick now: the keys' row names its buttons too
        ld      (pad_seen),a
        push    bc
        call    pad_show
        pop     bc
.seen:  ld      a,c
.look:  ld      hl,pad_prev
        ld      c,(hl)
        ld      (hl),a
        ld      b,a
        ld      a,c                         ; the buttons down now and not the last time
        cpl
        and     b
        ret     z
        call    pad_code
        ret     z
        ld      c,a
        ld      a,(pad_on)
        or      a
        jr      nz,.on
        inc     a                           ; the first press: the marker, PLAY and BACK from now on
        ld      (pad_on),a
        push    bc
        call    pad_show
        pop     bc
.on:    ld      hl,pad_kbd                  ; the joystick used last: where only its names fit, its names
        ld      a,(hl)
        ld      (hl),0
        or      a
        jr      z,.dev
        push    bc
        call    pad_show
        pop     bc
.dev:   ld      a,c
        cp      K_UP
        jp      z,pad_up
        cp      K_DOWN
        jp      z,pad_down
        cp      K_A
        jp      z,pad_help
        cp      K_START
        ld      a,13                        ; START: ENTER
        jr      z,pad_key
        ld      a,c
        cp      K_C
        ld      a,1                         ; C: BREAK
        jr      z,pad_key
        ld      a,(pad_n)                   ; fire, left, right: on a line, PLAY or BACK
        ld      b,a
        ld      a,(pad_mark)
        sub     b
        jr      c,pad_line
        ld      b,a
        ld      a,c
        cp      K_FIRE
        ret     nz                          ; left and right on PLAY or BACK: nothing
        ld      a,b
        or      a
        ld      a,13                        ; PLAY: ENTER
        jr      z,pad_key
        ld      a,1                         ; BACK: BREAK
pad_key:
        ld      (mp_key),a
pad_acts:
        ld      a,1                         ; the drawing that follows is the joystick's
        ld      (pad_acted),a
        ret

; Fire, left or right (C) on line pad_mark: its number key. Left on a line of more than two values
; first takes it two back, so that its key takes it one back; only where its key would change it
; (the main line on, and from off only with room for one more, as md_act).
pad_line:
        ld      a,c
        cp      K_LEFT
        jr      nz,pad_digit
        ld      a,(pad_mark)
        call    md_line
        ld      a,(hl)
        cp      2
        jr      nz,pad_digit                ; not a kind of set: two values
        inc     hl
        inc     hl
        ld      a,(hl)                      ; its sets: two at least, so three values at least
        cp      2
        jr      c,pad_digit
        call    md_fix_on
        jr      z,pad_digit                 ; the main line off: its key changes nothing
        ld      a,(pad_mark)
        call    md_line
        inc     hl                          ; its state
        ld      a,(hl)
        or      a
        jr      nz,.down
        push    hl
        call    md_on_count
        ld      c,a
        ld      hl,(MV_DESC)
        inc     hl
        ld      a,(hl)                      ; N, the most on at once
        pop     hl
        cp      c
        jr      z,pad_digit
        jr      c,pad_digit                 ; no room: its key changes nothing
        inc     hl                          ; from off to the last but one, which its key takes to the last
        ld      a,(hl)
        dec     hl
        dec     a
        jr      .put
.down:  sub     2                           ; two back, which its key takes to one back
        jr      nc,.put
        inc     hl                          ; from the first set to the last, which its key takes to off
        ld      a,(hl)
        dec     hl
.put:   ld      (hl),a
pad_digit:
        ld      a,(pad_mark)                ; '1' to '9' for lines 0 to 8, '0' for the tenth
        add     a,'1'
        cp      '9' + 1
        jr      c,pad_key
        ld      a,'0'
        jr      pad_key

pad_up: call    pad_unmark
        ld      a,(pad_mark)
        or      a
        jr      nz,.d
        ld      a,(pad_n)                   ; from the first line round to BACK
        inc     a
        inc     a
.d:     dec     a
        jr      pad_to
pad_down:
        call    pad_unmark
        ld      a,(pad_n)
        inc     a
        ld      hl,pad_mark
        cp      (hl)
        ld      a,0                         ; from BACK round to the first line
        jr      z,pad_to
        ld      a,(hl)
        inc     a
pad_to: ld      (pad_mark),a
        jp      pad_remark

; A: the marked line's help, as its number key shows it, nothing changed. No help, PLAY, BACK: nothing.
pad_help:
        ld      a,(pad_n)
        ld      b,a
        ld      a,(pad_mark)
        cp      b
        ret     nc
        call    md_line
        inc     hl
        inc     hl
        inc     hl                          ; its name
        call    md_skipz                    ; its help
        ld      a,(hl)
        or      a
        ret     z
        ld      a,(pad_mark)
        ld      (MV_SEL),a
        xor     a
        ld      (MV_ALSO),a
        ld      (MV_ALSO+1),a
        call    pad_acts
        call    menu_draw
; After menu_draw: the joystick's own over it. The first time, the rows, and NextREG $7F; after that, a
; drawing the joystick did not ask for followed a key.
pad_drawn:
        ld      a,(pad_n)
        or      a
        jr      nz,.again
        call    pad_first
        jr      .look
.again: ld      hl,pad_acted
        ld      a,(hl)
        ld      (hl),0
        xor     1
        ld      (pad_kbd),a
.look:  xor     a
        ld      (pad_shown),a               ; menu_draw left no marker
        call    pad_port
        jr      z,pad_show
        ld      a,1
        ld      (pad_seen),a
; The keys' row naming the joystick's buttons too, or once the joystick has been used PLAY and BACK
; and the marker, over what menu_draw drew. Neither: the menu as it is.
pad_show:
        ld      a,(pad_on)
        or      a
        jr      nz,.pad
        ld      a,(pad_seen)
        or      a
        ret     z
        ld      a,(pad_k)
        ld      hl,pk_keys
        jp      pad_row
.pad:   call    pad_unmark
        ld      a,(pad_side)
        or      a
        jr      z,.two
        ld      a,(pad_k)                   ; no row between: both in the keys' row, with the names of
        ld      hl,pk_side                  ; the joystick's buttons, or the keyboard's keys if used last
        ld      b,a
        ld      a,(pad_kbd)
        or      a
        ld      a,b
        jr      z,.side
        ld      hl,pk_side_k
.side:  call    pad_row
        jr      pad_remark
.two:   ld      a,(pad_k)
        dec     a
        ld      hl,pk_play
        call    pad_row
        ld      a,(pad_k)
        ld      hl,pk_back
        call    pad_row
pad_remark:
        ld      a,(pad_shown)
        or      a
        ret     nz
pad_flip:
        ld      a,(pad_shown)               ; the marker on item pad_mark, or off: each cell's paper
        xor     1                           ; black to blue, or back; a joystick's button stays green
        ld      (pad_shown),a
        ld      a,(pad_mark)
        call    pad_item
.c:     ld      a,(hl)
        and     $30
        jr      nz,.n
        ld      a,(hl)
        xor     $08
        ld      (hl),a
.n:     inc     hl
        djnz    .c
        ret
pad_unmark:
        ld      a,(pad_shown)
        or      a
        ret     z
        jr      pad_flip

; HL at item A's first attribute, B its width: a line's row, or PLAY's or BACK's (side by side, half
; the row each).
pad_item:
        ld      c,a
        ld      e,a
        ld      d,0
        ld      hl,pad_rows
        add     hl,de
        ld      l,(hl)
        ld      h,d
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,$5800
        add     hl,de
        ld      b,32
        ld      a,(pad_side)
        or      a
        ret     z
        ld      a,(pad_n)
        sub     c
        jr      z,.half                     ; PLAY: the left half
        ret     nc                          ; a line: all of its row
        ld      de,16                       ; BACK: the right half
        add     hl,de
.half:  ld      b,16
        ret

; Row A cleared, then its texts at HL: each its column, then pieces, each a colour and its
; zero-terminated characters, to a colour of 0; a column of $ff ends them.
pad_row:
        push    hl
        call    pad_clear
        pop     hl
.t:     ld      a,(hl)
        inc     hl
        cp      $ff
        ret     z
        ld      (MV_COL),a
.p:     ld      a,(hl)
        inc     hl
        or      a
        jr      z,.t
        ld      (MV_ATTR),a
        ld      b,32
        call    puts_max                    ; HL left at the 0
        inc     hl
        jr      .p

; Row A blank, as scr_clear leaves it: no pixels, its attributes A_TEXT; MV_ROW at it.
pad_clear:
        ld      c,0
        call    at
        call    attr_addr
        ld      b,32
.a:     ld      (hl),A_TEXT
        inc     hl
        djnz    .a
        ld      a,(MV_ROW)
        and     $18
        or      $40
        ld      d,a
        ld      a,(MV_ROW)
        and     7
        rrca
        rrca
        rrca
        ld      e,a
        ld      c,8
.l:     ld      h,d
        ld      l,e
        ld      b,32
.p:     ld      (hl),0
        inc     hl
        djnz    .p
        inc     d
        dec     c
        jr      nz,.l
        ret

; The first drawing: the rows of the lines as menu_draw puts them (from row 3, each section after its
; head, a blank row between sections), then PLAY's and BACK's: PLAY in the blank row after the
; lines, BACK in the keys' row; with no such row (ten lines in two sections) both in the keys' row.
; The marker on PLAY. It shows from the start when NextREG $7F said, as the command started, that NXC
; Games' game was chosen with the joystick (nxc_said), or when fire is held; neither acts. Joystick 1 set
; to MD 1 meanwhile (pad_end puts it back), unless it is in I/O mode, when nothing is read.
pad_first:
        call    md_count
        ld      (pad_n),a
        ld      (pad_mark),a
        xor     a
        call    md_line                     ; HL at the first line's record, then each in turn
        ld      a,(pad_n)
        ld      b,a
        ld      ix,pad_rows
        ld      de,$03ff                    ; D: the row; E: the section, none yet
.l:     ld      a,(hl)
        or      a                           ; 0 a trainer, any other kind an option
        jr      z,.s
        ld      a,1
.s:     cp      e
        jr      z,.same
        inc     e
        jr      z,.head
        inc     d                           ; a blank row between sections
.head:  ld      e,a
        inc     d                           ; the section's head
.same:  ld      (ix+0),d
        inc     ix
        inc     d
        call    md_skip                     ; keeps B, DE
        djnz    .l
        ld      a,d                         ; the row after the lines, as menu_draw's keys
        cp      MENU_HELP_ROW - 1
        jr      c,.two
        ld      (ix+0),a                    ; none between: PLAY and BACK in the keys' row
        inc     ix
        ld      (pad_side),a
        jr      .k
.two:   ld      (ix+0),a                    ; PLAY
        inc     ix
        inc     a
.k:     ld      (ix+0),a                    ; BACK, in the keys' row
        ld      (pad_k),a
        ld      a,NR_JOY                    ; joystick 1 as a Mega Drive pad (MD 1) while the menu is up, the
        call    nr_read                     ; owner's modes kept to put back (pad_end), so that its START, A and C
        ld      (pad_nr05),a                ; reach port $1F whatever joystick 1 is set to; but not in I/O mode,
        and     JOY1_BITS                   ; when its pins are another device's: then the joystick is never read
        cp      JOY1_BITS
        jr      nz,.md
        ld      (pad_io),a
        ret
.md:    ld      a,(pad_nr05)
        and     ~JOY1_BITS & $ff
        or      JOY1_MD
        ld      e,a
        ld      a,NR_JOY
        call    nr_write
        ld      a,(nxc_said)
        cp      LAST_PAD
        jr      z,.view
        call    pad_port
        ret     z
        and     $10                         ; fire held
        ret     z
.view:  ld      a,1
        ld      (pad_on),a
        ret

; At the menu's end, before menu_busy says Patching in the keys' row: the marker off, and the rows
; this drew blank again, the keys' row's first cell green as menu_draw left it (menu_busy finds the
; keys' row by it).
pad_end:
        ld      a,(pad_n)
        or      a
        ret     z
        ld      a,(pad_io)                  ; the owner's joystick modes back, exactly, before the game
        or      a
        jr      nz,.mk
        ld      a,(pad_nr05)
        ld      e,a
        ld      a,NR_JOY
        call    nr_write
.mk:    call    pad_unmark
        ld      a,(pad_on)
        ld      hl,pad_seen
        or      (hl)
        ret     z
        ld      a,(pad_k)
        call    pad_clear
        ld      a,(pad_on)
        or      a
        jr      z,.k
        ld      a,(pad_side)
        or      a
        jr      nz,.k
        ld      a,(pad_k)
        dec     a
        call    pad_clear                   ; PLAY's row
.k:     ld      a,(pad_k)
        ld      c,0
        call    at
        call    attr_addr
        ld      (hl),A_ON
        ret

; scan_pad, but with joystick 1 in I/O mode nothing is read: no joystick.
pad_port:
        ld      a,(pad_io)
        or      a
        jp      z,scan_pad
        xor     a
        ret

; A: the joystick's buttons down now, from the Kempston port: bit 0 right, 1 left, 2 down, 3 up, 4 fire, 5 to 7 the
; others of a Mega Drive pad (C, A, START). 0 for a port that reads as no joystick: both of two opposite directions
; ($FF too); Z then, NZ for a joystick, buttons down or none. As firmware/launch.asm's.
scan_pad:
        in      a,($1f)
        ld      e,a
        and     $03
        cp      $03
        jr      z,.none
        ld      a,e
        and     $0c
        cp      $0c
        ld      a,e
        ret     nz
.none:  xor     a
        ret

; A: buttons. A: the code of the first of them by up, down, left, right, fire, C, A, START (K_UP to K_START), NZ; or
; 0, Z. As firmware/launch.asm's, whose table takes C, A and START as one.
pad_code:
        ld      e,a
        ld      hl,pad_bits
.try:   ld      a,(hl)
        or      a
        ret     z
        inc     hl
        and     e
        ld      a,(hl)
        inc     hl
        jr      z,.try
        ret
pad_bits:
        db      8,K_UP, 4,K_DOWN, 2,K_LEFT, 1,K_RIGHT, $10,K_FIRE, $20,K_C, $40,K_A, $80,K_START, 0

; The rows' texts (pad_row): the keys' row naming both; PLAY's and BACK's, the keys and buttons for
; each ending in column 31; both in the keys' row, where only one device's names fit: the joystick's,
; or the keyboard's when a key was used last.
pk_keys:        db 0, A_ON,"ENTER/",0, A_PAD,"FIRE",0, A_ON," play",0, 0
                db 18, A_OFF,"BREAK/",0, A_PAD,"C",0, A_OFF," back",0, 0, $ff
pk_play:        db 2, A_TEXT,"PLAY",0, 0, 21, A_ON,"ENTER/",0, A_PAD,"START",0, 0, $ff
pk_back:        db 2, A_TEXT,"BACK",0, 0, 25, A_OFF,"BREAK/",0, A_PAD,"C",0, 0, $ff
pk_side:        db 2, A_TEXT,"PLAY ",0, A_PAD,"START",0, 0, 18, A_TEXT,"BACK ",0, A_PAD,"C",0, 0, $ff
pk_side_k:      db 2, A_TEXT,"PLAY ",0, A_ON,"ENTER",0, 0, 18, A_TEXT,"BACK ",0, A_OFF,"BREAK",0, 0, $ff

pad_prev:       db $ff                      ; the buttons down at the last look: at first all, so none held counts
pad_seen:       db 0                        ; the port has read as a joystick
pad_on:         db 0                        ; the joystick's view: the marker, PLAY and BACK
pad_shown:      db 0                        ; the marker is on the screen
pad_side:       db 0                        ; PLAY and BACK side by side in the keys' row
pad_kbd:        db 0                        ; the keyboard used last, not the joystick
pad_acted:      db 0                        ; the joystick asked for the drawing that follows
pad_n:          db 0                        ; the lines; 0: not looked at yet
pad_mark:       db 0                        ; the marked item: a line, PLAY (pad_n) or BACK
pad_k:          db 0                        ; the keys' row
pad_nr05:       db 0                        ; NextREG $05 as the menu found it, put back at its end
pad_io:         db 0                        ; joystick 1 in I/O mode: never read
pad_rows:       ds MENU_LINES_MAX + 2       ; each item's row

ci_magic:       db "NXK2"
ci_dir:         db "/nxc/_cache/"
ci_key_ext:     db ".KEY",0
ci_nex_ext:     db ".NEX",0
ci_state:       db 0                        ; 0 not begun, 1 reading, 2 over
        db      "NXQ1"
ci_end:
ci_size         equ ci_end - ci_start
; Not read from the file: the page's memory after the part.
ci_name         equ ci_end                  ; 4
ci_crc          equ ci_end + 4              ; 4
ci_left         equ ci_end + 8              ; 4
ci_tmp          equ ci_end + 12             ; 4
ci_n            equ ci_end + 16             ; 2
ci_k            equ ci_end + 18             ; 2: the 4K of the .nex being read
ci_kc           equ ci_end + 20             ; 2: where the .KEY's own CRC is
ci_np           equ ci_end + 22             ; 2: the 4K piece the picture pack's 256 bytes start in (ci_nbat)
ci_no           equ ci_end + 24             ; 2: and their offset there
ci_nbon         equ ci_end + 26             ; there are such bytes
        assert  ci_end + 27 <= CI_T0, "the cache check's part runs into its tables"
        assert  CI_PATH + 32 <= CI_AT + $2000, "the cache check's buffers run out of its page"
        display "cache check part: ", /d, ci_size
        ent

; ============================================= the patching look, read at ENTER into a page of its own
; While the build runs, the game's loading screen stays in the middle, the border around it is black,
; and hardware sprites lie over the border (NextReg $15 bits 0 and 1; with its bit 5 clear there is no
; clip window over the border): 64 dots round a ring, (16,16) to (304,240), 1,024 long clockwise
; from its top left, one every 16, red, orange, yellow, green, cyan, blue and magenta in turn, the
; last back at the start, 7x7 and cream; Fogjaw, the studio's mascot, 32x16 in two sprites, going
; round it and eating them, his jaw open, half shut, shut, half shut, so that each dot gets a bite,
; turned or mirrored on each side to face the way he goes; and behind him the word PaTcHiNg (then
; pAtChInG) in the menu's font, lime and cream in turn, turning the corners with him. His place is the
; build's progress: the length of the file written against the length it will have (OUT1's, less
; 16K for each bank packing leaves out; the plain .nex's or the .z80's), at each other call to
; NextZXOS half again of the way to where the next write will put him, never back; the last dot
; eaten when the file is closed. A start from the build cache, which writes no file, goes round once
; at its end, quickly. look_end runs lk_go from after_os, at each call to NextZXOS while the build's
; pages are in, and from finish, where the sprites are hidden, NextReg $15 put back and this page
; given back. The palette is not touched: the default sprite palette's index is its colour, RRRGGGBB,
; and see-through is whatever NextReg $4B says.
LK_AT           equ WORK                    ; run from its page at 0x6000 (look_end)
LK_RING         equ 1024
LK_LIME         equ $DC
LK_CREAM        equ $FF
LK_WAIT         equ 1400                    ; about 1.3 ms at 28 MHz, for each 32 of the quick lap (about 0.1 s)
SPR_SLOT        equ $303B
SPR_ATTR        equ $57
SPR_PATT        equ $5B
NR_SPRITES      equ $15
NR_SPR_TRANS    equ $4B
P_LAST          equ 7                       ; patterns: the seven dots' colours, the last dot,
P_JAW           equ 8                       ; Fogjaw's three frames, each its trail half then its face half,
P_LETTER        equ 14                      ; the sixteen letters in lime, then in cream
S_TAIL          equ 64                      ; sprites: the dots 0-63, the tail's eight letters, then Fogjaw's
S_JAW           equ 72                      ; two halves, on top
lk_stub_at      equ fix_label               ; in the 8K, free after the menu: where this page is given back
        disp    LK_AT
look_start:
        jp      lk_go
        jp      lk_init
        jp      lk_quit

; Started by big_look as the build starts, from its own page at 0x6000: the page noted for look_end,
; the patterns made, every sprite hidden, then the dots and Fogjaw at the start.
lk_init:
        ld      a,NR_MMU3
        call    lk_nr_read
        ld      (look_page),a
        ld      a,NR_SPRITES
        call    lk_nr_read
        ld      (lk_nr15),a
        ld      a,NR_SPR_TRANS
        call    lk_nr_read
        ld      (lk_pal),a
        ld      a,(all_pages)               ; the letters from the menu's font, its page at 0x8000 for it
        ld      e,a
        ld      a,NR_MMU4
        call    nr_write
        ld      hl,lk_word
        ld      de,lk_glyphs
        ld      b,16
.g:     push    bc
        push    hl
        ld      l,(hl)
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      bc,MP_FONT - MP_AT + $8000 - 32 * 8
        add     hl,bc
        ld      bc,8
        ldir
        pop     hl
        inc     hl
        pop     bc
        djnz    .g
        ld      a,(page_list+1)
        ld      e,a
        ld      a,NR_MMU4
        call    nr_write
        xor     a                           ; the patterns, from 0
        ld      bc,SPR_SLOT
        out     (c),a
        ld      ix,lk_dot_cols              ; the dots: 3x3, the last 7x7
        ld      b,8
.d:     ld      h,(ix+0)
        inc     ix
        ld      de,$0703
        dec     b
        jr      nz,.ds
        ld      de,$0507
.ds:    inc     b
        push    bc
        call    lk_square
        pop     bc
        djnz    .d
        ld      hl,lk_art                   ; Fogjaw: two bits a pixel
        ld      de,6 * 64
.a:     ld      c,(hl)
        inc     hl
        ld      b,4
.p:     xor     a
        rl      c
        rla
        rl      c
        rla
        push    hl
        ld      hl,lk_pal
        add     a,l
        ld      l,a
        jr      nc,.pn
        inc     h
.pn:    ld      a,(hl)
        pop     hl
        out     (SPR_PATT),a
        djnz    .p
        dec     de
        ld      a,d
        or      e
        jr      nz,.a
        ld      a,LK_LIME                   ; the letters, lime then cream
        call    lk_letters
        ld      a,LK_CREAM
        call    lk_letters
        ld      a,(lk_nr15)                 ; sprites on, over the border, no clip window there, sprite
        and     $9c                         ; 127 on top; LoRes and the layers' order as they were
        or      3
        ld      e,a
        ld      a,NR_SPRITES
        call    nr_write
        xor     a                           ; the border black
        out     ($fe),a
        ld      hl,0
        ld      (lk_pos),hl
        call    lk_hide_all
        ld      (lk_armed),a                ; (A 0)
        ld      (lk_eaten),a
        ld      b,a                         ; each dot in its place
.dot:   ld      a,b
        inc     a
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl                       ; 16 x (n + 1)
        res     2,h                         ; 1,024 is the start
        push    bc
        call    lk_at
        pop     bc
        push    af
        ld      a,b
        inc     a
        ld      c,7                         ; its colour: (n + 1) mod 7, or the last
.m:     sub     c
        jr      nc,.m
        add     a,c
        ld      d,a
        ld      a,b
        cp      63
        ld      a,d
        jr      c,.nl
        ld      a,P_LAST
.nl:    or      $80
        ld      d,a
        ld      c,0
        pop     af
        call    lk_spr_c
        inc     b
        ld      a,b
        cp      64
        jr      c,.dot
        jp      lk_draw

; A 16x16 pattern: colour H on the square E wide from row and column D, see-through elsewhere.
lk_square:
        ld      a,(lk_pal)
        ld      l,a
        ld      c,SPR_PATT
        xor     a
.y:     push    af
        sub     d
        cp      e
        ld      b,16
        jr      nc,.edge                    ; a row outside it
        ld      b,d
.a:     out     (c),l
        djnz    .a
        ld      b,e
.c:     out     (c),h
        djnz    .c
        ld      a,16
        sub     d
        sub     e
        ld      b,a
.edge:  out     (c),l
        djnz    .edge
        pop     af
        inc     a
        cp      16
        jr      c,.y
        ret

; The sixteen letters' patterns in colour A: each 8x8 in the middle of its 16x16.
lk_letters:
        ld      h,a
        ld      a,(lk_pal)
        ld      l,a
        ld      c,SPR_PATT
        ld      ix,lk_glyphs
        ld      d,16
.l:     ld      b,64                        ; rows 0-3
.t:     out     (c),l
        djnz    .t
        ld      e,8                         ; rows 4-11, the glyph's in columns 4-11
.r:     ld      b,4
.a:     out     (c),l
        djnz    .a
        ld      a,(ix+0)
        inc     ix
        ld      b,8
.bit:   rla
        jr      c,.on
        out     (c),l
        djnz    .bit
        jr      .rd
.on:    out     (c),h
        djnz    .bit
.rd:    ld      b,4
.z:     out     (c),l
        djnz    .z
        dec     e
        jr      nz,.r
        ld      b,64                        ; rows 12-15
.u:     out     (c),l
        djnz    .u
        dec     d
        jr      nz,.l
        ret

; Every sprite hidden.
lk_hide_all:
        xor     a
        ld      bc,SPR_SLOT
        out     (c),a
        ld      b,a                         ; 128 x 4 bytes
.h:     out     (SPR_ATTR),a
        out     (SPR_ATTR),a
        djnz    .h
        ret

; NextReg A's value.
lk_nr_read:
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        in      a,(c)
        ret

; Sprite B: its top left HL, A, its flags C (mirrors and rotation), D its pattern with bit 7 for
; shown (0: hidden); lk_spr_c with HL, A its middle. Keeps BC, DE.
lk_spr_c:
        push    de
        ld      de,-8
        add     hl,de
        pop     de
        sub     8
lk_spr: push    bc
        push    af
        ld      a,b
        ld      bc,SPR_SLOT
        out     (c),a
        ld      a,l
        out     (SPR_ATTR),a
        pop     af
        out     (SPR_ATTR),a
        pop     bc
        ld      a,h
        and     1
        or      c
        out     (SPR_ATTR),a
        ld      a,d
        out     (SPR_ATTR),a
        ret

; The ring's point HL along (0 to 1,023, a corner on the side before it): HL its x, A its y, C its
; side, 0 the top, 1 the right, 2 the bottom, 3 the left.
lk_at:  ld      c,0
        ld      de,289
        or      a
        sbc     hl,de
        jr      nc,.r
        add     hl,de
        ld      de,16
        add     hl,de
        ld      a,16
        ret
.r:     inc     c
        ld      de,224
        or      a
        sbc     hl,de
        jr      nc,.b
        add     hl,de
        ld      a,l
        add     a,17
        ld      hl,304
        ret
.b:     inc     c
        ld      de,288
        or      a
        sbc     hl,de
        jr      nc,.l
        add     hl,de
        ex      de,hl
        ld      hl,303
        or      a
        sbc     hl,de
        ld      a,240
        ret
.l:     inc     c
        ld      a,239
        sub     l
        ld      hl,16
        ret

; Everything at the place lk_pos: the dots passed hidden, Fogjaw there, the word behind him; at
; 1,024, the lap done, none of them.
lk_draw:
        ld      hl,(lk_pos)                 ; dot n (from 1) is passed when 16n <= the place + 4
        ld      de,4
        add     hl,de
        ld      b,4
.s:     srl     h
        rr      l
        djnz    .s
        ld      a,l
        cp      65
        jr      c,.n
        ld      a,64
.n:     ld      c,a
        ld      a,(lk_eaten)
.e:     cp      c
        jr      nc,.ed
        ld      b,a                         ; dot n is sprite n - 1
        ld      d,0
        push    af
        call    lk_spr
        pop     af
        inc     a
        jr      .e
.ed:    ld      (lk_eaten),a
        ld      hl,(lk_pos)
        ld      de,LK_RING
        or      a
        sbc     hl,de
        jr      c,.on
        ld      b,S_TAIL                    ; the lap done: Fogjaw and the word gone
        ld      d,0
.off:   call    lk_spr
        inc     b
        ld      a,b
        cp      S_JAW + 2
        jr      c,.off
        ret
.on:    xor     a                           ; the word: letter k (0 the nearest) at the place - 22 - 10k
.t:     ld      (lk_k),a
        add     a,S_TAIL
        ld      b,a
        ld      a,(lk_k)
        ld      e,a
        add     a,a
        add     a,a
        add     a,e
        add     a,a
        add     a,22
        ld      e,a
        ld      d,0
        ld      hl,(lk_pos)
        or      a
        sbc     hl,de
        jr      c,.th                       ; not on the ring yet (D 0: hidden)
        call    lk_at
        push    af
        push    hl
        ld      hl,lk_lflags
        ld      e,c
        ld      d,0
        add     hl,de
        ld      c,(hl)
        ld      a,(lk_pos)                  ; lime or cream by k and the place, rippling
        rrca
        rrca
        rrca
        ld      e,a
        ld      a,(lk_k)
        add     a,e
        and     1
        rlca
        rlca
        rlca
        rlca
        ld      e,a
        ld      a,(lk_pos)                  ; the case by the place
        and     $20
        rrca
        rrca
        add     a,e
        ld      e,a
        ld      a,(lk_k)                    ; the word's last letter nearest him
        cpl
        and     7
        add     a,e
        add     a,P_LETTER + $80
        ld      d,a
        pop     hl
        pop     af
        call    lk_spr_c
        jr      .tn
.th:    call    lk_spr
.tn:    ld      a,(lk_k)
        inc     a
        cp      8
        jr      c,.t
        ld      hl,(lk_pos)                 ; Fogjaw: his jaw by his place, a bite for each 16
        ld      a,l
        rrca
        rrca
        and     3
        ld      e,a
        ld      d,0
        push    hl
        ld      hl,lk_jaws
        add     hl,de
        ld      a,(hl)
        add     a,a
        add     a,P_JAW + $80
        ld      (lk_pat),a
        pop     hl
        call    lk_at
        ld      (lk_x),hl
        ld      (lk_y),a
        ld      a,c                         ; his side's flags, then his trail's place and his face's
        add     a,a
        add     a,a
        add     a,c
        ld      e,a
        ld      d,0
        ld      hl,lk_jside
        add     hl,de
        ld      c,(hl)
        inc     hl
        ld      (lk_ptr),hl
        ld      a,(lk_pat)
        ld      d,a
        ld      b,S_JAW
        call    lk_half
        inc     d
        inc     b
        jp      lk_half

; Half of Fogjaw: sprite B, flags C, pattern D, at his place and the next two bytes at (lk_ptr).
lk_half:
        push    de
        ld      hl,(lk_ptr)
        ld      e,(hl)
        inc     hl
        ld      a,(hl)
        inc     hl
        ld      (lk_ptr),hl
        push    af
        ld      a,e
        rla
        sbc     a,a
        ld      d,a
        ld      hl,(lk_x)
        add     hl,de
        pop     af
        ld      e,a
        ld      a,(lk_y)
        add     a,e
        pop     de
        jp      lk_spr

; From look_end: from after_os, a step of the build; from finish (the pages out), the end. On its own
; stack in this page; BC and IX look_end keeps, HL and DE this. Nothing here uses the other registers
; or IY but the last steps (lk_stub), at the end.
lk_go:  ld      (lk_sp),sp
        ld      sp,lk_stack
        push    hl
        push    de
        ld      a,(mapped)
        or      a
        jr      z,lk_end
        call    lk_tick
        call    lk_pops
        ld      sp,(lk_sp)
        ld      a,1                         ; as after_os leaves them
        or      a
        ret
lk_pops:
        pop     hl                          ; (the return)
        pop     de
        ex      (sp),hl                     ; HL back, the return on the stack
        ret

; The end: a run that hands over finishes the lap first, quickly (a start from the cache); then every
; sprite hidden, NextReg $15 as it was, and this page given back from the 8K.
lk_end: ld      a,(handoff)
        or      a
        call    nz,lk_lap
        call    lk_pops
        ld      sp,(lk_sp)
; Its page wanted for the build (mnx_set, a menu .nex's sets on a Next with no more): the same, at once.
lk_quit:
        call    lk_hide_all
        ld      a,(lk_nr15)
        ld      e,a
        ld      a,NR_SPRITES
        call    nr_write
        ld      hl,lk_stub
        ld      de,lk_stub_at
        ld      bc,lk_stub_end - lk_stub
        ldir
        jp      lk_stub_at

; The rest of the lap, 16 at a time, about 4 ms each.
lk_lap: ld      hl,(lk_pos)
        ld      de,LK_RING
        or      a
        sbc     hl,de
        ret     nc
.step:  ld      hl,(lk_pos)
        ld      de,32
        add     hl,de
        ld      de,LK_RING
        or      a
        sbc     hl,de
        jr      c,.in
        ld      hl,0
.in:    add     hl,de
        ld      (lk_pos),hl
        call    lk_draw
        ld      bc,LK_WAIT
.w:     dec     bc
        ld      a,b
        or      c
        jr      nz,.w
        jr      lk_lap

; Copied to the 8K and run there, on the caller's stack: this page out of 0x6000 (the caller's page there,
; as finish runs after unmap; big_call_a then puts back the page that was there), and given back.
lk_stub:
        ld      a,(mmu3)
        ld      e,a
        ld      a,NR_MMU3
        call    nr_write
        ld      a,(look_page)
        ld      e,a
        ld      d,0
        ld      hl,BANK_FREE
        call    ide_bank
        xor     a
        ld      (look_page),a
        inc     a
        ret
lk_stub_end:
        assert  lk_stub_end - lk_stub <= FIX_LABEL_MAX + COLOURS_LABEL_MAX + 2, "the look's last steps run out of the labels' room"

; A step of the build (after_os): where the file written so far puts Fogjaw.
lk_tick:
        ld      a,(oh)
        or      a
        jr      nz,.open
        ld      a,(lk_armed)
        or      a
        ret     z                           ; no file made yet
        ld      hl,LK_RING                  ; the file closed: the lap done
        jr      lk_to
.open:  ld      a,(lk_armed)
        or      a
        jr      nz,.armed
        call    lk_arm
        ret     nc
.armed: ld      hl,out_len                  ; written since the last step?
        ld      de,lk_len
        ld      b,4
.c:     ld      a,(de)
        cp      (hl)
        jr      nz,.w
        inc     hl
        inc     de
        djnz    .c
        ld      hl,(lk_next)                ; no: half again of the way to the next write's place
        ld      de,(lk_pos)
        or      a
        sbc     hl,de
        ret     c
        srl     h
        rr      l
        add     hl,de
        jr      lk_to
.w:     ld      hl,(out_len)                ; yes: that write's length the next one's, at most 16K,
        ld      de,(lk_len)
        or      a
        sbc     hl,de
        ld      a,h
        or      l
        jr      z,.big
        push    hl
        ld      de,16385
        or      a
        sbc     hl,de
        pop     hl
        jr      c,.st
.big:   ld      hl,16384
.st:    ld      (lk_step),hl
        call    lk_mark                     ; and this one's place
lk_to:  ld      de,(lk_pos)                 ; HL: a place, taken only when it is further on
        or      a
        sbc     hl,de
        ret     c
        ret     z
        add     hl,de
        ld      (lk_pos),hl
        jp      lk_draw

; out_len noted, the next write's place worked out; HL its own.
lk_mark:
        ld      hl,out_len
        ld      de,lk_len
        ld      bc,4
        ldir
        ld      hl,lk_len
        ld      de,lk_n
        ld      bc,4
        ldir
        ld      de,(lk_step)
        ld      hl,(lk_n)
        add     hl,de
        ld      (lk_n),hl
        jr      nc,.nc
        ld      hl,(lk_n+2)
        inc     hl
        ld      (lk_n+2),hl
.nc:    call    lk_frac
        ld      (lk_next),hl
        ld      hl,lk_len
        ld      de,lk_n
        ld      bc,4
        ldir
                                            ; on into lk_frac
; lk_n's place on the ring against lk_total: HL, 0 to 1,023.
lk_frac:
        call    lk_less
        ld      hl,1023
        ret     nc
        ld      hl,0
        ld      a,10
.bit:   push    af
        add     hl,hl
        push    hl
        ld      hl,lk_n
        sla     (hl)
        inc     hl
        rl      (hl)
        inc     hl
        rl      (hl)
        inc     hl
        rl      (hl)
        call    lk_less
        jr      c,.lt
        ld      hl,lk_n
        ld      de,lk_total
        ld      b,4
        or      a
.s:     ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .s
        pop     hl
        inc     hl
        jr      .nx
.lt:    pop     hl
.nx:    pop     af
        dec     a
        jr      nz,.bit
        ret

; Carry when lk_n is below lk_total.
lk_less:
        ld      hl,lk_n
        ld      de,lk_total
        ld      b,4
        or      a
.c:     ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        inc     hl
        inc     de
        djnz    .c
        ret

; The file just made (create_out's call to NextZXOS): the length it will have. NC when the I/O page
; is not in, to try again at the next step.
lk_arm: ld      a,NR_MMU5
        call    lk_nr_read
        ld      hl,page_list+2
        cp      (hl)
        jr      z,.in
        or      a
        ret
.in:    ld      hl,(out_name)
        ld      de,z80_out_name
        or      a
        sbc     hl,de
        jr      z,.z80
        ld      a,(ver_original)
        or      a
        jr      nz,.plain
        ld      hl,want+4                   ; NexClash's .nex: OUT1's length,
        ld      de,lk_total
        ld      bc,4
        ldir
        ld      (lk_sp2),sp                 ; less 16K for each bank packing leaves out (pk_count, on the
        ld      sp,(lk_sp)                  ; 8K's stack, as the packed part's page goes where this is)
        ld      ix,PK_AT+21
        call    pak_call
        ld      sp,(lk_sp2)
        or      a
        jr      z,.set
        ld      b,a
        ld      a,(HDR+9)
        sub     b
        jr      c,.set
        ld      c,a                         ; x 16K: bits 0-1 into byte 1, the rest into byte 2
        and     3
        rrca
        rrca
        ld      e,a
        ld      a,c
        srl     a
        srl     a
        ld      d,a
        ld      hl,lk_total+1
        ld      a,(hl)
        sub     e
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,d
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,0
        ld      (hl),a
        jr      .set
.plain: ld      a,(HDR+9)                   ; the plain .nex: its header and its banks
        ld      c,a
        and     3
        rrca
        rrca
        add     a,2
        ld      (lk_total+1),a
        ld      a,c
        srl     a
        srl     a
        ld      (lk_total+2),a
        xor     a
        ld      (lk_total),a
        ld      (lk_total+3),a
        jr      .set
.z80:   ld      hl,lk_z48                   ; the .z80: its header and its pages, three or eight
        ld      a,(z80_128)
        or      a
        jr      z,.z
        ld      hl,lk_z128
.z:     ld      de,lk_total
        ld      bc,4
        ldir
.set:   ld      a,1
        ld      (lk_armed),a
        ld      hl,16384
        ld      (lk_step),hl
        call    lk_mark
        scf
        ret

lk_z48:         dd 3 * (BANK_SIZE + 3) + 87
lk_z128:        dd 8 * (BANK_SIZE + 3) + 87
lk_pal:         db 0, LK_LIME, LK_CREAM     ; see-through (NextReg $4B's), lime, cream
lk_dot_cols:    db $E0, $F0, $FC, $1C, $1F, $13, $E7, LK_CREAM ; red, orange, yellow, green, cyan, blue,
                                            ; magenta ($E3 is see-through), the last
lk_word:        db "PaTcHiNgpAtChInG"
lk_jaws:        db 0, 1, 2, 1               ; open, half, shut, half
lk_jside:       db $00, -16, -8, 0, -8      ; each side: the flags, the trail's place, the face's
                db $02, -8, -16, -8, 0      ; down: turned clockwise
                db $08, 0, -8, -16, -8      ; along the bottom: mirrored
                db $0e, -8, 0, -8, -16      ; up: turned the other way
lk_lflags:      db $00, $02, $0c, $0e       ; the letters: upright, turned, upside down, turned back
; Fogjaw at 32x16, from the logo (assets/fogjaw/fogjaw-logo.png, as the owner's mock-up took it):
; open, half shut, shut, each its left half then its right, 16x16 at two bits a pixel (0 see-through,
; 1 lime, 2 cream), four pixels a byte, the first in the top bits.
lk_art:
                                            ; open, left half
        db      $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$05
        db      $00,$00,$00,$15,$00,$00,$10,$55,$00,$00,$05,$55,$00,$00,$00,$01
        db      $00,$15,$00,$15,$00,$00,$50,$55,$00,$01,$55,$55,$05,$05,$55,$55
        db      $01,$55,$55,$55,$00,$55,$41,$55,$00,$00,$05,$54,$00,$00,$00,$00
                                            ; open, right half
        db      $00,$40,$00,$00,$15,$54,$00,$00,$55,$55,$00,$00,$55,$55,$00,$00
        db      $55,$55,$54,$00,$55,$55,$54,$00,$55,$50,$55,$40,$55,$58,$15,$00
        db      $55,$55,$55,$40,$55,$55,$00,$00,$54,$00,$28,$28,$50,$28,$28,$28
        db      $54,$28,$28,$15,$55,$55,$55,$55,$15,$55,$55,$54,$01,$55,$55,$50
                                            ; half, left half
        db      $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$05
        db      $00,$00,$00,$15,$00,$00,$10,$55,$00,$00,$05,$55,$00,$00,$00,$01
        db      $00,$15,$00,$15,$00,$00,$50,$55,$00,$01,$55,$55,$05,$05,$55,$55
        db      $01,$55,$55,$55,$00,$55,$41,$55,$00,$00,$05,$54,$00,$00,$00,$00
                                            ; half, right half
        db      $00,$40,$00,$00,$15,$54,$00,$00,$55,$55,$00,$00,$55,$55,$00,$00
        db      $55,$55,$54,$00,$55,$55,$54,$00,$55,$50,$55,$40,$55,$58,$15,$00
        db      $55,$55,$55,$40,$55,$55,$00,$00,$54,$00,$28,$28,$50,$29,$55,$55
        db      $55,$55,$55,$55,$55,$55,$55,$54,$15,$55,$55,$40,$00,$00,$00,$00
                                            ; shut, left half
        db      $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$05
        db      $00,$00,$00,$15,$00,$00,$10,$55,$00,$00,$05,$55,$00,$00,$00,$01
        db      $00,$15,$00,$15,$00,$00,$50,$55,$00,$01,$55,$55,$05,$05,$55,$55
        db      $01,$55,$55,$55,$00,$55,$41,$55,$00,$00,$05,$54,$00,$00,$00,$00
                                            ; shut, right half
        db      $00,$40,$00,$00,$15,$54,$00,$00,$55,$55,$00,$00,$55,$55,$00,$00
        db      $55,$55,$54,$00,$55,$55,$54,$00,$55,$50,$55,$40,$55,$58,$15,$00
        db      $55,$55,$55,$40,$55,$55,$68,$A0,$55,$55,$55,$54,$55,$55,$55,$55
        db      $55,$55,$55,$54,$55,$55,$55,$50,$15,$55,$54,$00,$00,$00,$00,$00
        db      "NXQ1"
look_part_end:
look_size       equ look_part_end - look_start
; Not read from the file: the page's memory after the part.
lk_nr15         equ look_part_end           ; NextReg $15 as it was
lk_col          equ look_part_end + 1        ; (spare)
lk_armed        equ look_part_end + 2       ; the file's length to come is known
lk_eaten        equ look_part_end + 3       ; dots hidden
lk_y            equ look_part_end + 4
lk_pat          equ look_part_end + 5
lk_k            equ look_part_end + 6
lk_pos          equ look_part_end + 8       ; 2: Fogjaw's place, 0 to 1,024
lk_x            equ look_part_end + 10      ; 2
lk_ptr          equ look_part_end + 12      ; 2
lk_step         equ look_part_end + 14      ; 2: the last write's length, at most 16K
lk_next         equ look_part_end + 16      ; 2: where the next write would put him
lk_sp           equ look_part_end + 18      ; 2: the stack lk_go came in on
lk_sp2          equ look_part_end + 20      ; 2
lk_len          equ look_part_end + 24      ; 4: out_len at the last step
lk_n            equ look_part_end + 28      ; 4
lk_total        equ look_part_end + 32      ; 4: the file's length to come
lk_glyphs       equ look_part_end + 36      ; 128: PaTcHiNg, then pAtChInG
lk_stack        equ LK_AT + $2000           ; down from the page's end
        assert  lk_glyphs + 128 + 64 <= lk_stack, "the look's part runs into its stack"
        display "look part: ", /d, look_size, " (", /d, lk_glyphs + 128 - LK_AT, " with its variables) of 8192"
        ent

; ============================================ a picture pack beside the patch: the menu's check
; Read in at MP_HELP by nb_menu as the menu starts, before HLP1 is read there, and run on the 8K's
; stack with the key's page at 0x8000 for its buffers (pre_call), as nothing is in that page until the
; menu waits. The key, nxb=GAME_ID FITS CHOICE BANK:OFFSET, is in INF1's first TEXT_MAX bytes (spec,
; "INF1", a picture pack beside the patch). Without it in that shape, CHOICE naming a toggle the menu
; offers that changes only what is shown, and BANK:OFFSET within a 16K bank below 112, there is no
; pack: nothing changes. Otherwise the pack's absolute path is made from the patch's path as given
; (NB_KEPT, kept by menu_page before anything changed it): its folder as NextZXOS resolves it
; (F_GETCWD), then its name with its extension .nxb; the .nxb's first 512 bytes and its length are
; checked against the key; and the result goes into the menu's variables (mp_nb_*), with the path,
; then zeros, at NB_PATH when it passed, for the cache's part to write into the .nex after its CRC
; (c_pack).
PACK_AREA       equ 256                     ; the bytes at BANK:OFFSET
PACK_READ       equ TEXT_MAX                ; INF1's bytes the key is looked for in, as the menu's lines
NB_AT           equ MP_HELP
NB_KEPT         equ $C000 - PATH_SIZE       ; in the menu's page: the patch's path as given
NB_PATH         equ $C000 - PACK_AREA       ; and the pack's, once it passed, kept to the build
NB_INF          equ PRE_WORK                ; the key's page: INF1's first PACK_READ bytes
NB_HEAD         equ NB_INF + $100           ; the .nxb's first 512
NB_FULL         equ NB_HEAD + 512           ; the pack's path as it is made, on a page's start
NB_FULL_ROOM    equ $300
NB_STAT         equ NB_FULL + NB_FULL_ROOM  ; F_FSTAT's 11 bytes
nb_len          equ NB_STAT + 11            ; 2: INF1's bytes read
nb_choice       equ nb_len + 2              ; CHOICE
nb_bank         equ nb_len + 3              ; BANK
nb_off          equ nb_len + 4              ; 2: and OFFSET
nb_fh           equ nb_len + 6
nb_gid          equ nb_len + 7              ; 3: GAME_ID, its place in NB_INF and its length
nb_fit          equ nb_len + 10             ; 3: FITS, the same
nb_tmp          equ nb_len + 13             ; 4
        assert  PACK_READ <= NB_HEAD - NB_INF
        assert  low NB_FULL == 0 && nb_tmp + 4 <= PRE_WORK + $2000
        disp    NB_AT
nb_start:
        push    ix
        call    nb_body
        pop     ix
        ret

; What INF1 says of the menu's lines, for every patch, before the lines are counted: run from nb_menu, in the
; menu's page as any of its code is, so it costs the menu's part nothing. No pack's check is needed for it.
nb_names:
        xor     a
        ld      (no_main),a
        ld      hl,mp_ton                   ; and mp_tch after it
        ld      b,TON_SIZE + TOGGLES_MAX
.z:     ld      (hl),a
        inc     hl
        djnz    .z
        call    walk_begin
.i:     call    walk_next
        ret     z
        ld      de,magic_inf1
        call    tag_is
        jr      nz,.i
        call    read_text
        call    mp_ton_in
; INF1's main_line=none: no_main set (nb_names, before the lines are counted). Its value at HL, BC long
; (text_find: carry, cut off at what was read, is absent): exactly "none"; any other value is absent (the spec).
mp_main_line:
        ld      de,key_main_line
        call    text_find
        ret     c
main_line_none:
        ld      a,b
        or      a
        ret     nz
        ld      a,c
        cp      4
        ret     nz
        ld      de,str_none
.l:     ld      a,(de)
        or      a
        jr      z,.yes
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        jr      .l
.yes:   inc     a
        ld      (no_main),a
        ret
key_main_line:  db "main_line=",0
str_none:       db "none",0

; INF1's toggle_on_1 to toggle_on_4 (spec, "INF1"): each a name for the line of the toggle of that
; choice, at mp_ton + 17 x (N - 1), which then reads [ ON] with its set not chosen and [OFF] with it
; (menu.asm's MENU_TOGGLE_ON, mp_ton_line); empty without it, or with it empty. The description keeps
; the set's own name, as a .nex that carries its menu shows it (tools/nxc.py, on_labels False).
mp_ton_in:
        ld      de,mp_ton
        ld      a,'1'
.k:     ld      (mp_k_ton+10),a
        push    af
        push    de
        ld      de,mp_k_ton
        call    text_find
        pop     de
        jr      c,.n
        ld      a,b
        or      c
        jr      z,.n
        push    de
        ld      a,COLOURS_LABEL_MAX
        call    copy_text
        pop     de
.n:     ld      hl,COLOURS_LABEL_MAX + 1
        add     hl,de
        ex      de,hl
        pop     af
        inc     a
        cp      '5'
        jr      c,.k
        ret
mp_k_ton:       db "toggle_on_1=",0         ; the digit set for each

nb_body:
        call    walk_begin                  ; INF1's first PACK_READ bytes
.i:     call    walk_next
        ret     z
        ld      de,magic_inf1
        call    tag_is
        jr      nz,.i
        ld      bc,PACK_READ
        ld      hl,(blk_len+2)
        ld      a,h
        or      l
        jr      nz,.n
        ld      hl,(blk_len)
        or      a
        sbc     hl,bc
        jr      nc,.n
        ld      bc,(blk_len)
.n:     ld      (nb_len),bc
        ld      a,b
        or      c
        ret     z
        ld      hl,NB_INF
        call    read_patch
        ld      de,nb_k_nxb                 ; nxb=GAME_ID FITS CHOICE BANK:OFFSET
        call    nb_value
        ret     c
        ld      ix,nb_gid
        call    nb_word
        ret     c
        ld      ix,nb_fit
        call    nb_word
        ret     c
        ld      a,3                         ; CHOICE: 1 to 3 digits, then a space
        call    nb_dec
        ret     c
        ld      a,d
        or      a
        ret     nz
        ld      a,c
        or      a
        ret     z
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        dec     c
        ld      a,e
        ld      (nb_choice),a
        ld      a,3                         ; BANK:OFFSET, to the value's end
        call    nb_dec
        ret     c
        ld      a,d
        or      a
        ret     nz
        ld      a,e
        cp      112
        ret     nc
        ld      (nb_bank),a
        ld      a,c
        or      a
        ret     z
        ld      a,(hl)
        cp      ':'
        ret     nz
        inc     hl
        dec     c
        ld      a,5
        call    nb_dec
        ret     c
        ld      a,c
        or      a
        ret     nz
        ld      hl,BANK_SIZE - PACK_AREA
        or      a
        sbc     hl,de
        ret     c
        ld      (nb_off),de
        ld      a,(tg_count)                ; the first toggle the menu offers with that choice
        or      a
        ret     z
        ld      b,a
        ld      c,0
.t:     push    bc
        ld      a,c
        call    toggle_find
        pop     bc
        ld      a,(tagbuf+2)
        ld      hl,nb_choice
        cp      (hl)
        jr      z,.tf
        inc     c
        djnz    .t
        ret
.tf:    ld      a,(tagbuf+1)                ; and it changes only what is shown
        cp      KIND_TOGGLE
        ret     nz
        ld      a,c
        ld      (mp_nb_tg),a
        ld      a,(nb_bank)
        ld      (mp_nb_bank),a
        ld      hl,(nb_off)
        ld      (mp_nb_off),hl
        call    nb_check
        ld      a,h
        or      l
        jr      z,.ok
        ld      de,mp_nb_help               ; why not, as its line's help
.why:   ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.why
        ld      a,2
        ld      (mp_nb),a
        ret
.ok:    ld      hl,NB_FULL
        ld      de,NB_PATH
        ld      bc,PACK_AREA
        ldir
        ld      a,1
        ld      (mp_nb),a
        ret

; HL: why the pack is not right (its line's help), or 0 when it is, with its path at NB_FULL, then
; zeros to PACK_AREA.
nb_check:
        xor     a
        ld      (NB_FULL+1),a
        ld      de,NB_KEPT                  ; the patch's folder, as NextZXOS resolves it
        ld      hl,NB_FULL
        ld      a,$ff
        rst     $08
        db      F_GETCWD
        call    nb_os
        ld      hl,nb_h_missing
        ld      a,(NB_FULL+1)
        cp      ':'
        ret     nz
        ld      a,(NB_FULL+2)
        cp      '/'
        ret     nz
        ld      hl,NB_FULL                  ; its end
        ld      bc,NB_FULL_ROOM
        xor     a
        cpir
        jp      nz,.long
        dec     hl
        push    hl
        ld      hl,NB_KEPT                  ; the patch's name, to its last dot (all of it without one)
        call    name_in
        push    hl
        ld      bc,0
.dot:   ld      a,(hl)
        or      a
        jr      z,.dd
        cp      '.'
        jr      nz,.nd
        ld      b,h
        ld      c,l
.nd:    inc     hl
        jr      .dot
.dd:    ld      a,b
        or      c
        jr      nz,.st
        ld      b,h
        ld      c,l
.st:    ld      h,b
        ld      l,c
        pop     de                          ; the name's start
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l                         ; its stem's length
        pop     hl                          ; where it goes
        push    hl
        push    de
        ld      de,4 - NB_FULL              ; the folder, the stem and .nxb: at most PACK_AREA - 1
        add     hl,de
        add     hl,bc
        ld      a,h
        pop     hl
        pop     de
        or      a
        jp      nz,.long
        ld      a,b
        or      c
        jr      z,.ext
        ldir
.ext:   ld      hl,nb_ext
        ld      bc,5
        ldir
.zero:  ld      a,d                         ; zeros to PACK_AREA
        cp      high (NB_FULL + PACK_AREA)
        jr      z,.open
        xor     a
        ld      (de),a
        inc     de
        jr      .zero
.open:  ld      a,'*'
        ld      hl,NB_FULL
        ld      b,FA_READ
        rst     $08
        db      F_OPEN
        call    nb_os
        ld      hl,nb_h_missing
        ret     c
        ld      (nb_fh),a
        ld      hl,NB_STAT
        rst     $08
        db      F_FSTAT
        call    nb_os
        ld      bc,0
        jr      c,.shut
        ld      a,(nb_fh)
        ld      hl,NB_HEAD
        ld      bc,512
        rst     $08
        db      F_READ
        call    nb_os
        jr      nc,.shut
        ld      bc,0
.shut:  push    bc
        ld      a,(nb_fh)
        rst     $08
        db      F_CLOSE
        call    nb_os
        pop     bc
        ld      a,b                         ; all 512 read
        cp      high 512
        jp      nz,.dmg
        ld      a,c
        or      a
        jp      nz,.dmg
        ld      hl,NB_HEAD                  ; its magic, its header's and entries' sizes, its CRC,
        ld      de,nb_magic                 ; its length the file's
        call    same_tag
        jp      nz,.dmg
        ld      hl,(NB_HEAD+6)
        ld      de,512
        or      a
        sbc     hl,de
        jp      nz,.dmg
        ld      hl,(NB_HEAD+14)
        ld      de,16
        sbc     hl,de
        jp      nz,.dmg
        ld      ix,NB_HEAD
        ld      bc,508
        call    nb_crc
        ld      (nb_tmp),hl
        ld      (nb_tmp+2),de
        ld      hl,nb_tmp
        ld      de,NB_HEAD+508
        call    same_tag
        jp      nz,.dmg
        ld      hl,NB_HEAD+8
        ld      de,NB_STAT+7
        call    same_tag
        jp      nz,.dmg
        ld      a,(NB_HEAD+4)               ; for this loader: major version 1,
        cp      1
        jp      nz,.other
        ld      hl,NB_HEAD+24               ; the Next among its machines,
        ld      bc,64
        xor     a
        cpir
        jp      nz,.other
        ld      hl,NB_HEAD+24
.el:    ld      de,nb_machine
.mc:    ld      a,(de)
        or      a
        jr      z,.me
        cp      (hl)
        jr      nz,.sk
        inc     hl
        inc     de
        jr      .mc
.me:    ld      a,(hl)
        or      a
        jr      z,.mok
        cp      ','
        jr      z,.mok
.sk:    ld      a,(hl)
        or      a
        jp      z,.other
        inc     hl
        cp      ','
        jr      nz,.sk
        jr      .el
.mok:   ld      ix,nb_gid                   ; and the game and the pictures the key's (the codec is
        ld      hl,NB_HEAD+88               ; the game's to check: FITS changes with it)
        ld      a,128
        call    nb_same
        jp      nz,.other
        ld      ix,nb_fit
        ld      hl,NB_HEAD+216
        ld      a,64
        call    nb_same
        jp      nz,.other
        ld      hl,0
        ret
.long:  ld      hl,nb_h_long
        ret
.dmg:   ld      hl,nb_h_damaged
        ret
.other: ld      hl,nb_h_other
        ret

; A word of the value at HL, C bytes left, ended by a space: its place and length at IX, HL and C past
; the space. Carry if it is empty or no space ends it.
nb_word:
        ld      (ix+0),l
        ld      (ix+1),h
        ld      b,0
.w:     ld      a,c
        or      a
        scf
        ret     z
        ld      a,(hl)
        inc     hl
        dec     c
        cp      ' '
        jr      z,.sp
        inc     b
        jr      .w
.sp:    ld      a,b
        ld      (ix+2),a
        or      a
        ret     nz
        scf
        ret

; Z when the word at IX (nb_word's) is the text in the field at HL, of A bytes: shorter than the
; field, and followed there by a zero.
nb_same:
        ex      de,hl                       ; DE the field
        ld      c,(ix+2)
        dec     a
        cp      c
        jr      c,.no
        ld      l,(ix+0)
        ld      h,(ix+1)
        ld      b,c
        inc     b
.c:     dec     b
        jr      z,.end
        ld      a,(de)
        or      a
        jr      z,.no
        cp      (hl)
        jr      nz,.no
        inc     hl
        inc     de
        jr      .c
.end:   ld      a,(de)
        or      a
        ret
.no:    ld      a,1
        or      a
        ret

; INF1's value for the key at DE, its key and '=' zero-terminated: HL at it, C its length, B 0. Carry
; when there is no such line in the bytes read, it is cut off by them, or it is 256 or more long.
nb_value:
        ld      hl,NB_INF
        ld      bc,(nb_len)
.line:  ld      a,b
        or      c
        scf
        ret     z
        push    de
.cmp:   ld      a,(de)
        or      a
        jr      z,.match
        ld      a,b
        or      c
        jr      z,.absent
        ld      a,(de)
        cp      (hl)
        jr      nz,.other
        inc     hl
        dec     bc
        inc     de
        jr      .cmp
.absent:
        pop     de
        scf
        ret
.other: pop     de
.skip:  ld      a,b
        or      c
        scf
        ret     z
        ld      a,(hl)
        inc     hl
        dec     bc
        cp      10
        jr      nz,.skip
        jr      .line
.match: pop     de
        push    hl
        ld      de,0
.value: ld      a,b
        or      c
        jr      z,.cut
        ld      a,(hl)
        cp      10
        jr      z,.found
        inc     hl
        inc     de
        dec     bc
        jr      .value
.cut:   pop     hl
        scf
        ret
.found: pop     hl
        ld      b,d
        ld      c,e
        ld      a,b
        or      a
        ret     z
        scf
        ret

; DE: the decimal number at HL, of 1 to A digits, ending at the value's end (C bytes left) or at
; anything not a digit; HL and C past it. Carry: no digit, more than A, or past 65535.
nb_dec: ld      b,a
        ld      de,0
        ld      a,c
        or      a
        scf
        ret     z
        ld      a,(hl)
        sub     '0'
        cp      10
        ccf
        ret     c
.d:     ld      a,c
        or      a
        ret     z
        ld      a,(hl)
        sub     '0'
        cp      10
        jr      nc,.end
        inc     b
        dec     b
        scf
        ret     z
        dec     b
        push    hl
        push    af
        ld      h,d
        ld      l,e
        add     hl,hl
        jr      c,.ov
        add     hl,hl
        jr      c,.ov
        add     hl,de
        jr      c,.ov
        add     hl,hl
        jr      c,.ov
        pop     af
        ld      e,a
        ld      d,0
        add     hl,de
        ex      de,hl
        pop     hl
        ret     c
        inc     hl
        dec     c
        jr      .d
.ov:    pop     af
        pop     hl
        scf
        ret
.end:   or      a
        ret

; DE:HL the CRC-32 of BC bytes at IX, zlib's.
nb_crc: ld      hl,$ffff
        ld      d,h
        ld      e,l
.b:     ld      a,(ix+0)
        inc     ix
        xor     l
        ld      l,a
        push    bc
        ld      b,8
.r:     srl     d
        rr      e
        rr      h
        rr      l
        jr      nc,.n
        ld      a,d
        xor     $ed
        ld      d,a
        ld      a,e
        xor     $b8
        ld      e,a
        ld      a,h
        xor     $83
        ld      h,a
        ld      a,l
        xor     $20
        ld      l,a
.n:     djnz    .r
        pop     bc
        dec     bc
        ld      a,b
        or      c
        jr      nz,.b
        ld      a,l
        cpl
        ld      l,a
        ld      a,h
        cpl
        ld      h,a
        ld      a,e
        cpl
        ld      e,a
        ld      a,d
        cpl
        ld      d,a
        ret

nb_os:  push    af
        call    after_os
        pop     af
        ret

nb_k_nxb:       db "nxb=",0
nb_magic:       db "NXBP"
nb_machine:     db "spectrum-next",0
nb_ext:         db ".nxb",0
nb_h_missing:   db "Needs its .nxb beside the patch",0
nb_h_damaged:   db "Its .nxb pack is damaged",0
nb_h_other:     db "The .nxb is for another build",0
nb_h_long:      db "The path to its .nxb is too long",0
        db      "NXQ1"
nb_end:
nb_size         equ nb_end - nb_start
        assert  nb_end <= NB_PATH, "the pack's check runs into the path it keeps"
        display "pack check part: ", /d, nb_size, " of ", /d, NB_PATH - NB_AT
        ent

; ================================== a packed file made a plain tape (an experiment): UNP1
; Read into a page of its own at 0x6000 by a tape's first part (unpack), for a target of KIND_FILE. The
; recipe, decoded, is in the table's first page: the work pages it asks for are allocated, parts of the
; player's file and the patch's own code put into them, that code called with them as 0x4000-0xFFFF, and
; what it leaves written as unp_name, which is then open as the game. tools/unpack_step.py has the
; layout, and refuses, when a patch is made, any code that does more than compute in its own pages; the
; keyed check has passed, so what is here is what was made. Its bounds are checked again all the same.
; The pages are this part's own until the end, so every error goes through u_fail, which frees them.
UNP_AT          equ WORK
U_REC           equ $8000                   ; the recipe, in the second page's place
U_PAGE          equ $A000                   ; a work page, in the third's
U_PAGES_MAX     equ 24
U_TRAMP         equ smallbuf                ; what must run while the whole of 0x4000-0xFFFF is the patch's

        disp    UNP_AT
unp_start:
        ld      hl,(tap_len)
        ld      (u_len),hl
        call    map_u5.keep                 ; (what the third place has, put back at the end)
        ld      hl,(game_a_file)            ; never the player's own file, if it has the name made here
        ld      de,unp_name+5
        call    same_name
        ld      de,msg_u_name
        jp      z,u_fail
        ld      hl,(t_base)
        ld      e,(hl)
        ld      a,NR_MMU4
        call    nr_write
        ld      hl,(u_len)
        ld      de,$2001
        or      a
        sbc     hl,de
        jp      nc,u_bad
        ld      hl,U_REC
        ld      a,(hl)
        inc     hl
        dec     a                           ; the one method there is
        ld      de,msg_u_new
        jp      nz,u_fail
        ld      a,(hl)
        inc     hl
        ld      (u_want),a
        dec     a
        cp      U_PAGES_MAX
        jp      nc,u_bad
        push    hl
.alloc: ld      hl,BANK_ALLOC               ; the work pages, each all zeros
        call    ide_bank
        ld      a,e
        ld      de,msg_u_ram
        jp      nc,u_fail_os
        ld      hl,u_count
        ld      e,(hl)
        inc     (hl)
        ld      d,0
        ld      hl,u_pages
        add     hl,de
        ld      (hl),a
        call    map_u5.a
        ld      hl,U_PAGE
        ld      de,U_PAGE+1
        ld      bc,$1fff
        ld      (hl),l
        ldir
        ld      a,(u_want)
        ld      hl,u_count
        cp      (hl)
        jr      nz,.alloc
        pop     hl

        ld      a,(hl)                      ; placements: bytes of the player's file
        inc     hl
        or      a
        jr      z,.placed
.place: push    af
        ld      e,(hl)                      ; where in the file
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,0
        push    hl
        ld      l,b
        ld      a,(gh)
        rst     $08
        db      F_SEEK
        di
        pop     hl
        jp      c,u_game
        ld      c,(hl)                      ; the length comes before the page and offset here
        inc     hl
        ld      b,(hl)
        inc     hl
        call    u_span
        push    hl
        push    bc
        ex      de,hl
        ld      a,(gh)
        rst     $08
        db      F_READ
        di
        pop     de
        pop     hl
        jp      c,u_game
        ld      a,b
        cp      d
        jp      nz,u_game
        ld      a,c
        cp      e
        jp      nz,u_game
        pop     af
        dec     a
        jr      nz,.place
.placed:
        ld      a,(hl)                      ; pieces: the patch's own bytes
        inc     hl
        or      a
        jr      z,.pieced
.piece: push    af
        call    u_span_n
        ldir
        pop     af
        dec     a
        jr      nz,.piece
.pieced:
        call    map_u5.back                 ; (no work page mapped twice during a run)
        ld      a,(hl)                      ; runs
        inc     hl
        or      a
        jr      z,.ran
.run:   push    af
        push    hl
        ld      hl,u_tramp                  ; (the small buffer may have been used since)
        ld      de,U_TRAMP
        ld      bc,u_tramp_end - u_tramp
        ldir
        ld      a,NR_MMU2 - 1               ; what is mapped now, for after
        ld      hl,ut_old+UT
.old:   inc     a
        push    af
        call    u_nr_read
        ld      (hl),a
        inc     hl
        pop     af
        cp      NR_MMU2 + 5
        jr      nz,.old
        pop     hl
        ld      de,ut_new+UT
        ld      b,6
.new:   ld      a,(hl)
        inc     hl
        inc     a
        jr      z,.none
        dec     a
        push    hl
        call    u_page
        pop     hl
        jr      .put
.none:  dec     a                           ; 255: that 8K left as it is
.put:   ld      (de),a
        inc     de
        djnz    .new
        ld      bc,8                        ; AF, BC, DE, HL
        ldir
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      a,d
        cp      $40
        jp      c,u_bad
        ld      (ut_call+UT+1),de
        push    hl
        call    ut_go+UT
        pop     hl
        pop     af
        dec     a
        jr      nz,.run
.ran:
        push    hl                          ; the plain tape: its name the game's from here, where it
        ld      hl,unp_name                 ; outlasts this page
        ld      de,game_a
        ld      bc,UNP_NAME_SIZE
        ldir
        ld      a,'$'
        ld      b,FA_CREATE
        ld      hl,game_a
        rst     $08
        db      F_OPEN
        di
        jp      c,u_write
        ld      (oh),a
        ld      hl,game_a                   ; finish closes and deletes it if this stops
        ld      (out_name),hl
        ld      hl,0
        ld      (gsize),hl
        ld      (gsize+2),hl
        pop     hl
        ld      a,(hl)
        inc     hl
        or      a
        jp      z,u_bad
.out:   push    af
        call    u_span_n
        push    de                          ; (HL past it in the recipe; DE the bytes, BC how many)
        ex      (sp),hl                     ; HL the bytes; the recipe kept
        push    hl
        push    bc
        ld      (u_word),bc
        ld      hl,u_word
        ld      bc,2
        call    u_put
        pop     bc
        pop     hl
        call    u_put
        pop     hl
        pop     af
        dec     a
        jr      nz,.out
        ld      de,(u_len)                  ; and nothing after them
        ld      a,d
        or      $80
        ld      d,a
        ld      a,h
        cp      d
        jp      nz,u_bad
        ld      a,l
        cp      e
        jp      nz,u_bad
        ld      a,(oh)
        rst     $08
        db      F_CLOSE
        di
        jp      c,u_write
        xor     a
        ld      (oh),a
        ld      h,a
        ld      l,a
        ld      (out_name),hl
        ld      a,KIND_MADE
        ld      (game_kind),a
        ld      hl,gh
        call    close_at
        ld      a,'$'
        ld      b,FA_READ
        ld      hl,game_a
        rst     $08
        db      F_OPEN
        di
        jp      c,u_write
        ld      (gh),a
; The pages freed, and the two places as they were.
u_end:  call    map_u5.back
.free:  ld      hl,u_count
        ld      a,(hl)
        or      a
        jr      z,.freed
        dec     (hl)
        ld      e,(hl)
        ld      d,0
        ld      hl,u_pages
        add     hl,de
        ld      e,(hl)
        ld      hl,BANK_FREE
        call    ide_bank
        di
        jr      .free
.freed: ld      a,(page_list+1)
        ld      e,a
        ld      a,NR_MMU4
        jp      nr_write

u_game: ld      de,msg_u_game
        jr      u_fail
u_write:
        ld      de,msg_u_write
        jr      u_fail
u_bad:  ld      de,msg_u_bad
; The message at DE, kept where it outlasts this page; the pages freed first.
u_fail_os:
u_fail: di
        ex      de,hl
        ld      de,smallbuf + 128
        ld      bc,32
        ldir
        call    u_end
        ld      hl,smallbuf + 128
        jp      fail_hl

; A the work page of index A, which must be one there is. Keeps BC, DE.
u_page: ld      hl,u_count
        cp      (hl)
        jp      nc,u_bad
        ld      hl,u_pages
        add     a,l
        ld      l,a
        ld      a,(hl)
        ret

; From the recipe at HL: a page and offset, and a length in BC already (u_span) or next (u_span_n);
; DE the address, with the page mapped there. 1 to 8,192 bytes, all within the page. Keeps BC (u_span).
u_span_n:
        push    hl
        inc     hl
        inc     hl
        inc     hl
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        pop     hl
        call    u_span
        inc     hl
        inc     hl
        ret
u_span: ld      a,(hl)
        inc     hl
        push    hl
        push    bc
        call    u_page
        call    map_u5.a
        pop     bc
        pop     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      a,b
        or      c
        jp      z,u_bad
        push    hl
        ld      hl,$2000
        or      a
        sbc     hl,de
        jp      c,u_bad
        sbc     hl,bc
        jp      c,u_bad
        pop     hl
        ld      a,d
        or      high U_PAGE
        ld      d,a
        ret

; BC bytes at HL into the plain tape, added to the game's length.
u_put:  push    bc
        ld      a,(oh)
        rst     $08
        db      F_WRITE
        di
        pop     de
        jp      c,u_write
        ld      a,b
        cp      d
        jp      nz,u_write
        ld      a,c
        cp      e
        jp      nz,u_write
        ld      hl,(gsize)
        add     hl,bc
        ld      (gsize),hl
        ret     nc
        ld      hl,(gsize+2)
        inc     hl
        ld      (gsize+2),hl
        ret

; A = the NextREG A. (The command's own nr_read is gone after the menu.)
u_nr_read:
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        in      a,(c)
        ret

; The third place: page A in it (.a); what it has noted (.keep) and put back (.back).
map_u5:
.keep:  ld      a,NR_MMU5
        call    u_nr_read
        ld      (u_mmu5),a
        ret
.back:  ld      a,(u_mmu5)
.a:     ld      e,a
        ld      a,NR_MMU5
        jp      nr_write

; Copied to the small buffer and run there: the pages in, the registers, the call, the pages back.
UT              equ U_TRAMP - u_tramp       ; from where a label here is, to where it runs
u_tramp:
ut_go:  ld      hl,ut_new+UT
        call    ut_map+UT
        ld      hl,(ut_regs+UT)
        push    hl
        pop     af
        ld      bc,(ut_regs+2+UT)
        ld      de,(ut_regs+4+UT)
        ld      hl,(ut_regs+6+UT)
ut_call:
        call    0
ut_back:
        ld      hl,ut_old+UT
ut_map: ld      a,NR_MMU2
.s:     ld      e,(hl)
        inc     hl
        inc     e
        jr      z,.skip
        dec     e
        push    af
        call    nr_write
        pop     af
.skip:  inc     a
        cp      NR_MMU2 + 6
        jr      nz,.s
        ret
ut_new: ds      6
ut_regs:
        ds      8
ut_old: ds      6
u_tramp_end:
        assert  u_tramp_end - u_tramp <= 128

unp_name:       db "/tmp/NXCUNP.TAP",0
UNP_NAME_SIZE   equ $ - unp_name
msg_u_name:     db "Rename the game file: NXCUNP.TA", 'P' | $80
msg_u_new:      db "Unpacker too new for this loade", 'r' | $80
msg_u_ram:      db "Needs more free RAM to unpac", 'k' | $80
msg_u_game:     db "Game file is damage", 'd' | $80
msg_u_write:    db "Cannot write to /tm", 'p' | $80
msg_u_bad:      db "Patch damaged: get it agai", 'n' | $80
        ds      32                          ; (each is copied as 32 bytes)
u_len:          dw 0
u_want:         db 0
u_count:        db 0
u_word:         dw 0
u_mmu5:         db 0
        align   32
u_pages:        ds U_PAGES_MAX
        db      "NXQ1"
unp_end:
unp_size        equ unp_end - unp_start
        assert  high u_pages == high (u_pages + U_PAGES_MAX - 1)
        display "unpack part: ", /d, unp_size
        ent
FILE_CIDLE_AT   equ FILE_PAKSTUB_AT + PAKSTUB_LEN + 4
FILE_LOOK_AT    equ FILE_CIDLE_AT + ci_size
FILE_NXB_AT     equ FILE_LOOK_AT + look_size
FILE_UNP_AT     equ FILE_NXB_AT + nb_size
FILE_PAK_AT     equ FILE_CACHE_AT + cache_size
FILE_PAKSTUB_AT equ FILE_PAK_AT + pak_size

; The highest the code reaches, whichever part is in: the overlay's end, or the longest tape part's.
        if      tape1_size > tape2_size
TAPE_MOST_A     equ tape1_size
        else
TAPE_MOST_A     equ tape2_size
        endif
        if      TAPE_MOST_A > tape3_size
TAPE_MOST       equ TAPE_MOST_A
        else
TAPE_MOST       equ tape3_size
        endif
        if      z80_part_at + TAPE_MOST > ov_start_at + ov_size
code_end        equ z80_part_at + TAPE_MOST
        else
code_end        equ ov_start_at + ov_size
        endif
