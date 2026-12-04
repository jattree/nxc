//! NXC Card Builder: finds, in the player's own games (a folder or the zip they downloaded), the file each patch on
//! their Next's SD card needs, and copies it beside its patch, so that NXC Games has it ready to play.
//!
//!     nxc-cardbuilder                     the app
//!     nxc-cardbuilder CARD [GAMES]        the app, on that card (looking through GAMES)
//!     nxc-cardbuilder --check CARD [GAMES] [--copy]
//!                                         no window: read the card and its clips, look through GAMES, say what
//!                                         would be copied (and with --copy, copy it)

#![cfg_attr(windows, windows_subsystem = "windows")]

mod app;
mod card;
mod gfx;
mod nxc;
mod scan;
mod show;
mod zipread;
mod zx0;

use app::{Act, App};
use std::num::NonZeroU32;
use std::path::PathBuf;
use std::rc::Rc;
use std::time::{Duration, Instant};
use winit::application::ApplicationHandler;
use winit::dpi::PhysicalSize;
use winit::event::{ElementState, MouseButton, MouseScrollDelta, WindowEvent};
use winit::event_loop::{ActiveEventLoop, ControlFlow, EventLoop};
use winit::keyboard::{Key, NamedKey};
use winit::window::{Window, WindowId};

struct Ui {
    app: App,
    window: Option<Rc<Window>>,
    surface: Option<softbuffer::Surface<Rc<Window>, Rc<Window>>>,
    mouse: (f64, f64),
    place: (usize, usize, usize),
}

impl ApplicationHandler for Ui {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        if self.window.is_some() {
            return;
        }
        // winit 0.30 takes no drops on Wayland: say F and Z there instead of "drop"
        #[cfg(target_os = "linux")]
        {
            use winit::platform::wayland::ActiveEventLoopExtWayland;
            self.app.drop_ok = !el.is_wayland();
        }
        let screen = el
            .primary_monitor()
            .map(|m| m.size())
            .unwrap_or(PhysicalSize::new(1920, 1080));
        let scale = ((screen.width as usize * 8 / 10) / gfx::FULL_W)
            .min((screen.height as usize * 8 / 10) / gfx::FULL_H)
            .clamp(1, 4);
        let attrs = Window::default_attributes()
            .with_title("NXC Card Builder")
            .with_inner_size(PhysicalSize::new(
                (gfx::FULL_W * scale) as u32,
                (gfx::FULL_H * scale) as u32,
            ))
            .with_min_inner_size(PhysicalSize::new(gfx::FULL_W as u32, gfx::FULL_H as u32));
        let window = Rc::new(el.create_window(attrs).expect("a window"));
        let context = softbuffer::Context::new(window.clone()).expect("a drawing context");
        self.surface =
            Some(softbuffer::Surface::new(&context, window.clone()).expect("a drawing surface"));
        self.window = Some(window);
    }

    fn window_event(&mut self, el: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {
        match event {
            WindowEvent::CloseRequested => el.exit(),
            WindowEvent::RedrawRequested => self.redraw(),
            WindowEvent::KeyboardInput { event, .. } if event.state == ElementState::Pressed => {
                let a = match &event.logical_key {
                    Key::Named(NamedKey::Enter) => Some(Act::Enter),
                    Key::Named(NamedKey::Escape) | Key::Named(NamedKey::Backspace) => {
                        Some(Act::Back)
                    }
                    Key::Named(NamedKey::ArrowUp) => Some(Act::Up),
                    Key::Named(NamedKey::ArrowDown) => Some(Act::Down),
                    Key::Named(NamedKey::PageUp) | Key::Named(NamedKey::ArrowLeft) => {
                        Some(Act::PageUp)
                    }
                    Key::Named(NamedKey::PageDown) | Key::Named(NamedKey::ArrowRight) => {
                        Some(Act::PageDown)
                    }
                    Key::Named(NamedKey::Home) => Some(Act::Home),
                    Key::Named(NamedKey::End) => Some(Act::End),
                    Key::Named(NamedKey::Space) => Some(Act::Info),
                    Key::Character(c) => match c.to_lowercase().as_str() {
                        // the launcher's own keys too: 6 down, 7 up, 5 and 8 a page
                        "0" => Some(Act::View),
                        "6" => Some(Act::Down),
                        "7" => Some(Act::Up),
                        "5" => Some(Act::PageUp),
                        "8" => Some(Act::PageDown),
                        "i" => Some(Act::Info),
                        "f" => Some(Act::Folder),
                        "z" => Some(Act::Zip),
                        "c" => Some(Act::Card),
                        "o" => Some(Act::Open),
                        "r" => Some(Act::Rescan),
                        "q" => Some(Act::Back),
                        s => s
                            .chars()
                            .next()
                            .filter(|c| c.is_ascii_alphanumeric())
                            .map(Act::Letter),
                    },
                    _ => None,
                };
                if let Some(a) = a {
                    self.app.act(a);
                }
            }
            WindowEvent::CursorMoved { position, .. } => self.mouse = (position.x, position.y),
            WindowEvent::MouseInput {
                state: ElementState::Pressed,
                button: MouseButton::Left,
                ..
            } => {
                let (scale, ox, oy) = self.place;
                if scale > 0 {
                    let x = ((self.mouse.0 - ox as f64) / scale as f64).floor() as i32;
                    let y = ((self.mouse.1 - oy as f64) / scale as f64).floor() as i32;
                    self.app.click(x, y);
                }
            }
            WindowEvent::MouseWheel { delta, .. } => {
                let lines = match delta {
                    MouseScrollDelta::LineDelta(_, y) => y.round() as i32,
                    MouseScrollDelta::PixelDelta(p) => (p.y / 30.0).round() as i32,
                };
                self.app.wheel(lines);
            }
            WindowEvent::DroppedFile(path) => self.app.dropped(path),
            _ => {}
        }
        if let Some(folder) = self.app.wants_folder.take() {
            self.pick(folder);
        }
        if self.app.quit {
            el.exit();
        }
    }

    fn about_to_wait(&mut self, el: &ActiveEventLoop) {
        self.app.update();
        if let Some(w) = &self.window {
            w.request_redraw();
        }
        el.set_control_flow(ControlFlow::WaitUntil(
            Instant::now() + Duration::from_millis(20),
        ));
    }
}

