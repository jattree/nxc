//! The SD card: finding it, the catalogue INSTALL put on it (c:/nxc/_games/GAMES.TXT and each game's patch), what
//! each game's folder already holds, and copying a game file into it.
//!
//! Names on the card are matched without regard to case, as FAT does (and as tools/setup_card.py does).

use crate::nxc::{self, Target};
use md5::{Digest, Md5};
use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

/// A child of `dir` by name, matched without regard to case.
pub fn child(dir: &Path, name: &str) -> Option<PathBuf> {
    let exact = dir.join(name);
    if exact.exists() {
        return Some(exact);
    }
    let lower = name.to_lowercase();
    fs::read_dir(dir)
        .ok()?
        .flatten()
        .find(|e| e.file_name().to_string_lossy().to_lowercase() == lower)
        .map(|e| e.path())
}

pub fn path_in(root: &Path, parts: &[&str]) -> Option<PathBuf> {
    let mut p = root.to_path_buf();
    for part in parts {
        p = child(&p, part)?;
    }
    Some(p)
}

#[derive(Clone, Debug, PartialEq)]
pub enum CardState {
    /// nxc is on it: c:/nxc/_games/GAMES.TXT is there.
    Ready(usize),
    /// A Next card, with the release's folder copied but INSTALL.NEX not run yet.
    NotInstalled,
    /// A Next card without nxc.
    NoNxc,
    /// The system card of a Next whose games are on a second card, the library card, in this drive of the Next's.
    LibraryOn(char),
}

/// Where a system card says the games are: the drive, and the library card's identity once INSTALL has paired it.
#[derive(Clone, Debug, PartialEq)]
pub struct Library {
    pub drive: char,
    pub id: Option<[u8; 8]>,
}

/// nextzxos/NXCLIB.DRV, as firmware/library_drive.asm reads it: the drive letter, then the library card's eight-byte
/// identity if it is paired; its old name if a replacement was cut short. None for games on this card itself (no file,
/// or C), and for a file of any other shape, which INSTALL.NEX and the launcher refuse too.
pub fn library_of(root: &Path) -> Option<Library> {
    let os = child(root, "nextzxos")?;
    let d = fs::read(child(&os, "NXCLIB.DRV").or_else(|| child(&os, "NXCLIB.OLD"))?).ok()?;
    let drive = *d.first()? as char;
    if !matches!(drive, 'D'..='P') || drive == 'M' {
        return None;
    }
    match d.len() {
        1 => Some(Library { drive, id: None }),
        9 => Some(Library {
            drive,
            id: d[1..].try_into().ok(),
        }),
        _ => None,
    }
}

/// The identity INSTALL gave a library card: NXCLIB.ID in its top folder, eight bytes.
pub fn library_id(root: &Path) -> Option<[u8; 8]> {
    fs::read(child(root, "NXCLIB.ID")?).ok()?.try_into().ok()
}

/// The library card that goes with this system card, if it is one of these.
pub fn library_card(system: &Path, roots: &[PathBuf]) -> Option<PathBuf> {
    let want = library_of(system)?.id?;
    roots
        .iter()
        .find(|r| r.as_path() != system && library_id(r) == Some(want))
        .cloned()
}

/// What to say when the games are on a card that is not here.
pub fn on_library_card(drive: char) -> String {
    format!("Its games are on the card in drive {}: put that in", drive)
}

#[derive(Clone, Debug)]
pub struct CardChoice {
    pub root: PathBuf,
    pub label: String,
    pub state: CardState,
}

/// What a folder is, as a card: None if it is not a NextZXOS card at all.
pub fn card_state(root: &Path) -> Option<CardState> {
    // first: an nxc folder left on the system card from before is not the one its Next reads
    if let Some(l) = library_of(root) {
        return Some(CardState::LibraryOn(l.drive));
    }
    if let Some(g) = path_in(root, &["nxc", "_games", "GAMES.TXT"]) {
        let n = fs::read(&g)
            .ok()
            .and_then(|d| read_games(&d))
            .map(|g| g.len())
            .unwrap_or(0);
        return Some(CardState::Ready(n));
    }
    path_in(root, &["NEXTZXOS"])?;
    Some(if path_in(root, &["nxc-install"]).is_some() {
        CardState::NotInstalled
    } else {
        CardState::NoNxc
    })
}

