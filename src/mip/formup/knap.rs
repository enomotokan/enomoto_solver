//! 手 `k`: 隠れたナップサックの行 (式と照合は analysis/formup_a_20270102 の 8.1 節、証明は analysis/formsrc_20270102)。
//!
//! 行 `Σ a_j y_j ≥ b` の y を、可変上限の行 `y ≤ Σ_k u_k x_k` (x は 0 以上の整数) で x に置き換えると `Σ_k w_k x_k ≥ b` になる。
//! x は整数なので `Σ_k min(w_k, b) x_k ≥ b` も成り立つ。容量 291 の段を 1/291 だけ買って需要 1 を満たす、という LP のごまかしが消える。
//! (w_k ≥ b の列のどれかが 1 以上なら左辺は b 以上、全部 0 なら切り詰めていない列だけが残り、元の式のまま)
use super::super::problem::MipProblem;
use super::{Budget, Row};
use crate::presolve::rowerr;

pub(super) struct Data {
    /// 可変上限の右辺の列の組: (列, 正の係数)
    grp: Vec<Vec<(u32, f64)>>,
    /// 組の一番大きい係数
    big: Vec<f64>,
    /// 列 y → (組の番号, y の係数 a)。`a y ≤ Σ_{組} u x`。容量の和 / a が一番小さいもの
    vub: Vec<Option<(u32, f64)>>,
}

/// 行 i を `sg · (行) ≤ 右辺` と見たときの右辺
fn side(p: &MipProblem, i: usize, sg: f64) -> f64 {
    if sg > 0.0 { p.row_up[i] } else { -p.row_lo[i] }
}

impl Data {
    /// 可変上限の表を作る。1 本もなければ `None`
    pub(super) fn new(p: &MipProblem) -> Option<Self> {
        let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
        let (mut grp, mut vub): (Vec<Vec<(u32, f64)>>, Vec<Option<(u32, f64)>>) = (Vec::new(), vec![None; p.n]);
        let mut cap = vec![f64::INFINITY; p.n];
        for i in 0..p.m {
            for sg in [1.0, -1.0] {
                // 右辺がちょうど 0 の側だけ。正の側の列は 0 以上、負の側の列は 0 以上の整数
                if side(p, i, sg) != 0.0 {
                    continue;
                }
                let (mut pos, mut neg, mut ok) = (false, false, true);
                for &(j, a) in &p.rows[i] {
                    let up = sg * a > 0.0;
                    ok = p.col_lo[j] == 0.0 && (up || p.is_int[j]);
                    if !ok {
                        break;
                    }
                    pos |= up && !bin(j);
                    neg |= !up;
                }
                if !(ok && pos && neg) || rowerr::logic(&p.rows[i]) != 0.0 {
                    continue;
                }
                let q: Vec<(u32, f64)> = p.rows[i].iter().filter(|&&(_, a)| sg * a < 0.0).map(|&(j, a)| (j as u32, -sg * a)).collect();
                let s: f64 = q.iter().map(|t| t.1).sum();
                let mut used = false;
                for &(y, a) in &p.rows[i] {
                    let a = sg * a;
                    if a > 0.0 && !bin(y) && s / a < cap[y] {
                        cap[y] = s / a;
                        vub[y] = Some((grp.len() as u32, a));
                        used = true;
                    }
                }
                if used {
                    grp.push(q);
                }
            }
        }
        let big = grp.iter().map(|g| g.iter().fold(0.0f64, |m, t| m.max(t.1))).collect();
        (!grp.is_empty()).then_some(Data { grp, big, vub })
    }

    /// 足す行。`x` があればそれが破る行だけ。切り詰めが起きうる行 (b より大きくなる係数があるもの。2 つの y が同じ x を持つために和で越えるだけの行は
    /// 見送る) を広げる手間の小さい順に見て、行が見つからないまま使った手間が `cap` を越えたら終える
    pub(super) fn rows(&self, p: &MipProblem, x: Option<&[f64]>, cap: usize) -> Vec<Row> {
        let mut ord: Vec<(usize, u32, bool)> = Vec::new();
        for i in 0..p.m {
            let k: usize = p.rows[i].iter().filter_map(|&(j, _)| self.vub[j]).map(|(g, _)| self.grp[g as usize].len()).sum();
            if k > 0 {
                // `Σ a y ≥ b` の向きで、列の境界を移した後の b が正のものだけ
                ord.extend([(false, 1.0), (true, -1.0)].into_iter().filter(|t| self.rhs(p, i, t.1).is_some_and(|b| b > 0.0 && self.cuts(p, i, t.1, b))).map(|t| (k + p.rows[i].len(), i as u32, t.0)));
            }
        }
        ord.sort_unstable();
        let (mut w, mut touched) = (vec![0.0f64; p.n], Vec::new());
        let (mut out, mut bud) = (Vec::new(), Budget::new(cap));
        let mut seen: crate::fixhash::HashSet<Vec<(usize, u64)>> = Default::default();
        for (cost, i, neg) in ord {
            if !bud.spend(cost) {
                break;
            }
            let r = self.expand(p, i as usize, if neg { -1.0 } else { 1.0 }, &mut w, &mut touched);
            touched.iter().for_each(|&j| w[j] = 0.0);
            touched.clear();
            let Some(r) = r else { continue };
            if x.is_some_and(|x| r.c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() >= r.b * (1.0 - 1e-6)) {
                continue;
            }
            if seen.insert(r.c.iter().map(|&(j, a)| (j, (a / r.b).to_bits())).collect()) {
                out.push(r);
                bud.found();
            }
        }
        out
    }

