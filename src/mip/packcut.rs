//! 診断 `ENOMOTO_MIP_PACKCUT_LOG=<文字>` (既定は切で、付けなければ道筋は変わらない。analysis/binpackcut_20261229、HEAD5 の依頼 2026-12-29):
//! 箱詰め型の構造 (品物の行 Σ_j x_ij = 1 と箱の行 Σ_i w_i x_ij ≤ C_j y_j) に特有の有効不等式を数え、根の下界の伸びを測る。
//!
//! - `D` 検出だけ。外側の最初の根の LP の前で数えて、プロセスを終える
//! - `1` 外側の最初の根のカットのループが終わった所で、破れた式を足して LP を解き直し、木に入らずに終える
//! - `b` 根のカットのループの前に同じことをして、効いている行をカットとして残し、ループへ進む (ループの後で終える)
//! - 式の族: `m` 箱の行から今の `generate_cuts` (対照)、`d` 双対実行可能関数 (DFF)、`k` 箱 1 つの凸包の厳密分離、`g` 箱をまとめた丸め、`c` 今のクリーク
//! - `n` 数えるだけ (LP に足さない)
//!
//! ## DFF
//! f が DFF (Σ t_i ≤ 1 なら Σ f(t_i) ≤ 1) なら、Σ w_i x_i ≤ C の 0-1 解で Σ f(w_i/C) x_i ≤ 1。
//! 箱の行 Σ w_i x_i ≤ r + (C − r) y では Σ f(w_i/C) x_i ≤ f(r/C) + (1 − f(r/C)) y (f が超加法的なら y = 0・1 のそれぞれで成り立つ)。
//! 関数の式の出どころは analysis/binpackcut_20261229/README.md。重みと容量は整数に直してから比べる
//! (直せないときは重みを切り下げ・容量を切り上げるので、式は緩む側にずれる)。
//!
//! ## 箱をまとめた丸め
//! 箱の組 J の DFF の式を足し、品物の行 Σ_j x_ij = 1 を使うと Σ_{j∈J} y_j ≥ Σ_{i∈I} φ_i (1 − s_i)。ここで φ_i = min_{j∈J} f(w_ij/C_j)、
//! s_i = Σ_{j∉J} x_ij。L = Σ φ_i、f0 = L − ⌊L⌋ として MIR を取ると Σ_J y_j + Σ_I min(φ_i/f0, 1) s_i ≥ ⌈L⌉ (φ_i ≤ 1、f0 > 0)。
use super::cuts::{generate_cuts, CutVars};
use super::lp::{LpStatus, SolveLimits, VarStatus};
use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;
use crate::fixhash::HashMap;
use crate::simplex::mip_lp::TwoStageLp;
use std::time::{Duration, Instant};

pub(crate) fn log() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_PACKCUT_LOG").filter(|v| *v != "0" && *v != "off")
}
pub(crate) fn has(c: char) -> bool {
    log().is_some_and(|v| v.contains(c))
}

/// 箱の中の 1 列 (`comp` なら 1 − x を読む): 整数に直した重み、箱の中の組 (同じ品物の列は 1 つだけ選べる)、品物の番号 (なければ `u32::MAX`)
#[derive(Clone, Copy, Debug)]
struct It {
    col: u32,
    comp: bool,
    w: i64,
    grp: u32,
    item: u32,
}

/// 箱の行 Σ w x ≤ Σ_t C_t y_t + C_0 (1 − Σ_t y_t) (y_t は高々 1 つが 1)。開閉の列がなければ Σ w x ≤ C
#[derive(Clone, Debug)]
pub(crate) struct Bin {
    it: Vec<It>,
    /// 容量の段: (容量, 開閉の列)。列が `None` の段は「どれも開いていない」(ほかに段がなければいつも)
    st: Vec<(i64, Option<u32>)>,
    /// 段の容量の最大
    cap: i64,
    /// 品物でも開閉でもない列を境界で右辺へ移して容量を緩めたか
    relaxed: bool,
    /// 重みをそのまま整数にできたか
    exact: bool,
    /// 元の行 (≤ の向き)
    row: Vec<(usize, f64)>,
    rhs: f64,
}

impl Bin {
    /// 段 t の「いま選ばれている量」(Σ_t λ_t = 1)
    fn lam(&self, t: usize, z: &[f64]) -> f64 {
        match self.st[t].1 {
            Some(y) => z[y as usize],
            None => 1.0 - self.st.iter().filter_map(|s| s.1).map(|y| z[y as usize]).sum::<f64>(),
        }
    }
    fn has_y(&self) -> bool {
        self.st.iter().any(|s| s.1.is_some())
    }
    /// 閉じた箱には何も入らないか (y がなければ偽)
    fn opens(&self) -> bool {
        self.has_y() && self.st.iter().all(|s| s.1.is_some() || s.0 == 0)
    }
}

#[derive(Default)]
pub(crate) struct Pack {
    /// 品物の行の数と、使った品物の行 (列, 補変数か)
    n_part: usize,
    items: Vec<Vec<(u32, bool)>>,
    bins: Vec<Bin>,
    /// 重みが全部同じ・容量が効かない・入る品物が 1 種類だけで数えなかった行
    n_card: usize,
    n_loose: usize,
    n_one: usize,
}

fn lit(x: &[f64], c: u32, comp: bool) -> f64 {
    if comp { 1.0 - x[c as usize] } else { x[c as usize] }
}

/// 行の形だけで品物の行と箱の行を見つける。`excl` は 2 つの 0-1 列が同時に 1 にならないか
fn detect(p: &MipProblem, lo: &[f64], up: &[f64], excl: &dyn Fn(usize, usize) -> bool) -> Pack {
    let fixed = |j: usize| lo[j] == up[j];
    let bin = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    let mut out = Pack::default();
    let mut parts: Vec<Vec<(u32, bool)>> = Vec::new();
    for i in 0..p.m {
        if p.row_lo[i] != p.row_up[i] {
            continue;
        }
        let mut b = p.row_up[i];
        let mut v = Vec::new();
        let mut ok = true;
        for &(j, a) in &p.rows[i] {
            if a == 0.0 {
                continue;
            }
            if fixed(j) {
                b -= a * lo[j];
            } else if bin(j) && a.abs() == 1.0 {
                v.push((j as u32, a < 0.0));
                b += f64::from(u8::from(a < 0.0));
            } else {
                ok = false;
                break;
            }
        }
        if ok && v.len() >= 2 && (b - 1.0).abs() <= 1e-9 {
            parts.push(v);
        }
    }
    out.n_part = parts.len();
    // 列 → 入っている品物の行 (番号, 補変数か)
    let mut inp: Vec<Vec<(u32, bool)>> = vec![Vec::new(); p.n];
    for (k, v) in parts.iter().enumerate() {
        for t in v {
            inp[t.0 as usize].push((k as u32, t.1));
        }
    }
    for i in 0..p.m {
        for (sg, r0) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !r0.is_finite() {
                continue;
            }
            // Σ w (文字) − Σ d y ≤ r。負の 0-1 列は、どの 2 つも同時に 1 にならなければ開閉の列、そうでなければ品物の行に補変数で入るものは品物 (1 − x)
            let ncol: Vec<usize> = p.rows[i].iter().filter(|t| sg * t.1 < 0.0 && !fixed(t.0) && bin(t.0)).map(|t| t.0).collect();
            let as_y = ncol.len() <= 200 && (0..ncol.len()).all(|a| (0..a).all(|b| excl(ncol[a], ncol[b])));
            let (mut r, mut its, mut neg, mut relaxed, mut ok) = (r0, Vec::new(), Vec::new(), false, true);
            for &(j, a0) in &p.rows[i] {
                let a = sg * a0;
                if a == 0.0 {
                    continue;
                }
                if fixed(j) {
                    r -= a * lo[j];
                } else if bin(j) {
                    if a > 0.0 {
                        its.push((j as u32, false, a));
                    } else if !as_y && inp[j].iter().any(|t| t.1) {
                        // a x = a − a (1 − x)
                        r -= a;
                        its.push((j as u32, true, -a));
                    } else {
                        neg.push((j, -a));
                    }
                } else {
                    let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                    if !m.is_finite() {
                        ok = false;
                        break;
                    }
                    r -= m;
                    relaxed = true;
                }
            }
            let in_part = |t: &(u32, bool, f64)| inp[t.0 as usize].iter().any(|q| q.1 == t.1);
            if !ok || its.iter().filter(|t| in_part(t)).count() < 2 {
                continue;
            }
            let mut st: Vec<(f64, Option<u32>)> = Vec::new();
            if as_y {
                st.extend(neg.iter().map(|&(y, d)| (r + d, Some(y as u32))));
                st.push((r, None));
            } else {
                st.push((r + neg.iter().map(|t| t.1).sum::<f64>(), None));
                relaxed = true;
            }
            let open = st.iter().map(|s| s.0).fold(f64::NEG_INFINITY, f64::max);
            if open <= 0.0 {
                continue;
            }
            // 整数に直す
            let v: Vec<f64> = its.iter().map(|t| t.2).chain(st.iter().map(|s| s.0).filter(|&c| c != 0.0)).collect();
            let big = v.iter().fold(0.0f64, |a, &b| a.max(b.abs()));
            let (s, exact) = match super::cuts::int_scalar(&v) {
                Some(s) if big * s < 1e12 => (s, true),
                _ => (1e9 / open, false),
            };
            let wi = |w: f64| if exact { (w * s).round() as i64 } else { (w * s).floor() as i64 };
            let ci = |c: f64| if exact || c == 0.0 { (c * s).round() as i64 } else { (c * s + 1e-3).ceil() as i64 };
            // 容量が負の段は選べない (落としてよい: その λ_t は 0)
            let st: Vec<(i64, Option<u32>)> = st.iter().map(|t| (ci(t.0), t.1)).filter(|t| t.0 >= 0 || t.1.is_some()).collect();
            let cap = st.iter().map(|t| t.0).max().unwrap_or(0);
            let mut it: Vec<It> = Vec::new();
            for t in &its {
                let w = wi(t.2);
                if w > 0 && w <= cap {
                    it.push(It { col: t.0, comp: t.1, w, grp: u32::MAX, item: u32::MAX });
                }
            }
            // 組分け: この箱の列を一番多く含む品物の行から順に、まだ組のない列を 1 つの組にする
            let mut mem: std::collections::BTreeMap<u32, Vec<u32>> = Default::default();
            for (k, t) in it.iter().enumerate() {
                for q in inp[t.col as usize].iter().filter(|q| q.1 == t.comp) {
                    mem.entry(q.0).or_default().push(k as u32);
                }
            }
            let mut heap: std::collections::BinaryHeap<(usize, std::cmp::Reverse<u32>)> = mem.iter().map(|(&k, v)| (v.len(), std::cmp::Reverse(k))).collect();
            let mut ng = 0u32;
            while let Some((c, std::cmp::Reverse(k))) = heap.pop() {
                let v: Vec<u32> = mem[&k].iter().copied().filter(|&q| it[q as usize].grp == u32::MAX).collect();
                if v.len() < c {
                    if !v.is_empty() {
                        heap.push((v.len(), std::cmp::Reverse(k)));
                    }
                    continue;
                }
                for q in v {
                    it[q as usize].grp = ng;
                }
                ng += 1;
            }
            let nitem = ng;
            for t in &mut it {
                if t.grp == u32::MAX {
                    t.grp = ng;
                    ng += 1;
                }
            }
            if nitem < 2 {
                out.n_one += 1;
                continue;
            }
            let mut mx = vec![0i64; ng as usize];
            for t in &it {
                mx[t.grp as usize] = mx[t.grp as usize].max(t.w);
            }
            let cmin = st.iter().filter(|t| t.1.is_some() || st.len() == 1).map(|t| t.0).filter(|&c| c > 0).min().unwrap_or(cap);
            if mx.iter().sum::<i64>() <= cmin {
                out.n_loose += 1;
                continue;
            }
            if it.iter().all(|t| t.w == it[0].w) {
                out.n_card += 1;
                continue;
            }
            out.bins.push(Bin { it, st, cap, relaxed, exact, row: p.rows[i].iter().map(|&(j, a)| (j, sg * a)).collect(), rhs: r0 });
        }
    }
    // 箱をまとめるときの品物: 箱の列の重ならない品物の行を、箱の列に入る回数の多い順に選ぶ (箱の列を 2 度数えないため)
    let mut hit = vec![0u32; p.n];
    for t in out.bins.iter().flat_map(|b| &b.it) {
        hit[t.col as usize] += 1;
    }
    let mut ord: Vec<(u64, usize)> = parts.iter().enumerate().map(|(k, v)| (v.iter().map(|t| u64::from(hit[t.0 as usize])).sum(), k)).filter(|t| t.0 > 0).collect();
    ord.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    let mut of: Vec<(u32, bool)> = vec![(u32::MAX, false); p.n];
    for (_, k) in ord {
        let v = &parts[k];
        if v.iter().any(|t| hit[t.0 as usize] > 0 && of[t.0 as usize].0 != u32::MAX) {
            continue;
        }
        for t in v {
            of[t.0 as usize] = (out.items.len() as u32, t.1);
        }
        out.items.push(v.clone());
    }
    for t in out.bins.iter_mut().flat_map(|b| &mut b.it) {
        let o = of[t.col as usize];
        if o.1 == t.comp {
            t.item = o.0;
        }
    }
    out
}

