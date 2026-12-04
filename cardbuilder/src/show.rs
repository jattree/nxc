//! The launcher's gameplay clips (spec/SHOW-FORMAT.md): SHOW.IDX and each game's SHOW/<L>/<NAME>.PAK in the card's
//! c:/nxc/_games/, decoded as tools/show_pack.py does (its `play` is the reference), with the same checks.

use crate::zx0;

pub const PANEL_W: usize = 160;
pub const PANEL_H: usize = 120;
const IDX_HEADER: usize = 32;
const ENTRY_SIZE: usize = 48;
const FILE_HEADER: u32 = 16;
const NO_ENTRY: u16 = 0xFFFF;
const RECORD_MAX: usize = 8192;
const DECODED_MAX: usize = 8192;
const E_LOOPS: u8 = 1;
const R_KEY: u8 = 1;
const R_ZX0: u8 = 2;
const R_LOOP: u8 = 4;
const R_MORE: u8 = 8;

pub const REEL: u8 = 1;
pub const WIPE: u8 = 2;
pub const CARD: u8 = 3;
pub const WIPE_REEL: u8 = 4;

pub fn sum32(d: &[u8]) -> u32 {
    let (mut a, mut b) = (0u32, 0u32);
    for &x in d {
        a = (a + x as u32) & 0xFFFF;
        b = (b + a) & 0xFFFF;
    }
    b << 16 | a
}

fn check16(d: &[u8]) -> u16 {
    let s = sum32(d);
    ((s ^ (s >> 16)) & 0xFFFF) as u16
}

fn u16_at(d: &[u8], i: usize) -> u16 {
    u16::from_le_bytes([d[i], d[i + 1]])
}

fn u32_at(d: &[u8], i: usize) -> u32 {
    u32::from_le_bytes(d[i..i + 4].try_into().unwrap())
}

#[derive(Clone, Debug)]
#[allow(dead_code)] // every field of the index, as the spec lists them
pub struct Entry {
    pub row: u16,
    pub kind: u8,
    pub flags: u8,
    pub w: usize,
    pub h: usize,
    pub x: usize,
    pub y: usize,
    pub frames: u16,
    pub period: u8,
    pub letter: char,
    pub build: u8,
    pub name: String,
    pub file_len: u32,
    pub file_sum: u32,
    pub offset: u32,
    pub len: u32,
    pub sum: u32,
    pub loop_at: u32,
}

impl Entry {
    /// Where its game's clip file is, from c:/nxc/_games/.
    pub fn card_path(&self) -> String {
        format!("SHOW/{}/{}.PAK", self.letter, self.name)
    }
}

pub struct Index {
    table: Vec<u16>,
    pub entries: Vec<Entry>,
}

/// SHOW.IDX, checked as the launcher must before it uses it, and bound to this card's GAMES.TXT: None if it is
/// damaged, of another version or made for another catalogue (then there are no clips at all, as on the Next).
pub fn read_index(idx: &[u8], games_txt: &[u8]) -> Option<Index> {
    if idx.len() < IDX_HEADER + 4 || &idx[..4] != b"NXSH" {
        return None;
    }
    if u32_at(idx, idx.len() - 4) != sum32(&idx[..idx.len() - 4]) {
        return None;
    }
    if idx[4] != 1 || idx[5] as usize != IDX_HEADER || idx[6] as usize != ENTRY_SIZE {
        return None;
    }
    if (idx[22] as usize, idx[23] as usize) != (PANEL_W, PANEL_H) {
        return None;
    }
    let (glen, gsum) = (u32_at(idx, 8), u32_at(idx, 12));
    let rows = u16_at(idx, 16) as usize;
    let count = u16_at(idx, 18) as usize;
    if idx.len() != IDX_HEADER + 2 * rows + ENTRY_SIZE * count + 4 {
        return None;
    }
    if glen as usize != games_txt.len() || gsum != sum32(games_txt) {
        return None;
    }
    let table = (0..rows).map(|r| u16_at(idx, IDX_HEADER + 2 * r)).collect();
    let base = IDX_HEADER + 2 * rows;
    let mut entries = Vec::with_capacity(count);
    for i in 0..count {
        let e = &idx[base + i * ENTRY_SIZE..base + (i + 1) * ENTRY_SIZE];
        let name = String::from_utf8_lossy(&e[16..24]).into_owned();
        let entry = Entry {
            row: u16_at(e, 0),
            kind: e[2],
            flags: e[3],
            w: e[4] as usize,
            h: e[5] as usize,
            x: e[6] as usize,
            y: e[7] as usize,
            frames: u16_at(e, 8),
            period: e[10],
            letter: e[12] as char,
            build: e[13],
            name,
            file_len: u32_at(e, 24),
            file_sum: u32_at(e, 28),
            offset: u32_at(e, 32),
            len: u32_at(e, 36),
            sum: u32_at(e, 40),
            loop_at: u32_at(e, 44),
        };
        let fits = entry.w > 0
            && entry.x + entry.w <= PANEL_W
            && entry.h > 0
            && entry.y + entry.h <= PANEL_H;
        let named = entry.name.len() == 8
            && entry
                .name
                .bytes()
                .all(|c| c.is_ascii_digit() || (b'A'..=b'F').contains(&c));
        let letter = entry.letter == '0' || entry.letter.is_ascii_uppercase();
        if !fits
            || !named
            || !letter
            || !(1..=4).contains(&entry.kind)
            || entry.row as usize >= rows
        {
            return None;
        }
        if entry.offset < FILE_HEADER
            || entry.offset as u64 + entry.len as u64 > entry.file_len as u64
        {
            return None;
        }
        entries.push(entry);
    }
    Some(Index { table, entries })
}

