//! 手 `h`: 選びの組の凸包 (式・守り・照合は analysis/formup_b_20270102/SPEC_fam.md、手本は同じ所の tools/fam.py)。
//!
//! 組 S (文字 ℓ_k のちょうど 1 つ、または高々 1 つが 1) と、S の外の列 Y (1〜2 本) だけでできた行を集める。ℓ_k = 1 のときの行と箱でできる多角形を P_k とすると、
//! - 行の形: 向き g ごとに `g·y ≥ Σ_k ℓ_k · min{g·y : y ∈ P_k}`
//! - 写しの形: `y = Σ_k y^k`、P_k の行 `a·y^k ≥ d ℓ_k`、箱 `lo ℓ_k ≤ y^k ≤ hi ℓ_k` (選びの凸包そのもの)
//!
//! g は元の行の向きだけ。0-1 と連続の 2 列の端を結ぶ向き (niemur の型) は元の行を置き換えず、全部足すと niemur の根の LP が 40 秒で終わらなくなる。
//! その型は手 `p` の足す行が、LP 解が破る分だけ足す。
//!
//! 「高々 1 つ」の組は「どれも 0」を 1 つの選びとして足す。行の形の非零が写しの形より多い組は写しの形にする。
use super::super::problem::MipProblem;
use super::{Budget, Copy, Edit, When};
use crate::fixhash::HashMap;
use crate::presolve::rowerr;
use std::collections::BTreeMap;

/// 文字: (列, 1 − 列か)
type Lit = (usize, bool);

/// これより遠い境界は無いものとして扱う (多角形を切る箱)
const BIG: f64 = 1e9;

struct Group {
    lit: Vec<Lit>,
    eq: bool,
}

fn choices(p: &MipProblem, bin: &dyn Fn(usize) -> bool) -> Vec<Group> {
    let mut at: BTreeMap<Vec<Lit>, bool> = BTreeMap::new();
    for (i, r) in p.rows[..p.m].iter().enumerate() {
        if r.len() < 2 || !r.iter().all(|t| t.1.abs() == r[0].1.abs() && bin(t.0)) || rowerr::logic(r) != 0.0 {
            continue;
        }
        let a = r[0].1.abs();
        for (sg, lo, hi) in [(1.0, p.row_lo[i], p.row_up[i]), (-1.0, -p.row_up[i], -p.row_lo[i])] {
            let neg = r.iter().filter(|t| sg * t.1 < 0.0).count() as f64;
            if hi == a * (1.0 - neg) {
                *at.entry(r.iter().map(|t| (t.0, sg * t.1 < 0.0)).collect()).or_insert(false) |= lo == hi;
                break;
            }
        }
    }
    at.into_iter().map(|(lit, eq)| Group { lit, eq }).collect()
}

/// 半平面 `a·y ≥ d`
type Half = ([f64; 2], f64);

/// 多角形 {箱, `c` の半平面} の頂点。空なら `None`。0-1 の列は値ごとに切る。`n` は列の数 (1 本なら 2 本目は 0 に固定)
fn vertices(c: &[Half], lo: [f64; 2], hi: [f64; 2], bi: [bool; 2]) -> Option<Vec<[f64; 2]>> {
    for t in 0..2 {
        if bi[t] {
            let mut out = Vec::new();
            for y in [0.0, 1.0] {
                if lo[t] <= y && y <= hi[t] {
                    let (mut l, mut h, mut b) = (lo, hi, bi);
                    (l[t], h[t], b[t]) = (y, y, false);
                    out.extend(vertices(c, l, h, b).into_iter().flatten());
                }
            }
            return (!out.is_empty()).then_some(out);
        }
    }
    let (l, u) = (lo.map(|v| v.max(-BIG)), hi.map(|v| v.min(BIG)));
    let mut p = vec![[l[0], l[1]], [u[0], l[1]], [u[0], u[1]], [l[0], u[1]]];
    for &(a, d) in c {
        let f: Vec<f64> = p.iter().map(|y| a[0] * y[0] + a[1] * y[1] - d).collect();
        let e = 1e-9 * d.abs().max(1.0);
        let mut q: Vec<[f64; 2]> = Vec::new();
        for i in 0..p.len() {
            let k = (i + p.len() - 1) % p.len();
            if (f[k] > e && f[i] < -e) || (f[k] < -e && f[i] > e) {
                let t = f[k] / (f[k] - f[i]);
                q.push([p[k][0] + t * (p[i][0] - p[k][0]), p[k][1] + t * (p[i][1] - p[k][1])]);
            }
            if f[i] >= -e {
                q.push(p[i]);
            }
        }
        p = q;
        if p.is_empty() {
            return None;
        }
    }
    Some(p)
}

