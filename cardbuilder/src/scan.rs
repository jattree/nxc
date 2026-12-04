//! Looking through the player's own games for the files the card's patches accept: a folder of any depth, or a zip,
//! with zips inside zips (TOSEC's packs are zips of zips). Only a file whose length one of the patches accepts is
//! read and hashed, so a whole collection is quick.

use crate::zipread;
use md5::{Digest, Md5};
use rayon::prelude::*;
use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::{Cursor, Read, Seek};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::Relaxed};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};

const INNER_ZIP_MAX: u64 = 1 << 30;
/// An inner zip up to this size is looked through in memory; a larger one from a temporary file, so that memory stays
/// small however many cores read at once.
const IN_MEMORY_MAX: u64 = 16 << 20;
/// Zips inside zips this deep at most.
const DEPTH_MAX: usize = 4;
const CHUNK: usize = 512;

/// The files wanted: each length a patch accepts, with the MD5s of that length.
#[derive(Default)]
pub struct Want {
    by_len: HashMap<u64, HashSet<[u8; 16]>>,
}

impl Want {
    pub fn add(&mut self, len: u64, md5: [u8; 16]) {
        self.by_len.entry(len).or_default().insert(md5);
    }
    fn wants_len(&self, len: u64) -> bool {
        self.by_len.contains_key(&len)
    }
    fn wants(&self, len: u64, md5: &[u8; 16]) -> bool {
        self.by_len
            .get(&len)
            .map(|s| s.contains(md5))
            .unwrap_or(false)
    }
}

/// Where a wanted file was found: a file, or an entry inside a zip (through any zips inside it, outermost first),
/// each entry by its place in its zip, since a zip may hold two entries of one name, and its name to show.
#[derive(Clone, Debug, PartialEq)]
pub enum Source {
    File(PathBuf),
    Zip(PathBuf, Vec<(usize, String)>),
}

impl Source {
    /// What to call it on the screen: the file's own name and where it is.
    pub fn describe(&self) -> String {
        match self {
            Source::File(p) => p.display().to_string(),
            Source::Zip(p, chain) => {
                let names: Vec<&str> = chain.iter().map(|(_, n)| n.as_str()).collect();
                format!("{} > {}", p.display(), names.join(" > "))
            }
        }
    }

    /// Where it is: its folder, or its zip (and the zips inside that it is in).
    pub fn place(&self) -> String {
        match self {
            Source::File(p) => p
                .parent()
                .map(|d| d.display().to_string())
                .unwrap_or_default(),
            Source::Zip(p, chain) => {
                let mut s = p.display().to_string();
                for (_, n) in &chain[..chain.len() - 1] {
                    s.push_str(" > ");
                    s.push_str(n);
                }
                s
            }
        }
    }

    pub fn short_name(&self) -> String {
        match self {
            Source::File(p) => p
                .file_name()
                .map(|n| n.to_string_lossy().into_owned())
                .unwrap_or_default(),
            Source::Zip(_, chain) => chain
                .last()
                .map(|(_, n)| n.rsplit('/').next().unwrap_or(n).to_string())
                .unwrap_or_default(),
        }
    }

    /// Its bytes, read again (for the copy).
    pub fn read(&self) -> Result<Vec<u8>, String> {
        match self {
            Source::File(p) => fs::read(p).map_err(|e| format!("{}: {}", p.display(), e)),
            Source::Zip(p, chain) => {
                let f = fs::File::open(p).map_err(|e| format!("{}: {}", p.display(), e))?;
                // each zip of the chain in turn: a small one in memory, a big one from a temporary file
                let mut cur: Box<dyn ReadSeek> = Box::new(f);
                let mut _kept: Vec<TempFile> = Vec::new();
                for (k, (i, name)) in chain.iter().enumerate() {
                    let es = zipread::entries(&mut *cur).map_err(|e| format!("{}: {}", name, e))?;
                    let e = es.get(*i).filter(|e| &e.name == name).ok_or_else(|| {
                        format!("{}: the zip has changed since it was looked through", name)
                    })?;
                    let what = |err: std::io::Error| format!("{}: {}", name, err);
                    if k + 1 == chain.len() {
                        return zipread::read(&mut *cur, e, INNER_ZIP_MAX).map_err(what);
                    }
                    if e.size <= IN_MEMORY_MAX {
                        let buf = zipread::read(&mut *cur, e, IN_MEMORY_MAX).map_err(what)?;
                        cur = Box::new(Cursor::new(buf));
                    } else {
                        let t = TempFile::from_entry(&mut *cur, e).map_err(what)?;
                        cur = Box::new(t.file.try_clone().map_err(what)?);
                        _kept.push(t);
                    }
                }
                Err("an empty chain of zips".into())
            }
        }
    }
}

