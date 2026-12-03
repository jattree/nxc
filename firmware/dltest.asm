; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; DLTEST, a dot command to try the update's downloader on a Next: NET (net.asm, part 2 of c:/dot/NXC) fetches one
; file into c:/nxcupd/DLTEST.PRT, hashed with BLAKE2s-256 as it comes (crypto/blake2s.asm), and says how long it
; took, how fast, whether the hash was right, and how the Wi-Fi chip and the card behaved: pieces, lost pieces,
; quiet answers, the longest gap, the longest card write, the UART's full bits.
;
;   .dltest                 a 1.1 MB file from updates.fogjaw.com
;   .dltest URL             http://HOST[:PORT]/PATH: the 1 MB test file tools/dltest_serve.py serves
;   -f                      begin again (the .PRT deleted first); without it a .PRT left by BREAK is gone on with
;   -k                      keep the file when it is whole (otherwise deleted, so the next run fetches again)
;
; BREAK stops it; what came is kept for the next run. The file holds this 8K, then NET (8K, run at 0x6000) and a
; small HASH (8K, run at 0x4000), read into pages of their own. NET runs as in the launcher, with what the launcher
; gives it here: frames (an IM2 frame interrupt), task_yield (draws the progress bar), lib_call (maps HASH at
; 0x4000), NAMEBUF and the upd_* fields, all in a fourth page at 0x8000.
;
; Build: sjasmplus --nologo --raw=DLTEST firmware/dltest.asm

        DEFINE  CRYPTO_LIB
        include "upd_defs.asm"

M_GETHANDLE     equ $8d
M_P3DOS         equ $94
F_OPEN          equ $9a
F_CLOSE         equ $9b
F_READ          equ $9d
F_WRITE         equ $9e
F_SEEK          equ $9f
F_MKDIR         equ $aa
F_STAT          equ $ac
F_UNLINK        equ $ad
IDE_BANK        equ $01bd
NR_SELECT       equ $243b
NR_ACCESS       equ $253b

; the fourth page, at 0x8000: the IM2 table, the interrupt, the launcher's fields as NET knows them, the stack
VPAGE           equ $8000
IM2_TABLE       equ $8000                   ; the Next's vectors 0 to 15 (hardware IM2, NextREG $C0: from 0)
NOP_ISR_AT      equ $8100
ISR_AT          equ $8110
V               equ $8200
frames          equ V + 0                   ; 2
upd_rx          equ V + 2                   ; 1
upd_status      equ V + 3                   ; 2
upd_got         equ V + 5                   ; 4
upd_size        equ V + 9                   ; 4
upd_hash        equ V + 13                  ; 32
upd_url         equ V + 45                  ; 48
upd_file        equ V + 93                  ; 32
NAMEBUF         equ V + 125                 ; 64
HOSTBUF         equ V + 189                 ; 40
PORTBUF         equ V + 229                 ; 8
lc_hl           equ V + 237                 ; 2
lc_old          equ V + 239                 ; 1
bar_next        equ V + 240                 ; 4: got at which the bar's next cell is drawn
bar_step        equ V + 244                 ; 4
bar_x           equ V + 248                 ; 1
slow_yield      equ V + 249                 ; 2: a test's slow launcher, loops of 33 T-states each
cancel_after    equ V + 251                 ; 2: a test's launcher that wants the task to end at this yield
upd_win         equ V + 253                 ; 1: NET's window: how many pages,
slow_at         equ V + 254                 ; 2: a test's: slow_yield only at this yield (0: at every one)
upd_win_pages   equ V + 512 + 256 + 64      ; 8: and which
GMRBUF          equ V + 256                 ; 256
MEMBUF          equ V + $600                ; -m: the answer, mem_room long at most
STACK_TOP       equ $a000

        org     $2000

; HL: the arguments, or 0.
dot_start:
        ld      (args),hl
        ld      a,i                         ; P/V = IFF2: were interrupts on?
        ld      a,0
        jp      po,.di
        inc     a
.di:    ld      (entry_ei),a
        ld      a,i
        ld      (entry_i),a
        ld      (entry_sp),sp
        call    parse_args
        jp      c,usage
        ld      hl,s_title
        call    print
        ld      hl,URLBUF
        call    print0
        ld      a,13
        rst     $10
        call    take_pages                  ; on BASIC's stack (M_P3DOS)
        ld      hl,s_no_ram
        jp      c,say_out
        di
        ld      sp,stub_stack
        ld      a,$07                       ; what is changed, read first: the speed, MMU2 to MMU5
        call    nr_read
        ld      (save_speed),a
        ld      a,$52
        call    nr_read
        ld      (save_mmu),a
        ld      a,$53
        call    nr_read
        ld      (save_mmu + 1),a
        ld      a,$54
        call    nr_read
        ld      (save_mmu + 2),a
        ld      a,$55
        call    nr_read
        ld      (save_mmu + 3),a
        ld      hl,save_int                 ; the interrupt's NextREGs
        ld      de,int_regs
