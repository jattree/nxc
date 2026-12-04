//! Reading zips: every entry of the central directory in its order, two of one name included (the zip crate keeps
//! one entry a name, and a pack someone made from a .tap and a .tzx of a game has both under one zip name), zip64
//! for packs over 4 GB, stored and deflated entries, each checked against its CRC-32.

use flate2::read::DeflateDecoder;
use std::io::{self, Read, Seek, SeekFrom, Write};

#[derive(Clone, Debug)]
pub struct Entry {
    pub name: String,
    pub method: u16,
    pub flags: u16,
    pub crc: u32,
    pub csize: u64,
    pub size: u64,
    pub offset: u64,
}

impl Entry {
    pub fn is_dir(&self) -> bool {
        self.name.ends_with('/')
    }
}

fn bad(s: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, s.to_string())
}

fn u16_at(d: &[u8], i: usize) -> u16 {
    u16::from_le_bytes([d[i], d[i + 1]])
}
fn u32_at(d: &[u8], i: usize) -> u32 {
    u32::from_le_bytes(d[i..i + 4].try_into().unwrap())
}
fn u64_at(d: &[u8], i: usize) -> u64 {
    u64::from_le_bytes(d[i..i + 8].try_into().unwrap())
}

/// A name as stored: UTF-8 when bit 11 says so, else code page 437 (its ASCII half as itself, the rest as '?').
fn name_of(raw: &[u8], utf8: bool) -> String {
    if utf8 {
        String::from_utf8_lossy(raw).into_owned()
    } else {
        raw.iter()
            .map(|&b| if b < 0x80 { b as char } else { '?' })
            .collect()
    }
}

/// The largest central directory read, and the most entries: 64 MiB and a million, far more than any collection
/// (TOSEC's biggest Spectrum pack has some tens of thousands), and a bound on what one damaged zip can take.
const CD_MAX: u64 = 64 << 20;
const ENTRIES_MAX: u64 = 1 << 20;

/// The entries of the zip `r`, in the central directory's order.
pub fn entries<R: Read + Seek + ?Sized>(r: &mut R) -> io::Result<Vec<Entry>> {
    let len = r.seek(SeekFrom::End(0))?;
    // the end record (22 bytes and a comment of up to 65,535), and the zip64 locator's 20 bytes before it
    let tail_len = len.min(22 + 65_535 + 20) as usize;
    if tail_len < 22 {
        return Err(bad("not a zip"));
    }
    let mut tail = vec![0u8; tail_len];
    r.seek(SeekFrom::Start(len - tail_len as u64))?;
    r.read_exact(&mut tail)?;
    // the end record whose comment reaches the end of the file; its signature can also be in a comment's bytes
    // The end record. Its signature can also be among a comment's bytes, so the one taken is, by preference, one whose
    // comment reaches the end of the file and whose directory ends where it starts (or that has a zip64 locator
    // before it); then one whose comment reaches the end; then the last.
    let base = len - tail_len as u64;
    let sigs = (0..=tail_len - 22)
        .rev()
        .filter(|&i| u32_at(&tail, i) == 0x0605_4b50);
    let ends = |i: usize| i + 22 + u16_at(&tail, i + 20) as usize == tail_len;
    let joins = |i: usize| {
        let after_cd = u32_at(&tail, i + 16) as u64 + u32_at(&tail, i + 12) as u64;
        after_cd == base + i as u64 || (i >= 20 && u32_at(&tail, i - 20) == 0x0706_4b50)
    };
    let eocd = sigs
        .clone()
        .find(|&i| ends(i) && joins(i))
        .or_else(|| sigs.clone().find(|&i| ends(i)))
        .or_else(|| sigs.clone().next())
        .ok_or_else(|| bad("not a zip"))?;
    let mut count = u16_at(&tail, eocd + 10) as u64;
    let mut cd_size = u32_at(&tail, eocd + 12) as u64;
    let mut cd_at = u32_at(&tail, eocd + 16) as u64;
    // zip64 when its locator is just before the end record; a plain zip may have exactly 65,535 entries
    let maxed = count == 0xFFFF || cd_size == 0xFFFF_FFFF || cd_at == 0xFFFF_FFFF;
    let mut zip64 = false;
    if let Some(loc) = eocd
        .checked_sub(20)
        .filter(|&l| u32_at(&tail, l) == 0x0706_4b50)
    {
        let rec_at = u64_at(&tail, loc + 8);
        let mut rec = [0u8; 56];
        let found = rec_at.checked_add(56).is_some_and(|e| e <= len)
            && r.seek(SeekFrom::Start(rec_at)).is_ok()
            && r.read_exact(&mut rec).is_ok()
            && u32_at(&rec, 0) == 0x0606_4b50;
        if found {
            count = u64_at(&rec, 32);
            cd_size = u64_at(&rec, 40);
            cd_at = u64_at(&rec, 48);
            zip64 = true;
        } else if maxed {
            return Err(bad("zip64 end record missing"));
        }
    }
    if cd_at.checked_add(cd_size).map(|e| e > len).unwrap_or(true) {
        return Err(bad("the central directory is not inside the zip"));
    }
    if cd_size > CD_MAX || count > ENTRIES_MAX {
        return Err(bad("the central directory is larger than this app reads"));
    }
    let mut cd = vec![0u8; cd_size as usize];
    r.seek(SeekFrom::Start(cd_at))?;
    r.read_exact(&mut cd)?;
    let mut out = Vec::with_capacity(count.min(1 << 20) as usize);
    let mut i = 0;
    while i + 46 <= cd.len() && u32_at(&cd, i) == 0x0201_4b50 {
        let flags = u16_at(&cd, i + 8);
        let method = u16_at(&cd, i + 10);
        let crc = u32_at(&cd, i + 16);
        let mut csize = u32_at(&cd, i + 20) as u64;
        let mut size = u32_at(&cd, i + 24) as u64;
        let (nlen, xlen, clen) = (
            u16_at(&cd, i + 28) as usize,
            u16_at(&cd, i + 30) as usize,
            u16_at(&cd, i + 32) as usize,
        );
        let mut offset = u32_at(&cd, i + 42) as u64;
        let end = i + 46 + nlen + xlen + clen;
        if end > cd.len() {
            return Err(bad("a central directory entry runs past it"));
        }
        let name = name_of(&cd[i + 46..i + 46 + nlen], flags & 0x800 != 0);
        // zip64's extra field holds, in this order, whichever of the three were too big for 32 bits
        let mut x = i + 46 + nlen;
        let xend = x + xlen;
        while x + 4 <= xend {
            let (id, n) = (u16_at(&cd, x), u16_at(&cd, x + 2) as usize);
            if x + 4 + n > xend {
                break;
            }
            if id == 0x0001 {
                let mut k = x + 4;
                for v in [&mut size, &mut csize, &mut offset] {
                    if *v == 0xFFFF_FFFF && k + 8 <= x + 4 + n {
                        *v = u64_at(&cd, k);
                        k += 8;
                    }
                }
            }
            x += 4 + n;
        }
        out.push(Entry {
            name,
            method,
            flags,
            crc,
            csize,
            size,
            offset,
        });
        i = end;
    }
    // every byte of the directory is an entry, and there are as many as the end record says: a directory that stops
    // early is damaged, not a shorter zip (a plain zip's count is 16 bits, and some writers let it wrap)
    // a digital signature record may close the directory (PKWARE's APPNOTE, 4.3.13)
    if i + 6 <= cd.len() && u32_at(&cd, i) == 0x0505_4b50 {
        i += 6 + u16_at(&cd, i + 4) as usize;
    }
    let n = out.len() as u64;
    if i != cd.len() || (zip64 && n != count) || (!zip64 && n & 0xFFFF != count) {
        return Err(bad("the central directory is damaged"));
    }
    Ok(out)
}

