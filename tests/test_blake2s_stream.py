"""firmware/crypto/blake2s.asm, the update protocol's file hash: BLAKE2s-256 streaming (blake2s_init, blake2s_update,
blake2s_final) on the Z80 harness, against RFC 7693's vector and Python's hashlib over many lengths and every kind of
split, with interrupts on and a frame interrupt firing, and the state saved and put back. Prints its speed at 28 MHz,
with and without the wait state, and its sizes."""
from __future__ import annotations

import hashlib
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crypto_harness as H  # noqa: E402

DATA_AT = 0x0000                # up to 0x7FFF: the code is at 0x8000
OUT_AT = 0xF000
LENGTHS = [0, 1, 2, 3, 31, 32, 55, 56, 63, 64, 65, 100, 127, 128, 129, 191, 192, 193, 255, 256, 257, 511, 512, 513,
           1000, 1023, 1024, 1025]
REPORT: dict[str, object] = {}


def tearDownModule() -> None:
    if not REPORT:
        return
    print("\n\nBLAKE2s-256 streaming on the Z80N (firmware/crypto/blake2s.asm)")
    for key, value in REPORT.items():
        print(f"  {key}: {value}")


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Blake2sStream(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.k = H.Kernel("blake2s.asm")
        cls.rng = random.Random(7693)

    def hash(self, data: bytes, splits=None, every: int = 0) -> tuple[bytes, int]:
        """The Z80's hash of data, given to blake2s_update in the pieces splits names (lengths), all at once if None."""
        k = self.k
        ticks = k.call("blake2s_init", every=every)
        k.write(DATA_AT, data)
        at = 0
        for n in (splits if splits is not None else [len(data)]):
            ticks += k.call("blake2s_update", hl=DATA_AT + at, bc=n, every=every, limit=200_000_000)
            self.assertEqual(k.m.hl, DATA_AT + at + n, "HL comes back past the data")
            at += n
        self.assertEqual(at, len(data))
        ticks += k.call("blake2s_final", de=OUT_AT, every=every)
        return k.read(OUT_AT, 32), ticks

    def check(self, data: bytes, splits=None, every: int = 0) -> int:
        got, ticks = self.hash(data, splits, every)
        self.assertEqual(got.hex(), hashlib.blake2s(data).hexdigest(), f"{len(data)} bytes in {splits}")
        return ticks

    def test_rfc_7693(self):
        """RFC 7693, appendix B: BLAKE2s-256 of "abc"."""
        got, _ = self.hash(b"abc")
        self.assertEqual(got.hex(), "508c5e8c327c14e2e1a72ba34eeb452f37458b209ed63a294d999b4c86675982")

    def test_lengths_whole(self):
        for n in LENGTHS:
            self.check(bytes(self.rng.getrandbits(8) for _ in range(n)))
        for n in (64, 128, 200):
            self.check(b"\xff" * n)
            self.check(bytes(n))

    def test_every_split_of_a_short_message(self):
        """Two pieces, split at every point of 130 bytes, and three around the block edges."""
        data = bytes(self.rng.getrandbits(8) for _ in range(130))
        for cut in range(len(data) + 1):
            self.check(data, [cut, len(data) - cut])
        for a in (0, 1, 63, 64, 65):
            for b in (0, 1, 63, 64, 65):
                self.check(data, [a, b, len(data) - a - b])

    def test_a_byte_at_a_time_and_empty_calls(self):
        data = bytes(self.rng.getrandbits(8) for _ in range(200))
        self.check(data, [1] * len(data))
        self.check(data, [0, 64, 0, 0, 64, 0, 72, 0])

    def test_random_splits(self):
        for _ in range(12):
            n = self.rng.randrange(1, 3000)
            data = bytes(self.rng.getrandbits(8) for _ in range(n))
            splits, left = [], n
            while left:
                take = min(left, self.rng.choice([1, 2, 7, 63, 64, 65, 100, 255, 256, 1000]))
                splits.append(take)
                left -= take
            self.check(data, splits)

    def test_a_long_call(self):
        """30,000 bytes in one call (469 blocks), and 32,767 in pieces of up to 4,096."""
        data = bytes(self.rng.getrandbits(8) for _ in range(30_000))
        ticks = self.check(data)
        REPORT["30,000 bytes in one call"] = f"{ticks:,} T-states, {ticks / len(data):.0f} a byte"
        data = bytes(self.rng.getrandbits(8) for _ in range(32_767))
        self.check(data, [4096] * 7 + [32_767 - 7 * 4096])

    def test_with_interrupts_on(self):
        """A frame interrupt every 20,000 T-states, its handler pushing six words: the same hashes, and interrupts on
        after every call (the harness checks)."""
        data = bytes(self.rng.getrandbits(8) for _ in range(1500))
        self.check(data, every=20_000)
        self.assertGreater(self.k.interrupts, 0)
        self.check(data, [1, 63, 64, 1000, 372], every=7_001)

    def test_the_state_saved_and_put_back(self):
        """The 106 bytes at blake2s_state, put back after another hash, go on where they left off."""
        k, s = self.k, self.k.symbols
        self.assertEqual(s["BLAKE2S_STATE_SIZE"], 106)
        data = bytes(self.rng.getrandbits(8) for _ in range(777))
        for cut in (0, 64, 100, 128, 777):
            k.call("blake2s_init")
            k.write(DATA_AT, data)
            k.call("blake2s_update", hl=DATA_AT, bc=cut)
            saved = k.read(s["blake2s_state"], 106)
            k.call("blake2s_init")
            k.write(DATA_AT, b"something else" * 20)
            k.call("blake2s_update", hl=DATA_AT, bc=280)
            k.write(s["blake2s_state"], saved)
            k.write(DATA_AT, data)
            k.call("blake2s_update", hl=DATA_AT + cut, bc=len(data) - cut)
            k.call("blake2s_final", de=OUT_AT)
            self.assertEqual(k.read(OUT_AT, 32), hashlib.blake2s(data).digest(), f"cut at {cut}")

    def test_speed_and_size(self):
        """T-states a byte in 64-byte calls, with the 28 MHz wait state counted on one block."""
        k, s = self.k, self.k.symbols
        data = bytes(self.rng.getrandbits(8) for _ in range(64 * 33))
        k.write(DATA_AT, data)
        k.call("blake2s_init")
        k.call("blake2s_update", hl=DATA_AT, bc=64)
        ticks = 0
        for i in range(1, 33):
            ticks += k.call("blake2s_update", hl=DATA_AT + 64 * i, bc=64)
        per_byte = ticks / (32 * 64)
        k.count_reads(True)
        t = k.call("blake2s_update", hl=DATA_AT, bc=64)
        k.count_reads(False)
        waits = (t + k.reads) / t
        call_most = max(k.call("blake2s_update", hl=DATA_AT, bc=64) for _ in range(3))
        k.call("blake2s_init")
        one = k.call("blake2s_update", hl=DATA_AT, bc=1)
        REPORT["T-states a byte, 64-byte calls"] = f"{per_byte:.0f}"
        REPORT["at 28 MHz"] = f"{H.MHZ * 1e6 / per_byte / 1024:.1f} KB/s, with the wait state " \
                              f"{H.MHZ * 1e6 / (per_byte * waits) / 1024:.1f} KB/s"
        REPORT["one 64-byte call (one block compressed)"] = \
            f"{call_most:,} T-states, {call_most / H.MHZ / 1000:.2f} ms, with waits {call_most * waits / H.MHZ / 1000:.2f} ms"
        REPORT["a 1-byte call that compresses nothing"] = f"{one} T-states"
        REPORT["code, tables, RAM"] = f"{s['BLAKE2S_CODE']}, {s['BLAKE2S_TABLES']}, {s['BLAKE2S_RAM']} bytes " \
                                      f"(the state {s['BLAKE2S_STATE_SIZE']} of it)"
        self.assertLess(per_byte * waits, 2_430, "keeps up with 115200 baud's wire rate")


if __name__ == "__main__":
    unittest.main()
