//! 試作 `ENOMOTO_MIP_VBMAT=<r|t>` (既定は切。analysis/cutcount_20261230/path の 14 節「組 1」): 経路の集約 ([`super::solver::Solver`] の
//! `path_aggregation_highs`) がカットを作るときの変数上下限の材料を HiGHS にそろえる。`r` は外側の根の分離だけ、`t` は木の分離でも使う。
//! ほかの分離器には渡さない (サブ MIP でも使わない)。
//!
//! 1. 表 ([`build`]、かけ直しごとに 1 回): 2 項の行だけでなく、長い行の活動量の境界から出るもの ([`VarBounds::add_row_implied`])、プロービングの含意、
//!    一般整数列のもの ([`VarBounds::add_int_vbs`]) も入れ、同じ 0-1 列の相手で支配されるものを除く。元の行としては LP に足さない
//! 2. LP の点が破っている変数上下限も余裕 0 とみなして使う (HiGHS の `HighsImplications::getBestVub`・`getBestVlb` の `max(0, …)`)。
//!    一般整数列も HiGHS の `HighsTransformedLp` と同じ条件で置き換える。どちらも表の印 [`VarBounds::hi`] で決まる
//! 3. 余裕の最も小さいものが複数あれば、最小値 (下限なら最大値) の締まっている方、次に 0-1 列の被約費用 ÷ 係数の大きい方 (下限なら小さい方) を採る
//!    ([`front`])。考えは HiGHS (MIT) の `highs/mip/HighsImplications.cpp` の `getBestVub`・`getBestVlb`
use super::cuts::VarBounds;
use super::problem::MipProblem;
use std::sync::Arc;

type Vb = (usize, f64, f64);

/// 使うか (`root` は外側の根の分離か)
pub(crate) fn on(root: bool) -> bool {
    match env_str!("ENOMOTO_MIP_VBMAT") {
        Some("r") => root,
        Some("t") => true,
        _ => false,
    }
}

/// 並びと同点の比べの 1 つ目: 上限なら最小値、下限なら最大値の符号を変えたもの (小さいほど締まっている)
fn tight(t: &Vb, up: bool) -> f64 {
    if up { t.2.min(t.1 + t.2) } else { -t.2.max(t.1 + t.2) }
}

/// 同じ 0-1 列を相手に持つもののうち、y = 0・1 の両端とも他より緩いか同じものを除き、締まりの順に並べる。除いた数を返す
fn prune(q: &mut Vec<Vb>, up: bool, bin: &dyn Fn(usize) -> bool) -> usize {
    let n0 = q.len();
    let g = if up { 1.0 } else { -1.0 };
    q.sort_by(|a, b| a.0.cmp(&b.0).then((g * a.2).total_cmp(&(g * b.2))).then((g * (a.1 + a.2)).total_cmp(&(g * (b.1 + b.2)))));
    let mut keep: Vec<Vb> = Vec::with_capacity(n0);
    for &t in q.iter() {
        // 同じ相手の中は y = 0 の端の締まる順なので、残した最後のもの (y = 1 の端が最も締まっている) とだけ比べればよい
        if keep.last().is_some_and(|o| o.0 == t.0 && bin(t.0) && g * (o.1 + o.2) <= g * (t.1 + t.2) + 1e-9) {
            continue;
        }
        keep.push(t);
    }
    keep.sort_by(|a, b| tight(a, up).total_cmp(&tight(b, up)));
    *q = keep;
    n0 - q.len()
}

/// 表を作る。`base` は既定の表 (2 項の行)、`lo`・`up` は大域の境界
pub(crate) fn build(p: &MipProblem, base: &VarBounds, is_int: &[bool], lo: &[f64], up: &[f64], verbose: bool) -> VarBounds {
    let n = p.n;
    let mut vb = base.clone();
    let nr = vb.add_row_implied(&p.is_int, lo, up, &p.rows, &p.row_lo, &p.row_up);
    let bin = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    let mut ni = 0;
    for &(y, v, k, upper, b) in &p.implied_bounds {
        let (y, k) = (y as usize, k as usize);
        if k >= n || y >= n || p.is_int[k] || !bin(y) {
            continue;
        }
        let bound = if upper { up[k] } else { lo[k] };
        if !bound.is_finite() || (upper && b >= bound - 1e-9) || (!upper && b <= bound + 1e-9) {
            continue;
        }
        let (d, e) = if v { (b - bound, bound) } else { (bound - b, b) };
        if upper { vb.vub[k].push((y, d, e)) } else { vb.vlb[k].push((y, d, e)) }
        ni += 1;
    }
    vb.add_int_vbs(is_int, lo, up, &p.rows, &p.row_lo, &p.row_up, &p.implied_bounds);
    let mut nd = 0;
    for (l, u) in [(&mut vb.vub, true), (&mut vb.vlb, false), (&mut vb.ivub, true), (&mut vb.ivlb, false)] {
        l.iter_mut().filter(|q| q.len() > 1).for_each(|q| nd += prune(q, u, &bin));
    }
    vb.hi = true;
    if verbose {
        let c = |a: &[Vec<Vb>]| a.iter().map(|v| v.len()).sum::<usize>();
        eprintln!("MIP: VBMAT: {} two-term, {nr} from rows, {ni} from probing, {nd} dominated -> {} continuous, {} integer", c(&base.vub) + c(&base.vlb), c(&vb.vub) + c(&vb.vlb), c(&vb.ivub) + c(&vb.ivlb));
    }
    vb
}

/// 余裕の最も小さいもの (差が `FEAS` 以内) の中で一番良いものを、列ごとの並びの先頭に出す (置き換えの選びは同点なら先頭を採る)。
/// 動かすものが無ければ表は写さない
pub(crate) fn front(t: &mut Arc<VarBounds>, x: &[f64], rc: &[f64]) {
    const FEAS: f64 = 1e-6;
    let mut mv: Vec<(usize, usize, usize)> = Vec::new();
    for (w, (l, up)) in [(&t.vub, true), (&t.vlb, false), (&t.ivub, true), (&t.ivlb, false)].into_iter().enumerate() {
        for (k, q) in l.iter().enumerate().filter(|(_, q)| q.len() > 1) {
            let sl = |t: &Vb| (if up { t.1 * x[t.0] + t.2 - x[k] } else { x[k] - t.1 * x[t.0] - t.2 }).max(0.0);
            let best = q.iter().map(sl).fold(f64::INFINITY, f64::min);
            let key = |t: &Vb| {
                let r = rc.get(t.0).copied().unwrap_or(0.0) / t.1;
                (tight(t, up), if up { -r } else { r })
            };
            let mut b: Option<(usize, (f64, f64))> = None;
            for (i, t) in q.iter().enumerate().filter(|(_, t)| sl(t) <= best + FEAS) {
                let c = key(t);
                if b.is_none_or(|(_, o)| c.0 < o.0 - FEAS || (c.0 <= o.0 + FEAS && c.1 < o.1)) {
                    b = Some((i, c));
                }
            }
            if let Some((i, _)) = b.filter(|b| b.0 != 0) {
                mv.push((w, k, i));
            }
        }
    }
    if mv.is_empty() {
        return;
    }
    let t = Arc::make_mut(t);
    for (w, k, i) in mv {
        [&mut t.vub, &mut t.vlb, &mut t.ivub, &mut t.ivlb][w][k].swap(0, i);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prune_keeps_only_undominated() {
        // 上限: (y = 0, y = 1) の端が (0, 10)・(0, 5)・(2, 3)・(2, 6)、相手 4 は別
        let mut q = vec![(1, 10.0, 0.0), (1, 5.0, 0.0), (1, 1.0, 2.0), (1, 4.0, 2.0), (4, 10.0, 0.0)];
        assert_eq!(prune(&mut q, true, &|_| true), 2);
        q.sort_by(|a, b| a.0.cmp(&b.0).then(a.2.total_cmp(&b.2)));
        assert_eq!(q, vec![(1, 5.0, 0.0), (1, 1.0, 2.0), (4, 10.0, 0.0)]);
        // 下限は大きい方が締まる
        let mut q = vec![(1, 10.0, 0.0), (1, 5.0, 0.0)];
        assert_eq!(prune(&mut q, false, &|_| true), 1);
        assert_eq!(q, vec![(1, 10.0, 0.0)]);
    }

    #[test]
    fn front_breaks_ties_by_minimum_then_reduced_cost() {
        let mut v = VarBounds { vub: vec![vec![], vec![], vec![], vec![(0, 4.0, 1.0), (1, 5.0, 0.0), (2, 5.0, 0.0)]], vlb: vec![Vec::new(); 4], ..Default::default() };
        v.hi = true;
        let mut t = Arc::new(v);
        // どれも x = 5 で余裕 0。最小値は後の 2 本が 0、被約費用 ÷ 係数は列 2 が大きい
        front(&mut t, &[1.0, 1.0, 1.0, 5.0], &[9.0, 1.0, 2.0, 0.0]);
        assert_eq!(t.vub[3][0].0, 2);
        // 破っているもの (列 0 の上限 1 < 5) も余裕 0
        front(&mut t, &[0.0, 1.0, 1.0, 5.0], &[0.0, 3.0, 2.0, 0.0]);
        assert_eq!(t.vub[3][0].0, 1);
    }
}
