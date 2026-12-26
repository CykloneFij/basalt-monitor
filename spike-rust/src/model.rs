//! The records the four non-Hardware views read, parsed straight off the
//! raw /metrics and /slots JSON — the product has no normalization layer
//! either (client.py returns it raw), so the parse mirrors the product's
//! field reads 1:1.
use serde_json::Value;
use std::collections::HashMap;

pub fn num(v: Option<&Value>) -> Option<f64> {
    v.and_then(|x| x.as_f64())
}

fn s(v: Option<&Value>) -> String {
    match v {
        Some(Value::String(t)) => t.clone(),
        Some(Value::Number(n)) => n.to_string(),
        _ => String::new(),
    }
}

fn arr<'a>(v: &'a Value, key: &str) -> Option<&'a Vec<Value>> {
    v.get(key).and_then(|x| x.as_array())
}

fn nums(v: Option<&Value>) -> Vec<Option<f64>> {
    v.and_then(|x| x.as_array())
        .map(|a| a.iter().map(|x| x.as_f64()).collect())
        .unwrap_or_default()
}

pub struct QItem {
    pub api: String,
    pub prompt_tokens: Option<f64>,
    pub waited_s: Option<f64>,
}

pub struct Req {
    pub id: String,
    pub time: Option<f64>,
    pub model: String,
    pub slot: Option<i64>,
    pub path: String,
    pub finish: String,
    pub prompt_tokens: Option<f64>,
    pub reused: Option<f64>,
    pub output_tokens: Option<f64>,
    pub decode_tok_s: Option<f64>,
    pub duration_s: Option<f64>,
    pub ttft_s: Option<f64>,
    pub prompt_ms: Option<f64>,
    pub hit_rate: Option<f64>,
    pub draft_len: Option<f64>,
    pub drafts_offered: Option<f64>,
    pub drafts_accepted: Option<f64>,
}

pub struct Model {
    pub state: String,
    pub model: String,
    pub elapsed_s: Option<f64>,
    pub tok_s: Option<f64>,
    pub generated: Option<f64>,
}

pub struct Live {
    pub state: String,
    pub tok_s: Option<f64>,
    pub prefill: Option<f64>,
    // the single-slot live row reads elapsed/generated off `live` itself
    pub elapsed_s: Option<f64>,
    pub generated: Option<f64>,
    pub queued: f64,
    pub queue: Vec<QItem>,
    pub slots_total: f64,
    pub slots_active: f64,
    pub models: Option<Vec<Model>>,
    pub phase: String,
}

#[derive(Clone)]
pub struct Hit {
    pub vram: Option<f64>,
    pub peer: Option<f64>,
    pub cpu: Option<f64>,
    pub lookups_s: Option<f64>,
    pub peer_s: Option<f64>,
    pub ram_s: Option<f64>,
}

pub struct Slot {
    pub id: i64,
    pub processing: bool,
    pub state: String,
    pub api: String,
    pub tok_s: Option<f64>,
    pub prefill_done: Option<f64>,
    pub prompt_tokens: Option<f64>,
    pub reused: Option<f64>,
    pub generated: Option<f64>,
    pub ttft_s: Option<f64>,
    pub path: String,
    pub max_tokens: Option<f64>,
    pub started: Option<f64>,
    pub prompt_ms: Option<f64>,
    pub n_ctx: Option<f64>,
    pub ctx_used: Option<f64>,
    pub draft_len: Option<f64>,
    pub drafts_offered: Option<f64>,
    pub drafts_accepted: Option<f64>,
    pub accept_pos: Vec<Option<f64>>,
    pub accept_hist: Vec<Option<f64>>,
    pub hit: Option<Hit>,
}

/// A key the server omits this tick keeps its last non-None value per slot
/// id (_FIG_KEYS memory), so drafting/expert sections never vanish.
#[derive(Default, Clone)]
pub struct SlotFig {
    pub accept_pos: Vec<Option<f64>>,
    pub draft_len: Option<f64>,
    pub drafts_offered: Option<f64>,
    pub drafts_accepted: Option<f64>,
    pub hit: Option<Hit>,
}

pub struct Totals {
    pub requests: f64,
    pub since: f64,
    pub written: f64,
    pub prompt: f64,
    pub reused: f64,
    pub prompt_ms: f64,
    pub decode_ms: f64,
}

pub struct Conv {
    pub parked: f64,
    pub bytes: f64,
    pub evictions: Option<f64>,
    pub refused: Option<f64>,
    pub restored: Option<f64>,
    pub restored_ms: Option<f64>,
}