/// 集めた行の片側: 行、どちらの側か (1 = 下限、2 = 上限)、向き、k ごとの右辺
struct Side {
    row: usize,
    bit: u8,
    a: [f64; 2],
    d: Vec<f64>,
}

pub(super) fn run(p: &MipProblem) -> Option<Edit> {
    go(p, false)
}

/// `force` は、非零の数を比べずに写しの形を使う (試験用)
fn go(p: &MipProblem, force: bool) -> Option<Edit> {
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let gs = choices(p, &bin);
    let maxg = gs.iter().map(|g| g.lit.len()).max()?;
    let mut ing: Vec<Vec<u32>> = vec![Vec::new(); p.n];
    gs.iter().enumerate().for_each(|(k, g)| g.lit.iter().for_each(|l| ing[l.0].push(k as u32)));
    // (組, 外の列) → 行。手間の小さい行から見て、同じ組・同じ外の列の 2 本目が出ないまま問題 1 回分の手間を使ったら止める
    let mut ord: Vec<(usize, usize)> = (0..p.m)
        .filter(|&i| (2..=maxg + 2).contains(&p.rows[i].len()) && !p.rows[i].iter().all(|t| bin(t.0)) && p.rows[i].iter().filter(|t| ing[t.0].is_empty()).count() <= 2)
        .map(|i| (p.rows[i].iter().map(|t| ing[t.0].len() + 1).sum(), i))
        .collect();
    ord.sort_unstable();
    let mut bud = Budget::new(p.nnz);
    let mut at: BTreeMap<(u32, Vec<usize>), Vec<usize>> = BTreeMap::new();
    let mut cnt: HashMap<u32, usize> = HashMap::default();
    for (cost, i) in ord {
        if !bud.spend(cost) {
            break;
        }
        let r = &p.rows[i];
        if rowerr::logic(r) != 0.0 {
            continue;
        }
        cnt.clear();
        r.iter().for_each(|t| ing[t.0].iter().for_each(|&g| *cnt.entry(g).or_insert(0) += 1));
        for (&g, &c) in &cnt {
            if r.len() - c > 2 || r.len() == c {
                continue;
            }
            let s = &gs[g as usize].lit;
            let y: Vec<usize> = r.iter().map(|t| t.0).filter(|j| s.binary_search_by_key(j, |l| l.0).is_err()).collect();
            if y.iter().all(|&j| bin(j)) {
                continue;
            }
            let v = at.entry((g, y)).or_default();
            v.push(i);
            if v.len() == 2 {
                bud.found();
            }
        }
    }
    let mut side = vec![0u8; p.m];
    let mut e = Edit { dead: Vec::new(), add: Vec::new(), ..Default::default() };
    let mut zero: std::collections::BTreeSet<Lit> = Default::default();
    let mut bud = Budget::new(p.nnz);
    for ((g, y), rows) in &at {
        let g = &gs[*g as usize];
        if !bud.spend(rows.len() * (g.lit.len() + 1)) {
            break;
        }
        if group(p, g, y, rows, &mut side, &mut e, &mut zero, force) {
            bud.found();
        }
    }
    for (j, neg) in zero {
        e.add.push((vec![(j, 1.0)], if neg { 1.0 } else { 0.0 }, if neg { 1.0 } else { 0.0 }));
    }
    e.dead = (0..p.m).map(|i| side[i] != 0 && side[i] == u8::from(p.row_lo[i].is_finite()) + 2 * u8::from(p.row_up[i].is_finite())).collect();
    (!e.add.is_empty()).then_some(e)
}

