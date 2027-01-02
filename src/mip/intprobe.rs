//! `ENOMOTO_MIP_INTPROBE` (既定 `a`、`0` で切、analysis/intprobe_20261227): 0-1 でない一般の整数列の試し固定。
//!
//! 前処理の探り ([`super::probe`]・前処理の LCG の `P`) は 0-1 の列だけを試す。30n20b8 では、費用の大きい整数列 2 本 (0〜40・0〜30) を
//! 0 に置くと伝播だけで矛盾し、どちらも 1 以上に締まって根の LP が 123.6 → 151 になる (analysis/reorder_20261227 の diag2)。
//!
//! 文字:
//! - `a` (前処理、[`pre`]): 目的に効く一般の整数列を、目的に良い側の端に置いて伝播する。矛盾なら端を 1 つ動かせる。矛盾が続く間は幅を
//!   倍にし (x ≤ 下限 + 1、+ 3、+ 7、…)、二分で最も遠い矛盾する幅を求める。元の問題だけから出る締め (打ち切り値を使わない) なので大域的に正しい
//! - `c` (試作、既定では使わない。analysis/genaudit_20270102): 目的に効く連続列も試す。端の幅 k を二分で広げ、矛盾した幅の分だけ端を動かす
//!   (二分は幅が許容まで縮むまで)。書き戻す値は二分の値でなく、矛盾の証明に使った行から計算し直した値 ([`exact_end`])。整数列を全部済ませてから試し、整数列の試しは `a` と同じ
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
use crate::fixhash::HashMap;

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

/// 試した幅 w (x_j の仮定の境界を s w と置く。`lower` なら s = 1、でなければ −1) の一次式 `c + g w`。`w < t` の間だけ正しい
#[derive(Clone, Copy)]
struct Aff {
    c: f64,
    g: f64,
    t: f64,
}

/// 仮定の下の境界 (列, 上限か) → w の一次式
type Ends = HashMap<(usize, bool), Aff>;

/// `f > 0` が成り立つ範囲 (`w < 返り値`)。`scale` は足した項の大きさ。w が増えると成り立ちやすくなる式 (伝播の向きに反する) や、
/// 丸めと見分けられない式では `None`
fn holds_below(f: Aff, scale: f64) -> Option<f64> {
    if f.g == 0.0 {
        (f.c > 1e-9 * scale.max(1.0)).then_some(f.t)
    } else if f.g < -1e-9 {
        Some(f.t.min(f.c / -f.g))
    } else {
        None
    }
}

