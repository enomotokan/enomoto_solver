//! 手 `l`: 一本の線に並んだ点 (期) の流れを、道の列で書く (材料は analysis/formup_a_20270102 の 2 節、証明は analysis/formsrc_20270102)。
//!
//! 線は等式の行 `供給 x_t + 前からの s_{t-1} + 後からの b_t − s_t − b_{t-1} = d_t ≥ 0` の並びで、どの枝も「0-1 の文字が 0 なら 0、1 なら
//! 実質上限なし」(上限が流れうる最大の量以上) であること、隣りあう点の行きと帰りの費用の和が負でないことを確かめる。文字を決めると残りは
//! 供給の枝が 1 つの源から出る上限なしの流れなので、端の最適解では流れのある枝が木になり、供給のある期 t が、交わらない区間 [u, r] ∋ t の需要を
//! 全部まかなう。これを節点 U_u (需要 u から先が残る)・T_t (期 t が供給する) の道 U_0 → … → U_n にする:
//! ψ(u,t) は期 t が u..t−1 を、φ(t,r) は期 t が t..r をまかなう枝。需要 0 の期は費用 0 で飛ばせる。
//! 文字は元の列のまま残す (`Σ_r φ(t,r) ≤ 文字`、区間が通る枝ごとに `Σ ≤ 文字`) ので、文字の列がほかの行に出てもよい。
//! 文字を 0-1 に決めれば残りは道の多面体なので、足す列は連続でよい。費用は道の列へ移し、元の連続の列だけの行 (線の行と可変上限の行) は外す。
//! 行のなくなった連続の列の値は、解の文字の値から一番安い道を引いて戻す ([`Paths::fill`])。
use super::super::problem::MipProblem;
use super::{Budget, Edit};
use crate::fixhash::HashMap;
use crate::presolve::rowerr;

/// 文字 (列, 1 − 列か)
type Lit = (usize, bool);

/// 1 本の枝: 列、流れ 1 あたりの列の値、流れ 1 あたりの費用、文字
#[derive(Clone, Debug)]
struct Arc {
    col: usize,
    per: f64,
    cost: f64,
    cap: f64,
    lit: Option<Lit>,
    /// 可変上限の行
    row: Option<usize>,
}

/// 道の枝 (先の点・後の点・費用)。ψ は (u, t)、φ は (t, r)、飛ばす枝は (u, u)
#[derive(Clone, Copy, Debug, PartialEq)]
enum Step {
    Psi(usize, usize),
    Phi(usize, usize),
    Skip(usize),
}

struct Line {
    d: Vec<f64>,
    sup: Vec<Option<Arc>>,
    fwd: Vec<Option<Arc>>,
    bwd: Vec<Option<Arc>>,
    steps: Vec<(Step, f64)>,
    /// 足す列の始まり
    at: usize,
}

/// 足す列の値の写しと、費用の移し替え
#[derive(Default)]
pub(crate) struct Paths {
    lines: Vec<Line>,
}

impl Paths {
    /// 足す列の費用 (列の順)
    pub(super) fn costs(&self) -> impl Iterator<Item = f64> + '_ {
        self.lines.iter().flat_map(|l| l.steps.iter().map(|s| s.1))
    }

    /// 費用を 0 にする元の列
    pub(super) fn moved(&self) -> impl Iterator<Item = usize> + '_ {
        self.lines.iter().flat_map(|l| l.sup.iter().chain(&l.fwd).chain(&l.bwd).flatten().map(|a| a.col))
    }

    /// 点 `x` (元の列、または足した列も含む) の連続の列と足した列を、文字の値で使える一番安い道の値に直す
    pub(crate) fn fill(&self, x: &mut Vec<f64>) {
        for l in &self.lines {
            l.fill(x);
        }
    }
}

