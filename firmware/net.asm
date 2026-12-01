; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 2 of nxc.asm: `.nxc check`, the network part. 8K, read by the launcher into a page of its own and run at
; 0x6000, where it stays mapped while it works (it calls only launcher routines that leave 0x6000 alone: lines_of,
; open_read, close_at). Read-only: it writes no file. tools/nxc_check.py holds the same rules.
;
; 1. c:/nxc/INSTALLED.TXT, the card's record, into a table at the end of this page: each file's path, in lower case,
;    as a 32-bit hash (h x 33 + each byte, from 5381), its CRC-32 and its size.
; 2. The Wi-Fi chip (the ESP, AT firmware) over the Next's UART at 115200, as the owner's NXCNET does it (the
;    prescaler from the video timing): AT, its echo off for the while, AT+CIPMUX=0.
; 3. GET http://updates.fogjaw.com/nxc/latest: AT+CIPSTART, AT+CIPSEND, the request with Host and Connection: close,
;    then +IPD,N: pieces until the body's Content-Length is in, or CLOSED; AT+CIPCLOSE after. The status must be 200,
;    and the body three lines: DATE-SHORT, N files, N bytes.
; 4. Its id the record's: up to date. Otherwise GET /nxc/DATE-SHORT/RELEASE.TXT, read as it comes, each line counted
;    against the table: new, updated (CRC or size), and at the end removed, the table's lines no line matched.
; BREAK stops it at any wait. The result goes to bank 2 (chk_*), for the launcher to show.

NET_TAG_AT      equ $7ffc
UART_RX         equ $143b                   ; read: a byte; write: the prescaler
UART_TX         equ $133b                   ; write: a byte; read: bit 0 a byte waits, bit 1 sending is full
UART_CTL        equ $153b
ENTRY_SIZE      equ 8                       ; the path's hash; the file's CRC with its size folded in (XOR)
ENTRIES_MAX     equ 656                     ; (a multiple of 8: the most the part has room for)
T_AT            equ 100                     ; frames to wait: for an AT command,
T_CONNECT       equ 1000                    ; a connection,
T_PROMPT        equ 250                     ; CIPSEND's >,
T_QUIET         equ 500                     ; and between pieces of an answer
HTTP_LINE       equ 120                     ; of a status or header line, kept

