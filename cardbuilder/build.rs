//! The NXC Games launcher's art, taken from firmware/launcher_art.asm (made by tools/launcher_art.py) when the app is
//! built, so that the app draws the launcher's own font, title, logo, digits and icons, and follows any change to them.
//!
//! Each labelled block of `db` bytes becomes `pub const LABEL: &[u8]`; a label with `dw W : db H` also gives
//! `LABEL_W` and `LABEL_H`; each `NAME equ N` gives `pub const NAME: i32`.

use std::fmt::Write;

fn num(s: &str) -> Option<i64> {
    let s = s.trim();
    if let Some(h) = s.strip_prefix('$') {
        i64::from_str_radix(h, 16).ok()
    } else {
        s.parse().ok()
    }
}

fn main() {
    let path = "../firmware/launcher_art.asm";
    println!("cargo:rerun-if-changed={}", path);
    let asm = std::fs::read_to_string(path)
        .expect("firmware/launcher_art.asm: the app is built inside the nxc repository");
    let mut out =
        String::from("// Made by build.rs from firmware/launcher_art.asm: do not edit.\n");
    let mut label: Option<String> = None;
    let mut bytes: Vec<u8> = Vec::new();
    let flush = |label: &Option<String>, bytes: &mut Vec<u8>, out: &mut String| {
        if let Some(l) = label
            && !bytes.is_empty()
        {
            writeln!(out, "pub const {}: &[u8] = &{:?};", l.to_uppercase(), bytes).unwrap();
        }
        bytes.clear();
    };
    for raw in asm.lines() {
        let line = raw.split(';').next().unwrap_or("").trim_end();
        if line.trim().is_empty() {
            continue;
        }
        if !raw.starts_with(char::is_whitespace) {
            if let Some((name, rest)) = line.split_once(" equ ") {
                if let Some(v) = num(rest) {
                    writeln!(out, "pub const {}: i32 = {};", name.trim(), v).unwrap();
                }
                continue;
            }
            if let Some((name, rest)) = line.split_once(':') {
                flush(&label, &mut bytes, &mut out);
                label = Some(name.trim().to_string());
                // `img_title:  dw 85 : db 26`
                let rest = rest.trim();
                if let Some(dims) = rest.strip_prefix("dw") {
                    let parts: Vec<&str> = dims.split(": db").collect();
                    if parts.len() == 2
                        && let (Some(w), Some(h)) = (num(parts[0]), num(parts[1]))
                    {
                        let l = name.trim().to_uppercase();
                        writeln!(
                            out,
                            "pub const {}_W: usize = {};\npub const {}_H: usize = {};",
                            l, w, l, h
                        )
                        .unwrap();
                    }
                }
                continue;
            }
        }
        let t = line.trim();
        if let Some(list) = t.strip_prefix("db") {
            for v in list.split(',') {
                bytes.push(num(v).unwrap_or_else(|| panic!("launcher_art.asm: {:?}", raw)) as u8);
            }
        }
    }
    flush(&label, &mut bytes, &mut out);
    let dest = std::path::Path::new(&std::env::var("OUT_DIR").unwrap()).join("art.rs");
    std::fs::write(dest, out).unwrap();
}