/// The cards this computer has mounted: every top folder of a removable drive that is a NextZXOS card.
pub fn find_cards() -> Vec<CardChoice> {
    let mut roots: Vec<PathBuf> = Vec::new();
    // Windows: drive letters of removable and fixed drives only (a USB card reader can be either); network drives,
    // optical drives and letters with nothing behind them are never opened, so a dead network share cannot hold up
    // the search
    #[cfg(target_os = "windows")]
    {
        unsafe extern "system" {
            fn GetLogicalDrives() -> u32;
            fn GetDriveTypeW(root: *const u16) -> u32;
        }
        const DRIVE_REMOVABLE: u32 = 2;
        const DRIVE_FIXED: u32 = 3;
        let mask = unsafe { GetLogicalDrives() };
        for k in 0..26u32 {
            if mask & (1 << k) == 0 {
                continue;
            }
            let root = format!("{}:\\", (b'A' + k as u8) as char);
            let wide: Vec<u16> = root.encode_utf16().chain(Some(0)).collect();
            if matches!(
                unsafe { GetDriveTypeW(wide.as_ptr()) },
                DRIVE_REMOVABLE | DRIVE_FIXED
            ) {
                roots.push(PathBuf::from(root));
            }
        }
    }
    // macOS: local volumes under /Volumes, from the mount table as it stands (MNT_NOWAIT asks no file system anything,
    // so a stalled network share cannot hold up the search)
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::ffi::OsStrExt;
        let mut mounts: *mut libc::statfs = std::ptr::null_mut();
        let n = unsafe { libc::getmntinfo(&mut mounts, libc::MNT_NOWAIT) };
        if n > 0 && !mounts.is_null() {
            for m in unsafe { std::slice::from_raw_parts(mounts, n as usize) } {
                if m.f_flags & libc::MNT_LOCAL as u32 == 0 {
                    continue;
                }
                let name = unsafe { std::ffi::CStr::from_ptr(m.f_mntonname.as_ptr()) };
                let path = PathBuf::from(std::ffi::OsStr::from_bytes(name.to_bytes()));
                if path.parent() == Some(Path::new("/Volumes")) {
                    roots.push(path);
                }
            }
        }
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        let user = std::env::var("USER").unwrap_or_default();
        for base in [
            format!("/run/media/{}", user),
            format!("/media/{}", user),
            "/media".into(),
            "/mnt".into(),
        ] {
            if let Ok(rd) = fs::read_dir(&base) {
                roots.extend(rd.flatten().map(|e| e.path()));
            }
        }
    }
    let mut out = Vec::new();
    for root in roots {
        if let Some(state) = card_state(&root) {
            #[cfg(not(target_os = "windows"))]
            let label = root
                .file_name()
                .map(|n| n.to_string_lossy().into_owned())
                .unwrap_or_else(|| root.display().to_string());
            #[cfg(target_os = "windows")]
            let label = root
                .display()
                .to_string()
                .trim_end_matches('\\')
                .to_string();
            if !out.iter().any(|c: &CardChoice| c.root == root) {
                out.push(CardChoice { root, label, state });
            }
        }
    }
    out
}

/// A game in the card's catalogue.
#[derive(Clone, Debug)]
pub struct Game {
    /// Its line in GAMES.TXT after the version line: its row in SHOW.IDX.
    pub row: usize,
    pub title: String,
    pub folder: String,
    pub patch: String,
    pub publisher: String,
    pub version: String,
    /// From its patch: every accepted dump with its MD5s. Empty if the patch is not on the card or does not read.
    pub targets: Vec<Target>,
}

const GAMES_MAGIC: &[u8] = b"NXC games 1";
const GAMES_MAX: usize = 4096;
const LINE_MAX: usize = 1023;

/// GAMES.TXT's games as the launcher reads them (tools/nxc_launcher.py read_games): CRLF lines of nine tab-separated
/// fields after the version line; a line of other than nine fields, or whose first eight are not within its first
/// 1,023 bytes, is skipped.
pub fn read_games(data: &[u8]) -> Option<Vec<Game>> {
    let mut lines = data
        .split(|&b| b == b'\n')
        .map(|l| l.strip_suffix(b"\r").unwrap_or(l));
    if lines.next()? != GAMES_MAGIC {
        return None;
    }
    let mut out = Vec::new();
    for (row, line) in lines.enumerate() {
        let tabs = |l: &[u8]| l.iter().filter(|&&b| b == b'\t').count();
        if tabs(line) != 8 || tabs(&line[..line.len().min(LINE_MAX)]) != 8 {
            continue;
        }
        let parts: Vec<String> = line
            .split(|&b| b == b'\t')
            .map(|p| p.iter().map(|&c| c as char).collect())
            .collect();
        out.push(Game {
            row,
            title: parts[0].clone(),
            folder: parts[1].clone(),
            patch: parts[2].clone(),
            publisher: parts[3].clone(),
            version: parts[4].clone(),
            targets: Vec::new(),
        });
        if out.len() == GAMES_MAX {
            break;
        }
    }
    Some(out)
}

/// The card's catalogue, each game with its patch's targets.
#[allow(dead_code)]
pub struct Catalogue {
    pub root: PathBuf,
    pub nxc: PathBuf,
    pub games_txt: Vec<u8>,
    pub games: Vec<Game>,
    /// The device the nxc folder was on when the card was opened (unix), to tell a card swapped under the same
    /// path.
    pub dev: Option<u64>,
}

/// A folder or file name from GAMES.TXT, used as one step below nxc/: never a path, never "." or "..", nothing that
/// leaves the card.
fn one_step(n: &str) -> bool {
    !n.is_empty()
        && n != "."
        && n != ".."
        && n.chars().all(|c| !c.is_control() && !"/\\:".contains(c))
        && !n.starts_with(' ')
}

/// Which volume a path is on: its device (unix), or its volume's serial number (Windows).
fn device_of(p: &Path) -> Option<u64> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        fs::metadata(p).ok().map(|m| m.dev())
    }
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        unsafe extern "system" {
            fn GetVolumePathNameW(file: *const u16, root: *mut u16, len: u32) -> i32;
            fn GetVolumeInformationW(
                root: *const u16,
                name: *mut u16,
                name_len: u32,
                serial: *mut u32,
                longest: *mut u32,
                flags: *mut u32,
                fs_name: *mut u16,
                fs_name_len: u32,
            ) -> i32;
        }
        let wide: Vec<u16> = p.as_os_str().encode_wide().chain(Some(0)).collect();
        let mut root = [0u16; 1024];
        if unsafe { GetVolumePathNameW(wide.as_ptr(), root.as_mut_ptr(), root.len() as u32) } == 0 {
            return None;
        }
        let mut serial = 0u32;
        let ok = unsafe {
            GetVolumeInformationW(
                root.as_ptr(),
                std::ptr::null_mut(),
                0,
                &mut serial,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                0,
            )
        };
        (ok != 0).then_some(serial as u64)
    }
    #[cfg(not(any(unix, windows)))]
    {
        let _ = p;
        None
    }
}

