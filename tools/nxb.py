"""Read, check and write a .nxb scenery pack (spec/NXB-FORMAT.md, format 1.0).

A pack holds one patch's painted scenery beside it: a 512-byte header, a table of 16-byte entries sorted by key, then
the entries' bytes, each with its CRC-32. The container never looks inside an entry; its codec does (tools/nxcr_codecs.py).

    tool_check(data, ...)   the checks a tool makes before it reads a pack: None, or the reason it refuses it
    entry(data, key)        an entry's bytes, its CRC checked; None when the pack has no such entry or it is damaged
    write(...)              a pack from its header fields and entries
    rewrite(data, entries)  the pack with some entries replaced: the same header fields, the same layout; the art's
                            revision raised when an entry changed, and the same bytes when none did
"""
import hashlib
import re
import struct
import zlib

MAGIC = b"NXBP"
HEADER = 512
ENTRY = 16
FIELDS = (("target_system", 24, 64), ("game_id", 88, 128), ("fits", 216, 64), ("codec", 280, 64))
GAME_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}$")
ID = re.compile(r"^[a-z][a-z0-9._-]*$")
MACHINE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
CODEC = re.compile(r"^nxc\.[a-z0-9._-]+@[1-9][0-9]*$")
NEXT = "spectrum-next"


def crc(data):
    return zlib.crc32(data) & 0xFFFFFFFF


def key(kind, number):
    return kind * 65536 + number


def _text(value, size):
    raw = value.encode("ascii")
    if not raw or len(raw) >= size or not all(0x21 <= c <= 0x7E for c in raw):
        raise ValueError(f"{value!r}: 1 to {size - 1} printable ASCII characters, no spaces")
    return raw + bytes(size - len(raw))


def header(data):
    """The header's fields, unchecked."""
    h = data[:HEADER]
    size, length, count, esize, tcrc, revision = struct.unpack_from("<HIHHIH", h, 6)
    out = {name: bytes(h[at:at + n]).split(b"\0", 1)[0].decode("ascii", "replace") for name, at, n in FIELDS}
    out.update(version=(h[4], h[5]), header_size=size, file_length=length, entry_count=count, entry_size=esize,
               table_crc=tcrc, revision=revision, header_crc=struct.unpack_from("<I", h, 508)[0])
    return out


def table(data):
    """[(key, offset, length, crc)] in table order, unchecked."""
    return [struct.unpack_from("<IIII", data, HEADER + ENTRY * i) for i in range(header(data)["entry_count"])]


def table_check(data):
    """The checks a game makes at first use: None, or the reason it shows no pictures."""
    if len(data) < HEADER or data[:4] != MAGIC:
        return "not a pack"
    f = header(data)
    if f["version"][0] != 1:
        return "newer format"
    if f["header_size"] != HEADER or f["entry_size"] != ENTRY:
        return "header size"
    if crc(data[:508]) != f["header_crc"]:
        return "header damaged"
    if f["file_length"] != len(data):
        return "wrong length"
    count = f["entry_count"]
    if not count or len(data) < HEADER + ENTRY * count:
        return "no entries"
    if crc(data[HEADER:HEADER + ENTRY * count]) != f["table_crc"]:
        return "table damaged"
    end, last = HEADER + ENTRY * count, None
    for k, at, n, _ in table(data):
        if last is not None and k <= last:
            return "keys out of order"
        if at < end or n < 1 or at + n > f["file_length"]:
            return "entry out of place"
        end, last = at + n, k
    return None


def tool_check(data, machine=NEXT, game_id=None, fits=None, codecs=None, sha256=None):
    """Everything a tool on a computer checks (spec/NXB-FORMAT.md, "What is checked"): the header and table, every
    entry's CRC, the text fields, the zero bytes; game_id, fits and codec when given; the whole file's SHA-256 against
    the one recorded for it, when given. -> None, or the reason the pack is refused."""
    why = table_check(data)
    if why:
        return why
    f = header(data)
    if machine not in f["target_system"].split(","):
        return "other machine"
    if game_id is not None and f["game_id"] != game_id:
        return "other game"
    if fits is not None and f["fits"] != fits:
        return "other build"
    if codecs is not None and f["codec"] not in codecs:
        return "unknown codec"
    if data[22:24] != b"\0\0" or any(data[344:508]):
        return "header zero bytes"
    if f["revision"] < 1:
        return "revision"
    for name, at, n in FIELDS:
        raw = data[at:at + n]
        text = raw.split(b"\0", 1)[0]
        if len(text) == n or any(raw[len(text):]) or not text or not all(0x21 <= c <= 0x7E for c in text):
            return name + " text"
    machines = f["target_system"].split(",")
    if len(set(machines)) != len(machines) or not all(MACHINE.match(m) for m in machines):
        return "target_system list"
    if not GAME_ID.match(f["game_id"]) or not ID.match(f["fits"]) or not CODEC.match(f["codec"]):
        return "id pattern"
    used = bytearray(len(data))
    used[:HEADER + ENTRY * f["entry_count"]] = b"\1" * (HEADER + ENTRY * f["entry_count"])
    for k, at, n, c in table(data):
        if crc(data[at:at + n]) != c:
            return "entry %08X damaged" % k
        used[at:at + n] = b"\1" * n
    if any(v for v, u in zip(data, used) if not u):
        return "padding not zero"
    if sha256 and hashlib.sha256(data).hexdigest() != sha256:
        return "not the pack recorded (SHA-256)"
    return None


