; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; INSTALL.NEX's variables and buffers, in bank 2 after its code. Part of install.asm.

frames:         dw      0                   ; frame interrupts since the start
frame_flag:     db      0
ring_r:         dw      $4000
ring_w:         dw      $4000
mmu3:           db      BASIC_PAGE
cur_row:        db      0
cur_col:        db      0
cur_attr:       db      ATTR_TEXT
win_x:          dw      LOG_X
win_y:          db      LOG_Y
win_rows:       db      LOG_ROWS
gx:             dw      0
gy:             db      0
gfg:            db      0
gbg:            db      0
rx:             dw      0
ry:             db      0
rw:             dw      0
rh:             db      0
rc:             db      0
ix_y:           db      0
img_w:          dw      0
img_h:          db      0
img_ramp:       db      0
handle:         db      0
handle2:        db      0
in_handle:      db      0
dir1:           db      0
dir2:           db      0
missing:        db      0
cfg_attr:       db      0
cfg_size:       dd      0
cfg_end:        dw      0
cfg_plan:       db      0
cfg_snap:       dw      0
cfg_out:        dw      0
cfg_dry:        db      0
rf_name:        dw      0                   ; replace_file: the file, its new and old names, the routine writing it
rf_new:         dw      0
rf_old:         dw      0
rf_emit:        dw      0
rf_len:         dw      0
rf_attr:        db      0
rf_have:        db      0
mn_have:        db      0                   ; enMenus.cfg (inst_menus.asm)
mn_plan:        db      0
mn_bak:         db      0
mn_attr:        db      0
mn_page:        db      0
mn_src:         db      0
mn_size:        dw      0
ex_size:        dw      0
mn_at:          dw      0
mn_hdr:         dw      0
mn_drop:        db      0
mn_ending:      ds      2
mn_end_len:     db      0
mn_len:         dw      0
mn_crc:         ds      4
ml_end:         dw      0
ml_blank:       db      0
mz_first:       dw      0
mz_opts:        dw      0
mz_end:         dw      0
mz_title:       db      0
mz_items:       db      0
mz_ours:        db      0
mz_ours_at:     dw      0
mz_at:          dw      0
em_at:          dw      0
em_drop:        db      0
st_have:        db      0
st_len:         dw      0
st_crc:         ds      4
bk_len:         dw      0
bk_crc:         ds      4
cfg_len:        dw      0
nxc_count:      db      0
nxc_bytes:      dw      0
nxc_first:      dw      0
nxc_first_len:  dw      0
run_start:      dw      0
ln_start:       dw      0
ln_next:        dw      0
ln_flags:       db      0
in_head:        db      0
tok_flags:      db      0
tok_len:        db      0
tok_ws:         db      0
tok_bad:        db      0
tok:            ds      3
dst_had:        db      0
dst_attr:       db      0
new_folder:     db      0
files_copied:   db      0
n_copied:       dw      0
n_updated:      dw      0
n_same:         dw      0
at_name:        dw      0
at_leaf:        dw      0
at_end:         dw      0
at_byte:        db      0
attr_name:      dw      0
attr_want:      db      0
crc_val:        dd      0
hash_want:      dd      0
heap_top:       ds      3
heap_at:        ds      3
ht_page:        db      0
ef_table:       dw      0
ef_left:        dw      0
hp_text:        dw      0                   ; heap_path's text,
hp_r:           dw      0                   ; and where it looks first in the release's table,
hp_i:           dw      0                   ; and the record's
ef_n:           db      0                   ; the entries looked at in this page (0: 256)
lr_handle:      db      0
lr_pos:         dw      0
lr_end:         dw      0
lr_len:         dd      0
lr_crc:         dd      0
lr_eof:         db      0
lr_long:        db      0
lr_any:         db      0
lp_crc:         dd      0
lp_size:        dd      0
lp_path:        dw      0
lp_hash:        dd      0
lp_fhash:       dd      0
lp_parts:       db      0
st_tmp:         dd      0
lst_head:       dw      0
lst_id:         dw      0
lst_add:        dw      0
r_count:        dw      0
r_nxc:          dw      0
r_bytes:        dd      0
r_loaders:      db      0
r_readme:       db      0                   ; RELEASE.TXT lists nxc/README.txt
loader_copied:  db      0                   ; the loader or its hand-off was written (copy_loaders)
launcher_copied: db      0
r_clips:        db      0                   ; the release's clip files (to 255)
clips_copied:   dw      0
clip_c:         dd      0
clip_mark:      dd      0
clip_dir:       ds      24                  ; the folder of the last clip file copied, there on the card
cf_at:          dw      0
cf_byte:        db      0
src_whole:      db      0                   ; open_source: the source by its whole name, no folder made current
clips_gone:     dw      0
upd_all:        db      0                   ; drop_update: 1 for REMOVE, every file of c:/nxcupd
upd_said:       db      0                   ; its step said
dc_all:         db      0
i_count:        dw      0
i_nxc:          dw      0
c_count:        dw      0
f_count:        dw      0
nxc_entries:    dw      0
inst_have:      db      0
rec_len:        dd      0
rec_crc:        dd      0
rec_id_ptr:     dw      0
rel_ok:         db      0
scan_files:     db      0
scan_folder:    dw      0
scan_count:     dw      0
own_cands:      db      0
own_needk:      db      0
pf_work:        db      0                   ; preflight_update: this entry has a share of the bar
sum32:          dd      0
out_write:      db      0
out_pos:        dw      0
out_len:        dd      0
out_crc:        dd      0
d32:            dd      0
d32_digit:      db      0
prog_on:        db      0
prog_what:      dw      0
prog_total:     dd      0
prog_done:      dd      0
prog_t0:        dw      0
prog_drawn_t:   dw      0
prog_drawn_w:   dw      0
ps_hi:          dw      0
pt_elapsed:     dw      0
div_q:          dd      0
div_r:          dw      0
have_loader:    db      0
have_line:      db      0
cfg_ok:         db      0
del_patches:    db      0
readme_copied:  db      0
readme_size:    dd      0
readme_there:   db      0
patches_done:   db      0
job:            db      0
grp_n:          db      0
grp_first:      dw      0
grp_end:        dw      0
grp_fold:       dw      0
grp_any:        db      0
grp_kinds:      db      0
grp_top:        db      0
grp_next:       dw      0
cnt_folders:    dw      0
cnt_top:        dw      0
ent_size_at:    dw      0
nxc_there:      db      0
menu_x:         dw      0
clk_units:      dw      0
clk_last:       db      0
in_pages:       ds      4                   ; the ident's: a chunk's page, then the palette stream's
snd_pages:      ds      SND_PAGES           ; then its sound's (freed with them: install.asm, ident_play)
        ASSERT  snd_pages == in_pages + 1 + IN_PAL_PAGES
