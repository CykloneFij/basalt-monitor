//! M15 spike: egui probe of the basalt-monitor Hardware view.
//! Same palette, same heat model, same layout intent as the GTK4 app —
//! here to measure build/packaging/size/RAM, not to replace it.
// Windows ships without a console window; --report lands beside the exe
#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]
mod agent;
mod api;
mod fmts;
mod heat;
mod map;
mod model;
mod palette;
mod views;

use eframe::egui::{self, Color32, FontFamily, RichText, Stroke, Vec2};
use serde_json::Value;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

fn C(s: &str) -> Color32 {
    palette::hex(s)
}

fn g<'a>(v: &'a Value, path: &[&str]) -> Option<&'a Value> {
    let mut cur = v;
    for p in path {
        cur = cur.get(*p)?;
    }
    Some(cur)
}

fn num(v: Option<&Value>) -> f64 {
    v.and_then(|x| x.as_f64()).unwrap_or(0.0)
}

fn tail60(v: &[f64]) -> &[f64] {
    if v.len() > 60 {
        &v[v.len() - 60..]
    } else {
        v
    }
}

fn hist(v: &Value, path: &[&str]) -> Vec<f64> {
    let mut cur = v;
    for p in path {
        match cur.get(*p) {
            Some(next) => cur = next,
            None => return Vec::new(),
        }
    }
    cur.as_array()
        .map(|arr| arr.iter().filter_map(|x| x.as_f64()).collect())
        .unwrap_or_default()
}

fn hist_key(v: &Value, idx: u64, key: &str) -> Vec<f64> {
    // history.gpus entries carry a LIST per key, not a scalar
    v.get("history")
        .and_then(|h| h.get("gpus"))
        .and_then(|a| a.as_array())
        .and_then(|arr| {
            arr.iter()
                .find(|x| x.get("index").and_then(|i| i.as_u64()) == Some(idx))
                .and_then(|x| x.get(key))
                .and_then(|a| a.as_array())
        })
        .map(|arr| arr.iter().filter_map(|v| v.as_f64()).collect())
        .unwrap_or_default()
}

struct Gpu {
    idx: u64,
    name: String,
    util: f64,
    power: f64,
    power_limit: f64,
    temp: f64,
    util_h: Vec<f64>,
    power_h: Vec<f64>,
    temp_h: Vec<f64>,
    mem_used: f64,
    mem_total: f64,
    vram_parts: [f64; 3],
    sm_clock: f64,
    mem_clock: f64,
    pcie: String,
    rx: f64,
    tx: f64,
    expert_slots: f64,
    throttle: String,
}

struct View {
    model: String,
    version: String,
    uptime_s: f64,
    loaded: bool,
    slots_total: f64,
    slots_active: f64,
    req_count: f64,
    decode: f64,
    decode_h: Vec<f64>,
    prefill: f64,
    prefill_h: Vec<f64>,
    dec_qual: String,
    pre_qual: String,
    dec_live: bool,
    pre_live: bool,
    dec_has: bool,
    pre_has: bool,
    dec_best: f64,
    pre_best: f64,
    experts_pct: f64,
    over_pcie: f64,
    vram_used: f64,
    vram_total: f64,
    gpu: Option<Gpu>,
    cpu_name: String,
    cpu_pct: f64,
    ram_used: f64,
    ram_total: f64,
    ram_parts: [f64; 3],
    disk_read_mb: f64,
    disk_hist: Vec<f64>,
    driver: String,
    cuda: String,
    experts_total: f64,
    experts_vram: f64,
}

impl View {
    fn empty() -> Self {
        View {
            model: "—".into(),
            version: "—".into(),
            uptime_s: 0.0,
            loaded: false,
            slots_total: 0.0,
            slots_active: 0.0,
            req_count: 0.0,
            decode: 0.0,
            decode_h: vec![],
            prefill: 0.0,
            prefill_h: vec![],
            dec_qual: String::new(),
            pre_qual: String::new(),
            dec_live: false,
            pre_live: false,
            dec_has: false,
            pre_has: false,
            dec_best: 0.0,
            pre_best: 0.0,
            experts_pct: 0.0,
            over_pcie: 0.0,
            vram_used: 0.0,
            vram_total: 0.0,
            gpu: None,
            cpu_name: "—".into(),
            cpu_pct: 0.0,
            ram_used: 0.0,
            ram_total: 1.0,
            ram_parts: [0.0; 3],
            disk_read_mb: 0.0,
            disk_hist: vec![],
            driver: "—".into(),
            cuda: "—".into(),
            experts_total: 0.0,
            experts_vram: 0.0,
        }
    }
}

struct App {
    shared: api::Shared,
    seq_seen: u64,
    view: View,
    tier: Vec<u64>,
    recent: Vec<f64>,
    routed: Vec<f64>,
    field: heat::HeatField,
    field_n: usize,
    raster: map::Raster,
    last: Option<Instant>,
    report: bool,
    first_frame: Option<Instant>,
    tab: usize,
    base: String,
    key: String,
    // the OpenCode mirror (product opencode.py parity): state for the
    // header row, the configured pair, and the stop flags that let the
    // connect dialog swap both pollers underneath
    agent: agent::Shared,
    agent_url: String,
    agent_pass: String,
    poll_stop: Arc<AtomicBool>,
    agent_stop: Arc<AtomicBool>,
    // the product's Connect dialog, opened by the Server pill
    connect_open: bool,
    f_url: String,
    f_key: String,
    show_key: bool,
    f_agent_url: String,
    f_agent_pass: String,
    connect_err: String,
    // window geometry persistence (2026-12-26): last saved snapshot,
    // last geometry seen, and the debounce start
    geo_saved: Option<(f32, f32, f32, f32)>,
    geo_seen: Option<(f32, f32, f32, f32)>,
    geo_pending: Option<Instant>,
    data: model::Data,
    figs: std::collections::HashMap<i64, model::SlotFig>,
    req_recent: usize,
}

