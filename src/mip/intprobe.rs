//! `ENOMOTO_MIP_INTPROBE` (既定 `a`、`0` で切、analysis/intprobe_20261227): 0-1 でない一般の整数列の試し固定。
//!
//! 前処理の探り ([`super::probe`]・前処理の LCG の `P`) は 0-1 の列だけを試す。30n20b8 では、費用の大きい整数列 2 本 (0〜40・0〜30) を
//! 0 に置くと伝播だけで矛盾し、どちらも 1 以上に締まって根の LP が 123.6 → 151 になる (analysis/reorder_20261227 の diag2)。
//!
//! 文字:
//! - `a` (前処理、[`pre`]): 目的に効く一般の整数列を、目的に良い側の端に置いて伝播する。矛盾なら端を 1 つ動かせる。矛盾が続く間は幅を
//!   倍にし (x ≤ 下限 + 1、+ 3、+ 7、…)、二分で最も遠い矛盾する幅を求める。元の問題だけから出る締め (打ち切り値を使わない) なので大域的に正しい
//! - `c` (試作、既定では使わない。analysis/genaudit_20270102): 目的に効く連続列も試す。端の幅 k を二分で広げ、矛盾した幅の分だけ端を動かす
//!   (点 x = 下限 + k は残す)。二分は幅が許容まで縮むまで。整数列を全部済ませてから試し、整数列の試しは `a` と同じ
//!   連続列の締めは非零を外さず目的の下界を上げるので、外した非零の効率では測れない。代わりに、手間がそれまでの求解の手間 × 当たる見込み
//!   (Jeffreys の事後平均) を越えたらやめる (当たらない間は見込みが 1 / 本数 で下がるので、早くやめる)
//! - `u`: 途中でやめない (数え用)、`d`: 締めた列を 1 本ずつ出す (数え用)
//!
//! 根の LP の後の形 (`b`) と、目的に効かない列も試す形 (`z`) は、効かなかったので消した (同 README)。
//!
//! やめ方 (決め打ちの上限は置かない): 次の 1 本の見込みの得 (当たる見込みの Jeffreys の事後平均 × 当たり 1 回の得の平均) ÷ 1 本の
//! 手間の平均が、前処理のほかの段の限界の効率 ([`super::premarg::limit`]) を下回ったら。得は [`super::premarg`] と同じ単位 (外した非零) で、
//! 固定なら列の非零、締めだけなら幅の縮んだ割合 × 列の非零。
//! 1 本も締まらなければ、境界を変えず、手間の時計も元に戻す (1 スレッド)。既定と同じ道筋になる。

use super::domain::Domain;
use super::problem::MipProblem;

