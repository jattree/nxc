; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; The pad's arrows, for the hints that name its buttons: four glyphs beside the font, as character codes G_UP to
; G_RIGHT (draw_glyph). Each 8 bytes, a column each, bit 0 the top row; the last column and row blank, as the
; font's are. Included by the launcher (launch.asm) and INSTALL.NEX (install.asm), in bank 0.

G_UP            equ 128
G_DOWN          equ 129
G_LEFT          equ 130
G_RIGHT         equ 131

icon_arrows:
        db      $08, $0c, $7e, $7f, $7e, $0c, $08, $00     ; up
        db      $08, $18, $3f, $7f, $3f, $18, $08, $00     ; down
        db      $08, $1c, $3e, $7f, $1c, $1c, $1c, $00     ; left
        db      $1c, $1c, $1c, $7f, $3e, $1c, $08, $00     ; right
