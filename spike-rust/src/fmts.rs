//! Formatters ported 1:1 from the product's formatters.py and panels.py
//! helpers: the number words the four views render must be the product's.
use std::time::{SystemTime, UNIX_EPOCH};

/// JS Math.round: floor(x + 0.5).
pub fn js_round(x: f64) -> f64 {
    (x + 0.5).floor()
}

/// fmt: comma-grouped with d decimals; "—" when not a number.
pub fn fmt(v: Option<f64>, d: u32) -> String {
    match v {
        Some(x) if x.is_finite() => {
            let s = format!("{:.*}", d as usize, x.abs());
            let (i, f) = match s.split_once('.') {
                Some(p) => (p.0.to_string(), p.1.to_string()),
                None => (s, String::new()),
            };
            let mut g = String::new();
            for (idx, ch) in i.chars().enumerate() {
                if idx > 0 && (i.chars().count() - idx) % 3 == 0 {
                    g.push(',');
                }
                g.push(ch);
            }
            let out = if f.is_empty() {
                g
            } else {
                format!("{}.{}", g, f)
            };
            if x < 0.0 {
                format!("-{}", out)
            } else {
                out
            }
        }
        _ => "—".to_string(),
    }
}

pub fn fmt0(v: Option<f64>) -> String {
    fmt(v, 0)
}

/// One decimal, trailing ".0" dropped.
pub fn trim1(v: f64) -> String {
    let s = format!("{:.1}", v);
    match s.strip_suffix(".0") {
        Some(t) => t.to_string(),
        None => s,
    }
}

/// JS-style number: no trailing ".0".
pub fn js_num(x: f64) -> String {
    if x == x.floor() && x.abs() < 1e15 {
        format!("{}", x as i64)
    } else {
        format!("{}", x)
    }
}

/// kt: 41.2k / 262k / 1M, plain JS-style below 1000.
pub fn kt(n: f64) -> String {
    if n >= 1e6 {
        format!("{}M", trim1(n / 1e6))
    } else if n >= 1e5 {
        format!("{}k", js_round(n / 1e3) as i64)
    } else if n >= 1e3 {
        format!("{:.1}k", n / 1e3)
    } else {
        js_num(n)
    }
}

/// kc: Mi-style M (/1048576), capital K below.
pub fn kc(n: f64) -> String {
    if n >= 1e6 {
        let q = n / 1048576.0;
        if q >= 10.0 {
            format!("{}M", js_round(q) as i64)
        } else {
            format!("{}M", trim1(q))
        }
    } else {
        kt(n).replace('k', "K")
    }
}

/// kn: kc at ≥1e6 else kt.
pub fn kn(n: f64) -> String {
    if n >= 1e6 {
        kc(n)
    } else {
        kt(n)
    }
}

/// lim: kt at ≥10000 else plain fmt.
pub fn lim(n: Option<f64>) -> String {
    match n {
        Some(v) if v >= 10000.0 => kt(v),
        Some(v) => fmt0(Some(v)),
        None => "—".to_string(),
    }
}

/// tick: 1.2M / 41.2k / 12k / 842.
pub fn tick(n: f64) -> String {
    if n >= 1e6 {
        format!("{}M", trim1(n / 1e6))
    } else if n >= 1000.0 {
        format!("{}k", trim1(n / 1000.0))
    } else {
        format!("{}", js_round(n) as i64)
    }
}

/// big: trim1 M at ≥1e6 else kt.
pub fn big(n: f64) -> String {
    if n >= 1e6 {
        format!("{}M", trim1(n / 1e6))
    } else {
        kt(n)
    }
}

/// The requests table's token word: 1.2M / 167k / 16.7k / rounded int.
pub fn tok(v: Option<f64>) -> String {
    match v {
        Some(n) if n >= 1e6 => format!("{:.1}M", n / 1e6),
        Some(n) if n >= 1e5 => format!("{}k", js_round(n / 1e3) as i64),
        Some(n) if n >= 1e3 => format!("{:.1}k", n / 1e3),
        Some(n) => format!("{}", js_round(n) as i64),
        None => "-".to_string(),
    }
}

/// dur: 42 s / 7 min / 1.3 h; "—" when not a number or ≤ 0.
pub fn dur(ms: Option<f64>) -> String {
    match ms {
        Some(v) if v > 0.0 && v < 60000.0 => format!("{} s", js_round(v / 1000.0) as i64),
        Some(v) if v >= 60000.0 && v < 3600000.0 => {
            format!("{} min", js_round(v / 60000.0) as i64)
        }
        Some(v) if v >= 3600000.0 => format!("{:.1} h", v / 3600000.0),
        _ => "—".to_string(),
    }
}

