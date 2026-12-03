; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 2 of nxc.asm: NET, the update's network part (spec/UPDATE-PARTS.md, "NET, part 2"; spec/UPDATE-PROTOCOL.md,
; "The fetch"). 8K at 0x6000 (slot A), its jump table first, its labels in the module `net`. The Wi-Fi chip (the
; ESP, AT firmware) over the Next's UART at 115200; HTTP/1.1 GETs, whole or with a Range, into memory or into a file
; on the card, the file's hash (HASH, part 3, through lib_call) taken as the bytes come.
;
; The 40 ms rule. The UART keeps 512 bytes and the ESP has no flow control, so at 115200 the UART must be read at
; least every 40 ms or bytes are lost. The answer is read as it comes, byte by byte; anything slower (a hash call of
; 64 bytes or less, 5 ms; task_yield, once a frame) is done only when the UART holds nothing, one at a time. No card
; call is made while a piece can arrive: a real card has taken 63 ms to write 1K (the owner's KS3, 2026-12-01). So
; each GET asks for no more than a window of RAM holds: upd_win 8K pages (upd_win_pages), mapped one at a time at
; 0x4000 (MMU2). The body goes into the window and is hashed as it comes (64 bytes at a time copied into this page:
; HASH is mapped at 0x4000 while it runs); once the answer is all in, the next AT+CIPSTART is sent and, while the
; connection is made (nothing can arrive before the request), the window is written to the file and the file closed.
; A +IPD piece is whole only once what follows it is where it should be (CR LF +IPD, or CLOSED); only whole pieces
; are kept. Bytes lost to an overflow therefore cost the piece they were in and nothing more: the file on the card
; always ends on a whole piece, and the fetch goes on from its length with a Range. No truncation is ever needed.
; MMU2 is put back as it was at net_fetch's entry; NextZXOS is called with page 10 there.
;
; Stack: 30 bytes or so of its own, and NextZXOS's within the task's 160.

NET_TAG_AT      equ $7ffc

        MODULE  net

UART_RX         equ $143b                   ; read: a byte; write: the prescaler
UART_TX         equ $133b                   ; read: bit 0 a byte waits, bit 1 sending is full, 2 and 3 full or near
UART_CTL        equ $153b
T_AT            equ 100                     ; frames to wait: an AT command,
T_CONNECT_FG    equ 1000                    ; a connection, in the foreground (U) and in the background,
T_CONNECT_BG    equ 250
T_PROMPT        equ 250                     ; CIPSEND's >,
T_QUIET_FG      equ 500                     ; between pieces of an answer
T_QUIET_BG      equ 250
TRIES           equ 3                       ; answers in a row that bring nothing: no answer
HTTP_LINE       equ 100                     ; of a status or header line, kept
HASH_MAX        equ 64                      ; hashed 64 bytes a call
WIN_BASE        equ $4000                   ; the window's page, mapped at 0x4000
NR_MMU2_REG     equ $52
LPF_50          equ 312                     ; lines a frame, for the write times

END_CLOSED      equ 1                       ; r_end: how an answer ended
END_LOST        equ 2
END_QUIET       equ 3
END_FULL        equ 4                       ; the window full (an answer longer than asked): ended here

F_OPEN          equ $9a
F_CLOSE         equ $9b
F_READ          equ $9d
F_WRITE         equ $9e
F_SEEK          equ $9f
F_STAT          equ $ac
F_UNLINK        equ $ad
MODE_READ       equ $01
MODE_APPEND     equ $0a                     ; write, open or create
MODE_NEW        equ $0e                     ; write, create or truncate

; ---- the jump table (upd_defs.asm: net_open, net_close, net_get_mem, net_fetch)

        jp      open
        jp      close
        jp      get_mem
        jp      fetch

; C: 0 background, 1 foreground (part_call has A and HL). The UART at 115200, the chip there (AT, twice a second apart), its echo noted and
; turned off, one connection at a time. A: E_OK, or E_NO_ANSWER (no chip).
open:   ld      (n_sp),sp
        ld      a,c
        and     1
        ld      (n_fg),a
        xor     a
        ld      (n_unwind),a
        ld      (n_conn),a
        ld      (n_handle),a
        ld      (n_echo),a
        ld      (n_up),a
        ld      (r_sink),a
        IFDEF   UPD_TEST
        call    site_txt
        ENDIF
        call    uart_init
        call    hello
        jr      nc,.there
        ld      hl,(frames)                 ; once more, a second on
        ld      de,50
        add     hl,de
.pause: push    hl
        call    tick
        pop     hl
        ld      de,(frames)
        push    hl
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.pause
        call    hello
        ld      a,E_NO_ANSWER
        ret     c
.there: ld      a,1
        ld      (n_up),a
        ld      a,(n_echo)
        or      a
        jr      z,.mux
        ld      hl,s_ate0
        call    at_cmd
.mux:   ld      hl,s_cipmux
        call    at_cmd
        xor     a
        ret

        IFDEF   UPD_TEST
; A test build only: c:/nxcupd/SITE.TXT, if there, one line "HOST PORT" (a site on the owner's network, say
; "192.168.1.20 8080"), is the site asked in place of updates.fogjaw.com:80.
site_txt:
        ld      hl,s_site_txt
        ld      de,NAMEBUF
        call    copy_text
        xor     a
        ld      (de),a
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ld      b,MODE_READ
        ld      a,'*'
        rst     $08
        db      F_OPEN
        ret     c
        push    af
        ld      hl,SITEBUF
        push    hl
        pop     ix
        ld      bc,SITE_MAX
        rst     $08
        db      F_READ
        jr      nc,.read
        ld      bc,0
.read:  pop     af
        push    bc
        rst     $08
        db      F_CLOSE
        pop     bc
        ld      hl,SITEBUF                  ; the bytes read, then a 0
        add     hl,bc
        ld      (hl),0
        ld      hl,SITEBUF                  ; HOST: to the space
.host:  ld      a,(hl)
        cp      ' ' + 1
        jr      c,.space
        inc     hl
        jr      .host
.space: cp      ' '
        ret     nz
        ld      a,l
        cp      low SITEBUF
        ret     z
        ld      (hl),0
        inc     hl
        ld      d,h                         ; PORT: digits, to the line's end
        ld      e,l
.port:  ld      a,(hl)
        sub     '0'
        cp      10
        jr      nc,.end
        inc     hl
        jr      .port
.end:   ld      a,l
        cp      e
        ret     z
        ld      (hl),0
        ld      (n_port),de
        ld      hl,SITEBUF
        ld      (n_host),hl
        ret
s_site_txt:     db      "c:/nxcupd/SITE.TXT", 0
SITE_MAX        equ     63
SITEBUF:        ds      SITE_MAX + 1
        ENDIF

; Any connection closed, the echo as it was. Safe at any time, twice too.
close:  ld      a,(n_up)
        or      a
        ret     z
        ld      a,1
        ld      (n_unwind),a
        xor     a
        ld      (n_up),a
        ld      (n_conn),a
        ld      hl,s_cipclose
        call    at_cmd
        ld      a,(n_echo)
        or      a
        jr      z,.done
        ld      hl,s_ate1
        call    at_cmd
.done:  xor     a
        ld      (n_unwind),a
        ret

; A: E_* from any depth. The connection and the file closed (what is whole in the ring written first, unless the
; card is what failed), then back to the entry's caller.
fail:   ld      sp,(n_sp)
        ld      (n_code),a
        ld      a,1                         ; (BREAK and the launcher's wish to stop are not heard now)
        ld      (n_unwind),a
        xor     a
        ld      (upd_rx),a
        ld      a,(r_sink)                  ; page 10 at 0x4000 for NextZXOS
        or      a
        call    nz,page10
        ld      a,(n_conn)
        or      a
        call    nz,hang_up
        call    file_close
        ld      a,(n_code)                  ; what is whole in the window written (not if the card failed, nor
        cp      E_CARD                      ; from inside a write)
        jr      z,.done
        ld      a,(n_flushing)
        or      a
        jr      nz,.done
        ld      a,(r_sink)
        or      a
        call    nz,flush
.done:  call    file_close
        xor     a
        ld      (n_unwind),a
        ld      (n_flushing),a
        ld      a,(r_sink)
        or      a
        call    nz,mmu2_back
        ld      a,(n_code)
        ret

; ---- GET into memory

; upd_url; DE: where, BC: room. 200 and a Content-Length no more than BC: the body there. A: E_*; BC its length.
get_mem:
        ld      (n_sp),sp
        ld      (r_dst),de
        ld      (r_cap),bc
        xor     a
        ld      (r_sink),a
        ld      (n_ranged),a
        call    request
        jr      c,.none
        ld      a,(r_end)
        cp      END_CLOSED
        jr      nz,.none
        ld      a,(b_done)
        or      a
        jr      z,.none
        ld      bc,(c_len)
        xor     a
        ret
.none:  ld      a,E_NO_ANSWER
        jp      fail

; ---- GET into a file

; upd_url into upd_file, upd_size long, its hash upd_hash (spec/UPDATE-PROTOCOL.md, "The fetch"): what the file holds
; is kept and hashed again, the rest asked for with a Range, a window at a time; a 200 to a Range begins the file
; again; three answers in a row that bring nothing: E_NO_ANSWER; whole, its hash against upd_hash, and if wrong, the
; file fetched once more from its start. A: E_*; on E_OK the file is whole and right (the caller renames it).
; upd_got follows the file on the card. The window: upd_win pages (1 to 8) at upd_win_pages.
fetch:  ld      (n_sp),sp
        ld      a,NR_MMU2_REG               ; MMU2 as it is, for the end; page 10 there meanwhile
        call    nr_get
        ld      (n_mmu2),a
        ld      a,1
        ld      (r_sink),a
        call    page10
        ld      a,(upd_win)                 ; the window: its pages, and the GET's most, 8K a page less one
        or      a
        ld      a,E_NO_RAM
        jp      z,fail
        ld      a,(upd_win)
        cp      9
        ld      a,E_NO_RAM
        jp      nc,fail
        ld      a,(upd_win)
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      h,a
        ld      l,0
        dec     hl
        ld      (n_win),hl
        xor     a
        ld      (n_wrong),a
        ld      (n_flushing),a
.again: xor     a
        ld      (n_restart),a
        ld      (n_empty),a
        ld      hl,0                        ; the window empty
        ld      (c_cnt),hl
        ld      (f_cnt),hl
        ld      (h_cnt),hl
        call    file_length                 ; HAVE: the file's length, or 0
        ld      hl,upd_size                 ; longer than the file should be: begun again
        ld      de,got
        call    cmp32
        jr      nc,.fits
        call    file_delete
.fits:  call    hash_init
        call    catch_up                    ; what is there, hashed again
        call    show_got
.next:  call    have                        ; all come? (the card's, and the window's not yet written)
        ld      hl,n_have
        ld      de,upd_size
        call    cmp32
        jr      z,.whole
        ld      hl,(n_have)
        ld      (n_before),hl
        ld      hl,(n_have + 2)
        ld      (n_before + 2),hl
        call    request                     ; (the window written while it connects; carry: nothing came)
        call    have
        ld      hl,n_have                   ; did it bring anything?
        ld      de,n_before
        call    cmp32
        jr      nz,.came
        ld      hl,n_empty
        inc     (hl)
        ld      a,(hl)
        cp      TRIES
        jr      c,.next
        ld      a,E_NO_ANSWER
        jp      fail
.came:  xor     a
        ld      (n_empty),a
        jr      .next
.whole: call    flush                       ; the last window written, all of it hashed
        ld      de,DIGEST
        ld      hl,h_final
        call    hash_call
        ld      hl,DIGEST
        ld      de,upd_hash
        ld      b,32
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.wrong
        inc     hl
        inc     de
        djnz    .cmp
        call    mmu2_back
        xor     a
        ret
.wrong: call    file_delete
        ld      hl,n_wrong
        inc     (hl)
        ld      a,(hl)
        cp      2
        ld      a,E_WRONG_COPY
        jp      nc,fail
        ld      hl,n_wrongs
        inc     (hl)
        jp      .again

; n_have: the bytes of the file that have come: on the card, and whole in the window not yet written.
have:   ld      hl,got
        ld      de,n_have
        ld      bc,4
        ldir
        ld      hl,(c_cnt)
        ld      de,(f_cnt)
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      hl,n_have
        jp      add32_bc

; got: the length of upd_file on the card, 0 if it is not there.
file_length:
        ld      hl,0
        ld      (got),hl
        ld      (got + 2),hl
        call    name_in
        ld      de,STATBUF
        ld      a,'*'
        rst     $08
        db      F_STAT
        ret     c
        ld      hl,(STATBUF + 7)
        ld      (got),hl
        ld      hl,(STATBUF + 9)
        ld      (got + 2),hl
        ret

file_delete:
        call    name_in
        ld      a,'*'
        rst     $08
        db      F_UNLINK
        ld      hl,0
        ld      (got),hl
        ld      (got + 2),hl
        ld      (c_cnt),hl                  ; and nothing in the window
        ld      (f_cnt),hl
        ld      (h_cnt),hl
        jp      show_got

; upd_file open to write at got: created (or emptied) when got is 0, otherwise opened at its end.
file_open:
        ld      b,MODE_NEW
        ld      hl,got
        call    is_zero32
        jr      z,.open
        ld      b,MODE_APPEND
.open:  call    name_in
        ld      a,'*'
        rst     $08
        db      F_OPEN
        jr      c,.bad
        ld      (n_handle),a
        ld      hl,got
        call    is_zero32
        ret     z
        ld      a,(n_handle)
        ld      de,(got)
        ld      bc,(got + 2)
        ld      hl,0                        ; from the start: L, or IXL
        push    hl
        pop     ix
        rst     $08
        db      F_SEEK
        ret     nc
.bad:   ld      a,E_CARD
        jp      fail

file_close:
        ld      a,(n_handle)
        or      a
        ret     z
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (n_handle),a
        ret

; The file's name into NAMEBUF, HL and IX at it, as NextZXOS is given a name. Keeps B.
name_in:
        ld      hl,upd_file
        ld      de,NAMEBUF
.c:     ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.c
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ret

; The file's bytes from hashed to got through the hash, read into this page's buffer a piece at a time (a restart's or
; a BREAK's .PRT: the hash starts again with the fetch).
catch_up:
        ld      hl,got
        ld      de,n_left
        ld      bc,4
        ldir
        ld      hl,n_left
        ld      de,hashed
        call    sub32
        ld      hl,n_left
        call    is_zero32
        ret     z
        call    name_in
        ld      b,MODE_READ
        ld      a,'*'
        rst     $08
        db      F_OPEN
        jp      c,file_open.bad
        ld      (n_handle),a
        ld      de,(hashed)
        ld      bc,(hashed + 2)
        ld      hl,0                        ; from the start: L, or IXL
        push    hl
        pop     ix
        rst     $08
        db      F_SEEK
        jp      c,file_open.bad
.read:  ld      hl,n_left
        call    is_zero32
        jr      z,.done
        ld      bc,BUF_SIZE                 ; the buffer's size, or what is left
        ld      hl,(n_left + 2)
        ld      a,h
        or      l
        jr      nz,.full
        ld      hl,(n_left)
        or      a
        sbc     hl,bc
        jr      nc,.full
        ld      bc,(n_left)
.full:  ld      hl,BUF
        push    hl
        pop     ix
        ld      a,(n_handle)
        rst     $08
        db      F_READ
        jp      c,file_open.bad
        ld      a,b
        or      c
        jp      z,file_open.bad
        ld      (n_put),bc
        ld      hl,n_left                   ; less to read
        call    sub32_bc
        ld      de,BUF
.hash:  ld      hl,(n_put)
        ld      a,h
        or      l
        jr      z,.read
        ld      bc,HASH_MAX
        or      a
        sbc     hl,bc
        jr      nc,.part
        add     hl,bc
        ld      b,h
        ld      c,l
        ld      hl,0
.part:  ld      (n_put),hl
        push    de
        push    bc
        ld      hl,h_update
        call    hash_call
        pop     bc
        ld      hl,hashed
        call    add32_bc
        call    tick
        pop     hl
        add     hl,bc
        ex      de,hl
        jr      .hash
.done:  jp      file_close

; ---- the hash, part 3

hash_init:
        ld      hl,0
        ld      (hashed),hl
        ld      (hashed + 2),hl
        ld      hl,h_init
; HL: an entry of HASH; DE, BC as it takes them.
hash_call:
        ld      a,P_HASH
        jp      lib_call

; ---- one GET: the connection, the request, the answer as it comes, the connection closed. Carry if no connection
; was made (nothing came); otherwise r_end says how the answer ended. A failure of the answer's own (its status, its
; length or range) goes to fail.
request:
        ld      de,REQ
        ld      hl,s_get
        call    copy_text
        ld      hl,upd_url
        call    copy_text
        ld      hl,s_http_host
        call    copy_text
        ld      hl,(n_host)
        call    copy_text
        ld      hl,s_crlf
        call    copy_text
        push    de
        call    ranged
        pop     de
        ld      a,(n_ranged)
        or      a
        jr      z,.close
        ld      hl,s_range                  ; Range: bytes=HAVE-LAST
        call    copy_text
        ld      hl,n_have
        call    dec32
        ld      a,'-'
        ld      (de),a
        inc     de
        ld      hl,n_last
        call    dec32
        ld      hl,s_crlf
        call    copy_text
.close: ld      hl,s_conn_close
        call    copy_text
        xor     a                           ; (its end: uart_text sends to the 0)
        ld      (de),a
        ld      hl,-REQ
        add     hl,de
        ld      (n_reqlen),hl
        ld      hl,(n_requests)
        inc     hl
        ld      (n_requests),hl
        ld      hl,s_cipclose               ; none left open from before
        call    at_cmd
        ld      a,1
        ld      (n_conn),a
        ld      hl,s_cipstart               ; AT+CIPSTART="TCP","HOST",PORT
        call    uart_text
        ld      hl,(n_host)
        call    uart_text
        ld      hl,s_cipstart2
        call    uart_text
        ld      hl,(n_port)
        call    uart_text
        ld      hl,s_crlf
        call    uart_text
        ld      a,(r_sink)                  ; while it connects (nothing can come before the request): the last
        or      a                           ; window written
        call    nz,flush
        ld      hl,T_CONNECT_FG
        ld      a,(n_fg)
        or      a
        jr      nz,.wait
        ld      hl,T_CONNECT_BG
.wait:  ld      b,h
        ld      c,l
        ld      hl,w_connect
        call    wait_for
        cp      1
        jr      z,.send
        cp      4                           ; (ALREADY CONNECTED: as good)
        jr      nz,.none
.send:  ld      hl,s_cipsend
        call    uart_text
        ld      hl,(n_reqlen)
        ld      de,NUMBUF
        call    dec16
        ld      hl,NUMBUF
        call    uart_text
        ld      hl,s_crlf
        call    uart_text
        ld      hl,w_prompt
        ld      bc,T_PROMPT
        call    wait_for
        dec     a
        jr      nz,.none
        ld      a,1
        ld      (upd_rx),a
        ld      hl,REQ
        call    uart_text
        call    answer
        xor     a
        ld      (upd_rx),a
        call    hang_up
        or      a
        ret
.none:  call    hang_up
        scf
        ret

; n_ranged: into a file, a Range (from n_have to n_last) unless the whole file from its start fits the window; into
; memory, none.
ranged: xor     a
        ld      (n_ranged),a
        ld      a,(r_sink)
        or      a
        ret     z
        call    last
        ld      a,1
        ld      (n_ranged),a
        ld      hl,n_have
        call    is_zero32
        ret     nz
        ld      hl,n_last
        ld      de,n_left
        ld      bc,4
        ldir
        ld      hl,n_left
        ld      bc,1
        call    add32_bc                    ; LAST + 1 the size: all of it
        ld      hl,n_left
        ld      de,upd_size
        call    cmp32
        ret     nz
        xor     a
        ld      (n_ranged),a
        ret

; n_last: the last byte to ask for: the file's last, or the window's worth from n_have if that is less.
last:   ld      hl,upd_size
        ld      de,n_last
        ld      bc,4
        ldir
        ld      hl,n_last
        ld      bc,1
        call    sub32_bc
        ld      hl,n_have
        ld      de,n_left
        ld      bc,4
        ldir
        ld      hl,n_left
        ld      bc,(n_win)
        call    add32_bc
        ld      hl,n_left
        ld      bc,1
        call    sub32_bc
        ld      hl,n_left
        ld      de,n_last
        call    cmp32
        ret     nc
        ld      hl,n_left
        ld      de,n_last
        ld      bc,4
        ldir
        ret

; AT+CIPCLOSE, whatever comes meanwhile dropped.
hang_up:
        xor     a
        ld      (n_conn),a
        ld      hl,s_cipclose
; HL: an AT command and its CR LF. Sent; A: 1 OK, 2 ERROR or FAIL, 0 nothing in time.
at_cmd: call    uart_text
        ld      hl,w_ok
        ld      bc,T_AT
; HL: what to wait for, texts each ended by 0, a 0 after the last; BC: frames at most. A: which came (1 the first),
; 0 if none in time.
wait_for:
        ld      (wf_list),hl
        ld      (wf_time),bc
        ld      hl,(frames)
        ld      (wf_t0),hl
        xor     a
        ld      (tail_n),a
.poll:  call    uart_get
        jr      c,.byte
        call    tick
        ld      hl,(frames)
        ld      de,(wf_t0)
        or      a
        sbc     hl,de
        ld      de,(wf_time)
        sbc     hl,de
        jr      c,.poll
        xor     a
        ret
.byte:  call    tail_add
        cp      10                          ; (every text ends in LF, CR, '>' or 'D')
        jr      z,.check
        cp      13
        jr      z,.check
        cp      '>'
        jr      z,.check
        cp      'D'
        jr      nz,.poll
.check: ld      hl,(wf_list)
        ld      c,1
.token: ld      a,(hl)
        or      a
        jr      z,.poll
        push    hl
        push    bc
        call    tail_ends
        pop     bc
        pop     hl
        ld      a,c
        ret     z
        xor     a                           ; on to the next text
        push    bc
        ld      bc,0
        cpir
        pop     bc
        inc     c
        jr      .token

; Once a frame: BREAK in the foreground stops (E_STOPPED), as does the pad's FIRE or C pressed since the page began
; (stop_pad), and the launcher is given its turn (task_yield; carry: it
; wants the task to end, E_CANCEL). Neither while a failure is being cleaned up. Keeps BC, DE, HL.
tick:   push    hl
        push    de
        ld      hl,(frames)
        ld      de,(n_tick)
        or      a
        sbc     hl,de
        jr      nz,.frame
        ld      a,(n_yield)                 ; (after a card write, at once)
        or      a
        jr      z,.out
.frame: add     hl,de
        ld      (n_tick),hl
        xor     a
        ld      (n_yield),a
        ld      a,(n_unwind)
        or      a
        jr      nz,.out
        ld      a,(n_fg)
        or      a
        jr      z,.yield
        ld      a,$fe                       ; CAPS SHIFT and SPACE
        in      a,($fe)
        rra
        jr      c,.pad
        ld      a,$7f
        in      a,($fe)
        rra
        ld      a,E_STOPPED
        jp      nc,fail
.pad:   call    stop_pad
        ld      a,E_STOPPED
        jp      z,fail
.yield: call    task_yield
        ld      a,E_CANCEL
        jp      c,fail
.out:   pop     de
        pop     hl
        ret

; ---- the answer

; The chip's +IPD,N: pieces and the HTTP answer in them, until CLOSED, bytes lost (a piece not followed by what
; should follow it) or T_QUIET frames with nothing. r_end says which.
answer: xor     a
        ld      (r_end),a
        ld      (r_any),a
        ld      (tail_n),a
        ld      (h_state),a
        ld      (h_len),a
        ld      (p_state),a
        ld      (p_after),a
        ld      (b_known),a
        ld      (b_done),a
        ld      (c_seen),a
        ld      (c_rseen),a
        ld      hl,(frames)
        ld      (r_t0),hl
        ld      hl,T_QUIET_FG
        ld      a,(n_fg)
        or      a
        jr      nz,.q
        ld      hl,T_QUIET_BG
.q:     ld      (r_quiet),hl
        ld      a,(r_sink)                  ; the window, empty (written while the connection was made)
        or      a
        jr      z,.poll
        ld      hl,0
        ld      (w_cnt),hl
        ld      (c_cnt),hl
        ld      (h_cnt),hl
        ld      (f_cnt),hl
        call    win_w
        ld      hl,(n_win)
        ld      (r_room),hl
.poll:  ld      bc,UART_TX
        in      a,(c)
        bit     0,a
        jr      z,.idle
        and     $0c                         ; the buffer full or near: noted
        jr      nz,.flag
.go:    ld      a,(p_state)                 ; the body's bytes of a piece, into the ring: a run at a time
        cp      2
        jr      nz,.read
        ld      a,(h_state)
        cp      2
        jr      nz,.read
        ld      a,(b_done)
        or      a
        jr      nz,.read
        ld      a,(r_sink)
        or      a
        jr      z,.read
        call    run_in
        jr      .next
.read:  ld      b,high UART_RX              ; anything else a byte at a time
        in      a,(c)
        call    byte
.next:  ld      hl,r_any
        ld      (hl),h
        ld      a,(r_end)
        or      a
        jr      z,.poll
        jr      .end
.flag:  ld      hl,n_flags
        or      (hl)
        ld      (hl),a
        ld      hl,(n_near)                 ; (how often: a test build shows it)
        inc     hl
        ld      (n_near),hl
        jr      .go
.idle:  call    idle
        ld      a,(r_end)
        or      a
        jr      z,.poll
.end:   ld      a,(r_sink)                  ; page 10 at 0x4000 again
        or      a
        ret     z
        jp      page10

; The body's bytes of a piece into the window, as many as wait, no more than the piece, the body and the window's
; room hold: about 95 T-states a byte; the next page mapped at each 8K.
run_in: ld      hl,(p_left)
        ld      de,(r_room)
        call    min_hl_de
        ld      h,b
        ld      l,c
        ld      a,(b_left + 2)
        ld      e,a
        ld      a,(b_left + 3)
        or      e
        jr      nz,.most
        ld      de,(b_left)
        call    min_hl_de
        ld      h,b
        ld      l,c
.most:  ex      de,hl                       ; DE: how many at most, 1 or more
        push    de
        ld      hl,(w_ptr)
        ld      bc,UART_TX
.b:     in      a,(c)
        rra
        jr      nc,.out
        ld      b,high UART_RX
        in      a,(c)
        ld      b,high UART_TX
        ld      (hl),a
        inc     l
        jr      z,.page
.on:    dec     de
        ld      a,d
        or      e
        jr      nz,.b
.out:   ld      (w_ptr),hl
        pop     hl                          ; BC: how many came
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      hl,(w_cnt)
        add     hl,bc
        ld      (w_cnt),hl
        ld      hl,(r_room)
        or      a
        sbc     hl,bc
        ld      (r_room),hl
        ld      hl,(p_left)
        or      a
        sbc     hl,bc
        ld      (p_left),hl
        ld      hl,b_left
        call    sub32_bc
        ld      hl,b_left
        call    is_zero32
        jr      nz,.piece
        inc     a
        ld      (b_done),a
.piece: ld      hl,(p_left)
        ld      a,h
        or      l
        call    z,piece_end
        ld      hl,(r_room)
        ld      a,h
        or      l
        ret     nz
        ld      a,(b_done)                  ; (the body's end at the window's: as it should be)
        or      a
        ret     nz
        jp      win_full
.page:  inc     h
        ld      a,h
        cp      high (WIN_BASE + $2000)
        jr      nz,.on
        push    bc                          ; the next page
        ld      a,(w_page)
        inc     a
        ld      (w_page),a
        call    win_map
        pop     bc
        ld      h,high WIN_BASE
        jr      .on

; The UART empty: one thing that takes time. Once a frame: the quiet time counted, the longest gap kept, tick.
; Otherwise 64 whole bytes hashed (the card is written only after the answer).
idle:   ld      hl,(frames)
        ld      de,(n_tick)
        or      a
        sbc     hl,de
        jr      nz,.frame
        ld      a,(n_yield)
        or      a
        jr      nz,.frame
        ld      a,(r_sink)
        or      a
        ret     z
        ld      hl,(c_cnt)
        ld      de,(h_cnt)
        or      a
        sbc     hl,de
        ld      bc,HASH_MAX
        sbc     hl,bc
        jp      nc,hash_unit
        ret
.frame: ld      hl,r_any                    ; anything since the last frame: the quiet time begins again
        ld      a,(hl)
        ld      (hl),0
        ld      hl,(frames)
        or      a
        jr      z,.quiet
        ld      (r_t0),hl
        jp      tick
.quiet: ld      de,(r_t0)
        or      a
        sbc     hl,de
        ld      de,(n_gap)                  ; the longest yet
        ex      de,hl
        or      a
        sbc     hl,de
        jr      nc,.long
        ld      (n_gap),de
.long:  ex      de,hl
        ld      de,(r_quiet)
        or      a
        sbc     hl,de
        jp      c,tick
        call    drop                        ; quiet: what is not whole is not taken
        ld      a,END_QUIET
        ld      (r_end),a
        ld      hl,n_quiets
        inc     (hl)
        ret

; A: a byte of what the chip sends.
byte:   ld      c,a
        ld      a,(p_state)
        cp      2
        jp      z,.data
        or      a
        jp      nz,.len
        ld      a,(p_after)                 ; between pieces
        or      a
        jr      nz,.after
        ld      a,c                         ; before the first: the tail matched
        call    tail_add
        ld      hl,s_ipd
        call    tail_ends
        jp      z,.ipd
        ld      hl,s_closed
        call    tail_ends
        ret     nz
.closed:
        ld      a,END_CLOSED
        ld      (r_end),a
        ret
.after: ld      a,(p_tok)                   ; after a piece: CR LF +IPD, or CLOSED (CR LF before it or not)
        ld      e,a
        ld      d,0
        cp      10                          ; (kept, for a test build to show)
        jr      nc,.kept
        ld      hl,n_tail
        add     hl,de
        ld      (hl),c
        ld      a,e
.kept:
        inc     a
        ld      (p_tok),a
        ld      hl,p_live
        ld      b,(hl)
        push    hl
        ld      hl,t_ipd
        call    .cand
        rrc     b
        ld      hl,t_closed
        call    .cand
        rrc     b
        ld      hl,t_crclosed
        call    .cand
        rrc     b
        rrc     b
        rrc     b
        rrc     b
        rrc     b
        rrc     b
        pop     hl
        ld      (hl),b
        ld      a,b
        or      a
        jp      z,lost                      ; none: bytes were lost in the piece
        ld      a,(p_tok)
        bit     0,b
        jr      z,.c1
        cp      7
        jr      nz,.c1
        call    confirm
        jr      .ipd
.c1:    bit     1,b
        jr      z,.c2
        cp      8
        jr      nz,.c2
        call    confirm
        jr      .closed
.c2:    bit     2,b
        ret     z
        cp      10
        ret     nz
        call    confirm
        jr      .closed
.cand:  bit     0,b                         ; HL a text, E the place: bit 0 of B cleared if C is not its byte
        ret     z
        add     hl,de
        ld      a,(hl)
        cp      c
        ret     z
        res     0,b
        ret
.ipd:   ld      a,1                         ; its length, to ':'
        ld      (p_state),a
        xor     a
        ld      (p_digits),a
        ld      hl,0
        ld      (p_left),hl
        ret
.len:   ld      a,c
        cp      ':'
        jr      z,.colon
        sub     '0'
        cp      10
        jp      nc,lost
        ld      hl,p_digits
        inc     (hl)
        ld      b,a
        ld      a,(hl)
        cp      6
        jp      nc,lost
        ld      hl,(p_left)                 ; x 10, + the digit
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,de
        add     hl,hl
        ld      e,b
        ld      d,0
        add     hl,de
        ld      (p_left),hl
        ret
.colon: ld      hl,(p_left)
        ld      (p_size),hl
        ld      a,h
        or      l
        jp      z,lost
        ld      a,2
        ld      (p_state),a
        ret
.data:  ld      a,(h_state)                 ; a byte of a piece: the head's, or the body's
        cp      2
        jr      z,.body
        call    head_byte
        jr      .count
.body:  ld      a,(b_done)                  ; (the ring's: run_in)
        or      a
        jr      nz,.count
.mem:   ld      hl,(r_room)                 ; into the caller's memory
        ld      a,h
        or      l
        ld      a,E_LONG
        jp      z,fail
        dec     hl
        ld      (r_room),hl
        ld      hl,(r_dst)
        ld      (hl),c
        inc     hl
        ld      (r_dst),hl
.left:  ld      hl,(b_left)                 ; one less of the body to come
        ld      a,h
        or      l
        jr      nz,.lo
        ld      de,(b_left + 2)
        dec     de
        ld      (b_left + 2),de
.lo:    dec     hl
        ld      (b_left),hl
        ld      a,h
        or      l
        jr      nz,.count
        ld      hl,(b_left + 2)
        ld      a,h
        or      l
        jr      nz,.count
        inc     a
        ld      (b_done),a
.count: ld      hl,(p_left)                 ; one less of the piece
        dec     hl
        ld      (p_left),hl
        ld      a,h
        or      l
        ret     nz
; A piece's end: what follows it must be in place.
piece_end:
        xor     a
        ld      (p_state),a
        ld      (p_tok),a
        ld      hl,n_tail
        ld      b,10
.clear: ld      (hl),a
        inc     hl
        djnz    .clear
        inc     a
        ld      (p_after),a
        ld      a,7
        ld      (p_live),a
        ret

; The piece just ended was followed as it should be: it is whole.
confirm:
        ld      de,n_first
        call    keep_tail
        xor     a
        ld      (p_after),a
        ld      hl,(n_pieces)
        inc     hl
        ld      (n_pieces),hl
        ld      hl,(p_size)                 ; the largest and the smallest
        ld      de,(n_pmax)
        or      a
        sbc     hl,de
        jr      c,.small
        add     hl,de
        ld      (n_pmax),hl
.small: ld      hl,(p_size)
        ld      de,(n_pmin)
        or      a
        sbc     hl,de
        jr      nc,.ring
        add     hl,de
        ld      (n_pmin),hl
.ring:  ld      a,(r_sink)
        or      a
        ret     z
        ld      hl,(w_cnt)
        ld      (c_cnt),hl
        ret

; Bytes were lost: the piece under way is dropped from the ring, the answer ends.
lost:   ld      hl,n_lost
        inc     (hl)
        ld      de,n_lostseen
        call    keep_tail
        ld      de,n_first
        call    keep_tail
        ld      a,END_LOST
        ld      (r_end),a
; What came since the last whole piece, dropped from the window.
drop:   xor     a
        ld      (p_after),a
        ld      a,(r_sink)
        or      a
        ret     z
        ld      hl,(c_cnt)
        ld      (w_cnt),hl
        ex      de,hl
        ld      hl,(n_win)
        or      a
        sbc     hl,de
        ld      (r_room),hl
        jp      win_w

; DE: 11 bytes, the first a flag. If it is 0, the bytes that followed the last piece kept there, and the flag set.
keep_tail:
        ld      a,(de)
        or      a
        ret     nz
        inc     a
        ld      (de),a
        inc     de
        ld      hl,n_tail
        ld      bc,10
        ldir
        ret

; The window is full: the answer is longer than was asked (a 200 to a Range, of a file larger than the window):
; ended here, what is not whole dropped.
win_full:
        ld      hl,n_full
        inc     (hl)
        call    drop
        ld      a,END_FULL
        ld      (r_end),a
        ret

; A: a page of the window (0 to upd_win - 1): mapped at 0x4000 (through the launcher's map2, which keeps its note
; of what is there: lib_call and task_yield put that back). Keeps HL, DE.
win_map:
        push    hl
        push    de
        ld      e,a
        ld      d,0
        ld      hl,upd_win_pages
        add     hl,de
        ld      a,(hl)
        call    map2
        pop     de
        pop     hl
        ret

; The page of w_cnt mapped, w_page and w_ptr at it.
win_w:  ld      hl,(w_cnt)
; HL: a place in the window. Its page mapped (w_page); HL its address.
win_at: ld      a,h
        rlca
        rlca
        rlca
        and     7
        ld      (w_page),a
        call    win_map
        ld      a,h
        and     $1f
        or      high WIN_BASE
        ld      h,a
        ld      (w_ptr),hl
        ret

; Up to 64 whole bytes hashed: copied from the window (to its page's end at most) into this page, as HASH runs at
; 0x4000 itself; the page of w_cnt mapped again after.
hash_unit:
        ld      hl,(c_cnt)
        ld      de,(h_cnt)
        or      a
        sbc     hl,de
        ld      de,HASH_MAX
        call    min_hl_de
        ld      hl,(h_cnt)                  ; no further than the page's end
        ld      a,h
        and     $1f
        ld      h,a
        ex      de,hl
        ld      hl,$2000
        or      a
        sbc     hl,de
        ld      d,b
        ld      e,c
        call    min_hl_de
        ld      a,b
        or      c
        ret     z
        push    bc
        ld      hl,(w_ptr)                  ; (w_ptr and w_page kept for after)
        push    hl
        ld      a,(w_page)
        push    af
        ld      hl,(h_cnt)
        call    win_at
        ld      de,HBUF64
        pop     af
        pop     hl
        pop     bc
        push    bc
        push    hl
        push    af
        ld      hl,(w_ptr)
        ldir
        pop     af
        ld      (w_page),a
        call    win_map
        pop     hl
        ld      (w_ptr),hl
        pop     bc
        push    bc
        ld      de,HBUF64
        ld      hl,h_update
        call    hash_call
        pop     bc
        ld      hl,(h_cnt)
        add     hl,bc
        ld      (h_cnt),hl
        ld      hl,hashed
        jp      add32_bc

; The window's whole bytes not yet written: hashed (not while a failure is cleaned up: the next fetch hashes the file
; again), then written to the file at its end, 3K at a time through this page's buffer, page 10 at 0x4000 for each
; F_WRITE, and the file closed. got and upd_got after each write.
flush:  ld      a,1
        ld      (n_flushing),a
        ld      a,(n_unwind)
        or      a
        jr      nz,.write
.hash:  ld      hl,(c_cnt)
        ld      de,(h_cnt)
        or      a
        sbc     hl,de
        jr      z,.write
        call    hash_unit
        call    tick
        jr      .hash
.write: ld      hl,(c_cnt)
        ld      de,(f_cnt)
        or      a
        sbc     hl,de
        jp      z,.done
        ld      a,(n_handle)
        or      a
        call    z,file_open
        ld      hl,(c_cnt)                  ; this time: what is left, 3K at most, to the page's end at most
        ld      de,(f_cnt)
        or      a
        sbc     hl,de
        ld      de,BUF_SIZE
        call    min_hl_de
        ld      hl,(f_cnt)
        ld      a,h
        and     $1f
        ld      h,a
        ex      de,hl
        ld      hl,$2000
        or      a
        sbc     hl,de
        ld      d,b
        ld      e,c
        call    min_hl_de
        push    bc
        ld      hl,(f_cnt)                  ; copied into this page
        call    win_at
        ld      de,BUF
        pop     bc
        push    bc
        ldir
        call    page10
        call    line_now
        ld      (n_l0),hl
        ld      hl,(frames)
        ld      (n_f0),hl
        pop     bc
        push    bc
        ld      hl,BUF
        push    hl
        pop     ix
        ld      a,(n_handle)
        rst     $08
        db      F_WRITE
        pop     de
        jr      c,.bad
        ld      a,b                         ; all of it, or the card is full
        cp      d
        jr      nz,.bad
        ld      a,c
        cp      e
        jr      nz,.bad
        push    de
        call    since                       ; how long it took: the longest kept, in lines
        ld      de,(n_wmax)
        or      a
        sbc     hl,de
        jr      c,.time
        add     hl,de
        ld      (n_wmax),hl
.time:  ld      hl,(n_writes)
        inc     hl
        ld      (n_writes),hl
        pop     bc
        ld      hl,(f_cnt)
        add     hl,bc
        ld      (f_cnt),hl
        ld      hl,got
        call    add32_bc
        call    show_got
        call    tick
        jp      .write
.done:  call    page10
        call    file_close                  ; the file's length made lasting
        xor     a
        ld      (n_flushing),a
        ret
.bad:   ld      a,E_CARD
        jp      fail

; Page 10 at 0x4000 (for NextZXOS, and between answers); mmu2_back: the page net_fetch found there.
page10: ld      a,BASIC_MMU2
        jp      map2
mmu2_back:
        ld      a,(n_mmu2)
        jp      map2
; A = NextREG A.
nr_get: push    bc
        ld      bc,$243b
        out     (c),a
        inc     b
        in      a,(c)
        pop     bc
        ret

; HL - DE (32-bit, in memory) into HL's.
sub32:  ld      b,4
        or      a
.b:     ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .b
        ret

; HL, DE: BC the smaller.
min_hl_de:
        or      a
        sbc     hl,de
        add     hl,de
        jr      c,.hl
        ex      de,hl
.hl:    ld      b,h
        ld      c,l
        ret

; HL: the raster line now (NextREG $1E, $1F), counted from n_lint, the line where the frame interrupt comes.
line_now:
        call    .raw
        ld      de,(n_lint)
        or      a
        sbc     hl,de
        ret     nc
        ld      de,(n_lpf)
        add     hl,de
        ret
.raw:   ld      bc,$243b
        ld      a,$1e
        out     (c),a
        inc     b
        in      a,(c)
        and     1
        ld      h,a
        dec     b
        ld      a,$1f
        out     (c),a
        inc     b
        in      l,(c)
        ret

; HL: lines since n_l0 and n_f0 (frames), exact when n_lint and n_lpf are the video timing's (a test build measures
; them; otherwise to a frame or so).
since:  call    line_now
        ld      de,(n_l0)
        or      a
        sbc     hl,de                       ; the lines' difference, signed
        push    hl
        ld      hl,(frames)
        ld      de,(n_f0)
        or      a
        sbc     hl,de
        ld      a,h
        or      a
        jr      nz,.long
        or      l
        pop     hl
        jr      nz,.frames
        bit     7,h                         ; within a frame: round the line count
        ret     z
        ld      de,(n_lpf)
        add     hl,de
        ret
.frames:
        ld      b,a
        ex      de,hl
        ld      hl,0
.f:     push    de
        ld      de,(n_lpf)
        add     hl,de
        pop     de
        djnz    .f
        add     hl,de
        bit     7,h
        ret     z
.zero:  ld      hl,0
        ret
.long:  pop     hl
        ld      hl,$ffff
        ret

show_got:
        ld      hl,(got)
        ld      (upd_got),hl
        ld      hl,(got + 2)
        ld      (upd_got + 2),hl
        ret

; ---- the HTTP head

; C: a byte of the head: its lines, each ended by LF; checked at the empty line.
head_byte:
        ld      a,c
        cp      10
        jr      z,.line
        cp      13
        ret     z
        ld      a,(h_len)
        cp      HTTP_LINE
        ret     nc
        ld      e,a
        inc     a
        ld      (h_len),a
        ld      d,0
        ld      hl,HBUF
        add     hl,de
        ld      (hl),c
        ret
.line:  ld      a,(h_len)
        ld      e,a
        ld      d,0
        ld      hl,HBUF
        add     hl,de
        ld      (hl),0
        xor     a
        ld      (h_len),a
        ld      a,(h_state)
        or      a
        jr      nz,.header
        inc     a                           ; the status line: HTTP/1.x, then three digits
        ld      (h_state),a
        ld      hl,HBUF
        ld      de,s_http
        ld      b,7
.h:     ld      a,(de)
        cp      (hl)
        jp      nz,lost
        inc     hl
        inc     de
        djnz    .h
        inc     hl                          ; past its digit and the space
        inc     hl
        ld      de,0
        ld      b,3
.s:     ld      a,(hl)
        sub     '0'
        cp      10
        jp      nc,lost
        push    hl
        ld      h,d                         ; x 10, + the digit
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
        inc     hl
        djnz    .s
        ld      (upd_status),de
        ret
.header:
        ld      a,(HBUF)                    ; the empty line: the body next
        or      a
        jp      z,head_end
        ld      hl,HBUF
        ld      de,s_length
        call    header_is
        jr      z,.length
        ld      hl,HBUF
        ld      de,s_crange
        call    header_is
        jr      z,.range
        ld      hl,HBUF
        ld      de,s_chunked
        call    header_is
        ret     nz
        ld      a,E_PIECES
        jp      fail
.length:
        ld      de,c_len
        call    number
        ld      a,1
        ld      (c_seen),a
        ret
.range: call    spaces                      ; bytes FIRST-LAST/TOTAL
        ld      de,s_bytes
.b:     ld      a,(de)
        or      a
        jr      z,.first
        cp      (hl)
        jr      nz,.bad
        inc     hl
        inc     de
        jr      .b
.first: ld      de,c_first
        call    number
        ld      a,(hl)
        cp      '-'
        jr      nz,.bad
        inc     hl
        ld      de,c_last
        call    number
        ld      a,(hl)
        cp      '/'
        jr      nz,.bad
        inc     hl
        ld      de,c_total
        call    number
        ld      a,1
        ld      (c_rseen),a
        ret
.bad:   ld      a,E_RANGE
        jp      fail

; The head all in: its status, length and range checked against what was asked; the body's length known.
head_end:
        ld      a,2
        ld      (h_state),a
        ld      hl,(upd_status)
        ld      de,200
        or      a
        sbc     hl,de
        jr      z,.s200
        ld      de,6
        sbc     hl,de
        jr      z,.s206
.status:
        ld      a,E_STATUS
        jp      fail
.s200:  ld      a,(c_seen)
        or      a
        jp      z,.nolen
        ld      a,(r_sink)
        or      a
        jr      nz,.whole
        ld      hl,(r_cap)                  ; into memory: no longer than the room
        ld      (r_room),hl
        ld      hl,c_len + 2
        call    is_zero16
        jr      nz,.long
        ld      hl,(r_cap)
        ld      de,(c_len)
        or      a
        sbc     hl,de
        jp      nc,.body
.long:  ld      a,E_LONG
        jp      fail
.whole: ld      hl,c_len                    ; the whole file: its length the list's
        ld      de,upd_size
        call    cmp32
        jp      nz,.copy
        ld      a,(n_ranged)                ; to a Range: the file begun again, once
        or      a
        jp      z,.body
        ld      a,(n_restart)
        or      a
        jp      nz,.range
        inc     a
        ld      (n_restart),a
        call    page10                      ; (page 10 for NextZXOS, the window's first page after)
        call    file_close
        call    file_delete
        call    hash_init
        ld      hl,0
        ld      (w_cnt),hl
        call    win_w
        jr      .body
.s206:  ld      a,(r_sink)                  ; (into memory: only 200)
        or      a
        jr      z,.status
        ld      a,(n_ranged)
        or      a
        jr      z,.range
        ld      a,(c_seen)
        or      a
        jr      z,.nolen
        ld      a,(c_rseen)
        or      a
        jr      z,.range
        ld      hl,c_total                  ; TOTAL the list's size,
        ld      de,upd_size
        call    cmp32
        jr      nz,.copy
        ld      hl,c_first                  ; FIRST what has come,
        ld      de,n_have
        call    cmp32
        jr      nz,.range
        ld      hl,c_last                   ; LAST the size less one,
        ld      de,n_last
        call    cmp32
        jr      nz,.range
        ld      hl,c_len                    ; and the length LAST + 1 - FIRST: got + length = LAST + 1
        ld      de,n_left
        ld      bc,4
        ldir
        ld      hl,n_left
        ld      de,n_have
        call    add32
        ld      hl,n_left
        ld      bc,1
        call    sub32_bc
        ld      hl,n_left
        ld      de,n_last
        call    cmp32
        jr      nz,.range
.body:  ld      hl,(c_len)                  ; the body's length
        ld      (b_left),hl
        ld      hl,(c_len + 2)
        ld      (b_left + 2),hl
        ld      a,1
        ld      (b_known),a
        ld      hl,c_len
        call    is_zero32
        ret     nz
        ld      (b_done),a
        ret
.nolen: ld      a,E_NO_LENGTH
        jp      fail
.range: ld      a,E_RANGE
        jp      fail
.copy:  ld      a,E_WRONG_COPY
        jp      fail

; HL: a header line; DE: a name and its ':', in lower case. Z if the line is that header, HL after its ':'.
header_is:
.c:     ld      a,(de)
        or      a
        ret     z
        ld      a,(hl)
        cp      'A'
        jr      c,.low
        cp      'Z' + 1
        jr      nc,.low
        or      $20
.low:   ex      de,hl
        cp      (hl)
        ex      de,hl
        ret     nz
        inc     hl
        inc     de
        jr      .c

spaces: ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        jr      spaces

; HL: text, spaces first; DE: 4 bytes. The decimal number there into them (at most 10 digits); HL past it. Not a
; number: lost (the head is not as it should be).
number: call    spaces
        push    de
        pop     ix
        xor     a
        ld      (ix + 0),a
        ld      (ix + 1),a
        ld      (ix + 2),a
        ld      (ix + 3),a
        ld      a,(hl)
        sub     '0'
        cp      10
        jp      nc,lost
        ld      b,0
.d:     ld      a,(hl)
        sub     '0'
        cp      10
        ret     nc
        inc     b
        bit     4,b                         ; (16 digits: too many)
        jp      nz,lost
        inc     hl
        push    hl
        push    bc
        ld      e,(ix + 0)                  ; x 10 + the digit
        ld      d,(ix + 1)
        ld      l,(ix + 2)
        ld      h,(ix + 3)
        call    times10
        ld      (ix + 0),e
        ld      (ix + 1),d
        ld      (ix + 2),l
        ld      (ix + 3),h
        pop     bc
        pop     hl
        jr      .d

; HLDE x 10 + A.
times10:
        sla     e                           ; x 2
        rl      d
        adc     hl,hl
        push    hl
        push    de
        sla     e                           ; x 8
        rl      d
        adc     hl,hl
        sla     e
        rl      d
        adc     hl,hl
        ex      de,hl                       ; DE high, HL low: + x 2
        pop     bc
        add     hl,bc
        ex      de,hl
        pop     bc
        adc     hl,bc
        ld      c,a
        ld      b,0
        ex      de,hl
        add     hl,bc                       ; + the digit
        ex      de,hl
        ret     nc
        inc     hl
        ret

; ---- 32-bit numbers, little-endian in memory

; HL, DE: two. Z if the same; carry if HL's is the smaller.
cmp32:  push    hl
        push    de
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
        pop     de
        pop     hl
        ret
.diff:  pop     de
        pop     hl
        ccf                                 ; (DE's byte below HL's: no carry)
        ret     nz
        ret

; HL: one, BC: a count. BC added to it.
add32_bc:
        ld      a,(hl)
        add     a,c
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        adc     a,b
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        adc     a,0
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        adc     a,0
        ld      (hl),a
        ret

; HL: one, DE: another. DE's added to HL's.
add32:  ld      b,4
        or      a
.a:     ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .a
        ret

; HL: one, BC: a count. BC taken from it.
sub32_bc:
        ld      a,(hl)
        sub     c
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,b
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,0
        ld      (hl),a
        inc     hl
        ld      a,(hl)
        sbc     a,0
        ld      (hl),a
        ret

is_zero32:
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        ret
is_zero16:
        ld      a,(hl)
        inc     hl
        or      (hl)
        ret

; HL: a 32-bit number; DE: where its decimal digits go (no 0 after). DE past them.
dec32:  push    de
        ld      de,N32
        ld      bc,4
        ldir
        pop     de
        ld      b,0                         ; digits made, most significant last, on the stack
.div:   push    de
        ld      hl,N32 + 3                  ; N32 / 10, the remainder in A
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
        ld      hl,N32
        call    is_zero32
        jr      nz,.div
.put:   pop     af
        ld      (de),a
        inc     de
        djnz    .put
        ret

; HL: a 16-bit number; DE: where its digits and a 0 go.
dec16:  ld      (N32),hl
        ld      hl,0
        ld      (N32 + 2),hl
        ld      hl,N32
        call    dec32
        xor     a
        ld      (de),a
        ret

; HL: a text to its 0; DE: where it goes (no 0 after). DE past it.
copy_text:
        ld      a,(hl)
        or      a
        ret     z
        ld      (de),a
        inc     hl
        inc     de
        jr      copy_text

; ---- the UART and the Wi-Fi chip

; The ESP's UART at 115200 for this video timing (NextREG $11), as NXCNET sets it; what it holds read and dropped.
uart_init:
        ld      bc,$243b
        ld      a,$11
        out     (c),a
        inc     b
        in      a,(c)
        and     7
        add     a,a
        ld      e,a
        ld      d,0
        ld      hl,prescalers
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      bc,UART_CTL                 ; the ESP's, its prescaler's top bits 0
        ld      a,$10
        out     (c),a
        ld      b,high UART_RX
        ld      a,e
        and     $7f
        out     (c),a
        ld      a,e                         ; bits 13 to 7
        rla
        ld      a,d
        rla
        or      $80
        out     (c),a
uart_drain:
        call    uart_get
        jr      c,uart_drain
        ret
prescalers:     dw      243, 248, 256, 260, 269, 278, 286, 234

; Carry and A a byte, if one waits.
uart_get:
        ld      bc,UART_TX
        in      a,(c)
        rra
        ret     nc
        ld      b,high UART_RX
        in      a,(c)
        scf
        ret

; HL: a text to the ESP, to its 0.
uart_text:
        ld      a,(hl)
        or      a
        ret     z
        ld      bc,UART_TX
.wait:  in      a,(c)
        and     2
        jr      nz,.wait
        ld      a,(hl)
        out     (c),a
        inc     hl
        jr      uart_text

; AT: carry unless OK. Its echo, if it comes, noted.
hello:  call    uart_drain
        ld      hl,s_at
        call    uart_text
        ld      hl,w_at
        ld      bc,T_AT
        call    wait_for
        cp      1
        jr      nz,.ok
        ld      a,1                         ; its echo: on
        ld      (n_echo),a
        ld      hl,w_ok
        ld      bc,T_AT
        call    wait_for
        cp      1
        jr      .said
.ok:    cp      2
.said:  scf
        ret     nz
        or      a
        ret

; A to the last 16 bytes received.
tail_add:
        push    af
        ld      a,(tail_n)
        cp      16
        jr      c,.room
        ld      hl,TAIL + 1
        ld      de,TAIL
        ld      bc,15
        ldir
        ld      a,15
.room:  ld      e,a
        inc     a
        ld      (tail_n),a
        ld      d,0
        ld      hl,TAIL
        add     hl,de
        pop     af
        ld      (hl),a
        ret

; HL: a text. Z if the bytes received end with it.
tail_ends:
        push    hl
        ld      bc,0
.len:   ld      a,(hl)
        or      a
        jr      z,.n
        inc     hl
        inc     c
        jr      .len
.n:     pop     hl
        ld      a,(tail_n)
        cp      c
        jr      c,.no
        sub     c
        ld      e,a
        ld      d,0
        push    hl
        ld      hl,TAIL
        add     hl,de
        pop     de
        ld      b,c
.c:     ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .c
        ret
.no:    or      1
        ret

; ---- texts

s_host:         db      "updates.fogjaw.com", 0
s_port:         db      "80", 0
s_get:          db      "GET ", 0
s_http_host:    db      " HTTP/1.1", 13, 10, "Host: ", 0
s_range:        db      "Range: bytes=", 0
s_conn_close:   db      "Connection: close", 13, 10, 13, 10, 0
s_http:         db      "HTTP/1."
s_length:       db      "content-length:", 0
s_crange:       db      "content-range:", 0
s_chunked:      db      "transfer-encoding:", 0
s_bytes:        db      "bytes ", 0
s_at:           db      "AT", 13, 10, 0
s_ate0:         db      "ATE0", 13, 10, 0
s_ate1:         db      "ATE1", 13, 10, 0
s_cipmux:       db      "AT+CIPMUX=0", 13, 10, 0
s_cipstart:     db      "AT+CIPSTART=", 34, "TCP", 34, ",", 34, 0
s_cipstart2:    db      34, ",", 0
s_cipsend:      db      "AT+CIPSEND=", 0
s_cipclose:     db      "AT+CIPCLOSE"
s_crlf:         db      13, 10, 0
s_ipd:          db      "+IPD,", 0
s_closed:       db      "CLOSED", 13, 10, 0
t_ipd:          db      13, 10, "+IPD,"     ; what may follow a piece
t_closed:       db      "CLOSED", 13, 10
t_crclosed:     db      13, 10, "CLOSED", 13, 10
w_at:           db      "AT", 13, 0, "OK", 13, 10, 0, "ERROR", 13, 10, 0, 0
w_ok:           db      "OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, 0
w_connect:      db      "OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, "ALREADY CONNECTED", 0, 0
w_prompt:       db      ">", 0, "ERROR", 13, 10, 0, 0

; ---- variables, in this page (they last from net_open to net_close)

n_host:         dw      s_host              ; the site, and its port (a test build may point them elsewhere)
n_port:         dw      s_port
n_sp:           dw      0
n_fg:           db      0
n_up:           db      0
n_echo:         db      0
n_unwind:       db      0
n_conn:         db      0
n_handle:       db      0
n_code:         db      0
n_tick:         dw      0
n_yield:        db      0
n_ranged:       db      0
n_restart:      db      0
n_empty:        db      0
n_wrong:        db      0
n_reqlen:       dw      0
n_before:       ds      4
n_last:         ds      4
n_left:         ds      4
n_put:          dw      0
n_l0:           dw      0
n_mmu2:         db      0                   ; MMU2 at net_fetch's entry
n_win:          dw      0                   ; a GET's most: the window, 8K a page, less one
n_flushing:     db      0
n_have:         ds      4                   ; the file's bytes come: on the card, and whole in the window
hashed:         ds      4                   ; the file's bytes through the hash
n_lint:         dw      0                   ; the line where the frame interrupt comes,
n_lpf:          dw      LPF_50              ; and the lines in a frame
n_f0:           dw      0
got:            ds      4                   ; the file's bytes on the card
; what the fetches saw, for a test build to show (never cleared here)
n_requests:     dw      0
n_pieces:       dw      0
n_pmax:         dw      0
n_pmin:         dw      $ffff
n_lost:         db      0
n_quiets:       db      0
n_full:         db      0                   ; answers ended as the hash was behind
n_wrongs:       db      0
n_flags:        db      0                   ; the UART's bits 2 and 3 (full, near full), as seen
n_gap:          dw      0                   ; frames: the longest with nothing in an answer
n_wmax:         dw      0                   ; lines: the longest card write
n_writes:       dw      0
n_smax:         dw      0                   ; lines: the longest F_SYNC
n_near:         dw      0                   ; reads of the UART's status with bit 2 or 3 (full, three quarters)
n_tail:         ds      10                  ; the bytes that followed the last piece's end,
n_first:        ds      11                  ; the first piece's (a flag, then the bytes),
n_lostseen:     ds      11                  ; and those of the first piece taken as lost
; the answer
r_sink:         db      0                   ; 0 the caller's memory, 1 the ring and the file
r_end:          db      0
r_any:          db      0
r_t0:           dw      0
r_quiet:        dw      0
r_dst:          dw      0
r_cap:          dw      0
r_room:         dw      0
p_state:        db      0                   ; 0 between pieces, 1 a piece's length, 2 its bytes
p_after:        db      0                   ; a piece has ended: what follows it not yet seen
p_tok:          db      0
p_live:         db      0
p_digits:       db      0
p_left:         dw      0
p_size:         dw      0
h_state:        db      0                   ; 0 the status line, 1 the headers, 2 the body
h_len:          db      0
b_known:        db      0
b_done:         db      0
b_left:         ds      4
c_seen:         db      0
c_rseen:        db      0
c_len:          ds      4
c_first:        ds      4
c_last:         ds      4
c_total:        ds      4
w_page:         db      0                   ; the window: the page mapped for the next byte,
w_ptr:          dw      0                   ; where it goes,
w_cnt:          dw      0
c_cnt:          dw      0
h_cnt:          dw      0
f_cnt:          dw      0
wf_list:        dw      0
wf_time:        dw      0
wf_t0:          dw      0
tail_n:         db      0
TAIL:           ds      16
N32:            ds      4
NUMBUF:         ds      8
STATBUF:        ds      11
DIGEST:         ds      32
HBUF64:         ds      HASH_MAX            ; 64 bytes of the window, for HASH
HBUF:           ds      HTTP_LINE + 1
REQ:            ds      48 + 40 + 40 + 40
net_end:

BUF             equ     (net_end + 255) & $ff00      ; the card's reads and writes go through this
BUF_SIZE        equ     $7f00 - BUF
        ASSERT  BUF_SIZE >= 2048, "the network part's buffer is too small"

        ENDMODULE

        ds      NET_TAG_AT - $, 0
        db      "NXN2"
