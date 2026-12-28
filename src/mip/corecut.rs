//! 診断 `ENOMOTO_MIP_CORE2` の文字 `l` (CORECUT の段 1、analysis/corecut_20261228): core の役 ([`crate::mip::core2`]) の核を元の列の行にして、根のカットを
//! 出し切った LP に足すと、下界が「LP だけ」と「核だけ」の良い方を越えるかを数える。1 スレッドの木の始めで 1 回だけ動き、終わったら求解を終える。
//!
//! 予算の 1 区切り B は根までの手間 (役は [`core2::clock`] で数える)。どちらの流れも 4 区切り:
//! - 流れ A: 元の目的で核を取る。区切りごとに、役の下界 (核だけ) と、全部の核の行を足した LP の下界。
//! - 流れ B (往復): LP の被約費用 d を目的にした核の役 (下界 = LP の値 + d の核) を 1 区切り回し、その核の行を LP に足して解き直し、新しい被約費用で次へ。
//!   被約費用の目的は、行の余裕の項 (≥ 0) を落としたものなので、どの実行可能解でも元の目的以下になる。
//! 下界は診断用で、LP の値の丸めは見ていない (段 2 では双対から引き直す必要がある)。
use super::{CoreHost, LcgHost, Solver};
use crate::mip::core2::{self, Core2, Limits, Step};
use crate::mip::lp::LpStatus;
use crate::mip::lp_api::MipLp;
use std::time::Instant;

/// 区切りの数
const K: usize = 4;

/// LP に足した核の行の数え
#[derive(Default)]
struct Add {
    rounds: usize,
    added: usize,
    /// 最初の LP 解を破る行の数と、違反 ÷ ノルムの最大
    viol0: usize,
    eff0: f64,
    iters: u64,
    secs: f64,
    ok: bool,
}