impl Index {
    /// A game's entries, by its line in GAMES.TXT (0 the first after the version line).
    pub fn entries_for(&self, row: usize) -> Vec<&Entry> {
        let first = match self.table.get(row) {
            Some(&f) if f != NO_ENTRY => f as usize,
            _ => return Vec::new(),
        };
        self.entries[first.min(self.entries.len())..]
            .iter()
            .take_while(|e| e.row as usize == row)
            .collect()
    }
}

/// Whether a game's clip file is the one its entry names.
pub fn file_ok(e: &Entry, data: &[u8]) -> bool {
    data.len() == e.file_len as usize
        && sum32(data) == e.file_sum
        && &data[..4] == b"NXSP"
        && data[4] == 1
}

/// A decoded clip: its frames, each w x h palette indices row by row, and where it goes in the panel.
pub struct Clip {
    pub kind: u8,
    pub w: usize,
    pub h: usize,
    pub x: usize,
    pub y: usize,
    pub period: u8,
    pub frames: Vec<Vec<u8>>,
}

/// An entry's frames from its game's clip file, checked as the player checks them; None for anything wrong, which
/// on the Next means the normal panel for that game.
pub fn decode_entry(file: &[u8], e: &Entry) -> Option<Clip> {
    if !file_ok(e, file) {
        return None;
    }
    let data = &file[e.offset as usize..(e.offset + e.len) as usize];
    if sum32(data) != e.sum {
        return None;
    }
    let frames = play(data, e.w, e.h, e.frames as usize, e.flags & E_LOOPS != 0)?;
    Some(Clip {
        kind: e.kind,
        w: e.w,
        h: e.h,
        x: e.x,
        y: e.y,
        period: e.period,
        frames,
    })
}

/// The most a clip's frames may take in memory: 64 MiB, some 3,400 frames of a full 160 by 120 picture.
const FRAMES_BYTES: usize = 64 << 20;

/// Decode an entry's records as the player does: the frames it shows (the loop record must bring back frame 0).
pub fn play(data: &[u8], w: usize, h: usize, frames: usize, loops: bool) -> Option<Vec<Vec<u8>>> {
    // a clip that says it has no frames, or more than fit in FRAMES_BYTES, is not played (a damaged index could
    // otherwise make the decoder keep gigabytes of frames before the count is checked)
    if frames == 0 || w * h == 0 || w.saturating_mul(h).saturating_mul(frames) > FRAMES_BYTES {
        return None;
    }
    let mut canvas = vec![0u8; w * h];
    let mut shown: Vec<Vec<u8>> = Vec::new();
    let mut drawn = vec![false; w * h];
    let mut drawn_n = 0usize;
    let mut first = true;
    let mut seen_loop = false;
    let mut last_more = false;
    let mut i = 0;
    while i < data.len() {
        if i + 5 > data.len() {
            return None;
        }
        let size = u16_at(data, i) as usize;
        let flags = data[i + 2];
        let check = u16_at(data, i + 3);
        if size + 5 > RECORD_MAX || i + 5 + size > data.len() {
            return None;
        }
        let stored = &data[i + 5..i + 5 + size];
        if check16(stored) != check || flags & !(R_KEY | R_ZX0 | R_LOOP | R_MORE) != 0 {
            return None;
        }
        if flags & R_LOOP != 0 {
            seen_loop = true;
        } else if seen_loop {
            return None;
        }
        if first {
            if flags & R_KEY == 0 {
                return None;
            }
            first = false;
        }
        let payload = if flags & R_ZX0 != 0 {
            if stored.len() < 2 {
                return None;
            }
            let n = u16_at(stored, 0) as usize;
            if n > DECODED_MAX {
                return None;
            }
            let out = zx0::decode(&stored[2..], n)?;
            if out.len() != n {
                return None;
            }
            out
        } else {
            stored.to_vec()
        };
        apply(&mut canvas, &payload, w, h, &mut drawn, &mut drawn_n)?;
        last_more = flags & R_MORE != 0;
        if !last_more {
            if shown.is_empty() && drawn_n != w * h {
                return None;
            }
            if flags & R_LOOP != 0 {
                if shown.first() != Some(&canvas) {
                    return None;
                }
            } else {
                if shown.len() == frames {
                    return None; // more frames than the index says
                }
                shown.push(canvas.clone());
            }
            drawn.iter_mut().for_each(|d| *d = false);
            drawn_n = 0;
        }
        i += 5 + size;
    }
    if last_more || shown.len() != frames || (loops && frames > 1 && !seen_loop) {
        return None;
    }
    Some(shown)
}

