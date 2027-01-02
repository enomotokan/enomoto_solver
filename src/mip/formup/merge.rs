//! 手 `m`: 「文字 l = 1 なら f ≥ a_l」の行 (大 M) を、高々 1 つが 1 の組の上で 1 本にまとめ、しきい値の行を足す
//! (式・証明・参照の実装は analysis/presgap_20270102/spec.md の 1〜3 節)。f は 0-1 でない列だけの式、L・U は列の境界から出る f の下限・上限。
//!
//! - 1 本化: `f ≥ L + Σ_S (a_l − L) l` (S は 1 つのクリークの中)。元の行は新しい行から LP の上で出るので外す
//! - しきい値: 行 `Σ_P x ≤ Σ_N x` で P がクリークなら、`Σ_{P, a ≥ θ} x ≤ Σ_{N, b ≥ θ か b なし} x` (b は「l = 1 なら f ≤ b_l」)
//! - クリークの入れ替え: クリーク K が `Σ_P x ≤ Σ_N x` の N を含むなら `(K ∖ N) ∪ P` もクリーク。重ならない N はまとめて入れ替える
//!
//! クリークを広げる手間は、広げたものが大 M の組の文字をこれまでより多く含む間だけ続ける。
use super::super::problem::{int_lo, int_up, MipProblem};
use super::{Budget, Edit};
use crate::fixhash::HashMap;
use crate::presolve::rowerr;
use std::collections::BTreeMap;

/// 文字 `2j` は x_j、`2j + 1` は 1 − x_j
#[derive(Default)]
struct Cliques {
    set: Vec<Vec<u32>>,
    /// ちょうど 1 つが 1
    one: Vec<bool>,
    /// 文字 → 入っているクリーク
    of: Vec<Vec<u32>>,
}

impl Cliques {
    fn put(&mut self, mut c: Vec<u32>, one: bool) {
        c.sort_unstable();
        c.iter().for_each(|&l| self.of[l as usize].push(self.set.len() as u32));
        self.set.push(c);
        self.one.push(one);
    }

    /// `q` が 1 つのクリークに入るか
    fn holds(&self, q: &[u32], bud: &mut Budget) -> bool {
        let Some(&l) = q.iter().min_by_key(|&&l| self.of[l as usize].len()) else { return true };
        bud.idle += self.of[l as usize].len();
        q.len() == 1 || self.of[l as usize].iter().any(|&c| {
            let c = &self.set[c as usize];
            c.len() >= q.len() && q.iter().all(|l| c.binary_search(l).is_ok())
        })
    }
}

/// 同じ f・同じ向きの大 M の行
struct Group {
    /// 式 f (先頭の係数は 1)
    f: Vec<(usize, f64)>,
    upper: bool,
    /// 文字が 0 のときに残る f の境界 (L か U)
    base: f64,
    /// 文字 → (境界, 行の一覧)。同じ文字に何本もあれば一番強い境界
    lit: BTreeMap<u32, (f64, Vec<usize>)>,
}

