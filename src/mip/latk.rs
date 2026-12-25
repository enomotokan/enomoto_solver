//! `ENOMOTO_MIP_HNFPRE_LAT` の文字 `k` (既定で入る。2026-12-14 に既定化、利用者の承認): 目的値の水準ごとの格子点の列挙で、markshare 型の問題を解く
//! (印を付けないとき入る。`0`・`off` で切る。ほかの値を付けたときは文字 `k` を含むときだけ入る)
//! (analysis/latticek_20261211/README.md)。
//!
//! 型 ([`detect`]、行の形だけで判定し閾値はない): 行はすべて等式。固定されていない列は
//! - スラック: 非零が 1 つ (係数 ±1)、費用が正 (全スラックで同じ c)、下限が有限の整数値、上限は無限か整数値。連続列でもよい。
//! - 整数列: 費用 0、上下限が有限。行の係数は整数。
//!
//! のどちらか。目的は `定数 + c Σ s`。スラックを下限からのずれ s' (≥ 0) で書くと、目的の水準 k = Σ s' ごとに、
//! 「整数 x が箱に入り A x = d − S s' を満たす」純整数の等式系の実行可能性になる。k = 0, 1, 2, … の順に、Σ s' = k の
//! 分け方 s' をすべて試し、最初に解の見つかった k が最適値 (k の小さい順なので)。スラックが連続列でも、x を決めれば各行の
//! スラックの最小は 1 行の全単模な LP で整数値になるので、整数の s' だけを試せば足りる。
//!
//! 等式系の解き方 (Aardal–Hurkens–Lenstra 2000 の核の書き直し + Fincke–Pohst の列挙):
//! - 埋め込み `[e_j | N A e_j]` を LLL ([`super::hnflat::lll`]) で簡約し、単模な U を得る。先頭の n − rank(A) 行が A の核の基底 K、
//!   残りの行 R で特殊解 x0 = Rᵀν (A Rᵀ ν = d' を整数の消去で解く。整数解がなければその d' は実行不能 (合同式の枝刈り)) を作る。
//! - x = x0 + Kᵀλ が箱に入る λ を、箱を囲む球 Σ_j (2(x_j − 中心_j)/幅_j)² ≤ n の中の格子点の列挙で探す (0-1 の列だけなら
//!   球の中の整数点は箱の頂点そのもの)。Gram–Schmidt は f64 で、半径を相対 1e-6・絶対 1e-6 だけ広げる (誤差で解を落とさない側)。
//!   葉では x を i128 の整数で作り、箱を厳密に確かめる。
//! - 手間 (列挙のノードの演算数、およそナノ秒) が上限 (`ENOMOTO_T_MIP_HNFPRE_LAT_K_FRAC` × 時間の上限) を超えたら諦めて
//!   普通の解き方に戻る (途中の k で最適と言わない)。見つけた解は元の問題で確かめる (確かめに落ちたら普通の解き方に戻る)。

use super::problem::MipProblem;
use super::solver::{MipResult, MipStatus};
use crate::fixhash::HashSet;

/// 層を使うか。印がなければ入る (既定)。`0`・`off` で切る。ほかの値なら文字 `k` を含むときだけ入る
/// (`1` などで以前の書き直し [`super::hnflat`] だけを試すときは、層は入らない)。
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_HNFPRE_LAT").map_or(true, |v| v != "0" && v != "off" && v.contains('k'))
}

/// スラック列 (s = lo + s'、s' ≥ 0)。
#[derive(Clone, Debug)]
struct Slack {
    col: usize,
    row: usize,
    sigma: i64,
    lo: i64,
    /// s' の上限 (None は無限)
    ub: Option<i64>,
}

/// 検出した markshare 型の問題。
#[derive(Debug)]
pub(crate) struct Mk {
    int_cols: Vec<usize>,
    lo: Vec<i64>,
    up: Vec<i64>,
    /// 行 × 整数列 (行は元の問題のすべての行)
    a: Vec<Vec<i64>>,
    /// A x + Σ σ s' = d (固定列とスラックの下限を右辺に移したもの)
    d: Vec<i64>,
    slacks: Vec<Slack>,
    c: f64,
    fixed: Vec<(usize, f64)>,
}

fn int_of(v: f64, lim: f64) -> Option<i64> {
    if !v.is_finite() || v.abs() > lim {
        return None;
    }
    let r = v.round();
    ((v - r).abs() <= 1e-9 * r.abs().max(1.0)).then_some(r as i64)
}

/// markshare 型かを行の形で判定する (合わなければ `None`)。
pub(crate) fn detect(p: &MipProblem) -> Option<Mk> {
    if p.m == 0 || p.n == 0 {
        return None;
    }
    if (0..p.m).any(|i| p.row_lo[i] != p.row_up[i] || !p.row_lo[i].is_finite()) {
        return None;
    }
    let mut rhs: Vec<f64> = p.row_lo.clone();
    let mut fixed = Vec::new();
    let mut int_cols = Vec::new();
    let mut slacks: Vec<Slack> = Vec::new();
    let mut c: Option<f64> = None;
    for j in 0..p.n {
        let (l, u) = (p.col_lo[j], p.col_up[j]);
        if l == u {
            if !l.is_finite() {
                return None;
            }
            fixed.push((j, l));
            for &(i, a) in &p.cols[j] {
                rhs[i] -= a * l;
            }
            continue;
        }
        let col = &p.cols[j];
        if col.len() == 1 && p.cost[j] > 0.0 && col[0].1.abs() == 1.0 {
            let lo = int_of(l, 1e12)?;
            let ub = if u == f64::INFINITY { None } else { Some(int_of(u, 1e12)? - lo) };
            match c {
                None => c = Some(p.cost[j]),
                Some(c0) if (p.cost[j] - c0).abs() <= 1e-12 * c0 => {}
                _ => return None,
            }
            slacks.push(Slack { col: j, row: col[0].0, sigma: col[0].1 as i64, lo, ub });
            continue;
        }
        if !p.is_int[j] || p.cost[j] != 0.0 {
            return None;
        }
        int_of(l, 1e12)?;
        int_of(u, 1e12)?;
        int_cols.push(j);
    }
    if slacks.is_empty() || int_cols.is_empty() {
        return None;
    }
    let mut pos = vec![usize::MAX; p.n];
    for (t, &j) in int_cols.iter().enumerate() {
        pos[j] = t;
    }
    let ni = int_cols.len();
    let mut a = vec![vec![0i64; ni]; p.m];
    for i in 0..p.m {
        for &(j, v) in &p.rows[i] {
            if pos[j] != usize::MAX {
                a[i][pos[j]] = int_of(v, 1e9)?;
            }
        }
    }
    for s in &slacks {
        rhs[s.row] -= s.sigma as f64 * s.lo as f64;
    }
    let d: Vec<i64> = rhs.iter().map(|&v| int_of(v, 1e15)).collect::<Option<_>>()?;
    let lo = int_cols.iter().map(|&j| p.col_lo[j] as i64).collect();
    let up = int_cols.iter().map(|&j| p.col_up[j] as i64).collect();
    Some(Mk { int_cols, lo, up, a, d, slacks, c: c?, fixed })
}