pub struct Found {
    pub md5: [u8; 16],
    pub source: Source,
}

/// How the look is going, for the screen.
#[derive(Default)]
pub struct Progress {
    pub files: AtomicU64,
    pub hashed: AtomicU64,
    pub zips: AtomicU64,
    pub other_archives: AtomicU64,
    pub unreadable: AtomicU64,
    pub done: AtomicBool,
    pub cancel: AtomicBool,
    pub current: Mutex<String>,
}

fn lower_ext(name: &str) -> String {
    name.rsplit_once('.')
        .map(|(_, e)| e.to_ascii_lowercase())
        .unwrap_or_default()
}

const OTHER_ARCHIVES: &[&str] = &[
    "7z", "rar", "gz", "tgz", "tar", "bz2", "xz", "lha", "lzh", "arj",
];

/// Look through `root` (a folder or a zip), sending each wanted file found. Runs until done or cancelled.
pub fn scan(root: PathBuf, want: Arc<Want>, prog: Arc<Progress>, tx: Sender<Found>) {
    let mut files: Vec<(PathBuf, u64)> = Vec::new();
    if root.is_file() {
        let len = fs::metadata(&root).map(|m| m.len()).unwrap_or(0);
        files.push((root.clone(), len));
    } else {
        for e in walkdir::WalkDir::new(&root)
            .follow_links(false)
            .into_iter()
            .flatten()
        {
            if prog.cancel.load(Relaxed) {
                break;
            }
            if e.file_type().is_file() {
                let len = e.metadata().map(|m| m.len()).unwrap_or(0);
                files.push((e.into_path(), len));
            }
        }
    }
    let tx = Mutex::new(tx);
    let send = |f: Found| {
        let _ = tx.lock().unwrap().send(f);
    };
    // the zips first, the biggest first, so that a pack's many entries are shared out among the cores early
    files.sort_by_key(|(p, len)| {
        (
            lower_ext(&p.to_string_lossy()) != "zip",
            std::cmp::Reverse(*len),
        )
    });
    files.par_iter().for_each(|(path, len)| {
        if prog.cancel.load(Relaxed) {
            return;
        }
        let name = path.to_string_lossy();
        let ext = lower_ext(&name);
        if ext == "zip" {
            *prog.current.lock().unwrap() = path.display().to_string();
            scan_zip_file(path, &want, &prog, &send);
            prog.zips.fetch_add(1, Relaxed);
        } else {
            prog.files.fetch_add(1, Relaxed);
            if OTHER_ARCHIVES.contains(&ext.as_str()) {
                prog.other_archives.fetch_add(1, Relaxed);
            } else if want.wants_len(*len) {
                match fs::read(path) {
                    Ok(d) => {
                        prog.hashed.fetch_add(1, Relaxed);
                        let md5: [u8; 16] = Md5::digest(&d).into();
                        if want.wants(*len, &md5) {
                            send(Found {
                                md5,
                                source: Source::File(path.clone()),
                            });
                        }
                    }
                    Err(_) => {
                        prog.unreadable.fetch_add(1, Relaxed);
                    }
                }
            }
        }
    });
    prog.done.store(true, Relaxed);
}

/// A zip on disk: its directory read once, its entries in chunks across the cores, each chunk with the zip opened
/// afresh.
fn scan_zip_file(path: &Path, want: &Want, prog: &Progress, send: &(dyn Fn(Found) + Sync)) {
    let es = match fs::File::open(path).and_then(|mut f| zipread::entries(&mut f)) {
        Ok(es) => es,
        Err(_) => {
            prog.unreadable.fetch_add(1, Relaxed);
            return;
        }
    };
    let starts: Vec<usize> = (0..es.len()).step_by(CHUNK).collect();
    starts.par_iter().for_each(|&start| {
        if prog.cancel.load(Relaxed) {
            return;
        }
        if let Ok(mut f) = fs::File::open(path) {
            let end = (start + CHUNK).min(es.len());
            scan_entries(&mut f, &es, start..end, &[], path, want, prog, send);
        }
    });
}

