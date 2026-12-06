"""Build the native Workbench distribution from this checkout."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "workbench"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def package(zx0, license_file, output):
    version = tomllib.loads((APP / "Cargo.toml").read_text())["package"]["version"]
    systems = {"win32": ("windows-x64", ".exe"), "darwin": ("macos-arm64", ""),
               "linux": ("linux-x64", "")}
    name, exe = systems[sys.platform]
    machine = platform.machine().lower()
    if machine not in ({"arm64", "aarch64"} if sys.platform == "darwin" else {"amd64", "x86_64"}):
        raise ValueError(f"Unsupported {name} build host: {machine}")
    output.mkdir(parents=True, exist_ok=True)
    stem = f"NXC-Workbench-{version}-{name}"
    run("cargo", "build", "--release", "--locked", "--manifest-path", APP / "Cargo.toml")
    binaries = Path(os.environ.get("CARGO_TARGET_DIR", APP / "target")).resolve() / "release"
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        folder = work / stem
        folder.mkdir()
        bin_dir = resources = folder
        if sys.platform == "darwin":
            app = folder / "NXC Workbench.app"
            bin_dir = app / "Contents/MacOS"
            resources = app / "Contents/Resources"
            bin_dir.mkdir(parents=True)
            resources.mkdir()
            shutil.copy(APP / "packaging/Info.plist", app / "Contents")
        else:
            shutil.copy2(binaries / ("workbench-desktop" + exe), folder / ("NXC Workbench" + exe))
        shutil.copy2(binaries / ("nxc-workbench" + exe), bin_dir)
        # Keep the source/game inputs outside the distribution. Only public patch companions ship.
        catalogue = resources / "catalogue"
        for root, target in [(ROOT / "patches", catalogue),
                             (ROOT / "contributors/wtss", catalogue / "Where Time Stood Still")]:
            for recipe in sorted(root.rglob("*.nxcr")):
                dest = target / recipe.relative_to(root).parent
                dest.mkdir(parents=True, exist_ok=True)
                for ext in (".nxc", ".nxcr", ".nfo"):
                    shutil.copy2(recipe.with_suffix(ext), dest)
        for source, dest in [(ROOT / "LICENSE", "LICENSE"), (ROOT / "THIRD-PARTY-NOTICES", "THIRD-PARTY-NOTICES"),
                             (license_file, "ZX0-LICENSE.txt"),
                             (ROOT / "docs/NXCR-CATALOGUE.md", "CATALOGUE-COVERAGE.md")]:
            shutil.copy2(source, folder / dest)
        guide = (APP / "README.md").read_text(encoding="utf-8")
        guide = guide.replace("../docs/NXCR-CATALOGUE.md", "CATALOGUE-COVERAGE.md")
        guide = guide.replace("../.github/workflows/workbench.yml",
                              f"https://github.com/jattree/nxc/blob/workbench-v{version}/.github/workflows/workbench.yml")
        (folder / "START-HERE.md").write_text(guide, encoding="utf-8")
        run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--name", "nxc-codec",
            "--distpath", resources / "codec", "--workpath", work / "build", "--specpath", work,
            "--exclude-module", "asset_editor_ui", "--exclude-module", "tkinter", "--exclude-module", "numpy",
            "--collect-data", "jsonschema_specifications", "--add-data", f"{ROOT / 'spec/NXCR-1.0.schema.json'}:spec",
            "--add-binary", f"{zx0}:zx0bin", ROOT / "tools/workbench_codec.py")
        if sys.platform == "darwin":
            run("codesign", "--force", "--sign", "-", app)
            run("codesign", "--verify", "--deep", "--strict", app)
            run("ditto", "-c", "-k", "--keepParent", folder, output / (stem + ".zip"))
        elif sys.platform == "win32":
            shutil.make_archive(str(output / stem), "zip", work, stem)
        else:
            with tarfile.open(output / (stem + ".tar.gz"), "w:gz") as archive:
                archive.add(folder, arcname=stem)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("--zx0", "--zx0-license", "--output"):
        parser.add_argument(option, type=Path, required=True)
    args = parser.parse_args()
    package(args.zx0.resolve(), args.zx0_license.resolve(), args.output.resolve())