/// 整数の行列の階数 (Bareiss の消去、i128 で溢れを確かめる)。
fn rank_i128(mut m: Vec<Vec<i128>>) -> Option<usize> {
    let rows = m.len();
    if rows == 0 {
        return Some(0);
    }
    let cols = m[0].len();
    let (mut r, mut prev) = (0usize, 1i128);
    for cidx in 0..cols {
        let Some(p) = (r..rows).find(|&i| m[i][cidx] != 0) else { continue };
        m.swap(r, p);
        for i in r + 1..rows {
            for j in cidx + 1..cols {
                let v = m[r][cidx].checked_mul(m[i][j])?.checked_sub(m[i][cidx].checked_mul(m[r][j])?)?;
                m[i][j] = v / prev;
            }
            m[i][cidx] = 0;
        }
        prev = m[r][cidx];
        r += 1;
        if r == rows {
            break;
        }
    }
    Some(r)
}

/// 列が一次独立な整数行列 M (rows × r) について M ν = b の整数解 (一意) を求める。外側の `None` は溢れ、
/// 内側の `None` は整数解がない (矛盾・整数でない)。
fn int_solve(m: &[Vec<i128>], b: &[i128]) -> Option<Option<Vec<i128>>> {
    let rows = m.len();
    let r = if rows == 0 { 0 } else { m[0].len() };
    let mut w: Vec<Vec<i128>> = (0..rows).map(|i| {
        let mut v = m[i].clone();
        v.push(b[i]);
        v
    }).collect();
    let mut prev = 1i128;
    for k in 0..r {
        let Some(p) = (k..rows).find(|&i| w[i][k] != 0) else { return Some(None) }; // 列が従属 (呼ぶ側で起きない)
        w.swap(k, p);
        for i in k + 1..rows {
            for j in k + 1..=r {
                let v = w[k][k].checked_mul(w[i][j])?.checked_sub(w[i][k].checked_mul(w[k][j])?)?;
                w[i][j] = v / prev;
            }
            w[i][k] = 0;
        }
        prev = w[k][k];
    }
    // 残りの行は 0 = 0 でなければ矛盾
    if (r..rows).any(|i| w[i][r] != 0) {
        return Some(None);
    }
    let mut nu = vec![0i128; r];
    for k in (0..r).rev() {
        let mut s = w[k][r];
        for j in k + 1..r {
            s = s.checked_sub(w[k][j].checked_mul(nu[j])?)?;
        }
        if s % w[k][k] != 0 {
            return Some(None);
        }
        nu[k] = s / w[k][k];
    }
    Some(Some(nu))
}

/// 列挙の手間の数え (演算数) と上限。
struct Budget {
    used: u64,
    cap: u64,
    deadline: std::time::Instant,
    nodes: u64,
    leaves: u64,
}

impl Budget {
    fn spend(&mut self, n: u64) -> bool {
        self.used += n;
        self.nodes += 1;
        if self.used > self.cap {
            return false;
        }
        !(self.nodes % 4096 == 0 && std::time::Instant::now() > self.deadline)
    }
}

/// 格子の準備 (A に依存し、右辺には依存しない部分)。
struct Lat {
    ni: usize,
    /// 核の基底 (ker 行 × ni)
    k: Vec<Vec<i64>>,
    /// 核でない U の行 (r 行 × ni)
    r: Vec<Vec<i64>>,
    /// M = A Rᵀ (m × r)
    m: Vec<Vec<i128>>,
    /// 尺度 D_j = 2 / 幅_j、中心 2 倍 (lo + up)
    dsc: Vec<f64>,
    /// 尺度をかけた核の基底の Gram–Schmidt
    bs: Vec<Vec<f64>>,
    bb: Vec<f64>,
    mu: Vec<Vec<f64>>,
}

/// 整数の行ベクトルの Gram–Schmidt (f64): (|b*_i|², μ)。
fn gso(b: &[Vec<i128>]) -> (Vec<f64>, Vec<Vec<f64>>) {
    let n = b.len();
    let d = if n == 0 { 0 } else { b[0].len() };
    let mut bs: Vec<Vec<f64>> = Vec::with_capacity(n);
    let mut bb = vec![0.0f64; n];
    let mut mu = vec![vec![0.0f64; n]; n];
    for i in 0..n {
        let bi: Vec<f64> = b[i].iter().map(|&v| v as f64).collect();
        let mut v = bi.clone();
        for j in 0..i {
            let m = if bb[j] > 0.0 { bi.iter().zip(&bs[j]).map(|(a, c)| a * c).sum::<f64>() / bb[j] } else { 0.0 };
            mu[i][j] = m;
            for t in 0..d {
                v[t] -= m * bs[j][t];
            }
        }
        bb[i] = v.iter().map(|a| a * a).sum();
        bs.push(v);
    }
    (bb, mu)
}