/// Draw one record's columns on the canvas.
fn apply(
    canvas: &mut [u8],
    p: &[u8],
    w: usize,
    h: usize,
    drawn: &mut [bool],
    drawn_n: &mut usize,
) -> Option<()> {
    let mut i = 0;
    let mut last_x: i32 = -1;
    loop {
        let x = *p.get(i)? as usize;
        if x == 0xFF {
            return if i == p.len() - 1 { Some(()) } else { None };
        }
        if x >= w || x as i32 <= last_x {
            return None;
        }
        last_x = x as i32;
        let n = *p.get(i + 1)? as usize;
        i += 2;
        let mut last_y: i32 = -1;
        for _ in 0..n {
            let y = *p.get(i)? as usize;
            let c = *p.get(i + 1)?;
            let count = (c & 0x7F) as usize;
            if count == 0 || y as i32 <= last_y || y + count > h {
                return None;
            }
            for k in 0..count {
                let px = if c & 0x80 != 0 {
                    *p.get(i + 2)?
                } else {
                    *p.get(i + 2 + k)?
                };
                let at = (y + k) * w + x;
                canvas[at] = px;
                if !drawn[at] {
                    drawn[at] = true;
                    *drawn_n += 1;
                }
            }
            i += if c & 0x80 != 0 { 3 } else { 2 + count };
            last_y = (y + count - 1) as i32;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::Path;

    /// tests/vectors/show: every entry of the small pack gives exactly the frames FRAMES.BIN holds, as the
    /// launcher's player must.
    #[test]
    fn vectors_give_their_frames() {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../tests/vectors/show");
        let games = std::fs::read(dir.join("GAMES.TXT")).unwrap();
        let idx = read_index(&std::fs::read(dir.join("SHOW.IDX")).unwrap(), &games)
            .expect("SHOW.IDX reads");
        let want = std::fs::read(dir.join("FRAMES.BIN")).unwrap();
        let mut at = 0;
        let mut kinds = Vec::new();
        for e in &idx.entries {
            let file = std::fs::read(dir.join(e.card_path())).unwrap();
            let clip = decode_entry(&file, e)
                .unwrap_or_else(|| panic!("entry of row {} does not decode", e.row));
            for f in &clip.frames {
                assert_eq!(
                    &f[..],
                    &want[at..at + e.w * e.h],
                    "row {} type {}",
                    e.row,
                    e.kind
                );
                at += e.w * e.h;
            }
            kinds.push(e.kind);
        }
        assert_eq!(at, want.len(), "FRAMES.BIN has frames no entry gave");
        assert!(kinds.contains(&REEL) && kinds.contains(&WIPE) && kinds.contains(&CARD));
        assert!(
            idx.entries.iter().any(|e| e.flags & 2 != 0),
            "no zx0 entry: the decoder went untested"
        );
    }

    /// A clip that says it has no frames, or more than fit in memory, is not decoded at all.
    #[test]
    fn frame_counts_are_checked_first() {
        assert!(play(&[], 160, 120, 0, false).is_none());
        assert!(play(&[], 0, 120, 1, false).is_none());
        assert!(play(&[0; 64], 160, 120, 60_000, true).is_none());
    }

    #[test]
    fn a_stale_index_gives_no_clips() {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../tests/vectors/show");
        let mut games = std::fs::read(dir.join("GAMES.TXT")).unwrap();
        games.push(b'x');
        assert!(read_index(&std::fs::read(dir.join("SHOW.IDX")).unwrap(), &games).is_none());
    }
}
