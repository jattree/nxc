; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 9 of nxc.asm, APPLY (spec/UPDATE-PARTS.md): 8K, read into a page of its own and run at 0x6000 (slot A) on the
; update's task. It takes the committed plan, c:/nxcupd/PLAN.TXT, from the step DONE.TXT counts, then clears
; c:/nxcupd (spec/UPDATE-PROTOCOL.md, "The plan", "Recovery" and "The launcher's own file"), as
; tools/nxc_update_ref.py's start(), apply(), step(), swap() and clean() do, so that the card ends byte for byte as
; they leave it.
;
; The plan is read twice: whole, to see that it is one (its first line, a step on every line, `end` the last), so that
; nothing is changed if it is not; then a step at a time. Each step can be taken again from its start, so after a
; power cut the next open simply takes the one under way again. Names go to NextZXOS through NAMEBUF (bank 2, the
; second of F_RENAME at NAMEBUF + 300), data through this page; task_yield after each piece and each step.

AP_TAG_AT       equ $7ffc
AP_PIECE        equ $1000                   ; a copy's piece
AP_HALF         equ $0800                   ; a comparison's: as much of each file
AP_LINE_MAX     equ 290                     ; a line of the plan: its letter, its source and a path to 240 and more
AP_PBUF_SIZE    equ 512                     ; the plan, read a piece at a time
AP_NAME2        equ NAMEBUF + 300           ; F_RENAME's new name
AP_SEQ          equ upd_u1 + 18             ; the announcement's seq
AP_F_MKDIR      equ $aa
AP_F_RMDIR      equ $ab
AP_F_STAT       equ $ac
AP_F_UNLINK     equ $ad
AP_F_RENAME     equ $b0
PD              equ 1                       ; ap_match's codes: a digit,
PDS             equ 2                       ; one or more,
PH              equ 3                       ; one of 0-9 a-f,
PB              equ 4                       ; 0 or 1

        jp      apply_open                  ; 0x6000
        jp      apply_run                   ; 0x6003

; The recovery at each open (UJ_RECOVER), as start(): c:/dot/NXC.OLD deleted (the launcher replaced last time); then
; a committed plan finished, or else a DONE.TXT and PLAN.NEW of one never committed deleted. A: E_OK, E_PLAN
; (PLAN.TXT is not a plan: nothing more is changed), E_CARD or E_CANCEL.
apply_open:
        push    ix
        push    iy
        ld      (ap_sp),sp
        call    ap_init
        ld      hl,s_ap_nxc_old
        call    ap_unlink_full
        call    ap_apply
        jr      nc,ap_ok
        ld      hl,s_ap_done
        call    ap_unlink_full
        ld      hl,s_ap_plan_new
        call    ap_unlink_full
ap_ok:  xor     a
        ; (on to ap_end)

; A: the result. Every file this part has open closed, the stack, IX and IY as they came: from anywhere in the part.
ap_end:
        ld      sp,(ap_sp)
        push    af
        ld      hl,ap_h_plan
        call    close_at
        ld      hl,ap_h_src
        call    close_at
        ld      hl,ap_h_dst
        call    close_at
        ld      hl,ap_h_dir
        call    close_at
        pop     af
        pop     iy
        pop     ix
        ret

; The apply after the commit, as U makes it (update(): apply(), then STATE.TXT with its ready cleared and the larger
; seen kept: its own or the seq of the announcement in upd_u1). A as apply_open's; E_PLAN too if there is no
; PLAN.TXT.
apply_run:
        push    ix
        push    iy
        ld      (ap_sp),sp
        call    ap_init
        call    ap_apply
        ld      a,E_PLAN
        jr      c,ap_end
        call    ap_state
        jr      ap_ok

ap_card:
        ld      a,E_CARD
        jr      ap_end
ap_not_plan:
        ld      a,E_PLAN
        jr      ap_end

ap_init:
        xor     a
        ld      (ap_h_plan),a
        ld      (ap_h_src),a
        ld      (ap_h_dst),a
        ld      (ap_h_dir),a
        ret

; NC: go on; the launcher wants the task to end: E_CANCEL at once, every file closed.
ap_yield:
        call    task_yield
        ret     nc
        ld      a,E_CANCEL
        jr      ap_end

; ---- the plan