/// 区間 [k, e) の射影した格子の最短ベクトルの係数を列挙で探す (|b*_k|² の 0.99 倍より短いものだけ。なければ `None`)。
fn svp_block(bb: &[f64], mu: &[Vec<f64>], k: usize, e: usize, nodes: &mut u64, cap: u64) -> Option<Vec<i64>> {
    let w = e - k;
    let _ = w;
    let mut best_r = 0.99 * bb[k];
    let mut best: Option<Vec<i64>> = None;
    let mut c = vec![0i64; w];
    // 再帰 (i は区間の中の番号、上から下へ)
    #[allow(clippy::too_many_arguments)]
    fn go(bb: &[f64], mu: &[Vec<f64>], k: usize, i: usize, part: f64, c: &mut Vec<i64>, best_r: &mut f64, best: &mut Option<Vec<i64>>, nodes: &mut u64, cap: u64) {
        *nodes += 1;
        if *nodes > cap {
            return;
        }
        let w = c.len();
        let mut cen = 0.0;
        for j in i + 1..w {
            cen -= mu[k + j][k + i] * c[j] as f64;
        }
        let rad = ((*best_r - part) / bb[k + i]).max(0.0).sqrt();
        let (mut lo, hi) = ((cen - rad).ceil() as i64, (cen + rad).floor() as i64);
        // 上の層がすべて 0 なら、符号の対称で片側 (v ≥ 0) だけ見る
        if c[i + 1..].iter().all(|&x| x == 0) {
            lo = lo.max(0);
        }
        for v in lo..=hi {
            let dd = v as f64 - cen;
            let p = part + bb[k + i] * dd * dd;
            if p >= *best_r {
                continue;
            }
            c[i] = v;
            if i == 0 {
                if c.iter().any(|&x| x != 0) {
                    *best_r = p;
                    *best = Some(c.clone());
                }
            } else {
                go(bb, mu, k, i - 1, p, c, best_r, best, nodes, cap);
            }
        }
        c[i] = 0;
    }
    go(bb, mu, k, w - 1, 0.0, &mut c, &mut best_r, &mut best, nodes, cap);
    best
}

/// BKZ (区間の幅 beta)。最短ベクトルを区間の先頭に入れる (係数を拡張 Euclid で単模に畳む) → LLL を、1 巡で何も入らなくなるまで。
/// 行の操作は整数の単模な変換だけなので、結果は元の格子の基底のまま。溢れ・時間切れで `None`。
fn bkz(b: &mut Vec<Vec<i128>>, beta: usize, deadline: std::time::Instant) -> Option<()> {
    let n = b.len();
    let mut nodes = 0u64;
    let cap = tunable!("ENOMOTO_T_MIP_HNFPRE_LAT_K_BKZ_NODES", 2e7, f64) as u64;
    for _tour in 0..50 {
        let mut changed = false;
        for k in 0..n.saturating_sub(1) {
            if std::time::Instant::now() > deadline || nodes > cap {
                return Some(());
            }
            let e = (k + beta).min(n);
            let (bb, mu) = gso(b);
            let Some(c) = svp_block(&bb, &mu, k, e, &mut nodes, cap) else { continue };
            // 溢れ・時間切れなら、この区間の前の基底に戻して止める (途中の行は壊れているかもしれない)
            let saved = b.clone();
            if insert_block(b, k, c, deadline).is_none() {
                *b = saved;
                return Some(());
            }
            changed = true;
        }
        if !changed {
            break;
        }
    }
    Some(())
}

/// b[k..k+len(c)] を、先頭が Σ c_j b_{k+j} になる単模な変換 (拡張 Euclid で隣どうしを畳む) で置き換え、全体を LLL で整える。
fn insert_block(b: &mut [Vec<i128>], k: usize, mut c: Vec<i64>, deadline: std::time::Instant) -> Option<()> {
    // 係数の gcd で割る (最短なら 1 のはず)
    let g = c.iter().fold(0i64, |g, &x| gcd(g, x.abs()));
    if g > 1 {
        c.iter_mut().for_each(|x| *x /= g);
    }
    for j in (1..c.len()).rev() {
        let (x, y) = (c[j - 1], c[j]);
        if y == 0 {
            continue;
        }
        let (gg, p, q) = ext_gcd(x, y);
        let (a1, a2) = ((x / gg) as i128, (y / gg) as i128);
        let (p, q) = (p as i128, q as i128);
        let (r0, r1) = (&b[k + j - 1], &b[k + j]);
        let mut n0 = Vec::with_capacity(r0.len());
        let mut n1 = Vec::with_capacity(r0.len());
        for t in 0..r0.len() {
            n0.push(a1.checked_mul(r0[t])?.checked_add(a2.checked_mul(r1[t])?)?);
            n1.push((-q).checked_mul(r0[t])?.checked_add(p.checked_mul(r1[t])?)?);
        }
        b[k + j - 1] = n0;
        b[k + j] = n1;
        c[j - 1] = gg;
        c[j] = 0;
    }
    if c[0] < 0 {
        b[k].iter_mut().for_each(|v| *v = -*v);
    }
    super::hnflat::lll(b, 5_000_000, deadline)
}

fn gcd(a: i64, b: i64) -> i64 {
    if b == 0 { a } else { gcd(b, a % b) }
}

/// 拡張 Euclid: (g, p, q) で p a + q b = g = gcd(a, b) > 0。
fn ext_gcd(a: i64, b: i64) -> (i64, i64, i64) {
    let (mut r0, mut r1, mut s0, mut s1, mut t0, mut t1) = (a, b, 1i64, 0i64, 0i64, 1i64);
    while r1 != 0 {
        let q = r0 / r1;
        (r0, r1) = (r1, r0 - q * r1);
        (s0, s1) = (s1, s0 - q * s1);
        (t0, t1) = (t1, t0 - q * t1);
    }
    if r0 < 0 { (-r0, -s0, -t0) } else { (r0, s0, t0) }
}

