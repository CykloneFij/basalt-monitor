//! Heat state for the expert map — ported from heat.py.
//! Rise fast (tau .25 s), cool slow (tau 1.4 s); Poisson sparks at each
//! cell's own rate; the busiest send a hex ripple.

pub struct HeatField {
    pub n: usize,
    pub heat: Vec<f32>,
    pub spark: Vec<f32>,
    pub rate: Option<Vec<f32>>,
    base: f32,
    scale: f32,
    spr: f32,
    rip: Vec<(usize, f32)>,
    rng: u64,
}

impl HeatField {
    pub fn new(n: usize) -> Self {
        HeatField {
            n,
            heat: vec![0.0; n],
            spark: vec![0.0; n],
            rate: None,
            base: 0.0,
            scale: 1.0,
            spr: 0.0,
            rip: Vec::new(),
            rng: 0x2545F4914F6CDD1D,
        }
    }

    fn rnd(&mut self) -> f64 {
        // xorshift64*
        let mut x = self.rng;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.rng = x;
        ((x.wrapping_mul(0x2545F4914F6CDD1D) >> 11) as f64) / (1u64 << 53) as f64
    }

    pub fn feed(&mut self, rates: &[f64]) {
        if rates.is_empty() || rates.len() != self.n {
            self.rate = None;
            self.rip.clear();
            return;
        }
        let mut all: Vec<f32> = rates.iter().map(|v| (*v).max(0.0) as f32).collect();
        self.rate = Some(all.clone());
        all.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let m = all.len();
        self.base = all[(m as f32 * 0.3) as usize];
        let top = all[((m as f32 * 0.97) as usize).min(m - 1)];
        self.scale = (top - self.base).max(1.0);
        self.spr = all.iter().sum::<f32>();
    }

    fn target(&self, i: usize) -> f32 {
        match &self.rate {
            None => 0.0,
            Some(r) => (((r[i] - self.base) / self.scale)).clamp(0.0, 1.0),
        }
    }

    /// One frame, dt seconds after the last. True while anything is alive.
    pub fn step(&mut self, dt: f32) -> bool {
        let up = 1.0 - (-(dt as f64 / 0.25)).exp() as f32;
        let down = 1.0 - (-(dt as f64 / 1.4)).exp() as f32;
        let fade = (-(dt as f64 / 0.28)).exp() as f32;
        let k = if let Some(ref r) = self.rate {
            if self.spr > 0.0 {
                (70.0 / self.spr).min(1.0)
            } else {
                0.0
            }
        } else {
            0.0
        };
        let mut busy = false;
        let rate = self.rate.clone();
        for i in 0..self.n {
            let t = self.target(i);
            let mut h = self.heat[i];
            h += (t - h) * (if t > h { up } else { down });
            self.heat[i] = h;
            let mut s = self.spark[i] * fade;
            if k > 0.0 {
                if let Some(ref r) = rate {
                    if r[i] > 0.0 && self.rnd() < (r[i] as f64) * (k as f64) * (dt as f64) {
                        s = 1.0;
                        if t > 0.6 && self.rip.len() < 10 && self.rnd() < 0.12 {
                            self.rip.push((i, 0.0));
                        }
                    }
                }
            }
            self.spark[i] = s;
            if h.max(s * 0.9) > 0.01 {
                busy = true;
            }
        }
        self.rip.retain_mut(|r| {
            r.1 += dt / 0.9;
            r.1 < 1.0
        });
        busy || !self.rip.is_empty() || (self.rate.is_some() && self.spr > 0.0)
    }

    pub fn ripples(&self) -> &[(usize, f32)] {
        &self.rip
    }
}