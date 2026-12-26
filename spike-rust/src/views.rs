//! The four non-Hardware views, ported 1:1 from the product's panels.py:
//! RecentsPage (Requests), StatsPage (Stats), SlotsPage (Slots) and the
//! Server pill. Labels, formatters and colour constants are the product's;
//! the widgets are egui painters (VBars, StackedBar, HexCells, SlotStrip).
use crate::fmts as f;
use crate::model::{Data, Slot, SlotFig};
use crate::palette;
use egui::{Align, Align2, Color32, FontFamily, FontId, Layout, RichText};

fn c(s: &str) -> Color32 {
    palette::hex(s)
}

fn txt(s: &str, sz: f32, col: Color32) -> RichText {
    RichText::new(s.to_string()).size(sz).color(col)
}

fn mt(s: &str, sz: f32, col: Color32) -> RichText {
    RichText::new(s.to_string()).monospace().size(sz).color(col)
}

/// _h3 / _h4: mono 11 FG2, uppercased.
fn h3(ui: &mut egui::Ui, text: &str) {
    ui.label(
        RichText::new(text.to_uppercase())
            .monospace()
            .size(11.0)
            .color(c(palette::FG2)),
    );
}

/// A kv row: key left FG3 13, value right mono 13 FG, unit 12 FG3 after.
/// Like the product's _kv, the key ellipsizes when the value is long, so a
/// narrow column never lets the value collide with the key.
fn kv(ui: &mut egui::Ui, k: &str, v: &str, unit: Option<&str>) {
    ui.horizontal(|ui| {
        let gap = ui.spacing().item_spacing.x;
        let (v_w, u_w) = ui.ctx().fonts(|fonts| {
            let v_w = fonts
                .layout_no_wrap(v.to_string(), FontId::monospace(13.0), Color32::TRANSPARENT)
                .size()
                .x;
            let u_w = unit
                .map(|u| {
                    fonts
                        .layout_no_wrap(
                            u.to_string(),
                            FontId::proportional(12.0),
                            Color32::TRANSPARENT,
                        )
                        .size()
                        .x
                })
                .unwrap_or(0.0);
            (v_w, u_w)
        });
        let key_w = (ui.available_width() - v_w - u_w - 2.0 * gap).max(0.0);
        let key = ellipsize(ui, k, FontId::proportional(13.0), key_w);
        if !key.is_empty() {
            ui.label(txt(&key, 13.0, c(palette::FG3)));
        }
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            if let Some(u) = unit {
                ui.label(txt(u, 12.0, c(palette::FG3)));
            }
            ui.label(mt(v, 13.0, c(palette::FG)));
        });
    });
}

/// Truncate `text` to `max_w`, ending in "…"; empty when nothing fits
/// (the product's _kv drops the key entirely in that case).
fn ellipsize(ui: &egui::Ui, text: &str, font: FontId, max_w: f32) -> String {
    if max_w <= 0.0 || text.is_empty() {
        return String::new();
    }
    ui.ctx().fonts(|fonts| {
        if fonts
            .layout_no_wrap(text.to_string(), font.clone(), Color32::TRANSPARENT)
            .size()
            .x
            <= max_w
        {
            return text.to_string();
        }
        let mut out = String::new();
        for ch in text.chars() {
            let cand = format!("{out}{ch}\u{2026}");
            if fonts
                .layout_no_wrap(cand.clone(), font.clone(), Color32::TRANSPARENT)
                .size()
                .x
                > max_w
            {
                break;
            }
            out.push(ch);
        }
        if out.is_empty() {
            String::new()
        } else {
            format!("{out}\u{2026}")
        }
    })
}

/// The figure row: big mono number + small unit, hot = ACCENT.
fn fig_row(ui: &mut egui::Ui, main: &str, small: &str, hot: bool, size: f32) {
    ui.horizontal(|ui| {
        ui.label(
            RichText::new(main.to_string())
                .monospace()
                .size(size)
                .color(if hot {
                    c(palette::ACCENT)
                } else {
                    c(palette::FG)
                }),
        );
        if !small.is_empty() {
            ui.label(txt(small, 12.0, c(palette::FG3)));
        }
    });
}

/// A LINE_SOFT rule at the current cursor, spanning the available width.
fn rule(ui: &mut egui::Ui) {
    let p = ui.cursor().min;
    ui.painter().add(egui::epaint::Shape::LineSegment {
        points: [
            egui::pos2(p.x, p.y),
            egui::pos2(p.x + ui.available_width(), p.y),
        ],
        stroke: egui::Stroke::new(1.0_f32, c(palette::LINE_SOFT)),
    });
}

/// VBars: stacked lo/hi bars; slot = W/len, w = max(1, slot*frac - gap);
/// every visible value at least 1 px.
fn vbars(
    ui: &mut egui::Ui,
    bars: &[(f64, f64)],
    lo: Color32,
    hi: Option<Color32>,
    h: f32,
    frac: f32,
    gap: f32,
    vmax: f64,
) {
    let (rect, _) =
        ui.allocate_exact_size(egui::vec2(ui.available_width(), h), egui::Sense::hover());
    if bars.is_empty() || vmax <= 0.0 {
        return;
    }
    let slot = rect.width() / bars.len() as f32;
    let w = (slot * frac - gap).max(1.0);
    for (i, (l, hv)) in bars.iter().enumerate() {
        let x = rect.min.x + i as f32 * slot + (slot - w) / 2.0;
        let lh = if *l > 0.0 {
            (*l / vmax * rect.height() as f64).max(1.0) as f32
        } else {
            0.0
        };
        let hh = if *hv > 0.0 {
            (*hv / vmax * rect.height() as f64).max(1.0) as f32
        } else {
            0.0
        };
        if lh > 0.0 {
            ui.painter().add(egui::epaint::RectShape::new(
                egui::Rect::from_min_size(egui::pos2(x, rect.max.y - lh), egui::vec2(w, lh)),
                egui::Rounding::ZERO,
                lo,
                egui::Stroke::NONE,
            ));
        }
        if hh > 0.0 {
            if let Some(hcol) = hi {
                ui.painter().add(egui::epaint::RectShape::new(
                    egui::Rect::from_min_size(
                        egui::pos2(x, rect.max.y - lh - hh),
                        egui::vec2(w, hh),
                    ),
                    egui::Rounding::ZERO,
                    hcol,
                    egui::Stroke::NONE,
                ));
            }
        }
    }
}

/// StackedBar: BASALT_800 trough + segments filtered > 0.
fn stacked(ui: &mut egui::Ui, parts: &[(Color32, f64)], h: f32, total: f64) {
    let (rect, _) =
        ui.allocate_exact_size(egui::vec2(ui.available_width(), h), egui::Sense::hover());
    ui.painter().add(egui::epaint::RectShape::new(
        rect,
        egui::Rounding::ZERO,
        c(palette::BASALT_800),
        egui::Stroke::NONE,
    ));
    let t = total.max(1.0);
    let mut x = rect.min.x;
    for (col, v) in parts.iter().filter(|(_, v)| *v > 0.0) {
        let w = rect.width() * (*v / t) as f32;
        ui.painter().add(egui::epaint::RectShape::new(
            egui::Rect::from_min_size(egui::pos2(x, rect.min.y), egui::vec2(w, h)),
            egui::Rounding::ZERO,
            *col,
            egui::Stroke::NONE,
        ));
        x += w;
    }
}