; The committed plan taken from the step DONE.TXT counts (its length), each step as step() takes it and DONE.TXT
; written after it with one byte for each step done; then c:/nxcupd cleared. Carry if there is no PLAN.TXT; E_PLAN
; (through ap_end) if it is not a plan, before anything is changed.
ap_apply:
        ld      hl,s_ap_plan
        call    ap_name_full
        call    ap_open_read
        ret     c
        ld      (ap_h_plan),a
        call    ap_check
        ld      hl,s_ap_done                ; the steps taken already
        call    ap_name_full
        call    ap_stat
        ld      hl,0
        jr      nz,.count
        ld      hl,(AP_STATBUF + 9)
        ld      a,h
        or      l
        ld      hl,$ffff                    ; (65,536 or more: all)
        jr      nz,.count
        ld      hl,(AP_STATBUF + 7)
.count: ld      (ap_done),hl
        ld      a,(ap_h_plan)               ; the plan again, past its first line
        ld      hl,ap_zero
        call    seek_to
        jp      c,ap_card
        call    ap_rewind
        call    ap_line
        ld      hl,0
        ld      (ap_i),hl
.step:  call    ap_line
        call    ap_is_end
        jr      z,.done
        ld      hl,(ap_i)                   ; its number, from 1: taken if DONE.TXT counts fewer
        inc     hl
        ld      (ap_i),hl
        ld      de,(ap_done)
        or      a
        sbc     hl,de
        jr      c,.step
        jr      z,.step
        call    ap_step
        call    ap_mark
        call    ap_yield
        jr      .step
.done:  ld      hl,ap_h_plan
        call    close_at
        call    ap_clean
        or      a
        ret

