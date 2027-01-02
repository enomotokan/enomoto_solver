//! 手 `d`: 重なった切り替えのまとめ (材料は analysis/formup_d_20270102 の 8 節。証明は analysis/formsrc_20270102)。
//!
//! 文字 a・b (0-1 の列かその反転) の出る行が全部片側で 1 対 1 に対応し、対応する 2 行は a・b の係数 v、右辺 u、残りが同じとする。2 行は合わせて
//! v > 0 なら `v max(a, b) + 残り ≤ u`、v < 0 なら `v min(a, b) + 残り ≤ u`。(1, 0) を (0, 0) に替えても (1, 1) に替えても、どの行も破れない。
//! 目的の係数が両方 0 以上なら (0, 0)、両方 0 以下なら (1, 1) の方が悪くないので、a = b の最適解が残る。
//! b の行を外して `a = b` の行を足す。列はこの行の代入で前処理が消すので、後処理は要らない。
use super::super::problem::MipProblem;
use super::Edit;
use crate::fixhash::HashMap;
use crate::presolve::rowerr;

/// 64 ビットの混ぜ (SplitMix64 の終わりの段)
fn mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}

fn hash(a: u64, b: f64) -> u64 {
    // −0.0 と 0.0 を同じに
    mix(mix(a.wrapping_add(0x9e37_79b9_7f4a_7c15)) ^ (b + 0.0).to_bits())
}

/// 文字 `l` (2j = x_j、2j + 1 = 1 − x_j) から見た行 i: (係数, 右辺, 残りの向き)。`係数・文字 + 向き × 残り ≤ 右辺`。右辺の差に丸めが入るなら `None`
fn view(p: &MipProblem, i: usize, a: f64, neg: bool) -> Option<(f64, f64, f64)> {
    let (sg, u) = if p.row_up[i].is_finite() { (1.0, p.row_up[i]) } else { (-1.0, -p.row_lo[i]) };
    let v = sg * a;
    if !neg {
        return Some((v, u, sg));
    }
    let w = u - v;
    (w + v == u && u - w == v).then_some((-v, w, sg))
}

/// 行 i と k が、列 a・b を除いて (それぞれの向きを掛けて) 同じか
fn same(p: &MipProblem, (i, a, s): (usize, usize, f64), (k, b, t): (usize, usize, f64)) -> bool {
    let (x, y) = (p.rows[i].iter().filter(|e| e.0 != a), p.rows[k].iter().filter(|e| e.0 != b));
    p.rows[i].len() == p.rows[k].len() && x.zip(y).all(|(e, f)| e.0 == f.0 && s * e.1 == t * f.1)
}

/// 文字の行: (行の鍵, 行, 係数, 右辺, 残りの向き)。鍵の順
type Rows = Vec<(u64, usize, f64, f64, f64)>;

