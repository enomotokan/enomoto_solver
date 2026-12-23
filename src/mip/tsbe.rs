//! 試作 `ENOMOTO_MIP_TSBE` (既定は切。成果版の試作 C、analysis/dynparam_20261223/treesep.md、HEAD5 の依頼 2026-12-23):
//! 木の中の分離 ([`Solver::tree_sep_start`]・[`Solver::tree_sep_budget_ok`]) を、決め打ちの閾値でなく損益分岐で入り切りする。
//!
//! - 分離の速さ s = Σ Δ_s / Σ C_s。Δ_s は木の分離の 1 ラウンドの下界の伸び (解き直しの LP の値 − ラウンドの前の LP の値。
//!   LP で切れたら打ち切り値まで)、C_s はそのラウンドの手間 (カットを作る手間 + 解き直しの手間、ticks)。何も加わらなかった
//!   ラウンドも伸び 0・手間はかかった分で数える。
//! - 木の速さ g = ROWKEEP の木の交換比 ([`Solver::rk_tree_rate`]): 普通のノードの最初の LP の下界の伸び (親から受けた下界から、
//!   LP で切れたら打ち切り値まで) の和 ÷ そこまでの手間の和。分枝して子の LP を解くことで、手間 1 あたり下界がどれだけ伸びるか。
//! - 分離する条件: s ≥ g (分離のほうが、同じ手間で分枝より下界を伸ばす)。置き換えるのは、効いた割合の閾値
//!   `ENOMOTO_T_MIP_TREE_SEP_RATE` (0.2) と、ノードの LP の手間との割合の上限 `ENOMOTO_T_MIP_TREE_SEP_LP_FRAC` (0.25)。
//!   経過の手間の割合の上限 `ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC` (0.1)・深さの規則 (10 の倍数で必ず)・試し (10 ノードに 1 回)・
//!   密なカットの判定・ラウンドの上限 5 は、外側の枠としてそのまま残す (`t` を付けると TIME_FRAC の枠も外す)。
//! - 成果がまだない間: 分離の観測がないうち、または木の観測がない (ROWKEEP が切・まだノードがない) うちは分離する
//!   (今の `nca_ema` の初めの値 1 と同じ向き)。どちらも和で数え、忘れない (ROWKEEP の g と同じ)。
//! - 新しい決め打ちの値はない。手間は [`crate::ticks::total`] で数えるので、1 スレッドで同じ種なら結果は決まる。
//!   4T では各スレッドの Solver が自分の観測で決める。サブ MIP では使わない (木の分離がサブ MIP で切なのと同じ)。
//! - 数: 詳しい表示のとき、終わりに `MIP: TSBE stats` の行。

use super::Solver;
use crate::mip::lp_api::MipLp;

/// 使うか (`ENOMOTO_MIP_TSBE`、既定は切。`0`・`off` も切)
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TSBE").is_some_and(|v| v != "0" && v != "off"))
}

/// `ENOMOTO_MIP_TSBE` の文字: `t` = 経過の手間の割合の上限 (TIME_FRAC) も外し、損益分岐だけで決める
pub(crate) fn has(c: char) -> bool {
    on() && env_str!("ENOMOTO_MIP_TSBE").is_some_and(|v| v.contains(c))
}

impl<L: MipLp> Solver<'_, L> {
    /// 損益分岐で分離してよいか (s ≥ g。観測のない間は true)
    pub(super) fn tsbe_ok(&self) -> bool {
        match self.rk_tree_rate() {
            Some(g) if self.tsbe[2] > 0.0 && self.tsbe[1] > 0.0 => self.tsbe[0] / self.tsbe[1] >= g,
            _ => true,
        }
    }

    /// 外側の枠: 経過の手間の割合の上限 `ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC` (`t` なら枠なし)
    pub(super) fn tsbe_frame_ok(&self) -> bool {
        has('t') || self.node_cut_ticks < tunable!("ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC", 0.1, f64) * (crate::ticks::total() - self.ticks0)
    }

    /// [`Solver::tree_sep_start`] の判定 (深さの規則 `depth_rule` の後): 損益分岐で可なら分離、否なら
    /// `ENOMOTO_T_MIP_TREE_SEP_PROBE` ノードに 1 回の試し。数えの [3]・[4] に可・否を足す
    pub(super) fn tsbe_start(&mut self, depth_rule: bool) -> bool {
        if !self.tsbe_frame_ok() {
            return depth_rule;
        }
        if self.nca_dense() {
            return depth_rule;
        }
        if depth_rule {
            return true;
        }
        let ok = self.tsbe_ok();
        self.tsbe[if ok { 3 } else { 4 }] += 1.0;
        if ok {
            return true;
        }
        self.nca_stats[2] += 1;
        self.nca_stats[2] % tunable!("ENOMOTO_T_MIP_TREE_SEP_PROBE", 10u64, u64).max(1) == 0
    }

    /// 木の分離の 1 ラウンドの観測: 下界の伸び `gain`、手間 `w` (ticks)
    pub(super) fn tsbe_obs(&mut self, gain: f64, w: f64) {
        self.tsbe[0] += gain.max(0.0);
        self.tsbe[1] += w.max(0.0);
        self.tsbe[2] += 1.0;
    }

    /// 終わりの数え
    pub(super) fn tsbe_report(&self) {
        let s = self.tsbe;
        let g = self.rk_tree_rate();
        eprintln!(
            "MIP: TSBE stats: rounds {} gain {:.6e} ticks {:.6e} sep rate {:.6e} tree rate {} ok {} no {}",
            s[2] as u64,
            s[0],
            s[1],
            if s[1] > 0.0 { s[0] / s[1] } else { f64::NAN },
            g.map_or("-".to_string(), |g| format!("{g:.6e}")),
            s[3] as u64,
            s[4] as u64
        );
    }
}