fn groups(p: &MipProblem, bin: &dyn Fn(usize) -> bool) -> Vec<Group> {
    let mut at: HashMap<(Vec<(usize, u64)>, bool), usize> = HashMap::default();
    let mut out: Vec<Group> = Vec::new();
    for (i, r) in p.rows[..p.m].iter().enumerate() {
        if r.len() < 2 || rowerr::logic(r) != 0.0 {
            continue;
        }
        let mut b = r.iter().filter(|t| bin(t.0));
        let (Some(&(x, v)), None) = (b.next(), b.next()) else { continue };
        let s = r.iter().find(|t| t.0 != x).unwrap().1;
        let f: Vec<(usize, f64)> = r.iter().filter(|t| t.0 != x).map(|&(j, a)| (j, a / s)).collect();
        let (mut lo, mut up) = (p.row_lo[i] / s, p.row_up[i] / s);
        if s < 0.0 {
            std::mem::swap(&mut lo, &mut up);
        }
        let w = v / s;
        let lim = |u: bool| f.iter().map(|&(j, a)| a * if (a > 0.0) == u { p.col_up[j] } else { p.col_lo[j] }).sum::<f64>();
        // lo ≤ f + w x ≤ up
        for upper in [false, true] {
            let (sg, b, base) = if upper { (-1.0, up, lim(true)) } else { (1.0, lo, lim(false)) };
            if !b.is_finite() || !base.is_finite() {
                continue;
            }
            // 下限の向きにそろえて見る: 文字が 1 のとき sg f ≥ sg tight、0 のとき sg f ≥ sg loose
            let (tight, loose, l) = if sg * w > 0.0 { (b, b - w, 2 * x as u32 + 1) } else { (b - w, b, 2 * x as u32) };
            let tol = 1e-9 * (1.0 + base.abs());
            if sg * (loose - base) > tol || sg * (tight - base) <= 1e2 * tol {
                continue;
            }
            let g = *at.entry((f.iter().map(|t| (t.0, t.1.to_bits())).collect(), upper)).or_insert_with(|| {
                out.push(Group { f: f.clone(), upper, base, lit: BTreeMap::new() });
                out.len() - 1
            });
            let e = out[g].lit.entry(l).or_insert((tight, Vec::new()));
            e.0 = if upper { e.0.min(tight) } else { e.0.max(tight) };
            e.1.push(i);
        }
    }
    out.retain(|g| g.lit.len() > 1);
    out
}

/// 行 `Σ_P x ≤ Σ_N x` (0-1 だけ、係数の大きさが同じ) の全部
fn balances(p: &MipProblem, bin: &dyn Fn(usize) -> bool) -> Vec<(Vec<u32>, Vec<u32>)> {
    let mut out = Vec::new();
    for (i, r) in p.rows[..p.m].iter().enumerate() {
        if r.len() < 2 || (p.row_lo[i] != 0.0 && p.row_up[i] != 0.0) || !r.iter().all(|&(j, a)| a.abs() == r[0].1.abs() && bin(j)) || rowerr::logic(r) != 0.0 {
            continue;
        }
        let side = |s: bool| -> Vec<u32> { r.iter().filter(|t| (t.1 > 0.0) == s).map(|t| 2 * t.0 as u32).collect() };
        let (a, b) = (side(true), side(false));
        if a.is_empty() || b.is_empty() {
            continue;
        }
        if p.row_lo[i] == 0.0 {
            out.push((b.clone(), a.clone()));
        }
        if p.row_up[i] == 0.0 {
            out.push((a, b));
        }
    }
    out
}