fn build_lat(mk: &Mk, deadline: std::time::Instant) -> Option<Lat> {
    let ni = mk.int_cols.len();
    let m = mk.a.len();
    let ai: Vec<Vec<i128>> = mk.a.iter().map(|r| r.iter().map(|&v| v as i128).collect()).collect();
    let rank = rank_i128(ai.clone())?;
    let mut found = None;
    for &nw in &[10_000i128, 1_000_000, 100_000_000] {
        let mut b: Vec<Vec<i128>> = (0..ni)
            .map(|j| {
                let mut v = vec![0i128; ni + m];
                v[j] = 1;
                for i in 0..m {
                    v[ni + i] = nw * ai[i][j];
                }
                v
            })
            .collect();
        super::hnflat::lll(&mut b, 5_000_000, deadline)?;
        let ker = b.iter().take_while(|r| r[ni..].iter().all(|&v| v == 0)).count();
        let ker_all = b.iter().filter(|r| r[ni..].iter().all(|&v| v == 0)).count();
        if ker == ni - rank && ker_all == ker {
            found = Some(b);
            break;
        }
    }
    let b = found?;
    let ker = ni - rank;
    let to64 = |r: &Vec<i128>| -> Option<Vec<i64>> { r[..ni].iter().map(|&v| (v.unsigned_abs() < (1u128 << 40)).then_some(v as i64)).collect() };
    let mut k: Vec<Vec<i64>> = b[..ker].iter().map(to64).collect::<Option<_>>()?;
    let r: Vec<Vec<i64>> = b[ker..].iter().map(to64).collect::<Option<_>>()?;
    // M = A Rᵀ (列が一次独立であることを確かめる)
    let mm: Vec<Vec<i128>> = (0..m).map(|i| r.iter().map(|rr| (0..ni).map(|j| ai[i][j] * rr[j] as i128).sum()).collect()).collect();
    if rank_i128(mm.iter().map(|row| row.clone()).collect())? != r.len() {
        return None;
    }
    let width: Vec<i64> = (0..ni).map(|j| mk.up[j] - mk.lo[j]).collect();
    // 核の基底を、幅の逆数に比例する整数の重み (幅がそろえば 1) のノルムで LLL・BKZ で簡約し直す (列挙の手間だけに効く。
    // 行の操作は整数の単模な変換なので、格子は変わらない)
    let wmax = *width.iter().max()?;
    if ker > 1 {
        let wt: Vec<i128> = width.iter().map(|&w| ((wmax as f64 / w as f64).round() as i128).max(1)).collect();
        let mut kb: Vec<Vec<i128>> = k.iter().map(|row| row.iter().zip(&wt).map(|(&v, &t)| v as i128 * t).collect()).collect();
        let saved = kb.clone();
        if super::hnflat::lll(&mut kb, 5_000_000, deadline).is_none() {
            kb = saved;
        }
        let beta = tunable!("ENOMOTO_T_MIP_HNFPRE_LAT_K_BKZ", 20.0, f64) as usize;
        if beta >= 2 {
            bkz(&mut kb, beta, deadline)?;
        }
        k = kb.iter().map(|row| row.iter().zip(&wt).map(|(&v, &t)| ((v / t).unsigned_abs() < (1u128 << 40)).then_some((v / t) as i64)).collect()).collect::<Option<_>>()?;
    }
    let dsc: Vec<f64> = width.iter().map(|&w| 2.0 / w as f64).collect();
    // Gram–Schmidt (逆順で列挙するので、普通の順で作る)
    let n = ker;
    let mut bs: Vec<Vec<f64>> = Vec::with_capacity(n);
    let mut bb = vec![0.0f64; n];
    let mut mu = vec![vec![0.0f64; n]; n];
    for i in 0..n {
        let bi: Vec<f64> = (0..ni).map(|j| k[i][j] as f64 * dsc[j]).collect();
        let mut v = bi.clone();
        for j in 0..i {
            let mm = bi.iter().zip(&bs[j]).map(|(a, c)| a * c).sum::<f64>() / bb[j];
            mu[i][j] = mm;
            for t in 0..ni {
                v[t] -= mm * bs[j][t];
            }
        }
        bb[i] = v.iter().map(|a| a * a).sum();
        bs.push(v);
    }
    if n > 0 {
        let (mn, mx) = bb.iter().fold((f64::INFINITY, 0.0f64), |(a, b), &v| (a.min(v), b.max(v)));
        if !(mn > 1e-12 * mx) {
            return None;
        }
    }
    Some(Lat { ni, k, r, m: mm, dsc, bs, bb, mu })
}

/// 右辺 d' について、箱に入る整数解 x を探す。外側の `None` は手間切れ・溢れ、内側の `None` は解なし (証明済み)。
fn find_x(lat: &Lat, mk: &Mk, dp: &[i64], bud: &mut Budget) -> Option<Option<Vec<i64>>> {
    let ni = lat.ni;
    let b: Vec<i128> = dp.iter().map(|&v| v as i128).collect();
    let Some(nu) = int_solve(&lat.m, &b)? else { return Some(None) };
    let mut x0: Vec<i128> = vec![0; ni];
    for (t, rr) in lat.r.iter().enumerate() {
        for j in 0..ni {
            x0[j] = x0[j].checked_add(nu[t].checked_mul(rr[j] as i128)?)?;
        }
    }
    let n = lat.k.len();
    let inbox = |x: &[i128]| (0..ni).all(|j| x[j] >= mk.lo[j] as i128 && x[j] <= mk.up[j] as i128);
    if n == 0 {
        return Some(inbox(&x0).then(|| x0.iter().map(|&v| v as i64).collect()));
    }
    // 目標 t = D (中心 − x0) の Gram–Schmidt 座標。x0 は核の向きに整数のまま寄せ (Babai の丸め、数回)、t を小さくする
    let tvec = |x0: &[i128]| -> Vec<f64> { (0..ni).map(|j| ((mk.lo[j] + mk.up[j]) as f64 * 0.5 - x0[j] as f64) * lat.dsc[j]).collect() };
    for _ in 0..4 {
        let t = tvec(&x0);
        let mut tau: Vec<f64> = (0..n).map(|i| t.iter().zip(&lat.bs[i]).map(|(a, c)| a * c).sum::<f64>() / lat.bb[i]).collect();
        let mut lam = vec![0i128; n];
        for i in (0..n).rev() {
            let q = tau[i].round();
            if q.abs() > 1e15 {
                return None;
            }
            lam[i] = q as i128;
            for j in 0..i {
                tau[j] -= q * lat.mu[i][j];
            }
        }
        if lam.iter().all(|&v| v == 0) {
            break;
        }
        for i in 0..n {
            if lam[i] != 0 {
                for j in 0..ni {
                    x0[j] = x0[j].checked_add(lam[i].checked_mul(lat.k[i][j] as i128)?)?;
                }
            }
        }
    }
    let t = tvec(&x0);
    let tau: Vec<f64> = (0..n).map(|i| t.iter().zip(&lat.bs[i]).map(|(a, c)| a * c).sum::<f64>() / lat.bb[i]).collect();
    let mut perp = t.clone();
    for i in 0..n {
        for j in 0..ni {
            perp[j] -= tau[i] * lat.bs[i][j];
        }
    }
    let r2 = ni as f64;
    let rem = r2 * (1.0 + 1e-6) + 1e-6 - perp.iter().map(|v| v * v).sum::<f64>();
    if rem < 0.0 {
        return Some(None);
    }
    // 列挙 (i = n−1 から 0 へ)。中心 cen[i] = tau[i] − Σ_{j>i} μ_{ji} λ_j の部分和を Schnorr–Euchner の形で持ち回す
    let mut en = Enum {
        lat,
        mk,
        x0: &x0,
        tau: &tau,
        lam: vec![0i64; n],
        sums: vec![vec![0.0f64; n + 1]; n],
        stale: vec![n - 1; n],
        out: None,
        diag: diag_latbox().then(|| BoxDiag::new(lat, &perp)),
    };
    if !en.rec(n - 1, rem, bud) {
        return None;
    }
    Some(en.out)
}