; The plan read whole: its first line `NXC plan 1 DATE SHORT`, then steps, `end` the last line (read_plan, and
; step()'s letters). E_PLAN if not.
ap_check:
        call    ap_rewind
        call    ap_line
        jp      c,ap_not_plan
        ld      hl,AP_LINE
        ld      de,pat_plan
        call    ap_match
        jp      nz,ap_not_plan
        ld      a,(hl)
        or      a
        jp      nz,ap_not_plan
        ld      hl,0
        ld      (ap_i),hl
.line:  call    ap_line
        jp      c,ap_not_plan               ; no end
        call    ap_is_end
        jr      z,.end
        call    ap_check_step
        jp      nz,ap_not_plan
        ld      hl,(ap_i)
        inc     hl
        ld      (ap_i),hl
        inc     hl                          ; (65,534 steps at most)
        ld      a,h
        or      l
        jp      z,ap_not_plan
        jr      .line
.end:   call    ap_line                     ; and nothing after it
        jp      nc,ap_not_plan
        ret

; Z if the line is `end`.
ap_is_end:
        ld      hl,AP_LINE
        ld      de,s_ap_end
        ld      b,4
.c:     ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .c
        ret

; Z if the line is a step: D, R, C or S, a space, its source (no space in it), a space, a path (printable ASCII).
ap_check_step:
        ld      hl,AP_LINE
        ld      a,(hl)
        cp      'D'
        jr      z,.letter
        cp      'R'
        jr      z,.letter
        cp      'C'
        jr      z,.letter
        cp      'S'
        ret     nz
.letter:
        inc     hl
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        ld      a,(hl)
        cp      ' '
        jr      z,.no                       ; (no source)
.src:   cp      '!'
        jr      c,.no
        cp      '~' + 1
        jr      nc,.no
        inc     hl
        ld      a,(hl)
        cp      ' '
        jr      nz,.src
        inc     hl
        ld      a,(hl)
        or      a
        jr      z,.no                       ; (no path)
.path:  cp      ' '
        jr      c,.no
        cp      '~' + 1
        jr      nc,.no
        inc     hl
        ld      a,(hl)
        or      a
        jr      nz,.path
        ret
.no:    or      1
        ret

ap_rewind:
        ld      hl,0
        ld      (ap_pn),hl
        ret

; The plan's next line into AP_LINE, 0-ended, without its CR (lines_of): carry at the file's end. A line too long, or
; with a 0 in it, is not a plan's.
ap_line:
        ld      de,AP_LINE
        ld      c,0                         ; (a byte taken: a line, if an empty one)
.byte:  call    ap_get
        jr      c,.eof
        ld      c,1
        cp      10
        jr      z,.ended
        or      a
        jp      z,ap_not_plan
        ld      (de),a
        inc     de
        ld      hl,AP_LINE + AP_LINE_MAX
        or      a
        sbc     hl,de
        jp      c,ap_not_plan
        jr      .byte
.eof:   ld      a,c
        or      a
        scf
        ret     z
.ended: xor     a
        ld      (de),a
        ld      hl,AP_LINE
        sbc     hl,de
        ret     z
        dec     de
        ld      a,(de)
        cp      13
        jr      nz,.kept
        xor     a
        ld      (de),a
.kept:  or      1
        ret

; A: the plan's next byte; carry at its end. Keeps BC, DE, HL.
ap_get:
        push    hl
        push    bc
        ld      hl,(ap_pn)
        ld      a,h
        or      l
        jr      nz,.have
        push    de
        ld      a,(ap_h_plan)
        ld      hl,AP_PBUF
        ld      bc,AP_PBUF_SIZE
        call    read_to
        jp      c,ap_card
        call    ap_yield
        pop     de
        ld      h,b
        ld      l,c
        ld      a,b
        or      c
        scf
        jr      z,.end
        ld      bc,AP_PBUF
        ld      (ap_pp),bc
.have:  dec     hl
        ld      (ap_pn),hl
        ld      hl,(ap_pp)
        ld      a,(hl)
        inc     hl
        ld      (ap_pp),hl
        or      a
.end:   pop     bc
        pop     hl
        ret

; Z if the text at HL begins as the pattern at DE says (PD, PDS, PH and PB, the rest themselves); HL after it.
ap_match:
        ld      a,(de)
        or      a
        ret     z
        inc     de
        cp      PD
        jr      z,.digit
        cp      PDS
        jr      z,.digits
        cp      PH
        jr      z,.hex
        cp      PB
        jr      z,.bit
        cp      (hl)
        ret     nz
.one:   inc     hl
        jr      ap_match
.digit: call    ap_digit
        jr      nc,.one
        jr      .no
.digits:
        call    ap_digit
        jr      c,.no
.more:  inc     hl
        call    ap_digit
        jr      nc,.more
        jr      ap_match
.bit:   ld      a,(hl)
        cp      '0'
        jr      z,.one
        cp      '1'
        jr      z,.one
        ret
.hex:   call    ap_digit
        jr      nc,.one
        cp      'a'
        jr      c,.no
        cp      'f' + 1
        jr      c,.one
.no:    or      1
        ret

; NC if (HL) is a digit; A: it.
ap_digit:
        ld      a,(hl)
        cp      '0'
        ret     c
        cp      '9' + 1
        ccf
        ret

; ---- the steps

; The step in AP_LINE (step()).
ap_step:
        ld      hl,AP_LINE + 2              ; its source, to the space before its path
        ld      (ap_src),hl
.src:   ld      a,(hl)
        inc     hl
        cp      ' '
        jr      nz,.src
        dec     hl
        ld      (hl),0
        inc     hl
        ld      (ap_path),hl
        ld      a,(AP_LINE)
        cp      'C'
        jr      z,ap_step_c
        cp      'S'
        jp      z,ap_step_s
        ld      hl,(ap_path)
        call    ap_name_card
        ld      a,(AP_LINE)
        cp      'D'
        jp      z,ap_unlink_if              ; D - PATH: deleted, if it is there
        call    ap_at                       ; R - PATH: the folder removed, if it is there and empty
        ret     c
        ld      a,'*'
        rst     $08
        db      AP_F_RMDIR
        ret

; C SRC PATH: any folder of it made that is not there, then the file written whole from SRC.
ap_step_c:
        call    ap_open_src
        ld      hl,(ap_path)
        call    ap_name_card
        call    ap_create
        jr      nc,ap_copy
        call    ap_mkdirs
        call    ap_create
        jp      c,ap_card
        ; (on to ap_copy)

; The file open as ap_h_src copied whole to the one open as ap_h_dst, a piece at a time; both closed.
ap_copy:
        ld      a,(ap_h_src)
        ld      hl,AP_BUF
        ld      bc,AP_PIECE
        call    read_to
        jp      c,ap_card
        ld      a,b
        or      c
        jr      z,.end
        ld      a,(ap_h_dst)
        ld      hl,AP_BUF
        call    ap_write
        jp      c,ap_card
        call    ap_yield
        jr      ap_copy
.end:   ld      hl,ap_h_src
        call    close_at
ap_close_dst:
        ld      hl,ap_h_dst
        call    close_at
        jp      c,ap_card
        ret

; S SRC PATH: swapped in whole (swap()). If PATH is SRC's bytes already only the leftovers are deleted: PATH.OLD (but
; the launcher's) and PATH.NEW. Otherwise SRC is copied to PATH.NEW, PATH.OLD deleted, PATH renamed PATH.OLD and
; PATH.NEW renamed PATH, and PATH.OLD deleted, but the launcher's: c:/dot/NXC.OLD is then the file this launcher runs
; from, and the next open deletes it.
ap_step_s:
        call    ap_same
        jr      nz,.swap
        call    ap_launcher
        jr      z,.new
        ld      a,'O'
        call    ap_temp
        call    ap_unlink_if
.new:   ld      a,'N'
        call    ap_temp
        jp      ap_unlink_if
.swap:  call    ap_open_src
        ld      a,'N'
        call    ap_temp
        call    ap_create
        jp      c,ap_card
        call    ap_copy
        ld      a,'O'
        call    ap_temp
        call    ap_unlink_if
        ld      a,'O'                       ; PATH, if it is there, renamed PATH.OLD
        call    ap_temp
        ld      de,AP_NAME2
        call    copy_text
        ld      hl,(ap_path)
        call    ap_name_card
        call    ap_stat
        jr      nz,.in
        call    ap_rename
        jp      c,ap_card
.in:    ld      hl,(ap_path)                ; PATH.NEW renamed PATH
        call    ap_leaf
        ld      de,AP_NAME2
        call    copy_text
        ld      a,'N'
        call    ap_temp
        call    ap_rename
        jp      c,ap_card
        call    ap_launcher
        ret     z
        ld      a,'O'
        call    ap_temp
        jp      ap_unlink_if

; Z if PATH is there and holds SRC's bytes (its length, then each byte).
ap_same:
        call    ap_open_src
        ld      hl,(ap_path)
        call    ap_name_card
        call    ap_open_read
        jr      c,.differ
        ld      (ap_h_dst),a
        ld      de,ap_len
        call    length_of
        jp      c,ap_card
        ld      a,(ap_h_src)
        ld      de,ap_len2
        call    length_of
        jp      c,ap_card
        ld      hl,ap_len
        ld      de,ap_len2
        call    same4
        jr      nz,.differ
.piece: ld      a,(ap_h_src)
        ld      hl,AP_BUF
        ld      bc,AP_HALF
        call    read_to
        jp      c,ap_card
        push    bc
        ld      a,(ap_h_dst)
        ld      hl,AP_BUF + AP_HALF
        ld      bc,AP_HALF
        call    read_to
        jp      c,ap_card
        pop     hl
        or      a
        sbc     hl,bc
        jr      nz,.differ
        ld      a,b
        or      c
        jr      z,.same
        ld      hl,AP_BUF
        ld      de,AP_BUF + AP_HALF
.byte:  ld      a,(de)
        inc     de
        cpi
        jr      nz,.differ
        jp      pe,.byte
        call    ap_yield
        jr      .piece
.same:  call    .close
        xor     a
        ret
.differ:
        call    .close
        or      1
        ret
.close: ld      hl,ap_h_src
        call    close_at
        ld      hl,ap_h_dst
        jp      close_at

; Z if PATH is the launcher's own file, c:/dot/NXC.
ap_launcher:
        ld      hl,(ap_path)
        ld      ix,s_ap_launcher
        jp      same_text

; DONE.TXT written again, as many bytes as steps are done (ap_i).
ap_mark:
        ld      hl,s_ap_done
        call    ap_name_full
        call    ap_create
        jp      c,ap_card
        ld      hl,AP_BUF
        ld      de,AP_BUF + 1
        ld      bc,AP_PIECE - 1
        ld      (hl),'.'
        ldir
        ld      hl,(ap_i)
.piece: ld      a,h
        or      l
        jp      z,ap_close_dst
        ld      bc,AP_PIECE
        or      a
        sbc     hl,bc
        jr      nc,.full
        add     hl,bc                       ; less than a piece: the rest
        ld      b,h
        ld      c,l
        ld      hl,0
.full:  push    hl
        ld      a,(ap_h_dst)
        ld      hl,AP_BUF
        call    ap_write
        jp      c,ap_card
        pop     hl
        jr      .piece

; Each folder of the name in NAMEBUF made, as makedirs: one that is there refuses, and a real refusal shows when the
; file is made.
ap_mkdirs:
        ld      hl,NAMEBUF + 3
.next:  ld      a,(hl)
        inc     hl
        or      a
        ret     z
        cp      '/'
        jr      nz,.next
        dec     hl
        ld      (hl),0
        push    hl
        call    ap_at
        jr      c,.made
        ld      a,'*'
        rst     $08
        db      AP_F_MKDIR
.made:  pop     hl
        ld      (hl),'/'
        inc     hl
        jr      .next

; ---- c:/nxcupd cleared

; As clean(): PLAN.TXT first, so that nothing is taken again; then, as the folder lists them, DONE.TXT, PLAN.NEW,
; FILES.TXT, KNOWN.TXT and every .OBJ, .PRT and .STG. Their names are gathered a bufferful at a time, then deleted with
; the folder closed.
ap_clean:
        ld      hl,s_ap_plan
        call    ap_unlink_full
.pass:  ld      hl,s_ap_stage
        call    ap_name_full
        call    ap_at
        ret     c
        ld      a,'*'
        ld      b,DIR_LFN
        rst     $08
        db      F_OPENDIR
        ret     c
        ld      (ap_h_dir),a
        xor     a
        ld      (ap_more),a
        ld      (ap_tick),a
        ld      hl,AP_BUF
        ld      (ap_put),hl
.entry: ld      hl,ap_tick                  ; (a yield every 16 entries)
        inc     (hl)
        ld      a,(hl)
        and     15
        call    z,ap_yield
        ld      a,(ap_h_dir)
        ld      hl,AP_DIRENT
        push    hl
        pop     ix
        rst     $08
        db      F_READDIR
        jp      c,ap_card
        or      a
        jr      z,.listed
        ld      a,(AP_DIRENT)
        and     $10
        jr      nz,.entry                   ; (a folder)
        call    ap_staged
        jr      nz,.entry
        ld      hl,(ap_put)                 ; room for it?
        ld      de,AP_BUF + AP_PIECE - 264
        or      a
        sbc     hl,de
        jr      c,.room
        ld      a,1                         ; no: the rest in another pass
        ld      (ap_more),a
        jr      .listed
.room:  ld      hl,AP_DIRENT + 1
        ld      de,(ap_put)
        call    copy_text
        inc     de
        ld      (ap_put),de
        jr      .entry
.listed:
        ld      hl,ap_h_dir
        call    close_at
        ld      hl,(ap_put)
        ld      (hl),0
        ld      hl,AP_BUF
.delete:
        ld      a,(hl)
        or      a
        jr      z,.again
        push    hl
        call    ap_name_stage
        call    ap_unlink_if
        call    ap_yield
        pop     hl
.past:  ld      a,(hl)
        inc     hl
        or      a
        jr      nz,.past
        jr      .delete
.again: ld      a,(ap_more)
        or      a
        jp      nz,.pass
        ret

; Z if the entry's name is one clean() deletes, without regard to case.
ap_staged:
        ld      hl,AP_DIRENT + 1
        ld      ix,s_ap_staged
.name:  call    same_text
        ret     z
        call    .over
        jr      nz,.name
        inc     ix                          ; the ends: the name's last four
        ld      bc,0
.len:   ld      a,(hl)
        or      a
        jr      z,.end
        inc     hl
        inc     bc
        jr      .len
.end:   ld      a,b
        or      a
        jr      nz,.long
        ld      a,c
        cp      4
        jr      c,.no
.long:  dec     hl
        dec     hl
        dec     hl
        dec     hl
.ends:  call    same_text
        ret     z
        call    .over
        jr      nz,.ends
.no:    or      1
        ret
.over:  ld      a,(ix)                      ; IX past this name; NZ if another follows
        inc     ix
        or      a
        jr      nz,.over
        ld      a,(ix)
        or      a
        ret

; ---- STATE.TXT, at the end of U's update

; As update() ends: STATE.TXT (or STATE.OLD, read_replaced) read; read_state's State() if it is not one; its ready
; cleared, seen the larger of its own and the announcement's seq (upd_u1's, after `NXC update 1`, `seq `); written by
; replace().
ap_state:
        ld      hl,s_ap_state
        call    ap_read_state
        jr      nc,.read
        ld      hl,s_ap_state_old
        call    ap_read_state
        jr      c,.first
