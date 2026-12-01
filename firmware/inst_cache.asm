; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; INSTALL.NEX and the loader's build cache, c:/nxc/_cache, by tools/setup_card.py's drop_cache: files the loader
; makes there (INDEX.DAT, and a .NEX and a .KEY for each build it keeps) are neither the record's nor the player's.
; The scans pass over the folder; REMOVE empties and deletes it, with Y or N; UPDATE does when the loader, its
; hand-off or any patch file changed, as the cache's builds are then stale. Part of install.asm.

; "Build cache": every file in c:/nxc/_cache deleted, then the folder (if that leaves it empty). Nothing, and no
; step, if there is no c:/nxc/_cache. Each file is found by opening the folder afresh, so that nothing is deleted
; from a folder being read.
drop_cache:
        ld      hl,c_cache
        call    set_pa
        call    dir_exists_pa
        ret     c
        ld      hl,l_cache
        call    step
.next:
        ld      hl,c_cache
        call    set_pa
        call    pa_at
        ld      a,'*'
        ld      b,0
        rst     8
        db      F_OPENDIR
        jp      c,failed
        ld      (dir1),a
.entry:
        ld      a,(dir1)
        ld      ix,DIR1
        rst     8
        db      F_READDIR
        jr      c,.shut
        or      a
        jr      z,.shut                     ; (A 0: no file left)
        ld      hl,DIR1
        call    is_dots
        jr      z,.entry
        ld      a,(DIR1)
        and     FAT_DIR
        jr      nz,.entry
        ld      a,1
.shut:
        push    af
        ld      a,(dir1)
        rst     8
        db      F_CLOSE
        pop     af
        jr      c,.fail
        or      a
        jr      z,.folder
        ld      hl,c_cache_slash            ; c:/nxc/_cache/NAME deleted
        call    set_pa
        ld      hl,DIR1+1
        call    copy_text
        call    remove_pa
        jr      c,.fail
        jr      .next
.folder:
        ld      hl,c_cache
        call    set_pa
        call    pa_at
        ld      a,'*'
        rst     8
        db      F_RMDIR
        call    cwd_forget
        ld      hl,r_deleted
        jp      good
.fail:
        jp      failed

; UPDATE's: the cache emptied if the loader or its hand-off was copied (loader_copied), or a patch file was deleted
; (cnt_deleted) or copied (an R entry of a patch to be copied, RF_ADD or RF_REP).
update_cache:
        ld      a,(loader_copied)
        or      a
        jp      nz,drop_cache
        ld      hl,(cnt_deleted)
        ld      a,h
        or      l
        jp      nz,drop_cache
        ld      de,0
.entry:
        ld      hl,(r_count)
        or      a
        sbc     hl,de
        ret     z
        push    de
        ld      hl,rtab
        call    ent_load
        pop     de
        jp      c,failed
        ld      a,(EB+E_FLAGS)
        and     RF_PATCH
        jr      z,.next
        ld      a,(EB+E_FLAGS)
        and     RF_ADD | RF_REP
        jp      nz,drop_cache
.next:
        inc     de
        jr      .entry
