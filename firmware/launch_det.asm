; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; Part 10, NXD1, run at 0x6000 (slot A, part_call): what the launcher's banks have no room for. Favourites and
; recently played (c:/nxc/_games/FAVS.TXT and RECENT.TXT: read once at the open, written whole and swapped in at each
; change), the views of them, and the lines of the detail card (I) and of the credits page (C), which the pager in
; bank 0 (page_show) draws from det_page. tools/nxc_launcher.py is the reference: read_list, favs_bytes,
; recent_bytes, played, view_games, detail_lines and credits. Its own variables and buffers are in this page, after
; the code; a part's page stays read in while the launcher runs, so they keep their values from one call to the next.
;
; Nothing here maps 0x6000, where it runs: a game's line is read with its text page at 0x4000 (MMU2), and the card's
; values with the value page there, each put back to BASIC_MMU2 before any call to NextZXOS. Interrupts touch neither.
DET_COLS        equ 34                      ; a card line's characters from DET_BODY_X (tools/nxc_launcher.py CARD_COLS)
DET_WIDE        equ 36                      ; the card's first lines, from DET_HEAD_X
DET_HEAD_X      equ 16
DET_BODY_X      equ 32
DET_HELP_X      equ 48
DET_GAP         equ 5
D_HLP           equ $5c00 - 1               ; HLP1's first HELP_READ bytes and a 0, at the out page's top (at 0x4000)
DET_ROOM        equ D_HLP - $4000 - 64      ; the out page's room for lines below it (an end, and a line, always fit)
DET_FOOT        equ det_foot                ; (launch_text.asm's, in bank 0)
DET_STAGE_MAX   equ 560
TEXT_READ       equ 252                     ; the menu's part of INF1 (spec, "Text blocks")
HELP_READ       equ 1024
TRN_KEEP        equ 8                       ; the most the menu shows
TOG_KEEP        equ 5
NAME_ROOM       equ 26
RECENT_MAX      equ 10
RD_SIZE         equ 255                     ; FAVS.TXT and RECENT.TXT read a piece at a time (its length a byte)
WR_SIZE         equ 256
D_LINE_MAX      equ 255
F_UNLINK        equ $ad
F_RENAME        equ $b0
GF_FAV          equ 16                      ; a game's flag: a favourite (launch.asm's GF_*)

        jr      e_open                      ; DET_OPEN: the two files read at the open; all_mode as they left it
        nop
        jr      e_view                      ; DET_VIEW: VIEW for all_mode 2 (favourites) or 3 (recent)
        nop
        jr      e_fav                       ; DET_FAV: DE a game: a favourite or not, FAVS.TXT written
        nop
        jr      e_played                    ; DET_PLAYED: DE a game: first in recent, RECENT.TXT written
        nop
        jr      e_save                      ; DET_SAVE: RECENT.TXT written (the view changed)
        nop
        jr      e_card                      ; DET_CARD: DE a game: its card's lines in det_page
        nop
        jr      e_credits                   ; DET_CREDITS: the credits' lines in det_page, det_foot
        nop
        jr      e_last                      ; DET_LAST: last_game, the game played last ($FFFF: none)
        nop
; Each entry leaves NC, but for the card and the credits with no page for their lines (carry): a file that is not
; there, or cannot be written, is as if empty, and the launcher goes on as ever.
e_open: call    det_open
        jr      e_nc
e_view: call    det_view
        jr      e_nc
e_fav:  call    det_fav
        jr      e_nc
e_played:
        call    det_played
        jr      e_nc
e_save: call    det_save
        jr      e_nc
e_card: push    de                          ; (NextZXOS may change DE)
        call    d_out_begin
        pop     de
        ret     c
        call    det_card
        jr      e_nc
e_last: ld      hl,$ffff
        ld      a,(rc_n)
        or      a
        jr      z,.none
        ld      hl,(rc_list)
.none:  ld      (last_game),hl
        jr      e_nc
e_credits:
        call    d_out_begin
        ret     c
        call    det_credits
e_nc:   call    d_basic
        or      a
        ret

; ---- a game's line, with its text page at 0x4000

