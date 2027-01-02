//! 診断 (既定で働く、道筋は変えない): 外側の求解が時間の上限を `ENOMOTO_T_MIP_OVERRUN_WARN` 秒 (既定 2) より越えて返ったときだけ、
//! 終わり際の段の時刻の印を `MIP: WARNING: OVERRUN ...` の 1 行で出す (analysis/s100_overrun_20261219)。
//! rel240e の s100 4T で 600 秒の上限に対し 653 秒で返った回は、計測の台本が stderr を WARNING の行しか残さないため、どの段で
//! 越えたか分からなかった。印は外側の求解 (サブ MIP でない) の主と木のスレッドが置き、時刻は [`begin`] (solve_mip の求解の始め) から数える。
//! 印の数は `CAP` までで、それより後は捨てる (長い求解で増え続けないように)。出すのは越えたときだけなので、普段の出力は変わらない

use std::sync::Mutex;
use std::time::Instant;

const CAP: usize = 64;

/// 時間の上限を見る見張り ([`guard`]) が働いた回数
static GUARD: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

static STATE: Mutex<Option<(Instant, Vec<(String, f64)>)>> = Mutex::new(None);

thread_local! {
    /// 外側の求解の時間の上限の時刻 ([`begin`] が呼んだスレッドと、[`super::domain::own`] で包んだ仕事に置く。上限がなければ `None`)。スレッドごとにするのは、
    /// 同じプロセスで同時に走る別の求解 (cargo test) の上限を見ないため
    static LIMIT: std::cell::Cell<Option<Instant>> = const { std::cell::Cell::new(None) };
}

/// 外側の求解の始めに呼ぶ (前の求解の印を捨てる)
pub(crate) fn begin(time_limit: f64) {
    let now = Instant::now();
    if let Ok(mut g) = STATE.lock() {
        *g = Some((now, Vec::new()));
    }
    LIMIT.with(|c| c.set((time_limit.is_finite() && time_limit >= 0.0).then(|| now + std::time::Duration::from_secs_f64(time_limit))));
}

/// 外側の求解の時間の上限 (壁時計、[`begin`] の時刻から数える) を過ぎたか。後から足した前処理の見張り (LIFTSPP・PRELCG P の後片付け) が使う。
/// 止めの合図・手間の時計・サブ MIP の期限は見ない: 上限の内側では必ず偽なので、上限の内側の道筋は変わらない
pub(crate) fn past_limit() -> bool {
    LIMIT.with(|c| c.get()).is_some_and(|d| Instant::now() >= d)
}

/// [`past_limit`] か、このスレッドに止めの合図 ([`crate::cancel::halted`]) が来たか。上限の時刻は外側の求解の主のスレッドにしかないので、FJ の専用の
/// 前処理 (FJ_P3) のスレッドは合図で止める (合図の後の結果は使われない。ns1116954 4T でこのスレッドの LIFTSPP が合図の後も回り、上限を 5 秒
/// 越えていた。analysis/snpover_20261226 の 8 節)
pub(crate) fn past_limit_or_halted() -> bool {
    past_limit() || crate::cancel::halted()
}

/// 外側の求解の時間の上限の時刻 (診断 [`super::dyncount_pre::wall`] 用)
pub(crate) fn limit_at() -> Option<Instant> {
    LIMIT.with(|c| c.get())
}

/// 上限の時刻を別のスレッドへ写す (`ENOMOTO_MIP_ZEROSIDE` の子・[`super::domain::own`])。前の値を返す
pub(crate) fn set_limit(d: Option<Instant>) -> Option<Instant> {
    LIMIT.with(|c| c.replace(d))
}

/// 置いた上限を消す。上限は呼んだスレッドに残るので、求解の入口と出口で呼ぶ (同じスレッドで次に解く LP の前処理が見ないように)
pub(crate) fn clear() {
    LIMIT.with(|c| c.set(None));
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
    let g = GUARD.swap(0, std::sync::atomic::Ordering::Relaxed);
    if g > 0 {
        diag_log!("MIP: LATEGUARD: the time limit guards fired {g} times ({secs:.2}s of {limit:.2}s)");
    }
    let thr = tunable!("ENOMOTO_T_MIP_OVERRUN_WARN", 2.0, f64);
    if !(limit.is_finite() && secs > limit + thr) {
        return;
    }
    let s: Vec<String> = marks.iter().map(|(w, t)| format!("{w} {t:.2}")).collect();
    diag_log!("MIP: WARNING: OVERRUN {:?} returned {:.2}s after the time limit ({secs:.2}s of {limit:.2}s); marks [{}]", status, secs - limit, s.join(", "));
}

/// 前処理の段の終わりの印: この求解の前処理の期限 ([`super::presolve_secs_left`]) を過ぎてから終わった段だけ印を置く
/// (期限の内側では何もしない。サブ MIP (`SUBMIP_DEPTH` > 0) の中でも置かない)。どの段が期限を見ずに回り続けたかを OVERRUN の行で分けるため
pub(crate) fn late(what: &str) {
    if super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) != 0 {
        return;
    }
    if super::presolve_secs_left() == Some(0.0) {
        mark(what);
    }
}

/// 後から足した前処理の期限の見張り (LIFTSPP・PRELCG P の後片付け) が働いたときに呼ぶ。期限の内側の道筋を変えていないかを
/// 確かめるために数える ([`end`] が 1 行で出す。働かなければ何も出さない)
pub(crate) fn guard() {
    GUARD.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}