/// A real folder, not a link to somewhere else (a symbolic link, or a junction on Windows).
fn real_dir(p: &Path) -> bool {
    fs::symlink_metadata(p)
        .map(|m| m.is_dir() && !m.file_type().is_symlink())
        .unwrap_or(false)
}

impl Catalogue {
    pub fn load(root: &Path) -> Result<Catalogue, String> {
        if let Some(l) = library_of(root) {
            return Err(on_library_card(l.drive));
        }
        let nxc_dir = child(root, "nxc").ok_or("this card has no nxc folder")?;
        if !real_dir(&nxc_dir) {
            return Err("the card's nxc folder is a link to somewhere else".into());
        }
        let gpath = path_in(&nxc_dir, &["_games", "GAMES.TXT"])
            .ok_or("this card has no nxc/_games/GAMES.TXT")?;
        let games_txt = fs::read(&gpath).map_err(|e| format!("GAMES.TXT: {}", e))?;
        let mut games =
            read_games(&games_txt).ok_or("GAMES.TXT is not a games list this app reads")?;
        games.retain(|g| one_step(&g.folder) && one_step(&g.patch));
        for g in &mut games {
            if let Some(dir) = child(&nxc_dir, &g.folder)
                && real_dir(&dir)
                && let Some(p) = child(&dir, &g.patch)
                && let Ok(d) = fs::read(&p)
            {
                g.targets = nxc::targets(&d).unwrap_or_default();
            }
        }
        let dev = device_of(&nxc_dir);
        Ok(Catalogue {
            root: root.to_path_buf(),
            nxc: nxc_dir,
            games_txt,
            games,
            dev,
        })
    }

    /// Whether the card at this path is still the card that was opened: the same GAMES.TXT, its nxc folder a real
    /// folder, on the same device. Asked before each game is written and before LAUNCH.DAT is taken away, so that a
    /// card swapped for another under the same drive letter or mount point is not written to.
    pub fn same_card(&self) -> Result<(), String> {
        let gone =
            "the card is not the one that was opened (was it taken out?): nothing more is written";
        if !real_dir(&self.nxc) || device_of(&self.nxc) != self.dev {
            return Err(gone.into());
        }
        let now = path_in(&self.nxc, &["_games", "GAMES.TXT"]).and_then(|p| fs::read(p).ok());
        if now.as_deref() != Some(&self.games_txt[..]) {
            return Err(gone.into());
        }
        Ok(())
    }

    /// The game's folder on the card: one step below nxc/, and a real folder.
    pub fn folder(&self, g: &Game) -> Option<PathBuf> {
        if !one_step(&g.folder) {
            return None;
        }
        child(&self.nxc, &g.folder).filter(|d| real_dir(d))
    }
}

/// What a game's folder on the card holds.
#[derive(Clone, Debug, PartialEq)]
pub enum OnCard {
    /// A file (or a set's files) its patch accepts, by MD5.
    Has,
    /// A file of a length its patch accepts that is not one of its files: the loader will refuse it.
    WrongFile(String),
    /// Nothing it can play.
    Missing,
    /// The game's folder or patch is not on the card.
    NoFolder,
}

pub fn md5_of(d: &[u8]) -> [u8; 16] {
    Md5::digest(d).into()
}

/// The (name, length) of each file in a folder.
fn listing(dir: &Path) -> Vec<(String, u64, PathBuf)> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(dir) {
        for e in rd.flatten() {
            if let Ok(m) = e.metadata()
                && m.is_file()
            {
                out.push((
                    e.file_name().to_string_lossy().into_owned(),
                    m.len(),
                    e.path(),
                ));
            }
        }
    }
    out
}

/// What the game's folder holds, by the files' MD5s, found in the loader's order (spec/NXC-FORMAT.md, "Applying a
/// patch", step 3): each target's file under its own name, then the patch's own name with .z80; only if none of those
/// is there with a length a target has, any file in the folder of a one-file target's length. A wrong file under a
/// listed name therefore hides a right one under another name, as it does on the Next.
pub fn on_card(cat: &Catalogue, g: &Game) -> OnCard {
    let Some(dir) = cat.folder(g) else {
        return OnCard::NoFolder;
    };
    if g.targets.is_empty() {
        return OnCard::NoFolder;
    }
    let files = listing(&dir);
    let readable: Vec<&Target> = g.targets.iter().filter(|t| t.readable()).collect();
    let md5_at = |path: &Path| fs::read(path).ok().map(|d| md5_of(&d));
    let named = |name: &str| {
        files
            .iter()
            .find(|(n, _, _)| n.eq_ignore_ascii_case(name))
            .cloned()
    };
    // a set: its first file is the one found, the others must be beside it under their names
    let whole = |t: &Target, first_md5: Option<[u8; 16]>| {
        first_md5.is_some()
            && first_md5 == t.files[0].md5
            && t.files[1..].iter().all(|f| {
                named(&f.name).is_some_and(|(_, len, path)| len == f.len && md5_at(&path) == f.md5)
            })
    };
    let mut order: Vec<String> = readable.iter().map(|t| t.files[0].name.clone()).collect();
    order.push(format!(
        "{}.z80",
        g.patch.strip_suffix(".nxc").unwrap_or(&g.patch)
    ));
    let mut listed = None;
    for name in &order {
        let Some((there, len, path)) = named(name) else {
            continue;
        };
        let of_len: Vec<&&Target> = readable.iter().filter(|t| t.files[0].len == len).collect();
        if of_len.is_empty() {
            continue;
        }
        let m = md5_at(&path);
        if of_len.iter().any(|t| whole(t, m)) {
            return OnCard::Has;
        }
        listed.get_or_insert(there);
    }
    if let Some(name) = listed {
        return OnCard::WrongFile(name);
    }
    let mut wrong = None;
    for t in readable.iter().filter(|t| t.files.len() == 1) {
        for (name, len, path) in &files {
            if *len == t.files[0].len {
                if md5_at(path) == t.files[0].md5 {
                    return OnCard::Has;
                }
                wrong.get_or_insert_with(|| name.clone());
            }
        }
    }
    match wrong {
        Some(name) => OnCard::WrongFile(name),
        None => OnCard::Missing,
    }
}

