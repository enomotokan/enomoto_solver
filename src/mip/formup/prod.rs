//! 手 `p`: 選びの組との積 (式と照合は analysis/formup_b_20270102 の 1 節、置き換えの広げ方と証明は analysis/formsrc_20270102)。
//!
//! 選びの行 `Σ_{k∈S} z_k = 1` と x ∈ [0, 1]、w ≥ 0 について、
//! - 積 `w_k = a x z_k` を大 M で書いた `w_k ≥ a (x + z_k − 1)`・`w_k ≤ a x`・`w_k ≤ a z_k` が k ∈ T にそろっていれば、
//!   `Σ_T w_k ≤ a x` と `Σ_T w_k ≥ a (x − Σ_{S∖T} z_k)` に置き換える ([`replace`]、前処理の終わり)。外した行は新しい行と `w_k ≤ a z_k` から LP の上で出る
//! - 下から押さえる行だけのときは、束ねた行を足す ([`Data::rows`]、根):
//!   `Σ_T w_k / a_k ≥ x − Σ_{S∖T} z_k`、x (0-1) と選びの列と w だけの行 `w ≥ c x + Σ a_k z_k − b` なら、x = 1 で k を選んだときの値 `v_k = c + a_k − b` を使って
//!   値 t ごとに `w ≥ t x − Σ_S (t − v_k)^+ z_k`
use super::super::problem::MipProblem;
use super::{Budget, Edit, Row};
use crate::fixhash::HashMap;
use crate::presolve::rowerr;
use std::collections::BTreeMap;

/// 等しい 2 列の行 `x − y = 0` でつながった列の代表 (番号の一番小さい列)。行は残すので、代表で書いた行は元の列で書いた行と同じ意味
fn same(p: &MipProblem) -> Vec<usize> {
    let mut r: Vec<usize> = (0..p.n).collect();
    fn top(r: &mut [usize], mut a: usize) -> usize {
        while r[a] != a {
            r[a] = r[r[a]];
            a = r[a];
        }
        a
    }
    for (i, e) in p.rows[..p.m].iter().enumerate() {
        if e.len() == 2 && p.row_lo[i] == 0.0 && p.row_up[i] == 0.0 && e[0].1 == -e[1].1 {
            let (a, b) = (top(&mut r, e[0].0), top(&mut r, e[1].0));
            let (a, b) = (a.min(b), a.max(b));
            r[b] = a;
        }
    }
    (0..p.n).map(|j| top(&mut r, j)).collect()
}

/// 代表の列で書いた行 (同じ列が 2 度出るなら `None`)
fn mapped(r: &[(usize, f64)], rep: &[usize]) -> Option<Vec<(usize, f64)>> {
    let mut v: Vec<(usize, f64)> = r.iter().map(|&(j, a)| (rep[j], a)).collect();
    v.sort_unstable_by_key(|t| t.0);
    v.windows(2).all(|w| w[0].0 != w[1].0).then_some(v)
}

pub(super) struct Data {
    /// 列の代表 ([`same`])
    rep: Vec<usize>,
    /// 選びの組 (列の昇順)
    gub: Vec<Vec<usize>>,
    /// (x, 組) → z → (w, a, 行)。`w ≥ a (x + z − 1)`
    pair: BTreeMap<(usize, u32), BTreeMap<usize, (usize, f64, usize)>>,
    /// x = 1 で k を選ぶと `w ≥ v_k` の行: (w, x, 組, 組の順の v, 式の係数の大きさ)
    sel: Vec<(usize, usize, u32, Vec<f64>, f64)>,
}