/// _bar4: one FG2 segment on a BASALT_800 trough, height 4.
fn bar4(ui: &mut egui::Ui, frac: f64) {
    let (rect, _) =
        ui.allocate_exact_size(egui::vec2(ui.available_width(), 4.0), egui::Sense::hover());
    ui.painter().add(egui::epaint::RectShape::new(
        rect,
        egui::Rounding::ZERO,
        c(palette::BASALT_800),
        egui::Stroke::NONE,
    ));
    let fw = rect.width() * frac.clamp(0.0, 1.0) as f32;
    if fw > 0.0 {
        ui.painter().add(egui::epaint::RectShape::new(
            egui::Rect::from_min_size(rect.min, egui::vec2(fw, 4.0)),
            egui::Rounding::ZERO,
            c(palette::FG2),
            egui::Stroke::NONE,
        ));
    }
}

/// HexCells: 15x4 pointy-top hexes, one per 1/60 of the weight, bottom
/// aligned, odd rows offset; the first tier absorbs the rounding remainder.
fn hex_cells(ui: &mut egui::Ui, parts: &[(Color32, f64)], h: f32) {
    let (rect, _) =
        ui.allocate_exact_size(egui::vec2(ui.available_width(), h), egui::Sense::hover());
    let cols: Vec<Color32> = {
        let n = 60usize;
        let tot: f64 = parts.iter().map(|(_, w)| *w).sum::<f64>().max(1.0);
        let mut k: Vec<usize> = parts
            .iter()
            .map(|(_, w)| (w / tot * n as f64 + 0.5).floor() as usize)
            .collect();
        let sum: i64 = k.iter().map(|&x| x as i64).sum();
        if !k.is_empty() && sum != n as i64 {
            k[0] = ((k[0] as i64) + (n as i64 - sum)).max(0) as usize;
        }
        let mut v = Vec::new();
        for (p, ki) in parts.iter().zip(k.iter()) {
            v.extend(std::iter::repeat(p.0).take(*ki));
        }
        v
    };
    if cols.is_empty() {
        return;
    }
    let w = 10.0_f32;
    let hh = w * 1.1547;
    let sx = w + 1.6;
    let sy = hh * 0.75 + 1.4;
    let vb_w = 15.0 * sx + sx / 2.0;
    let vb_h = 3.0 * sy + hh;
    let s = (rect.width() / vb_w).min(rect.height() / vb_h);
    let dy = rect.max.y - vb_h * s;
    for (i, col) in cols.iter().enumerate() {
        let ri = i / 15;
        let ci = i % 15;
        let cx =
            rect.min.x + (w / 2.0 + ci as f32 * sx + if ri % 2 == 1 { sx / 2.0 } else { 0.0 }) * s;
        let cy = dy + (hh / 2.0 + ri as f32 * sy) * s;
        let rad = hh / 2.0 * s;
        let mut pts: Vec<egui::Pos2> = Vec::with_capacity(6);
        for q in 0..6 {
            let a = std::f32::consts::PI / 3.0 * q as f32 - std::f32::consts::FRAC_PI_2;
            pts.push(egui::pos2(cx + a.cos() * rad, cy + a.sin() * rad));
        }
        ui.painter().add(egui::epaint::Shape::convex_polygon(
            pts,
            *col,
            egui::Stroke::NONE,
        ));
    }
}

/// A table with LINE_SOFT top borders per row. Columns are content-sized and
/// packed left like the product's Gtk.Grid; right-aligned cells align within
/// their own column, not against the row edge.
fn table(ui: &mut egui::Ui, _id: &str, cols: &[(&str, bool)], rows: &[Vec<(String, Color32)>]) {
    let x0 = ui.cursor().min.x;
    let w = ui.available_width();
    let col_gap = 12.0;
    let row_gap = 6.0;
    // Gtk.Grid sizes each column to its widest content: header or any cell.
    let widths: Vec<f32> = ui.ctx().fonts(|fonts| {
        cols.iter()
            .enumerate()
            .map(|(j, (t, _))| {
                let mut cw = fonts
                    .layout_no_wrap(
                        t.to_string(),
                        FontId::proportional(12.0),
                        Color32::TRANSPARENT,
                    )
                    .size()
                    .x;
                for row in rows {
                    if let Some((cell, _)) = row.get(j) {
                        cw = cw.max(
                            fonts
                                .layout_no_wrap(
                                    cell.clone(),
                                    FontId::monospace(13.0),
                                    Color32::TRANSPARENT,
                                )
                                .size()
                                .x,
                        );
                    }
                }
                cw
            })
            .collect()
    });
    let mut col_x: Vec<f32> = Vec::with_capacity(cols.len());
    let mut cx = x0;
    for &cw in &widths {
        col_x.push(cx);
        cx += cw + col_gap;
    }
    let mut y = ui.cursor().min.y;
    let painter = ui.painter();
    // header row
    let mut hh = 0.0_f32;
    for (j, (t, right)) in cols.iter().enumerate() {
        let galley = ui.ctx().fonts(|fonts| {
            fonts.layout_no_wrap(t.to_string(), FontId::proportional(12.0), c(palette::FG3))
        });
        hh = hh.max(galley.size().y);
        let gx = if *right {
            col_x[j] + widths[j] - galley.size().x
        } else {
            col_x[j]
        };
        painter.galley(egui::pos2(gx, y), galley, Color32::TRANSPARENT);
    }
    y += hh + row_gap;
    // data rows, each with its LINE_SOFT top border
    for row in rows {
        painter.add(egui::epaint::Shape::LineSegment {
            points: [egui::pos2(x0, y), egui::pos2(x0 + w, y)],
            stroke: egui::Stroke::new(1.0_f32, c(palette::LINE_SOFT)),
        });
        let mut rh = 0.0_f32;
        for (j, (cell, col)) in row.iter().enumerate() {
            let galley = ui
                .ctx()
                .fonts(|fonts| fonts.layout_no_wrap(cell.clone(), FontId::monospace(13.0), *col));
            rh = rh.max(galley.size().y);
            let gx = if cols[j].1 {
                col_x[j] + widths[j] - galley.size().x
            } else {
                col_x[j]
            };
            painter.galley(egui::pos2(gx, y), galley, Color32::TRANSPARENT);
        }
        y += rh + row_gap;
    }
    // reserve the painted band so following content flows below it
    let h = (y - ui.cursor().min.y).max(0.0);
    ui.allocate_exact_size(egui::vec2(w, h), egui::Sense::hover());
}

// ---------------------------------------------------------------- Requests

/// _accept: js_round(acc/off*100), needs offered > 20.
fn acc_of(o: Option<f64>, a: Option<f64>) -> Option<f64> {
    match (o, a) {
        (Some(o), Some(a)) if o > 20.0 => Some(f::pct_of(a, o)),
        _ => None,
    }
}

fn read_of(r: &crate::model::Req) -> f64 {
    r.prompt_tokens.unwrap_or(0.0) - r.reused.unwrap_or(0.0)
}

fn real_read(r: &crate::model::Req) -> bool {
    r.prompt_ms
        .map_or(false, |ms| ms > 0.0 && read_of(r) >= 512.0)
}

