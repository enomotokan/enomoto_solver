//! 試作 `ENOMOTO_MIP_SUBMIPBANK` (既定は切、analysis/submipbank_20261207): sub-MIP (RINS・RENS など) の手数を成果で配る。
//!
//! 型 A (根の下界はほぼ同じなのに最適解を見つけるのが遅い、analysis/stuck240_20261207 の 3〜5 節) の直し。
//! HiGHS は根のカットの間と木の中で RINS・RENS を何度も回して解を出すが、当方の根の RINS は固定率の門 (`S4_RINSRATE` 0.5) で飛ばされ、
//! RENS は 1 回 6 秒の手間の期限で止まり、木の ALNS-CP の sub-MIP は 1 回 0.3 秒で sub-MIP の根の LP も終わらないことが多い。
//!
//! - 成果: 主ギャップ g = (z − 下界)/max(|z|, 1) (0〜1、暫定解がなければ 1) の減り。根では開いた重みが 1 なので、
//!   ALNS-CP の予算 ([`super::solver::Solver::alns_rates`]) の Φ と同じ。
//! - 手間: [`crate::ticks`] の合計 (1 手間 ≒ 1 ns。ALNS-CP の予算と同じ)。
//! - 腕は 2 本: sub-MIP (外側の求解の [`super::solver::Solver::solve_submip_problem`] を通るものすべて。既定の根の RENS・RINS・
//!   木の ALNS-CP も含む) と、それ以外 (カット・木・ほかの解探し。全体の減りと手間から sub-MIP の分を引いたもの)。
//! - 取り分: LCGBANK の `e` ([`super::hybrid::LcgBank::eff_share`]) と同じ形。効率 e = (成果 + π)/(手間 + τ)、π・τ は両腕を合わせた
//!   1 回あたりの平均。sub-MIP の取り分 = e_S/(e_S + e_O)。まだ 1 回も回していないか、どちらも成果がなければ 1/2。
//! - 貯え: 取り分 × 測り始めからの手間 − sub-MIP に使った手間。LCGBANK と同じく、貯えが前の 1 回の手間以上になったら回し、
//!   1 回の手間の期限は貯えの全部 (残り時間の半分まで)。決め打ちの秒の上限 (6 秒・0.3 秒) と固定率の門は使わない。
//!   ノードの上限は、既定の 1 回の秒の上限 (`submip_time_max`) に対する期限の比で伸ばす。
//!
//! 文字:
//! - `r`: 根のカットのラウンドの合間に回す (暫定解があれば今の LP の解との RINS、なければ RENS)
//! - `h`: 根の発見法の RINS の固定率の門 (`S4_RINSRATE`) を外す (sub-MIP の回数は貯えで抑える)
//! - `t`: 木の中で回す (貯えが前の 1 回分たまったとき。今のノードの LP の解との RINS)
//! - `1` は `rht`

use super::lp_api::MipLp;
use super::solver::Solver;