impl Ui {
    fn redraw(&mut self) {
        let (Some(window), Some(surface)) = (&self.window, &mut self.surface) else {
            return;
        };
        let size = window.inner_size();
        let (Some(w), Some(h)) = (NonZeroU32::new(size.width), NonZeroU32::new(size.height)) else {
            return;
        };
        if surface.resize(w, h).is_err() {
            return;
        }
        self.app.draw();
        if let Ok(mut buf) = surface.buffer_mut() {
            self.place =
                self.app
                    .screen
                    .present(&mut buf, size.width as usize, size.height as usize);
            let _ = buf.present();
        }
    }

    /// The system's own picker: a folder, or a zip (or, before a card is chosen, the card's folder).
    fn pick(&mut self, folder: bool) {
        let choosing_card = self.app.choosing_card();
        let dialog = rfd::FileDialog::new();
        let picked = if choosing_card {
            dialog.set_title("The SD card's top folder").pick_folder()
        } else if folder {
            dialog
                .set_title("The folder your games are in")
                .pick_folder()
        } else {
            dialog
                .set_title("The zip your games are in")
                .add_filter("Zip", &["zip", "ZIP"])
                .pick_file()
        };
        if let Some(p) = picked {
            if choosing_card {
                self.app.use_card(&p);
            } else {
                self.app.use_source(p);
            }
        }
    }
}