fn read_rate(r: &crate::model::Req) -> f64 {
    read_of(r) / (r.prompt_ms.unwrap_or(0.0) / 1000.0)
}

pub fn requests(ui: &mut egui::Ui, d: &Data, recent: usize, now: f64) {
    ui.vertical(|ui| {
        ui.spacing_mut().item_spacing.y = 10.0;
        // --- queue ---
        h3(ui, "Queue");
        let q = &d.live.queue;
        let n = d.live.queued.max(q.len() as f64);
        if n == 0.0 && q.is_empty() {
            ui.label(txt(
                "Queue empty · no request is waiting",
                12.0,
                c(palette::FG3),
            ));
        } else {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 24.0;
                ui.label(mt(
                    &format!("{} prompt waiting", f::fmt0(Some(n))),
                    12.0,
                    c(palette::FG2),
                ));
                let toks: f64 = q.iter().filter_map(|x| x.prompt_tokens).sum();
                ui.label(mt(
                    &format!("{} tok to read", f::fmt0(Some(toks))),
                    12.0,
                    c(palette::FG2),
                ));
            });
            let rows: Vec<Vec<(String, Color32)>> = q
                .iter()
                .map(|x| {
                    vec![
                        (
                            if x.api.is_empty() {
                                "-".to_string()
                            } else {
                                f::api_name(&x.api)
                            },
                            c(palette::FG),
                        ),
                        (f::fmt0(x.prompt_tokens), c(palette::FG)),
                        (f::mss(x.waited_s.unwrap_or(0.0)), c(palette::FG)),
                    ]
                })
                .collect();
            table(
                ui,
                "queue",
                &[("API", false), ("Prompt tok", true), ("Waiting", true)],
                &rows,
            );
        }
        // --- recent requests ---
        h3(ui, "Recent requests");
        let multi = d.live.slots_total > 1.0;
        let many = d.live.models.is_some();
        let has_draft = d
            .reqs
            .iter()
            .any(|r| r.drafts_offered.is_some() || r.draft_len.is_some());
        let has_hit = d.reqs.iter().any(|r| r.hit_rate.is_some());
        let dim = c(palette::FG3);
        let mut cols: Vec<(&str, bool)> = vec![("Time", false), ("ID", false)];
        if many {
            cols.push(("Model", false));
        }
        if multi {
            cols.push(("Slot", false));
        }
        cols.push(("Endpoint", false));
        cols.extend_from_slice(&[
            ("Duration", true),
            ("Prompt", true),
            ("Cache", true),
            ("Prefill", true),
            ("TTFT", true),
            ("Output", true),
            ("Rate", true),
        ]);
        if has_draft {
            cols.push(("Draft", true));
        }
        if has_hit {
            cols.push(("Experts", true));
        }
        let mut rows: Vec<Vec<(String, Color32)>> = Vec::new();
        // running rows first, painted in ACCENT (the product's bp-live row)
        let busy = d.live.state == "reading" || d.live.state == "generating";
        struct Run<'a> {
            elapsed: Option<f64>,
            model: &'a str,
            generated: Option<f64>,
            tok_s: Option<f64>,
        }
        let runs: Vec<Run> = if many {
            d.live
                .models
                .as_ref()
                .map(|ms| {
                    ms.iter()
                        .filter(|x| x.state == "reading" || x.state == "generating")
                        .map(|x| Run {
                            elapsed: x.elapsed_s,
                            model: &x.model,
                            generated: x.generated,
                            tok_s: x.tok_s,
                        })
                        .collect()
                })
                .unwrap_or_default()
        } else if !multi && busy {
            vec![Run {
                elapsed: d.live.elapsed_s,
                model: "",
                generated: d.live.generated,
                tok_s: d.live.tok_s,
            }]
        } else {
            vec![]
        };
        let ac = c(palette::ACCENT);
        for r in &runs {
            let mut row = vec![
                (
                    r.elapsed
                        .map(|e| f::clock(now - e))
                        .unwrap_or_else(|| "-".to_string()),
                    ac,
                ),
                ("Running".to_string(), ac),
            ];
            if many {
                row.push((
                    if r.model.is_empty() {
                        "-".to_string()
                    } else {
                        r.model.to_string()
                    },
                    dim,
                ));
            }
            if multi {
                row.push(("-".to_string(), dim));
            }
            row.push(("-".to_string(), ac));
            row.push((f::secs(r.elapsed), ac));
            row.extend_from_slice(&[
                ("-".to_string(), ac),
                ("-".to_string(), ac),
                ("-".to_string(), ac),
                ("-".to_string(), ac),
            ]);
            row.push((f::tok(r.generated), ac));
            row.push((
                r.tok_s
                    .map(|v| format!("{:.1}", v))
                    .unwrap_or_else(|| "-".to_string()),
                ac,
            ));
            if has_draft {
                row.push(("-".to_string(), ac));
            }
            if has_hit {
                row.push(("-".to_string(), ac));
            }
            rows.push(row);
        }
        // finished rows, newest first
        for r in d.reqs.iter().take(recent) {
            let odd = !r.finish.is_empty() && r.finish != "stop";
            let id_col = if odd {
                format!("{} · {}", r.id, r.finish)
            } else {
                r.id.clone()
            };
            let id_col_col = if r.finish == "error" {
                c(palette::ERR)
            } else if odd {
                c(palette::WARN)
            } else {
                c(palette::FG)
            };
            let mut row = vec![
                (f::clock(r.time.unwrap_or(0.0)), c(palette::FG)),
                (id_col, id_col_col),
            ];
            if many {
                row.push((
                    if r.model.is_empty() {
                        "-".to_string()
                    } else {
                        r.model.clone()
                    },
                    dim,
                ));
            }
            if multi {
                row.push((
                    match r.slot {
                        Some(s) => format!("s{}", s + 1),
                        None => "-".to_string(),
                    },
                    dim,
                ));
            }
            row.push((f::ep(&r.path), c(palette::FG)));
            row.push((f::secs(r.duration_s), c(palette::FG)));
            let pt = r.prompt_tokens;
            row.push((
                if pt.unwrap_or(0.0) > 0.0 {
                    f::tok(pt)
                } else {
                    "-".to_string()
                },
                c(palette::FG),
            ));
            let cache = match (pt, r.reused) {
                (Some(p), Some(u)) if p > 0.0 => format!("{}%", f::pct_of(u, p)),
                _ => "-".to_string(),
            };
            row.push((cache, c(palette::FG)));
            let read = if real_read(r) {
                f::tok(Some(read_rate(r)))
            } else {
                "-".to_string()
            };
            row.push((read, c(palette::FG)));
            row.push((f::secs(r.ttft_s), c(palette::FG)));
            row.push((f::tok(r.output_tokens), c(palette::FG)));
            row.push((
                r.decode_tok_s
                    .map(|v| format!("{:.1}", v))
                    .unwrap_or_else(|| "-".to_string()),
                c(palette::FG),
            ));
            if has_draft {
                row.push((
                    acc_of(r.drafts_offered, r.drafts_accepted)
                        .map(|v| format!("{}%", v))
                        .unwrap_or_else(|| "-".to_string()),
                    c(palette::FG),
                ));
            }
            if has_hit {
                row.push((
                    r.hit_rate
                        .map(|v| format!("{:.1}%", v * 100.0))
                        .unwrap_or_else(|| "-".to_string()),
                    c(palette::FG),
                ));
            }
            rows.push(row);
        }
        if rows.is_empty() {
            ui.label(txt("No requests yet", 12.0, c(palette::FG3)));
        } else {
            table(ui, "reqs", &cols, &rows);
        }
    });
}