/// One entry's bytes, at most `limit` of them, checked against its CRC-32.
pub fn read<R: Read + Seek + ?Sized>(r: &mut R, e: &Entry, limit: u64) -> io::Result<Vec<u8>> {
    if e.size > limit {
        return Err(bad("too big"));
    }
    let mut out = Vec::with_capacity(e.size as usize);
    read_to(r, e, &mut out)?;
    Ok(out)
}

/// One entry's bytes written to `w` as they are inflated, checked against its length and CRC-32 at the end (a writer
/// that keeps them must drop them if this fails).
pub fn read_to<R: Read + Seek + ?Sized, W: Write>(
    r: &mut R,
    e: &Entry,
    w: &mut W,
) -> io::Result<()> {
    if e.flags & 1 != 0 {
        return Err(bad("encrypted"));
    }
    let mut head = [0u8; 30];
    r.seek(SeekFrom::Start(e.offset))?;
    r.read_exact(&mut head)?;
    if u32_at(&head, 0) != 0x0403_4b50 {
        return Err(bad("an entry's local header is missing"));
    }
    let skip = u16_at(&head, 26) as i64 + u16_at(&head, 28) as i64;
    r.seek(SeekFrom::Current(skip))?;
    let stored = <&mut R as Read>::take(r, e.csize);
    let mut src: Box<dyn Read + '_> = match e.method {
        0 => Box::new(stored),
        8 => Box::new(DeflateDecoder::new(stored)),
        _ => return Err(bad("a compression method this app does not read")),
    };
    let mut crc = crc32fast::Hasher::new();
    let mut n = 0u64;
    let mut buf = vec![0u8; 1 << 16];
    loop {
        let k = src.read(&mut buf)?;
        if k == 0 {
            break;
        }
        n += k as u64;
        if n > e.size {
            return Err(bad("an entry is longer than its directory says"));
        }
        crc.update(&buf[..k]);
        w.write_all(&buf[..k])?;
    }
    if n != e.size || crc.finalize() != e.crc {
        return Err(bad("an entry does not match its CRC"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Cursor, Write};
    use zip::write::SimpleFileOptions;

    #[test]
    fn reads_what_the_zip_crate_writes() {
        let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
        let big: Vec<u8> = (0..100_000u32).map(|i| (i * 7 % 251) as u8).collect();
        w.start_file(
            "a/stored.tap",
            SimpleFileOptions::default().compression_method(zip::CompressionMethod::Stored),
        )
        .unwrap();
        w.write_all(b"stored bytes").unwrap();
        w.start_file("b/deflated.z80", SimpleFileOptions::default())
            .unwrap();
        w.write_all(&big).unwrap();
        w.add_directory("c/", SimpleFileOptions::default()).unwrap();
        let mut z = Cursor::new(w.finish().unwrap().into_inner());
        let es = entries(&mut z).unwrap();
        assert_eq!(
            es.iter().map(|e| e.name.as_str()).collect::<Vec<_>>(),
            ["a/stored.tap", "b/deflated.z80", "c/"]
        );
        assert_eq!(read(&mut z, &es[0], 1 << 20).unwrap(), b"stored bytes");
        assert_eq!(read(&mut z, &es[1], 1 << 20).unwrap(), big);
        assert!(es[2].is_dir());
        assert!(read(&mut z, &es[1], 1000).is_err(), "a limit is kept");
    }

    #[test]
    fn zip64_and_damage() {
        let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
        w.start_file("big.tzx", SimpleFileOptions::default().large_file(true))
            .unwrap();
        w.write_all(b"zip64 entry").unwrap();
        let bytes = w.finish().unwrap().into_inner();
        let mut z = Cursor::new(bytes.clone());
        let es = entries(&mut z).unwrap();
        assert_eq!(read(&mut z, &es[0], 1 << 20).unwrap(), b"zip64 entry");
        let mut broken = bytes.clone();
        let at = broken
            .windows(11)
            .position(|w| w == b"zip64 entry")
            .unwrap_or(0);
        if at > 0 {
            broken[at] ^= 1;
            let mut z = Cursor::new(broken);
            assert!(
                read(&mut z, &es[0], 1 << 20).is_err(),
                "a changed byte fails the CRC"
            );
        }
        assert!(entries(&mut Cursor::new(b"not a zip at all, not at all".to_vec())).is_err());
    }

    fn zip_with(n: usize, comment: &str) -> Vec<u8> {
        let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
        for k in 0..n {
            w.start_file(
                format!("{}", k),
                SimpleFileOptions::default().compression_method(zip::CompressionMethod::Stored),
            )
            .unwrap();
        }
        w.set_comment(comment).unwrap();
        w.finish().unwrap().into_inner()
    }

    /// Short and empty files, the longest comment, exactly 65,535 entries, and a directory cut short.
    #[test]
    fn edges_of_the_end_record() {
        for short in [&b""[..], b"PK", b"PK\x05\x06"] {
            assert!(entries(&mut Cursor::new(short.to_vec())).is_err());
        }
        let z = zip_with(2, &"c".repeat(65_535));
        assert_eq!(entries(&mut Cursor::new(z)).unwrap().len(), 2);
        let z = zip_with(65_535, "");
        assert_eq!(entries(&mut Cursor::new(z)).unwrap().len(), 65_535);
        // the directory said to be one entry short: its count no longer matches
        let mut z = zip_with(3, "");
        let eocd = z.len() - 22;
        let one = 46 + 1; // a stored entry named "2": its directory record
        let size = u32_at(&z, eocd + 12) - one as u32;
        z[eocd + 12..eocd + 16].copy_from_slice(&size.to_le_bytes());
        assert!(entries(&mut Cursor::new(z)).is_err());
        // an end record's signature inside the comment is not the end record
        let mut fake = b"x".to_vec();
        fake.extend_from_slice(&[0x50, 0x4b, 0x05, 0x06]);
        fake.extend_from_slice(&[0; 18]);
        let z = zip_with(2, std::str::from_utf8(&fake).unwrap());
        assert_eq!(entries(&mut Cursor::new(z)).unwrap().len(), 2);
        // a digital signature record after the entries
        let mut z = zip_with(1, "");
        let eocd = z.len() - 22;
        let cd_end = u32_at(&z, eocd + 16) as usize + u32_at(&z, eocd + 12) as usize;
        assert_eq!(cd_end, eocd);
        let sig = [0x50, 0x4b, 0x05, 0x05, 2, 0, 0xAB, 0xCD];
        z.splice(cd_end..cd_end, sig);
        let eocd = z.len() - 22;
        let size = u32_at(&z, eocd + 12) + sig.len() as u32;
        z[eocd + 12..eocd + 16].copy_from_slice(&size.to_le_bytes());
        assert_eq!(entries(&mut Cursor::new(z)).unwrap().len(), 1);
    }
}
