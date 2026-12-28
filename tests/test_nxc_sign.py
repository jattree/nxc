"""tools/nxc_sign.py: Ed25519 as RFC 8032 gives it, the Next's verify (the same answers, counted), the key files (never
in a repository, never readable by others, never printed) and the signed announcement's fixed form."""
from __future__ import annotations

import contextlib
import io
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import nxc_sign  # noqa: E402

# RFC 8032, section 7.1, tests 1 to 3: secret key, public key, message, signature.
VECTORS = [
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
     "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
     "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
     "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
]
SEED = bytes(range(32))
FILES = b"NXC files 1 2026-12-04 0123456\r\n"


class Ed25519(unittest.TestCase):
    def test_rfc_8032(self):
        for secret, public, message, signature in VECTORS:
            seed, msg = bytes.fromhex(secret), bytes.fromhex(message)
            self.assertEqual(nxc_sign.public_key(seed).hex(), public)
            self.assertEqual(nxc_sign.sign(seed, msg).hex(), signature)
            self.assertTrue(nxc_sign.verify(bytes.fromhex(public), msg, bytes.fromhex(signature)))

    def test_the_next_verify_gives_the_same_answers(self):
        pub = nxc_sign.public_key(SEED)
        tables = nxc_sign.next_tables(pub)
        for n in range(6):
            msg = bytes([n]) * (n * 37)
            sig = nxc_sign.sign(SEED, msg)
            self.assertTrue(nxc_sign.next_verify(tables, pub, msg, sig))
            for i in (0, 31, 32, 63):
                bad = bytearray(sig)
                bad[i] ^= 1 << n % 8
                self.assertFalse(nxc_sign.verify(pub, msg, bytes(bad)))
                self.assertFalse(nxc_sign.next_verify(tables, pub, msg, bytes(bad)))
            self.assertFalse(nxc_sign.next_verify(tables, pub, msg + b"!", sig))

    def test_s_at_or_above_l_is_refused(self):
        """A signature's S plus L is the same point but another signature: refused, as RFC 8032 says."""
        pub, msg = nxc_sign.public_key(SEED), b"m"
        sig = nxc_sign.sign(SEED, msg)
        s = int.from_bytes(sig[32:], "little") + nxc_sign.L
        if s < 1 << 256:
            bad = sig[:32] + s.to_bytes(32, "little")
            self.assertFalse(nxc_sign.verify(pub, msg, bad))
            self.assertFalse(nxc_sign.next_verify(nxc_sign.next_tables(pub), pub, msg, bad))

    def test_another_key_is_refused(self):
        msg = b"announcement"
        sig = nxc_sign.sign(SEED, msg)
        other = nxc_sign.public_key(bytes(32))
        self.assertFalse(nxc_sign.verify(other, msg, sig))

    def test_a_public_key_that_is_not_a_point_is_refused(self):
        self.assertFalse(nxc_sign.verify(b"\xff" * 32, b"m", nxc_sign.sign(SEED, b"m")))

    def test_the_cost_is_what_the_spec_says(self):
        """spec/UPDATE-PROTOCOL.md counts one verify in field operations: it must stay the count."""
        f = nxc_sign.Counted()
        pub = nxc_sign.public_key(SEED)
        msg = nxc_sign.announcement_body("20261201000000", "2026-12-01 0123456", b"x", needs=1)
        self.assertTrue(nxc_sign.next_verify(nxc_sign.next_tables(pub), pub, msg, nxc_sign.sign(SEED, msg), f))
        self.assertLessEqual(f.ops["mul"], 1700)
        self.assertLessEqual(f.ops["sq"], 1270)
        spec = (ROOT / "spec" / "UPDATE-PROTOCOL.md").read_text()
        self.assertIn("%d multiplies" % f.ops["mul"], spec)
        self.assertIn("%d squares" % f.ops["sq"], spec)