// -------------------------------------------------------------------- Stats

pub fn stats(ui: &mut egui::Ui, d: &Data) {
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 40.0;
        let sp = 40.0;
        let chart_w = (ui.available_width() - 230.0 - 180.0 - 2.0 * sp).max(240.0);
        // --- chart column ---
        ui.vertical(|ui| {
            ui.set_width(chart_w);
            let bars: Vec<(f64, f64)> = d
                .reqs
                .iter()
                .take(24)
                .map(|r| {
                    let p = r.prompt_tokens.unwrap_or(0.0);
                    let cached = r.reused.unwrap_or(0.0).clamp(0.0, p);
                    (p - cached, r.output_tokens.unwrap_or(0.0))
                })
                .rev()
                .collect();
            ui.horizontal(|ui| {
                h3(ui, "Tokens per request");
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if !bars.is_empty() {
                        ui.label(txt(&format!("Last {}", bars.len()), 12.0, c(palette::FG3)));
                    }
                });
            });
            if bars.is_empty() {
                ui.label(txt("No requests yet", 12.0, c(palette::FG3)));
            } else {
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 14.0;
                    let sw = |ui: &mut egui::Ui, col: Color32| {
                        let p = ui.cursor().min + egui::vec2(0.0, 4.0);
                        ui.painter().add(egui::epaint::RectShape::new(
                            egui::Rect::from_min_size(p, egui::vec2(8.0, 8.0)),
                            egui::Rounding::same(2.0),
                            col,
                            egui::Stroke::NONE,
                        ));
                        ui.add_space(14.0);
                    };
                    sw(ui, c(palette::GREY_60));
                    ui.label(txt("Prompt read", 12.0, c(palette::FG3)));
                    ui.add_space(6.0);
                    sw(ui, c(palette::ACCENT));
                    ui.label(txt("Generated", 12.0, c(palette::FG3)));
                });
                let top = f::nice(bars.iter().map(|(p, g)| p + g).fold(1.0_f64, f64::max) / 1.15);
                ui.add_space(14.0);
                let avail = ui.available_width();
                let tw = 48.0_f32;
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 8.0;
                    ui.vertical(|ui| {
                        ui.set_width(avail - tw - 8.0);
                        vbars(
                            ui,
                            &bars,
                            c(palette::GREY_50),
                            Some(c(palette::ACCENT)),
                            72.0,
                            0.62,
                            2.0,
                            top,
                        );
                    });
                    let (trect, _) =
                        ui.allocate_exact_size(egui::vec2(tw, 72.0), egui::Sense::hover());
                    let mono12 = FontId::new(12.0, FontFamily::Monospace);
                    let fg3 = c(palette::FG3);
                    ui.painter().text(
                        egui::pos2(trect.max.x, trect.min.y),
                        Align2::RIGHT_TOP,
                        f::kc(top),
                        mono12.clone(),
                        fg3,
                    );
                    ui.painter().text(
                        egui::pos2(trect.max.x, trect.center().y),
                        Align2::RIGHT_CENTER,
                        f::kc(top / 2.0),
                        mono12.clone(),
                        fg3,
                    );
                    ui.painter().text(
                        egui::pos2(trect.max.x, trect.max.y),
                        Align2::RIGHT_BOTTOM,
                        "0",
                        mono12,
                        fg3,
                    );
                });
                ui.add_space(20.0);
                ui.horizontal(|ui| {
                    ui.label(txt("Oldest", 12.0, c(palette::FG3)));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(txt("Latest", 12.0, c(palette::FG3)));
                    });
                });
            }
        });
        // --- col 2: last request, best, conversation cache ---
        ui.vertical(|ui| {
            ui.set_width(230.0);
            let r = d.reqs.first();
            h3(ui, "Last request");
            match r {
                Some(r) => {
                    let pt = r.prompt_tokens;
                    let prompt = match (pt, r.prompt_ms) {
                        (Some(p), Some(ms)) if p > 0.0 => {
                            format!("{} tok in {:.2} s", f::fmt0(Some(p)), ms / 1000.0)
                        }
                        (Some(p), _) if p > 0.0 => format!("{} tok", f::fmt0(Some(p))),
                        _ => "-".to_string(),
                    };
                    kv(ui, "Prompt", &prompt, None);
                    let hit = match (pt, r.reused) {
                        (Some(p), Some(u)) if p > 0.0 => format!("{}%", f::pct_of(u, p)),
                        _ => "-".to_string(),
                    };
                    kv(ui, "Prefix cache hit", &hit, None);
                    kv(
                        ui,
                        "Decode",
                        &r.decode_tok_s
                            .map(|v| format!("{:.1} tok/s", v))
                            .unwrap_or_else(|| "-".to_string()),
                        None,
                    );
                }
                None => {
                    kv(ui, "Prompt", "-", None);
                    kv(ui, "Prefix cache hit", "-", None);
                    kv(ui, "Decode", "-", None);
                }
            }
            h3(ui, "Best since the server started");
            kv(
                ui,
                "Decode",
                &d.best_dec
                    .map(|v| format!("{} tok/s", f::fmt(Some(v), 1)))
                    .unwrap_or_else(|| "-".to_string()),
                None,
            );
            // best_read: the stored best, else the fastest real read
            let bp = match d.best_pre {
                Some(v) => Some(v),
                None => {
                    let top = d
                        .reqs
                        .iter()
                        .filter(|r| real_read(r))
                        .map(read_rate)
                        .fold(f64::NEG_INFINITY, f64::max);
                    if top > f64::NEG_INFINITY {
                        Some(top)
                    } else {
                        None
                    }
                }
            };
            kv(
                ui,
                "Prefill",
                &bp.map(|v| format!("{} tok/s", f::fmt0(Some(v))))
                    .unwrap_or_else(|| "-".to_string()),
                None,
            );
            // conversation cache, when the engine says so
            let up = !["unloaded", "asleep", "loading"].contains(&d.live.state.as_str());
            let conv = d.conv.as_ref();
            let has = conv.map(|c| up && c.parked > 0.0).unwrap_or(false);
            let refused = conv
                .map(|c| up && c.refused.map_or(false, |v| v > 0.0))
                .unwrap_or(false);
            if has || refused {
                h3(ui, "Conversation cache");
                if let Some(c) = conv {
                    if has {
                        kv(
                            ui,
                            "Cached",
                            &format!(
                                "{} chat cached · {} GiB",
                                c.parked as i64,
                                f::gib1(Some(c.bytes))
                            ),
                            None,
                        );
                    }
                    if has && c.evictions.is_some() {
                        kv(ui, "Evicted to make room", &f::fmt0(c.evictions), None);
                    }
                }
                if refused {
                    kv(
                        ui,
                        "Parking refused",
                        &f::fmt0(conv.and_then(|c| c.refused)),
                        None,
                    );
                }
                if let Some(c) = conv {
                    if has && c.restored.is_some() {
                        let v = match c.restored_ms {
                            Some(ms) => format!(
                                "{} tok in {} ms",
                                f::fmt0(c.restored),
                                f::js_round(ms) as i64
                            ),
                            None => format!("{} tok", f::fmt0(c.restored)),
                        };
                        kv(ui, "Last restore", &v, None);
                    }
                }
            }
        });
        // --- col 3: totals ---
        ui.vertical(|ui| {
            ui.set_width(180.0);
            h3(ui, "Totals");
            match &d.totals {
                None => kv(ui, "Requests served", "-", None),
                Some(t) => {
                    kv(ui, "Requests served", &f::fmt0(Some(t.requests)), None);
                    kv(ui, "Tokens written", &f::fmt0(Some(t.written)), None);
                    kv(ui, "Prompt tokens", &f::fmt0(Some(t.prompt)), None);
                    kv(ui, "Reused from cache", &f::fmt0(Some(t.reused)), None);
                    kv(ui, "Time reading", &f::dur(Some(t.prompt_ms)), None);
                    kv(ui, "Time generating", &f::dur(Some(t.decode_ms)), None);
                    let avg_dec = if t.decode_ms > 0.0 {
                        format!("{:.1} tok/s", t.written / (t.decode_ms / 1000.0))
                    } else {
                        "-".to_string()
                    };
                    kv(ui, "Average decode", &avg_dec, None);
                    let avg_read = if t.prompt_ms > 0.0 {
                        format!(
                            "{} tok/s",
                            f::fmt0(Some((t.prompt - t.reused) / (t.prompt_ms / 1000.0)))
                        )
                    } else {
                        "-".to_string()
                    };
                    kv(ui, "Average read", &avg_read, None);
                    kv(ui, "Counting since", &f::when(t.since), None);
                }
            }
        });
    });
}