.ints:  ld      a,(de)
        cp      $ff
        jr      z,.speed
        push    hl
        push    de
        call    nr_read
        pop     de
        pop     hl
        ld      (hl),a
        inc     hl
        inc     de
        inc     de
        jr      .ints
.speed: ld      a,$07                       ; 28 MHz
        ld      e,3
        call    nr_write
        call    load_parts
        jp      c,parts_bad
        call    set_up                      ; the fourth page at 0x8000, the fields
        ld      a,$80                       ; the frame interrupt: the Next's IM2 mode, as the launcher has it
        ld      i,a
        ld      hl,int_regs
.reg:   ld      a,(hl)
        inc     hl
        cp      $ff
        jr      z,.im2
        ld      e,(hl)
        inc     hl
        push    hl
        call    nr_write
        pop     hl
        jr      .reg
.im2:   im      2
        ld      sp,STACK_TOP
        ei
        call    run
        di
        call    report                      ; (while the pages are still there to read)
        call    report_file
        call    tidy_file
        ld      hl,save_row                 ; the bottom row as it was
        ld      de,$5ae0
        ld      bc,32
        ldir
        jr      finish
parts_bad:
        ld      hl,s_cut
        ld      de,RES
        call    copy0
finish:
        di
        ld      sp,stub_stack
        im      1
        ld      a,(entry_i)
        ld      i,a
        ld      a,$52                       ; the pages as they were
        ld      hl,save_mmu
        ld      b,4
.mmu:   push    bc
        ld      e,(hl)
        push    hl
        push    af
        call    nr_write
        pop     af
        pop     hl
        pop     bc
        inc     hl
        inc     a
        djnz    .mmu
        ld      a,$07
        ld      hl,save_speed
        ld      e,(hl)
        call    nr_write
        ld      hl,save_int                 ; the interrupt's NextREGs as they were
        ld      de,int_regs
.ints:  ld      a,(de)
        cp      $ff
        jr      z,.back
        push    hl
        push    de
        ld      e,(hl)
        call    nr_write
        pop     de
        pop     hl
        inc     hl
        inc     de
        inc     de
        jr      .ints
.back:  ld      sp,(entry_sp)
        call    give_pages
        ld      hl,RES
        call    print0
        call    stub_ei
        or      a
        ret

say_out:                                    ; HL: a message, its last character with bit 7 set
        call    print
        call    stub_ei
        or      a
        ret
usage:  ld      hl,s_usage
        jr      say_out

stub_ei:
        ld      a,(entry_ei)
        or      a
        ret     z
        ei
        ret

; ---- the run, on the fourth page's stack with the interrupt on

run:    ld      a,$fe                       ; (no frame interrupt: said so, nothing done)
        ld      (r_open),a
        call    lines                       ; the video timing, for the card writes' times
        ret     c
        ld      hl,(frames)
        ld      (t_start),hl
        ld      c,1                         ; foreground: BREAK stops it (-b: the background's waits, no BREAK)
        ld      a,(bg)
        or      a
        jr      z,.open
        dec     c
.open:  call    net_open
        ld      (r_open),a
        or      a
        ret     nz
        ld      hl,(frames)
        ld      (t_open),hl
        call    gmr
        ld      hl,(frames)
        ld      (t_fetch),hl
        ld      a,(mem)
        or      a
        jr      z,.file
        ld      de,MEMBUF                   ; -m: into memory, as the check takes u1
        ld      bc,(mem_room)
        call    net_get_mem
        ld      (r_fetch),a
        ld      (upd_got),bc
        jr      .done
.file:  call    net_fetch
        ld      (r_fetch),a
.done:
        ld      hl,(frames)
        ld      (t_end),hl
        jp      net_close

; The line the frame interrupt comes at, and the lines in a frame: the largest line seen in the frame after. Carry
; if the frame interrupt does not come.
lines:  call    .next
        ret     c
        call    net.line_now.raw
        ld      (net.n_lint),hl
        ld      hl,0
        ld      (lpf_max),hl
        ld      hl,(frames)
        ld      (lpf_f),hl
.max:   call    net.line_now.raw
        ld      de,(lpf_max)
        or      a
        sbc     hl,de
        add     hl,de
        jr      c,.less
        ld      (lpf_max),hl
.less:  ld      hl,(frames)
        ld      de,(lpf_f)
        or      a
        sbc     hl,de
        jr      z,.max
        ld      hl,(lpf_max)
        inc     hl
        ld      (net.n_lpf),hl
        or      a
        ret
.next:  ld      hl,(frames)                 ; to the next frame, half a second at most
        ld      bc,0
.wait:  ld      de,(frames)
        or      a
        sbc     hl,de
        add     hl,de
        jr      nz,.came
        dec     bc
        ld      a,b
        or      c
        jr      nz,.wait
        scf
        ret
.came:  or      a
        ret

; AT+GMR: what the chip says, a second at most, into GMRBUF.
gmr:    call    net.uart_drain
        ld      hl,s_gmr                    ; (and AT+UART_CUR?: whether a faster UART could be asked for)
        call    net.uart_text
        ld      de,GMRBUF
        ld      hl,(frames)
        ld      bc,50
        add     hl,bc
        ld      (t_gmr),hl
.poll:  call    net.uart_get
        jr      nc,.none
        ld      (de),a
        inc     e                           ; (256 at most, round)
        jr      .poll
.none:  ld      hl,(t_gmr)
        ld      bc,(frames)
        or      a
        sbc     hl,bc
        jr      nc,.poll
        xor     a
        ld      (de),a
        ret

; ---- what NET is given by the launcher

; The launcher's pad stops its update (NET's tick asks): here only BREAK does. NZ.
stop_pad:
        or      1
        ret

