; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NXC contributors
;
; The launcher's variables and buffers, in bank 2 below its stack: read in with it from the file, so that each run
; starts from these values. Part of nxc.asm's launcher (launch.asm).

TITLE_MAX       equ     64
; some of the buffers first, between the code's end and the page the vectors start
SBUF:           ds      TITLE_MAX + 2       ; a text cut to fit
LBUF:           ds      TITLE_MAX + 2       ; and the rest of one
TAGBUF:         ds      8
STATBUF:        ds      16
cellb:          ds      8
mbuf:           ds      8
        ALIGN   256
im2_table:                                  ; the Next's vectors 0 to 15 (NextREG $C0: from 0)
        dw      nop_isr, nop_isr, nop_isr, nop_isr, nop_isr, nop_isr, nop_isr, nop_isr
        dw      nop_isr, nop_isr, nop_isr, frame_isr, nop_isr, nop_isr, nop_isr, nop_isr
frames:         dw      0                   ; frame interrupts since the start
latch_on:       db      0                   ; the frame latches keys (the list is up)
key_latch:      db      0                   ; a key that went down, not taken yet
latch_caps:     db      0                   ; CAPS SHIFT with it
isr_prev:       db      0                   ; the key down at the frame before
pad_prev:       db      0                   ; the joystick's buttons down at the frame before
hold_on:        db      0                   ; FIRE timed (the list: latch_list)
fire_st:        db      0                   ; 1: FIRE down and timed from fire_t, 2: its hold taken
fire_t:         dw      0
dev_pad:        db      0                   ; 1: the pad was used last, 0: the keyboard (as the launcher starts)
pad_off:        db      0                   ; joystick 1 in I/O mode: no pad read (pad_mode)
dev_new:        db      0                   ; dev_pad changed: the hints that name keys to draw again
box_on:         db      0                   ; the actions box is up (launch_box.asm)
last_game:      dw      0                   ; the game played last, $FFFF none (DET_LAST)
job:            db      0
mmu3:           db      $ff
my_count:       db      0
l2_page:        db      0                   ; Layer 2's first page,
l2_bank:        db      0                   ; and its 16K bank
pic_page:       db      0
fh:             db      0                   ; handles; 0: not open
dh:             db      0
pic_fh:         db      0                   ; the picture's patch,
pic_gh:         db      0                   ; and its game file
pic_from:       db      0                   ; the one pic_piece reads
at_name:        dw      0
at_leaf:        dw      0
at_end:         dw      0
at_byte:        db      0
at_drive:       db      0                   ; the default drive as at last made it
line_call:      dw      0
line_len:       dw      0
line_over:      db      0
line_room:      dw      0
text_n:         db      0
text_off:       dw      0
line_at:        ds      4                   ; where GAMES.TXT's line starts in the file
acc_fh:         db      0                   ; GAMES.TXT, open for the files a game accepts (targets_prepare)
acc_keep:       db      0                   ; 1: left open for the next game (scan_all)
acc_to:         dw      0
cache_game:     dw      0                   ; LAUNCH.DAT: the game next,
cache_end:      dw      0                   ; and the piece's end
cache_n:        dw      0                   ; the games it holds
cache_at:       dw      0                   ; the list's game to look for its next from
cache_kept:     db      0                   ; games GF_KEPT
line_from:      ds      4                   ; GAMES.TXT's sums where the line starts,
line_n:         dw      0                   ; and its length so far, its end with it
hash_page:      db      0                   ; the list's folders by their names' hashes, while it is read
news_flag:      db      0
games_lost:     dw      0                   ; games there was no room for
games_seen:     db      0
game_count:     dw      0
ready_count:    dw      0
cur_line:       dw      0
date_n:         db      0
loader_date:    ds      9                   ; "26.11.30", or 0
scan_t0:        dw      0
scan_frames:    dw      0                   ; how long looking at every folder took
scan_ready:     db      0
single_seen:    db      0
pick_prio:      db      0
pick_set:       db      $ff
target_n:       db      0
item_n:         db      0
cur_t:          db      0
cur_f:          db      0
cur_sna:        db      0
dir_len:        ds      4
out_len:        dw      0
held:           db      0                   ; the key held, 0 none
caps:           db      0
repeat_at:      dw      0
moved_at:       dw      0                   ; when the cursor last moved
all_mode:       db      0                   ; 1: every game, not only those ready
view_n:         dw      0
cursor:         dw      0                   ; in the view
top:            dw      0                   ; the view's first row shown
drawn_top:      dw      $ffff
pic_state:      db      0
pic_game:       dw      0
pic_file:       db      0
pic_files:      db      0
pic_part:       db      0
pic_name:       dw      0
pic_pos:        ds      4
pic_left:       ds      4
psize:          ds      4
glen:           ds      4
wpos:           ds      4
blk_pos:        ds      4
blk_len:        ds      4
work32:         ds      4
s_wi:           db      0                   ; S_WORK's i and j, in this order
s_wj:           db      0
s_bi:           db      0                   ; S_BASE's
s_bj:           db      0
s_idx:          db      0
zx_sp:          dw      0
zx_last:        dw      0
eight:          dd      8
three:          dd      3
check_at:       dd      22
file_header:    dd      FILE_HEADER
; the screen's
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
img_col:        db      0
text_x:         dw      0
text_y:         db      0
row_y:          db      0
bar_w:          dw      0
cell_x:         dw      0
cell_y:         db      0
cell_ink:       ds      3
cell_paper:     ds      3
nbuf:           ds      5                   ; a cell column's five Ns
mx:             ds      40                  ; its 8 rows' 5 Mx each
num_buf:        ds      8
row_at:         dw      0
row_game:       dw      0
row_flags:      db      0
row_bg:         db      0
row_fg:         db      0
drawn_cursor:   dw      0
bar_y:          db      0                   ; the bar's top row on the screen as drawn, bar_to where it goes (glide)
bar_to:         db      0
glide_frame:    db      0
glide_row:      db      0
row_split:      db      0                   ; draw_row: the bar over a part of the row, split_top to split_end - 1
split_top:      db      0
split_end:      db      0
gsplit:         db      0                   ; draw_icon: split there
glint_x:        dw      0                   ; the glint's left column, 0 while none runs
glint_at:       dw      0                   ; the frame the next starts
glint_frame:    db      0
det_page:       db      0                   ; the detail part's lines (launch_det.asm), for page_show
det_count:      dw      0                   ; how many
pg_mode:        db      0                   ; page_show: 0 the card, 1 the credits
pg_first:       dw      0                   ; the card's first line shown