pub struct Data {
    pub live: Live,
    pub reqs: Vec<Req>,
    /// the raw m["requests"] length — the product's Requests pill count
    pub reqs_all: usize,
    pub slots: Vec<Slot>,
    /// the m["hardware"]["gpus"] length — the product's GPU pill count
    pub ngpus: usize,
    /// per-slot decode series, newest at the right, None-padded to 60
    pub slot_tok: Vec<Vec<Option<f64>>>,
    pub totals: Option<Totals>,
    pub conv: Option<Conv>,
    pub best_dec: Option<f64>,
    pub best_pre: Option<f64>,
    pub started: f64,
    pub engine_commit: String,
}

impl Default for Data {
    fn default() -> Self {
        Data {
            live: Live {
                state: String::new(),
                tok_s: None,
                prefill: None,
                elapsed_s: None,
                generated: None,
                queued: 0.0,
                queue: vec![],
                slots_total: 1.0,
                slots_active: 0.0,
                models: None,
                phase: String::new(),
            },
            reqs: vec![],
            reqs_all: 0,
            slots: vec![],
            ngpus: 0,
            slot_tok: vec![],
            totals: None,
            conv: None,
            best_dec: None,
            best_pre: None,
            started: 0.0,
            engine_commit: String::new(),
        }
    }
}

fn parse_req(r: &Value) -> Req {
    Req {
        id: s(r.get("id")),
        time: num(r.get("time")),
        model: s(r.get("model")),
        slot: r.get("slot").and_then(|x| x.as_f64()).map(|v| v as i64),
        path: s(r.get("path")),
        finish: s(r.get("finish")),
        prompt_tokens: num(r.get("prompt_tokens")),
        reused: num(r.get("reused")),
        output_tokens: num(r.get("output_tokens")),
        decode_tok_s: num(r.get("decode_tok_s")),
        duration_s: num(r.get("duration_s")),
        ttft_s: num(r.get("ttft_s")),
        prompt_ms: num(r.get("prompt_ms")),
        hit_rate: num(r.get("hit_rate")),
        draft_len: num(r.get("draft_len")),
        drafts_offered: num(r.get("drafts_offered")),
        drafts_accepted: num(r.get("drafts_accepted")),
    }
}

fn parse_slot(v: &Value) -> Slot {
    let hit = v.get("hit").filter(|h| h.is_object()).map(|h| Hit {
        vram: num(h.get("vram")),
        peer: num(h.get("peer")),
        cpu: num(h.get("cpu")),
        lookups_s: num(h.get("lookups_s")),
        peer_s: num(h.get("peer_s")),
        ram_s: num(h.get("ram_s")),
    });
    Slot {
        id: num(v.get("id")).unwrap_or(0.0) as i64,
        processing: v
            .get("is_processing")
            .and_then(|x| x.as_bool())
            .unwrap_or(false),
        state: s(v.get("state")),
        api: s(v.get("api")),
        tok_s: num(v.get("tok_s")),
        prefill_done: num(v.get("prefill_done")),
        prompt_tokens: num(v.get("prompt_tokens")),
        reused: num(v.get("reused")),
        generated: num(v.get("generated")),
        ttft_s: num(v.get("ttft_s")),
        path: s(v.get("path")),
        max_tokens: num(v.get("max_tokens")),
        started: num(v.get("started")),
        prompt_ms: num(v.get("prompt_ms")),
        n_ctx: num(v.get("n_ctx")),
        ctx_used: num(v.get("ctx_used")),
        draft_len: num(v.get("draft_len")),
        drafts_offered: num(v.get("drafts_offered")),
        drafts_accepted: num(v.get("drafts_accepted")),
        accept_pos: nums(v.get("accept_pos")),
        accept_hist: nums(v.get("accept_hist")),
        hit,
    }
}

