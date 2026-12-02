//! 前処理の限界の効率の記録 (analysis/factor_20261202、analysis/longpre_20261202 と共有)。
//!
//! 前処理の段 (縮約の回り・プロービングなど) ごとに (得 = 外した非零など, 手間 = [`crate::ticks::total`] の差) を、スレッドごとに貯める。
//! 限界の効率 ([`marginal`]) は「手間を払って成果を出した記録」の効率 (得 ÷ 手間) の最小 (利用者の判断、2026-12-02:
//! 前処理がすでに手間を払った最後の値段。成果 0 の記録は入れない。入れると限界が 0 になり、打ち切りの規則が働かなくなる)。
//! 得の単位は外した非零: 固定は列の非零の数、消えた行は行の非零の数、縮約の回りは回りの前後の非零の差。
//!
//! 貯めるのは [`start`] から [`take`]・[`reset`] まで (一番外の求解の前処理)。サブ MIP の前処理は [`pause`] の間は記録しない。

use std::cell::{Cell, RefCell};

thread_local! {
    static REC: RefCell<Option<Vec<(&'static str, f64, f64)>>> = const { RefCell::new(None) };
    static PAUSED: Cell<u32> = const { Cell::new(0) };
}

/// 記録を始める (まだ始めていなければ空で。前処理の中の入れ子の求解では、外側の記録を消さない)
pub(crate) fn start() {
    REC.with(|r| {
        r.borrow_mut().get_or_insert_with(Vec::new);
    });
}

/// 記録を消して止める
pub(crate) fn reset() {
    REC.with(|r| *r.borrow_mut() = None);
}

/// 記録しているか (止めていない間)
pub(crate) fn is_on() -> bool {
    PAUSED.with(|p| p.get()) == 0 && REC.with(|r| r.borrow().is_some())
}

/// 記録を取り出して止める
pub(crate) fn take() -> Vec<(&'static str, f64, f64)> {
    REC.with(|r| r.borrow_mut().take()).unwrap_or_default()
}

/// 段の (名前, 手間, 得) を 1 つ足す (記録していなければ何もしない)
pub(crate) fn record(stage: &'static str, ticks: f64, gain: f64) {
    if !is_on() {
        return;
    }
    REC.with(|r| {
        if let Some(v) = r.borrow_mut().as_mut() {
            v.push((stage, ticks, gain));
        }
    });
}

/// 手間の測り始め ([`end`] に渡す)
pub(crate) struct Mark {
    stage: &'static str,
    ticks0: f64,
    t0: std::time::Instant,
}

pub(crate) fn begin(stage: &'static str) -> Mark {
    Mark { stage, ticks0: crate::ticks::total(), t0: std::time::Instant::now() }
}

/// 段の手間: このスレッドの手間 ([`crate::ticks::total`] の差) と、壁時計の秒 × 1e9 (手間はおよそ 1 秒 1e9) の大きい方。
/// プロービングの窓は別のスレッドで回り、その手間はこのスレッドの手間に入らない (turama の列挙のループの 1 周 4.3 秒が手間 3.5e7 と数えられ、
/// 効率が 100 倍に見えた。analysis/longpre_20261202 3 節) ので、壁時計で下から抑える
pub(crate) fn cost_since(ticks0: f64, t0: std::time::Instant) -> f64 {
    (crate::ticks::total() - ticks0).max(t0.elapsed().as_secs_f64() * 1e9)
}

/// [`begin`] からの手間 ([`cost_since`]) と得 `gain` を記録する
pub(crate) fn end(mark: Mark, gain: f64) {
    record(mark.stage, cost_since(mark.ticks0, mark.t0), gain);
}

/// 記録 `v` の限界の効率: 手間を払って成果を出した記録の効率の最小。そういう記録がなければ `None`
pub(crate) fn marginal_of(v: &[(&'static str, f64, f64)]) -> Option<f64> {
    v.iter().filter(|e| e.1 > 0.0 && e.2 > 0.0).map(|e| e.2 / e.1).fold(None, |a: Option<f64>, x| Some(a.map_or(x, |a| a.min(x))))
}

/// 今の記録の限界の効率 ([`marginal_of`])
pub(crate) fn marginal() -> Option<f64> {
    REC.with(|r| r.borrow().as_ref().and_then(|v| marginal_of(v)))
}

/// 名前が `prefix` で始まらない記録だけの限界の効率 (繰り返す段の次の回を、その段自身を除いた前処理の限界と比べる。
/// 自分の記録を含めると、前の回の効率が限界を下回ることがない。analysis/longpre_20261202 3 節)
pub(crate) fn marginal_except(prefix: &str) -> Option<f64> {
    REC.with(|r| {
        r.borrow().as_ref().and_then(|v| {
            v.iter().filter(|e| !e.0.starts_with(prefix) && e.1 > 0.0 && e.2 > 0.0).map(|e| e.2 / e.1).fold(None, |a: Option<f64>, x| Some(a.map_or(x, |a| a.min(x))))
        })
    })
}

/// 今の記録の数 (窓の始めの印、[`since`] に渡す)
pub(crate) fn count() -> usize {
    REC.with(|r| r.borrow().as_ref().map_or(0, |v| v.len()))
}

/// 記録の `from` 番目から後の (手間の和, 得の和, 記録の数)。試作 `HYBRID` の `e` の窓の前処理の効率に使う
pub(crate) fn since(from: usize) -> (f64, f64, usize) {
    REC.with(|r| {
        r.borrow().as_ref().map_or((0.0, 0.0, 0), |v| {
            let w = v.get(from..).unwrap_or(&[]);
            (w.iter().map(|e| e.1).sum(), w.iter().map(|e| e.2).sum(), w.len())
        })
    })
}

/// 段 `stage` の最後の記録の (手間, 得)
pub(crate) fn last_rec(stage: &str) -> Option<(f64, f64)> {
    REC.with(|r| r.borrow().as_ref().and_then(|v| v.iter().rev().find(|e| e.0 == stage).map(|e| (e.1, e.2))))
}

/// 段 `stage` の最後の記録の効率 (得 ÷ 手間、手間 0 なら `None`)
pub(crate) fn last(stage: &str) -> Option<f64> {
    REC.with(|r| r.borrow().as_ref().and_then(|v| v.iter().rev().find(|e| e.0 == stage).and_then(|e| (e.1 > 0.0).then(|| e.2 / e.1))))
}

/// 記録を止める見張り (サブ MIP の前処理の間。入れ子にしてよい)
pub(crate) struct Pause;

pub(crate) fn pause() -> Pause {
    PAUSED.with(|p| p.set(p.get() + 1));
    Pause
}

impl Drop for Pause {
    fn drop(&mut self) {
        PAUSED.with(|p| p.set(p.get() - 1));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn premarg_marginal_skips_zero_gain_and_pause() {
        reset();
        record("x", 1.0, 1.0);
        assert!(take().is_empty(), "nothing is recorded before start");
        start();
        record("a", 10.0, 5.0);
        record("b", 4.0, 0.0);
        {
            let _p = pause();
            record("c", 1.0, 0.001);
        }
        record("d", 100.0, 1.0);
        assert_eq!(marginal(), Some(0.01));
        assert_eq!(last("b"), Some(0.0));
        let v = take();
        assert_eq!(v.len(), 3);
        assert!(!is_on());
    }
}
