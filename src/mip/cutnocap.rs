//! 試作 `ENOMOTO_MIP_CUTNOCAP` の `b` (既定は切、analysis/rootbound_20261222): 根のカットのループを、カットの伸びの速さと
//! 分枝の 1 段目の伸びの速さの比べで止める。
//!
//! - 分枝の速さ: 今の根の LP で、分数の整数列 (分数部分が 0.5 に近い順、根の強分岐と同じ数 `ENOMOTO_T_MIP_SB_MAXCAND` まで) の
//!   下の子・上の子を、根の LP 探査 (`ROOTLPP`) と同じ反復の上限で解く。列ごとの子の小さい方の上がり (実行不能・打ち切りの子は
//!   上がりを無限とみる) の最大を δ、子の LP 1 つの手間の平均を w として、δ ÷ (2w) (1 回の分枝で全体の下界が上がる速さ)。
//!   深い段ほど分枝は高くつくので、これは分枝の速さの上の見積もりで、比べは「カットを止めすぎない」側に倒れる。
//! - カットの速さ: 前の測りからの界の伸び ÷ その間の手間 (測りそのものの手間は除く)。
//! - 測るのは、ループの手間 (測りを除く) が前に測ったときの 2 倍を越えたとき (最初は 1 ラウンド目の後)。
//!   カットの速さが分枝の速さを下回ったら止める。暫定解は使わない。
//!
//! 手間はこのスレッドの決定的な手間 ([`crate::ticks::total`])。

use super::Solver;
use crate::mip::domain::FEASTOL;
use crate::mip::lp::LpStatus;
use crate::mip::lp_api::MipLp;

impl<'a, L: MipLp> Solver<'a, L> {
    /// 分枝の 1 段目の速さ (δ ÷ (2w)、δ、w、解いた子の数)。分数の整数列がなければ None。
    pub(crate) fn cnc_branch_rate(&mut self) -> Option<(f64, f64, f64, usize)> {
        let p = self.p;
        let x = self.lp.col_values();
        let z = self.lp.objective();
        let mut cands: Vec<(f64, usize)> = (0..p.n)
            .filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j])
            .filter_map(|j| {
                let f = x[j] - x[j].floor();
                (f > FEASTOL && f < 1.0 - FEASTOL).then_some(((f - 0.5).abs(), j))
            })
            .collect();
        if cands.is_empty() {
            return None;
        }
        cands.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        cands.truncate(tunable!("ENOMOTO_T_MIP_SB_MAXCAND", 100usize, usize));
        let iter_mult = tunable!("ENOMOTO_T_MIP_GAP1_PROBE_ITERMULT", 2.0, f64);
        let itlim = (iter_mult * (self.root_lp_iters as f64 / 10.0).max(100.0)) as u64;
        let saved = self.lp.save_state();
        let (mut delta, mut work, mut lps) = (0.0f64, 0.0f64, 0usize);
        for &(_, j) in &cands {
            if self.time_up() {
                break;
            }
            let (fl, ce) = (x[j].floor(), x[j].ceil());
            let mut rise = [f64::INFINITY; 2];
            for k in 0..2 {
                let (l, u) = if k == 1 { (ce, self.dom.up[j]) } else { (self.dom.lo[j], fl) };
                self.lp.set_col_bounds(j, l, u);
                let t0 = crate::ticks::total();
                let st = self.lp.solve(&self.limits(itlim));
                work += crate::ticks::total() - t0;
                lps += 1;
                rise[k] = match st {
                    LpStatus::Optimal => (self.lp.objective() - z).max(0.0),
                    LpStatus::Infeasible | LpStatus::ObjectiveBound if !self.lpinf_untrusted(st) => f64::INFINITY,
                    // 反復の上限などで止まった子は、そこまでの値 (双対の単体法なので下界) を使う
                    _ => (self.lp.objective() - z).max(0.0),
                };
                self.lp.restore_state(&saved);
            }
            let d = rise[0].min(rise[1]);
            if d.is_finite() {
                delta = delta.max(d);
            }
        }
        self.lp.restore_state(&saved);
        // 戻した LP をもう一度解いておく (基底は保存したものなので反復は 0 のはず)
        let _ = self.lp.solve(&self.limits(u64::MAX));
        if lps == 0 {
            return None;
        }
        let w = work / lps as f64;
        Some((delta / (2.0 * w.max(1e-9)), delta, w, lps))
    }
}

/// `b` の状態 (根のカットのループの中で持つ)
#[derive(Default)]
pub(crate) struct BranchCmp {
    /// 次に測る、ループの手間 (測りを除く) の値
    pub next: f64,
    /// 前に測ったときの界と、ループの手間 (測りを除く)
    pub z_last: f64,
    pub w_last: f64,
    /// 測りに使った手間の合計 (ループの手間から除く)
    pub probe_work: f64,
    pub probes: usize,
}

thread_local! {
    /// 最初のループが上限で止まった (根の発見法の後に再開する) 印
    static PAUSED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 再開したループを回している間
    static RESUMED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

pub(crate) fn set_paused() {
    PAUSED.with(|c| c.set(true));
}

/// 中断の印を取る (立っていれば発見法の後にループを再開する)
pub(crate) fn take_paused() -> bool {
    PAUSED.with(|c| c.replace(false))
}

pub(crate) fn resumed() -> bool {
    RESUMED.with(|c| c.get())
}

pub(crate) fn set_resumed(v: bool) {
    RESUMED.with(|c| c.set(v));
}
