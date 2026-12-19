//! 診断 (既定で働く、道筋は変えない): 外側の求解が時間の上限を `ENOMOTO_T_MIP_OVERRUN_WARN` 秒 (既定 2) より越えて返ったときだけ、
//! 終わり際の段の時刻の印を `MIP: WARNING: OVERRUN ...` の 1 行で出す (analysis/s100_overrun_20261219)。
//! rel240e の s100 4T で 600 秒の上限に対し 653 秒で返った回は、計測の台本が stderr を WARNING の行しか残さないため、どの段で
//! 越えたか分からなかった。印は外側の求解 (サブ MIP でない) の主と木のスレッドが置き、時刻は [`begin`] (solve_mip の求解の始め) から数える。
//! 印の数は `CAP` までで、それより後は捨てる (長い求解で増え続けないように)。出すのは越えたときだけなので、普段の出力は変わらない

use std::sync::Mutex;
use std::time::Instant;

const CAP: usize = 64;

static STATE: Mutex<Option<(Instant, Vec<(String, f64)>)>> = Mutex::new(None);

/// 外側の求解の始めに呼ぶ (前の求解の印を捨てる)
pub(crate) fn begin() {
    if let Ok(mut g) = STATE.lock() {
        *g = Some((Instant::now(), Vec::new()));
    }
}

/// 段の印 (外側の求解の中だけ。サブ MIP からは呼ばない)。`what` は段の名前
pub(crate) fn mark(what: &str) {
    if let Ok(mut g) = STATE.lock() {
        if let Some((t0, v)) = g.as_mut() {
            if v.len() < CAP {
                let t = t0.elapsed().as_secs_f64();
                v.push((what.to_string(), t));
            }
        }
    }
}

/// 外側の求解の終わりに呼ぶ: `secs` (求解の秒) が `limit` を閾値より越えていれば、印を 1 行で出す。印は捨てる
pub(crate) fn end(secs: f64, limit: f64, status: &dyn std::fmt::Debug) {
    let marks = STATE.lock().ok().and_then(|mut g| g.take()).map(|(_, v)| v).unwrap_or_default();
    let thr = tunable!("ENOMOTO_T_MIP_OVERRUN_WARN", 2.0, f64);
    if !(limit.is_finite() && secs > limit + thr) {
        return;
    }
    let s: Vec<String> = marks.iter().map(|(w, t)| format!("{w} {t:.2}")).collect();
    eprintln!("MIP: WARNING: OVERRUN {:?} returned {:.2}s after the time limit ({secs:.2}s of {limit:.2}s); marks [{}]", status, secs - limit, s.join(", "));
}