impl Data {
    /// 当てはまる行がなければ `None`
    pub(super) fn new(p: &MipProblem, cap: usize) -> Option<Self> {
        let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
        let rep = same(p);
        let mut gub: Vec<Vec<usize>> = Vec::new();
        let mut ing: Vec<Vec<u32>> = vec![Vec::new(); p.n];
        for (i, r) in p.rows[..p.m].iter().enumerate() {
            if r.len() >= 2 && p.row_lo[i] == p.row_up[i] && r.iter().all(|&(j, a)| a == p.row_up[i] && bin(j)) && rowerr::logic(r) == 0.0 {
                let Some(r) = mapped(r, &rep) else { continue };
                r.iter().for_each(|&(j, _)| ing[j].push(gub.len() as u32));
                gub.push(r.iter().map(|t| t.0).collect());
            }
        }
        if gub.is_empty() {
            return None;
        }
        // x の上限 (列の境界と、2 列の行 `x ≤ c y + d` から)
        let mut ub = p.col_up.clone();
        for (i, r) in p.rows[..p.m].iter().enumerate() {
            if r.len() != 2 {
                continue;
            }
            for (sg, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
                for (u, v) in [(r[0], r[1]), (r[1], r[0])] {
                    if b.is_finite() && sg * u.1 > 0.0 {
                        let k = -v.1 / u.1;
                        ub[u.0] = ub[u.0].min(b / (sg * u.1) + if k > 0.0 { k * p.col_up[v.0] } else if k < 0.0 { k * p.col_lo[v.0] } else { 0.0 });
                    }
                }
            }
        }
        // 候補: `sg · 行 ≥ b`、b < 0、係数が正で下限 0 以上の列 (w) と負の列 (x) があり、残りは選びの組に入りうる
        let mut ord: Vec<(usize, u32, bool)> = Vec::new();
        for (i, r) in p.rows[..p.m].iter().enumerate() {
            if r.len() < 3 || r.iter().filter(|t| ing[rep[t.0]].is_empty()).count() > 2 {
                continue;
            }
            for neg in [false, true] {
                let (sg, b) = if neg { (-1.0, -p.row_up[i]) } else { (1.0, p.row_lo[i]) };
                if b.is_finite() && b < 0.0 && r.iter().any(|t| sg * t.1 > 0.0 && p.col_lo[t.0] >= 0.0) && r.iter().filter(|t| sg * t.1 < 0.0).count() > 1 {
                    ord.push((r.iter().map(|t| ing[rep[t.0]].len() + 1).sum(), i as u32, neg));
                }
            }
        }
        ord.sort_unstable();
        let mut d = Data { rep, gub, pair: BTreeMap::new(), sel: Vec::new() };
        let mut bud = Budget::new(cap);
        let mut cnt: HashMap<u32, usize> = HashMap::default();
        for (cost, i, neg) in ord {
            if !bud.spend(cost) {
                break;
            }
            let (i, sg) = (i as usize, if neg { -1.0 } else { 1.0 });
            if rowerr::logic(&p.rows[i]) != 0.0 {
                continue;
            }
            let Some(r) = mapped(&p.rows[i], &d.rep) else { continue };
            let b = if neg { -p.row_up[i] } else { p.row_lo[i] };
            // 2 列 (w と x) だけが足りない組
            cnt.clear();
            r.iter().for_each(|t| ing[t.0].iter().for_each(|&g| *cnt.entry(g).or_insert(0) += 1));
            let mut gs: Vec<u32> = cnt.iter().filter(|e| *e.1 == r.len() - 2).map(|e| *e.0).collect();
            gs.sort_unstable_by_key(|&g| (d.gub[g as usize].len(), g));
            for g in gs {
                let s = &d.gub[g as usize];
                let out: Vec<(usize, f64)> = r.iter().filter(|t| s.binary_search(&t.0).is_err()).map(|&(j, a)| (j, sg * a)).collect();
                let (Some(&(w, k0)), Some(&(x, ax))) = (out.iter().find(|t| t.1 > 0.0), out.iter().find(|t| t.1 < 0.0)) else { continue };
                if p.col_lo[w] < 0.0 || p.col_lo[x] < 0.0 {
                    continue;
                }
                let z: Vec<(usize, f64)> = r.iter().filter(|t| t.0 != w && t.0 != x).map(|&(j, a)| (j, -sg * a / k0)).collect();
                if z.len() == 1 && ax == b && z[0].1 == -b / k0 {
                    // 組の全部に積がなければ x ≤ 1 が要る (行がそろってから見る)
                    d.pair.entry((x, g)).or_default().entry(z[0].0).or_insert((w, z[0].1, i));
                    bud.found();
                } else if p.is_int[x] && ub[x] <= 1.0 {
                    // 値の並びは一番短い組 1 つだけで使う (行に無い列の a は 0)
                    let v: Vec<f64> = s.iter().map(|k| (b - ax) / k0 + z.iter().find(|t| t.0 == *k).map_or(0.0, |t| t.1)).collect();
                    let m = z.iter().fold((b.abs() + ax.abs()) / k0, |m, t| m.max(t.1.abs()));
                    if v.iter().any(|&t| t > 1e-9 * m) {
                        d.sel.push((w, x, g, v, m));
                        bud.found();
                        break;
                    }
                }
            }
        }
        d.pair.retain(|&(x, g), t| t.len() >= 2 && (t.len() == d.gub[g as usize].len() || ub[x] <= 1.0));
        (!d.pair.is_empty() || !d.sel.is_empty()).then_some(d)
    }