.read:  ld      hl,AP_BUF
        ld      de,pat_state
        call    ap_match
        jr      nz,.first
        ld      de,pat_none
        ld      a,(hl)
        cp      '-'
        jr      z,.ready
        ld      de,pat_ready
.ready: call    ap_match
        jr      nz,.first
        ld      de,(ap_end_at)
        or      a
        sbc     hl,de
        jr      nz,.first
        ld      hl,AP_BUF + 25
        ld      de,AP_BUF + 45
        ld      bc,AP_BUF + 63
        jr      .got
.first: ld      hl,s_ap_seen0
        ld      de,s_ap_day0
        ld      bc,s_ap_opens0
.got:   ld      (ap_seen_at),hl
        ld      (ap_day_at),de
        ld      (ap_opens_at),bc
        ld      hl,AP_SEQ                   ; the announcement's seq, if it is 14 digits and larger
        ld      b,14
.dig:   call    ap_digit
        jr      c,.made
        inc     hl
        djnz    .dig
        ld      hl,(ap_seen_at)
        ld      de,AP_SEQ
        ld      b,14
.cmp:   ld      a,(de)
        cp      (hl)
        jr      c,.made
        jr      nz,.larger
        inc     hl
        inc     de
        djnz    .cmp
        jr      .made
.larger:
        ld      hl,AP_SEQ
        ld      (ap_seen_at),hl