C_UP_TO_DATE    equ 0                       ; chk_result
C_UPDATE        equ 1
C_NO_RECORD     equ 2
C_RECORD_LONG   equ 3
C_NOT_RECORD    equ 4
C_NO_CHIP       equ 5
C_NO_CONNECT    equ 6
C_NO_ANSWER     equ 7
C_STATUS        equ 8                       ; with chk_status
C_NOT_RELEASE   equ 9
C_NOT_LIST      equ 10
C_STOPPED       equ 11
C_PIECES        equ 12
C_CUT           equ 13                      ; this part not as it should be (the launcher's)

net_entry:
        jp      net_check

; The check. On return chk_result says how it went.
net_check:
        ld      (net_sp),sp
        xor     a                           ; (this part is read once: each check starts afresh)
        ld      (chk_result),a
        ld      (no_break),a
        ld      (got_lines),a
        ld      (list_ok),a
        ld      (chk_id),a
        ld      (chk_rec),a
        ld      (echo_was),a
        ld      hl,0
        ld      (chk_new),hl
        ld      (chk_upd),hl
        ld      (chk_rem),hl
        call    read_record
        call    uart_init
        call    esp_hello
        ld      hl,s_latest                 ; nxc/latest
        ld      de,latest_line
        call    http_get
        ld      a,(got_lines)
        cp      3
        ld      a,C_NOT_RELEASE
        jp      nz,net_fail
        ld      hl,chk_id                   ; the card's release?
        ld      de,chk_rec
        ld      b,18
.same:  ld      a,(de)
        cp      (hl)
        jr      nz,.list
        inc     hl
        inc     de
        djnz    .same
        ld      a,C_UP_TO_DATE
        jr      net_done
.list:  ld      de,PATHBUF                  ; /nxc/DATE-SHORT/RELEASE.TXT
        ld      hl,s_nxc_path
        call    copy_text
        ld      hl,chk_id
        call    copy_text
        ld      hl,PATHBUF + 5 + 10
        ld      (hl),'-'
        ld      hl,s_release_txt
        call    copy_text
        xor     a
        ld      (list_ok),a
        ld      hl,PATHBUF
        ld      de,release_line
        call    http_get
        ld      a,(list_ok)
        cp      1
        ld      a,C_NOT_LIST
        jp      nz,net_fail
        call    count_removed
        ld      a,C_UPDATE
net_done:
        ld      (chk_result),a
        jp      esp_bye

; A: what went wrong. Back to the launcher from any depth, the connection closed and the echo as it was.
net_fail:
        ld      sp,(net_sp)
        ld      (chk_result),a
        ld      a,1                         ; (BREAK, still down, does not stop the clean-up)
        ld      (no_break),a
        ld      hl,fh
        call    close_at
        ld      a,(uart_on)
        or      a
        ret     z
        ld      hl,s_cipclose
        ld      bc,T_AT
        call    at_cmd
esp_bye:
        ld      a,(echo_was)                ; the echo on again, if it was
        or      a
        ret     z
        ld      hl,s_ate1
        ld      bc,T_AT
        jp      at_cmd

; ---- the record

read_record:
        xor     a
        ld      (uart_on),a
        ld      (rec_bad),a
        ld      (rec_first),a
        ld      hl,0
        ld      (tab_n),hl
        ld      hl,TABLE_FLAGS              ; nothing seen
        ld      de,TABLE_FLAGS + 1
        ld      bc,ENTRIES_MAX / 8 - 1
        ld      (hl),0
        ldir
        ld      hl,s_record
        ld      de,record_line
        call    lines_of
        ld      a,C_NO_RECORD
        jp      c,net_fail
        ld      a,(rec_first)
        cp      1
        ld      a,C_NOT_RECORD
        jp      nz,net_fail
        ld      a,(rec_bad)
        or      a
        ld      a,C_RECORD_LONG
        jp      nz,net_fail
        ret

; A line of the record: the first "NXC installed DATE SHORT", the others files.
record_line:
        ld      a,(line_over)
        or      a
        ret     nz
        ld      a,(rec_first)               ; 0: its first line next; 1: a record; 2: not one
        cp      1
        jr      z,.file
        ret     nc
        ld      hl,LINE
        ld      de,s_installed
        call    list_head
        ld      a,2
        jr      nz,.first
        ld      hl,LINE + 14
        ld      de,chk_rec
        ld      bc,18
        ldir
        xor     a
        ld      (de),a
        inc     a
.first: ld      (rec_first),a
        ret
.file:  call    parse_entry
        ret     nz
        call    find_entry                  ; the first of a path counts
        ret     z
        ld      hl,(tab_n)
        ld      de,ENTRIES_MAX
        or      a
        sbc     hl,de
        jr      c,.room
        ld      a,1
        ld      (rec_bad),a
        ret
.room:  ld      hl,(tab_n)
        call    entry_at
        ex      de,hl
        ld      hl,e_hash
        ld      bc,ENTRY_SIZE
        ldir
        ld      hl,(tab_n)
        inc     hl
        ld      (tab_n),hl
        ret

; HL: a line; DE: "NXC WORD " and its 0. Z if the line is that, then DATE (10: 9999-99-99), a space and SHORT
; (7 lower-case hex digits), and nothing more. On Z, HL is at DATE.
list_head:
.c:     ld      a,(de)
        or      a
        jr      z,.id
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        jr      .c
.id:    push    hl
        ld      de,s_id_shape
        call    shape
        pop     hl
        ret

; HL: text; DE: a shape: 9 a digit, x a lower-case hex digit, anything else itself; its 0 the end, where the text
; must end too. Z if the text is that shape.
shape:  ld      a,(de)
        or      a
        jr      z,.end
        cp      '9'
        jr      z,.digit
        cp      'x'
        jr      z,.hex
        cp      (hl)
        ret     nz
.next:  inc     hl
        inc     de
        jr      shape
.digit: ld      a,(hl)
        call    is_digit
        jr      nc,.no
        jr      .next
.hex:   ld      a,(hl)
        call    hex_value
        jr      nc,.next
.no:    or      1
        ret
.end:   ld      a,(hl)
        or      a
        ret

; A: a character. A: its value if it is a lower-case hex digit, no carry; carry if not.
hex_value:
        cp      '0'
        ret     c
        cp      '9' + 1
        jr      nc,.letter
        sub     '0'
        ret
.letter:
        cp      'a'
        ret     c
        cp      'f' + 1
        ccf
        ret     c
        sub     'a' - 10
        ret

; LINE: "crc32hex size path". e_hash the path's hash (lower case), e_crc the CRC XOR the size (so either changing
; changes it), e_size; Z if it is such a line.
parse_entry:
        ld      hl,LINE
        ld      b,4                         ; the CRC: 8 hex digits, the first two the highest byte
        ld      de,e_crc + 3