/// gib1: bytes to one decimal, "—" when not a number.
pub fn gib1(v: Option<f64>) -> String {
    match v {
        Some(b) if b.is_finite() => format!("{:.1}", b / (1i64 << 30) as f64),
        _ => "—".to_string(),
    }
}

pub fn p2(n: f64) -> String {
    format!("{:02}", n as i64)
}

/// mss: m:ss with the seconds zero-padded.
pub fn mss(s: f64) -> String {
    let t = s.max(0.0) as i64;
    format!("{}:{}", t / 60, p2((t % 60) as f64))
}

/// ep: strip /v1/, chat/completions becomes chat.
pub fn ep(path: &str) -> String {
    let p = path.strip_prefix("/v1/").unwrap_or(path);
    if p == "chat/completions" {
        "chat".to_string()
    } else {
        p.to_string()
    }
}

pub fn api_name(a: &str) -> String {
    match a {
        "openai" => "OpenAI".to_string(),
        "anthropic" => "Anthropic".to_string(),
        _ => a.to_string(),
    }
}

/// _secs: "12.3 s" or "-".
pub fn secs(v: Option<f64>) -> String {
    match v {
        Some(x) if x.is_finite() => format!("{:.1} s", x),
        _ => "-".to_string(),
    }
}

/// _pct_of: js_round(a / b * 100), 0 when b is zero.
pub fn pct_of(a: f64, b: f64) -> f64 {
    if b != 0.0 {
        js_round(a / b * 100.0)
    } else {
        0.0
    }
}

/// clock: local %H:%M:%S, "—" when falsy.
pub fn clock(epoch: f64) -> String {
    if epoch <= 0.0 {
        return "—".to_string();
    }
    match chrono::TimeZone::timestamp_opt(&chrono::Local, epoch as i64, 0).single() {
        Some(d) => d.format("%H:%M:%S").to_string(),
        None => "—".to_string(),
    }
}

/// when: "Dec 25, 2026, 09:05 PM" — the Counting since word.
pub fn when(epoch: f64) -> String {
    if epoch <= 0.0 {
        return "-".to_string();
    }
    match chrono::TimeZone::timestamp_opt(&chrono::Local, epoch as i64, 0).single() {
        Some(d) => d.format("%b %-d, %Y, %I:%M %p").to_string(),
        None => "-".to_string(),
    }
}

/// stats over the samples: (min, max, avg, last); None when empty.
pub fn stats(vals: &[f64]) -> Option<(f64, f64, f64, f64)> {
    if vals.is_empty() {
        return None;
    }
    let min = vals.iter().cloned().fold(f64::INFINITY, f64::min);
    let max = vals.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
    let avg = vals.iter().sum::<f64>() / vals.len() as f64;
    Some((min, max, avg, *vals.last().unwrap_or(&0.0)))
}

/// busy_stats: stats over the samples > 0 only.
pub fn busy_stats(vals: &[f64]) -> Option<(f64, f64, f64, f64)> {
    let pos: Vec<f64> = vals.iter().cloned().filter(|v| *v > 0.0).collect();
    stats(&pos)
}

/// The product's nice(): first STEP ≥ v*1.15, else ceiling to 10k.
pub fn nice(v: f64) -> f64 {
    const STEPS: [f64; 27] = [
        10.0, 20.0, 50.0, 100.0, 120.0, 150.0, 160.0, 200.0, 250.0, 300.0, 400.0, 500.0, 600.0,
        800.0, 1000.0, 1200.0, 1500.0, 2000.0, 3000.0, 4000.0, 5000.0, 8000.0, 10000.0, 16000.0,
        20000.0, 32000.0, 50000.0,
    ];
    let target = v * 1.15;
    for &s in STEPS.iter() {
        if s >= target {
            return s;
        }
    }
    (target / 10000.0).ceil() * 10000.0
}

/// tail60 over Option samples: last 60, leading None padding to 60.
pub fn tail60_opt(v: &[Option<f64>]) -> Vec<Option<f64>> {
    let n = v.len().min(60);
    let mut out: Vec<Option<f64>> = v[v.len() - n..].to_vec();
    while out.len() < 60 {
        out.insert(0, None);
    }
    out
}

/// now in epoch seconds.
pub fn now() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}
