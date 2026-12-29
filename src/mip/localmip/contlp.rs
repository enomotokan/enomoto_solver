//! `ENOMOTO_MIP_LMIP_CONTLP` (analysis/heurcont_20261202 の段階 2。2026-12-02 から既定 `1` (単体法の版)、`0`・`off` で前の形): 連続の列の多い問題で、Local-MIP が実行可能な点に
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
//!
//! 既定化の根拠 (analysis/heurcont_20261202/s2/README.md の P の節): MIPLIB の 58 問 × 種 1〜3、60 秒で、既定との SGM 比は
//! 1T 1.000 [0.997, 1.004]・4T 0.986 [0.966, 1.007]、解けた数 1T 122 → 123・4T 139 → 141、全種 1.25 倍超の遅れなし、誤答 0。
//!
//! `p` (既定ではない。利用者の指示で並べて試した形、値に `p` を含めたときだけ): 評価を PDLP ([`crate::interior_point::pdlp`]、行列ベクトル積だけ) で先にする。
//! - 解く LP は、連続の列を含む行だけ、連続の列とその行の余裕の列 (`Σ_連続 a x − s = 0`、`s` は行の範囲から整数の部分を引いた範囲)。
//!   行列はいつも同じで、毎回変わるのは余裕の列の境界だけ。前の回の主・双対の点から温かく始める。
//! - 打ち切りの精度は、比べたい差から決める: 見積もった LP の値 (直前の評価の LP の値、なければ局所探索の点の値 `z`) と今の最良
//!   `best` の差を、PDLP の相対誤差の分母 (1 + |見積もり| + |best|) で割った値。差が分かる精度まで解けば足り、それ以上は解かない。
//! - PDLP の値が `best` より良いと出たときだけ、双対単体法 (温かい再開) で解き直して正確な値にする。最良がまだない (最初の解) なら
//!   単体法だけ。
//! - PDLP は手間の数え ([`crate::ticks`]) を持たないので、反復ごとに行列ベクトル積 2 回分 (2 × 非零) を `LU` の手間として足す。
//! - `c` (確かめ用): PDLP で見送った点も単体法で解き、見誤り (PDLP では良くならないとしたが単体法では良くなる、とその逆) を数える。

use crate::mip::lp::{LpStatus, SolveLimits};
use crate::mip::lp_api::MipLp;
use crate::mip::problem::MipProblem;
use crate::simplex::mip_lp::{LpShare, RowsOf, TwoStageLp};
use crate::interior_point::pdlp::{solve_pdlp_from, PdlpOptions};
use std::time::Instant;

/// `p` の PDLP の LP (連続の列を含む行と、連続の列 + 余裕の列)
struct PdlpLp {
    a: crate::sparse::FaerCsr,
    /// 連続の列 (元の番号)
    cols: Vec<usize>,
    /// 行 (元の番号)
    rows: Vec<usize>,
    c: Vec<f64>,
    nnz: usize,
    /// 前の回の主・双対の点 (温かい開始)
    prev: Option<(Vec<f64>, Vec<f64>)>,
}

pub(super) fn mode() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_LMIP_CONTLP", "1")
}

pub(super) struct ContLp {
    lp: Option<TwoStageLp>,
    /// 同じ問題を探すほかのスレッドと LP の行列を共有する置き場所
    pub share: Option<std::sync::Arc<LpShare>>,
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
    pdlp: Option<PdlpLp>,
    use_pdlp: bool,
    check: bool,
    /// 秒: 単体法・PDLP の評価の合計
    pub simplex_secs: f64,
    pub pdlp_secs: f64,
    pub simplex_calls: u64,
    pub pdlp_calls: u64,
    pub pdlp_iters: u64,
    /// PDLP で見送った回数・単体法に回した回数
    pub pdlp_reject: u64,
    pub pdlp_accept: u64,
    /// `c`: 見誤り (見送ったが単体法では良くなる / 回したが単体法では良くならない)
    pub miss_reject: u64,
    pub miss_accept: u64,
    /// PDLP が精度に届かなかった回数 (見送りに数える)
    pub pdlp_unsolved: u64,
    /// 直前の評価の LP の値 (PDLP の打ち切りの精度を決めるのに使う)
    last_val: Option<f64>,
}