; DE: a game (or VIEW's place), A: where in its entry (GT_ENTRY). HL: there, its page mapped at 0x4000 (MMU2). Keeps
; BC, DE.
d_entry:
        push    af
        push    de
        ex      de,hl
        push    hl
        call    entry_page
        ld      a,(hl)
        call    map2
        pop     hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      a,h
        and     $1f
        or      $40
        ld      h,a
        pop     de
        pop     af
        add     a,l
        ld      l,a
        ret

; DE: a game. HL: its line, its page mapped at 0x4000 (MMU2).
d_line: xor     a
        call    d_entry
        ld      a,(hl)
        inc     l
        ld      e,(hl)
        inc     l
        ld      d,(hl)
        push    de
        ld      e,a
        ld      d,0
        ld      hl,text_pages
        add     hl,de
        ld      a,(hl)
        call    map2
        pop     de
        ld      hl,$4000
        add     hl,de
        ret

; HL: a line, A: a field. HL: that field.
d_field:
        or      a
        ret     z
        ld      b,a
.skip:  ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.skip
        djnz    .skip
        ret

; DE: a game. d_key: its folder, a tab, its patch, and a 0. BASIC_MMU2 put back.
d_key:  call    d_line
        push    hl
        ld      a,F_FOLDER
        call    d_field
        ld      de,d_keyb
        call    d_copy0
        ld      a,9
        ld      (de),a
        inc     de
        pop     hl
        ld      a,F_NAME
        call    d_field
        call    d_copy0
        xor     a
        ld      (de),a
d_basic:
        ld      a,BASIC_MMU2
        jp      map2

; HL's text to DE, without its 0, DE left after it; at most 200 bytes.
d_copy0:
        ld      b,200
.c:     ld      a,(hl)
        or      a
        ret     z
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
        ret

; DE: a game. A: its flags, BASIC_MMU2 put back. Keeps BC, DE.
d_flags:
        ld      a,GT_FLAGS
        call    d_entry
        ld      l,(hl)
        call    d_basic
        ld      a,l
        ret

; ---- the two files, read a line at a time

; HL: a stem, "c:/nxc/_games/FAVS." say: its TXT opened, or else its NEW (a cut between the swap's steps). Carry if
; neither is there.
rd_open:
        push    hl
        ld      de,s_txt
        call    d_name
        call    open_read
        pop     hl
        jr      nc,.got
        ld      de,s_new
        call    d_name
        call    open_read
        ret     c
.got:   ld      (rd_fh),a
        xor     a
        ld      (rd_left),a
        ret

; HL: a stem, DE: TXT or NEW. d_nameb: the stem and it. HL: d_nameb.
d_name: push    de
        ld      de,d_nameb
        call    d_copy0
        pop     hl
        call    d_copy0
        xor     a
        ld      (de),a
        ld      hl,d_nameb
        ret

; The next line into d_lineb (its CR LF left out, cut at D_LINE_MAX). Carry at the file's end with none.
rd_line:
        ld      de,d_lineb
        ld      c,0                         ; its length
        ld      b,0                         ; a byte came
.byte:  ld      a,(rd_left)
        or      a
        jr      nz,.have
        push    bc
        push    de
        ld      a,(rd_fh)
        ld      hl,d_rdbuf
        ld      bc,RD_SIZE
        call    read_to
        ld      a,c
        pop     de
        pop     bc
        jr      c,.end
        or      a
        jr      z,.end
        ld      (rd_left),a
        ld      hl,d_rdbuf
        ld      (rd_at),hl
.have:  ld      hl,(rd_at)
        ld      a,(hl)
        inc     hl
        ld      (rd_at),hl
        ld      hl,rd_left
        dec     (hl)
        ld      b,1
        cp      13
        jr      z,.byte
        cp      10
        jr      z,.done
        ld      l,a
        ld      a,c
        cp      D_LINE_MAX
        jr      nc,.byte
        ld      a,l
        ld      (de),a
        inc     de
        inc     c
        jr      .byte
.end:   ld      a,b
        or      a
        scf
        ret     z
.done:  xor     a
        ld      (de),a
        ret

rd_close:
        ld      hl,rd_fh
        jp      close_at

; Z if d_lineb is the text at HL.
d_same: ld      de,d_lineb
.c:     ld      a,(de)
        cp      (hl)
        ret     nz
        or      a
        ret     z
        inc     hl
        inc     de
        jr      .c

; The game d_lineb names (its folder, a tab, its patch), in DE; carry if GAMES.TXT has none. A patch no longer there by
; that name: the one game of its folder (an update may rename a patch, never its folder), none if the folder has more.
; Its texts compared where they are, so that a long list is soon gone through.
d_find: ld      de,$ffff
        ld      (d_alone),de
        inc     de
.game:  ld      hl,(game_count)
        or      a
        sbc     hl,de
        jr      nz,.look
        ld      de,(d_alone)
        ld      a,d
        cp      $ff
        ccf                                 ; (carry: $FFFF none, $FFFE more than one)
        jp      d_basic
.look:  push    de
        call    d_line
        xor     a                           ; its folder: the second field
        ld      bc,0
        cpir
        ld      de,d_lineb
        call    .same
        cp      9                           ; (the line's tab where the folder ends)
        jr      nz,.no
        inc     de
        call    .same                       ; its patch: the third
        or      a
        pop     de
        jp      z,d_basic                   ; (NC)
        ld      hl,(d_alone)                ; another patch in that folder
        ld      a,h
        and     l
        inc     a                           ; (0: none so far)
        ld      hl,$fffe
        jr      nz,.more
        ex      de,hl
        ld      (d_alone),hl
        ex      de,hl
        jr      .next
.more:  ld      (d_alone),hl
        jr      .next
.no:    pop     de
.next:  inc     de
        jr      .game
.same:  ld      a,(hl)                      ; HL's text at DE: A what DE has after it, HL past its 0; else A 1
        inc     hl
        or      a
        jr      z,.end
        ld      c,a
        ld      a,(de)
        inc     de
        cp      c
        jr      z,.same
        ld      a,1
        ret
.end:   ld      a,(de)
        ret

; ---- at the open

det_open:
        xor     a
        ld      (rc_n),a
        ld      hl,s_favs
        call    rd_open
        jr      c,.recent
        call    rd_line
        jr      c,.fdone
        ld      hl,s_favs_magic
        call    d_same
        jr      nz,.fdone
.fav:   call    rd_line
        jr      c,.fdone
        call    d_find
        jr      c,.fav
        ld      a,GT_FLAGS
        call    d_entry
        set     4,(hl)                      ; GF_FAV
        call    d_basic
        jr      .fav
.fdone: call    rd_close
.recent:
        ld      hl,s_recent
        call    rd_open
        ret     c
        call    rd_line
        jr      c,.rdone
        ld      hl,s_recent_magic
        call    d_same
        jr      nz,.rdone
        call    rd_line
        jr      c,.rdone
        ld      hl,d_lineb                  ; "view N", N 0 to 3
        ld      de,s_view
        ld      b,5
.v:     ld      a,(de)
        cp      (hl)
        jr      nz,.rdone
        inc     hl
        inc     de
        djnz    .v
        ld      a,(hl)
        sub     '0'
        cp      4
        jr      nc,.entries
        inc     hl
        ld      c,a
        ld      a,(hl)
        or      a
        jr      nz,.entries
        ld      a,c
        ld      (all_mode),a
.entries:
        call    rd_line
        jr      c,.rdone
        call    d_find
        jr      c,.entries
        call    rc_has
        jr      z,.entries                  ; (twice: the first kept)
        ld      a,(rc_n)
        cp      RECENT_MAX
        jr      nc,.rdone
        call    rc_put_end
        jr      .entries
.rdone: jp      rd_close

; DE: a game. Z if recent has it, HL at its entry.
rc_has: ld      a,(rc_n)
        or      a
        jr      z,.no
        ld      b,a
        ld      hl,rc_list
.e:     ld      a,(hl)
        inc     hl
        cp      e
        jr      nz,.next
        ld      a,(hl)
        cp      d
        jr      nz,.next
        dec     hl
        ret
.next:  inc     hl
        djnz    .e
.no:    or      1
        ret

; DE: a game, put last in recent.
rc_put_end:
        ld      a,(rc_n)
        ld      l,a
        ld      h,0
        add     hl,hl
        ld      bc,rc_list
        add     hl,bc
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      hl,rc_n
        inc     (hl)
        ret

; ---- the views

det_view:
        ld      hl,0
        ld      (view_n),hl
        ld      a,(all_mode)
        cp      3
        jr      z,.recent
        ld      de,0                        ; the favourites, in the list's order
.fav:   ld      hl,(game_count)
        or      a
        sbc     hl,de
        ret     z
        call    d_flags
        and     GF_FAV
        call    nz,.add
        inc     de
        jr      .fav
.recent:
        ld      a,(rc_n)
        or      a
        ret     z
        ld      b,a
        ld      hl,rc_list
.r:     ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        call    .add
        djnz    .r
        ret
.add:   push    hl
        push    de
        ld      de,(view_n)
        ld      a,GT_VIEW
        call    d_entry
        inc     de
        ld      (view_n),de
        pop     de
        ld      (hl),e
        inc     l
        ld      (hl),d
        pop     hl
        ret

; ---- the changes, and the files written

det_fav:
        ld      a,GT_FLAGS
        call    d_entry
        ld      a,(hl)
        xor     GF_FAV
        ld      (hl),a
        call    d_basic
favs_write:
        ld      hl,s_favs
        call    wr_open
        ret     c
        ld      hl,s_favs_magic
        call    wr_line
        ld      de,0
.game:  ld      hl,(game_count)
        or      a
        sbc     hl,de
        jp      z,wr_close
        call    d_flags
        and     GF_FAV
        jr      z,.next
        push    de
        call    d_key
        ld      hl,d_keyb
        call    wr_line
        pop     de
.next:  inc     de
        jr      .game

det_played:
        ld      (d_game),de
        call    rc_has                      ; out of the list where it was
        jr      nz,.top
        ld      d,h                         ; the entries after it up by one
        ld      e,l
        inc     hl
        inc     hl
        push    hl
        ld      bc,rc_list + RECENT_MAX * 2
        or      a
        push    hl
        ld      h,b
        ld      l,c
        pop     bc
        sbc     hl,bc
        ld      b,h
        ld      c,l
        ld      a,b                         ; (the last of a full list: none after it)
        or      c
        pop     hl
        jr      z,.up
        ldir
.up:    ld      hl,rc_n
        dec     (hl)
        ld      de,(d_game)
.top:   ld      (d_game),de
        ld      hl,rc_list + (RECENT_MAX - 1) * 2 - 1    ; the rest down by one, the last dropped
        ld      de,rc_list + RECENT_MAX * 2 - 1
        ld      bc,(RECENT_MAX - 1) * 2
        lddr
        ld      de,(d_game)
        ld      (rc_list),de
        ld      a,(rc_n)
        cp      RECENT_MAX
        jr      nc,det_save
        inc     a
        ld      (rc_n),a
det_save:
        ld      hl,s_recent
        call    wr_open
        ret     c
        ld      hl,s_recent_magic
        call    wr_line
        ld      hl,s_view                   ; "view N"
        ld      de,d_lineb
        call    d_copy0
        ld      a,(all_mode)
        add     a,'0'
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        ld      hl,d_lineb
        call    wr_line
        ld      a,(rc_n)
        or      a
        jp      z,wr_close
        ld      b,a
        ld      hl,rc_list
.e:     ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        push    bc
        push    hl
        call    d_key
        ld      hl,d_keyb
        call    wr_line
        pop     hl
        pop     bc
        djnz    .e
        jp      wr_close

; HL: a stem. Its NEW made, to be written. Carry if it cannot be.
wr_open:
        ld      (wr_stem),hl
        ld      de,s_new
        call    d_name
        call    d_esx
        ld      a,'*'
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        ret     c
        ld      (wr_fh),a
        ld      hl,0
        ld      (wr_n),hl
        ret

; HL: a text: written, then CR LF.
wr_line:
        call    .text
        ld      hl,s_crlf
.text:  ld      a,(hl)
        or      a
        ret     z
        push    hl
        ld      hl,(wr_n)
        ld      de,d_wrbuf
        add     hl,de
        ld      (hl),a
        ld      hl,(wr_n)
        inc     hl
        ld      (wr_n),hl
        ld      de,WR_SIZE
        or      a
        sbc     hl,de
        call    z,wr_flush
        pop     hl
        inc     hl
        jr      .text

wr_flush:
        ld      bc,(wr_n)
        ld      a,b
        or      c
        ret     z
        ld      hl,d_wrbuf
        push    hl
        pop     ix
        ld      a,(wr_fh)
        rst     $08
        db      F_WRITE
        ld      hl,0
        ld      (wr_n),hl
        ret

; The NEW closed, the TXT deleted, the NEW renamed to the TXT.
wr_close:
        call    wr_flush
        ld      a,(wr_fh)
        rst     $08
        db      F_CLOSE
        ld      hl,(wr_stem)
        ld      de,s_txt
        call    d_name
        call    d_esx
        ld      a,'*'
        rst     $08
        db      F_UNLINK
        ld      hl,(wr_stem)                ; the new name to NAMEBUF + 300, the old to NAMEBUF
        ld      de,s_txt
        call    d_name
        ld      de,NAMEBUF + 300
        call    copy_text
        ld      hl,(wr_stem)
        ld      de,s_new
        call    d_name
        call    d_esx
        ld      de,NAMEBUF + 300
        ld      a,'*'
        rst     $08
        db      F_RENAME
        or      a
        ret

; HL: a name: to NAMEBUF, for NextZXOS, in HL and IX; BASIC at 0x4000.
d_esx:  ld      de,NAMEBUF
        call    copy_text
        call    d_basic
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ret

; ---- the card's lines

; The out page, det_page: d_out at its start, no lines yet. Carry if the launcher has none for it.
d_out_begin:
        ld      a,(det_page)                ; (the launcher's: a part in slot A takes no page)
        or      a
        scf
        ret     z
        ld      hl,$4000
        ld      (d_out),hl
        ld      hl,0
        ld      (det_count),hl
        or      a
        ret

; A line: column d_x, colour d_colour, gap d_gap, the text at HL (to its 0, at most 36 characters). Nothing once the
; page is full.
d_put:  push    hl
        ld      a,(det_page)
        call    map2
        ld      hl,(d_out)
        ld      de,$4000 + DET_ROOM
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        ld      de,(d_out)
        ld      a,(d_x)
        ld      (de),a
        inc     de
        ld      a,(d_colour)
        ld      (de),a
        inc     de
        ld      a,(d_gap)
        ld      (de),a
        inc     de
        ld      b,DET_WIDE
.c:     ld      a,(hl)
        or      a
        jr      z,.end
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
.end:   xor     a
        ld      (de),a
        inc     de
        ld      (de),a                      ; (the end, until another line)
        ld      (d_out),de
        ld      hl,(det_count)
        inc     hl
        ld      (det_count),hl
        xor     a
        ld      (d_gap),a
        ret

; A: column, C: colour. d_x, d_colour set.
d_at:   ld      (d_x),a
        ld      a,c
        ld      (d_colour),a
        ret

; HL: a heading's text: a line of its own, lime, at DET_HEAD_X, DET_GAP rows more above it.
d_head: ld      a,DET_GAP
        ld      (d_gap),a
        ld      a,DET_HEAD_X
        ld      c,L_LIME
        call    d_at
        call    d_put
        ld      a,DET_BODY_X
        ld      c,L_IVORY
        jp      d_at

; The staged text (d_stage, to its 0) as lines of DET_COLS at d_x in d_colour, broken at spaces as
; tools/nxc_launcher.py's wrap breaks them, anything unprintable as ?. d_wrap_hl: the text at HL, to a 0 or a newline
; (d_wrap_val: in the value page).
d_wrap: ld      hl,d_stage
d_wrap_hl:
        ld      (dw_at),hl
        xor     a
        ld      (dw_len),a
.word:  ld      hl,(dw_at)                  ; the next word: to a space or the end
        ld      (dw_word),hl
        ld      c,0
.wc:    ld      a,(hl)
        or      a
        jr      z,.wend
        cp      10
        jr      z,.wend
        cp      ' '
        jr      z,.wend
        inc     hl
        inc     c
        jr      .wc
.wend:  ld      (dw_at),hl
        ld      a,c
        ld      (dw_wlen),a
.long:  ld      a,(dw_wlen)                 ; a word longer than a line: cut
        cp      DET_COLS + 1
        jr      c,.fits
        ld      a,(dw_len)
        or      a
        call    nz,.emit
        ld      hl,(dw_word)
        ld      de,dw_line
        ld      bc,DET_COLS
        call    .copy
        ld      (dw_word),hl
        ld      a,DET_COLS
        ld      (dw_len),a
        call    .emit
        ld      a,(dw_wlen)
        sub     DET_COLS
        ld      (dw_wlen),a
        jr      .long
.fits:  ld      a,(dw_len)
        or      a
        jr      z,.first
        ld      b,a
        ld      a,(dw_wlen)
        add     a,b
        inc     a
        cp      DET_COLS + 1
        jr      nc,.break
        ld      a,b                         ; on this line, after a space
        ld      hl,dw_line
        call    .addr
        ld      (hl),' '
        inc     a
        ld      (dw_len),a
        jr      .append
.break: call    .emit
.first: xor     a
        ld      (dw_len),a
.append:
        ld      a,(dw_len)
        ld      hl,dw_line
        call    .addr
        ex      de,hl
        ld      hl,(dw_word)
        ld      a,(dw_wlen)
        or      a
        jr      z,.next
        ld      c,a
        ld      b,0
        call    .copy
        ld      a,(dw_wlen)
        ld      b,a
        ld      a,(dw_len)
        add     a,b
        ld      (dw_len),a
.next:  ld      hl,(dw_at)
        ld      a,(hl)
        or      a
        jr      z,.last
        cp      10
        jr      z,.last
        inc     hl                          ; past the space
        ld      (dw_at),hl
        jp      .word
.last:  ld      a,(dw_len)
        or      a
        ret     z
.emit:  ld      a,(dw_len)
        ld      hl,dw_line
        call    .addr
        ld      (hl),0
        ld      hl,dw_line
        call    d_put
        xor     a
        ld      (dw_len),a
        ld      a,(dw_src)                  ; the text's page again, if it is the value page
        or      a
        ret     z
        jp      map2
.copy:  ld      a,(hl)                      ; BC (not 0) of HL to DE, anything unprintable as ?
        cp      ' '
        jr      c,.odd
        cp      127
        jr      c,.ok
.odd:   ld      a,'?'
.ok:    ld      (de),a
        inc     hl
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,.copy
        ret
.addr:  ld      e,a                         ; HL + A
        ld      d,0
        add     hl,de
        ret

; HL: text, B: the most to take, to d_stage with a 0, anything unprintable as ?. HL after what was taken.
d_stage_from:
        ld      de,d_stage
.c:     ld      a,(hl)
        or      a
        jr      z,.end
        cp      10
        jr      z,.end
        cp      ' '
        jr      c,.odd
        cp      127
        jr      c,.ok
.odd:   ld      a,'?'
.ok:    ld      (de),a
        inc     hl
        inc     de
        djnz    .c
.end:   xor     a
        ld      (de),a
        ret

; ---- a key's value in a text of key=value lines (in this page, or in the value page at 0x4000)

; HL: the text, its 0 at its end; DE: a key (its =, and a 0, after it), BC: the most of the text a line may end in.
; HL: the first value of the key, on a line ended by a newline within BC; carry if none.
d_value:
        ld      (dv_key),de
        add     hl,bc
        ld      (dv_end),hl
        or      a
        sbc     hl,bc
.line:  push    hl                          ; the key at this line's start?
        ld      de,(dv_key)
.k:     ld      a,(de)
        or      a
        jr      z,.match
        cp      (hl)
        jr      nz,.skip
        inc     hl
        inc     de
        jr      .k
.match: ex      (sp),hl                     ; (the line's start kept, the value's place to look at)
        push    hl
.eol:   ld      a,(hl)                      ; its newline, within the limit
        or      a
        jr      z,.nl
        cp      10
        jr      z,.ended
        inc     hl
        jr      .eol
.ended: ld      de,(dv_end)
        or      a
        sbc     hl,de
        pop     hl
        pop     hl
        ccf
        ret     nc                          ; HL: the value
        scf
        ret
.nl:    pop     hl
        pop     hl
        scf
        ret
.skip:  pop     hl                          ; to the next line
.s:     ld      a,(hl)
        or      a
        scf
        ret     z
        inc     hl
        cp      10
        jr      nz,.s
        push    hl
        ld      de,(dv_end)
        or      a
        sbc     hl,de
        pop     hl
        ccf
        ret     c                           ; (past the limit: none)
        jr      .line

; DE: a key; with the value page at 0x4000, its value staged (at most B), or none (d_stage empty).
d_inf:  ld      hl,$4000
        ld      bc,$2000
d_inf_bc:
        push    bc
        ld      a,(d_val)
        call    map2
        pop     bc
        push    bc
        call    d_value
        pop     bc
        ld      b,0
        jr      c,.none
        ld      b,254                       ; (a longer value: d_val_of, wrapped where it is)
        jp      d_stage_from
.none:  xor     a
        ld      (d_stage),a
        ret

; DE: an INF1 key. HL: its value, in the value page, mapped at 0x4000, to its newline; carry if it has none, or an
; empty one.
d_val_of:
        ld      a,(d_val)
        call    map2
        ld      hl,$4000
        ld      bc,$2000
        call    d_value
        ret     c
        ld      a,(hl)
        cp      10
        scf
        ret     z
        or      a
        ret

; HL: a value in the value page, wrapped as d_wrap wraps (the value page mapped again after each line put).
d_wrap_val:
        ld      a,(d_val)
        ld      (dw_src),a
        call    map2
        call    d_wrap_hl
        xor     a
        ld      (dw_src),a
        ret

; ---- the card

det_card:
        ld      (d_game),de
        call    d_out_begin
        ret     c
        ld      a,(det_vpage)               ; the value page (the launcher's, as det_page is)
        ld      (d_val),a
        or      a
        scf
        ret     z
        xor     a                           ; what the walk finds
        ld      hl,d_found
        ld      b,d_found_end - d_found
.z:     ld      (hl),a
        inc     hl
        djnz    .z
        ld      a,(det_page)                ; (and no help yet)
        call    map2
        xor     a
        ld      (D_HLP),a
        call    d_basic
        ld      de,(d_game)                 ; from GAMES.TXT: the title, publisher, version, first target, path
        call    d_line
        push    hl
        ld      de,d_title
        ld      b,DET_WIDE
        call    .field
        pop     hl
        push    hl
        ld      a,F_PUBLISHER
        call    d_field
        ld      de,d_pub
        ld      b,DET_WIDE
        call    .field
        pop     hl
        push    hl
        ld      a,F_VERSION
        call    d_field
        ld      de,d_ver
        ld      b,8
        call    .field
        pop     hl
        push    hl
        ld      a,F_ACCEPTS                 ; (LINE's: card_show read them from the card)
        call    field
        ld      de,d_acc
        ld      b,250
        call    .field
        pop     hl
        ld      de,d_path                   ; c:/nxc/FOLDER/NAME
        push    hl
        ld      hl,s_nxc_slash
        call    d_copy0
        pop     hl
        push    hl
        ld      a,F_FOLDER
        call    d_field
        call    d_copy0
        ld      a,'/'
        ld      (de),a
        inc     de
        pop     hl
        ld      a,F_NAME
        call    d_field
        call    d_copy0
        xor     a
        ld      (de),a
        call    d_basic
        ld      de,(d_game)
        call    d_flags
        ld      (d_ready),a
        call    walk_patch
        call    card_lines
        ld      a,(det_page)                ; (the end)
        call    map2
        jp      d_basic
.field: ld      a,(hl)                      ; B at most, and a 0
        or      a
        jr      z,.fend
        ld      (de),a
        inc     hl
        inc     de
        djnz    .field
.fend:  xor     a
        ld      (de),a
        ret

; The patch's blocks: HLP1 (its first HELP_READ bytes), the trainers' names, the sets' kinds and the toggles' names
; noted; PRF1's newest *_when, and INF1, read into the value page. d_blocks 0 if it cannot be read.
walk_patch:
        ld      hl,d_path
        call    open_read
        ret     c
        ld      (pic_fh),a
        ld      de,psize
        call    length_of
        jp      c,.close
        call    walk_begin
.block: call    walk_next
        jp      z,.walked
        ld      a,1
        ld      (d_blocks),a
        ld      de,t_hlp1
        call    tag_is
        jr      z,.hlp
        ld      de,t_trn1
        call    tag_is
        jr      z,.trn
        ld      de,t_set2
        call    tag_is
        jp      z,.set2
        ld      de,t_set3
        call    tag_is
        jp      z,.set3
        ld      de,t_inf1
        call    tag_is
        ld      hl,d_inf_at
        jr      z,.at
        ld      de,t_prf1
        call    tag_is
        ld      hl,d_prf_at
        jr      nz,.block
.at:    ld      a,(hl)                      ; the first of each: its place and length
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        jr      nz,.block
        dec     hl
        dec     hl
        dec     hl
        ex      de,hl
        ld      hl,blk_pos
        ld      bc,4
        ldir
        ld      hl,blk_len
        ld      bc,4
        ldir
        jr      .block
.hlp:   ld      a,(d_hlp_got)               ; (the first that has a first byte)
        or      a
        jr      nz,.block
        ld      bc,HELP_READ
        call    .read
        ld      a,b
        or      c
        jr      z,.block
        push    bc
        ld      a,(det_page)                ; to the out page's top
        call    map2
        pop     bc
        ld      hl,IOBUF
        ld      de,D_HLP
        ldir
        xor     a
        ld      (de),a
        ld      a,(D_HLP)
        ld      (d_hlp_got),a
        call    d_basic
        jp      .block
.trn:   ld      bc,NAME_ROOM + 2
        call    .read
        ld      a,c
        cp      3
        jp      c,.block
        ld      a,(d_trn_n)
        cp      TRN_KEEP
        jp      nc,.block
        ld      hl,d_trn
        call    .slot
        inc     a
        ld      (d_trn_n),a
        ld      a,(IOBUF + 1)
        ld      hl,IOBUF + 2
        call    .name
        jp      .block
.set2:  ld      bc,NAME_ROOM + 5
        call    .read
        ld      a,c
        cp      5
        jp      c,.block
        ld      a,(IOBUF + 3)               ; the sprite build's only
        cp      1
        jp      nz,.block
        ld      a,(IOBUF + 1)
        cp      1
        ld      hl,d_c2
        jr      z,.count
        cp      2
        ld      hl,d_l2
        jr      z,.count
        cp      3
        jr      z,.toggle
        cp      4
        jp      nz,.block
.toggle:
        ld      a,(d_tog_n)
        cp      TOG_KEEP
        jp      nc,.block
        ld      hl,d_tog
        call    .slot
        inc     a
        ld      (d_tog_n),a
        ld      a,(IOBUF + 4)
        ld      hl,IOBUF + 5
        call    .name
        jp      .block
.count: inc     (hl)
        jp      .block
.set3:  ld      bc,8
        call    .read
        ld      a,c
        cp      5
        jp      c,.block
        ld      a,(IOBUF + 3)
        cp      1
        jp      nz,.block
        ld      a,(IOBUF + 1)
        cp      1
        jr      z,.big
        cp      2
        jp      nz,.block
.big:   ld      c,a
        ld      a,(d_bigk)                  ; the first one's kind; then those of it
        or      a
        jr      nz,.bk
        ld      a,c
        ld      (d_bigk),a
.bk:    cp      c
        jp      nz,.block
        ld      hl,d_bign
        inc     (hl)
        jp      .block
.walked:
        ld      hl,d_prf_at                 ; PRF1: its *_when values, the newest
        call    .whole
        jr      c,.inf
        call    prf_date
.inf:   ld      hl,d_inf_at
        call    .whole
.close: ld      hl,pic_fh
        jp      close_at
.read:  ld      hl,blk_len                  ; BC at most of the block (its data, where the file is) to IOBUF
        ld      a,(hl)
        inc     hl
        ld      d,(hl)
        ld      e,a
        inc     hl
        ld      a,(hl)
        inc     hl
        or      (hl)
        jr      nz,.rbig
        ex      de,hl                       ; the block's length below 64K: the less of it and BC
        or      a
        sbc     hl,bc
        add     hl,bc
        jr      nc,.rbig
        ld      b,h
        ld      c,l
.rbig:  ld      a,(pic_fh)
        ld      hl,IOBUF
        call    read_to
        ret     nc
        ld      bc,0
        ret
.slot:  push    af                          ; DE: HL's entry A of NAME_ROOM; A kept
        call    slot_of
        pop     af
        ex      de,hl
        ret
.name:  cp      NAME_ROOM                   ; A characters at HL to DE, unprintable as ?, and a 0
        jr      c,.nlen
        ld      a,NAME_ROOM - 1
.nlen:  or      a
        jr      z,.nend
        ld      b,a
.nc:    ld      a,(hl)
        cp      ' '
        jr      c,.nodd
        cp      127
        jr      c,.nok
.nodd:  ld      a,'?'
.nok:   ld      (de),a
        inc     hl
        inc     de
        djnz    .nc
.nend:  xor     a
        ld      (de),a
        ret
.whole: ld      a,(hl)                      ; the block at HL's place and length into the value page, a 0 after
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        scf
        ret     z                           ; (none)
        dec     hl
        dec     hl
        dec     hl
        push    hl
        ld      a,(pic_fh)
        call    seek_to
        pop     hl
        ret     c
        ld      de,4
        add     hl,de
        ld      a,(hl)                      ; its length, to the page's room less one
        inc     hl
        ld      h,(hl)
        ld      l,a
        ld      de,$2000 - 1
        push    hl
        or      a
        sbc     hl,de
        pop     hl
        jr      c,.wlen
        ex      de,hl
.wlen:  ld      (dw_left),hl
        ld      hl,$4000
        ld      (dw_to),hl
.wpiece:
        ld      hl,(dw_left)
        ld      a,h
        or      l
        jr      z,.wend
        ld      bc,IOBUF_SIZE
        or      a
        sbc     hl,bc
        add     hl,bc
        jr      nc,.wn
        ld      b,h
        ld      c,l
.wn:    push    bc
        ld      a,(pic_fh)
        ld      hl,IOBUF
        call    read_to
        pop     de
        ret     c
        ld      a,b
        or      c
        jr      z,.wend
        ld      hl,(dw_left)
        or      a
        sbc     hl,bc
        ld      (dw_left),hl
        ld      a,(d_val)
        call    map2
        ld      hl,IOBUF
        ld      de,(dw_to)
        ldir
        ld      (dw_to),de
        call    d_basic
        jr      .wpiece
.wend:  ld      a,(d_val)
        call    map2
        ld      hl,(dw_to)
        ld      (hl),0
        call    d_basic
        or      a
        ret

; The value page holding PRF1: d_date the newest of its *_when values (their first 10 characters), or none.
prf_date:
        ld      a,(d_val)
        call    map2
        ld      hl,$4000
.line:  ld      a,(hl)                      ; a line: its key ends in "_when"?
        or      a
        jp      z,d_basic
        push    hl
.eq:    ld      a,(hl)
        or      a
        jr      z,.drop
        cp      10
        jr      z,.drop
        cp      '='
        jr      z,.key
        inc     hl
        jr      .eq
.key:   push    hl                          ; the five before the =
        ld      de,-5
        add     hl,de
        ex      (sp),hl
        pop     de
        pop     bc                          ; (the line's start)
        push    bc
        push    hl
        ex      de,hl                       ; HL: the five, at or after the start?
        push    hl
        or      a
        sbc     hl,bc
        pop     hl
        jr      c,.no
        ld      de,s_when
        ld      b,5
.w:     ld      a,(de)
        cp      (hl)
        jr      nz,.no
        inc     hl
        inc     de
        djnz    .w
        pop     hl
        inc     hl                          ; the value: 10 characters, none a newline or the end
        push    hl
        ld      b,10
.d:     ld      a,(hl)
        or      a
        jr      z,.no
        cp      10
        jr      z,.no
        inc     hl
        djnz    .d
        pop     hl                          ; newer than d_date?
        push    hl
        ld      de,d_date
        ld      b,10
.cmp:   ld      a,(de)
        cp      (hl)
        jr      c,.newer
        jr      nz,.no
        inc     hl
        inc     de
        djnz    .cmp
        jr      .no
.newer: pop     hl
        push    hl
        ld      de,d_date
        ld      bc,10
        ldir
        xor     a
        ld      (de),a
.no:    pop     hl
.drop:  pop     hl                          ; to the next line
.n:     ld      a,(hl)
        or      a
        jp      z,d_basic
        inc     hl
        cp      10
        jr      nz,.n
        jr      .line

; The card's lines, from what det_card and walk_patch found.
card_lines:
        ld      a,DET_HEAD_X                ; the title
        ld      c,L_LIME
        call    d_at
        ld      hl,d_title
        call    d_put
        ld      a,DET_HEAD_X                ; publisher, version at the right
        ld      c,L_IVORY
        call    d_at
        ld      hl,d_ver                    ; "v" and the version, its length
        ld      de,d_vtxt
        ld      a,(hl)
        or      a
        jr      z,.nov
        ld      a,'v'
        ld      (de),a
        inc     de
        call    d_copy0
.nov:   xor     a
        ld      (de),a
        ex      de,hl
        ld      de,d_vtxt
        sbc     hl,de                       ; (NC from the xor)
        ld      a,l                         ; the room before it: DET_WIDE, less it and a space
        or      a
        ld      a,DET_WIDE
        jr      z,.room
        sub     l
        dec     a
.room:  ld      hl,d_pub
        ld      de,d_vtxt
        call    pad_right
        ld      hl,d_vtxt                   ; patch by, the date at the right
        ld      (hl),0
        ld      a,(d_val)
        call    map2
        ld      de,k_patch_by
        call    d_inf
        call    d_basic
        ld      hl,d_stage
        ld      de,d_who
        ld      b,24
        call    .take
        ld      de,d_vtxt
        ld      a,(d_who)
        or      a
        jr      z,.nowho
        ld      hl,s_patch
        call    d_copy0
        ld      hl,d_who
        call    d_copy0
.nowho: xor     a
        ld      (de),a
        ld      a,(d_date)
        or      a
        jr      z,.nodate
        ld      hl,d_vtxt                   ; cut to leave the date and a space
        ld      a,DET_WIDE - 10 - 1
        call    .cut
        ld      hl,d_vtxt
        ld      de,d_date
        ld      a,DET_WIDE - 10
        call    pad_right_to                ; (the line put)
        jr      .blocks
.nodate:
        ld      a,(d_vtxt)
        or      a
        jr      z,.blocks
.who:   ld      hl,d_vtxt
        call    d_put
.blocks:
        ld      a,(d_blocks)
        or      a
        jr      nz,.game
        ld      a,DET_GAP
        ld      (d_gap),a
        ld      hl,s_nothing
        jp      d_put
.game:  ld      hl,s_game_file
        call    d_head
        ld      hl,d_acc                    ; the first target's names (to | or the end; ; between, *length after each)
.name:  ld      de,d_stage
.nch:   ld      a,(hl)
        or      a
        jr      z,.nend
        cp      '|'
        jr      z,.nend
        cp      ';'
        jr      z,.nend
        cp      '*'
        jr      z,.star
        ld      (de),a
        inc     de
        inc     hl
        jr      .nch
.star:  inc     hl                          ; past the length
        ld      a,(hl)
        or      a
        jr      z,.nend
        cp      '|'
        jr      z,.nend
        cp      ';'
        jr      nz,.star
.nend:  push    af
        push    hl
        xor     a
        ld      (de),a
        call    d_printable
        call    d_wrap
        pop     hl
        pop     af
        cp      ';'
        jr      nz,.ready
        inc     hl
        jr      .name
.ready: ld      a,(d_ready)
        and     GF_READY
        ld      hl,s_ready
        ld      c,L_LIME
        jr      nz,.rd
        ld      hl,s_needed
        ld      c,L_RED
.rd:    push    hl
        ld      a,DET_BODY_X
        call    d_at
        pop     hl
        call    d_put
        ld      de,k_notes                  ; what it changes
        ld      hl,s_changes_head
        call    section
        call    options                     ; options, cheats, each with its help
        ld      de,k_tested
        ld      hl,s_tested
        call    section
        call    changes
        jp      credits
.take:  ld      a,(hl)                      ; B at most of HL to DE, and a 0
        or      a
        jr      z,.tend
        ld      (de),a
        inc     hl
        inc     de
        djnz    .take
.tend:  xor     a
        ld      (de),a
        ret
.cut:   ld      b,a                         ; HL's text cut to A characters
.cc:    ld      a,(hl)
        or      a
        ret     z
        inc     hl
        djnz    .cc
        ld      (hl),0
        ret

; d_stage made printable in place (a name from GAMES.TXT).
d_printable:
        ld      hl,d_stage
.c:     ld      a,(hl)
        or      a
        ret     z
        cp      ' '
        jr      c,.odd
        cp      127
        jr      c,.ok
.odd:   ld      (hl),'?'
.ok:    inc     hl
        jr      .c

; HL: a text, A: a width, DE: a text for the right: the first (cut to the width) padded with spaces to the width,
; then a space and the second, as a line (d_put). pad_right_to: A the column the second starts at, no space between.
pad_right:
        ld      b,a
        push    de
        ld      de,dw_line
        call    pr_left
        ld      a,(d_vtxt)
        or      a
        jr      z,pr_put
        ld      a,' '
        ld      (de),a
        inc     de
        jr      pr_right
pad_right_to:
        ld      b,a
        push    de
        ld      de,dw_line
        call    pr_left
pr_right:
        pop     hl
        call    d_copy0
        xor     a
        ld      (de),a
        ld      hl,dw_line
        jp      d_put
pr_put: pop     hl
        xor     a
        ld      (de),a
        ld      hl,dw_line
        jp      d_put
pr_left:
        ld      a,(hl)                      ; B characters: the text, then spaces
        or      a
        jr      z,.pad
        ld      (de),a
        inc     hl
        inc     de
        djnz    pr_left
        ret
.pad:   ld      a,' '
        ld      (de),a
        inc     de
        djnz    .pad
        ret

; DE: an INF1 key, HL: a heading. Its value, wrapped, under the heading; nothing if it has none.
section:
        push    hl
        call    d_val_of
        pop     de
        jp      c,d_basic
        push    hl
        ex      de,hl
        call    d_head
        pop     hl
        jp      d_wrap_val

; The menu's lines as the loader names them (tools/nxc_launcher.py menu_names), each with its help (HLP1).
options:
        ld      a,(d_val)                   ; the menu's keys: from INF1's first TEXT_READ bytes
        call    map2
        ld      hl,s_options
        call    d_head
        ld      a,1
        ld      (d_main),a
        ld      de,k_main_line              ; main_line=none: the menu has no main line
        call    .menu
        jr      c,.main
        ld      hl,d_stage
        ld      de,s_none
.nl:    ld      a,(de)
        cp      (hl)
        jr      nz,.main
        inc     hl
        inc     de
        or      a
        jr      nz,.nl
        ld      (d_main),a                  ; (0: its place goes to a cheat, .trainers)
        jr      .colours
.main:  ld      de,k_fix_label
        call    .menu
        ld      hl,s_fix
        jr      c,.fix
        ld      hl,d_stage
.fix:   ld      de,k_help_fix
        call    with_help
.colours:
        ld      a,(d_bigk)                  ; the colours line: offered?
        cp      1
        ld      a,(d_bign)
        jr      z,.cn
        ld      a,(d_c2)
.cn:    ld      (d_cn),a
        or      a
        jr      z,.lang
        dec     a                           ; one set: colours_on names it
        jr      nz,.label
        ld      de,k_colours_on
        call    .menu
        jr      c,.label
        ld      hl,d_stage
        ld      de,k_help_colours_on
        call    with_help
        jr      .lang
.label: ld      de,k_colours_label
        call    .menu
        ld      hl,s_colours
        jr      c,.cl
        ld      hl,d_stage
.cl:    ld      de,k_help_colours
        call    with_help
.lang:  ld      a,(d_bigk)
        cp      2
        ld      a,(d_bign)
        jr      z,.ln
        ld      a,(d_l2)
.ln:    or      a
        jr      z,.toggles
        ld      hl,s_language
        ld      de,k_help_language
        call    with_help
.toggles:
        ld      a,(d_tog_n)
        or      a
        jr      z,.trainers
        ld      b,a
        ld      c,0
.t:     push    bc
        ld      a,c
        ld      hl,d_tog
        call    slot_of
        push    hl
        ld      hl,k_help_toggle
        ld      a,c
        call    help_key
        pop     hl
        ld      de,d_hkey
        call    with_help
        pop     bc
        inc     c
        djnz    .t
.trainers:                                  ; room: of ten, less the lines above, at most eight
        ld      a,(d_cn)
        or      a
        ld      a,(d_main)
        jr      z,.r1
        inc     a
.r1:    ld      c,a
        ld      a,(d_bigk)
        cp      2
        ld      a,(d_bign)
        jr      z,.r2
        ld      a,(d_l2)
.r2:    or      a
        jr      z,.r3
        inc     c
.r3:    ld      a,(d_tog_n)
        add     a,c
        ld      c,a
        ld      a,10
        sub     c
        cp      TRN_KEEP + 1
        jr      c,.r4
        ld      a,TRN_KEEP
.r4:    ld      c,a
        ld      a,(d_trn_n)
        cp      c
        jr      c,.r5
        ld      a,c
.r5:    or      a
        ret     z
        push    af
        ld      hl,s_cheats
        call    d_head
        pop     bc
        ld      c,0
.n:     push    bc
        ld      a,c                         ; "N name"
        inc     a
        ld      de,dw_line
        call    dec_byte
        ld      a,' '
        ld      (de),a
        inc     de
        ld      a,c
        ld      hl,d_trn
        call    slot_of
        call    d_copy0
        xor     a
        ld      (de),a
        ld      hl,k_help_trainer
        ld      a,c
        call    help_key
        ld      hl,dw_line
        ld      de,d_hkey
        call    with_help
        pop     bc
        inc     c
        djnz    .n
        ret
.menu:  ld      a,(d_val)                   ; DE: a menu key: its value staged (at most 25), carry if none
        call    map2                        ; or empty
        ld      hl,$4000
        ld      bc,TEXT_READ
        call    d_value
        ret     c
        ld      a,(hl)
        cp      10
        scf
        ret     z
        ld      b,25
        call    d_stage_from
        ld      a,(d_stage)                 ; (the colours keys: 16 at most)
        or      a
        ret

; A, HL: entry A of a table of NAME_ROOM. HL: it. DE kept.
slot_of:
        push    de
        ld      e,a
        ld      d,0
        ld      b,NAME_ROOM
.s:     add     hl,de
        djnz    .s
        pop     de
        ret

; HL: a key's stem ("toggle_"), A: its number less one. d_hkey: the stem, the number, "=".
help_key:
        push    af
        ld      de,d_hkey
        call    d_copy0
        pop     af
        inc     a
        call    dec_byte
        ld      a,'='
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        ret

; A (1 to 99) in decimal at DE, DE after it.
dec_byte:
        cp      10
        jr      c,.one
        ld      b,'0' - 1
.t:     inc     b
        sub     10
        jr      nc,.t
        add     a,10
        push    af
        ld      a,b
        ld      (de),a
        inc     de
        pop     af
.one:   add     a,'0'
        ld      (de),a
        inc     de
        ret

; HL: an option's name (at most 36), DE: its help key ("fix="). A line for it, then its help as two rows (its first
; 32 characters, then the rest), each without the spaces at its end, a row of only spaces left out.
with_help:
        push    de
        ld      de,dw_line                  ; (the name copied first: d_stage may hold it)
        ld      b,DET_WIDE
.cp:    ld      a,(hl)
        ld      (de),a
        or      a
        jr      z,.put
        inc     hl
        inc     de
        djnz    .cp
        xor     a
        ld      (de),a
.put:   ld      a,DET_BODY_X
        ld      c,L_IVORY
        call    d_at
        ld      hl,dw_line
        call    d_put
        pop     de
        ld      hl,D_HLP                    ; the help: HLP1's first HELP_READ bytes, in the out page (mapped)
        ld      bc,HELP_READ
        call    d_value
        ret     c
        ld      b,64                        ; its first 64 characters, staged
        call    d_stage_from
        ld      a,DET_HELP_X
        ld      c,L_DIM
        call    d_at
        ld      hl,d_stage
        call    .row
        ld      hl,d_stage + 32
        ld      a,(d_stage)                 ; (shorter than 32: no second row)
        ld      b,32
        ld      de,d_stage
.len:   ld      a,(de)
        or      a
        ret     z
        inc     de
        djnz    .len
.row:   ld      de,dw_line                  ; 32 at most, the spaces at its end dropped
        ld      b,32
        ld      c,0                         ; the length without them
        ld      a,0
        ld      (dw_wlen),a
.r:     ld      a,(hl)
        or      a
        jr      z,.rend
        ld      (de),a
        inc     de
        inc     hl
        inc     c
        cp      ' '
        jr      z,.sp
        ld      a,c
        ld      (dw_wlen),a
.sp:    djnz    .r
.rend:  ld      a,(dw_wlen)
        or      a
        ret     z
        ld      e,a
        ld      d,0
        ld      hl,dw_line
        add     hl,de
        ld      (hl),0
        ld      hl,dw_line
        jp      d_put

; INF1's changes: the entries between " | ", the newest (the last) first, each wrapped; each wrapped where it is,
; the " | " before it then made the end of the one before.
changes:
        ld      de,k_changes
        call    d_val_of
        jp      c,d_basic
        ld      (dw_start),hl
        ld      hl,s_changes
        call    d_head
        ld      a,(d_val)                   ; wrapped where it is: each entry ended in turn, from the last
        ld      (dw_src),a
        call    map2
        ld      hl,(dw_start)               ; the end: its newline
.e:     ld      a,(hl)
        cp      10
        jr      z,.b
        inc     hl
        jr      .e
.b:     ld      de,(dw_start)               ; back to a " | " (its last space at HL), or the start
        inc     de
        inc     de
        or      a
        push    hl
        sbc     hl,de
        pop     hl
        jr      c,.first
        dec     hl
        ld      a,(hl)
        cp      ' '
        jr      nz,.b
        dec     hl
        ld      a,(hl)
        cp      '|'
        jr      nz,.not
        dec     hl
        ld      a,(hl)
        cp      ' '
        jr      z,.sep
        inc     hl
.not:   inc     hl
        jr      .b
.sep:   push    hl                          ; the entry after it
        inc     hl
        inc     hl
        inc     hl
        call    .one
        pop     hl
        ld      (hl),0                      ; the entry before it ends here
        jr      .b
.first: ld      hl,(dw_start)
        call    .one
        ld      hl,(dw_start)               ; the value as it was, for the keys after it
.r:     ld      a,(hl)
        cp      10
        jr      z,.done
        or      a
        jr      nz,.rn
        ld      (hl),' '
.rn:    inc     hl
        jr      .r
.done:  xor     a
        ld      (dw_src),a
        ret
.one:   ld      a,(hl)                      ; an entry, if it is not empty
        or      a
        ret     z
        cp      10
        ret     z
        jp      d_wrap_hl

; The credits: patch by, colours by, INF1's credit (where the NexClash engine's credit is).
credits:
        ld      de,k_colours_by
        call    d_inf
        call    d_basic
        ld      hl,d_stage
        ld      de,d_cby
        ld      b,24
        call    .take
        ld      de,k_credit
        call    d_val_of
        ld      (dw_start),hl
        sbc     a,a                         ; (0 with a credit)
        cpl
        ld      (dw_has),a
        call    d_basic
        ld      a,(d_who)
        ld      hl,d_cby
        or      (hl)
        ld      hl,dw_has
        or      (hl)
        ret     z
        ld      hl,s_credits_head
        call    d_head
        ld      a,(d_who)
        or      a
        jr      z,.cby
        ld      de,dw_line
        ld      hl,s_patch
        call    d_copy0
        ld      hl,d_who
        call    d_copy0
        xor     a
        ld      (de),a
        ld      hl,dw_line
        call    d_put
.cby:   ld      a,(d_cby)
        or      a
        jr      z,.credit
        ld      de,dw_line
        ld      hl,s_colours_by
        call    d_copy0
        ld      hl,d_cby
        call    d_copy0
        xor     a
        ld      (de),a
        ld      hl,dw_line
        call    d_put
.credit:
        ld      a,(dw_has)
        or      a
        ret     z
        ld      hl,(dw_start)
        jp      d_wrap_val
.take:  ld      a,(hl)
        or      a
        jr      z,.tend
        ld      (de),a
        inc     hl
        inc     de
        djnz    .take
.tend:  xor     a
        ld      (de),a
        ret

; ---- the credits page: the lines INSTALL.NEX's info page has, then the footer's: the loader's date and the release
; the record names (c:/nxc/INSTALLED.TXT's first line, after "NXC installed ")

det_credits:
        call    d_out_begin
        ret     c
        ld      a,(det_page)
        call    map2
        ld      hl,credit_lines
        ld      de,$4000
        ld      bc,credit_lines_end - credit_lines
        ldir
        ld      hl,(credit_n)
        ld      (det_count),hl
        call    d_basic
        ld      de,DET_FOOT                 ; "loader 26.12.05  2026-12-01 9712cbf"
        ld      a,(loader_date)
        or      a
        jr      z,.rel
        ld      hl,s_loader
        call    d_copy0
        ld      hl,loader_date
        call    d_copy0
.rel:   xor     a
        ld      (de),a
        ld      (d_rec_e),de
        ld      hl,s_record
        call    open_read
        ret     c
        ld      (rd_fh),a
        xor     a
        ld      (rd_left),a
        call    rd_line
        push    af
        call    rd_close
        pop     af
        ret     c
        ld      hl,d_lineb                  ; "NXC installed "?
        ld      de,s_installed
.k:     ld      a,(de)
        or      a
        jr      z,.id
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        jr      .k
.id:    ld      de,(d_rec_e)
        ld      a,(DET_FOOT)
        or      a
        jr      z,.copy
        ld      a,' '
        ld      (de),a
        inc     de
        ld      (de),a
        inc     de
.copy:  ld      b,20
.c:     ld      a,(hl)
        or      a
        jr      z,.end
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
.end:   xor     a
        ld      (de),a
        ret

; The info page's lines (INSTALL.NEX's): column, colour, the rows more above it, the text; a column of 0 ends them.
credit_lines:
        db      16, L_LIME, 0, ".nxc", 0
        db      32, L_IVORY, 0, "loader, installer, launcher:", 0
        db      48, L_IVORY, 0, "Jon Attree", 0
        db      32, L_IVORY, 0, "each patch: its author, shown on", 0
        db      48, L_IVORY, 0, "its own menu", 0
        db      16, L_LIME, 5, "NexClash toolkit", 0
        db      32, L_IVORY, 0, "Dean Woodyatt (Bleugh.biz),", 0
        db      48, L_IVORY, 0, "with Jon Attree", 0
        db      32, L_IVORY, 0, "bleughb/nexclash, GPL-3.0-or-later", 0
        db      16, L_IVORY, 5, "Font: Press Start 2P", 0
        db      32, L_IVORY, 0, "Copyright 2012 The Press Start 2P", 0
        db      32, L_IVORY, 0, "Project Authors (cody@zone38.net),", 0
        db      32, L_IVORY, 0, "SIL Open Font License 1.1", 0
        db      16, L_LIME, 5, "Fogjaw Games", 0
        db      0
credit_lines_end:
credit_n:       dw      14

; ---- texts

s_favs:         db      "c:/nxc/_games/FAVS.", 0
s_recent:       db      "c:/nxc/_games/RECENT.", 0
s_txt:          db      "TXT", 0
s_new:          db      "NEW", 0
s_favs_magic:   db      "NXC favourites 1", 0
s_recent_magic: db      "NXC recent 1", 0
s_view:         db      "view ", 0
s_crlf:         db      13, 10, 0
s_nxc_slash:    db      "c:/nxc/", 0
s_record:       db      "c:/nxc/INSTALLED.TXT", 0
s_installed:    db      "NXC installed ", 0
s_loader:       db      "loader ", 0
s_when:         db      "_when"
s_patch:        db      "Patch: ", 0
s_colours_by:   db      "Colours: ", 0
s_nothing:      db      "Nothing more is known of this patch.", 0
s_game_file:    db      "Game file", 0
s_ready:        db      "Ready to play", 0
s_needed:       db      "Game needed", 0
s_changes_head: db      "What it changes", 0
s_options:      db      "Options", 0
s_cheats:       db      "Cheats", 0
s_tested:       db      "Tested", 0
s_changes:      db      "Changes", 0
s_credits_head: db      "Credits", 0
s_fix:          db      "Colour clash fix", 0
s_colours:      db      "Enhanced colours", 0
s_language:     db      "Language", 0
k_patch_by:     db      "patch_by=", 0
k_colours_by:   db      "colours_by=", 0
k_notes:        db      "notes=", 0
k_tested:       db      "tested=", 0
k_changes:      db      "changes=", 0
k_credit:       db      "credit=", 0
k_fix_label:    db      "fix_label=", 0
k_main_line:    db      "main_line=", 0
s_none:         db      "none", 0
k_colours_label: db     "colours_label=", 0
k_colours_on:   db      "colours_on=", 0
k_help_fix:     db      "fix=", 0
k_help_colours: db      "colours=", 0
k_help_colours_on: db   "colours_on=", 0
k_help_language: db     "language=", 0
k_help_toggle:  db      "toggle_", 0
k_help_trainer: db      "trainer_", 0
t_inf1:         db      "INF1"
t_prf1:         db      "PRF1"
t_hlp1:         db      "HLP1"
t_trn1:         db      "TRN1"
t_set2:         db      "SET2"
t_set3:         db      "SET3"

; ---- this part's variables (kept while the launcher runs)

d_alone:        dw      0                   ; d_find: the folder's one game
rc_n:           db      0                   ; recently played: how many, newest first
rc_list:        ds      RECENT_MAX * 2
rd_fh:          db      0
rd_left:        db      0
rd_at:          dw      0
wr_fh:          db      0
wr_n:           dw      0
wr_stem:        dw      0
d_game:         dw      0
d_val:          db      0                   ; the value page
d_out:          dw      0
d_x:            db      0
d_colour:       db      0
d_gap:          db      0
d_ready:        db      0
d_rec_e:        dw      0
dv_key:         dw      0
dv_end:         dw      0
dw_at:          dw      0
dw_src:         db      0                   ; the page d_wrap's text is in, if not this one
dw_start:       dw      0
dw_has:         db      0
dw_word:        dw      0
dw_wlen:        db      0
dw_len:         db      0
dw_end:         dw      0
dw_left:        dw      0
dw_to:          dw      0
d_cn:           db      0
d_found:                                    ; (cleared for each card)
d_blocks:       db      0
d_main:         db      0                   ; the menu's main line: 1, or 0 with main_line=none
d_hlp_got:      db      0                   ; HLP1 read (its first byte)
d_inf_at:       ds      8                   ; INF1's place and length in the patch
d_prf_at:       ds      8
d_c2:           db      0                   ; SET2 colours, language sets of the sprite build
d_l2:           db      0
d_bigk:         db      0                   ; the first SET3's kind, and how many of it
d_bign:         db      0
d_trn_n:        db      0
d_tog_n:        db      0
d_date:         ds      11
d_who:          ds      25
d_cby:          ds      25
d_found_end:
        ASSERT  d_found_end - d_found < 256
d_title:        ds      DET_WIDE + 1
d_pub:          ds      DET_WIDE + 1
d_ver:          ds      9
d_vtxt:         ds      40
d_acc:          ds      251
d_path:         ds      260
d_trn:          ds      TRN_KEEP * NAME_ROOM
d_tog:          ds      TOG_KEEP * NAME_ROOM
d_hkey:         ds      16
dw_line:        ds      40
d_keyb:         ds      210
d_nameb:        ds      40
d_stage:        ds      DET_STAGE_MAX
d_lineb         equ     d_stage             ; the two files' lines, and the record's first: d_stage is not in use then
d_rdbuf         equ     d_stage + 300       ; (read and written, never both at once)
d_wrbuf         equ     d_rdbuf
        ASSERT  D_LINE_MAX + 1 <= 300 && 300 + RD_SIZE <= DET_STAGE_MAX
det_end:
