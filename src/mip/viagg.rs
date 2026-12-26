//! 診断 `ENOMOTO_MIP_DIAG_VIAGG` (analysis/viagg_20261226、HEAD5 の依頼): 含意のまとめ上げ (arXiv 2607.04313 の 3 節) の数え。
//! 0-1 でない列 x_k と 0-1 の文字 L の含意 `L ⇒ x_k <= b` (下限も同様) を、文字がクリークをなすものごとに
//! `x_k + Σ d_i L_i <= u_k` (d_i = u_k − b_i) の 1 本にまとめる。含意の出どころは
//! 行 (2 列の行)・プロービング (`implied_bounds`)・大域の学んだ長さ 2 の節。外側の最初の根のカットのループの前後で、
//! まとまる行の数と、LP の写しにまとめた行・カットを足した下界を 1 行の JSON で出す (手間の時計にも道筋にも触れない)。
//! 値に `stop` があれば後の数えでプロセスを終える。`start` ならループの前の数えで終える。

use super::clique::CliqueGraph;
use std::collections::{BTreeMap, HashMap};

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_VIAGG").is_some_and(|v| v != "0")
}

pub(crate) fn has(s: &str) -> bool {
    env_str!("ENOMOTO_MIP_DIAG_VIAGG").is_some_and(|v| v.contains(s))
}

/// (列, 上限側か) の組
pub(crate) type Key = (u32, bool);

/// 1 つの組の材料: 境界 (上限側にそろえた値) と、文字 → (出どころの印 1 = 行・2 = プロービング・4 = 学んだ節, d の値を印ごとに)
#[derive(Default)]
pub(crate) struct Group {
    pub bound: f64,
    /// 文字 → [行, プロービング, 学んだ節] から出る x_k の上限 (なければ無限)
    pub lits: BTreeMap<u32, [f64; 3]>,
}

/// 2 列の行の数え
#[derive(Default, Debug)]
pub(crate) struct Rows2 {
    /// 両方 0-1・0-1 と一般整数・0-1 と連続・0-1 を含まない
    pub bb: usize,
    pub bi: usize,
    pub bc: usize,
    pub nn: usize,
    /// `bi`・`bc` のうち両側とも有限 (等式・範囲)
    pub two_sided: usize,
}

/// 含意の元 (列, 上限側か, 文字, 列の上限側にそろえた境界の値)
pub(crate) type Imp = (u32, bool, u32, f64);

/// 行から取る含意: (列 k, 上限側か, 文字, 値, 行の番号) と、行の側ごとの境界の候補
pub(crate) fn row_imps(p: &super::problem::MipProblem, glo: &[f64], gup: &[f64], bin: &[bool]) -> (Rows2, Vec<(Imp, f64, u32)>) {
    let mut st = Rows2::default();
    let mut out = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        if r.len() != 2 {
            continue;
        }
        let ((mut y, mut a), (mut k, mut b)) = (r[0], r[1]);
        if !bin[y] {
            std::mem::swap(&mut y, &mut k);
            std::mem::swap(&mut a, &mut b);
        }
        if !bin[y] {
            st.nn += 1;
            continue;
        }
        if glo[k] >= gup[k] {
            continue; // 大域で固定された列の行は実質 1 列
        }
        if bin[k] {
            st.bb += 1;
            continue;
        }
        if p.is_int[k] { st.bi += 1 } else { st.bc += 1 }
        let (lo, up) = (p.row_lo[i], p.row_up[i]);
        if lo.is_finite() && up.is_finite() {
            st.two_sided += 1;
        }
        for (rhs, s) in [(up, 1.0), (-lo, -1.0)] {
            if !rhs.is_finite() {
                continue;
            }
            // s·(a y + b x_k) <= rhs。b' > 0 なら x_k の上限、b' < 0 なら −x_k の上限
            let (a, b) = (s * a, s * b);
            let upper = b > 0.0;
            let mut v = [rhs / b.abs(), (rhs - a) / b.abs()]; // y = 0・y = 1 のときの上限
            if p.is_int[k] {
                v = v.map(|t| (t + 1e-6).floor());
            }
            let t = usize::from(v[1] < v[0]);
            // 厳しい側の文字: 2y (y = 1) か 2y + 1 (y = 0)
            out.push(((k as u32, upper, 2 * y as u32 + u32::from(t == 0), v[t]), v[1 - t], i as u32));
        }
    }
    (st, out)
}

/// 出どころごとの含意から組を作る。`imps[s]` は出どころ s の含意 (値は上限側にそろえたもの)
pub(crate) fn groups(glo: &[f64], gup: &[f64], rows: &[(Imp, f64, u32)], probing: &[Imp], learned: &[Imp]) -> HashMap<Key, Group> {
    let mut g: HashMap<Key, Group> = HashMap::new();
    let base = |k: u32, u: bool| if u { gup[k as usize] } else { -glo[k as usize] };
    let mut add = |&(k, u, l, v): &Imp, b: f64, s: usize| {
        let e = g.entry((k, u)).or_insert_with(|| Group { bound: base(k, u), lits: BTreeMap::new() });
        // 同じ行の緩い側の値も大域の境界
        e.bound = e.bound.min(b);
        let t = e.lits.entry(l).or_insert([f64::INFINITY; 3]);
        t[s] = t[s].min(v);
    };
    for (im, b, _) in rows {
        add(im, *b, 0);
    }
    for im in probing {
        add(im, f64::INFINITY, 1);
    }
    for im in learned {
        add(im, f64::INFINITY, 2);
    }
    g.retain(|_, e| {
        let b = e.bound;
        e.lits.retain(|_, v| v.iter().any(|&t| b - t > 1e-9 * (1.0 + b.abs())));
        b.is_finite() && !e.lits.is_empty()
    });
    g
}

impl Group {
    /// 印 `mask` の出どころだけを使ったときの (文字, d)
    pub(crate) fn ent(&self, mask: u8) -> Vec<(u32, f64)> {
        self.lits
            .iter()
            .filter_map(|(&l, v)| {
                let m = (0..3).filter(|s| mask >> s & 1 == 1).map(|s| v[s]).fold(f64::INFINITY, f64::min);
                let d = self.bound - m;
                (d > 1e-9 * (1.0 + self.bound.abs()) && d.is_finite()).then_some((l, d))
            })
            .collect()
    }
}

/// 1 本の行: 非零と上限
pub(crate) type Row = (Vec<(usize, f64)>, f64);

/// クリーク `cl` (文字, d) をまとめた行
pub(crate) fn row_of(key: Key, bound: f64, cl: &[(u32, f64)]) -> Row {
    let mut c = vec![(key.0 as usize, if key.1 { 1.0 } else { -1.0 })];
    let mut rhs = bound;
    for &(l, d) in cl {
        if l % 2 == 0 {
            c.push(((l / 2) as usize, d));
        } else {
            c.push(((l / 2) as usize, -d));
            rhs -= d;
        }
    }
    c.sort_by_key(|t| t.0);
    (c, rhs)
}

/// 論文の Algorithm 1 の形: 文字の集合 `ent` を、覆っていない文字が最も多くなるように伸ばしたクリークで覆う。
/// 表のクリーク (`rows_of`) との共通部分から始め、残りと隣接する文字を足す。`dl` を過ぎたら残りは 1 本ずつ
pub(crate) fn cover(g: &CliqueGraph, ent: &[(u32, f64)], dl: std::time::Instant) -> (Vec<Vec<(u32, f64)>>, bool) {
    let d: HashMap<u32, f64> = ent.iter().copied().collect();
    let mut left: Vec<u32> = ent.iter().map(|t| t.0).collect();
    // 種は集合の中の隣の少ない文字から (相手の限られる文字を先に組ませると本数が減る)。大きい集合では表の並びのまま
    if left.len() <= 2000 {
        let deg: HashMap<u32, usize> = left.iter().map(|&a| (a, left.iter().filter(|&&b| b / 2 != a / 2 && g.adjacent_rows(a, b)).count())).collect();
        left.sort_by_key(|l| (deg[l], *l));
    }
    let mut out = Vec::new();
    let mut capped = false;
    while let Some(&seed) = left.first() {
        let inl: std::collections::HashSet<u32> = left.iter().copied().collect();
        let mut best: Vec<u32> = Vec::new();
        for &c in g.rows_of(seed) {
            let t: Vec<u32> = g.long_rows()[c as usize].iter().copied().filter(|l| inl.contains(l)).collect();
            if t.len() > best.len() {
                best = t;
            }
        }
        if best.is_empty() {
            best.push(seed);
        }
        if std::time::Instant::now() < dl {
            let mut has: std::collections::HashSet<u32> = best.iter().copied().collect();
            for &l in &left {
                if !has.contains(&l) && best.iter().all(|&b| b / 2 != l / 2 && g.adjacent_rows(b, l)) {
                    best.push(l);
                    has.insert(l);
                }
            }
        } else {
            capped = true;
        }
        let has: std::collections::HashSet<u32> = best.iter().copied().collect();
        left.retain(|l| !has.contains(l));
        out.push(best.into_iter().map(|l| (l, d[&l])).collect());
    }
    (out, capped)
}

/// 論文の 2 段目: クリークに、ほかの出どころの文字を (d の大きい順に) 足し、すでにある文字の d も強い方にする
pub(crate) fn extend(g: &CliqueGraph, cl: &[(u32, f64)], all: &[(u32, f64)]) -> Vec<(u32, f64)> {
    let da: HashMap<u32, f64> = all.iter().copied().collect();
    let mut out: Vec<(u32, f64)> = cl.iter().map(|&(l, d)| (l, da.get(&l).copied().unwrap_or(d).max(d))).collect();
    let mut o: Vec<(u32, f64)> = all.to_vec();
    o.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
    for (l, d) in o {
        if out.iter().all(|&(b, _)| b / 2 != l / 2 && g.adjacent_rows(b, l)) {
            out.push((l, d));
        }
    }
    out
}

