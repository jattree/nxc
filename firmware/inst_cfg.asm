; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX's browser.cfg: where the NXC line goes, by tools/setup_card.py's rules, or every NXC line taken out
; (REMOVE), and the new file written whole and swapped in. browser.cfg is read into its own page at 0x6000 (CFG),
; which each routine here maps first. Part of install.asm.

cfg_map:                                    ; carry if there is no memory for it
        ld      a,CFG_PAGE_AT
        jp      buf_page

; Finds where the NXC line goes. Sets cfg_plan: 0 if browser.cfg already has it as the only NXC line, 1 to add it
; before the first Z80,SNA line (cfg_snap), 2 to replace the first NXC line and drop any others; and cfg_out, the new
; file's length. Carry if there is neither an NXC line nor a Z80,SNA line.
plan_cfg:
        call    cfg_map
        xor     a
        ld      (nxc_count),a
        ld      h,a
        ld      l,a
        ld      (cfg_snap),hl
        ld      (nxc_bytes),hl
        ld      hl,CFG
.line:
        call    next_line
        jr      c,.lines_done
        ld      (ln_next),hl
        bit     0,a                         ; FL_NXC
        jr      z,.not_nxc
        or      a                           ; its length
        sbc     hl,de
        push    hl
        ld      bc,(nxc_bytes)
        add     hl,bc
        ld      (nxc_bytes),hl
        pop     bc
        ld      a,(nxc_count)               ; counted to 2: one, or more than one
        cp      2
        jr      nc,.next
        inc     a
        ld      (nxc_count),a
        dec     a
        jr      nz,.next
        ld      (nxc_first),de              ; the first: is it the line, exactly?
        ld      (nxc_first_len),bc
        jr      .next
.not_nxc:
        and     FL_SNAP
        cp      FL_SNAP
        jr      nz,.next
        ld      hl,(cfg_snap)
        ld      a,h
        or      l
        jr      nz,.next
        ld      (cfg_snap),de
.next:
        ld      hl,(ln_next)
        jr      .line
.lines_done:
        ld      hl,(cfg_size)               ; the new length: with the line, without the NXC lines there were
        ld      de,NXC_LINE_LEN
        add     hl,de
        ld      de,(nxc_bytes)
        or      a
        sbc     hl,de
        ld      (cfg_out),hl
        ld      a,(nxc_count)
        or      a
        jr      z,.no_nxc
        ld      a,2
        ld      (cfg_plan),a
        call    .is_line
        jr      nz,.planned
        xor     a                           ; already right
        ld      (cfg_plan),a
.planned:
        or      a
        ret
.is_line:                                   ; Z if the only NXC line is exactly the line
        ld      a,(nxc_count)
        dec     a
        ret     nz                          ; more than one: they become one
        ld      hl,(nxc_first_len)
        ld      de,NXC_LINE_LEN
        or      a
        sbc     hl,de
        ret     nz
        ld      hl,(nxc_first)
        ld      de,nxc_line
        ld      b,NXC_LINE_LEN
.same:
        ld      a,(de)
        cp      (hl)
        ret     nz
        inc     hl
        inc     de
        djnz    .same
        ret
.no_nxc:
        ld      hl,(cfg_snap)
        ld      a,h
        or      l
        scf
        ret     z
        ld      a,1
        ld      (cfg_plan),a
        or      a
        ret

; For REMOVE: cfg_plan 3 if browser.cfg has any NXC line (all are taken out), 0 if not; cfg_out, the new file's
; length.
plan_remove:
        call    plan_cfg                    ; counts the NXC lines and their bytes (its plan is not used)
        ld      hl,(cfg_size)
        ld      de,(nxc_bytes)
        or      a
        sbc     hl,de
        ld      (cfg_out),hl
        ld      a,(nxc_count)
        or      a
        jr      z,.none
        ld      a,3
.none:
        ld      (cfg_plan),a
        ret

; Writes the new browser.cfg to (handle), by cfg_plan, straight from the old one's bytes and nxc_line; or, with
; cfg_dry set, only takes its length and CRC (cfg_len, crc_val) as if it did.
emit_cfg:
        call    cfg_map
        ld      hl,0
        ld      (cfg_len),hl
        call    crc_start
        xor     a
        ld      (nxc_count),a
        ld      hl,CFG
        ld      (run_start),hl
.line:
        call    next_line
        jr      c,.end
        ld      (ln_next),hl
        ld      c,a
        ld      a,(cfg_plan)
        cp      3
        jr      z,.removing
        cp      2
        jr      nz,.adding
        bit     0,c                         ; replacing: an NXC line ends the run before it
        jr      z,.next
        call    flush_run                   ; DE: up to this line
        ret     c
        ld      hl,(ln_next)
        ld      (run_start),hl
        ld      a,(nxc_count)
        or      a
        jr      nz,.next
        inc     a
        ld      (nxc_count),a
        call    write_line
        ret     c
        jr      .next