/// 列挙の状態。`sums[i][j]` = Σ_{t≥j} μ_{ti} λ_t (j > i)、`stale[i]` は sums[i] を作り直す必要のある一番上の j。
struct Enum<'a> {
    lat: &'a Lat,
    mk: &'a Mk,
    x0: &'a [i128],
    tau: &'a [f64],
    lam: Vec<i64>,
    sums: Vec<Vec<f64>>,
    stale: Vec<usize>,
    out: Option<Vec<i64>>,
    /// 診断 `ENOMOTO_MIP_DIAG_LATBOX` ([`diag_latbox`]) の状態。立てたときだけ
    diag: Option<BoxDiag>,
}

/// 診断 `ENOMOTO_MIP_DIAG_LATBOX` (既定は切、analysis/latticek_20261211/boxprune.md): 途中の層で箱による厳密な刈りをかけたら、どれだけ刈れたかを数える
/// (刈りはしない。道筋は変えない)。層 i に入った時点 (λ_{i+1..} を決めた時点) の y = D (x − 中心) の決まった部分 u は
/// −perp + Σ_{t>i} (λ_t − 中心_t) b*_t で、残りの λ を半径 √rem の中で動かしたときの y_j の幅は u_j ± √rem · w_{i,j}
/// (w_{i,j}² = Σ_{t≤i} b*_{t,j}² / |b*_t|²)。|u_j| − √rem w_{i,j} > 1 の j があれば、その部分木に箱の点はない
pub(crate) fn diag_latbox() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| std::env::var("ENOMOTO_MIP_DIAG_LATBOX").is_ok_and(|v| !v.is_empty() && v != "0"))
}

/// [`diag_latbox`] の数え (この層の呼び出し全体の和): [ノード, 刈れる部分木の根, 刈れる部分木の中のノード, 葉, 刈れる部分木の中の葉,
/// 葉で箱に落ちた数, 刈れる部分木の中の解 (誤りの印、0 のはず), 刈れる部分木の中のノードの手間の和, 全部のノードの手間の和, 判定の列の数の和]
pub(crate) static LATBOX: [std::sync::atomic::AtomicU64; 10] = [const { std::sync::atomic::AtomicU64::new(0) }; 10];
/// [`diag_latbox`]: 葉での y の式と実際の値の差の最大 (f64 のビット)
pub(crate) static LATBOX_ERR: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

struct BoxDiag {
    /// u[i] = 層 i に入った時点の y の決まった部分 (i = n−1 は −perp)
    u: Vec<Vec<f64>>,
    /// 層ごとの中心
    cen: Vec<f64>,
    /// w[i][j]
    w: Vec<Vec<f64>>,
    /// 刈れると分かった一番上の層 (なければ usize::MAX)
    pr: usize,
    c: [u64; 10],
}

impl BoxDiag {
    fn new(lat: &Lat, perp: &[f64]) -> Self {
        let (n, ni) = (lat.bb.len(), lat.ni);
        let mut w = vec![vec![0.0f64; ni]; n];
        let mut acc = vec![0.0f64; ni];
        for i in 0..n {
            for j in 0..ni {
                acc[j] += lat.bs[i][j] * lat.bs[i][j] / lat.bb[i];
                w[i][j] = acc[j].sqrt();
            }
        }
        let mut u = vec![vec![0.0f64; ni]; n];
        if n > 0 {
            u[n - 1] = perp.iter().map(|v| -v).collect();
        }
        BoxDiag { u, cen: vec![0.0; n], w, pr: usize::MAX, c: [0; 10] }
    }
}

impl Drop for BoxDiag {
    fn drop(&mut self) {
        for (a, v) in LATBOX.iter().zip(self.c) {
            a.fetch_add(v, std::sync::atomic::Ordering::Relaxed);
        }
    }
}

