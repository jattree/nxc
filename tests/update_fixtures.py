"""Cards, releases and signed sites for the tests of updates over Wi-Fi (tools/nxc_update_ref.py,
spec/UPDATE-PROTOCOL.md). A test key only: its seed is in this file, so it signs nothing real."""
from __future__ import annotations

import hashlib
import os
import random
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_release  # noqa: E402
import nxc_sign  # noqa: E402
import pages_site  # noqa: E402
import setup_card  # noqa: E402
import nxc_update_ref as ref  # noqa: E402,F401

TEST_SEED = hashlib.sha256(b"nxc test key: never a release key").digest()
TEST_PUB = nxc_sign.public_key(TEST_SEED)
OLD_TAG = "v2026.12.02"          # the release the owner's KS3 has: 2026-11-30 573c08e
OLD_ID = "2026-11-30 573c08e"
CFG = (b"; not a real line, kept as it is\r\n"
       b"TXT,CFG:.browse |\r\n"
       b"Z80,SNA:clear 65367:load \"\x7fsnapload.bas\":f$=\"|\":adj=0:goto 1\r\n"
       b"NEX:.nexload |\r\n")
EXAMPLE = (b"; menus\r\n=0\r\nNextZXOS\r\nBrowser:i10\r\nCommand Line:i11\r\n=1\r\nMore\r\nTape Loader:i20\r\n")


def quiet(*_a, **_k):
    pass


def fake_card(root: Path) -> Path:
    """A NextZXOS card with nothing of nxc's on it."""
    (root / "NEXTZXOS").mkdir(parents=True)
    (root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(CFG)
    (root / "NEXTZXOS" / "enMenus-example.cfg").write_bytes(EXAMPLE)
    (root / "MACHINES" / "NEXT").mkdir(parents=True)
    (root / "MACHINES" / "NEXT" / "ENNEXTZX.ROM").write_bytes(b"\0" * 16)
    (root / "DOT").mkdir()
    (root / "DOT" / "OTHER").write_bytes(b"a dot command of the player's")
    (root / "TMP").mkdir()
    return root


def install(root: Path, release: Path) -> None:
    """INSTALL with the patches, as INSTALL.NEX does it (setup_card.py is its model)."""
    setup_card.setup(str(root), source=str(release), say=quiet, patches=True)


def install_old(root: Path, release: Path) -> None:
    """INSTALL with the patches of a release build_old made, by its own setup_card.py, as its INSTALL.NEX did it."""
    tool = release.parent.parent / "old-tree" / "tools" / "setup_card.py"
    subprocess.run([sys.executable, str(tool), str(root), "--release", str(release), "--patches"], capture_output=True,
                   check=True)


def as_older(root: Path) -> None:
    """A card INSTALL set up, made the card a release from before 26.12.03 left: the loader as c:/dot/NEXCLASH (and
    so in the record), the NXC line and the menu item calling .nexclash."""
    dot = Path(setup_card.find(str(root), "dot"))
    Path(setup_card.find(str(root), "dot", "NXCLOAD")).rename(dot / "NEXCLASH")
    for path, new, old in (((root, "nxc", "INSTALLED.TXT"), b" dot/NXCLOAD\r\n", b" dot/NEXCLASH\r\n"),
                           ((root, "nextzxos", "browser.cfg"), b'.nxcload "|"', b'.nexclash "|"'),
                           ((root, "nextzxos", "enMenus.cfg"), b".$ nxcload p$", b".$ nexclash p$")):
        p = Path(setup_card.find(str(path[0]), *path[1:]))
        data = p.read_bytes()
        assert data.count(new) == 1, p
        p.write_bytes(data.replace(new, old))


def with_old_loader(root: Path) -> None:
    """A c:/dot/NEXCLASH left beside c:/dot/NXCLOAD, and in the record, as an UPDATE of INSTALL.NEX cut short before
    it deleted it leaves one."""
    loader = Path(setup_card.find(str(root), "dot", "NXCLOAD"))
    data = b"the loader under its name until 26.12.03"
    (loader.parent / "NEXCLASH").write_bytes(data)
    rec = Path(setup_card.find(str(root), "nxc", "INSTALLED.TXT"))
    rec.write_bytes(rec.read_bytes() + b"%08x %d dot/NEXCLASH\r\n" % (zlib.crc32(data), len(data)))


def add_games(root: Path, folders: list[str]) -> None:
    """A player's own game files beside some patches (never read by an update)."""
    for i, folder in enumerate(folders):
        d = setup_card.find(str(root), "nxc", folder)
        Path(d, "My own copy %d.z80" % i).write_bytes(bytes([i]) * (1000 + i))


def tree(root: Path, skip=("nxcupd",)) -> dict[str, bytes | None]:
    """Every file and folder under root, by path in lower case (FAT's view), but those under skip."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root)).replace(os.sep, "/")
        if rel.split("/")[0].lower() in skip:
            continue
        out[rel.lower()] = p.read_bytes() if p.is_file() else None
    return out


def diff(a: dict, b: dict) -> list[str]:
    """The paths two trees do not have the same: what a failing test names."""
    return sorted(k for k in set(a) | set(b) if a.get(k, 0) != b.get(k, 0))


def build_old(out: Path) -> Path | None:
    """Release 2026-11-30 573c08e, built by its own tag's make_release.py, or None if this clone has no such tag."""
    have = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", OLD_TAG + "^{commit}"],
                          capture_output=True)
    if have.returncode:
        return None
    src = out / "old-tree"
    src.mkdir(parents=True)
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", OLD_TAG], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(src)], input=archive, check=True)
    subprocess.run([sys.executable, str(src / "tools" / "make_release.py"), str(out / "old"), "--no-zip",
                    "--no-history", "--date", "2026-11-30"], capture_output=True, check=True)
    return out / "old" / "nxc-install"