.made:  ld      hl,s_ap_state_head          ; the new state, at AP_OUT
        ld      de,AP_OUT
        call    copy_text
        ld      hl,(ap_seen_at)
        ld      bc,14
        ldir
        ld      hl,s_ap_day
        call    copy_text
        ld      hl,(ap_day_at)
        ld      bc,10
        ldir
        ld      hl,s_ap_opens
        call    copy_text
        ld      hl,(ap_opens_at)            ; opens as a number: its leading zeros off, but the last
.zero:  ld      a,(hl)
        cp      '0'
        jr      nz,.digits
        inc     hl
        call    ap_digit
        jr      nc,.zero
        dec     hl
.digits:
        call    ap_digit
        jr      c,.tail
        ld      (de),a
        inc     de
        inc     hl
        jr      .digits
.tail:  ld      hl,s_ap_ready
        call    copy_text
        ld      hl,-AP_OUT
        add     hl,de
        ld      (ap_out_len),hl
        ld      hl,s_ap_state_new           ; replace(): STATE.NEW written,
        call    ap_name_full
        call    ap_unlink_if
        call    ap_create
        jp      c,ap_card
        ld      a,(ap_h_dst)
        ld      hl,AP_OUT
        ld      bc,(ap_out_len)
        call    ap_write
        jp      c,ap_card
        call    ap_close_dst
        ld      hl,s_ap_state_old           ; STATE.OLD deleted,
        call    ap_unlink_full
        ld      hl,s_ap_state_old + 10      ; STATE.TXT renamed STATE.OLD,
        ld      de,AP_NAME2
        call    copy_text
        ld      hl,s_ap_state
        call    ap_name_full
        call    ap_stat
        jr      nz,.in
        call    ap_rename
        jp      c,ap_card
