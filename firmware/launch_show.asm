; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The show: a game's clips in the panel, from c:/nxc/_games/SHOW.IDX and the game's own file SHOW/<L>/<NAME>.PAK
; (spec/SHOW-FORMAT.md; tools/show_pack.py's read_pack and play are the reference). Once a ready game's picture (or
; card) is shown and has been held a moment, its clips play: a game with a reel and a wipe shows the wipe once (a
; wipe pair held, swept from the original to NexClash, held; else a wipe reel's one round), then its reel looping;
; else its reel, wipe pair (swept there and back), wipe reel or card, looping. A record at a time is
; read into the media page (a zx0 record decoded into the picture's page, idle by then), checked, and its columns
; drawn with that page at 0x4000 (MMU2, put back at once) and Layer 2's at 0x6000. One read or one frame's drawing
; between key reads: any move ends it (pic_close). SHOW.IDX is read and checked once, the first time it is wanted, and
; kept open; not there, damaged or not this GAMES.TXT's: no clip at all. The game's file missing or not its length,
; or a damaged record: that game's panel as it was, its clips not tried again until the cursor moves. Part of
; nxc.asm's launcher (launch.asm), bank 2.

SH_HEAD         equ 32                      ; SHOW.IDX: its header, an entry
SH_ENTRY        equ 48
R_KEY           equ 1                       ; a record's flags
R_ZX0           equ 2
R_LOOP          equ 4
R_MORE          equ 8
SHOW_HOLD       equ 50                      ; frames the picture is shown before its clip
WIPE_STEP       equ 2                       ; columns the wipe's divider moves a frame
WIPE_HOLD       equ 50                      ; frames each side of the wipe is held
WIPE_RECS       equ 8                       ; records a wipe's way back may take
GF_SHOW         equ 8                       ; a game's flag: it has a clip
NR_MMU2         equ $52
show_e          equ SHOW_E                  ; the entry playing (in the dot command's 8K)

; ---- SHOW.IDX

; Read and checked, once: its magic, version and sizes, this GAMES.TXT's length and sum, a row for each game (and
; GAMES.TXT's every line a game here), its length, and its sum; then GF_SHOW set on each game with an entry. show_ok:
; 1 good, kept open as show_fh; 2 not to be used.
show_index:
        ld      a,2
        ld      (show_ok),a
        ld      hl,(games_rows)             ; each line a game, so that a row is a game's place
        ld      de,(game_count)
        or      a
        sbc     hl,de
        ret     nz
        ld      hl,s_show_idx
        call    open_read
        ret     c
        ld      (show_fh),a
        ld      de,show_len
        call    length_of
        jp      c,show_shut
        ld      a,(show_fh)
        ld      hl,show_head
        ld      bc,SH_HEAD
        call    read_to
        jp      c,show_shut
        ld      hl,show_head                ; NXSH, 1, 32, 48
        ld      de,s_show_magic
        call    same4
        jp      nz,show_shut
        ld      hl,(show_head + 4)
        ld      de,SH_HEAD << 8 | 1
        or      a
        sbc     hl,de
        jp      nz,show_shut
        ld      a,(show_head + 6)
        cp      SH_ENTRY
        jp      nz,show_shut
        ld      hl,(show_head + 20)         ; 0, 0, the panel 160 by 120
        ld      a,h
        or      l
        jp      nz,show_shut
        ld      hl,(show_head + 22)
        ld      de,PIC_H << 8 | PIC_W
        sbc     hl,de                       ; (no carry from OR)
        jp      nz,show_shut
        ld      hl,show_head + 8            ; this GAMES.TXT's
        ld      de,games_len
        call    same4
        jp      nz,show_shut
        ld      hl,show_head + 12
        ld      de,games_sum
        call    same4
        jp      nz,show_shut
        ld      hl,(show_head + 16)         ; a row a game
        ld      de,(game_count)
        or      a
        sbc     hl,de
        jp      nz,show_shut
        add     hl,de                       ; the entries' place: 32 + 2 R
        add     hl,hl
        ld      de,SH_HEAD
        add     hl,de
        ld      (show_et),hl
        ld      hl,(show_head + 18)         ; its length: + 48 E + 4, below 64K
        ld      d,h
        ld      e,l
        add     hl,hl
        jp      c,show_shut
        add     hl,de                       ; 3 E
        jp      c,show_shut
        ld      b,4
.x16:   add     hl,hl
        jp      c,show_shut
        djnz    .x16
        ld      de,(show_et)
        add     hl,de
        jp      c,show_shut
        ld      de,4
        add     hl,de
        jp      c,show_shut
        ex      de,hl
        ld      hl,(show_len + 2)
        ld      a,h
        or      l
        jp      nz,show_shut
        ld      hl,(show_len)
        or      a
        sbc     hl,de
        jp      nz,show_shut
        call    sum_start                   ; its sum, of all but its last 4 bytes
        ld      hl,0
        call    show_seek16
        jp      c,show_shut
        ld      hl,(show_len)
        ld      de,-4
        add     hl,de
.sum:   ld      a,h
        or      l
        jr      z,.summed
        ld      bc,IOBUF_SIZE
        push    hl
        sbc     hl,bc                       ; (no carry from OR)
        pop     hl
        jr      nc,.part
        ld      b,h
        ld      c,l
.part:  push    hl
        push    bc
        ld      a,(show_fh)
        ld      hl,IOBUF
        call    read_to
        pop     de
        jr      c,.fail
        ld      a,b
        cp      d
        jr      nz,.fail
        ld      a,c
        cp      e
        jr      nz,.fail
        ld      hl,IOBUF
        push    de
        call    sum_add                     ; (which takes DE)
        pop     de
        pop     hl
        or      a
        sbc     hl,de
        jr      .sum
.fail:  pop     hl
        jp      show_shut
.summed:
        ld      a,(show_fh)                 ; its last 4: the sum
        ld      hl,IOBUF
        ld      bc,4
        call    read_to
        jp      c,show_shut
        ld      hl,IOBUF
        ld      de,sum_acc
        call    same4
        jp      nz,show_shut
        ld      hl,SH_HEAD                  ; the row table: GF_SHOW where a game has an entry
        call    show_seek16
        jp      c,show_shut
        ld      ix,IOBUF + IOBUF_SIZE       ; (a piece at a time)
        ld      hl,0
.row:   push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.good
        push    ix
        pop     bc
        ld      a,b
        cp      high (IOBUF + IOBUF_SIZE)
        jr      c,.have
        push    hl
        ld      a,(show_fh)
        ld      hl,IOBUF
        ld      bc,IOBUF_SIZE
        call    read_to
        pop     hl
        jp      c,show_shut
        ld      ix,IOBUF
.have:
        ld      a,(ix+0)
        and     (ix+1)
        inc     a
        jr      z,.none                     ; 0xFFFF: none
        push    hl
        ld      a,GT_FLAGS
        call    entry_at
        set     3,(hl)                      ; GF_SHOW
        pop     hl
.none:  inc     ix
        inc     ix
        inc     hl
        jr      .row
.good:  ld      a,1
        ld      (show_ok),a
        ret

; SHOW.IDX unused: closed, and never asked again.
show_shut:
        ld      a,2
        ld      (show_ok),a
        ld      hl,show_fh
        jp      close_at

; HL: a place in SHOW.IDX, below 64K: its handle seeked there. Carry if it cannot be.
show_seek16:
        ld      (show_at),hl
        ld      hl,0
        ld      (show_at + 2),hl
        ld      a,(show_fh)
        ld      hl,show_at
        jp      seek_to

; HL: an entry's number. Its 48 bytes into show_try; carry if they cannot be read.
show_entry:
        ld      d,h                         ; its place: entries' + 48 n
        ld      e,l
        add     hl,hl
        add     hl,de
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,(show_et)
        add     hl,de
        call    show_seek16
        ret     c
        ld      a,(show_fh)
        ld      hl,show_try
        ld      bc,SH_ENTRY
        jp      read_to

; ---- a game's clips

; The cursor's game's picture or card is shown: if it is ready and has a clip, its clips next, once it has been held.
show_after:
        xor     a
        ld      (pic_state),a
        ld      a,(show_ok)
        cp      2
        ret     z
        ld      hl,(pic_game)
        call    game_flags
        and     GF_READY
        ret     z
        ld      hl,(pic_game)
        ld      de,(show_bad)
        or      a
        sbc     hl,de
        ret     z
        ld      a,(show_ok)
        or      a
        call    z,show_index
        ld      hl,(pic_game)
        call    game_flags
        and     GF_SHOW
        ret     z
        ld      hl,(frames)
        ld      (show_t),hl
        ld      a,PS_SHOW_WAIT
        ld      (pic_state),a
        ret

; Held long enough: the game's entries counted, its file opened and its first clip started.
show_start:
        ld      hl,(frames)
        ld      de,(show_t)
        or      a
        sbc     hl,de
        ld      de,SHOW_HOLD
        sbc     hl,de
        ret     c
        ld      hl,(pic_game)               ; its first entry
        add     hl,hl
        ld      de,SH_HEAD
        add     hl,de
        call    show_seek16
        jp      c,show_fail
        ld      a,(show_fh)
        ld      hl,show_at
        ld      bc,2
        call    read_to
        jp      c,show_fail
        ld      hl,(show_at)
        ld      (show_first),hl
        ld      hl,show_types               ; which it has: each type's entry, from the first ($ff none)
        ld      b,4
.clear: ld      (hl),$ff
        inc     hl
        djnz    .clear
        xor     a                           ; (at most 4, one of each type)
        ld      (show_then),a
.count: ld      a,(show_then)
        cp      4
        jr      z,.counted
        ld      e,a
        ld      d,0
        ld      hl,(show_first)
        add     hl,de
        ld      de,(show_head + 18)
        or      a
        sbc     hl,de
        jr      nc,.counted
        add     hl,de
        call    show_entry
        jp      c,show_fail
        ld      hl,(show_try)
        ld      de,(pic_game)
        or      a
        sbc     hl,de
        jr      nz,.counted
        ld      a,(show_try + 2)
        dec     a
        cp      4
        jp      nc,show_fail
        ld      e,a
        ld      d,0
        ld      hl,show_types
        add     hl,de
        ld      a,(show_then)
        ld      (hl),a
        inc     a
        ld      (show_then),a
        jr      .count
.counted:
        ld      a,(show_then)
        or      a
        jp      z,show_fail
        ld      hl,(show_types)             ; L reel, H wipe pair
        ld      a,(show_types + 3)          ; the wipe: the pair, else the wipe reel
        inc     h
        jr      z,.wipe
        dec     h
        ld      a,h
.wipe:  ld      h,a
        ld      a,l                         ; a reel and a wipe: the wipe once, then the reel
        inc     a
        jr      z,.alone
        ld      a,h
        inc     a
        jr      z,.alone
        ld      a,l
        ld      (show_then),a
        ld      a,h
        jr      .chosen
.alone: ld      a,$ff                       ; else one, looping: the reel, wipe pair, wipe reel or card
        ld      (show_then),a
        ld      hl,show_types
        ld      b,4
.pick:  ld      a,(hl)
        inc     a
        jr      nz,.found
        inc     hl
        djnz    .pick
.found: dec     a
.chosen:
        ld      e,a
        ld      d,0
        ld      hl,(show_first)
        add     hl,de
        ld      (show_k),hl
        ld      hl,(show_first)             ; its file: the first entry's letter and name
        call    show_entry
        jp      c,show_fail
        ld      a,(show_try + 12)           ; A to Z, or 0
        cp      '0'
        jr      z,.letter
        cp      'A'
        jp      c,show_fail
        cp      'Z' + 1
        jp      nc,show_fail
.letter:
        ld      (s_show_pak + 19),a
        ld      hl,show_try + 16            ; 8 of 0-9 and A-F
        ld      de,s_show_pak + 21
        ld      b,8
.name:  ld      a,(hl)
        call    is_digit
        jr      c,.hex
        cp      'A'
        jp      c,show_fail
        cp      'F' + 1
        jp      nc,show_fail
.hex:   ld      (de),a
        inc     hl
        inc     de
        djnz    .name
        ld      hl,s_show_pak
        call    open_read
        jp      c,show_fail
        ld      (show_ch),a
        ld      de,show_flen                ; its length the entry's
        call    length_of
        jp      c,show_fail
        ld      hl,show_flen
        ld      de,show_try + 24
        call    same4
        jp      nz,show_fail
        ld      a,(show_page)               ; the media page, the first time
        or      a
        jr      nz,.page
        call    page_take
        jp      c,show_fail
        ld      (show_page),a
.page:  ld      a,NR_MMU2                   ; 0x4000's page, put back after each use
        call    nr_read
        ld      (show_mmu2),a
        ld      a,PS_SHOW
        ld      (pic_state),a
        ld      hl,(show_k)
; HL: an entry of the game's. It checked (and its file the first's), and started: the panel black, its first record
; next; a wipe's labels under the picture, else the game's own lines there.
show_begin:
        ld      (show_k),hl
        call    show_entry
        jp      c,show_fail
        ld      hl,(show_try)               ; the game's
        ld      de,(pic_game)
        or      a
        sbc     hl,de
        jp      nz,show_fail
        ld      a,(show_try + 2)            ; a type of the four
        dec     a
        cp      4
        jp      nc,show_fail
        ld      a,(show_try + 3)            ; its flags: loops, zx0, nothing else
        and     ~3
        jp      nz,show_fail
        ld      a,(show_try + 4)            ; W x H at x, y inside the panel
        or      a
        jp      z,show_fail
        ld      hl,show_try + 6
        add     a,(hl)
        jp      c,show_fail
        cp      PIC_W + 1
        jp      nc,show_fail
        ld      a,(show_try + 5)
        or      a
        jp      z,show_fail
        ld      hl,show_try + 7
        add     a,(hl)
        jp      c,show_fail
        cp      PIC_H + 1
        jp      nc,show_fail
        ld      a,(show_try + 11)           ; the launcher's palette
        or      a
        jp      nz,show_fail
        ld      hl,show_try + 24            ; its file the one open: its length
        ld      de,show_flen
        call    same4
        jp      nz,show_fail
        ld      hl,show_try                 ; the entry, to play
        ld      de,show_e
        ld      bc,SH_ENTRY
        ldir
        ld      hl,show_e + 32              ; its data inside the file: 16 <= offset, offset + length <= its length
        ld      de,show_pos
        ld      bc,4
        ldir
        ld      hl,show_pos + 2
        ld      a,(hl)
        inc     hl
        or      (hl)
        jr      nz,.past16
        ld      hl,(show_pos)
        ld      de,16
        or      a
        sbc     hl,de
        jp      c,show_fail
.past16:
        ld      hl,show_pos
        ld      de,show_end
        ld      bc,4
        ldir
        ld      hl,show_end
        ld      de,show_e + 36
        call    add32
        jp      c,show_fail
        ld      hl,show_flen                ; its length - the end: not below 0
        ld      de,show_at
        ld      bc,4
        ldir
        ld      hl,show_at
        ld      de,show_end
        call    sub32
        jp      c,show_fail
        xor     a
        ld      (show_have),a
        ld      (show_cont),a
        ld      (wipe_on),a
        call    pic_blank                   ; the clip on black
        ld      a,(show_e + 2)              ; a wipe's labels
        cp      2
        jp      z,wipe_labels
        cp      4
        jp      z,wipe_labels
        jp      info_again

; The clip will not play: the game's panel as it was (its picture drawn again), and not tried again until the
; cursor moves.
show_fail:
        ld      hl,(pic_game)
        ld      (show_bad),hl
        ld      a,(show_mmu2)               ; (0x4000 as it was, if it had been changed)
        or      a
        jr      z,.mmu
        ld      e,a
        ld      a,NR_MMU2
        call    nr_write
.mmu:   ld      a,1
        ld      (rapid),a
        jp      draw_panel

; A frame's worth: its next record read, or drawn once its frame is due.
show_step:
        ld      a,(show_have)
        or      a
        jr      nz,.due
        ld      hl,show_pos                 ; the entry's end: a card, or a reel that does not loop
        ld      de,show_end
        call    same4
        jp      nz,show_read
        xor     a
        ld      (pic_state),a
        ld      hl,show_ch
        jp      close_at
.due:   ld      a,(show_cont)               ; a frame's next record: at once
        or      a
        jr      nz,.draw
        ld      a,(wipe_on)
        or      a
        jr      nz,.draw
        ld      a,(show_e + 2)              ; a wipe pair holds each side
        cp      2
        ld      a,WIPE_HOLD
        jr      z,.wait
        ld      a,(show_e + 10)             ; else its period
.wait:  ld      e,a
        ld      d,0
        ld      hl,(frames)
        ld      bc,(show_t)
        or      a
        sbc     hl,bc
        sbc     hl,de
        ret     c
.draw:  ld      a,(show_e + 2)
        cp      2
        jr      nz,.reel
        ld      a,(show_rec + 2)            ; a wipe pair once: after NexClash held, the reel
        and     R_LOOP
        jp      z,wipe_step
        ld      a,(wipe_on)
        or      a
        jp      nz,wipe_step
        ld      a,(show_then)
        inc     a
        jp      z,wipe_step
        jr      show_next
.reel:
        ld      hl,$ff00                    ; every column
        ld      (show_lo),hl
        call    show_draw
        jp      c,show_fail
; A record drawn: the frame shown if it was its last, and the place of the next; at the end of a round, the game's
; next clip once this one has played ENTRY_FRAMES.
show_done:
        xor     a
        ld      (show_have),a
        ld      a,(show_rec + 2)
        and     R_MORE
        ld      (show_cont),a
        ret     nz
        ld      hl,(frames)
        ld      (show_t),hl
        ld      a,(show_rec + 2)
        and     R_LOOP
        ret     z
        ld      a,4                         ; at each loop, the pass over the folders gets a turn
        ld      (show_bgturn),a
        ld      hl,show_e + 32              ; after the loop record: the entry's loop place (frame 1)
        ld      de,show_pos
        ld      bc,4
        ldir
        ld      hl,show_pos
        ld      de,show_e + 44
        call    add32
        ld      a,(show_then)               ; a wipe reel's round, once: the reel next
        inc     a
        ret     z
; The wipe shown once: the game's reel, looping from now on.
show_next:
        ld      a,(show_then)
        ld      e,a
        ld      d,0
        ld      a,$ff
        ld      (show_then),a
        ld      hl,(show_first)
        add     hl,de
        jp      show_begin

; HL: a place in the game's file. The next record read from there (show_read).
show_read_at:
        ld      de,show_pos
        ld      bc,4
        ldir
; The next record: its header checked, its payload read into the media page and its check compared, a zx0 one
; decoded into the picture's page. show_buf: the page its columns are in; show_fx: its first column.
show_read:
        ld      hl,show_pos                 ; (where it was)
        ld      de,show_rpos
        ld      bc,4
        ldir
        ld      a,(show_ch)
        ld      hl,show_pos
        call    seek_to
        jp      c,show_fail
        ld      a,(show_ch)
        ld      hl,show_rec
        ld      bc,5
        call    read_to
        jp      c,show_fail
        ld      a,c
        cp      5
        jp      nz,show_fail
        ld      a,(show_rec + 2)            ; known flags only
        and     $f0
        jp      nz,show_fail
        ld      hl,(show_rec)               ; 5 + S within a page, and within the entry
        ld      a,h
        or      l
        jp      z,show_fail
        ld      de,8192 - 5 + 1
        or      a
        sbc     hl,de
        jp      nc,show_fail
        ld      hl,(show_rec)
        ld      de,5
        add     hl,de
        ld      b,h
        ld      c,l
        ld      hl,work32
        call    set32
        ld      hl,show_pos
        ld      de,work32
        call    add32
        ld      hl,show_end                 ; (end - next place: not below 0)
        ld      de,show_at
        ld      bc,4
        ldir
        ld      hl,show_at
        ld      de,show_pos
        call    sub32
        jp      c,show_fail
        ld      a,(show_page)
        ld      (show_buf),a
        call    map3
        ld      a,(show_ch)
        ld      hl,$6000
        ld      bc,(show_rec)
        call    read_to
        jp      c,show_fail
        ld      hl,(show_rec)
        or      a
        sbc     hl,bc
        jp      nz,show_fail
        call    sum_start                   ; its check: the two halves of its sum XORed
        ld      hl,$6000
        ld      bc,(show_rec)
        call    sum_add
        ld      hl,(sum_acc)
        ld      de,(sum_acc + 2)
        ld      a,h
        xor     d
        ld      h,a
        ld      a,l
        xor     e
        ld      l,a
        ld      de,(show_rec + 3)
        or      a
        sbc     hl,de
        jp      nz,show_fail
        ld      a,(show_rec + 2)
        and     R_ZX0
        jr      z,.have
        ld      hl,(show_rec)               ; zx0: its decoded length, then the stream, into the picture's page
        ld      de,3
        or      a
        sbc     hl,de
        jp      c,show_fail
        ld      hl,($6000)
        ld      (show_zn),hl
        ld      de,8192 + 1
        or      a
        sbc     hl,de
        jp      nc,show_fail
        call    show_mmu2_buf               ; the media page at 0x4000, the picture's at 0x6000
        ld      a,(pic_page)
        ld      (show_buf),a
        call    map3
        ld      hl,$4002
        ld      de,$6000
        call    zx0_mem
        call    show_mmu2_back
        ld      hl,-$6000                   ; it made its decoded length
        add     hl,de
        ld      de,(show_zn)
        or      a
        sbc     hl,de
        jp      nz,show_fail
.have:  ld      a,($6000)                   ; (its first column, the buffer still at 0x6000)
        ld      (show_fx),a
        ld      a,1
        ld      (show_have),a
        ld      hl,$4000                    ; its columns, at 0x4000 when drawn
        ld      (show_ptr),hl
        ld      a,$ff
        ld      (show_lastx),a
        ret

; The page show_buf (the media page) at 0x4000; then show_mmu2_back puts 0x4000's own back.
show_mmu2_buf:
        ld      a,(show_page)
show_mmu2_at:
        ld      e,a
        ld      a,NR_MMU2
        jp      nr_write
show_mmu2_back:
        push    de
        ld      a,(show_mmu2)
        ld      e,a
        ld      a,NR_MMU2
        call    nr_write
        pop     de
        ret

; The record's columns from show_ptr: those from show_lo to show_hi drawn, those before passed over; show_ptr left
; on the first after show_hi. Carry if it is not a payload: a column out of order or past the clip, a span outside
; it, no end mark.
show_draw:
        ld      a,(show_buf)
        call    show_mmu2_at
        call    .cols
        jp      show_mmu2_back
.cols:  ld      hl,(show_ptr)
.col:   ld      a,h                         ; inside the record's page
        cp      $60
        jp      nc,.bad
        ld      a,(hl)
        cp      $ff
        jp      z,.end
        ld      c,a                         ; x: after the last, inside the clip, up to the limit
        ld      a,(show_lastx)
        cp      $ff
        jr      z,.first
        cp      c
        jp      nc,.bad
.first: ld      a,(show_e + 4)
        dec     a
        cp      c
        jp      c,.bad
        ld      a,(show_hi)
        cp      c
        jp      c,.held
        ld      a,c
        ld      (show_lastx),a
        inc     hl
        ld      b,(hl)                      ; its spans, at least 1
        inc     hl
        ld      a,b
        or      a
        jr      z,.bad
        ld      a,(show_lo)                 ; before show_lo: passed over
        cp      c
        jr      z,.draw
        jr      nc,.skip
.draw:  push    hl
        push    bc
        ld      a,(show_e + 6)              ; Layer 2's column: PIC_X + entry x + x
        add     a,c
        ld      l,a
        ld      h,0
        ld      de,PIC_X
        add     hl,de
        call    col_map
        ld      a,h
        ld      (show_colh),a
        pop     bc
        pop     hl
.span:  push    bc
        ld      a,(hl)                      ; y, then its count: inside the clip
        ld      c,a
        inc     hl
        ld      a,(hl)
        inc     hl
        ld      b,a
        and     $7f
        jr      z,.badp
        add     a,c
        jr      c,.badp
        ld      e,a
        ld      a,(show_e + 5)
        cp      e
        jr      c,.badp
        ld      a,(show_e + 7)              ; DE: Layer 2 at PIC_Y + entry y + y
        add     a,c
        add     a,PIC_Y
        ld      e,a
        ld      a,(show_colh)
        ld      d,a
        ld      a,b
        and     $7f
        ld      c,a
        bit     7,b
        ld      b,0
        jr      nz,.fill
        ldir                                ; c pixels
        jr      .spanned
.fill:  ld      a,(hl)                      ; one pixel, c times
        inc     hl
.f:     ld      (de),a
        inc     e
        dec     c
        jr      nz,.f
.spanned:
        pop     bc
        djnz    .span
        jp      .col
.skip:  inc     hl                          ; a column passed over: its spans, not drawn
        ld      a,(hl)
        inc     hl
        bit     7,a
        jr      nz,.one
        and     $7f
        add     a,l
        ld      l,a
        jr      nc,.next
        inc     h
        jr      .next
.one:   inc     hl
.next:  djnz    .skip
        jp      .col
.badp:  pop     bc
.bad:   scf
        ret
.end:   ld      (show_ptr),hl
        or      a                           ; (the end mark: the record done)
        ld      a,1
        ld      (show_ended),a
        ret
.held:  ld      (show_ptr),hl
        xor     a
        ld      (show_ended),a              ; (columns past the limit wait)
        ret

; ---- the wipe pair

; Its frame 0 at once; then frame 1's columns as a divider sweeps from the left, so that NexClash is left of it and
; the original right; held; then the loop record's (frame 0 again) as it sweeps back from the right, its records
; (a frame may take several) from the last; a mark on the frame where the divider is.
wipe_step:
        ld      a,(show_rec + 2)
        and     R_KEY
        jr      z,.sweep
        ld      hl,$ff00                    ; frame 0: all of it
        ld      (show_lo),hl
        call    show_draw
        jp      c,show_fail
        jp      show_done
.sweep: ld      a,(wipe_on)
        or      a
        jr      nz,.on
        ld      a,(show_rec + 2)            ; the sweep begins: from the left, or back from the right
        and     R_LOOP
        ld      (wipe_back),a
        ld      a,1
        ld      (wipe_on),a
        xor     a
        ld      (wipe_x),a
        ld      hl,(frames)
        ld      (wipe_t),hl
        ld      a,(wipe_back)
        or      a
        jr      z,.on
        call    wipe_records                ; back: its records found, the last read
        ret     c
        ld      a,(show_e + 4)
        ld      (wipe_x),a
        ret
.on:    ld      hl,(frames)                 ; once a frame
        ld      de,(wipe_t)
        or      a
        sbc     hl,de
        ret     z
        ld      hl,(frames)
        ld      (wipe_t),hl
        call    wipe_mark_off
        ld      a,(wipe_back)
        or      a
        jr      nz,.back
        ld      a,(wipe_x)                  ; from the left: up to the divider
        ld      h,a
        ld      l,0
        ld      (show_lo),hl
        call    show_draw
        jp      c,show_fail
        ld      a,(show_ended)
        or      a
        jr      nz,.done
        ld      a,(wipe_x)
        add     a,WIPE_STEP
        ld      (wipe_x),a
        jp      wipe_mark_on
.done:  ld      a,(show_rec + 2)            ; the frame's last record: the sweep over
        and     R_MORE
        jp      nz,show_done
        ld      (wipe_on),a
        jp      show_done
.back:  ld      a,(wipe_x)                  ; back from the right: the columns between it and where it was
        or      a
        jr      z,.over
        ld      h,a
        dec     h
        sub     WIPE_STEP
        jr      nc,.lo
        xor     a
.lo:    ld      (wipe_x),a
        ld      l,a
        ld      (show_lo),hl
.rec:   ld      hl,$4000                    ; this record from its start
        ld      (show_ptr),hl
        ld      a,$ff
        ld      (show_lastx),a
        call    show_draw
        jp      c,show_fail
        ld      a,(wipe_x)                  ; down to its first column: the record before, the same columns
        ld      hl,show_fx
        cp      (hl)
        jr      z,.prev
        jp      nc,wipe_mark_on
.prev:  ld      a,(wipe_rn)
        or      a
        jp      z,wipe_mark_on
        dec     a
        ld      (wipe_rn),a
        call    wipe_load
        ret     c
        jr      .rec
.over:  xor     a                           ; all of it back: frame 0 shown, a round's end (as after a loop record)
        ld      (wipe_on),a
        ld      (show_have),a
        ld      a,R_LOOP
        ld      (show_rec + 2),a
        jp      show_done

; The way back's records: their places from this one's while each says more follows, at most WIPE_RECS; the last
; read. Carry (the clip ended) if they cannot be.
wipe_records:
        ld      hl,show_rpos                ; the first: this one
        ld      de,wipe_pos
        ld      bc,4
        ldir
        xor     a
        ld      (wipe_rn),a
.more:  ld      a,(show_rec + 2)
        and     R_MORE
        jr      z,.last
        ld      a,(wipe_rn)                 ; the next: after it
        inc     a
        cp      WIPE_RECS
        jr      nc,wipe_fail
        ld      (wipe_rn),a
        call    wipe_place
        ex      de,hl
        ld      hl,show_pos
        ld      bc,4
        ldir
        ld      a,(show_ch)
        ld      hl,show_pos
        call    seek_to
        jr      c,wipe_fail
        ld      a,(show_ch)                 ; its head alone
        ld      hl,show_rec
        ld      bc,5
        call    read_to
        jr      c,wipe_fail
        ld      hl,(show_rec)
        ld      de,5
        add     hl,de
        ld      b,h
        ld      c,l
        ld      hl,work32
        call    set32
        ld      hl,show_pos
        ld      de,work32
        call    add32
        jr      .more
.last:  ld      hl,show_pos                 ; after the last: where the clip goes on
        ld      de,wipe_after
        ld      bc,4
        ldir
        ld      a,(wipe_rn)
        or      a
        ret     z                           ; (one record: read already)
; Record wipe_rn of the way back read. Carry if it could not be (the clip ended).
wipe_load:
        ld      a,(wipe_rn)
        call    wipe_place
        call    show_read_at
        ld      a,(pic_state)
        cp      PS_SHOW
        scf
        ret     nz
        or      a
        ret
wipe_fail:
        call    show_fail
        scf
        ret

; A: a record of the way back. HL: its place in wipe_pos.
wipe_place:
        add     a,a
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,wipe_pos
        add     hl,de
        ret

; The divider's mark: ivory on the frame above and below the picture and the gap inside it, at its column; off,
; the frame lime and the gap black again.
wipe_mark_on:
        ld      bc,L_IVORY << 8 | L_IVORY
        jr      wipe_mark
wipe_mark_off:
        ld      bc,L_BLACK << 8 | L_LIME
wipe_mark:
        ld      a,(wipe_x)
        ld      hl,show_e + 4
        cp      (hl)
        ret     nc
        ld      hl,show_e + 6
        add     a,(hl)
        ld      l,a
        ld      h,0
        ld      de,PIC_X
        add     hl,de
        push    bc
        call    col_map
        pop     bc
        ld      l,FRAME_Y                   ; C the frame's, B the gap's
        ld      (hl),c
        inc     l
        ld      (hl),b
        ld      l,FRAME_Y + FRAME_H - 2
        ld      (hl),b
        inc     l
        ld      (hl),c
        ret

; A wipe's labels, under the picture where its publisher was: NexClash, then the original.
wipe_labels:
        call    info_again
        ld      hl,INFO_X
        ld      a,INFO_Y + 17
        ld      bc,PANEL_COLS * 8
        ld      de,9 << 8 | L_BLACK
        call    rect
        ld      hl,t_nexclash
        ld      a,INFO_Y + 18
        ld      c,L_LIME
        call    info_text
        ld      hl,t_original
        ld      de,INFO_RIGHT
        ld      a,INFO_Y + 18
        ld      c,L_IVORY
        jp      text_right

; The game's own lines under the picture again (a wipe's labels gone).
info_again:
        ld      hl,FRAME_X
        ld      a,INFO_Y - 2
        ld      bc,FRAME_W
        ld      de,(FOOT_RULE_Y - INFO_Y + 1) << 8 | L_BLACK
        call    rect
        ld      hl,(pic_game)
        call    fetch_line
        ld      hl,(pic_game)
        call    game_flags
        ld      (row_flags),a
        jp      draw_info
