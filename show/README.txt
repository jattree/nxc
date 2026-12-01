The launcher's gameplay clips and clash wipes, one file per entry, as tools/show_pack.py encode writes them from
tools/show_capture.py's frames: <patch folder>/<patch name>.<reel|wipe|card|wipe_reel>.shw. Rendered pixels only (no
game file, snapshot, recording or memory). tools/make_release.py packs the ones for the games a release lists into its
nxc/_games/SHOW.IDX and a file for each game in nxc/_games/SHOW/<letter>/. Format: spec/SHOW-FORMAT.md.