/// 1 つの (組, 外の列) の書き換え。何か出したら真
#[allow(clippy::too_many_arguments)]
fn group(p: &MipProblem, g: &Group, y: &[usize], rows: &[usize], side: &mut [u8], e: &mut Edit, zero: &mut std::collections::BTreeSet<Lit>, force: bool) -> bool {
    let n = g.lit.len() + usize::from(!g.eq);
    let col = |t: usize| y.get(t).copied();
    let lo = [0, 1].map(|t| col(t).map_or(0.0, |j| p.col_lo[j]));
    let hi = [0, 1].map(|t| col(t).map_or(0.0, |j| p.col_up[j]));
    let bi = [0, 1].map(|t| col(t).is_some_and(|j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0));
    let boxmin = |a: [f64; 2]| (0..2).filter(|&t| a[t] != 0.0).map(|t| a[t] * if a[t] > 0.0 { lo[t] } else { hi[t] }).sum::<f64>();
    let tol = |d: f64| 1e-9 * d.abs().max(1.0);
    // k を選んだときの半平面 (箱から出るものは除く)
    let mut half: Vec<Vec<Half>> = vec![Vec::new(); n];
    let mut src: Vec<Side> = Vec::new();
    for &i in rows {
        let r = &p.rows[i];
        for (sg, b, bit) in [(1.0, p.row_lo[i], 1u8), (-1.0, -p.row_up[i], 2)] {
            if !b.is_finite() {
                continue;
            }
            let (mut a, mut c, mut base) = ([0.0; 2], vec![0.0; n], 0.0);
            for &(j, v) in r {
                let v = sg * v;
                match g.lit.binary_search_by_key(&j, |l| l.0) {
                    Ok(k) if g.lit[k].1 => {
                        base += v;
                        c[k] = -v;
                    }
                    Ok(k) => c[k] = v,
                    Err(_) => a[y.iter().position(|&t| t == j).unwrap()] = v,
                }
            }
            let d: Vec<f64> = c.iter().map(|v| b - base - v).collect();
            let bm = boxmin(a);
            for (k, &d) in d.iter().enumerate() {
                if bm < d - tol(d) {
                    half[k].push((a, d));
                }
            }
            src.push(Side { row: i, bit, a, d });
        }
    }
    let vs: Vec<Option<Vec<[f64; 2]>>> = half.iter().map(|c| vertices(c, lo, hi, bi)).collect();
    // 「どれも 0」が成り立たないなら、元の行は外さない
    if vs.iter().all(|v| v.is_none()) || (!g.eq && vs[n - 1].is_none()) {
        return false;
    }
    let unit = |a: [f64; 2]| {
        let m = a[0].abs().max(a[1].abs());
        (m, [0, 1].map(|t| (a[t] / m * 1e12).round() / 1e12))
    };
    let key = |a: [f64; 2]| a.map(|v| (v + 0.0).to_bits());
    // 向き (最大の係数を 1 にそろえる) → 元の行の側
    let mut dir: BTreeMap<[u64; 2], Vec<usize>> = BTreeMap::new();
    for (q, s) in src.iter().enumerate() {
        dir.entry(key(unit(s.a).1)).or_default().push(q);
    }
    // 向きごとの min。下に有界でなければ出さない
    let gone: Vec<Lit> = (0..g.lit.len()).filter(|&k| vs[k].is_none()).map(|k| g.lit[k]).collect();
    let mut new: Vec<([f64; 2], Vec<f64>, &Vec<usize>)> = Vec::new();
    for (a, qs) in &dir {
        let a = a.map(f64::from_bits);
        let mut m = vec![f64::NAN; n];
        let mut ok = true;
        for (k, v) in vs.iter().enumerate() {
            let Some(v) = v else { continue };
            let f = |w: &[f64; 2]| a[0] * w[0] + a[1] * w[1];
            let w = v.iter().min_by(|x, y| f(x).total_cmp(&f(y))).unwrap();
            ok &= (0..2).all(|t| a[t] == 0.0 || w[t].abs() < 0.99 * BIG);
            m[k] = f(w);
        }
        let top = m.iter().copied().filter(|v| !v.is_nan()).fold(f64::NEG_INFINITY, f64::max);
        if !ok || top <= boxmin(a) + tol(top) {
            continue;
        }
        // 元の行の右辺以上にする (計算の誤差は元の値に吸わせ、新しく締める分は誤差だけ緩める)
        let own: Vec<f64> = (0..n).map(|k| qs.iter().map(|&q| src[q].d[k] / unit(src[q].a).0).fold(f64::NEG_INFINITY, f64::max)).collect();
        let mut gain = qs.len() > 1;
        for k in 0..n {
            if m[k].is_nan() {
                m[k] = top;
            } else if m[k] <= own[k] + 1e-7 * own[k].abs().max(1.0) {
                m[k] = own[k];
            } else {
                m[k] -= tol(m[k]);
                gain = true;
            }
        }
        if gain {
            new.push((a, m, qs));
        }
    }
    if new.is_empty() {
        return false;
    }
    zero.extend(gone);
    let bnd: usize = lo.iter().chain(&hi).filter(|v| v.is_finite()).count();
    let copy = half.iter().map(|c| 3 * c.len() + 2 * bnd).sum::<usize>() + 2 * n;
    if y.len() == 2 && !bi[0] && !bi[1] && bnd == 4 && (force || new.len() * n > copy) {
        copies(p, g, y, &half, &vs, lo, hi, e);
        src.iter().for_each(|s| side[s.row] |= s.bit);
        return true;
    }
    for (a, m, qs) in new {
        // 等式の組は、一番多い値を右辺へ移して短くする。「高々 1 つ」は「どれも 0」の値を右辺に置く
        let r = if g.eq {
            let mut c: BTreeMap<u64, usize> = BTreeMap::new();
            m.iter().for_each(|v| *c.entry(v.to_bits()).or_insert(0) += 1);
            f64::from_bits(c.into_iter().max_by_key(|t| t.1).unwrap().0)
        } else {
            m[n - 1]
        };
        let (mut c, mut b): (BTreeMap<usize, f64>, f64) = (BTreeMap::new(), r);
        for (&(j, neg), v) in g.lit.iter().zip(&m) {
            let v = v - r;
            if neg {
                b += v;
            }
            *c.entry(j).or_insert(0.0) += if neg { v } else { -v };
        }
        y.iter().zip(a).for_each(|(&j, a)| *c.entry(j).or_insert(0.0) += a);
        e.add.push((c.into_iter().filter(|t| t.1 != 0.0).collect(), b, f64::INFINITY));
        qs.iter().for_each(|&q| side[src[q].row] |= src[q].bit);
    }
    true
}