pub(super) fn run(p: &MipProblem) -> Option<Edit> {
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let gs = groups(p, &bin);
    if gs.is_empty() {
        return None;
    }
    let mut cl = Cliques { of: vec![Vec::new(); 2 * p.n], ..Default::default() };
    for (i, r) in p.rows[..p.m].iter().enumerate() {
        let err = rowerr::logic(r);
        for (sg, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            let mn: f64 = r.iter().map(|&(j, a)| sg * a * if sg * a > 0.0 { p.col_lo[j] } else { p.col_up[j] }).sum();
            let s = b - mn + err;
            if r.len() < 2 || !s.is_finite() || s < 0.0 {
                continue;
            }
            let half = 0.5 * s + 1e-6 * (b.abs() + mn.abs()).max(1.0);
            let c: Vec<u32> = r.iter().filter(|t| t.1.abs() > half && bin(t.0)).map(|&(j, a)| 2 * j as u32 + u32::from(sg * a < 0.0)).collect();
            if c.len() > 1 {
                let one = c.len() == r.len() && p.row_lo[i] == p.row_up[i] && r.iter().all(|t| t.1.abs() == s);
                cl.put(c, one);
            }
        }
    }
    let bal = balances(p, &bin);
    widen(p, &mut cl, &gs, &bal);

    // 1 本化
    let mut side = vec![0u8; p.m];
    let mut add = Vec::new();
    for g in &gs {
        let mut rest: Vec<u32> = g.lit.keys().copied().collect();
        let mut cnt: HashMap<u32, usize> = HashMap::default();
        rest.iter().for_each(|&l| cl.of[l as usize].iter().for_each(|&c| *cnt.entry(c).or_insert(0) += 1));
        let mut cand: Vec<(usize, u32)> = cnt.into_iter().filter(|t| t.1 > 1).map(|(c, k)| (k, c)).collect();
        // 含む文字の多い順。取るたびに残りで数え直すが、数は減るだけなので、先頭が数え直しても先頭なら一番多い
        cand.sort_unstable_by_key(|&(k, c)| (k, std::cmp::Reverse(c)));
        while let Some((k, c)) = cand.pop() {
            let s: Vec<u32> = cl.set[c as usize].iter().copied().filter(|l| rest.binary_search(l).is_ok()).collect();
            if s.len() < 2 {
                continue;
            }
            if s.len() < k {
                let t = (s.len(), c);
                let at = cand.partition_point(|e| (e.0, std::cmp::Reverse(e.1)) < (t.0, std::cmp::Reverse(t.1)));
                cand.insert(at, t);
                continue;
            }
            let a = |l: u32| g.lit[&l].0;
            // ちょうど 1 つの組の全体なら、L の代わりに一番弱い境界
            let b0 = if cl.one[c as usize] && s.len() == cl.set[c as usize].len() {
                s.iter().map(|&l| a(l)).fold(f64::NAN, if g.upper { f64::max } else { f64::min })
            } else {
                g.base
            };
            let mut row: BTreeMap<usize, f64> = g.f.iter().copied().collect();
            let mut b = b0;
            for &l in &s {
                let q = a(l) - b0;
                *row.entry(l as usize / 2).or_insert(0.0) += if l & 1 == 1 { q } else { -q };
                b += if l & 1 == 1 { q } else { 0.0 };
                g.lit[&l].1.iter().for_each(|&i| side[i] += 1);
            }
            rest.retain(|l| s.binary_search(l).is_err());
            add.push((row.into_iter().filter(|t| t.1 != 0.0).collect::<Vec<_>>(), if g.upper { f64::NEG_INFINITY } else { b }, if g.upper { b } else { f64::INFINITY }));
        }
    }
    // 範囲の行は、両側とも使ったときだけ外す
    let dead = (0..p.m).map(|i| side[i] >= u8::from(p.row_lo[i].is_finite()) + u8::from(p.row_up[i].is_finite())).collect();
    thresholds(p, &cl, &gs, &bal, &mut add);
    (!add.is_empty()).then_some(Edit { dead, add, ..Default::default() })
}

