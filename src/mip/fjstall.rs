//! 試作 `ENOMOTO_MIP_FJSTALL` (既定では使わない、`=1` で使う。analysis/infeas2_20261228 の 5・6 節): 解がまだない間、外側の求解で繰り返す FJ + Local-MIP
//! (前処理の後の `pre1t_fj`、Feasibility Pump の第 3 段、robust FJ) を、違反の減りと手間の比べで続けるか決める。
//!
//! 違反行の数の最小 (Local-MIP) を最後に更新してからの手間が、そこに着くまでの手間を越えたら、その問題ではもう回さない。越えていなければ、
//! 次の回の上限をその残りにする (決め打ちの回数・秒はない)。1 回目は今までどおり回す。問題の大きさ (自由な列・行・非零) が変わったら数え直す
//! (ryton は前処理で縮んだ後の回で初めて解が出た)。手間はどれも手間の秒 ([`crate::ticks`])

use super::problem::MipProblem;
use std::cell::Cell;

/// 問題の大きさ: 自由な列・自由な列のある行・自由な列の非零
pub(super) type Sig = [usize; 3];

#[derive(Clone, Copy, PartialEq, Debug)]
struct Track {
    sig: Sig,
    /// 違反行の数の最小
    best: usize,
    /// 最小を最後に更新するまでに使った手間
    peak: f64,
    /// 使った手間の合計
    work: f64,
}

thread_local! {
    static TRACK: Cell<Option<Track>> = const { Cell::new(None) };
    /// 直前の回の Local-MIP の (違反行の数の最小, そこに着いた歩みの割合)
    static LAST: Cell<Option<(usize, f64)>> = const { Cell::new(None) };
    /// 直前の [`super::feas_fj_lmip_early_from`] の、1 本のスレッドが使った手間の最大 (秒)
    pub(super) static FEAS_WORK: Cell<f64> = const { Cell::new(0.0) };
}

pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_FJSTALL").is_some_and(|v| v == "1")
}

/// 外側の求解の始めに呼ぶ
pub(super) fn begin() {
    TRACK.with(|c| c.set(None));
    LAST.with(|c| c.set(None));
}

pub(super) fn sig(p: &MipProblem, lo: &[f64], up: &[f64]) -> Sig {
    let (mut rows, mut nnz) = (0, 0);
    for r in &p.rows {
        let k = r.iter().filter(|&&(j, _)| lo[j] < up[j]).count();
        rows += (k > 0) as usize;
        nnz += k;
    }
    [(0..p.n).filter(|&j| lo[j] < up[j]).count(), rows, nnz]
}

/// 回の終わりに Local-MIP の結果を置く (`steps` 歩のうち `at` 歩目で違反の最小 `viol` に着いた)
pub(super) fn set_last(viol: usize, at: u64, steps: u64) {
    LAST.with(|c| c.set((viol != usize::MAX && steps > 0).then(|| (viol, (at as f64 / steps as f64).clamp(0.0, 1.0)))));
}

fn step(prev: Option<Track>, sig: Sig, work: f64, viol: usize, frac: f64) -> Track {
    let t = prev.filter(|t| t.sig == sig).unwrap_or(Track { sig, best: usize::MAX, peak: 0.0, work: 0.0 });
    let better = viol < t.best;
    Track { sig, best: t.best.min(viol), peak: if better { t.work + frac * work } else { t.peak }, work: t.work + work }
}

/// 解なしで終わった回 (手間 `work` 秒) を数える。Local-MIP が回らなかった回は違反が分からないので数えない
pub(super) fn note(sig: Sig, work: f64) {
    if let Some((v, f)) = LAST.with(|c| c.take()) {
        TRACK.with(|c| c.set(Some(step(c.get(), sig, work, v, f))));
    }
}

fn left_of(t: Option<Track>, sig: Sig) -> Option<f64> {
    t.filter(|t| t.sig == sig).map(|t| (2.0 * t.peak - t.work).max(0.0))
}

/// 次の回に使ってよい手間の秒 (0 なら回さない)。この大きさの問題でまだ回していなければ `None` (今までどおり)
pub(super) fn left(sig: Sig) -> Option<f64> {
    left_of(TRACK.with(|c| c.get()), sig)
}

/// `cap` 秒の回を始める前に呼ぶ。札が切か、この大きさの問題で初めてなら `cap` のまま
pub(super) fn cap(s: Sig, cap: f64, verbose: bool, what: &str) -> f64 {
    let Some(l) = left(s) else { return cap };
    if verbose {
        let t = TRACK.with(|c| c.get()).unwrap();
        eprintln!("MIP: FJSTALL: {what}: least violated rows {} at {:.3} of {:.3} tick-s, {l:.3} left (cap {cap:.2}){}", t.best, t.peak, t.work, if l <= 0.0 { ", skipped" } else { "" });
    }
    cap.min(l)
}

#[cfg(test)]
mod tests {
    use super::*;

    const S: Sig = [3, 2, 5];

    /// 1 回目は制限しない。早く最小に着いて止まったら次は回さず、終わり近くで着いたら残りだけ回す
    #[test]
    fn stall_rule() {
        assert_eq!(left_of(None, S), None);
        let a = step(None, S, 4.0, 1, 0.25);
        assert_eq!(left_of(Some(a), S), Some(0.0));
        let b = step(None, S, 4.0, 3, 0.75);
        assert_eq!(left_of(Some(b), S), Some(2.0));
        // 次の回が違反を減らせば続き、減らさなければ止まる
        assert_eq!(left_of(Some(step(Some(b), S, 2.0, 2, 1.0)), S), Some(6.0));
        assert_eq!(left_of(Some(step(Some(b), S, 2.0, 3, 1.0)), S), Some(0.0));
    }

    /// 問題の大きさが変わったら数え直す
    #[test]
    fn new_size_resets() {
        let a = step(None, S, 4.0, 1, 0.25);
        assert_eq!(left_of(Some(a), [3, 2, 4]), None);
        assert_eq!(step(Some(a), [3, 2, 4], 1.0, 5, 0.5).work, 1.0);
    }
}