pub(super) fn run(p: &MipProblem) -> Option<Edit> {
    // 片側の行の「残り」の hash は、全部の和から 1 つ引いて出す
    let one = |i: usize| p.row_lo[i].is_finite() != p.row_up[i].is_finite();
    let sum: Vec<u64> = (0..p.m)
        .map(|i| {
            let sg = if p.row_up[i].is_finite() { 1.0 } else { -1.0 };
            p.rows[i].iter().fold(0u64, |h, &(j, a)| h.wrapping_add(hash(j as u64, sg * a)))
        })
        .collect();
    let rows = |l: u32| -> Option<Rows> {
        let (j, neg) = (l as usize / 2, l & 1 == 1);
        let mut r: Rows = Vec::with_capacity(p.cols[j].len());
        for &(i, a) in &p.cols[j] {
            let (v, u, sg) = view(p, i, a, neg)?;
            let rest = sum[i].wrapping_sub(hash(j as u64, sg * a));
            r.push((hash(hash(rest, v), u), i, v, u, sg));
        }
        r.sort_unstable_by_key(|t| (t.0, t.1));
        Some(r)
    };
    let mut grp: HashMap<u64, Vec<u32>> = HashMap::default();
    for j in 0..p.n {
        let bin = p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
        if !bin || p.cols[j].is_empty() || !p.cols[j].iter().all(|&(i, _)| one(i) && rowerr::logic(&p.rows[i]) == 0.0) {
            continue;
        }
        for l in [2 * j as u32, 2 * j as u32 + 1] {
            if let Some(r) = rows(l) {
                grp.entry(r.iter().fold(r.len() as u64, |h, t| mix(h ^ t.0))).or_default().push(l);
            }
        }
    }
    let mut grp: Vec<Vec<u32>> = grp.into_values().filter(|g| g.len() > 1).collect();
    grp.sort_unstable();
    let (mut dead, mut add, mut used) = (vec![false; p.m], Vec::new(), vec![false; p.n]);
    let cost = |l: u32| if l & 1 == 1 { -p.cost[l as usize / 2] } else { p.cost[l as usize / 2] };
    for g in grp {
        for (k, &a) in g.iter().enumerate() {
            if used[a as usize / 2] {
                continue;
            }
            let (ra, mut c) = (rows(a).unwrap(), cost(a));
            for &b in &g[k + 1..] {
                let (ja, jb) = (a as usize / 2, b as usize / 2);
                if ja == jb || used[jb] || c * cost(b) < 0.0 {
                    continue;
                }
                let rb = rows(b).unwrap();
                let eq = |x: &(u64, usize, f64, f64, f64), y: &(u64, usize, f64, f64, f64)| x.1 != y.1 && x.2 == y.2 && x.3 == y.3 && same(p, (x.1, ja, x.4), (y.1, jb, y.4));
                if ra.len() != rb.len() || !ra.iter().zip(&rb).all(|(x, y)| eq(x, y)) {
                    continue;
                }
                used[ja] = true;
                used[jb] = true;
                c += cost(b);
                rb.iter().for_each(|t| dead[t.1] = true);
                // a = b (同じ向き) か a = 1 − b
                let (s, r) = if (a ^ b) & 1 == 0 { (-1.0, 0.0) } else { (1.0, 1.0) };
                let mut e = vec![(ja, 1.0), (jb, s)];
                e.sort_unstable_by_key(|t| t.0);
                add.push((e, r, r));
            }
        }
    }
    (!add.is_empty()).then(|| Edit { dead, add, ..Default::default() })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 乱数の小問題: 連続の列の代わりに小さい整数の列を使い、全部の点で最適値を比べる
    #[test]
    fn keeps_the_optimum() {
        let mut s = 11u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut flip, mut skip) = (0, 0, 0);
        for _ in 0..600 {
            // 切り替え 2〜3 本の組を 1〜2 組、流れ 2〜3 本 (0〜2)
            let (ng, nf) = (1 + rnd(2) as usize, 2 + rnd(2) as usize);
            let k: Vec<usize> = (0..ng).map(|_| 2 + rnd(2) as usize).collect();
            let nz: usize = k.iter().sum();
            let n = nz + nf;
            let neg: Vec<bool> = (0..nz).map(|_| rnd(3) == 0).collect();
            let mut cost: Vec<f64> = (0..n).map(|_| rnd(7) as f64 - 3.0).collect();
            let mut rows = Vec::new();
            let mut z = 0;
            for &c in &k {
                if rnd(3) > 0 {
                    let g = cost[z].abs() * if rnd(2) == 0 { 1.0 } else { -1.0 };
                    (z..z + c).for_each(|j| cost[j] = if neg[j] { -g } else { g });
                }
                for _ in 0..1 + rnd(2) {
                    let (v, u) = ([-3.0, 2.0, -2.0, 4.0][rnd(4) as usize], rnd(5) as f64);
                    let f: Vec<(usize, f64)> = (nz..n).map(|j| (j, rnd(4) as f64 - 1.0)).filter(|t| t.1 != 0.0).collect();
                    for j in z..z + c {
                        // 文字の係数 v、右辺 u を、列の向きと行の向き (≤ か ≥) で書く
                        let (a, b) = if neg[j] { (-v, u - v) } else { (v, u) };
                        let t = if rnd(2) == 0 { 1.0 } else { -1.0 };
                        let mut r = vec![(j, t * a)];
                        r.extend(f.iter().map(|&(j, a)| (j, t * a)));
                        rows.push(if t > 0.0 { (r, f64::NEG_INFINITY, b) } else { (r, -b, f64::INFINITY) });
                    }
                }
                z += c;
            }
            let p = MipProblem::from_rows(vec![0.0; n], (0..n).map(|j| if j < nz { 1.0 } else { 2.0 }).collect(), cost, 0.0, 1.0, vec![true; n], rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(e) = run(&p) else {
                skip += 1;
                continue;
            };
            hit += 1;
            flip += usize::from(e.add.iter().any(|r| r.1 == 1.0));
            let q = super::super::rebuild(&p, e).0;
            let best = |p: &MipProblem| {
                (0..(1usize << nz) * 3usize.pow(nf as u32))
                    .filter_map(|c| {
                        let (mut c, mut x) = (c, Vec::new());
                        for j in 0..n {
                            let b = if j < nz { 2 } else { 3 };
                            x.push((c % b) as f64);
                            c /= b;
                        }
                        let ok = (0..p.m).all(|i| {
                            let a: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
                            a >= p.row_lo[i] && a <= p.row_up[i]
                        });
                        ok.then(|| x.iter().zip(&p.cost).map(|(x, c)| x * c).sum::<f64>())
                    })
                    .fold(f64::INFINITY, f64::min)
            };
            assert_eq!(best(&p), best(&q), "{rows:?} {:?}", p.cost);
        }
        assert!(hit > 200 && flip > 50 && skip > 20, "{hit} {flip} {skip}");
    }
}
