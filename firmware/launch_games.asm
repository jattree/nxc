; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The launcher's games: c:/nxc/_games/GAMES.TXT read into pages (each line its fields, each ended by a 0, and a line
; never across two pages; the files a game accepts, the longest field by far, stay on the card, and the line has where
; they are in the file: ACC_AT, read by targets_prepare), c:/nxc/NEWS.TXT's marks, the loader's date, each game's folder looked at for its files,
; and the hand-off file. tools/nxc_launcher.py holds the same rules. Part of nxc.asm's launcher (launch.asm).

FIELDS          equ 9                       ; title, folder, name, publisher, version, screen, badges, trainers, accepts
F_TITLE         equ 0
F_FOLDER        equ 1
F_NAME          equ 2
F_PUBLISHER     equ 3
F_VERSION       equ 4
F_SCREEN        equ 5
F_BADGES        equ 6
F_TRAINERS      equ 7
F_ACCEPTS       equ 8                       ; in a page: where it is in GAMES.TXT, 7 bits a byte, bit 7 set, the lowest
ACC_AT          equ 4                       ; first (ACC_AT bytes)

; ---- lines of a file

; HL: a file's name in full; DE: what to call for each line, with it in LINE (line_len long; line_over if it was
; longer than LINE_MAX, and cut there). Lines end in LF; a CR before it is dropped. GAMES.TXT (lines_sum): its length
; and sum as well, the cache's key, and for each line line_at, where it starts, line_from, the sums there, and line_n,
; its length (line_key). Carry if the file cannot be opened.
lines_of:
        ld      (line_call),de
        call    open_read
        ret     c
        ld      (fh),a
        xor     a
        ld      (line_over),a
        ld      h,a
        ld      l,a
        ld      (line_len),hl
        ld      (line_at),hl
        ld      (line_at + 2),hl
        call    line_mark
.chunk: call    ident_tick                  ; (the ident runs on while files are read)
        ld      a,(fh)
        ld      hl,IOBUF
        ld      bc,IOBUF_SIZE
        call    read_to
        jr      c,.end
        ld      a,b
        or      c
        jr      z,.end
        ld      a,(lines_sum)
        or      a
        jr      z,.lines
        push    bc
        ld      hl,work32
        call    set32
        ld      hl,games_len
        ld      de,work32
        call    add32
        pop     bc
.lines: ld      hl,IOBUF
.next:  ld      a,b                         ; to the next LF, or the piece's end
        or      c
        jr      z,.chunk
        ld      d,h
        ld      e,l
        ld      a,10
        cpir
        push    bc
        push    hl
        push    af
        call    line_add
        pop     af
        push    af
        jr      nz,.piece
        dec     hl                          ; (without the LF)
.piece: or      a
        sbc     hl,de
        call    .keep
        pop     af
        call    z,.line
        pop     hl
        pop     bc
        jr      .next
.end:   ld      hl,(line_len)               ; a last line with no LF
        ld      a,h
        or      l
        call    nz,.go_line
        ld      hl,fh
        call    close_at
        or      a
        ret
.keep:  push    hl                          ; HL bytes at DE after what LINE has, to LINE_MAX
        ld      hl,LINE_MAX
        ld      bc,(line_len)
        or      a
        sbc     hl,bc                       ; the room
        pop     bc
        push    hl
        sbc     hl,bc
        pop     hl
        jr      nc,.fits
        ld      a,1
        ld      (line_over),a
        ld      b,h
        ld      c,l
.fits:  ld      a,b
        or      c
        ret     z
        push    de
        ld      hl,(line_len)
        ld      de,LINE
        add     hl,de
        ex      de,hl
        pop     hl
        ldir
        ld      hl,-LINE
        add     hl,de
        ld      (line_len),hl
        ret
.line:  call    .go_line                    ; a line's end: BC, on the stack, the bytes left after it
        pop     de                          ; (the return)
        pop     hl
        pop     bc
        push    bc
        push    hl
        push    de
        ld      hl,(games_len)              ; the next starts there
        or      a
        sbc     hl,bc
        ld      (line_at),hl
        ld      hl,(games_len + 2)
        ld      bc,0
        sbc     hl,bc
        ld      (line_at + 2),hl