    /// 行 i を `sg · (行) ≥ b` と見て広げたとき、b より大きい係数が出るか
    fn cuts(&self, p: &MipProblem, i: usize, sg: f64, b: f64) -> bool {
        p.rows[i].iter().any(|&(j, a)| {
            sg * a > 0.0 && p.col_lo[j] == 0.0 && match self.vub[j] {
                Some((g, d)) if p.col_up[j] != 1.0 || !p.is_int[j] => sg * a * self.big[g as usize] / d > b,
                _ => p.is_int[j] && sg * a > b,
            }
        })
    }

    /// 行 i を `sg · (行) ≥ b` と見て、x に置き換えない列を境界の値で右辺に移した後の b (使えなければ `None`)
    fn rhs(&self, p: &MipProblem, i: usize, sg: f64) -> Option<f64> {
        let mut b = -side(p, i, -sg);
        for &(j, a) in &p.rows[i] {
            let a = sg * a;
            if !(a > 0.0 && p.col_lo[j] == 0.0 && (p.is_int[j] || self.vub[j].is_some())) {
                b -= a * if a > 0.0 { p.col_up[j] } else { p.col_lo[j] };
            }
        }
        b.is_finite().then_some(b)
    }

    /// 行 i を `sg · (行) ≥ b` と見て x の行にする。`w` は 0 で埋まった作業域で、触った列を `touched` に入れる
    fn expand(&self, p: &MipProblem, i: usize, sg: f64, w: &mut [f64], touched: &mut Vec<usize>) -> Option<Row> {
        let mut b = -side(p, i, -sg);
        // 丸めの誤差の見積もり: 足し合わせた量の大きさの和 (全部が整数なら誤差はない)
        let (mut mag, mut exact) = (b.abs(), b.fract() == 0.0);
        let mut add = |j: usize, v: f64, w: &mut [f64]| {
            if w[j] == 0.0 {
                touched.push(j);
            }
            w[j] += v;
        };
        for &(j, a) in &p.rows[i] {
            let a = sg * a;
            let free = p.is_int[j] && p.col_lo[j] == 0.0 && (p.col_up[j] == 1.0 || self.vub[j].is_none());
            if a > 0.0 && free {
                exact &= a.fract() == 0.0;
                mag += a;
                add(j, a, w);
            } else if let (true, 0.0, Some((g, d))) = (a > 0.0, p.col_lo[j], self.vub[j]) {
                for &(k, u) in &self.grp[g as usize] {
                    let v = a * u / d;
                    exact &= v.fract() == 0.0 && (a * u).fract() == 0.0;
                    mag += v;
                    add(k as usize, v, w);
                }
            } else {
                let t = a * if a > 0.0 { p.col_up[j] } else { p.col_lo[j] };
                if !t.is_finite() {
                    return None;
                }
                exact &= t.fract() == 0.0;
                mag += t.abs();
                b -= t;
            }
        }
        if !exact || mag >= 9e15 {
            b -= f64::EPSILON * mag * (touched.len() + p.rows[i].len() + 2) as f64;
        }
        b -= rowerr::logic(&p.rows[i]);
        // 切り詰める列がなければ、元の行と可変上限の行の和のまま (LP はすでに満たす)
        if b <= 1e-9 * mag || touched.len() < 2 || !touched.iter().any(|&j| w[j] > b) {
            return None;
        }
        touched.sort_unstable();
        Some(Row { c: touched.iter().map(|&j| (j, w[j].min(b))).collect(), b })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const INF: f64 = f64::INFINITY;

    fn prob(up: Vec<f64>, is_int: Vec<bool>, rows: Vec<Vec<(usize, f64)>>, lo: Vec<f64>, hi: Vec<f64>) -> MipProblem {
        let n = up.len();
        MipProblem::from_rows(vec![0.0; n], up, vec![1.0; n], 0.0, 1.0, is_int, rows, lo, hi)
    }

    /// y ≤ x1 + 2 x2 + 291 x3、y ≥ 4 から x1 + 2 x2 + 4 x3 ≥ 4
    #[test]
    fn truncates_the_big_step() {
        let p = prob(vec![INF, 1.0, 1.0, 1.0, INF], vec![false, true, true, true, false], vec![vec![(0, 1.0), (1, -1.0), (2, -2.0), (3, -291.0)], vec![(0, 1.0), (4, -1.0)]], vec![-INF, 4.0], vec![0.0, INF]);
        let d = Data::new(&p).unwrap();
        let r = d.rows(&p, None, 1 << 40);
        assert_eq!(r, vec![Row { c: vec![(1, 1.0), (2, 2.0), (3, 4.0)], b: 4.0 }]);
        // 破る点だけ
        assert_eq!(d.rows(&p, Some(&[4.0, 0.0, 0.0, 4.0 / 291.0, 0.0]), 99).len(), 1);
        assert!(d.rows(&p, Some(&[4.0, 0.0, 0.0, 1.0, 0.0]), 99).is_empty());
    }

    /// 可変上限の x が連続・下限が 0 でない・右辺が 0 でないときは使わない
    #[test]
    fn rejects_unproved_forms() {
        let rows = vec![vec![(0, 1.0), (1, -9.0)], vec![(0, 1.0), (2, 1.0)]];
        let mk = |int: bool, rhs: f64| prob(vec![INF, 1.0, 1.0], vec![false, int, true], rows.clone(), vec![-INF, 4.0], vec![rhs, INF]);
        assert!(Data::new(&mk(false, 0.0)).is_none());
        assert!(Data::new(&mk(true, 1.0)).is_none());
        let mut p = mk(true, 0.0);
        p.col_lo[1] = -1.0;
        assert!(Data::new(&p).is_none());
        assert_eq!(Data::new(&mk(true, 0.0)).unwrap().rows(&mk(true, 0.0), None, 99).len(), 1);
    }

    /// 乱数の小さい問題の総当たり: 足す行が整数解を 1 つも切らない (当たる形を必ず作る)
    #[test]
    fn never_cuts_an_integer_point() {
        let mut s = 7u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut pts) = (0, 0);
        for _ in 0..4000 {
            // y0..y_{ny-1} (連続か整数)、x は 0-1 か 0..3 の整数。y_i ≤ Σ u x / d、点の行 Σ ± a y (+ x の直の項) ≥ b
            let (ny, nx) = (1 + rnd(3) as usize, 2 + rnd(3) as usize);
            let n = ny + nx;
            let up: Vec<f64> = (0..n).map(|j| if j < ny { INF } else if rnd(3) == 0 { 3.0 } else { 1.0 }).collect();
            let yint = rnd(3) == 0;
            let is_int: Vec<bool> = (0..n).map(|j| j >= ny || yint).collect();
            let (mut rows, mut lo, mut hi) = (Vec::new(), Vec::new(), Vec::new());
            for y in 0..ny {
                let flip = rnd(2) == 0;
                let sg = if flip { -1.0 } else { 1.0 };
                let mut r = vec![(y, sg * (1 + rnd(3)) as f64)];
                for x in ny..n {
                    if x == ny + y % nx || rnd(2) == 0 {
                        r.push((x, -sg * (1 + rnd(12)) as f64));
                    }
                }
                rows.push(r);
                lo.push(if flip { 0.0 } else { -INF });
                hi.push(if flip { INF } else { 0.0 });
            }
            let flip = rnd(2) == 0;
            let sg = if flip { -1.0 } else { 1.0 };
            let mut r: Vec<(usize, f64)> = (0..ny).map(|y| (y, sg * if y == 0 || rnd(4) > 0 { 1.0 + rnd(3) as f64 } else { -1.0 })).collect();
            if rnd(3) == 0 {
                r.push((n - 1, sg * (1.0 + rnd(4) as f64)));
            }
            let b = 1.0 + rnd(12) as f64;
            rows.push(r.clone());
            lo.push(if flip { -INF } else { b });
            hi.push(if flip { -b } else { INF });
            let p = prob(up.clone(), is_int, rows.clone(), lo, hi);
            let Some(d) = Data::new(&p) else { continue };
            let add = d.rows(&p, None, 1 << 40);
            hit += usize::from(!add.is_empty());
            // x を総当たりし、y は行に一番有利な値 (正の係数なら上限、負なら 0) に置く
            let size: Vec<usize> = up[ny..].iter().map(|&u| u as usize + 1).collect();
            for code in 0..size.iter().product::<usize>() {
                let mut v = vec![0.0; n];
                let mut c = code;
                for (k, &z) in size.iter().enumerate() {
                    v[ny + k] = (c % z) as f64;
                    c /= z;
                }
                for &(y, a) in r.iter().filter(|t| t.0 < ny && sg * t.1 > 0.0) {
                    let _ = a;
                    let t: f64 = rows[y][1..].iter().map(|&(x, u)| u.abs() * v[x]).sum::<f64>() / rows[y][0].1.abs();
                    v[y] = if yint { (t + 1e-9).floor() } else { t };
                }
                if r.iter().map(|&(j, a)| sg * a * v[j]).sum::<f64>() < b - 1e-9 {
                    continue;
                }
                pts += 1;
                for q in &add {
                    assert!(q.c.iter().map(|&(j, a)| a * v[j]).sum::<f64>() >= q.b - 1e-9, "{rows:?} {v:?} {q:?}");
                }
            }
        }
        assert!(hit > 1000 && pts > 10000, "{hit} {pts}");
    }
}