fn parse(view: &mut View, st: &Value, m: &Value) {
    view.model = g(st, &["model"])
        .and_then(|x| x.as_str())
        .unwrap_or("—")
        .to_string();
    view.version = g(m, &["engine", "version"])
        .and_then(|x| x.as_str())
        .unwrap_or("—")
        .to_string();
    view.uptime_s = num(g(st, &["uptime_s"]));
    view.loaded = g(st, &["loaded"])
        .and_then(|x| x.as_bool())
        .unwrap_or(false);
    view.slots_total = num(g(m, &["live", "slots", "total"]));
    view.slots_active = num(g(m, &["live", "slots", "active"]));
    let reqs = m
        .get("requests")
        .and_then(|a| a.as_array())
        .cloned()
        .unwrap_or_default();
    view.req_count = reqs.len() as f64;
    let live = m.get("live");
    let live_state = live
        .and_then(|l| l.get("state"))
        .and_then(|x| x.as_str())
        .unwrap_or("");
    let generating = live_state == "generating";
    let reading = live_state == "reading";
    // decode: prefer the live slot's tok_s while generating, else the first
    // request that actually carries a numeric decode (mirrors the product).
    let live_tok = live.and_then(|l| l.get("tok_s")).and_then(|x| x.as_f64());
    let req_dec = reqs
        .iter()
        .filter_map(|r| r.get("decode_tok_s"))
        .filter_map(|x| x.as_f64())
        .next();
    view.decode = if generating {
        live_tok.unwrap_or_else(|| req_dec.unwrap_or(0.0))
    } else {
        req_dec.unwrap_or(0.0)
    };
    view.dec_has = (generating && live_tok.is_some()) || req_dec.is_some();
    // qualifier mirrors the product: live rate while generating, else the
    // last request's, else blank when there is nothing to show.
    view.dec_qual = if generating {
        if view.slots_total > 1.0 {
            "all slots · last 2 s".to_string()
        } else {
            "last 2 s".to_string()
        }
    } else if req_dec.is_some() {
        "last request".to_string()
    } else {
        String::new()
    };
    if let Some(r0) = reqs.first() {
        view.over_pcie = num(r0.get("pcie_share"));
    }
    view.decode_h = hist(m, &["history", "tok_s"]);
    view.prefill_h = hist(m, &["history", "prefill_tok_s_mean"]);
    // prefill: the live read while reading, else the read rate of the first
    // real-read request (the product's read_rate: (prompt_tokens - reused)
    // over prompt_ms, MIN_READ 512).  No best fallback in the figure — best
    // only feeds the heat tint and the chart scale.
    let live_pre = live
        .and_then(|l| l.get("prefill_tok_s_mean"))
        .and_then(|x| x.as_f64());
    let rp_idx = reqs.iter().position(|r| {
        r.get("prompt_ms").and_then(|x| x.as_f64()).unwrap_or(0.0) > 0.0 && read_of(r) >= 512.0
    });
    let last_pre = rp_idx.map(|i| read_rate_of(&reqs[i]));
    let best_pre = g(m, &["best", "prefill", "tok_s"]).and_then(|x| x.as_f64());
    let fastest = reqs
        .iter()
        .filter(|r| {
            r.get("prompt_ms").and_then(|x| x.as_f64()).unwrap_or(0.0) > 0.0 && read_of(r) >= 512.0
        })
        .map(read_rate_of)
        .fold(f64::NEG_INFINITY, f64::max);
    view.prefill = if reading && live_pre.unwrap_or(0.0) > 0.0 {
        live_pre.unwrap_or(0.0)
    } else {
        last_pre.unwrap_or(0.0)
    };
    view.pre_has = (reading && live_pre.unwrap_or(0.0) > 0.0) || last_pre.is_some();
    // blank while the live read feeds the figure; else per the product
    view.pre_qual = if reading && live_pre.unwrap_or(0.0) > 0.0 {
        String::new()
    } else if last_pre.is_some() {
        if rp_idx == Some(0) {
            "last request".to_string()
        } else {
            "last read".to_string()
        }
    } else {
        String::new()
    };
    // live flags + best figures drive the heat tint and the chart axes
    view.dec_live = generating;
    view.pre_live = reading && live_pre.unwrap_or(0.0) > 0.0;
    view.dec_best = g(m, &["best", "decode", "tok_s"])
        .and_then(|x| x.as_f64())
        .unwrap_or(0.0);
    view.pre_best = best_pre
        .or((fastest > f64::NEG_INFINITY).then_some(fastest))
        .unwrap_or(0.0);
    view.experts_pct = num(reqs.first().and_then(|r| r.get("hit_rate"))) * 100.0;

    let hw = m.get("hardware");
    let statics = m.get("hardware_static");
    if let Some(hw) = hw {
        view.cpu_pct = num(hw.get("cpu"));
        view.ram_used = num(hw.get("ram_used")) / (1 << 30) as f64;
        view.ram_total = (num(hw.get("ram_total")) / (1 << 30) as f64).max(1.0);
        view.disk_read_mb = num(hw.get("disk_read_mb"));
        view.disk_hist = hw
            .get("disk_hist")
            .and_then(|a| a.as_array())
            .map(|arr| arr.iter().filter_map(|x| x.as_f64()).collect())
            .unwrap_or_default();
        // the engine reports bytes; ram_used/ram_total/vram_parts are
        // already brought to GiB at parse, the parts follow suit
        view.ram_parts = [
            num(g(hw, &["ram_parts", "experts"])) / (1 << 30) as f64,
            num(g(hw, &["ram_parts", "other"])) / (1 << 30) as f64,
            num(g(hw, &["ram_parts", "page_cache"])) / (1 << 30) as f64,
        ];
        let gpus = hw
            .get("gpus")
            .and_then(|a| a.as_array())
            .cloned()
            .unwrap_or_default();
        if let Some(g0) = gpus.first() {
            let idx = num(g0.get("index")) as u64;
            let name = statics
                .and_then(|s| s.get("gpus"))
                .and_then(|a| a.get(0))
                .and_then(|x| x.get("name"))
                .and_then(|x| x.as_str())
                .unwrap_or("GPU")
                .replace("NVIDIA ", "")
                .replace("GeForce ", "")
                .to_string();
            let parts = g0.get("vram_parts");
            view.gpu = Some(Gpu {
                idx,
                name,
                util: num(g0.get("util")),
                power: num(g0.get("power")),
                power_limit: num(g0.get("power_limit")),
                temp: num(g0.get("temp")),
                util_h: hist_key(m, idx, "util"),
                power_h: hist_key(m, idx, "power"),
                temp_h: hist_key(m, idx, "temp"),
                mem_used: num(g0.get("mem_used")) / (1 << 30) as f64,
                mem_total: num(g0.get("mem_total")) / (1 << 30) as f64,
                vram_parts: [
                    num(parts.and_then(|p| p.get("experts"))) / (1 << 30) as f64,
                    num(parts.and_then(|p| p.get("kv"))) / (1 << 30) as f64,
                    num(parts.and_then(|p| p.get("other"))) / (1 << 30) as f64,
                ],
                sm_clock: num(g0.get("sm_clock")),
                mem_clock: num(g0.get("mem_clock")),
                pcie: format!(
                    "Gen{} x{}",
                    num(g0.get("pcie_gen")) as u32,
                    num(g0.get("pcie_width")) as u32
                ),
                rx: num(g0.get("pcie_rx_mb")),
                tx: num(g0.get("pcie_tx_mb")),
                expert_slots: num(g0.get("expert_slots")),
                throttle: g0
                    .get("throttle")
                    .and_then(|x| x.as_str())
                    .unwrap_or("")
                    .to_string(),
            });
            view.experts_vram = view.gpu.as_ref().map(|x| x.expert_slots).unwrap_or(0.0);
        }
    }
    if let Some(s) = statics {
        view.cpu_name = s
            .get("cpu_name")
            .and_then(|x| x.as_str())
            .unwrap_or("—")
            .to_uppercase()
            .replace("(R) ", "")
            .replace("(TM) ", "")
            .split(" CPU @")
            .next()
            .unwrap_or("—")
            .to_string();
        view.driver = s
            .get("driver")
            .and_then(|x| x.as_str())
            .unwrap_or("—")
            .to_string();
        view.cuda = s
            .get("cuda")
            .and_then(|x| x.as_str())
            .unwrap_or("—")
            .to_string();
    }
    view.experts_total = num(m.get("experts_map").and_then(|e| e.get("total")));
}

fn gib(v: f64) -> String {
    format!("{:.1}", v)
}

fn commas(v: f64) -> String {
    let s = format!("{:.0}", v);
    let mut out = String::new();
    for (i, ch) in s.chars().enumerate() {
        if i > 0 && (s.len() - i) % 3 == 0 {
            out.push(',');
        }
        out.push(ch);
    }
    out
}

fn up_hm(s: f64) -> String {
    let h = (s / 3600.0) as u32;
    format!("{}h {:02}m", h, ((s % 3600.0) / 60.0) as u32)
}

impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if self.report && self.first_frame.is_none() {
            self.first_frame = Some(Instant::now());
        }
        ctx.input(|i| {
            if i.key_pressed(egui::Key::R) {
                self.req_recent = match self.req_recent {
                    5 => 10,
                    10 => 20,
                    _ => 5,
                };
            }
        });
        let (st, m, sl, seq) = {
            let g = self.shared.lock().unwrap();
            (g.status.clone(), g.metrics.clone(), g.slots.clone(), g.seq)
        };
        if seq != self.seq_seen && !m.is_null() {
            self.seq_seen = seq;
            parse(&mut self.view, &st, &m);
            self.data = model::parse(&m, &sl);
            model::remember(&mut self.figs, &self.data.slots);
            if std::env::var("BASALT_SPIKE_DEBUG").is_ok() {
                eprintln!(
                    "dbg: tier={} recent={} routed={} tok_s={} hist_gpus={}",
                    m.get("experts_map")
                        .and_then(|e| e.get("tier"))
                        .and_then(|a| a.as_array())
                        .map(|a| a.len())
                        .unwrap_or(0),
                    m.get("experts_map")
                        .and_then(|e| e.get("recent"))
                        .and_then(|a| a.as_array())
                        .map(|a| a.len())
                        .unwrap_or(0),
                    m.get("experts_map")
                        .and_then(|e| e.get("routed"))
                        .and_then(|a| a.as_array())
                        .map(|a| a.len())
                        .unwrap_or(0),
                    hist(&m, &["history", "tok_s"]).len(),
                    m.get("history")
                        .and_then(|h| h.get("gpus"))
                        .and_then(|a| a.as_array())
                        .map(|a| a.len())
                        .unwrap_or(0),
                );
            }
            if let Some(em) = m.get("experts_map") {
                self.tier = em
                    .get("tier")
                    .and_then(|a| a.as_array())
                    .map(|arr| arr.iter().filter_map(|x| x.as_u64()).collect())
                    .unwrap_or_default();
                self.recent = em
                    .get("recent")
                    .and_then(|a| a.as_array())
                    .map(|arr| arr.iter().filter_map(|x| x.as_f64()).collect())
                    .unwrap_or_default();
                self.routed = em
                    .get("routed")
                    .and_then(|a| a.as_array())
                    .map(|arr| arr.iter().filter_map(|x| x.as_f64()).collect())
                    .unwrap_or_default();
            }
            if self.routed.len() != self.field_n {
                self.field_n = self.routed.len();
                self.field = heat::HeatField::new(self.field_n);
            }
            if !self.routed.is_empty() {
                self.field.feed(&self.routed);
            }
        }
        let now = Instant::now();
        let mut busy = false;
        if let Some(l) = self.last {
            let dt = (now - l).as_secs_f32().min(0.1);
            busy = self.field.step(dt);
        }
        self.last = Some(now);

        // --- footer: keys + pills ---
        egui::TopBottomPanel::bottom("footer").show(ctx, |ui| {
            ui.add_space(6.0);
            ui.colored_label(
                C(palette::FG3),
                format!("q quit · g grid on · r requests {}", self.req_recent),
            );
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                // the product's drawTabs counts: queued-hot / n requests,
                // stats blank, slots from /slots is_processing, GPUs from
                // hardware.gpus, server none
                let queued = self.data.live.queued;
                let stotal = self.data.live.slots_total;
                let sactive = self.data.slots.iter().filter(|s| s.processing).count();
                let counts: [(String, bool); 5] = [
                    if queued > 0.0 {
                        (format!("{} queued", queued as i64), true)
                    } else if self.data.reqs_all > 0 {
                        (format!("{}", self.data.reqs_all), false)
                    } else {
                        (String::new(), false)
                    },
                    (String::new(), false),
                    if sactive > 0 {
                        (
                            if stotal > 1.0 {
                                format!("{} of {}", sactive, stotal as i64)
                            } else {
                                "1 active".to_string()
                            },
                            true,
                        )
                    } else if stotal > 1.0 {
                        (String::new(), false)
                    } else {
                        ("1 slot".to_string(), false)
                    },
                    match self.data.ngpus {
                        1 => ("1 GPU".to_string(), false),
                        n if n > 1 => (format!("{} GPUs", n), false),
                        _ => (String::new(), false),
                    },
                    (String::new(), false),
                ];
                for (idx, (count, hot)) in counts.into_iter().enumerate() {
                    let label = PILL_NAMES[idx];
                    let active = idx == self.tab;
                    let body = ui.style().text_styles[&egui::TextStyle::Body].clone();
                    let (nw, cw) = ui.fonts(|f| {
                        let nw = f
                            .layout_no_wrap(label.to_string(), body.clone(), egui::Color32::WHITE)
                            .rect
                            .width();
                        let cw = if count.is_empty() {
                            0.0
                        } else {
                            f.layout_no_wrap(count.clone(), body.clone(), egui::Color32::WHITE)
                                .rect
                                .width()
                        };
                        (nw, cw)
                    });
                    let w = 28.0 + nw + if count.is_empty() { 0.0 } else { 6.0 + cw };
                    let h = ui.text_style_height(&egui::TextStyle::Body) + 12.0;
                    let (rect, _) = ui.allocate_exact_size(egui::vec2(w, h), egui::Sense::hover());
                    // self-painted pill on a rect of our own: the frame
                    // response's rect never took the click, and egui's label
                    // hover sets the text cursor — so no label widgets here
                    let resp =
                        ui.interact(rect, egui::Id::new(("pill", idx)), egui::Sense::click());
                    let hovered = resp.hovered();
                    let (sw, s_col) = if active {
                        (1.5, C(palette::ACCENT))
                    } else if hovered {
                        (1.0, C(palette::FG2))
                    } else {
                        (1.0, C(palette::LINE))
                    };
                    ui.painter().add(egui::epaint::RectShape::new(
                        rect,
                        egui::Rounding::same(8.0),
                        egui::Color32::TRANSPARENT,
                        Stroke::new(sw, s_col),
                    ));
                    let cy = rect.center().y;
                    ui.painter().text(
                        egui::pos2(rect.min.x + 14.0, cy),
                        egui::Align2::LEFT_CENTER,
                        label,
                        body.clone(),
                        C(palette::FG2),
                    );
                    if !count.is_empty() {
                        ui.painter().text(
                            egui::pos2(rect.min.x + 20.0 + nw, cy),
                            egui::Align2::LEFT_CENTER,
                            count,
                            body,
                            if hot {
                                C(palette::ACCENT)
                            } else {
                                C(palette::FG3)
                            },
                        );
                    }
                    if resp.clicked {
                        // the product's fifth pill opens the connect
                        // dialog, not a view (2026-12-26 parity)
                        if idx == 4 {
                            self.f_url = self.base.clone();
                            self.f_key = self.key.clone();
                            self.f_agent_url = self.agent_url.clone();
                            self.f_agent_pass = self.agent_pass.clone();
                            self.show_key = false;
                            self.connect_err.clear();
                            self.connect_open = true;
                        } else {
                            self.tab = idx;
                        }
                    }
                    if hovered {
                        ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand);
                    }
                    ui.add_space(10.0);
                }
            });
            ui.add_space(6.0);
        });

        egui::CentralPanel::default().show(ctx, |ui| {
            // Scroll, don't overflow: at short window heights the central
            // content must never paint over the footer band.
            egui::ScrollArea::vertical().show(ui, |ui| {
                let v = &self.view;
                // --- top strip: always visible, like the product's header ---
                ui.horizontal(|ui| {
                    ui.label(RichText::new("basalt ").color(C(palette::FG3)));
                    ui.label(RichText::new(&v.model).strong().color(C(palette::FG)));
                    ui.colored_label(
                        C(palette::FG3),
                        format!("· engine {} · up {} · ", v.version, up_hm(v.uptime_s)),
                    );
                    ui.colored_label(
                        C(if v.loaded { palette::OK } else { palette::WARN }),
                        if v.loaded { "loaded" } else { "loading" },
                    );
                    ui.colored_label(
                        C(palette::FG3),
                        format!(
                            " · slots {}/{}",
                            v.slots_active as u32, v.slots_total as u32
                        ),
                    );
                });
                // the product's mirror row (format B, 2026-12-23): program
                // and state only; hidden until a configured service answers
                let agent_busy = *self.agent.lock().unwrap();
                if let Some(busy) = agent_busy {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("opencode").strong().color(C(palette::FG)));
                        ui.colored_label(C(palette::FG3), "  ·  ");
                        let (word, col) = if busy {
                            ("working", palette::OK)
                        } else {
                            ("idle", palette::FG2)
                        };
                        ui.colored_label(C(col), word);
                    });
                }

                // --- hero row: three columns.  The map column is tallest and
                // sets the row height, like the product's flexing chart row.
                // Allocate the row rect first: nested columns() then clip each
                // column to the row, so the decode/prefill sparks can fill the
                // leftover height instead of sitting at a fixed 18 px. ---
                let hsp = ui.spacing().item_spacing.x;
                let col_w = (ui.available_width() - 2.0 * hsp) / 3.0;
                // the map column lines up with the system column (340 wide,
                // hard right) below, so the decode/prefill columns never
                // cross into its band; map height pinned at 300 like
                // status.py set_size_request(-1, 300)
                let map_w = 340.0;
                let side_w = (ui.available_width() - 2.0 * hsp - map_w) / 2.0;
                let map_h = 300.0;
                let row_h = map_h + 110.0; // map column's chrome above/below map
                ui.allocate_ui_at_rect(
                    egui::Rect::from_min_size(
                        ui.cursor().min,
                        Vec2::new(ui.available_width(), row_h),
                    ),
                    |ui| {
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.set_width(side_w);
                                // a vertical inside a horizontal keeps only
                                // its content height; pin the row height so
                                // the spark below fills the row like the
                                // product's flexing chart row
                                ui.set_height(row_h);
                                let dec_txt = if v.dec_has {
                                    format!("{:.1}", v.decode)
                                } else {
                                    "-".to_string()
                                };
                                hero_col(
                                    ui,
                                    "DECODE",
                                    &v.dec_qual,
                                    &dec_txt,
                                    "tok/s",
                                    heat_col(v.decode, v.dec_best, v.dec_live),
                                );
                                ui.colored_label(
                                    C(palette::FG3),
                                    slot_sub(v.slots_total, v.slots_active),
                                );
                                let dv = tail60(&v.decode_h);
                                let h = ui.available_height().max(18.0);
                                spark(
                                    ui,
                                    &dv,
                                    if v.dec_live {
                                        C(palette::ACCENT)
                                    } else {
                                        C(palette::FG2)
                                    },
                                    0.0,
                                    nice(dv.iter().fold(40.0f64, |a, &b| a.max(b)).max(v.decode)),
                                    false,
                                    h,
                                );
                            });
                            ui.vertical(|ui| {
                                ui.set_width(side_w);
                                ui.set_height(row_h);
                                let pre_txt = if v.pre_has {
                                    commas(v.prefill)
                                } else {
                                    "-".to_string()
                                };
                                hero_col(
                                    ui,
                                    "PREFILL",
                                    &v.pre_qual,
                                    &pre_txt,
                                    "tok/s",
                                    heat_col(v.prefill, v.pre_best, v.pre_live),
                                );
                                ui.colored_label(C(palette::FG3), "last prompt · cached");
                                let pv = tail60(&v.prefill_h);
                                let h = ui.available_height().max(18.0);
                                spark(
                                    ui,
                                    &pv,
                                    if v.pre_live {
                                        C(palette::ACCENT)
                                    } else {
                                        C(palette::FG2)
                                    },
                                    0.0,
                                    nice(pv.iter().fold(40.0f64, |a, &b| a.max(b)).max(v.prefill)),
                                    false,
                                    h,
                                );
                            });
                            ui.vertical(|ui| {
                                ui.set_width(map_w);
                                hero_col(
                                    ui,
                                    "EXPERTS",
                                    "last request",
                                    &format!("{:.1}", v.experts_pct),
                                    "%",
                                    C(palette::FG),
                                );
                                ui.horizontal(|ui| {
                                    ui.colored_label(C(palette::FG3), "Over PCIe");
                                    ui.colored_label(
                                        C(palette::FG2),
                                        format!("{:.1}%", v.over_pcie * 100.0),
                                    );
                                    ui.colored_label(C(palette::FG3), "CPU");
                                    ui.colored_label(C(palette::FG2), format!("{:.1}%", v.cpu_pct));
                                });
                                let (rect, _) = ui.allocate_exact_size(
                                    Vec2::new(map_w, map_h),
                                    egui::Sense::hover(),
                                );
                                let mut field_guard = &mut self.field;
                                map::draw(
                                    &mut self.raster,
                                    ctx,
                                    &ui.painter(),
                                    rect,
                                    &self.tier,
                                    &self.recent,
                                    field_guard,
                                );
                                let per_cell = if self.tier.is_empty() {
                                    0
                                } else {
                                    (v.experts_total / self.tier.len() as f64).round() as u32
                                };
                                ui.colored_label(
                                    C(palette::FG3),
                                    format!(
                                        "{} experts a cell · Glow: busier than usual",
                                        per_cell
                                    ),
                                );
                            });
                        });
                    },
                );
                ui.add_space(14.0);

                // the four non-Hardware views, ported from the product:
                // they sit under the hero now, like the product's root
                // (status → hero → views), 2026-12-26
                if self.tab != 3 {
                    let now = fmts::now();
                    match self.tab {
                        0 => views::requests(ui, &self.data, self.req_recent, now),
                        1 => views::stats(ui, &self.data),
                        2 => views::slots(ui, &self.data, &self.figs, now),
                        _ => {}
                    }
                    return;
                }

                // --- hardware body: gpu left, system column right ---
                ui.horizontal(|ui| {
                    let left_w = (ui.available_width() - 340.0 - 56.0).max(200.0);
                    ui.vertical(|ui| {
                        ui.set_width(left_w);
                        if let Some(g) = &v.gpu {
                            ui.horizontal(|ui| {
                                ui.label(
                                    RichText::new(format!("GPU {} · {}", g.idx, g.name))
                                        .strong()
                                        .color(C(palette::FG)),
                                );
                                ui.with_layout(
                                    egui::Layout::right_to_left(egui::Align::Center),
                                    |ui| {
                                        ui.colored_label(
                                            C(palette::FG3),
                                            format!("{} °C · {}", g.temp as u32, g.pcie),
                                        );
                                    },
                                );
                            });
                            ui.add_space(8.0);
                            // chart axes mirror the product's sbChart feeds
                            let p_top = if g.power_limit > 0.0 {
                                g.power_limit
                            } else {
                                g.power_h.iter().cloned().fold(1.0, f64::max)
                            };
                            let p_hline = g.power_limit > 0.0;
                            let t_lo = if g.temp_h.is_empty() {
                                40.0
                            } else {
                                (40.0_f64).min(minv(&g.temp_h).floor() - 5.0)
                            };
                            let t_hi = if g.temp_h.is_empty() {
                                85.0
                            } else {
                                (85.0_f64).max(maxv(&g.temp_h).ceil() + 5.0)
                            };
                            ui.columns(3, |cols| {
                                cols[0].vertical(|ui| {
                                    metric_row(
                                        ui,
                                        "Load",
                                        &mm_avg(&g.util_h, g.util, "%"),
                                        &format!("{:.0}%", g.util),
                                        spark_vals(&g.util_h),
                                        C(palette::ACCENT),
                                        0.0,
                                        100.0,
                                        false,
                                    );
                                });
                                cols[1].vertical(|ui| {
                                    metric_row(
                                        ui,
                                        "Power",
                                        &format!("Avg {:.0} W", avg(&g.power_h)),
                                        &format!("{:.0} / {:.0} W", g.power, g.power_limit),
                                        spark_vals(&g.power_h),
                                        C(palette::FG2),
                                        0.0,
                                        p_top,
                                        p_hline,
                                    );
                                });
                                cols[2].vertical(|ui| {
                                    metric_row(
                                        ui,
                                        "Temp",
                                        &format!(
                                            "Min {:.0} · Max {:.0}",
                                            minv(&g.temp_h),
                                            maxv(&g.temp_h)
                                        ),
                                        &format!("{:.0} °C", g.temp),
                                        spark_vals(&g.temp_h),
                                        C(palette::FG2),
                                        t_lo,
                                        t_hi,
                                        false,
                                    );
                                });
                            });
                            ui.add_space(6.0);
                            // vram bar
                            ui.horizontal(|ui| {
                                ui.colored_label(C(palette::FG3), "VRAM");
                                ui.with_layout(
                                    egui::Layout::right_to_left(egui::Align::Center),
                                    |ui| {
                                        ui.colored_label(
                                            C(palette::FG2),
                                            format!("{}/{} GiB", gib(g.mem_used), gib(g.mem_total)),
                                        );
                                    },
                                );
                            });
                            let (rect, _) = ui.allocate_exact_size(
                                Vec2::new(ui.available_width(), 8.0),
                                egui::Sense::hover(),
                            );
                            let total = g.mem_total.max(1.0);
                            let mut x = rect.min.x;
                            for (i, col) in [
                                palette::tier_fill(0),
                                "#6E9CC9",
                                palette::FG2,
                                palette::BASALT_800,
                            ]
                            .iter()
                            .enumerate()
                            {
                                let frac = match i {
                                    0 => g.vram_parts[0] / total,
                                    1 => g.vram_parts[1] / total,
                                    2 => g.vram_parts[2] / total,
                                    _ => (total - g.mem_used) / total,
                                };
                                let w = (rect.width() * frac as f32).max(0.0);
                                ui.painter().add(egui::epaint::RectShape::new(
                                    egui::Rect::from_min_size(
                                        egui::pos2(x, rect.min.y),
                                        Vec2::new(w, 8.0),
                                    ),
                                    egui::Rounding::ZERO,
                                    C(col),
                                    Stroke::NONE,
                                ));
                                x += w;
                            }
                            seg_labels(
                                ui,
                                rect,
                                &[
                                    ("Experts", g.vram_parts[0]),
                                    ("KV", g.vram_parts[1]),
                                    ("Other", g.vram_parts[2]),
                                    ("Free", total - g.mem_used),
                                ],
                                total,
                            );
                            ui.add_space(6.0);
                            ui.horizontal(|ui| {
                                foot(ui, "SM clock", &format!("{:.0} MHz", g.sm_clock));
                                ui.add_space(28.0);
                                foot(ui, "Memory clock", &format!("{:.0} MHz", g.mem_clock));
                                ui.add_space(28.0);
                                foot(ui, "PCIe link", &g.pcie);
                                ui.add_space(28.0);
                                foot(ui, "Traffic in", &format!("{:.0} MB/s", g.rx));
                                ui.add_space(28.0);
                                foot(ui, "Traffic out", &format!("{:.0} MB/s", g.tx));
                            });
                            ui.horizontal(|ui| {
                                foot(ui, "Experts held", &format!("{:.0}", g.expert_slots));
                                ui.add_space(28.0);
                                foot(
                                    ui,
                                    "Throttling",
                                    if g.throttle.is_empty() {
                                        "None"
                                    } else {
                                        &g.throttle
                                    },
                                );
                            });
                        } else {
                            ui.colored_label(C(palette::FG3), "No GPU readings.");
                        }
                    });
                    // product HardwarePage spacing is 56; egui adds its
                    // 8 px item spacing on both sides of the gap
                    ui.add_space(40.0);
                    // --- system column ---
                    ui.vertical(|ui| {
                        ui.set_width(340.0);
                        ui.horizontal(|ui| {
                            ui.colored_label(C(palette::FG2), &v.cpu_name);
                            ui.with_layout(
                                egui::Layout::right_to_left(egui::Align::Center),
                                |ui| {
                                    ui.colored_label(C(palette::FG3), format!("{:.0}%", v.cpu_pct));
                                },
                            );
                        });
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            ui.colored_label(C(palette::FG3), "RAM");
                            ui.with_layout(
                                egui::Layout::right_to_left(egui::Align::Center),
                                |ui| {
                                    ui.colored_label(
                                        C(palette::FG2),
                                        format!("{}/{} GiB", gib(v.ram_used), gib(v.ram_total)),
                                    );
                                },
                            );
                        });
                        let (rect, _) =
                            ui.allocate_exact_size(Vec2::new(340.0, 8.0), egui::Sense::hover());
                        // the product's three-way split: experts, other, available
                        let mut x = rect.min.x;
                        for (col, frac) in [
                            (palette::TIER_2, v.ram_parts[0] / v.ram_total),
                            (palette::RAISED, v.ram_parts[1] / v.ram_total),
                            (
                                palette::BASALT_800,
                                (v.ram_total - v.ram_used).max(0.0) / v.ram_total,
                            ),
                        ] {
                            let w = (rect.width() * frac.clamp(0.0, 1.0) as f32).max(0.0);
                            ui.painter().add(egui::epaint::RectShape::new(
                                egui::Rect::from_min_size(
                                    egui::pos2(x, rect.min.y),
                                    Vec2::new(w, 8.0),
                                ),
                                egui::Rounding::ZERO,
                                C(col),
                                Stroke::NONE,
                            ));
                            x += w;
                        }
                        seg_labels(
                            ui,
                            rect,
                            &[
                                ("Experts", v.ram_parts[0]),
                                ("Other", v.ram_parts[1]),
                                ("Available", (v.ram_total - v.ram_used).max(0.0)),
                            ],
                            v.ram_total,
                        );
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            ui.colored_label(C(palette::FG3), "Read");
                            ui.with_layout(
                                egui::Layout::right_to_left(egui::Align::Center),
                                |ui| {
                                    ui.colored_label(
                                        C(palette::FG2),
                                        format!("{:.1} MB/s", v.disk_read_mb),
                                    );
                                },
                            );
                        });
                        let hi = tail60(&v.disk_hist).iter().cloned().fold(10.0f64, f64::max);
                        let rv = tail60(&v.disk_hist);
                        spark(
                            ui,
                            &rv,
                            C(palette::FG2),
                            0.0,
                            nice(rv.iter().fold(10.0f64, |a, &b| a.max(b))),
                            false,
                            26.0,
                        );
                        ui.horizontal(|ui| {
                            foot(ui, "Page cache", &format!("{:.1} GiB", gib(v.ram_parts[2])));
                            ui.add_space(24.0);
                            // product renders the held figure and its
                            // "of N" suffix on the same row
                            foot(
                                ui,
                                "Experts in VRAM",
                                &format!(
                                    "{} of {}",
                                    commas(v.experts_vram),
                                    commas(v.experts_total)
                                ),
                            );
                        });
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            foot(ui, "Uptime", &format!("{:.1} h", v.uptime_s / 3600.0));
                            ui.add_space(24.0);
                            foot(ui, "Driver", &format!("{} CUDA {}", v.driver, v.cuda));
                        });
                        ui.horizontal(|ui| {
                            foot(ui, "Basalt", &v.version);
                        });
                    });
                });
            });
        });

        // The product's Connect dialog, opened by the Server pill: url +
        // key, dialled before the pair is kept, so a typo never becomes
        // the saved connection.  The optional OpenCode mirror pair rides
        // along — entered by hand here as on the phone; the product's
        // service-file discovery stays a desktop-only convenience.
        if self.connect_open {
            let mut do_connect = false;
            let mut cancelled = false;
            let mut win_open = true;
            egui::Window::new("Connect")
                .open(&mut win_open)
                .collapsible(false)
                .resizable(false)
                .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
                .default_width(460.0)
                .show(ctx, |ui| {
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        ui.add_space(12.0);
                        ui.vertical(|ui| {
                            // pin the body: fields sized off available
                            // width let the content dictate the window,
                            // which stretched it to app width (2026-12-26)
                            ui.set_width(420.0);
                            ui.spacing_mut().item_spacing.y = 6.0;
                            ui.label("Server url");
                            ui.add_sized(
                                [ui.available_width(), 34.0],
                                egui::TextEdit::singleline(&mut self.f_url)
                                    .horizontal_align(egui::Align::Center)
                                    .vertical_align(egui::Align::Center),
                            );
                            ui.add_space(4.0);
                            ui.label("API key");
                            if self.show_key {
                                ui.add_sized(
                                    [ui.available_width(), 34.0],
                                    egui::TextEdit::singleline(&mut self.f_key)
                                        .horizontal_align(egui::Align::Center)
                                        .vertical_align(egui::Align::Center),
                                );
                            } else {
                                ui.add_sized(
                                    [ui.available_width(), 34.0],
                                    egui::TextEdit::singleline(&mut self.f_key)
                                        .password(true)
                                        .horizontal_align(egui::Align::Center)
                                        .vertical_align(egui::Align::Center),
                                );
                            }
                            ui.checkbox(&mut self.show_key, "show key");
                            ui.add_space(4.0);
                            ui.label(
                                RichText::new("OpenCode mirror (optional)").color(C(palette::FG3)),
                            );
                            ui.add_sized(
                                [ui.available_width(), 34.0],
                                egui::TextEdit::singleline(&mut self.f_agent_url)
                                    .horizontal_align(egui::Align::Center)
                                    .vertical_align(egui::Align::Center),
                            );
                            ui.add_sized(
                                [ui.available_width(), 34.0],
                                egui::TextEdit::singleline(&mut self.f_agent_pass)
                                    .password(true)
                                    .horizontal_align(egui::Align::Center)
                                    .vertical_align(egui::Align::Center),
                            );
                            if !self.connect_err.is_empty() {
                                ui.colored_label(C(palette::ERR), &self.connect_err);
                            }
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                let connect = ui.add_sized(
                                    [96.0, 30.0],
                                    egui::Button::new("Connect").fill(C(palette::ACCENT)),
                                );
                                let cancel =
                                    ui.add_sized([96.0, 30.0], egui::Button::new("Cancel"));
                                if connect.clicked() {
                                    do_connect = true;
                                }
                                if cancel.clicked() {
                                    cancelled = true;
                                }
                            });
                        });
                        ui.add_space(12.0);
                    });
                    ui.add_space(4.0);
                });
            if !win_open || cancelled {
                self.connect_open = false;
            }
            if do_connect {
                let url = self.f_url.trim().to_string();
                let key = self.f_key.trim().to_string();
                let a_url = self.f_agent_url.trim().to_string();
                let a_pass = self.f_agent_pass.trim().to_string();
                if url.is_empty() || key.is_empty() {
                    self.connect_err = "Enter the server url and the API key.".into();
                } else if a_url.is_empty() != a_pass.is_empty() {
                    self.connect_err = "Mirror needs both the URL and the password".into();
                } else {
                    // the product dials /v1/status before keeping the pair
                    let dial = ureq::AgentBuilder::new()
                        .timeout(Duration::from_secs(3))
                        .build()
                        .get(&format!("{}/v1/status", url))
                        .set("Authorization", &format!("Bearer {}", key))
                        .call();
                    match dial {
                        Ok(_) => {
                            save_conf(&url, &key);
                            save_agent(&a_url, &a_pass);
                            self.base = url;
                            self.key = key;
                            self.agent_url = a_url;
                            self.agent_pass = a_pass;
                            self.restart_pollers();
                            self.connect_err.clear();
                            self.connect_open = false;
                        }
                        Err(e) => {
                            self.connect_err = format!("Engine not reachable: {}", e);
                        }
                    }
                }
            }
        }

        // --- report mode: measure and quit ---
        if self.report {
            if let Some(f) = self.first_frame {
                if f.elapsed() > Duration::from_millis(2200) {
                    let mut sys = sysinfo::System::new_all();
                    sys.refresh_all();
                    let rss = sys
                        .process(sysinfo::Pid::from_u32(std::process::id()))
                        .map(|p| p.memory() as f64 / (1 << 20) as f64)
                        .unwrap_or(0.0);
                    let lines = format!(
                        "first_frame_ms: {:.0}\nidle_rss_mib: {:.0}\n",
                        f.elapsed().as_millis(),
                        rss
                    );
                    println!("{}", lines.trim_end());
                    // no console on Windows: the report also lands beside
                    // the exe as spike-report.txt
                    if let Some(dir) = std::env::current_exe()
                        .ok()
                        .and_then(|e| e.parent().map(|p| p.to_owned()))
                    {
                        let _ = std::fs::write(dir.join("spike-report.txt"), &lines);
                    }
                    ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                    self.report = false;
                }
            }
        }
        // --- window geometry persistence: debounce a settle, then
        // write; the close event flushes at once so a resize-then-quit
        // keeps the last move.  egui 0.27 reports no resize/move events,
        // so the rects are compared against the last ones seen.
        let (minimized, inner, outer, closed) = ctx.input(|i| {
            let v = i.viewport();
            (
                v.minimized.unwrap_or(false),
                v.inner_rect.map(|r| r.size()),
                v.outer_rect.map(|r| r.min),
                v.events
                    .iter()
                    .any(|e| matches!(e, egui::ViewportEvent::Close)),
            )
        });
        if !minimized {
            if let (Some(s), Some(o)) = (inner, outer) {
                let g = (s.x, s.y, o.x, o.y);
                if geo_sane(g) {
                    if closed {
                        save_spike_geo(g);
                        self.geo_saved = Some(g);
                        self.geo_pending = None;
                    } else if self.geo_seen != Some(g) {
                        self.geo_seen = Some(g);
                        self.geo_pending = Some(Instant::now());
                    } else if self.geo_saved != Some(g) {
                        if let Some(t) = self.geo_pending {
                            if t.elapsed() >= Duration::from_secs_f32(1.0) {
                                save_spike_geo(g);
                                self.geo_saved = Some(g);
                                self.geo_pending = None;
                            }
                        }
                    }
                }
            }
        }

        if busy || self.seq_seen != 0 {
            ctx.request_repaint_after(Duration::from_millis(22));
        } else if !self.agent_url.is_empty() {
            // engine dark but the mirror configured: keep the mirror
            // row's state changes on screen
            ctx.request_repaint_after(Duration::from_millis(1000));
        }
    }
}