.crc:   ld      a,(hl)
        call    hex_value
        jr      c,.no
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      c,a
        inc     hl
        ld      a,(hl)
        call    hex_value
        jr      c,.no
        or      c
        ld      (de),a
        dec     de
        inc     hl
        djnz    .crc
        ld      a,(hl)
        cp      ' '
        jr      nz,.no
        inc     hl
        ld      a,(hl)                      ; the size: at least a digit
        call    is_digit
        jr      nc,.no
        ld      ix,e_size - 2               ; (times10 keeps its value at IX+2)
        xor     a
        ld      (e_size),a
        ld      (e_size + 1),a
        ld      (e_size + 2),a
        ld      (e_size + 3),a
.size:  ld      a,(hl)
        call    is_digit
        jr      nc,.sized
        sub     '0'
        inc     hl
        push    hl
        call    times10
        pop     hl
        jr      .size
.sized: cp      ' '
        jr      nz,.no
        inc     hl
        ld      a,(hl)                      ; the path: at least a character
        or      a
        jr      z,.no
        call    hash_text
        ld      hl,e_size
        ld      de,e_crc
        ld      b,4
.fold:  ld      a,(de)
        xor     (hl)
        ld      (de),a
        inc     hl
        inc     de
        djnz    .fold
        xor     a
        ret
.no:    or      1
        ret

; HL: a text. e_hash its hash, in lower case: h x 33 + each byte, from 5381, 32 bits.
hash_text:
        ld      de,5381
        ld      (e_hash),de
        ld      de,0
        ld      (e_hash + 2),de
.c:     ld      a,(hl)
        or      a
        ret     z
        inc     hl
        cp      'A'
        jr      c,.low
        cp      'Z' + 1
        jr      nc,.low
        or      $20
.low:   push    hl
        push    af
        ld      hl,(e_hash)                 ; DEHL = h
        ld      de,(e_hash + 2)
        push    de
        push    hl
        ld      b,5                         ; x 32
.x:     add     hl,hl
        ex      de,hl
        adc     hl,hl
        ex      de,hl
        djnz    .x
        pop     bc                          ; + h: x 33
        add     hl,bc
        pop     bc
        ex      de,hl
        adc     hl,bc
        ex      de,hl
        pop     af                          ; + the byte
        ld      c,a
        ld      b,0
        add     hl,bc
        jr      nc,.put
        inc     de
.put:   ld      (e_hash),hl
        ld      (e_hash + 2),de
        pop     hl
        jr      .c

; HL: a place in the table. HL: its entry.
entry_at:
        add     hl,hl                       ; x 8
        add     hl,hl
        add     hl,hl
        ld      de,TABLE
        add     hl,de
        ret

; Z if e_hash is in the table: HL its place, DE its entry.
find_entry:
        ld      hl,0
.next:  push    hl
        ld      de,(tab_n)
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.none
        push    hl
        call    entry_at
        ex      de,hl
        ld      hl,e_hash
        push    de
        call    same4
        pop     de
        pop     hl
        ret     z
        inc     hl
        jr      .next
.none:  or      1
        ret

; ---- the lines of the answers

; Of nxc/latest: DATE-SHORT, N files, N bytes. got_lines how many were right, in order.
latest_line:
        ld      a,(got_lines)
        or      a
        jr      nz,.count
        ld      hl,LINE
        ld      de,s_latest_shape
        call    shape
        ret     nz
        ld      hl,LINE                     ; DATE SHORT, as the record has it
        ld      de,chk_id
        ld      bc,18
        ldir
        xor     a
        ld      (de),a
        ld      a,' '
        ld      (chk_id + 10),a
        jr      .good
.count: cp      3
        ret     nc
        ld      hl,LINE                     ; digits, then " files" or " bytes"
        ld      a,(hl)
        call    is_digit
        ret     nc
.d:     ld      a,(hl)
        call    is_digit
        jr      nc,.word
        inc     hl
        jr      .d