def find(data, k):
    """(offset, length, crc) of the entry with key k, or None."""
    for kk, at, n, c in table(data):
        if kk == k:
            return at, n, c
    return None


def entry(data, k):
    """The entry's bytes, its CRC checked; None when there is no such entry or it is damaged."""
    at = find(data, k)
    if at is None:
        return None
    raw = bytes(data[at[0]:at[0] + at[1]])
    return raw if crc(raw) == at[2] else None


def write(target_system, game_id, fits, codec, entries, revision=1, align=0):
    """A pack's bytes. entries: {key: bytes}, written in key order; align=512 starts each entry on a 512-byte boundary."""
    keys = sorted(entries)
    if not keys or len(keys) > 65535 or not all(0 <= k < 2 ** 32 and entries[k] for k in keys):
        raise ValueError("A pack holds 1 to 65,535 entries of 1 byte or more.")
    if not GAME_ID.match(game_id) or not ID.match(fits) or not CODEC.match(codec) or not 1 <= revision < 65536:
        raise ValueError("The pack's game_id, fits, codec or revision does not follow the format.")
    head, body = bytearray(), bytearray()
    at = HEADER + ENTRY * len(keys)
    for k in keys:
        if align:
            pad = -at % align
            body += bytes(pad)
            at += pad
        raw = bytes(entries[k])
        head += struct.pack("<IIII", k, at, len(raw), crc(raw))
        body += raw
        at += len(raw)
    h = bytearray(HEADER)
    h[0:4] = MAGIC
    h[4], h[5] = 1, 0
    struct.pack_into("<HIHHIH", h, 6, HEADER, at, len(keys), ENTRY, crc(bytes(head)), revision)
    for (_, offset, size), value in zip(FIELDS, (target_system, game_id, fits, codec)):
        h[offset:offset + size] = _text(value, size)
    struct.pack_into("<I", h, 508, crc(bytes(h[:508])))
    return bytes(h) + bytes(head) + bytes(body)


def alignment(data):
    """0 when the entries follow each other with no gap, 512 when each starts on the next 512-byte boundary, else None."""
    rows = table(data)
    for align in (0, 512):
        at = HEADER + ENTRY * len(rows)
        ok = True
        for _, offset, n, _ in rows:
            if align:
                at += -at % align
            if offset != at:
                ok = False
                break
            at += n
        if ok and at == len(data):
            return align
    return None


def rewrite(data, entries):
    """The pack with the entries given ({key: bytes}) in place of its own: the same header fields and layout, and the
    art's revision raised by one when an entry changed (spec: a repaint for the same fits raises it). Unchanged, the
    same bytes. Refuses a key the pack does not have, or a pack whose layout it cannot keep."""
    why = table_check(data)
    if why:
        raise ValueError(f"The pack is damaged: {why}.")
    current = {k: bytes(data[at:at + n]) for k, at, n, _ in table(data)}
    unknown = set(entries) - set(current)
    if unknown:
        raise ValueError("The pack has no entry %s." % ", ".join("0x%08X" % k for k in sorted(unknown)))
    merged = {**current, **{k: bytes(v) for k, v in entries.items()}}
    if merged == current:
        return bytes(data)
    align = alignment(data)
    if align is None:
        raise ValueError("The pack's entries are laid out with gaps this writer cannot keep.")
    f = header(data)
    if f["revision"] >= 65535:
        raise ValueError("The pack's revision cannot be raised further.")
    return write(f["target_system"], f["game_id"], f["fits"], f["codec"], merged, f["revision"] + 1, align)