impl App {
    /// Swap both pollers onto the pair the dialog just kept: retire the
    /// running loops by flag, then start fresh ones.  The mirror loop
    /// only runs when a pair is configured.
    fn restart_pollers(&mut self) {
        self.poll_stop.store(true, Ordering::Relaxed);
        self.poll_stop = Arc::new(AtomicBool::new(false));
        {
            let stop = self.poll_stop.clone();
            let (base, key) = (self.base.clone(), self.key.clone());
            let shared = self.shared.clone();
            std::thread::spawn(move || api::poll_loop(&base, &key, &shared, &stop));
        }
        self.agent_stop.store(true, Ordering::Relaxed);
        self.agent_stop = Arc::new(AtomicBool::new(false));
        if !self.agent_url.is_empty() {
            let stop = self.agent_stop.clone();
            let (base, pass) = (self.agent_url.clone(), self.agent_pass.clone());
            let shared = self.agent.clone();
            std::thread::spawn(move || agent::poll_loop(&base, &pass, &shared, &stop));
        } else {
            *self.agent.lock().unwrap() = None;
        }
    }
}

const PILL_NAMES: [&str; 5] = ["Requests", "Stats", "Slots", "Hardware", "Server"];

/// labelledBar's legend row (product _SegLabels): each segment's name over
/// its value, placed at the segment's start; a label that would collide is
/// skipped (bar only), the last one keeps the right end when it would not
/// fit after the others.
fn seg_labels(ui: &mut egui::Ui, bar: egui::Rect, parts: &[(&str, f64)], total: f64) {
    let (row, _) = ui.allocate_exact_size(Vec2::new(bar.width(), 34.0), egui::Sense::hover());
    let t = total.max(1.0);
    let last = parts.len().saturating_sub(1);
    let mut at = 0.0f64;
    let mut prev_end = f32::MIN;
    for (i, (name, val)) in parts.iter().enumerate() {
        let frac = *val / t;
        let need = (name.chars().count().max(4) as f32) * 7.0 + 10.0;
        let mut x = bar.min.x + (at as f32) * bar.width();
        at += frac;
        if i == last {
            if x + need > row.max.x {
                x = row.max.x - need;
            }
        } else if x < prev_end + 6.0 {
            continue; // too narrow for its label: the bar keeps it
        }
        prev_end = x + need;
        let body = ui.style().text_styles[&egui::TextStyle::Body].clone();
        ui.painter().text(
            egui::pos2(x, row.min.y),
            egui::Align2::LEFT_TOP,
            *name,
            body.clone(),
            C(palette::FG3),
        );
        // the product draws segment values in FG, names in FG3
        ui.painter().text(
            egui::pos2(x, row.min.y + 16.0),
            egui::Align2::LEFT_TOP,
            format!("{:.1}", val),
            body,
            C(palette::FG),
        );
    }
}