; The next line starts here.
line_mark:
        ld      hl,sum_acc
        ld      de,line_from
        ld      bc,4
        ldir
        ld      (line_n),bc
        ret
; GAMES.TXT: the bytes from DE to HL into the sums and the line's length. Keeps DE and HL.
line_add:
        ld      a,(lines_sum)
        or      a
        ret     z
        push    hl
        push    de
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      hl,(line_n)
        add     hl,bc
        ld      (line_n),hl
        ex      de,hl
        call    sum_add
        pop     de
        pop     hl
        ret
lines_of.go_line:                           ; its end, without its CR, then the call
        ld      hl,(line_len)
        ld      a,h
        or      l
        jr      z,.ended
        ld      de,LINE - 1
        add     hl,de
        ld      a,(hl)
        cp      13
        jr      nz,.ended
        ld      hl,(line_len)
        dec     hl
        ld      (line_len),hl
.ended: ld      hl,(line_len)
        ld      de,LINE
        add     hl,de
        ld      (hl),0
        ld      hl,(line_call)
        call    .go
        xor     a
        ld      (line_over),a
        ld      h,a
        ld      l,a
        ld      (line_len),hl
        ret
.go:    jp      (hl)

; ---- GAMES.TXT

; The games list read, game_count its games. Carry and HL a message if there is none, or not of this version.
load_games:
        xor     a
        ld      (text_n),a
        ld      (games_seen),a
        ld      h,a
        ld      l,a
        ld      (game_count),hl
        ld      (games_lost),hl
        ld      (text_off),hl
        ld      (games_len),hl
        ld      (games_len + 2),hl
        ld      (cat_games),hl
        ld      (cat_enhanced),hl
        ld      (cat_cheats),hl
        call    hash_start
        ld      hl,msg_ram
        ret     c
        call    keep_free
        call    sum_start
        ld      a,1
        ld      (lines_sum),a
        ld      hl,s_games_txt
        ld      de,games_line
        call    lines_of
        push    af
        call    keep_give
        xor     a
        ld      (lines_sum),a
        ld      hl,sum_acc
        ld      de,games_sum
        ld      bc,4
        ldir
        pop     af
        ld      hl,msg_no_list
        ret     c
        ld      a,(games_seen)              ; its first line was right
        or      a
        ret     nz
        scf
        ret

; Z if the texts at HL and IX are the same, byte for byte.
same_exact:
        ld      a,(ix)
        cp      (hl)
        ret     nz
        or      a
        ret     z
        inc     hl
        inc     ix
        jr      same_exact

; HL: a game. HL: its entry (GT_ENTRY), its page mapped at 0x6000: an entry never crosses 256 bytes. Keeps BC.
game_entry:
        push    hl
        call    entry_page
        ld      a,(hl)
        call    map3
        pop     hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      a,h
        and     $1f
        or      $60
        ld      h,a
        ret

; HL: a game. HL: its table page's place in gt_pages. Keeps BC.
entry_page:
        ld      a,h
        rrca
        rrca
        and     GT_PAGES - 1
        ld      e,a
        ld      d,0
        ld      hl,gt_pages
        add     hl,de
        ret

; HL: a game. A: its flags; what was at 0x6000 there again. Keeps BC, HL.
game_flags:
        push    hl
        ld      a,GT_FLAGS
        call    entry_word
        ld      a,l
        pop     hl
        ret