.in:    ld      hl,s_ap_state + 10          ; STATE.NEW renamed STATE.TXT,
        ld      de,AP_NAME2
        call    copy_text
        ld      hl,s_ap_state_new
        call    ap_name_full
        call    ap_rename
        jp      c,ap_card
        ld      hl,s_ap_state_old           ; STATE.OLD deleted
        jp      ap_unlink_full

; HL: a name in full. Its first 511 bytes at AP_BUF, 0-ended, ap_end_at after them (a longer file is not a state).
; Carry if it is not there.
ap_read_state:
        call    ap_name_full
        call    ap_open_read
        ret     c
        ld      (ap_h_src),a
        ld      hl,AP_BUF
        ld      bc,512
        call    read_to
        jp      c,ap_card
        ld      hl,AP_BUF
        add     hl,bc
        ld      (hl),0
        ld      a,b                         ; (512: past what a state can be)
        cp      2
        jr      c,.end
        inc     hl
.end:   ld      (ap_end_at),hl
        ld      hl,ap_h_src
        call    close_at
        or      a
        ret

; ---- names and files

; HL: a name in full, to NAMEBUF.
ap_name_full:
        ld      de,NAMEBUF
        jp      copy_text

; HL: a path from the card's top: c:/ and it, to NAMEBUF.
ap_name_card:
        push    hl
        ld      hl,s_ap_c
        jr      ap_name_in