/// What is beside a game's patch, by lower-case name: (length, MD5). The MD5 only of files of a length some target
/// file has (None for any other, and for one that cannot be read), but every name, so that a name already taken is
/// never planned as free.
pub type Beside = std::collections::HashMap<String, (u64, Option<[u8; 16]>)>;

pub fn beside(cat: &Catalogue, g: &Game) -> Beside {
    let mut out = Beside::new();
    let Some(dir) = cat.folder(g) else { return out };
    let lens: std::collections::HashSet<u64> = g
        .targets
        .iter()
        .flat_map(|t| t.files.iter().map(|f| f.len))
        .collect();
    for (name, len, path) in listing(&dir) {
        let md5 = if lens.contains(&len) {
            fs::read(&path).ok().map(|d| md5_of(&d))
        } else {
            None
        };
        out.insert(name.to_lowercase(), (len, md5));
    }
    out
}

/// After a copy: every file of the target beside the patch, right, and the patch there too.
pub fn whole_on_card(dir: &Path, patch: &str, files: &[nxc::TargetFile]) -> Result<(), String> {
    if let Some(f) = files.iter().find(|f| !still_there(dir, f)) {
        return Err(format!("{} is not on the card after the copy", f.name));
    }
    if child(dir, patch).is_none() {
        return Err("its patch is no longer on the card".into());
    }
    Ok(())
}

/// Whether a target file is beside the patch under its own name, its length and MD5 right, now.
pub fn still_there(dir: &Path, f: &nxc::TargetFile) -> bool {
    child(dir, &f.name)
        .and_then(|p| fs::read(p).ok())
        .is_some_and(|d| d.len() as u64 == f.len && Some(md5_of(&d)) == f.md5)
}

/// What to copy for a game: the first target this app can read whose every file is either among the player's games
/// (`found`) or already beside the patch under its own name, at least one of them to copy. Each file's source, None
/// for one already there. A target with a different file under one of its names is passed over: the copy would be
/// refused.
pub fn plan<S: Clone>(
    g: &Game,
    beside: &Beside,
    found: impl Fn(&[u8; 16]) -> Option<S>,
) -> Option<(usize, Vec<Option<S>>)> {
    g.targets
        .iter()
        .enumerate()
        .filter(|(_, t)| t.readable())
        .find_map(|(ti, t)| {
            let mut srcs = Vec::new();
            for f in &t.files {
                let md5 = f.md5?;
                match beside.get(&f.name.to_lowercase()) {
                    Some(&(len, Some(m))) if len == f.len && m == md5 => srcs.push(None),
                    Some(_) => return None,
                    None => srcs.push(Some(found(&md5)?)),
                }
            }
            srcs.iter().any(Option::is_some).then_some((ti, srcs))
        })
}

/// Write one game file into its folder on the card under the name its patch gives: never over a file already there,
/// through a temporary name, flushed to the card, then read back and checked against its MD5.
pub fn write_game_file(
    dir: &Path,
    name: &str,
    data: &[u8],
    md5: &[u8; 16],
) -> Result<bool, String> {
    if !nxc::bare_name(name) || nxc::windows_device(name) {
        return Err(format!("{}: not a bare file name", name));
    }
    if md5_of(data) != *md5 {
        return Err(format!(
            "{}: the copy read from your games is not the file it was",
            name
        ));
    }
    if let Some(there) = child(dir, name) {
        let same = fs::read(&there)
            .map(|d| md5_of(&d) == *md5)
            .unwrap_or(false);
        return if same {
            Ok(false)
        } else {
            Err(format!(
                "{}: another file of that name is there, so it was left alone",
                name
            ))
        };
    }
    // a temporary name no other file has: create_new refuses one that is there, which is left alone
    let mut made = None;
    for k in 0..100 {
        let part = match k {
            0 => dir.join(format!("{}.nxcpart", name)),
            _ => dir.join(format!("{}.{}.nxcpart", name, k)),
        };
        match fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&part)
        {
            Ok(f) => {
                made = Some((part, f));
                break;
            }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(format!("{}: {}", name, e)),
        }
    }
    let (part, mut f) =
        made.ok_or_else(|| format!("{}: no free temporary name beside it", name))?;
    let result = (|| -> Result<(), String> {
        f.write_all(data)
            .and_then(|_| f.sync_all())
            .map_err(|e| format!("{}: {}", name, e))?;
        drop(f);
        let back = read_uncached(&part).map_err(|e| format!("{}: reading it back: {}", name, e))?;
        if md5_of(&back) != *md5 {
            return Err(format!("{}: it reads back wrong from the card", name));
        }
        rename_new(&part, &dir.join(name), data).map_err(|e| {
            if e.kind() == std::io::ErrorKind::AlreadyExists {
                format!(
                    "{}: another file of that name appeared, so it was left alone",
                    name
                )
            } else {
                format!("{}: {}", name, e)
            }
        })
    })();
    if result.is_err() {
        let _ = fs::remove_file(&part); // ours alone: made by create_new above
    }
    result?;
    sync_dir(dir).map_err(|e| format!("{}: flushing its folder: {}", name, e))?;
    Ok(true)
}

