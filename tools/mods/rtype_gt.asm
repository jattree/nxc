; Glue for R-Type 1.2's Music, AY sound effects and Kempston mouse options: Goodboy & Tiboh's 2019 R-Type
; mod joined to Dean Woodyatt's R-Type 1.1 build. tools/mods/rtype_gt.py assembles it and lays it, with the
; authors' own code and data, over Dean's .nex. Nothing of the game or of the mod is in it.
;
; It sits in Dean's hook page (8K page 24, slot 1 at 0x2000-0x3FFF while the game runs), after the
; register block his start-up writes at 0x3E00-0x3E13. Dean's hooks end at 0x3A6F, his flag map and
; paint buffer take 0x3B00-0x3DBF.
;
; The mod paged its sound bank in at 0xC000 through port 7FFD. On the Next a 7FFD write maps the ROM
; over slots 0 and 1, which hides this page, so here every paging is a NEXTREG write to MMU6 and MMU7.
; Nothing here writes 7FFD.
;
; The sound bank lives in 16K bank 26 (8K pages 52 and 53), at 0xC000 as the mod had it. While it is
; mapped, the stack is this page's own, so the game's stack (in bank 0, at the top of memory) is never
; read or written through the sound bank.
;
; Assemble: sjasmplus --nologo --raw=rtype_gt.bin --sym=rtype_gt.sym rtype_gt.asm

        opt     --zxnext
        device  NOSLOT64K
        org     $3E40

SND_PAGE        equ 52                      ; 16K bank 26: the authors' sound bank, at 0xC000-0xFF9D
GAME_PAGE       equ 0                       ; bank 0, where the game keeps 0xC000-0xFFFF
P_INIT          equ $C684                   ; the authors' player: initialise
P_TICK          equ $C220                   ; one frame of music and its sound effects
P_TUNE          equ $C253                   ; start tune L
P_EFFECT        equ $C00C                   ; the effect the next tick starts (0 none)
LEVEL           equ $719C                   ; the level as a digit, '1' to '8'

; ---- Pause (Music and AY sound effects): 0x8B80 CALL pause replaces CALL C2C5 ---------------------------
; The game stops interrupts while it is paused, so the AY would hold its last note: put its three
; volumes to 0 first. Shared by both sound options, which are never on together.
pause:  push    af
        push    bc
        ld      a,8                         ; volume registers 8, 9 and 10
.vol:   ld      bc,$FFFD
        out     (c),a
        ld      b,$BF
        push    af
        xor     a
        out     (c),a
        pop     af
        inc     a
        cp      11
        jr      nz,.vol
        pop     bc
        pop     af
        jp      $C2C5
pause_end:

; ---- Music: one frame of the player, from the game's interrupt -----------------------------------------
; 0xBE2D CALL tick replaces LD HL,7A8A. The interrupt has already saved AF, BC, DE, HL, IX and IY.
tick:   ld      (saved_sp),sp
        ld      sp,stack_top
        nextreg $56,SND_PAGE
        nextreg $57,SND_PAGE+1
        ld      a,(ready)
        or      a
        jr      nz,.go
        inc     a                           ; the first frame: initialise, and the title tune, as the
        ld      (ready),a                   ; mod's own loader did before the game started
        call    P_INIT
        ld      l,8
        call    P_TUNE
.go:    ld      a,(effect)                  ; hand over the effect the game asked for (the mod's own)
        cp      $16
        jr      c,.ok
        and     $0F
.ok:    ld      (P_EFFECT),a
        call    P_TICK
        xor     a
        ld      (effect),a
        nextreg $56,GAME_PAGE
        nextreg $57,GAME_PAGE+1
        ld      sp,(saved_sp)
        ld      hl,$7A8A                    ; what the CALL replaced
        ret

; ---- Music: tune starts at the game's own moments ------------------------------------------------------
; Each replaces one instruction and does it first. Interrupts go off for the tune start and on after,
; as in the mod's own hooks.
life:   call    $8BAE                       ; 0x8646, a life starts: the level's own tune
        ld      a,(LEVEL)
        sub     '1'
        cp      8
        ret     nc
        jr      tune
title:  call    $8696                       ; 0x8634, the title after level 1 is in: the title tune
        ld      a,8
        jr      tune
cleared:
        ld      a,$0B                       ; 0xC299, a level done (it was its sound effect)
        jr      tune
over:   ld      a,$0A                       ; 0x92D0 and 0x92D6, mission over (they were sound effects)
        jr      tune
cont:   call    $FDF0                       ; 0x8BF0, the continue screen
        ld      a,$0E
        jr      tune
boss:   ld      ($7A8E),a                   ; 0x90B7, a boss is reached
        ld      a,$0D
        jr      tune
loaded: ld      a,1                         ; 0xFE93, after Dean's level load: level 8's boss tune may
        ld      (l8_boss),a                 ; play once more
        xor     a
        out     ($FE),a                     ; what the CALL replaced: XOR A, OUT (FE),A
        ret
l8:     ld      a,(l8_boss)                 ; level 8's own code (0xEFE0, bank 61 + 0x2B32), once a level
        or      a
        jr      z,.no
        xor     a
        ld      (l8_boss),a
        ld      a,$0F
        call    tune
.no:    ld      a,(iy+5)                    ; what the CALL replaced
        ret

; Start tune A. Keeps BC, DE, HL.
tune:   di
        ld      (saved_sp),sp
        ld      sp,stack_top
        push    hl
        push    de
        push    bc
        ld      l,a
        nextreg $56,SND_PAGE
        nextreg $57,SND_PAGE+1
        ld      a,(ready)
        or      a
        jr      nz,.go
        inc     a
        ld      (ready),a
        push    hl
        call    P_INIT
        pop     hl
.go:    call    P_TUNE
        nextreg $56,GAME_PAGE
        nextreg $57,GAME_PAGE+1
        pop     bc
        pop     de
        pop     hl
        ld      sp,(saved_sp)
        ei
        ret

ready:  db      0                           ; the player has been initialised
effect: db      0                           ; the effect the game asked for since the last frame (the mod's F87C)
l8_boss:
        db      0                           ; level 8's boss tune still to play
saved_sp:
        dw      0
stack:  ds      96
stack_top:
glue_end:
        assert  glue_end <= $4000