snd_on:         db      0
snd_pg:         db      0
snd_pos:        dw      0
snd_left:       dd      0
snd_got:        dw      0
nex_handle:     db      $ff                 ; INSTALL.NEX's, which NEXLOAD writes here and leaves open
tail_ok:        db      0
src_own:        db      0                   ; the source is one of INSTALL.NEX's own files
src_left:       dd      0                   ; and this much of it is still to be read
own_ptr:        dw      0
opt_y:          db      0
grp_new:        db      0
grp_files:      ds      GROUP_MAX * 3       ; each: the R entry (2), its handle (1)
cnt_new:        dw      0
cnt_updated:    dw      0
cnt_removed:    dw      0
cnt_left:       dw      0
cnt_deleted:    dw      0
cnt_written:    dw      0
cnt_conflict:   dw      0
need:           dd      0
ent_i:          dw      0
cfg_crc:        dd      0
heap_tab:       ds      HEAP_PAGES
rtab:           ds      TAB_PAGES
itab:           ds      TAB_PAGES
ctab:           ds      TAB_PAGES
ftab:           ds      F_PAGES
pages1:         ds      SINGLE_PAGES
rel_id:         ds      ID_MAX + 1
inst_id:        ds      ID_MAX + 1
txt_page:       db      0                   ; the text page (inst_txt.asm)
pad_prev:       db      0                   ; the pad's buttons down at the last look (inst_pad.asm)
pad_off:        db      0                   ; joystick 1 in I/O mode: no pad read
nr05_was:       db      0                   ; NextREG $05 as INSTALL.NEX found it
dev_pad:        db      0                   ; 1: the pad was used last, 0: the keyboard (as INSTALL.NEX starts)
menu_at:        db      0                   ; the menu's bar: 0 to 3 the jobs, 4 the info
ask_at:         db      0                   ; a question's bar: 0 Yes, 1 No
ask_tab:        dw      0
bar_y:          db      0
bar_col:        dw      0                   ; a bar's colours: words (low), ground (high)
TXTBUF:         ds      TXT_MAX + 1         ; a text of it, copied out
SRC:            ds      272                 ; the folder INSTALL.NEX was opened from
EB:             ds      32
STATBUF:        ds      16
STAT2:          ds      16