/// Rename `from` to `to` only if nothing is at `to`: the system refuses atomically where it can (Linux renameat2
/// RENAME_NOREPLACE, macOS renamex_np RENAME_EXCL, Windows MoveFileExW without MOVEFILE_REPLACE_EXISTING). A file
/// system that cannot refuse that way is asked whether `to` is there first.
fn rename_new(from: &Path, to: &Path, data: &[u8]) -> std::io::Result<()> {
    #[cfg(target_os = "linux")]
    {
        use std::ffi::CString;
        use std::os::unix::ffi::OsStrExt;
        let a = CString::new(from.as_os_str().as_bytes())?;
        let b = CString::new(to.as_os_str().as_bytes())?;
        let r = unsafe {
            libc::syscall(
                libc::SYS_renameat2,
                libc::AT_FDCWD,
                a.as_ptr(),
                libc::AT_FDCWD,
                b.as_ptr(),
                libc::RENAME_NOREPLACE,
            )
        };
        if r == 0 {
            return Ok(());
        }
        let e = std::io::Error::last_os_error();
        if !matches!(
            e.raw_os_error(),
            Some(libc::EINVAL) | Some(libc::ENOSYS) | Some(libc::EOPNOTSUPP)
        ) {
            return Err(e);
        }
    }
    #[cfg(target_os = "macos")]
    {
        use std::ffi::CString;
        use std::os::unix::ffi::OsStrExt;
        let a = CString::new(from.as_os_str().as_bytes())?;
        let b = CString::new(to.as_os_str().as_bytes())?;
        if unsafe { libc::renamex_np(a.as_ptr(), b.as_ptr(), libc::RENAME_EXCL) } == 0 {
            return Ok(());
        }
        let e = std::io::Error::last_os_error();
        if !matches!(e.raw_os_error(), Some(libc::ENOTSUP) | Some(libc::EINVAL)) {
            return Err(e);
        }
    }
    #[cfg(windows)]
    {
        let _ = data; // MoveFileExW refuses a taken name itself: no fallback
        use std::os::windows::ffi::OsStrExt;
        unsafe extern "system" {
            fn MoveFileExW(existing: *const u16, new: *const u16, flags: u32) -> i32;
        }
        // the verbatim (\\?\) form, which is not held to MAX_PATH as a plain path is
        let long = |p: &Path| -> PathBuf {
            match (p.parent().map(fs::canonicalize), p.file_name()) {
                (Some(Ok(dir)), Some(name)) => dir.join(name),
                _ => p.to_path_buf(),
            }
        };
        let wide = |p: &Path| {
            long(p)
                .as_os_str()
                .encode_wide()
                .chain(Some(0))
                .collect::<Vec<u16>>()
        };
        const MOVEFILE_WRITE_THROUGH: u32 = 8;
        if unsafe {
            MoveFileExW(
                wide(from).as_ptr(),
                wide(to).as_ptr(),
                MOVEFILE_WRITE_THROUGH,
            )
        } != 0
        {
            return Ok(());
        }
        let e = std::io::Error::last_os_error();
        return Err(match e.raw_os_error() {
            Some(80) | Some(183) => std::io::Error::from(std::io::ErrorKind::AlreadyExists),
            _ => e,
        });
    }
    #[allow(unreachable_code)]
    {
        exclusive_fallback(from, to, data)
    }
}

/// For a file system that cannot rename without replacing: a hard link, which fails if the name is taken, then the
/// temporary name removed; where there are no links (FAT under Linux), a new file made under the name only if nothing
/// is there, the bytes copied into it, flushed and read back. Never a check followed by a rename.
#[allow(dead_code)]
fn exclusive_fallback(from: &Path, to: &Path, data: &[u8]) -> std::io::Result<()> {
    match fs::hard_link(from, to) {
        Ok(()) => {
            let _ = fs::remove_file(from);
            return Ok(());
        }
        Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => return Err(e),
        Err(_) => {}
    }
    // the bytes already checked, not the temporary file read again
    let mut f = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(to)?;
    let r = f
        .write_all(data)
        .and_then(|_| f.sync_all())
        .and_then(|_| read_uncached(to))
        .and_then(|back| {
            if back == data {
                Ok(())
            } else {
                Err(std::io::Error::other("it reads back wrong from the card"))
            }
        });
    if let Err(e) = r {
        drop(f);
        let _ = fs::remove_file(to); // made by create_new above: ours
        return Err(e);
    }
    let _ = fs::remove_file(from);
    Ok(())
}

/// Make a folder's new entry last (unix: fsync the folder; Windows and the card's file system need nothing more).
fn sync_dir(dir: &Path) -> std::io::Result<()> {
    #[cfg(unix)]
    {
        match fs::File::open(dir).and_then(|d| d.sync_all()) {
            // some file systems cannot fsync a folder: that is not a failed write
            Err(e) if matches!(e.raw_os_error(), Some(libc::EINVAL) | Some(libc::ENOTSUP)) => {
                Ok(())
            }
            r => r,
        }
    }
    #[cfg(not(unix))]
    {
        let _ = dir;
        Ok(())
    }
}

