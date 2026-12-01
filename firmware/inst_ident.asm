; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The Fogjaw ident, played the way the Gods Fogjaw edition plays it (its next/intro.asm and next/sdstream.asm, the
; method copied, the code cut down to what an ident needs): IDENT.GIN is keyframes of column spans and a palette
; stream (tools/fogjaw_ident.py), shown from two Layer 2 buffers in turn, keyframe k built in the hidden one, a chunk
; a frame, while k-1 shows; IDENT.GMS is its sound, 8-bit at 15,625 Hz, which CTC 0's interrupt plays from a ring at
; 0x4000 that each frame tops up from the sound's pages. Both are in INSTALL.NEX's tail; the pictures are read from
; it as they play, through in_handle. Any key or button skips it.
;
; MMU7 is its window on Layer 2, mapped each time it is used, as an esxDOS call can put bank 0 back at 0xC000; the
; palette stream and a chunk are in pages from NextZXOS, mapped at 0x6000, which ident_play has had for it. While it
; plays, bank 0's last 8K is not there: nothing here uses it. Part of install.asm.

IN_MAXKEYS      equ 128
IN_PAL_PAGES    equ 3
SND_PAGES       equ 12                      ; the sound, read into pages before it plays: up to 96K
RING            equ $4000
RING_MASK       equ $0fff
CTC_TC          equ 112                     ; 28 MHz / 16 / 112 = 15625 Hz

; A NextREG from A; keeps every register but F.
        MACRO   NR_A reg
        push    bc
        push    af
        ld      bc,NR_SELECT
        ld      a,reg
        out     (c),a
        inc     b
        pop     af
        out     (c),a
        pop     bc
        ENDM

        MACRO   NR_N reg, value
        push    af
        ld      a,value
        NR_A    reg
        pop     af
        ENDM

