; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The launcher's cache of its scan, c:/nxc/LAUNCH.DAT, written by it alone, so that it opens at once after the first
; time: looking at each folder costs NextZXOS a search of c:/nxc (66 ms a folder in OverSpec with 240 of them, and as
; much more as there are more), and nothing cheaper says reliably that a folder's files have changed. Its key is
; GAMES.TXT (its length and the checksum of all of it, which the launcher reads anyway) and c:/nxc's folders (how many,
; and the checksum of their names, from one pass over c:/nxc); when the key is the card's, the list is shown from the
; cache, and every folder is looked at again a folder at a time while the cursor rests (bg_step), the list put right
; where a game has changed, and the cache written again at the end if anything did. The cursor's game is looked at again
; when its picture starts, and once more on ENTER. Another GAMES.TXT, as after an update: each game has the checksum of
; its line there too, and one whose line is as it was keeps its state, so that only the new and changed games' folders
; are looked at before the list is shown, and all of them behind it. tools/nxc_launcher.py has the format (cache_bytes,
; read_cache). A card that cannot be written to is used without a cache. Part of nxc.asm's launcher.

CACHE_GAME      equ 7                       ; a game: its flags, its NEEDS (2), its line's sums (4)
CACHE_PIECE     equ 292 * CACHE_GAME        ; of the games' part, read or written at once
CACHE_HEAD      equ 24                      ; the magic (8), GAMES.TXT's length (4) and sum (4), folders (2) and
                                            ; their sum (4), games (2); then the games, then the sum of all (4)

; HL: bytes, BC: how many. Into the sums at sum_acc: a, of the bytes, and b, of a after each (16 bits each).
sum_add:
        ld      a,b
        or      c
        ret     z
        push    ix
        ld      ix,(sum_acc + 2)            ; b in IX
        ld      de,(sum_acc)                ; a in DE
        ld      a,c                         ; the odd bytes first, then 256 at a time
        ld      c,b
        ld      b,a
        or      a
        jr      z,.byte
        inc     c
.byte:  ld      a,(hl)
        inc     hl
        add     a,e
        ld      e,a
        jr      nc,.n
        inc     d
.n:     add     ix,de
        djnz    .byte
        dec     c
        jr      nz,.byte
        ld      (sum_acc),de
        ld      (sum_acc + 2),ix
        pop     ix
        ret

sum_start:
        ld      hl,0
        ld      (sum_acc),hl
        ld      (sum_acc + 2),hl
        ret

; c:/nxc's folders, from one pass over it: folders_n how many (not . and .., nor nxc's own whose names start with _,
; such as the loader's build cache, which comes and goes), folders_sum the sum of their names, each
; with its 0. 0 and 0 if it cannot be read.
folders_key:
        call    sum_start
        ld      hl,0
        ld      (folders_n),hl
        ld      hl,s_nxc_dir
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,NAMEBUF
        call    at
        ld      a,'*'
        ld      b,DIR_LFN
        rst     $08
        db      F_OPENDIR
        jr      c,.end
        ld      (dh),a
.entry: call    ident_tick
        call    io_safe
        ld      a,(dh)
        ld      hl,DIRBUF
        push    hl
        pop     ix
        rst     $08
        db      F_READDIR
        jr      c,.close
        or      a
        jr      z,.close
        ld      a,(DIRBUF)
        and     $10
        jr      z,.entry
        ld      a,(DIRBUF + 1)
        cp      '.'
        jr      z,.entry
        cp      '_'                         ; (nxc's own: _games, and the loader's build cache _cache)
        jr      z,.entry
        ld      hl,(folders_n)
        inc     hl
        ld      (folders_n),hl
        ld      hl,DIRBUF + 1               ; its name and its 0
        call    str_len
        inc     bc
        call    sum_add
        jr      .entry
.close: ld      hl,dh
        call    close_at
.end:   ld      hl,(sum_acc)
        ld      (folders_sum),hl
        ld      hl,(sum_acc + 2)
        ld      (folders_sum + 2),hl
        ret

