; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The update's shared equates (spec/UPDATE-PARTS.md): the parts, their places in c:/dot/NXC, the jump tables'
; entries, the results. Included once by nxc.asm, before part 1, so every part sees them.

SLOT_A          equ $6000                   ; I/O parts, MMU3
SLOT_B          equ $4000                   ; computing parts, MMU2
BASIC_MMU2      equ 10                      ; page 10, BASIC's, at 0x4000 whenever NextZXOS is called

; the parts after part 1: part N at PART2_AT + (N - 2) * 8K, 8K each, their tags in their last 4 bytes
P_NET           equ 2
P_HASH          equ 3
P_VER1          equ 4
P_VER2          equ 5
P_CHECK         equ 6
P_PLAN          equ 7
P_PLAN2         equ 8
P_APPLY         equ 9
TXT_AT          equ 0                       ; the launcher's texts' addresses: part 11's (launch_txt.asm)
P_DET           equ 10                      ; the launcher's own: favourites, recent, the detail card (launch_det.asm)
P_TXT           equ 11                      ; what the launcher says (launch_say.asm)
P_LAST          equ 11
DET_OPEN        equ $6000                   ; the detail part's entries (launch_det.asm)
DET_VIEW        equ $6003
DET_FAV         equ $6006
DET_PLAYED      equ $6009
DET_SAVE        equ $600c
DET_CARD        equ $600f
DET_CREDITS     equ $6012
DET_LAST        equ $6015
PARTS_END       equ $2000 + $8000 + (P_LAST - 1) * $2000     ; the file's length

; NET's entries (slot A)
net_open        equ SLOT_A + 0              ; A = 0 background, 1 foreground. A: E_OK or E_NO_ANSWER
net_close       equ SLOT_A + 3
net_get_mem     equ SLOT_A + 6              ; upd_url; DE where, BC room. A; BC the length
net_fetch       equ SLOT_A + 9              ; upd_url, upd_file, upd_size, upd_hash. A

; HASH's (slot B)
h_init          equ SLOT_B + 0
h_update        equ SLOT_B + 3              ; DE data, BC length (64 or less: one compression at most)
h_final         equ SLOT_B + 6              ; DE 32 bytes
h_save          equ SLOT_B + 9              ; DE H_STATE_SIZE bytes
h_load          equ SLOT_B + 12             ; DE a state from h_save
H_STATE_SIZE    equ 106

; VER1's (slot B)
v_start         equ SLOT_B + 0              ; DE the 289 bytes. A 0
v_step          equ SLOT_B + 3              ; A: 0 more to do, 1 genuine, 2 not genuine
V_MORE          equ 0
V_GENUINE       equ 1
V_FALSE         equ 2

; task_start's jobs
UJ_CHECK_BG     equ 0                       ; the daily check, with the list up
UJ_CHECK        equ 1                       ; .nxc check: the check, in the foreground
UJ_UPDATE       equ 2                       ; U and .nxc update
UJ_RECOVER      equ 3                       ; a plan left by a cut: finished at the open

; results: A from every entry, upd_result at the task's end
E_OK            equ 0
E_NO_RECORD     equ 1
E_NO_ANSWER     equ 2
E_STATUS        equ 3                       ; upd_status
E_PIECES        equ 4
E_NO_LENGTH     equ 5
E_RANGE         equ 6
E_NOT_GENUINE   equ 7
E_OLDER         equ 8
E_LIST_SIGNED   equ 9
E_LIST_FORM     equ 10
E_WRONG_COPY    equ 11                      ; upd_name
E_NEEDS         equ 12
E_FULL          equ 13                      ; upd_num
E_STOPPED       equ 14
E_CARD          equ 15
E_NO_LOADER     equ 16
E_CUT           equ 17
E_NO_RAM        equ 18
E_CANCEL        equ 19
E_UP_TO_DATE    equ 20
E_READY         equ 21                      ; upd_ready
E_LONG          equ 22                      ; upd_url
E_PLAN          equ 23
E_SAME_NAME     equ 24
E_UPDATED       equ 25                      ; upd_counts, the release in upd_u1
E_NOT_YET       equ 26                      ; a part still a stand-in
E_NO_UPDATE     equ 27                      ; the announcement answered 404: none published yet

; upd_phase: what U is doing, for its page
UP_CHECK        equ 0
UP_PLAN         equ 1
UP_FETCH        equ 2
UP_APPLY        equ 3