/// クリークを、側まるごとの写し (Σ_P = Σ_N の片側がクリークなら反対側も) と入れ替えで広げる
fn widen(p: &MipProblem, cl: &mut Cliques, gs: &[Group], bal: &[(Vec<u32>, Vec<u32>)]) {
    let mut bud = Budget::new(p.nnz);
    let mut gof: Vec<Vec<u32>> = vec![Vec::new(); 2 * p.n];
    gs.iter().enumerate().for_each(|(g, e)| e.lit.keys().for_each(|&l| gof[l as usize].push(g as u32)));
    // 組ごとに、1 つのクリークが含む文字の数の最大
    let mut best = vec![1usize; gs.len()];
    let mut better = |c: &[u32]| {
        let mut n: HashMap<u32, usize> = HashMap::default();
        c.iter().for_each(|&l| gof[l as usize].iter().for_each(|&g| *n.entry(g).or_insert(0) += 1));
        n.into_iter().fold(false, |b, (g, k)| {
            let up = k > best[g as usize];
            best[g as usize] = best[g as usize].max(k);
            b || up
        })
    };
    cl.set.iter().for_each(|c| {
        better(c);
    });
    // N の文字 → 行
    let mut by: HashMap<u32, Vec<u32>> = HashMap::default();
    bal.iter().enumerate().for_each(|(k, (_, n))| n.iter().for_each(|&l| by.entry(l).or_default().push(k as u32)));
    let mut next = 0;
    let mut cnt: HashMap<u32, usize> = HashMap::default();
    while next < cl.set.len() {
        let k = cl.set[next].clone();
        next += 1;
        cnt.clear();
        for l in &k {
            by.get(l).into_iter().flatten().for_each(|&s| *cnt.entry(s).or_insert(0) += 1);
        }
        if !bud.spend(k.len() + cnt.len()) {
            break;
        }
        let mut full: Vec<u32> = cnt.iter().filter(|(s, c)| **c == bal[**s as usize].1.len() && !bal[**s as usize].0.iter().all(|l| k.binary_search(l).is_ok())).map(|t| *t.0).collect();
        full.sort_unstable_by_key(|&s| (std::cmp::Reverse(bal[s as usize].0.len()), s));
        while !full.is_empty() && bud.spend(k.len()) {
            let (mut used, mut take, mut rest): (std::collections::BTreeSet<u32>, Vec<u32>, Vec<u32>) = Default::default();
            for s in full {
                let n = &bal[s as usize].1;
                if n.iter().any(|l| used.contains(l)) {
                    rest.push(s);
                } else {
                    used.extend(n);
                    take.push(s);
                }
            }
            full = rest;
            let mut q: Vec<u32> = k.iter().copied().filter(|l| !used.contains(l)).chain(take.iter().flat_map(|&s| bal[s as usize].0.iter().copied())).collect();
            q.sort_unstable();
            q.dedup();
            bud.idle += q.len();
            if q.len() < 2 || q.windows(2).any(|w| w[0] ^ 1 == w[1]) || cl.holds(&q, &mut bud) {
                continue;
            }
            if better(&q) {
                bud.found();
            }
            cl.put(q, false);
        }
    }
}

