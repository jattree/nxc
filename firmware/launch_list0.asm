; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The launcher's list, its part in bank 0 (launch_games.asm has the rest): a line of GAMES.TXT put in its page and its
; entry made, what the file holds counted, and a line of NEWS.TXT. Called by lines_of with the line in LINE. No call to
; NextZXOS here but for pages. tools/nxc_launcher.py holds the same rules. Part of nxc.asm's launcher (launch.asm).

; One line of GAMES.TXT: the first must be its magic; then each of nine fields a game, the first eight within LINE_MAX.
games_line:
        ld      a,(games_seen)
        or      a
        jr      nz,.game
        ld      hl,LINE
        ld      ix,s_games_magic
        call    same_exact
        ret     nz
        ld      a,1
        ld      (games_seen),a
        ret
.game:  ld      hl,(line_len)               ; a line (the show's rows count them all)
        ld      a,h
        or      l
        ret     z
        ld      b,h
        ld      c,l
        ld      hl,(games_rows)
        inc     hl
        ld      (games_rows),hl
        ld      hl,LINE                     ; tabs to 0s: exactly eight
        ld      d,FIELDS - 1
.tab:   ld      a,b
        or      c
        ret     z
        ld      a,9
        cpir
        ret     nz
        dec     hl
        ld      (hl),0
        inc     hl
        dec     d
        jr      nz,.tab
        push    hl                          ; HL: the ninth field
        ld      a,b
        or      c
        jr      z,.nine                     ; (empty)
        ld      a,9
        cpir
        jr      nz,.nine
        pop     hl                          ; a tenth
        ret
.nine:  xor     a                           ; a folder starting with _ (nxc/_games) is never a game
        ld      bc,0
        ld      hl,LINE
        cpir
        ld      a,(hl)
        pop     de
        cp      '_'
        ret     z
        push    de                          ; where the ninth is in the file
        ld      hl,-LINE
        add     hl,de
        ld      bc,(line_at)
        add     hl,bc
        ex      de,hl
        ld      hl,(line_at + 2)
        ld      bc,0
        adc     hl,bc
        ld      c,l                         ; CDE (GAMES.TXT is below 16 MB)
        pop     hl
        ld      b,ACC_AT
.seven: ld      a,e
        or      $80
        ld      (hl),a
        inc     hl
        push    bc
        ld      b,7
.bit:   srl     c
        rr      d
        rr      e
        djnz    .bit
        ld      a,c
        pop     bc
        ld      c,a
        djnz    .seven
        ld      (hl),0
        inc     hl
        ld      de,4 - LINE
        add     hl,de
        ld      (line_room),hl              ; its length in a page, its key (line_key) in front of it
        ld      hl,(game_count)
        ld      de,GAMES_MAX
        or      a
        sbc     hl,de
        jp      nc,.lost
        ld      hl,(line_room)              ; room in this page for it?
        ld      de,(text_off)
        add     hl,de
        ld      de,$2001
        or      a
        sbc     hl,de
        jr      c,.room
        ld      hl,0                        ; the next page
        ld      (text_off),hl
.room:  ld      hl,(text_off)
        ld      a,h
        or      l
        jr      nz,.have
        ld      a,(text_n)
        cp      TEXT_PAGES
        jr      nc,.lost
        call    page_take
        jr      c,.lost
        ld      hl,text_n
        ld      e,(hl)
        inc     (hl)
        ld      d,0
        ld      hl,text_pages
        add     hl,de
        ld      (hl),a
.have:  ld      hl,(game_count)             ; its entry's page, taken with its first game
        call    entry_page
        ld      a,(hl)
        or      a
        jr      nz,.entry
        call    page_take
        jr      c,.lost
        ld      (hl),a
.entry: ld      a,(text_n)                  ; its entry: the page's place, the offset, no flags
        dec     a
        ld      c,a
        ld      hl,(game_count)
        call    game_entry
        ld      (hl),c
        inc     l
        ld      de,(text_off)
        inc     de
        inc     de
        inc     de
        inc     de
        ld      (hl),e
        inc     l
        ld      (hl),d
        inc     l
        ld      (hl),0
        ld      a,c                         ; the line into the page
        call    text_map
        ld      hl,$6000 - 4
        add     hl,de
        call    line_key
        ex      de,hl
        ld      hl,LINE
        ld      bc,(line_room)
        dec     bc
        dec     bc
        dec     bc
        dec     bc
        ldir
        ld      hl,(text_off)
        ld      de,(line_room)
        add     hl,de
        ld      (text_off),hl
        call    count_line
        ld      hl,(game_count)
        inc     hl
        ld      (game_count),hl
        ret
.lost:  ld      hl,(games_lost)
        inc     hl
        ld      (games_lost),hl
        ret

; Before the list is read: KEEP_PAGES taken, or as many as there are, and LIST_FIRST of them given back after the first
; KEEP_FIRST, so that the list leaves the others; keep_give gives those back after.
keep_free:
        ld      hl,kept_pages
        ld      b,KEEP_PAGES
.page:  push    hl
        ld      hl,BANK_ALLOC
        call    ide_bank
        pop     hl
        jr      nc,.list
        ld      (hl),a
        inc     hl
        djnz    .page
.list:  ld      hl,kept_pages + KEEP_FIRST
        ld      b,LIST_FIRST
        jr      keep_give.page
keep_give:
        ld      hl,kept_pages
        ld      b,KEEP_PAGES
.page:  ld      a,(hl)
        or      a
        jr      z,.next
        ld      (hl),0
        ld      e,a
        push    hl
        ld      hl,BANK_FREE
        call    ide_bank
        pop     hl
.next:  inc     hl
        djnz    .page
        ret

; ---- what GAMES.TXT holds, counted (the counts the panel ticks up when the launcher opens)

; cat_games: its folders, each once; cat_patches: its games' lines; cat_enhanced: those with the E badge;
; cat_cheats: every patch's trainers added up (tools/nxc_launcher.py, catalogue). Counted a line at a time as the list
; is read. The folders are kept by their names' hashes: a page of 4,096 chains, each the first game's number + 1, the
; next in that game's NEEDS (filled later by the scan or the cache), so that a line costs the same however long the
; list is; NEWS.TXT's folders are found by them too.

; The chains' page, empty: hash_page. Carry if there is none.
hash_start:
        ld      a,(hash_page)
        or      a
        jr      nz,.have
        call    page_take
        ret     c
        ld      (hash_page),a
.have:  call    map3
        ld      hl,$6000
        ld      de,$6001
        ld      bc,$1fff
        ld      (hl),l
        ldir
        or      a
        ret

; The game in LINE (game_count's, its entry made), counted.
count_line:
        ld      hl,(game_count)
        inc     hl
        ld      (cat_patches),hl
        ld      a,F_BADGES
        call    field
.badge: ld      a,(hl)
        or      a
        jr      z,.trainers
        inc     hl
        cp      'E'
        jr      nz,.badge
        ld      hl,(cat_enhanced)
        inc     hl
        ld      (cat_enhanced),hl
.trainers:
        ld      a,F_TRAINERS
        call    field
        ld      de,0
.digit: ld      a,(hl)
        call    is_digit
        jr      nc,.added
        sub     '0'
        inc     hl
        push    hl
        ld      h,d                         ; DE x 10 + the digit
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
        jr      .digit
.added: ld      hl,(cat_cheats)
        add     hl,de
        jr      nc,.sum
        ld      hl,$ffff                    ; (as many as it counts)
.sum:   ld      (cat_cheats),hl
        ld      a,F_FOLDER                  ; its folder: one not seen before?
        call    field
        push    hl
        call    folder_first
        pop     ix
.seen:  ld      a,h
        or      l
        jr      z,.new
        call    folder_is
        jr      z,.chain
        call    folder_next
        jr      .seen
.new:   ld      hl,(cat_games)
        inc     hl
        ld      (cat_games),hl
.chain: push    ix                          ; first in its chain now
        pop     hl
        call    folder_first
        push    hl
        push    de
        ld      hl,(game_count)
        ld      a,GT_NEEDS
        call    entry_at
        pop     bc
        pop     de
        ld      (hl),e
        inc     l
        ld      (hl),d
        ld      a,(hash_page)
        call    map3
        ld      hl,(game_count)
        inc     hl
        ex      de,hl
        ld      h,b
        ld      l,c
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ret

; HL: a folder's name. HL: the first game + 1 of its chain, 0 for none; DE: the chain's place, its page mapped.
folder_first:
        call    hash16
        ld      a,(hash_page)
        call    map3
        ex      de,hl
        add     hl,hl
        ld      a,h
        and     $1f
        or      $60
        ld      h,a
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        dec     hl
        ex      de,hl
        ret

; HL: a game + 1. HL: the next in its chain, + 1, or 0. Keeps IX.
folder_next:
        dec     hl
        ld      a,GT_NEEDS
        jp      entry_word

; HL: a game + 1, IX: a folder's name. Z if it is the game's. Keeps HL, IX.
folder_is:
        push    hl
        push    ix
        dec     hl
        call    game_line                   ; its folder: the second field
        xor     a
        ld      bc,0
        cpir
        call    same_exact
        pop     ix
        pop     hl
        ret

; HL: a game, A: where in its entry. HL: there, its page mapped. Keeps BC.
entry_at:
        push    af
        call    game_entry
        pop     af
        add     a,l
        ld      l,a
        ret

; HL: a text. DE: its hash (h x 33 + each byte, 16 bits).
hash16: ld      de,5381
.c:     ld      a,(hl)
        or      a
        ret     z
        inc     hl
        push    hl
        ld      h,d
        ld      l,e
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      e,a
        ld      d,0
        add     hl,de
        ex      de,hl
        pop     hl
        jr      .c

; NEWS.TXT's line, in LINE (read_news).
news_line:
        ld      a,(line_over)
        or      a
        ret     nz
        ld      hl,(line_len)
        ld      de,3
        or      a
        sbc     hl,de
        ret     c
        ld      a,(LINE + 1)
        cp      ' '
        ret     nz
        ld      a,(LINE)
        ld      c,GF_NEW
        cp      'N'
        jr      z,.mark
        ld      c,GF_UPDATED
        cp      'U'
        ret     nz
.mark:  ld      a,c
        ld      (news_flag),a
        ld      hl,LINE + 2                 ; every game of that folder
        push    hl
        call    folder_first
        pop     ix
.game:  ld      a,h
        or      l
        ret     z
        call    folder_is
        jr      nz,.other
        push    hl
        dec     hl
        ld      a,GT_FLAGS
        call    entry_at
        ld      a,(hl)
        and     GF_NEW | GF_UPDATED
        jr      nz,.had
        ld      a,(news_flag)
        or      (hl)
        ld      (hl),a
.had:   pop     hl
.other: call    folder_next
        jr      .game
