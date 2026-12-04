//! A screen like the launcher's: 320x256 pixels of Layer 2 palette indices (index = RGB332, 0xFF the launcher's
//! ivory), drawn with the launcher's own art, inside a border like a Spectrum's.

#![allow(dead_code)]

pub mod art {
    include!(concat!(env!("OUT_DIR"), "/art.rs"));
}

pub const W: usize = 320;
pub const H: usize = 256;
/// The border round the screen, in screen pixels, as a Spectrum has one.
pub const BORDER: usize = 24;
pub const FULL_W: usize = W + 2 * BORDER;
pub const FULL_H: usize = H + 2 * BORDER;

pub const BLACK: u8 = 0x00;
pub const LIME: u8 = 0xBC;
pub const IVORY: u8 = 0xFF;
pub const DIM: u8 = 0x70;
pub const RED: u8 = 0xE8;
pub const DARK: u8 = 0x24;
pub const CYAN: u8 = 0x1F;
pub const BLUE: u8 = 0x02;
pub const YELLOW: u8 = 0xFC;
pub const ULA_RED: u8 = 0xA0;
pub const ULA_CYAN: u8 = 0x16;

const NEXT_LEVELS: [u8; 8] = [0, 36, 72, 109, 145, 182, 218, 255];

/// A palette index as the launcher shows it (tools/show_pack.py rgb_of): blue's low bit as the Next's own palette.
pub fn rgb_of(i: u8) -> u32 {
    if i == 0xFF {
        return 0xFFFFDA;
    }
    let b = i & 3;
    let b3 = (b << 1) | (b != 0) as u8;
    let (r, g, b) = (
        NEXT_LEVELS[(i >> 5) as usize],
        NEXT_LEVELS[((i >> 2) & 7) as usize],
        NEXT_LEVELS[b3 as usize],
    );
    (r as u32) << 16 | (g as u32) << 8 | b as u32
}

pub struct Screen {
    pub px: Vec<u8>,
    /// Each border line's colour, top to bottom of the whole picture (FULL_H of them).
    pub border: Vec<u8>,
}

impl Screen {
    pub fn new() -> Screen {
        Screen {
            px: vec![0; W * H],
            border: vec![0; FULL_H],
        }
    }

    pub fn clear(&mut self) {
        self.px.fill(BLACK);
    }

    pub fn plot(&mut self, x: i32, y: i32, c: u8) {
        if x >= 0 && y >= 0 && (x as usize) < W && (y as usize) < H {
            self.px[y as usize * W + x as usize] = c;
        }
    }

    pub fn fill(&mut self, x: i32, y: i32, w: i32, h: i32, c: u8) {
        for yy in y.max(0)..(y + h).min(H as i32) {
            for xx in x.max(0)..(x + w).min(W as i32) {
                self.px[yy as usize * W + xx as usize] = c;
            }
        }
    }

    pub fn frame(&mut self, x: i32, y: i32, w: i32, h: i32, c: u8) {
        self.fill(x, y, w, 1, c);
        self.fill(x, y + h - 1, w, 1, c);
        self.fill(x, y, 1, h, c);
        self.fill(x + w - 1, y, 1, h, c);
    }

    /// An 8x8 picture, a byte a column, bit 0 the top row (the font's and the icons' form).
    pub fn glyph8(&mut self, x: i32, y: i32, cols: &[u8], c: u8) {
        for (dx, &col) in cols.iter().enumerate().take(8) {
            for dy in 0..8 {
                if col >> dy & 1 != 0 {
                    self.plot(x + dx as i32, y + dy, c);
                }
            }
        }
    }

    /// A character of the launcher's font (Press Start 2P, 8x8), 127 being its ellipsis.
    pub fn ch(&mut self, x: i32, y: i32, ch: char, c: u8) {
        let code = ch as u32;
        if code == 127 {
            self.glyph8(x, y, art::ICON_ELLIPSIS, c);
        } else if (32..127).contains(&code) {
            let at = (code as usize - 32) * 8;
            self.glyph8(x, y, &art::ART_FONT[at..at + 8], c);
        } else {
            self.glyph8(
                x,
                y,
                &art::ART_FONT[('?' as usize - 32) * 8..('?' as usize - 32) * 8 + 8],
                c,
            );
        }
    }

    pub fn text(&mut self, x: i32, y: i32, s: &str, c: u8) -> i32 {
        let mut xx = x;
        for ch in s.chars() {
            self.ch(xx, y, ch, c);
            xx += 8;
        }
        xx
    }

    /// Text with words in two colours: a part between `{` and `}` in the key colour, the rest in the other (the
    /// launcher's key lines: "{ENTER} play").
    pub fn keys(&mut self, x: i32, y: i32, s: &str, key: u8, word: u8) -> i32 {
        let mut xx = x;
        let mut c = word;
        for ch in s.chars() {
            match ch {
                '{' => c = key,
                '}' => c = word,
                _ => {
                    self.ch(xx, y, ch, c);
                    xx += 8;
                }
            }
        }
        xx
    }

    pub fn text_right(&mut self, right: i32, y: i32, s: &str, c: u8) {
        self.text(right - 8 * s.chars().count() as i32, y, s, c);
    }

    pub fn text_centre(&mut self, cx: i32, y: i32, s: &str, c: u8) {
        self.text(cx - 4 * s.chars().count() as i32, y, s, c);
    }