impl ContLp {
    pub(super) fn new(p: &MipProblem, lo: &[f64], up: &[f64]) -> Option<Self> {
        let v = mode()?;
        let free = (0..p.n).filter(|&j| lo[j] < up[j]).count();
        let ncont = (0..p.n).filter(|&j| !p.is_int[j] && lo[j] < up[j]).count();
        if ncont == 0 {
            return None;
        }
        Some(ContLp { lp: None, share: None, frac: ncont as f64 / free as f64, t0: crate::ticks::total(), cost: 0.0, calls: 0, improved: 0, skipped: 0, failed: 0, verbose: v.contains('v'), pdlp: None, use_pdlp: v.contains('p'), check: v.contains('c'), simplex_secs: 0.0, pdlp_secs: 0.0, simplex_calls: 0, pdlp_calls: 0, pdlp_iters: 0, pdlp_reject: 0, pdlp_accept: 0, miss_reject: 0, miss_accept: 0, pdlp_unsolved: 0, last_val: None })
    }

    /// 実行可能な点 `x` (目的値 `z`、定数項なし) の連続の列を、整数の列を固定した LP の最適値に置き換える。良くなったら真。
    /// `lo`/`up` は局所探索の境界 (連続の列はこの範囲で動かす)、`best` は局所探索の最良 (なければ +inf)
    pub(super) fn polish(&mut self, p: &MipProblem, lo: &[f64], up: &[f64], x: &mut [f64], z: f64, best: f64, t_end: Instant) -> bool {
        // このスレッドの期限 ([`crate::cancel::with_deadline`]、FJ のスレッドでは DLSTRICT の `j`) を過ぎていれば LP を作らない。
        // 大きな問題では LP の用意 (TwoStageLp の構築・列の表・価格の表・解の確定) だけで 1 回に数秒かかり、単体法の反復の中の期限の確かめに
        // 届く前に期限を越える (neos-5114902-kasavu の 4 スレッド、93 万行で、止める合図の後 7〜10 秒。analysis/ticksdl_20261208)。期限の前は変えない
        // PRECHAIN の worker ([`super::HALT_STEP`]) では、求解の期限の後に止める合図 (halted) が立っていても LP を作らない
        if crate::cancel::deadline_passed() || (super::HALT_STEP.with(|c| c.get()) && crate::cancel::halted()) {
            self.skipped += 1;
            return false;
        }
        let now = crate::ticks::total();
        if self.cost > self.frac * (now - self.t0) {
            self.skipped += 1;
            return false;
        }
        self.calls += 1;
        let r = if self.use_pdlp && best.is_finite() {
            let t = Instant::now();
            let pz = self.pdlp_eval(p, lo, up, x, z, best, t_end);
            self.pdlp_secs += t.elapsed().as_secs_f64();
            self.pdlp_calls += 1;
            let go = pz.is_some_and(|v| v < best);
            if go {
                self.pdlp_accept += 1;
            } else {
                self.pdlp_reject += 1;
            }
            if go || self.check {
                let mut y = x.to_vec();
                // `c` の確かめは局所探索の切れ目の期限で打ち切らない (PDLP が切れ目を使い切ると単体法が解けず、見誤りを数えられない)
                // 正確な値に直す単体法は、局所探索の切れ目を PDLP が使い切っていても、PDLP に使ったのと同じ秒までは回す
                let pd = t.elapsed();
                let dl = if go { t_end.max(Instant::now() + pd) } else { t_end.max(Instant::now() + std::time::Duration::from_secs(3600)) };
                let ok = self.simplex_eval(p, lo, up, &mut y, z, dl);
                let improves_best = ok && (0..p.n).map(|j| p.cost[j] * y[j]).sum::<f64>() < best;
                if self.check {
                    let zy: f64 = (0..p.n).map(|j| p.cost[j] * y[j]).sum();
                    eprintln!("MIP:   [localmip] CONTLP simplex: improved {ok}, value {zy:.6e}, improves best {improves_best}, pdlp go {go}");
                    if go && !improves_best {
                        self.miss_accept += 1;
                    }
                    if !go && improves_best {
                        self.miss_reject += 1;
                    }
                }
                if go && ok {
                    x.copy_from_slice(&y);
                }
                go && ok
            } else {
                false
            }
        } else {
            self.simplex_eval(p, lo, up, x, z, t_end)
        };
        self.cost += crate::ticks::total() - now;
        r
    }

