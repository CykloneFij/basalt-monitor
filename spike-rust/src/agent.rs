//! OpenCode mirror — the product's opencode.py port: Basic auth (the
//! username is fixed to "opencode"), a 2 s poll of /api/session,
//! liveness = time.busy > time.idle.  Three sustained failures hide the
//! header segment; a blip or two keeps the last state.
use serde_json::Value;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

/// What the header renders: None hides the mirror row.
pub type Shared = Arc<Mutex<Option<bool>>>;

pub fn new_shared() -> Shared {
    Arc::new(Mutex::new(None))
}

/// The Basic auth header value.  The product base64s "opencode:password"
/// with the stdlib; the spike keeps its dependency footprint as-is and
/// encodes directly — RFC 4648's alphabet is all it needs.
fn basic_auth(password: &str) -> String {
    const ALPHA: &[u8] =
        b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let raw = format!("opencode:{}", password).into_bytes();
    let mut out = String::with_capacity((raw.len() + 2) / 3 * 4);
    for c in raw.chunks(3) {
        let n = ((c[0] as u32) << 16)
            | ((*c.get(1).unwrap_or(&0)) as u32) << 8
            | (*c.get(2).unwrap_or(&0)) as u32;
        out.push(ALPHA[(n >> 18) as usize] as char);
        out.push(ALPHA[((n >> 12) & 63) as usize] as char);
        out.push(if c.len() > 1 {
            ALPHA[((n >> 6) & 63) as usize] as char
        } else {
            '='
        });
        out.push(if c.len() > 2 {
            ALPHA[(n & 63) as usize] as char
        } else {
            '='
        });
    }
    format!("Basic {}", out)
}

/// The session the host client would show: a busy one if any, else the
/// most recently updated.  Returns its liveness — the product's format B
/// renders program and state only, so the session title never reaches
/// the spike.
fn pick(data: &[Value]) -> Option<bool> {
    let busy = |s: &Value| -> bool {
        let t = s.get("time");
        let num = |k: &str| {
            t.and_then(|t| t.get(k))
                .and_then(|v| v.as_f64())
                .unwrap_or(0.0)
        };
        num("busy") > num("idle")
    };
    let pool: Vec<&Value> = data.iter().filter(|s| busy(s)).collect();
    let pool = if pool.is_empty() {
        data.iter().collect()
    } else {
        pool
    };
    let updated = |s: &Value| {
        s.get("time")
            .and_then(|t| t.get("updated"))
            .and_then(|v| v.as_f64())
            .unwrap_or(0.0)
    };
    let best = pool
        .into_iter()
        .max_by(|a, b| {
            updated(a)
                .partial_cmp(&updated(b))
                .unwrap_or(std::cmp::Ordering::Equal)
        })?;
    Some(busy(best))
}

/// The mirror's loop, off the UI thread — the product AgentPoller's shape
/// and pace (INTERVAL 2 s), plus a stop flag so the connect dialog can
/// swap the service pair underneath.
pub fn poll_loop(base: &str, password: &str, shared: &Shared, stop: &AtomicBool) {
    const INTERVAL_MS: u64 = 2000;
    let client = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(3))
        .build();
    let auth = basic_auth(password);
    let mut fails = 0u32;
    let mut last: Option<Option<bool>> = None;
    loop {
        let mut slept = 0u64;
        while slept < INTERVAL_MS && !stop.load(Ordering::Relaxed) {
            std::thread::sleep(Duration::from_millis(50));
            slept += 50;
        }
        if stop.load(Ordering::Relaxed) {
            return;
        }
        let got = (|| -> Option<Option<bool>> {
            let v: Value = client
                .get(&format!("{}/api/session", base))
                .set("Authorization", &auth)
                .call()
                .ok()?
                .into_json()
                .ok()?;
            let data = v.get("data").and_then(|d| d.as_array());
            let data: &[Value] = match data {
                Some(a) => a,
                None => &[],
            };
            Some(pick(data))
        })();
        match got {
            Some(seg) => {
                fails = 0;
                if Some(seg) != last {
                    last = Some(seg);
                    *shared.lock().unwrap() = seg;
                }
            }
            None => {
                fails += 1;
                if fails >= 3 && last != Some(None) {
                    // sustained outage: hide the segment
                    last = Some(None);
                    *shared.lock().unwrap() = None;
                }
                // a blip or two: the last segment stands
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn basic_auth_matches_the_product_s_encoding() {
        // vectors generated with the product's stdlib base64
        assert_eq!(basic_auth(""), "Basic b3BlbmNvZGU6");
        assert_eq!(basic_auth("pw"), "Basic b3BlbmNvZGU6cHc=");
        assert_eq!(
            basic_auth("password123!"),
            "Basic b3BlbmNvZGU6cGFzc3dvcmQxMjMh"
        );
        assert_eq!(basic_auth("a"), "Basic b3BlbmNvZGU6YQ==");
    }

    fn sess(title: &str, busy: f64, idle: f64, updated: f64) -> Value {
        serde_json::json!({
            "title": title,
            "time": { "busy": busy, "idle": idle, "updated": updated },
        })
    }

    #[test]
    fn pick_follows_the_product_s_rule() {
        // a busy one wins, even over a newer idle session
        let data = vec![sess("a", 5.0, 1.0, 10.0), sess("b", 1.0, 9.0, 99.0)];
        assert_eq!(pick(&data), Some(true));
        // none busy: the most recently updated decides
        let data = vec![sess("c", 1.0, 9.0, 5.0), sess("d", 2.0, 9.0, 7.0)];
        assert_eq!(pick(&data), Some(false));
        // empty list: hidden
        assert_eq!(pick(&[]), None);
    }
}