/// The uncached part of a request's prompt (formatters.read_of).
fn read_of(r: &Value) -> f64 {
    r.get("prompt_tokens")
        .and_then(|x| x.as_f64())
        .unwrap_or(0.0)
        - r.get("reused").and_then(|x| x.as_f64()).unwrap_or(0.0)
}

/// Tokens per second the request read its prompt at (formatters.read_rate).
fn read_rate_of(r: &Value) -> f64 {
    let ms = r.get("prompt_ms").and_then(|x| x.as_f64()).unwrap_or(0.0);
    if ms <= 0.0 {
        0.0
    } else {
        read_of(r) / (ms / 1000.0)
    }
}

fn slot_sub(total: f64, active: f64) -> String {
    if total > 1.0 {
        if active > 0.0 {
            format!("{} slots · {} busy", total as u32, active as u32)
        } else {
            format!("{} slots · idle", total as u32)
        }
    } else {
        format!("1 slot · {}", if active > 0.0 { "busy" } else { "idle" })
    }
}

fn hero_col(ui: &mut egui::Ui, key: &str, qual: &str, value: &str, unit: &str, col: Color32) {
    ui.horizontal(|ui| {
        ui.colored_label(C(palette::FG3), key);
        ui.colored_label(C(palette::FG3), qual);
    });
    ui.horizontal(|ui| {
        ui.label(
            RichText::new(value)
                .size(42.0)
                .family(FontFamily::Monospace)
                .color(col),
        );
        ui.add_space(6.0);
        ui.colored_label(C(palette::FG3), unit);
    });
}

