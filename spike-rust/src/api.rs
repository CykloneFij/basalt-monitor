//! The poller: same endpoints and pace as the product's client —
//! /v1/status and /metrics on a base tick, Bearer auth, stdlib-style
//! blocking ureq on its own thread.
use serde_json::Value;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

pub struct Snap {
    pub status: Value,
    pub metrics: Value,
    pub seq: u64,
}

pub type Shared = Arc<Mutex<Snap>>;

pub fn new_shared() -> Shared {
    Arc::new(Mutex::new(Snap {
        status: Value::Null,
        metrics: Value::Null,
        seq: 0,
    }))
}

pub fn poll_loop(base: &str, key: &str, shared: &Shared) {
    let client = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(3))
        .build();
    let mut seq = 0u64;
    loop {
        let got = (|| -> Option<(Value, Value)> {
            let s = client
                .get(&format!("{}/v1/status", base))
                .set("Authorization", &format!("Bearer {}", key))
                .call()
                .ok()?
                .into_json::<Value>()
                .ok()?;
            let m = client
                .get(&format!("{}/metrics", base))
                .set("Authorization", &format!("Bearer {}", key))
                .call()
                .ok()?
                .into_json::<Value>()
                .ok()?;
            Some((s, m))
        })();
        if let Some((status, metrics)) = got {
            seq += 1;
            let mut g = shared.lock().unwrap();
            g.status = status;
            g.metrics = metrics;
            g.seq = seq;
        }
        std::thread::sleep(Duration::from_millis(2000));
    }
}