.word:  ld      a,(got_lines)
        cp      1
        ld      de,s_files
        jr      z,.w
        ld      de,s_bytes
.w:     ex      de,hl
        call    same_exact_de
        ret     nz
.good:  ld      hl,got_lines
        inc     (hl)
        ret

; Z if the texts at HL and DE are the same.
same_exact_de:
        push    de
        pop     ix
        jp      same_exact

; A line of RELEASE.TXT: the first "NXC release" and the id asked for; the others counted against the table.
release_line:
        ld      a,(line_over)
        or      a
        ret     nz
        ld      a,(list_ok)             ; 0: its first line next; 1: the release asked for; 2: not
        cp      1
        jr      z,.file
        ret     nc
        ld      a,2
        ld      (list_ok),a
        ld      hl,LINE
        ld      de,s_release
        call    list_head
        ret     nz
        ld      de,chk_id                   ; the release asked for
        ld      b,18
.same:  ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .same
        ld      a,1
        ld      (list_ok),a
        ret
.file:  call    parse_entry
        ret     nz
        call    find_entry
        jr      z,.had
        ld      hl,(chk_new)                ; a path the record has not
        inc     hl
        ld      (chk_new),hl
        ret
.had:   push    de                          ; seen; and updated if its CRC or size is not the record's
        call    seen_bit
        or      (hl)
        ld      (hl),a
        pop     hl
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        ld      de,e_crc
        ld      b,4
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.upd
        inc     hl
        inc     de
        djnz    .cmp
        ret
.upd:   ld      hl,(chk_upd)
        inc     hl
        ld      (chk_upd),hl
        ret

; HL: a place in the table. HL: its byte of TABLE_FLAGS, A its bit.
seen_bit:
        ld      a,l
        and     7
        ld      b,a
        inc     b
        srl     h
        rr      l
        srl     h
        rr      l
        srl     h
        rr      l
        ld      de,TABLE_FLAGS
        add     hl,de
        xor     a
        scf
.b:     rla
        djnz    .b
        ret

; chk_rem: the table's paths no line of the release matched.
count_removed:
        ld      hl,0
.next:  push    hl
        ld      de,(tab_n)
        or      a
        sbc     hl,de
        pop     hl
        ret     nc
        push    hl
        call    seen_bit
        and     (hl)
        pop     hl
        jr      nz,.seen
        push    hl
        ld      hl,(chk_rem)
        inc     hl
        ld      (chk_rem),hl
        pop     hl
.seen:  inc     hl
        jr      .next

; ---- the UART and the Wi-Fi chip

; The ESP's UART at 115200 for this video timing (NextREG $11), as NXCNET sets it; what it holds read and dropped.
uart_init:
        ld      a,$11
        call    nr_read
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
        ld      a,1
        ld      (uart_on),a
        jp      uart_drain
prescalers:     dw      243, 248, 256, 260, 269, 278, 286, 234

; Every byte waiting, dropped.
uart_drain:
        call    uart_get
        jr      c,uart_drain
        ret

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

; A to the ESP, when there is room to send it.
uart_put:
        push    bc
        push    af
        ld      bc,UART_TX
.wait:  in      a,(c)
        and     2
        jr      nz,.wait
        pop     af
        out     (c),a
        pop     bc
        ret

; HL: a text to the ESP, to its 0.
uart_text:
        ld      a,(hl)
        or      a
        ret     z
        call    uart_put
        inc     hl
        jr      uart_text

; The chip there: AT (its echo noted), the echo off, one connection at a time. A second try after a second.
esp_hello:
        call    .at
        jr      nc,.there
        ld      hl,(frames)                 ; once more, a second on
        ld      de,50
        add     hl,de
.pause: call    break_down
        ld      de,(frames)
        push    hl
        or      a
        sbc     hl,de
        pop     hl
        jr      nc,.pause
        call    .at
        ld      a,C_NO_CHIP
        jp      c,net_fail
.there: ld      a,(echo_was)
        or      a
        jr      z,.mux
        ld      hl,s_ate0
        ld      bc,T_AT
        call    at_cmd
.mux:   ld      hl,s_cipmux
        ld      bc,T_AT
        jp      at_cmd
.at:    call    uart_drain                  ; carry if no OK
        ld      hl,s_at
        call    uart_text
        ld      hl,w_at
        ld      bc,T_AT
        call    wait_for
        cp      1
        jr      nz,.ok
        ld      a,1                         ; its echo: on
        ld      (echo_was),a
        ld      hl,w_ok
        ld      bc,T_AT
        call    wait_for
        cp      1
        jr      .said
