; SPDX-License-Identifier: GPL-3.0-or-later
LIB_BUF equ PA
        include "library_drive.asm"

library_init:
        call    library_read
        ld      hl,t_bad_library
        jp      c,library_stop
        ld      (library_saved),a
library_use:
        ld      (c_drive),a
        ld      (c_root),a
        or      $20                         ; keep the familiar c:/nxc spelling in step results
        ld      hl,library_names
        jp      library_paths
library_names: dw c_nxc,c_readme,c_nxc_slash,c_record,c_news,c_launch,c_show_dir,0
library_next:
        ld      a,(c_drive)
.try:   inc     a
        cp      'M'
        jr      z,.try
        cp      'P'+1
        jr      c,.probe
        ld      a,'C'
.probe: push    af
        call    library_root
        jr      nc,.found
        pop     af
        cp      'C'
        jr      nz,.try
        ret
.found: pop     af
        jp      library_use

; Drive root opened by its absolute name, with the current drive unchanged.
library_root:
        ld      (probe_letter),a
        ld      hl,c_root
        call    set_pa
        ld      a,(probe_letter)
        ld      (PA),a
        ld      ix,PA
        ld      a,'*'
        ld      b,DIR_LFN
        rst     8
        db      F_OPENDIR
        ret     c
        rst     8
        db      F_CLOSE
        ret
library_check:
        ld      a,(c_drive)
        ld      hl,library_saved
        cp      (hl)
        jr      z,.selected
        ld      a,(job)
        cp      1
        ld      hl,t_library_install
        jp      nz,library_stop
        call    check_plan                  ; a committed Wi-Fi plan belongs to the installed library
.selected:
        ld      a,(c_drive)
        cp      'C'
        ret     z
        call    library_root
        jr      c,.missing
        ld      a,(library_saved)
        ld      hl,c_drive
        cp      (hl)
        jr      nz,.bind
        ld      a,(library_paired)
        or      a
        jr      z,.bind
        ld      a,(c_drive)
        call    library_match
        jr      c,.missing
        ld      a,(job)
        cp      1
        ret     z
        jr      .dir
.bind:  ld      a,(job)
        cp      1
        ld      hl,t_pair_library
        jp      nz,library_stop
        call    check_plan
        ld      a,(c_drive)
        call    library_marker_read
        jr      nc,.adopt
        cp      5
        jr      nz,.missing
        ld      a,1
        ld      (pair_new),a
        or      a
        ret
.adopt: ld      hl,PA
        ld      de,library_id
        ld      bc,8
        ldir
        or      a
        ret

.dir:   ld      hl,c_nxc
        call    set_pa
        call    dir_exists_pa
        ret     nc
.missing:
        ld      hl,t_insert_library
library_stop:
        call    wrap_print
        jp      restart

library_save:
        ld      a,(library_saved)
        ld      hl,c_drive
        cp      (hl)
        jr      nz,.change
        cp      'C'
        ret     z
        ld      a,(library_paired)
        or      a
        ret     nz
.change:ld      a,(c_drive)
        cp      'C'
        call    nz,library_match
        ret     c
        ; Recover the previous preference if power failed between the two renames.
        ld      hl,library_cfg
        call    set_pa
        call    stat_pa
        jr      nc,.exists
        cp      5
        scf
        ret     nz
        ld      hl,library_old
        call    set_pa
        call    stat_pa
        jr      nc,.recover
        cp      5
        scf
        ret     nz
        xor     a
        jr      .absent
.recover:
        ld      hl,library_cfg
        call    set_pb
        call    rename
        ret     c
.exists: ld     a,1
.absent: ld     (rf_have),a
        xor     a
        ld      (rf_attr),a
        ld      hl,1
        ld      a,(c_drive)
        cp      'C'
        jr      z,.length
        ld      l,9
.length:ld      (rf_len),hl
        ld      hl,rf_library
        jp      replace_file
library_forget:
        ld      hl,library_old
        call    set_pa
        call    remove_pa
        ret     c
        ld      hl,library_cfg
        call    set_pa
        jp      remove_pa

rf_library: dw library_cfg,library_new,library_old,library_emit
library_new: db "c:/nextzxos/NXCLIB.NEW",0
library_emit:
        ld      a,(c_drive)
        ld      (PC),a
        ld      hl,library_id
        ld      de,PC+1
        ld      bc,8
        ldir
        ld      hl,PC
        ld      de,(rf_len)
        add     hl,de
        ex      de,hl
        ld      hl,PC
        jp      write_span

; Check the chosen card at the write boundary. Publish a new ID by rename.
pair_library:
        ld      a,(c_drive)
        cp      'C'
        ret     z
        ld      hl,pair_new
        bit     0,(hl)
        jp      z,library_match
        ld      (library_marker),a
        ld      (library_marker_new),a
        rst     8
        db      $8e                         ; M_GETDATE, DOS date and time if available
        ld      (library_id),bc
        ld      (library_id+2),de
        ld      hl,(frames)
        ld      (library_id+4),hl
        ld      a,r
        ld      (library_id+6),a
        ld      a,($5c78)                   ; ROM frame counter
        ld      (library_id+7),a
        ld      hl,library_marker_new
        call    set_pa
        call    pa_at
        ret     c
        ld      b,MODE_CREATE               ; a retry can replace an interrupted temporary marker
        call    fopen
        ret     c
        ld      (handle),a
        ld      hl,library_id
        ld      de,library_id+8
        call    write_span
        push    af
        call    close_handle
        jr      c,.failed
        pop     af
        ret     c
        ld      hl,library_marker
        call    set_pb
        jp      rename                      ; refuses a marker that appeared after planning
.failed:pop     de
        ret

t_pair_library: db "Run INSTALL to pair this library card.",0

; Carry if the card has not need bytes and 128K more free.
room_for_need:
        ld      a,(c_drive)
        cp      'C'
        ld      hl,need
        jr      z,.same
        call    room_on_drive
        ret     c
        ld      hl,boot_need
        ld      a,'C'
        jr      room_on_drive
.same:  ld      hl,(need)
        ld      bc,(boot_need)
        add     hl,bc
        ld      (need),hl
        ld      hl,(need+2)
        ld      bc,(boot_need+2)
        adc     hl,bc
        ld      (need+2),hl
        ld      hl,need
room_on_drive:
        push    hl
        sub     'A'
        rlca
        rlca
        rlca
        or      1
        rst     8
        db      F_GETFREE
        pop     hl
        jp      c,failed
        push    bc                          ; BCDE: free 512-byte blocks; need / 512 + 256
        push    de
        ld      c,(hl)
        inc     hl
        ld      b,(hl)
        inc     hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      h,b
        ld      l,c
        ld      bc,511
        add     hl,bc
        jr      nc,.round
        inc     de
.round: ld      b,9
.shift:
        srl     d
        rr      e
        rr      h
        rr      l
        djnz    .shift
        ld      bc,256
        add     hl,bc
        jr      nc,.blocks
        inc     de
.blocks:
        ex      de,hl                       ; free - wanted
        pop     bc                          ; (free's low half)
        ex      (sp),hl                     ; HL: free's high half; stack: wanted's high half
        ex      de,hl                       ; DE: free high; HL: wanted low
        push    hl
        ld      h,b
        ld      l,c                         ; HL: free low
        pop     bc                          ; BC: wanted low
        or      a
        sbc     hl,bc
        pop     bc                          ; wanted high
        ex      de,hl
        sbc     hl,bc
        ret                                 ; carry: too little
