; SPDX-License-Identifier: GPL-3.0-or-later
; Read a drive letter, optionally followed by the external library ID. An absent preference
; means C. The old name survives an interrupted replacement. LIB_BUF is in OS RAM.
library_read:
        xor     a
        ld      (library_paired),a
        ld      hl,library_cfg
        call    library_open
        jr      nc,.read
        cp      5
        scf
        ret     nz
        ld      hl,library_old
        call    library_open
        jr      nc,.read
        cp      5
        scf
        ret     nz
        ld      a,'C'
        or      a
        ret
.read:  ld      bc,10
        call    library_bytes
        ret     c
        ld      a,c
        cp      1
        jr      z,.letter
        cp      9
        jr      nz,.bad
        ld      a,(LIB_BUF)
        cp      'C'
        jr      z,.bad
        ld      a,1
        ld      (library_paired),a
        ld      hl,LIB_BUF+1
        ld      de,library_id
        ld      bc,8
        ldir
.letter: ld     a,(LIB_BUF)
        cp      'C'
        jr      c,.bad
        cp      'P'+1
        jr      nc,.bad
        cp      'M'
        jr      z,.bad
        or      a
        ret
.bad:   scf
        ret

; Read up to BC bytes, always closing the handle.
library_bytes:
        push    af
        ld      hl,LIB_BUF
        push    hl
        pop     ix
        rst     8
        db      F_READ
        pop     de
        push    af
        push    bc
        ld      a,d
        rst     8
        db      F_CLOSE
        jr      nc,.closed
        pop     bc
        pop     de
        ret
.closed:pop     bc
        pop     af
        ret

; Check the saved eight-byte identity against the inserted external card.
library_match:
        call    library_marker_read
        ret     c
        ld      hl,LIB_BUF
        ld      de,library_id
        ld      b,8
.check: ld      a,(de)
        cp      (hl)
        jr      nz,library_invalid
        inc     hl
        inc     de
        djnz    .check
        or      a
        ret
library_marker_read:
        ld      (library_marker),a
        ld      hl,library_marker
        call    library_open
        ret     c
        ld      bc,9
        call    library_bytes
        ret     c
        ld      a,c
        cp      8
        ret     z
library_invalid:
        ld      a,7
        scf
        ret
library_open:
        ld      de,LIB_BUF
.copy:  ld      a,(hl)
        ld      (de),a
        inc     hl
        inc     de
        or      a
        jr      nz,.copy
        ld      hl,LIB_BUF
        push    hl
        pop     ix
        ld      a,'*'
        ld      b,MODE_READ
        rst     8
        db      F_OPEN
        ret
library_cfg:    db "c:/nextzxos/NXCLIB.DRV",0
library_old:    db "c:/nextzxos/NXCLIB.OLD",0

; Change explicit library roots in a list of writable path strings.
; A = drive, HL = zero-terminated table of addresses.
library_paths:
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        inc     d
        dec     d
        ret     z
        ld      (de),a
        jr      library_paths
