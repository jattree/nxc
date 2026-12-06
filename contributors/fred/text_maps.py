def add_text(recipe, raw_views):
    for vid, view in recipe["views"].items():
        language = next(
            (s["name"] for s in view["sets"] if s["kind"] == "language"), "English"
        )
        iso = {"English": "en", "Spanish": "es"}[language]
        slots = [
            ("game-over", "Game over", 0x7C29, 9),
            ("keyboard", "Keyboard menu choice", 0xB0D9, 8),
            ("redefine", "Redefine menu choice", 0xB0E8, 13),
            ("play", "Play menu choice", 0xB0FD, 9),
        ]
        # Read each menu slot up to its verified coordinate-control delimiter.
        # Find it from the stock menu bytes because release wording is padded.
        data = raw_views[vid][2]
        for i, (key, label, address, width) in enumerate(slots):
            if i:
                menu = data[0x30C0:0x3140]
                tag = f"{i + 1}) ".encode()
                start = menu.index(tag) + 3
                width = menu.index(b"\x16", start) - start
                address = 0xB0C0 + start
            b = (5, 2, 0)[address // 0x4000 - 1]
            raw = raw_views[vid][b][address % 0x4000 : address % 0x4000 + width]
            if not raw or not all(32 <= v <= 126 for v in raw):
                raise ValueError("Non-printable Fred menu slot")
            asset = {
                "codec": "nxcr.text@1",
                "params": {
                    "first": 32,
                    "glyphs": "".join(chr(i) for i in range(32, 127)),
                    "pad": " ",
                },
            }
            add_slot(recipe, vid, key, label, iso, b, address % 0x4000, width, asset)


def add_slot(recipe, vid, key, label, iso, bank, offset, length, asset):
    aid = key + "-" + vid
    recipe["assets"][aid] = dict(
        **asset,
        label=label,
        kind="text",
        view=vid,
        language=iso,
        access="preview",
        file=key + ".txt",
        spans=[{"bank": bank, "offset": offset, "length": length}],
    )
    recipe["views"][vid]["coverage"]["text"] = "partial"