; in_handle: INSTALL.NEX, at IDENT.GIN. Plays it. (The handle stays open.)
ident_main:
        ld      ix,in_hdr                   ; its header (the Gods edition's intro_pack.py)
        ld      bc,26
        call    in_read
        jp      c,in_close
        ld      a,(in_hdr)
        cp      'G'
        jp      nz,in_close
        ld      a,(in_hdr + 1)
        cp      'N'
        jp      nz,in_close
        ld      hl,(in_hdr + 4)
        ld      de,IN_MAXKEYS + 1
        or      a
        sbc     hl,de
        jp      nc,in_close
        ld      hl,(in_hdr + 10)            ; the palette stream: under 24K
        ld      a,h
        or      l
        jp      nz,in_close
        ld      hl,(in_hdr + 8)
        ld      de,IN_PAL_PAGES * $2000 + 1
        or      a
        sbc     hl,de
        jp      nc,in_close
        ld      a,(in_pages)            ; the pages ident_play had for it: the chunks', then the palette's
        or      a
        jp      z,in_close
        ld      (in_stage),a
        ld      hl,(in_hdr + 8)             ; the palette stream into its pages
        ld      ix,in_pages + 1
.pal:
        ld      a,h
        or      l
        jr      z,.paldone
        ld      a,(ix)
        inc     ix
        call    map3
        ld      bc,$2000
        or      a
        sbc     hl,bc                       ; a whole page left?
        jr      nc,.rd
        add     hl,bc
        ld      b,h
        ld      c,l
        ld      hl,0
.rd:
        push    hl
        push    ix
        ld      ix,$6000
        call    in_read
        pop     ix
        pop     hl
        jp      c,in_close
        jr      .pal
.paldone:
        ld      hl,(in_hdr + 4)             ; the key table, 4 bytes a key
        add     hl,hl
        add     hl,hl
        ld      b,h
        ld      c,l
        ld      ix,in_keys
        call    in_read
        jp      c,in_close
        call    snd_open                    ; its sound (none: silent)

        ld      hl,in_regs                  ; Layer 2, 320x256, black
        call    nextregs
        NR_N    $43,%00010000
        NR_N    $40,0
        ld      b,64
.blk:
        NR_N    $44,0
        djnz    .blk
        ld      a,L2_PAGE
        call    in_clear
        ld      a,L2_BANK2 * 2
        call    in_clear
        NR_N    $12,L2_BANK
        NR_N    $69,$80
        xor     a
        ld      (in_acc),a
        ld      (in_keyup),a
        call    pad_arm                     ; (a button held from before is no press)
        call    in_prepare_a                ; key 0, before the first frame
.k0:
        call    in_work
        ld      a,(in_state)
        or      a
        jr      nz,.k0
        ld      a,$ff
        ld      (in_cur),a                  ; nothing shown yet: frame 0 shows key 0
        ld      hl,0
        ld      (in_frame),hl
        ld      hl,$6000
        ld      (in_pptr),hl
        xor     a
        ld      (in_ppage),a
        call    snd_start
        xor     a
        ld      (frame_flag),a

.frame:
        ei
        halt
        ld      a,(frame_flag)
        or      a
        jr      z,.frame
        xor     a
        ld      (frame_flag),a
        call    in_key                      ; any key, pressed after none was
        jr      nz,.stop
        call    in_is_60hz                  ; 50 Hz: one frame of the ident a frame; 60 Hz: five per six
        ld      a,6
        jr      z,.hz
        dec     a
.hz:
        ld      hl,in_acc
        add     a,(hl)
        ld      (hl),a
.st:
        ld      a,(in_acc)
        cp      6
        jr      c,.wk
        sub     6
        ld      (in_acc),a
        call    in_step
        jr      c,.stop
        jr      .st
.wk:
        call    in_work
        call    snd_frame
        jr      .frame
.stop:
        call    snd_stop

in_close:
        ret

in_regs:
        db      $68,$80                     ; the ULA off
        db      $15,0                       ; no sprites
        db      $6b,0                       ; no tilemap
        db      $14,$e2                     ; transparent: a colour the ident does not use
        db      $4a,0
        db      $70,%00010000
        db      $16,0
        db      $71,0
        db      $17,0
        db      $1c,1
        db      $18,0
        db      $18,159
        db      $18,0
        db      $18,255
        db      $ff

; NZ for a key pressed after all were up, or a button pressed (pad_press).
in_key:
        xor     a
        in      a,($fe)
        cpl
        and     $1f
        jr      z,.up
        ld      a,(in_keyup)
        or      a
        ret
.up:
        ld      a,1
        ld      (in_keyup),a
        jp      pad_press                   ; (NZ: a button pressed, as the launcher's ident takes one)

; NZ at 60 Hz (NextREG 5, bit 2).
in_is_60hz:
        push    bc
        ld      bc,NR_SELECT
        ld      a,$05
        out     (c),a
        inc     b
        in      a,(c)
        pop     bc
        and     4
        ret

; One frame of the ident: the next key if it starts now, then this frame's colours. Carry: it is over.
in_step:
        ld      a,(in_cur)                  ; does key in_cur + 1 start on this frame?
        inc     a
        ld      hl,in_hdr + 4
        cp      (hl)
        jr      nc,.pal                     ; no more keys
        call    in_key_entry
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      hl,(in_frame)
        or      a
        sbc     hl,de
        jr      nz,.pal
.ready:
        ld      a,(in_state)                ; it must be built: finish it now if not
        or      a
        jr      z,.go
        call    in_work
        jr      .ready
.go:
        ld      hl,in_cur
        inc     (hl)
        call    .pal                        ; its colours (into its half of the palette), then show it
        push    af
        ld      a,(in_cur)
        and     1
        ld      a,L2_BANK
        jr      z,.b0
        ld      a,L2_BANK2
.b0:
        NR_A    $12
        ld      a,(in_cur)
        and     1
        or      %00010000
        NR_A    $70
        ld      a,(in_cur)                  ; and start building the one after
        inc     a
        ld      hl,in_hdr + 4
        cp      (hl)
        call    c,in_prepare_a
        pop     af
        ret
.pal:
        call    in_pmap                     ; n, then n x (entry, two bytes)
        ld      hl,(in_pptr)
        call    in_pget
        ld      b,a
        or      a
        jr      z,.pe
.pn:
        call    in_pget
        ld      c,a
        ld      a,(in_cur)
        and     1
        rrca
        rrca
        rrca
        rrca                                ; 16 x buffer
        or      c
        NR_A    $40
        call    in_pget
        NR_A    $44
        call    in_pget
        NR_A    $44
        djnz    .pn
.pe:
        ld      (in_pptr),hl
        ld      hl,(in_frame)
        inc     hl
        ld      (in_frame),hl
        ld      de,(in_hdr + 6)
        or      a
        sbc     hl,de
        ccf
        ret                                 ; carry once every frame has been

; Maps the palette stream's page in_ppage at 0x6000.
in_pmap:
        push    hl
        push    de
        ld      a,(in_ppage)
        ld      e,a
        ld      d,0
        ld      hl,in_pages + 1
        add     hl,de
        ld      a,(hl)
        call    map3
        pop     de
        pop     hl
        ret

; A = the next byte of the palette stream (HL in 0x6000-0x7FFF), into its next page at the end of one.
in_pget:
        ld      a,(hl)
        inc     hl
        bit     7,h                         ; 0x8000: the next page
        ret     z
        ld      h,$60
        push    af
        ld      a,(in_ppage)
        inc     a
        ld      (in_ppage),a
        call    in_pmap
        pop     af
        ret

; HL: key A's entry in the key table.
in_key_entry:
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        ld      de,in_keys
        add     hl,de
        ret

; Starts building key A.
in_prepare_a:
        ld      (in_bkey),a
        call    in_key_entry
        inc     hl
        inc     hl
        ld      a,(hl)                      ; base: 1 = a copy of the shown buffer first
        inc     hl
        ld      c,(hl)                      ; chunks
        ld      b,0
        ld      (in_chunks),bc
        ld      hl,in_state
        ld      (hl),1
        or      a
        jr      nz,.copy
        ld      (hl),2
        ld      a,c
        or      a
        ret     nz
        ld      (hl),0
        ret
.copy:
        xor     a
        ld      (in_cpage),a
        ret

; One unit of building: a page of the copy, or a chunk.
in_work:
        ld      a,(in_state)
        dec     a
        jr      z,.copy
        dec     a
        ret     nz
        ld      ix,in_len                   ; a chunk: its length, then its spans into the stage page
        ld      bc,2
        call    in_read
        ret     c
        ld      hl,(in_len)                 ; (at most 8K: a bad file stops here, not past the page)
        ld      de,$2001
        or      a
        sbc     hl,de
        ccf
        ret     c
        ld      a,(in_stage)
        call    map3
        ld      ix,$6000
        ld      bc,(in_len)
        call    in_read
        ret     c
        ld      a,(in_stage)                ; (in_read may have run the sound's top-up)
        call    map3
        ld      hl,$6000
        ld      de,(in_len)
        add     hl,de
        ld      (in_end),hl
        call    in_bpage                    ; B = the first page of the buffer being built
        ld      hl,$6000
        call    in_spans
        ld      hl,in_chunks
        dec     (hl)
        ret     nz
        xor     a
        ld      (in_state),a
        ret
.copy:
        call    in_bpage                    ; page in_cpage of the shown buffer to the hidden one
        ld      a,b
        xor     L2_PAGE ^ (L2_BANK2 * 2)
        ld      c,a
        ld      a,(in_cpage)
        add     a,c
        NR_A    NR_MMU7                     ; the shown one at 0xE000
        ld      a,(in_cpage)
        add     a,b
        call    map3                        ; the hidden one at 0x6000
        ld      hl,$e000
        ld      de,$6000
        ld      bc,$2000
        ldir
        ld      hl,in_cpage
        inc     (hl)
        ld      a,(hl)
        cp      10
        ret     c
        ld      a,2                         ; then the chunks, if any
        ld      (in_state),a
        ld      a,(in_chunks)
        or      a
        ret     nz
        xor     a
        ld      (in_state),a
        ret

; Writes the column spans from HL (at 0x6000) up to in_end into the buffer starting at page B.
in_spans:
        push    hl                          ; done when HL reaches the end
        ld      de,(in_end)
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        ld      e,(hl)                      ; column
        inc     hl
        ld      d,(hl)
        inc     hl
        push    hl                          ; (0-319 only: a bad file stops here, not in the next pages)
        ld      hl,319
        or      a
        sbc     hl,de
        pop     hl
        ret     c
        ld      a,e                         ; page = buffer + column / 32
        rlca
        rlca
        rlca
        and     7
        sla     d
        sla     d
        sla     d
        or      d
        add     a,b
        NR_A    NR_MMU7
        ld      a,e
        and     31
        or      $e0
        ld      d,a                         ; DE = 0xE000 + (column % 32) x 256 + first line
        ld      e,(hl)
        inc     hl
        ld      a,(hl)                      ; count (0 = 256)
        inc     hl
        push    bc
        ld      c,a
        ld      b,0
        or      a
        jr      nz,.n
        inc     b
.n:
        ldir
        pop     bc
        jr      in_spans

; B = the first page of the buffer key in_bkey is built in.
in_bpage:
        ld      a,(in_bkey)
        and     1
        ld      b,L2_PAGE
        ret     z
        ld      b,L2_BANK2 * 2
        ret

; A = the first page of a buffer: its 10 pages colour 0.
in_clear:
        ld      b,10
.p:
        NR_A    NR_MMU7
        ld      hl,$e000
        ld      de,$e001
        ld      (hl),0
        push    bc
        ld      bc,$1fff
        ldir
        pop     bc
        inc     a
        djnz    .p
        ret

; IX = buffer, BC = length: read from the ident (carry on error).
in_read:
        ld      a,(in_handle)
        rst     8
        db      F_READ
        ret

; ---- its sound

; IDENT.GMS from INSTALL.NEX into snd_pages, which ident_play has not yet filled: snd_on 1 if it is all there. Pages
; NextZXOS cannot give leave it silent.
snd_load:
        xor     a
        ld      (snd_on),a
        ld      hl,snd_pages
        ld      b,SND_NEED
.page:
        call    page_alloc
        ret     c
        ld      (hl),a
        inc     hl
        djnz    .page
        ld      hl,own_gms
        call    nex_seek
        ret     c
        ld      hl,snd_pages
        ld      b,SND_NEED
.read:
        ld      a,(hl)
        call    map3
        push    bc
        push    hl
        dec     b                           ; Z: the last page, which takes what is left of it
        ld      bc,$2000
        jr      nz,.whole
        ld      bc,tl_gms_len - (SND_NEED - 1) * $2000
.whole:
        ld      a,(nex_handle)
        ld      ix,$6000
        rst     8
        db      F_READ
        pop     hl
        pop     bc
        ret     c
        inc     hl
        djnz    .read
        ld      a,1
        ld      (snd_on),a
        ret

; The ring filled from the sound's start: "GM", 1, 0, the loop's start, then the samples. Silent if it is not one.
snd_open:
        ld      a,(snd_on)
        or      a
        ret     z
        ld      a,(snd_pages)
        call    map3
        ld      a,($6000)
        cp      'G'
        jr      z,.ok
        xor     a
        ld      (snd_on),a
        ret
.ok:
        xor     a
        ld      (snd_pg),a
        ld      hl,8
        ld      (snd_pos),hl
        ld      hl,(tl_gms_len - 8) & $ffff
        ld      (snd_left),hl
        ld      hl,(tl_gms_len - 8) >> 16
        ld      (snd_left+2),hl
        ld      hl,RING                     ; the ring full, but a byte
        ld      (ring_r),hl
        ld      (ring_w),hl
        ld      bc,RING_MASK
        jp      snd_fill

; Starts the sound, if it opened: the DACs on, CTC 0 at 15,625 Hz, its interrupt on.
snd_start:
        ld      a,(snd_on)
        or      a
        ret     z
        ld      bc,NR_SELECT                ; TurboSound and the 8-bit DACs on
        ld      a,$08
        out     (c),a
        inc     b
        in      a,(c)
        or      %00001010
        out     (c),a
        dec     b
        ld      a,$84                       ; and their ports: SpecDrum $DF, GS Covox $B3
        out     (c),a
        inc     b
        in      a,(c)
        or      %11000010
        out     (c),a
        ld      bc,CTC0
        ld      a,%10000111                 ; interrupt, timer, prescaler 16, time constant follows, reset
        out     (c),a
        ld      a,CTC_TC
        out     (c),a
        NR_N    $c5,%00000001               ; CTC 0's interrupt on
        ret

; Each frame: the ring topped up behind what the interrupt has played.
snd_frame:
        ld      a,(snd_on)
        or      a
        ret     z
        ld      hl,(ring_r)
        ld      de,(ring_w)
        or      a
        sbc     hl,de
        dec     hl
        ld      a,h
        and     RING_MASK >> 8
        ld      b,a
        ld      c,l
        ld      a,b
        or      c
        ret     z
; BC bytes into the ring at ring_w, in up to two pieces; silence once the file is over.
snd_fill:
        ld      (snd_want),bc
.more:
        ld      hl,(snd_want)
        ld      a,h
        or      l
        ret     z
        ld      de,(ring_w)                 ; a piece: what is wanted, or to the ring's end
        ld      hl,RING + RING_MASK + 1
        or      a
        sbc     hl,de
        ld      bc,(snd_want)
        push    hl
        or      a
        sbc     hl,bc
        pop     hl
        jr      c,.piece
        ld      h,b
        ld      l,c
.piece:
        ld      b,h
        ld      c,l
        push    bc
        ld      ix,(ring_w)
        call    snd_get
        pop     de                          ; asked for
.read:
        ld      h,d                         ; what was not read: silence
        ld      l,e
        or      a
        sbc     hl,bc
        jr      z,.full
        push    de
        push    hl
        ld      hl,(ring_w)
        add     hl,bc
        pop     bc
.quiet:
        ld      (hl),$80
        inc     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,.quiet
        pop     de
.full:
        ld      hl,(ring_w)                 ; on by what was asked for, round the ring
        add     hl,de
        ld      a,h
        and     RING_MASK >> 8
        or      RING >> 8
        ld      h,a
        ld      (ring_w),hl
        ld      hl,(snd_want)
        or      a
        sbc     hl,de
        ld      (snd_want),hl
        jr      .more

snd_stop:
        ld      a,(snd_on)
        or      a
        ret     z
        NR_N    $c5,0                       ; CTC 0's interrupt off, and it stopped
        ld      bc,CTC0
        ld      a,%00000011
        out     (c),a
        ld      a,$80                       ; the DACs quiet
        out     ($df),a
        out     ($b3),a
        xor     a
        ld      (snd_on),a
        ret

; Up to BC bytes of the sound, from where it is, to IX (in the ring), a piece of a page at a time. BC: how many
; there were, less at its end.
snd_get:
        push    bc                          ; asked for
        ld      hl,(snd_left+2)
        ld      a,h
        or      l
        jr      nz,.counted
        ld      hl,(snd_left)
        or      a
        sbc     hl,bc
        jr      nc,.counted
        ld      bc,(snd_left)
.counted:
        ld      (snd_got),bc
.piece:
        ld      a,b
        or      c
        jr      z,.done
        ld      hl,(snd_pos)                ; at a page's end: the next
        ld      a,h
        cp      $20
        jr      c,.page
        ld      hl,snd_pg
        inc     (hl)
        ld      hl,0
        ld      (snd_pos),hl
.page:
        push    bc
        ld      a,(snd_pg)
        ld      e,a
        ld      d,0
        ld      hl,snd_pages
        add     hl,de
        ld      a,(hl)
        call    map3
        ld      hl,$2000                    ; what this page has left
        ld      de,(snd_pos)
        or      a
        sbc     hl,de
        pop     bc
        push    bc
        or      a
        sbc     hl,bc
        jr      nc,.all                     ; all that is wanted
        add     hl,bc
        ld      b,h
        ld      c,l
.all:
        ld      hl,(snd_pos)
        push    hl
        add     hl,bc
        ld      (snd_pos),hl
        pop     hl
        ld      a,h
        or      $60
        ld      h,a
        push    ix
        pop     de
        push    bc
        ldir
        pop     bc
        push    de
        pop     ix
        pop     hl                          ; still wanted
        or      a
        sbc     hl,bc
        ld      b,h
        ld      c,l
        jr      .piece
.done:
        ld      hl,(snd_left)
        ld      bc,(snd_got)
        or      a
        sbc     hl,bc
        ld      (snd_left),hl
        jr      nc,.left
        ld      hl,(snd_left+2)
        dec     hl
        ld      (snd_left+2),hl
.left:
        pop     de
        ld      bc,(snd_got)
        or      a
        ret

in_hdr          equ     PC                  ; (bank 5: what NextZXOS reads into stays below 0xC000)
in_keys         equ     PC + 32
in_len          equ     in_keys + IN_MAXKEYS * 4
in_stage:       db      0
in_acc:         db      0
in_keyup:       db      0
in_cur:         db      0
in_frame:       dw      0
in_pptr:        dw      0
in_ppage:       db      0
in_bkey:        db      0
in_chunks:      dw      0
in_state:       db      0
in_cpage:       db      0
in_end:         dw      0
snd_want:       dw      0