pub(crate) fn val(x: &[f64], l: u32) -> f64 {
    let v = x[(l / 2) as usize];
    if l % 2 == 0 { v } else { 1.0 - v }
}

/// カットの形: LP 解 `x` で d × 文字の値の大きい順に伸ばしたクリークを、使った文字を除きながら何本でも作り、破れたものを返す
/// (破れ / ノルム, 行, まとめた文字の数)。`merge` でなければ 1 本ずつ
pub(crate) fn separate(g: &CliqueGraph, gr: &HashMap<Key, Group>, x: &[f64], mask: u8, merge: bool) -> Vec<(f64, Row, usize)> {
    let mut out = Vec::new();
    for (&key, e) in gr {
        let xk = if key.1 { x[key.0 as usize] } else { -x[key.0 as usize] };
        let mut ent = e.ent(mask);
        ent.retain(|&(l, _)| val(x, l) > 1e-9);
        ent.sort_by(|a, b| (b.1 * val(x, b.0)).total_cmp(&(a.1 * val(x, a.0))).then(a.0.cmp(&b.0)));
        while !ent.is_empty() {
            let mut cl: Vec<(u32, f64)> = Vec::new();
            let mut rest = Vec::new();
            for t in ent {
                if cl.is_empty() || (merge && cl.iter().all(|c| c.0 / 2 != t.0 / 2 && g.adjacent_rows(c.0, t.0))) {
                    cl.push(t);
                } else {
                    rest.push(t);
                }
            }
            ent = rest;
            let act = xk + cl.iter().map(|&(l, d)| d * val(x, l)).sum::<f64>();
            let nrm = (1.0 + cl.iter().map(|t| t.1 * t.1).sum::<f64>()).sqrt();
            if act - e.bound > 1e-6 * nrm * (1.0 + e.bound.abs()) {
                out.push(((act - e.bound) / nrm, row_of(key, e.bound, &cl), cl.len()));
            }
        }
    }
    out.sort_by(|a, b| b.0.total_cmp(&a.0).then_with(|| a.1.0.partial_cmp(&b.1.0).unwrap_or(std::cmp::Ordering::Equal)));
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mip::problem::MipProblem;

    /// 論文の例 1 (x5 >= x1・2 x2・3 x3・4 x4、{1,2}・{2,3}・{1,4} が両立しない) は 2 本にまとまり、整数の点を切らない
    #[test]
    fn example_one_is_covered_by_two_rows() {
        let rows = vec![vec![(0, -1.0), (4, 1.0)], vec![(1, -2.0), (4, 1.0)], vec![(2, -3.0), (4, 1.0)], vec![(3, -4.0), (4, 1.0)], vec![(0, 1.0), (1, 1.0)], vec![(1, 1.0), (2, 1.0)], vec![(0, 1.0), (3, 1.0)]];
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 5], vec![1.0, 1.0, 1.0, 1.0, 10.0], vec![1.0; 5], 0.0, 1.0, vec![true, true, true, true, false], rows, vec![0.0, 0.0, 0.0, 0.0, -inf, -inf, -inf], vec![inf, inf, inf, inf, 1.0, 1.0, 1.0]);
        let bin = [true, true, true, true, false];
        let (st, im) = row_imps(&p, &p.col_lo, &p.col_up, &bin);
        assert_eq!((st.bc, st.bb, im.len()), (4, 3, 4));
        let g = CliqueGraph::build_with(p.n, &p.rows, &p.row_lo, &p.row_up, &bin, &p.col_lo, &p.col_up, &p.conflict_edges);
        let gr = groups(&p.col_lo, &p.col_up, &im, &[], &[]);
        assert_eq!(gr.len(), 1);
        let e = &gr[&(4, false)];
        let (cv, capped) = cover(&g, &e.ent(1), std::time::Instant::now() + std::time::Duration::from_secs(10));
        assert!(!capped);
        assert_eq!(cv.len(), 2);
        let agg: Vec<Row> = cv.iter().map(|c| row_of((4, false), e.bound, c)).collect();
        for m in 0..16u32 {
            for v in 0..=5 {
                let x: Vec<f64> = (0..4).map(|j| f64::from(m >> j & 1)).chain([f64::from(v)]).collect();
                let act = |r: &[(usize, f64)]| r.iter().map(|&(j, a)| a * x[j]).sum::<f64>();
                let feas = (0..p.m).all(|i| act(&p.rows[i]) >= p.row_lo[i] - 1e-9 && act(&p.rows[i]) <= p.row_up[i] + 1e-9);
                let ok = agg.iter().all(|(r, u)| act(r) <= u + 1e-9);
                let clq = (4..7).all(|i| act(&p.rows[i]) <= 1.0);
                assert_eq!(feas, ok && clq, "{x:?}");
            }
        }
        // 論文の点 (1/2, 1/2, 0, 0, 1) は行を満たすが、まとめた行は破る
        assert!(!separate(&g, &gr, &[0.5, 0.5, 0.0, 0.0, 1.0], 1, true).is_empty());
        assert!(separate(&g, &gr, &[0.5, 0.5, 0.0, 0.0, 1.0], 1, false).is_empty());
    }
}