/// 目的の値を `cut` 以下に限ったときの列の上下限 (目的の行の活動量だけで締める)
fn cut_bounds(p: &MipProblem, lo: &mut [f64], up: &mut [f64], cut: f64) {
    let m: f64 = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| if p.cost[j] > 0.0 { p.cost[j] * lo[j] } else { p.cost[j] * up[j] }).sum();
    let sl = cut - p.offset - m + 1e-6 * (1.0 + cut.abs());
    if !sl.is_finite() {
        return;
    }
    for j in 0..p.n {
        let c = p.cost[j];
        let r = |v: f64, d: f64| if p.is_int[j] { if d > 0.0 { (v + 1e-6).floor() } else { (v - 1e-6).ceil() } } else { v };
        if c > 0.0 {
            up[j] = up[j].min(r(lo[j] + sl / c, 1.0));
        } else if c < 0.0 {
            lo[j] = lo[j].max(r(up[j] + sl / c, -1.0));
        }
    }
}

impl Pack {
    pub(crate) fn is_pack(&self) -> bool {
        self.bins.len() >= 2 && self.n_part >= 2
    }
    fn summary(&self) -> String {
        let nb = self.bins.len();
        let c = |f: &dyn Fn(&Bin) -> bool| self.bins.iter().filter(|b| f(b)).count();
        let mut seen = vec![false; self.items.len()];
        for t in self.bins.iter().flat_map(|b| &b.it) {
            if t.item != u32::MAX {
                seen[t.item as usize] = true;
            }
        }
        let len: usize = self.bins.iter().map(|b| b.it.len()).sum();
        let grp: usize = self.bins.iter().map(|b| b.it.iter().map(|t| t.grp as usize + 1).max().unwrap_or(0)).sum();
        let nw = |b: &Bin| {
            let mut w: Vec<i64> = b.it.iter().map(|t| t.w).collect();
            w.sort_unstable();
            w.dedup();
            w.len()
        };
        format!(
            "pack {} partrows {} items {} used {} bins {nb} y1 {} ymany {} strict {} relaxed {} exact {} avgcols {:.1} avgitems {:.1} maxweights {} card {} loose {} one {}",
            u8::from(self.is_pack()), self.n_part, self.items.len(), seen.iter().filter(|&&s| s).count(), c(&|b| b.st.len() == 2), c(&|b| b.st.len() > 2), c(&|b| !b.relaxed), c(&|b| b.relaxed), c(&|b| b.exact),
            len as f64 / nb.max(1) as f64, grp as f64 / nb.max(1) as f64, self.bins.iter().map(nw).max().unwrap_or(0), self.n_card, self.n_loose, self.n_one
        )
    }
}

// ---------------------------------------------------------------- DFF

/// DFF の種類とパラメータ (p/q は容量に対する割合)
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum Dff {
    /// そのまま
    Id,
    /// u^(k)
    U(i64),
    /// 小さい品 (< ε) を 0、大きい品 (> 1 − ε) を 1 に (L2 の形)
    Mt(i64, i64),
    /// φ^(ε)
    Phi(i64, i64),
    /// CCM (λ = p/q)
    Ccm(i64, i64),
}

impl Dff {
    /// f(1) に当たる値と、重み w を写す関数。使えないパラメータなら `None`
    pub(crate) fn top(self, c: i64) -> Option<i64> {
        match self {
            Dff::Id => Some(c),
            Dff::U(k) => (k >= 1).then(|| c.checked_mul(k)).flatten(),
            Dff::Mt(p, q) => (p > 0 && 2 * i128::from(p) <= i128::from(q)).then_some(c),
            Dff::Phi(p, q) => (p > 0 && 2 * i128::from(p) <= i128::from(q)).then(|| q / p),
            Dff::Ccm(p, q) => (p > 0 && 2 * i128::from(p) <= i128::from(q)).then(|| 2 * (q / p)),
        }
    }
    pub(crate) fn map(self, w: i64, c: i64) -> i64 {
        let (w_, c_) = (i128::from(w), i128::from(c));
        match self {
            Dff::Id => w,
            Dff::U(k) => {
                let t = i128::from(k + 1) * w_;
                if t % c_ == 0 { w * k } else { ((t / c_) * c_) as i64 }
            }
            Dff::Mt(p, q) => {
                let (p, q) = (i128::from(p), i128::from(q));
                if w_ * q < p * c_ { 0 } else if w_ * q > (q - p) * c_ { c } else { w }
            }
            Dff::Phi(p, q) => {
                let fl = q / p;
                let (p, q) = (i128::from(p), i128::from(q));
                if 2 * w_ > c_ { fl - ((c_ - w_) * q / (p * c_)) as i64 } else { i64::from(w_ * q >= p * c_) }
            }
            Dff::Ccm(p, q) => {
                let fl = q / p;
                let (p, q) = (i128::from(p), i128::from(q));
                if 2 * w_ > c_ { 2 * (fl - ((c_ - w_) * q / (p * c_)) as i64) } else if 2 * w_ == c_ { fl } else { 2 * (w_ * q / (p * c_)) as i64 }
            }
        }
    }
}

