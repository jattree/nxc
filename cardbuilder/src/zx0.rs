//! ZX0 (version 2) decoding, as tools/nxc.py's `unzx0` and firmware/nexclash.asm do it, with the same checks: at most
//! `limit` bytes out, no copy from before the output's start, no read past the input, and the input used up exactly.

struct Bits<'a> {
    src: &'a [u8],
    i: usize,
    a: u8,
}

impl Bits<'_> {
    fn byte(&mut self) -> Option<u8> {
        let b = *self.src.get(self.i)?;
        self.i += 1;
        Some(b)
    }

    fn bit(&mut self) -> Option<u32> {
        let mut carry = (self.a >> 7) as u32;
        self.a <<= 1;
        if self.a == 0 {
            let b = self.byte()?;
            carry = (b >> 7) as u32;
            self.a = (b << 1) | 1;
        }
        Some(carry)
    }

    fn elias(&mut self, mut n: u32) -> Option<u32> {
        while self.bit()? == 0 {
            n = (n << 1) | self.bit()?;
            if n > 0xFFFF {
                return None;
            }
        }
        Some(n)
    }
}

pub fn decode(src: &[u8], limit: usize) -> Option<Vec<u8>> {
    let mut out: Vec<u8> = Vec::new();
    let mut s = Bits { src, i: 0, a: 0x80 };
    let mut last: usize = 1;
    let copy = |out: &mut Vec<u8>, last: usize, n: usize| -> Option<()> {
        if last > out.len() || out.len() + n > limit {
            return None;
        }
        for _ in 0..n {
            let b = out[out.len() - last];
            out.push(b);
        }
        Some(())
    };
    loop {
        let n = s.elias(1)? as usize; // literals
        if out.len() + n > limit || s.i + n > src.len() {
            return None;
        }
        out.extend_from_slice(&src[s.i..s.i + n]);
        s.i += n;
        if s.bit()? == 0 {
            let n = s.elias(1)? as usize; // the last offset again
            copy(&mut out, last, n)?;
            if s.bit()? == 0 {
                continue;
            }
        }
        loop {
            // a new offset
            let mut c: u32 = 0xFE;
            while s.bit()? == 0 {
                c = ((c << 1) | s.bit()?) & 255;
            }
            c = (c + 1) & 255;
            if c == 0 {
                return if s.i == src.len() { Some(out) } else { None };
            }
            let low = s.byte()? as u32;
            last = (0x10000 - (0x8000 | (c >> 1) << 8 | (c & 1) << 7 | low >> 1)) as usize;
            let n = if low & 1 != 0 {
                1
            } else {
                let b = s.bit()?;
                s.elias((1 << 1) | b)?
            } + 1;
            if n > 0xFFFF {
                return None;
            }
            copy(&mut out, last, n as usize)?;
            if s.bit()? == 0 {
                break;
            }
        }
    }
}
