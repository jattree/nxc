//! Reading a .nxc patch's accepted game files (spec/NXC-FORMAT.md, "TGT1"): their names, lengths and MD5s, which a
//! patch holds in the clear so that a reader on a PC can find the file under another name.

/// One file of an accepted target.
#[derive(Clone, Debug, PartialEq)]
pub struct TargetFile {
    pub name: String,
    pub len: u64,
    /// The MD5 the patch gives for it. A writer always includes it; a patch without one cannot be matched.
    pub md5: Option<[u8; 16]>,
}

/// One accepted dump: a single file, or a set of tapes (side A, side B...), which must all be beside the patch under
/// these names.
#[derive(Clone, Debug, PartialEq)]
pub struct Target {
    pub kind: u8,
    pub files: Vec<TargetFile>,
}

impl Target {
    /// Whether the Next's loader can play it: a .z80, .tap or .tzx (or a set of tapes), not a .sna. The same rule as
    /// the launcher's `readable` (tools/nxc_launcher.py).
    pub fn readable(&self) -> bool {
        !self.files[0].name.to_ascii_lowercase().ends_with(".sna")
    }
}

const HEADER: usize = 38;

/// The patch's TGT1 entries, in their order. Err for a file that is not a .nxc version 1, or whose blocks do not fit.
pub fn targets(f: &[u8]) -> Result<Vec<Target>, String> {
    if f.len() < HEADER || &f[..4] != b"NXC1" || f[4] != 1 || f[5] != 0 {
        return Err("not a .nxc version 1 file".into());
    }
    let mut out = Vec::new();
    let mut i = HEADER;
    while i < f.len() {
        if i + 8 > f.len() {
            return Err("the file ends inside a block header".into());
        }
        let tag = &f[i..i + 4];
        let n = u32::from_le_bytes(f[i + 4..i + 8].try_into().unwrap()) as usize;
        i += 8;
        if n > f.len() - i {
            return Err("the file ends inside a block".into());
        }
        if tag == b"TGT1"
            && let Some(t) = target(&f[i..i + n])?
        {
            out.push(t);
        }
        i += n;
    }
    Ok(out)
}

/// One TGT1 block's entry, or None if it is not one this reader understands. A file name that is not a bare name
/// makes the whole patch damaged, as the spec says: Err.
fn target(d: &[u8]) -> Result<Option<Target>, String> {
    Ok(entry(d)?.filter(|t| !t.files.is_empty()))
}

fn entry(d: &[u8]) -> Result<Option<Target>, String> {
    if d.len() < 30 {
        return Ok(None);
    }
    let kind = d[1];
    let len0 = u32::from_le_bytes(d[2..6].try_into().unwrap()) as u64;
    let mut lens = vec![len0];
    let mut text_at = 30;
    if kind & 0x80 != 0 {
        let Some(&n) = d.get(30) else { return Ok(None) };
        let n = n as usize;
        if !(2..=8).contains(&n) || d.len() < 31 + 5 * (n - 1) {
            return Ok(None);
        }
        for k in 0..n - 1 {
            let at = 31 + 5 * k;
            lens.push(u32::from_le_bytes(d[at + 1..at + 5].try_into().unwrap()) as u64);
        }
        text_at = 31 + 5 * (n - 1);
    } else if !(1..=4).contains(&kind) {
        return Ok(None);
    }
    let fields = text_fields(&d[text_at..]);
    let get = |k: &str| {
        fields
            .iter()
            .find(|(key, _)| key == k)
            .map(|(_, v)| v.clone())
    };
    let mut files = Vec::new();
    let mut device = false;
    for (k, len) in lens.iter().enumerate() {
        let suffix = if k == 0 {
            String::new()
        } else {
            format!("_{}", k + 1)
        };
        // `file` is required of every target: one without it is damage
        let Some(name) = get(&format!("file{}", suffix)) else {
            return Err("a target has no file name".into());
        };
        if !bare_name(&name) {
            return Err(format!(
                "a target's file name is not a bare name: {:?}",
                name
            ));
        }
        device |= windows_device(&name);
        let md5 = get(&format!("md5{}", suffix)).and_then(|h| hex16(&h));
        files.push(TargetFile {
            name,
            len: *len,
            md5,
        });
    }
    if device {
        return Ok(None);
    }
    Ok(Some(Target { kind, files }))
}

/// The `key=value` lines of a text block, each ended by a line feed.
pub fn text_fields(d: &[u8]) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for line in d.split(|&b| b == b'\n') {
        if let Some(eq) = line.iter().position(|&b| b == b'=') {
            let key = String::from_utf8_lossy(&line[..eq]).into_owned();
            if !key.is_empty()
                && key
                    .bytes()
                    .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_')
            {
                out.push((key, String::from_utf8_lossy(&line[eq + 1..]).into_owned()));
            }
        }
    }
    out
}

/// The spec's rule for `file`: a bare name, never a path, so that a copy under it can only land beside the patch.
pub fn bare_name(n: &str) -> bool {
    let b = n.as_bytes();
    !b.is_empty()
        && b.len() <= 127
        && b.iter()
            .all(|&c| (0x20..0x7f).contains(&c) && !b"/\\:*?\"<>|".contains(&c))
        && !n.contains("..")
        && b[0] != b' '
        && !matches!(b[b.len() - 1], b' ' | b'.')
}