; HL: a name in c:/nxcupd, in full to NAMEBUF.
ap_name_stage:
        push    hl
        ld      hl,s_ap_stage_in
ap_name_in:
        ld      de,NAMEBUF
        call    copy_text
        pop     hl
        jp      copy_text

; A: 'N' or 'O'. NAMEBUF: c:/ and PATH.NEW or PATH.OLD (temp_name: the leaf's last extension made NEW or OLD, or
; that added). HL: its leaf.
ap_temp:
        push    af
        ld      hl,(ap_path)
        call    ap_name_card
        ld      hl,NAMEBUF
        call    ap_leaf
        push    hl
        ld      de,0                        ; its last '.', if any
.scan:  ld      a,(hl)
        or      a
        jr      z,.end
        cp      '.'
        jr      nz,.on
        ld      d,h
        ld      e,l
.on:    inc     hl
        jr      .scan
.end:   ld      a,d
        or      e
        jr      z,.put
        ex      de,hl
.put:   pop     bc
        pop     af
        ld      (hl),'.'
        inc     hl
        ex      de,hl
        ld      hl,s_ap_new
        cp      'N'
        jr      z,.ext
        ld      hl,s_ap_old
.ext:   call    copy_text
        ld      h,b
        ld      l,c
        ret

; HL: a name. HL: its leaf, after its last '/'.
ap_leaf:
        ld      d,h
        ld      e,l
.c:     ld      a,(hl)
        inc     hl
        or      a
        jr      z,.e
        cp      '/'
        jr      nz,.c
        ld      d,h
        ld      e,l
        jr      .c
.e:     ex      de,hl
        ret

; NAMEBUF made ready for NextZXOS (at: its folder the current one, HL and IX on what is left of it). Carry if its
; folder is not there.
ap_at:
        ld      hl,NAMEBUF
        jp      at

; NAMEBUF: Z if a file of that name is there (F_STAT; a folder is not).
ap_stat:
        call    ap_at
        jr      c,.no
        ld      a,'*'
        ld      de,AP_STATBUF
        rst     $08
        db      AP_F_STAT
        jr      c,.no
        ld      a,(AP_STATBUF + 2)
        and     $10
        ret
.no:    or      1
        ret

; HL: a name in full. Deleted if it is there.
ap_unlink_full:
        call    ap_name_full
; NAMEBUF's file deleted if it is there (E_CARD if the card will not).
ap_unlink_if:
        call    ap_stat
        ret     nz
        call    ap_at
        ld      a,'*'
        rst     $08
        db      AP_F_UNLINK
        jp      c,ap_card
        ret

; NAMEBUF renamed AP_NAME2 (a name in the same folder). Carry if it cannot be.
ap_rename:
        call    ap_at
        ret     c
        ld      de,AP_NAME2
        ld      a,'*'
        rst     $08
        db      AP_F_RENAME
        ret

; NAMEBUF opened to read. A: its handle; carry if it cannot be.
ap_open_read:
        call    ap_at
        ret     c
        ld      a,'*'
        ld      b,MODE_READ
        rst     $08
        db      F_OPEN
        ret

; NAMEBUF made again, empty, as ap_h_dst. Carry if it cannot be.
ap_create:
        call    ap_at
        ret     c
        ld      a,'*'
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        ret     c
        ld      (ap_h_dst),a
        ret

; c:/nxcupd/SRC as ap_h_src (E_CARD if it is not there).
ap_open_src:
        ld      hl,(ap_src)
        call    ap_name_stage
        call    ap_open_read
        jp      c,ap_card
        ld      (ap_h_src),a
        ret

