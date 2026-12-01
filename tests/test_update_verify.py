"""VER1 and VER2 (firmware/upd_ver.asm, firmware/upd_ver2.asm), the launcher's Ed25519 verify of the update's
announcement, on the Z80 harness at 0x4000 as spec/UPDATE-PARTS.md places them, VER2 reached through lib_call:
against RFC 8032's vectors, tools/nxc_sign.py's signatures and its verify and next_verify (the same answers), every
byte of the signed part and of the signature changed, S not below L, R of small order or not canonical, a key changed,
digits that are not hex, and a frame interrupt firing. firmware/upd_key.asm must be keys/release-public.txt's.

Most runs do fe_mul and fe_sq in Python (crypto_harness.Parts' fast mode; the kernels are tested on their own in
test_crypto_kernels.py); the runs that time it use the Z80's own, MUL D,E at 8 T-states, and print the sizes and times
at 28 MHz, with and without the wait state."""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import crypto_harness as H  # noqa: E402
import nxc_sign as N  # noqa: E402
from test_nxc_sign import VECTORS  # noqa: E402

FILES = ["upd_ver.asm", "upd_ver2.asm"]
PARTS = [4, 5]
ANN_AT = 0x8000                 # bank 2: where the caller's copy is
MSG_AT = 0x9000
SIG_AT = 0xA000
REPORT: dict[str, str] = {}
SMALL_ORDER = [                 # the 8 points of small order, as R; and y = p, p + 1: not canonical
    "0100000000000000000000000000000000000000000000000000000000000000",
    "ecffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f",
    "0000000000000000000000000000000000000000000000000000000000000000",
    "0000000000000000000000000000000000000000000000000000000000000080",
    "c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac037a",
    "c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac03fa",
    "26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc05",
    "26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc85",
]
NOT_CANONICAL = ["edffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f",
                 "eeffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f"]


def tearDownModule() -> None:
    if REPORT:
        print("\n\nEd25519 verify on the Z80N, VER1 + VER2 (firmware/upd_ver.asm, firmware/upd_ver2.asm)")
        for key, value in REPORT.items():
            print(f"  {key}: {value}")