.ok:    cp      2
.said:  scf                                 ; carry unless OK
        ret     nz
        or      a
        ret

; HL: an AT command and its CR LF. Sent; A: 1 OK, 2 ERROR or FAIL, 0 nothing in BC frames.
at_cmd: push    bc
        call    uart_text
        pop     bc
        ld      hl,w_ok
        jp      wait_for

; HL: what to wait for, texts each ended by 0, a 0 after the last; BC: frames at most. A: which came (1 the first),
; 0 if none in time. BREAK stops the check.
wait_for:
        ld      (wf_list),hl
        ld      (wf_time),bc
        ld      hl,(frames)
        ld      (wf_t0),hl
        xor     a
        ld      (tail_n),a
.poll:  call    break_down
        call    uart_get
        jr      c,.byte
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
        ld      hl,(wf_list)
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
        call    str_len
        pop     hl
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

; BREAK down: the check stops.
break_down:
        ld      a,(no_break)
        or      a
        ret     nz
        ld      a,$fe
        in      a,($fe)
        rra
        ret     c
        ld      a,$7f
        in      a,($fe)
        rra
        ret     c
        ld      a,C_STOPPED
        jp      net_fail

; ---- HTTP

; HL: a path; DE: what to call with each line of the body (in LINE, line_len long). GET it: the connection, the
; request, the answer read as it comes; then AT+CIPCLOSE.
http_get:
        ld      (body_call),de
        ld      de,REQBUF                   ; the request
        push    hl
        ld      hl,s_get
        call    copy_text
        pop     hl
        call    copy_text
        ld      hl,s_http_tail
        call    copy_text
        ld      hl,-REQBUF
        add     hl,de
        ld      (req_len),hl
        ld      hl,s_cipclose               ; none left open from before
        ld      bc,T_AT
        call    at_cmd
        ld      hl,s_cipstart
        call    uart_text
        ld      hl,w_connect
        ld      bc,T_CONNECT
        call    wait_for
        cp      1
        jr      z,.send
        cp      4                           ; (ALREADY CONNECTED: as good)
        ld      a,C_NO_CONNECT
        jp      nz,net_fail
.send:  ld      hl,s_cipsend
        call    uart_text
        ld      hl,(req_len)
        ld      de,NUMBUF
        call    dec_text
        ld      hl,NUMBUF
        call    uart_text
        ld      hl,s_crlf
        call    uart_text
        ld      hl,w_prompt
        ld      bc,T_PROMPT
        call    wait_for
        dec     a
        ld      a,C_NO_CONNECT
        jp      nz,net_fail
        ld      hl,REQBUF
        call    uart_text
        call    answer
        ld      hl,s_cipclose
        ld      bc,T_AT
        jp      at_cmd

; The answer: the chip's +IPD,N: pieces, their bytes through http_byte, until the body is all in or CLOSED; T_QUIET
; frames without a byte is no answer.
answer: xor     a
        ld      (tail_n),a
        ld      (h_state),a
        ld      (h_len),a
        ld      (ipd_mode),a
        ld      (body_known),a
        ld      (body_done),a
        ld      hl,0
        ld      (line_len),hl
        ld      (body_left),hl
        ld      (body_left + 2),hl
        ld      a,(line_over)
        xor     a
        ld      (line_over),a
.quiet: ld      hl,(frames)
        ld      (wf_t0),hl
.poll:  call    break_down
        ld      a,(body_done)
        or      a
        ret     nz
        call    uart_get
        jr      c,.byte
        ld      hl,(frames)
        ld      de,(wf_t0)
        or      a
        sbc     hl,de
        ld      de,T_QUIET
        sbc     hl,de
        jr      c,.poll
        ld      a,C_NO_ANSWER
        jp      net_fail
.byte:  ld      c,a
        ld      a,(ipd_mode)
        or      a
        jr      nz,.mode
        ld      a,c                         ; between pieces: +IPD, or CLOSED
        call    tail_add
        ld      hl,s_ipd
        call    tail_ends
        jr      z,.ipd
        ld      hl,s_closed
        call    tail_ends
        jp      nz,.quiet
        ld      a,(h_state)                 ; closed: the head must be in, and all the body it said
        cp      2
        ld      a,C_NO_ANSWER
        jp      nz,net_fail
        ld      a,(body_known)
        or      a
        jp      z,body_end
        ld      a,C_NO_ANSWER
        jp      net_fail
