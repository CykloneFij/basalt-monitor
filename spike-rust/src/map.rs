//! The expert map: 576 hex cells — tier stone, ember heat, sparks,
//! ripples.  Ported from mapview.py's _paint with exact cairo semantics:
//! stone and heat composite with normal alpha; spark cores, glow halos and
//! ripples ADD light (cairo OPERATOR_ADD).  egui shapes cannot vary blend
//! mode per shape, so the pixels are rasterized here into an RGBA buffer
//! and blitted as one texture.
use crate::heat::HeatField;
use crate::palette;
use egui::{Color32, ColorImage, Pos2, Rect};

const MAP_SHAPES: [usize; 9] = [72, 64, 48, 36, 32, 24, 18, 16, 12];
const GAP: f32 = 2.0;
const S3: f32 = 0.8660254; // sqrt(3)/2: apothem factor of a pointy-top hex

struct Lay {
    c: usize,
    r: usize,
    w: f32,
    h: f32,
}

pub fn layout(n: usize, w: f32, h: f32) -> Lay {
    if n == 576 {
        let mut best: Option<Lay> = None;
        for &c in MAP_SHAPES.iter() {
            let r = n / c;
            let w_w = w / (c as f32 + 0.5) - GAP;
            let w_h = ((h - r as f32 * GAP * 0.87) / (r as f32 * 0.75 + 0.25)) / 1.1547;
            let w = w_w.max(3.0).min(w_h);
            if best.as_ref().map_or(true, |b| w > b.w + 0.01) {
                best = Some(Lay {
                    c,
                    r,
                    w,
                    h: w * 1.1547,
                });
            }
        }
        return best.unwrap_or(Lay {
            c: 36,
            r: 16,
            w: 8.0,
            h: 9.2,
        });
    }
    let mut best: Option<Lay> = None;
    for c in 8..91 {
        let w = w / (c as f32 + 0.5) - GAP;
        let r = ((n as f32) / (c as f32)).ceil() as usize;
        let hh = w * 1.1547;
        let need = r as f32 * (hh * 0.75 + GAP * 0.87) + hh * 0.25;
        if w > 3.0 && need <= h {
            if best.as_ref().map_or(true, |b| w > b.w) {
                best = Some(Lay { c, r, w, h: hh });
            }
        }
    }
    best.unwrap_or(Lay {
        c: 40,
        r: (n as f32 / 40.0).ceil() as usize,
        w: 8.0,
        h: 9.2,
    })
}

/// Hex-cell buffer + its texture.  The map is opaque, so alpha stays 255.
pub struct Raster {
    buf: Vec<u8>,
    tex: Option<egui::TextureHandle>,
}

impl Raster {
    pub fn new() -> Self {
        Raster {
            buf: Vec::new(),
            tex: None,
        }
    }
}

/// One pixel: normal alpha over (a = 0..255), or add light (OPERATOR_ADD).
#[inline]
fn blend(buf: &mut [u8], w: usize, x: usize, y: usize, c: Color32, a: u32, add: bool) {
    let i = (y * w + x) * 4;
    if add {
        buf[i] = (c.r() as u32 * a / 255 + buf[i] as u32).min(255) as u8;
        buf[i + 1] = (c.g() as u32 * a / 255 + buf[i + 1] as u32).min(255) as u8;
        buf[i + 2] = (c.b() as u32 * a / 255 + buf[i + 2] as u32).min(255) as u8;
    } else {
        buf[i] = ((c.r() as u32 * a + buf[i] as u32 * (255 - a) + 127) / 255) as u8;
        buf[i + 1] = ((c.g() as u32 * a + buf[i + 1] as u32 * (255 - a) + 127) / 255) as u8;
        buf[i + 2] = ((c.b() as u32 * a + buf[i + 2] as u32 * (255 - a) + 127) / 255) as u8;
    }
}

/// Distance from a pointy-top hex centre to its nearest edge plane: the hex
/// is the intersection of three slab pairs; apo = R * sqrt(3)/2.
#[inline]
fn hex_m(dx: f32, dy: f32) -> f32 {
    dx.abs()
        .max((0.5 * dx + S3 * dy).abs())
        .max((0.5 * dx - S3 * dy).abs())
}

fn hex_fill(
    buf: &mut [u8],
    w: usize,
    h: usize,
    cx: f32,
    cy: f32,
    r: f32,
    c: Color32,
    a: u32,
    add: bool,
) {
    let apo = r * S3;
    let x0 = (cx - r - 1.0).max(0.0) as usize;
    let x1 = ((cx + r + 2.0) as usize).min(w);
    let y0 = (cy - r - 1.0).max(0.0) as usize;
    let y1 = ((cy + r + 2.0) as usize).min(h);
    for y in y0..y1 {
        let dy = y as f32 + 0.5 - cy;
        for x in x0..x1 {
            if hex_m(x as f32 + 0.5 - cx, dy) <= apo {
                blend(buf, w, x, y, c, a, add);
            }
        }
    }
}