; The cache read: no carry if LAUNCH.DAT is whole and its key this card's, each game's ready and NEEDS then from it;
; carry if not. Whole, but of another GAMES.TXT, or of fewer games than now: cache_kept 1, and each game whose line it has GF_KEPT, its ready and
; NEEDS from it. Otherwise cache_kept 0 (and what it had put in the games' entries is for scan_all to put right). A
; piece at a time: CACHE_PIECE bytes at most, whole games.
read_cache:
        xor     a
        ld      (cache_kept),a
        ld      hl,s_cache
        call    open_read
        ret     c
        ld      (fh),a
        call    .read
        push    af
        ld      hl,fh
        call    close_at
        pop     af
        ret
.read:  call    sum_start
        ld      bc,CACHE_HEAD
        call    .piece
        ret     c
        ld      hl,IOBUF                    ; the magic
        ld      de,s_cache_magic
        ld      b,8
.m:     ld      a,(de)
        cp      (hl)
        scf
        ret     nz
        inc     hl
        inc     de
        djnz    .m
        ld      hl,(IOBUF + 22)             ; its games
        ld      (cache_n),hl
        ld      hl,0                        ; from the first
        ld      (cache_game),hl
        ld      (cache_at),hl
        ld      hl,IOBUF + 8                ; the key: GAMES.TXT's length and sum
        ld      de,games_len
        call    same4
        jr      nz,.other
        ld      hl,IOBUF + 12
        ld      de,games_sum
        call    same4
        jr      nz,.other
        ld      hl,(IOBUF + 16)             ; c:/nxc's folders: how many, their sum
        ld      de,(folders_n)
        or      a
        sbc     hl,de
        scf
        ret     nz
        ld      hl,IOBUF + 18
        ld      de,folders_sum
        call    same4
        scf
        ret     nz
        ld      hl,(cache_n)                ; all its games, or more than there is memory for now; fewer: there was less
        ld      de,(game_count)             ; memory then
        or      a
        sbc     hl,de
        jr      nc,.games
.other: call    .games                      ; another list: what it has of this one's games
        ret     c
        ld      a,1
        ld      (cache_kept),a
        scf
        ret
.games: call    cache_part                  ; each game
        jr      z,.sum
        call    .piece
        ret     c
        ld      ix,IOBUF
.game:  call    cache_next
        jr      z,.games
        call    cache_match
        call    cache_step
        jr      .game
.sum:   ld      hl,sum_acc                  ; the sum of all of it, and nothing after
        ld      de,work32
        ld      bc,4
        ldir
        ld      a,(fh)
        ld      hl,IOBUF
        ld      bc,5
        call    read_to
        ret     c
        ld      a,c
        xor     4
        or      b
        scf
        ret     nz
        ld      hl,IOBUF
        ld      de,work32
        call    same4
        ret     z                           ; (NC)
        scf
        ret
.piece: push    bc                          ; BC bytes to IOBUF and into the sum; carry if they are not there
        ld      a,(fh)
        ld      hl,IOBUF
        call    read_to
        pop     de
        ret     c
        ld      h,b
        ld      l,c
        or      a
        sbc     hl,de
        scf
        ret     nz
        ld      hl,IOBUF
        call    sum_add
        or      a
        ret

; IX: a game of the cache's. The list's next game with its line (from cache_at on): its ready and NEEDS from it, and
; GF_KEPT. None, and nothing is done: it is gone from the list, or its line has changed.
cache_match:
        ld      hl,(cache_at)
.look:  ld      de,(game_count)
        push    hl
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        push    hl
        call    game_line                   ; its key is in front of it
        push    ix
        pop     de
        inc     de
        inc     de
        inc     de
        dec     hl
        dec     hl
        dec     hl
        dec     hl
        call    same4
        pop     hl
        inc     hl
        jr      nz,.look
        ld      (cache_at),hl
        dec     hl
        ld      a,GT_FLAGS
        call    entry_at
        ld      a,(ix+0)
        xor     (hl)
        and     GF_READY
        xor     (hl)
        or      GF_KEPT
        ld      (hl),a
        inc     l
        ld      a,(ix+1)
        ld      (hl),a
        inc     l
        ld      a,(ix+2)
        ld      (hl),a
        ret

; HL: where to put the key of the line lines_of has just read, 4 bytes: the sums of the line alone, from those before it
; (line_from) and after it (sum_acc): a's difference, and b's less a's before it for each of its bytes. HL: after them.
; Keeps DE.
line_key:
        push    de
        push    hl
        ld      de,(line_from)
        ld      bc,(line_n)
        ld      hl,0                        ; DE x BC
        ld      a,16
.bit:   add     hl,hl
        sla     c
        rl      b
        jr      nc,.no
        add     hl,de
.no:    dec     a
        jr      nz,.bit
        ld      bc,(line_from + 2)
        add     hl,bc
        ex      de,hl
        ld      hl,(sum_acc + 2)
        or      a
        sbc     hl,de
        ex      de,hl                       ; b
        ld      hl,(sum_acc)
        ld      bc,(line_from)
        or      a
        sbc     hl,bc
        ld      b,h                         ; a
        ld      c,l
        pop     hl
        ld      (hl),c
        inc     hl
        ld      (hl),b
        inc     hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        pop     de
        ret

; BC: the next piece's bytes, CACHE_GAME a game from cache_game to cache_n, cache_end the game after them; Z if there are
; no more.
cache_part:
        ld      hl,(cache_n)
        ld      de,(cache_game)
        or      a
        sbc     hl,de
        ret     z
        ld      bc,CACHE_PIECE / CACHE_GAME
        push    hl
        sbc     hl,bc
        pop     hl
        jr      nc,.most
        ld      b,h
        ld      c,l
.most:  ld      h,d
        ld      l,e
        add     hl,bc
        ld      (cache_end),hl
        ld      h,b                         ; x 7
        ld      l,c
        add     hl,hl
        add     hl,bc
        add     hl,hl
        add     hl,bc
        ld      b,h
        ld      c,l
        or      h                           ; (NZ: a game at least)
        or      l
        ret
; HL: the piece's next game; Z at its end.
cache_next:
        ld      hl,(cache_end)
        ld      de,(cache_game)
        or      a
        sbc     hl,de
        ex      de,hl
        ret
cache_step:
        ld      hl,(cache_game)
        inc     hl
        ld      (cache_game),hl
        ld      de,CACHE_GAME
        add     ix,de
        ret

; The cache written, as it is now: each game's ready and NEEDS under the key. A card that cannot take it is left
; as it is (a file cut short there is not whole, and is not used).
write_cache:
        ld      hl,s_cache                  ; the file
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,NAMEBUF
        call    at
        ret     c
        ld      a,'*'
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        ret     c
        ld      (fh),a
        call    .write
        push    af
        ld      hl,fh
        call    close_at
        pop     af
        ret     c
        xor     a                           ; written: nothing waits to be
        ld      (cache_dirty),a
        ret
.write: call    sum_start
        ld      hl,s_cache_magic
        ld      de,IOBUF
        ld      bc,8
        ldir
        ld      hl,games_len
        ld      bc,8                        ; games_len and games_sum, in that order
        ldir
        ld      hl,(folders_n)
        ld      (IOBUF + 16),hl
        ld      hl,folders_sum
        ld      de,IOBUF + 18
        ld      bc,4
        ldir
        ld      hl,(game_count)
        ld      (IOBUF + 22),hl
        ld      (cache_n),hl
        ld      hl,0
        ld      (cache_game),hl
        ld      bc,CACHE_HEAD
        call    .piece
        ret     c
.games: call    cache_part
        jr      z,.sum
        push    bc
        ld      ix,IOBUF                    ; each game
.game:  call    cache_next
        jr      z,.full
        ld      a,GT_FLAGS
        call    entry_at
        ld      a,(hl)
        and     GF_READY
        ld      (ix+0),a
        inc     l
        ld      a,(hl)
        ld      (ix+1),a
        inc     l
        ld      a,(hl)
        ld      (ix+2),a
        ld      hl,(cache_game)
        call    game_line                   ; its key is in front of it
        ld      de,-4
        add     hl,de
        push    ix
        pop     de
        inc     de
        inc     de
        inc     de
        ld      bc,4
        ldir
        call    cache_step
        jr      .game
.full:  pop     bc
        call    .piece
        ret     c
        jr      .games
.sum:   ld      hl,sum_acc                  ; the sum of all of it
        ld      de,IOBUF
        ld      bc,4
        ldir
        ld      bc,4
.piece: push    bc                          ; BC bytes of IOBUF into the sum and to the file
        ld      hl,IOBUF
        call    sum_add
        pop     bc
        ld      a,(fh)
        ld      hl,IOBUF
        push    hl
        pop     ix
        call    io_safe
        rst     $08
        db      F_WRITE
        ret

; HL: a game. Its folder looked at again: its ready and NEEDS put right, and if either changed, cache_dirty, the screen
; put right (bg_changed) and carry. scan_ready: ready now; LINE, PICK and pick_set the game's, as scan_game leaves them.
recheck:
        ld      (rc_game),hl
        call    game_flags
        and     GF_READY
        ld      (rc_ready),a
        ld      a,GT_NEEDS
        call    entry_word
        ld      (rc_needs),hl
        ld      hl,(rc_game)
        call    scan_game                   ; (NEEDS too)
        ld      hl,(rc_game)
        call    ready_put
        ld      hl,(rc_game)                ; anything changed?
        ld      a,GT_NEEDS
        call    entry_word
        ld      de,(rc_needs)
        or      a
        sbc     hl,de
        jr      nz,.changed
        ld      a,(scan_ready)
        ld      hl,rc_ready
        cp      (hl)
        ret     z
.changed:
        ld      a,1
        ld      (cache_dirty),a
        call    bg_changed
        scf
        ret

; While the cursor rests, the next folder of the pass that follows a list shown from the cache; at its end the cache
; written if anything changed.
bg_step:
        ld      hl,(bg_next)
        ld      de,(game_count)
        or      a
        sbc     hl,de
        jr      c,.one
.over:  xor     a                           ; the pass is over
        ld      (bg_on),a
        ld      a,(cache_dirty)
        or      a
        ret     z
        jp      write_cache
.one:   ld      hl,(bg_next)
        inc     hl
        ld      (bg_next),hl
        dec     hl
        jp      recheck