impl Line {
    fn fill(&self, x: &mut Vec<f64>) {
        let n = self.d.len();
        let on = |a: &Option<Arc>| a.as_ref().is_some_and(|a| a.lit.is_none_or(|(j, neg)| (x[j] > 0.5) != neg));
        let (sup, fwd, bwd): (Vec<bool>, Vec<bool>, Vec<bool>) = (self.sup.iter().map(on).collect(), self.fwd.iter().map(on).collect(), self.bwd.iter().map(on).collect());
        // 節点 U_u = u、T_t = n+1+t。点の順 U_0, T_0, U_1, … で枝は後ろへだけ進むが、ψ は U_u → T_t、φ は T_t → U_{r+1}
        let mut best = vec![(f64::INFINITY, usize::MAX); 2 * n + 1];
        best[0].0 = 0.0;
        let mut out: Vec<Vec<usize>> = vec![Vec::new(); 2 * n + 1];
        let ends = |s: Step| match s {
            Step::Psi(u, t) => (u, n + 1 + t),
            Step::Phi(t, r) => (n + 1 + t, r + 1),
            Step::Skip(u) => (u, u + 1),
        };
        for (k, &(s, _)) in self.steps.iter().enumerate() {
            let open = match s {
                Step::Psi(u, t) => sup[t] && bwd[u..t].iter().all(|b| *b),
                Step::Phi(t, r) => sup[t] && fwd[t..r].iter().all(|b| *b),
                Step::Skip(_) => true,
            };
            if open {
                out[ends(s).0].push(k);
            }
        }
        for v in 0..n {
            for a in [v, n + 1 + v] {
                for &k in &out[a] {
                    let (z, b) = (best[a].0 + self.steps[k].1, ends(self.steps[k].0).1);
                    if z < best[b].0 {
                        best[b] = (z, k);
                    }
                }
            }
        }
        let base = self.at;
        x.resize(x.len().max(base + self.steps.len()), 0.0);
        x[base..base + self.steps.len()].fill(0.0);
        if !best[n].0.is_finite() {
            return;
        }
        let mut make = vec![0.0; n];
        let (mut f, mut b) = (vec![0.0; n], vec![0.0; n]);
        let mut v = n;
        let mut taken = Vec::new();
        while v != 0 {
            let k = best[v].1;
            taken.push(k);
            match self.steps[k].0 {
                Step::Psi(u, t) => {
                    let mut q = 0.0;
                    for e in u..t {
                        q += self.d[e];
                        b[e] = q;
                    }
                    make[t] += q;
                }
                Step::Phi(t, r) => {
                    let mut q = 0.0;
                    for e in (t..r).rev() {
                        q += self.d[e + 1];
                        f[e] = q;
                    }
                    make[t] += q + self.d[t];
                }
                Step::Skip(_) => {}
            }
            v = ends(self.steps[k].0).0;
        }
        for (arcs, q) in [(&self.sup, &make), (&self.fwd, &f), (&self.bwd, &b)] {
            for (a, q) in arcs.iter().zip(q) {
                if let Some(a) = a {
                    x[a.col] = q * a.per;
                }
            }
        }
        for k in taken {
            x[base + k] = 1.0;
        }
    }
}

/// 列 j (連続、下限 0) の、線の行のほかの行: なければ (上限, なし)、`値 ≤ M·文字` の 1 行だけなら (min(上限, M), (文字, 行))、ほかは `None`
fn bound_of(p: &MipProblem, j: usize, bal: &[bool]) -> Option<(f64, Option<(Lit, usize)>)> {
    let mut r = p.cols[j].iter().filter(|t| !bal[t.0]);
    let Some(&(i, a)) = r.next() else { return Some((p.col_up[j], None)) };
    if r.next().is_some() || p.rows[i].len() != 2 || rowerr::logic(&p.rows[i]) != 0.0 {
        return None;
    }
    let &(y, c) = p.rows[i].iter().find(|t| t.0 != j)?;
    if !p.is_int[y] || p.col_lo[y] != 0.0 || p.col_up[y] != 1.0 {
        return None;
    }
    // a·x + c·y ≤ b に向きをそろえる (逆側は無限でなければならない)
    let (b, c, a) = if a > 0.0 { (p.row_up[i], c, a) } else { (-p.row_lo[i], -c, -a) };
    let other = if p.rows[i].iter().any(|t| t.0 == j && t.1 > 0.0) { p.row_lo[i] } else { -p.row_up[i] };
    if other.is_finite() || !b.is_finite() {
        return None;
    }
    let (at0, at1) = (b / a, (b - c) / a);
    if at0 == 0.0 && at1 > 0.0 {
        Some((at1.min(p.col_up[j]), Some(((y, false), i))))
    } else if at1 == 0.0 && at0 > 0.0 {
        Some((at0.min(p.col_up[j]), Some(((y, true), i))))
    } else {
        None
    }
}