const NICE_STEPS: [f64; 27] = [
    10.0, 20.0, 50.0, 100.0, 120.0, 150.0, 160.0, 200.0, 250.0, 300.0, 400.0, 500.0, 600.0, 800.0,
    1000.0, 1200.0, 1500.0, 2000.0, 3000.0, 4000.0, 5000.0, 8000.0, 10000.0, 16000.0, 20000.0,
    32000.0, 50000.0,
];

/// console-kit's nice: the first step at least 1.15x the value.
fn nice(v: f64) -> f64 {
    NICE_STEPS
        .iter()
        .find(|s| **s >= v * 1.15)
        .copied()
        .unwrap_or_else(|| (v * 1.15 / 10000.0).ceil() * 10000.0)
}

/// hero figure heat tint: the ember ramp only while the engine moves.
fn heat_col(v: f64, best: f64, live: bool) -> Color32 {
    if !live {
        return C(palette::FG);
    }
    let top = ((best.max(v) * 1.1) / 100.0).ceil() * 100.0;
    let top = top.max(400.0);
    let t = (v / top).clamp(0.56, 1.0);
    palette::heat_at(t as f32)
}

fn foot(ui: &mut egui::Ui, k: &str, v: &str) {
    ui.vertical(|ui| {
        ui.colored_label(C(palette::FG3), k);
        ui.colored_label(C(palette::FG2), v);
    });
}