.removing:
        bit     0,c                         ; removing: an NXC line ends the run before it, and is left out
        jr      z,.next
        call    flush_run
        ret     c
        ld      hl,(ln_next)
        ld      (run_start),hl
        jr      .next
.adding:
        ld      hl,(cfg_snap)               ; adding: the line goes before this one
        or      a
        sbc     hl,de
        jr      nz,.next
        call    flush_run
        ret     c
        ld      hl,(cfg_snap)
        ld      (run_start),hl
        call    write_line
        ret     c
.next:
        ld      hl,(ln_next)
        jr      .line
.end:
        ld      de,(cfg_end)
flush_run:                                  ; writes from run_start to DE
        ld      hl,(run_start)
        jr      cfg_span

write_line:
        ld      hl,nxc_line
        ld      de,nxc_line + NXC_LINE_LEN

; Writes HL up to DE, or with cfg_dry only counts it and takes its CRC. Carry and A if it fails.
cfg_span:
        push    hl
        push    de
        ex      de,hl
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ld      hl,(cfg_len)
        add     hl,bc
        ld      (cfg_len),hl
        pop     de
        pop     hl
        push    hl
        push    de
        call    crc_block
        pop     de
        pop     hl
        ld      a,(cfg_dry)
        or      a
        ret     nz
        jp      write_span

; Replaces browser.cfg with the new one, by replace_file.
write_cfg:
        ld      hl,(cfg_out)
        ld      (rf_len),hl
        ld      a,(cfg_attr)
        ld      (rf_attr),a
        ld      a,1
        ld      (rf_have),a
        ld      hl,rf_cfg

; Replaces a file with a new one, HL giving four words: its name, the new one's name while it is written, the old
; one's while they swap, and the routine that writes it to (handle), rf_len bytes. The new file is written whole and
; checked, then (rf_have: the file is there) the file renamed to the old name, the new one to its name and given
; rf_attr, and the old one deleted. Carry and A, NextZXOS's error, if it fails; the file is then as it was.
replace_file:
        ld      de,rf_name
        ld      bc,8
        ldir
        ld      hl,(rf_new)                 ; anything left from a run cut short
        call    set_pa
        call    remove_pa
        ld      hl,(rf_old)
        call    set_pa
        call    remove_pa
        ld      hl,(rf_new)
        call    set_pa
        call    pa_at
        ld      b,MODE_NEW
        call    fopen
        ret     c
        ld      (handle),a
        xor     a
        ld      (cfg_dry),a
        ld      hl,(rf_emit)
        call    .emit
        jp      c,.cut
        call    close_handle
        jp      c,.drop
        call    stat_pa                     ; all of it there?
        jr      c,.drop
        ld      hl,(STATBUF+9)
        ld      a,h
        or      l
        jr      nz,.wrong
        ld      hl,(STATBUF+7)
        ld      de,(rf_len)
        or      a
        sbc     hl,de
        jr      nz,.wrong
        ld      a,(rf_have)
        or      a
        jr      z,.into
        ld      hl,(rf_name)                ; the file to the old name
        call    set_pa
        ld      hl,(rf_old)
        call    set_pb
        call    rename
        jr      c,.drop
.into:
        ld      hl,(rf_new)                 ; the new one to its name
        call    set_pa
        ld      hl,(rf_name)
        call    set_pb
        call    rename
        jr      c,.undo
        ld      a,(rf_have)
        or      a
        ret     z
        ld      hl,(rf_name)
        call    set_pa
        ld      hl,PA
        ld      a,(rf_attr)
        call    put_attributes
        ret     c
        ld      hl,(rf_old)
        call    set_pa
        call    remove_pa
        or      a
        ret
.emit:
        jp      (hl)
.undo:                                      ; put the old one back
        push    af
        ld      a,(rf_have)
        or      a
        jr      z,.undone
        ld      hl,(rf_old)
        call    set_pa
        ld      hl,(rf_name)
        call    set_pb
        call    rename
.undone:
        pop     af
        jr      .drop
.wrong:
        ld      a,ERR_FULL
        jr      .drop
.cut:
        push    af
        call    close_handle
        pop     af
.drop:
        push    af
        ld      hl,(rf_new)
        call    set_pa
        call    remove_pa
        pop     af
        scf
        ret

rf_cfg:         dw      c_cfg, c_new, c_old, emit_cfg