    /// A two-bit picture, a column at a time (install_art.py two_bit): its inked pixels in one colour.
    pub fn two_bit(&mut self, x: i32, y: i32, w: usize, h: usize, data: &[u8], c: u8) {
        let stride = h.div_ceil(4);
        for dx in 0..w {
            for dy in 0..h {
                let v = data[dx * stride + dy / 4] >> (2 * (dy % 4)) & 3;
                if v >= 2 {
                    self.plot(x + dx as i32, y + dy as i32, c);
                }
            }
        }
    }

    /// The header's logo: four bits a pixel, a column at a time; 1 lime, 2 ivory.
    pub fn logo(&mut self, x: i32, y: i32) {
        let (w, h) = (art::IMG_LOGO_W, art::IMG_LOGO_H);
        let stride = h.div_ceil(2);
        for dx in 0..w {
            for dy in 0..h {
                let b = art::IMG_LOGO[dx * stride + dy / 2];
                let v = if dy & 1 != 0 { b >> 4 } else { b & 15 };
                if v == 1 || v == 2 {
                    self.plot(
                        x + dx as i32,
                        y + dy as i32,
                        if v == 1 { LIME } else { IVORY },
                    );
                }
            }
        }
    }

    /// The ident's big logo: runs of a colour a column at a time (0 black, 1 lime, 2 ivory), and GAMES under it.
    pub fn logo_ident(&mut self, x: i32, y: i32, word: &str) {
        let h = art::IDENT_LOGO_H as usize;
        let (mut col, mut yy) = (0usize, 0usize);
        for &b in art::IMG_LOGO_IDENT {
            let (c, n) = (b >> 6, (b & 63) as usize);
            for k in 0..n {
                if c != 0 {
                    self.plot(
                        x + col as i32,
                        y + (yy + k) as i32,
                        if c == 1 { LIME } else { IVORY },
                    );
                }
            }
            yy += n;
            if yy >= h {
                yy = 0;
                col += 1;
            }
        }
        for (i, ch) in word.chars().enumerate() {
            let gx = art::IDENT_GAMES_X.get(i).copied().unwrap_or((i * 12) as u8) as i32;
            self.ch(x + gx, y + art::IDENT_GAMES_Y, ch, IVORY);
        }
    }

    /// The big digits of a count, right-aligned to `right`.
    pub fn digits(&mut self, right: i32, y: i32, n: usize, c: u8) {
        let s = n.to_string();
        let ds: [(&[u8], usize); 10] = [
            (art::IMG_D0, art::IMG_D0_W),
            (art::IMG_D1, art::IMG_D1_W),
            (art::IMG_D2, art::IMG_D2_W),
            (art::IMG_D3, art::IMG_D3_W),
            (art::IMG_D4, art::IMG_D4_W),
            (art::IMG_D5, art::IMG_D5_W),
            (art::IMG_D6, art::IMG_D6_W),
            (art::IMG_D7, art::IMG_D7_W),
            (art::IMG_D8, art::IMG_D8_W),
            (art::IMG_D9, art::IMG_D9_W),
        ];
        let width: usize = s.bytes().map(|d| ds[(d - b'0') as usize].1 + 1).sum();
        let mut x = right - width as i32;
        for d in s.bytes() {
            let (data, w) = ds[(d - b'0') as usize];
            self.two_bit(x, y, w, art::DIGIT_H as usize, data, c);
            x += w as i32 + 1;
        }
    }

    /// A picture of palette indices, w x h row by row.
    pub fn blit(&mut self, x: i32, y: i32, w: usize, h: usize, px: &[u8]) {
        for dy in 0..h {
            for dx in 0..w {
                self.plot(x + dx as i32, y + dy as i32, px[dy * w + dx]);
            }
        }
    }

    /// The whole picture, border and all, scaled by a whole number into a window's pixels (0RGB), centred.
    pub fn present(&self, out: &mut [u32], ww: usize, wh: usize) -> (usize, usize, usize) {
        let scale = (ww / FULL_W).min(wh / FULL_H).max(1);
        let (pw, ph) = (FULL_W * scale, FULL_H * scale);
        let (ox, oy) = (ww.saturating_sub(pw) / 2, wh.saturating_sub(ph) / 2);
        let lut: Vec<u32> = (0..=255u8).map(rgb_of).collect();
        for wy in 0..wh {
            let row = &mut out[wy * ww..(wy + 1) * ww];
            let fy = (wy as isize - oy as isize).div_euclid(scale as isize);
            let border = lut[self.border[fy.clamp(0, FULL_H as isize - 1) as usize] as usize];
            if fy < BORDER as isize || fy >= (BORDER + H) as isize {
                row.fill(border);
                continue;
            }
            let sy = fy as usize - BORDER;
            let left = ox + BORDER * scale;
            row[..left.min(ww)].fill(border);
            let src = &self.px[sy * W..(sy + 1) * W];
            for (sx, &p) in src.iter().enumerate() {
                let c = lut[p as usize];
                let x0 = left + sx * scale;
                if x0 >= ww {
                    break;
                }
                row[x0..(x0 + scale).min(ww)].fill(c);
            }
            let right = left + W * scale;
            if right < ww {
                row[right..].fill(border);
            }
        }
        (scale, ox + BORDER * scale, oy + BORDER * scale)
    }
}