; BC bytes at HL to handle A. Carry if not all of them were written.
ap_write:
        push    hl
        pop     ix
        push    bc
        rst     $08
        db      F_WRITE
        pop     hl
        ret     c
        sbc     hl,bc
        ret     z
        scf
        ret

; ---- texts

s_ap_c:         db      "c:/", 0
s_ap_stage_in:  db      "c:/nxcupd/", 0
s_ap_stage:     db      "c:/nxcupd", 0
s_ap_plan:      db      "c:/nxcupd/PLAN.TXT", 0
s_ap_plan_new:  db      "c:/nxcupd/PLAN.NEW", 0
s_ap_done:      db      "c:/nxcupd/DONE.TXT", 0
s_ap_state:     db      "c:/nxcupd/STATE.TXT", 0
s_ap_state_new: db      "c:/nxcupd/STATE.NEW", 0
s_ap_state_old: db      "c:/nxcupd/STATE.OLD", 0
s_ap_nxc_old:   db      "c:/dot/NXC.OLD", 0
s_ap_launcher:  db      "dot/NXC", 0
s_ap_new:       db      "NEW", 0
s_ap_old:       db      "OLD", 0
s_ap_end:       db      "end", 0
s_ap_staged:    db      "DONE.TXT", 0, "PLAN.NEW", 0, "FILES.TXT", 0, "KNOWN.TXT", 0, 0
                db      ".OBJ", 0, ".PRT", 0, ".STG", 0, 0
s_ap_state_head: db     "NXC update state 1", 13, 10, "seen ", 0
s_ap_day:       db      13, 10, "day ", 0
s_ap_opens:     db      13, 10, "opens ", 0
s_ap_ready:     db      13, 10, "ready -", 13, 10, 0
s_ap_seen0:     db      "00000000000000"
s_ap_day0:      db      "0000-00-00"
s_ap_opens0:    db      "0", 13
pat_plan:       db      "NXC plan 1 ", PD, PD, PD, PD, "-", PD, PD, "-", PD, PD, " "
                db      PH, PH, PH, PH, PH, PH, PH, 0
pat_state:      db      "NXC update state 1", 13, 10, "seen "
                db      PD, PD, PD, PD, PD, PD, PD, PD, PD, PD, PD, PD, PD, PD, 13, 10
                db      "day ", PD, PD, PD, PD, "-", PD, PD, "-", PD, PD, 13, 10
                db      "opens ", PDS, 13, 10, "ready ", 0
pat_none:       db      "-", 13, 10, 0
pat_ready:      db      PD, PD, PD, PD, "-", PD, PD, "-", PD, PD, " ", PH, PH, PH, PH, PH, PH, PH, " "
                db      PDS, " ", PB, " ", PB, " ", PDS, " ", PDS, 13, 10, 0

; ---- variables and buffers

ap_zero:        dd      0
ap_sp:          dw      0
ap_h_plan:      db      0
ap_h_src:       db      0
ap_h_dst:       db      0
ap_h_dir:       db      0
ap_pp:          dw      0                   ; the plan's next byte in AP_PBUF,
ap_pn:          dw      0                   ; and how many are left there
ap_i:           dw      0                   ; steps
ap_done:        dw      0                   ; DONE.TXT's count
ap_src:         dw      0                   ; the step's source
ap_path:        dw      0                   ; and path, in AP_LINE
ap_put:         dw      0
ap_more:        db      0
ap_tick:        db      0
ap_len:         ds      4
ap_len2:        ds      4
ap_seen_at:     dw      0
ap_day_at:      dw      0
ap_opens_at:    dw      0
ap_end_at:      dw      0
ap_out_len:     dw      0
AP_STATBUF:     ds      16
AP_LINE:        ds      AP_LINE_MAX + 1
AP_PBUF:        ds      AP_PBUF_SIZE
AP_DIRENT       equ     AP_PBUF             ; (the plan is closed when the folder is read)
        ASSERT  AP_PBUF_SIZE >= DIR_SIZE
AP_BUF:         ds      AP_PIECE
AP_OUT          equ     AP_BUF + 1024       ; STATE.TXT made, while AP_BUF holds it read
apply_end:
        ASSERT  apply_end <= AP_TAG_AT, "the APPLY part is full"
        ds      AP_TAG_AT - $, 0
        db      "NXA1"
