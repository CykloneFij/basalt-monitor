//! The poller: same endpoints and pace as the product's client —
//! /v1/status, /slots and /metrics on a base tick, Bearer auth,
//! stdlib-style blocking ureq on its own thread.
use serde_json::Value;
use std::sync::{Arc, Mutex};
use std::time::Duration;

pub struct Snap {
    pub status: Value,
    pub metrics: Value,
    pub slots: Value,
    pub seq: u64,
}

pub type Shared = Arc<Mutex<Snap>>;

pub fn new_shared() -> Shared {
    Arc::new(Mutex::new(Snap {
        status: Value::Null,
        metrics: Value::Null,
        slots: Value::Null,
        seq: 0,
    }))
}

pub fn poll_loop(base: &str, key: &str, shared: &Shared) {
    // product pace (client.py): base tick 500 ms cold, fast tick 100 ms while
    // hot (data in hand, link healthy); one full collect every 5th fast tick.
    const BASE_MS: u64 = 500;
    const FAST_MS: u64 = 100;
    const EVERY: u64 = 5;
    let client = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(3))
        .build();
    let auth = format!("Bearer {}", key);
    let mut seq = 0u64;
    let mut tick = 0u64;
    let mut has_data = false;
    let mut healthy = false;
    loop {
        tick += 1;
        let hot = has_data && healthy;
        let full = !hot || tick % EVERY == 0;
        let got = if full {
            (|| -> Option<(Option<Value>, Value, Value)> {
                let s = client
                    .get(&format!("{}/v1/status", base))
                    .set("Authorization", &auth)
                    .call()
                    .ok()?
                    .into_json::<Value>()
                    .ok()?;
                let sl = client
                    .get(&format!("{}/slots", base))
                    .set("Authorization", &auth)
                    .call()
                    .ok()?
                    .into_json::<Value>()
                    .ok()?;
                let m = client
                    .get(&format!("{}/metrics", base))
                    .set("Authorization", &auth)
                    .call()
                    .ok()?
                    .into_json::<Value>()
                    .ok()?;
                Some((Some(s), sl, m))
            })()
        } else {
            (|| -> Option<(Option<Value>, Value, Value)> {
                let m = client
                    .get(&format!("{}/metrics", base))
                    .set("Authorization", &auth)
                    .call()
                    .ok()?
                    .into_json::<Value>()
                    .ok()?;
                Some((None, Value::Null, m))
            })()
        };
        match got {
            Some((status, slots, metrics)) => {
                healthy = true;
                has_data = true;
                seq += 1;
                let mut g = shared.lock().unwrap();
                if let Some(s) = status {
                    g.status = s;
                }
                // fast ticks fetch /metrics alone; the slots list holds over
                if !slots.is_null() {
                    g.slots = slots;
                }
                g.metrics = metrics;
                g.seq = seq;
            }
            None => healthy = false,
        }
        std::thread::sleep(Duration::from_millis(if hot { FAST_MS } else { BASE_MS }));
    }
}
