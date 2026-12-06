; Fred polls G+H at $78f8. Restore the displaced instruction before resuming.
 DEVICE NOSLOT64K
 OPT --zxnext
 ORG $6000
BACKUP_PAGE equ 89
MENU_KEY_MASK equ 31
 MACRO pause_sound
 ENDM
 MACRO resume_sound
 ENDM
 MACRO draw_settings
 call show_cheats
 ENDM
 MACRO handle_settings
 call check_cheats
 ENDM
 jp site0
site0:
 push af
 ld a,$bf
 in a,($fe)
 bit 4,a
 jr nz,skip0
 ld a,$fd
 in a,($fe)
 bit 4,a
 call z,open_menu
skip0:
 pop af
 ld a,($8cab)
 and a
 jp $78f8
open_menu:
 ld (saved_sp),sp
 ld sp,$7ff0
 push bc
 push de
 push hl
 ld a,i
 push af
 di
 ld bc,$243b
 in a,(c)
 push af
 call menu
 pop af
 ld bc,$243b
 out (c),a
 pop af
 jp po,disabled
 pop hl
 pop de
 pop bc
 ld sp,(saved_sp)
 ei
 ret
disabled:
 pop hl
 pop de
 pop bc
 ld sp,(saved_sp)
 ret
save_mapping:
 ld bc,$243b
 ld a,$54
 out (c),a
 inc b
 in a,(c)
 ld (old_page),a
 ret
restore_mapping:
 ld a,(old_page)
 nextreg $54,a
 ret
old_page: db 0
show_cheats:
 call save_mapping
 nextreg $54,11
 ld a,($99c3)
 cp 0
 ld a,0
 jr nz,show0
 inc a
show0: ld de,$5919
 call state
 jp restore_mapping
check_cheats:
 ld a,$f7
 in a,($fe)
 bit 2,a
 jp z,toggle0
 ret
toggle0: call save_mapping
 nextreg $54,11
 ld a,($99c3)
 cp 0
 jr z,clear0
 nextreg $54,11
 ld a,0
 ld ($99c3),a
 jr done0
clear0:
 nextreg $54,11
 ld a,61
 ld ($99c3),a
done0: call restore_mapping
 call show_cheats
 jp release
 INCLUDE "runtime.inc"
home_art: INCBIN "home.rle"
options_art: INCBIN "options.rle"
menu_palette: db $00,$00,$00,$01,$24,$01,$45,$01,$69,$00,$fa,$00,$2f,$01,$ff,$01