fn spark_vals(h: &[f64]) -> Vec<f64> {
    tail60(h).to_vec()
}

fn metric_row(
    ui: &mut egui::Ui,
    name: &str,
    mid: &str,
    right: &str,
    vals: Vec<f64>,
    col: Color32,
    lo: f64,
    hi: f64,
    hline: bool,
) {
    ui.horizontal(|ui| {
        ui.colored_label(C(palette::FG2), name);
        ui.colored_label(C(palette::FG3), mid);
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            ui.colored_label(C(palette::FG), right);
        });
    });
    spark(ui, &vals, col, lo, hi, hline, 48.0);
    ui.add_space(4.0);
}

/// sbChart parity: fixed-axis line with a per-segment gradient tint
/// (.16 at the segment top fading to .02 at the bottom), the LINE base
/// line at the bottom, the dashed BASALT_500 limit line when asked, and
/// None breaking both the line and the fill like the product's sbChart.
pub fn spark_opt(
    ui: &mut egui::Ui,
    vals: &[Option<f64>],
    col: Color32,
    lo: f64,
    hi: f64,
    hline: bool,
    h: f32,
) {
    let w = ui.available_width().min(600.0);
    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, h), egui::Sense::hover());
    if vals.len() < 2 || hi <= lo {
        return;
    }
    let span = hi - lo;
    let n = vals.len() as f32 - 1.0;
    let pt = |i: usize, v: f64| {
        let frac = ((100.0 - (v - lo) / span * 100.0).clamp(1.0, 99.0)) as f32;
        egui::pos2(
            rect.min.x + rect.width() * (i as f32 / n),
            rect.min.y + frac / 100.0 * rect.height(),
        )
    };
    // the base line runs along the bottom edge, not corner to corner
    ui.painter().add(egui::epaint::Shape::LineSegment {
        points: [
            egui::pos2(rect.min.x, rect.max.y),
            egui::pos2(rect.max.x, rect.max.y),
        ],
        stroke: Stroke::new(1.0_f32, C(palette::LINE)),
    });
    if hline {
        let y = rect.min.y + 1.0;
        let mut x = rect.min.x;
        while x < rect.max.x {
            let x2 = (x + 2.0).min(rect.max.x);
            ui.painter().add(egui::epaint::Shape::LineSegment {
                points: [egui::pos2(x, y), egui::pos2(x2, y)],
                stroke: Stroke::new(1.0_f32, C(palette::BASALT_500)),
            });
            x = x2 + 3.0;
        }
    }
    // accent tint when the stroke is accent, grey otherwise
    let tint: (u8, u8, u8) = if col == C(palette::ACCENT) {
        (255, 122, 61)
    } else {
        (154, 164, 173)
    };
    // split into runs at None; each run fills its own gradient box
    let mut runs: Vec<Vec<egui::Pos2>> = Vec::new();
    let mut run: Vec<egui::Pos2> = Vec::new();
    for (i, v) in vals.iter().enumerate() {
        match v {
            Some(v) => run.push(pt(i, *v)),
            None => {
                if run.len() > 1 {
                    runs.push(std::mem::take(&mut run));
                }
            }
        }
    }
    if run.len() > 1 {
        runs.push(run);
    }
    for seg in &runs {
        let top = seg.iter().map(|p| p.y).fold(f32::MAX, f32::min);
        let ramp = |y: f32| {
            let fr = if rect.max.y > top {
                (y - top) / (rect.max.y - top)
            } else {
                0.0
            };
            0.16 + (0.02 - 0.16) * fr.clamp(0.0, 1.0)
        };
        let mut mesh = egui::epaint::Mesh::default();
        for pair in seg.windows(2) {
            let (a, b) = (pair[0], pair[1]);
            let base = mesh.vertices.len() as u32;
            for (p, bot) in [(a, false), (b, false), (a, true), (b, true)] {
                let alpha = if bot { 0.02 } else { ramp(p.y) };
                mesh.vertices.push(egui::epaint::Vertex {
                    pos: egui::pos2(p.x, if bot { rect.max.y } else { p.y }),
                    uv: egui::pos2(0.0, 0.0),
                    color: Color32::from_rgba_unmultiplied(
                        tint.0,
                        tint.1,
                        tint.2,
                        (alpha * 255.0) as u8,
                    ),
                });
            }
            mesh.indices.extend_from_slice(&[
                base,
                base + 1,
                base + 2,
                base + 1,
                base + 3,
                base + 2,
            ]);
        }
        if !mesh.vertices.is_empty() {
            ui.painter().add(egui::epaint::Shape::Mesh(mesh));
        }
    }
    for pts in runs {
        ui.painter().add(egui::epaint::PathShape {
            points: pts,
            closed: false,
            fill: Color32::TRANSPARENT,
            stroke: Stroke::new(1.5_f32, col),
        });
    }
}

/// The plain-f64 wrapper the Hardware view's rows call.
pub fn spark(ui: &mut egui::Ui, vals: &[f64], col: Color32, lo: f64, hi: f64, hline: bool, h: f32) {
    let opts: Vec<Option<f64>> = vals.iter().map(|v| Some(*v)).collect();
    spark_opt(ui, &opts, col, lo, hi, hline, h);
}

