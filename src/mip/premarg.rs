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
    /// 前処理の始めの (手間 [`now`], 非零の数, 時刻)。[`limit`] の平均の効率と [`secs_per_tick`] に使う ([`set_base`])
    static BASE: Cell<Option<((f64, f64), f64, std::time::Instant)>> = const { Cell::new(None) };
}

/// 前処理の始めの非零の数 `nnz0` と今の手間・時刻を覚える ([`start`] と同じ所で呼ぶ。[`limit`]・[`secs_per_tick`] が使う)
pub(crate) fn set_base(nnz0: usize) {
    if BASE.with(|b| b.get()).is_none() {
        BASE.with(|b| b.set(Some((now(), nnz0 as f64, std::time::Instant::now()))));
    }
}

/// この求解の前処理でここまでに測った、手間 1 あたりの秒 (前処理の始めからの経過秒 ÷ 手間 [`cost_since`])。記録していなければ `None`
pub(crate) fn secs_per_tick() -> Option<f64> {
    if !is_on() {
        return None;
    }
    BASE.with(|b| b.get()).and_then(|(m0, _, t0)| {
        let c = cost_since(m0);
        (c > 0.0).then(|| t0.elapsed().as_secs_f64() / c)
    })
}

/// 見込みの手間 `est` にかかる秒と、前処理に残っている秒 (`(見込み, 残り)`。記録していない・期限がないなら `None`)。前者が後者を超える段は始めない。
/// 1 スレッドの手間の時計 ([`super::solver::rr2_det`]) では、どちらも手間の秒 (手間 × 1e-9) で数える。測った秒 ([`secs_per_tick`]) だと、
/// neos-4647030-tutaki 1T の ROWDOM (見込み 650 秒、残り 276 秒) を始めるかどうかが台の速さで変わり、前処理の後の問題が変わった
/// (analysis/wallclock_20261225)。ほか (4T) は測った手間あたりの秒と壁時計の残り
pub(crate) fn expect_left(est: f64) -> Option<(f64, f64)> {
    let spt = secs_per_tick()?;
    if super::solver::rr2_det() {
        return Some((est * 1e-9, work_left()?));
    }
    Some((est * spt, super::presolve_secs_left()?))
}

/// 1 スレッドの手間の時計で数えた残りの秒 (求解の上限と、サブ MIP などの手間の期限の近い方。どちらもなければ `None`)
pub(crate) fn work_left() -> Option<f64> {
    let l = super::solver::det1t_left().unwrap_or(f64::INFINITY).min(crate::ticks::left() * 1e-9);
    l.is_finite().then_some(l)
}

/// 段を打ち切る基準の効率: 限界の効率 ([`marginal`])。成果を出した記録がなければ、前処理の始めからの平均の効率
/// (外した非零 ÷ 手間、`nnz` は今の非零の数) に戻る (`ENOMOTO_MIP_FACTOR` の [`super::factor_step`] と同じ決め方)。どちらもなければ `None`
pub(crate) fn limit(nnz: usize) -> Option<f64> {
    if !is_on() {
        return None;
    }
    marginal().or_else(|| {
        BASE.with(|b| b.get()).and_then(|(m0, nnz0, _)| {
            let c = cost_since(m0);
            (c > 0.0 && nnz0 > nnz as f64).then(|| (nnz0 - nnz as f64) / c)
        })
    })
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
    BASE.with(|b| b.set(None));
}

/// 記録しているか (止めていない間)
pub(crate) fn is_on() -> bool {
    PAUSED.with(|p| p.get()) == 0 && REC.with(|r| r.borrow().is_some())
}

/// 記録を取り出して止める
pub(crate) fn take() -> Vec<(&'static str, f64, f64)> {
    BASE.with(|b| b.set(None));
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
    m0: (f64, f64),
}

pub(crate) fn begin(stage: &'static str) -> Mark {
    Mark { stage, m0: now() }
}

thread_local! {
    /// このスレッドが別のスレッド (プロービングの窓・LP による固定の窓・同値の組の窓) に任せて待った仕事の手間の和 ([`add_helper`])。
    /// 主のスレッドの手間 ([`crate::ticks`]) には足さない (足すと手間で決まる既定の動きが変わる)。段の手間 ([`cost_since`]) にだけ使う
    static HELPER: Cell<f64> = const { Cell::new(0.0) };
}

/// 今の (このスレッドの手間, 窓のスレッドの手間の和)。[`cost_since`] に渡す
pub(crate) fn now() -> (f64, f64) {
    (crate::ticks::total(), HELPER.with(|h| h.get()))
}

/// 段の手間: このスレッドの手間の差と、窓のスレッドの手間の差の和。プロービングの窓は別のスレッドで回り、その手間はこのスレッドの
/// 手間に入らない (turama の列挙のループの 1 周 4.3 秒が手間 3.5e7 と数えられ、効率が 100 倍に見えた。analysis/longpre_20261202 3 節)。
/// 壁時計は使わない (打ち切りを実行ごとに揺らさないため。親の指示、2026-12-02)
pub(crate) fn cost_since(m0: (f64, f64)) -> f64 {
    let (t, h) = now();
    (t - m0.0) + (h - m0.1)
}

/// [`begin`] からの手間 ([`cost_since`]) と得 `gain` を記録する
pub(crate) fn end(mark: Mark, gain: f64) {
    record(mark.stage, cost_since(mark.m0), gain);
}

/// 今までの記録の写し (記録していなければ空)
pub(crate) fn records() -> Vec<(&'static str, f64, f64)> {
    REC.with(|r| r.borrow().clone().unwrap_or_default())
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

/// 試作 `ENOMOTO_MIP_NODEPRE` ([`super::solver::nodepre_mode`]): この求解の前処理の (限界の効率, 元の非零 1 あたりの手間)。
/// 限界の効率は [`marginal`]。成果を出した記録が無ければ `None` (前処理が成果を出した証拠が無いので、かけ直さない。効率 0 とみなすと門が
/// いつも通り、qiu・mas76 の 1 スレッドではほぼ毎ノードかけ直して時間を使い切った。analysis/subprob_20261204 の 6 節)。
/// 手間は記録の手間の和 (成果 0 の段も含む。かけ直しもその段を回すので)、元の非零は [`set_base`] の値。記録が無い・手間が 0 でも `None`
pub(crate) fn totals() -> Option<(f64, f64)> {
    let nnz0 = BASE.with(|b| b.get()).map(|b| b.1)?;
    REC.with(|r| {
        let r = r.borrow();
        let v = r.as_ref()?;
        let tk: f64 = v.iter().map(|e| e.1.max(0.0)).sum();
        if !(tk > 0.0 && nnz0 > 0.0) {
            return None;
        }
        Some((marginal_of(v)?, tk / nnz0))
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