; HL: a game (or VIEW's place), A: where in its entry. HL: the two bytes there; what was at 0x6000 there again. Keeps BC.
entry_word:
        push    bc
        ld      c,a
        ld      a,(mmu3)
        ld      b,a
        call    game_entry
        ld      a,l
        add     a,c
        ld      l,a
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ex      de,hl
        ld      a,b
        pop     bc
        inc     a
        ret     z                           ; (not known: the table's stays)
        dec     a
        jp      map3

; A: a text page's place. Maps it.
text_map:
        push    hl
        push    de
        ld      e,a
        ld      d,0
        ld      hl,text_pages
        add     hl,de
        ld      a,(hl)
        call    map3
        pop     de
        pop     hl
        ret

; HL: a game. HL: its line at 0x6000, its page mapped.
game_line:
        call    game_entry
        ld      a,(hl)
        inc     l
        ld      e,(hl)
        inc     l
        ld      d,(hl)
        call    text_map
        ld      hl,$6000
        add     hl,de
        ret

; HL: a game. Its line into LINE (cur_line says which), its fields there.
fetch_line:
        ld      (cur_line),hl
        call    game_line
        ld      de,LINE
        ld      b,FIELDS
.field: ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.field
        djnz    .field
        ret

; A: a field. HL: it, in LINE.
field:  ld      hl,LINE
        or      a
        ret     z
        ld      b,a
        xor     a
.skip:  push    bc
        ld      bc,0
        cpir
        pop     bc
        djnz    .skip
        ret

; HL: a game. Its title into TBUF (to TITLE_MAX characters).
fetch_title:
        call    game_line
        ld      de,TBUF
        ld      b,TITLE_MAX
.char:  ld      a,(hl)
        ld      (de),a
        or      a
        ret     z
        inc     hl
        inc     de
        djnz    .char
        xor     a
        ld      (de),a
        ret

; ---- NEWS.TXT: "N folder" or "U folder", CRLF lines; the first line for a folder counts. None, no marks.

read_news:
        ld      hl,s_news_txt
        ld      de,news_line
        call    lines_of
        ret

; ---- the loader's date: the first dd.dd.dd and a 0 in c:/dot/NEXCLASH, into loader_date; nothing if none

read_date:
        xor     a
        ld      (loader_date),a
        ld      (date_n),a
        ld      hl,s_loader
        call    open_read
        ret     c
        ld      (fh),a
.chunk: call    ident_tick
        ld      a,(fh)
        ld      hl,IOBUF
        ld      bc,IOBUF_SIZE
        call    read_to
        jr      c,.end
        ld      a,b
        or      c
        jr      z,.end
        ld      hl,IOBUF
.byte:  ld      a,(hl)
        inc     hl
        push    hl
        push    bc
        call    date_byte
        pop     bc
        pop     hl
        jr      c,.end                      ; found
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        jr      .chunk
.end:   ld      hl,fh
        jp      close_at

; A: the next byte. Carry once the date is found. date_n: how much of "99.99.99", 0 matches so far; on a byte that
; does not fit, a digit after a digit starts it again at 2, any other digit at 1.
date_byte:
        ld      c,a
        ld      a,(date_n)
        ld      e,a
        ld      d,0
        ld      hl,date_shape
        add     hl,de
        ld      a,(hl)
        or      a
        jr      z,.zero
        cp      '9'
        ld      a,c
        jr      z,.digit
        cp      '.'
        jr      z,.fits
        jr      .again
.digit: call    is_digit
        jr      nc,.again
.fits:  ld      hl,loader_date
        add     hl,de
        ld      (hl),c
        ld      a,e
        inc     a
        ld      (date_n),a
        or      a
        ret
.zero:  ld      a,c
        or      a
        jr      nz,.again
        ld      (loader_date + 8),a
        scf
        ret
.again: ld      a,c                         ; this byte may start one
        call    is_digit
        ld      a,0
        jr      nc,.set
        inc     a
        ld      a,e                         ; after a digit as well: two of it
        or      a
        jr      z,.one
        ld      hl,loader_date - 1
        add     hl,de
        ld      a,(hl)
        call    is_digit
        jr      nc,.one
        ld      (loader_date),a
        ld      a,c
        ld      (loader_date + 1),a
        ld      a,2
        jr      .set
.one:   ld      a,c
        ld      (loader_date),a
        ld      a,1
.set:   ld      (date_n),a
        or      a
        ret
date_shape:     db      "99.99.99", 0

; Carry if A is a digit.
is_digit:
        cp      '0'
        ccf
        ret     nc
        cp      '9' + 1
        ret

; ---- each game's folder

; Every game looked at but those the cache kept: GF_READY where its files are there. The time it took, in frames, in
; scan_frames.
scan_all:
        ld      hl,(frames)
        ld      (scan_t0),hl
        call    draw_scanning
        ld      a,1                         ; GAMES.TXT left open from one game to the next
        ld      (acc_keep),a
        ld      hl,0
.game:  push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.done
        call    game_kept
        jr      nz,.kept
        push    hl
        call    scan_game
        pop     hl
        push    hl
        call    ready_put
        pop     hl
.kept:  inc     hl
        push    hl
        call    scan_progress
        call    ident_tick
        pop     hl
        jr      .game
.done:  xor     a
        ld      (acc_keep),a
        ld      hl,acc_fh
        call    close_at
        ld      hl,(frames)
        ld      de,(scan_t0)
        or      a
        sbc     hl,de
        ld      (scan_frames),hl
        ret

; HL: a game. NZ if its state is the cache's already. Keeps HL.
game_kept:
        ld      a,(cache_kept)
        or      a
        ret     z
        call    game_flags
        and     GF_KEPT
        ret

; HL: a game. GF_READY as scan_ready says.
ready_put:
        ld      a,GT_FLAGS
        call    entry_at
        ld      a,(scan_ready)
        xor     (hl)
        and     GF_READY
        xor     (hl)
        ld      (hl),a
        ret

; HL: games looked at so far. Shown, with a bar, once the looking has taken a second: every fourth, and the last.
scan_progress:
        ld      a,l
        and     3
        jr      z,.due
        push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        ret     nz
.due:   push    hl
        ld      hl,(frames)
        ld      de,(scan_t0)
        or      a
        sbc     hl,de
        ld      de,SCAN_PROGRESS
        sbc     hl,de
        pop     hl
        ret     c
        jp      draw_scan_bar

; HL: a game. Its folder read, once: scan_ready GF_READY if its files are there, and the file to take for its picture
; in PICK (a target of one file) or pick_set its set (a target's place), as the loader would find them.
scan_game:
        call    fetch_line
        xor     a
        ld      (scan_ready),a
        ld      (single_seen),a
        ld      (pick_prio),a
        ld      a,$ff
        ld      (pick_set),a
        call    targets_prepare
        ld      hl,PA                       ; c:/nxc/FOLDER
        push    hl
        ld      de,PA
        ld      hl,s_nxc_slash
        call    copy_text
        ld      a,F_FOLDER
        push    de
        call    field
        pop     de
        call    copy_text
        pop     hl
        call    at
        jp      c,note_needs                ; no folder: all it needs
        ld      a,'*'
        ld      b,DIR_LFN
        rst     $08
        db      F_OPENDIR
        jp      c,note_needs
        ld      (dh),a
.entry: call    io_safe
        ld      a,(dh)
        ld      hl,DIRBUF
        push    hl
        pop     ix
        rst     $08
        db      F_READDIR
        jr      c,.end
        or      a
        jr      z,.end
        ld      a,(DIRBUF)
        and     $18                         ; a folder, or the volume's label
        jr      nz,.entry
        ld      hl,DIRBUF + 1               ; its length, after its name, its 0 and its date
        xor     a
        ld      bc,0
        cpir
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        ld      de,dir_len
        ld      bc,4
        ldir
        call    match_entry
        jr      .entry
.end:   ld      hl,dh
        call    close_at
        call    note_needs
        ld      a,(single_seen)             ; ready: a file of one target's length, or a whole set
        or      a
        jr      nz,.ready
        ld      a,(target_n)
        or      a
        ret     z
        ld      b,a
        ld      c,0
.set:   push    bc
        ld      hl,target_files
        ld      b,0
        add     hl,bc
        ld      a,(hl)
        cp      2
        jr      c,.no                       ; one file, or not one this loader reads
        ld      b,a
        xor     a
.bits:  scf
        rla
        djnz    .bits                       ; A: a bit for each file
        ld      hl,target_have
        ld      b,0
        add     hl,bc
        cp      (hl)
        jr      nz,.no
        ld      a,c
        ld      (pick_set),a
        pop     bc
        jr      .ready
.no:    pop     bc
        inc     c
        djnz    .set
        ret
.ready: ld      a,GF_READY
        ld      (scan_ready),a
        ret

; What the game (cur_line) needs, into NEEDS: of the targets this loader reads, the one with the fewest files not
; found (the first of them on a tie), and those files as bits; a target of one file misses its one file (were it
; there, the game would be ready). None read: target 0, all its files. tools/nxc_launcher.py, missing.
note_needs:
        ld      a,$ff
        ld      (nb_count),a
        ld      (nb_mask),a
        xor     a
        ld      (nb_t),a
        ld      a,(target_n)
        or      a
        jr      z,.store
        ld      b,a
        ld      c,0
.t:     push    bc
        ld      b,0
        ld      hl,target_files
        add     hl,bc
        ld      a,(hl)
        or      a
        jr      z,.next                     ; not one this loader reads
        ld      b,a                         ; D: a bit for each of its files
        ld      e,a
        xor     a
.all:   scf
        rla
        djnz    .all
        ld      d,a
        ld      a,e
        cp      1
        ld      a,d                         ; one file: missing
        jr      z,.miss
        ld      b,0
        ld      hl,target_have
        add     hl,bc
        ld      a,(hl)
        cpl
        and     d                           ; a set: its files not found
.miss:  ld      d,a
        ld      e,0                         ; how many
        ld      b,8
.n:     rrca
        jr      nc,.n0
        inc     e
.n0:    djnz    .n
        ld      a,(nb_count)                ; fewer than any before: this one
        cp      e
        jr      c,.next
        jr      z,.next
        ld      a,e
        ld      (nb_count),a
        ld      a,c
        ld      (nb_t),a
        ld      a,d
        ld      (nb_mask),a
.next:  pop     bc
        inc     c
        djnz    .t
.store: ld      hl,(cur_line)               ; NEEDS: the target, its files' bits
        ld      a,GT_NEEDS
        call    entry_at
        ld      a,(nb_t)
        ld      (hl),a
        inc     hl
        ld      a,(nb_mask)
        ld      (hl),a
        ret

; The files the game in LINE accepts, read from GAMES.TXT (ACC_AT) after its other fields: to the line's end, or to
; LINE's, and then without the target cut short. HL: them, a 0 after; none if the file cannot be read.
accepts_read:
        ld      a,F_ACCEPTS
        call    field
        ld      (acc_to),hl
        ld      a,(hl)
        rla
        ret     nc                          ; (read already)
        ld      de,ACC_AT                   ; its place: 7 bits a byte, the lowest first
        add     hl,de
        ex      de,hl
        ld      hl,0
        ld      b,ACC_AT
        xor     a                           ; AHL
.seven: push    bc
        ld      b,7
.bit:   add     hl,hl
        rla
        djnz    .bit
        dec     de
        ld      c,a
        ld      a,(de)
        and     $7f
        or      l
        ld      l,a
        ld      a,c
        pop     bc
        djnz    .seven
        ld      (work32),hl
        ld      l,a
        ld      h,0
        ld      (work32 + 2),hl
        ld      hl,(acc_to)
        ld      (hl),0                      ; none until it is read
        ld      a,(acc_fh)
        or      a
        jr      nz,.open
        ld      hl,s_games_txt
        call    open_read
        jr      c,.none
        ld      (acc_fh),a
.open:  ld      hl,work32
        call    seek_to
        jr      c,.end
.piece: ld      a,(acc_fh)
        ld      hl,IOBUF
        ld      bc,ACC_PIECE
        call    read_to
        jr      c,.end
        ld      a,b
        or      c
        jr      z,.end
        ld      hl,IOBUF
        ld      de,(acc_to)
.byte:  ld      a,(hl)
        cp      ' '                         ; its CR (or LF)
        jr      c,.stop
        ld      (de),a
        inc     hl
        inc     de
        push    hl
        ld      hl,LINE + LINE_SIZE - 1
        or      a
        sbc     hl,de
        pop     hl
        jr      z,.full
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        ld      (acc_to),de
        jr      .piece
.full:  dec     de                          ; back to the last whole target
        ld      a,(de)
        or      a
        jr      z,.first                    ; (not one is whole)
        cp      '|'
        jr      nz,.full
        jr      .stop
.first: inc     de
        jr      .stop
.end:   ld      de,(acc_to)
.stop:  xor     a
        ld      (de),a
        ld      a,(acc_keep)
        or      a
        ld      hl,acc_fh
        call    z,close_at
.none:  ld      a,F_ACCEPTS
        jp      field
ACC_PIECE       equ 512

; The targets of LINE's accepts as items, ITEM_SIZE each: target, its file, length, name in LINE (ended by '*'); and
; target_files each target's count of files, or 0 for one this loader does not read (a .sna); target_have cleared.
targets_prepare:
        call    accepts_read
        xor     a
        ld      (target_n),a
        ld      (item_n),a
        ld      (cur_t),a
        ld      (cur_f),a
        ld      ix,ITEMS
        ld      a,(hl)
        or      a
        ret     z
.item:  ld      a,(item_n)
        cp      ITEMS_MAX
        ret     nc
        ld      a,(cur_t)
        cp      TARGETS_MAX
        ret     nc
        ld      (ix+0),a
        ld      a,(cur_f)
        ld      (ix+1),a
        ld      (ix+6),l
        ld      (ix+7),h
.name:  ld      a,(hl)                      ; to the '*' before its length
        or      a
        ret     z
        inc     hl
        cp      '*'
        jr      nz,.name
        push    hl                          ; a .sna first file: the target is not read
        dec     hl
        call    is_sna
        pop     hl
        jr      nz,.len
        ld      a,(cur_f)
        or      a
        jr      nz,.len
        ld      a,1
        ld      (cur_sna),a
.len:   xor     a                           ; the length, in decimal
        ld      (ix+2),a
        ld      (ix+3),a
        ld      (ix+4),a
        ld      (ix+5),a
.digit: ld      a,(hl)
        call    is_digit
        jr      nc,.ended
        inc     hl
        sub     '0'
        push    hl
        call    times10
        pop     hl
        jr      .digit
.ended: ld      de,ITEM_SIZE
        add     ix,de
        ld      de,item_n
        ex      de,hl
        inc     (hl)
        ex      de,hl
        ld      a,(cur_f)                   ; one more file in this target
        inc     a
        ld      (cur_f),a
        ld      a,(hl)                      ; ';' another file, '|' another target, 0 the end
        cp      ';'
        jr      nz,.endt
        inc     hl
        jr      .item
.endt:  push    af
        call    .target
        pop     af
        or      a
        ret     z
        inc     hl
        jr      .item
.target:
        push    hl
        ld      a,(cur_t)
        ld      e,a
        ld      d,0
        ld      hl,target_have
        add     hl,de
        ld      (hl),0
        ld      hl,target_files
        add     hl,de
        ld      a,(cur_sna)
        or      a
        ld      a,(cur_f)
        jr      z,.files
        xor     a
.files: ld      (hl),a
        inc     e
        ld      a,e
        ld      (cur_t),a
        ld      (target_n),a
        xor     a
        ld      (cur_f),a
        ld      (cur_sna),a
        pop     hl
        ret

; Z if the name ending at HL (on its '*') ends in .sna, in any case.
is_sna:
        ld      de,s_sna_end
        ld      b,4
.c:     dec     hl
        ld      a,(hl)
        call    upper
        push    hl
        ex      de,hl
        dec     hl
        cp      (hl)
        ex      de,hl
        pop     hl
        ret     nz
        djnz    .c
        ret

; The item's length at IX+2: x 10, + A.
times10:
        push    af
        ld      l,(ix+2)
        ld      h,(ix+3)
        ld      e,(ix+4)
        ld      d,(ix+5)
        call    .x2                         ; x 2, kept
        push    de
        push    hl
        call    .x2                         ; x 8
        call    .x2
        pop     bc
        add     hl,bc                       ; x 10
        pop     bc
        ex      de,hl
        adc     hl,bc
        ex      de,hl
        pop     af
        ld      c,a
        ld      b,0
        add     hl,bc
        jr      nc,.put
        inc     de
.put:   ld      (ix+2),l
        ld      (ix+3),h
        ld      (ix+4),e
        ld      (ix+5),d
        ret
.x2:    add     hl,hl                       ; DEHL x 2
        ex      de,hl
        adc     hl,hl
        ex      de,hl
        ret

; The folder's entry in DIRBUF, of length dir_len, against each item: of a single target's length, it is the game
; (the first of a listed name, else the first, kept in PICK); of a set's file, by name and length, that file is there.
match_entry:
        ld      ix,ITEMS
        ld      a,(item_n)
        or      a
        ret     z
        ld      b,a
.item:  push    bc
        ld      e,(ix+0)                    ; its target
        ld      d,0
        ld      hl,target_files
        add     hl,de
        ld      a,(hl)
        or      a
        jr      z,.next                     ; not read
        push    ix
        pop     hl
        inc     hl
        inc     hl
        ld      de,dir_len
        call    same4
        jr      nz,.next
        call    name_is                     ; Z: its name too
        push    af
        ld      e,(ix+0)
        ld      d,0
        ld      hl,target_files
        add     hl,de
        ld      a,(hl)
        cp      1
        jr      nz,.set
        pop     af
        ld      a,1
        ld      (single_seen),a
        ld      c,2                         ; a listed name: first choice
        jr      z,.pick
        dec     c
.pick:  ld      a,(pick_prio)
        cp      c
        jr      nc,.next
        ld      a,c
        ld      (pick_prio),a
        ld      hl,DIRBUF + 1
        ld      de,PICK
        call    copy_text
        jr      .next
.set:   pop     af
        jr      nz,.next
        ld      hl,target_have
        add     hl,de
        ld      b,(ix+1)
        inc     b
        xor     a
        scf
.bit:   rla
        djnz    .bit
        or      (hl)
        ld      (hl),a
.next:  ld      de,ITEM_SIZE
        add     ix,de
        pop     bc
        djnz    .item
        ret

; Z if the item at IX names DIRBUF's file, without regard to case.
name_is:
        ld      l,(ix+6)
        ld      h,(ix+7)
        ld      de,DIRBUF + 1
.c:     ld      a,(de)
        or      a
        jr      z,.end
        call    upper
        ld      c,a
        ld      a,(hl)
        call    upper
        cp      c
        ret     nz
        inc     hl
        inc     de
        jr      .c
.end:   ld      a,(hl)
        cp      '*'
        ret

; ---- the hand-off

; c:/tmp/nxcgame.bas for the game in LINE: a +3DOS BASIC file of no lines and two strings, d$ "c:/nxc/" and its
; folder, p$ its patch's name in quotes (tools/nxc_launcher.py, nxcgame_bas). Carry if it cannot be written.
write_handoff:
        ld      de,OUTBUF + 128
        ld      a,$44                       ; d$
        ld      (de),a
        inc     de
        push    de                          ; its length, after
        inc     de
        inc     de
        ld      hl,s_nxc_slash
        call    copy_text
        ld      a,F_FOLDER
        push    de
        call    field
        pop     de
        call    copy_text
        pop     hl
        call    .length
        ld      a,$50                       ; p$
        ld      (de),a
        inc     de
        push    de
        inc     de
        inc     de
        ld      a,'"'
        ld      (de),a
        inc     de
        ld      a,F_NAME
        push    de
        call    field
        pop     de
        call    copy_text
        ld      a,'"'
        ld      (de),a
        inc     de
        pop     hl
        call    .length
        ld      a,$80
        ld      (de),a
        inc     de
        ld      hl,-(OUTBUF + 128)          ; the data's length
        add     hl,de
        ld      (out_len),hl
        ld      hl,OUTBUF                   ; the header
        ld      b,128
.zero:  ld      (hl),0
        inc     hl
        djnz    .zero
        ld      hl,s_plus3dos
        ld      de,OUTBUF
        ld      bc,11
        ldir
        ld      hl,(out_len)
        ld      bc,128
        add     hl,bc
        ld      (OUTBUF + 11),hl
        ld      hl,(out_len)
        ld      (OUTBUF + 16),hl
        ld      hl,$8000
        ld      (OUTBUF + 18),hl
        ld      hl,OUTBUF
        ld      b,127
        xor     a
.sum:   add     a,(hl)
        inc     hl
        djnz    .sum
        ld      (hl),a
        ld      hl,s_handoff
        ld      de,NAMEBUF
        call    copy_text
        ld      a,'*'
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        ret     c
        ld      (fh),a
        ld      hl,(out_len)
        ld      bc,128
        add     hl,bc
        ld      b,h
        ld      c,l
        ld      hl,OUTBUF
        push    hl
        pop     ix
        rst     $08
        db      F_WRITE
        push    af
        ld      hl,fh
        call    close_at
        pop     af
        ret
.length:                                    ; HL: a string's length's place, DE its end
        push    de
        ex      de,hl
        or      a
        sbc     hl,de
        dec     hl
        dec     hl
        ex      de,hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        pop     de
        ret
