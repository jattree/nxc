"""tools/show_pack.py: the launcher's show pack (spec/SHOW-FORMAT.md). The encoder gives back its frames bit for bit, the
index's bounds and checksums hold and refuse damage, the packer takes only rendered frames, and the committed vectors
decode to their frames."""
from __future__ import annotations

import json
import os
import random
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import show_pack as S  # noqa: E402

VECTORS = HERE / "vectors" / "show"
INK = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
GAMES = (b"NXC games 1\r\n"
         b"Alpha\tAlpha (1984)(Nobody)\tAlpha (1984)(Nobody).nxc\tNobody\t1.0\t\t\t0\talpha.z80*49179\r\n"
         b"Beta\tBeta (1985)(Nobody)\tBeta (1985)(Nobody).nxc\tNobody\t1.0\t\t\t0\tbeta.z80*49179\r\n")
ZX0 = os.environ.get("NXC_ZX0_DIR") or str(ROOT / "tools" / "zx0bin")
HAVE_ZX0 = os.path.exists(os.path.join(ZX0, "zx0"))


def moving(w: int, h: int, n: int, seed: int = 1) -> list[bytes]:
    """Scenery stripes, a few blocks moving at their own speeds, now and then a noisy patch: frames as a game's."""
    rnd = random.Random(seed)
    blocks = [(rnd.randrange(w), rnd.randrange(h), rnd.choice((-3, -1, 1, 2)), rnd.choice((-2, 0, 1)), rnd.choice(INK))
              for _ in range(4)]
    out = []
    for t in range(n):
        f = bytearray(INK[(y // 8 + t // 20) % 8] for y in range(h) for _ in range(w))
        for bx, by, dx, dy, c in blocks:
            for y in range(10):
                for x in range(12):
                    f[((by + dy * t + y) % h) * w + (bx + dx * t + x) % w] = c
        if t % 7 == 3:
            for _ in range(rnd.randrange(200)):
                f[rnd.randrange(w * h)] = rnd.choice(INK)
        out.append(bytes(f))
    return out


def write_source(path: Path, pics: list[bytes], w: int, h: int, **meta) -> Path:
    path.mkdir(parents=True)
    fields = {"folder": "Alpha (1984)(Nobody)", "patch": "Alpha (1984)(Nobody).nxc", "type": "reel", "build": "enhanced",
              "fps": 50, "frames": len(pics), "width": w, "height": h, "origin": "made by the test"}
    fields.update(meta)
    import json
    (path / "show.json").write_text(json.dumps(fields))
    for i, f in enumerate(pics):
        S.png_of_frame(str(path / ("%04d.png" % i)), f, w, h)
    return path


class Encoder(unittest.TestCase):
    def test_round_trip_bit_for_bit(self):
        for w, h, n in ((160, 120, 30), (128, 96, 12), (7, 5, 9), (1, 1, 3)):
            frames = moving(w, h, n, seed=w * h)
            data, loop, largest = S.encode(frames, w, h)
            shown, loop_at = S.play(data, w, h, n, True)
            self.assertEqual(shown, frames)
            self.assertLessEqual(largest, S.DECODED_MAX)

    def test_every_record_fits_a_page_and_a_big_key_frame_is_split(self):
        rnd = random.Random(5)
        noise = [bytes(rnd.choice(INK) for _ in range(160 * 120)) for _ in range(3)]
        data, _, _ = S.encode(noise, 160, 120)
        recs = list(S.iter_records(data))
        self.assertTrue(all(len(p) + S.REC_HEAD <= S.RECORD_MAX for _, _, p in recs))
        self.assertTrue(recs[0][1] & S.R_KEY and recs[0][1] & S.R_MORE)
        self.assertEqual(S.play(data, 160, 120, 3, True)[0], noise)

    def test_loop_record_brings_back_frame_0_and_the_offset_is_frame_1(self):
        frames = moving(40, 30, 8)
        data, loop, _ = S.encode(frames, 40, 30)
        recs = list(S.iter_records(data))
        self.assertTrue(recs[-1][1] & S.R_LOOP)
        self.assertEqual(recs[1][0], loop)
        canvas = bytearray(frames[-1])
        S.apply(canvas, recs[-1][2], 40, 30)
        self.assertEqual(bytes(canvas), frames[0])

    def test_still_frames_cost_one_end_mark(self):
        frames = [moving(20, 20, 1)[0]] * 4
        data, _, _ = S.encode(frames, 20, 20)
        sizes = [len(p) for _, _, p in S.iter_records(data)]
        self.assertEqual(sizes[1:], [1, 1, 1, 1])

    def test_fills_and_spans(self):
        old = bytes(40)
        new = bytes([0] * 3 + [0x1C] * 20 + [5, 6, 7] + [0] * 14)
        spans = S.column_spans(old, new)
        self.assertEqual([(y, len(d), f) for y, d, f in spans], [(3, 20, True), (23, 3, False)])
        self.assertEqual(S.column_spans(old, old), [])

    @unittest.skipUnless(HAVE_ZX0, "needs the zx0 compressor (NXC_ZX0_DIR)")
    def test_zx0_round_trip(self):
        os.environ.setdefault("NXC_ZX0_DIR", ZX0)
        frames = moving(160, 120, 10, seed=9)
        data, _, largest = S.encode(frames, 160, 120, zx0=True)
        self.assertTrue(any(f & S.R_ZX0 for _, f, _ in S.iter_records(data)))
        self.assertEqual(S.play(data, 160, 120, 10, True)[0], frames)
        self.assertLess(len(data), len(S.encode(frames, 160, 120)[0]))

    def test_colours(self):
        self.assertEqual(S.index_of((255, 0, 255)), 0xE3)
        self.assertEqual(S.index_of((0, 36, 109)), S.TRANSPARENT_TO)       # never the transparent index
        for i in range(256):
            if i not in (S.TRANSPARENT, 0xFF):
                self.assertEqual(S.index_of(S.rgb_of(i)), i)


class Index(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.reel = moving(64, 48, 20)
        src = [write_source(self.tmp / "a", self.reel, 64, 48),
               write_source(self.tmp / "b", [self.reel[0], self.reel[5]], 64, 48, type="wipe", build="both",
                            folder="Beta (1985)(Nobody)", patch="Beta (1985)(Nobody).nxc")]
        self.show = self.tmp / "show"
        S.encode_sources([str(x) for x in src], str(self.show), say=lambda *a: None)
        self.out = self.tmp / "out"
        self.names = S.release_pack(GAMES, str(self.show), str(self.out), say=lambda *a: None)
        self.idx = (self.out / "SHOW.IDX").read_bytes()
        self.files = {n: (self.out / n).read_bytes() for n in self.names[1:]}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_reads_back(self):
        alpha = "SHOW/A/%s.PAK" % S.file_name("Alpha (1984)(Nobody)", "Alpha (1984)(Nobody).nxc")
        beta = "SHOW/B/%s.PAK" % S.file_name("Beta (1985)(Nobody)", "Beta (1985)(Nobody).nxc")
        self.assertEqual(self.names, ["SHOW.IDX", alpha, beta])
        head, table, entries = S.read_index(self.idx, GAMES)
        self.assertEqual((head["rows"], head["entries"]), (2, 2))
        self.assertEqual(table, [0, 1])
        reel = S.entries_for(table, entries, 0)[0]
        self.assertEqual((reel["x"], reel["y"], reel["period"], S.card_path(reel)), (48, 36, 2, alpha))
        self.assertIn(S.decode_entry(self.files[alpha], reel), (self.reel[0::2], self.reel[1::2]))
        wipe = S.entries_for(table, entries, 1)[0]
        self.assertEqual(S.decode_entry(self.files[beta], wipe), [self.reel[0], self.reel[5]])

    def test_a_clip_file_does_not_depend_on_the_catalogue(self):
        other = GAMES + b"Gamma\tGamma (1986)(Nobody)\tGamma (1986)(Nobody).nxc\t\t\t\t\t0\tg*1\r\n"
        S.release_pack(other, str(self.show), str(self.tmp / "out2"), say=lambda *a: None)
        for n in self.names[1:]:
            self.assertEqual((self.tmp / "out2" / n).read_bytes(), (self.out / n).read_bytes())
        self.assertNotEqual((self.tmp / "out2" / "SHOW.IDX").read_bytes(), self.idx)

    def test_another_release_plays_the_clips_of_its_game(self):
        other = GAMES + b"Alpha\tAlpha (1984)(Nobody)\tAlpha (1984)(Nobody)[a].nxc\t\t\t\t\t0\ta*2\r\n"
        (self.show / S.SAME).write_text(json.dumps({"same": {
            "Alpha (1984)(Nobody)/Alpha (1984)(Nobody)[a].nxc": "Alpha (1984)(Nobody)/Alpha (1984)(Nobody).nxc"}}))
        names = S.release_pack(other, str(self.show), str(self.tmp / "out2"), say=lambda *a: None)
        self.assertEqual(names, self.names)                      # no file of its own: an index entry only
        head, table, entries = S.read_index((self.tmp / "out2" / "SHOW.IDX").read_bytes(), other)
        mine, its = S.entries_for(table, entries, 0)[0], S.entries_for(table, entries, 2)[0]
        self.assertEqual(S.card_path(its), S.card_path(mine))
        self.assertEqual((its["offset"], its["length"], its["sum"]), (mine["offset"], mine["length"], mine["sum"]))
        self.assertEqual(len((self.tmp / "out2" / "SHOW.IDX").read_bytes()), len(self.idx) + 2 + S.ENTRY_SIZE)

    def test_a_missing_or_wrong_file_turns_off_only_its_game(self):
        alpha, beta = self.names[1:]
        (self.out / beta).unlink()
        head, table, entries, files = S.read_pack(str(self.out), GAMES)
        self.assertIsNone(files[beta])
        self.assertIsNotNone(files[alpha])
        S.decode_entry(files[alpha], entries[0])
        (self.out / beta).write_bytes(self.files[beta] + b"\0")
        self.assertIsNone(S.read_pack(str(self.out), GAMES)[3][beta])
        (self.out / beta).write_bytes(self.files[alpha])
        self.assertIsNone(S.read_pack(str(self.out), GAMES)[3][beta])

    def test_damage_anywhere_is_found(self):
        for k in range(0, len(self.idx), 3):
            bad = bytearray(self.idx)
            bad[k] ^= 0x40
            with self.assertRaises(S.Wrong):
                S.read_index(bytes(bad), GAMES)
        head, table, entries = S.read_index(self.idx, GAMES)
        alpha = self.names[1]
        for k in range(0, len(self.files[alpha]), 97):
            bad = bytearray(self.files[alpha])
            bad[k] ^= 1
            self.assertFalse(S.file_ok(entries[0], bytes(bad)))
        with self.assertRaises(S.Wrong):
            S.decode_entry(bytes(bad), entries[0])

    def test_stale_or_cut_index_is_refused(self):
        with self.assertRaises(S.Wrong):
            S.read_index(self.idx, GAMES + b"Gamma\tG\tG.nxc\t\t\t\t\t0\tg*1\r\n")
        with self.assertRaises(S.Wrong):
            S.read_index(self.idx[:-5] + self.idx[-4:], GAMES)

    def reseal(self, idx: bytearray) -> bytes:
        return bytes(idx[:-4]) + struct.pack("<I", S.sum32(bytes(idx[:-4])))

    def test_bounds_with_good_checksums(self):
        base = S.IDX_HEADER + 2 * 2
        for field, offset, value in (("offset past the file", 32, 0x7FFFFFF0), ("length past the file", 36, 0x10000000),
                                     ("width past the panel", 4, 161), ("x past the panel", 6, 120),
                                     ("row past the table", 0, 9), ("loop past the data", 44, 0x7FFFFFF0),
                                     ("unknown type", 2, 9), ("a folder that is not a letter", 12, ord("#")),
                                     ("offset inside the header", 32, 3), ("a name that is not hex", 16, ord("z"))):
            bad = bytearray(self.idx)
            size = 4 if offset in (24, 28, 32, 36, 40, 44) else (2 if offset == 0 else 1)
            bad[base + offset:base + offset + size] = value.to_bytes(size, "little")
            with self.assertRaises(S.Wrong, msg=field):
                S.read_index(self.reseal(bad), GAMES)
        bad = bytearray(self.idx)
        bad[S.IDX_HEADER:S.IDX_HEADER + 2] = (1).to_bytes(2, "little")
        with self.assertRaises(S.Wrong, msg="row table"):
            S.read_index(self.reseal(bad), GAMES)

    def test_bad_payloads(self):
        w, h = 8, 8
        for payload in (bytes((3, 1, 0, 2, 1, 1, 2, 1, 0, 2, 1, 1, 0xFF)),   # column 2 after 3
                        bytes((0, 1, 6, 4, 1, 1, 1, 1, 0xFF)),                # past the bottom
                        bytes((0, 1, 0, 0, 0xFF)),                            # an empty span
                        bytes((9, 1, 0, 1, 1, 0xFF)),                         # past the right
                        bytes((0, 1, 0, 3, 1, 1)),                            # runs out
                        bytes((0, 1, 0, 1, 1, 0xFF, 0))):                     # bytes after the end
            with self.assertRaises(S.Wrong, msg=payload.hex()):
                S.apply(bytearray(w * h), payload, w, h)
        rec = struct.pack("<HBH", 1, 0, S.check16(b"\xff") ^ 1) + b"\xff"
        with self.assertRaises(S.Wrong):
            list(S.iter_records(rec))

    def test_clip_files(self):
        clip = next(self.show.glob("*/*.reel.shw"))
        S.read_clip(str(clip))
        raw = bytearray(clip.read_bytes())
        raw[-3] ^= 1
        clip.write_bytes(bytes(raw))
        with self.assertRaises(S.Wrong):
            S.read_clip(str(clip))


class Allowlist(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.frames = moving(16, 16, 3)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def refused(self, path: Path):
        with self.assertRaises(S.Wrong):
            S.encode_sources([str(path)], str(self.tmp / "show"), say=lambda *a: None)

    def test_a_good_source_encodes(self):
        S.encode_sources([str(write_source(self.tmp / "ok", self.frames, 16, 16))], str(self.tmp / "show"),
                         say=lambda *a: None)

    def test_game_files_and_anything_else_refused(self):
        for i, (name, data) in enumerate((("game.z80", b"\0" * 30), ("game.rzx", b"RZX!"), ("x.tzx", b"ZXTape!"),
                                          ("game.nex", b"Next"), ("notes.txt", b"hello"), ("dump.bin", b"\0"),
                                          ("snap.sna", b"\0" * 27), ("p.nxc", b"NXC1"))):
            src = write_source(self.tmp / ("s%d" % i), self.frames, 16, 16)
            (src / name).write_bytes(data)
            self.refused(src)

    def test_game_bytes_under_a_frame_name_refused(self):
        for i, head in enumerate((b"RZX!\0\x0d", b"NXC1", b"ZXTape!\x1a", b"PK\x03\x04")):
            src = write_source(self.tmp / ("g%d" % i), self.frames, 16, 16)
            (src / "0001.png").write_bytes(head + bytes(100))
            self.refused(src)

    def test_fields_colours_sizes_folders(self):
        self.refused(write_source(self.tmp / "f", self.frames, 16, 16, snapshot="x.z80"))
        self.refused(write_source(self.tmp / "p", self.frames, 16, 16, folder="../escape"))
        src = write_source(self.tmp / "c", self.frames, 16, 16)
        S.write_png(str(src / "0001.png"), 16, 16, [bytes((1, 2, 3)) * 16] * 16)     # not a colour the Next makes
        self.refused(src)
        src = write_source(self.tmp / "z", self.frames, 16, 16)
        S.png_of_frame(str(src / "0002.png"), bytes(17 * 16), 17, 16)
        self.refused(src)
        src = write_source(self.tmp / "d", self.frames, 16, 16)
        (src / "more").mkdir()
        self.refused(src)
        self.refused(write_source(self.tmp / "big", [bytes(161 * 4)], 161, 4))
        self.refused(write_source(self.tmp / "n", self.frames, 16, 16, frames=4))

    def test_the_release_packs_only_clip_files(self):
        show = self.tmp / "show"
        S.encode_sources([str(write_source(self.tmp / "ok", self.frames, 16, 16))], str(show), say=lambda *a: None)
        folder = next(show.iterdir())
        for name, data in (("game.z80", b"\0" * 30), ("Alpha (1984)(Nobody).rzx", b"RZX!"), ("notes.txt", b"x"),
                           ("x.reel.shw", b"RZX!" + bytes(60))):
            (folder / name).write_bytes(data)
            with self.assertRaises(S.Wrong, msg=name):
                S.release_pack(GAMES, str(show), str(self.tmp / "out"), say=lambda *a: None)
            (folder / name).unlink()
        (show / "loose.z80").write_bytes(b"\0")
        with self.assertRaises(S.Wrong):
            S.release_pack(GAMES, str(show), str(self.tmp / "out"), say=lambda *a: None)


class Vectors(unittest.TestCase):
    def test_committed_vectors_decode_to_their_frames(self):
        games = (VECTORS / "GAMES.TXT").read_bytes()
        head, table, entries, files = S.read_pack(str(VECTORS), games)
        frames = (VECTORS / "FRAMES.BIN").read_bytes()
        at = 0
        for e in entries:
            for f in S.decode_entry(files[S.card_path(e)], e):
                n = e["width"] * e["height"]
                self.assertEqual(f, frames[at:at + n])
                at += n
        self.assertEqual(at, len(frames))
        self.assertTrue(head["flags"] & S.P_ZX0)
        self.assertEqual({S.TYPE_NAMES[e["type"]] for e in entries}, {"reel", "wipe", "card"})


if __name__ == "__main__":
    unittest.main()