/// 文字を 1 つずつ真にしていき、どれかの行が文字の値だけで破れるかを見る
struct Joint<'a> {
    p: &'a MipProblem,
    act: HashMap<usize, (f64, f64)>,
    on: Vec<usize>,
}

impl Joint<'_> {
    fn clear(&mut self) {
        self.act.clear();
        self.on.clear();
    }

    /// 文字を真にする。どの行もまだ満たせれば真
    fn push(&mut self, l: Option<Lit>, bud: &mut Budget) -> bool {
        let Some((j, neg)) = l else { return true };
        if self.on.contains(&j) {
            return true;
        }
        self.on.push(j);
        let p = self.p;
        p.cols[j].iter().all(|&(i, a)| {
            bud.spend(1);
            let e = self.act.entry(i).or_insert_with(|| {
                p.rows[i].iter().fold((0.0, 0.0), |(l, u), &(k, v)| {
                    let (s, t) = (v * p.col_lo[k], v * p.col_up[k]);
                    (l + s.min(t), u + s.max(t))
                })
            });
            let v = if neg { 0.0 } else { a };
            e.0 += v - a.min(0.0);
            e.1 += v - a.max(0.0);
            let tol = 1e-6 * (1.0 + p.row_up[i].abs().min(p.row_lo[i].abs())) + rowerr::logic(&p.rows[i]);
            !(e.0 > p.row_up[i] + tol || e.1 < p.row_lo[i] - tol)
        })
    }
}

/// 行の並び `v` (線の順) を読む。条件を外れたら `None`
fn read(p: &MipProblem, v: &[usize], bal: &[bool]) -> Option<Line> {
    let n = v.len();
    let pos: HashMap<usize, usize> = v.iter().enumerate().map(|(k, &i)| (i, k)).collect();
    // 行の倍率: 隣の点と分け合う列の係数が +1 と −1 になるように決める
    let mut w = vec![0.0; n];
    w[0] = 1.0;
    for k in 1..n {
        let (j, a, b) = p.rows[v[k]].iter().find_map(|&(j, b)| p.cols[j].iter().find(|t| t.0 == v[k - 1]).map(|t| (j, t.1, b)))?;
        w[k] = -w[k - 1] * a / b;
        if !w[k].is_finite() || w[k] == 0.0 || p.is_int[j] {
            return None;
        }
    }
    let tot: f64 = (0..n).map(|k| w[k] * p.row_up[v[k]]).sum();
    if tot < 0.0 {
        w.iter_mut().for_each(|t| *t = -*t);
    }
    let d: Vec<f64> = (0..n).map(|k| w[k] * p.row_up[v[k]] + 0.0).collect();
    if d.iter().any(|&t| t < 0.0) || tot == 0.0 {
        return None;
    }
    let (mut sup, mut fwd, mut bwd): (Vec<Option<Arc>>, Vec<Option<Arc>>, Vec<Option<Arc>>) = (vec![None; n], vec![None; n], vec![None; n]);
    for k in 0..n {
        for &(j, a) in &p.rows[v[k]] {
            let g = a * w[k];
            let mut ends = p.cols[j].iter().filter(|t| bal[t.0]);
            let (e0, e1) = (ends.next()?, ends.next());
            if ends.next().is_some() {
                return None;
            }
            let slot = match e1 {
                None if g > 0.0 => &mut sup[k],
                None => return None,
                Some(e1) => {
                    let o = if e0.0 == v[k] { e1 } else { e0 };
                    let q = *pos.get(&o.0)?;
                    if (o.1 * w[q] + g).abs() > 1e-12 * g.abs() {
                        return None;
                    }
                    if q < k {
                        continue;
                    }
                    if g < 0.0 { &mut fwd[k] } else { &mut bwd[k] }
                }
            };
            let (cap, lit) = bound_of(p, j, bal)?;
            if p.col_lo[j] != 0.0 || slot.is_some() {
                return None;
            }
            let g = g.abs();
            *slot = Some(Arc { col: j, per: 1.0 / g, cost: p.cost[j] / g, cap: cap * g, lit: lit.map(|t| t.0), row: lit.map(|t| t.1) });
        }
    }
    // 流れうる最大の量: 期 t の供給は行き来できる範囲の需要の和、行きの枝は先の、帰りの枝は手前の、つながった範囲の需要の和
    let (mut ahead, mut behind) = (vec![0.0; n + 1], vec![0.0; n + 1]);
    for k in (0..n.saturating_sub(1)).rev() {
        ahead[k] = if fwd[k].is_some() { d[k + 1] + ahead[k + 1] } else { 0.0 };
    }
    for k in 1..n {
        behind[k] = if bwd[k - 1].is_some() { d[k - 1] + behind[k - 1] } else { 0.0 };
    }
    let wide = |a: &Option<Arc>, q: f64| a.as_ref().is_none_or(|a| a.cap >= q * (1.0 - 1e-9));
    for k in 0..n {
        let round = k + 1 < n && fwd[k].is_some() && bwd[k].is_some();
        if !wide(&sup[k], behind[k] + d[k] + ahead[k]) || !wide(&fwd[k], ahead[k]) || (k + 1 < n && !wide(&bwd[k], behind[k + 1])) {
            return None;
        }
        if round && fwd[k].as_ref().unwrap().cost + bwd[k].as_ref().unwrap().cost < 0.0 {
            return None;
        }
    }
    // 強まるのは、供給に文字が付いている線だけ
    sup.iter().flatten().any(|a| a.lit.is_some()).then_some(Line { d, sup, fwd, bwd, steps: Vec::new(), at: 0 })
}