; Back to the launcher, which only draws the bar: a cell for each 1/32 of the file. NC: go on.
task_yield:
        push    hl
        push    de
        push    bc
        ld      hl,(cancel_after)           ; (a test's launcher that wants the task to end: carry from then on)
        ld      a,h
        or      l
        jr      z,.go
        dec     hl
        ld      a,h
        or      l
        jr      nz,.count
        inc     hl                          ; (stays at 1)
        ld      (cancel_after),hl
        pop     bc
        pop     de
        pop     hl
        scf
        ret
.count: ld      (cancel_after),hl
.go:    ld      hl,(slow_at)                ; (a test's launcher slow once, at that yield; 0: every time)
        ld      a,h
        or      l
        jr      z,.every
        dec     hl
        ld      (slow_at),hl
        ld      a,h
        or      l
        jr      nz,.bar
        dec     hl                          ; (then never again)
        ld      (slow_at),hl
.every: ld      hl,(slow_yield)             ; (a test's slow launcher)
.slow:  ld      a,h
        or      l
        jr      z,.bar
        dec     hl
        jr      .slow
.bar:   ld      hl,upd_got
        ld      de,bar_next
        call    cmp32de
        jr      c,.out
        ld      a,(bar_x)
        cp      32
        jr      nc,.out
        inc     a
        ld      (bar_x),a
        ld      e,a                         ; the bottom row's attribute
        ld      d,0
        ld      hl,$5ae0 - 1
        add     hl,de
        ld      (hl),%00100000              ; green paper
        ld      hl,bar_next
        ld      de,bar_step
        ld      b,4
        or      a
.add:   ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .add
.out:   pop     bc
        pop     de
        pop     hl
        or      a
        ret

; A: a slot B part (one here: HASH); HL: an entry. As the launcher's: HASH mapped at 0x4000 through map2, called,
; and then what map2's note says was there put back (so a page mapped at 0x4000 without map2 would not be).
lib_call:
        ld      (lc_hl),hl
        ld      a,(mmu2)
        ld      (lc_old),a
        ld      a,(page_hash)
        call    map2
        ld      hl,(lc_hl)
        call    .go
        push    af
        ld      a,(lc_old)
        call    map2
        pop     af
        ret
.go:    jp      (hl)

; A: the page for 0x4000 (MMU2), as the launcher's map2 (which keeps a note of it). Keeps all.
map2:   push    af
        push    bc
        ld      (mmu2),a
        ld      bc,NR_SELECT
        ld      a,$52
        out     (c),a
        inc     b
        ld      a,(mmu2)
        out     (c),a
        pop     bc
        pop     af
        ret

; HL, DE: two 32-bit numbers. Carry if HL's is the smaller.
cmp32de:
        inc     hl
        inc     hl
        inc     hl
        inc     de
        inc     de
        inc     de
        ld      b,4
.c:     ld      a,(de)
        cp      (hl)
        jr      nz,.diff
        dec     hl
        dec     de
        djnz    .c
        or      a
        ret
.diff:  ccf
        ret

; ---- the pages

take_pages:
        ld      hl,pages
        ld      b,PAGES
.page:  push    bc
        push    hl
        ld      hl,$0001                    ; allocate
        call    ide_bank
        pop     hl
        pop     bc
        jr      nc,.none
        ld      (hl),a
        inc     hl
        djnz    .page
        or      a
        ret
.none:  call    give_pages
        scf
        ret

give_pages:
        ld      hl,pages
        ld      b,PAGES
.page:  ld      a,(hl)
        or      a
        jr      z,.next
        ld      (hl),0
        push    bc
        push    hl
        ld      e,a
        ld      hl,$0003                    ; free
        call    ide_bank
        pop     hl
        pop     bc
.next:  inc     hl
        djnz    .page
        ret

; HL: the reason, E a page. A: the page given; carry for success. Never with the stack in the 8K.
ide_bank:
        exx
        ld      de,IDE_BANK
        ld      c,7
        rst     $08
        db      M_P3DOS
        ld      a,e
        ret

; NET and HASH from this file into their pages, through 0x6000; NET left there. Carry if not as they should be.
load_parts:
        ld      a,(page_hash)
        ld      hl,$4000                    ; HASH: the file's third 8K
        call    load_8k
        ret     c
        ld      a,(page_net)
        ld      hl,$2000                    ; NET: its second
        call    load_8k
        ret     c
        ld      hl,NET_TAG_AT
        ld      de,s_net_tag
        ld      b,4
.tag:   ld      a,(de)
        cp      (hl)
        scf
        ret     nz
        inc     hl
        inc     de
        djnz    .tag
        or      a
        ret

; A: a page; HL: where in this file (its low 16 bits). 8K from there into the page, mapped at 0x6000.
load_8k:
        ld      e,a
        ld      a,$53
        push    hl
        call    nr_write
        rst     $08
        db      M_GETHANDLE
        pop     de
        ret     c
        ld      (own_handle),a
        ld      bc,0
        ld      hl,0
        push    hl
        pop     ix
        rst     $08
        db      F_SEEK
        ret     c
        ld      a,(own_handle)
        ld      hl,$6000
        push    hl
        pop     ix
        ld      bc,$2000
        rst     $08
        db      F_READ
        ret     c
        ld      a,b
        cp      $20
        scf
        ret     nz
        or      a
        ret

; The fourth page at 0x8000, cleared; the IM2 table and the interrupt; NET's fields; NET pointed at the host.
set_up: ld      a,$54
        ld      hl,page_vars
        ld      e,(hl)
        call    nr_write
        ld      hl,VPAGE
        ld      de,VPAGE + 1
        ld      bc,$1fff
        ld      (hl),0
        ldir
        ld      hl,IM2_TABLE            ; every vector a plain return but the frame's
        ld      b,16
.vec:   ld      (hl),low NOP_ISR_AT
        inc     hl
        ld      (hl),high NOP_ISR_AT
        inc     hl
        djnz    .vec
        ld      hl,ISR_AT
        ld      (IM2_TABLE + 11 * 2),hl
        ld      hl,$4ded                    ; ei, reti
        ld      (NOP_ISR_AT + 1),hl
        ld      a,$fb
        ld      (NOP_ISR_AT),a
        ld      a,$4d
        ld      (NOP_ISR_AT + 2),a
        ld      hl,isr
        ld      de,ISR_AT
        ld      bc,isr_end - isr
        ldir
        ld      hl,HOST
        ld      de,HOSTBUF
        call    copy0
        ld      hl,PORT
        ld      de,PORTBUF
        call    copy0
        ld      a,WIN                       ; the window
        ld      (upd_win),a
        ld      hl,page_win
        ld      de,upd_win_pages
        ld      bc,WIN
        ldir
        ld      hl,HOSTBUF
        ld      (net.n_host),hl
        ld      hl,PORTBUF
        ld      (net.n_port),hl
        ld      hl,PATH
        ld      de,upd_url
        call    copy0
        ld      hl,s_file
        ld      de,upd_file
        call    copy0
        ld      hl,(want)
        ld      de,upd_size
        ld      bc,36                       ; the size, then the hash
        ldir
        ld      hl,upd_size                 ; the bar: a cell each 1/32
        ld      de,bar_step
        ld      bc,4
        ldir
        ld      b,5
.div:   ld      hl,bar_step + 3
        srl     (hl)
        dec     hl
        rr      (hl)
        dec     hl
        rr      (hl)
        dec     hl
        rr      (hl)
        djnz    .div
        ld      hl,bar_step
        ld      de,bar_next
        ld      bc,4
        ldir
        ld      hl,$5ae0                    ; the bottom row (kept): grey till it fills
        ld      de,save_row
        ld      bc,32
        ldir
        ld      hl,$5ae0
        ld      de,$5ae1
        ld      bc,31
        ld      (hl),%00111000
        ldir
        ld      hl,s_dir                    ; c:/nxcupd there
        push    hl
        pop     ix
        ld      a,'*'
        rst     $08
        db      F_MKDIR
        ld      a,(fresh)
        or      a
        jr      z,.have
        call    file_name
        ld      a,'*'
        rst     $08
        db      F_UNLINK
.have:  call    file_name                   ; what is there already
        ld      de,STAT
        ld      a,'*'
        rst     $08
        db      F_STAT
        ld      hl,0
        ld      (had),hl
        ld      (had + 2),hl
        ret     c
        ld      hl,(STAT + 7)
        ld      (had),hl
        ld      hl,(STAT + 9)
        ld      (had + 2),hl
        ret

file_name:
        ld      hl,s_file
        ld      de,NAMEBUF
        call    copy0
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ret

; The report into c:/nxcupd/DLTEST.TXT too, for a computer to read.
report_file:
        ld      hl,s_report_file
        push    hl
        pop     ix
        ld      b,$0e                       ; write, create or truncate
        ld      a,'*'
        rst     $08
        db      F_OPEN
        ret     c
        push    af
        ld      hl,RES                      ; its length, to its 0
        ld      bc,0
.len:   ld      a,(hl)
        or      a
        jr      z,.write
        inc     hl
        inc     bc
        jr      .len
.write: pop     af
        push    af
        ld      hl,RES
        push    hl
        pop     ix
        rst     $08
        db      F_WRITE
        pop     af
        rst     $08
        db      F_CLOSE
        ret

; The file deleted when whole, unless -k.
tidy_file:
        ld      a,(r_fetch)
        or      a
        ret     nz
        ld      a,(r_open)
        or      a
        ret     nz
        ld      a,(keep)
        or      a
        ret     nz
        call    file_name
        ld      a,'*'
        rst     $08
        db      F_UNLINK
        ret

; The frame interrupt, copied to ISR_AT.
isr:    push    af
        push    hl
        ld      hl,(frames)
        inc     hl
        ld      (frames),hl
        pop     hl
        pop     af
        ei
        reti
isr_end:

int_regs:
        db      $c0,%00000001               ; hardware IM2, vectors from 0
        db      $c4,%00000001               ; the ULA's frame interrupt
        db      $c5,0                       ; no CTC interrupts
        db      $c6,0                       ; no UART interrupts
        db      $ff

nr_write:                                   ; NextREG A = E
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        out     (c),e
        ret
nr_read:                                    ; A = NextREG A
        ld      bc,NR_SELECT
        out     (c),a
        inc     b
        in      a,(c)
        ret

; ---- the arguments

; HL: the arguments. -f, -k and a URL, in any order. Carry if not understood.
parse_args:
        ld      hl,s_default
        ld      de,URLBUF
        call    copy0
        ld      hl,default_want
        ld      (want),hl
        ld      hl,(args)
        ld      a,h
        or      l
        jr      z,.url
.word:  call    .space
        call    .end
        jr      z,.url
        cp      '-'
        jr      nz,.given
        inc     hl
        ld      a,(hl)
        or      $20
        inc     hl
        cp      'f'
        jr      z,.f
        cp      'm'
        jr      z,.m
        cp      'b'
        jr      z,.b
        cp      'k'
        scf
        ret     nz
        ld      (keep),a
        jr      .word
.f:     ld      (fresh),a
        jr      .word
.m:     ld      (mem),a
        jr      .word
.b:     ld      (bg),a
        jr      .word
.given: ld      de,URLBUF                   ; a URL: to the next space or the end
.c:     call    .end
        jr      z,.got
        cp      ' '
        jr      z,.got
        ld      (de),a
        inc     hl
        inc     de
        jr      .c
.got:   xor     a
        ld      (de),a
        push    hl
        ld      hl,lan_want
        ld      (want),hl
        pop     hl
        jr      .word
.space: ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        jr      .space
.end:   ld      a,(hl)                      ; Z at the end: 0, CR or ':'
        or      a
        ret     z
        cp      13
        ret     z
        cp      ':'
        ret     nz
        inc     hl
        ld      a,(hl)
        dec     hl
        cp      '/'                         ; (but not the ':' of http://, nor of :PORT)
        jr      z,.not
        sub     '0'
        cp      10
        jr      c,.not
        xor     a
        ret
.not:   ld      a,':'
        or      a
        ret
.url:   ld      hl,URLBUF                   ; http://HOST[:PORT]/PATH into HOST, PORT, PATH
        ld      de,s_http
        ld      b,7
.h:     ld      a,(hl)
        or      $20
        ex      de,hl
        cp      (hl)
        ex      de,hl
        scf
        ret     nz
        inc     hl
        inc     de
        djnz    .h
        ld      de,HOST
.host:  ld      a,(hl)
        or      a
        scf
        ret     z
        cp      '/'
        jr      z,.path80
        cp      ':'
        jr      z,.port
        ld      (de),a
        inc     hl
        inc     de
        jr      .host
.path80:
        xor     a
        ld      (de),a
        ld      de,PORT
        ld      a,'8'
        ld      (de),a
        inc     de
        ld      a,'0'
        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        jr      .path
.port:  xor     a
        ld      (de),a
        inc     hl
        ld      de,PORT
.p:     ld      a,(hl)
        or      a
        scf
        ret     z
        cp      '/'
        jr      z,.pend
        ld      (de),a
        inc     hl
        inc     de
        jr      .p
.pend:  xor     a
        ld      (de),a
.path:  ld      de,PATH
        call    copy0
        or      a
        ret

; HL to DE, its 0 too.
copy0:  ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,copy0
        ret

; ---- the report, into RES

report: ld      de,RES
        ld      a,(r_open)
        or      a
        jr      z,.chip
        inc     a
        inc     a
        ld      hl,s_no_frame
        jr      z,.say
        ld      hl,s_no_chip
.say:
        call    put
        jp      .end
.chip:  call    gmr_line
        ld      hl,s_result
        call    put
        ld      a,(r_fetch)
        or      a
        jr      nz,.code
        ld      hl,s_ok
        call    put
        jr      .bytes
.code:  ld      hl,s_e
        call    put
        ld      a,(r_fetch)
        ld      l,a
        ld      h,0
        call    put_dec16
        cp      E_STATUS
        jr      nz,.bytes
        ld      a,' '
        ld      (de),a
        inc     de
        ld      hl,(upd_status)
        call    put_dec16
.bytes: call    nl
        ld      hl,s_had                    ; on the card before
        call    put
        ld      hl,had
        call    put_dec32
        call    nl
        push    de
        ld      hl,upd_got                  ; fetched now: got less had
        ld      bc,had
        ld      ix,fetched
        call    sub32
        pop     de
        ld      hl,s_fetched
        call    put
        ld      hl,fetched
        call    put_dec32
        ld      hl,s_in
        call    put
        ld      hl,(t_end)                  ; the time, in tenths of a second
        ld      bc,(t_fetch)
        or      a
        sbc     hl,bc
        ld      (frames_used),hl
        push    de
        ld      de,10
        call    mul16
        ld      (num),hl
        ld      (num + 2),de
        call    fps
        ld      c,a
        ld      b,0
        call    div32
        pop     de
        ld      hl,(num)
        call    put_tenths
        ld      hl,s_secs
        call    put
        call    nl
        ld      hl,fetched                  ; bytes a second: fetched x fps / frames
        push    de
        ld      de,num
        ld      bc,4
        ldir
        call    fps
        call    mul32_a
        ld      bc,(frames_used)
        ld      a,b
        or      c
        jr      nz,.rate
        inc     bc
.rate:  call    div32
        pop     de
        ld      hl,num
        call    put_dec32
        ld      hl,s_rate
        call    put
        call    nl
        ld      hl,s_requests
        call    put
        ld      hl,(net.n_requests)
        call    put_dec16
        ld      hl,s_pieces
        call    put
        ld      hl,(net.n_pieces)
        call    put_dec16
        ld      hl,s_of
        call    put
        ld      hl,(net.n_pmin)
        call    put_dec16
        ld      a,'-'
        ld      (de),a
        inc     de
        ld      hl,(net.n_pmax)
        call    put_dec16
        ld      a,')'
        ld      (de),a
        inc     de
        call    nl
        ld      hl,s_lost
        call    put
        ld      a,(net.n_lost)
        ld      l,a
        ld      h,0
        call    put_dec16
        ld      hl,s_quiet
        call    put
        ld      a,(net.n_quiets)
        ld      l,a
        ld      h,0
        call    put_dec16
        ld      hl,s_wrong
        call    put
        ld      a,(net.n_wrongs)
        ld      l,a
        ld      h,0
        call    put_dec16
        call    nl
        ld      hl,s_gap                    ; the longest gap, in ms (frames x 1000 / fps)
        call    put
        ld      hl,(net.n_gap)
        push    de
        ld      de,1000
        call    mul16
        ld      (num),hl
        ld      (num + 2),de
        call    fps
        ld      c,a
        ld      b,0
        call    div32
        pop     de
        ld      hl,(num)
        call    put_dec16
        ld      hl,s_ms
        call    put
        call    nl
        ld      hl,s_writes                 ; card writes, the longest in tenths of a ms (lines x 64 / 100)
        call    put
        ld      hl,(net.n_writes)
        call    put_dec16
        ld      hl,s_longest
        call    put
        ld      hl,(net.n_wmax)
        call    put_lines
        call    nl
        ld      hl,s_flags
        call    put
        ld      a,(net.n_flags)
        call    put_hex
        ld      hl,s_near
        call    put
        ld      hl,(net.n_near)
        call    put_dec16
        ld      hl,s_times
        call    put
        call    nl
        ld      hl,s_after
        call    put
        ld      hl,net.n_first
        call    put_tail
        ld      a,(net.n_lostseen)
        or      a
        jr      z,.end
        ld      hl,s_lostseen
        call    put
        ld      hl,net.n_lostseen
        call    put_tail
.end:   xor     a
        ld      (de),a
        ret

; HL: raster lines, at DE as N.N ms (64 us a line).
put_lines:
        push    de
        ld      de,64
        call    mul16
        ld      (num),hl
        ld      (num + 2),de
        ld      bc,100
        call    div32
        pop     de
        ld      hl,(num)
        call    put_tenths
        ld      hl,s_ms
        jp      put

; The chip's "AT version:" line, if it gave one.
gmr_line:
        ld      bc,s_atv
        call    find_line
        ld      bc,s_uartcur
        call    find_line
        ret     nz
        ld      hl,s_no_uartcur
        jp      put
; BC: a text. The line of GMRBUF that holds it, at DE (40 characters at most); NZ if there was one.
find_line:
        ld      (want_text),bc
        ld      hl,GMRBUF
.find:  ld      a,(hl)
        or      a
        ret     z
        push    hl
        push    de
        ld      de,(want_text)
.m:     ld      a,(de)
        or      a
        jr      z,.found
        cp      (hl)
        jr      nz,.no
        inc     hl
        inc     de
        jr      .m
.no:    pop     de
        pop     hl
        inc     hl
        jr      .find
.found: pop     de
        pop     hl
        ld      b,40
.c:     ld      a,(hl)
        cp      ' '
        jr      c,.nl
        ld      (de),a
        inc     hl
        inc     de
        djnz    .c
.nl:    call    nl
        or      1
        ret
nl:     ld      a,13
        ld      (de),a
        inc     de
        ret

; HL: a flag and 10 bytes. The bytes in hex.
put_tail:
        inc     hl
        ld      b,10
.b:     ld      a,(hl)
        push    hl
        push    bc
        call    put_hex
        pop     bc
        pop     hl
        ld      a,' '
        ld      (de),a
        inc     de
        inc     hl
        djnz    .b
        jr      nl

; A in two hex digits at DE.
put_hex:
        push    af
        rra
        rra
        rra
        rra
        call    .d
        pop     af
.d:     and     15
        add     a,'0'
        cp      '9' + 1
        jr      c,.put
        add     a,'A' - '0' - 10
.put:   ld      (de),a
        inc     de
        ret

; HL: text to its 0, at DE.
put:    ld      a,(hl)
        or      a
        ret     z
        ld      (de),a
        inc     hl
        inc     de
        jr      put

; A: frames a second, 50 or 60 (NextREG $05 bit 2).
fps:    push    bc
        ld      a,$05
        call    nr_read
        pop     bc
        and     4
        ld      a,50
        ret     z
        ld      a,60
        ret

; HL x DE: DEHL.
mul16:  ld      b,h
        ld      c,l
        ld      hl,0
        ld      a,16
.b:     add     hl,hl
        ex      de,hl
        adc     hl,hl
        ex      de,hl
        jr      nc,.n
        add     hl,bc
        jr      nc,.n
        inc     de
.n:     dec     a
        jr      nz,.b
        ret

; num x A.
mul32_a:
        ld      hl,num
        ld      c,a
        ld      b,4
        ld      e,0                         ; the carry byte
.byte:  push    bc
        ld      a,(hl)
        push    hl
        ld      h,a
        ld      l,0
        ld      d,0
        ld      b,8                         ; H x C, 16 bits, into HL
.bit:   add     hl,hl
        jr      nc,.nb
        ld      a,l
        add     a,c
        ld      l,a
        jr      nc,.nb
        inc     h
.nb:    djnz    .bit
        ld      a,l
        add     a,e
        ld      e,h
        jr      nc,.nc
        inc     e
.nc:    pop     hl
        ld      (hl),a
        inc     hl
        pop     bc
        djnz    .byte
        ret

; num / BC: num the quotient.
div32:  ld      hl,0
        ld      a,32
.b:     push    af
        push    hl
        ld      hl,num                      ; num x 2, its top bit out
        sla     (hl)
        inc     hl
        rl      (hl)
        inc     hl
        rl      (hl)
        inc     hl
        rl      (hl)
        pop     hl
        adc     hl,hl                       ; into the remainder
        or      a
        sbc     hl,bc
        jr      nc,.one
        add     hl,bc
        jr      .next
.one:   ld      a,(num)
        inc     a
        ld      (num),a
.next:  pop     af
        dec     a
        jr      nz,.b
        ret

; HL - BC (32-bit, in memory) into IX.
sub32:  ld      d,4
        or      a
.b:     ld      a,(bc)
        ld      e,a
        ld      a,(hl)
        sbc     a,e
        ld      (ix + 0),a
        inc     hl
        inc     bc
        inc     ix
        dec     d
        jr      nz,.b
        ret

; HL: a number of tenths, at DE as N.N.
put_tenths:
        push    de
        ld      (num),hl
        ld      hl,0
        ld      (num + 2),hl
        ld      bc,10
        call    div32                       ; (HL: the remainder)
        ld      a,l
        pop     de
        push    af
        ld      hl,(num)
        call    put_dec16
        ld      a,'.'
        ld      (de),a
        inc     de
        pop     af
        add     a,'0'
        ld      (de),a
        inc     de
        ret

put_dec16:
        push    af
        ld      (num),hl
        ld      hl,0
        ld      (num + 2),hl
        ld      hl,num
        call    put_dec32
        pop     af
        ret

; HL: a 32-bit number, in decimal at DE.
put_dec32:
        push    de
        ld      de,dnum
        ld      bc,4
        ldir
        pop     de
        ld      b,0
.div:   push    de
        ld      hl,dnum + 3
        ld      c,4
        xor     a
.byte:  ld      e,(hl)
        ld      d,8
.bit:   sla     e
        rla
        cp      10
        jr      c,.zero
        sub     10
        inc     e
.zero:  dec     d
        jr      nz,.bit
        ld      (hl),e
        dec     hl
        dec     c
        jr      nz,.byte
        pop     de
        add     a,'0'
        push    af
        inc     b
        ld      hl,(dnum)
        ld      a,h
        or      l
        ld      hl,(dnum + 2)
        or      h
        or      l
        jr      nz,.div
.put:   pop     af
        ld      (de),a
        inc     de
        djnz    .put
        ret

; ---- printing, on BASIC's stack

; The text at HL, its last character with bit 7 set.
print:  ld      a,(hl)
        push    hl
        and     $7f
        rst     $10
        pop     hl
        bit     7,(hl)
        inc     hl
        jr      z,print
        ret

; The text at HL to its 0.
print0: ld      a,(hl)
        or      a
        ret     z
        push    hl
        rst     $10
        pop     hl
        inc     hl
        jr      print0

; ---- texts and the files' sizes and hashes

s_title:        db      "NXC download test", 13, "fetching", ' ' | $80
s_usage:        db      ".dltest [-f] [-k] [-m] [-b] [URL]", 13, "-f begin again, -k keep the file", 13
                db      "-m into memory, -b background", 13
                db      "no URL: a 1.1 MB file from", 13, "updates.fogjaw.co", 'm' | $80
s_no_ram:       db      "Not enough free RA", 'M' | $80
s_cut:          db      "DLTEST is cut: copy it again", 13, 0
s_net_tag:      db      "NXN2"
s_http:         db      "http://"
s_default:      db      "http://updates.fogjaw.com/nxc/2026-11-30-573c08e/o/64f8787afc2743c7", 0
s_dir:          db      "c:/nxcupd", 0
s_file:         db      "c:/nxcupd/DLTEST.PRT", 0
s_gmr:          db      "AT+GMR", 13, 10, "AT+UART_CUR?", 13, 10, 0
s_atv:          db      "AT version:", 0
s_uartcur:      db      "+UART_CUR:", 0
s_no_uartcur:   db      "AT+UART_CUR? not taken", 13, 0
s_report_file:  db      "c:/nxcupd/DLTEST.TXT", 0
s_no_chip:      db      "No answer from the Wi-Fi chip", 13, 0
s_no_frame:     db      "The frame interrupt did not come", 13, 0
s_result:       db      "Result: ", 0
s_ok:           db      "OK, hash right", 0
s_e:            db      "error ", 0
s_had:          db      "On the card before: ", 0
s_fetched:      db      "Fetched ", 0
s_in:           db      " in ", 0
s_secs:         db      " s", 0
s_rate:         db      " bytes a second", 0
s_requests:     db      "Requests ", 0
s_pieces:       db      ", pieces ", 0
s_of:           db      " (", 0
s_lost:         db      "Lost pieces ", 0
s_quiet:        db      ", quiet ", 0
s_wrong:        db      ", wrong hash ", 0
s_gap:          db      "Longest gap ", 0
s_ms:           db      " ms", 0
s_writes:       db      "Card writes ", 0
s_longest:      db      ", longest ", 0
s_flags:        db      "UART full bits: ", 0
s_near:         db      ", 3/4 full ", 0
s_times:        db      " times", 0
s_syncs:        db      "Longest F_SYNC ", 0
s_after:        db      "After a piece: ", 0
s_lostseen:     db      "At a loss: ", 0

default_want:   dd      1167473             ; its size and BLAKE2s-256
                db      $26, $c4, $3d, $93, $c7, $ae, $6d, $92, $8f, $77, $20, $9c, $aa, $09, $ef, $4c
                db      $7d, $3b, $e6, $e1, $92, $dc, $a0, $f1, $db, $5a, $98, $e9, $83, $a8, $05, $a8
lan_want:       dd      1048576             ; tools/dltest_serve.py's file
                db      $6d, $37, $1e, $73, $66, $da, $83, $6c, $c3, $0d, $38, $00, $fe, $98, $e0, $2f
                db      $d8, $c2, $ed, $69, $8a, $56, $6d, $fe, $8c, $c6, $af, $67, $f4, $09, $f0, $b2

; ---- variables, in this 8K

args:           dw      0
entry_ei:       db      0
entry_i:        db      0
entry_sp:       dw      0
save_speed:     db      0
save_mmu:       ds      4
save_row:       ds      32
save_int:       ds      4
PAGES           equ     3 + WIN
WIN             equ     8                   ; NET's window: 64K
pages:
page_net:       db      0
page_hash:      db      0
page_vars:      db      0
page_win:       ds      WIN
own_handle:     db      0
fresh:          db      0
mem:            db      0
bg:             db      0
mem_room:       dw      290
keep:           db      0
want:           dw      0
want_text:      dw      0
mmu2:           db      10
r_open:         db      $ff
r_fetch:        db      $ff
t_start:        dw      0
t_open:         dw      0
t_fetch:        dw      0
t_end:          dw      0
t_gmr:          dw      0
lpf_max:        dw      0
lpf_f:          dw      0
frames_used:    dw      0
had:            ds      4
fetched:        ds      4
num:            ds      4
dnum:           ds      4
STAT:           ds      11
URLBUF:         ds      100
HOST:           ds      40
PORT:           ds      8
PATH:           ds      48
RES:            ds      900
dot_end:
        ASSERT  dot_end <= $3e00, "DLTEST's 8K is full"
stub_stack      equ     $3ff0
        ds      $4000 - $, 0

; ---- NET, 8K at 0x6000

        disp    $6000
        include "net.asm"
        ent

; ---- HASH, part 3 of c:/dot/NXC (crypto's upd_hash.asm), 8K at 0x4000

        disp    $4000
        include "upd_hash.asm"
        ent
