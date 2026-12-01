; SPDX-License-Identifier: GPL-3.0-or-later
; Copyright (C) 2026 NextTang contributors
;
; Part 3 of c:/dot/NXC, HASH (spec/UPDATE-PARTS.md): BLAKE2s-256 streaming, the update's file hash, in slot B at
; 0x4000. nxc.asm includes it between disp $4000 and ent. Pure computation: its state lives in this page, so a hash
; goes on from one call to the next while the page is kept. Every pointer given is outside 0x4000-0x5FFF.
;
;   h_init    0x4000                            a new hash
;   h_update  0x4003  DE = data, BC = length    HL comes back past the data; 64 bytes or fewer: one compression
;                                               at most, 4.1 ms (5.1 ms with the 28 MHz wait state)
;   h_final   0x4006  DE = 32 bytes             the digest
;   h_save    0x4009  DE = H_STATE_SIZE bytes   the state copied out
;   h_load    0x400C  DE = a state from h_save  the hash goes on from it
;
; Every register but IX, IY and the alternate set may change. Interrupts may be on or off; they are off at most for
; one of a compression's ten rounds (10K T-states, under 0.5 ms) and come back as they were.

        jp      blake2s_init                ; h_init
        jp      uh_update                   ; h_update
        jp      blake2s_final               ; h_final
        jp      uh_save                     ; h_save
        jp      uh_load                     ; h_load

uh_update:
        ex      de,hl
        jp      blake2s_update

uh_save:
        ld      hl,blake2s_state
        ld      bc,BLAKE2S_STATE_SIZE
        ldir
        ret

uh_load:
        ex      de,hl
        ld      de,blake2s_state
        ld      bc,BLAKE2S_STATE_SIZE
        ldir
        ret

        IFNDEF  CRYPTO_LIB
        DEFINE  CRYPTO_LIB
        ENDIF
        include "crypto/blake2s.asm"

        ASSERT  H_STATE_SIZE == BLAKE2S_STATE_SIZE
        ASSERT  $ <= $5FFC
uh_end:
        block   $5FFC - $, 0
        db      "NXH1"