/// 道の枝を並べ、線の行を足す
fn expand(p: &MipProblem, l: &mut Line, at: usize, e: &mut Edit, bud: &mut Budget) {
    let n = l.d.len();
    let mut jt = Joint { p, act: HashMap::default(), on: Vec::new() };
    let (mut u_row, mut t_row, mut y_row): (Vec<Vec<(usize, f64)>>, Vec<Vec<(usize, f64)>>, Vec<Vec<(usize, f64)>>) = (vec![Vec::new(); n], vec![Vec::new(); n], vec![Vec::new(); n]);
    let (mut f_row, mut b_row) = (y_row.clone(), y_row.clone());
    l.at = at;
    for t in 0..n {
        if l.d[t] == 0.0 {
            let j = at + l.steps.len();
            l.steps.push((Step::Skip(t), 0.0));
            u_row[t].push((j, 1.0));
            if t + 1 < n {
                u_row[t + 1].push((j, -1.0));
            }
        }
        let Some(s) = l.sup[t].clone() else { continue };
        // ψ(u, t): u を t から下げていく。費用は帰りの枝 v ごとに (u..v の需要) × 費用
        jt.clear();
        if !jt.push(s.lit, bud) {
            continue;
        }
        let (mut q, mut c, mut per) = (0.0, 0.0, 0.0);
        for u in (0..=t).rev() {
            if u < t {
                let Some(b) = &l.bwd[u] else { break };
                if !jt.push(b.lit, bud) {
                    break;
                }
                per += b.cost;
                q += l.d[u];
                c += l.d[u] * per;
            }
            let j = at + l.steps.len();
            l.steps.push((Step::Psi(u, t), c + s.cost * q));
            u_row[u].push((j, 1.0));
            t_row[t].push((j, 1.0));
            (u..t).filter(|&v| l.bwd[v].as_ref().unwrap().lit.is_some()).for_each(|v| b_row[v].push((j, 1.0)));
        }
        jt.clear();
        jt.push(s.lit, bud);
        let (mut q, mut c, mut per) = (0.0, 0.0, 0.0);
        for r in t..n {
            if r > t {
                let Some(f) = &l.fwd[r - 1] else { break };
                if !jt.push(f.lit, bud) {
                    break;
                }
                per += f.cost;
            }
            q += l.d[r];
            c += l.d[r] * per;
            let j = at + l.steps.len();
            l.steps.push((Step::Phi(t, r), c + s.cost * q));
            t_row[t].push((j, -1.0));
            if r + 1 < n {
                u_row[r + 1].push((j, -1.0));
            }
            y_row[t].push((j, 1.0));
            (t..r).filter(|&v| l.fwd[v].as_ref().unwrap().lit.is_some()).for_each(|v| f_row[v].push((j, 1.0)));
        }
    }
    let mut push = |mut r: Vec<(usize, f64)>, lo: f64, up: f64| {
        r.sort_unstable_by_key(|t| t.0);
        e.add.push((r, lo, up));
    };
    for (u, r) in u_row.into_iter().enumerate() {
        if u == 0 || !r.is_empty() {
            let b = f64::from(u8::from(u == 0));
            push(r, b, b);
        }
    }
    for r in t_row.into_iter().filter(|r| !r.is_empty()) {
        push(r, 0.0, 0.0);
    }
    for (arcs, rows) in [(&l.sup, y_row), (&l.fwd, f_row), (&l.bwd, b_row)] {
        for (a, mut r) in arcs.iter().zip(rows) {
            if let (false, Some((j, neg))) = (r.is_empty(), a.as_ref().and_then(|a| a.lit)) {
                r.push((j, if neg { 1.0 } else { -1.0 }));
                push(r, f64::NEG_INFINITY, f64::from(u8::from(neg)));
            }
        }
    }
}