// ------------------------------------------------------------------- Slots

#[derive(Clone, Copy, PartialEq)]
enum Size {
    Full,
    Half,
    Quarter,
}

fn fig_size(s: Size) -> f32 {
    match s {
        Size::Full => 64.0,
        Size::Half => 24.0,
        Size::Quarter => 13.0,
    }
}

/// _settled: an idle slot inherits its last request's figures.
struct Settled {
    prompt_tokens: Option<f64>,
    reused: Option<f64>,
    generated: Option<f64>,
    ttft_s: Option<f64>,
    output_tokens: Option<f64>,
    duration_s: Option<f64>,
    decode_tok_s: Option<f64>,
    prompt_ms: Option<f64>,
    path: String,
    draft_len: Option<f64>,
    drafts_offered: Option<f64>,
    drafts_accepted: Option<f64>,
}

fn settled(d: &Data, id: i64) -> Option<Settled> {
    let r = d
        .reqs
        .iter()
        .find(|r| r.slot == Some(id) || (r.slot.is_none() && id == 0))?;
    Some(Settled {
        prompt_tokens: r.prompt_tokens,
        reused: r.reused,
        generated: r.output_tokens,
        ttft_s: r.ttft_s,
        output_tokens: r.output_tokens,
        duration_s: r.duration_s,
        decode_tok_s: r.decode_tok_s,
        prompt_ms: r.prompt_ms,
        path: r.path.clone(),
        draft_len: r.draft_len,
        drafts_offered: r.drafts_offered,
        drafts_accepted: r.drafts_accepted,
    })
}