/// 仮定 x_j ≤ w (`lower`。でなければ x_j ≥ −w の向き) からの伝播が矛盾した直後 (後戻りの前) の記録をたどり、矛盾が成り立つ w の上限を行の式から求める。
///
/// - 記録の境界を、理由の行からもう一度、w の一次式として計算する (行の残りの項の端の和は w の一次式)。連続列はそのまま、整数列は記録の整数 T に
///   丸まる条件 (下限なら 式 > T − 1) を `t` に足して定数にする。どの式も、使った行がすべて成り立てば `w < t` の全部で正しい。
/// - 最後の矛盾 (行の端の和 > 右辺、または 下限 > 上限) も `w < t` の条件にする。
///
/// 返り値を W とすると、w < W のどの仮定も矛盾するので、x_j ≥ W (`lower`) か x_j ≤ −W としてよい。許容は使わないので、行の係数と右辺が 0.5 の倍数なら
/// W もその計算のままの値になる。行でない理由 (含意・カットなど) が記録にあれば `None`
fn exact_end(p: &MipProblem, dom: &Domain, pos: usize, j: usize, lower: bool) -> Option<f64> {
    let s = if lower { 1.0 } else { -1.0 };
    let mut over: Ends = Default::default();
    let mut base: HashMap<(usize, bool), f64> = Default::default();
    for (k, u, old, _, _) in dom.trail(pos) {
        base.entry((k, u)).or_insert(old);
    }
    let at = |over: &Ends, k: usize, u: bool| -> Aff {
        over.get(&(k, u)).copied().unwrap_or_else(|| Aff { c: base.get(&(k, u)).copied().unwrap_or(if u { dom.up[k] } else { dom.lo[k] }), g: 0.0, t: f64::INFINITY })
    };
    // 行 i の端の和 − 右辺 (`over_up`: 最小の和 − 上限、でなければ 下限 − 最大の和)。列 `skip` は除く。正なら破れている
    let excess = |over: &Ends, i: usize, over_up: bool, skip: usize| -> Option<(Aff, f64)> {
        let (sg, rhs) = if over_up { (1.0, p.row_up[i]) } else { (-1.0, p.row_lo[i]) };
        if !rhs.is_finite() {
            return None;
        }
        let (mut f, mut scale, mut err) = (Aff { c: -sg * rhs, g: 0.0, t: f64::INFINITY }, rhs.abs(), 0.0);
        for &(k, a) in p.rows[i].iter().filter(|e| e.0 != skip) {
            let a = sg * a;
            let b = at(over, k, a < 0.0);
            if !b.c.is_finite() {
                return None;
            }
            // 足し算の丸めを補う (Neumaier)
            let (x, y) = (f.c, a * b.c);
            let z = x + y;
            err += if x.abs() >= y.abs() { (x - z) + y } else { (y - z) + x };
            f = Aff { c: z, g: f.g + a * b.g, t: f.t.min(b.t) };
            scale += y.abs();
        }
        f.c += err;
        Some((f, scale))
    };
    let mut first = true;
    for (k, u, _, new, r) in dom.trail(pos) {
        if std::mem::take(&mut first) {
            if (k, u) != (j, lower) {
                return None;
            }
            over.insert((k, u), Aff { c: 0.0, g: s, t: f64::INFINITY });
            continue;
        }
        let i = usize::try_from(r).ok().filter(|&i| i < p.m)?;
        let a = p.rows[i].iter().find(|e| e.0 == k)?.1;
        // 上限を下げるのは、係数が正なら行の上限、負なら行の下限
        let over_up = u == (a > 0.0);
        let (e, scale) = excess(&over, i, over_up, k)?;
        // over_up なら a x ≤ −e、でなければ a x ≥ e
        let q = if over_up { -a } else { a };
        let mut f = Aff { c: e.c / q, g: e.g / q, t: e.t };
        if p.is_int[k] {
            let d = if u { Aff { c: new + 1.0 - f.c, g: -f.g, t: f.t } } else { Aff { c: f.c - (new - 1.0), g: f.g, t: f.t } };
            f = Aff { c: new, g: 0.0, t: holds_below(d, scale / a.abs() + new.abs())? };
        }
        over.insert((k, u), f);
    }
    let w = match dom.conflict? {
        super::domain::ConflictSrc::Row(i, over_up) => {
            let (e, scale) = excess(&over, i, over_up, usize::MAX)?;
            holds_below(e, scale)?
        }
        super::domain::ConflictSrc::Col(k) => {
            let (l, u) = (at(&over, k, false), at(&over, k, true));
            if !(l.c.is_finite() && u.c.is_finite()) {
                return None;
            }
            holds_below(Aff { c: l.c - u.c, g: l.g - u.g, t: l.t.min(u.t) }, l.c.abs() + u.c.abs())?
        }
        _ => return None,
    };
    // −0 を 0 にそろえる
    w.is_finite().then_some(s * w + 0.0)
}

/// 仮定 `x_j ≤ v` (`lower`。でなければ `x_j ≥ v`) が伝播だけで矛盾するとき、その証明から計算した端の値 ([`exact_end`])。
/// 矛盾しない・行でない理由が混じるなら `None`。行の試し ([`super::rowprobe`]) が使う
pub(super) fn end_from_rows(p: &MipProblem, dom: &mut Domain, j: usize, lower: bool, v: f64) -> Option<f64> {
    let pos = dom.stack_len();
    if lower {
        dom.tighten_upper(p, j, v);
    } else {
        dom.tighten_lower(p, j, v);
    }
    let bad = dom.infeasible || !dom.propagate(p);
    let w = if bad { exact_end(p, dom, pos, j, lower) } else { None };
    dom.backtrack_to(p, pos);
    w
}