pub(super) fn run(p: &MipProblem) -> Option<Edit> {
    let bal: Vec<bool> = (0..p.m).map(|i| p.row_lo[i] == p.row_up[i] && !p.rows[i].is_empty() && p.rows[i].iter().all(|t| !p.is_int[t.0]) && rowerr::logic(&p.rows[i]) == 0.0).collect();
    // 隣の点 (分け合う列がある線の行)。3 つ以上なら線ではない
    let near = |i: usize| {
        let mut v: Vec<usize> = p.rows[i].iter().flat_map(|t| p.cols[t.0].iter().map(|u| u.0).filter(|&k| k != i && bal[k])).collect();
        v.sort_unstable();
        v.dedup();
        v
    };
    let mut bud = Budget::new(p.nnz);
    let mut seen = vec![false; p.m];
    let mut e = Edit { dead: vec![false; p.m], ..Default::default() };
    let mut at = p.n;
    for s in (0..p.m).filter(|&i| bal[i]) {
        if seen[s] || !bud.spend(p.rows[s].iter().map(|t| p.cols[t.0].len()).sum()) {
            continue;
        }
        // 端の点から始める
        let nb = near(s);
        if nb.len() != 1 {
            continue;
        }
        let mut v = vec![s];
        let (mut prev, mut next) = (s, nb[0]);
        let ok = loop {
            v.push(next);
            let nb = near(next);
            match nb.len() {
                1 => break true,
                2 => (prev, next) = (next, if nb[0] == prev { nb[1] } else { nb[0] }),
                _ => break false,
            }
        };
        v.iter().for_each(|&i| seen[i] = true);
        let Some(mut l) = ok.then(|| read(p, &v, &bal)).flatten() else { continue };
        bud.found();
        expand(p, &mut l, at, &mut e, &mut bud);
        v.iter().copied().chain(l.sup.iter().chain(&l.fwd).chain(&l.bwd).flatten().filter_map(|a| a.row)).for_each(|i| e.dead[i] = true);
        at += l.steps.len();
        e.paths.lines.push(l);
    }
    (!e.paths.lines.is_empty()).then_some(e)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 乱数の小さい線: 文字の値を全部試し、需要ごとの一番安い供給の道 (上限なしの流れの最適値) と、足した列の点の値・行の破れを比べる
    #[test]
    fn paths_keep_the_best_flow() {
        let mut s = 11u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut pts, mut dead) = (0, 0, 0);
        for _ in 0..1500 {
            let n = 2 + rnd(4) as usize;
            let d: Vec<f64> = (0..n).map(|_| rnd(5) as f64).collect();
            let big = d.iter().sum::<f64>() + rnd(3) as f64;
            let (mut lo, mut up, mut cost, mut int) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = d.iter().map(|&d| (Vec::new(), d, d)).collect();
            // 枝 (列, 費用, 文字)。列の倍率は乱数
            type A = Option<(usize, f64, Option<Lit>)>;
            let mut arc = |ends: &[(usize, f64)], c: f64, rows: &mut Vec<(Vec<(usize, f64)>, f64, f64)>, k: u64, r: &mut dyn FnMut(u64) -> u64| -> A {
                if k == 0 {
                    return None;
                }
                let g = [1.0, 2.0, 0.5][r(3) as usize];
                let j = lo.len();
                (lo.push(0.0), up.push(f64::INFINITY), cost.push(c * g), int.push(false));
                ends.iter().for_each(|&(i, a)| rows[i].0.push((j, a * g)));
                let lit = (k > 1).then(|| {
                    let neg = r(4) == 0;
                    (lo.push(0.0), up.push(1.0), cost.push(0.0), int.push(true));
                    rows.push(if neg { (vec![(j, g), (j + 1, big)], f64::NEG_INFINITY, big) } else { (vec![(j, -g), (j + 1, big)], 0.0, f64::INFINITY) });
                    (j + 1, neg)
                });
                Some((j, c, lit))
            };
            let (mut sup, mut f, mut b): (Vec<A>, Vec<A>, Vec<A>) = (Vec::new(), Vec::new(), Vec::new());
            for t in 0..n {
                let (c, k) = (rnd(5) as f64 - 1.0, rnd(5));
                sup.push(arc(&[(t, 1.0)], c, &mut rows, k, &mut rnd));
                if t + 1 < n {
                    let (c, k) = (rnd(4) as f64, 1 + rnd(2));
                    f.push(arc(&[(t, -1.0), (t + 1, 1.0)], c, &mut rows, k, &mut rnd));
                    let (c, k) = (rnd(4) as f64 - c.min(1.0), rnd(3));
                    b.push(arc(&[(t, 1.0), (t + 1, -1.0)], c, &mut rows, k, &mut rnd));
                }
            }
            let nn = lo.len();
            let lits: Vec<usize> = (0..nn).filter(|&j| int[j]).collect();
            if lits.len() > 10 {
                continue;
            }
            // 文字どうしの行 (高々 k 個)
            let lim = rnd(3) as f64 + 1.0;
            if lits.len() > 2 && rnd(2) == 0 {
                rows.push((lits.iter().map(|&j| (j, 1.0)).collect(), f64::NEG_INFINITY, lim));
            }
            // 行の向きと倍率を乱す
            for r in rows.iter_mut() {
                let m = [1.0, -1.0, 2.0][rnd(3) as usize];
                r.0.iter_mut().for_each(|t| t.1 *= m);
                (r.1, r.2) = if m > 0.0 { (r.1 * m, r.2 * m) } else { (r.2 * m, r.1 * m) };
            }
            let p = MipProblem::from_rows(lo, up, cost, 0.0, 1.0, int, rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(e) = run(&p) else { continue };
            hit += 1;
            let add = e.add.clone();
            let paths = e.paths.lines.iter().map(|l| Line { d: l.d.clone(), sup: l.sup.clone(), fwd: l.fwd.clone(), bwd: l.bwd.clone(), steps: l.steps.clone(), at: l.at }).collect();
            let paths = Paths { lines: paths };
            let (q, _) = super::super::rebuild(&p, e);
            for code in 0..1usize << lits.len() {
                let mut x = vec![0.0; nn];
                lits.iter().enumerate().for_each(|(k, &j)| x[j] = (code >> k & 1) as f64);
                let open = |a: &A| a.as_ref().filter(|a| a.2.is_none_or(|(j, neg)| (x[j] > 0.5) != neg)).map(|a| a.1);
                if rows.iter().any(|r| r.0.iter().all(|t| lits.contains(&t.0)) && { let t: f64 = r.0.iter().map(|&(j, a)| a * x[j]).sum(); t > r.2 || t < r.1 }) {
                    continue;
                }
                let mut best = 0.0;
                for (r, &dr) in d.iter().enumerate().filter(|t| *t.1 > 0.0) {
                    let one = |t: usize| -> Option<f64> {
                        let mut c = open(&sup[t])?;
                        for v in t..r {
                            c += open(&f[v])?;
                        }
                        for v in r..t {
                            c += open(&b[v])?;
                        }
                        Some(c)
                    };
                    best += dr * (0..n).filter_map(one).fold(f64::INFINITY, f64::min);
                }
                paths.fill(&mut x);
                assert_eq!(x.len(), q.n);
                if best.is_finite() {
                    let zq: f64 = q.objective(&x);
                    assert!((zq - best).abs() < 1e-9 && (p.objective(&x[..nn]) - best).abs() < 1e-9, "{rows:?} {code:b}: {best} {zq} {}", p.objective(&x[..nn]));
                    for r in rows.iter().chain(&add) {
                        let t: f64 = r.0.iter().map(|&(j, a)| a * x[j]).sum();
                        assert!(t <= r.2 + 1e-9 && t >= r.1 - 1e-9, "{rows:?} {code:b} {r:?} {t}");
                    }
                    pts += 1;
                } else {
                    assert!(x[nn..].iter().all(|v| *v == 0.0), "{rows:?} {code:b}");
                    dead += 1;
                }
            }
        }
        assert!(hit > 300 && pts > 1000 && dead > 300, "{hit} {pts} {dead}");
    }
}