.ipd:   ld      a,1                         ; its length, to ':'
        ld      (ipd_mode),a
        ld      hl,0
        ld      (ipd_left),hl
        jp      .quiet
.mode:  dec     a
        jr      nz,.data
        ld      a,c
        cp      ':'
        jr      z,.data_on
        sub     '0'
        cp      10
        jp      nc,.quiet
        ld      hl,(ipd_left)               ; x 10, + the digit
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,de
        add     hl,hl
        ld      e,a
        ld      d,0
        add     hl,de
        ld      (ipd_left),hl
        jp      .quiet
.data_on:
        ld      hl,(ipd_left)
        ld      a,h
        or      l
        jr      z,.text
        ld      a,2
        ld      (ipd_mode),a
        jp      .quiet
.data:  ld      a,c                         ; a byte of the answer
        call    http_byte
        ld      hl,(ipd_left)
        dec     hl
        ld      (ipd_left),hl
        ld      a,h
        or      l
        jp      nz,.quiet
.text:  xor     a
        ld      (ipd_mode),a
        ld      (tail_n),a
        jp      .quiet

; A: a byte of the HTTP answer: the status line, the headers, then the body's lines.
http_byte:
        ld      c,a
        ld      a,(h_state)
        cp      2
        jp      z,body_byte
        ld      a,c                         ; a line of the head: kept (to HTTP_LINE), ended by LF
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
        inc     a                           ; the status line: HTTP/1.x, then 200
        ld      (h_state),a
        ld      hl,HBUF
        ld      de,s_http
        ld      b,7
.h:     ld      a,(de)
        cp      (hl)
        ld      a,C_NO_ANSWER
        jp      nz,net_fail
        inc     hl
        inc     de
        djnz    .h
        inc     hl                          ; past its digit and the space
        inc     hl
        ld      de,0                        ; the status, three digits
        ld      b,3
.s:     ld      a,(hl)
        call    is_digit
        jr      nc,.bad
        push    hl
        ld      h,d                         ; x 10, + the digit
        ld      l,e
        add     hl,hl
        add     hl,hl
        add     hl,de
        add     hl,hl
        sub     '0'
        ld      e,a
        ld      d,0
        add     hl,de
        ex      de,hl
        pop     hl
        inc     hl
        djnz    .s
        ld      (chk_status),de
        ld      hl,200
        or      a
        sbc     hl,de
        ld      a,C_STATUS
        jp      nz,net_fail
        ret
.bad:   ld      a,C_NO_ANSWER
        jp      net_fail
.header:
        ld      a,(HBUF)                    ; the empty line: the body next
        or      a
        jr      nz,.name
        ld      a,2
        ld      (h_state),a
        ld      a,(body_known)              ; a body of nothing is all in
        or      a
        ret     z
        ld      hl,body_left
        call    is_zero32
        ret     nz
        jp      body_end
.name:  ld      hl,HBUF
        ld      de,s_length
        call    header_is
        jr      z,.length
        ld      hl,HBUF
        ld      de,s_chunked
        call    header_is
        ret     nz
        ld      a,C_PIECES
        jp      net_fail
.length:
        ld      a,(hl)                      ; spaces, then the digits
        cp      ' '
        jr      nz,.len
        inc     hl
        jr      .length
.len:   ld      ix,body_left - 2
        xor     a
        ld      (body_left),a
        ld      (body_left + 1),a
        ld      (body_left + 2),a
        ld      (body_left + 3),a
.ld:    ld      a,(hl)
        call    is_digit
        jr      nc,.known
        sub     '0'
        inc     hl
        push    hl
        call    times10
        pop     hl
        jr      .ld
.known: ld      a,1
        ld      (body_known),a
        ret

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

; C: a byte of the body: into LINE, each line to body_call at its LF; the body's end at its length.
body_byte:
        ld      a,c
        cp      10
        jr      z,.line
        cp      13
        jr      z,.count
        ld      hl,(line_len)
        ld      de,LINE_MAX
        or      a
        sbc     hl,de
        jr      nc,.over
        add     hl,de
        ld      de,LINE
        add     hl,de
        ld      (hl),c
        ld      hl,(line_len)
        inc     hl
        ld      (line_len),hl
        jr      .count