/// A 1px cairo stroke centred on the hex boundary (line width 1).
fn hex_stroke(
    buf: &mut [u8],
    w: usize,
    h: usize,
    cx: f32,
    cy: f32,
    r: f32,
    c: Color32,
    a: u32,
    add: bool,
) {
    let apo = r * S3;
    let x0 = (cx - r - 1.0).max(0.0) as usize;
    let x1 = ((cx + r + 2.0) as usize).min(w);
    let y0 = (cy - r - 1.0).max(0.0) as usize;
    let y1 = ((cy + r + 2.0) as usize).min(h);
    for y in y0..y1 {
        let dy = y as f32 + 0.5 - cy;
        for x in x0..x1 {
            if (hex_m(x as f32 + 0.5 - cx, dy) - apo).abs() <= 0.5 {
                if add {
                    blend(buf, w, x, y, c, a, true);
                } else {
                    let i = (y * w + x) * 4;
                    buf[i] = c.r();
                    buf[i + 1] = c.g();
                    buf[i + 2] = c.b();
                }
            }
        }
    }
}

pub fn draw(
    r: &mut Raster,
    ctx: &egui::Context,
    painter: &egui::Painter,
    area: Rect,
    tier: &[u64],
    recent: &[f64],
    field: &mut HeatField,
) {
    let n = tier.len();
    let w = area.width() as usize;
    let h = area.height() as usize;
    if n == 0 || w < 4 || h < 4 {
        return;
    }
    if r.buf.len() != w * h * 4 {
        r.buf = vec![0u8; w * h * 4];
    }
    let buf = &mut r.buf[..];

    // --- cairo: cr.paint() with BG ---
    let bg = palette::hex(palette::BG);
    for px in buf.chunks_exact_mut(4) {
        px[0] = bg.r();
        px[1] = bg.g();
        px[2] = bg.b();
        px[3] = 255;
    }

    let lay = layout(n, w as f32, h as f32);
    let sx = lay.w + GAP;
    let sy = lay.h * 0.75 + GAP * 0.87;
    let oy = (h as f32 - (lay.r as f32 * sy + lay.h * 0.25)) / 2.0;
    let mut xs = Vec::with_capacity(n);
    let mut ys = Vec::with_capacity(n);
    for i in 0..n {
        let row = i / lay.c;
        let col = i % lay.c;
        xs.push(
            area.min.x
                + 1.0
                + lay.w / 2.0
                + col as f32 * sx
                + if row % 2 == 1 { sx / 2.0 } else { 0.0 },
        );
        ys.push(area.min.y + oy + lay.h / 2.0 + row as f32 * sy);
    }
    // --- stone pass ---
    let med = {
        let mut s: Vec<f64> = recent.iter().cloned().collect();
        s.sort_by(|a, b| a.partial_cmp(b).unwrap());
        s.get(s.len() / 2)
            .copied()
            .filter(|m| *m > 0.0)
            .unwrap_or(1.0)
    };
    let R = lay.h / 2.0;
    for i in 0..n {
        let t = tier[i];
        let v = recent.get(i).copied().unwrap_or(0.0);
        let op = 0.14 + 0.26 * (1.0 - (-v / med / 6.0).exp()) as f32;
        let cx = xs[i] - area.min.x;
        let cy = ys[i] - area.min.y;
        let fill = palette::hex(palette::tier_fill(t));
        let oa = (op * 255.0).round().clamp(0.0, 255.0) as u32;
        hex_fill(buf, w, h, cx, cy, R, fill, oa, false);
        if let Some(st) = palette::tier_stroke(t) {
            hex_stroke(buf, w, h, cx, cy, R, palette::hex(st), 255, false);
        }
    }

    // --- heat pass: per cell, in draw order (heat, spark, glow) ---
    for i in 0..n {
        let hv = field.heat[i];
        let s = field.spark[i];
        let v = hv.max(s * 0.9);
        if v < 0.04 {
            continue;
        }
        let cx = xs[i] - area.min.x;
        let cy = ys[i] - area.min.y;
        let col = palette::heat_at(0.3 + 0.56 * (hv + s * 0.45).min(1.0));
        let a1 = ((v * 1.15).min(1.0) * 255.0).round() as u32;
        hex_fill(buf, w, h, cx, cy, R * 0.96, col, a1, false);
        if s > 0.3 {
            let g = palette::heat_at(0.9);
            let a2 = ((s - 0.3) * 0.8 * 255.0).round() as u32;
            hex_fill(buf, w, h, cx, cy, R * 0.5, g, a2, true);
        }
        if v > 0.5 {
            let a3 = ((v - 0.5) * 0.3 * 255.0).round() as u32;
            hex_fill(buf, w, h, cx, cy, R * 2.0, col, a3, true);
        }
    }

    // --- ripples: additive 1px rings ---
    for &(i, a) in field.ripples() {
        let cx = xs[i] - area.min.x;
        let cy = ys[i] - area.min.y;
        let col = palette::heat_at(0.7 + 0.16 * (1.0 - a));
        let ar = (0.28 * (1.0 - a) * (1.0 - a) * 255.0).round() as u32;
        hex_stroke(buf, w, h, cx, cy, R * (1.1 + a * 2.4), col, ar, true);
    }

    // --- blit ---
    let img = ColorImage::from_rgba_unmultiplied([w, h], buf);
    match r.tex.clone() {
        None => r.tex = Some(ctx.load_texture("spike-map", img, egui::TextureOptions::LINEAR)),
        Some(h) => ctx.tex_manager().write().set(
            h.id(),
            egui::epaint::ImageDelta::full(img, egui::TextureOptions::LINEAR),
        ),
    }
    painter.image(
        r.tex.as_ref().unwrap().id(),
        area,
        Rect::from_min_max(Pos2::ZERO, Pos2::new(1.0, 1.0)),
        Color32::WHITE,
    );
}