keep_game:      dw      0
needs_rows:     db      0
needs_t:        db      0
needs_mask:     db      0
lines_sum:      db      0                   ; lines_of sums what it reads (GAMES.TXT)
sum_acc:        ds      4                   ; the sums: a, then b
games_len:      ds      4                   ; GAMES.TXT's length,
games_sum:      ds      4                   ; and sum (in this order: write_cache)
folders_n:      dw      0                   ; c:/nxc's folders,
folders_sum:    ds      4                   ; and the sum of their names
cache_len:      dw      0
cache_dirty:    db      0                   ; a change the cache does not have yet
bg_on:          db      0                   ; the pass over the folders after the cache
bg_next:        dw      0
rc_game:        dw      0                   ; recheck's game,
rc_ready:       db      0                   ; and what it was
rc_needs:       dw      0
rc_before:      dw      0
rc_row:         dw      0
nb_count:       db      0                   ; note_needs: the fewest missing so far,
nb_t:           db      0                   ; its target
nb_mask:        db      0                   ; and its files
sh_w:           db      0
pub_src:        dw      0
pub_year:       db      0
scan_done:      dw      0
cell_cx:        db      0
cell_kx:        db      0
cell_py:        db      0
cb_r:           dw      0
cb_g:           dw      0
cb_b:           dw      0
HEADBUF:        ds      FILE_HEADER
TGTBUF:         ds      TARGET_FIXED
TBUF:           ds      TITLE_MAX + 1
target_files:   ds      TARGETS_MAX
target_have:    ds      TARGETS_MAX
PA:             ds      PATH_SIZE
NAMEBUF:        ds      PATH_SIZE           ; a name NextZXOS is given
DIRBUF:         ds      DIR_SIZE
CELLROW:        ds      8 * 32 + 32         ; a row of cells: its 8 lines, then its attributes
cell_mask:      db      $1f                 ; the rows of each cell's five drawn (bit 0 the top)
cell_rm:        db      0
rv_line:        db      0                   ; pixel lines loaded, in a tape's order
rv_attr:        db      0                   ; character rows coloured
rv_pilot:       db      0                   ; frames of the pilot's stripes left
rv_t:           db      0                   ; the frame last worked in
rv_p:           db      0
rv_k:           db      0
rapid:          db      0                   ; the last move came quickly after the one before
last_move:      dw      0
st_roll:        db      0                   ; stripes
st_seed:        db      1
st_n:           dw      0
st_hi:          db      0
st_y:           db      0
st_h:           db      0
st_org:         db      0
card_st:        db      0
gscale:         db      1
bn_x:           dw      0
bn_y:           db      0
tag_col:        db      0
pub_w:          db      0
nl_w:           db      0
pic_t0:         dw      0                   ; when the picture's work began
pic_carded:     db      0                   ; its card says "Checking picture"
check_after:    db      CHECK_AFTER
opts:           db      OPT_IDENT | OPT_INTRO   ; the ident and the counts (the test harness turns them off)
intro_on:       db      0                   ; the counts when the launcher opens
intro_k:        db      0
intro_tk:       dw      0
intro_v:        dw      0
cat_games:      dw      0                   ; GAMES.TXT's counts, in this order (intro_value)
cat_patches:    dw      0
cat_enhanced:   dw      0
cat_cheats:     dw      0
glow_at:        db      $ff
ident_on:       db      0                   ; the Fogjaw ident
ident_shown:    db      0
ident_t0:       dw      0
ident_last:     db      0
ident_held:     db      0
ident_ring:     db      0
games_rows:     dw      0                   ; GAMES.TXT's lines after its first
show_ok:        db      0                   ; SHOW.IDX: 0 not read yet, 1 good, 2 not to be used
show_fh:        db      0                   ; it, open while the launcher runs
show_ch:        db      0                   ; the playing clip's chunk
show_page:      db      0                   ; the media page
show_len:       ds      4
show_head:      ds      SH_HEAD
show_at:        ds      4
show_try:       ds      SH_ENTRY
show_rec:       ds      5                   ; a record's head
show_bad:       dw      $ffff               ; a game whose clip failed
zx_mem:         db      0                   ; the ZX0 decoder: 0 a patch's stream, 1 memory
zx_limit:       dw      -PIC_END
        ALIGN   256
S_WORK:         ds      256                 ; the state being made
S_BASE:         ds      256                 ; a state kept: the game's, then the master key's
IOBUF_SIZE      equ     $0800
IOBUF:          ds      IOBUF_SIZE          ; ending on a page
OUTBUF          equ     IOBUF               ; the hand-off file being made (write_handoff, at the end: IOBUF is free then)
        ASSERT  128 + 3 + 7 + 260 + 3 + 262 + 1 <= IOBUF_SIZE
ZBUF_END        equ     $
ZBUF_SIZE       equ     $0400
ZBUF            equ     ZBUF_END - ZBUF_SIZE
        ASSERT  (ZBUF_END & $ff) == 0