/// 写しの形
#[allow(clippy::too_many_arguments)]
fn copies(p: &MipProblem, g: &Group, y: &[usize], half: &[Vec<Half>], vs: &[Option<Vec<[f64; 2]>>], lo: [f64; 2], hi: [f64; 2], e: &mut Edit) {
    let mut sum = [vec![(y[0], -1.0)], vec![(y[1], -1.0)]];
    for (k, c) in half.iter().enumerate() {
        if vs[k].is_none() {
            continue; // ℓ_k = 0 (別に足す) なので写しは要らない
        }
        let at = p.n + e.cols.len();
        for t in 0..2 {
            let when = g.lit.get(k).map_or_else(|| When::None(g.lit.clone()), |&l| When::Lit(l));
            e.cols.push(Copy { lo: lo[t].min(0.0), up: hi[t].max(0.0), of: y[t], when });
            sum[t].push((at + t, 1.0));
        }
        let bx = [([1.0, 0.0], lo[0]), ([-1.0, 0.0], -hi[0]), ([0.0, 1.0], lo[1]), ([0.0, -1.0], -hi[1])];
        for &(a, d) in c.iter().chain(&bx) {
            // a·y^k − d ℓ_k ≥ 0
            let (mut r, mut b): (Vec<(usize, f64)>, f64) = (Vec::new(), 0.0);
            let mut lit = |(j, neg): Lit, v: f64| {
                // v ℓ
                if v != 0.0 {
                    r.push((j, if neg { -v } else { v }));
                    if neg {
                        b -= v;
                    }
                }
            };
            match g.lit.get(k) {
                Some(&l) => lit(l, -d),
                None => {
                    // ℓ = 1 − Σ ℓ_k
                    g.lit.iter().for_each(|&l| lit(l, d));
                    b += d;
                }
            }
            r.extend((0..2).filter(|&t| a[t] != 0.0).map(|t| (at + t, a[t])));
            if d == 0.0 && r.len() == 1 && ((r[0].1 > 0.0 && lo[r[0].0 - at] >= 0.0) || (r[0].1 < 0.0 && hi[r[0].0 - at] <= 0.0)) {
                continue; // 写しの列の境界そのもの
            }
            e.add.push((r, b, f64::INFINITY));
        }
    }
    for r in sum {
        e.add.push((r, 0.0, 0.0));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mip::lp::{LpStatus, SolveLimits};
    use crate::simplex::mip_lp::TwoStageLp;

    /// 乱数の小さい問題: 0-1 を全部の値に固定したとき、ほかの列の範囲の端 (向き 8 つの最小値) が書き換えの前後で同じ
    #[test]
    fn keeps_the_solution_set() {
        let mut s = 3u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut copied, mut gone) = (0, 0, 0);
        for it in 0..400 {
            let (k, flip) = (2 + rnd(4) as usize, rnd(3));
            let yb = rnd(3) == 0;
            let n = k + 2;
            let neg: Vec<bool> = (0..k).map(|_| flip == 0 && rnd(2) == 0).collect();
            let nn = neg.iter().filter(|b| **b).count() as f64;
            let eq = rnd(3) > 0;
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = vec![((0..k).map(|j| (j, if neg[j] { -1.0 } else { 1.0 })).collect(), if eq { 1.0 - nn } else { f64::NEG_INFINITY }, 1.0 - nn)];
            let top = 4.0 + rnd(6) as f64;
            for _ in 0..2 + rnd(3 * k as u64) {
                // ℓ_k = 1 のとき a·y ≥ d (大 M は箱から)、ときどき表の形
                let a = [rnd(7) as f64 - 3.0, rnd(7) as f64 - 3.0];
                let bm: f64 = [if yb { 1.0 } else { top }, top].iter().zip(a).map(|(u, a)| (a * u).min(0.0)).sum();
                let mut r: Vec<(usize, f64)> = (0..2).filter(|&t| a[t] != 0.0).map(|t| (k + t, a[t])).collect();
                let mut b = bm - rnd(2) as f64;
                let b0 = b;
                let only = (rnd(4) > 0).then(|| rnd(k as u64) as usize);
                for j in 0..k {
                    if only.is_none_or(|o| o == j) {
                        let d = b0 + rnd(12) as f64;
                        // a·y − (d − b0) ℓ ≥ b0
                        r.push((j, if neg[j] { d - b0 } else { b0 - d }));
                        b += if neg[j] { d - b0 } else { 0.0 };
                    }
                }
                r.retain(|t| t.1 != 0.0);
                r.sort_unstable_by_key(|t| t.0);
                if r.iter().any(|t| t.0 >= k) {
                    rows.push(if rnd(2) == 0 { (r, b, f64::INFINITY) } else { (r.iter().map(|t| (t.0, -t.1)).collect(), f64::NEG_INFINITY, -b) });
                }
            }
            let mut up = vec![1.0; n];
            up[n - 1] = top;
            up[n - 2] = if yb { 1.0 } else { top };
            let ints: Vec<bool> = (0..n).map(|j| j < k || (yb && j == k)).collect();
            let p = MipProblem::from_rows(vec![0.0; n], up, vec![0.0; n], 0.0, 1.0, ints, rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(ed) = go(&p, it % 2 == 0) else { continue };
            hit += 1;
            copied += usize::from(!ed.cols.is_empty());
            gone += usize::from(ed.dead.iter().any(|d| *d));
            let q = super::super::rebuild(&p, ed).0;
            for code in 0..1usize << k {
                // 選びの行を破る値は、どちらの問題でも行が残っているので見ない
                let on = (0..k).filter(|&j| (code >> j & 1 == 1) != neg[j]).count();
                if on > 1 || (eq && on == 0) {
                    continue;
                }
                for yv in 0..if yb { 2 } else { 1 } {
                    for (c0, c1) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0), (1.0, 2.0), (-1.0, 1.0), (2.0, -1.0), (-1.0, -3.0)] {
                        let z = [&p, &q].map(|m| {
                            let mut m = m.clone();
                            m.cost = vec![0.0; m.n];
                            (m.cost[k], m.cost[k + 1]) = (c0, c1);
                            for j in 0..k {
                                let v = (code >> j & 1) as f64;
                                (m.col_lo[j], m.col_up[j]) = (v, v);
                            }
                            if yb {
                                (m.col_lo[k], m.col_up[k]) = (yv as f64, yv as f64);
                            }
                            let mut lp = TwoStageLp::new(&m.col_lo, &m.col_up, &m.cost, &m.rows, &m.row_lo, &m.row_up);
                            (lp.solve(&SolveLimits::default()) == LpStatus::Optimal).then(|| lp.objective())
                        });
                        let ok = match z {
                            [None, None] => true,
                            [Some(a), Some(b)] => (a - b).abs() < 1e-5,
                            _ => false,
                        };
                        assert!(ok, "{it}: {z:?} {code:b} {yv} ({c0}, {c1}) {rows:?} eq {eq} -> {:?}", q.rows);
                    }
                }
            }
        }
        assert!(hit > 200 && copied > 10 && gone > 200, "{hit} {copied} {gone}");
    }
}