/// CON, PRN, AUX, NUL, CONIN$, CONOUT$, CLOCK$, COM1-9 and LPT1-9, with any extension: Windows opens the device, not
/// a file, under such a name. Such a name is a bare name by the spec, but this app never writes one, and passes over
/// a target that has one (another target of the patch may still be copied).
pub fn windows_device(n: &str) -> bool {
    let stem = n
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end()
        .to_ascii_uppercase();
    matches!(
        stem.as_str(),
        "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$" | "CLOCK$"
    ) || (stem.len() == 4
        && (stem.starts_with("COM") || stem.starts_with("LPT"))
        && stem.as_bytes()[3].is_ascii_digit()
        && stem.as_bytes()[3] != b'0')
}

pub fn hex16(h: &str) -> Option<[u8; 16]> {
    let h = h.trim().as_bytes();
    if h.len() != 32 || !h.iter().all(u8::is_ascii_hexdigit) {
        return None;
    }
    let digit = |c: u8| (c as char).to_digit(16).unwrap() as u8;
    let mut out = [0u8; 16];
    for (k, o) in out.iter_mut().enumerate() {
        *o = digit(h[2 * k]) << 4 | digit(h[2 * k + 1]);
    }
    Some(out)
}

pub fn hex(d: &[u8]) -> String {
    d.iter().map(|b| format!("{:02x}", b)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::Path;

    /// Every published patch reads, and gives what tools/nxc.py gives (its .nfo's File and MD5 lines are written
    /// from the same fields).
    #[test]
    fn every_published_patch_reads() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../patches");
        let mut n = 0;
        for folder in std::fs::read_dir(&root).unwrap() {
            let folder = folder.unwrap().path();
            if !folder.is_dir() {
                continue;
            }
            for f in std::fs::read_dir(&folder).unwrap() {
                let p = f.unwrap().path();
                if p.extension().map(|e| e == "nxc").unwrap_or(false) {
                    let ts = targets(&std::fs::read(&p).unwrap()).unwrap();
                    assert!(!ts.is_empty(), "{:?}: no targets", p);
                    let nfo = std::fs::read_to_string(p.with_extension("nfo")).unwrap_or_default();
                    for t in &ts {
                        for file in &t.files {
                            let md5 = file
                                .md5
                                .unwrap_or_else(|| panic!("{:?}: {} has no MD5", p, file.name));
                            assert!(
                                nfo.contains(&hex(&md5)),
                                "{:?}: the .nfo does not name {}",
                                p,
                                hex(&md5)
                            );
                        }
                    }
                    n += 1;
                }
            }
        }
        assert!(n > 100, "only {} patches", n);
    }

    fn patch_with(text: &str) -> Vec<u8> {
        let mut f = b"NXC1\x01\x00".to_vec();
        f.resize(HEADER, 0);
        let mut d = vec![0u8, 1]; // index 0, a .z80
        d.extend_from_slice(&49_179u32.to_le_bytes());
        d.resize(30, 0);
        d.extend_from_slice(text.as_bytes());
        f.extend_from_slice(b"TGT1");
        f.extend_from_slice(&(d.len() as u32).to_le_bytes());
        f.extend_from_slice(&d);
        f
    }

    /// A target whose file name is a path makes the whole patch damaged, not just that target unknown; an MD5 in
    /// characters of more than one byte is no MD5, not a crash.
    #[test]
    fn a_bad_target_name_is_damage() {
        let md5 = "0123456789abcdef0123456789abcdef";
        let t = targets(&patch_with(&format!("file=Game.z80\nmd5={}\n", md5))).unwrap();
        assert_eq!(t[0].files[0].name, "Game.z80");
        assert!(t[0].files[0].md5.is_some());
        assert!(targets(&patch_with(&format!("file=../Game.z80\nmd5={}\n", md5))).is_err());
        assert!(
            targets(&patch_with("file=NUL.z80\n")).unwrap().is_empty(),
            "a device name: a target this app passes over, not damage"
        );
        assert!(
            targets(&patch_with("other=1\n")).is_err(),
            "no file: damage"
        );
        let wide = "é".repeat(16);
        assert_eq!(wide.len(), 32);
        assert_eq!(hex16(&wide), None);
        let t = targets(&patch_with(&format!("file=Game.z80\nmd5={}\n", wide))).unwrap();
        assert_eq!(t[0].files[0].md5, None);
        assert_eq!(hex16(&md5.to_uppercase()), hex16(md5));
    }

    #[test]
    fn names_that_could_leave_the_folder_are_refused() {
        for bad in [
            "../x.tap", "a/b.tap", "c:x.tap", " x.tap", "x.tap.", "x.tap ", "", "a\\b",
        ] {
            assert!(!bare_name(bad), "{:?}", bad);
        }
        assert!(bare_name("Jet Pac (1983)(Ultimate Play The Game)(16K).tap"));
        for dev in [
            "CON",
            "con.tap",
            "NUL.z80",
            "Aux",
            "PRN.txt",
            "COM1.tap",
            "lpt9.z80",
            "COM1 .tap",
            "CONIN$",
            "conout$.tap",
            "CLOCK$",
        ] {
            assert!(windows_device(dev), "{:?}", dev);
        }
        for fine in [
            "CONTRA.tap",
            "Console.z80",
            "COM.tap",
            "COM10.tap",
            "LPT0.tap",
            "Nul Points.tap",
        ] {
            assert!(bare_name(fine) && !windows_device(fine), "{:?}", fine);
        }
    }
}