/// 試すパラメータ: 重みの境目 (w, w + 1, C − w, C − w + 1) と、その 1/m
pub(crate) fn params(ws: &[i64], c: i64, kmax: i64, mmax: i64) -> Vec<Dff> {
    let mut v = vec![Dff::Id];
    v.extend((1..=kmax).map(Dff::U));
    let mut eps: Vec<i64> = ws.iter().flat_map(|&w| [w, w + 1, c - w, c - w + 1]).filter(|&e| e > 0 && 2 * e <= c).collect();
    eps.sort_unstable();
    eps.dedup();
    v.extend(eps.iter().map(|&e| Dff::Mt(e, c)));
    let mut lam: Vec<(i64, i64)> = Vec::new();
    for &w in ws {
        for m in 1..=mmax {
            for e in [w, c - w] {
                if e > 0 && 2 * i128::from(e) <= i128::from(c) * i128::from(m) {
                    lam.push((e, c * m));
                }
            }
        }
    }
    lam.extend((2..=2 * mmax).map(|m| (1, m)));
    let g = |p: i64, q: i64| {
        let (mut a, mut b) = (p, q);
        while b != 0 {
            (a, b) = (b, a % b);
        }
        (p / a, q / a)
    };
    for l in &mut lam {
        *l = g(l.0, l.1);
    }
    lam.sort_unstable();
    lam.dedup();
    v.extend(lam.iter().map(|&(p, q)| Dff::Phi(p, q)));
    v.extend(lam.iter().map(|&(p, q)| Dff::Ccm(p, q)));
    v
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Fam {
    Mir,
    Dff,
    Knap,
    Agg,
    Clq,
}

#[derive(Clone, Debug)]
pub(crate) struct Cut {
    row: Vec<(usize, f64)>,
    rhs: f64,
    eff: f64,
    fam: Fam,
    /// 係数が全部 1 (クリークの形) か
    unit: bool,
    tag: &'static str,
}

fn finish(mut row: Vec<(usize, f64)>, rhs: f64, z: &[f64], fam: Fam, unit: bool, tag: &'static str) -> Option<Cut> {
    row.sort_unstable_by_key(|t| t.0);
    let mut o: Vec<(usize, f64)> = Vec::with_capacity(row.len());
    for (j, a) in row {
        match o.last_mut() {
            Some(l) if l.0 == j => l.1 += a,
            _ => o.push((j, a)),
        }
    }
    o.retain(|t| t.1.abs() > 1e-12);
    let nr = o.iter().map(|t| t.1 * t.1).sum::<f64>().sqrt();
    if nr == 0.0 {
        return None;
    }
    let eff = (o.iter().map(|&(j, a)| a * z[j]).sum::<f64>() - rhs) / nr;
    (eff > 1e-6).then_some(Cut { row: o, rhs, eff, fam, unit, tag })
}

/// Σ g_i (文字 i) ≤ Σ_t s_t λ_t を列の式に直す (s は段ごとの右辺)
fn bin_cut(b: &Bin, g: &[f64], s: &[f64], z: &[f64], fam: Fam, tag: &'static str) -> Option<Cut> {
    let s0 = b.st.iter().zip(s).find(|t| t.0 .1.is_none()).map_or(0.0, |t| *t.1);
    let mut rhs = s0;
    let mut row = Vec::new();
    let mut unit = s.iter().all(|&v| v == 0.0 || v == 1.0);
    for (t, &v) in b.it.iter().zip(g) {
        if v <= 0.0 {
            continue;
        }
        unit &= v == 1.0;
        if t.comp {
            row.push((t.col as usize, -v));
            rhs -= v;
        } else {
            row.push((t.col as usize, v));
        }
    }
    for (t, &v) in b.st.iter().zip(s) {
        if let Some(y) = t.1 {
            row.push((y as usize, s0 - v));
        }
    }
    finish(row, rhs, z, fam, unit, tag)
}

/// 箱 1 つの DFF の式で一番効くもの (種類ごとに 1 本。もう 1 段重ねた形も)
fn dff_cuts(b: &Bin, z: &[f64], out: &mut Vec<Cut>) {
    let xs: Vec<f64> = b.it.iter().map(|t| lit(z, t.col, t.comp)).collect();
    let sup: Vec<usize> = (0..b.it.len()).filter(|&i| xs[i] > 1e-9).collect();
    if sup.is_empty() {
        return;
    }
    let lam: Vec<f64> = (0..b.st.len()).map(|t| b.lam(t, z)).collect();
    // φ^(ε) は DFF だが超加法的でない (φ(ε) が 2 つで 1/2 を越える) ので、右辺に f(C_t) (0 < C_t < C) を使う形では使わない
    let one_cap = b.st.iter().all(|t| t.0 <= 0 || t.0 == b.cap);
    // 値の写し w → w' を、いま持っている (重み, 容量) に重ねる
    let try_all = |w: &[i64], cap: i64, cs: &[i64], kmax: i64, mmax: i64| -> Vec<(f64, Dff)> {
        let mut ws: Vec<i64> = sup.iter().map(|&i| w[i]).filter(|&v| v > 0).collect();
        ws.sort_unstable();
        ws.dedup();
        let mut best: [Option<(f64, Dff)>; 5] = [None; 5];
        for f in params(&ws, cap, kmax, mmax) {
            let Some(top) = f.top(cap) else { continue };
            if !one_cap && matches!(f, Dff::Phi(..)) {
                continue;
            }
            let g0: f64 = cs.iter().zip(&lam).map(|(&c, &l)| if c > 0 { f.map(c, cap) as f64 * l } else { 0.0 }).sum();
            let v = (sup.iter().map(|&i| f.map(w[i], cap) as f64 * xs[i]).sum::<f64>() - g0) / top as f64;
            let k = match f {
                Dff::Id => 0,
                Dff::U(_) => 1,
                Dff::Mt(..) => 2,
                Dff::Phi(..) => 3,
                Dff::Ccm(..) => 4,
            };
            if best[k].is_none_or(|q| v > q.0) {
                best[k] = Some((v, f));
            }
        }
        best.into_iter().flatten().collect()
    };
    let w0: Vec<i64> = b.it.iter().map(|t| t.w).collect();
    let cs0: Vec<i64> = b.st.iter().map(|t| t.0).collect();
    let map = |f: Dff, c: i64, cap: i64| if c > 0 { f.map(c, cap) } else { 0 };
    let nrm = |v: &[i64], top: i64| -> Vec<f64> { v.iter().map(|&a| a as f64 / top as f64).collect() };
    let name = |f: Dff| match f {
        Dff::Id => "id",
        Dff::U(_) => "u",
        Dff::Mt(..) => "mt",
        Dff::Phi(..) => "phi",
        Dff::Ccm(..) => "ccm",
    };
    for (_, f) in try_all(&w0, b.cap, &cs0, 100, 12) {
        let top = f.top(b.cap).unwrap();
        let w1: Vec<i64> = w0.iter().map(|&w| f.map(w, b.cap)).collect();
        let cs1: Vec<i64> = cs0.iter().map(|&c| map(f, c, b.cap)).collect();
        if f != Dff::Id {
            out.extend(bin_cut(b, &nrm(&w1, top), &nrm(&cs1, top), z, Fam::Dff, name(f)));
        }
        // 2 段目
        if f != Dff::Id && top < 1_000_000_000_000 {
            for (v, h) in try_all(&w1, top, &cs1, 20, 4) {
                if v > 1e-7 && h != Dff::Id {
                    let t2 = h.top(top).unwrap();
                    let w2: Vec<i64> = w1.iter().map(|&w| h.map(w, top)).collect();
                    let cs2: Vec<i64> = cs1.iter().map(|&c| map(h, c, top)).collect();
                    out.extend(bin_cut(b, &nrm(&w2, t2), &nrm(&cs2, t2), z, Fam::Dff, "comp"));
                }
            }
        }
    }
}

// ---------------------------------------------------------------- 箱 1 つの凸包

/// max Σ π_i v_i、Σ w_i v_i ≤ cap、組ごとに高々 1 つ (0-1)。状態 (重み, 値) の優越と LP の上界で枝を落とす。状態が `lim` を越えたら `None`
fn knap(pi: &[f64], w: &[i64], grp: &[u32], cap: i64, lim: usize) -> Option<(f64, Vec<usize>)> {
    // 組ごとに、重みの増える順で値も増える列だけ残す
    let mut o: Vec<usize> = (0..pi.len()).filter(|&i| pi[i] > 1e-12 && w[i] <= cap).collect();
    o.sort_by(|&a, &b| grp[a].cmp(&grp[b]).then(w[a].cmp(&w[b])).then(pi[b].total_cmp(&pi[a])));
    let mut gs: Vec<Vec<usize>> = Vec::new();
    for i in o {
        match gs.last_mut() {
            Some(g) if grp[g[0]] == grp[i] => {
                if pi[i] > pi[g[g.len() - 1]] {
                    g.push(i);
                }
            }
            _ => gs.push(vec![i]),
        }
    }
    // 組ごとの LP の凸包の刻み (重み, 値, 列)
    let hull = |g: &[usize]| -> Vec<(i64, f64, usize)> {
        let mut h: Vec<(i64, f64, usize)> = vec![(0, 0.0, usize::MAX)];
        for &i in g {
            while h.len() >= 2 {
                let (a, b) = (h[h.len() - 2], h[h.len() - 1]);
                if (b.1 - a.1) * (w[i] - b.0) as f64 <= (pi[i] - b.1) * (b.0 - a.0) as f64 {
                    h.pop();
                } else {
                    break;
                }
            }
            h.push((w[i], pi[i], i));
        }
        (1..h.len()).map(|k| (h[k].0 - h[k - 1].0, h[k].1 - h[k - 1].1, h[k].2)).collect()
    };
    let mut gh: Vec<(Vec<usize>, Vec<(i64, f64, usize)>)> = gs.into_iter().map(|g| { let h = hull(&g); (g, h) }).collect();
    gh.sort_by(|a, b| (b.1[0].1 * a.1[0].0 as f64).total_cmp(&(a.1[0].1 * b.1[0].0 as f64)));
    let mut inc: Vec<(i64, f64, usize, usize)> = gh.iter().enumerate().flat_map(|(k, g)| g.1.iter().map(move |t| (t.0, t.1, k, t.2))).collect();
    inc.sort_by(|a, b| (b.1 * a.0 as f64).total_cmp(&(a.1 * b.0 as f64)).then(a.2.cmp(&b.2)));
    // k 番目からの組での LP の上界
    let ub = |k: usize, mut c: i64| -> f64 {
        let mut s = 0.0;
        for t in &inc {
            if t.2 >= k {
                if t.0 <= c {
                    c -= t.0;
                    s += t.1;
                } else {
                    return s + t.1 * c as f64 / t.0 as f64;
                }
            }
        }
        s
    };
    // 初めの解: 刻みを比の良い順に、入るだけ
    let mut pick = vec![usize::MAX; gh.len()];
    let mut c = cap;
    let mut best = 0.0;
    let mut stop = vec![false; gh.len()];
    for t in &inc {
        if !stop[t.2] && t.0 <= c {
            c -= t.0;
            best += t.1;
            pick[t.2] = t.3;
        } else {
            stop[t.2] = true;
        }
    }
    let mut tree: Vec<(u32, u32)> = vec![(u32::MAX, u32::MAX)];
    let mut st: Vec<(i64, f64, u32)> = vec![(0, 0.0, 0)];
    let mut bi: Option<u32> = None;
    // (重み, 値, 前の状態の節, 足した列)
    let mut nx: Vec<(i64, f64, u32, u32)> = Vec::new();
    for (k, (g, _)) in gh.iter().enumerate() {
        nx.clear();
        nx.extend(st.iter().map(|t| (t.0, t.1, t.2, u32::MAX)));
        for &i in g {
            nx.extend(st.iter().take_while(|t| t.0 + w[i] <= cap).map(|t| (t.0 + w[i], t.1 + pi[i], t.2, i as u32)));
        }
        nx.sort_unstable_by(|a, b| a.0.cmp(&b.0).then(b.1.total_cmp(&a.1)));
        st.clear();
        let mut last = f64::NEG_INFINITY;
        for &(ww, v, nd, i) in &nx {
            if v <= last + 1e-13 {
                continue;
            }
            last = v;
            let better = v > best;
            if !better && v + ub(k + 1, cap - ww) <= best + 1e-11 {
                continue;
            }
            let nd = if i == u32::MAX {
                nd
            } else {
                tree.push((nd, i));
                (tree.len() - 1) as u32
            };
            if better {
                best = v;
                bi = Some(nd);
            }
            st.push((ww, v, nd));
        }
        if tree.len() > lim {
            return None;
        }
        if st.is_empty() {
            break;
        }
    }
    let mut set: Vec<usize> = pick.into_iter().filter(|&i| i != usize::MAX).collect();
    if let Some(mut n) = bi {
        set.clear();
        while tree[n as usize].0 != u32::MAX {
            set.push(tree[n as usize].1 as usize);
            n = tree[n as usize].0;
        }
    }
    Some((best, set))
}

/// 重み → 値の最大の境目 (重みも値も増える順) に、1 つの組 (高々 1 つ選ぶ) を足す
fn frontier_add(f: &[(i64, f64)], g: &[(i64, f64)], cap: i64) -> Vec<(i64, f64)> {
    let mut a: Vec<(i64, f64)> = f.to_vec();
    for &(w, v) in g {
        a.extend(f.iter().take_while(|t| t.0 + w <= cap).map(|t| (t.0 + w, t.1 + v)));
    }
    a.sort_unstable_by(|x, y| x.0.cmp(&y.0).then(y.1.total_cmp(&x.1)));
    let mut o: Vec<(i64, f64)> = Vec::with_capacity(a.len());
    for t in a {
        // 1e-12 以下の差は捨てる (組の数 × 1e-12 の誤差は、使う側の余裕で吸う)
        if o.last().is_none_or(|l| t.1 > l.1 + 1e-12) {
            o.push(t);
        }
    }
    o
}

fn frontier_at(f: &[(i64, f64)], c: i64) -> f64 {
    let k = f.partition_point(|t| t.0 <= c);
    if k == 0 { 0.0 } else { f[k - 1].1 }
}

const FLIM: usize = 100_000;

#[derive(Default, Debug, Clone)]
struct KStat {
    tried: usize,
    inside: usize,
    fail: usize,
    unlifted: usize,
    lps: usize,
}

/// 箱 1 つの凸包 (品物ごとに高々 1 列・容量の段つき) の厳密な分離: 点の台 S の上で max Σ π x* − Σ_t σ_t λ_t*
/// (0 ≤ π ≤ 1、段 t に入る全部の詰め方 v で π v ≤ σ_t) を行生成で解き、S の外の列は順に持ち上げる
fn knap_cut(b: &Bin, z: &[f64], st: &mut KStat, end: Instant) -> Option<Cut> {
    let xs: Vec<f64> = b.it.iter().map(|t| lit(z, t.col, t.comp)).collect();
    let sup: Vec<usize> = (0..b.it.len()).filter(|&i| xs[i] > 1e-9).collect();
    if sup.is_empty() {
        return None;
    }
    st.tried += 1;
    let n = sup.len();
    let w: Vec<i64> = sup.iter().map(|&i| b.it[i].w).collect();
    let gr: Vec<u32> = sup.iter().map(|&i| b.it[i].grp).collect();
    let lam: Vec<f64> = (0..b.st.len()).map(|t| b.lam(t, z).max(0.0)).collect();
    let act: Vec<usize> = (0..b.st.len()).filter(|&t| lam[t] > 1e-9 && b.st[t].0 > 0).collect();
    let mut c: Vec<f64> = sup.iter().map(|&i| -xs[i]).collect();
    c.extend(act.iter().map(|&t| lam[t]));
    let mut lp = TwoStageLp::new(&vec![0.0; c.len()], &[vec![1.0; n], vec![n as f64; act.len()]].concat(), &c, &[], &[], &[]);
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by_key(|&i| std::cmp::Reverse(w[i]));
    let mut x;
    loop {
        st.lps += 1;
        if Instant::now() > end || lp.solve(&SolveLimits { deadline: Some(end), ..Default::default() }) != LpStatus::Optimal {
            st.fail += 1;
            return None;
        }
        // 緩い側の最大の破れが 0 なら、点は凸包の中
        if -lp.objective() <= 1e-6 {
            st.inside += 1;
            return None;
        }
        x = lp.col_values();
        for q in &mut x {
            *q = q.max(0.0);
        }
        let mut rows = Vec::new();
        for (k, &t) in act.iter().enumerate() {
            let Some((v, set)) = knap(&x[..n], &w, &gr, b.st[t].0, 1_000_000) else {
                st.fail += 1;
                return None;
            };
            if v > x[n + k] + 1e-7 {
                // 詰め方は極大にする
                let mut cc = b.st[t].0 - set.iter().map(|&i| w[i]).sum::<i64>();
                let mut inn = vec![false; n];
                let mut ug: Vec<u32> = Vec::new();
                for &i in &set {
                    inn[i] = true;
                    ug.push(gr[i]);
                }
                for &i in &order {
                    if w[i] <= cc && !ug.contains(&gr[i]) {
                        cc -= w[i];
                        inn[i] = true;
                        ug.push(gr[i]);
                    }
                }
                let mut r: Vec<(usize, f64)> = (0..n).filter(|&i| inn[i]).map(|i| (i, 1.0)).collect();
                r.push((n + k, -1.0));
                rows.push((r, f64::NEG_INFINITY, 0.0));
            }
        }
        if rows.is_empty() {
            break;
        }
        lp.add_rows(&rows);
    }
    let mut g = vec![0.0; b.it.len()];
    for (k, &i) in sup.iter().enumerate() {
        g[i] = if x[k] > 1e-9 { x[k] } else { 0.0 };
    }
    let ng = b.it.iter().map(|t| t.grp as usize + 1).max().unwrap_or(0);
    let mut of: Vec<Vec<usize>> = vec![Vec::new(); ng];
    for (i, t) in b.it.iter().enumerate() {
        of[t.grp as usize].push(i);
    }
    let alts = |g: &[f64], k: usize| -> Vec<(i64, f64)> { of[k].iter().filter(|&&i| g[i] > 0.0).map(|&i| (b.it[i].w, g[i])).collect() };
    // 組 `skip` を除いた境目 (大きくなりすぎたら `None`)
    let front = |g: &[f64], skip: usize| -> Option<Vec<(i64, f64)>> {
        let mut f = vec![(0i64, 0.0f64)];
        for k in (0..ng).filter(|&k| k != skip) {
            let a = alts(g, k);
            if !a.is_empty() {
                f = frontier_add(&f, &a, b.cap);
                if f.len() > FLIM || Instant::now() > end {
                    return None;
                }
            }
        }
        Some(f)
    };
    // 右辺 (段ごとの最大)。今の点で使っている段の右辺を変えない範囲で、S の外の列を組ごとに持ち上げる
    let Some(f0) = front(&g, usize::MAX) else {
        st.fail += 1;
        return None;
    };
    let sig: Vec<f64> = act.iter().map(|&t| frontier_at(&f0, b.st[t].0) + 1e-9).collect();
    let mut ord: Vec<usize> = (0..ng).filter(|&k| of[k].iter().any(|&i| xs[i] <= 1e-9)).collect();
    // 組の中に点の台のある組 (同じ品物の別の列) を先に
    ord.sort_by_key(|&k| (of[k].iter().all(|&i| g[i] == 0.0), k));
    for k in ord {
        let Some(f) = front(&g, k) else {
            st.unlifted += 1;
            break;
        };
        for &i in &of[k] {
            if xs[i] <= 1e-9 {
                let wi = b.it[i].w;
                let v = act.iter().zip(&sig).filter(|q| wi <= b.st[*q.0].0).map(|(&t, &s)| s - frontier_at(&f, b.st[t].0 - wi)).fold(1.0, f64::min) - 1e-9;
                if v > 1e-6 {
                    g[i] = v;
                }
            }
        }
    }
    let Some(f) = front(&g, usize::MAX) else {
        st.fail += 1;
        return None;
    };
    let s: Vec<f64> = b.st.iter().map(|t| if t.0 > 0 { frontier_at(&f, t.0) + 1e-9 } else { 0.0 }).collect();
    bin_cut(b, &g, &s, z, Fam::Knap, "knap")
}

// ---------------------------------------------------------------- 箱をまとめた丸め

/// 箱の組を 1 つの箱から伸ばしながら (今の点で品物を一番分け合う箱を足す)、丸めた式を探す
fn agg_cuts(pk: &Pack, z: &[f64], end: Instant) -> (Vec<Cut>, u64, bool) {
    let nb = pk.bins.len();
    let mut out = Vec::new();
    let mut evals = 0u64;
    // 列の重なる箱の行 (同じ箱の別の容量など) は 1 つの組に 1 本だけ入れる
    let mut at: Vec<Vec<(u32, u32)>> = vec![Vec::new(); pk.items.len()]; // 品物 → (箱, 箱の中の位置)
    for (k, b) in pk.bins.iter().enumerate() {
        for (q, t) in b.it.iter().enumerate() {
            if t.item != u32::MAX {
                at[t.item as usize].push((k as u32, q as u32));
            }
        }
    }
    let xv = |k: usize, q: usize| {
        let t = pk.bins[k].it[q];
        lit(z, t.col, t.comp)
    };
    // DFF: 箱ごとに値が要るので、割合のパラメータだけ
    let mut ws: Vec<(i64, i64)> = Vec::new();
    for b in &pk.bins {
        for t in &b.it {
            if t.item != u32::MAX {
                ws.push((t.w, b.cap));
            }
        }
    }
    ws.sort_unstable();
    ws.dedup();
    let mut fs: Vec<Dff> = vec![Dff::Id];
    fs.extend((1..=20).map(Dff::U));
    fs.extend((2..=12).flat_map(|m| [Dff::Phi(1, m), Dff::Ccm(1, m)]));
    // 重みの境目は多すぎれば等間隔に間引く (診断の手間のため)
    let step = ws.len().div_ceil(60).max(1);
    for &(w, c) in ws.iter().step_by(step) {
        for e in [w, w + 1, c - w, c - w + 1] {
            for f in [Dff::Mt(e, c), Dff::Phi(e, c), Dff::Ccm(e, c)] {
                if f.top(c).is_some() {
                    fs.push(f);
                }
            }
        }
    }
    let ok = |f: Dff| pk.bins.iter().all(|b| f.top(b.cap).is_some());
    let mut fs: Vec<Dff> = fs.into_iter().filter(|&f| ok(f)).collect();
    let mut fseen: Vec<Dff> = Vec::new();
    fs.retain(|f| {
        let q = !fseen.contains(f);
        if q {
            fseen.push(*f);
        }
        q
    });
    let mut seen: crate::fixhash::HashSet<Vec<u32>> = Default::default();
    for s0 in 0..nb {
        let mut inj = vec![false; nb];
        let mut colin: HashMap<u32, ()> = HashMap::default();
        let mut j: Vec<usize> = Vec::new();
        // 品物ごとの、組の中の量
        let mut mass = vec![0.0f64; pk.items.len()];
        let mut nx = Some(s0);
        while let Some(k) = nx {
            if Instant::now() > end {
                return (out, evals, true);
            }
            inj[k] = true;
            j.push(k);
            for (q, t) in pk.bins[k].it.iter().enumerate() {
                colin.insert(t.col, ());
                if t.item != u32::MAX {
                    mass[t.item as usize] += xv(k, q);
                }
            }
            for y in pk.bins[k].st.iter().filter_map(|t| t.1) {
                colin.insert(y, ());
            }
            let mut key: Vec<u32> = j.iter().map(|&a| a as u32).collect();
            key.sort_unstable();
            if seen.insert(key) {
                evals += agg_eval(pk, z, &j, &mass, &fs, &mut out);
            }
            // 次の箱: 組の品物の残り (1 − 量) を一番持つもの
            let mut sc: HashMap<usize, f64> = HashMap::default();
            for (i, &m) in mass.iter().enumerate() {
                if m > 1e-9 && m < 1.0 - 1e-9 {
                    for &(b, q) in &at[i] {
                        if !inj[b as usize] {
                            *sc.entry(b as usize).or_insert(0.0) += xv(b as usize, q as usize).min(1.0 - m);
                        }
                    }
                }
            }
            let mut cand: Vec<(f64, usize)> = sc.into_iter().map(|(b, s)| (s, b)).collect();
            cand.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            let free = |b: usize| pk.bins[b].it.iter().all(|t| !colin.contains_key(&t.col)) && pk.bins[b].st.iter().all(|t| t.1.is_none_or(|y| !colin.contains_key(&y)));
            nx = cand.iter().map(|t| t.1).find(|&b| free(b)).or_else(|| (0..nb).find(|&b| !inj[b] && free(b)));
        }
    }
    (out, evals, false)
}

fn agg_eval(pk: &Pack, z: &[f64], j: &[usize], mass: &[f64], fs: &[Dff], out: &mut Vec<Cut>) -> u64 {
    // 開いた箱の数 Σ_J Σ_t y_t (閉じても入る箱・開閉のない箱は 1)
    let ys: f64 = j.iter().map(|&k| { let b = &pk.bins[k]; if b.opens() { b.st.iter().filter_map(|t| t.1).map(|y| z[y as usize]).sum() } else { 1.0 } }).sum();
    let konst = j.iter().filter(|&&k| !pk.bins[k].opens()).count() as f64;
    // 品物ごとの、組の中で今の点が使っている (重み, 容量)
    let mut any: HashMap<u32, Vec<(i64, i64)>> = HashMap::default();
    for &k in j {
        let b = &pk.bins[k];
        for t in &b.it {
            if t.item != u32::MAX && lit(z, t.col, t.comp) > 1e-9 {
                let v = any.entry(t.item).or_default();
                if !v.contains(&(t.w, b.cap)) {
                    v.push((t.w, b.cap));
                }
            }
        }
    }
    let mut its: Vec<(f64, u32)> = any.keys().map(|&i| (1.0 - mass[i as usize], i)).collect();
    its.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
    let mut best: Option<(f64, usize, Dff, f64)> = None;
    let mut ev = 0;
    let val = |f: Dff, w: i64, c: i64| f.map(w, c) as f64 / f.top(c).unwrap() as f64;
    let phi = |f: Dff, i: u32| -> f64 { any[&i].iter().map(|&(w, c)| val(f, w, c)).fold(1.0, f64::min) };
    let up = |x: f64| (x - 1e-7).ceil();
    for &f in fs {
        let v: Vec<f64> = its.iter().map(|t| phi(f, t.1)).collect();
        ev += 1;
        let mut l = 0.0;
        let mut p: Vec<usize> = Vec::new();
        for k in 0..its.len() {
            if v[k] <= 0.0 {
                continue;
            }
            let l0 = l;
            l += v[k];
            p.push(k);
            // 切り上げが 1 つ上がる所だけ見る。最後も見る
            if up(l) > up(l0) || k + 1 == its.len() {
                let rhs = up(l);
                let f0 = l - (rhs - 1.0);
                if f0 <= 1e-6 || rhs - ys <= 1e-7 {
                    continue;
                }
                let s: f64 = p.iter().map(|&q| (v[q] / f0).min(1.0) * its[q].0.max(0.0)).sum();
                let viol = rhs - ys - s;
                if viol > 1e-6 && best.is_none_or(|b| viol > b.0) {
                    best = Some((viol, k, f, rhs));
                }
            }
        }
    }
    let Some((_, k1, f, rhs)) = best else { return ev };
    // 組の列 x には F = f(w/C) を、品物には φ_i を取ると Σ y ≥ Σ_i φ_i (1 − Σ_J x) + Σ_J F x なので
    // Σ y + Σ_i φ_i (1 − Σ_J x) + Σ_J (φ_i − F)⁺ x ≥ L。MIR で係数 a は min(a/f0, 1) になる
    let v: Vec<f64> = its.iter().map(|t| phi(f, t.1)).collect();
    let l: f64 = v[..=k1].iter().sum();
    let f0 = l - (rhs - 1.0);
    // f0 が丸めの幅だけずれても緩む側に: 係数を少し大きく取る
    let co = |a: f64| if a <= 0.0 { 0.0 } else { (a / f0 * (1.0 + 1e-9)).min(1.0) };
    let ph: HashMap<u32, f64> = (0..=k1).filter(|&q| v[q] > 0.0).map(|q| (its[q].1, v[q])).collect();
    let mut row: Vec<(usize, f64)> = Vec::new();
    let mut r = konst - rhs + ph.values().map(|&a| co(a)).sum::<f64>();
    for &k in j {
        let b = &pk.bins[k];
        if b.opens() {
            row.extend(b.st.iter().filter_map(|t| t.1).map(|y| (y as usize, -1.0)));
        }
        for t in &b.it {
            if let Some(&a) = (t.item != u32::MAX).then(|| ph.get(&t.item)).flatten() {
                let c = co(a) - co(a - val(f, t.w, b.cap));
                if t.comp {
                    r -= c;
                    row.push((t.col as usize, -c));
                } else {
                    row.push((t.col as usize, c));
                }
            }
        }
    }
    row.sort_unstable_by_key(|t| t.0);
    let tag = match f {
        Dff::Id => "gid",
        Dff::U(_) => "gu",
        Dff::Mt(..) => "gmt",
        Dff::Phi(..) => "gphi",
        Dff::Ccm(..) => "gccm",
    };
    out.extend(finish(row, r, z, Fam::Agg, false, tag));
    ev
}

/// 効き目の大きい順に、既に採ったものと平行 (|cos| > 0.95) なものを除いて `k` 本まで
fn select(mut c: Vec<Cut>, k: usize, n: usize) -> Vec<Cut> {
    c.sort_by(|a, b| b.eff.total_cmp(&a.eff).then(a.row.len().cmp(&b.row.len())).then_with(|| a.row.iter().map(|t| t.0).cmp(b.row.iter().map(|t| t.0))));
    let mut by: Vec<Vec<(u32, f64)>> = vec![Vec::new(); n];
    let mut out: Vec<Cut> = Vec::new();
    let mut dot: Vec<f64> = Vec::new();
    for q in c {
        if out.len() >= k {
            break;
        }
        let nr = q.row.iter().map(|t| t.1 * t.1).sum::<f64>().sqrt();
        dot.clear();
        dot.resize(out.len(), 0.0);
        for &(j, a) in &q.row {
            for &(i, b) in &by[j] {
                dot[i as usize] += a / nr * b;
            }
        }
        if dot.iter().any(|d| d.abs() > 0.95) {
            continue;
        }
        for &(j, a) in &q.row {
            by[j].push((out.len() as u32, a / nr));
        }
        out.push(q);
    }
    out
}

impl<L: MipLp> Solver<'_, L> {
    /// 検出と、使った上下限。`ENOMOTO_T_MIP_PACKCUT_CUT` (最小化の形の値) があれば、目的をその値以下に限った上下限を使う (量の最大を抑える列の容量を決める)
    fn packcut_find(&mut self, usecut: bool) -> (Pack, Vec<f64>, Vec<f64>) {
        let (mut lo, mut up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let cut = tunable!("ENOMOTO_T_MIP_PACKCUT_CUT", f64::INFINITY, f64);
        if usecut && cut.is_finite() {
            cut_bounds(self.p, &mut lo, &mut up, cut);
        }
        let g = self.clique_graph_get();
        let nl = g.num_lits();
        let pk = detect(self.p, &lo, &up, &|a, b| {
            let (a, b) = (2 * a as u32, 2 * b as u32);
            (a as usize) < nl && (b as usize) < nl && (g.adjacent(a, b) || g.adjacent_rows(a, b))
        });
        (pk, lo, up)
    }

    /// `D`: 検出だけ数えて終える
    pub(super) fn packcut_detect_only(&mut self) {
        let t = Instant::now();
        for c in [false, true] {
            let pk = self.packcut_find(c).0;
            eprintln!("PACKCUT: detect{} n {} m {} time {:.3} {}", if c { "-cut" } else { "" }, self.p.n, self.p.m, t.elapsed().as_secs_f64(), pk.summary());
        }
    }

    /// `keep` なら足した行のうち効いているものをカットとして残す
    pub(super) fn packcut_run(&mut self, keep: bool) {
        let p = self.p;
        let off = p.offset;
        let t = Instant::now();
        let end = t + Duration::from_secs_f64(tunable!("ENOMOTO_T_MIP_PACKCUT_SECS", 60.0, f64));
        let (pk, lo, up) = self.packcut_find(true);
        let o0 = self.lp.objective();
        eprintln!("PACKCUT: detect n {} m {} at {:.2} obj {:.10e} {}", p.n, p.m, self.start.elapsed().as_secs_f64(), o0 + off, pk.summary());
        if !pk.is_pack() {
            return;
        }
        let g = has('c').then(|| self.clique_graph_get());
        let base = self.lp.num_rows();
        let per = tunable!("ENOMOTO_T_MIP_PACKCUT_ROWS", 500, usize);
        let mut hist = vec![o0];
        let (mut t_sep, mut t_lp) = (0.0, 0.0);
        for r in 0..tunable!("ENOMOTO_T_MIP_PACKCUT_ROUNDS", 100, usize) {
            let z = self.lp.col_values();
            let t1 = Instant::now();
            let mut cuts: Vec<Cut> = Vec::new();
            // 箱ごとの一番の効き目: M・D・D のうちクリークの形でないもの・K
            let mut be = vec![[0.0f64; 4]; pk.bins.len()];
            let vars = CutVars { lo: &lo, up: &up, is_int: &p.is_int, x: &z, vb: None, imp: None, rc: None };
            let mut ks = KStat::default();
            let mut stopped = false;
            for (k, b) in pk.bins.iter().enumerate() {
                if Instant::now() > end {
                    stopped = true;
                    break;
                }
                let n0 = cuts.len();
                if has('m') {
                    for c in generate_cuts(&vars, &b.row, b.rhs, false, true) {
                        cuts.extend(finish(c.coefs, c.rhs, &z, Fam::Mir, false, "mir"));
                    }
                }
                if has('d') {
                    dff_cuts(b, &z, &mut cuts);
                }
                if has('k') {
                    cuts.extend(knap_cut(b, &z, &mut ks, end));
                }
                for c in &cuts[n0..] {
                    let i = match c.fam {
                        Fam::Mir => 0,
                        Fam::Dff => 1,
                        _ => 3,
                    };
                    be[k][i] = be[k][i].max(c.eff);
                    if i == 1 && !c.unit {
                        be[k][2] = be[k][2].max(c.eff);
                    }
                }
            }
            let mut gst = (0, 0, false);
            if has('g') {
                let (v, ev, s) = agg_cuts(&pk, &z, end);
                gst = (v.len(), ev, s);
                cuts.extend(v);
            }
            let mut nclq = 0;
            if let Some(g) = &g {
                for c in g.separate(&z, per) {
                    let q = finish(c.coefs, c.rhs, &z, Fam::Clq, true, "clq");
                    nclq += usize::from(q.is_some());
                    cuts.extend(q);
                }
            }
            t_sep += t1.elapsed().as_secs_f64();
            let nb = |f: &dyn Fn(&[f64; 4]) -> bool| be.iter().filter(|b| f(b)).count();
            let mx = |i: usize| be.iter().map(|b| b[i]).fold(0.0, f64::max);
            let gt = |a: f64, b: f64| a > 1e-6 && a > b * (1.0 + 1e-6);
            let mut tags: Vec<(&str, usize)> = Vec::new();
            for c in &cuts {
                match tags.iter_mut().find(|t| t.0 == c.tag) {
                    Some(t) => t.1 += 1,
                    None => tags.push((c.tag, 1)),
                }
            }
            // 確かめ: 今の暫定解を切る式の数 (0 のはず)
            if let Some((zi, xi)) = self.incumbent.as_ref() {
                let v = |c: &Cut| c.row.iter().map(|&(j, a)| a * xi[j]).sum::<f64>() - c.rhs;
                let out = (0..p.n).filter(|&j| xi[j] < lo[j] - 1e-6 || xi[j] > up[j] + 1e-6).count();
                let bad = cuts.iter().filter(|c| v(c) > 1e-5 * (1.0 + c.rhs.abs())).count();
                eprintln!("PACKCUT: check {r} incumbent {:.6e} outside {out} cut off by {bad} of {}", zi + off, cuts.len());
            }
            let nc = cuts.len();
            let sel = select(cuts, per, p.n);
            eprintln!(
                "PACKCUT: sep {r} time {:.3} bins M {} D {} D>M {} Dnc>M {} K {} K>M {} K>MD {} agg {} clq {nclq} eff {:.2e} {:.2e} {:.2e} {:.2e} kstat {ks:?} aggev {} cuts {nc} sel {} tags {tags:?}{}",
                t1.elapsed().as_secs_f64(), nb(&|b| b[0] > 1e-6), nb(&|b| b[1] > 1e-6), nb(&|b| gt(b[1], b[0])), nb(&|b| gt(b[2], b[0])), nb(&|b| b[3] > 1e-6), nb(&|b| gt(b[3], b[0])), nb(&|b| gt(b[3], b[0].max(b[1]))), gst.0,
                mx(0), mx(1), mx(2), mx(3), gst.1, sel.len(), if stopped || gst.2 { " STOPPED" } else { "" }
            );
            if sel.is_empty() || has('n') {
                break;
            }
            let m1 = self.lp.num_rows();
            if m1 > base {
                let b = self.lp.basis();
                let rm: Vec<bool> = (0..m1).map(|i| i >= base && b.row[i] == VarStatus::Basic).collect();
                if rm.iter().any(|&q| q) {
                    self.lp.delete_rows(&rm);
                }
            }
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = sel.into_iter().map(|c| (c.row, f64::NEG_INFINITY, c.rhs)).collect();
            // 1 回の LP が `ENOMOTO_T_MIP_PACKCUT_LPCAP` 秒 (既定は上限なし) で終わらなければ、足す前の基底に戻して、本数を半分にして解き直す
            // (co-100 で、同じ量の式でも LP が 2 秒で終わる回と 117 秒止まる回があり、族の比べにならなかった)
            let (b0, m0) = (self.lp.basis(), self.lp.num_rows());
            let lpcap = tunable!("ENOMOTO_T_MIP_PACKCUT_LPCAP", f64::INFINITY, f64);
            let mut keep_n = rows.len();
            let t2 = Instant::now();
            let s = loop {
                self.lp.add_rows(&rows[..keep_n]);
                let capped = lpcap.is_finite().then(|| Instant::now() + Duration::from_secs_f64(lpcap));
                let s = self.lp.solve(&SolveLimits { deadline: Some(capped.map_or(end, |d| d.min(end))), ..Default::default() });
                if s != LpStatus::TimeLimit || Instant::now() >= end || keep_n <= 1 {
                    break s;
                }
                self.lp.delete_rows(&(0..self.lp.num_rows()).map(|i| i >= m0).collect::<Vec<_>>());
                self.lp.set_basis(&b0);
                keep_n /= 2;
                eprintln!("PACKCUT: round {r} LP over {lpcap} s, retry with {keep_n} rows");
            };
            t_lp += t2.elapsed().as_secs_f64();
            let o = self.lp.objective();
            eprintln!("PACKCUT: round {r} {s:?} obj {:.10e} gain {:.6e} rows {} lp {:.2} at {:.2}", o + off, o - o0, self.lp.num_rows() - base, t2.elapsed().as_secs_f64(), t.elapsed().as_secs_f64());
            if s != LpStatus::Optimal {
                break;
            }
            hist.push(o);
        }
        let best = hist.iter().copied().fold(o0, f64::max);
        eprintln!("PACKCUT: end obj {:.10e} -> {:.10e} rounds {} sep {t_sep:.3} lp {t_lp:.3} total {:.3} last {:.3e}", o0 + off, best + off, hist.len() - 1, t.elapsed().as_secs_f64(), hist[hist.len() - 1] - hist[hist.len().saturating_sub(6)]);
        if keep {
            let m1 = self.lp.num_rows();
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = (base..m1).map(|i| (self.lp.row(i), self.lp.row_bounds(i).0, self.lp.row_bounds(i).1)).collect();
            let b = self.lp.basis();
            let kept: Vec<_> = rows.into_iter().enumerate().filter(|(k, _)| b.row[base + k] != VarStatus::Basic).map(|(_, r)| r).collect();
            self.lp.delete_rows(&(0..m1).map(|i| i >= base).collect::<Vec<_>>());
            self.add_cut_rows(&kept);
            let s = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            eprintln!("PACKCUT: kept {} rows {s:?} obj {:.10e}", kept.len(), self.lp.objective() + off);
        }
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 診断 `ENOMOTO_MIP_FORMSTAGE` の `S` (analysis/boundtry_20261229、数え用): [`Self::packcut_run`] の `mc` を箱の行に限らず全部の行に広げたもの。
    /// 今の c-MIR ([`generate_cuts`]) とクリークの分離を、`secs` 秒まで素直に全部足しては緩んだ行を外して解き直す。LP が実行不能なら真
    pub(super) fn boundtry_simple(&mut self, secs: f64) -> bool {
        let p = self.p;
        let t = Instant::now();
        // 試作 `ENOMOTO_MIP_UTRY` の試しの中では、予算を手間で数える (壁時計は 10 倍の安全網)
        let kid = super::utry::kid();
        let (tk0, tkb) = (crate::ticks::total(), kid.map_or(f64::INFINITY, |_| secs * 1e9));
        let secs = if kid.is_some() { 10.0 * secs } else { secs };
        let end = t + Duration::from_secs_f64(secs);
        let end = self.deadline.map_or(end, |d| d.min(end));
        let g = self.clique_graph_get();
        let (lo, up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let base = self.lp.num_rows();
        let (o0, mut o1, mut nr, mut dead, mut why) = (self.lp.objective(), self.lp.objective(), 0usize, false, "time");
        'main: while Instant::now() < end && crate::ticks::total() - tk0 < tkb {
            let z = self.lp.col_values();
            if z.len() != p.n {
                why = "no LP point";
                break;
            }
            let mut cuts: Vec<Cut> = Vec::new();
            {
                let vars = CutVars { lo: &lo, up: &up, is_int: &p.is_int, x: &z, vb: None, imp: None, rc: None };
                for i in 0..p.m {
                    if Instant::now() > end {
                        break 'main;
                    }
                    let row: &[(usize, f64)] = &p.rows[i];
                    // 緩んだ側からは作らない (余りが係数の最大以上の行は割り切りで破れにくい。全部の行を回す秒を抑えるための絞り)
                    let act: f64 = row.iter().map(|&(j, a)| a * z[j]).sum();
                    let big = row.iter().map(|t| t.1.abs()).fold(0.0, f64::max);
                    if p.row_up[i].is_finite() && p.row_up[i] - act < big {
                        for c in generate_cuts(&vars, row, p.row_up[i], false, true) {
                            cuts.extend(finish(c.coefs, c.rhs, &z, Fam::Mir, false, "mir"));
                        }
                    }
                    if p.row_lo[i].is_finite() && act - p.row_lo[i] < big {
                        let neg: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, -a)).collect();
                        for c in generate_cuts(&vars, &neg, -p.row_lo[i], false, true) {
                            cuts.extend(finish(c.coefs, c.rhs, &z, Fam::Mir, false, "mir"));
                        }
                    }
                }
            }
            for c in g.separate(&z, 500) {
                cuts.extend(finish(c.coefs, c.rhs, &z, Fam::Clq, true, "clq"));
            }
            let sel = select(cuts, 500, p.n);
            if sel.is_empty() {
                why = "no cuts";
                break;
            }
            let m1 = self.lp.num_rows();
            if m1 > base {
                let b = self.lp.basis();
                let rm: Vec<bool> = (0..m1).map(|i| i >= base && b.row[i] == VarStatus::Basic).collect();
                if rm.iter().any(|&q| q) {
                    self.lp.delete_rows(&rm);
                }
            }
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = sel.into_iter().map(|c| (c.row, f64::NEG_INFINITY, c.rhs)).collect();
            self.lp.add_rows(&rows);
            let s = self.lp.solve(&SolveLimits { deadline: Some(end), ..Default::default() });
            nr += 1;
            match s {
                LpStatus::Optimal => o1 = self.lp.objective(),
                LpStatus::Infeasible => {
                    dead = true;
                    why = "infeasible";
                    break;
                }
                _ => {
                    why = "LP stopped";
                    break;
                }
            }
        }
        if kid.is_none() || super::utry::has('v') {
            eprintln!("FORMSTAGE S: simple loop {why} rounds {nr} obj {:.10e} -> {:.10e} rows {} secs {:.3}", o0 + p.offset, o1 + p.offset, self.lp.num_rows() - base, t.elapsed().as_secs_f64());
        }
        dead
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn next(&mut self) -> u64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            self.0
        }
        fn below(&mut self, k: u64) -> u64 {
            self.next() % k
        }
    }

    /// 使う関数がすべて DFF で、φ のほかは超加法的で f(C) = 最大であること (容量 40 までの整数を全部)
    #[test]
    fn dffs_are_superadditive() {
        let mut n = 0;
        for c in 1..=40i64 {
            let ws: Vec<i64> = (1..=c).collect();
            for f in params(&ws, c, 45, 3) {
                let Some(top) = f.top(c) else { continue };
                let v: Vec<i64> = (0..=c).map(|w| f.map(w, c)).collect();
                assert!(v[0] == 0 && v[c as usize] == top, "{f:?} {c} {v:?}");
                // DFF: 重みの合計が C 以下のどの組 (同じ重みを何度使ってもよい) でも値の合計が f(C) 以下
                let mut best = v.clone();
                for t in 1..=c as usize {
                    for a in 1..t {
                        best[t] = best[t].max(v[a] + best[t - a]);
                    }
                }
                assert!(best[c as usize] <= top, "{f:?} C {c} {v:?}");
                n += 1;
                if matches!(f, Dff::Phi(..)) {
                    continue;
                }
                for a in 0..=c as usize {
                    for b in a..=c as usize - a.min(c as usize) {
                        if a + b <= c as usize {
                            assert!(v[a] + v[b] <= v[a + b], "{f:?} C {c}: f({a}) + f({b}) > f({}) {v:?}", a + b);
                        }
                    }
                }
            }
        }
        assert!(n > 1000);
    }

    /// 小さい乱数の箱詰めの問題の実行可能な点を全部並べ、式がどの点でも成り立つことを確かめる。品物の行・箱の行の向き・補変数・1 つの箱に同じ品物の列が
    /// 2 本ある形・開閉の列なし/1 本/容量の段 2 つ・閉じても残る容量・連続列・余分の 0-1 列・整数に直せない重みを混ぜる
    #[test]
    fn cuts_hold_at_every_feasible_point() {
        let mut rng = Rng(0x9e37_79b9_7f4a_7c15);
        let mut cnt = [0usize; 5];
        let mut tags: std::collections::BTreeMap<&str, usize> = Default::default();
        let (mut np, mut nprob, mut nmany, mut nalt, mut nrel) = (0, 0, 0, 0, 0);
        for it in 0..3000 {
            let nj = 2 + rng.below(2) as usize;
            let na = if rng.below(4) == 0 { 2 } else { 1 };
            let ni = if nj * na >= 4 { 3 } else { 3 + rng.below(3) as usize };
            let ny = if nj * na >= 6 { rng.below(2) } else { rng.below(3) } as usize;
            let hasz = rng.below(4) == 0;
            // 列: x_{i j a}、y_{j t}、余分の 0-1 列 1 本、連続の z ∈ [0, 3]
            let x = |i: usize, j: usize, a: usize| (i * nj + j) * na + a;
            let yb = ni * nj * na;
            let eb = yb + nj * ny;
            let zb = eb + 1;
            let n = zb + 1;
            let comp: Vec<bool> = (0..yb).map(|_| rng.below(8) == 0).collect();
            let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let (mut rl, mut ru) = (Vec::new(), Vec::new());
            for i in 0..ni {
                let v: Vec<(usize, f64)> = (0..nj * na).map(|q| i * nj * na + q).map(|k| (k, if comp[k] { -1.0 } else { 1.0 })).collect();
                let b = 1.0 - v.iter().filter(|t| t.1 < 0.0).count() as f64;
                rows.push(v);
                rl.push(b);
                ru.push(b);
            }
            if ny == 2 {
                for j in 0..nj {
                    rows.push(vec![(yb + 2 * j, 1.0), (yb + 2 * j + 1, 1.0)]);
                    rl.push(f64::NEG_INFINITY);
                    ru.push(1.0);
                }
            }
            let scale = if rng.below(4) == 0 { 0.123_456_789_123 } else { 1.0 };
            let w0: Vec<i64> = (0..ni).map(|_| 1 + rng.below(12) as i64).collect();
            for j in 0..nj {
                let mut v = Vec::new();
                let mut b = 0.0;
                for i in 0..ni {
                    for a in 0..na {
                        let w = (if a > 0 || rng.below(4) == 0 { 1 + rng.below(12) as i64 } else { w0[i] }) as f64 * scale;
                        let k = x(i, j, a);
                        if comp[k] {
                            v.push((k, -w));
                            b -= w;
                        } else {
                            v.push((k, w));
                        }
                    }
                }
                let r0 = if rng.below(4) == 0 { rng.below(6) as i64 } else { 0 };
                b += (if ny > 0 { r0 } else { 8 + rng.below(8) as i64 }) as f64 * scale;
                for t in 0..ny {
                    v.push((yb + j * ny + t, -((8 + rng.below(8) as i64 - r0) as f64) * scale));
                }
                if rng.below(4) == 0 {
                    v.push((eb, (rng.below(9) as f64 - 4.0) * scale));
                }
                if hasz {
                    v.push((zb, -scale));
                }
                v.retain(|t| t.1 != 0.0);
                v.sort_unstable_by_key(|t| t.0);
                // 向きも混ぜる
                if rng.below(2) == 0 {
                    rows.push(v);
                    rl.push(f64::NEG_INFINITY);
                    ru.push(b);
                } else {
                    rows.push(v.into_iter().map(|(k, a)| (k, -a)).collect());
                    rl.push(-b);
                    ru.push(f64::INFINITY);
                }
            }
            let mut up = vec![1.0; n];
            up[zb] = 3.0;
            let mut int = vec![true; n];
            int[zb] = false;
            let p = MipProblem::from_rows(vec![0.0; n], up.clone(), vec![0.0; n], 0.0, 1.0, int, rows, rl, ru);
            let pk = detect(&p, &p.col_lo, &p.col_up, &|a, b| ny == 2 && a.min(b) >= yb && a.max(b) < eb && (a - yb) / 2 == (b - yb) / 2);
            if !pk.is_pack() {
                continue;
            }
            nprob += 1;
            nmany += usize::from(pk.bins.iter().any(|b| b.st.len() > 2));
            nalt += usize::from(na > 1);
            nrel += usize::from(pk.bins.iter().any(|b| b.relaxed));
            let mut pts: Vec<Vec<f64>> = Vec::new();
            for a in 0..(nj * na).pow(ni as u32) {
                for m in 0..1usize << (nj * ny + 1) {
                    for zq in 0..if hasz { 3 } else { 1 } {
                        let mut v = vec![0.0; n];
                        let mut q = a;
                        for i in 0..ni {
                            for k in 0..nj * na {
                                let c = i * nj * na + k;
                                v[c] = f64::from(u8::from((q % (nj * na) == k) != comp[c]));
                            }
                            q /= nj * na;
                        }
                        for k in 0..=nj * ny {
                            v[yb + k] = f64::from(u8::from(m >> k & 1 == 1));
                        }
                        v[zb] = 1.5 * zq as f64;
                        if (0..p.m).all(|i| { let s: f64 = p.rows[i].iter().map(|&(j, a)| a * v[j]).sum(); s >= p.row_lo[i] - 1e-9 && s <= p.row_up[i] + 1e-9 }) {
                            pts.push(v);
                        }
                    }
                }
            }
            np += pts.len();
            if pts.is_empty() {
                continue;
            }
            for _ in 0..4 {
                // 品物の行と開閉の高々 1 つは満たす分数の点。半分は開閉の列を容量の LP の値まで下げる
                let mut z = vec![0.0; n];
                for i in 0..ni {
                    let e: Vec<f64> = (0..nj * na).map(|_| if rng.below(3) == 0 { 0.0 } else { 1.0 + rng.below(4) as f64 }).collect();
                    let t: f64 = e.iter().sum::<f64>().max(1e-9);
                    for (k, v) in e.iter().enumerate() {
                        let c = i * nj * na + k;
                        z[c] = if comp[c] { 1.0 - v / t } else { v / t };
                    }
                }
                let half = rng.below(2) == 0;
                for b in &pk.bins {
                    let l: f64 = b.it.iter().map(|t| t.w as f64 * lit(&z, t.col, t.comp)).sum();
                    let ys: Vec<(i64, usize)> = b.st.iter().filter_map(|t| t.1.map(|y| (t.0, y as usize))).collect();
                    for &(c, y) in &ys {
                        z[y] = if half { l / c.max(1) as f64 / ys.len() as f64 } else { rng.below(5) as f64 / 4.0 / ys.len() as f64 }.clamp(0.0, 1.0 / ys.len() as f64);
                    }
                }
                let mut cuts = Vec::new();
                let end = Instant::now() + Duration::from_secs(60);
                let mut ks = KStat::default();
                for b in &pk.bins {
                    let n0 = cuts.len();
                    dff_cuts(b, &z, &mut cuts);
                    let d = cuts[n0..].iter().map(|c| c.eff).fold(0.0, f64::max);
                    let k = knap_cut(b, &z, &mut ks, end);
                    assert!(d < 1e-4 || k.is_some(), "DFF が切る点を厳密な分離が切らない {d} {b:?} {z:?}");
                    cuts.extend(k);
                }
                assert_eq!(ks.fail, 0);
                cuts.extend(agg_cuts(&pk, &z, end).0);
                for c in &cuts {
                    cnt[c.fam as usize] += 1;
                    *tags.entry(c.tag).or_default() += 1;
                    for v in &pts {
                        let a: f64 = c.row.iter().map(|&(j, a)| a * v[j]).sum();
                        assert!(a <= c.rhs + 1e-7, "{it}: {c:?} at {v:?} act {a}\n bins {:?}\n rows {:?}", pk.bins, p.rows);
                    }
                }
            }
        }
        eprintln!("packcut test: problems {nprob} (many y {nmany}, two columns {nalt}, relaxed {nrel}) points {np} cuts {cnt:?} {tags:?}");
        assert!(cnt[Fam::Dff as usize] > 1000 && cnt[Fam::Knap as usize] > 1000 && cnt[Fam::Agg as usize] > 1000, "{cnt:?}");
        assert!(tags.len() >= 10 && nmany > 100 && nalt > 100 && nrel > 100, "{tags:?}");
    }

    /// 組つきのナップサックの解き方と境目を総当たりと比べる
    #[test]
    fn knapsack_matches_brute_force() {
        let mut rng = Rng(12345);
        for _ in 0..5000 {
            let n = 1 + rng.below(10) as usize;
            let w: Vec<i64> = (0..n).map(|_| 1 + rng.below(20) as i64).collect();
            let v: Vec<f64> = (0..n).map(|_| rng.below(12) as f64 / 7.0).collect();
            let ng = 1 + rng.below(n as u64);
            let g: Vec<u32> = (0..n).map(|_| rng.below(ng) as u32).collect();
            let cap = 1 + rng.below(50) as i64;
            let ok = |s: &[usize]| s.iter().map(|&i| w[i]).sum::<i64>() <= cap && (0..s.len()).all(|a| (0..a).all(|b| g[s[a]] != g[s[b]]));
            let val = |s: &[usize]| s.iter().map(|&i| v[i]).sum::<f64>();
            let mut b = 0.0f64;
            for m in 0..1usize << n {
                let s: Vec<usize> = (0..n).filter(|&i| m >> i & 1 == 1).collect();
                if ok(&s) {
                    b = b.max(val(&s));
                }
            }
            let (q, set) = knap(&v, &w, &g, cap, 1 << 20).unwrap();
            assert!((q - b).abs() < 1e-9 && ok(&set) && (val(&set) - q).abs() < 1e-9, "{w:?} {v:?} {g:?} {cap} {q} {b} {set:?}");
            let mut f = vec![(0, 0.0)];
            for k in 0..ng as u32 {
                f = frontier_add(&f, &(0..n).filter(|&i| g[i] == k).map(|i| (w[i], v[i])).collect::<Vec<_>>(), cap);
            }
            assert!((frontier_at(&f, cap) - b).abs() < 1e-9);
        }
    }
}