pub(crate) fn has(c: char) -> bool {
    env_def!("ENOMOTO_MIP_INTPROBE", "a").is_some_and(|v| v.contains(c))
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

/// `j` の端から矛盾する最も広い幅 + 1 (= 端を動かせる量)。0 なら動かない。`probes` は試しの数。
/// 量は範囲の幅まで (範囲の全部が矛盾する実行不能な問題は、反対の端に置いた後の伝播で分かる)
fn climb(p: &MipProblem, dom: &mut Domain, j: usize, lower: bool, probes: &mut usize) -> f64 {
    let width = dom.up[j] - dom.lo[j];
    let mut test = |dom: &mut Domain, k: f64| {
        *probes += 1;
        refuted(p, dom, j, lower, k)
    };
    if !test(dom, 0.0) {
        return 0.0;
    }
    // bad: 矛盾する幅、good: 矛盾しなかった幅 (範囲の全部 = width は、置いても境界が動かないので試さずに矛盾なしとみなす)
    let (mut bad, mut good) = (0.0f64, f64::INFINITY);
    while good.is_infinite() {
        let k = 2.0 * bad + 1.0;
        if super::presolve_stop() || (k > MAX_ABS && k < width) {
            return bad + 1.0;
        }
        if k >= width {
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
    bad + 1.0
}

/// 連続列の版: `j` の端から矛盾する幅 (端を動かせる量)。矛盾は「幅 k の中に解がない」ことなので、端を k だけ動かしても解を失わない
fn climb_cont(p: &MipProblem, dom: &mut Domain, j: usize, lower: bool, probes: &mut usize) -> f64 {
    let (lo, up) = (dom.lo[j], dom.up[j]);
    let width = up - lo;
    let end = if lower { lo } else { up };
    // 境界の許容より狭い動きは意味がない
    let tol = super::domain::FEASTOL * (1.0 + end.abs());
    let mut test = |dom: &mut Domain, k: f64| {
        *probes += 1;
        refuted(p, dom, j, lower, k)
    };
    if width <= tol || !test(dom, 0.0) {
        return 0.0;
    }
    let (mut bad, mut good) = (0.0f64, width);
    loop {
        if super::presolve_stop() {
            break;
        }
        // 幅に限りがなければ倍々に (はじめは端の大きさ、小さければ 1)
        let k = if good.is_finite() { 0.5 * (bad + good) } else if bad > 0.0 { 2.0 * bad } else { end.abs().max(1.0) };
        if k > MAX_ABS || good - bad <= tol {
            break;
        }
        if test(dom, k) { bad = k } else { good = k }
    }
    // 伝播の矛盾は行の許容を越えた所で出るので、許容の分だけ控える
    if bad > tol { bad - tol } else { 0.0 }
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
    let with_cont = env_str!("ENOMOTO_MIP_INTPROBE").is_some_and(|v| v.contains('c'));
    let general = |p: &MipProblem, lo: f64, up: f64, j: usize| if p.is_int[j] { up - lo > 0.0 && !(lo >= 0.0 && up <= 1.0) } else { with_cont && p.cost[j] != 0.0 && up - lo > 0.0 };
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
        }
    }
    cand.retain(|&(j, l)| if l { dom.lo[j].abs() <= MAX_ABS } else { dom.up[j].abs() <= MAX_ABS });
    let sc = |j: usize| score(p.cost[j], dom.up[j] - dom.lo[j]);
    cand.sort_by(|a, b| (!p.is_int[a.0]).cmp(&!p.is_int[b.0]).then(cmp_score(sc(b.0), sc(a.0))));
    let ncol0 = cand.len();
    let limit = super::premarg::limit(p.nnz).filter(|_| !has('u'));
    let (base_lo, base_up) = (dom.lo.clone(), dom.up.clone());
    let nnz_mean = cand.iter().map(|&(j, _)| p.cols[j].len() as f64).sum::<f64>() / ncol0.max(1) as f64;
    let (mut n, mut hits, mut total, mut probes, mut units, mut stopped) = (0usize, 0usize, 0.0f64, 0usize, 0.0f64, "");
    // `c`: 連続列の (試した数, 当たり) と始めの手間、整数列の試しを効率でやめたか
    let (mut cont_st, mut cont_tk, mut int_done) = (None::<(f64, f64)>, None::<f64>, false);
    let mut tried = vec![false; if with_cont { p.n } else { 0 }];
    let tk0 = crate::ticks::total();
    for &(j, lower) in &cand {
        if super::presolve_stop() {
            stopped = ", stopped (deadline)";
            break;
        }
        if !p.is_int[j] {
            let (nc, hc) = *cont_st.get_or_insert((0.0f64, 0.0f64));
            let spent = crate::ticks::total() - *cont_tk.get_or_insert_with(crate::ticks::total);
            if limit.is_some() && spent > (hc + 0.5) / (nc + 1.0) * (crate::ticks::total() - spent) {
                stopped = ", stopped (continuous share)";
                break;
            }
        } else if int_done {
            continue;
        } else if n > 0 {
            if let Some(l) = limit {
                let h = hits as f64;
                let per_hit = if h > 0.0 { total / h } else { nnz_mean };
                let cost = (crate::ticks::total() - tk0) / n as f64;
                if (h + 0.5) / (n as f64 + 1.0) * per_hit < l * cost {
                    stopped = ", stopped (efficiency)";
                    if !with_cont {
                        break;
                    }
                    int_done = true;
                    continue;
                }
            }
        }
        if !general(p, dom.lo[j], dom.up[j], j) {
            continue;
        }
        n += 1;
        if let (Some(c), false) = (&mut cont_st, p.is_int[j]) {
            c.0 += 1.0;
        }
        let step = if p.is_int[j] { climb(p, &mut dom, j, lower, &mut probes) } else { climb_cont(p, &mut dom, j, lower, &mut probes) };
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
        hits += 1;
        if with_cont {
            tried[j] = true;
        }
        if let (Some(c), false) = (&mut cont_st, p.is_int[j]) {
            c.1 += 1.0;
        }
        units += step;
        total += (0..p.n).filter(|&k| p.is_int[k] || k == j).map(|k| (k, (before.0[k], before.1[k]), (dom.lo[k], dom.up[k]))).filter(|e| e.1 != e.2).map(|(k, a, b)| gain(p, k, a, b)).sum::<f64>();
        if verbose && has('d') {
            eprintln!("MIP: INTPROBE a: column {j} (cost {}, {} nonzeros): [{}, {}] -> [{}, {}]", p.cost[j], p.cols[j].len(), before.0[j], before.1[j], dom.lo[j], dom.up[j]);
        }
    }
    let work = crate::ticks::total() - tk0;
    // 探りの前の伝播だけで締まる分は数えない
    let other = (0..p.n).filter(|&k| p.is_int[k] && (dom.lo[k] > base_lo[k] || dom.up[k] < base_up[k])).count();
    let fixed = (0..p.n).filter(|&k| p.is_int[k] && dom.lo[k] == dom.up[k] && base_lo[k] < base_up[k]).count();
    if verbose {
        eprintln!(
            "MIP: INTPROBE a: {ncol0} candidates, {n} tried ({probes} probes), tightened {hits}, {units} units; {other} integer columns tightened, {fixed} fixed, gain {total:.1} nnz, {work:.3e} ticks, limit {limit:?}{stopped} ({:.3}s)",
            t0.elapsed().as_secs_f64()
        );
    }
    if hits == 0 {
        if let Some(s) = &snap {
            crate::ticks::restore(s);
        }
        return Some(0);
    }
    // 記録の得は、ほかの段と同じ「外した非零」= 固定した列の非零だけ。幅が縮んだ分 (`total`) は、自分をやめる見込みにだけ使う。
    // 記録に混ぜると、幅の 1 万分の 1 だけ縮んだ締めが 1e-10 の効率の記録になり、限界の効率 (成果のある記録の最小) がそこまで落ちて、
    // かけ直しの門 (PREMARG の `g`) が素通しになった (piperout-08、1 スレッドで 10 → 17 秒)
    let removed = (0..p.n).filter(|&k| p.is_int[k] && dom.lo[k] == dom.up[k] && base_lo[k] < base_up[k]).map(|k| p.cols[k].len() as f64).sum::<f64>();
    super::premarg::record("intprobe", work, removed);
    let (lo, up) = (std::mem::take(&mut dom.lo), std::mem::take(&mut dom.up));
    for k in 0..prob.n {
        // `c`: 連続列は試した列 (費用のある列) だけ。ほかの連続列に伝播の境界を足すと LP の側に害が出うる
        if with_cont && !prob.is_int[k] && !tried[k] {
            continue;
        }
        prob.col_lo[k] = prob.col_lo[k].max(lo[k]);
        prob.col_up[k] = prob.col_up[k].min(up[k]);
    }
    Some(other)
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
            assert_eq!(climb(&p, &mut dom, 0, true, &mut probes), k, "k {k}");
            assert_eq!((dom.lo[0], dom.up[0]), (0.0, 40.0));
        }
        // 範囲の全部が矛盾する: 反対の端まで動かし、そこに置いた後の伝播で実行不能と分かる
        let p = prob(vec![vec![(0, 2.0)]], vec![81.0], vec![f64::INFINITY], vec![40.0]);
        let mut dom = Domain::new(&p);
        assert_eq!(climb(&p, &mut dom, 0, true, &mut 0), 40.0);
        dom.tighten_lower(&p, 0, 40.0);
        assert!(dom.infeasible || !dom.propagate(&p));
    }

    /// 連続列の版: 伝播では見えない下限を試しで見つけ、実行可能な最小の値を切らない (x ≥ 3 y1 + 2、x ≥ 7 − 4 y1 型の小さな例)
    #[test]
    fn climb_cont_keeps_the_optimum() {
        // x + 5 y ≥ 5、x − 5 y ≥ −1 → y = 1 なら x ≥ 4、y = 0 なら x ≥ 5。真の下限は 4
        let inf = f64::INFINITY;
        for (up, want) in [(40.0, 4.0), (inf, 4.0)] {
            let p = MipProblem::from_rows(vec![0.0; 2], vec![up, 1.0], vec![1.0, 0.0], 0.0, 1.0, vec![false, true], vec![vec![(0, 1.0), (1, 5.0)], vec![(0, 1.0), (1, -5.0)]], vec![5.0, -1.0], vec![inf, inf]);
            let mut dom = Domain::new(&p);
            assert!(dom.propagate(&p));
            let s = climb_cont(&p, &mut dom, 0, true, &mut 0);
            assert!(s > want - 1e-4 && s <= want, "{s}");
        }
    }

    #[test]
    fn score_orders_by_reach_then_cost() {
        assert!(cmp_score(score(100.0, 40.0), score(51.0, 30.0)).is_gt());
        assert!(cmp_score(score(2.0, f64::INFINITY), score(1.0, f64::INFINITY)).is_gt());
        assert!(cmp_score(score(0.0, f64::INFINITY), score(1.0, 1.0)).is_lt());
    }
}