pub(super) fn on(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_SUBMIPBANK").map(|v| if v == "1" { "rht".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

pub(super) fn any() -> bool {
    on('r') || on('h') || on('t')
}

#[derive(Default)]
pub(crate) struct SubmipBank {
    /// 測り始めの (主ギャップ, 手間)
    start: Option<(f64, f64)>,
    /// sub-MIP の腕の成果・手間・回数
    g_sub: f64,
    t_sub: f64,
    n_sub: f64,
    /// 今の sub-MIP の 1 本 (呼ぶ前の主ギャップと手間)。入れ子は数えない
    cur: Option<(f64, f64)>,
    /// 貯えから回す 1 回の手間の期限 (回している間だけ Some)
    pub(super) give: Option<f64>,
    /// 前の 1 回 (貯えから回したもの) が使った手間
    last_len: f64,
    /// 貯えから回した回数・解を良くした回数 (根のカットの合間, 木)
    pub(super) calls: [u64; 2],
    pub(super) found: [u64; 2],
}

impl SubmipBank {
    fn gap(z: Option<f64>, lb: f64) -> f64 {
        match z {
            None => 1.0,
            Some(z) if lb.is_finite() => ((z - lb) / z.abs().max(1.0)).clamp(0.0, 1.0),
            Some(_) => 1.0,
        }
    }

    /// sub-MIP の取り分 (モジュールの説明の式)
    fn share(&self, g_now: f64, tk_now: f64) -> f64 {
        let Some((g0, t0)) = self.start else { return 0.5 };
        let g_all = (g0 - g_now).max(0.0);
        let t_all = (tk_now - t0).max(1.0);
        let g_oth = (g_all - self.g_sub).max(0.0);
        let t_oth = (t_all - self.t_sub).max(0.0);
        if self.n_sub == 0.0 || g_all <= 0.0 {
            return 0.5;
        }
        let pi = g_all / (2.0 * self.n_sub + 2.0);
        let tau = t_all / (2.0 * self.n_sub + 2.0);
        let es = (self.g_sub + pi) / (self.t_sub + tau);
        let eo = (g_oth + pi) / (t_oth + tau);
        es / (es + eo)
    }

    /// 貯え (手間) = 取り分 × 測り始めからの手間 − sub-MIP に使った手間
    fn left(&self, g_now: f64, tk_now: f64) -> f64 {
        let Some((_, t0)) = self.start else { return 0.0 };
        self.share(g_now, tk_now) * (tk_now - t0) - self.t_sub
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    fn smb_gap(&self) -> f64 {
        // 根のカットの間は木の下界がまだないので、カットの LP の値 (全体の下界) と大きい方
        let lb = self.global_lower_bound().max(self.root_cut_lb);
        SubmipBank::gap(self.incumbent.as_ref().map(|(z, _)| *z), lb)
    }

    fn smb_counted(&self) -> bool {
        any() && !self.params.submip && self.snap.is_none()
    }

    /// 外側の求解の sub-MIP の 1 本の始め ([`Solver::solve_submip_problem`] から)
    pub(super) fn smb_begin(&mut self) {
        if !self.smb_counted() || self.smb.cur.is_some() {
            return;
        }
        let g = self.smb_gap();
        let tk = crate::ticks::total();
        self.smb.start.get_or_insert((g, tk));
        self.smb.cur = Some((g, tk));
    }

    /// 1 本の終わり: 主ギャップの減りと手間を sub-MIP の腕に足す
    pub(super) fn smb_end(&mut self) {
        let Some((g0, t0)) = self.smb.cur.take() else { return };
        let g1 = self.smb_gap();
        self.smb.g_sub += (g0 - g1).max(0.0);
        self.smb.t_sub += (crate::ticks::total() - t0).max(0.0);
        self.smb.n_sub += 1.0;
    }

    /// 貯えが前の 1 回分以上あれば、その全部を期限にして `f` (sub-MIP を回す) を呼ぶ。`k` は 0 = 根のカットの合間, 1 = 木
    fn smb_spend(&mut self, k: usize, label: &str, f: impl FnOnce(&mut Self) -> bool) -> bool {
        let tk = crate::ticks::total();
        let g = self.smb_gap();
        self.smb.start.get_or_insert((g, tk));
        let left = self.smb.left(g, tk);
        if left <= 0.0 || left < self.smb.last_len {
            return false;
        }
        let give = left.min(0.5 * self.secs_left() * 1e9);
        if give <= 0.0 {
            return false;
        }
        let keep = self.submip_node_mult;
        self.submip_node_mult *= (give * 1e-9 / self.submip_time_max.max(1e-9)).max(1.0);
        self.smb.give = Some(give);
        let z0 = self.incumbent.as_ref().map(|(z, _)| *z);
        let r = f(self);
        self.smb.give = None;
        self.submip_node_mult = keep;
        let used = crate::ticks::total() - tk;
        self.smb.last_len = used;
        self.smb.calls[k] += 1;
        let z1 = self.incumbent.as_ref().map(|(z, _)| *z);
        let better = match (z0, z1) {
            (None, Some(_)) => true,
            (Some(a), Some(b)) => b < a,
            _ => false,
        };
        if better {
            self.smb.found[k] += 1;
        }
        if self.params.verbose {
            eprintln!(
                "MIP: SUBMIPBANK {label}: share {:.3} gave {:.2}s used {:.2}s, sub-MIP arm gain {:.4} in {:.1}s ({} calls), all gain {:.4}, incumbent {:?} -> {:?} ({:.2}s)",
                self.smb.share(g, tk),
                give * 1e-9,
                used * 1e-9,
                self.smb.g_sub,
                self.smb.t_sub * 1e-9,
                self.smb.n_sub,
                self.smb.start.map_or(0.0, |(g0, _)| g0 - self.smb_gap()),
                z0,
                z1,
                self.start.elapsed().as_secs_f64()
            );
        }
        r
    }

    /// `r`: 根のカットのラウンドの合間
    pub(super) fn smb_root_tick(&mut self, round: usize) {
        if !on('r') || !self.smb_counted() || self.time_up() {
            return;
        }
        let mut x = self.lp.col_values();
        if x.len() < self.p.n {
            return;
        }
        x.truncate(self.p.n);
        let label = format!("cut round {round}");
        if self.incumbent.is_some() {
            self.smb_spend(0, &format!("{label} RINS"), |s| s.rins(&x));
        } else {
            self.smb_spend(0, &format!("{label} RENS"), |s| s.rens(&x));
        }
    }

    /// `t`: 木の中 (貯えが前の 1 回分たまったとき)。`x` は今のノードの LP の解
    pub(super) fn smb_tree_tick(&mut self, x: &[f64]) {
        if !on('t') || !self.smb_counted() || self.time_up() || x.len() < self.p.n {
            return;
        }
        if self.incumbent.is_none() {
            return;
        }
        let x = x[..self.p.n].to_vec();
        self.smb_spend(1, "tree RINS", |s| s.rins(&x));
    }

    pub(super) fn smb_summary(&self) -> String {
        let g = self.smb_gap();
        let tk = crate::ticks::total();
        format!(
            "calls (cut rounds, tree) {:?} improved {:?}; sub-MIP arm gain {:.4} in {:.1}s ({} sub-MIPs), others gain {:.4}, last share {:.3}",
            self.smb.calls,
            self.smb.found,
            self.smb.g_sub,
            self.smb.t_sub * 1e-9,
            self.smb.n_sub,
            self.smb.start.map_or(0.0, |(g0, _)| (g0 - g - self.smb.g_sub).max(0.0)),
            self.smb.share(g, tk)
        )
    }
}
