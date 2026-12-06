#!/usr/bin/env bash
set -eu
# Run from the repo root. Arguments: pyinstaller, zx0 binary, destination.
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
"$1" --clean --noconfirm --onedir --name nxc-codec --distpath "$3" --workpath "$scratch/work" --specpath "$scratch" \
  --exclude-module asset_editor_ui --exclude-module tkinter --exclude-module numpy \
  --collect-data jsonschema_specifications --add-data "$PWD/spec/NXCR-1.0.schema.json:spec" \
  --add-binary "$2:zx0bin" "$PWD/tools/workbench_codec.py"
