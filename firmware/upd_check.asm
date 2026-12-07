; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 6 of nxc.asm: CHECK, the update's check (spec/UPDATE-PROTOCOL.md, "The daily check"; spec/UPDATE-PARTS.md).
; Slot A: runs at 0x6000 in a page of its own, on the task's stack, as the task's first part. tools/nxc_update_ref.py's
; check() is the reference: the card must end byte for byte as it leaves it.
;
; 1. STATE.TXT (or STATE.OLD) read. In the background, not due: with no clock one more open counted; the banner from
;    its ready line.
; 2. The record, c:/nxc/INSTALLED.TXT, into a table in the data pages: each file's path (in lower case) as a 32-bit
;    hash, its CRC XOR its size, the hash of its game's folder, what kind of file it is.
; 3. The Wi-Fi chip (NET), GET /nxc/u1: its form, then U1.TXT, or else the signature (VER1, a frame at a time); its
;    seq against the largest seen.
; 4. Up to date, or a release that needs INSTALL.NEX: said, STATE.TXT written. Otherwise FILES.TXT: the one kept if
;    it is the one signed, else fetched (NET) into FILES.NEW and swapped in; hashed (HASH) and checked line by line as
;    it is read, and counted against the record: games, launcher, loader, clips, bytes.
; 5. STATE.TXT written with the banner's fields.

CK_LINE_MAX     equ 336                     ; a line kept: a file list's is at most 327
CK_IOB_SIZE     equ 1024
REC_MAX         equ 1024                    ; files of the record in the table
REC_SIZE        equ 16                      ; hash, CRC XOR size, folder's hash, flags
RF_SEEN         equ 1                       ; the list has it
RF_CLIP         equ 2
RF_LAUNCHER     equ 4
RF_LOADER       equ 8
LIST_MAX        equ 1024                    ; lines after the list's first
LIST_HASHES     equ $4000                   ; data page 3: the list's paths' hashes (4K),
GAME_HASHES     equ $5000                   ; and the games touched (4K)
U1_SIZE         equ 289
F_FSTAT_        equ $a1
F_UNLINK        equ $ad
F_RENAME        equ $b0
F_MKDIR         equ $aa
M_GETDATE       equ $8e
F_GETFREE       equ $b1

        jp      chk_main                    ; +0: UJ_CHECK_BG, UJ_CHECK, UJ_UPDATE (the check)

chk_main:
        ld      (ck_sp),sp
        xor     a
        ld      (ck_net),a
        ld      (ck_fh),a
        call    today
        call    state_read
        ld      a,(upd_job)
        cp      UJ_UPDATE
        jp      z,upd_main
        ld      a,(upd_job)
        or      a                           ; UJ_CHECK_BG: only if due
        jr      nz,.check
        call    is_due
        jr      c,.check
        ld      a,(td_ok)                   ; not due: with no clock, one more open
        or      a
        jr      nz,.banner
        ld      hl,(st_opens)
        inc     hl
        ld      a,h
        or      l
        jr      z,.capped
        ld      (st_opens),hl
.capped:
        call    state_write
.banner:
        ld      a,(st_ready_on)             ; a banner for a release the card has (INSTALL.NEX since): none
        or      a
        jp      z,ready_result
        call    rec_id_only
        jp      nz,ready_result
        ld      hl,st_rid
        call    is_current_hl
        jp      nz,ready_result
        xor     a
        ld      (st_ready_on),a
        jp      ready_result
.check: ld      hl,s_record                 ; no record: no more (and nothing more read)
        call    file_is
        ld      a,E_NO_RECORD
        jp      nz,ck_fail
        call    upd_need                    ; (behind the list, CHECK came alone)
        jp      c,ck_fail
        call    record_read
        ld      a,(upd_job)                 ; the chip: C 0 background, 1 foreground
        or      a
        ld      c,0
        jr      z,.bg
        inc     c
.bg:    ld      hl,net_open
        call    net_call
        or      a
        jp      nz,ck_fail
        ld      a,1
        ld      (ck_net),a
        call    get_u1
        ld      hl,st_seen                  ; seen: the larger
        ld      de,upd_u1 + 18
        ld      b,14
        call    cmp_text
        jr      nc,.seen
        ld      hl,upd_u1 + 18
        ld      de,st_seen
        ld      bc,14
        ldir
.seen:  call    is_current
        ld      a,E_UP_TO_DATE
        jr      z,.none
        ld      a,(upd_u1 + 151)            ; needs: 01 or less
        cp      '0'
        jr      nz,.needs
        ld      a,(upd_u1 + 152)
        cp      '1' + 1
        jr      c,.files
.needs: ld      a,E_NEEDS
.none:  push    af
        xor     a
        ld      (st_ready_on),a
        jr      .write
.files: call    files_get
        call    summary_ready
        ld      a,E_READY
        push    af
.write: call    day_now
        ld      hl,0
        ld      (st_opens),hl
        call    state_write
        call    net_end
        pop     af
        cp      E_READY
        ret     nz
ready_result:                               ; E_READY with upd_ready filled, or E_OK: no banner
        ld      a,(st_ready_on)
        or      a
        ret     z                           ; (E_OK)
        ld      hl,st_rid
        ld      de,upd_ready
        ld      bc,UR_SIZE
        ldir
        ld      a,E_READY
        ret

; A: what went wrong. Back to the task from any depth: the file closed, the chip let go; STATE.TXT as it was.
ck_fail:
        ld      sp,(ck_sp)
        push    af
        call    d_off
        ld      a,(obj_handle)
        or      a
        jr      z,.outer
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (obj_handle),a
.outer: ld      a,(ck_fh)
        or      a
        jr      z,.net
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
.net:   call    net_end
        pop     af
        ret

net_end:
        ld      a,(ck_net)
        or      a
        ret     z
        xor     a
        ld      (ck_net),a
        ld      hl,net_close
net_call:                                   ; HL: an entry of NET's (C, DE, BC as it takes them)
        ld      a,P_NET
        jp      part_call

;  ---- U: the update (nxc_update_ref.update)

; The check's steps again (no STATE.TXT written until the end), then PLAN works out the plan (PLAN.NEW, RECORD.STG,
; NEWS.STG, OBJS.STG: what to fetch), the room, each object fetched (NET) as NAME.PRT and renamed NAME.OBJ, the plan
; committed (PLAN.NEW renamed PLAN.TXT), APPLY takes it, STATE.TXT's ready cleared and its seen kept.
upd_main:
        call    record_read
        ld      hl,s_loader_card            ; the loader there as .nxcload: else INSTALL.NEX (a card with only the
        call    file_is                     ; old dot/NEXCLASH has a browser.cfg line that calls it)
        ld      a,E_NO_LOADER
        jp      nz,ck_fail
        ld      c,1
        ld      hl,net_open
        call    net_call
        or      a
        jp      nz,ck_fail
        ld      a,1
        ld      (ck_net),a
        call    get_u1
        call    is_current
        ld      a,E_UP_TO_DATE
        jp      z,ck_fail
        ld      a,(upd_u1 + 151)
        cp      '0'
        jr      nz,.needs
        ld      a,(upd_u1 + 152)
        cp      '1' + 1
        jr      c,.files
.needs: ld      a,E_NEEDS
        jp      ck_fail