impl<L: MipLp> Solver<'_, L> {
    pub(super) fn corecut_diag(&mut self) {
        if self.params.submip || self.params.threads > 1 || self.snap.is_some() || self.watch.is_some() || self.dom.infeasible {
            return;
        }
        let p = self.p;
        let root = self.dw_root_work();
        let t = Instant::now();
        let m0 = self.lp.num_rows();
        self.corecut_box(None);
        let st = self.lp.solve(&self.limits(u64::MAX));
        if st != LpStatus::Optimal {
            eprintln!("CORECUT: {{\"skip\":\"root LP {st:?}\"}}");
            self.deadline = Some(Instant::now());
            return;
        }
        let z0 = self.lp.objective() + p.offset;
        eprintln!(
            "CORECUT: {{\"at\":\"root\",\"z_lp\":{z0},\"rows\":{m0},\"prob_rows\":{},\"cols\":{},\"ub\":{},\"root_work\":{:.4e},\"secs\":{:.2},\"sym\":{}}}",
            p.m,
            p.n,
            self.prune_limit().min(1e300),
            root,
            self.start.elapsed().as_secs_f64(),
            crate::mip::carry::sym_active()
        );
        let base = self.lp.save_state();
        for flow in ["A", "B"] {
            if flow == "B" {
                // 流れ A の行と境界を外して始めの LP に戻す
                let rm: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m0).collect();
                self.lp.delete_rows(&rm);
                self.corecut_box(None);
                self.lp.restore_state(&base);
                if self.lp.solve(&self.limits(u64::MAX)) != LpStatus::Optimal {
                    break;
                }
            }
            let mut role: Option<Core2> = None;
            // 同じ行を 2 度足さない
            let mut have: crate::fixhash::HashSet<u64> = Default::default();
            for k in 0..K {
                if self.time_up() {
                    break;
                }
                let z = self.lp.objective() + p.offset;
                if role.is_none() || flow == "B" {
                    let mut dom = self.dom.clone();
                    dom.reset_to_root(p);
                    if !dom.propagate(p) {
                        break;
                    }
                    let rc = (flow == "B").then(|| self.corecut_rc(z, &dom));
                    role = Core2::new_with(p, &dom, self.lcg_phase(), rc.as_ref().map(|r| (&r.0[..], r.1)));
                }
                let Some(r) = role.as_mut() else {
                    eprintln!("CORECUT: {{\"at\":\"{flow}\",\"k\":{k},\"none\":true,\"z\":{z}}}");
                    break;
                };
                let (t0, c0) = (Instant::now(), core2::clock());
                let b0 = r.bound();
                let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
                let max_len = self.conflict_max_len_multi();
                let (deadline, n0, tk0) = (self.deadline, r.n0(), crate::ticks::total());
                let mut done = false;
                while !done && core2::clock() - c0 < root && !self.time_up() {
                    // 役の中の区切りは今までの手間なので、比で直す ([`Solver::core2_tick`] と同じ)
                    let (c, u) = (core2::clock() - c0, crate::ticks::total() - tk0);
                    let ticks = (root - c) * if c > 0.0 && u > c { u / c } else { 1.0 };
                    let x0 = self.lcg_phase();
                    let mut h = CoreHost { h: LcgHost { s: self, x0, dropped: false }, n0 };
                    done = r.step(&mut h, &obj, &Limits { ticks, deadline, stop: None, max_len }) == Step::Done;
                }
                let (secs, work) = (t0.elapsed().as_secs_f64(), core2::clock() - c0);
                let (cuts, lost) = r.cuts();
                let (n_ex, n_dep) = (cuts.iter().filter(|c| c.exact).count(), cuts.iter().filter(|c| c.dep).count());
                let len = cuts.iter().map(|c| c.row.len()).sum::<usize>() as f64 / cuts.len().max(1) as f64;
                let (b1, cores) = (r.bound(), r.st.cores);
                let (lo, up) = (r.root_box().0.to_vec(), r.root_box().1.to_vec());
                let tight = self.corecut_box(Some((&lo, &up)));
                let add = self.corecut_add(&cuts, &mut have, root);
                eprintln!(
                    "CORECUT: {{\"at\":\"{flow}\",\"k\":{k},\"core0\":{b0},\"core\":{},\"cores\":{cores},\"cuts\":{},\"exact\":{n_ex},\"dep\":{n_dep},\"lost\":{lost},\"len\":{len:.1},\"tight_cols\":{tight},\"viol\":{},\"eff\":{:.4},\"added\":{},\"lp_rounds\":{},\"z_before\":{z},\"z\":{},\"lp_ok\":{},\"core_secs\":{secs:.2},\"core_work\":{work:.3e},\"lp_secs\":{:.2},\"lp_iters\":{},\"ub\":{},\"done\":{done},\"secs\":{:.1}}}",
                    b1.min(1e300),
                    cuts.len(),
                    add.viol0,
                    add.eff0,
                    add.added,
                    add.rounds,
                    self.lp.objective() + p.offset,
                    add.ok,
                    add.secs,
                    add.iters,
                    self.prune_limit().min(1e300),
                    self.start.elapsed().as_secs_f64()
                );
                // 閉じた (下界が打ち切り値に届いた)・LP が解けなかったらこの流れは終わり
                if !add.ok || done && b1 >= self.prune_limit() - 1e-6 {
                    break;
                }
                if done && flow == "A" {
                    break;
                }
            }
        }
        eprintln!("CORECUT: {{\"at\":\"end\",\"secs\":{:.1},\"diag_secs\":{:.1}}}", self.start.elapsed().as_secs_f64(), t.elapsed().as_secs_f64());
        self.deadline = Some(Instant::now());
    }

    /// LP の列の境界を、大域の境界 (と、あれば役の示した境界との交わり) にする。締まった列の数を返す
    fn corecut_box(&mut self, b: Option<(&[f64], &[f64])>) -> usize {
        let mut k = 0;
        for j in 0..self.p.n {
            let (mut l, mut u) = (self.dom.global_lo[j], self.dom.global_up[j]);
            if let Some((lo, up)) = b {
                let (a, c) = (l.max(lo[j]), u.min(up[j]));
                if a <= c && (a > l || c < u) {
                    k += 1;
                    (l, u) = (a, c);
                }
            }
            if self.lp.col_bounds(j) != (l, u) {
                self.lp.set_col_bounds(j, l, u);
            }
        }
        k
    }

    /// 破られた行を足して解き直すのを、破る行がなくなるか、反復の手間が根の手間 `cap` に届くまで繰り返す
    fn corecut_add(&mut self, cuts: &[core2::CutRow], have: &mut crate::fixhash::HashSet<u64>, cap: f64) -> Add {
        let (t, i0, k0) = (Instant::now(), self.lp.total_iterations(), crate::ticks::total());
        let mut a = Add::default();
        // 締まった境界で解き直してから見る。最初の違反は、締める前の LP 解 (今の値) で数える
        let mut x = self.lp.col_values();
        let key = |c: &core2::CutRow| {
            use std::hash::{BuildHasher, Hash, Hasher};
            let mut h = crate::fixhash::DetState.build_hasher();
            c.row.iter().for_each(|e| (e.0, e.1.to_bits()).hash(&mut h));
            c.lo.to_bits().hash(&mut h);
            h.finish()
        };
        let eff = |c: &core2::CutRow, x: &[f64]| (c.lo - c.row.iter().map(|e| e.1 * x[e.0]).sum::<f64>()) / c.row.iter().map(|e| e.1 * e.1).sum::<f64>().sqrt().max(1e-12);
        for c in cuts {
            let e = eff(c, &x);
            if e > 1e-6 {
                a.viol0 += 1;
                a.eff0 = a.eff0.max(e);
            }
        }
        loop {
            let st = self.lp.solve(&self.limits(u64::MAX));
            a.ok = st == LpStatus::Optimal;
            if !a.ok || crate::ticks::total() - k0 > cap {
                break;
            }
            x = self.lp.col_values();
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = cuts.iter().filter(|c| eff(c, &x) > 1e-6 && have.insert(key(c))).map(|c| (c.row.clone(), c.lo, f64::INFINITY)).collect();
            if rows.is_empty() {
                break;
            }
            a.added += rows.len();
            a.rounds += 1;
            self.lp.add_rows(&rows);
        }
        a.iters = self.lp.total_iterations() - i0;
        a.secs = t.elapsed().as_secs_f64();
        a
    }

    /// LP の被約費用の目的 (係数, 定数項)。係数は `dⱼ > 0` なら下限、`< 0` なら上限からの増えとして効き、その側の境界が無限の列は 0 にする
    fn corecut_rc(&self, z: f64, dom: &crate::mip::domain::Domain) -> (Vec<f64>, f64) {
        let mut d = self.lp.reduced_costs();
        d.truncate(self.p.n);
        let top = d.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        let mut off = z;
        for (j, v) in d.iter_mut().enumerate() {
            let b = if *v > 0.0 { self.lp.col_bounds(j).0 } else { self.lp.col_bounds(j).1 };
            if v.abs() <= 1e-9 * top.max(1.0) || !b.is_finite() || dom.lo[j] == dom.up[j] {
                // 0 にしても、落とした項は ≥ 0 なので目的は弱くなるだけ (固定の列は値が決まっている)
                if b.is_finite() && dom.lo[j] == dom.up[j] {
                    off += *v * (dom.lo[j] - b);
                }
                *v = 0.0;
                continue;
            }
            off -= *v * b;
        }
        (d, off)
    }
}
