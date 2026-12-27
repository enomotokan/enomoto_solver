//! 試作 `ENOMOTO_MIP_INTPROBE` (既定は切、analysis/intprobe_20261227): 0-1 でない一般の整数列の試し固定。
//!
//! 前処理の探り ([`super::probe`]・前処理の LCG の `P`) は 0-1 の列だけを試す。30n20b8 では、費用の大きい整数列 2 本 (0〜40・0〜30) を
//! 0 に置くと伝播だけで矛盾し、どちらも 1 以上に締まって根の LP が 123.6 → 151 になる (analysis/reorder_20261227 の diag2)。
//!
//! 文字:
//! - `a` (前処理、[`pre`]): 目的に効く一般の整数列を、目的に良い側の端に置いて伝播する。矛盾なら端を 1 つ動かせる。矛盾が続く間は幅を
//!   倍にし (x ≤ 下限 + 1、+ 3、+ 7、…)、二分で最も遠い矛盾する幅を求める。元の問題だけから出る締め (打ち切り値を使わない) なので大域的に正しい
//! - `b` (根の LP の後、[`Solver::intprobe_round`]): LP の値が小数の一般の整数列を、x ≤ ⌊x*⌋ と x ≥ ⌈x*⌉ に置いて伝播する。片方が矛盾なら
//!   反対側に締め、両方とも残れば両側に共通の締め (整数列だけ) を取る。LP の値が上がる間くり返す
//! - `z`: `a` で、目的に効かない一般の整数列も両端から試す (数え用)
//! - `u`: 途中でやめない (数え用)
//!
//! やめ方 (決め打ちの上限は置かない): `a` は、次の 1 本の見込みの得 (当たる見込みの Jeffreys の事後平均 × 当たり 1 回の得の平均) ÷ 1 本の
//! 手間の平均が、前処理のほかの段の限界の効率 ([`super::premarg::limit`]) を下回ったら。得は [`super::premarg`] と同じ単位 (外した非零) で、
//! 固定なら列の非零、締めだけなら幅の縮んだ割合 × 列の非零。`b` は手間の取り分が当たる見込みを越えたら ([`super::outcome_pre::share_ok`])。
//! 1 本も締まらなければ、境界を変えず、手間の時計も元に戻す (1 スレッド)。既定と同じ道筋になる。

use super::domain::Domain;
use super::lp::LpStatus;
use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_INTPROBE").is_some_and(|v| v.contains(c))
}

/// 境界の大きさの上限: これを越えると、整数の丸めの許容 (1e-6) が倍精度の桁に近づいて隣の整数と見分けにくい (正しさのための線)
const MAX_ABS: f64 = 1e9;

/// `j` を端から幅 `k` の範囲 (`lower`: x ≤ 下限 + k、でなければ x ≥ 上限 − k) に置くと、伝播で矛盾するか
fn refuted(p: &MipProblem, dom: &mut Domain, j: usize, lower: bool, k: f64) -> bool {
    let pos = dom.stack_len();
    if lower {
        dom.tighten_upper(p, j, dom.lo[j] + k);
    } else {
        dom.tighten_lower(p, j, dom.up[j] - k);
    }
    let ok = !dom.infeasible && dom.propagate(p);
    dom.backtrack_to(p, pos);
    !ok
}

/// `j` の端から矛盾する最も広い幅 + 1 (= 端を動かせる量)。0 なら動かない。`probes` は試しの数。列の範囲の全部が矛盾したら `None`
fn climb(p: &MipProblem, dom: &mut Domain, j: usize, lower: bool, probes: &mut usize) -> Option<f64> {
    let width = dom.up[j] - dom.lo[j];
    let mut test = |dom: &mut Domain, k: f64| {
        *probes += 1;
        refuted(p, dom, j, lower, k)
    };
    if !test(dom, 0.0) {
        return Some(0.0);
    }
    // bad: 矛盾する幅、good: 矛盾しなかった幅。範囲の全部 (幅 width) が矛盾するのは問題が実行不能のとき
    let (mut bad, mut good) = (0.0f64, f64::INFINITY);
    while good.is_infinite() {
        if super::presolve_stop() {
            return Some(bad + 1.0);
        }
        let k = 2.0 * bad + 1.0;
        if k >= width || k > MAX_ABS {
            if k > MAX_ABS && k < width {
                return Some(bad + 1.0);
            }
            if test(dom, width) {
                return None;
            }
            good = width;
        } else if test(dom, k) {
            bad = k;
        } else {
            good = k;
        }
    }
    while good - bad > 1.0 {
        if super::presolve_stop() {
            break;
        }
        let k = ((good + bad) / 2.0).floor();
        if test(dom, k) {
            bad = k;
        } else {
            good = k;
        }
    }
    Some(bad + 1.0)
}