def clip_bytes(number: int, version: int, size: int) -> bytes:
    """A stand-in for a clip chunk, SHOWnn.PAK: its header, then bytes of its own."""
    rnd = random.Random(number * 1000 + version)
    return b"NXSP\x01" + bytes([number]) + bytes(10) + bytes(rnd.getrandbits(8) for _ in range(size))


def remake(release: Path, date: str, *, loader: bytes | None = None, launcher: bytes | None = None,
           clips: dict[str, bytes] | None = None, drop_clips=(), patches: dict[str, bytes] | None = None,
           drop=()) -> str:
    """A release folder changed in place, its lists made again: a new loader or launcher (put beside INSTALL.NEX, as
    a release of the older kind holds them), clip files put in or taken out of nxc/_games, patch files ("Folder/Name")
    put in or changed, folders dropped. Returns the new release id."""
    if loader is not None:
        (release / "dot").mkdir(exist_ok=True)
        (release / "dot" / "NXCLOAD").write_bytes(loader)
    if launcher is not None:
        (release / "dot").mkdir(exist_ok=True)
        (release / "dot" / "NXC").write_bytes(launcher)
    for name, data in (clips or {}).items():
        (release / "nxc" / "_games" / name).write_bytes(data)
    for name in drop_clips:
        (release / "nxc" / "_games" / name).unlink()
    for rel, data in (patches or {}).items():
        p = release / "nxc" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for folder in drop:
        shutil.rmtree(release / "nxc" / folder)
    old = make_release.read_list(str(release / "RELEASE.TXT"))[1]
    known = set(make_release.read_list(str(release / "KNOWN.TXT"))[1]) if (release / "KNOWN.TXT").exists() else set()
    return make_release.write_lists(str(release), date, known | set(old), str(ROOT))


def carried(release: Path, path: str) -> bytes:
    return make_release.release_file(str(release), path)


def site_for(release: Path, out: Path, seq: str, seed: bytes = TEST_SEED, needs: int = 1,
             previous: str | None = None) -> Path:
    """The updates site for a release, signed with the test key."""
    rid = make_release.read_list(str(release / "RELEASE.TXT"))[0][len("NXC release "):]
    announce = nxc_sign.announce(seed, seq, rid, make_release.files_list(str(release)), needs)
    pages_site.lay_out(str(release), str(out), announce, TEST_PUB, previous, say=quiet)
    return out


def oracle(card: Path, release: Path, out: Path) -> tuple[Path, dict]:
    """The card as INSTALL.NEX's UPDATE leaves it (setup_card.py --update), from a copy of it. Only for a card whose
    browser.cfg and enMenus.cfg (and their copies) UPDATE leaves as they are, as on any card whose launcher has the
    client: the client never changes them (spec/UPDATE-PROTOCOL.md)."""
    shutil.copytree(card, out)
    summary = setup_card.update(str(out), str(release), say=quiet)
    cfgs = lambda t: {k: v for k, v in t.items() if k.startswith("nextzxos/") and k != "nextzxos/nxchand.bas"}
    assert cfgs(tree(card)) == cfgs(tree(out)), "UPDATE changed %s" % diff(cfgs(tree(card)), cfgs(tree(out)))
    return out, summary


class TempDir:
    def __init__(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.path = Path(self.dir.name)

    def cleanup(self):
        self.dir.cleanup()
