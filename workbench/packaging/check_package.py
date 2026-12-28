"""Exercise the extracted native distribution with a redistributable synthetic game."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from check_roundtrip import check

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import nxc
from nxcr_preview import layout_hash


def make_fixture(folder):
    vectors = ROOT / "tests/vectors"
    original = vectors / "tape.tap"
    game = original.read_bytes()
    patch = shutil.copyfile(vectors / "vector_toggle.nxc", folder / "sample.nxc")
    doc = json.loads((vectors / "vector.nxcr").read_text())
    doc["targets"] = {"tape": {"release": "Synthetic tape", "machine": "spectrum-48k",
        "files": [{"name": original.name, "kind": "tap", "size": len(game),
                   "sha256": hashlib.sha256(game).hexdigest()}]}}
    doc["checks"] = []
    span = {"bank": 2, "offset": 0x2100, "length": 128}
    name = "Smooth scrolling"
    doc["views"] = {}
    for view, active in [("base", False), ("on", True)]:
        banks = nxc.nex_banks(nxc.apply(patch.read_bytes(), game=game, toggles=[name] if active else []))
        mask = [span] if active else []
        doc["views"][view] = {"targets": ["tape"], "base": "enhanced",
            "sets": [{"name": name, "stream": 0, "kind": "toggle"}] if active else [],
            "mask": mask, "banks_sha256": layout_hash(banks, mask), "coverage": {"playfields": "partial"}}
    doc["assets"] = {"sheet": {"label": "Synthetic backdrop", "kind": "playfields", "view": "on",
        "access": "editable", "owner": 0, "file": "sheet.png", "codec": "nxc.nzs.backdrop-tiles@1",
        "params": {"palette_bank": 2, "palette_offset": 0}, "spans": [span]}}
    recipe = patch.with_suffix(".nxcr")
    recipe.write_text(json.dumps(doc))
    return recipe, original


def test_archive(archive):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if sys.platform == "darwin":
            subprocess.run(["ditto", "-x", "-k", archive, folder], check=True)
        elif sys.platform == "win32":           # (unpack_archive leaves out any name with ".." in it: H.A.T.E..nxc)
            with zipfile.ZipFile(archive) as z:
                z.extractall(folder)
        else:
            shutil.unpack_archive(archive, folder)
        package, = folder.glob("NXC-Workbench-*")
        if sys.platform == "darwin":
            app = package / "NXC Workbench.app"
            subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
            binary = app / "Contents/MacOS/nxc-workbench"
            catalogue = app / "Contents/Resources/catalogue"
        else:
            ext = ".exe" if sys.platform == "win32" else ""
            assert (package / ("NXC Workbench" + ext)).is_file()
            binary = package / ("nxc-workbench" + ext)
            catalogue = package / "catalogue"
        expected = list((ROOT / "patches").rglob("*.nxcr")) + list((ROOT / "contributors/wtss").glob("*.nxcr"))
        assert len(list(catalogue.rglob("*.nxcr"))) == len(expected)
        recipe, = catalogue.glob("*Zealand*/*.nxcr")
        summary = json.loads(subprocess.check_output([binary, "inspect", "--recipe", recipe]))
        assert any(item["id"] == "world-1" for item in summary["assets"])
        fixture, original = make_fixture(folder)
        check(binary, fixture, [original], "sheet")


if __name__ == "__main__":
    test_archive(Path(sys.argv[1]).resolve())