def announcement(seed: bytes, seq: str = "20261201093000", release: str = "2026-12-01 0123abc",
                 files: bytes = b"NXC files 1 2026-12-01 0123abc\r\n") -> bytes:
    return N.announce(seed, seq, release, files)


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Verify(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.p = H.Parts(FILES, PARTS, fast=True)
        cls.rng = random.Random(8032)
        cls.seed = bytes(cls.rng.getrandbits(8) for _ in range(32))
        cls.pub = N.public_key(cls.seed)

    def set_key(self, pub: bytes, block: bytes | None = None) -> None:
        p = self.p
        self.assertEqual(p.mapped, 4)
        p.write(p.symbols["ed_key"], block if block is not None else N.z80_key(pub))

    def steps(self, every: int = 0) -> tuple[int, int]:
        """v_step until it answers: the answer and the steps."""
        p = self.p
        for n in range(1, 2000):
            p.call("ed_step", every=every, limit=3_000_000)
            if p.m.a:
                self.assertIn(p.m.a, (1, 2))
                self.assertEqual(p.m.f & 0x40, 0, "NZ with an answer")
                self.assertEqual(p.mapped, 4, "VER1 mapped again after VER2")
                return p.m.a, n
            self.assertTrue(p.m.f & 0x40, "Z while there is more")
        self.fail("no answer")

    def check_announcement(self, data: bytes, every: int = 0) -> bool:
        p = self.p
        p.write(ANN_AT, data)
        p.call("ed_start", de=ANN_AT, every=every)
        self.assertEqual(p.m.a, 0)
        p.write(ANN_AT, bytes(len(data)))            # the caller's copy is not needed again
        answer, _ = self.steps(every)
        return answer == 1

    def check_message(self, message: bytes, sig: bytes) -> bool:
        p = self.p
        p.write(MSG_AT, message)
        p.write(SIG_AT, sig)
        p.m.ix = MSG_AT
        p.call("ed_begin", de=SIG_AT, bc=len(message))
        p.write(MSG_AT, bytes(len(message)))
        return self.steps()[0] == 1

    def reference(self, pub: bytes, message: bytes, sig: bytes) -> bool:
        """nxc_sign's three verifies agree, and their answer."""
        want = N.verify(pub, message, sig)
        self.assertEqual(N.next_verify(N.next_tables(pub), pub, message, sig), want)
        self.assertEqual(N.split_verify(N.split_tables(pub), pub, message, sig), want)
        return want

    # ---- genuine

    def test_the_release_key_is_the_one_built_in(self):
        """firmware/upd_key.asm is keys/release-public.txt's key and tables, as nxc_sign.py next-key writes them."""
        pub = N.read_public(ROOT / "keys" / "release-public.txt")
        self.assertEqual((ROOT / "firmware" / "upd_key.asm").read_text(), N.z80_key_source(pub))
        p = H.Parts(FILES, PARTS, fast=True)
        self.assertEqual(p.read(p.symbols["ed_key"], 32 + 3072), N.z80_key(pub))

    def test_rfc_8032(self):
        """RFC 8032, section 7.1, tests 1 to 3, and each with one bit of its signature changed."""
        for secret, public, message, signature in VECTORS:
            pub, msg, sig = bytes.fromhex(public), bytes.fromhex(message), bytes.fromhex(signature)
            self.assertEqual(N.public_key(bytes.fromhex(secret)), pub)
            self.set_key(pub)
            self.assertTrue(self.check_message(msg, sig))
            for i in (0, 31, 32, 63):
                bad = bytearray(sig)
                bad[i] ^= 0x10
                self.assertFalse(self.check_message(msg, bytes(bad)))

    def test_messages_of_every_block_length(self):
        """Messages from 0 to 1,024 bytes, across SHA-512's block edges (R and A take 64), each signed by its own key;
        then one byte changed."""
        for n in (0, 1, 2, 47, 48, 63, 64, 111, 112, 155, 175, 176, 239, 240, 500, 1023, 1024):
            seed = bytes(self.rng.getrandbits(8) for _ in range(32))
            pub = N.public_key(seed)
            msg = bytes(self.rng.getrandbits(8) for _ in range(n))
            sig = N.sign(seed, msg)
            self.set_key(pub)
            self.assertTrue(self.check_message(msg, sig), f"{n} bytes")
            if n:
                bad = bytearray(msg)
                bad[self.rng.randrange(n)] ^= 1 << self.rng.randrange(8)
                self.assertFalse(self.check_message(bytes(bad), sig), f"{n} bytes, one changed")

    def test_announcements(self):
        """Announcements as nxc_sign.py signs them, under several keys and fields: genuine; and under another key,
        not."""
        for n in range(6):
            seed = bytes(self.rng.getrandbits(8) for _ in range(32))
            pub = N.public_key(seed)
            data = announcement(seed, "2026120%d0%d0000" % (n, n), "2026-12-0%d %07x" % (n + 1, n * 999999))
            self.assertTrue(self.reference(pub, data[:155], bytes.fromhex(data[159:287].decode())))
            self.set_key(pub)
            self.assertTrue(self.check_announcement(data))
            self.set_key(self.pub)
            self.assertFalse(self.check_announcement(data))

    # ---- not genuine

    def test_every_byte_of_the_signed_part_changed(self):
        self.set_key(self.pub)
        data = announcement(self.seed)
        self.assertTrue(self.check_announcement(data))
        for i in range(155):
            bad = bytearray(data)
            bad[i] ^= 1 << i % 8
            self.assertFalse(self.reference(self.pub, bytes(bad[:155]), bytes.fromhex(data[159:287].decode())))
            self.assertFalse(self.check_announcement(bytes(bad)), f"byte {i}")

    def test_every_byte_of_the_signature_changed(self):
        """Each of the 64 bytes, one bit, written back as lower-case hex: R changed, or S."""
        self.set_key(self.pub)
        data = announcement(self.seed)
        sig = bytes.fromhex(data[159:287].decode())
        for i in range(64):
            bad = bytearray(sig)
            bad[i] ^= 1 << (i * 3) % 8
            self.assertFalse(self.reference(self.pub, data[:155], bytes(bad)))
            self.assertFalse(self.check_announcement(data[:159] + bad.hex().encode() + data[287:]), f"byte {i}")

    def test_digits_that_are_not_hex(self):
        """Upper case, a letter past f, a space, a colon (just past 9): not genuine, at the first step."""
        self.set_key(self.pub)
        data = announcement(self.seed)
        for at in (159, 200, 286):
            for c in b"AFg :/`":
                bad = bytearray(data)
                bad[at] = c
                self.p.write(ANN_AT, bytes(bad))
                self.p.call("ed_start", de=ANN_AT)
                self.assertEqual(self.steps(), (2, 1), f"{chr(c)!r} at {at}")

    def test_s_not_below_l(self):
        """S + L, L itself and 2^256 - 1 are refused at the first step, as RFC 8032 says; L - 1, a number in range
        but not the signature's, after the whole verify."""
        self.set_key(self.pub)
        data = announcement(self.seed)
        sig = bytes.fromhex(data[159:287].decode())
        s = int.from_bytes(sig[32:], "little")
        for value, steps in ((s + N.L, 1), (N.L, 1), (2**256 - 1, 1), (N.L - 1, None)):
            if value >= 2**256:
                continue
            bad = sig[:32] + value.to_bytes(32, "little")
            self.assertFalse(self.reference(self.pub, data[:155], bad))
            self.p.write(ANN_AT, data[:159] + bad.hex().encode() + data[287:])
            self.p.call("ed_start", de=ANN_AT)
            answer, n = self.steps()
            self.assertEqual(answer, 2)
            if steps:
                self.assertEqual(n, steps)
            else:
                self.assertGreater(n, 100)

    def test_r_of_small_order_or_not_canonical(self):
        """R a point of small order (the 8 of them) or y = p or p + 1 (not canonical): never genuine, with S zero,
        one or the signature's own."""
        self.set_key(self.pub)
        data = announcement(self.seed)
        own_s = bytes.fromhex(data[223:287].decode())
        for r in SMALL_ORDER:
            point = N._decode(bytes.fromhex(r))
            self.assertIsNotNone(point, r)
            self.assertEqual(N._encode(N._times(8, point)), N._encode(N.ZERO), r)
        for r in SMALL_ORDER + NOT_CANONICAL:
            for s in (bytes(32), (1).to_bytes(32, "little"), own_s):
                bad = bytes.fromhex(r) + s
                self.assertFalse(self.reference(self.pub, data[:155], bad))
                self.assertFalse(self.check_announcement(data[:159] + bad.hex().encode() + data[287:]), r)

    def test_a_key_changed(self):
        """A bit of the key changed (the tables kept), and the key kept with another key's tables: not genuine."""
        data = announcement(self.seed)
        block = N.z80_key(self.pub)
        for i in (0, 13, 31):
            bad = bytearray(block)
            bad[i] ^= 4
            self.set_key(self.pub, bytes(bad))
            self.assertFalse(self.check_announcement(data), f"key byte {i}")
        other = N.public_key(bytes(32))
        self.set_key(self.pub, self.pub + N.z80_key(other)[32:])
        self.assertFalse(self.check_announcement(data))
        self.set_key(self.pub)
        self.assertTrue(self.check_announcement(data))

    def test_random_against_the_reference(self):
        """Random messages, keys and signatures, half of them spoilt: the Z80 gives nxc_sign's answer each time."""
        for _ in range(24):
            seed = bytes(self.rng.getrandbits(8) for _ in range(32))
            pub = N.public_key(seed)
            msg = bytes(self.rng.getrandbits(8) for _ in range(self.rng.randrange(400)))
            sig = bytearray(N.sign(seed, msg))
            if self.rng.random() < 0.5:
                sig[self.rng.randrange(64)] ^= 1 << self.rng.randrange(8)
            self.set_key(pub)
            self.assertEqual(self.check_message(msg, bytes(sig)), self.reference(pub, msg, bytes(sig)))

    def test_v_step_after_the_answer_and_before_a_start(self):
        """A fresh VER1 says not genuine; once answered, every further v_step gives the answer again at once."""
        p = H.Parts(FILES, PARTS, fast=True)
        p.call("ed_step")
        self.assertEqual(p.m.a, 2)
        p.write(p.symbols["ed_key"], N.z80_key(self.pub))
        p.write(ANN_AT, announcement(self.seed))
        p.call("ed_start", de=ANN_AT)
        for _ in range(1000):
            p.call("ed_step")
            if p.m.a:
                break
        self.assertEqual(p.m.a, 1)
        for _ in range(3):
            self.assertLess(p.call("ed_step"), 200)
            self.assertEqual(p.m.a, 1)


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Timing(unittest.TestCase):
    """The Z80's own field arithmetic, MUL D,E at 8 T-states: the whole verify timed, step by step."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.p = H.Parts(FILES, PARTS)
        cls.seed = bytes(range(1, 33))
        cls.pub = N.public_key(cls.seed)
        cls.p.write(cls.p.symbols["ed_key"], N.z80_key(cls.pub))

    def run_verify(self, data: bytes, every: int = 0, sample: int = 0) -> tuple[int, list[int], list[float]]:
        """The answer, each step's T-states and, for every sample-th step, its reads per T-state."""
        p = self.p
        p.write(ANN_AT, data)
        times, ratios = [p.call("ed_start", de=ANN_AT, every=every)], []
        while True:
            counting = sample and len(times) % sample == 0
            if counting:
                p.count_reads(True)
            t = p.call("ed_step", every=every, limit=3_000_000)
            if counting:
                p.count_reads(False)
                ratios.append(p.reads / t)
            times.append(t)
            if p.m.a:
                return p.m.a, times, ratios

    def test_one_verify_timed(self):
        s = self.p.symbols
        data = announcement(self.seed)
        answer, times, ratios = self.run_verify(data, sample=16)
        self.assertEqual(answer, 1)
        total, worst = sum(times), max(times[1:])
        waits = 1 + max(ratios)
        ms = lambda t: t / H.MHZ / 1000  # noqa: E731
        mean = 1 + sum(ratios) / len(ratios)
        REPORT["one verify"] = (f"{total:,} T-states in v_start and {len(times) - 1} v_steps: "
                                f"{ms(total) / 1000:.2f} s at 28 MHz, {ms(total * mean) / 1000:.2f} s with the wait state")
        REPORT["worst v_step"] = f"{worst:,} T-states: {ms(worst):.1f} ms, {ms(worst * waits):.1f} ms with the waits " \
                                 f"(reads per T-state up to {max(ratios):.3f})"
        REPORT["v_start"] = f"{times[0]:,} T-states"
        REPORT["VER1 (upd_ver.asm)"] = (f"code and constants {s['ED_CODE']} (the field's 1,733 and its 256-byte page "
                                        f"in it), key and tables {s['ED_TABLES']}, RAM {s['ED_RAM']}; "
                                        f"{s['ed_end'] - 0x4000} of 8,188 bytes")
        REPORT["VER2 (upd_ver2.asm)"] = (f"code {s['S2_CODE']} (SHA-512's K among it), constants {s['S2_CONSTS']}, "
                                        f"RAM {s['S2_RAM']} (M up to 1,024 bytes); {s['s2_end'] - 0x4000} of 8,188")
        self.assertLess(ms(worst * waits), 20.0, "a v_step is a frame or less")

    def test_with_the_frame_interrupt(self):
        """A frame interrupt every 5,000 T-states, its handler pushing six words: genuine, interrupts on after every
        call, and none waits more than 5 ms (with the waits)."""
        p = self.p
        p.latency = 0
        answer, times, _ = self.run_verify(announcement(self.seed), every=5_000)
        self.assertEqual(answer, 1)
        self.assertGreater(p.interrupts, 0)
        worst_off = p.latency * 1.25 / H.MHZ / 1000
        REPORT["longest with interrupts off"] = f"{p.latency:,} T-states, {worst_off:.2f} ms with the waits"
        self.assertLess(worst_off, 5.0)
        bad = bytearray(announcement(self.seed))
        bad[40] ^= 1
        self.assertEqual(self.run_verify(bytes(bad), every=9_001)[0], 2)


if __name__ == "__main__":
    unittest.main()