fn slot_card(
    ui: &mut egui::Ui,
    d: &Data,
    s: &Slot,
    fg: Option<&SlotFig>,
    ser: &[Option<f64>],
    mx: f64,
    size: Size,
    now: f64,
) {
    let run = s.processing;
    let st = settled(d, s.id);
    // a running slot's figures are its own; an idle slot's come from its
    // last request
    let (pt, reused, gen, ttft, last_dec, last_path, last_pms) = match (&st, run) {
        (Some(st), false) => (
            st.prompt_tokens,
            st.reused,
            st.generated,
            st.ttft_s,
            st.decode_tok_s,
            st.path.clone(),
            st.prompt_ms,
        ),
        _ => (
            s.prompt_tokens,
            s.reused,
            s.generated,
            s.ttft_s,
            None,
            s.path.clone(),
            s.prompt_ms,
        ),
    };
    // figure keys the server omits this tick keep their last value
    let draft_len = s
        .draft_len
        .or_else(|| fg.and_then(|x| x.draft_len))
        .or_else(|| st.as_ref().and_then(|x| x.draft_len));
    let drafts_offered = s
        .drafts_offered
        .or_else(|| fg.and_then(|x| x.drafts_offered))
        .or_else(|| st.as_ref().and_then(|x| x.drafts_offered));
    let drafts_accepted = s
        .drafts_accepted
        .or_else(|| fg.and_then(|x| x.drafts_accepted))
        .or_else(|| st.as_ref().and_then(|x| x.drafts_accepted));
    let hit = s.hit.clone().or_else(|| fg.and_then(|x| x.hit.clone()));
    let accept_pos = if s.accept_pos.is_empty() {
        fg.map(|x| x.accept_pos.clone()).unwrap_or_default()
    } else {
        s.accept_pos.clone()
    };
    // head: Slot N · api · endpoint, over a LINE_SOFT rule
    ui.horizontal(|ui| {
        ui.label(mt(&format!("Slot {}", s.id + 1), 14.0, c(palette::FG)));
        ui.label(txt("·", 12.0, c(palette::FG3)));
        let api_s = f::api_name(&s.api);
        let word = if !run {
            "Idle"
        } else if s.state == "prefill" {
            "Reading"
        } else {
            "Decoding"
        };
        let api = if s.api.is_empty() {
            word
        } else {
            api_s.as_str()
        };
        ui.label(txt(
            api,
            12.0,
            if run {
                c(palette::ACCENT)
            } else {
                c(palette::FG3)
            },
        ));
        let where_ = if run { &s.path } else { &last_path };
        if !where_.is_empty() {
            ui.label(txt("·", 12.0, c(palette::FG3)));
            ui.label(txt(&f::ep(where_), 12.0, c(palette::FG3)));
        }
    });
    rule(ui);
    ui.add_space(10.0);
    // the four sections, homogeneous columns
    let gap = if size == Size::Full { 36.0 } else { 20.0 };
    let sec_w = (ui.available_width() - 3.0 * gap) / 4.0;
    let kv_n = if size == Size::Quarter { 2 } else { 4 };
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = gap;
        // --- 1: current / last request ---
        ui.vertical(|ui| {
            ui.set_width(sec_w);
            h3(
                ui,
                if run {
                    "Current request"
                } else {
                    "Last request"
                },
            );
            let fig = if run && s.state == "prefill" {
                match (s.prefill_done, pt) {
                    (Some(pd), Some(p)) if p > 0.0 => {
                        format!("{}%", f::js_round((pd / p * 100.0).min(100.0)) as i64)
                    }
                    _ => "-".to_string(),
                }
            } else {
                let rate = if run {
                    s.tok_s
                } else {
                    match last_dec {
                        Some(v) => Some(v),
                        None => st.as_ref().and_then(|_| {
                            let nums: Vec<f64> = ser.iter().filter_map(|x| *x).collect();
                            f::busy_stats(&nums).map(|x| x.2)
                        }),
                    }
                };
                rate.map(|v| f::fmt(Some(v), 1))
                    .unwrap_or_else(|| "-".to_string())
            };
            let unit = if run && s.state == "prefill" {
                "read"
            } else {
                "tok/s"
            };
            fig_row(ui, &fig, unit, run, fig_size(size));
            let mut kvs: Vec<(String, String, Option<String>)> = Vec::new();
            let (out_v, out_u) = if run {
                match s.max_tokens {
                    Some(mx2) => (
                        f::fmt0(s.generated),
                        Some(format!("/ {}", f::lim(Some(mx2)))),
                    ),
                    None => (f::fmt0(s.generated), None),
                }
            } else {
                match st.as_ref().and_then(|x| x.output_tokens) {
                    Some(v) => (f::fmt0(Some(v)), Some("tok".to_string())),
                    None => ("-".to_string(), None),
                }
            };
            kvs.push(("Output".into(), out_v, out_u));
            kvs.push(if pt.unwrap_or(0.0) > 0.0 {
                ("Prompt".into(), f::fmt0(pt), Some("tok".to_string()))
            } else {
                ("Prompt".into(), "-".to_string(), None)
            });
            kvs.push(("TTFT".into(), f::secs(ttft), None));
            if run {
                if let Some(started) = s.started {
                    kvs.push((
                        "Elapsed".into(),
                        f::dur(Some((now - started) * 1000.0)),
                        None,
                    ));
                }
            } else {
                kvs.push((
                    "Duration".into(),
                    f::secs(st.as_ref().and_then(|x| x.duration_s)),
                    None,
                ));
            }
            for (k, v, u) in kvs.iter().take(kv_n) {
                kv(ui, k, &v, u.as_deref());
            }
        });
        // --- 2: context ---
        ui.vertical(|ui| {
            ui.set_width(sec_w);
            h3(ui, "Context");
            let prompt = pt.unwrap_or(0.0);
            let cached = reused.unwrap_or(0.0).clamp(0.0, prompt);
            let read = prompt - cached;
            let gen_v = gen.unwrap_or(0.0);
            let n = s.n_ctx.unwrap_or(1.0);
            let used = s.ctx_used.unwrap_or(0.0);
            let known = cached + read + gen_v;
            let k = if known > 0.0 {
                (used / known).min(1.0)
            } else {
                0.0
            };
            let other = (used - known * k).max(0.0);
            fig_row(
                ui,
                &f::kc(used),
                &format!(" / {} · {}%", f::kc(n), f::pct_of(used, n)),
                false,
                13.0,
            );
            ui.add_space(4.0);
            stacked(
                ui,
                &[
                    (c(palette::FG2), cached * k),
                    (c(palette::FG3), read * k + other),
                    (c(palette::ACCENT), gen_v * k),
                ],
                6.0,
                n,
            );
            ui.add_space(4.0);
            let cache_hit = match (prompt, reused) {
                (p, Some(u)) if p > 0.0 => format!("{}%", f::pct_of(u, p)),
                _ => "-".to_string(),
            };
            let mut kvs: Vec<(String, String, Option<String>)> = vec![
                ("Cache hit".into(), cache_hit, None),
                ("Cached prefix".into(), f::kc(f::js_round(cached)), None),
                ("Prompt read".into(), f::kc(f::js_round(read + other)), None),
            ];
            let read_ms = if run { s.prompt_ms } else { last_pms };
            if let Some(ms) = read_ms {
                kvs.push(("Read time".into(), format!("{:.2} s", ms / 1000.0), None));
            }
            for (k, v, u) in kvs.iter().take(kv_n) {
                kv(ui, k, &v, u.as_deref());
            }
        });
        // --- 3: drafting ---
        ui.vertical(|ui| {
            ui.set_width(sec_w);
            h3(ui, "Drafting");
            let acc = acc_of(drafts_offered, drafts_accepted);
            fig_row(
                ui,
                &acc.map(|v| format!("{}%", v))
                    .unwrap_or_else(|| "-".to_string()),
                "accepted",
                false,
                13.0,
            );
            if !accept_pos.is_empty() {
                let vals: Vec<(f64, f64)> =
                    accept_pos.iter().map(|v| (v.unwrap_or(0.0), 0.0)).collect();
                vbars(
                    ui,
                    &vals,
                    c(palette::FG3),
                    None,
                    if size == Size::Quarter { 6.0 } else { 36.0 },
                    1.0,
                    4.0,
                    1.0,
                );
            }
            let mut kvs: Vec<(String, String, Option<String>)> = Vec::new();
            kvs.push((
                "Avg window".into(),
                draft_len
                    .map(|v| format!("{:.1}", v))
                    .unwrap_or_else(|| "-".into()),
                None,
            ));
            let drafts_kv = match drafts_offered {
                Some(off) => (
                    f::fmt0(drafts_accepted),
                    Some(format!("/ {}", f::fmt0(Some(off)))),
                ),
                None => ("-".to_string(), None),
            };
            kvs.push(("Drafts".into(), drafts_kv.0, drafts_kv.1));
            kvs.push((
                "Tokens / step".into(),
                match (draft_len, acc) {
                    (Some(dl), Some(a)) => format!("{:.2}", 1.0 + dl * a / 100.0),
                    _ => "-".into(),
                },
                None,
            ));
            kvs.push((
                "Rejected".into(),
                match (drafts_offered, drafts_accepted) {
                    (Some(off), Some(a)) => f::fmt0(Some(off - a)),
                    _ => "-".into(),
                },
                None,
            ));
            for (k, v, u) in kvs.iter().take(kv_n) {
                kv(ui, k, &v, u.as_deref());
            }
        });
        // --- 4: expert lookups ---
        ui.vertical(|ui| {
            ui.set_width(sec_w);
            h3(ui, "Expert lookups");
            match &hit {
                Some(h) => {
                    fig_row(
                        ui,
                        &format!("{:.1}%", h.vram.unwrap_or(0.0) * 100.0),
                        "in VRAM",
                        false,
                        13.0,
                    );
                    let tiers = [
                        (c(palette::TIER[0]), h.vram.unwrap_or(0.0)),
                        (c(palette::TIER[1]), h.peer.unwrap_or(0.0)),
                        (c(palette::TIER[2]), h.cpu.unwrap_or(0.0)),
                    ];
                    if size == Size::Quarter {
                        stacked(ui, &tiers, 6.0, 1.0);
                    } else {
                        hex_cells(ui, &tiers, 36.0);
                    }
                    let per = |v: Option<f64>| -> (String, Option<String>) {
                        match v {
                            Some(v) => (f::big(v), Some("/ s".into())),
                            None => ("-".into(), None),
                        }
                    };
                    let mut kvs: Vec<(String, String, Option<String>)> = Vec::new();
                    if h.peer.is_some() {
                        kvs.push((
                            "Peer card".into(),
                            format!("{:.1}%", h.peer.unwrap_or(0.0) * 100.0),
                            None,
                        ));
                    }
                    let (v, u) = per(h.lookups_s);
                    kvs.push(("Lookups".into(), v, u));
                    if h.peer.is_some() {
                        let (v, u) = per(h.peer_s);
                        kvs.push(("Over PCIe".into(), v, u));
                    }
                    let (v, u) = per(h.ram_s);
                    kvs.push(("From RAM".into(), v, u));
                    for (k, v, u) in kvs.iter().take(kv_n) {
                        kv(ui, k, &v, u.as_deref());
                    }
                }
                None => {
                    fig_row(ui, "-", "", false, 13.0);
                }
            }
        });
    });
    // SlotStrip: not on quarter cards
    if size != Size::Quarter {
        ui.add_space(10.0);
        strip(ui, ser, &s.accept_hist, mx, run);
    }
}

