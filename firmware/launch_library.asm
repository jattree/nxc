; SPDX-License-Identifier: GPL-3.0-or-later

library_launch:
        call    io_safe
        call    library_read
        ld      hl,msg_library_cfg
        ret     c
        or      $20                         ; canonical lower-case paths in the BASIC hand-off
        ld      (library_root),a
        ld      hl,launch_lib_paths
        call    library_paths
        ld      a,(library_root)
        cp      'c'
        ret     z
        call    library_guard
        ret     c
        ld      hl,s_nxc_dir
        ld      de,NAMEBUF
        call    copy_text
        ld      hl,NAMEBUF
        push    hl
        pop     ix
        ld      b,DIR_LFN
        ld      a,'*'
        rst     8
        db      F_OPENDIR
        ld      hl,msg_library_missing
        ret     c
        rst     8
        db      F_CLOSE
        or      a
        ret
library_guard:
        ld      a,(library_root)
        cp      'c'
        ret     z
        ld      hl,library_paired
        bit     0,(hl)
        jr      z,.unpaired
        call    library_match
        ld      hl,msg_library_missing
        ret
.unpaired:
        ld      hl,msg_library_pair
        scf
        ret
library_root: db 'c:/',0
system_root:  db 'c:/',0
launch_lib_paths: dw s_games_txt,s_news_txt,s_nxc_slash,s_nxc_dir,s_cache,s_show_idx,s_show_pak,0

; HL: manifest path. Only nxc/... belongs to the library. The loader's global
; build cache is on the boot drive, as are the OS files and Wi-Fi staging.
library_root_for:
        push    hl
        push    de
        ld      de,lib_prefix
        call    lib_prefix_is
        jr      nz,.system
        ld      de,cache_prefix
        call    lib_prefix_is
        jr      nz,.library
        ld      a,(hl)
        or      a
        jr      z,.system
        cp      '/'
        jr      z,.system
.library:
        pop     de
        pop     hl
        ld      hl,library_root
        ret
.system:
        pop     de
        pop     hl
        ld      hl,system_root
        ret
lib_prefix_is:
        ld      a,(de)
        or      a
        ret     z
        ld      a,(hl)
        call    upper
        ex      de,hl
        cp      (hl)
        ex      de,hl
        ret     nz
        inc     hl
        inc     de
        jr      lib_prefix_is
lib_prefix: db "NXC/",0
cache_prefix: db "_CACHE",0

; Page C (the part number) was just verified at $6000. Set its library paths
; while that page is mapped. All other addresses in the page stay untouched.
part_library:
        ld      hl,part_libraries
        ld      b,0
        add     hl,bc
        add     hl,bc
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      e
        ret     z
        ex      de,hl
        ld      a,(library_root)
        jp      library_paths
part_libraries:
        dw 0,0,0,0,0,0,check_library,plan_library,plan2_library,0,detail_library,0
check_library: dw check.s_record,0
plan_library:  dw plan.s_nxc_full,plan.s_record_txt,0
plan2_library: dw plan2.s_nxc_full,plan2.s_record_txt,plan2.s_news_txt,0
detail_library: dw det.s_favs,det.s_recent,det.s_nxc_slash,det.s_record,0

library_id:     ds 8
library_paired: db 0
library_marker: db 'E:/NXCLIB.ID',0