    /// 連続の列の LP を PDLP で解き、目的値 (整数の部分を含む、定数項なし) を返す。打ち切りの精度は見積もった LP の値と `best` の差から
    fn pdlp_eval(&mut self, p: &MipProblem, lo: &[f64], up: &[f64], x: &[f64], z: f64, best: f64, t_end: Instant) -> Option<f64> {
        let check = self.check;
        let d = self.pdlp.get_or_insert_with(|| {
            let mut idx = vec![usize::MAX; p.n];
            let cols: Vec<usize> = (0..p.n).filter(|&j| !p.is_int[j] && lo[j] < up[j]).collect();
            for (k, &j) in cols.iter().enumerate() {
                idx[j] = k;
            }
            let rows: Vec<usize> = (0..p.m).filter(|&i| p.rows[i].iter().any(|&(j, _)| idx[j] != usize::MAX)).collect();
            let k = cols.len();
            let mut ar: Vec<Vec<(usize, f64)>> = Vec::with_capacity(rows.len());
            for (r, &i) in rows.iter().enumerate() {
                let mut v: Vec<(usize, f64)> = p.rows[i].iter().filter(|&&(j, _)| idx[j] != usize::MAX).map(|&(j, a)| (idx[j], a)).collect();
                v.push((k + r, -1.0));
                ar.push(v);
            }
            let nnz = ar.iter().map(|r| r.len()).sum();
            let a = crate::sparse::csr_from_rows(&ar, k + rows.len());
            let mut c: Vec<f64> = cols.iter().map(|&j| p.cost[j]).collect();
            c.resize(k + rows.len(), 0.0);
            PdlpLp { a, cols, rows, c, nnz, prev: None }
        });
        let k = d.cols.len();
        let nr = d.rows.len();
        let mut fixed = vec![true; p.n];
        for &j in &d.cols {
            fixed[j] = false;
        }
        // 固定した列 (整数と、境界の幅のない連続) の目的値と、行ごとの寄与
        let zf: f64 = (0..p.n).filter(|&j| fixed[j]).map(|j| p.cost[j] * x[j]).sum();
        let mut l = Vec::with_capacity(k + nr);
        let mut u = Vec::with_capacity(k + nr);
        for &j in &d.cols {
            l.push(lo[j]);
            u.push(up[j]);
        }
        for &i in &d.rows {
            let fi: f64 = p.rows[i].iter().filter(|&&(j, _)| fixed[j]).map(|&(j, a)| a * x[j]).sum();
            l.push(p.row_lo[i] - fi);
            u.push(p.row_up[i] - fi);
        }
        let b = vec![0.0; nr];
        // 比べたい差 (z − best) が分かる精度: PDLP の相対誤差の分母で割る
        // 見積もる LP の値は、直前の評価の LP の値 (なければ点の値 `z`) で代える (続く点の LP の値は近い。点の値と最良はほとんど同じ
        // ことが多く、それで決めると精度が要らないほど細かくなる)
        let guess = self.last_val.unwrap_or(z);
        let eps = ((guess - best).abs() / (1.0 + guess.abs() + best.abs())).max(f64::EPSILON);
        // `c` の確かめでは切れ目の期限で打ち切らない (精度に届くまでの秒を測る。1 回 20 秒まで)
        let tl = if check { 20.0 } else { t_end.saturating_duration_since(Instant::now()).as_secs_f64() };
        let x0: Vec<f64> = d.cols.iter().map(|&j| x[j]).chain(d.rows.iter().map(|&i| p.rows[i].iter().filter(|&&(j, _)| !fixed[j]).map(|&(j, a)| a * x[j]).sum())).collect();
        let y0 = d.prev.as_ref().map(|(_, y)| y.clone()).unwrap_or_else(|| vec![0.0; nr]);
        let t = Instant::now();
        let r = solve_pdlp_from(&d.a, &b, &d.c, &l, &u, &PdlpOptions { eps, max_iters: usize::MAX, time_limit: tl, max_restarts: usize::MAX }, Some((&x0, &y0)));
        self.pdlp_iters += r.iters as u64;
        crate::ticks::add(crate::ticks::LU, 2 * d.nnz as u64 * r.iters as u64);
        let pz = zf + d.c.iter().zip(&r.x).map(|(c, v)| c * v).sum::<f64>();
        d.prev = Some((r.x, r.y));
        self.last_val = Some(pz);
        if r.status != crate::types::Status::Optimal {
            self.pdlp_unsolved += 1;
        }
        if check {
            eprintln!(
                "MIP:   [localmip] CONTLP pdlp: eps {eps:.2e}, {:?}, {} iters, {:.3}s, rel ({:.1e}, {:.1e}, {:.1e}), value {pz:.6e}, point {z:.6e}, best {best:.6e}",
                r.status,
                r.iters,
                t.elapsed().as_secs_f64(),
                r.rel.0,
                r.rel.1,
                r.rel.2
            );
        }
        (r.status == crate::types::Status::Optimal).then_some(pz)
    }