/// SlotStrip: header + decode line with accept ticks beneath; the line is
/// ACCENT while the slot runs, FG3 when idle; None breaks it. The chart
/// fills the 44 px widget below the header line.
fn strip(ui: &mut egui::Ui, ser: &[Option<f64>], hist: &[Option<f64>], vmax: f64, run: bool) {
    ui.horizontal(|ui| {
        ui.label(txt(
            &format!("Decode · last 60 s · {} max", f::tick(vmax)),
            12.0,
            c(palette::FG3),
        ));
        // the product packs both head labels left, adjacent — no right anchor
        // accepts ≤ 0 read as absent, like the product's feed
        let nums: Vec<f64> = hist
            .iter()
            .filter_map(|x| match x {
                Some(v) if *v > 0.0 => Some(*v),
                _ => None,
            })
            .collect();
        if let Some(st) = f::stats(&nums) {
            ui.label(txt(
                &format!("{:.2} tok / window", st.2),
                12.0,
                c(palette::FG3),
            ));
        }
    });
    if vmax <= 0.0 || ser.len() < 2 {
        return;
    }
    let (rect, _) =
        ui.allocate_exact_size(egui::vec2(ui.available_width(), 27.0), egui::Sense::hover());
    ui.painter().add(egui::epaint::Shape::LineSegment {
        points: [
            egui::pos2(rect.min.x, rect.max.y),
            egui::pos2(rect.max.x, rect.max.y),
        ],
        stroke: egui::Stroke::new(1.0_f32, c(palette::LINE)),
    });
    let n = (ser.len() - 1).max(1) as f32;
    let x_at = |i: usize| rect.min.x + i as f32 / n * rect.width();
    let amax = hist
        .iter()
        .filter_map(|x| match x {
            Some(v) if *v > 0.0 => Some(*v),
            _ => None,
        })
        .fold(1.0_f64, f64::max);
    for (i, x) in hist.iter().enumerate() {
        if let Some(v) = *x {
            if v > 0.0 {
                let th = (v / amax * 22.0 / 100.0 * rect.height() as f64) as f32;
                let xi = x_at(i.min(ser.len() - 1));
                ui.painter().add(egui::epaint::Shape::LineSegment {
                    points: [egui::pos2(xi, rect.max.y), egui::pos2(xi, rect.max.y - th)],
                    stroke: egui::Stroke::new(1.0_f32, c(palette::BASALT_500)),
                });
            }
        }
    }
    let col = if run {
        c(palette::ACCENT)
    } else {
        c(palette::FG3)
    };
    let mut runs: Vec<Vec<egui::Pos2>> = Vec::new();
    let mut run_pts: Vec<egui::Pos2> = Vec::new();
    for (i, v) in ser.iter().enumerate() {
        match v {
            Some(v) => {
                let yy = (100.0 - 6.0 - (v.min(vmax) / vmax * 90.0)) / 100.0 * rect.height() as f64;
                run_pts.push(egui::pos2(x_at(i), rect.min.y + yy as f32));
            }
            None => {
                if run_pts.len() >= 2 {
                    runs.push(std::mem::take(&mut run_pts));
                }
            }
        }
    }
    if run_pts.len() >= 2 {
        runs.push(run_pts);
    }
    for pts in runs {
        ui.painter().add(egui::epaint::PathShape {
            points: pts,
            closed: false,
            fill: Color32::TRANSPARENT,
            stroke: egui::Stroke::new(1.4_f32, col),
        });
    }
}

pub fn slots(
    ui: &mut egui::Ui,
    d: &Data,
    figs: &std::collections::HashMap<i64, SlotFig>,
    now: f64,
) {
    let total = d.live.slots_total;
    let all = &d.slots;
    if all.is_empty() {
        // slots down: up to 4 idle cards, head + last request + context
        let n = total.max(1.0).min(4.0) as usize;
        let gap = 32.0_f32;
        let cell_w = (ui.available_width() - (n - 1) as f32 * gap) / n as f32;
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = gap;
            for k in 0..n {
                ui.vertical(|ui| {
                    ui.set_width(cell_w);
                    ui.label(mt(&format!("Slot {}", k + 1), 14.0, c(palette::FG)));
                    ui.add_space(10.0);
                    h3(ui, "Last request");
                    fig_row(ui, "-", "tok/s", false, 24.0);
                    h3(ui, "Context");
                    fig_row(ui, "-", "", false, 13.0);
                    stacked(ui, &[], 12.0, 1.0);
                });
            }
        });
        return;
    }
    let series_of = |id: i64| -> Vec<Option<f64>> {
        d.slot_tok
            .get(id as usize)
            .cloned()
            .unwrap_or_else(|| f::tail60_opt(&[]))
    };
    let shown: Vec<&Slot> = if total <= 4.0 {
        all.iter().collect()
    } else {
        all.iter()
            .filter(|s| {
                s.processing || series_of(s.id).iter().any(|v| v.map_or(false, |x| x > 0.0))
            })
            .collect()
    };
    if shown.is_empty() {
        ui.horizontal(|ui| {
            ui.label(
                RichText::new("No slots in use")
                    .size(14.0)
                    .color(c(palette::FG))
                    .strong(),
            );
            ui.label(txt(
                &format!(
                    " {} slots available. Busy and recent ones are listed here.",
                    total as i64
                ),
                14.0,
                c(palette::FG3),
            ));
        });
        return;
    }
    if shown.len() > 4 {
        dense(ui, d, shown, figs);
        return;
    }
    // card axis: running tok_s, idle last decode, every series number
    let mut axis: Vec<f64> = vec![20.0];
    for s in shown.iter() {
        let ser = series_of(s.id);
        if s.processing {
            if let Some(v) = s.tok_s {
                axis.push(v);
            }
        } else if let Some(st) = settled(d, s.id) {
            if let Some(v) = st.decode_tok_s {
                axis.push(v);
            }
        }
        for v in ser.iter().filter_map(|x| *x) {
            axis.push(v);
        }
    }
    let mx = f::nice(axis.iter().cloned().fold(1.0_f64, f64::max));
    let size = if shown.len() == 1 {
        Size::Full
    } else if shown.len() == 2 {
        Size::Half
    } else {
        Size::Quarter
    };
    let cols = if shown.len() >= 3 { 2 } else { shown.len() };
    let gap = if shown.len() == 2 { 48.0 } else { 32.0 };
    let cell_w = (ui.available_width() - (cols - 1) as f32 * gap) / cols as f32;
    for chunk in shown.chunks(cols) {
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = gap;
            for s in chunk {
                ui.vertical(|ui| {
                    ui.set_width(cell_w);
                    let fg = figs.get(&s.id);
                    slot_card(ui, d, s, fg, &series_of(s.id), mx, size, now);
                });
            }
        });
        ui.add_space(22.0);
    }
}