/// Parse the records the four views read. `sl` is the raw /slots list.
pub fn parse(m: &Value, sl: &Value) -> Data {
    let mut d = Data::default();
    let live = m.get("live").filter(|x| x.is_object());
    if let Some(l) = live {
        d.live.state = s(l.get("state"));
        d.live.tok_s = num(l.get("tok_s"));
        d.live.prefill = num(l.get("prefill_tok_s_mean"));
        d.live.elapsed_s = num(l.get("elapsed_s"));
        d.live.generated = num(l.get("generated"));
        d.live.queued = num(l.get("queued")).unwrap_or(0.0);
        d.live.slots_total = num(l.get("slots").and_then(|x| x.get("total"))).unwrap_or(1.0);
        d.live.slots_active = num(l.get("slots").and_then(|x| x.get("active"))).unwrap_or(0.0);
        d.live.phase = s(l.get("phase"));
        d.live.queue = arr(l, "queue")
            .map(|a| {
                a.iter()
                    .map(|q| QItem {
                        api: s(q.get("api")),
                        prompt_tokens: num(q.get("prompt_tokens")),
                        waited_s: num(q.get("waited_s")),
                    })
                    .collect()
            })
            .unwrap_or_default();
        d.live.models = arr(l, "models").map(|a| {
            a.iter()
                .map(|x| Model {
                    state: s(x.get("state")),
                    model: s(x.get("model")),
                    elapsed_s: num(x.get("elapsed_s")),
                    tok_s: num(x.get("tok_s")),
                    generated: num(x.get("generated")),
                })
                .collect()
        });
    }
    // loaded_requests stands in for requests when the engine lists models
    let listed = if d.live.models.is_some() {
        arr(m, "loaded_requests")
    } else {
        arr(m, "requests")
    };
    d.reqs = listed
        .map(|a| a.iter().map(parse_req).collect())
        .unwrap_or_default();
    d.reqs_all = arr(m, "requests").map(|a| a.len()).unwrap_or(0);
    d.ngpus = m
        .get("hardware")
        .and_then(|h| h.get("gpus"))
        .and_then(|a| a.as_array())
        .map(|a| a.len())
        .unwrap_or(0);
    d.slots = sl
        .as_array()
        .map(|a| a.iter().map(parse_slot).collect())
        .unwrap_or_default();
    let tok = m
        .get("history")
        .and_then(|h| h.get("slot_tok_s"))
        .and_then(|x| x.as_array());
    d.slot_tok = tok
        .map(|a| {
            a.iter()
                .map(|row| {
                    crate::fmts::tail60_opt(
                        &row.as_array()
                            .map(|c| c.iter().map(|x| x.as_f64()).collect::<Vec<_>>())
                            .unwrap_or_default(),
                    )
                })
                .collect()
        })
        .unwrap_or_default();
    let t = m.get("totals");
    d.totals = t
        .filter(|t| num(t.get("requests")).is_some())
        .map(|t| Totals {
            requests: num(t.get("requests")).unwrap_or(0.0),
            since: num(t.get("since")).unwrap_or(0.0),
            written: num(t.get("written")).unwrap_or(0.0),
            prompt: num(t.get("prompt")).unwrap_or(0.0),
            reused: num(t.get("reused")).unwrap_or(0.0),
            prompt_ms: num(t.get("prompt_ms")).unwrap_or(0.0),
            decode_ms: num(t.get("decode_ms")).unwrap_or(0.0),
        });
    let c = m.get("conversation").filter(|x| x.is_object());
    d.conv = c.map(|c| Conv {
        parked: num(c.get("parked")).unwrap_or(0.0),
        bytes: num(c.get("bytes")).unwrap_or(0.0),
        evictions: num(c.get("evictions")),
        refused: num(c.get("refused")),
        restored: num(c.get("restored")),
        restored_ms: num(c.get("restored_ms")),
    });
    let best = m.get("best");
    d.best_dec = best
        .and_then(|b| b.get("decode"))
        .and_then(|x| num(x.get("tok_s")));
    d.best_pre = best
        .and_then(|b| b.get("prefill"))
        .and_then(|x| num(x.get("tok_s")));
    d.started = num(m.get("started")).unwrap_or(0.0);
    d.engine_commit = s(m.get("engine").and_then(|e| e.get("commit")));
    d
}

/// Fold each slot's non-None figure keys into the per-slot memory.
pub fn remember(figs: &mut HashMap<i64, SlotFig>, slots: &[Slot]) {
    for sl in slots {
        let e = figs.entry(sl.id).or_default();
        if !sl.accept_pos.is_empty() {
            e.accept_pos = sl.accept_pos.clone();
        }
        if sl.draft_len.is_some() {
            e.draft_len = sl.draft_len;
        }
        if sl.drafts_offered.is_some() {
            e.drafts_offered = sl.drafts_offered;
        }
        if sl.drafts_accepted.is_some() {
            e.drafts_accepted = sl.drafts_accepted;
        }
        if sl.hit.is_some() {
            e.hit = sl.hit.clone();
        }
    }
}
