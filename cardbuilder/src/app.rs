//! The app: its stages, what each shows (laid out as the NXC Games launcher is: firmware/launch_view.asm), and the
//! keys and clicks each takes.

use crate::card::{self, CardChoice, CardState, Catalogue, OnCard};
use crate::gfx::{self, BLACK, DARK, DIM, IVORY, LIME, RED, Screen, art};
use crate::scan::{self, Found, Progress, Source, Want};
use crate::show::{self, Clip, Index};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::Ordering::Relaxed;
use std::sync::mpsc::Receiver;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

// the launcher's layout (firmware/launch_view.asm)
const LOGO_X: i32 = 16;
const LOGO_Y: i32 = 7;
const TITLE_X: i32 = 76;
const TITLE_Y: i32 = 9;
const SUBTITLE_Y: i32 = 39;
const RULE_X: i32 = 16;
const RULE_W: i32 = 288;
const RULE_Y: i32 = 52;
const COUNT_RIGHT: i32 = 304;
const COUNT_Y: i32 = 12;
const OF_Y: i32 = 38;
const BAR_X: i32 = 8;
const BAR_W: i32 = 140;
const LIST_X: i32 = 10;
const LIST_Y: i32 = 59;
const ROW_H: i32 = 10;
const ROWS: usize = 15;
const MARK_X: i32 = 140;
const SCROLL_X: i32 = 151;
const SCROLL_Y: i32 = 58;
const FRAME_X: i32 = 156;
const FRAME_Y: i32 = 58;
const FRAME_W: i32 = 164;
const FRAME_H: i32 = 124;
const PIC_X: i32 = 158;
const PIC_Y: i32 = 60;
const INFO_X: i32 = 158;
const INFO_Y: i32 = 184;
const PANEL_COLS: usize = 19;
const LIST_COLS: usize = 16;
const LIST_COLS_BARE: usize = 17;
const FOOT_RULE_Y: i32 = 221;
const KEYS_X: i32 = 8;
const KEYS1_Y: i32 = 224;
const KEYS2_Y: i32 = 233;
const RIGHT: i32 = 310;
const ELLIPSIS: char = '\u{7f}';

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Act {
    Enter,
    Back,
    Up,
    Down,
    PageUp,
    PageDown,
    Home,
    End,
    View,
    Info,
    Folder,
    Zip,
    Card,
    Open,
    Rescan,
    Letter(char),
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Stage {
    Cards,
    Source,
    Looking,
    List,
    Copying,
    Done,
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum View {
    ToCopy,
    All,
    Missing,
    OnCard,
}

impl View {
    fn next(self) -> View {
        match self {
            View::ToCopy => View::All,
            View::All => View::Missing,
            View::Missing => View::OnCard,
            View::OnCard => View::ToCopy,
        }
    }
    fn name(self) -> &'static str {
        match self {
            View::ToCopy => "to copy",
            View::All => "all",
            View::Missing => "not found",
            View::OnCard => "on the card",
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
enum Status {
    OnCard,
    ToCopy,
    Copied,
    Missing,
    Wrong(String),
    NoPatch,
}

struct Looking {
    prog: Arc<Progress>,
    rx: Receiver<Found>,
    started: Instant,
    finished: Option<Duration>,
}

#[derive(Default)]
struct CopyState {
    done: usize,
    total: usize,
    current: String,
    copied: Vec<usize>,
    problems: Vec<String>,
    finished: bool,
    /// Why nxc/LAUNCH.DAT could not be taken away, if it could not.
    cache_problem: Option<String>,
}

struct Shown {
    game: usize,
    clip: Option<Clip>,
    since: Instant,
}

pub struct App {
    pub screen: Screen,
    stage: Stage,
    cards: Vec<CardChoice>,
    cards_at: Instant,
    cards_rx: Option<Receiver<Vec<CardChoice>>>,
    card_sel: usize,
    cat: Option<Arc<Catalogue>>,
    states: Vec<OnCard>,
    show: Option<(Index, PathBuf)>,
    show_files: HashMap<String, Option<Vec<u8>>>,
    source: Option<PathBuf>,
    last_source: Option<PathBuf>,
    /// Games given before a card was open (dropped on the card list, or on the app's icon): looked through once
    /// one is.
    pending_source: Option<PathBuf>,
    /// False where the window cannot take a drop (winit has none on Wayland): the games screen then only offers keys.
    pub drop_ok: bool,
    looking: Option<Looking>,
    found: HashMap<[u8; 16], Source>,
    plan: Vec<Option<(usize, Vec<Option<Source>>)>>,
    /// Each game's files already beside its patch (card::beside), for completing a set from both places.
    beside: Vec<card::Beside>,
    copied: Vec<bool>,
    view: View,
    list: Vec<usize>,
    sel: usize,
    top: usize,
    moved: bool,
    info: bool,
    shown: Option<Shown>,
    copy: Option<Arc<Mutex<CopyState>>>,
    message: Option<(String, Instant)>,
    tick: u64,
    /// Clickable places on the screen drawn last: (x, y, w, h, what a click does).
    pub hits: Vec<(i32, i32, i32, i32, Act)>,
    pub wants_folder: Option<bool>,
    pub quit: bool,
}

fn config_file() -> Option<PathBuf> {
    dirs::config_dir().map(|d| d.join("nxc-cardbuilder").join("last-games.txt"))
}

impl App {
    pub fn new() -> App {
        let last_source = config_file()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .map(|s| PathBuf::from(s.trim()))
            .filter(|p| p.exists());
        let mut app = App {
            screen: Screen::new(),
            stage: Stage::Cards,
            cards: Vec::new(),
            cards_at: Instant::now() - Duration::from_secs(60),
            cards_rx: None,
            card_sel: 0,
            cat: None,
            states: Vec::new(),
            show: None,
            show_files: HashMap::new(),
            source: None,
            last_source,
            pending_source: None,
            drop_ok: true,
            looking: None,
            found: HashMap::new(),
            plan: Vec::new(),
            beside: Vec::new(),
            copied: Vec::new(),
            view: View::All,
            list: Vec::new(),
            sel: 0,
            top: 0,
            moved: false,
            info: false,
            shown: None,
            copy: None,
            message: None,
            tick: 0,
            hits: Vec::new(),
            wants_folder: None,
            quit: false,
        };
        app.refresh_cards();
        app
    }

    pub fn choosing_card(&self) -> bool {
        self.stage == Stage::Cards
    }

    /// Start on a card given on the command line.
    /// The card given on the command line (or, if it is not a card, the player's games). False when it is refused:
    /// a Next card not ready, or nothing there; games given after it are then not looked through on another card.
    pub fn use_card(&mut self, root: &Path) -> bool {
        match card::card_state(root) {
            Some(CardState::Ready(_)) => {
                self.open_card(root);
                self.cat.is_some()
            }
            Some(_) => {
                self.dropped(root.to_path_buf()); // says why
                false
            }
            None if root.exists() => {
                self.dropped(root.to_path_buf());
                true
            }
            None => {
                self.say(&format!("{} is not there", root.display()));
                false
            }
        }
    }

    /// A system card whose games are on a second card: that card opened if it is here too, or said.
    fn open_library_of(&mut self, system: &Path, drive: char) -> bool {
        let roots: Vec<PathBuf> = self.cards.iter().map(|c| c.root.clone()).collect();
        match card::library_card(system, &roots) {
            Some(root) => {
                self.open_card(&root);
                self.cat.is_some()
            }
            None => {
                self.say(&card::on_library_card(drive));
                false
            }
        }
    }

    fn say(&mut self, s: &str) {
        self.message = Some((s.to_string(), Instant::now()));
    }

    fn refresh_cards(&mut self) {
        if self.cards_rx.is_some() {
            return;
        }
        let (tx, rx) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let _ = tx.send(card::find_cards());
        });
        self.cards_rx = Some(rx);
        self.cards_at = Instant::now();
    }

    fn open_card(&mut self, root: &Path) {
        match Catalogue::load(root) {
            Ok(cat) => {
                // a look through games for the card before is of no use to this one
                if let Some(old) = self.looking.take() {
                    old.prog.cancel.store(true, Relaxed);
                }
                self.copy = None;
                self.states = cat.games.iter().map(|g| card::on_card(&cat, g)).collect();
                self.beside = cat.games.iter().map(|g| card::beside(&cat, g)).collect();
                self.show = card::path_in(&cat.nxc, &["_games", "SHOW.IDX"])
                    .and_then(|p| std::fs::read(&p).ok())
                    .and_then(|d| show::read_index(&d, &cat.games_txt))
                    .and_then(|i| card::child(&cat.nxc, "_games").map(|dir| (i, dir)));
                self.show_files.clear();
                self.plan = vec![None; cat.games.len()];
                self.copied = vec![false; cat.games.len()];
                self.found.clear();
                self.cat = Some(Arc::new(cat));
                self.view = View::All;
                self.stage = Stage::Source;
                self.rebuild_list();
                if let Some(p) = self.pending_source.take() {
                    self.use_source(p);
                }
            }
            Err(e) => self.say(&e),
        }
    }

    /// A folder or zip dropped on the window, or given on the command line.
    pub fn dropped(&mut self, p: PathBuf) {
        match self.stage {
            Stage::Copying => return self.say("Copying: drop it when the copy has finished"),
            Stage::Cards => {}
            // after a copy: open the card again, so that what is on it now is seen, then look
            Stage::Done if self.cat.is_some() => {
                let root = self.cat.as_ref().unwrap().root.clone();
                self.pending_source = Some(p);
                return self.open_card(&root);
            }
            _ if self.cat.is_some() => return self.use_source(p),
            _ => {}
        }
        // a Next card is never taken for a folder of games
        match card::card_state(&p) {
            Some(CardState::Ready(_)) => return self.open_card(&p),
            Some(CardState::NotInstalled) => {
                return self.say("Run INSTALL.NEX on the Next first: it sets the card up");
            }
            Some(CardState::NoNxc) => {
                return self.say("nxc is not on this card yet: see the README");
            }
            Some(CardState::LibraryOn(drive)) => {
                self.open_library_of(&p, drive);
                return;
            }
            None => {}
        }
        self.pending_source = Some(p);
        let ready: Vec<PathBuf> = self
            .cards
            .iter()
            .filter(|c| matches!(c.state, CardState::Ready(_)))
            .map(|c| c.root.clone())
            .collect();
        if ready.len() == 1 {
            self.open_card(&ready[0]);
        } else {
            self.say("Choose the card: your games are looked through then");
        }
    }

    pub fn use_source(&mut self, p: PathBuf) {
        if self.cat.is_none() {
            self.pending_source = Some(p);
            return;
        }
        if !p.exists() {
            return self.say("That folder is not there");
        }
        if let Some(f) = config_file() {
            let _ = std::fs::create_dir_all(f.parent().unwrap());
            let _ = std::fs::write(f, p.to_string_lossy().as_bytes());
        }
        self.last_source = Some(p.clone());
        self.source = Some(p.clone());
        let cat = self.cat.clone().unwrap();
        let mut want = Want::default();
        for (i, g) in cat.games.iter().enumerate() {
            if self.states[i] == OnCard::Has {
                continue;
            }
            for t in g.targets.iter().filter(|t| t.readable()) {
                for f in &t.files {
                    if let Some(m) = f.md5 {
                        want.add(f.len, m);
                    }
                }
            }
        }
        if let Some(old) = &self.looking {
            old.prog.cancel.store(true, Relaxed);
        }
        self.found.clear();
        self.plan = vec![None; cat.games.len()];
        let prog = Arc::new(Progress::default());
        let (tx, rx) = std::sync::mpsc::channel();
        let (p2, w2) = (prog.clone(), Arc::new(want));
        std::thread::spawn(move || scan::scan(p, w2, p2, tx));
        self.looking = Some(Looking {
            prog,
            rx,
            started: Instant::now(),
            finished: None,
        });
        self.moved = false;
        self.stage = Stage::Looking;
        self.view = View::ToCopy;
        self.rebuild_list();
    }

    fn status(&self, g: usize) -> Status {
        if self.copied.get(g).copied().unwrap_or(false) {
            return Status::Copied;
        }
        match &self.states[g] {
            OnCard::Has => Status::OnCard,
            OnCard::NoFolder => Status::NoPatch,
            _ if self.plan[g].is_some() => Status::ToCopy,
            OnCard::WrongFile(n) => Status::Wrong(n.clone()),
            OnCard::Missing => Status::Missing,
        }
    }

    fn in_view(&self, g: usize) -> bool {
        let s = self.status(g);
        match self.view {
            View::All => true,
            View::ToCopy => matches!(s, Status::ToCopy | Status::Copied),
            View::Missing => matches!(s, Status::Missing | Status::Wrong(_) | Status::NoPatch),
            View::OnCard => matches!(s, Status::OnCard | Status::Copied),
        }
    }

    fn rebuild_list(&mut self) {
        let Some(cat) = &self.cat else { return };
        let keep = self.list.get(self.sel).copied();
        let mut list: Vec<usize> = (0..cat.games.len()).filter(|&g| self.in_view(g)).collect();
        list.sort_by_key(|&g| cat.games[g].title.to_lowercase());
        self.list = list;
        self.sel = if self.moved {
            keep.and_then(|k| self.list.iter().position(|&g| g == k))
                .unwrap_or(0)
        } else {
            0
        };
        self.sel = self.sel.min(self.list.len().saturating_sub(1));
        self.clamp_top();
    }

    fn clamp_top(&mut self) {
        if self.sel < self.top {
            self.top = self.sel;
        }
        if self.sel >= self.top + ROWS {
            self.top = self.sel + 1 - ROWS;
        }
        self.top = self.top.min(self.list.len().saturating_sub(ROWS));
    }

    fn ready_count(&self) -> usize {
        (0..self.states.len())
            .filter(|&g| {
                matches!(
                    self.status(g),
                    Status::OnCard | Status::ToCopy | Status::Copied
                )
            })
            .count()
    }

    fn to_copy(&self) -> Vec<usize> {
        (0..self.states.len())
            .filter(|&g| self.status(g) == Status::ToCopy)
            .collect()
    }

    /// Each frame: take what the look has found, follow the copy, and move the clip on.
    pub fn update(&mut self) {
        self.tick += 1;
        if let Some(rx) = &self.cards_rx
            && let Ok(cards) = rx.try_recv()
        {
            self.cards = cards;
            self.cards_rx = None;
            if self.card_sel >= self.cards.len() {
                self.card_sel = 0;
            }
            // games given before the card was found: the only ready card is the one
            if self.stage == Stage::Cards
                && let Some(p) = self.pending_source.take()
            {
                self.dropped(p);
            }
        }
        if self.stage == Stage::Cards && self.cards_at.elapsed() > Duration::from_secs(2) {
            self.refresh_cards();
        }
        if let Some(l) = &mut self.looking {
            let mut any = false;
            for f in l.rx.try_iter() {
                self.found.entry(f.md5).or_insert(f.source);
                any = true;
            }
            let done = l.prog.done.load(Relaxed);
            if done && l.finished.is_none() {
                l.finished = Some(l.started.elapsed());
                for f in l.rx.try_iter() {
                    self.found.entry(f.md5).or_insert(f.source);
                }
                any = true;
            }
            if any {
                self.make_plan();
                self.rebuild_list();
            }
            if done && self.stage == Stage::Looking {
                self.stage = Stage::List;
            }
        }
        if let Some(c) = self.copy.clone() {
            let c = c.lock().unwrap();
            for &g in &c.copied {
                if let Some(x) = self.copied.get_mut(g) {
                    *x = true;
                }
            }
            if c.finished && self.stage == Stage::Copying {
                self.stage = Stage::Done;
            }
        }
        if let Some(m) = &self.message
            && m.1.elapsed() > Duration::from_secs(5)
        {
            self.message = None;
        }
    }

    fn make_plan(&mut self) {
        let Some(cat) = &self.cat else { return };
        for (i, g) in cat.games.iter().enumerate() {
            self.plan[i] = card::plan(g, &self.beside[i], |m| self.found.get(m).cloned());
        }
    }

    fn start_copy(&mut self) {
        let games = self.to_copy();
        if games.is_empty() {
            return self.say("Nothing to copy");
        }
        let cat = self.cat.clone().unwrap();
        let state = Arc::new(Mutex::new(CopyState {
            total: games.len(),
            ..Default::default()
        }));
        let jobs: Vec<(usize, usize, Vec<Option<Source>>)> = games
            .iter()
            .map(|&g| {
                let (t, s) = self.plan[g].clone().unwrap();
                (g, t, s)
            })
            .collect();
        let st = state.clone();
        std::thread::spawn(move || {
            let mut swapped = false;
            for (g, t, sources) in jobs {
                let game = &cat.games[g];
                st.lock().unwrap().current = game.title.clone();
                if let Err(e) = cat.same_card() {
                    st.lock().unwrap().problems.push(e);
                    swapped = true;
                    break;
                }
                let result = (|| -> Result<(), String> {
                    let dir = cat
                        .folder(game)
                        .ok_or_else(|| format!("{}: its folder is not on the card", game.title))?;
                    let files = &game.targets[t].files;
                    // a set's files that were on the card when the copy was planned must be there still
                    for (f, src) in files.iter().zip(&sources) {
                        if src.is_none() && !card::still_there(&dir, f) {
                            return Err(format!(
                                "{} is no longer on the card, so the set would not be whole",
                                f.name
                            ));
                        }
                    }
                    for (f, src) in files.iter().zip(&sources) {
                        if let Some(src) = src {
                            let data = src.read()?;
                            card::write_game_file(&dir, &f.name, &data, &f.md5.unwrap())?;
                        }
                    }
                    // copied only when the whole game is there now: every file of the set, and the patch
                    card::whole_on_card(&dir, &game.patch, files)
                })();
                let mut s = st.lock().unwrap();
                match result {
                    Ok(()) => s.copied.push(g),
                    Err(e) => s.problems.push(format!("{}: {}", game.title, e)),
                }
                s.done += 1;
            }
            let forgot = if swapped {
                Ok(false)
            } else {
                card::forget_launcher_cache(&cat)
            };
            let mut s = st.lock().unwrap();
            s.cache_problem = forgot.err();
            s.finished = true;
        });
        self.copy = Some(state);
        self.stage = Stage::Copying;
    }

    // ---- input

    pub fn act(&mut self, a: Act) {
        self.message = None;
        if self.info {
            if matches!(a, Act::Info | Act::Back | Act::Enter) {
                self.info = false;
            }
            return;
        }
        match self.stage {
            Stage::Cards => match a {
                Act::Up => self.card_sel = self.card_sel.saturating_sub(1),
                Act::Down => {
                    self.card_sel = (self.card_sel + 1).min(self.cards.len().saturating_sub(1))
                }
                Act::Enter => {
                    if let Some(c) = self.cards.get(self.card_sel).cloned() {
                        match c.state {
                            CardState::Ready(_) => self.open_card(&c.root),
                            CardState::NotInstalled => {
                                self.say("Run INSTALL.NEX on the Next first: it sets the card up")
                            }
                            CardState::NoNxc => {
                                self.say("nxc is not on this card yet: see the README")
                            }
                            CardState::LibraryOn(drive) => {
                                self.open_library_of(&c.root, drive);
                            }
                        }
                    }
                }
                Act::Open => self.wants_folder = Some(false),
                Act::Rescan => self.refresh_cards(),
                Act::Back => self.quit = true,
                _ => {}
            },
            Stage::Source => match a {
                Act::Enter => {
                    if let Some(p) = self.last_source.clone() {
                        self.use_source(p)
                    } else {
                        self.wants_folder = Some(true)
                    }
                }
                Act::Folder => self.wants_folder = Some(true),
                Act::Zip => self.wants_folder = Some(false),
                Act::Card | Act::Back => {
                    self.stage = Stage::Cards;
                    self.refresh_cards();
                }
                _ => self.list_keys(a),
            },
            Stage::Looking => match a {
                Act::Back => {
                    if let Some(l) = &self.looking {
                        l.prog.cancel.store(true, Relaxed);
                    }
                }
                _ => self.list_keys(a),
            },
            Stage::List => match a {
                Act::Enter => self.start_copy(),
                Act::Folder => self.wants_folder = Some(true),
                Act::Zip => self.wants_folder = Some(false),
                Act::Card => {
                    self.stage = Stage::Cards;
                    self.refresh_cards();
                }
                Act::Back => self.quit = true,
                _ => self.list_keys(a),
            },
            Stage::Copying => self.list_keys(a),
            Stage::Done => match a {
                Act::Enter | Act::Back => self.quit = true,
                Act::Card => {
                    self.copy = None;
                    self.stage = Stage::Cards;
                    self.refresh_cards();
                }
                _ => self.list_keys(a),
            },
        }
    }

    fn list_keys(&mut self, a: Act) {
        let n = self.list.len();
        if matches!(
            a,
            Act::Up
                | Act::Down
                | Act::PageUp
                | Act::PageDown
                | Act::Home
                | Act::End
                | Act::Letter(_)
        ) {
            self.moved = true;
        }
        match a {
            Act::Up => self.sel = self.sel.saturating_sub(1),
            Act::Down => self.sel = (self.sel + 1).min(n.saturating_sub(1)),
            Act::PageUp => self.sel = self.sel.saturating_sub(ROWS - 2),
            Act::PageDown => self.sel = (self.sel + ROWS - 2).min(n.saturating_sub(1)),
            Act::Home => self.sel = 0,
            Act::End => self.sel = n.saturating_sub(1),
            Act::View => {
                self.view = self.view.next();
                self.rebuild_list();
            }
            Act::Info => self.info = !self.list.is_empty(),
            Act::Letter(c) => {
                if let Some(cat) = &self.cat {
                    let start = |g: usize| {
                        cat.games[g]
                            .title
                            .chars()
                            .next()
                            .map(|f| f.to_ascii_lowercase())
                    };
                    let from = self.sel + 1;
                    let hit = (0..n)
                        .map(|k| (from + k) % n)
                        .find(|&i| start(self.list[i]) == Some(c));
                    if let Some(i) = hit {
                        self.sel = i;
                    }
                }
            }
            _ => {}
        }
        self.clamp_top();
    }

    /// A click at a screen pixel.
    pub fn click(&mut self, x: i32, y: i32) {
        if let Some(&(.., a)) = self
            .hits
            .iter()
            .rev()
            .find(|(hx, hy, w, h, _)| x >= *hx && x < hx + w && y >= *hy && y < hy + h)
        {
            return self.act(a);
        }
        if matches!(self.stage, Stage::Cards) {
            return;
        }
        if (BAR_X..BAR_X + BAR_W).contains(&x)
            && y >= LIST_Y - 1
            && y < LIST_Y - 1 + ROWS as i32 * ROW_H
        {
            let i = self.top + ((y - LIST_Y + 1) / ROW_H) as usize;
            if i < self.list.len() {
                if i == self.sel && !self.info {
                    self.info = true;
                } else {
                    self.sel = i;
                }
            }
        }
    }

    pub fn wheel(&mut self, lines: i32) {
        if lines > 0 {
            for _ in 0..lines {
                self.list_keys(Act::Up);
            }
        } else {
            for _ in 0..-lines {
                self.list_keys(Act::Down);
            }
        }
    }

    // ---- drawing

    pub fn draw(&mut self) {
        self.hits.clear();
        let s = &mut self.screen;
        s.clear();
        s.border.fill(BLACK);
        match self.stage {
            Stage::Cards => self.draw_cards(),
            _ => self.draw_main(),
        }
        if let Some((m, _)) = self.message.clone() {
            self.boxed(&[m.as_str()], RED);
        }
    }

    fn header(&mut self, subtitle: &str) {
        let s = &mut self.screen;
        s.logo(LOGO_X, LOGO_Y);
        s.text(
            LOGO_X + art::LOGO_GAMES_X,
            LOGO_Y + art::LOGO_GAMES_Y,
            "GAMES",
            IVORY,
        );
        s.two_bit(
            TITLE_X,
            TITLE_Y,
            art::IMG_TITLE_W,
            art::IMG_TITLE_H,
            art::IMG_TITLE,
            LIME,
        );
        s.text(TITLE_X, SUBTITLE_Y, subtitle, IVORY);
        s.fill(RULE_X, RULE_Y, RULE_W, 1, LIME);
    }

    fn foot(&mut self, line1: &str, line2: &str, right: &str, right_colour: u8) {
        self.screen
            .fill(KEYS_X, FOOT_RULE_Y, RIGHT - KEYS_X + 2, 1, LIME);
        for (line, y) in [(line1, KEYS1_Y), (line2, KEYS2_Y)] {
            // each "{K} word" is a place to click too
            let mut x = KEYS_X;
            for part in line.split("  ") {
                let x0 = x;
                x = self.screen.keys(x, y, part, LIME, IVORY);
                if let Some(a) = key_act(part) {
                    self.hits.push((x0, y - 1, x - x0, 9, a));
                }
                x += 16;
            }
        }
        let used = KEYS_X + 8 * line2.replace(['{', '}'], "").chars().count() as i32;
        if used + 8 <= RIGHT - 8 * right.chars().count() as i32 {
            self.screen.text_right(RIGHT, KEYS2_Y, right, right_colour);
        }
    }

    fn draw_cards(&mut self) {
        self.header("card builder");
        let s = &mut self.screen;
        s.text(16, 64, "Choose your Next's SD card", IVORY);
        if self.cards.is_empty() {
            s.text(16, 84, "No Next SD card is here yet.", DIM);
            s.text(16, 96, "Put it in this computer: it", DIM);
            s.text(16, 106, "shows here by itself.", DIM);
        }
        let mut hits = Vec::new();
        for (i, c) in self.cards.iter().enumerate().take(10) {
            let y = 84 + 12 * i as i32;
            let (what, colour) = match c.state {
                CardState::Ready(n) => (format!("{} games", n), IVORY),
                CardState::NotInstalled => ("run INSTALL.NEX".to_string(), DIM),
                CardState::NoNxc => ("no nxc".to_string(), DIM),
                CardState::LibraryOn(d) => (format!("games in {}:", d), DIM),
            };
            let name: String = c.label.chars().take(20).collect();
            if i == self.card_sel {
                s.fill(BAR_X + 4, y - 2, 296, 11, LIME);
                s.text(18, y, &name, BLACK);
                s.text_right(304, y, &what, BLACK);
            } else {
                s.text(18, y, &name, colour);
                s.text_right(304, y, &what, colour);
            }
            hits.push((BAR_X + 4, y - 2, 296, 11, i));
        }
        let sel = self.card_sel;
        for (x, y, w, h, i) in hits {
            if i == sel {
                self.hits.push((x, y, w, h, Act::Enter));
            } else {
                self.hits
                    .push((x, y, w, h, if i < sel { Act::Up } else { Act::Down }));
            }
        }
        self.foot(
            "{ENTER} choose  {O} open a folder",
            "{R} look again  {ESC} quit",
            "",
            DIM,
        );
    }

    fn draw_main(&mut self) {
        let ready = self.ready_count();
        let total = self.states.len();
        self.header("card builder");
        self.screen.digits(COUNT_RIGHT, COUNT_Y, ready, LIME);
        self.screen
            .text_right(COUNT_RIGHT, OF_Y, &format!("of {} ready", total), IVORY);
        if self.stage == Stage::Source {
            self.draw_source();
        } else if !self.info {
            self.draw_list();
            self.draw_panel();
        }
        let n = self.to_copy().len();
        match self.stage {
            Stage::Source => {
                let enter = if self.last_source.is_some() {
                    "{ENTER} look there"
                } else {
                    "{ENTER} choose"
                };
                self.foot(
                    &format!("{}  {{F}} folder  {{Z}} zip", enter),
                    "{C} card  {ESC} back",
                    "",
                    DIM,
                );
            }
            Stage::Looking => {
                let l = self.looking.as_ref().unwrap();
                let files = l.prog.files.load(Relaxed);
                let right = format!("{} files", group(files));
                self.foot(
                    &format!("{{0}} {}  {{I}} info", self.view.next().name()),
                    "Looking...  {ESC} stop",
                    &right,
                    DIM,
                );
                self.tape_border(true);
            }
            Stage::List => {
                let l1 = if n > 0 {
                    format!("{{ENTER}} copy {}  {{0}} {}", n, self.view.next().name())
                } else {
                    format!("{{0}} {}  {{I}} info", self.view.next().name())
                };
                let l2 = if n > 0 {
                    "{I} info  {F} folder  {ESC} quit"
                } else {
                    "{F} folder  {C} card  {ESC} quit"
                };
                let right = self.looked_summary();
                self.foot(&l1, l2, &right, DIM);
            }
            Stage::Copying => {
                let (done, total, current) = {
                    let c = self.copy.as_ref().unwrap().lock().unwrap();
                    (c.done, c.total, c.current.clone())
                };
                self.screen
                    .fill(KEYS_X, FOOT_RULE_Y, RIGHT - KEYS_X + 2, 1, LIME);
                self.screen.text(
                    KEYS_X,
                    KEYS1_Y,
                    &format!("Copying {} of {}", (done + 1).min(total), total),
                    IVORY,
                );
                self.screen.text(KEYS_X, KEYS2_Y, &cut(&current, 37), DIM);
                let w = ((RIGHT - 200) as usize * done / total.max(1)) as i32;
                self.screen.frame(200, KEYS1_Y, RIGHT - 200 + 2, 8, LIME);
                self.screen.fill(201, KEYS1_Y + 1, w, 6, LIME);
                self.tape_border(false);
            }
            Stage::Done => {
                self.foot(
                    &format!(
                        "{{ENTER}} finish  {{0}} {}  {{I}} info",
                        self.view.next().name()
                    ),
                    "{C} another card",
                    "",
                    DIM,
                );
                let (copied, mut problems, cache) = {
                    let c = self.copy.as_ref().unwrap().lock().unwrap();
                    (c.copied.len(), c.problems.clone(), c.cache_problem.clone())
                };
                if let Some(e) = cache {
                    problems.insert(0, format!("{}: NXC Games may show the new games as not ready until it looks again", e));
                }
                let mut lines: Vec<String> = vec![
                    format!(
                        "{} game{} copied to the card.",
                        copied,
                        if copied == 1 { "" } else { "s" }
                    ),
                    String::new(),
                    "Eject the card safely, put".into(),
                    "it in your Next and choose".into(),
                    "NXC Games.".into(),
                ];
                for p in problems.iter().take(4) {
                    lines.push(String::new());
                    for l in wrap(p, 30).into_iter().take(2) {
                        lines.push(l);
                    }
                }
                let refs: Vec<&str> = lines.iter().map(|s| s.as_str()).collect();
                self.boxed(&refs, if problems.is_empty() { LIME } else { RED });
            }
            Stage::Cards => {}
        }
        if self.info {
            self.draw_info();
        }
    }

    fn looked_summary(&self) -> String {
        match &self.looking {
            Some(l) => {
                let secs = l.finished.map(|d| d.as_secs_f32()).unwrap_or(0.0);
                if l.prog.cancel.load(Relaxed) {
                    "stopped".into()
                } else {
                    format!(
                        "{} files, {:.0}s",
                        group(l.prog.files.load(Relaxed)),
                        secs.max(1.0)
                    )
                }
            }
            None => String::new(),
        }
    }

    /// The loading stripes of a tape in the border while the app looks or copies: red and cyan as the pilot tone,
    /// blue and yellow as the data.
    fn tape_border(&mut self, pilot: bool) {
        let t = self.tick;
        let mut seed = (t.wrapping_mul(2654435761)) as u32;
        let mut y = 0;
        let mut flip = false;
        while y < gfx::FULL_H {
            let h = if pilot {
                6
            } else {
                seed ^= seed << 13;
                seed ^= seed >> 17;
                seed ^= seed << 5;
                1 + (seed % 4) as usize
            };
            let (a, b) = if pilot {
                (gfx::ULA_RED, gfx::ULA_CYAN)
            } else {
                (gfx::BLUE, gfx::YELLOW)
            };
            let c = if flip { a } else { b };
            let off = if pilot { (t as usize * 2) % 12 } else { 0 };
            for k in 0..h {
                let yy = (y + k + off) % gfx::FULL_H;
                self.screen.border[yy] = c;
            }
            y += h;
            flip = !flip;
        }
    }

    fn draw_source(&mut self) {
        let s = &mut self.screen;
        let (x, y, w, h) = (24, 66, 272, 140);
        // a dashed box to drop on
        for i in (0..w).step_by(8) {
            s.fill(x + i, y, 4, 1, LIME);
            s.fill(x + i, y + h - 1, 4, 1, LIME);
        }
        for i in (0..h).step_by(8) {
            s.fill(x, y + i, 1, 4, LIME);
            s.fill(x + w - 1, y + i, 1, 4, LIME);
        }
        s.text_centre(160, y + 18, "Where are your games?", IVORY);
        if self.drop_ok {
            s.text_centre(160, y + 40, "Drop the folder or the zip", LIME);
            s.text_centre(160, y + 50, "you downloaded on this box,", LIME);
            s.text_centre(160, y + 60, "or press F for a folder,", LIME);
            s.text_centre(160, y + 70, "Z for a zip.", LIME);
        } else {
            s.text_centre(160, y + 45, "Press F for the folder your", LIME);
            s.text_centre(160, y + 55, "games are in, Z for a zip.", LIME);
        }
        s.text_centre(160, y + 92, "Your copies stay as they are:", DIM);
        s.text_centre(160, y + 102, "the games each patch needs are", DIM);
        s.text_centre(160, y + 112, "copied to the card.", DIM);
        if let Some(p) = &self.last_source {
            s.text(
                x,
                y + h + 4,
                &format!("Last: {}", cut_left(&p.display().to_string(), 28)),
                DIM,
            );
        }
        self.hits.push((x, y, w, h, Act::Folder));
    }

    fn draw_list(&mut self) {
        let Some(cat) = self.cat.clone() else { return };
        let statuses: Vec<Status> = (0..ROWS)
            .filter_map(|row| self.list.get(self.top + row))
            .map(|&g| self.status(g))
            .collect();
        let s = &mut self.screen;
        if self.list.is_empty() {
            let msg = match (self.view, self.stage) {
                (View::ToCopy, Stage::Looking) => "Looking...",
                (View::ToCopy, _) => "None new found",
                _ => "None",
            };
            s.text(LIST_X, LIST_Y, msg, DIM);
        }
        for row in 0..ROWS {
            let i = self.top + row;
            let Some(&g) = self.list.get(i) else { break };
            let y = LIST_Y + row as i32 * ROW_H;
            let st = statuses[row].clone();
            let (colour, mark): (u8, Option<(&[u8], u8)>) = match st {
                Status::OnCard => (IVORY, None),
                Status::Copied => (IVORY, Some((art::ICON_UPD, LIME))),
                Status::ToCopy => (LIME, Some((art::ICON_NEW, LIME))),
                Status::Wrong(_) => (RED, None),
                Status::Missing | Status::NoPatch => (DIM, None),
            };
            let cols = if mark.is_some() {
                LIST_COLS
            } else {
                LIST_COLS_BARE
            };
            let title = cut(&cat.games[g].title, cols);
            if i == self.sel {
                s.fill(BAR_X, y - 1, BAR_W, ROW_H, LIME);
                s.text(LIST_X, y, &title, BLACK);
                if let Some((icon, _)) = mark {
                    s.glyph8(MARK_X, y, icon, BLACK);
                }
            } else {
                s.text(LIST_X, y, &title, colour);
                if let Some((icon, c)) = mark {
                    s.glyph8(MARK_X, y, icon, c);
                }
            }
        }
        // the scroll bar
        let n = self.list.len();
        let h = ROWS as i32 * ROW_H;
        s.fill(SCROLL_X, SCROLL_Y, 1, h + 2, DARK);
        if n > ROWS {
            let th = (h * ROWS as i32 / n as i32).max(6);
            let ty = SCROLL_Y + ((h - th) as usize * self.top / (n - ROWS)) as i32;
            s.fill(SCROLL_X - 1, ty, 3, th, LIME);
        }
    }

    fn clip_for(&mut self, g: usize) -> Option<Clip> {
        let (index, dir) = self.show.as_ref()?;
        let row = self.cat.as_ref()?.games[g].row;
        let entries = index.entries_for(row);
        let e = [show::REEL, show::WIPE_REEL, show::WIPE, show::CARD]
            .iter()
            .find_map(|k| entries.iter().find(|e| e.kind == *k))
            .map(|e| (*e).clone())?;
        let path = e.card_path();
        if !self.show_files.contains_key(&path) {
            let parts: Vec<&str> = path.split('/').collect();
            let data = card::path_in(dir, &parts).and_then(|p| std::fs::read(p).ok());
            self.show_files.insert(path.clone(), data);
        }
        let data = self.show_files.get(&path)?.as_ref()?;
        show::decode_entry(data, &e)
    }

    fn draw_panel(&mut self) {
        let Some(cat) = self.cat.clone() else { return };
        let s = &mut self.screen;
        s.frame(FRAME_X, FRAME_Y, FRAME_W, FRAME_H, LIME);
        s.frame(FRAME_X + 1, FRAME_Y + 1, FRAME_W - 2, FRAME_H - 2, LIME);
        let Some(&g) = self.list.get(self.sel) else {
            return;
        };
        if self.shown.as_ref().map(|s| s.game) != Some(g) {
            let clip = self.clip_for(g);
            self.shown = Some(Shown {
                game: g,
                clip,
                since: Instant::now(),
            });
        }
        let game = &cat.games[g];
        let (line, line_colour) = match self.status(g) {
            Status::OnCard => ("On the card".to_string(), IVORY),
            Status::Copied => ("Copied".to_string(), LIME),
            Status::ToCopy => {
                let name = self.plan[g]
                    .as_ref()
                    .and_then(|(_, s)| s.iter().flatten().next().map(|s| s.short_name()))
                    .unwrap_or_default();
                (format!("Found: {}", name), LIME)
            }
            Status::Missing => ("Not found".to_string(), DIM),
            Status::Wrong(_) => ("A wrong file is there".to_string(), RED),
            Status::NoPatch => ("No patch on the card".to_string(), RED),
        };
        let s = &mut self.screen;
        let shown = self.shown.as_ref().unwrap();
        match &shown.clip {
            Some(c) => {
                let ticks = (shown.since.elapsed().as_millis() / 20) as usize;
                let (px, py) = (PIC_X + c.x as i32, PIC_Y + c.y as i32);
                if c.kind == show::WIPE && c.frames.len() == 2 {
                    // the original, then a divider sweeping across leaving NexClash behind it, and back
                    let cycle = ticks % 300;
                    let d = match cycle {
                        0..=49 => 0,
                        50..=124 => (cycle - 50) * c.w / 75,
                        125..=174 => c.w,
                        175..=249 => c.w - (cycle - 175) * c.w / 75,
                        _ => 0,
                    };
                    for y in 0..c.h {
                        for x in 0..c.w {
                            let f = if x < d { &c.frames[1] } else { &c.frames[0] };
                            s.plot(px + x as i32, py + y as i32, f[y * c.w + x]);
                        }
                    }
                    if d > 0 && d < c.w {
                        s.fill(px + d as i32, py, 1, c.h as i32, IVORY);
                    }
                } else {
                    let period = c.period.max(1) as usize;
                    let f = if c.period == 0 || c.frames.is_empty() {
                        0
                    } else {
                        (ticks / period) % c.frames.len()
                    };
                    if let Some(frame) = c.frames.get(f) {
                        s.blit(px, py, c.w, c.h, frame);
                    }
                }
            }
            None => {
                let lines = wrap(&game.title, 18);
                for (k, l) in lines.iter().take(4).enumerate() {
                    s.text_centre(PIC_X + 80, PIC_Y + 46 + 12 * k as i32, l, DIM);
                }
            }
        }
        let mut y = INFO_Y;
        let mut title = wrap(&game.title, PANEL_COLS);
        if title.len() > 2 {
            let rest = title[1..].join(" ");
            title.truncate(1);
            title.push(cut(&rest, PANEL_COLS));
        }
        for l in title.iter().take(2) {
            s.text(INFO_X, y, l, LIME);
            y += 9;
        }
        if title.len() < 2 {
            y += 9;
        }
        let with_version = format!("{} v{}", game.publisher, game.version);
        let publisher = if game.version.is_empty() || with_version.chars().count() > PANEL_COLS {
            game.publisher.clone()
        } else {
            with_version
        };
        s.text(INFO_X, y, &cut(&publisher, PANEL_COLS), IVORY);
        y += 9;
        s.text(INFO_X, y, &cut(&line, PANEL_COLS), line_colour);
    }

    fn draw_info(&mut self) {
        let Some(cat) = self.cat.clone() else { return };
        let Some(&g) = self.list.get(self.sel) else {
            return;
        };
        let game = &cat.games[g];
        let mut lines: Vec<(String, u8)> = Vec::new();
        for l in wrap(&game.title, 36) {
            lines.push((l, LIME));
        }
        lines.push((cut(&game.publisher, 36), IVORY));
        lines.push((String::new(), IVORY));
        match self.status(g) {
            Status::OnCard => lines.push(("Its game file is on the card.".into(), IVORY)),
            Status::Copied => lines.push(("Copied to the card.".into(), LIME)),
            Status::Wrong(n) => {
                lines.push(("The card has a file of the right".into(), RED));
                lines.push(("length that is not the game:".into(), RED));
                for l in wrap(&n, 36) {
                    lines.push((l, RED));
                }
            }
            Status::NoPatch => lines.push(("Its patch is not on the card.".into(), RED)),
            _ => {}
        }
        if let Some((t, srcs)) = &self.plan[g] {
            if !matches!(self.status(g), Status::OnCard) {
                lines.push(("Found in your games:".into(), IVORY));
                for (src, f) in srcs.iter().zip(&game.targets[*t].files) {
                    let Some(src) = src else {
                        for l in wrap(&f.name, 36).into_iter().take(2) {
                            lines.push((l, LIME));
                        }
                        lines.push(("is already on the card".into(), DIM));
                        continue;
                    };
                    for l in wrap(&src.short_name(), 36).into_iter().take(2) {
                        lines.push((l, LIME));
                    }
                    lines.push((format!("in {}", cut_left(&src.place(), 33)), DIM));
                    lines.push(("goes to the card as".into(), IVORY));
                    for l in wrap(&f.name, 36).into_iter().take(2) {
                        lines.push((l, LIME));
                    }
                }
            }
        } else if !matches!(self.status(g), Status::OnCard | Status::Copied) {
            lines.push(("It needs one of these files:".into(), IVORY));
            for t in game.targets.iter().filter(|t| t.readable()).take(3) {
                for f in &t.files {
                    for l in wrap(&f.name, 36) {
                        lines.push((l, LIME));
                    }
                    let md5 = f.md5.map(|m| crate::nxc::hex(&m)).unwrap_or_default();
                    lines.push((format!("MD5 {}", md5), DIM));
                }
            }
        }
        let s = &mut self.screen;
        let (x, y, w, h) = (4, 56, 312, 162);
        s.fill(x, y, w, h, BLACK);
        s.frame(x, y, w, h, LIME);
        s.frame(x + 1, y + 1, w - 2, h - 2, LIME);
        for (k, (l, c)) in lines.iter().take(15).enumerate() {
            s.text(x + 8, y + 6 + 10 * k as i32, l, *c);
        }
        self.hits
            .push((0, 0, gfx::W as i32, gfx::H as i32, Act::Info));
    }

    /// A box in the middle of the screen with lines of text.
    fn boxed(&mut self, lines: &[&str], edge: u8) {
        let n = lines.len().max(1) as i32;
        let w = 2
            + 8 * lines
                .iter()
                .map(|l| l.chars().count())
                .max()
                .unwrap_or(10)
                .max(20) as i32
            + 14;
        let h = 10 * n + 14;
        let (x, y) = (160 - w / 2, 136 - h / 2);
        let s = &mut self.screen;
        s.fill(x, y, w, h, BLACK);
        s.frame(x, y, w, h, edge);
        s.frame(x + 1, y + 1, w - 2, h - 2, edge);
        for (k, l) in lines.iter().enumerate() {
            s.text(x + 8, y + 8 + 10 * k as i32, l, IVORY);
        }
    }
}

fn key_act(part: &str) -> Option<Act> {
    let k = part.strip_prefix('{')?.split('}').next()?;
    Some(match k {
        "ENTER" => Act::Enter,
        "ESC" => Act::Back,
        "0" => Act::View,
        "I" => Act::Info,
        "F" => Act::Folder,
        "Z" => Act::Zip,
        "C" => Act::Card,
        "O" => Act::Open,
        "R" => Act::Rescan,
        _ => return None,
    })
}

/// A title cut to fit `cols` as the launcher's list cuts it: whole words, then its ellipsis.
fn cut(t: &str, cols: usize) -> String {
    if t.chars().count() <= cols {
        return t.to_string();
    }
    let mut s = String::new();
    for word in t.split(' ') {
        let next = if s.is_empty() {
            word.to_string()
        } else {
            format!("{} {}", s, word)
        };
        if next.chars().count() > cols - 1 {
            break;
        }
        s = next;
    }
    if s.is_empty() {
        s = t.chars().take(cols - 1).collect();
    }
    s = s.trim_end_matches([' ', '-', ',', ':']).to_string();
    s.push(ELLIPSIS);
    s
}

fn cut_left(t: &str, cols: usize) -> String {
    let chars: Vec<char> = t.chars().collect();
    if chars.len() <= cols {
        return t.to_string();
    }
    let mut s = String::from(ELLIPSIS);
    s.extend(&chars[chars.len() - (cols - 1)..]);
    s
}

/// Words wrapped to lines of at most `cols` (a word longer than a line is cut across lines).
fn wrap(t: &str, cols: usize) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut line = String::new();
    for word in t.split(' ') {
        let mut word = word.to_string();
        while word.chars().count() > cols {
            if !line.is_empty() {
                out.push(std::mem::take(&mut line));
            }
            let head: String = word.chars().take(cols).collect();
            word = word.chars().skip(cols).collect();
            out.push(head);
        }
        if line.is_empty() {
            line = word;
        } else if line.chars().count() + 1 + word.chars().count() <= cols {
            line.push(' ');
            line.push_str(&word);
        } else {
            out.push(std::mem::replace(&mut line, word));
        }
    }
    if !line.is_empty() {
        out.push(line);
    }
    out
}

fn group(n: u64) -> String {
    let s = n.to_string();
    let mut out = String::new();
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i).is_multiple_of(3) {
            out.push(',');
        }
        out.push(c);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn texts_fit() {
        assert_eq!(cut("Short", 16), "Short");
        assert_eq!(cut("3D Stock Car Championship", 16).chars().count(), 13);
        assert_eq!(
            wrap("3D Stock Car Championship", 19),
            vec!["3D Stock Car", "Championship"]
        );
        assert_eq!(group(1234567), "1,234,567");
    }

    /// A card with one published patch, and a games folder (empty: the look finds nothing, which is enough here).
    fn card_and_games(tag: &str) -> (PathBuf, PathBuf) {
        let base = std::env::temp_dir().join(format!("nxc-cb-drop-{}-{}", tag, std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let patches = Path::new(env!("CARGO_MANIFEST_DIR")).join("../patches");
        let folder = "Atic Atac (1983)(Ultimate Play The Game)";
        let name = std::fs::read_dir(patches.join(folder))
            .unwrap()
            .filter_map(|e| e.ok())
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .find(|n| n.ends_with(".nxc"))
            .unwrap();
        let card = base.join("card");
        std::fs::create_dir_all(card.join("nxc/_games")).unwrap();
        std::fs::create_dir_all(card.join("nxc").join(folder)).unwrap();
        std::fs::copy(
            patches.join(folder).join(&name),
            card.join("nxc").join(folder).join(&name),
        )
        .unwrap();
        let row = format!(
            "NXC games 1\r\nAtic Atac\t{}\t{}\tUltimate\t1.0\t\t\t\t\r\n",
            folder, name
        );
        std::fs::write(card.join("nxc/_games/GAMES.TXT"), row).unwrap();
        let games = base.join("games");
        std::fs::create_dir_all(&games).unwrap();
        (card, games)
    }

    #[test]
    fn a_drop_before_the_card_is_not_lost() {
        let (card, games) = card_and_games("a");
        // the card itself dropped: it is opened
        let mut app = App::new();
        app.dropped(card.clone());
        assert!(app.cat.is_some() && app.stage == Stage::Source);
        app.dropped(games.clone());
        assert_eq!(app.stage, Stage::Looking);

        // games dropped on the card list with one ready card: that card, then the look
        let mut app = App::new();
        app.cards_rx = None;
        app.cards = vec![CardChoice {
            root: card.clone(),
            label: "NEXT".into(),
            state: CardState::Ready(1),
        }];
        app.dropped(games.clone());
        assert!(app.cat.is_some());
        assert_eq!(app.stage, Stage::Looking);
        assert_eq!(app.source.as_deref(), Some(games.as_path()));

        // two cards: the games wait for the choice, then are looked through
        let mut app = App::new();
        app.cards_rx = None;
        app.cards = vec![
            CardChoice {
                root: card.clone(),
                label: "A".into(),
                state: CardState::Ready(1),
            },
            CardChoice {
                root: card.clone(),
                label: "B".into(),
                state: CardState::Ready(1),
            },
        ];
        app.dropped(games.clone());
        assert!(app.cat.is_none() && app.stage == Stage::Cards && app.message.is_some());
        app.act(Act::Enter);
        assert_eq!(app.stage, Stage::Looking);
        assert_eq!(app.source.as_deref(), Some(games.as_path()));

        // a games folder given as the only argument (dropped on the app's icon) waits the same way
        let mut app = App::new();
        app.cards_rx = None;
        app.use_card(&games);
        assert!(app.cat.is_none() && app.pending_source.is_some());

        // during a copy a drop is refused; after it, the card is opened again and the games looked through
        let mut app = App::new();
        app.cards_rx = None;
        app.dropped(card.clone());
        app.dropped(games.clone());
        app.stage = Stage::Copying;
        app.dropped(games.clone());
        assert_eq!(app.stage, Stage::Copying);
        assert!(app.message.is_some());
        app.stage = Stage::Done;
        app.dropped(games.clone());
        assert_eq!(app.stage, Stage::Looking);
        assert!(app.copy.is_none());

        // a Next card that is not ready, dropped on the card list: never taken for the games
        let other = card.parent().unwrap().join("other-card");
        std::fs::create_dir_all(other.join("NEXTZXOS")).unwrap();
        std::fs::create_dir_all(other.join("nxc-install")).unwrap();
        let mut one = App::new();
        one.cards_rx = None;
        one.cards = vec![CardChoice {
            root: card.clone(),
            label: "NEXT".into(),
            state: CardState::Ready(1),
        }];
        one.dropped(other.clone());
        assert!(one.cat.is_none() && one.pending_source.is_none() && one.message.is_some());
        // nor when it is given on the command line: it is refused, and games after it wait for nothing
        assert!(!one.use_card(&other));
        assert!(one.cat.is_none() && one.pending_source.is_none());

        // a system card whose games are on a second card: without that card it says so; with it, that card is opened
        let system = card.parent().unwrap().join("system-card");
        std::fs::create_dir_all(system.join("nextzxos")).unwrap();
        std::fs::write(system.join("nextzxos/NXCLIB.DRV"), b"D12345678").unwrap();
        let mut two = App::new();
        two.cards_rx = None;
        two.dropped(system.clone());
        assert!(two.cat.is_none() && two.pending_source.is_none() && two.message.is_some());
        std::fs::write(card.join("NXCLIB.ID"), b"12345678").unwrap();
        two.cards = vec![
            CardChoice {
                root: system.clone(),
                label: "NEXT".into(),
                state: CardState::LibraryOn('D'),
            },
            CardChoice {
                root: card.clone(),
                label: "GAMES".into(),
                state: CardState::Ready(1),
            },
        ];
        two.card_sel = 0;
        two.act(Act::Enter);
        assert_eq!(two.cat.as_ref().map(|c| c.root.clone()), Some(card.clone()));

        // the card list after C, with a look still going: choosing a card stops that look
        let cancel = app.looking.as_ref().unwrap().prog.clone();
        app.act(Act::Card);
        app.stage = Stage::Cards;
        app.cards = vec![CardChoice {
            root: card.clone(),
            label: "NEXT".into(),
            state: CardState::Ready(1),
        }];
        app.card_sel = 0;
        app.act(Act::Enter);
        assert!(cancel.cancel.load(Relaxed));
        let _ = std::fs::remove_dir_all(card.parent().unwrap());
    }
}