/// 試す順の点: |費用| × 動ける幅 (列が目的を動かせる量)。幅に限りがない列どうしは |費用| で比べる。同点は列の番号の順 (安定な並べ替え)
fn score(cost: f64, width: f64) -> (f64, f64) {
    (if cost == 0.0 { 0.0 } else { cost.abs() * width }, cost.abs())
}

fn cmp_score(a: (f64, f64), b: (f64, f64)) -> std::cmp::Ordering {
    a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1))
}

/// 締めの得 (外した非零の単位)。上限・下限のない幅は、動いた量 ÷ (動いた量 + 1) を割合とする
fn gain(p: &MipProblem, j: usize, (l0, u0): (f64, f64), (l1, u1): (f64, f64)) -> f64 {
    let nnz = p.cols[j].len() as f64;
    if u1 <= l1 {
        return nnz;
    }
    let moved = if l1 > l0 && l0.is_finite() { l1 - l0 } else { 0.0 } + if u1 < u0 && u0.is_finite() { u0 - u1 } else { 0.0 };
    nnz * if (u0 - l0).is_finite() { moved / (u0 - l0) } else { moved / (moved + 1.0) }
}

/// 形 a。締めた列 (試した列と、その伝播で締まった列) の数。実行不能と分かれば `None`
pub(crate) fn pre(prob: &mut MipProblem, verbose: bool) -> Option<usize> {
    if !has('a') || super::presolve_stop() {
        return Some(0);
    }
    let general = |p: &MipProblem, lo: f64, up: f64, j: usize| p.is_int[j] && up - lo > 0.0 && !(lo >= 0.0 && up <= 1.0);
    if !(0..prob.n).any(|j| general(prob, prob.col_lo[j], prob.col_up[j], j)) {
        return Some(0);
    }
    let det = super::solver::rr2_det();
    let snap = det.then(crate::ticks::snap);
    let t0 = std::time::Instant::now();
    let p: &MipProblem = prob;
    let mut dom = Domain::new(p);
    if !dom.propagate(p) {
        return None;
    }
    // (列, 下端からか)。目的に効く列は良い側だけ、|費用| × 動ける幅の大きい順 ([`score`])
    let mut cand: Vec<(usize, bool)> = Vec::new();
    for j in (0..p.n).filter(|&j| general(p, dom.lo[j], dom.up[j], j)) {
        if p.cost[j] != 0.0 {
            cand.push((j, p.cost[j] > 0.0));
        } else if has('z') {
            cand.extend([(j, true), (j, false)]);
        }
    }
    cand.retain(|&(j, l)| if l { dom.lo[j].abs() <= MAX_ABS } else { dom.up[j].abs() <= MAX_ABS });
    let sc = |j: usize| score(p.cost[j], dom.up[j] - dom.lo[j]);
    cand.sort_by(|a, b| cmp_score(sc(b.0), sc(a.0)));
    let ncol0 = cand.len();
    let limit = super::premarg::limit(p.nnz).filter(|_| !has('u'));
    let (base_lo, base_up) = (dom.lo.clone(), dom.up.clone());
    let nnz_mean = cand.iter().map(|&(j, _)| p.cols[j].len() as f64).sum::<f64>() / ncol0.max(1) as f64;
    let (mut n, mut hit, mut total, mut probes, mut units, mut stopped) = (0usize, [0usize; 2], 0.0f64, 0usize, 0.0f64, "");
    let tk0 = crate::ticks::total();
    for &(j, lower) in &cand {
        if super::presolve_stop() {
            stopped = ", stopped (deadline)";
            break;
        }
        if n > 0 {
            if let Some(l) = limit {
                let h = (hit[0] + hit[1]) as f64;
                let per_hit = if h > 0.0 { total / h } else { nnz_mean };
                let cost = (crate::ticks::total() - tk0) / n as f64;
                if (h + 0.5) / (n as f64 + 1.0) * per_hit < l * cost {
                    stopped = ", stopped (efficiency)";
                    break;
                }
            }
        }
        if !general(p, dom.lo[j], dom.up[j], j) {
            continue;
        }
        n += 1;
        let Some(step) = climb(p, &mut dom, j, lower, &mut probes) else { return None };
        if step == 0.0 {
            continue;
        }
        let before = (dom.lo.clone(), dom.up.clone());
        if lower {
            dom.tighten_lower(p, j, before.0[j] + step);
        } else {
            dom.tighten_upper(p, j, before.1[j] - step);
        }
        if dom.infeasible || !dom.propagate(p) {
            return None;
        }
        hit[(p.cost[j] == 0.0) as usize] += 1;
        units += step;
        total += (0..p.n).filter(|&k| p.is_int[k]).map(|k| (k, (before.0[k], before.1[k]), (dom.lo[k], dom.up[k]))).filter(|e| e.1 != e.2).map(|(k, a, b)| gain(p, k, a, b)).sum::<f64>();
        if verbose && has('d') {
            eprintln!("MIP: INTPROBE a: column {j} (cost {}, {} nonzeros): [{}, {}] -> [{}, {}]", p.cost[j], p.cols[j].len(), before.0[j], before.1[j], dom.lo[j], dom.up[j]);
        }
    }
    let hits = hit[0] + hit[1];
    let work = crate::ticks::total() - tk0;
    // 探りの前の伝播だけで締まる分は数えない
    let other = (0..p.n).filter(|&k| p.is_int[k] && (dom.lo[k] > base_lo[k] || dom.up[k] < base_up[k])).count();
    let fixed = (0..p.n).filter(|&k| p.is_int[k] && dom.lo[k] == dom.up[k] && base_lo[k] < base_up[k]).count();
    if verbose {
        eprintln!(
            "MIP: INTPROBE a: {ncol0} candidates, {n} tried ({probes} probes), tightened {} with cost + {} without, {units} units; {other} integer columns tightened, {fixed} fixed, gain {total:.1} nnz, {work:.3e} ticks, limit {limit:?}{stopped} ({:.3}s)",
            hit[0],
            hit[1],
            t0.elapsed().as_secs_f64()
        );
    }
    if hits == 0 {
        if let Some(s) = &snap {
            crate::ticks::restore(s);
        }
        return Some(0);
    }
    super::premarg::record("intprobe", work, total);
    let (lo, up) = (std::mem::take(&mut dom.lo), std::mem::take(&mut dom.up));
    for k in 0..prob.n {
        prob.col_lo[k] = prob.col_lo[k].max(lo[k]);
        prob.col_up[k] = prob.col_up[k].min(up[k]);
    }
    Some(other)
}