    /// 足す行 (`x` があればそれが破る行だけ)
    pub(super) fn rows(&self, x: Option<&[f64]>, cap: usize) -> Vec<Row> {
        let mut out = Vec::new();
        let mut bud = Budget::new(cap);
        let mut push = |r: Row, bud: &mut Budget| {
            if x.is_none_or(|x| r.b - r.c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() > 1e-6) {
                out.push(r);
                bud.found();
            }
        };
        for (&(xc, g), t) in &self.pair {
            let s = &self.gub[g as usize];
            if !bud.spend(s.len() + t.len()) {
                break;
            }
            // (w が選びの列や x を兼ねる形は、下の足し合わせで係数がまとまるだけで、式は正しいまま)
            let mut c: BTreeMap<usize, f64> = BTreeMap::from([(xc, -1.0)]);
            t.values().for_each(|&(w, a, _)| *c.entry(w).or_insert(0.0) += 1.0 / a);
            s.iter().filter(|z| !t.contains_key(z)).for_each(|&z| *c.entry(z).or_insert(0.0) += 1.0);
            let b = if t.values().all(|v| (1.0 / v.1) * v.1 == 1.0 && v.1.log2().fract() == 0.0) { 0.0 } else { -1e-12 };
            push(Row { c: c.into_iter().filter(|e| e.1 != 0.0).collect(), b }, &mut bud);
        }
        for (w, xc, g, val, m) in &self.sel {
            let s = &self.gub[*g as usize];
            let mut lv: Vec<f64> = val.iter().copied().filter(|&a| a > 1e-9 * m).collect();
            lv.sort_by(f64::total_cmp);
            lv.dedup();
            if !bud.spend(lv.len() * s.len()) {
                break;
            }
            let b = if val.iter().all(|a| a.fract() == 0.0) { 0.0 } else { -16.0 * f64::EPSILON * m };
            let row = |t: f64| {
                let mut c: BTreeMap<usize, f64> = s.iter().zip(val).filter(|(_, a)| **a < t).map(|(&k, a)| (k, t - a.max(0.0))).collect();
                c.extend([(*w, 1.0), (*xc, -t)]);
                Row { c: c.into_iter().collect(), b }
            };
            match x {
                None => lv.iter().for_each(|&t| push(row(t), &mut bud)),
                // LP 解があれば、値 t のうち一番破るものだけ (残りは次の回で見る)
                Some(x) => {
                    let viol = |t: f64| t * x[*xc] - x[*w] - s.iter().zip(val).map(|(&k, a)| (t - a.max(0.0)).max(0.0) * x[k]).sum::<f64>();
                    if let Some(&t) = lv.iter().max_by(|a, b| viol(**a).total_cmp(&viol(**b))) {
                        push(row(t), &mut bud);
                    }
                }
            }
        }
        out
    }
}