#[allow(clippy::too_many_arguments)]
trait ReadSeek: Read + Seek {}
impl<T: Read + Seek> ReadSeek for T {}

/// An inner zip copied out to a temporary file of this app's own, removed when it is dropped.
struct TempFile {
    path: PathBuf,
    file: fs::File,
    size: u64,
}

/// The most inner zips copied out to temporary files at once, in bytes, whatever the number of cores: an inner zip
/// that would go past it is counted as unreadable instead of filling the disk.
const SPOOL_MAX: u64 = 4 << 30;
static SPOOLED: AtomicU64 = AtomicU64::new(0);
const TEMP_PREFIX: &str = "nxc-cardbuilder-";

impl TempFile {
    fn from_entry<R: Read + Seek + ?Sized>(
        r: &mut R,
        e: &zipread::Entry,
    ) -> std::io::Result<TempFile> {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        static TIDIED: std::sync::Once = std::sync::Once::new();
        TIDIED.call_once(tidy_old_temp_files);
        if SPOOLED.fetch_add(e.size, Relaxed) + e.size > SPOOL_MAX {
            SPOOLED.fetch_sub(e.size, Relaxed);
            return Err(std::io::Error::other("too much is copied out already"));
        }
        let nanos = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let path = std::env::temp_dir().join(format!(
            "{}{}-{}-{}.zip",
            TEMP_PREFIX,
            std::process::id(),
            nanos,
            NEXT.fetch_add(1, Relaxed)
        ));
        let file = match fs::OpenOptions::new()
            .read(true)
            .write(true)
            .create_new(true)
            .open(&path)
        {
            Ok(f) => f,
            Err(err) => {
                SPOOLED.fetch_sub(e.size, Relaxed);
                return Err(err);
            }
        };
        // from here on, dropping it removes the file and gives back its share
        let t = TempFile {
            path,
            file,
            size: e.size,
        };
        let mut w = t.file.try_clone()?;
        zipread::read_to(r, e, &mut w)?;
        Ok(t)
    }
}

impl Drop for TempFile {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.path);
        SPOOLED.fetch_sub(self.size, Relaxed);
    }
}

/// A name this app gives a temporary file, and no other: the prefix, then three numbers (process, time, count)
/// joined by "-", then ".zip". A player's own "nxc-cardbuilder-backup.zip" is not one.
fn ours(name: &str) -> bool {
    name.strip_prefix(TEMP_PREFIX)
        .and_then(|n| n.strip_suffix(".zip"))
        .is_some_and(|n| {
            let parts: Vec<&str> = n.split('-').collect();
            parts.len() == 3
                && parts
                    .iter()
                    .all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit()))
        })
}

/// Temporary files a run of this app left behind (one that was killed) more than a day ago.
fn tidy_old_temp_files() {
    let Ok(rd) = fs::read_dir(std::env::temp_dir()) else {
        return;
    };
    let day = std::time::Duration::from_secs(24 * 60 * 60);
    for e in rd.flatten() {
        let name = e.file_name();
        let name = name.to_string_lossy();
        if ours(&name)
            && let Ok(m) = e.metadata()
            && m.is_file()
            && m.modified()
                .ok()
                .and_then(|t| t.elapsed().ok())
                .is_some_and(|age| age > day)
        {
            let _ = fs::remove_file(e.path());
        }
    }
}