    /// 双対単体法 (温かい再開) で連続の列の LP を解き、`z` より良ければ `x` を置き換えて真
    fn simplex_eval(&mut self, p: &MipProblem, lo: &[f64], up: &[f64], x: &mut [f64], z: f64, t_end: Instant) -> bool {
        let t = Instant::now();
        self.simplex_calls += 1;
        let r = self.simplex_eval0(p, lo, up, x, z, t_end);
        self.simplex_secs += t.elapsed().as_secs_f64();
        let us = t.elapsed().as_micros() as u64;
        crate::mip::dyncount_pre::raw(crate::mip::dyncount_pre::K::LMSLICE_LP, [r as u64, us, 0], us);
        r
    }

    fn simplex_eval0(&mut self, p: &MipProblem, lo: &[f64], up: &[f64], x: &mut [f64], z: f64, t_end: Instant) -> bool {
        let share = &self.share;
        let lp = self.lp.get_or_insert_with(|| {
            let (mut l, mut u) = (lo.to_vec(), up.to_vec());
            for j in 0..p.n {
                if p.is_int[j] {
                    l[j] = x[j];
                    u[j] = x[j];
                }
            }
            TwoStageLp::new_shared(&l, &u, &p.cost, RowsOf::Arc(p.rows.arc()), &p.row_lo, &p.row_up, share.clone())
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
            self.last_val = Some(zy);
            if zy < z - 1e-9 * z.abs().max(1.0) && p.is_feasible(&y, 1e-6) {
                x.copy_from_slice(&y);
                self.improved += 1;
                ok = true;
            }
        } else {
            self.failed += 1;
        }
        ok
    }

    pub(super) fn report(&self) {
        if self.verbose {
            let all = crate::ticks::total() - self.t0;
            eprintln!(
                "MIP:   [localmip] CONTLP: frac {:.3}, calls {}, improved {}, skipped {}, failed {}, LP work share {:.3}, simplex {} calls {:.3}s, pdlp {} calls {:.3}s {} iters, unsolved {} (to simplex {}, rejected {}, misjudged: rejected-but-improves {}, accepted-but-not {})",
                self.frac,
                self.calls,
                self.improved,
                self.skipped,
                self.failed,
                if all > 0.0 { self.cost / all } else { 0.0 },
                self.simplex_calls,
                self.simplex_secs,
                self.pdlp_calls,
                self.pdlp_secs,
                self.pdlp_iters,
                self.pdlp_unsolved,
                self.pdlp_accept,
                self.pdlp_reject,
                self.miss_reject,
                self.miss_accept
            );
        }
    }
}