/// 置き換え。当てはまる組がなければ `None`
pub(super) fn replace(p: &MipProblem) -> Option<Edit> {
    let d = Data::new(p, p.nnz)?;
    if d.pair.is_empty() {
        return None;
    }
    // `w ≤ c q` の行 (2 列、右辺 0): (w, q) → (c, 行)。等式は使わない
    let mut le: HashMap<(usize, usize), (f64, usize)> = HashMap::default();
    for (i, r) in p.rows[..p.m].iter().enumerate() {
        if r.len() != 2 || (p.row_lo[i].is_finite() == p.row_up[i].is_finite()) || rowerr::logic(r) != 0.0 {
            continue;
        }
        let (sg, b) = if p.row_up[i].is_finite() { (1.0, p.row_up[i]) } else { (-1.0, -p.row_lo[i]) };
        let ((u, a), (v, c)) = ((d.rep[r[0].0], r[0].1), (d.rep[r[1].0], r[1].1));
        let (a, c) = (sg * a, sg * c);
        if b == 0.0 && a * c < 0.0 {
            let (k, v) = if a > 0.0 { ((u, v), (-c / a, i)) } else { ((v, u), (-a / c, i)) };
            le.entry(k).or_insert(v);
        }
    }
    let (mut dead, mut add) = (vec![false; p.m], Vec::new());
    for (&(x, g), t) in &d.pair {
        // `w ≤ a x` と `w ≤ a z` がそろった積だけ。係数 a は共通、w は別々の列
        let a = t.values().next().unwrap().1;
        let ok: Vec<(usize, usize, usize, usize)> = t
            .iter()
            .filter(|(_, v)| v.1 == a)
            .filter_map(|(&z, &(w, _, i))| {
                let (c, j) = *le.get(&(w, x))?;
                (c == a && le.get(&(w, z)).is_some_and(|e| e.0 == a)).then_some((z, w, i, j))
            })
            .collect();
        let mut ws: Vec<usize> = ok.iter().map(|t| t.1).collect();
        ws.sort_unstable();
        ws.dedup();
        if ok.len() < 2 || ws.len() != ok.len() || ws.binary_search(&x).is_ok() {
            continue;
        }
        for &(_, _, i, j) in &ok {
            dead[i] = true;
            dead[j] = true;
        }
        let mut c: Vec<(usize, f64)> = ws.iter().map(|&w| (w, 1.0)).chain([(x, -a)]).collect();
        let s = &d.gub[g as usize];
        if ok.len() == s.len() {
            c.sort_unstable_by_key(|e| e.0);
            add.push((c, 0.0, 0.0));
            continue;
        }
        let mut e: BTreeMap<usize, f64> = c.iter().copied().collect();
        s.iter().filter(|z| ok.iter().all(|t| t.0 != **z)).for_each(|&z| *e.entry(z).or_insert(0.0) += a);
        add.push((e.into_iter().filter(|t| t.1 != 0.0).collect(), 0.0, f64::INFINITY));
        c.sort_unstable_by_key(|e| e.0);
        add.push((c, f64::NEG_INFINITY, 0.0));
    }
    (!add.is_empty()).then_some(Edit { dead, add, ..Default::default() })
}

#[cfg(test)]
mod tests {
    use super::*;

    const INF: f64 = f64::INFINITY;