/// しきい値の行
fn thresholds(p: &MipProblem, cl: &Cliques, gs: &[Group], bal: &[(Vec<u32>, Vec<u32>)], add: &mut Vec<(Vec<(usize, f64)>, f64, f64)>) {
    let mut bud = Budget::new(p.nnz);
    let mut by: HashMap<u32, Vec<u32>> = HashMap::default();
    bal.iter().enumerate().for_each(|(k, (a, _))| a.iter().for_each(|&l| by.entry(l).or_default().push(k as u32)));
    let ups: HashMap<Vec<(usize, u64)>, &Group> = gs.iter().filter(|g| g.upper).map(|g| (g.f.iter().map(|t| (t.0, t.1.to_bits())).collect(), g)).collect();
    for lo in gs.iter().filter(|g| !g.upper) {
        let Some(up) = ups.get(&lo.f.iter().map(|t| (t.0, t.1.to_bits())).collect::<Vec<_>>()) else { continue };
        if !bud.spend(lo.lit.len() + up.lit.len()) {
            break;
        }
        // f がいつも整数なら、境界を整数に丸めてから比べる。そうでなければ右辺に入れる組を広く取る
        let int = lo.f.iter().all(|&(j, a)| p.is_int[j] && a.fract() == 0.0);
        let a: BTreeMap<u32, f64> = lo.lit.iter().map(|(&l, t)| (l, if int { int_lo(t.0) } else { t.0 })).collect();
        let b: BTreeMap<u32, f64> = up.lit.iter().map(|(&l, t)| (l, if int { int_up(t.0) } else { t.0 })).collect();
        let eps = |t: f64| if int { 0.0 } else { 1e-6 * (1.0 + t.abs()) };
        let (hi, lw) = (a.values().fold(f64::MIN, |m, &v| m.max(v)), b.values().fold(f64::MAX, |m, &v| m.min(v)));
        if hi <= lw + eps(hi) {
            continue;
        }
        let levels = |it: &mut dyn Iterator<Item = f64>| -> Vec<f64> {
            let mut v: Vec<f64> = it.collect();
            v.sort_by(f64::total_cmp);
            v.dedup();
            v
        };
        let mut row = |one: Vec<u32>, neg: Vec<u32>, rhs: f64| {
            // Σ_one l − Σ_neg l ≤ rhs
            let (mut c, mut r) = (BTreeMap::new(), rhs);
            for (s, v) in [(1.0, one), (-1.0, neg)] {
                for l in v {
                    let t = if l & 1 == 1 { -s } else { s };
                    *c.entry(l as usize / 2).or_insert(0.0) += t;
                    r -= if l & 1 == 1 { s } else { 0.0 };
                }
            }
            add.push((c.into_iter().filter(|t: &(usize, f64)| t.1 != 0.0).collect::<Vec<_>>(), f64::NEG_INFINITY, r));
        };
        // (ア) Σ_P ≤ Σ_N の行: P の下限の組と N の上限の組を一番多く含むもの
        let mut cnt: HashMap<u32, usize> = HashMap::default();
        a.keys().for_each(|l| by.get(l).into_iter().flatten().for_each(|&k| *cnt.entry(k).or_insert(0) += 1));
        let mut cs: Vec<(usize, u32)> = cnt.into_iter().map(|(k, c)| (c + bal[k as usize].1.iter().filter(|l| b.contains_key(l)).count(), k)).collect();
        cs.sort_unstable_by_key(|&(c, k)| (std::cmp::Reverse(c), k));
        let best = cs.into_iter().find(|&(_, k)| bal[k as usize].1.iter().any(|l| b.contains_key(l)) && bud.spend(bal[k as usize].0.len()) && cl.holds(&bal[k as usize].0, &mut bud));
        let mut done = false;
        if let Some((_, k)) = best {
            let (ps, ns) = &bal[k as usize];
            let mut last = ns.len();
            for t in levels(&mut ps.iter().filter_map(|l| a.get(l).copied())) {
                let r: Vec<u32> = ns.iter().copied().filter(|l| b.get(l).is_none_or(|&v| v >= t - eps(t))).collect();
                // 右辺は t とともに減るだけなので、数が同じなら同じ組
                if r.len() == last {
                    continue;
                }
                last = r.len();
                row(ps.iter().copied().filter(|l| a.get(l).is_some_and(|&v| v >= t)).collect(), r, 0.0);
                done = true;
                bud.found();
            }
        }
        if done {
            continue;
        }
        // (イ) 下限の組と上限の組が、それぞれ 1 つのクリークに入る分
        let pick = |m: &BTreeMap<u32, f64>| -> Option<Vec<u32>> {
            let mut n: HashMap<u32, usize> = HashMap::default();
            m.keys().for_each(|&l| cl.of[l as usize].iter().for_each(|&c| *n.entry(c).or_insert(0) += 1));
            let c = n.into_iter().max_by_key(|&(c, k)| (k, std::cmp::Reverse(c)))?.0;
            Some(cl.set[c as usize].iter().copied().filter(|l| m.contains_key(l)).collect())
        };
        let (Some(x), Some(y)) = (pick(&a), pick(&b)) else { continue };
        let mut last = 0;
        for t in levels(&mut x.iter().map(|l| a[l])) {
            let m: Vec<u32> = y.iter().copied().filter(|l| b[l] < t - eps(t)).collect();
            if m.len() == last {
                continue;
            }
            last = m.len();
            let one: Vec<u32> = x.iter().copied().filter(|l| a[l] >= t).collect();
            let mut all: Vec<u32> = one.iter().chain(&m).copied().collect();
            all.sort_unstable();
            if all.windows(2).any(|w| w[0] >> 1 == w[1] >> 1) || !bud.spend(all.len()) || cl.holds(&all, &mut bud) {
                continue;
            }
            row(all, Vec::new(), 1.0);
            bud.found();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const INF: f64 = f64::INFINITY;

    /// 乱数の小さい問題の総当たり: 書き換えの前後で整数解の集まりが同じ (形は analysis/presgap_20270102/tools/gencheck.py の A と同じ)
    #[test]
    fn keeps_the_solution_set() {
        let mut s = 7u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut gone, mut big) = (0, 0, 0);
        for _ in 0..3000 {
            let (k, p1, p2, q) = (3 + rnd(3) as usize, 1 + rnd(3) as usize, 1 + rnd(3) as usize, 2 + rnd(2) as usize);
            let (n, t, cut) = (k + p1 + p2 + q, 3 + rnd(4) as i64, 1 + rnd(k as u64 - 1) as usize);
            let mut rows: Vec<(BTreeMap<usize, f64>, f64, f64)> = vec![((0..k).map(|j| (j, 1.0)).collect(), if rnd(2) == 0 { 1.0 } else { -INF }, 1.0)];
            for (a, b) in [(0..cut, k..k + p1), (cut..k, k + p1..k + p1 + p2)] {
                let (v, ineq) = (if rnd(2) == 0 { 1.0 } else { -1.0 }, rnd(5) == 0);
                rows.push((b.map(|j| (j, v)).chain(a.map(|j| (j, -v))).collect(), if ineq && v > 0.0 { -INF } else { 0.0 }, if ineq && v < 0.0 { INF } else { 0.0 }));
            }
            rows.push(((k..n).map(|j| (j, if j < n - q { 1.0 } else { -1.0 })).collect(), 0.0, 0.0));
            let sc = [1.0, 1.0, 2.0, -1.0][rnd(4) as usize];
            for j in k..n {
                if rnd(10) == 0 {
                    continue;
                }
                let (a, slack) = (rnd(t as u64 + 1) as f64, if rnd(2) == 0 { rnd(3) as f64 } else { 0.0 });
                if j < n - q {
                    // f ≥ a − M (1 − x)
                    let m = a + slack;
                    let (l, u) = (sc * (a - m), INF);
                    rows.push((BTreeMap::from([(n, sc), (j, -sc * m)]), if sc > 0.0 { l } else { -INF }, if sc > 0.0 { u } else { l }));
                } else {
                    let m = t as f64 - a + slack;
                    rows.push((BTreeMap::from([(n, 1.0), (j, m)]), -INF, a + m));
                }
            }
            for _ in 0..rnd(3) {
                let c: BTreeMap<usize, f64> = (0..3).map(|_| (rnd(n as u64 + 1) as usize, rnd(5) as f64 - 2.0)).filter(|e| e.1 != 0.0).collect();
                if c.len() > 1 {
                    rows.push((c, -INF, rnd(4) as f64));
                }
            }
            for i in (1..rows.len()).rev() {
                rows.swap(i, rnd(i as u64 + 1) as usize);
            }
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = rows.into_iter().map(|r| (r.0.into_iter().filter(|e| e.1 != 0.0).collect(), r.1, r.2)).collect();
            let p = MipProblem::from_rows(
                vec![0.0; n + 1], (0..=n).map(|j| if j < n { 1.0 } else { t as f64 }).collect(), vec![0.0; n + 1], 0.0, 1.0, vec![true; n + 1],
                rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect(),
            );
            let Some(Edit { dead, add, .. }) = run(&p) else { continue };
            hit += 1;
            gone += usize::from(dead.iter().any(|d| *d));
            big += usize::from(add.iter().any(|r| r.0.iter().all(|t| t.0 < n)));
            let new: Vec<_> = rows.iter().zip(&dead).filter(|t| !t.1).map(|t| t.0.clone()).chain(add).collect();
            for code in 0..1usize << n {
                for f in 0..=t {
                    let v = |j: usize| if j < n { (code >> j & 1) as f64 } else { f as f64 };
                    let ok = |rs: &[(Vec<(usize, f64)>, f64, f64)]| rs.iter().all(|r| { let s: f64 = r.0.iter().map(|&(j, a)| a * v(j)).sum(); s >= r.1 - 1e-7 && s <= r.2 + 1e-7 });
                    assert_eq!(ok(&rows), ok(&new), "{rows:?} -> {new:?} {code:b} {f}");
                }
            }
        }
        assert!(hit > 1000 && gone > 1000 && big > 500, "{hit} {gone} {big}");
    }
}