class Announcement(unittest.TestCase):
    def test_its_form(self):
        data = nxc_sign.announce(SEED, "20261204153000", "2026-12-04 0123456", FILES)
        self.assertEqual(len(data), nxc_sign.ANNOUNCE_SIZE)
        lines = data.split(b"\r\n")
        self.assertEqual(lines[:5], [b"NXC update 1", b"seq 20261204153000", b"release 2026-12-04 0123456",
                                     b"files %010d %s" % (len(FILES), nxc_sign.file_hash(FILES).hex().encode()),
                                     b"needs 02"])
        self.assertTrue(lines[5].startswith(b"sig ") and len(lines[5]) == 132 and lines[6] == b"")
        fields = nxc_sign.check_announcement(data, nxc_sign.public_key(SEED))
        self.assertEqual((fields["seq"], fields["release"], fields["needs"]), ("20261204153000", "2026-12-04 0123456", 2))

    def test_every_byte_counts(self):
        data = nxc_sign.announce(SEED, "20261204153000", "2026-12-04 0123456", FILES)
        pub = nxc_sign.public_key(SEED)
        for i in range(0, len(data), 7):
            bad = bytearray(data)
            bad[i] = bad[i] ^ 0x01 if bad[i] not in b"\r\n" else ord("x")
            self.assertIsNone(nxc_sign.check_announcement(bytes(bad), pub), i)
        self.assertIsNone(nxc_sign.check_announcement(data + b"\r\n", pub))
        self.assertIsNone(nxc_sign.check_announcement(data[:-1], pub))

    def test_what_it_refuses_to_sign(self):
        for seq, rid in (("2026120415300", "2026-12-04 0123456"), ("20261204153000", "2026-12-04 012345"),
                         ("20261204153000", "2026-12-04-0123456")):
            with self.assertRaises(nxc_sign.Refused):
                nxc_sign.announcement_body(seq, rid, FILES)


class Keys(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.home = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def run_cli(self, *args) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = nxc_sign.main(list(args))
        return code, out.getvalue()

    def test_keygen_writes_mode_600_and_never_prints_the_private_key(self):
        key = self.home / "cfg" / "nxc" / "release-signing.key"
        code, said = self.run_cli("keygen", "--key", str(key), "--pub", str(self.home / "pub.txt"))
        self.assertEqual(code, 0)
        self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(key.parent.stat().st_mode), 0o700)
        seed = nxc_sign.read_key(str(key))
        self.assertNotIn(seed.hex(), said)
        self.assertIn(nxc_sign.public_key(seed).hex(), said)
        self.assertEqual(nxc_sign.read_public(str(self.home / "pub.txt")), nxc_sign.public_key(seed))
        code, said = self.run_cli("public", "--key", str(key))
        self.assertNotIn(seed.hex(), said)

    def test_keygen_never_replaces_a_key(self):
        key = self.home / "k.key"
        self.assertEqual(self.run_cli("keygen", "--key", str(key))[0], 0)
        before = key.read_bytes()
        self.assertEqual(self.run_cli("keygen", "--key", str(key))[0], 1)
        self.assertEqual(key.read_bytes(), before)

    def test_keygen_refuses_a_git_work_tree(self):
        repo = self.home / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        code, said = self.run_cli("keygen", "--key", str(repo / "keys" / "x.key"))
        self.assertEqual(code, 1)
        self.assertIn("git work tree", said)
        self.assertFalse((repo / "keys" / "x.key").exists())

    def test_a_key_others_can_read_is_refused(self):
        key = self.home / "k.key"
        nxc_sign.write_key(str(key), SEED)
        os.chmod(key, 0o644)
        with self.assertRaises(nxc_sign.Refused):
            nxc_sign.read_key(str(key))

    def test_the_key_from_the_environment(self):
        os.environ["NXC_TEST_SIGNING_KEY"] = SEED.hex()
        try:
            self.assertEqual(nxc_sign.read_key(env="NXC_TEST_SIGNING_KEY"), SEED)
        finally:
            del os.environ["NXC_TEST_SIGNING_KEY"]

    def test_no_private_key_is_in_the_repository(self):
        """Nothing tracked holds a key file's first line, and .gitignore keeps key files out."""
        tracked = subprocess.run(["git", "-C", str(ROOT), "grep", "-l", nxc_sign.KEY_HEAD, "--", ".",
                                  ":!tools/nxc_sign.py", ":!tests/test_nxc_sign.py"], capture_output=True, text=True)
        self.assertEqual(tracked.stdout, "")
        ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "release-signing.key"])
        self.assertEqual(ignored.returncode, 0)


if __name__ == "__main__":
    unittest.main()
