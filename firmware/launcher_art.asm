; Made by tools/launcher_art.py: do not edit. The launcher's own art, beside install_art.asm's: the big
; digits of the count, and the 8x8 icons (see the script for the formats).

DIGIT_H         equ 17

img_digits:
        dw      img_d0,img_d1,img_d2,img_d3,img_d4,img_d5,img_d6,img_d7,img_d8,img_d9

img_d0:  dw 14 : db 17
        db      $00,$00,$00,$00,$00,$00,$fc,$ff,$00,$00,$c0,$ff,$ff,$0f,$00,$f0
        db      $ff,$ff,$3f,$00,$f0,$ff,$ff,$3f,$00,$fc,$0f,$c0,$ff,$00,$fc,$03
        db      $00,$ff,$00,$fc,$03,$00,$ff,$00,$fc,$0f,$c0,$ff,$00,$f0,$ff,$ff
        db      $3f,$00,$f0,$ff,$ff,$3f,$00,$c0,$ff,$ff,$0f,$00,$00,$f0,$3f,$00
        db      $00,$00,$00,$00,$00,$00

img_d1:  dw 9 : db 17
        db      $00,$00,$00,$00,$00,$fc,$00,$00,$00,$00,$fc,$03,$00,$00,$00,$fc
        db      $03,$00,$00,$00,$fc,$ff,$ff,$ff,$00,$fc,$ff,$ff,$ff,$00,$fc,$ff
        db      $ff,$ff,$00,$fc,$ff,$ff,$ff,$00,$00,$00,$00,$00,$00

img_d2:  dw 12 : db 17
        db      $00,$00,$00,$00,$00,$f0,$00,$00,$3f,$00,$f0,$03,$c0,$ff,$00,$fc
        db      $03,$f0,$ff,$00,$fc,$03,$fc,$ff,$00,$fc,$c3,$ff,$ff,$00,$fc,$ff
        db      $ff,$ff,$00,$fc,$ff,$3f,$ff,$00,$fc,$ff,$0f,$ff,$00,$f0,$ff,$03
        db      $ff,$00,$c0,$3f,$00,$ff,$00,$00,$00,$00,$00,$00

img_d3:  dw 12 : db 17
        db      $00,$00,$00,$00,$00,$f0,$00,$00,$3f,$00,$fc,$03,$00,$ff,$00,$fc
        db      $c3,$0f,$ff,$00,$fc,$c3,$0f,$ff,$00,$fc,$f3,$0f,$ff,$00,$fc,$ff
        db      $0f,$ff,$00,$fc,$ff,$ff,$ff,$00,$f0,$ff,$ff,$3f,$00,$c0,$0f,$fc
        db      $3f,$00,$00,$00,$f0,$0f,$00,$00,$00,$00,$00,$00

img_d4:  dw 14 : db 17
        db      $00,$00,$00,$00,$00,$00,$00,$fc,$00,$00,$00,$c0,$ff,$03,$00,$00
        db      $fc,$ff,$03,$00,$c0,$ff,$ff,$03,$00,$f0,$ff,$fc,$03,$00,$fc,$0f
        db      $fc,$03,$00,$fc,$ff,$ff,$ff,$00,$fc,$ff,$ff,$ff,$00,$fc,$ff,$ff
        db      $ff,$00,$fc,$ff,$ff,$ff,$00,$00,$00,$fc,$03,$00,$00,$00,$fc,$03
        db      $00,$00,$00,$00,$00,$00

img_d5:  dw 11 : db 17
        db      $00,$00,$00,$00,$00,$fc,$ff,$03,$ff,$00,$fc,$ff,$03,$ff,$00,$fc
        db      $ff,$03,$ff,$00,$fc,$ff,$03,$ff,$00,$fc,$f3,$03,$ff,$00,$fc,$f3
        db      $ff,$ff,$00,$fc,$f3,$ff,$3f,$00,$fc,$c3,$ff,$0f,$00,$00,$00,$ff
        db      $03,$00,$00,$00,$00,$00,$00

img_d6:  dw 13 : db 17
        db      $00,$00,$00,$00,$00,$00,$f0,$ff,$00,$00,$00,$ff,$ff,$0f,$00,$c0
        db      $ff,$ff,$3f,$00,$f0,$ff,$ff,$ff,$00,$fc,$f3,$03,$ff,$00,$fc,$f3
        db      $03,$ff,$00,$fc,$f3,$03,$ff,$00,$fc,$f3,$ff,$ff,$00,$fc,$f3,$ff
        db      $3f,$00,$30,$c0,$ff,$0f,$00,$00,$00,$ff,$03,$00,$00,$00,$00,$00
        db      $00

img_d7:  dw 12 : db 17
        db      $00,$00,$00,$00,$00,$fc,$00,$00,$00,$00,$fc,$03,$00,$00,$00,$fc
        db      $03,$00,$ff,$00,$fc,$03,$fc,$ff,$00,$fc,$f3,$ff,$ff,$00,$fc,$ff
        db      $ff,$ff,$00,$fc,$ff,$ff,$3f,$00,$fc,$ff,$ff,$00,$00,$fc,$ff,$00
        db      $00,$00,$f0,$03,$00,$00,$00,$00,$00,$00,$00,$00

img_d8:  dw 13 : db 17
        db      $00,$00,$00,$00,$00,$00,$00,$f0,$0f,$00,$c0,$3f,$fc,$3f,$00,$f0
        db      $ff,$ff,$3f,$00,$f0,$ff,$ff,$ff,$00,$fc,$ff,$ff,$ff,$00,$fc,$c3
        db      $0f,$ff,$00,$fc,$c3,$0f,$ff,$00,$fc,$ff,$ff,$ff,$00,$f0,$ff,$ff
        db      $3f,$00,$f0,$ff,$ff,$3f,$00,$c0,$0f,$fc,$03,$00,$00,$00,$00,$00
        db      $00

img_d9:  dw 13 : db 17
        db      $00,$00,$00,$00,$00,$00,$ff,$00,$00,$00,$f0,$ff,$0f,$3f,$00,$f0
        db      $ff,$0f,$ff,$00,$fc,$ff,$0f,$ff,$00,$fc,$c3,$3f,$ff,$00,$fc,$c3
        db      $3f,$ff,$00,$fc,$c3,$cf,$ff,$00,$fc,$ff,$ff,$3f,$00,$f0,$ff,$ff
        db      $3f,$00,$c0,$ff,$ff,$03,$00,$00,$fc,$3f,$00,$00,$00,$00,$00,$00
        db      $00

icon_new:
        db      $ff,$81,$bd,$89,$91,$bd,$81,$ff

icon_upd:
        db      $ff,$81,$9d,$a1,$a1,$9d,$81,$ff

icon_palette:
        db      $3c,$42,$b5,$b1,$81,$45,$22,$1c

icon_frame:
        db      $ff,$81,$bd,$b9,$b1,$a1,$b1,$ff

icon_note:
        db      $00,$60,$70,$70,$3f,$01,$02,$04

icon_star:
        db      $08,$d8,$7c,$3f,$7c,$d8,$08,$00

icon_ellipsis:
        db      $60,$60,$00,$60,$60,$00,$60,$60
