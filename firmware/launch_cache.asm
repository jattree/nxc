; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The launcher's cache of its scan, c:/nxc/LAUNCH.DAT, written by it alone, so that it opens at once after the first
; time: looking at each folder costs NextZXOS a search of c:/nxc (66 ms a folder in OverSpec), and nothing cheaper
; says reliably that a folder's files have changed. Its key is GAMES.TXT (its length and the checksum of all of it,
; which the launcher reads anyway) and c:/nxc's folders (how many, and the checksum of their names, from one pass over
; c:/nxc); when the key is the card's, the list is shown from the cache, and every folder is looked at again a folder
; at a time while the cursor rests (bg_step), the list put right where a game has changed, and the cache written again
; at the end if anything did. The cursor's game is looked at again when its picture starts, and once more on ENTER.
; tools/nxc_launcher.py has the format (cache_bytes, read_cache). A card that cannot be written to is used without a
; cache. Part of nxc.asm's launcher.

CACHE_HEAD      equ 24                      ; the magic (8), GAMES.TXT's length (4) and sum (4), folders (2) and
                                            ; their sum (4), games (2); then 3 bytes a game, then the sum of all (4)

; HL: bytes, BC: how many. Into the sums at sum_acc: a, of the bytes, and b, of a after each (16 bits each).
sum_add:
        ld      a,b
        or      c
        ret     z
        exx
        ld      hl,(sum_acc + 2)            ; b in HL'
        exx
        ld      de,(sum_acc)                ; a in DE
.byte:  ld      a,(hl)
        inc     hl
        add     a,e
        ld      e,a
        jr      nc,.n
        inc     d
.n:     push    de
        exx
        pop     de
        add     hl,de
        exx
        dec     bc
        ld      a,b
        or      c
        jr      nz,.byte
        ld      (sum_acc),de
        exx
        ld      (sum_acc + 2),hl
        exx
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
; carry if not, and nothing changed.
read_cache:
        ld      hl,s_cache
        call    open_read
        ret     c
        ld      (fh),a
        ld      hl,IOBUF
        ld      bc,IOBUF_SIZE
        call    read_to
        push    af
        push    bc
        ld      hl,fh
        call    close_at
        pop     bc
        pop     af
        ret     c
        ld      (cache_len),bc
        ld      hl,CACHE_HEAD + 4 - 1       ; at least the head and the sum
        or      a
        sbc     hl,bc
        ccf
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
        call    sum_start                   ; the sum of all before its last 4
        ld      hl,(cache_len)
        ld      de,-4
        add     hl,de
        ld      b,h
        ld      c,l
        push    hl
        ld      hl,IOBUF
        call    sum_add
        pop     de
        ld      hl,IOBUF
        add     hl,de
        ld      de,sum_acc
        call    same4
        scf
        ret     nz
        ld      hl,IOBUF + 8                ; the key: GAMES.TXT's length and sum
        ld      de,games_len
        call    same4
        scf
        ret     nz
        ld      hl,IOBUF + 12
        ld      de,games_sum
        call    same4
        scf
        ret     nz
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
        ld      hl,(IOBUF + 22)             ; as many games, and 3 bytes each
        ld      de,(game_count)
        or      a
        sbc     hl,de
        scf
        ret     nz
        ld      h,d
        ld      l,e
        add     hl,hl
        add     hl,de
        ld      de,CACHE_HEAD + 4
        add     hl,de
        ld      de,(cache_len)
        or      a
        sbc     hl,de
        scf
        ret     nz
        ld      ix,IOBUF + CACHE_HEAD       ; each game: ready, and NEEDS
        ld      hl,0
.game:  push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.done
        push    hl
        call    game_entry
        inc     hl
        inc     hl
        inc     hl
        ld      a,(hl)
        and     ~GF_READY
        ld      c,a
        ld      a,(ix+0)
        and     GF_READY
        or      c
        ld      (hl),a
        pop     hl
        push    hl
        add     hl,hl
        ld      de,NEEDS
        add     hl,de
        ld      a,(ix+1)
        ld      (hl),a
        inc     hl
        ld      a,(ix+2)
        ld      (hl),a
        pop     hl
        inc     hl
        inc     ix
        inc     ix
        inc     ix
        jr      .game
.done:  or      a
        ret

; The cache written, as it is now: each game's ready and NEEDS under the key. A card that cannot take it is left
; as it is (a file cut short there is not whole, and is not used).
write_cache:
        ld      hl,s_cache_magic
        ld      de,IOBUF
        ld      bc,8
        ldir
        ld      hl,games_len
        ld      bc,8                        ; games_len and games_sum, in that order
        ldir
        ld      hl,(folders_n)
        ex      de,hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        ex      de,hl
        ld      hl,folders_sum
        ld      bc,4
        ldir
        ld      hl,(game_count)
        ex      de,hl
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        push    hl
        pop     ix                          ; each game's 3 bytes
        ld      hl,0
.game:  push    hl
        ld      de,(game_count)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.sum
        call    game_flags
        and     GF_READY
        ld      (ix+0),a
        push    hl
        add     hl,hl
        ld      de,NEEDS
        add     hl,de
        ld      a,(hl)
        ld      (ix+1),a
        inc     hl
        ld      a,(hl)
        ld      (ix+2),a
        pop     hl
        inc     hl
        inc     ix
        inc     ix
        inc     ix
        jr      .game
.sum:   push    ix                          ; the sum of all of it
        pop     hl
        ld      de,-IOBUF
        add     hl,de
        ld      b,h
        ld      c,l
        ld      (cache_len),bc
        call    sum_start
        ld      hl,IOBUF
        call    sum_add
        push    ix
        pop     de
        ld      hl,sum_acc
        ld      bc,4
        ldir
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
        ld      hl,(cache_len)
        ld      bc,4
        add     hl,bc
        ld      b,h
        ld      c,l
        ld      a,(fh)
        ld      hl,IOBUF
        push    hl
        pop     ix
        call    io_safe
        rst     $08
        db      F_WRITE
        push    af
        ld      hl,fh
        call    close_at
        pop     af
        ret     c
        xor     a                           ; written: nothing waits to be
        ld      (cache_dirty),a
        ret

; HL: a game. Its folder looked at again: its ready and NEEDS put right, and if either changed, cache_dirty, the screen
; put right (bg_changed) and carry. scan_ready: ready now; LINE, PICK and pick_set the game's, as scan_game leaves them.
recheck:
        ld      (rc_game),hl
        call    game_flags
        and     GF_READY
        ld      (rc_ready),a
        add     hl,hl
        ld      de,NEEDS
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      (rc_needs),de
        ld      hl,(rc_game)
        call    scan_game                   ; (NEEDS too)
        ld      hl,(rc_game)
        call    game_entry
        inc     hl
        inc     hl
        inc     hl
        ld      a,(hl)
        and     ~GF_READY
        ld      c,a
        ld      a,(scan_ready)
        or      c
        ld      (hl),a
        ld      hl,(rc_game)                ; anything changed?
        add     hl,hl
        ld      de,NEEDS
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      hl,(rc_needs)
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