fn avg(v: &[f64]) -> f64 {
    if v.is_empty() {
        0.0
    } else {
        v.iter().sum::<f64>() / v.len() as f64
    }
}
fn minv(v: &[f64]) -> f64 {
    v.iter().cloned().fold(f64::MAX, f64::min).max(0.0)
}
fn maxv(v: &[f64]) -> f64 {
    v.iter().cloned().fold(0.0f64, f64::max)
}
fn mm_avg(h: &[f64], cur: f64, unit: &str) -> String {
    if h.is_empty() {
        return format!("{:.0}{}", cur, unit);
    }
    format!("Min {:.0} · Avg {:.0} {}", minv(h), avg(h), unit)
}

fn arg(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1).cloned())
}

/// The config dir the product keeps its connection in: basalt-monitor/
/// under XDG_CONFIG_HOME or ~/.config (on Windows ~ is USERPROFILE).
fn config_dir() -> std::path::PathBuf {
    let home = || {
        std::env::var_os("HOME")
            .or_else(|| std::env::var_os("USERPROFILE"))
            .map(std::path::PathBuf::from)
    };
    std::env::var_os("XDG_CONFIG_HOME")
        .map(std::path::PathBuf::from)
        .or_else(|| home().map(|h| h.join(".config")))
        .unwrap_or_default()
        .join("basalt-monitor")
}

/// The product's connection conf — {"url", "key"} — same expansion the
/// product uses.  Lets the spike dial whatever the product on this
/// device is configured for, zero-config.
fn product_conf() -> (String, String) {
    let data = std::fs::read_to_string(config_dir().join("config.json"))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok());
    let field = |d: &Value, k: &str| d.get(k).and_then(|v| v.as_str()).unwrap_or("").to_string();
    match &data {
        Some(d) => (field(d, "url"), field(d, "key")),
        None => (String::new(), String::new()),
    }
}

/// Window geometry is sane when the size is plausible and the position
/// finite; load and save both check.
fn geo_sane(g: (f32, f32, f32, f32)) -> bool {
    (400.0..=8000.0).contains(&g.0)
        && (400.0..=8000.0).contains(&g.1)
        && g.2.is_finite()
        && g.3.is_finite()
}

/// The spike's own settings file beside the product's config.json and
/// agent.json: window geometry, so the window reopens where it was left
/// (2026-12-26).  Geometry cannot live in config.json — the product's
/// save rewrites that with {url, key} only.
fn load_spike_geo() -> Option<(f32, f32, f32, f32)> {
    let data = std::fs::read_to_string(config_dir().join("spike.json"))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())?;
    let f = |k: &str| data.get(k).and_then(|v| v.as_f64()).map(|x| x as f32);
    let g = (f("inner_w")?, f("inner_h")?, f("x")?, f("y")?);
    geo_sane(g).then_some(g)
}

fn save_spike_geo(g: (f32, f32, f32, f32)) {
    let dir = config_dir();
    let _ = std::fs::create_dir_all(&dir);
    let body = serde_json::json!({
        "inner_w": g.0,
        "inner_h": g.1,
        "x": g.2,
        "y": g.3,
    })
    .to_string();
    let _ = std::fs::write(dir.join("spike.json"), body);
}

/// conf.py save's shape: atomic tmp + rename, mode 0600, never raises.
fn save_conf(url: &str, key: &str) {
    let dir = config_dir();
    let _ = std::fs::create_dir_all(&dir);
    let tmp = dir.join(format!("config.json.{}.tmp", std::process::id()));
    let body = serde_json::json!({ "url": url, "key": key }).to_string();
    if std::fs::write(&tmp, body).is_ok() {
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
        }
        let _ = std::fs::rename(&tmp, dir.join("config.json"));
    }
}

/// The mirror pair lives beside the product conf, not inside it: the
/// product's save rewrites config.json with {url, key} only, so a shared
/// file would get clobbered.  An empty pair removes the file — the
/// mirror switches off.
fn save_agent(url: &str, password: &str) {
    let path = config_dir().join("agent.json");
    if url.is_empty() {
        let _ = std::fs::remove_file(path);
        return;
    }
    let _ = std::fs::create_dir_all(config_dir());
    let body = serde_json::json!({ "url": url, "password": password }).to_string();
    let _ = std::fs::write(&path, body);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600));
    }
}

fn load_agent() -> (String, String) {
    let data = std::fs::read_to_string(config_dir().join("agent.json"))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok());
    match data {
        Some(d) => (
            d.get("url")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            d.get("password")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
        ),
        None => (String::new(), String::new()),
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let report = args.iter().any(|a| a == "--report");
    let conf = product_conf();
    let base = arg(&args, "--base").unwrap_or_else(|| {
        if conf.0.is_empty() {
            "http://127.0.0.1:8080".into()
        } else {
            conf.0.clone()
        }
    });
    let key = match arg(&args, "--key-file") {
        Some(kf) => std::fs::read_to_string(&kf)
            .map(|k| k.trim().to_string())
            .unwrap_or_default(),
        None if !conf.1.is_empty() => conf.1,
        None => std::fs::read_to_string("/mnt/data/strata/api-key.txt")
            .map(|k| k.trim().to_string())
            .unwrap_or_default(),
    };
    let (a_url, a_pass) = load_agent();
    let shared = api::new_shared();
    let agent_shared = agent::new_shared();
    let poll_stop = Arc::new(AtomicBool::new(false));
    let agent_stop = Arc::new(AtomicBool::new(false));
    {
        let b = base.clone();
        let k = key.clone();
        let sh = shared.clone();
        let st = poll_stop.clone();
        std::thread::spawn(move || api::poll_loop(&b, &k, &sh, &st));
    }
    if !a_url.is_empty() {
        let b = a_url.clone();
        let p = a_pass.clone();
        let sh = agent_shared.clone();
        let st = agent_stop.clone();
        std::thread::spawn(move || agent::poll_loop(&b, &p, &sh, &st));
    }
    // reopen where the window was left: spike.json beside the confs
    let geo = load_spike_geo();
    let mut opts = eframe::NativeOptions::default();
    let mut viewport = egui::ViewportBuilder::default().with_title("Basalt monitor (rust spike)");
    // the house mark on taskbar/preview — without this eframe falls back
    // to its built-in white "e" (the winres exe icon only covers Explorer)
    if let Ok(ic) = eframe::icon_data::from_png_bytes(include_bytes!("../icon.png")) {
        viewport = viewport.with_icon(std::sync::Arc::new(ic));
    }
    viewport = match geo {
        Some((w, h, x, y)) => viewport.with_inner_size([w, h]).with_position([x, y]),
        None => viewport.with_inner_size([1280.0, 800.0]),
    };
    opts.viewport = viewport;
    let app = App {
        shared,
        seq_seen: 0,
        view: View::empty(),
        tier: vec![],
        recent: vec![],
        routed: vec![],
        field: heat::HeatField::new(0),
        field_n: 0,
        raster: map::Raster::new(),
        last: None,
        report,
        first_frame: None,
        tab: 3, // start on Hardware, the spike's first view
        base,
        key,
        agent: agent_shared,
        agent_url: a_url,
        agent_pass: a_pass,
        poll_stop,
        agent_stop,
        connect_open: false,
        f_url: String::new(),
        f_key: String::new(),
        show_key: false,
        f_agent_url: String::new(),
        f_agent_pass: String::new(),
        connect_err: String::new(),
        geo_saved: geo,
        geo_seen: None,
        geo_pending: None,
        data: model::Data::default(),
        figs: std::collections::HashMap::new(),
        req_recent: 5,
    };
    eframe::run_native(
        "basalt-monitor-spike",
        opts,
        Box::new(move |cc| {
            let mut vis = egui::Visuals::dark();
            vis.window_fill = C(palette::BG);
            vis.panel_fill = C(palette::BG);
            // the dialog's entries: a raised fill plus a grey outline.
            // On the near-black window the default SURFACE fill and the
            // theme's transparent stroke made them read as bare window —
            // "can't see the fields" on the laptop, 2026-12-26.
            vis.extreme_bg_color = C(palette::RAISED);
            vis.widgets.inactive.bg_stroke = Stroke::new(1.0, C(palette::GREY_50));
            cc.egui_ctx.set_visuals(vis);
            Box::new(app)
        }),
    )
    .unwrap();
}