/// 形 b の成績
#[derive(Default)]
pub(crate) struct Stat {
    n: usize,
    hit: usize,
    secs: f64,
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 形 b: 根のカットのループの 1 ラウンド (LP は最適)
    pub(super) fn intprobe_round(&mut self, round: usize) {
        if !has('b') {
            return;
        }
        let p = self.p;
        let det = super::solver::rr2_det();
        let t0 = std::time::Instant::now();
        let clk = || if det { crate::ticks::total() as f64 * 1e-9 } else { t0.elapsed().as_secs_f64() };
        loop {
            if self.dom.infeasible || self.time_up() {
                return;
            }
            let x = self.lp.col_values();
            let mut cand: Vec<usize> = (0..p.n)
                .filter(|&j| p.is_int[j] && self.dom.up[j] > self.dom.lo[j] && !(self.dom.lo[j] >= 0.0 && self.dom.up[j] <= 1.0) && (x[j] - x[j].round()).abs() > 1e-6 && x[j].abs() <= MAX_ABS)
                .collect();
            if cand.is_empty() {
                return;
            }
            // 試す順: |費用| × 動ける幅 × 小数の度合い。費用のない列どうしは小数の度合い、残りの同点は列の番号の順
            let key = |j: usize| {
                let f = (x[j] - x[j].round()).abs();
                (score(p.cost[j], self.dom.up[j] - self.dom.lo[j]).0 * f, f)
            };
            cand.sort_by(|&a, &b| cmp_score(key(b), key(a)));
            let snap = det.then(crate::ticks::snap);
            let (c0, before) = (clk(), self.intprobe.secs);
            let now0 = super::solver::rr2_now().unwrap_or(0.0);
            let (mut one, mut both, mut hull, mut n) = (0usize, 0usize, 0usize, 0usize);
            for &j in &cand {
                if self.time_up() || !(has('u') || super::outcome_pre::share_ok(self.intprobe.n, self.intprobe.hit, self.intprobe.secs, now0)) {
                    break;
                }
                let (fl, ce) = (x[j].floor(), x[j].ceil());
                if fl < self.dom.lo[j] || ce > self.dom.up[j] {
                    continue;
                }
                n += 1;
                self.intprobe.n += 1;
                let pos = self.dom.stack_len();
                let mut side = |s: &mut Self, down: bool| {
                    if down {
                        s.dom.tighten_upper(p, j, fl);
                    } else {
                        s.dom.tighten_lower(p, j, ce);
                    }
                    let r = (!s.dom.infeasible && s.dom.propagate(p)).then(|| s.dom.changes_since(pos).collect::<Vec<_>>());
                    s.dom.backtrack_to(p, pos);
                    r
                };
                let (dn, up) = (side(self, true), side(self, false));
                let tight = match (dn, up) {
                    // 両側とも矛盾 (問題が実行不能): 証明には使わず、木に任せる
                    (None, None) => {
                        both += 1;
                        Vec::new()
                    }
                    (None, Some(_)) => vec![(j, false, ce)],
                    (Some(_), None) => vec![(j, true, fl)],
                    (Some(a), Some(b)) => {
                        let mut t = super::probe_hull_bounds(j, &a, &b, &self.dom.lo, &self.dom.up);
                        t.retain(|e| p.is_int[e.0]);
                        hull += t.len();
                        t
                    }
                };
                if !tight.is_empty() {
                    one += (tight[0].0 == j) as usize;
                    self.intprobe.hit += 1;
                    for (k, upper, v) in tight {
                        self.tighten_global_here(k, upper, v);
                        if upper {
                            self.dom.tighten_upper(p, k, v);
                        } else {
                            self.dom.tighten_lower(p, k, v);
                        }
                    }
                    if self.dom.infeasible || !self.dom.propagate(p) {
                        break;
                    }
                }
                self.intprobe.secs = before + (clk() - c0);
            }
            self.intprobe.secs = before + (clk() - c0);
            let z0 = self.lp.objective() + p.offset;
            let changed = one + hull > 0;
            let mut st = None;
            if changed && !self.dom.infeasible {
                self.sync_lp();
                st = Some(self.lp.solve(&self.limits(u64::MAX)));
            } else if let Some(s) = snap.as_ref().filter(|_| !changed) {
                crate::ticks::restore(s);
            }
            let z1 = if changed && st == Some(LpStatus::Optimal) { self.lp.objective() + p.offset } else { z0 };
            if self.params.verbose && n > 0 {
                eprintln!("MIP: INTPROBE b: round {round}: {} fractional general integers, {n} tried, one side refuted {one}, both {both}, hull bounds {hull}, LP {z0:.10e} -> {z1:.10e} ({st:?}) ({:.3}s)", cand.len(), t0.elapsed().as_secs_f64());
            }
            if !(changed && st == Some(LpStatus::Optimal) && z1 > z0 + 1e-9 * z0.abs().max(1.0)) {
                return;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(rows: Vec<Vec<(usize, f64)>>, row_lo: Vec<f64>, row_up: Vec<f64>, up: Vec<f64>) -> MipProblem {
        let n = up.len();
        MipProblem::from_rows(vec![0.0; n], up, vec![1.0; n], 0.0, 1.0, vec![true; n], rows, row_lo, row_up)
    }

    /// 端から矛盾する幅 + 1 を、倍々と二分で過不足なく求める
    #[test]
    fn climb_finds_the_exact_step() {
        // 2x >= 2k − 1 (実行可能なのは x >= k)。行だけなら伝播で締まるので、端の試しの答えを直に確かめる
        for k in [0.0, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 40.0] {
            let p = prob(vec![vec![(0, 2.0)]], vec![2.0 * k - 1.0], vec![f64::INFINITY], vec![40.0]);
            let mut dom = Domain::new(&p);
            let mut probes = 0;
            assert_eq!(climb(&p, &mut dom, 0, true, &mut probes), Some(k), "k {k}");
            assert_eq!((dom.lo[0], dom.up[0]), (0.0, 40.0));
        }
        // 範囲の全部が矛盾する
        let p = prob(vec![vec![(0, 2.0)]], vec![81.0], vec![f64::INFINITY], vec![40.0]);
        assert_eq!(climb(&p, &mut Domain::new(&p), 0, true, &mut 0), None);
    }

    #[test]
    fn score_orders_by_reach_then_cost() {
        assert!(cmp_score(score(100.0, 40.0), score(51.0, 30.0)).is_gt());
        assert!(cmp_score(score(2.0, f64::INFINITY), score(1.0, f64::INFINITY)).is_gt());
        assert!(cmp_score(score(0.0, f64::INFINITY), score(1.0, 1.0)).is_lt());
    }
}