/// A file's bytes, asking the system to read them from the card rather than from what it has cached, where it can.
fn read_uncached(p: &Path) -> std::io::Result<Vec<u8>> {
    let mut f = fs::File::open(p)?;
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::io::AsRawFd;
        unsafe extern "C" {
            fn posix_fadvise(fd: i32, offset: i64, len: i64, advice: i32) -> i32;
        }
        unsafe {
            posix_fadvise(f.as_raw_fd(), 0, 0, 4); // POSIX_FADV_DONTNEED
        }
    }
    let mut out = Vec::new();
    f.read_to_end(&mut out)?;
    Ok(out)
}

/// The launcher's cache, c:/nxc/LAUNCH.DAT, is keyed on GAMES.TXT and the folders' names, not the files in them, so
/// it would open with the new games not ready until its own scan caught up. Taking it away makes it look at every
/// folder before it shows the list. It is nxc's own file, made again by the launcher.
/// Ok(true) when it was taken away, Ok(false) when there was none, Err when it is there and could not be.
pub fn forget_launcher_cache(cat: &Catalogue) -> Result<bool, String> {
    cat.same_card()?;
    match child(&cat.nxc, "LAUNCH.DAT") {
        Some(p)
            if fs::symlink_metadata(&p)
                .map(|m| m.is_file())
                .unwrap_or(false) =>
        {
            fs::remove_file(&p)
                .map(|_| true)
                .map_err(|e| format!("nxc/LAUNCH.DAT could not be removed: {}", e))
        }
        Some(_) => Err("nxc/LAUNCH.DAT is not a file".into()),
        None => Ok(false),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn games_txt_reads_as_the_launcher_reads_it() {
        let d = b"NXC games 1\r\nJet Pac\tJet Pac (1983)\tJet Pac.nxc\tUltimate, 1983\t1.0\t\t\t3\tJet Pac.tap*1234\r\nshort\tline\r\nB\tF\tP.nxc\t\t\t\t\t0\tx.z80*49179\r\n";
        let g = read_games(d).unwrap();
        assert_eq!(g.len(), 2);
        assert_eq!(
            (g[0].row, g[0].title.as_str(), g[0].folder.as_str()),
            (0, "Jet Pac", "Jet Pac (1983)")
        );
        assert_eq!(g[1].row, 2, "a skipped line still counts as a row");
        assert!(read_games(b"NXC games 2\r\n").is_none());
    }

    #[test]
    fn a_copy_never_replaces_a_file() {
        let dir = std::env::temp_dir().join(format!("nxc-cb-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let data = b"game bytes".to_vec();
        let md5 = md5_of(&data);
        assert_eq!(write_game_file(&dir, "Game.tap", &data, &md5), Ok(true));
        assert_eq!(
            write_game_file(&dir, "game.TAP", &data, &md5),
            Ok(false),
            "the same file is left as it is"
        );
        fs::write(dir.join("Other.tap"), b"mine").unwrap();
        assert!(write_game_file(&dir, "Other.tap", &data, &md5).is_err());
        assert_eq!(fs::read(dir.join("Other.tap")).unwrap(), b"mine");
        assert!(write_game_file(&dir, "../x.tap", &data, &md5).is_err());
        assert!(write_game_file(&dir, "Bad.tap", b"other", &md5).is_err());
        assert!(!dir.join("Game.tap.nxcpart").exists());
        // a temporary-looking file this app did not make is never removed or written over
        fs::write(dir.join("New.tap.nxcpart"), b"not ours").unwrap();
        assert_eq!(write_game_file(&dir, "New.tap", &data, &md5), Ok(true));
        assert_eq!(fs::read(dir.join("New.tap.nxcpart")).unwrap(), b"not ours");
        assert_eq!(fs::read(dir.join("New.tap")).unwrap(), data);
        assert!(!dir.join("New.tap.1.nxcpart").exists());
        // the last step never replaces a file that appeared meanwhile
        fs::write(dir.join("a"), b"a").unwrap();
        fs::write(dir.join("b"), b"b").unwrap();
        let e = rename_new(&dir.join("a"), &dir.join("b"), b"a").unwrap_err();
        assert_eq!(e.kind(), std::io::ErrorKind::AlreadyExists);
        assert_eq!(fs::read(dir.join("b")).unwrap(), b"b");
        rename_new(&dir.join("a"), &dir.join("c"), b"a").unwrap();
        assert_eq!(fs::read(dir.join("c")).unwrap(), b"a");
        // the fallback for a file system with no exclusive rename refuses the same way
        fs::write(dir.join("d"), b"d").unwrap();
        let e = exclusive_fallback(&dir.join("d"), &dir.join("b"), b"d").unwrap_err();
        assert_eq!(e.kind(), std::io::ErrorKind::AlreadyExists);
        assert_eq!(fs::read(dir.join("b")).unwrap(), b"b");
        assert_eq!(fs::read(dir.join("d")).unwrap(), b"d");
        exclusive_fallback(&dir.join("d"), &dir.join("e"), b"d").unwrap();
        assert_eq!(fs::read(dir.join("e")).unwrap(), b"d");
        assert!(!dir.join("d").exists());
        assert!(
            write_game_file(&dir, "NUL.tap", &data, &md5).is_err(),
            "a Windows device name"
        );
        fs::remove_dir_all(&dir).unwrap();
    }

    fn file(name: &str, d: &[u8]) -> nxc::TargetFile {
        nxc::TargetFile {
            name: name.into(),
            len: d.len() as u64,
            md5: Some(md5_of(d)),
        }
    }

    fn game(targets: Vec<Target>) -> Game {
        Game {
            row: 0,
            title: "Game".into(),
            folder: "Game (1985)".into(),
            patch: "Game.nxc".into(),
            publisher: String::new(),
            version: String::new(),
            targets,
        }
    }

    /// The loader's order: a wrong file under a listed name hides a right one under another name; a listed name of
    /// no listed length is passed over.
    #[test]
    fn ready_as_the_loader_sees_it() {
        let root = std::env::temp_dir().join(format!("nxc-cb-ready-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let dir = root.join("nxc/Game (1985)");
        fs::create_dir_all(&dir).unwrap();
        let right = b"the right dump".to_vec();
        let wrong = b"a wrong dump!!".to_vec();
        assert_eq!(right.len(), wrong.len());
        let cat = Catalogue {
            root: root.clone(),
            nxc: root.join("nxc"),
            games_txt: Vec::new(),
            games: Vec::new(),
            dev: None,
        };
        let g = game(vec![Target {
            kind: 1,
            files: vec![file("Game.z80", &right)],
        }]);
        fs::write(dir.join("renamed.z80"), &right).unwrap();
        assert_eq!(on_card(&cat, &g), OnCard::Has, "found under another name");
        fs::write(dir.join("Game.z80"), b"short").unwrap();
        assert_eq!(
            on_card(&cat, &g),
            OnCard::Has,
            "a listed name of no listed length is passed over"
        );
        fs::write(dir.join("Game.z80"), &wrong).unwrap();
        assert_eq!(
            on_card(&cat, &g),
            OnCard::WrongFile("Game.z80".into()),
            "the listed name comes first"
        );
        fs::write(dir.join("Game.z80"), &right).unwrap();
        assert_eq!(on_card(&cat, &g), OnCard::Has);
        fs::remove_dir_all(&root).unwrap();
    }

    /// A picture pack (.nxb) beside the patch, which INSTALL.NEX put there with it: the game file is copied beside
    /// both, and the pack is neither read (it has no length a target has) nor changed.
    #[test]
    fn a_picture_pack_beside_the_patch_is_left_alone() {
        let root = std::env::temp_dir().join(format!("nxc-cb-pack-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let dir = root.join("nxc/Game (1985)");
        fs::create_dir_all(&dir).unwrap();
        let pack = [b"NXBP\x01\x00".as_slice(), &[0x5a; 4000]].concat();
        for (name, data) in [
            ("Game.nxc", b"the patch".as_slice()),
            ("Game.nfo", b"its notes"),
            ("Game.nxb", &pack),
        ] {
            fs::write(dir.join(name), data).unwrap();
        }
        let cat = Catalogue {
            root: root.clone(),
            nxc: root.join("nxc"),
            games_txt: Vec::new(),
            games: Vec::new(),
            dev: None,
        };
        let game_file = b"the game's own bytes".to_vec();
        let g = game(vec![Target {
            kind: 1,
            files: vec![file("Game.z80", &game_file)],
        }]);
        assert_eq!(on_card(&cat, &g), OnCard::Missing);
        assert_eq!(beside(&cat, &g).get("game.nxb"), Some(&(4006, None)));
        let f = &g.targets[0].files[0];
        assert_eq!(
            write_game_file(&dir, &f.name, &game_file, &f.md5.unwrap()),
            Ok(true)
        );
        assert_eq!(whole_on_card(&dir, &g.patch, &g.targets[0].files), Ok(()));
        assert_eq!(on_card(&cat, &g), OnCard::Has);
        assert_eq!(fs::read(dir.join("Game.nxb")).unwrap(), pack);
        let mut names: Vec<String> = fs::read_dir(&dir)
            .unwrap()
            .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
            .collect();
        names.sort();
        assert_eq!(names, ["Game.nfo", "Game.nxb", "Game.nxc", "Game.z80"]);
        fs::remove_dir_all(&root).unwrap();
    }

    /// A card swapped under the same path, or its GAMES.TXT changed, is no longer the card that was opened; a set's
    /// file checked again is there only with its name, length and MD5.
    #[test]
    fn a_system_card_points_at_its_library_card() {
        let root = std::env::temp_dir().join(format!("nxc-cb-library-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let (system, library, other) = (root.join("system"), root.join("library"), root.join("other"));
        let list = b"NXC games 1\r\nG\tG\tG.nxc\tA, 1985\t\t1.0\tG.z80\t1\t00\r\n";
        fs::create_dir_all(system.join("NEXTZXOS")).unwrap();
        for r in [&system, &library, &other] {
            fs::create_dir_all(r.join("nxc/_games")).unwrap();
            fs::write(r.join("nxc/_games/GAMES.TXT"), list).unwrap();
        }
        let id = *b"\x50\x5d\x00\x10\x22\x33\x44\x55";
        fs::write(library.join("NXCLIB.ID"), id).unwrap();
        fs::write(other.join("NXCLIB.ID"), b"anotherc").unwrap();
        let roots = [other.clone(), system.clone(), library.clone()];
        let drv = system.join("NEXTZXOS/NXCLIB.DRV");
        // no file, or C: the games are on this card
        assert!(matches!(card_state(&system), Some(CardState::Ready(_))));
        fs::write(&drv, b"C").unwrap();
        assert!(matches!(card_state(&system), Some(CardState::Ready(_))));
        assert!(Catalogue::load(&system).is_ok());
        // paired: its own nxc folder, left from before, is not used; its library card is found by its identity
        let mut paired = b"D".to_vec();
        paired.extend(id);
        fs::write(&drv, &paired).unwrap();
        assert_eq!(card_state(&system), Some(CardState::LibraryOn('D')));
        assert!(Catalogue::load(&system).is_err());
        assert_eq!(library_card(&system, &roots), Some(library.clone()));
        assert_eq!(library_card(&system, &roots[..2]), None);
        assert!(matches!(card_state(&library), Some(CardState::Ready(_))));
        assert!(Catalogue::load(&library).is_ok());
        // the old name, after a replacement cut short; a letter alone names no card
        fs::rename(&drv, system.join("NEXTZXOS/NXCLIB.OLD")).unwrap();
        assert_eq!(card_state(&system), Some(CardState::LibraryOn('D')));
        fs::write(&drv, b"E").unwrap();
        assert_eq!(card_state(&system), Some(CardState::LibraryOn('E')));
        assert_eq!(library_card(&system, &roots), None);
        // any other shape is no library, as on the Next
        for bad in [&b""[..], b"M", b"Q", b"d", b"D1234567", b"D123456789"] {
            fs::write(&drv, bad).unwrap();
            assert_eq!(library_of(&system), None, "{:?}", bad);
        }
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn the_card_is_checked_again() {
        let root = std::env::temp_dir().join(format!("nxc-cb-same-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(root.join("nxc/_games")).unwrap();
        fs::create_dir_all(root.join("nxc/G")).unwrap();
        let list = b"NXC games 1\r\nG\tG\tG.nxc\t\t\t\t\t0\t\r\n";
        fs::write(root.join("nxc/_games/GAMES.TXT"), list).unwrap();
        let cat = Catalogue::load(&root).unwrap();
        assert_eq!(cat.same_card(), Ok(()));
        fs::write(root.join("nxc/_games/GAMES.TXT"), b"NXC games 1\r\n").unwrap();
        assert!(cat.same_card().is_err());
        assert!(
            forget_launcher_cache(&cat).is_err(),
            "nor is LAUNCH.DAT touched"
        );
        fs::write(root.join("nxc/_games/GAMES.TXT"), list).unwrap();
        assert_eq!(cat.same_card(), Ok(()));
        let d = b"tape".to_vec();
        let f = file("T.tap", &d);
        let dir = root.join("nxc/G");
        assert!(!still_there(&dir, &f));
        fs::write(dir.join("t.TAP"), &d).unwrap();
        assert!(still_there(&dir, &f));
        fs::write(dir.join("t.TAP"), b"tapf").unwrap();
        assert!(!still_there(&dir, &f));
        fs::remove_dir_all(&root).unwrap();
    }

    /// A set of tapes, one of them already on the card and one among the player's games, is copied as a whole.
    #[test]
    fn a_set_is_completed_from_both_places() {
        let (a, b) = (b"side a".to_vec(), b"side b!".to_vec());
        let g = game(vec![Target {
            kind: 0x83,
            files: vec![file("G-A.tap", &a), file("G-B.tap", &b)],
        }]);
        let found = |m: &[u8; 16]| (*m == md5_of(&b)).then_some("b from the games");
        let mut beside = Beside::new();
        assert_eq!(plan(&g, &beside, found), None, "side A is nowhere");
        beside.insert("g-a.tap".to_string(), (a.len() as u64, Some(md5_of(&a))));
        assert_eq!(
            plan(&g, &beside, found),
            Some((0, vec![None, Some("b from the games")]))
        );
        beside.insert("g-b.tap".to_string(), (b.len() as u64, Some(md5_of(&b))));
        assert_eq!(plan(&g, &beside, found), None, "nothing to copy");
        beside.insert(
            "g-a.tap".to_string(),
            (a.len() as u64, Some(md5_of(b"other"))),
        );
        assert_eq!(
            plan(&g, &beside, found),
            None,
            "another file under its name: the copy would be refused"
        );
        beside.insert("g-a.tap".to_string(), (3, None));
        assert_eq!(
            plan(&g, &beside, found),
            None,
            "a file of another length under its name: taken all the same"
        );
    }

    /// GAMES.TXT cannot send a copy outside nxc/: no paths, and no folder that is a link elsewhere.
    #[test]
    fn the_catalogue_stays_on_the_card() {
        for bad in [
            "", ".", "..", "../x", "a/b", "a\\b", "C:", "/abs", " lead", "x\ty",
        ] {
            assert!(!one_step(bad), "{:?}", bad);
        }
        assert!(one_step("Jet Pac (1983)(Ultimate)"));
        assert!(one_step("Wait... (1985)"), "dots inside a name are a name");
        #[cfg(unix)]
        {
            let root = std::env::temp_dir().join(format!("nxc-cb-link-{}", std::process::id()));
            let _ = fs::remove_dir_all(&root);
            fs::create_dir_all(root.join("nxc/Real")).unwrap();
            fs::create_dir_all(root.join("elsewhere")).unwrap();
            std::os::unix::fs::symlink(root.join("elsewhere"), root.join("nxc/Linked")).unwrap();
            let cat = Catalogue {
                root: root.clone(),
                nxc: root.join("nxc"),
                games_txt: Vec::new(),
                games: Vec::new(),
                dev: None,
            };
            let mut g = game(Vec::new());
            g.folder = "Real".into();
            assert!(cat.folder(&g).is_some());
            g.folder = "Linked".into();
            assert!(cat.folder(&g).is_none());
            fs::remove_dir_all(&root).unwrap();
        }
    }
}