impl Enum<'_> {
    /// 層 i の列挙。手間切れ・溢れで `false`。解を見つけたら `out` に入れて打ち切る。
    fn rec(&mut self, i: usize, rem: f64, bud: &mut Budget) -> bool {
        let lat = self.lat;
        let n = self.lam.len();
        let top = self.stale[i];
        // 手間はおよそナノ秒 (markshare1・2 の列挙で測った値に合わせた)
        let node_cost = 4 * (top.saturating_sub(i) as u64) + 24;
        if !bud.spend(node_cost) {
            return false;
        }
        // 診断 `ENOMOTO_MIP_DIAG_LATBOX`: この層に入った時点の u を作り、途中の層の箱の判定で刈れたかを数える
        if let Some(dg) = self.diag.as_mut() {
            if i + 1 < n {
                let d = self.lam[i + 1] as f64 - dg.cen[i + 1];
                let (lo_part, hi_part) = dg.u.split_at_mut(i + 1);
                let (ui, up) = (&mut lo_part[i], &hi_part[0]);
                for j in 0..lat.ni {
                    ui[j] = up[j] + d * lat.bs[i + 1][j];
                }
            }
            dg.c[0] += 1;
            dg.c[8] += node_cost;
            dg.c[9] += lat.ni as u64;
            if dg.pr == usize::MAX {
                let sr = rem.max(0.0).sqrt();
                if (0..lat.ni).any(|j| dg.u[i][j].abs() - sr * dg.w[i][j] > 1.0 + 1e-6) {
                    dg.pr = i;
                    dg.c[1] += 1;
                }
            }
            if dg.pr != usize::MAX {
                dg.c[2] += 1;
                dg.c[7] += node_cost;
            }
        }
        let r = self.rec_body(i, rem, top, bud);
        if let Some(dg) = self.diag.as_mut() {
            if dg.pr == i {
                dg.pr = usize::MAX;
            }
        }
        r
    }

    fn rec_body(&mut self, i: usize, rem: f64, top: usize, bud: &mut Budget) -> bool {
        let lat = self.lat;
        let n = self.lam.len();
        for j in (i + 1..=top.min(n - 1)).rev() {
            self.sums[i][j] = self.sums[i][j + 1] + lat.mu[j][i] * self.lam[j] as f64;
        }
        if i > 0 {
            self.stale[i - 1] = self.stale[i - 1].max(top);
        }
        self.stale[i] = i;
        let cen = self.tau[i] - if i + 1 < n { self.sums[i][i + 1] } else { 0.0 };
        if let Some(dg) = self.diag.as_mut() {
            dg.cen[i] = cen;
        }
        let rad = (rem / lat.bb[i]).sqrt();
        let (lo, hi) = ((cen - rad).ceil(), (cen + rad).floor());
        if lo > hi {
            return true;
        }
        if lo.abs() > 1e15 || hi.abs() > 1e15 {
            return false;
        }
        let (lo, hi) = (lo as i64, hi as i64);
        // 中心に近い順 (Schnorr–Euchner のジグザグ)
        let c0 = (cen.round() as i64).clamp(lo, hi);
        let mut step = 0i64;
        loop {
            let (va, vb) = (c0 + step, c0 - step);
            if va > hi && vb < lo {
                break;
            }
            let pair = [va, vb];
            let cands: &[i64] = if step == 0 { &pair[..1] } else { &pair[..] };
            for &v in cands {
                if v < lo || v > hi {
                    continue;
                }
                let dd = v as f64 - cen;
                let used = lat.bb[i] * dd * dd;
                if used > rem {
                    continue;
                }
                self.lam[i] = v;
                if i == 0 {
                    match self.leaf(bud) {
                        None => return false,
                        Some(true) => return true,
                        Some(false) => {}
                    }
                } else {
                    self.stale[i - 1] = self.stale[i - 1].max(i);
                    if !self.rec(i - 1, rem - used, bud) {
                        return false;
                    }
                    if self.out.is_some() {
                        return true;
                    }
                }
            }
            step += 1;
        }
        true
    }

    /// 葉: x を整数で作って箱を確かめる。手間切れで `None`、解なら `Some(true)` (`out` に入れる)。
    fn leaf(&mut self, bud: &mut Budget) -> Option<bool> {
        let (lat, mk) = (self.lat, self.mk);
        let n = self.lam.len();
        bud.leaves += 1;
        if !bud.spend((4 * n * lat.ni) as u64) {
            return None;
        }
        let mut x = vec![0i64; lat.ni];
        let in_pr = self.diag.as_ref().is_some_and(|d| d.pr != usize::MAX);
        if let Some(dg) = self.diag.as_mut() {
            dg.c[3] += 1;
            if in_pr {
                dg.c[4] += 1;
            }
            // 葉での y の式 (u[0] + (λ_0 − 中心_0) b*_0) と実際の D (x − 中心) の差の最大
            let d0 = self.lam[0] as f64 - dg.cen[0];
            let mut err = 0.0f64;
            for j in 0..lat.ni {
                let mut s = self.x0[j];
                for t in 0..n {
                    s += self.lam[t] as i128 * lat.k[t][j] as i128;
                }
                let y = (s as f64 - (mk.lo[j] + mk.up[j]) as f64 * 0.5) * lat.dsc[j];
                err = err.max((y - (dg.u[0][j] + d0 * lat.bs[0][j])).abs());
            }
            LATBOX_ERR.fetch_max(err.to_bits(), std::sync::atomic::Ordering::Relaxed);
        }
        for j in 0..lat.ni {
            let mut s = self.x0[j];
            for t in 0..n {
                s += self.lam[t] as i128 * lat.k[t][j] as i128;
            }
            if s < mk.lo[j] as i128 || s > mk.up[j] as i128 {
                if let Some(dg) = self.diag.as_mut() {
                    dg.c[5] += 1;
                }
                return Some(false);
            }
            x[j] = s as i64;
        }
        if in_pr {
            if let Some(dg) = self.diag.as_mut() {
                dg.c[6] += 1;
            }
        }
        self.out = Some(x);
        Some(true)
    }
}

/// Σ s' = k の分け方をすべて回す (`f` が `false` を返したら止めて `false`)。
fn compositions(sl: &[Slack], k: i64, f: &mut dyn FnMut(&[i64]) -> bool) -> bool {
    fn go(sl: &[Slack], idx: usize, left: i64, cur: &mut Vec<i64>, f: &mut dyn FnMut(&[i64]) -> bool) -> bool {
        if idx + 1 == sl.len() {
            if sl[idx].ub.is_some_and(|u| left > u) {
                return true;
            }
            cur.push(left);
            let r = f(cur);
            cur.pop();
            return r;
        }
        let top = sl[idx].ub.map_or(left, |u| u.min(left));
        for v in 0..=top {
            cur.push(v);
            let r = go(sl, idx + 1, left - v, cur, f);
            cur.pop();
            if !r {
                return false;
            }
        }
        true
    }
    go(sl, 0, k, &mut Vec::new(), f)
}

/// 層の本体。最適 (または実行不能) を証明できれば結果を返す。手間切れ・型に合わない・確かめに落ちたら `None`。
pub(crate) fn solve(p: &MipProblem, time_limit: f64, verbose: bool) -> Option<MipResult> {
    let frac = tunable!("ENOMOTO_T_MIP_HNFPRE_LAT_K_FRAC", 0.5, f64);
    // 時間の上限がない (無限・とても大きい) ときは `ENOMOTO_T_MIP_HNFPRE_LAT_K_NOTL_SECS` 秒 (既定 600) を上限の代わりにする
    let tl = if time_limit.is_finite() && time_limit < 1e6 { time_limit } else { tunable!("ENOMOTO_T_MIP_HNFPRE_LAT_K_NOTL_SECS", 600.0, f64) };
    let cap = (frac * tl * 1e9).max(0.0) as u64;
    solve_within(p, cap, tl, tunable!("ENOMOTO_T_MIP_HNFPRE_LAT_SECS", 2.0, f64), verbose)
}

