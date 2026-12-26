//! The house palette, ported from palette.py (strata app.css :root).
use egui::Color32;

pub fn hex(s: &str) -> Color32 {
    let s = s.trim_start_matches('#');
    Color32::from_rgb(
        u8::from_str_radix(&s[0..2], 16).unwrap_or(0),
        u8::from_str_radix(&s[2..4], 16).unwrap_or(0),
        u8::from_str_radix(&s[4..6], 16).unwrap_or(0),
    )
}

pub const BG: &str = "#090B0D";
pub const SURFACE: &str = "#0C0F12";
pub const RAISED: &str = "#1E252B";
pub const BASALT_800: &str = "#12161A";
pub const LINE: &str = "#1A2026";
pub const BASALT_500: &str = "#56616C"; // slot ticks, power-limit dashes
pub const TIER_2: &str = "#5E6A75"; // RAM experts segment (palette TIER[2])
pub const FG: &str = "#E9ECEE";
pub const FG2: &str = "#A7B0B8";
pub const FG3: &str = "#7E8993";
pub const ACCENT: &str = "#FF7A3D";
pub const WARN: &str = "#E9C341";
pub const OK: &str = "#A3B84B";
pub const ERR: &str = "#D93A5B";
pub const LINE_SOFT: &str = "#14191E"; // table row borders
pub const GREY_50: &str = "#535A60"; // stats bar bottom
pub const GREY_60: &str = "#61686F"; // stats legend swatch

// palette.py TIER — expert tiers, slot lookups
pub const TIER: [&str; 4] = ["#C2CAD0", "#9A86E0", "#5E6A75", "#E9C341"];

// expert tiers (map stone fills / strokes), palette.py TIER_MAP_*
pub fn tier_fill(t: u64) -> &'static str {
    match t {
        0 => "#C2CAD0",
        1 => "#9A86E0",
        _ => "#12161A",
    }
}
pub fn tier_stroke(t: u64) -> Option<&'static str> {
    match t {
        2 | 3 => Some("#56616C"),
        _ => None,
    }
}

// console-kit.js HEAT stops (ember ramp)
const STOPS: [(f32, (u8, u8, u8)); 6] = [
    (0.00, (42, 51, 60)),
    (0.30, (90, 42, 30)),
    (0.48, (184, 64, 26)),
    (0.64, (242, 102, 43)),
    (0.82, (255, 181, 71)),
    (1.00, (255, 241, 214)),
];

pub fn heat_at(t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    let i = STOPS
        .iter()
        .position(|s| s.0 >= t)
        .unwrap_or(STOPS.len() - 1);
    let b = STOPS[i.min(STOPS.len() - 1)];
    let a = STOPS[i.saturating_sub(1)];
    let f = if b.0 == a.0 {
        0.0
    } else {
        (t - a.0) / (b.0 - a.0)
    };
    let mix = |ca: u8, cb: u8| (ca as f32 + (cb as f32 - ca as f32) * f) as u8;
    Color32::from_rgb(
        mix((a.1).0, (b.1).0),
        mix((a.1).1, (b.1).1),
        mix((a.1).2, (b.1).2),
    )
}