fn scan_entries<R: Read + Seek + ?Sized>(
    r: &mut R,
    es: &[zipread::Entry],
    range: std::ops::Range<usize>,
    chain: &[(usize, String)],
    outer: &Path,
    want: &Want,
    prog: &Progress,
    send: &(dyn Fn(Found) + Sync),
) {
    for i in range {
        if prog.cancel.load(Relaxed) {
            return;
        }
        let e = &es[i];
        if e.is_dir() {
            continue;
        }
        let ext = lower_ext(&e.name);
        let mut here = chain.to_vec();
        here.push((i, e.name.clone()));
        if ext == "zip" {
            if e.size > INNER_ZIP_MAX || chain.len() >= DEPTH_MAX {
                prog.unreadable.fetch_add(1, Relaxed);
                continue;
            }
            let look = |inner: &mut dyn ReadSeek| match zipread::entries(inner) {
                Ok(ies) => {
                    prog.zips.fetch_add(1, Relaxed);
                    scan_entries(inner, &ies, 0..ies.len(), &here, outer, want, prog, send)
                }
                Err(_) => {
                    prog.unreadable.fetch_add(1, Relaxed);
                }
            };
            if e.size <= IN_MEMORY_MAX {
                match zipread::read(r, e, IN_MEMORY_MAX) {
                    Ok(buf) => look(&mut Cursor::new(buf)),
                    Err(_) => {
                        prog.unreadable.fetch_add(1, Relaxed);
                    }
                }
            } else {
                match TempFile::from_entry(r, e) {
                    Ok(mut t) => look(&mut t.file),
                    Err(_) => {
                        prog.unreadable.fetch_add(1, Relaxed);
                    }
                }
            }
            continue;
        }
        prog.files.fetch_add(1, Relaxed);
        if OTHER_ARCHIVES.contains(&ext.as_str()) {
            prog.other_archives.fetch_add(1, Relaxed);
        } else if want.wants_len(e.size) {
            let Ok(buf) = zipread::read(r, e, INNER_ZIP_MAX) else {
                prog.unreadable.fetch_add(1, Relaxed);
                continue;
            };
            prog.hashed.fetch_add(1, Relaxed);
            let md5: [u8; 16] = Md5::digest(&buf).into();
            if want.wants(e.size, &md5) {
                send(Found {
                    md5,
                    source: Source::Zip(outer.to_path_buf(), here),
                });
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use zip::write::SimpleFileOptions;

    fn zip_of(entries: &[(&str, &[u8])]) -> Vec<u8> {
        let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
        for (name, data) in entries {
            w.start_file(*name, SimpleFileOptions::default()).unwrap();
            w.write_all(data).unwrap();
        }
        w.finish().unwrap().into_inner()
    }

    /// A file found loose, in a zip, and in a zip inside a zip inside a folder, each read back from where it was
    /// found; a file of a wanted length but another MD5 is not taken, nor a wanted MD5 under another length.
    /// A zip holding two entries of one name (a pack made from a .tap and a .tzx of one game): the one found is the
    /// one read back.
    #[test]
    fn entries_of_one_name_are_told_apart() {
        let dir = std::env::temp_dir().join(format!("nxc-cb-dup-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let want_bytes = b"the second one".to_vec();
        // the zip crate refuses to write a second entry of one name: write it under another, then rename it
        let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
        w.start_file("Game.zip", SimpleFileOptions::default())
            .unwrap();
        w.write_all(&zip_of(&[("Game.tap", b"not this, first")]))
            .unwrap();
        w.start_file("Gamx.zip", SimpleFileOptions::default())
            .unwrap();
        w.write_all(&zip_of(&[("Game.tap", &want_bytes)])).unwrap();
        let mut bytes = w.finish().unwrap().into_inner();
        let mut k = 0;
        while k + 8 <= bytes.len() {
            if &bytes[k..k + 8] == b"Gamx.zip" {
                bytes[k + 3] = b'e';
            }
            k += 1;
        }
        fs::write(dir.join("pack.zip"), &bytes).unwrap();
        let mut want = Want::default();
        want.add(want_bytes.len() as u64, Md5::digest(&want_bytes).into());
        let (tx, rx) = std::sync::mpsc::channel();
        scan(
            dir.join("pack.zip"),
            Arc::new(want),
            Arc::new(Progress::default()),
            tx,
        );
        let found: Vec<Found> = rx.try_iter().collect();
        assert_eq!(found.len(), 1);
        assert_eq!(found[0].source.read().unwrap(), want_bytes);
        assert!(
            matches!(&found[0].source, Source::Zip(_, c) if c[0].0 == 1),
            "the second entry of the name"
        );
        fs::remove_dir_all(&dir).unwrap();
    }

    /// An inner zip too big to hold in memory is looked through from a temporary file, which goes afterwards; zips
    /// nested deeper than DEPTH_MAX inside a file are not opened.
    #[test]
    fn big_and_deep_inner_zips() {
        let dir = std::env::temp_dir().join(format!("nxc-cb-deep-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let game = b"a game in a big zip".to_vec();
        let filler: Vec<u8> = (0..(IN_MEMORY_MAX as usize + 1000))
            .map(|i| (i * 31 % 253) as u8)
            .collect();
        let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
        let stored =
            SimpleFileOptions::default().compression_method(zip::CompressionMethod::Stored);
        w.start_file("filler.bin", stored).unwrap();
        w.write_all(&filler).unwrap();
        w.start_file("Game.tap", stored).unwrap();
        w.write_all(&game).unwrap();
        let big = w.finish().unwrap().into_inner();
        assert!(big.len() as u64 > IN_MEMORY_MAX);
        fs::write(dir.join("outer.zip"), zip_of(&[("big.zip", &big)])).unwrap();
        let deep_game = b"a game five zips down".to_vec();
        let mut z = zip_of(&[("Deep.tap", &deep_game)]);
        for k in 0..=DEPTH_MAX {
            z = zip_of(&[(&format!("{}.zip", k), &z)]);
        }
        fs::write(dir.join("deep.zip"), z).unwrap();
        let mut want = Want::default();
        for d in [&game, &deep_game] {
            want.add(d.len() as u64, Md5::digest(d).into());
        }
        let temps = || {
            fs::read_dir(std::env::temp_dir())
                .unwrap()
                .flatten()
                .filter(|e| {
                    e.file_name()
                        .to_string_lossy()
                        .starts_with(&format!("nxc-cardbuilder-{}-", std::process::id()))
                })
                .count()
        };
        let prog = Arc::new(Progress::default());
        let (tx, rx) = std::sync::mpsc::channel();
        scan(dir.clone(), Arc::new(want), prog, tx);
        let found: Vec<Found> = rx.try_iter().collect();
        assert_eq!(found.len(), 1);
        assert_eq!(found[0].source.read().unwrap(), game);
        assert_eq!(temps(), 0, "the temporary copy is gone");
        assert!(ours("nxc-cardbuilder-1234-1733300000000000000-0.zip"));
        for not_ours in [
            "nxc-cardbuilder-backup.zip",
            "nxc-cardbuilder-1-2.zip",
            "nxc-cardbuilder-1-2-x.zip",
            "nxc-cardbuilder-1-2-3.zip.bak",
            "other-1-2-3.zip",
        ] {
            assert!(!ours(not_ours), "{}", not_ours);
        }
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn finds_files_loose_and_in_zips_within_zips() {
        let dir = std::env::temp_dir().join(format!("nxc-cb-scan-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("Games/A")).unwrap();
        let (a, b, c) = (
            b"game a, loose".to_vec(),
            b"game b, zipped".to_vec(),
            b"game c, in a zip in a zip".to_vec(),
        );
        fs::write(dir.join("Games/A/Some Name.tap"), &a).unwrap();
        fs::write(dir.join("Games/A/decoy.tap"), b"other bytes!!").unwrap(); // the length of a, not its MD5
        fs::write(
            dir.join("Games/b.zip"),
            zip_of(&[("B (1985).tzx", &b), ("readme.txt", b"x")]),
        )
        .unwrap();
        let inner = zip_of(&[("C/C (1987)(Ocean).z80", &c)]);
        fs::write(
            dir.join("Games/A/pack.zip"),
            zip_of(&[("Sinclair/C.zip", &inner)]),
        )
        .unwrap();
        fs::write(dir.join("Games/d.7z"), b"7z").unwrap();
        let mut want = Want::default();
        for d in [&a, &b, &c] {
            want.add(d.len() as u64, Md5::digest(d).into());
        }
        let prog = Arc::new(Progress::default());
        let (tx, rx) = std::sync::mpsc::channel();
        scan(dir.join("Games"), Arc::new(want), prog.clone(), tx);
        let found: Vec<Found> = rx.try_iter().collect();
        assert_eq!(
            found.len(),
            3,
            "{:?}",
            found
                .iter()
                .map(|f| f.source.describe())
                .collect::<Vec<_>>()
        );
        for f in &found {
            let d = f.source.read().unwrap();
            assert_eq!(<[u8; 16]>::from(Md5::digest(&d)), f.md5);
        }
        assert!(found.iter().any(|f| f.source
            == Source::Zip(
                dir.join("Games/A/pack.zip"),
                vec![
                    (0, "Sinclair/C.zip".into()),
                    (0, "C/C (1987)(Ocean).z80".into())
                ]
            )));
        assert_eq!(prog.other_archives.load(Relaxed), 1);
        assert!(prog.done.load(Relaxed));
        // a zip given on its own, not a folder
        let prog = Arc::new(Progress::default());
        let (tx, rx) = std::sync::mpsc::channel();
        let mut want = Want::default();
        want.add(c.len() as u64, Md5::digest(&c).into());
        scan(dir.join("Games/A/pack.zip"), Arc::new(want), prog, tx);
        assert_eq!(rx.try_iter().count(), 1);
        fs::remove_dir_all(&dir).unwrap();
    }
}