    /// 乱数の小さい問題の総当たり: 足す行は整数解を切らず、置き換えは (x, z) ごとの w の取れる範囲を変えない
    #[test]
    fn keeps_every_integer_point() {
        let mut s = 11u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut soft, mut hard, mut part) = (0, 0, 0);
        for _ in 0..3000 {
            // 0..nx が x、続いて組 1〜2 つの z、残りが w (連続)
            let nx = 1 + rnd(3) as usize;
            let mut nb = nx;
            let gs: Vec<Vec<usize>> = (0..1 + rnd(2)).map(|_| { let k = 2 + rnd(3) as usize; nb += k; (nb - k..nb).collect() }).collect();
            let mut n = nb;
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = gs.iter().map(|g| (g.iter().map(|&z| (z, 1.0)).collect(), 1.0, 1.0)).collect();
            for _ in 0..1 + rnd(3) {
                let (x, g) = (rnd(nx as u64) as usize, &gs[rnd(gs.len() as u64) as usize]);
                if rnd(3) == 0 {
                    let a: Vec<f64> = g.iter().map(|_| rnd(7) as f64 - 2.0).collect();
                    let u = a.iter().fold(0.0f64, |m, &v| m.max(v)) + rnd(2) as f64;
                    let c = (u + rnd(4) as f64 - 1.0).max(1.0);
                    let mut r: Vec<(usize, f64)> = g.iter().zip(&a).filter(|t| *t.1 != 0.0).map(|(&z, &v)| (z, -v)).collect();
                    r.extend([(n, 1.0), (x, -c)]);
                    n += 1;
                    if u > 0.0 {
                        rows.push((r, -u, INF));
                    }
                } else {
                    let (a, full, le) = (1.0 + rnd(3) as f64, rnd(2) == 0, rnd(4) > 0);
                    for &z in g {
                        if full || rnd(3) > 0 {
                            rows.push((vec![(n, 1.0), (x, -a), (z, -a)], -a, INF));
                            if le {
                                rows.push((vec![(n, 1.0), (x, -a)], -INF, 0.0));
                                rows.push((vec![(n, 1.0), (z, -a)], -INF, 0.0));
                            }
                            n += 1;
                        }
                    }
                }
            }
            for r in rows.iter_mut() {
                r.0.sort_unstable_by_key(|t| t.0);
                if rnd(2) == 0 {
                    r.0.iter_mut().for_each(|t| t.1 = -t.1);
                    (r.1, r.2) = (-r.2, -r.1);
                }
            }
            let p = MipProblem::from_rows(
                vec![0.0; n], (0..n).map(|j| if j < nb { 1.0 } else { INF }).collect(), vec![0.0; n], 0.0, 1.0, (0..n).map(|j| j < nb).collect(),
                rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect(),
            );
            let add = Data::new(&p, 1 << 40).map_or_else(Vec::new, |d| d.rows(None, 1 << 40));
            let rep = replace(&p);
            soft += usize::from(!add.is_empty());
            let new: Option<Vec<(Vec<(usize, f64)>, f64, f64)>> = rep.map(|Edit { dead, add: a, .. }| {
                hard += 1;
                part += usize::from(a.iter().any(|r| r.1 != r.2));
                rows.iter().zip(&dead).filter(|t| !t.1).map(|t| t.0.clone()).chain(a).collect()
            });
            for code in 0..1usize << nb {
                let v: Vec<f64> = (0..n).map(|j| if j < nb { (code >> j & 1) as f64 } else { 0.0 }).collect();
                // w の範囲 (行ごとに w は高々 1 本)。元の行だけ
                let bin_ok = |r: &(Vec<(usize, f64)>, f64, f64)| { let t: f64 = r.0.iter().map(|&(j, a)| a * v[j]).sum(); r.0.iter().any(|t| t.0 >= nb) || (t >= r.1 - 1e-9 && t <= r.2 + 1e-9) };
                if !rows.iter().all(bin_ok) {
                    continue;
                }
                let (mut lo, mut hi) = (vec![0.0f64; n], vec![INF; n]);
                for r in &rows {
                    let Some(&(w, a)) = r.0.iter().find(|t| t.0 >= nb) else { continue };
                    let t: f64 = r.0.iter().map(|&(j, a)| a * v[j]).sum();
                    let (l, u) = ((r.1 - t) / a, (r.2 - t) / a);
                    lo[w] = lo[w].max(l.min(u));
                    hi[w] = hi[w].min(l.max(u));
                }
                if (nb..n).any(|w| lo[w] > hi[w] + 1e-9) {
                    continue;
                }
                let mut q = v.clone();
                q[nb..].copy_from_slice(&lo[nb..]);
                // 足す行は w の係数が正なので、w が最小の点で成り立てば足りる
                for r in &add {
                    assert!(r.c.iter().map(|&(j, a)| a * q[j]).sum::<f64>() >= r.b - 1e-9, "{rows:?} {q:?} {r:?}");
                }
                let Some(new) = &new else { continue };
                // 置き換えの後: 両端の点はそのまま通り、w を 1 本だけ範囲の外へ動かした点は通らない
                let ok = |q: &[f64]| new.iter().all(|r| { let t: f64 = r.0.iter().map(|&(j, a)| a * q[j]).sum(); t >= r.1 - 1e-9 && t <= r.2 + 1e-9 });
                assert!(ok(&q), "{rows:?} -> {new:?} {q:?}");
                for w in nb..n {
                    let mut h = q.clone();
                    h[w] = if hi[w].is_finite() { hi[w] } else { lo[w] + 5.0 };
                    assert!(ok(&h), "{rows:?} -> {new:?} {h:?}");
                    if hi[w].is_finite() {
                        h[w] = hi[w] + 0.5;
                        assert!(!ok(&h), "{rows:?} -> {new:?} {h:?}");
                    }
                    if lo[w] > 0.0 {
                        h[w] = lo[w] - 0.5;
                        assert!(!ok(&h), "{rows:?} -> {new:?} {h:?}");
                    }
                }
            }
        }
        assert!(soft > 1000 && hard > 500 && part > 100, "{soft} {hard} {part}");
    }
}
