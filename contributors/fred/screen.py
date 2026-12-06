def make_screen(font, title, lines):
    screen = bytearray(6912)
    for row in range(24):
        for col in range(32):
            screen[6144 + row * 32 + col] = (
                0o17 if 2 <= row <= 21 and 1 <= col <= 30 else 0
            )
    for row, label, colour in [(4, title, 0o16), *lines]:
        for i, ch in enumerate(label):
            col = 3 + i
            screen[6144 + 32 * row + col] = colour
            for j in range(8):
                y = row * 8 + j
                screen[(y & 192) * 32 + (y & 7) * 256 + (y & 56) * 4 + col] = font[
                    (ord(ch) - 32) * 8 + j
                ]
    # Literal runs and repeated bytes as consumed by runtime.inc.
    out = bytearray()
    i = 0
    while i < len(screen):
        n = 1
        while n < 128 and i + n < len(screen) and screen[i + n] == screen[i]:
            n += 1
        if n >= 3:
            out.extend((127 + n, screen[i]))
            i += n
        else:
            start = i
            i += 1
            while (
                i < len(screen)
                and i - start < 128
                and not (
                    i + 2 < len(screen) and screen[i] == screen[i + 1] == screen[i + 2]
                )
            ):
                i += 1
            out.append(i - start - 1)
            out.extend(screen[start:i])
    return bytes(out)
