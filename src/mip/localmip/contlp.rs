//! 試作 `ENOMOTO_MIP_LMIP_CONTLP` (既定オフ、analysis/heurcont_20261202 の段階 2): 連続の列の多い問題で、Local-MIP が実行可能な点に
//! 着いたら、整数の列をその点の値に固定して連続の列だけの LP (元の費用、局所探索の境界) を解き、連続の列を LP の最適値に置き換える。
//!
//! 段階 1 の診断では、連続列の割合が 0.75 を超える問題で Local-MIP の生の解の連続の部分が悪く、整数を固定した LP (外側の
//! `resolve_continuous`) で gap が大きく縮んでいた (supportcase12 0.949→0.131 など)。外側で磨いても、局所探索の中の目的の行
//! (`c x <= 最良 − 刻み`) は磨く前の値のままなので、その後の探索は「磨く前より良い点」を探していた。ここで磨いた値を局所探索の
//! 最良にすると、目的の行が LP で決まる連続の部分を含めた値で締まり、整数の手はその値と比べて評価される。
//!
//! - LP は 1 つを作って使い回す (整数の列の境界だけを毎回変えるので、前の基底から温かく再開する)。
//! - 手間の配分 (閾値なし): このスレッドの手間 ([`crate::ticks::total`]、決定的) のうち LP に使った割合が、前処理の後の問題の
//!   連続の列の割合 (自由な列のうち連続の列の割合) を超えている間は LP を解かない。連続の列がなければ一度も解かない。
//! - 手間はスレッドごとに数えるので、結果はスレッドの数に依らない。
//! - `v` を含めば、`run` を抜けるたびに回数を出す。

use crate::mip::lp::{LpStatus, SolveLimits};
use crate::mip::lp_api::MipLp;
use crate::mip::problem::MipProblem;
use crate::simplex::mip_lp::TwoStageLp;
use std::time::Instant;

pub(super) fn mode() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_LMIP_CONTLP").filter(|v| *v != "0" && *v != "off")
}

pub(super) struct ContLp {
    lp: Option<TwoStageLp>,
    /// 連続の列の割合 (LP に回してよい手間の割合)
    pub frac: f64,
    /// このスレッドの手間の、作った時の値
    t0: f64,
    /// LP に使った手間
    cost: f64,
    pub calls: u64,
    pub improved: u64,
    pub skipped: u64,
    pub failed: u64,
    pub verbose: bool,
}

impl ContLp {
    pub(super) fn new(p: &MipProblem, lo: &[f64], up: &[f64]) -> Option<Self> {
        let v = mode()?;
        let free = (0..p.n).filter(|&j| lo[j] < up[j]).count();
        let ncont = (0..p.n).filter(|&j| !p.is_int[j] && lo[j] < up[j]).count();
        if ncont == 0 {
            return None;
        }
        Some(ContLp { lp: None, frac: ncont as f64 / free as f64, t0: crate::ticks::total(), cost: 0.0, calls: 0, improved: 0, skipped: 0, failed: 0, verbose: v.contains('v') })
    }

    /// 実行可能な点 `x` (目的値 `z`、定数項なし) の連続の列を、整数の列を固定した LP の最適値に置き換える。良くなったら真。
    /// `lo`/`up` は局所探索の境界 (連続の列はこの範囲で動かす)
    pub(super) fn polish(&mut self, p: &MipProblem, lo: &[f64], up: &[f64], x: &mut [f64], z: f64, t_end: Instant) -> bool {
        let now = crate::ticks::total();
        if self.cost > self.frac * (now - self.t0) {
            self.skipped += 1;
            return false;
        }
        self.calls += 1;
        let lp = self.lp.get_or_insert_with(|| {
            let (mut l, mut u) = (lo.to_vec(), up.to_vec());
            for j in 0..p.n {
                if p.is_int[j] {
                    l[j] = x[j];
                    u[j] = x[j];
                }
            }
            TwoStageLp::new(&l, &u, &p.cost, &p.rows, &p.row_lo, &p.row_up)
        });
        for j in 0..p.n {
            if p.is_int[j] {
                lp.set_col_bounds(j, x[j], x[j]);
            }
        }
        let st = lp.solve(&SolveLimits { deadline: Some(t_end), ..Default::default() });
        let mut ok = false;
        if st == LpStatus::Optimal {
            let mut y = lp.col_values();
            for j in 0..p.n {
                if p.is_int[j] {
                    y[j] = x[j];
                } else {
                    y[j] = y[j].clamp(lo[j], up[j]);
                }
            }
            let zy: f64 = (0..p.n).map(|j| p.cost[j] * y[j]).sum();
            if zy < z - 1e-9 * z.abs().max(1.0) && p.is_feasible(&y, 1e-6) {
                x.copy_from_slice(&y);
                self.improved += 1;
                ok = true;
            }
        } else {
            self.failed += 1;
        }
        self.cost += crate::ticks::total() - now;
        ok
    }

    pub(super) fn report(&self) {
        if self.verbose {
            let all = crate::ticks::total() - self.t0;
            eprintln!(
                "MIP:   [localmip] CONTLP: frac {:.3}, calls {}, improved {}, skipped {}, failed {}, LP work share {:.3}",
                self.frac,
                self.calls,
                self.improved,
                self.skipped,
                self.failed,
                if all > 0.0 { self.cost / all } else { 0.0 }
            );
        }
    }
}