.files: call    files_get
        ld      a,UP_PLAN                   ; (for U's page)
        ld      (upd_phase),a
        ld      a,P_PLAN                    ; the plan
        ld      hl,SLOT_A
        call    part_call
        or      a
        jp      nz,ck_fail
        call    room
        call    stage_dir
        ld      a,UP_FETCH
        ld      (upd_phase),a
        xor     a                           ; each object
        ld      hl,s_objs
        ld      de,obj_line
        call    lines
        ld      a,E_CARD
        jp      c,ck_fail
        call    net_end
        call    d_off
        call    library_guard
        ld      a,E_CARD
        jp      c,ck_fail
        call    state_read                  ; STATE.TXT before the commit: seen kept (the larger), ready cleared,
        ld      hl,st_seen                  ; so no cut after it leaves a banner for what is on the card
        ld      de,upd_u1 + 18
        ld      b,14
        call    cmp_text
        jr      nc,.seen
        ld      hl,upd_u1 + 18
        ld      de,st_seen
        ld      bc,14
        ldir
.seen:  xor     a
        ld      (st_ready_on),a
        call    state_write
        ld      hl,s_done                   ; the commit
        call    unlink
        ld      hl,s_plan_new
        ld      de,s_plan_txt
        call    rename
        ld      a,E_CARD
        jp      c,ck_fail
        ld      a,UP_APPLY
        ld      (upd_phase),a
        ld      a,P_APPLY                   ; the apply
        ld      hl,SLOT_A + 3
        call    part_call
        or      a
        jp      nz,ck_fail
        ld      a,E_UPDATED
        ret

; Z if the file HL names is there.
file_is:
        call    open_r
        jr      c,.no
        rst     $08
        db      F_CLOSE
        jr      c,.error
        xor     a
        ret
.no:    cp      17
        jr      z,.absent
        cp      5
        jr      nz,.error
.absent:or      1
        ret
.error: ld      a,E_CARD
        jp      ck_fail

; The card's room: free, the bytes still to fetch, the bytes the steps write and 128K more; E_FULL if not.
room:   call    d_off
        ld      hl,rm_need
        ld      de,upd_staged
        call    set32_from
        ld      a,(library_root)
        cp      'c'
        ld      de,upd_written
        jr      z,.boot
        ld      de,upd_system_written
.boot:  ld      hl,rm_need
        call    add32_
        ld      a,('C'-'A')*8+1
        call    .check
        ld      a,(library_root)
        cp      'c'
        ret     z
        ld      hl,rm_need
        ld      de,upd_written
        call    set32_from
        ld      hl,rm_need
        ld      de,upd_system_written
        call    sub32_
        ld      a,(library_root)
        sub     'a'
        rlca
        rlca
        rlca
        or      1
.check:
        rst     $08
        db      F_GETFREE
        ld      a,E_CARD
        jp      c,ck_fail
        ld      a,b                         ; 512-byte blocks: 4 GB or more is room enough
        or      a
        ret     nz
        ld      a,c
        and     $80
        ret     nz
        ld      h,c                         ; bytes: blocks x 512, into rm_free
        ld      l,d
        ld      a,e
        sla     a
        rl      l
        rl      h
        ld      (rm_free + 1),a
        ld      (rm_free + 2),hl
        xor     a
        ld      (rm_free),a
        ld      hl,rm_need
        ld      de,s_128k
        call    add32_
        ld      hl,rm_need                  ; need - free: none left, room
        ld      de,rm_free
        call    sub32_
        ret     c
        ld      hl,rm_need                  ; (as much free as needed: room)
        call    is_zero32_
        ret     z
        ld      b,10                        ; K = (need - free) / 1024 + 1
        ld      hl,(rm_need + 2)
        ld      de,(rm_need)
.sh:    srl     h
        rr      l
        rr      d
        rr      e
        djnz    .sh
        inc     de
        ld      a,d
        or      e
        jr      nz,.nc
        inc     hl
.nc:    ld      (upd_num),de
        ld      (upd_num + 2),hl
        ld      a,E_FULL
        jp      ck_fail

; A line of OBJS.STG: "HASH SIZE PATH", an object the plan needs. Fetched unless NAME.OBJ is there already.
obj_line:
        ld      a,(ck_over)
        or      a
        jp      nz,.bad
        ld      hl,LINEB
        ld      de,upd_hash
        ld      b,32
.h:     push    bc
        call    hex_byte
        pop     bc
        ld      (de),a
        inc     de
        djnz    .h
        inc     hl                          ; (a space)
        call    number32
        jp      nz,.bad
        ld      (upd_size),de
        ld      (upd_size + 2),bc
        inc     hl
        ld      (e_path),hl
        ld      de,upd_url                  ; /nxc/o/ and the hash's first 16 digits
        ld      hl,s_obj_url
        call    copy0
        ld      hl,LINEB
        ld      bc,16
        ldir
        xor     a
        ld      (de),a
        ld      de,NAMEW3                   ; c:/nxcupd/ and its first 8, in capitals
        ld      hl,s_stage_slash
        call    copy0
        ld      hl,LINEB
        ld      b,8
.n:     ld      a,(hl)
        cp      'a'
        jr      c,.d
        sub     $20
.d:     ld      (de),a
        inc     hl
        inc     de
        djnz    .n
        ld      (ow_ext),de
        ld      hl,s_obj
        call    copyz
        ld      hl,NAMEW3                   ; there already: done (and not counted: upd_staged has it not)
        call    open_r
        jr      nc,.cached
        cp      5
        ld      a,E_CARD
        jp      nz,ck_fail
        jr      .missing
.cached:call    verify_cached
        ret     z
        ld      hl,NAMEW3
        call    unlink
        ld      a,E_CARD
        jp      c,ck_fail
        ld      hl,(e_path)
        ld      de,upd_name
        ld      bc,63
        call    copy_max
        ld      a,E_WRONG_COPY
        jp      ck_fail                     ; retry recalculates free space before downloading
.missing:
        ld      hl,upd_size                 ; nothing in it: made empty
        call    is_zero32_
        jr      nz,.fetch
        ld      hl,NAMEW3
        call    esx_name
        ld      a,'*'
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        jr      c,.io
        rst     $08
        db      F_CLOSE
        jr      c,.io
        ld      hl,NAMEW3
        call    open_r
        jr      c,.io
        call    verify_cached
        jr      z,.done
        ld      a,E_WRONG_COPY
        jp      ck_fail
.io:    ld      a,E_CARD
        jp      ck_fail
.fetch: ld      de,(ow_ext)                 ; NAME.PRT, for NET
        ld      hl,s_prt
        call    copyz
        ld      hl,NAMEW3
        ld      de,upd_file
        call    copyz
        ld      hl,net_fetch
        call    net_call
        cp      E_WRONG_COPY
        jr      nz,.got
        push    af                          ; its name: the path's last
        ld      hl,(e_path)
        ld      d,h
        ld      e,l
.last:  ld      a,(hl)
        inc     hl
        or      a
        jr      z,.named
        cp      '/'
        jr      nz,.last
        ld      d,h
        ld      e,l
        jr      .last
.named: ex      de,hl
        ld      de,upd_name
        ld      bc,63
        call    copy_max
        pop     af
.got:   or      a
        jp      nz,ck_fail
        ld      de,NAMEW2                   ; NAME.PRT (kept in NAMEW2) renamed NAME.OBJ (NAMEW3 made so again)
        ld      hl,NAMEW3
        call    copyz
        ld      de,(ow_ext)
        ld      hl,s_obj
        call    copyz
        ld      hl,NAMEW2
        ld      de,NAMEW3
        call    rename
        ld      a,E_CARD
        jp      c,ck_fail
.done:  ld      hl,0                        ; (what came of it is in upd_done now)
        ld      (upd_got),hl
        ld      (upd_got + 2),hl
        ld      hl,upd_done
        ld      de,upd_size
        jp      add32_
.bad:   ld      a,E_PLAN
        jp      ck_fail

; A is an existing .OBJ handle. Z only if size and digest both match.
verify_cached:
        ld      (obj_handle),a
        ld      hl,SBUF
        push    hl
        pop     ix
        rst     $08
        db      F_FSTAT_
        jr      c,.io
        ld      hl,SBUF+7
        ld      de,upd_size
        ld      b,4
        call    cmp_text
        jr      nz,.close
        ld      a,P_HASH
        ld      hl,h_init
        call    lib_call
.read:  call    yield
        call    d_off
        ld      a,(obj_handle)
        ld      hl,SBUF
        push    hl
        pop     ix
        ld      bc,256
        rst     $08
        db      F_READ
        jr      c,.io
        ld      a,b
        or      c
        jr      z,.digest
        ld      hl,SBUF
        call    hash_buffer
        jr      .read
.digest:ld      de,ck_digest
        ld      a,P_HASH
        ld      hl,h_final
        call    lib_call
        ld      hl,ck_digest
        ld      de,upd_hash
        ld      b,32
        call    cmp_text
.close: push    af
        call    d_off
        ld      a,(obj_handle)
        rst     $08
        db      F_CLOSE
        ld      a,0
        ld      (obj_handle),a
        jp      c,.error
        pop     af
        ret
.io:
.error: ld      a,E_CARD
        jp      ck_fail
obj_handle: db 0

; HL's text to DE, at most BC characters, and a 0.
copy_max:
        ld      a,(hl)
        or      a
        jr      z,.end
        ld      (de),a
        inc     hl
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,copy_max
.end:   xor     a
        ld      (de),a
        ret

; HL, DE: 32-bit numbers. HL's = DE's.
set32_from:
        ex      de,hl
        ld      bc,4
        ldir
        ret

; HL's 32 bits less DE's, into HL's; carry if DE's was larger.
sub32_: ld      b,4
        or      a
.c:     ld      a,(de)
        ld      c,a
        ld      a,(hl)
        sbc     a,c
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .c
        ret

; Z if the 32 bits at HL are 0.
is_zero32_:
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        ret

; ---- the clock

; td_ok and td_text: today, if M_GETDATE answers with a year 2026 to 2099.
today:  xor     a
        ld      (td_ok),a
        call    d_off
        rst     $08
        db      M_GETDATE
        ret     c
        ld      a,b                         ; year since 1980 in B's top 7 bits
        srl     a
        cp      2026 - 1980
        ret     c
        cp      2099 - 1980 + 1
        ret     nc
        push    bc
        ld      l,a
        ld      h,0
        ld      de,1980
        add     hl,de
        ld      de,td_text
        ld      b,4
        call    dec_fixed
        ld      a,'-'
        ld      (de),a
        inc     de
        pop     bc
        push    bc
        ld      a,c                         ; month: bits 8 to 5
        rlca
        rlca
        rlca
        and     7
        ld      l,a
        ld      a,b
        and     1
        rlca
        rlca
        rlca
        or      l
        ld      l,a
        ld      h,0
        ld      b,2
        call    dec_fixed
        ld      a,'-'
        ld      (de),a
        inc     de
        pop     bc
        ld      a,c
        and     31
        ld      l,a
        ld      h,0
        ld      b,2
        call    dec_fixed
        ld      a,1
        ld      (td_ok),a
        ret

; Is the check due? Carry if so: a card with no STATE.TXT; with the clock, a day not today's; with none, the 4th open.
is_due: ld      a,(st_fresh)
        or      a
        scf
        ret     nz
        ld      a,(td_ok)
        or      a
        jr      z,.opens
        ld      hl,st_day
        ld      de,td_text
        ld      b,10
.c:     ld      a,(de)
        cp      (hl)
        scf
        ret     nz
        inc     hl
        inc     de
        djnz    .c
        or      a
        ret
.opens: ld      hl,(st_opens)               ; opens + 1 >= 4
        inc     hl
        ld      de,4
        or      a
        sbc     hl,de
        ccf
        ret

; st_day: today, or 0000-00-00 with no clock.
day_now:
        ld      hl,td_text
        ld      a,(td_ok)
        or      a
        jr      nz,.set
        ld      hl,s_no_day
.set:   ld      de,st_day
        ld      bc,10
        ldir
        ret

; ---- STATE.TXT

; st_*: from c:/nxcupd/STATE.TXT, or STATE.OLD (a cut between its renames); st_fresh if neither is there. One that
; is not of the form gives the state of a card that has none, but not fresh.
state_read:
        ld      hl,s_state_zero             ; the state of nothing
        ld      de,st_seen
        ld      bc,14
        ldir
        ld      hl,s_no_day
        ld      de,st_day
        ld      bc,10
        ldir
        ld      hl,0
        ld      (st_opens),hl
        xor     a
        ld      (st_ready_on),a
        ld      (st_fresh),a
        ld      hl,s_state
        call    read_replaced
        jr      nc,.got
        ld      a,1
        ld      (st_fresh),a
        ret
.got:   ld      hl,SBUF                     ; BC: its length, in SBUF
        add     hl,bc
        ld      (hl),0
        ld      hl,SBUF
        ld      de,sh_state1
        call    shape_part
        ret     nz
        push    hl
        ld      hl,SBUF + 20 + 5            ; seen
        ld      de,st_seen
        ld      bc,14
        ldir
        ld      hl,SBUF + 20 + 21 + 4       ; day
        ld      de,st_day
        ld      bc,10
        ldir
        pop     hl
        call    number32                    ; opens (65,535 at most)
        ret     nz
        ld      a,b
        or      c
        jr      z,.small
        ld      de,$ffff
.small: ld      (st_opens),de
        ld      de,sh_ready
        call    lit
        ret     nz
        ld      a,(hl)
        cp      '-'
        jr      nz,.ready
        inc     hl
        ld      de,s_crlf
        call    lit
        ret     nz
        ld      a,(hl)
        or      a
        ret     nz
        jr      .ok
.ready: push    hl
        ld      de,sh_id
        call    shape_part
        pop     de                          ; DE: the id's start
        ret     nz
        push    hl
        ex      de,hl
        ld      de,st_rid_tmp
        ld      bc,18
        ldir
        pop     hl
        call    sp_number                   ; games
        ret     nz
        ld      (st_tmp + 0),de
        call    sp_bit                      ; launcher
        ret     nz
        ld      (st_tmp + 2),a
        call    sp_bit                      ; loader
        ret     nz
        ld      (st_tmp + 3),a
        call    sp_number                   ; clips
        ret     nz
        ld      (st_tmp + 4),de
        call    sp_number                   ; bytes
        ret     nz
        ld      (st_tmp + 6),de
        ld      (st_tmp + 8),bc
        ld      de,s_crlf
        call    lit
        ret     nz
        ld      a,(hl)
        or      a
        ret     nz
        ld      hl,st_rid_tmp               ; all of it right: kept
        ld      de,st_rid
        ld      bc,18
        ldir
        ld      hl,(st_tmp + 0)
        ld      (st_games),hl
        ld      a,(st_tmp + 2)
        ld      (st_launcher),a
        ld      a,(st_tmp + 3)
        ld      (st_loader),a
        ld      hl,(st_tmp + 4)
        ld      (st_clips),hl
        ld      hl,(st_tmp + 6)
        ld      (st_bytes),hl
        ld      hl,(st_tmp + 8)
        ld      (st_bytes + 2),hl
        ld      a,1
        ld      (st_ready_on),a
.ok:    ret

; HL at " N": DEBC its value, HL after it; NZ if not a space and a digit.
sp_number:
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        call    number32
        ret
; HL at " 0" or " 1": A 0 or 1; NZ if not.
sp_bit: ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        ld      a,(hl)
        inc     hl
        sub     '0'
        cp      2
        jr      nc,.no
        cp      a                           ; Z, A kept
        ret
.no:    or      1
        ret

; STATE.TXT from st_*, written whole and swapped in; c:/nxcupd made first if it is not there.
state_write:
        ld      de,SBUF
        ld      hl,sh_state_head            ; NXC update state 1, seen
        call    copy0
        ld      hl,st_seen
        ld      bc,14
        ldir
        ld      hl,s_day                    ; day
        call    copy0
        ld      hl,st_day
        ld      bc,10
        ldir
        ld      hl,s_opens                  ; opens
        call    copy0
        push    de
        pop     ix
        ld      bc,(st_opens)
        ld      de,0
        call    dec32_at_ix
        push    ix
        pop     de
        ld      hl,s_ready                  ; ready
        call    copy0
        ld      a,(st_ready_on)
        or      a
        jr      nz,.fields
        ld      a,'-'
        ld      (de),a
        inc     de
        jr      .end
.fields:
        ld      hl,st_rid
        ld      bc,18
        ldir
        push    de
        pop     ix
        ld      hl,(st_games)
        call    .num16
        ld      a,(st_launcher)
        call    .bit
        ld      a,(st_loader)
        call    .bit
        ld      hl,(st_clips)
        call    .num16
        ld      (ix+0),' '
        inc     ix
        ld      bc,(st_bytes)
        ld      de,(st_bytes + 2)
        call    dec32_at_ix
        push    ix
        pop     de
.end:   ld      hl,s_crlf
        call    copy0
        ld      hl,-SBUF
        add     hl,de
        ld      b,h
        ld      c,l
        ld      hl,s_state
        jp      replace
.num16: ld      (ix+0),' '
        inc     ix
        ld      b,h
        ld      c,l
        ld      de,0
        jp      dec32_at_ix
.bit:   ld      (ix+0),' '
        add     a,'0'
        ld      (ix+1),a
        inc     ix
        inc     ix
        ret

; ---- the record

; rec_id: the record's release from its first line alone (40 bytes read). Z if it is a record's first line.
rec_id_only:
        ld      hl,s_record
        call    open_r
        jr      c,.no
        ld      (ck_fh),a
        ld      hl,SBUF
        push    hl
        pop     ix
        ld      bc,40
        rst     $08
        db      F_READ
        push    bc
        ld      a,(ck_fh)
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
        pop     bc
        ld      hl,SBUF                     ; its first line ends at 32: CR, LF or the file's end
        add     hl,bc
        ld      (hl),0
        ld      a,(SBUF + 32)
        cp      13
        jr      z,.end
        cp      10
        jr      nz,.whole
.end:   xor     a
        ld      (SBUF + 32),a
.whole: ld      hl,SBUF
        ld      de,s_installed
        call    lit
        ret     nz
        push    hl
        ld      de,sh_id
        call    shape
        pop     hl
        ret     nz
        ld      de,rec_id
        ld      bc,18
        ldir
        xor     a
        ret
.no:    or      1
        ret

; c:/nxc/INSTALLED.TXT into the table; rec_id its release. E_NO_RECORD (back to the task) if it is not one.
record_read:
        xor     a
        ld      (rec_state),a
        ld      hl,0
        ld      (rec_n),hl
        xor     a
        ld      hl,s_record
        ld      de,record_line
        call    lines
        jr      c,.no
        ld      a,(rec_state)
        cp      1
        ret     z
.no:    ld      a,E_NO_RECORD
        jp      ck_fail

; A line of the record (LINEB, ck_len): its first "NXC installed DATE SHORT"; the others "crc size path" into the
; table, the first of a path only.
record_line:
        ld      a,(rec_state)               ; 0 the first line next, 1 a record, 2 not one
        cp      1
        jr      z,.file
        ret     nc
        ld      a,2
        ld      (rec_state),a
        ld      a,(ck_over)
        or      a
        ret     nz
        ld      hl,LINEB
        ld      de,s_installed
        call    lit
        ret     nz
        push    hl
        ld      de,sh_id
        call    shape
        pop     hl
        ret     nz
        ld      de,rec_id
        ld      bc,18
        ldir
        ld      a,1
        ld      (rec_state),a
        ret
.file:  ld      a,(ck_over)                 ; too long: not taken (no path is)
        or      a
        ret     nz
        ld      hl,LINEB                    ; 8 lower-case hex digits, the CRC
        call    hex32
        ret     nz
        call    crc_take
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        ld      a,(hl)
        call    is_dig
        ret     nc
        call    number32                    ; the size
        ret     nz
        ld      (e_size),de
        ld      (e_size + 2),bc
        ld      a,(hl)
        cp      ' '
        ret     nz
        inc     hl
        ld      a,(hl)                      ; the path: at least a character
        or      a
        ret     z
        ld      (e_path),hl
        call    path_hash                   ; e_hash
        call    rec_find                    ; the first of a path counts
        ret     z
        ld      hl,(rec_n)
        ld      de,REC_MAX
        or      a
        sbc     hl,de
        ret     nc                          ; (more than the table holds: not counted)
        call    classify                    ; e_folder, e_flags
        ld      hl,(rec_n)
        call    rec_addr
        ex      de,hl
        ld      hl,e_hash
        ld      bc,4
        ldir
        ld      hl,e_crc                    ; CRC XOR size
        ld      ix,e_size
        ld      b,4
.x:     ld      a,(hl)
        xor     (ix+0)
        ld      (de),a
        inc     hl
        inc     ix
        inc     de
        djnz    .x
        ld      hl,e_folder
        ld      bc,5                        ; the folder's hash and the flags
        ldir
        call    d_off
        ld      hl,(rec_n)
        inc     hl
        ld      (rec_n),hl
        ret

; e_path's kind: e_folder, the hash of its game's folder (nxc/FOLDER/NAME, FOLDER not starting with _), 0 if none;
; e_flags: a clip (nxc/_games/show...), the launcher, the loader or its hand-off. Without regard to case.
classify:
        xor     a
        ld      (e_flags),a
        ld      hl,0
        ld      (e_folder),hl
        ld      (e_folder + 2),hl
        ld      hl,(e_path)
        ld      de,s_clips
        call    starts_ci
        jr      nz,.launcher
        ld      a,RF_CLIP
        ld      (e_flags),a
.launcher:
        ld      hl,(e_path)
        ld      de,s_launcher_lc
        call    same_ci
        jr      nz,.loader
        ld      a,RF_LAUNCHER
        ld      (e_flags),a
.loader:
        ld      hl,(e_path)
        ld      de,s_loader_lc
        call    same_ci
        jr      z,.is_loader
        ld      hl,(e_path)
        ld      de,s_handoff_lc
        call    same_ci
        jr      nz,.game
.is_loader:
        ld      a,RF_LOADER
        ld      (e_flags),a
.game:  ld      hl,(e_path)                 ; nxc/, then a folder not starting with _, then a name with no /
        ld      de,s_nxc_slash
        call    starts_ci
        ret     nz
        ld      hl,(e_path)
        ld      bc,4
        add     hl,bc
        ld      a,(hl)
        cp      '_'
        ret     z
        push    hl
.fold:  ld      a,(hl)                      ; the folder's end
        or      a
        jr      z,.not
        cp      '/'
        jr      z,.end
        inc     hl
        jr      .fold
.end:   inc     hl                          ; and no / after it
        push    hl
.leaf:  ld      a,(hl)
        or      a
        jr      z,.leaf_ok
        cp      '/'
        jr      z,.not2
        inc     hl
        jr      .leaf
.not2:  pop     hl
.not:   pop     hl
        ret
.leaf_ok:
        pop     de                          ; after the /
        dec     de
        pop     hl                          ; the folder's start
        ld      a,(de)                      ; hashed to its /
        push    af
        push    de
        xor     a
        ld      (de),a
        call    hash_text                   ; DEHL... into phash
        pop     de
        pop     af
        ld      (de),a
        ld      hl,phash
        ld      de,e_folder
        ld      bc,4
        ldir
        ld      hl,(e_folder)               ; never 0: 0 is none
        ld      a,h
        or      l
        ld      hl,(e_folder + 2)
        or      h
        or      l
        ret     nz
        inc     a
        ld      (e_folder),a
        ret

; e_path's hash, in lower case, to e_hash.
path_hash:
        ld      hl,(e_path)
        call    hash_text
        ld      hl,phash
        ld      de,e_hash
        ld      bc,4
        ldir
        ret

; HL: a text, to its 0. phash: its hash in lower case, h x 33 + each byte from 5381, 32 bits.
hash_text:
        push    hl
        ld      hl,5381
        ld      (phash),hl
        ld      hl,0
        ld      (phash + 2),hl
        pop     hl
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
        ld      hl,(phash)                     ; x 33: x 32, + itself
        ld      de,(phash + 2)
        ld      b,5
.sh:    add     hl,hl
        rl      e
        rl      d
        djnz    .sh
        ld      bc,(phash)
        add     hl,bc
        ex      de,hl
        ld      bc,(phash + 2)
        adc     hl,bc
        ex      de,hl
        pop     af                          ; + the byte
        ld      c,a
        ld      b,0
        add     hl,bc
        jr      nc,.n
        inc     de
.n:     ld      (phash),hl
        ld      (phash + 2),de
        pop     hl
        jr      .c

; HL: an index in the table. Its page mapped at 0x4000, HL its entry.
rec_addr:
        push    de
        ld      a,h                         ; the page: index / 512
        srl     a
        ld      e,a
        ld      d,0
        push    hl
        ld      hl,upd_dpages
        add     hl,de
        ld      a,(hl)
        call    map2
        pop     hl
        ld      a,h                         ; (index mod 512) x 16
        and     1
        ld      h,a
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,$4000
        add     hl,de
        pop     de
        ret

; Z if e_hash is in the table: rec_i its index, HL its entry (its page mapped). From the one after the last found,
; as the list and the record are in the same order.
rec_find:
        ld      hl,(rec_n)
        ld      a,h
        or      l
        jr      z,.none
        ld      (rf_left),hl
        ld      hl,(rec_hint)
.probe: ld      de,(rec_n)                  ; (an index past the end: from the start)
        or      a
        sbc     hl,de
        add     hl,de
        jr      c,.in
        ld      hl,0
.in:    ld      (rec_i),hl
        call    rec_addr
        push    hl
        ld      de,e_hash
        ld      b,4
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.next
        inc     hl
        inc     de
        djnz    .cmp
        pop     hl                          ; found
        push    hl
        ld      hl,(rec_i)
        inc     hl
        ld      (rec_hint),hl
        pop     hl
        xor     a
        ret
.next:  pop     hl
        ld      hl,(rf_left)
        dec     hl
        ld      (rf_left),hl
        ld      a,h
        or      l
        jr      z,.none
        ld      hl,(rec_i)
        inc     hl
        jr      .probe
.none:  call    d_off
        or      1
        ret

; ---- the announcement

; GET /nxc/u1 into upd_u1: its form, then U1.TXT the same, or its signature; its seq not below the largest seen; kept
; as U1.TXT if it is new. Back to the task with the line if not.
get_u1: ld      hl,s_u1_url
        ld      de,upd_url
        call    copyz
        ld      de,upd_u1
        ld      bc,U1_SIZE + 1
        ld      hl,net_get_mem
        call    net_call
        or      a
        jr      z,.got
        cp      E_STATUS                    ; 404: no announcement published yet, "No update available."
        jp      nz,ck_fail
        ld      hl,(upd_status)
        ld      de,404
        or      a
        sbc     hl,de
        ld      a,E_STATUS
        jp      nz,ck_fail
        ld      a,E_NO_UPDATE
        jp      ck_fail
.got:
        ld      hl,U1_SIZE                  ; 289 bytes
        or      a
        sbc     hl,bc
        jp      nz,.false
        xor     a                           ; of the form
        ld      (upd_u1 + U1_SIZE),a
        ld      hl,upd_u1
        ld      de,sh_u1
        call    shape
        jr      nz,.false
        ld      hl,s_u1                     ; the same as U1.TXT: genuine already
        call    read_whole
        jr      c,.verify
        ld      hl,U1_SIZE
        or      a
        sbc     hl,bc
        jr      nz,.verify
        ld      hl,SBUF
        ld      de,upd_u1
        ld      bc,U1_SIZE
.same:  ld      a,(de)
        cpi
        jr      nz,.verify
        inc     de
        jp      pe,.same
        ld      a,1
        ld      (u1_kept),a
        jr      .older
.verify:
        xor     a
        ld      (u1_kept),a
        ld      de,upd_u1
        ld      a,P_VER1
        ld      hl,v_start
        call    lib_call
.step:  call    yield
        call    stop_key
        ld      a,P_VER1
        ld      hl,v_step
        call    lib_call
        cp      V_MORE
        jr      z,.step
        cp      V_GENUINE
        jr      nz,.false
.older: ld      hl,upd_u1 + 18              ; seq below seen: refused
        ld      de,st_seen
        ld      b,14
        call    cmp_text
        ld      a,E_OLDER
        jp      c,ck_fail
        ld      a,(u1_kept)
        or      a
        ret     nz
        call    stage_dir                   ; kept as U1.TXT
        ld      hl,upd_u1
        ld      de,IOB
        ld      bc,U1_SIZE
        ldir
        ld      hl,s_u1_stem
        ld      de,IOB
        ld      bc,U1_SIZE
        jp      replace_from
.false: ld      a,E_NOT_GENUINE
        jp      ck_fail

; Z if the release offered is the card's, or of an earlier date (a card set up from a newer zip).
is_current:
        ld      hl,upd_u1 + 42
is_current_hl:                              ; HL: the release offered
        push    hl
        ld      de,rec_id
        ld      b,18
        call    cmp_text
        pop     hl
        ret     z
        ld      de,rec_id                   ; offered < installed, by date
        ld      b,10
        call    cmp_text
        jr      c,.yes
        or      1
        ret
.yes:   cp      a
        ret

; ---- FILES.TXT

; The list the announcement names: c:/nxcupd/FILES.TXT if it is that one (its length, its hash), else fetched into
; FILES.NEW and swapped in; read through once, hashed, every line checked and counted (cnt_*).
files_get:
        ld      hl,upd_u1 + 68              ; its length: 10 digits, at most 1 MB
        ld      de,s_files_max
        ld      b,10
        call    cmp_text
        jr      c,.size_ok
        jr      z,.size_ok
        ld      a,E_LIST_FORM
        jp      ck_fail
.size_ok:
        ld      hl,upd_u1 + 68
        call    number32
        ld      (upd_size),de
        ld      (upd_size + 2),bc
        ld      hl,upd_u1 + 79              ; its hash
        ld      de,upd_hash
        ld      b,32
.phash:    push    bc
        call    hex_byte
        pop     bc
        ld      (de),a
        inc     de
        djnz    .phash
        call    list_read                   ; the one kept
        ret     z
        call    stage_dir                   ; else from the site
        ld      de,upd_url                  ; /nxc/DATE-SHORT/FILES.TXT
        ld      hl,s_nxc_url
        call    copy0
        ld      hl,upd_u1 + 42
        ld      bc,18
        ldir
        ld      hl,s_files_tail
        call    copyz
        ld      hl,upd_url + 5 + 10
        ld      (hl),'-'
        ld      hl,s_files_new
        ld      de,upd_file
        call    copyz
        ld      hl,net_fetch
        call    net_call
        cp      E_WRONG_COPY
        jr      nz,.got
        ld      a,E_LIST_SIGNED
.got:   or      a
        jp      nz,ck_fail
        ld      hl,s_files                  ; FILES.NEW in place of FILES.TXT
        call    swap_new
        call    list_read
        ret     z
        ld      a,E_LIST_SIGNED             ; (changed on the card since)
        jp      ck_fail

; c:/nxcupd/FILES.TXT read: Z if it is the one signed, its lines checked (E_LIST_FORM back to the task if one is
; not right) and counted. NZ if it is not there, or another.
list_read:
        ld      hl,s_files_txt
        call    open_r
        jr      nc,.open
        or      1                           ; not there: NZ
        ret
.open:
        ld      (ck_fh),a
        ld      hl,SBUF                     ; its length first
        push    hl
        pop     ix
        rst     $08
        db      F_FSTAT_
        jr      c,.not
        ld      hl,SBUF + 7
        ld      de,upd_size
        ld      b,4
.len:   ld      a,(de)
        cp      (hl)
        jr      nz,.not
        inc     hl
        inc     de
        djnz    .len
        call    d_off                       ; the one signed by its length: read through
        ld      a,(ck_fh)
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
        call    count_start
        ld      a,P_HASH
        ld      hl,h_init
        call    lib_call
        ld      a,1
        ld      (ln_hash),a
        xor     a
        ld      hl,s_files_txt
        ld      de,list_line
        call    lines
        xor     a
        ld      (ln_hash),a
        ld      de,ck_digest
        ld      a,P_HASH
        ld      hl,h_final
        call    lib_call
        ld      hl,ck_digest
        ld      de,upd_hash
        ld      b,32
.h:     ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .h
        ld      a,(ls_bad)                  ; the signed one: its lines must be right
        or      a
        ld      a,E_LIST_FORM
        jp      nz,ck_fail
        ld      a,(ls_n)                    ; and there must be its first line
        or      a
        ld      a,E_LIST_FORM
        jp      z,ck_fail
        call    count_gone
        xor     a
        ret
.not:   call    d_off
        ld      a,(ck_fh)
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
        or      1
        ret

; The counts begun: nothing touched, the record's files not seen.
count_start:
        xor     a
        ld      (ls_bad),a
        ld      (ls_n),a
        ld      (cnt_launcher),a
        ld      (cnt_loader),a
        ld      hl,0
        ld      (ls_lines),hl
        ld      (cnt_games),hl
        ld      (cnt_clips),hl
        ld      (cnt_bytes),hl
        ld      (cnt_bytes + 2),hl
        ld      (rec_hint),hl
        ld      hl,0                        ; the record's: not seen
.e:     ld      de,(rec_n)
        or      a
        sbc     hl,de
        add     hl,de
        jr      nc,.done
        push    hl
        call    rec_addr
        ld      de,12
        add     hl,de
        res     0,(hl)                      ; RF_SEEN
        pop     hl
        inc     hl
        jr      .e
.done:  jp      d_off

; A line of FILES.TXT: the first "NXC files 1 DATE SHORT" of the release; each other "HASH CRC SIZE KIND PATH"
; checked as nxc_update_ref.parse_files checks it, and a card file counted against the record.
list_line:
        ld      a,(ls_bad)
        or      a
        ret     nz
        ld      a,(ck_over)
        or      a
        jp      nz,ls_bad_line
        ld      a,(ls_n)
        or      a
        jr      nz,.row
        inc     a
        ld      (ls_n),a
        ld      hl,LINEB                    ; the first line
        ld      de,s_files_head
        call    lit
        jp      nz,ls_bad_line
        ld      de,upd_u1 + 42
        ld      b,18
.id:    ld      a,(de)
        cp      (hl)
        jp      nz,ls_bad_line
        inc     hl
        inc     de
        djnz    .id
        ld      a,(hl)
        or      a
        jp      nz,ls_bad_line
        ret
.row:   ld      hl,(ls_lines)               ; at most 1,024 after the first
        inc     hl
        ld      (ls_lines),hl
        ld      de,LIST_MAX + 1
        or      a
        sbc     hl,de
        jp      nc,ls_bad_line
        ld      hl,LINEB                    ; HASH: 64 lower-case hex digits, a space
        ld      de,sh_row
        call    shape_part
        jp      nz,ls_bad_line
        ld      (e_crcat),hl
        call    hex32                       ; CRC: 8, a space
        jp      nz,ls_bad_line
        ld      a,(hl)
        cp      ' '
        jp      nz,ls_bad_line
        inc     hl
        ld      a,(hl)                      ; SIZE: 1 to 10 digits, a space
        call    is_dig
        jp      nc,ls_bad_line
        push    hl
        ld      b,0
.digits:
        ld      a,(hl)
        call    is_dig
        jr      nc,.dend
        inc     hl
        inc     b
        jr      .digits
.dend:  pop     hl
        ld      a,b
        cp      11
        jp      nc,ls_bad_line
        call    number32                    ; (beyond 32 bits: no card holds it)
        ld      (e_size),de
        ld      (e_size + 2),bc
        ld      a,(hl)
        cp      ' '
        jp      nz,ls_bad_line
        inc     hl
        ld      a,(hl)                      ; KIND
        ld      (e_kind),a
        cp      'c'
        jr      z,.kind
        cp      'r'
        jp      nz,ls_bad_line
.kind:  inc     hl
        ld      a,(hl)
        cp      ' '
        jp      nz,ls_bad_line
        inc     hl
        ld      (e_path),hl
        call    path_ok
        jp      nz,ls_bad_line
        call    path_hash                   ; one line a path, without regard to case
        call    list_seen
        jp      z,ls_bad_line
        ld      a,(e_kind)
        cp      'c'
        ret     nz
        call    allowed                     ; a card file: under nxc/, or the loader's three
        jp      nz,ls_bad_line
        ld      hl,(e_crcat)                ; its CRC, XOR its size
        call    hex32
        call    crc_take
        call    rec_find
        jr      nz,.changed
        push    hl                          ; seen; changed if its CRC XOR size is another
        ld      de,12
        add     hl,de
        set     0,(hl)
        pop     hl
        ld      de,4
        add     hl,de
        ld      de,e_crc
        ld      ix,e_size
        ld      b,4
.cmp:   ld      a,(de)
        xor     (ix+0)
        cp      (hl)
        jr      nz,.changed_m
        inc     hl
        inc     de
        inc     ix
        djnz    .cmp
        jp      d_off
.changed_m:
        call    d_off
.changed:
        ld      hl,cnt_bytes                ; its bytes to fetch
        ld      de,e_size
        call    add32_
        call    classify
        jp      touched

ls_bad_line:
        ld      a,1
        ld      (ls_bad),a
        jp      d_off

; Z if e_hash was a line's before; added if not. NZ else.
list_seen:
        ld      a,(upd_dpages + 2)
        call    map2
        ld      hl,(ls_lines)               ; (this line's number, from 1)
        dec     hl
        ld      b,h
        ld      c,l
        ld      hl,LIST_HASHES
.c:     ld      a,b
        or      c
        jr      z,.add
        push    hl
        ld      de,e_hash
        ld      a,(de)
        cp      (hl)
        jr      nz,.n
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
        jr      nz,.n
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
        jr      nz,.n
        inc     hl
        inc     de
        ld      a,(de)
        cp      (hl)
.n:     pop     hl
        jr      z,.dup
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        dec     bc
        jr      .c
.add:   ex      de,hl
        ld      hl,e_hash
        ld      bc,4
        ldir
        call    d_off
        or      1
        ret
.dup:   call    d_off
        xor     a
        ret

crc_take:                                   ; hx32 to e_crc
        push    hl
        ld      hl,hx32
        ld      de,e_crc
        ld      bc,4
        ldir
        pop     hl
        ret

; A file new, changed or gone (e_folder, e_flags): its game, the launcher, the loader, a clip.
touched:
        ld      a,(e_flags)
        bit     1,a                         ; RF_CLIP
        jr      z,.l
        ld      hl,(cnt_clips)
        inc     hl
        ld      (cnt_clips),hl
.l:     bit     2,a
        jr      z,.d
        ld      hl,cnt_launcher
        ld      (hl),1
.d:     bit     3,a
        jr      z,.g
        ld      hl,cnt_loader
        ld      (hl),1
.g:     ld      hl,(e_folder)               ; a game's folder, once
        ld      a,h
        or      l
        ld      hl,(e_folder + 2)
        or      h
        or      l
        ret     z
        ld      a,(upd_dpages + 2)
        call    map2
        ld      bc,(cnt_games)
        ld      hl,GAME_HASHES
.c:     ld      a,b
        or      c
        jr      z,.add
        push    hl
        push    bc
        ld      de,e_folder
        ld      b,4
.cmp:   ld      a,(de)
        cp      (hl)
        jr      nz,.n
        inc     hl
        inc     de
        djnz    .cmp
.n:     pop     bc
        pop     hl
        jp      z,d_off
        inc     hl
        inc     hl
        inc     hl
        inc     hl
        dec     bc
        jr      .c
.add:   ld      a,(cnt_games + 1)           ; (at most 1,024: the list's lines)
        cp      high (LIST_MAX)
        jp      nc,d_off
        ex      de,hl
        ld      hl,e_folder
        ld      bc,4
        ldir
        ld      hl,(cnt_games)
        inc     hl
        ld      (cnt_games),hl
        jp      d_off

; The record's files the list does not have: each one gone.
count_gone:
        ld      hl,0
.e:     ld      de,(rec_n)
        or      a
        sbc     hl,de
        add     hl,de
        jp      nc,d_off
        push    hl
        call    rec_addr
        ld      de,8
        add     hl,de
        ld      de,e_folder
        ld      bc,5
        ldir
        call    d_off
        ld      a,(e_flags)
        rra                                 ; RF_SEEN
        call    nc,touched
        pop     hl
        inc     hl
        jr      .e

; The counts as the banner's fields (st_ready_on, st_rid and on).
summary_ready:
        ld      hl,upd_u1 + 42
        ld      de,st_rid
        ld      bc,18
        ldir
        ld      hl,(cnt_games)
        ld      (st_games),hl
        ld      a,(cnt_launcher)
        ld      (st_launcher),a
        ld      a,(cnt_loader)
        ld      (st_loader),a
        ld      hl,(cnt_clips)
        ld      (st_clips),hl
        ld      hl,(cnt_bytes)
        ld      (st_bytes),hl
        ld      hl,(cnt_bytes + 2)
        ld      (st_bytes + 2),hl
        ld      a,1
        ld      (st_ready_on),a
        ret

; Z if the path at e_path is one a list may hold: printable ASCII (the line's form), 1 to 240 characters, no \ : * ?
; " < > |, and each of its names neither empty, . nor .., nor with a space first or last.
path_ok:
        ld      hl,(e_path)
        ld      b,0                         ; its length, to 241
        ld      c,1                         ; at a name's start
.c:     ld      a,(hl)
        or      a
        jr      z,.end
        cp      ' '
        jr      c,.no
        cp      $7f
        jr      nc,.no
        push    hl
        push    bc
        ld      hl,s_bad_chars
        ld      bc,9
        cpir
        pop     bc
        pop     hl
        jr      z,.no
        inc     b
        ld      a,b
        cp      241
        jr      nc,.no
        ld      a,(hl)
        cp      '/'
        jr      nz,.in
        call    .name_end
        jr      nz,.no
        ld      c,1
        inc     hl
        jr      .c
.in:    ld      a,c                         ; a name's first character
        or      a
        jr      z,.next
        ld      (pn_start),hl
        ld      c,0
.next:  inc     hl
        jr      .c
.end:   ld      a,b
        or      a
        jr      z,.no
        call    .name_end
        ret
.no:    or      1
        ret
; HL at the / or 0 after a name (C 1: empty). Z if the name is right.
.name_end:
        ld      a,c
        or      a
        jr      nz,.no                      ; empty
        push    hl
        ld      de,(pn_start)
        or      a
        sbc     hl,de                       ; its length
        ld      a,(de)                      ; not a space first,
        cp      ' '
        jr      z,.nope
        pop     hl
        push    hl
        dec     hl
        ld      a,(hl)                      ; nor last
        cp      ' '
        jr      z,.nope
        pop     hl
        push    hl
        or      a
        sbc     hl,de
        ld      a,h                         ; . and ..
        or      a
        jr      nz,.fine
        ld      a,l
        cp      3
        jr      nc,.fine
        ld      a,(de)
        cp      '.'
        jr      nz,.fine
        ld      a,l
        dec     a
        jr      z,.nope                     ; "."
        inc     de
        ld      a,(de)
        cp      '.'
        jr      z,.nope                     ; ".."
.fine:  pop     hl
        xor     a
        ret
.nope:  pop     hl
        or      1
        ret

; Z if e_path may go on the card: under nxc/ (any case), or exactly one of the loader's three.
allowed:
        ld      hl,(e_path)
        ld      de,s_nxc_slash
        call    starts_ci
        ret     z
        ld      hl,(e_path)
        ld      de,s_loader
        call    same_exact
        ret     z
        ld      hl,(e_path)
        ld      de,s_handoff
        call    same_exact
        ret     z
        ld      hl,(e_path)
        ld      de,s_launcher
        jp      same_exact

; ---- lines of a file

; HL: a name (or with A a handle already open: HL unused); DE: what to call with each line, in LINEB, ck_len long
; (ck_over if it was longer than CK_LINE_MAX). Lines end in LF, a CR at a line's end dropped, as lines_of() in the
; reference. With ln_hash each piece read is hashed too. Carry if the file cannot be opened.
lines:  ld      (ln_call),de
        or      a
        jr      nz,.open
        call    open_r
        ret     c
.open:  ld      (ck_fh),a
        xor     a
        ld      (ck_over),a
        ld      h,a
        ld      l,a
        ld      (ck_len),hl
.chunk: call    yield
        call    d_off
        ld      a,(ck_fh)
        ld      hl,IOB
        push    hl
        pop     ix
        ld      bc,CK_IOB_SIZE
        rst     $08
        db      F_READ
        jr      c,.end
        ld      a,b
        or      c
        jr      z,.end
        ld      (ln_left),bc
        ld      a,(ln_hash)
        or      a
        call    nz,hash_piece
        ld      hl,IOB
.byte:  ld      a,(hl)
        inc     hl
        push    hl
        cp      10
        jr      z,.line
        ld      c,a
        ld      hl,(ck_len)
        ld      de,CK_LINE_MAX
        or      a
        sbc     hl,de
        jr      nc,.over
        add     hl,de
        ld      de,LINEB
        add     hl,de
        ld      (hl),c
        ld      hl,(ck_len)
        inc     hl
        ld      (ck_len),hl
        jr      .on
.over:  ld      a,1
        ld      (ck_over),a
        jr      .on
.line:  call    ln_emit
.on:    pop     hl
        ld      bc,(ln_left)
        dec     bc
        ld      (ln_left),bc
        ld      a,b
        or      c
        jr      nz,.byte
        jr      .chunk
.end:   ld      hl,(ck_len)                 ; a last line with no LF
        ld      a,h
        or      l
        call    nz,ln_emit
        call    d_off
        ld      a,(ck_fh)
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
        ret                                 ; (NC)

; The line in LINEB to its caller, its CR at the end dropped; LINEB empty after.
ln_emit:
        ld      hl,(ck_len)
        ld      a,h
        or      l
        jr      z,.put
        ld      a,(ck_over)
        or      a
        jr      nz,.put
        ld      de,LINEB - 1
        add     hl,de
        ld      a,(hl)
        cp      13
        jr      nz,.put
        ld      hl,(ck_len)
        dec     hl
        ld      (ck_len),hl
.put:   ld      hl,(ck_len)
        ld      de,LINEB
        add     hl,de
        ld      (hl),0
        ld      hl,(ln_call)
        call    .go
        xor     a
        ld      (ck_over),a
        ld      h,a
        ld      l,a
        ld      (ck_len),hl
        ret
.go:    jp      (hl)

; The piece read (IOB, ln_left long) hashed, 64 bytes a call, a yield every four.
hash_piece:
        ld      hl,IOB
        ld      bc,(ln_left)
hash_buffer:
.p:     ld      a,b
        or      c
        ret     z
        push    hl
        push    bc
        ld      a,b                         ; 64, or what is left
        or      a
        jr      nz,.full
        ld      a,c
        cp      64
        jr      c,.n
.full:  ld      bc,64
.n:     push    bc
        ex      de,hl
        ld      a,P_HASH
        ld      hl,h_update
        call    lib_call
        pop     de                          ; how many
        pop     hl                          ; left
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        pop     hl
        add     hl,de
        ld      a,(hp_n)                    ; every four, a yield
        inc     a
        ld      (hp_n),a
        and     3
        call    z,yield
        jr      .p

; ---- the card

; Page 10 at 0x4000, for NextZXOS.
d_off:  push    af
        ld      a,BASIC_MMU2
        call    map2
        pop     af
        ret

; HL: a name. Into NAMEBUF, HL and IX there.
esx_name:
        push    de
        push    bc
        ld      de,NAMEBUF
        call    copyz
        pop     bc
        pop     de
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ret

; HL: a name. A its handle, open for reading; carry if it cannot be.
open_r: call    d_off
        call    esx_name
        ld      a,'*'
        ld      b,MODE_READ
        rst     $08
        db      F_OPEN
        ret

; HL: a name to delete, if it is there.
unlink: call    d_off
        call    esx_name
        ld      a,'*'
        rst     $08
        db      F_UNLINK
        ret

; HL: a name, DE the new one. Carry if not renamed.
rename: call    d_off
        push    hl
        ex      de,hl
        ld      de,NAMEBUF + 300
        call    copyz
        pop     hl
        call    esx_name
        ld      de,NAMEBUF + 300
        ld      a,'*'
        rst     $08
        db      F_RENAME
        ret

; c:/nxcupd made, if it is not there.
stage_dir:
        call    d_off
        ld      hl,s_stage
        call    esx_name
        ld      a,'*'
        rst     $08
        db      F_MKDIR
        ret

; HL: a name. Its whole (at most 300 bytes) to SBUF, BC its length; carry if it cannot be read, or is longer.
read_whole:
        call    open_r
        ret     c
        ld      (ck_fh),a
        ld      hl,SBUF
        push    hl
        pop     ix
        ld      bc,301
        rst     $08
        db      F_READ
        push    af
        push    bc
        ld      a,(ck_fh)
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
        pop     bc
        pop     af
        ret     c
        ld      hl,300
        or      a
        sbc     hl,bc                       ; carry if more than 300
        ret

; HL: a name's stem (c:/nxcupd/STATE). STEM.TXT, else STEM.OLD, to SBUF: BC its length; carry if neither.
read_replaced:
        push    hl
        ld      de,s_txt
        call    stem_name
        call    read_whole
        pop     hl
        ret     nc
        ld      de,s_old
        call    stem_name
        jp      read_whole

; HL: a stem, DE an extension (".TXT"). HL: STEM.EXT, in NAMEW.
stem_name:
        push    de
        ld      de,NAMEW
        call    copy0
        pop     hl
        call    copyz
        ld      hl,NAMEW
        ret

; HL: a stem; SBUF, BC long: written as STEM.NEW, then STEM.TXT renamed STEM.OLD, STEM.NEW renamed STEM.TXT,
; STEM.OLD deleted (nxc_update_ref.replace).
replace:
        ld      de,SBUF
replace_from:                               ; DE: the bytes, in this page
        ld      (rp_data),de
        ld      (rp_len),bc
        ld      (rp_stem),hl
        ld      de,s_new
        call    stem_name
        push    hl
        call    unlink
        pop     hl
        call    esx_name
        ld      a,'*'
        ld      b,MODE_CREATE
        rst     $08
        db      F_OPEN
        jr      c,.card
        ld      (ck_fh),a
        ld      hl,(rp_data)
        push    hl
        pop     ix
        ld      bc,(rp_len)
        rst     $08
        db      F_WRITE
        push    af
        ld      a,(ck_fh)
        rst     $08
        db      F_CLOSE
        xor     a
        ld      (ck_fh),a
        pop     af
        jr      c,.card
        ld      hl,(rp_stem)
        jr      swap_new
.card:  ld      a,E_CARD
        jp      ck_fail

; HL: a stem whose STEM.NEW is whole: swapped in for STEM.TXT.
swap_new:
        ld      (rp_stem),hl
        ld      de,s_old
        call    stem_name
        call    unlink
        ld      hl,(rp_stem)                ; STEM.TXT to STEM.OLD, if it is there
        ld      de,s_old
        call    stem_name
        ld      de,NAMEW2
        ld      bc,40
        ldir
        ld      hl,(rp_stem)
        ld      de,s_txt
        call    stem_name
        ld      de,NAMEW2
        call    rename
        ld      hl,(rp_stem)                ; STEM.NEW to STEM.TXT
        ld      de,s_txt
        call    stem_name
        ld      de,NAMEW2
        ld      bc,40
        ldir
        ld      hl,(rp_stem)
        ld      de,s_new
        call    stem_name
        ld      de,NAMEW2
        call    rename
        ld      a,E_CARD
        jp      c,ck_fail
        ld      hl,(rp_stem)
        ld      de,s_old
        call    stem_name
        jp      unlink

; ---- the task and the keys

; A yield; E_CANCEL back to the task if the launcher wants it to end.
yield:  push    af
        call    task_yield
        jr      c,.stop
        pop     af
        ret
.stop:  ld      a,E_CANCEL
        jp      ck_fail

; In the foreground, BREAK (CAPS SHIFT and SPACE) stops it, or the pad's FIRE or C pressed since the page began.
stop_key:
        ld      a,(upd_job)
        or      a
        ret     z
        ld      a,$fe
        in      a,($fe)
        rra
        jr      c,.pad
        ld      a,$7f
        in      a,($fe)
        rra
        jr      nc,.stop
.pad:   call    stop_pad
        ret     nz
.stop:  ld      a,E_STOPPED
        jp      ck_fail

; ---- texts and numbers

; HL: text; DE: a shape (9 a digit, x a lower-case hex digit, $80 + N then a class: N of it, else itself), to its 0,
; where the text must end too. Z if it is that shape, HL after it.
shape:  call    shape_part
        ret     nz
        ld      a,(hl)
        or      a
        ret
; The same, the text going on after the shape.
shape_part:
.s:     ld      a,(de)
        or      a
        ret     z
        inc     de
        bit     7,a
        jr      z,.one
        and     $7f
        ld      b,a
        ld      a,(de)
        inc     de
        ld      c,a
.run:   ld      a,c
        call    .cls
        ret     nz
        djnz    .run
        jr      .s
.one:   call    .cls
        ret     nz
        jr      .s
.cls:   cp      '9'                         ; A: the class; HL's character against it; Z and HL on if it is
        jr      z,.dig
        cp      'x'
        jr      z,.hex
        cp      (hl)
        ret     nz
        inc     hl
        ret
.dig:   ld      a,(hl)
        call    is_dig
        jr      nc,.no
        inc     hl
        cp      a
        ret
.hex:   ld      a,(hl)
        call    hex_val
        jr      c,.no
        inc     hl
        cp      a
        ret
.no:    or      1
        ret

; HL: text, DE: a literal to its 0. Z if the text begins with it, HL after it.
lit:    ld      a,(de)
        or      a
        ret     z
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        jr      lit

; HL, DE: texts; B: a length. Carry if HL's is less, Z if the same (ASCII order).
cmp_text:
.c:     ld      a,(de)
        ld      c,a
        ld      a,(hl)
        cp      c
        ret     nz
        inc     hl
        inc     de
        djnz    .c
        ret

; Z if the text at HL begins with DE's (lower case), without regard to case.
starts_ci:
.c:     ld      a,(de)
        or      a
        ret     z
        ld      c,a
        ld      a,(hl)
        call    lower
        cp      c
        ret     nz
        inc     hl
        inc     de
        jr      .c
; Z if the texts at HL and DE (lower case) are the same, without regard to case.
same_ci:
        call    starts_ci
        ret     nz
        ld      a,(hl)
        or      a
        ret
; Z if they are the same exactly.
same_exact:
        call    lit
        ret     nz
        ld      a,(hl)
        or      a
        ret

lower:  cp      'A'
        ret     c
        cp      'Z' + 1
        ret     nc
        or      $20
        ret

; Carry if A is a digit.
is_dig: cp      '0'
        ccf
        ret     nc
        cp      '9' + 1
        ret

; A: a character. A its value, no carry, if it is a lower-case hex digit; carry if not.
hex_val:
        cp      '0'
        ret     c
        cp      '9' + 1
        jr      nc,.l
        sub     '0'
        ret
.l:     cp      'a'
        ret     c
        cp      'f' + 1
        ccf
        ret     c
        sub     'a' - 10
        ret

; HL: two hex digits. A their byte, HL after them.
hex_byte:
        ld      a,(hl)
        call    hex_val
        add     a,a
        add     a,a
        add     a,a
        add     a,a
        ld      c,a
        inc     hl
        ld      a,(hl)
        call    hex_val
        or      c
        inc     hl
        ret

; HL: 8 lower-case hex digits. hx32 their value, little-endian; Z if they are, HL after them.
hex32:  push    hl
        ld      b,8
.c:     ld      a,(hl)
        call    hex_val
        jr      c,.no
        inc     hl
        djnz    .c
        pop     hl
        ld      de,hx32 + 3
        ld      b,4
.b:     push    bc
        call    hex_byte
        pop     bc
        ld      (de),a
        dec     de
        djnz    .b
        cp      a
        ret
.no:    pop     hl
        or      1
        ret

; HL: digits. DE the low 16 bits and BC the high of their value, HL past them; NZ if none.
number32:
        ld      a,(hl)
        call    is_dig
        jr      nc,.no
        ld      de,0
        ld      bc,0
.d:     ld      a,(hl)
        call    is_dig
        jr      nc,.end
        sub     '0'
        inc     hl
        push    hl
        push    af
        ld      (n32),de                    ; x 10: x 8 + x 2
        ld      (n32 + 2),bc
        ld      h,d
        ld      l,e
        add     hl,hl
        rl      c
        rl      b
        ld      (n32b),hl
        ld      (n32b + 2),bc
        add     hl,hl
        rl      c
        rl      b
        add     hl,hl
        rl      c
        rl      b
        ld      de,(n32b)
        add     hl,de
        ex      de,hl
        ld      hl,(n32b + 2)
        adc     hl,bc
        ld      b,h
        ld      c,l
        pop     af
        ld      l,a
        ld      h,0
        add     hl,de
        ex      de,hl
        jr      nc,.nc
        inc     bc
.nc:    pop     hl
        jr      .d
.end:   cp      a
        ret
.no:    or      1
        ret

; HL: a 32-bit number in memory, DE: another: added into HL's.
add32_: ld      b,4
        or      a
.c:     ld      a,(de)
        adc     a,(hl)
        ld      (hl),a
        inc     hl
        inc     de
        djnz    .c
        ret

; HL: a value; DE: where; B: digits. Written with leading zeros, DE after.
dec_fixed:
        push    de
        pop     ix
        ld      c,b
        ld      b,0
        add     ix,bc
        push    ix
.d:     dec     ix
        push    bc
        ld      a,l                         ; HL / 10
        ld      c,10
        call    div16_8
        add     a,'0'
        ld      (ix+0),a
        pop     bc
        dec     c
        jr      nz,.d
        pop     de
        ret

; HL / C: HL the quotient, A the remainder.
div16_8:
        xor     a
        ld      b,16
.b:     add     hl,hl
        rla
        cp      c
        jr      c,.n
        sub     c
        inc     l
.n:     djnz    .b
        ret

; DEBC: a 32-bit value (DE high), IX: where. In decimal, no leading zeros; IX after.
dec32_at_ix:
        ld      (n32),bc
        ld      (n32 + 2),de
        ld      hl,DECBUF + 10
        ld      (hl),0
.d:     push    hl
        ld      hl,n32 + 3                  ; n32 / 10, from the top byte
        ld      b,4
        xor     a
.byte:  push    bc
        ld      c,(hl)
        ld      b,8
.bit:   sla     c
        rla
        cp      10
        jr      c,.z
        sub     10
        inc     c
.z:     djnz    .bit
        ld      (hl),c
        dec     hl
        pop     bc
        djnz    .byte
        pop     hl
        dec     hl
        add     a,'0'
        ld      (hl),a
        ld      a,(n32)
        ld      c,a
        ld      a,(n32 + 1)
        or      c
        ld      c,a
        ld      a,(n32 + 2)
        or      c
        ld      c,a
        ld      a,(n32 + 3)
        or      c
        jr      nz,.d
.copy:  ld      a,(hl)
        or      a
        ret     z
        ld      (ix+0),a
        inc     ix
        inc     hl
        jr      .copy

; HL's text to DE with its 0; DE on the 0.
copyz:  call    copy0
        xor     a
        ld      (de),a
        ret

; HL's text to DE, without its 0; DE after it, HL after the 0.
copy0:  ld      a,(hl)
        inc     hl
        or      a
        ret     z
        ld      (de),a
        inc     de
        jr      copy0

; ---- texts

s_state:        db      "c:/nxcupd/STATE", 0
s_objs:         db      "c:/nxcupd/OBJS.STG", 0
s_done:         db      "c:/nxcupd/DONE.TXT", 0
s_plan_new:     db      "c:/nxcupd/PLAN.NEW", 0
s_plan_txt:     db      "c:/nxcupd/PLAN.TXT", 0
s_stage_slash:  db      "c:/nxcupd/", 0
s_obj_url:      db      "/nxc/o/", 0
s_obj:          db      ".OBJ", 0
s_prt:          db      ".PRT", 0
s_loader_card:  db      "c:/dot/NXCLOAD", 0
s_128k:         dd      128 * 1024
s_u1:           db      "c:/nxcupd/U1.TXT", 0
s_u1_stem:      db      "c:/nxcupd/U1", 0
s_files:        db      "c:/nxcupd/FILES", 0
s_files_txt:    db      "c:/nxcupd/FILES.TXT", 0
s_files_new:    db      "c:/nxcupd/FILES.NEW", 0
s_stage:        db      "c:/nxcupd", 0
s_record:       db      "c:/nxc/INSTALLED.TXT", 0
s_txt:          db      ".TXT", 0
s_new:          db      ".NEW", 0
s_old:          db      ".OLD", 0
s_u1_url:       db      "/nxc/u1", 0
s_nxc_url:      db      "/nxc/", 0
s_files_tail:   db      "/FILES.TXT", 0
s_files_max:    db      "0001048576"
s_installed:    db      "NXC installed ", 0
s_files_head:   db      "NXC files 1 ", 0
s_clips:        db      "nxc/_games/show", 0
s_nxc_slash:    db      "nxc/", 0
s_launcher:     db      "dot/NXC", 0
s_loader:       db      "dot/NXCLOAD", 0
s_handoff:      db      "nextzxos/NXCHAND.BAS", 0
s_launcher_lc:  db      "dot/nxc", 0
s_loader_lc:    db      "dot/nxcload", 0
s_handoff_lc:   db      "nextzxos/nxchand.bas", 0
s_bad_chars:    db      "\\:*?", 34, "<>|", 0
s_state_zero:   db      "00000000000000"
s_no_day:       db      "0000-00-00"
s_crlf:         db      13, 10, 0
sh_state_head:  db      "NXC update state 1", 13, 10, "seen ", 0
s_day:          db      13, 10, "day ", 0
s_opens:        db      13, 10, "opens ", 0
s_ready:        db      13, 10, "ready ", 0
sh_state1:      db      "NXC update state 1", 13, 10, "seen ", $80 + 14, '9', 13, 10, "day 9999-99-99", 13, 10
                db      "opens ", 0
sh_ready:       db      13, 10, "ready ", 0
sh_id:          db      "9999-99-99 ", $80 + 7, 'x', 0
sh_row:         db      $80 + 64, 'x', ' ', 0
sh_u1:          db      "NXC update 1", 13, 10, "seq ", $80 + 14, '9', 13, 10, "release 9999-99-99 ", $80 + 7, 'x'
                db      13, 10, "files ", $80 + 10, '9', ' ', $80 + 64, 'x', 13, 10, "needs 99", 13, 10
                db      "sig ", $80 + 127, 'x', 'x', 13, 10, 0

; ---- variables

ck_sp:          dw      0
ck_net:         db      0                   ; the chip is open
ck_fh:          db      0                   ; a file open, 0 none
td_ok:          db      0                   ; the clock answered
td_text:        ds      10                  ; today, YYYY-MM-DD
st_fresh:       db      0                   ; no STATE.TXT
st_seen:        ds      14
st_day:         ds      10
st_opens:       dw      0
st_ready_on:    db      0
st_rid:         ds      18                  ; as upd_ready: the release,
                db      0
st_games:       dw      0                   ; the games,
st_launcher:    db      0                   ; the launcher,
st_loader:      db      0                   ; the loader,
st_clips:       dw      0                   ; the clips,
st_bytes:       ds      4                   ; the bytes
UR_SIZE         equ     $ - st_rid
st_rid_tmp:     ds      18
st_tmp:         ds      10
rec_state:      db      0
rec_id:         ds      18
rec_n:          dw      0
rec_i:          dw      0
rec_hint:       dw      0
rf_left:        dw      0
u1_kept:        db      0
e_hash:         ds      4                   ; a line's: its path's hash,
e_crc:          ds      4                   ; CRC,
e_size:         ds      4                   ; size,
e_folder:       ds      4                   ; game's folder's hash,
e_flags:        db      0                   ; kind
e_kind:         db      0
e_path:         dw      0
e_crcat:        dw      0
pn_start:       dw      0
phash:             ds      4
n32:            ds      4
n32b:           ds      4
ls_bad:         db      0
ls_n:           db      0
ls_lines:       dw      0
cnt_games:      dw      0
cnt_launcher:   db      0
cnt_loader:     db      0
cnt_clips:      dw      0
cnt_bytes:      ds      4
ck_digest:      ds      32
hp_n:           db      0
hx32:           ds      4
ln_call:        dw      0
ln_left:        dw      0
ln_hash:        db      0
ck_len:         dw      0
ck_over:        db      0
rp_data:        dw      0
rp_len:         dw      0
rp_stem:        dw      0
DECBUF:         ds      11
NAMEW:          ds      40
NAMEW2:         ds      40
NAMEW3:         ds      40
ow_ext:         dw      0
rm_free:        ds      4
rm_need:        ds      4
LINEB:          ds      CK_LINE_MAX + 1
SBUF:           ds      302
IOB:            ds      CK_IOB_SIZE

chk_end:
        ASSERT  chk_end <= $7ffc, "CHECK is full"
        ds      $7ffc - $, 0
        db      "NXK1"