/// [`solve`] の本体。`cap` は手間 (演算数) の上限、`tl` は全体の、`lat_tl` は格子の準備の、実時間の期限 (秒)。
/// 期限を長く取れば、諦めるかどうかは手間だけで決まり、台の混み具合で変わらない (テスト用)
fn solve_within(p: &MipProblem, cap: u64, tl: f64, lat_tl: f64, verbose: bool) -> Option<MipResult> {
    let t0 = std::time::Instant::now();
    let mk = detect(p)?;
    // 層の行は verbose か `ENOMOTO_MIP_LOG` のときだけ出す (既定で入るので、普段は黙る)。`ENOMOTO_MIP_HNFPRE_QUIET` で消える
    let quiet = !verbose && (env_str!("ENOMOTO_MIP_LOG").is_none() || env_str!("ENOMOTO_MIP_HNFPRE_QUIET").is_some());
    // 格子を作る手間 (LLL のおよその演算数 n_I² (n_I + m) の数十倍) と記憶 (同じ量の i128) が手間の上限に収まらなければ作らない
    let (ni, m) = (mk.int_cols.len() as f64, mk.a.len() as f64);
    if ni * ni * (ni + m) * 50.0 > cap as f64 {
        if !quiet {
            eprintln!("HNFPRE_LAT_K: markshare-type, {} integer columns, {} slacks, but the lattice is too large for the budget", mk.int_cols.len(), mk.slacks.len());
        }
        return None;
    }
    let lat = match build_lat(&mk, std::time::Instant::now() + std::time::Duration::from_secs_f64(lat_tl)) {
        Some(l) => l,
        None => {
            if !quiet {
                eprintln!("HNFPRE_LAT_K: markshare-type, {} integer columns, {} slacks, but the lattice was not built ({:.3}s)", mk.int_cols.len(), mk.slacks.len(), t0.elapsed().as_secs_f64());
            }
            return None;
        }
    };
    let lat_secs = t0.elapsed().as_secs_f64();
    let mut bud = Budget { used: 0, cap, deadline: t0 + std::time::Duration::from_secs_f64(tl.clamp(0.0, 1e7)), nodes: 0, leaves: 0 };
    // 最適な水準の上限: x を決めれば各行のスラックの使う量は行の残差の絶対値なので、k ≤ Σ_i max_{x ∈ 箱} |d_i − a_i x|。
    // スラックの上限が有限ならその和でも抑える。この上限までに解がなければ実行不能
    let mut kres: i128 = 0;
    for (i, row) in mk.a.iter().enumerate() {
        let (mut lo_s, mut up_s) = (0i128, 0i128);
        for (t, &a) in row.iter().enumerate() {
            let (l, u) = (a as i128 * mk.lo[t] as i128, a as i128 * mk.up[t] as i128);
            lo_s += l.min(u);
            up_s += l.max(u);
        }
        let dd = mk.d[i] as i128;
        kres += (dd - lo_s).abs().max((dd - up_s).abs());
    }
    let kres = kres.min(i64::MAX as i128 / 4) as i64;
    let kmax: i64 = mk.slacks.iter().try_fold(0i64, |a, s| s.ub.map(|u| a + u)).map_or(kres, |v| v.min(kres));
    let mut seen: HashSet<Vec<i64>> = HashSet::default();
    let mut ndp = 0u64;
    let mut k = 0i64;
    let mut sol: Option<(Vec<i64>, Vec<i64>)> = None;
    let mut aborted = false;
    while k <= kmax {
        let mut fail = false;
        let mut hit: Option<(Vec<i64>, Vec<i64>)> = None;
        compositions(&mk.slacks, k, &mut |sp: &[i64]| {
            let mut dp = mk.d.clone();
            for (s, &v) in mk.slacks.iter().zip(sp) {
                dp[s.row] -= s.sigma * v;
            }
            // 同じ右辺は一度だけ試す (表は記憶を抑えるため一定の大きさで空にする。空にしても試し直すだけで答えは変わらない)
            if seen.len() >= 1 << 20 {
                seen.clear();
            }
            if !seen.insert(dp.clone()) {
                return true;
            }
            ndp += 1;
            // 右辺 1 つの手間 (整数の消去・Babai の丸め・表の確保。markshare の大きさで測った値に合わせた)
            if !bud.spend(2000 + 8 * (lat.ni * (lat.k.len() + lat.r.len())) as u64 + 4 * (lat.m.len() * lat.r.len() * lat.r.len()) as u64) {
                fail = true;
                return false;
            }
            match find_x(&lat, &mk, &dp, &mut bud) {
                None => {
                    fail = true;
                    false
                }
                Some(None) => true,
                Some(Some(x)) => {
                    hit = Some((x, sp.to_vec()));
                    false
                }
            }
        });
        if fail {
            aborted = true;
            break;
        }
        if hit.is_some() {
            sol = hit;
            break;
        }
        k += 1;
    }
    let secs = t0.elapsed().as_secs_f64();
    if !quiet {
        eprintln!(
            "HNFPRE_LAT_K: {} integer columns, {} rows, {} slacks (cost {}), kernel {}, level k {} {}, rhs tried {}, nodes {}, leaves {}, ticks {:.3e}/{:.3e}, lattice {:.3}s, total {:.3}s",
            mk.int_cols.len(), mk.a.len(), mk.slacks.len(), mk.c, lat.k.len(), k,
            if aborted { "(gave up)" } else if sol.is_some() { "(optimal)" } else { "(infeasible)" },
            ndp, bud.nodes, bud.leaves, bud.used as f64, bud.cap as f64, lat_secs, secs
        );
    }
    if diag_latbox() {
        use std::sync::atomic::Ordering::Relaxed;
        let c: Vec<u64> = LATBOX.iter().map(|a| a.swap(0, Relaxed)).collect();
        let err = f64::from_bits(LATBOX_ERR.swap(0, Relaxed));
        eprintln!(
            "HNFPRE_LAT_K: DIAG_LATBOX: level k {k} {}, rhs tried {ndp}, nodes {} (cost {}), prunable subtrees {}, nodes in them {} (cost {}), leaves {} (box fail {}, in pruned subtrees {}), solutions in pruned subtrees {}, check columns {} (ni {}), leaf y error {:.3e}",
            if aborted { "gave up" } else if sol.is_some() { "optimal" } else { "infeasible" },
            c[0], c[8], c[1], c[2], c[7], c[3], c[5], c[4], c[6], c[9], mk.int_cols.len(), err
        );
    }
    if aborted {
        return None;
    }
    let Some((xi, sp)) = sol else {
        return Some(MipResult { status: MipStatus::Infeasible, x: None, objective: None, best_bound: f64::INFINITY, nodes: bud.nodes, lp_iterations: 0 });
    };
    let mut x = vec![0.0f64; p.n];
    for &(j, v) in &mk.fixed {
        x[j] = v;
    }
    for (t, &j) in mk.int_cols.iter().enumerate() {
        x[j] = xi[t] as f64;
    }
    for (s, &v) in mk.slacks.iter().zip(&sp) {
        x[s.col] = (s.lo + v) as f64;
    }
    if !p.is_feasible(&x, 1e-9) {
        eprintln!("HNFPRE_LAT_K: the solution is not feasible in the original problem; solving normally");
        return None;
    }
    let obj = p.objective(&x);
    Some(MipResult { status: MipStatus::Optimal, x: Some(x), objective: Some(obj), best_bound: obj, nodes: bud.nodes, lp_iterations: 0 })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 小さい markshare 型 (m 行 × n 列、係数 0〜99) を作る
    fn gen(m: usize, n: usize, seed: u64, two_sided: bool) -> MipProblem {
        let mut s = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let mut rnd = || {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s
        };
        let a: Vec<Vec<f64>> = (0..m).map(|_| (0..n).map(|_| (rnd() % 100) as f64).collect()).collect();
        let d: Vec<f64> = a.iter().map(|r| (r.iter().sum::<f64>() / 2.0).floor()).collect();
        let ns = if two_sided { 2 * m } else { m };
        let nt = n + ns;
        let mut col_lo = vec![0.0; nt];
        let mut col_up = vec![1.0; nt];
        let mut cost = vec![0.0; nt];
        let mut is_int = vec![true; nt];
        for v in 0..ns {
            col_up[n + v] = f64::INFINITY;
            cost[n + v] = 1.0;
            is_int[n + v] = false;
            col_lo[n + v] = 0.0;
        }
        let rows: Vec<Vec<(usize, f64)>> = (0..m)
            .map(|i| {
                let mut r: Vec<(usize, f64)> = (0..n).filter(|&j| a[i][j] != 0.0).map(|j| (j, a[i][j])).collect();
                r.push((n + i, 1.0));
                if two_sided {
                    r.push((n + m + i, -1.0));
                }
                r
            })
            .collect();
        MipProblem::from_rows(col_lo, col_up, cost, 0.0, 1.0, is_int, rows, d.clone(), d)
    }

    /// 総当たりの最適値 (片側のスラック: Σ (d − a x) で a x ≤ d、両側: Σ |d − a x|)
    fn brute(m: usize, n: usize, p: &MipProblem, two_sided: bool) -> f64 {
        let mut best = f64::INFINITY;
        for mask in 0u64..(1u64 << n) {
            let mut tot = 0.0;
            let mut ok = true;
            for i in 0..m {
                let mut s = 0.0;
                for &(j, a) in &p.rows[i] {
                    if j < n && mask >> j & 1 == 1 {
                        s += a;
                    }
                }
                let r = p.row_lo[i] - s;
                if r < 0.0 && !two_sided {
                    ok = false;
                    break;
                }
                tot += r.abs();
            }
            if ok {
                best = best.min(tot);
            }
        }
        best
    }

    #[test]
    fn small_markshare_matches_brute_force() {
        // 手間の上限は小さく (0.2 秒分の演算数)。実時間の期限は届かない長さ (1 日) にして、諦めるかどうかを手間だけで決める
        // (期限が 0.4 秒だったときは、混んだ台で解き切る数が足りずに落ちた)。諦めた (None) のは数えるだけ、答えを出したものは
        // 総当たりと一致すること
        let mut done = 0;
        let mut total = 0;
        for seed in 0..60u64 {
            for &two in &[false, true] {
                let (m, n) = (2 + (seed % 3) as usize, 8 + (seed % 9) as usize);
                let p = gen(m, n, seed, two);
                let want = brute(m, n, &p, two);
                total += 1;
                let Some(r) = solve_within(&p, 200_000_000, 86400.0, 86400.0, false) else { continue };
                done += 1;
                if want.is_finite() {
                    assert!(matches!(r.status, MipStatus::Optimal), "seed {seed} two {two}");
                    assert!((r.objective.unwrap() - want).abs() < 1e-9, "seed {seed} two {two}: {} vs {want}", r.objective.unwrap());
                    assert!(p.is_feasible(r.x.as_ref().unwrap(), 1e-9));
                } else {
                    assert!(matches!(r.status, MipStatus::Infeasible), "seed {seed}");
                }
            }
        }
        eprintln!("finished {done} of {total}");
        assert!(done * 10 >= total * 7, "finished {done} of {total}");
    }

    #[test]
    fn gives_up_without_budget() {
        // 手間の上限がほぼ 0 なら答えを出さない (途中の k で最適と言わない)
        let p = gen(4, 30, 7, false);
        assert!(solve(&p, 1e-7, false).is_none());
    }

    #[test]
    fn not_markshare_type() {
        // 費用のある整数列があれば型に合わない
        let mut p = gen(2, 8, 3, false);
        p.cost[0] = 1.0;
        assert!(detect(&p).is_none());
    }

    #[test]
    fn int_solve_basic() {
        let m = vec![vec![2i128, 0], vec![0, 3], vec![2, 3]];
        assert_eq!(int_solve(&m, &[4, 9, 13]).unwrap(), Some(vec![2, 3]));
        assert_eq!(int_solve(&m, &[4, 9, 12]).unwrap(), None);
        assert_eq!(int_solve(&m, &[3, 9, 12]).unwrap(), None);
    }
}