/// 連続列の版: 矛盾する幅を二分で広げ、最も広い矛盾の証明から端の新しい値を計算する ([`exact_end`])。動かなければ `None`。
/// 二分の値をそのまま (許容を引いて) 使うと −0.0000264 のような半端な境界になり、木が大きく鈍る (graphdraw-gemcutter、analysis/genaudit_20270102)
fn climb_cont(p: &MipProblem, dom: &mut Domain, j: usize, lower: bool, probes: &mut usize) -> Option<f64> {
    let (lo, up) = (dom.lo[j], dom.up[j]);
    let width = up - lo;
    let end = if lower { lo } else { up };
    // 境界の許容より狭い動きは意味がない
    let tol = super::domain::FEASTOL * (1.0 + end.abs());
    // 矛盾しなければ `None`、矛盾すれば証明から出る端 (求まらなければ `Some(None)`)
    let mut test = |dom: &mut Domain, k: f64| -> Option<Option<f64>> {
        *probes += 1;
        let pos = dom.stack_len();
        dom.conflict = None;
        if lower {
            dom.tighten_upper(p, j, lo + k);
        } else {
            dom.tighten_lower(p, j, up - k);
        }
        let ok = !dom.infeasible && dom.propagate(p);
        let w = (!ok).then(|| exact_end(p, dom, pos, j, lower));
        dom.backtrack_to(p, pos);
        w
    };
    if width <= tol {
        return None;
    }
    let mut best = test(dom, 0.0)?;
    let (mut bad, mut good) = (0.0f64, width);
    loop {
        // 証明から出る端までは、試さなくても矛盾する
        if let Some(w) = best {
            bad = bad.max((w - end).abs());
        }
        if super::presolve_stop() {
            break;
        }
        // 幅に限りがなければ倍々に (はじめは端の大きさ、小さければ 1)
        let k = if good.is_finite() { 0.5 * (bad + good) } else if bad > 0.0 { 2.0 * bad } else { end.abs().max(1.0) };
        if k > MAX_ABS || good - bad <= tol {
            break;
        }
        match test(dom, k) {
            Some(w) => {
                bad = k;
                best = match (best, w) {
                    (Some(a), Some(b)) => Some(if lower { a.max(b) } else { a.min(b) }),
                    (a, b) => a.or(b),
                };
            }
            None => good = k,
        }
    }
    best.filter(|&w| if lower { w > lo + tol && w <= up } else { w < up - tol && w >= lo })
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
    // `c`: 連続列の新しい端 (列, 下限か, 値)
    let mut exact: Vec<(usize, bool, f64)> = Vec::new();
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
        // 新しい端の値と動いた量
        let (to, step) = if p.is_int[j] {
            let step = climb(p, &mut dom, j, lower, &mut probes);
            (if lower { dom.lo[j] + step } else { dom.up[j] - step }, step)
        } else if let Some(w) = climb_cont(p, &mut dom, j, lower, &mut probes) {
            (w, if lower { w - dom.lo[j] } else { dom.up[j] - w })
        } else {
            continue;
        };
        if step == 0.0 {
            continue;
        }
        let before = (dom.lo.clone(), dom.up.clone());
        if lower {
            dom.tighten_lower(p, j, to);
        } else {
            dom.tighten_upper(p, j, to);
        }
        if dom.infeasible || !dom.propagate(p) {
            return None;
        }
        hits += 1;
        if !p.is_int[j] {
            exact.push((j, lower, to));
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
        // `c`: 連続列は、証明から計算した値だけを下で書く。ほかの連続列の伝播の境界は写さない
        if with_cont && !prob.is_int[k] {
            continue;
        }
        prob.col_lo[k] = prob.col_lo[k].max(lo[k]);
        prob.col_up[k] = prob.col_up[k].min(up[k]);
    }
    for (j, lower, to) in exact {
        if lower {
            prob.col_lo[j] = prob.col_lo[j].max(to);
        } else {
            prob.col_up[j] = prob.col_up[j].min(to);
        }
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
            // 許容を引かない、行の計算のままの値
            assert_eq!(climb_cont(&p, &mut dom, 0, true, &mut 0), Some(want));
        }
    }

    #[test]
    fn score_orders_by_reach_then_cost() {
        assert!(cmp_score(score(100.0, 40.0), score(51.0, 30.0)).is_gt());
        assert!(cmp_score(score(2.0, f64::INFINITY), score(1.0, f64::INFINITY)).is_gt());
        assert!(cmp_score(score(0.0, f64::INFINITY), score(1.0, 1.0)).is_lt());
    }
}
