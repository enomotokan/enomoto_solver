//! 試作 `ENOMOTO_MIP_HSTREE` (既定は切、analysis/treeinc_20261222/README.md の §11): 木の途中で、HiGHS 1.16.1 の木の中の RINS
//! (暫定解のない間は RENS) と同じ形の近傍のサブ MIP を回す。
//!
//! HiGHS (`HighsMipSolver.cpp` 913 行の `runHeuristics`、`HighsPrimalHeuristics::RINS`・`RENS`・`solveSubMip`) との対応:
//! - 近傍: 大域の定義域から、今のノードの LP 解を起点に段ごとに固定して潜る (固定・伝播・LP の解き直し)。暫定解があれば、LP 解が整数値で
//!   暫定解と同じ値の列から固定する (RINS)。固定率の目標は HiGHS の `determineTargetFixingRate` の写し ([`Solver::target_fix_rate`]、
//!   初め 0.6、成功・実行不能だった固定率の平均で範囲を動かし、乱数で選ぶ) で、潜りは既存の [`Solver::dive_fix`] (根の RENS と同じもの)。
//! - サブ MIP: 手間の期限は付けず、ノード 200 + 外側のノード数 / 20 と、進展なし 12 ノード (`ENOMOTO_T_MIP_SUBMIP_STALL`、既定 12。
//!   HiGHS の `mip_max_stall_nodes`) で止める。時間の上限は残り時間 (HiGHS も残り時間を渡す)。葉 500 の上限はない。
//! - 固定率が 0.1 未満なら回さない (HiGHS はサブ MIP の代わりに深さ優先で 1000 ノード回す。試作では回さない)。
//! - サブ MIP が 1 ノード以下で実行不能のときの HiGHS のやり直し (`subMipShouldRetry`: 潜りの深さを半分に戻し、目標を半分にする) はしない。
//! - 呼ぶ時機と手間 (今ある財布の 1 本の腕): 暫定解がある間は、木の大近傍探索 ALNS-CP ([`super::alns_cp`]) の 13 番の近傍 `hsrins` として
//!   入れる。呼ぶ時機 (潜りの始め、`ENOMOTO_T_MIP_LNS_FREQ` ノードおき)・予算 (`alns_bank` の貯え)・近傍の選び方 (UCB、利得 =
//!   相対改善 ÷ (1 + 手間)) は ALNS-CP のものを使い、使った手間は大近傍探索の手間 (`lns_ticks`) に入る。暫定解のない間は、試作
//!   `ENOMOTO_MIP_TREERENS` の呼び口 ([`Solver::treerens_tick`]、取り分は大近傍探索と同じ割合の貯え) から RENS の形で回す
//!   (TREERENS の二分の固定率は使わない)。HiGHS の手間の決め方 (発見法の LP 反復を全体の 5% まで) は写さない。
//! - 壁時計で決めない: 固定率の乱数は種で決まり、サブ MIP はノード数で止まる (時間の上限は安全網)。

use super::lp_api::MipLp;
use super::solver::{MipStatus, Solver};

/// `ENOMOTO_MIP_HSTREE` (`0`・`off` 以外の値で使う)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_HSTREE").is_some_and(|v| v != "0" && v != "off")
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 大域の定義域に戻し、今のノードの LP 解を起点に [`Self::dive_fix`] で潜って固定する (定義域と LP はノードの状態に戻す)。
    /// 戻り値は固定した後の (下限, 上限, 固定率, 目標, 潜りの止まった理由)
    fn hs_fix(&mut self, inc: Option<&[f64]>) -> Option<(Vec<f64>, Vec<f64>, f64, f64, &'static str)> {
        let p = self.p;
        let saved_lp = self.lp.save_state();
        let saved_dom = self.dom.clone();
        // 大域の定義域 (記録の位置 0)。LP の列の境界も合わせる (LP の解はノードの LP 解のまま。潜りの初めの段はそれを使う)
        self.dom.backtrack_to(p, 0);
        let _ = self.dom.take_changed();
        for j in 0..p.n {
            self.lp.set_col_bounds(j, self.dom.lo[j], self.dom.up[j]);
        }
        let r = self.dive_fix(None, inc);
        self.dom = saved_dom;
        self.lp.restore_state(&saved_lp);
        r.map(|(lo, up, fr, target, _, why)| (lo, up, fr, target, why))
    }

    /// 1 回分: 暫定解があれば RINS、なければ RENS の形で近傍を作り、サブ MIP を解く。暫定解が良くなれば真。
    /// 暫定解があるときは ALNS-CP の 13 番の近傍として回数・手間・利得を記録する
    pub(super) fn hs_tree_run(&mut self) -> bool {
        let inc = self.incumbent.as_ref().map(|(_, v)| v.clone());
        let z0 = self.incumbent.as_ref().map(|(z, _)| *z);
        let tk0 = crate::ticks::total();
        // HiGHS と同じく 1 回の手間の期限は付けない (ノード数で止める)。呼ぶ側の大近傍探索の期限をこの間だけ外す
        let prev = crate::ticks::deadline();
        crate::ticks::raise_deadline(f64::INFINITY);
        let fix = self.hs_fix(inc.as_deref());
        let mut status = None;
        let mut fr = 0.0;
        let mut target = 0.0;
        let mut why = "none";
        let mut subn = 0u64;
        if let Some((lo, up, f, t, w)) = fix {
            fr = f;
            target = t;
            why = w;
            if f >= 0.1 {
                let mut sub = self.p.clone();
                sub.col_lo = lo;
                sub.col_up = up;
                let keep = (self.submip_time_frac, self.submip_time_max);
                self.submip_time_frac = 1.0;
                self.submip_time_max = f64::INFINITY;
                self.last_submip_nodes = 0;
                status = self.solve_submip_problem(sub, 200 + self.nodes / 20, None);
                subn = self.last_submip_nodes;
                (self.submip_time_frac, self.submip_time_max) = keep;
            }
        }
        crate::ticks::pop_budget(prev);
        let dt = (crate::ticks::total() - tk0) / 1e9;
        let z1 = self.incumbent.as_ref().map(|(z, _)| *z);
        let improved = match (z0, z1) {
            (Some(a), Some(b)) => b < a,
            (None, Some(_)) => true,
            _ => false,
        };
        let infeasible = matches!(status, Some((MipStatus::Infeasible, _)));
        if status.is_some() {
            self.note_fix_rate(fr, infeasible, improved);
        }
        if let (Some(a), Some(b)) = (z0, z1) {
            let gain = ((a - b) / a.abs().max(1.0)).max(0.0) / (1.0 + dt);
            let solved = matches!(status, Some((MipStatus::Optimal | MipStatus::Infeasible, _)));
            super::alns_cp::record(super::alns_cp::HS, dt, gain, solved, improved);
        }
        if self.params.verbose {
            eprintln!(
                "MIP:   HSTREE {} node {} fixing rate {fr:.3} (target {target:.3}, dive stop {why}) status {:?} sub-nodes {subn} improved {improved} z {:?} -> {:?} dtick {dt:.3}",
                if inc.is_some() { "RINS" } else { "RENS" },
                self.nodes,
                status.map(|s| s.0),
                z0,
                z1
            );
        }
        improved
    }
}
