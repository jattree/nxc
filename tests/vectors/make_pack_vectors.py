#!/usr/bin/env python3
"""Writes the packed .nex vectors in this folder (spec, "PAK1", "PKS1", "A packed .nex", and INF1's colours_on), from the
made-up 128K game of tests/test_nexclash_pack.py, with a SET3 too (vector_pack_set3.nxc): nothing in them comes from any
game. The same output every time, from
fixed bytes standing in for the fresh random key and nonce. Needs the zx0 compressor; checking them does not.

    python tests/vectors/make_pack_vectors.py
"""
import hashlib, json, sys, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
sys.path.insert(0, str(HERE.parent))
import nxc  # noqa: E402
import test_nexclash_pack as P  # noqa: E402

NONCE = bytes(range(0x50, 0x60))
MASTER = bytes(range(0xD0, 0xE0))
# keys pressed on the menu (1 Lives, 2 the fix, 3 the colours line, 4 Smooth) and what nxc.py is given for them
CHOICES = {"nothing": {}, "Red": dict(colours="Red"), "Smooth": dict(toggles=["Smooth"]), "Red and Smooth": dict(colours="Red", toggles=["Smooth"]),
           "Lives": dict(chosen=[1]), "Red and Lives": dict(colours="Red", chosen=[1])}
SET3_CHOICES = {"nothing": {}, "Enhanced": dict(colours="Enhanced"), "Enhanced and Smooth": dict(colours="Enhanced", toggles=["Smooth"]),
                "Enhanced and Lives": dict(colours="Enhanced", chosen=[1])}


def digest(data):
    return dict(length=len(data), crc32="%08x" % zlib.crc32(data), md5=hashlib.md5(data).hexdigest())


def main() -> None:
    patch, game = P.made_up(nonce=NONCE, master=MASTER, info=dict(colours_label="Red", colours_on="Default look"))
    patch = nxc.with_pak(patch, game)
    (HERE / "pack_game.z80").write_bytes(game)
    (HERE / "vector_pack.nxc").write_bytes(patch)
    st = nxc.check_key(patch, game)[0]
    bl = nxc.blocks(patch)[1]
    pks = {d[0]: st.block(nxc.PKS_TAG, d[0])(d[1:]).hex() for t, d in bl if t == nxc.PKS_TAG}
    plain = {"PAK1": st.block(nxc.PAK_TAG)(dict(bl)[nxc.PAK_TAG]).hex(), "PKS1": {str(k): v for k, v in pks.items()}}
    expected = {}
    for name, kw in CHOICES.items():
        bare = nxc.apply(patch, game=game, **kw)
        packed = nxc.apply_packed(patch, game, **kw)
        expected[name] = dict(bare=digest(bare), packed=digest(packed))
    # The same game and options with banks 14, 15, 21 and 27 left out of the build, on a Next whose highest bank is 39,
    # the build's last: M0 in bank 14, the lowest the build does not list, a chunk's banks 15 and 21, and streams kept in
    # bank 27, a spare bank.
    holes, _ = P.made_up(nonce=NONCE, master=MASTER, extra=[b for b in range(8, 40) if b not in (14, 15, 21, 27)])
    holes = nxc.with_pak(holes, game)
    (HERE / "vector_pack_m0.nxc").write_bytes(holes)
    m0 = {"patch_md5": hashlib.md5(holes).hexdigest(), "ram_top": 39, "expected": {}}
    for name, kw in CHOICES.items():
        m0["expected"][name] = dict(bare=digest(nxc.apply(holes, game=game, **kw)), packed=digest(nxc.apply_packed(holes, game, ram_top=39, **kw)))
    # The same game with Enhanced, a SET3 adding banks 40 to 45, in place of Red (since 26.12.04): its PKS1, and the
    # stub applying its chunks on the banks it adds, bank 45 holding its own chunk's stream; and (since 26.12.05) its
    # chunks on BNK1 banks 9 and 20, their entries in its PKS1 and the stub applying them after each bank's stream.
    big, game3 = P.made_up(nonce=NONCE, master=MASTER, big=True)
    assert game3 == game
    big = nxc.with_pak(big, game)
    (HERE / "vector_pack_set3.nxc").write_bytes(big)
    st3, bl3 = nxc.check_key(big, game)[:2]
    stream = nxc.big_sets(big)[0]["stream"]
    d3 = next(d for t, d in bl3 if t == nxc.PKS_TAG and d[0] == stream)
    pks3 = nxc.parse_pak(st3.block(nxc.PKS_TAG, stream)(d3[1:]))
    set3 = {"patch_md5": hashlib.md5(big).hexdigest(), "stream": stream, "added": sorted(P.BIG_ADDED),
            "bnk1": sorted(set(pks3) - set(P.BIG_ADDED)), "PKS1": st3.block(nxc.PKS_TAG, stream)(d3[1:]).hex(), "expected": {}}
    for name, kw in SET3_CHOICES.items():
        set3["expected"][name] = dict(bare=digest(nxc.apply(big, game=game, **kw)), packed=digest(nxc.apply_packed(big, game, **kw)))
    desc, _ = nxc.menu_description(patch)
    vectors = dict(comment="Made by make_pack_vectors.py from synthetic bytes. Nothing here comes from any game.",
                   nonce=NONCE.hex(), master_key=MASTER.hex(), patch_md5=hashlib.md5(patch).hexdigest(),
                   files={"pack_game.z80": dict(md5=hashlib.md5(game).hexdigest(), length=len(game))},
                   menu_keys="1 Lives (bank 30), 2 the clash fix, 3 the colours line (Red: banks 9, 20 and 2; INF1 colours_on 'Default look'), "
                             "4 Smooth (bank 12, all zeros in the build, so no stream of its own)",
                   ram_top=nxc.NEXT_2MB, plaintext=plain, expected=expected,
                   description=desc.hex(), menu_nex=digest(nxc.apply_menu(patch, game)),
                   m0_in_a_bank_not_listed=dict(file="vector_pack_m0.nxc", **m0),
                   set3=dict(file="vector_pack_set3.nxc", menu_keys="as above, but 3 the colours line is Enhanced, a SET3 "
                             "adding banks 40 to 45, with chunks on BNK1 banks 9 and 20 too", **set3))
    (HERE / "vectors_pack.json").write_text(json.dumps(vectors, indent=1) + "\n")


if __name__ == "__main__":
    main()