fn check(card_root: PathBuf, games: Option<PathBuf>, copy: bool) -> Result<(), String> {
    use std::sync::atomic::Ordering::Relaxed;
    let cat = card::Catalogue::load(&card_root)?;
    let states: Vec<card::OnCard> = cat.games.iter().map(|g| card::on_card(&cat, g)).collect();
    let has = states.iter().filter(|s| **s == card::OnCard::Has).count();
    let no_patch = states
        .iter()
        .filter(|s| **s == card::OnCard::NoFolder)
        .count();
    println!(
        "card {}: {} games, {} on the card, {} without their patch",
        card_root.display(),
        cat.games.len(),
        has,
        no_patch
    );
    for (g, s) in cat.games.iter().zip(&states) {
        if let card::OnCard::WrongFile(n) = s {
            println!("  WRONG FILE  {}: {}", g.title, n);
        }
    }
    let idx = card::path_in(&cat.nxc, &["_games", "SHOW.IDX"])
        .and_then(|p| std::fs::read(p).ok())
        .and_then(|d| show::read_index(&d, &cat.games_txt));
    match &idx {
        None => println!("clips: none (no SHOW.IDX, or not this card's)"),
        Some(idx) => {
            let dir = card::child(&cat.nxc, "_games").ok_or("the card's _games folder is gone")?;
            let (mut ok, mut bad, mut frames) = (0, 0, 0);
            for e in &idx.entries {
                let parts: Vec<String> = e.card_path().split('/').map(String::from).collect();
                let parts: Vec<&str> = parts.iter().map(|s| s.as_str()).collect();
                match card::path_in(&dir, &parts)
                    .and_then(|p| std::fs::read(p).ok())
                    .and_then(|d| show::decode_entry(&d, e))
                {
                    Some(c) => {
                        ok += 1;
                        frames += c.frames.len();
                    }
                    None => {
                        bad += 1;
                        println!(
                            "  CLIP DOES NOT DECODE: row {} type {} {}",
                            e.row,
                            e.kind,
                            e.card_path()
                        );
                    }
                }
            }
            println!(
                "clips: {} entries decode ({} frames), {} do not",
                ok, frames, bad
            );
        }
    }
    let Some(games) = games else { return Ok(()) };
    let mut want = scan::Want::default();
    for (g, s) in cat.games.iter().zip(&states) {
        if *s == card::OnCard::Has {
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
    let prog = std::sync::Arc::new(scan::Progress::default());
    let (tx, rx) = std::sync::mpsc::channel();
    let started = Instant::now();
    scan::scan(games.clone(), std::sync::Arc::new(want), prog.clone(), tx);
    let mut found = std::collections::HashMap::new();
    for f in rx.try_iter() {
        found.entry(f.md5).or_insert(f.source);
    }
    println!(
        "looked through {}: {} files, {} zips, {} hashed, {} other archives, {} unreadable, in {:.1}s",
        games.display(),
        prog.files.load(Relaxed),
        prog.zips.load(Relaxed),
        prog.hashed.load(Relaxed),
        prog.other_archives.load(Relaxed),
        prog.unreadable.load(Relaxed),
        started.elapsed().as_secs_f32()
    );
    let mut n = 0;
    for (g, s) in cat.games.iter().zip(&states) {
        if *s == card::OnCard::Has {
            continue;
        }
        let beside = card::beside(&cat, g);
        let plan =
            card::plan(g, &beside, |m| found.get(m).cloned()).map(|(t, s)| (&g.targets[t], s));
        if let Some((t, srcs)) = plan {
            n += 1;
            println!(
                "  TO COPY  {}  <-  {}",
                g.title,
                srcs.iter()
                    .map(|s| s.as_ref().map_or("(on the card)".into(), |s| s.describe()))
                    .collect::<Vec<_>>()
                    .join(" + ")
            );
            if copy {
                cat.same_card()?;
                let dir = cat.folder(g).ok_or("no folder")?;
                for (f, src) in t.files.iter().zip(&srcs) {
                    if src.is_none() && !card::still_there(&dir, f) {
                        return Err(format!("{}: {} is no longer on the card", g.title, f.name));
                    }
                }
                for (f, src) in t.files.iter().zip(&srcs) {
                    let Some(src) = src else { continue };
                    let wrote =
                        card::write_game_file(&dir, &f.name, &src.read()?, &f.md5.unwrap())?;
                    println!(
                        "           {} {}",
                        if wrote { "wrote" } else { "already there:" },
                        f.name
                    );
                }
                card::whole_on_card(&dir, &g.patch, &t.files)
                    .map_err(|e| format!("{}: {}", g.title, e))?;
            }
        }
    }
    println!("{} games to copy", n);
    if copy && n > 0 {
        let gone = card::forget_launcher_cache(&cat)?;
        println!("launcher cache forgotten: {}", gone);
    }
    Ok(())
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(|a| a == "--check").unwrap_or(false) {
        let copy = args.iter().any(|a| a == "--copy");
        let rest: Vec<&String> = args[1..].iter().filter(|a| !a.starts_with("--")).collect();
        let Some(card_root) = rest.first() else {
            eprintln!("nxc-cardbuilder --check CARD [GAMES] [--copy]");
            std::process::exit(2);
        };
        if let Err(e) = check(
            PathBuf::from(card_root),
            rest.get(1).map(PathBuf::from),
            copy,
        ) {
            eprintln!("{}", e);
            std::process::exit(1);
        }
        return;
    }
    let mut app = App::new();
    if let Some(card_root) = args.first() {
        // games given after a card that is refused are not looked through on some other card
        if app.use_card(&PathBuf::from(card_root))
            && let Some(games) = args.get(1)
        {
            app.use_source(PathBuf::from(games));
        }
    }
    let el = EventLoop::new().expect("an event loop");
    let mut ui = Ui {
        app,
        window: None,
        surface: None,
        mouse: (0.0, 0.0),
        place: (0, 0, 0),
    };
    el.run_app(&mut ui).expect("the app runs");
}