; One line of browser.cfg as Python's bytes.splitlines(keepends=True) splits it: ended by LF, CR LF, a CR alone, or
; the end of the file. HL: its start. Carry if none is left; otherwise DE is its start, HL the next line's, and A its
; flags (FL_NXC, FL_Z80, FL_SNA), from the comma-separated names before its first ':', each with spaces, tabs, VT and
; FF stripped from both ends and a-z in capitals, as setup_card.py's extensions() reads them. A line without ':' has none.
next_line:
        ld      (ln_start),hl
        ex      de,hl
        ld      hl,(cfg_end)
        or      a
        sbc     hl,de
        ld      b,h
        ld      c,l
        ex      de,hl
        ld      a,b
        or      c
        scf
        ret     z
        xor     a
        ld      (ln_flags),a
        ld      (tok_flags),a
        inc     a
        ld      (in_head),a
        call    tok_reset
.char:
        ld      a,(hl)
        inc     hl
        dec     bc
        cp      10
        jr      z,.done
        cp      13
        jr      z,.cr
        ld      e,a
        ld      a,(in_head)
        or      a
        jr      z,.more
        ld      a,e
        cp      ':'
        jr      z,.colon
        cp      ','
        jr      z,.comma
        call    tok_char
        jr      .more
.colon:
        call    tok_end
        xor     a
        ld      (in_head),a
        ld      a,(tok_flags)
        ld      (ln_flags),a
        jr      .more
.comma:
        call    tok_end
.more:
        ld      a,b
        or      c
        jr      nz,.char
        jr      .done
.cr:
        ld      a,b
        or      c
        jr      z,.done
        ld      a,(hl)
        cp      10
        jr      nz,.done
        inc     hl
.done:
        ld      de,(ln_start)
        ld      a,(ln_flags)
        or      a
        ret

tok_reset:
        xor     a
        ld      (tok_len),a
        ld      (tok_ws),a
        ld      (tok_bad),a
        ret

; One character of a name, in A (not a comma, colon or line end).
tok_char:
        cp      ' '
        jr      z,.space
        cp      9
        jr      z,.space
        cp      11
        jr      z,.space
        cp      12
        jr      z,.space
        ld      e,a
        ld      a,(tok_len)
        or      a
        jr      z,.keep
        ld      a,(tok_ws)                  ; a space inside the name: it can be none of ours
        or      a
        jr      z,.keep
        ld      a,1
        ld      (tok_bad),a
.keep:
        ld      a,(tok_len)
        cp      3
        jr      c,.store
        ld      a,1                         ; longer than three: none of ours
        ld      (tok_bad),a
        ret
.store:
        push    hl
        ld      hl,tok
        add     a,l
        ld      l,a
        adc     a,h
        sub     l
        ld      h,a
        ld      a,e
        cp      'a'
        jr      c,.upper
        cp      'z' + 1
        jr      nc,.upper
        sub     32
.upper:
        ld      (hl),a
        pop     hl
        ld      a,(tok_len)
        inc     a
        ld      (tok_len),a
        xor     a
        ld      (tok_ws),a
        ret
.space:
        ld      a,(tok_len)
        or      a
        ret     z                           ; leading: stripped
        ld      a,1
        ld      (tok_ws),a
        ret

; The end of a name: adds its flag to tok_flags if it is NXC, Z80 or SNA.
tok_end:
        ld      a,(tok_bad)
        or      a
        jr      nz,tok_reset
        ld      a,(tok_len)
        cp      3
        jr      nz,tok_reset
        push    hl
        ld      hl,k_nxc
        ld      e,FL_NXC
        call    tok_is
        jr      z,.set
        ld      hl,k_z80
        ld      e,FL_Z80
        call    tok_is
        jr      z,.set
        ld      hl,k_sna
        ld      e,FL_SNA
        call    tok_is
        jr      nz,.none
.set:
        ld      a,(tok_flags)
        or      e
        ld      (tok_flags),a
.none:
        pop     hl
        jp      tok_reset

tok_is:                                     ; Z if tok is the three letters at HL
        ld      a,(tok)
        cp      (hl)
        ret     nz
        inc     hl
        ld      a,(tok+1)
        cp      (hl)
        ret     nz
        inc     hl
        ld      a,(tok+2)
        cp      (hl)
        ret


; The browser.cfg line, as tools/setup_card.py's NXC_LINE, and CRLF: each 0x7F is replaced by the Browser with
; c:/nextzxos/; 0x83 is NextBASIC's IF token for an IF with an ELSE on the line.
nxc_line:       db      "NXC:clear 65367:.nexclash ",'"',"|",'"',":cd ",'"',"c:/tmp",'"',":",$83,"%x=1 then cls"
                db      ":.nexload nexclash.nex:else load ",'"',$7f,"snapload.bas",'"',":f$=",'"',"c:/tmp/nexclash.z80",'"'
                db      ":adj=0:goto 1",13,10
NXC_LINE_LEN    equ     $ - nxc_line
        ASSERT  NXC_LINE_LEN < 256