.over:  ld      a,1
        ld      (line_over),a
        jr      .count
.line:  call    body_line
.count: ld      a,(body_known)              ; one less to come
        or      a
        ret     z
        ld      hl,work32
        ld      bc,1
        call    set32
        ld      hl,body_left
        ld      de,work32
        call    sub32
        ld      hl,body_left
        call    is_zero32
        ret     nz
body_end:                                   ; the body all in: a last line without its LF too
        ld      hl,(line_len)
        ld      a,h
        or      l
        call    nz,body_line
        ld      a,1
        ld      (body_done),a
        ret

; The line in LINE (line_len) to body_call; LINE empty after.
body_line:
        ld      hl,(line_len)
        ld      de,LINE
        add     hl,de
        ld      (hl),0
        ld      hl,(body_call)
        call    .go
        xor     a
        ld      (line_over),a
        ld      h,a
        ld      l,a
        ld      (line_len),hl
        ret
.go:    jp      (hl)

; ---- texts

s_record:       db      "c:/nxc/INSTALLED.TXT", 0
s_installed:    db      "NXC installed ", 0
s_release:      db      "NXC release ", 0
s_id_shape:     db      "9999-99-99 xxxxxxx", 0
s_latest_shape: db      "9999-99-99-xxxxxxx", 0
s_files:        db      " files", 0
s_bytes:        db      " bytes", 0
s_latest:       db      "/nxc/latest", 0
s_nxc_path:     db      "/nxc/", 0
s_release_txt:  db      "/RELEASE.TXT", 0
s_get:          db      "GET ", 0
s_http_tail:    db      " HTTP/1.1", 13, 10, "Host: updates.fogjaw.com", 13, 10, "Connection: close", 13, 10, 13, 10, 0
s_http:         db      "HTTP/1."
s_length:       db      "content-length:", 0
s_chunked:      db      "transfer-encoding:", 0
s_at:           db      "AT", 13, 10, 0
s_ate0:         db      "ATE0", 13, 10, 0
s_ate1:         db      "ATE1", 13, 10, 0
s_cipmux:       db      "AT+CIPMUX=0", 13, 10, 0
s_cipstart:     db      "AT+CIPSTART=", 34, "TCP", 34, ",", 34, "updates.fogjaw.com", 34, ",80", 13, 10, 0
s_cipsend:      db      "AT+CIPSEND=", 0
s_cipclose:     db      "AT+CIPCLOSE", 13, 10, 0
s_crlf:         db      13, 10, 0
s_ipd:          db      "+IPD,", 0
s_closed:       db      "CLOSED", 13, 10, 0
w_at:           db      "AT", 13, 0, "OK", 13, 10, 0, "ERROR", 13, 10, 0, 0
w_ok:           db      "OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, 0
w_connect:      db      "OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, "ALREADY CONNECTED", 0, 0
w_prompt:       db      ">", 0, "ERROR", 13, 10, 0, 0

; ---- variables, and the table, in this page

net_sp:         dw      0
no_break:       db      0
uart_on:        db      0
echo_was:       db      0
rec_first:      db      0
rec_bad:        db      0
list_ok:        db      0
got_lines:      db      0
tab_n:          dw      0
e_hash:         ds      4                   ; a line's entry: its path's hash,
e_crc:          ds      4                   ; CRC
e_size:         ds      4                   ; and size, as the table has them
wf_list:        dw      0
wf_time:        dw      0
wf_t0:          dw      0
tail_n:         db      0
TAIL:           ds      16
body_call:      dw      0
req_len:        dw      0
h_state:        db      0                   ; 0 the status line, 1 the headers, 2 the body
h_len:          db      0
HBUF:           ds      HTTP_LINE + 1
ipd_mode:       db      0                   ; 0 between pieces, 1 a piece's length, 2 its bytes
ipd_left:       dw      0
body_known:     db      0
body_left:      ds      4
body_done:      db      0
NUMBUF:         ds      8
PATHBUF:        ds      48
REQBUF:         ds      128
TABLE_FLAGS:    ds      ENTRIES_MAX / 8
TABLE:          ds      ENTRIES_MAX * ENTRY_SIZE
net_end:
        ASSERT  net_end <= NET_TAG_AT, "the network part is full"
        ds      NET_TAG_AT - $, 0
        db      "NXN1"
