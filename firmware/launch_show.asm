; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The show: a game's clip in the panel, from c:/nxc/_games/SHOW.IDX and its chunks SHOWnn.PAK (spec/SHOW-FORMAT.md;
; tools/show_pack.py's play is the reference). Once a ready game's picture (or card) is shown and has been held a
; moment, its clip plays: a reel looping, a wipe pair swept from the original to NexClash and back, or a card. A
; record at a time is read into the media page (a zx0 record decoded into the picture's page, idle by then), checked,
; and its columns drawn with that page at 0x4000 (MMU2, put back at once) and Layer 2's at 0x6000. One read or one
; frame's drawing between key reads: any move ends it (pic_close). SHOW.IDX is read and checked once, the first time
; it is wanted, and kept open; not there, damaged or not this GAMES.TXT's: no clip at all. A chunk missing or not its
; length, or a damaged record: that game's panel as it was, its clip not tried again until the cursor moves. Part of
; nxc.asm's launcher (launch.asm), bank 2.

SH_HEAD         equ 32                      ; SHOW.IDX: its header, an entry, a chunk's record
SH_ENTRY        equ 32
SH_CHUNK        equ 12
R_KEY           equ 1                       ; a record's flags
R_ZX0           equ 2
R_LOOP          equ 4
R_MORE          equ 8
SHOW_HOLD       equ 50                      ; frames the picture is shown before its clip
WIPE_STEP       equ 2                       ; columns the wipe's divider moves a frame
WIPE_HOLD       equ 50                      ; frames each side of the wipe is held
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
        ld      hl,show_head                ; NXSH, 1, 32, 32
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
        ld      hl,(show_head + 21)         ; a chunk's record 12, the panel 160 by 120
        ld      de,PIC_W << 8 | SH_CHUNK
        or      a
        sbc     hl,de
        jp      nz,show_shut
        ld      a,(show_head + 23)
        cp      PIC_H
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
        ld      a,(show_head + 20)          ; the row table's place: 32 + 12 C
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,de
        ld      de,SH_HEAD
        add     hl,de
        ld      (show_rt),hl
        ld      de,(game_count)             ; the entries': + 2 R
        add     hl,de
        add     hl,de
        ld      (show_et),hl
        ld      de,(show_head + 18)         ; its length: + 32 E + 4, below 64K
        ld      b,5
.x32:   ex      de,hl
        add     hl,hl
        ex      de,hl
        jp      c,show_shut
        djnz    .x32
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
        ld      (show_pos),hl
        ld      (show_pos + 2),hl
        ld      a,(show_fh)
        ld      hl,show_pos
        call    seek_to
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
        ld      hl,(show_rt)                ; the row table: GF_SHOW where a game has an entry
        call    show_seek16
        jp      c,show_shut
        ld      hl,(game_count)
        add     hl,hl
        ld      b,h
        ld      c,l
        ld      a,(show_fh)
        ld      hl,IOBUF
        call    read_to
        jp      c,show_shut
        ld      ix,IOBUF
        ld      hl,0
.row:   push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.good
        ld      a,(ix+0)
        and     (ix+1)
        inc     a
        jr      z,.none                     ; 0xFFFF: none
        push    hl
        call    game_entry
        inc     hl
        inc     hl
        inc     hl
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

; ---- a game's clip

; The cursor's game's picture or card is shown: if it is ready and has a clip, the clip next, once it has been held.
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

; Held long enough: its entry found and checked, its chunk opened, its first record next.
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
        ld      de,(show_rt)
        add     hl,de
        call    show_seek16
        jp      c,show_fail
        ld      a,(show_fh)
        ld      hl,show_at
        ld      bc,2
        call    read_to
        jp      c,show_fail
        ld      hl,(show_at)
        ld      (show_k),hl
        xor     a
        ld      (show_pref),a               ; the best type so far: reel 4, wipe reel 3, wipe 2, card 1
.entry: ld      hl,(show_k)                 ; each entry of this row
        ld      de,(show_head + 18)
        or      a
        sbc     hl,de
        jr      nc,.chosen
        ld      hl,(show_k)
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,(show_et)
        add     hl,de
        call    show_seek16
        jp      c,show_fail
        ld      a,(show_fh)
        ld      hl,show_try
        ld      bc,SH_ENTRY
        call    read_to
        jp      c,show_fail
        ld      hl,(show_try)
        ld      de,(pic_game)
        or      a
        sbc     hl,de
        jr      nz,.chosen
        ld      a,(show_try + 2)            ; its preference
        ld      hl,show_prefs - 1
        or      a
        jr      z,.next
        cp      5
        jr      nc,.next
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,(show_pref)
        cp      (hl)
        jr      nc,.next
        ld      a,(hl)
        ld      (show_pref),a
        ld      hl,show_try
        ld      de,show_e
        ld      bc,SH_ENTRY
        ldir
.next:  ld      hl,(show_k)
        inc     hl
        ld      (show_k),hl
        jr      .entry
.chosen:
        ld      a,(show_pref)
        or      a
        jp      z,show_fail
        ld      a,(show_e + 3)              ; its flags: loops, zx0, nothing else
        and     ~3
        jp      nz,show_fail
        ld      a,(show_e + 4)              ; W x H at x, y inside the panel
        or      a
        jp      z,show_fail
        ld      hl,show_e + 6
        add     a,(hl)
        jp      c,show_fail
        cp      PIC_W + 1
        jp      nc,show_fail
        ld      a,(show_e + 5)
        or      a
        jp      z,show_fail
        ld      hl,show_e + 7
        add     a,(hl)
        jp      c,show_fail
        cp      PIC_H + 1
        jp      nc,show_fail
        ld      a,(show_e + 11)             ; the launcher's palette
        or      a
        jp      nz,show_fail
        ld      a,(show_e + 12)             ; its chunk: in the table, and its length
        cp      27
        jp      nc,show_fail
        ld      (show_n),a
        ld      hl,SH_HEAD
        ld      a,(show_head + 20)
        ld      b,a
.chunk: ld      a,b
        or      a
        jp      z,show_fail
        push    bc
        push    hl
        call    show_seek16
        jr      c,.cfail
        ld      a,(show_fh)
        ld      hl,show_try
        ld      bc,SH_CHUNK
        call    read_to
.cfail: pop     hl
        pop     bc
        jp      c,show_fail
        ld      a,(show_n)
        ld      de,(show_try)
        cp      e
        jr      z,.found
        ld      de,SH_CHUNK
        add     hl,de
        dec     b
        jr      .chunk
.found: ld      a,(show_n)                  ; SHOWnn.PAK
        ld      b,'0' - 1
.ten:   inc     b
        sub     10
        jr      nc,.ten
        add     a,'0' + 10
        ld      (s_show_pak + 19),a
        ld      a,b
        ld      (s_show_pak + 18),a
        ld      hl,s_show_pak
        call    open_read
        jp      c,show_fail
        ld      (show_ch),a
        ld      de,show_try + 12            ; its length the table's
        call    length_of
        jp      c,show_fail
        ld      hl,show_try + 4
        ld      de,show_try + 12
        call    same4
        jp      nz,show_fail
        ld      hl,show_e + 16              ; its data inside it: 16 <= offset, offset + length <= the chunk's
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
        ld      de,show_e + 20
        call    add32
        ld      hl,show_try + 4             ; the chunk's length - the end: not below 0
        ld      de,show_try + 12
        ld      bc,4
        ldir
        ld      hl,show_try + 12
        ld      de,show_end
        call    sub32
        jp      c,show_fail
        ld      a,(show_page)               ; the media page, the first time
        or      a
        jr      nz,.page
        call    page_take
        jp      c,show_fail
        ld      (show_page),a
.page:  ld      a,NR_MMU2                   ; 0x4000's page, put back after each use
        call    nr_read
        ld      (show_mmu2),a
        xor     a
        ld      (show_have),a
        ld      (show_cont),a
        ld      (wipe_on),a
        call    pic_blank                   ; the clip on black
        ld      a,(show_e + 2)
        cp      2
        call    z,wipe_labels
        ld      a,PS_SHOW
        ld      (pic_state),a
        ret
show_prefs:     db      4, 2, 1, 3          ; by type: reel, wipe pair, card, wipe reel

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
        ld      hl,show_pos                 ; the entry's end: a card, or a reel that does not loop, stays
        ld      de,show_end
        call    same4
        jr      nz,show_read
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
        jp      z,wipe_step
        ld      a,$ff                       ; every column
        ld      (show_lim),a
        call    show_draw
        jp      c,show_fail
; A record drawn: the frame shown if it was its last, and the place of the next.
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
        ld      hl,show_e + 16              ; after the loop record: the entry's loop place (frame 1)
        ld      de,show_pos
        ld      bc,4
        ldir
        ld      hl,show_pos
        ld      de,show_e + 28
        jp      add32

; The next record: its header checked, its payload read into the media page and its check compared, a zx0 one
; decoded into the picture's page. show_buf: the page its columns are in.
show_read:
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
.have:  ld      a,1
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

; The record's columns from show_ptr drawn, those up to column show_lim; show_ptr left on the next. Carry if it is
; not a payload: a column out of order or past the clip, a span outside it, no end mark.
show_draw:
        ld      a,(show_buf)
        call    show_mmu2_at
        call    .cols
        jp      show_mmu2_back
.cols:  ld      hl,(show_ptr)
.col:   ld      a,h                         ; inside the record's page
        cp      $60
        jr      nc,.bad
        ld      a,(hl)
        cp      $ff
        jr      z,.end
        ld      c,a                         ; x: after the last, inside the clip, up to the limit
        ld      a,(show_lastx)
        cp      $ff
        jr      z,.first
        cp      c
        jr      nc,.bad
.first: ld      a,(show_e + 4)
        dec     a
        cp      c
        jr      c,.bad
        ld      a,(show_lim)
        cp      c
        jr      c,.held
        ld      a,c
        ld      (show_lastx),a
        inc     hl
        ld      b,(hl)                      ; its spans, at least 1
        inc     hl
        ld      a,b
        or      a
        jr      z,.bad
        push    hl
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
        jr      .col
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

; A wipe pair's record, a frame at a time: frame 0 at once; then frame 1's columns, and the loop record's back to
; frame 0, as a divider sweeping across passes them, a mark on the frame where it is.
wipe_step:
        ld      a,(show_rec + 2)
        and     R_KEY
        jr      z,.sweep
        ld      a,$ff                       ; frame 0: all of it
        ld      (show_lim),a
        call    show_draw
        jp      c,show_fail
        jp      show_done
.sweep: ld      a,(wipe_on)
        or      a
        jr      nz,.on
        ld      a,1                         ; the sweep begins
        ld      (wipe_on),a
        xor     a
        ld      (wipe_x),a
        ld      hl,(frames)
        ld      (wipe_t),hl
.on:    ld      hl,(frames)                 ; once a frame
        ld      de,(wipe_t)
        or      a
        sbc     hl,de
        ret     z
        ld      hl,(frames)
        ld      (wipe_t),hl
        call    wipe_mark_off
        ld      a,(wipe_x)
        ld      (show_lim),a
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

; The wipe's labels, under the picture where its publisher was: the original, then NexClash.
wipe_labels:
        ld      hl,INFO_X
        ld      a,INFO_Y + 17
        ld      bc,PANEL_COLS * 8
        ld      de,9 << 8 | L_BLACK
        call    rect
        ld      hl,t_original
        ld      a,INFO_Y + 18
        ld      c,L_IVORY
        call    info_text
        ld      hl,t_nexclash
        ld      de,INFO_RIGHT
        ld      a,INFO_Y + 18
        ld      c,L_LIME
        jp      text_right
