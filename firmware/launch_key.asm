; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The launcher's picture: made a piece at a time while the cursor rests and no key is down, so that any key abandons
; it. INF1's build_screen (GAMES.TXT's screen field) says where the picture is: an offset, 6,912 bytes of the game
; file (a set's first file) read as they are; or nex, the patch's own loading screen (SCR1), which may only be
; decoded once the game has unlocked the patch and the keyed check has passed (spec/NXC-FORMAT.md, "The keys and
; streams", "The keyed check"): the game's state over the nonce, its file or files in order and the nonce; the target
; whose key wrap it opens; the master key's state, 16 rounds; the check over the whole patch; then SCR1's piece 0
; decoded, its trailing zeros added. The screen goes to the picture's page at 0x6000, and launch_pic.asm draws it.
;
; The state routines (st_*) and the decoder (pic_zx0, pic_get) are copied from .NEXCLASH's key during its menu
; (nexclash.asm, pre_*). Its ZX0 decoder is derived from dzx0_standard by Einar Saukas and Urusergi (BSD-3-Clause,
; https://github.com/einar-saukas/ZX0). Part of nxc.asm's launcher (launch.asm).

PS_START        equ 1                       ; pic_state: the folder looked at again, the way chosen
PS_GAME         equ 2                       ; the game's file or files absorbed
PS_FIND         equ 3                       ; the target whose key wrap opens
PS_CHECK        equ 4                       ; the keyed check over the patch
PS_SCREEN       equ 5                       ; SCR1 decoded
PS_REVEAL       equ 6                       ; the picture revealed, a frame at a time (launch_card.asm)
PS_SHOW_WAIT    equ 7                       ; the picture held, then its clip (launch_show.asm)
PS_SHOW         equ 8                       ; the clip playing
CHECK_AFTER     equ 10                      ; frames of work on a patch's picture before the card says so
PIC_CHUNK       equ $2000                   ; read at a time into the picture's page
FILE_HEADER     equ 38
TARGET_FIXED    equ 30
KEY_ROUNDS      equ 16
SCREEN_SIZE     equ 6912
PIC_END         equ $6000 + SCREEN_SIZE

pic_step:
        ld      a,(pic_state)
        cp      PS_GAME                     ; a patch's picture taking a while: its card says "Checking picture"
        jr      c,.go
        cp      PS_SCREEN
        jr      nc,.go
        ld      a,(pic_carded)
        or      a
        jr      nz,.go
        ld      hl,(frames)
        ld      de,(pic_t0)
        or      a
        sbc     hl,de
        ld      a,(check_after)
        ld      e,a
        ld      d,0
        sbc     hl,de
        jr      c,.go
        ld      a,ST_CHECKING
        call    draw_card
        ld      a,1
        ld      (pic_carded),a
.go:    ld      a,(pic_state)
        dec     a
        jp      z,pic_start
        dec     a
        jp      z,pic_game_piece
        dec     a
        jp      z,pic_find
        dec     a
        jp      z,pic_check
        dec     a
        jp      z,pic_screen
        dec     a
        jp      z,reveal_step
        dec     a
        jp      z,show_start
        jp      show_step

; The cursor's game: its files found as the loader would find them, then the way its picture is made.
pic_start:
        ld      hl,(frames)
        ld      (pic_t0),hl
        xor     a
        ld      (pic_carded),a
        ld      hl,(pic_game)
        call    recheck                     ; (LINE, PICK, pick_set)
        ret     c                           ; its folder has changed: the panel is drawn again, from the start
        ld      a,(scan_ready)
        or      a
        jp      z,pic_none
        ld      a,F_SCREEN
        call    field
        ld      a,(hl)
        or      a
        jp      z,pic_none
        cp      'n'
        jr      z,pic_nex
        ld      de,0                        ; an offset, in decimal, below 65536
.digit: ld      a,(hl)
        or      a
        jr      z,.offset
        call    is_digit
        jp      nc,pic_none
        sub     '0'
        inc     hl
        push    hl
        ld      h,d
        ld      l,e
        add     hl,hl
        jp      c,pic_none_pop
        add     hl,hl
        jp      c,pic_none_pop
        add     hl,de
        jp      c,pic_none_pop
        add     hl,hl
        jp      c,pic_none_pop
        ld      e,a
        ld      d,0
        add     hl,de
        jp      c,pic_none_pop
        ex      de,hl
        pop     hl
        jr      .digit
.offset:
        push    de
        xor     a
        call    pic_open_game
        pop     de
        jp      c,pic_none
        ld      (pic_pos),de                ; (after the open, which starts it at 0)
        ld      a,(pic_gh)
        ld      hl,pic_pos
        call    seek_to
        jp      c,pic_none
        ld      a,(pic_page)
        call    map3
        ld      a,(pic_gh)
        ld      hl,$6000
        ld      bc,SCREEN_SIZE
        call    read_to
        jp      c,pic_none
        ld      hl,SCREEN_SIZE
        or      a
        sbc     hl,bc
        jp      nz,pic_none
        jp      pic_show

pic_none_pop:
        pop     hl
        jp      pic_none

; build_screen=nex: the patch's header, the nonce into a new state, the game's first file opened.
pic_nex:
        call    patch_path
        call    open_read
        jp      c,pic_none
        ld      (pic_fh),a
        ld      de,psize
        call    length_of
        jp      c,pic_none
        ld      hl,psize
        ld      bc,0
        ld      de,FILE_HEADER
        call    below32
        jp      c,pic_none
        ld      a,(pic_fh)
        ld      hl,HEADBUF
        ld      bc,FILE_HEADER
        call    read_to
        jp      c,pic_none
        ld      hl,HEADBUF                  ; NXC1, version 1, no flags
        ld      de,s_nxc1
        call    same4
        jp      nz,pic_none
        ld      hl,(HEADBUF + 4)
        dec     l
        ld      a,l
        or      h
        jp      nz,pic_none
        call    st_new
        call    st_nonce
        xor     a
        ld      (pic_file),a
        call    pic_open_game
        jp      c,pic_none
        ld      hl,pic_left                 ; its first file's length, for the target
        ld      de,glen
        ld      bc,4
        ldir
        ld      a,PS_GAME
        ld      (pic_state),a
        ret

; A piece of the game's files absorbed; at their end the nonce, the state kept, and the targets next.
pic_game_piece:
        call    pic_piece
        ret     nz
        ld      hl,pic_gh
        call    close_at
        ld      hl,pic_file                 ; a set's next file
        inc     (hl)
        ld      a,(pic_files)
        cp      (hl)
        jr      z,.all
        ld      a,(hl)
        call    pic_open_game
        jp      c,pic_none
        ret
.all:   call    st_nonce
        call    st_save
        call    walk_begin
        ld      a,(pic_fh)
        ld      (pic_from),a
        ld      a,PS_FIND
        ld      (pic_state),a
        ret

; One block of the patch: a target of the game's length whose wrap the game opens gives the master key's state, and
; the check starts.
pic_find:
        call    walk_next
        jp      z,pic_none                  ; none opens
        ld      de,s_tgt1
        call    tag_is
        ret     nz
        ld      hl,blk_len
        ld      bc,0
        ld      de,TARGET_FIXED
        call    below32
        ret     c
        ld      a,(pic_fh)
        ld      hl,TGTBUF
        ld      bc,TARGET_FIXED
        call    read_to
        ret     c
        ld      a,(TGTBUF + 1)              ; a set's kind has bit 7, as the game is a set or not
        ld      c,a
        ld      a,(pick_set)
        inc     a                           ; 0: one file
        jr      z,.one
        bit     7,c
        ret     z
        jr      .len
.one:   bit     7,c
        ret     nz
        ld      a,c
        cp      1                           ; .z80, .tap, .tzx
        jr      z,.len
        cp      3
        ret     c
        cp      5
        ret     nc
.len:   ld      hl,TGTBUF + 2
        ld      de,glen
        call    same4
        ret     nz
        ld      a,(TGTBUF)
        ld      c,a
        ld      de,s_tgt1
        call    st_use
        call    st_skip
        ld      hl,TGTBUF + 6
        ld      bc,24
        call    st_xor
        ld      hl,TGTBUF + 6
        ld      de,s_wrap
        ld      b,8
.wrap:  ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .wrap
        call    st_new                      ; the master key's state
        ld      b,KEY_ROUNDS
.round: push    bc
        call    st_nonce
        ld      hl,TGTBUF + 14
        ld      bc,16
        call    st_absorb
        call    st_nonce
        pop     bc
        djnz    .round
        call    st_save
        ld      de,s_chk1                   ; the check: CHK1 0, then the patch up to its field
        ld      c,0
        call    st_use
        ld      hl,0
        ld      (pic_pos),hl
        ld      (pic_pos + 2),hl
        ld      (pic_left + 2),hl
        ld      hl,22
        ld      (pic_left),hl
        xor     a
        ld      (pic_part),a
        ld      a,PS_CHECK
        ld      (pic_state),a
        ret

; A piece of the check; at its end the field compared, and the screen next.
pic_check:
        ld      a,(pic_fh)
        ld      (pic_from),a
        call    pic_piece
        ret     nz
        ld      hl,pic_part
        ld      a,(hl)
        or      a
        jr      nz,.compare
        inc     (hl)                        ; past the field to the end
        ld      hl,FILE_HEADER
        ld      (pic_pos),hl
        ld      hl,0
        ld      (pic_pos + 2),hl
        ld      hl,psize
        ld      de,pic_left
        ld      bc,4
        ldir
        ld      hl,pic_left
        ld      de,file_header
        jp      sub32
.compare:
        call    st_skip
        ld      hl,check_at
        ld      a,(pic_fh)
        call    seek_to
        jp      c,pic_none
        ld      a,(pic_fh)
        ld      hl,HEADBUF
        ld      bc,16
        call    read_to
        jp      c,pic_none
        ld      hl,HEADBUF
        ld      bc,16
        call    st_xor
        ld      hl,HEADBUF
        ld      b,16
.cmp:   ld      a,(hl)
        or      a
        jp      nz,pic_none
        inc     hl
        djnz    .cmp
        ld      a,PS_SCREEN
        ld      (pic_state),a
        ret

; SCR1's piece 0, a ULA screen of 1 to 6,912 bytes, decoded into the picture's page, then drawn.
pic_screen:
        call    walk_begin
.find:  call    walk_next
        jp      z,pic_none
        ld      de,s_scr1
        call    tag_is
        jr      nz,.find
        ld      a,(pic_fh)
        ld      hl,HEADBUF
        ld      bc,3
        call    read_to
        jp      c,pic_none
        ld      a,(HEADBUF)
        or      a
        jr      nz,.find
        ld      hl,(HEADBUF + 1)
        ld      a,h
        or      l
        jp      z,pic_none
        ld      de,SCREEN_SIZE + 1
        sbc     hl,de                       ; (no carry from OR)
        jp      nc,pic_none
        ld      hl,blk_pos                  ; its data, past the 3 clear bytes
        ld      de,pic_pos
        ld      bc,4
        ldir
        ld      hl,blk_len
        ld      de,pic_left
        ld      bc,4
        ldir
        ld      hl,pic_pos
        ld      de,three
        call    add32
        ld      hl,pic_left
        ld      de,three
        call    sub32
        ld      de,s_scr1
        ld      c,0
        call    st_use
        call    st_skip
        ld      a,(pic_page)
        call    map3
        ld      (zx_sp),sp
        ld      de,$6000
        call    pic_zx0
        ex      de,hl                       ; what the stream left: zeros, as SCR1 leaves them out
.zero:  ld      a,h
        cp      high PIC_END
        jr      nz,.z
        ld      a,l
        cp      low PIC_END
        jr      z,pic_show
.z:     ld      (hl),0
        inc     hl
        jr      .zero

; The screen in the picture's page: revealed.
pic_show:
        call    pic_close
        jp      reveal_begin

; No picture to be had: the game's card, then its clip if it has one.
pic_none:
        call    pic_close
        ld      a,ST_READY
        call    draw_card
        jp      show_after

; The picture's files closed and its work dropped.
pic_close:
        xor     a
        ld      (pic_state),a
        ld      hl,show_ch                  ; (a clip's chunk)
        call    close_at
        ld      hl,pic_gh
        call    close_at
        ld      hl,pic_fh
        jp      close_at

; ---- the files

; The patch's name in full, in GPATH: c:/nxc/FOLDER/NAME, from LINE.
patch_path:
        ld      a,F_NAME
        call    field
        jp      in_folder

; File A of the game (from 0) opened as pic_gh, pic_from it, pic_left its length, pic_pos 0. A set's name comes from
; its target's items, one file's from PICK. Carry if it cannot be.
pic_open_game:
        ld      (pic_file),a
        ld      c,a
        ld      a,(pick_set)
        cp      $ff
        jr      nz,.set
        ld      a,1
        ld      (pic_files),a
        ld      hl,PICK
        jr      .open
.set:   ld      e,a                         ; the set's target: its items, its files in order
        xor     a
        ld      (pic_files),a
        ld      ix,ITEMS
        ld      a,(item_n)
        ld      b,a
.item:  ld      a,(ix+0)
        cp      e
        jr      nz,.next
        ld      hl,pic_files
        inc     (hl)
        ld      a,(ix+1)
        cp      c
        jr      nz,.next
        ld      l,(ix+6)                    ; file C: its name, to its '*'
        ld      h,(ix+7)
        push    de
        ld      de,TBUF
.copy:  ld      a,(hl)
        cp      '*'
        jr      z,.copied
        ld      (de),a
        inc     hl
        inc     de
        jr      .copy
.copied:
        xor     a
        ld      (de),a
        pop     de
.next:  push    de
        ld      de,ITEM_SIZE
        add     ix,de
        pop     de
        djnz    .item
        ld      hl,TBUF
.open:  call    in_folder
        call    open_read
        ret     c
        ld      (pic_gh),a
        ld      (pic_from),a
        ld      de,pic_left
        call    length_of
        ret     c
        ld      hl,0
        ld      (pic_pos),hl
        ld      (pic_pos + 2),hl
        or      a
        ret

; HL: a name. GPATH: c:/nxc/, LINE's folder, /, the name; HL: GPATH.
in_folder:
        push    hl
        ld      hl,s_nxc_slash
        ld      de,GPATH
        call    copy_text
        ld      a,F_FOLDER
        push    de
        call    field
        pop     de
        call    copy_text
        ld      a,'/'
        ld      (de),a
        inc     de
        pop     hl
        call    copy_text
        ld      hl,GPATH
        ret

; Up to PIC_CHUNK bytes more of pic_from, from pic_pos, through the picture's page into the state. Z: there were
; none left.
pic_piece:
        ld      hl,pic_left
        call    is_zero32
        ret     z
        ld      a,(pic_from)
        ld      hl,pic_pos
        call    seek_to
        jr      c,.bad
        ld      bc,PIC_CHUNK                ; that, or what is left if less
        ld      hl,(pic_left + 2)
        ld      a,h
        or      l
        jr      nz,.size
        ld      hl,(pic_left)
        sbc     hl,bc
        jr      nc,.size
        ld      bc,(pic_left)
.size:  ld      a,(pic_page)
        call    map3
        ld      a,(pic_from)
        ld      hl,$6000
        push    bc
        call    read_to
        pop     de
        jr      c,.bad
        ld      a,b                         ; all of it
        cp      d
        jr      nz,.bad
        ld      a,c
        cp      e
        jr      nz,.bad
        push    bc
        ld      hl,$6000
        call    st_absorb
        pop     bc
        ld      hl,work32
        call    set32
        ld      hl,pic_pos
        ld      de,work32
        call    add32
        ld      hl,pic_left
        ld      de,work32
        call    sub32
        or      1                           ; NZ
        ret
.bad:   pop     hl                          ; (not back to the caller: no picture)
        jp      pic_none

; ---- the patch's blocks

walk_begin:
        ld      hl,FILE_HEADER
        ld      (wpos),hl
        ld      hl,0
        ld      (wpos + 2),hl
        ret

; The next block's tag and length into TAGBUF, blk_pos its data and blk_len its length, the file there. Z at the end,
; or at a block that does not fit.
walk_next:
        ld      hl,wpos                     ; a tag and a length still in the file?
        ld      de,work32
        ld      bc,4
        ldir
        ld      hl,work32
        ld      de,eight
        call    add32
        ld      hl,psize
        ld      de,work32
        call    below_at
        jr      c,.end
        ld      a,(pic_fh)
        ld      hl,wpos
        call    seek_to
        jr      c,.end
        ld      a,(pic_fh)
        ld      hl,TAGBUF
        ld      bc,8
        call    read_to
        jr      c,.end
        ld      hl,work32                   ; its data: from there, and in the file
        ld      de,blk_pos
        ld      bc,4
        ldir
        ld      hl,TAGBUF + 4
        ld      de,blk_len
        ld      bc,4
        ldir
        ld      hl,work32
        ld      de,blk_len
        call    add32
        jr      c,.end
        ld      hl,psize
        ld      de,work32
        call    below_at
        jr      c,.end
        ld      hl,work32
        ld      de,wpos
        ld      bc,4
        ldir
        ld      a,(pic_fh)                  ; the file at the data
        ld      hl,blk_pos
        call    seek_to
        jr      c,.end
        or      1
        ret
.end:   xor     a
        ret

; Carry if the 32 bits at HL are below those at DE.
below_at:
        ld      b,4
        or      a
.byte:  ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        inc     hl
        inc     de
        djnz    .byte
        ret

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

; Z when TAGBUF's tag is the one at DE.
tag_is: ld      hl,TAGBUF
        jp      same4

; ---- the state (nexclash.asm's pre_new, pre_save, pre_use, pre_absorb, pre_xor)

; S_WORK: s[n] = n.
st_new:
        ld      hl,S_WORK
        xor     a
.fill:  ld      (hl),a
        inc     l
        inc     a
        jr      nz,.fill
        ld      (s_wi),a
        ld      (s_wj),a
        ret

; S_WORK kept in S_BASE.
st_save:
        ld      hl,S_WORK
        ld      de,S_BASE
        ld      bc,256
        ldir
        ld      hl,(s_wi)
        ld      (s_bi),hl
        ret

st_nonce:
        ld      hl,HEADBUF + 6
        ld      bc,16
        jr      st_absorb

; A use of S_BASE in S_WORK: tag DE, index C.
st_use:
        push    de
        ld      a,c
        ld      (s_idx),a
        ld      hl,S_BASE
        ld      de,S_WORK
        ld      bc,256
        ldir
        ld      hl,(s_bi)
        ld      (s_wi),hl
        pop     hl
        ld      bc,4
        call    st_absorb
        ld      hl,s_idx
        ld      bc,1
; Absorb BC bytes at HL into S_WORK: the bytes through HL', counted in rounds of 256 by B and B'.
st_absorb:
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
        ld      a,(s_wi)
        ld      e,a
        ld      d,high S_WORK
        ld      a,(s_wj)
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
        ld      (s_wi),a
        ld      a,l
        ld      (s_wj),a
        ret

; BC bytes at HL through S_WORK's stream.
st_xor:
        ld      a,b
        or      c
        ret     z
        push    hl
        pop     ix
        ld      a,(s_wi)
        ld      e,a
        ld      d,high S_WORK
        ld      a,(s_wj)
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
        ld      (s_wi),a
        ld      a,l
        ld      (s_wj),a
        ret

; The stream's first 256 bytes passed over, as a use's are.
st_skip:
        ld      a,(s_wi)
        ld      e,a
        ld      d,high S_WORK
        ld      a,(s_wj)
        ld      l,a
        ld      h,d
        ld      b,0
.byte:  inc     e
        ld      a,(de)
        ld      c,a
        add     a,l
        ld      l,a
        ld      a,(hl)
        ld      (de),a
        ld      (hl),c
        djnz    .byte
        ld      a,e
        ld      (s_wi),a
        ld      a,l
        ld      (s_wj),a
        ret

; ---- the decoder (nexclash.asm's pre_get and pre_zx0, for the picture's page)

; A stream that does not fit the screen: no picture.
pic_zx_fail:
        di
        ld      sp,(zx_sp)
        ei
        ld      a,(zx_mem)
        or      a
        jp      z,pic_none
        xor     a
        ld      (zx_mem),a
        call    show_mmu2_back
        jp      show_fail

; HL: a ZX0 stream in memory, DE: where it goes (0x6000 on), never past 0x8000. DE: its end.
zx0_mem:
        ld      a,1
        ld      (zx_mem),a
        ld      (zx_sp),sp
        push    hl
        ld      hl,-$8000
        ld      (zx_limit),hl
        pop     hl
        call    zx0_from
        xor     a
        ld      (zx_mem),a
        ret

; A = the next byte of the stream, through S_WORK; HL its place. BC and DE kept. A short last read is put at the
; buffer's end, so that the stream ends where the file does.
pic_get:
        ld      a,(zx_mem)                  ; from memory: as it is
        or      a
        jr      z,.file
        ld      a,(hl)
        inc     hl
        ret
.file:  ld      a,h
        cp      high ZBUF_END
        jr      nz,.have
        push    bc
        push    de
        ld      hl,pic_left
        call    is_zero32
        jr      z,pic_zx_fail
        ld      a,(pic_fh)
        ld      hl,pic_pos
        call    seek_to
        jr      c,pic_zx_fail
        ld      bc,ZBUF_SIZE                ; that, or what is left if less
        ld      hl,(pic_left + 2)
        ld      a,h
        or      l
        jr      nz,.size
        ld      hl,(pic_left)
        sbc     hl,bc
        jr      nc,.size
        ld      bc,(pic_left)
.size:  ld      hl,ZBUF_END
        or      a
        sbc     hl,bc
        push    hl
        push    bc
        ld      a,(pic_fh)
        call    read_to
        pop     de
        jp      c,pic_zx_fail
        ld      a,b
        cp      d
        jp      nz,pic_zx_fail
        ld      a,c
        cp      e
        jp      nz,pic_zx_fail
        pop     hl
        push    hl
        push    bc
        call    st_xor
        pop     bc
        ld      hl,work32
        call    set32
        ld      hl,pic_pos
        ld      de,work32
        call    add32
        ld      hl,pic_left
        ld      de,work32
        call    sub32
        pop     hl
        pop     de
        pop     bc
.have:  ld      a,(hl)
        inc     hl
        ret

; ZX0, standard format version 2, from pic_get to DE, never outside the screen at 0x6000.
pic_zx0:
        ld      hl,-PIC_END
        ld      (zx_limit),hl
        ld      hl,ZBUF_END                 ; empty: the first byte reads
zx0_from:
        push    hl
        ld      hl,$ffff
        ld      (zx_last),hl
        pop     hl
        ld      bc,0
        ld      a,$80
.literals:
        call    .elias
        call    .room
        push    af
.lit:   call    pic_get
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
        ld      hl,-$6000                   ; produced + (negative offset) must carry
        add     hl,de
        push    de
        ld      de,(zx_last)
        add     hl,de
        pop     de
        jp      nc,pic_zx_fail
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
        call    pic_get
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
        call    pic_get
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
        call    pic_get
        scf
        rla
.skip:  ret     c
.back:  add     a,a
        rl      c
        rl      b
        jr      nc,.loop
        jp      pic_zx_fail
; BC more bytes at DE must stay on the screen, and BC not be 0.
.room:  push    af
        ld      a,b
        or      c
        jp      z,pic_zx_fail
        push    hl
        ld      hl,(zx_limit)
        add     hl,de
        jp      c,pic_zx_fail               ; (DE at the end already: 0 now, and any BC would pass)
        add     hl,bc
        jr      nc,.fits
        ld      a,h                         ; exactly to its end is all right
        or      l
        jp      nz,pic_zx_fail
.fits:  pop     hl
        pop     af
        ret