/// Past 4 slots: two columns of compact single-line rows, the first column
/// taking the odd one out.
fn dense(
    ui: &mut egui::Ui,
    d: &Data,
    shown: Vec<&Slot>,
    figs: &std::collections::HashMap<i64, SlotFig>,
) {
    let h = (shown.len() + 1) / 2;
    let gap = 48.0_f32;
    let col_w = (ui.available_width() - gap) / 2.0;
    // column widths: name, rate, spark (takes the rest), output, context, accept
    let (nm_w, rt_w, out_w, ctx_w, ac_w, cg) =
        (120.0_f32, 52.0_f32, 84.0_f32, 88.0_f32, 44.0_f32, 18.0_f32);
    let head_cell = |ui: &mut egui::Ui, text: &str, w: f32, right: bool| {
        ui.vertical(|ui| {
            ui.set_width(w);
            let t = txt(text, 12.0, c(palette::FG3));
            if right {
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(t);
                });
            } else {
                ui.label(t);
            }
        });
    };
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = gap;
        for block in shown.chunks(h) {
            ui.vertical(|ui| {
                ui.set_width(col_w);
                let series_of = |id: i64| -> Vec<Option<f64>> {
                    d.slot_tok
                        .get(id as usize)
                        .cloned()
                        .unwrap_or_else(|| f::tail60_opt(&[]))
                };
                let mut axis: Vec<f64> = vec![20.0];
                for s in block.iter() {
                    for v in series_of(s.id).iter().filter_map(|x| *x) {
                        axis.push(v);
                    }
                }
                let max_v = f::nice(axis.iter().cloned().fold(1.0_f64, f64::max));
                let sp_w = (col_w - (nm_w + rt_w + out_w + ctx_w + ac_w) - 5.0 * cg).max(60.0);
                // header row
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = cg;
                    head_cell(ui, "Slot", nm_w, false);
                    head_cell(ui, "tok/s", rt_w, true);
                    head_cell(ui, "Last 60 s", sp_w, false);
                    head_cell(ui, "Output tok", out_w, true);
                    head_cell(ui, "Context", ctx_w, true);
                    head_cell(ui, "Accept", ac_w, true);
                });
                for s in block.iter() {
                    let run = s.processing;
                    let ser = series_of(s.id);
                    rule(ui);
                    ui.horizontal(|ui| {
                        ui.spacing_mut().item_spacing.x = cg;
                        let fg = figs.get(&s.id);
                        let acc = acc_of(
                            s.drafts_offered
                                .or_else(|| fg.and_then(|x| x.drafts_offered)),
                            s.drafts_accepted
                                .or_else(|| fg.and_then(|x| x.drafts_accepted)),
                        );
                        // name
                        ui.vertical(|ui| {
                            ui.set_width(nm_w);
                            ui.horizontal(|ui| {
                                ui.label(mt(
                                    &format!("Slot {}", s.id + 1),
                                    13.0,
                                    if run { c(palette::FG) } else { c(palette::FG3) },
                                ));
                                ui.label(txt(" · ", 13.0, c(palette::FG3)));
                                let api_s = f::api_name(&s.api);
                                let api = if s.api.is_empty() { "" } else { api_s.as_str() };
                                ui.label(txt(
                                    api,
                                    13.0,
                                    if run {
                                        c(palette::ACCENT)
                                    } else {
                                        c(palette::FG3)
                                    },
                                ));
                            });
                        });
                        // rate
                        ui.vertical(|ui| {
                            ui.set_width(rt_w);
                            let rate = if !run {
                                "-".to_string()
                            } else if s.state == "prefill" {
                                match (s.prefill_done, s.prompt_tokens) {
                                    (Some(pd), Some(p)) if p > 0.0 => {
                                        format!(
                                            "{}%",
                                            f::js_round((pd / p * 100.0).min(100.0)) as i64
                                        )
                                    }
                                    _ => "…".to_string(),
                                }
                            } else {
                                f::fmt0(s.tok_s)
                            };
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                ui.label(mt(
                                    &rate,
                                    13.0,
                                    if run {
                                        c(palette::ACCENT)
                                    } else {
                                        c(palette::FG3)
                                    },
                                ));
                            });
                        });
                        // spark: fixed axis, FG2, None breaking it
                        ui.vertical(|ui| {
                            ui.set_width(sp_w);
                            crate::spark_opt(ui, &ser, c(palette::FG2), 0.0, max_v, false, 36.0);
                        });
                        // output
                        ui.vertical(|ui| {
                            ui.set_width(out_w);
                            if run {
                                let has_mx = s.max_tokens.unwrap_or(0.0) > 0.0;
                                ui.horizontal(|ui| {
                                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                        if has_mx {
                                            ui.label(txt(
                                                &format!("/{}", f::lim(s.max_tokens)),
                                                12.0,
                                                c(palette::FG3),
                                            ));
                                        }
                                        ui.label(mt(&f::fmt0(s.generated), 13.0, c(palette::FG)));
                                    });
                                });
                                if has_mx {
                                    bar4(
                                        ui,
                                        s.generated.unwrap_or(0.0) / s.max_tokens.unwrap_or(1.0),
                                    );
                                }
                            } else {
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(mt("-", 13.0, c(palette::FG3)));
                                });
                            }
                        });
                        // context
                        ui.vertical(|ui| {
                            ui.set_width(ctx_w);
                            let used = s.ctx_used.unwrap_or(0.0);
                            let n = s.n_ctx.unwrap_or(0.0);
                            ui.horizontal(|ui| {
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(txt(&format!("/{}", f::kn(n)), 12.0, c(palette::FG3)));
                                    ui.label(mt(&f::kn(used), 13.0, c(palette::FG)));
                                });
                            });
                            bar4(ui, if n > 0.0 { used / n } else { 0.0 });
                        });
                        // accept
                        ui.vertical(|ui| {
                            ui.set_width(ac_w);
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| match acc {
                                Some(a) => {
                                    ui.label(txt("%", 12.0, c(palette::FG3)));
                                    ui.label(mt(&format!("{}", a), 13.0, c(palette::FG)));
                                }
                                None => {
                                    ui.label(mt("-", 13.0, c(palette::FG3)));
                                }
                            });
                        });
                    });
                    ui.add_space(6.0);
                }
            });
        }
    });
}

// ------------------------------------------------------------------ Server

/// The product's fifth pill opens a connect dialog; the spike has no dialog
/// to open, so the pill shows the server identity it dials instead.
pub fn server(ui: &mut egui::Ui, d: &Data, base: &str, version: &str) {
    ui.vertical(|ui| {
        h3(ui, "Server");
        kv(ui, "url", base, None);
        kv(ui, "engine", version, None);
        if !d.engine_commit.is_empty() {
            kv(ui, "commit", &d.engine_commit, None);
        }
        if d.started > 0.0 {
            kv(ui, "started", &f::clock(d.started), None);
        }
        kv(
            ui,
            "slots",
            &format!(
                "{}/{}",
                d.live.slots_active as i64, d.live.slots_total as i64
            ),
            None,
        );
        let models: Vec<&str> = d
            .live
            .models
            .as_ref()
            .map(|ms| ms.iter().map(|x| x.model.as_str()).collect())
            .unwrap_or_default();
        if !models.is_empty() {
            kv(ui, "models", &models.join(", "), None);
        }
        if !d.live.phase.is_empty() {
            kv(ui, "phase", &d.live.phase, None);
        }
        ui.add_space(8.0);
        ui.label(txt(
            "the product opens a connect dialog here; the spike dials the config fallback",
            12.0,
            c(palette::FG3),
        ));
    });
}