PATH_SIZE       equ     800                 ; a folder (to 260), nxc/, a name (to 260), /, a name (to 260)
DIR_SIZE        equ     288                 ; F_READDIR's entry: attributes, a long name to 260 and 0, 8 more

; in bank 5, over the ULA's screen, which Layer 2 hides (the ident's sound uses 0x4000-0x4FFF while it plays: PA, PB
; and DIR1 are not used until it has)
PA              equ     $4000
PB              equ     PA + PATH_SIZE
DIR1            equ     PB + PATH_SIZE
        ASSERT  DIR1 + DIR_SIZE <= $5000
PC              equ     $5000               ; a path being made
LINEBUF         equ     PC + PATH_SIZE
DIR2            equ     LINEBUF + LINE_MAX + 2
scan_name       equ     DIR2 + DIR_SIZE
NUMBUF          equ     scan_name + 272
TIMEBUF         equ     NUMBUF + 12
cwd_now         equ     TIMEBUF + 48       ; the folder last made current, as given
BANK5_END       equ     cwd_now + PATH_SIZE
        ASSERT  BANK5_END <= $5b00

; browser.cfg, in its own page at 0x6000
CFG             equ     $6000
CFG_MAX         equ     $2000

; Mutable library selection and display paths.
c_nxc:          db      "c:/nxc",0
c_readme:       db      "c:/nxc/README.txt",0
c_nxc_slash:    db      "c:/nxc/",0
c_root:         db      "C:/",0
c_record:       db      "c:/nxc/INSTALLED.TXT",0
c_news:         db      "c:/nxc/NEWS.TXT",0
c_launch:       db      "c:/nxc/LAUNCH.DAT",0
c_show_dir:     db      "c:/nxc/_games/SHOW",0
c_drive:        db      "c:/",0

; Cached menu files. The directory and drive are fixed for one menu selection.
cfg_cached: db 0
cfg_stamp: ds 9
rel_cached: db 0
rel_stamp: ds 9
rec_cached: db 0
rec_stamp: ds 9
t_changed_file: db "Locally edited file. Move it before reinstalling: ",0
release_bytes: ds 4
boot_need:     ds 4
system_prefix: db "c:/",0
at_drive:      db 0
copy_requested: db 0
patch_need:     ds 4                        ; INSTALL's patches' bytes to copy, without the clips and the loader
error_label:   dw 0
error_path:    dw 0
pair_new: db 0
library_saved: db 'C'
library_hint:  db "5/C  Game library  "
library_label: db "C:/nxc",0
probe_letter: db 0

library_id:     ds 8
library_paired: db 0
library_marker_new: db "E:/NXCLIB.NEW",0
library_marker: db 'E:/NXCLIB.ID',0
