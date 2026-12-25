//! `ENOMOTO_MIP_CLRSYM` (2026-12-12 から既定で入。`0`・`off` で切。親 HEAD5 経由の利用者の依頼・判断、記録は analysis/clrsym_20261212)。
//!
//! 色の入れ替えの対称性 (グラフの彩色・辺彩色、同じ箱への割当など) を、前処理の一番前で構造から見つけて固定する。
//! 生成元の探索 ([`super::symmetry`]) は、色の互換とグラフの自己同型が混ざった生成元を返すことがあり (chromaticindex)、
//! そのときは完全オービトープとして見つからない。ここでは生成元に頼らず、行の形から色の組を作り、組の入れ替えが
//! 問題の自己同型であることを直接確かめる。
//!
//! 1. 分割の行: 等式 Σ x = 1 で、係数が全て 1、列が全て 0-1、長さ s (3 以上) の行。一番多い長さの行を選び、互いに素であること。
//! 2. 色の組: 分割の行でない行に一緒に出る列を同じ組にまとめる (union-find)。同じ分割の行の 2 列を含む行はまとめに使わない
//!    (色をまたぐ行)。各組が、どの分割の行からもちょうど 1 列ずつ持ち、組が s 個であること。分割の行の外の列で組に入るもの
//!    (色を使うかの列など) は、組ごとに同じ数 (0 か 1) であること。
//! 3. 確かめ: 組 c と c+1 を入れ替える置換 (分割の行ごとに 2 列を入れ替え、外の列も入れ替える) が、費用・上下限・整数性と
//!    行 (係数・左右の辺ごと) を保つこと。隣の互換が全て通れば、組の上の対称群 S_s が問題の自己同型の群に入る。
//! 4. 固定: 同じ組で同時に 1 になれない分割の行の対 (衝突) を、まとめに使った行のうち「組の列が高々 1 つしか 1 になれない」行から読む。
//!    互いに衝突する分割の行の組 (クリーク) C (高々 s 行) を貪欲に選び、C の i 番目の行の組 i の列を 1 に固定する。
//!    正しさ: どの実行可能解でも C の行は違う組に入る (S_s の像の行も問題の行なので、衝突はどの組でも成り立つ)。組を入れ替えれば
//!    同じ目的の値でこの形の解になる。よって固定した問題 P' の最適値は元の問題と同じで、P' の解は元の問題の解。
//!
//! 固定は問題の上下限に入れ、以後は P' を解く。後の対称性の検出は P' の上下限を保つ置換だけを見つけるので、木・LP の対称性の
//! 扱いと矛盾しない。P' の固定は実行可能解の全部では成り立たないので、知識の倉庫には sym の札を付ける ([`applied`])。
use super::problem::MipProblem;
use std::cell::Cell;
use crate::fixhash::{HashMap, HashSet};

/// `ENOMOTO_MIP_CLRSYM` (既定で入。`0`・`off` で切)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_CLRSYM").map_or(true, |v| v != "0" && v != "off") && !super::sumcut::lossless()
}

thread_local! {
    /// 今の求解で固定を入れたか ([`front`] が置く)
    static APPLIED: Cell<bool> = const { Cell::new(false) };
}

/// 今の求解で固定を入れたか (知識の倉庫に sym の札を付けるため)
pub(crate) fn applied() -> bool {
    APPLIED.with(|a| a.get())
}

/// 見つけた色の組
#[derive(Debug, Clone)]
pub(crate) struct Classes {
    /// 組の数
    pub s: usize,
    /// 分割の行 (行番号) と、その行の組ごとの列 (`mat[r][c]` は行 `prows[r]` の組 `c` の列)
    pub prows: Vec<usize>,
    pub mat: Vec<Vec<usize>>,
    /// 分割の行の外で組に入る列 (組ごとに高々 1 列。なければ空)
    pub outside: Vec<usize>,
    /// 衝突する分割の行のクリーク (`prows` の位置)
    pub clique: Vec<usize>,
}

fn find(uf: &mut [usize], mut x: usize) -> usize {
    while uf[x] != x {
        uf[x] = uf[uf[x]];
        x = uf[x];
    }
    x
}

fn binary(p: &MipProblem, j: usize) -> bool {
    p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0
}

/// 行の比べの鍵 (列・係数のビット、左右の辺のビット)
fn row_key(row: &[(usize, f64)], lo: f64, up: f64) -> (Vec<(usize, u64)>, u64, u64) {
    let mut v: Vec<(usize, u64)> = row.iter().map(|&(j, a)| (j, a.to_bits())).collect();
    v.sort_unstable();
    (v, lo.to_bits(), up.to_bits())
}

/// 置換 `f` が問題の自己同型か (費用・上下限・整数性・行)。`keys` は全部の行の鍵の集合
fn is_automorphism(p: &MipProblem, f: &[usize], keys: &HashSet<(Vec<(usize, u64)>, u64, u64)>) -> bool {
    for j in 0..p.n {
        let t = f[j];
        if t == j {
            continue;
        }
        if p.cost[j] != p.cost[t] || p.col_lo[j] != p.col_lo[t] || p.col_up[j] != p.col_up[t] || p.is_int[j] != p.is_int[t] {
            return false;
        }
    }
    let mut moved = vec![false; p.n];
    for j in 0..p.n {
        moved[j] = f[j] != j;
    }
    for i in 0..p.m {
        if !p.rows[i].iter().any(|&(j, _)| moved[j]) {
            continue;
        }
        let img: Vec<(usize, f64)> = p.rows[i].iter().map(|&(j, a)| (f[j], a)).collect();
        if !keys.contains(&row_key(&img, p.row_lo[i], p.row_up[i])) {
            return false;
        }
    }
    true
}

/// 色の組を見つけて確かめる (見つからなければ `None`)
pub(crate) fn detect(p: &MipProblem) -> Option<Classes> {
    let n = p.n;
    // 1. 分割の行
    let is_part = |i: usize| -> bool {
        let r = &p.rows[i];
        r.len() >= 3 && (p.row_lo[i] - 1.0).abs() < 1e-12 && (p.row_up[i] - 1.0).abs() < 1e-12 && r.iter().all(|&(j, a)| a == 1.0 && binary(p, j))
    };
    let mut by_len: HashMap<usize, Vec<usize>> = HashMap::default();
    for i in 0..p.m {
        if is_part(i) {
            by_len.entry(p.rows[i].len()).or_default().push(i);
        }
    }
    let (&s, _) = by_len.iter().max_by_key(|&(&s, v)| (v.len(), s))?;
    let prows = by_len.remove(&s)?;
    if prows.len() < 2 {
        return None;
    }
    let mut prow_of = vec![usize::MAX; n];
    for (r, &i) in prows.iter().enumerate() {
        for &(j, _) in &p.rows[i] {
            if prow_of[j] != usize::MAX {
                return None;
            }
            prow_of[j] = r;
        }
    }
    let mut is_prow = vec![false; p.m];
    for &i in &prows {
        is_prow[i] = true;
    }
    // 2. 色の組 (union-find)。まとめに使った行を控える (衝突の読み取りに使う)
    let mut uf: Vec<usize> = (0..n).collect();
    let mut used_rows: Vec<usize> = Vec::new();
    let mut seen: Vec<usize> = Vec::new();
    for i in 0..p.m {
        if is_prow[i] {
            continue;
        }
        let r = &p.rows[i];
        seen.clear();
        seen.extend(r.iter().filter(|&&(j, _)| prow_of[j] != usize::MAX).map(|&(j, _)| prow_of[j]));
        if seen.is_empty() {
            continue;
        }
        seen.sort_unstable();
        if seen.windows(2).any(|w| w[0] == w[1]) {
            continue;
        }
        let j0 = r[0].0;
        for &(j, _) in r.iter().skip(1) {
            let (x, y) = (find(&mut uf, j), find(&mut uf, j0));
            if x != y {
                uf[x] = y;
            }
        }
        used_rows.push(i);
    }
    // 組の番号は最初の分割の行の列の順
    let mut cls: HashMap<usize, usize> = HashMap::default();
    for (c, &(j, _)) in p.rows[prows[0]].iter().enumerate() {
        if cls.insert(find(&mut uf, j), c).is_some() {
            return None;
        }
    }
    let mut mat: Vec<Vec<usize>> = Vec::with_capacity(prows.len());
    for &i in &prows {
        let mut line = vec![usize::MAX; s];
        for &(j, _) in &p.rows[i] {
            let c = *cls.get(&find(&mut uf, j))?;
            if line[c] != usize::MAX {
                return None;
            }
            line[c] = j;
        }
        mat.push(line);
    }
    // 分割の行の外で組に入る列
    let mut outs: Vec<Vec<usize>> = vec![Vec::new(); s];
    for j in 0..n {
        if prow_of[j] == usize::MAX {
            if let Some(&c) = cls.get(&find(&mut uf, j)) {
                outs[c].push(j);
            }
        }
    }
    let m_out = outs[0].len();
    if m_out > 1 || outs.iter().any(|o| o.len() != m_out) {
        return None;
    }
    let outside: Vec<usize> = outs.iter().flat_map(|o| o.iter().copied()).collect();
    // 3. 確かめ: 隣の組の入れ替え
    let keys: HashSet<(Vec<(usize, u64)>, u64, u64)> = (0..p.m).map(|i| row_key(&p.rows[i], p.row_lo[i], p.row_up[i])).collect();
    for c in 0..s - 1 {
        let mut f: Vec<usize> = (0..n).collect();
        for line in &mat {
            f[line[c]] = line[c + 1];
            f[line[c + 1]] = line[c];
        }
        if m_out == 1 {
            f[outside[c]] = outside[c + 1];
            f[outside[c + 1]] = outside[c];
        }
        if !is_automorphism(p, &f, &keys) {
            return None;
        }
    }
    // 4. 衝突: まとめに使った行で、分割の行の列の係数が全て正で、分割の行の外の列の最小の寄与を引いた右辺が、係数の最小の 2 倍に届かない
    //    (同時に 1 になれるのは高々 1 列) もの。その行に出る分割の行どうしが衝突する
    let mut adj: Vec<HashSet<usize>> = vec![HashSet::default(); prows.len()];
    let mut best_row: Option<Vec<usize>> = None;
    for &i in &used_rows {
        if !p.row_up[i].is_finite() {
            continue;
        }
        let r = &p.rows[i];
        let mut amin = f64::INFINITY;
        let mut rest = 0.0;
        let mut ok = true;
        let mut rs: Vec<usize> = Vec::new();
        for &(j, a) in r {
            if prow_of[j] != usize::MAX {
                if a <= 0.0 {
                    ok = false;
                    break;
                }
                amin = amin.min(a);
                rs.push(prow_of[j]);
            } else {
                rest += (a * p.col_lo[j]).min(a * p.col_up[j]);
            }
        }
        if !ok || rs.len() < 2 || !rest.is_finite() || p.row_up[i] - rest >= 2.0 * amin - 1e-9 {
            continue;
        }
        for a in 0..rs.len() {
            for b in a + 1..rs.len() {
                adj[rs[a]].insert(rs[b]);
                adj[rs[b]].insert(rs[a]);
            }
        }
        if best_row.as_ref().map_or(true, |b| rs.len() > b.len()) {
            best_row = Some(rs);
        }
    }
    // クリーク: 一番長い衝突の行から始め、全員と衝突する行を貪欲に足す (高々 s 行)。なければ分割の行 1 つだけ
    let mut clique: Vec<usize> = best_row.unwrap_or_else(|| vec![0]);
    clique.truncate(s);
    if clique.len() < s {
        let mut cand: Vec<usize> = adj[clique[0]].iter().copied().filter(|r| !clique.contains(r)).collect();
        cand.sort_unstable();
        for r in cand {
            if clique.len() >= s {
                break;
            }
            if clique.iter().all(|&q| adj[q].contains(&r)) {
                clique.push(r);
            }
        }
    }
    Some(Classes { s, prows, mat, outside, clique })
}

/// 前処理の一番前で色の組を見つけ、クリークの行を違う組に固定した問題を返す (見つからなければ `None`)。
/// [`applied`] の印もここで置く
pub(crate) fn front(p: &MipProblem, verbose: bool) -> Option<MipProblem> {
    APPLIED.with(|a| a.set(false));
    let t0 = std::time::Instant::now();
    let Some(c) = detect(p) else {
        if verbose {
            eprintln!("MIP: CLRSYM: no color classes ({:.3}s)", t0.elapsed().as_secs_f64());
        }
        return None;
    };
    let mut q = p.clone();
    let mut fixed = 0usize;
    for (k, &r) in c.clique.iter().enumerate() {
        let j = c.mat[r][k];
        if q.col_up[j] < 1.0 {
            // 固定できない (上限が 0)。対称性の確かめで上下限はそろっているはずなので、ここには来ない
            return None;
        }
        if q.col_lo[j] < 1.0 {
            q.col_lo[j] = 1.0;
            fixed += 1;
        }
    }
    if verbose {
        eprintln!(
            "MIP: CLRSYM: {} classes on {} partition rows ({} outside columns), clique {} rows, fixed {fixed} columns to 1 ({:.3}s)",
            c.s,
            c.prows.len(),
            c.outside.len(),
            c.clique.len(),
            t0.elapsed().as_secs_f64()
        );
    }
    if fixed == 0 {
        return None;
    }
    APPLIED.with(|a| a.set(true));
    Some(q)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 三角形 (辺 3 本) の辺彩色を 3 色で: x_{e,k} (9 列) と c_k (3 列)。辺ごとに Σ_k x = 1、頂点と色ごとに x_{e1,k} + x_{e2,k} ≤ c_k
    fn triangle() -> MipProblem {
        let x = |e: usize, k: usize| e * 3 + k;
        let c = |k: usize| 9 + k;
        let mut rows = Vec::new();
        let mut lo = Vec::new();
        let mut up = Vec::new();
        for e in 0..3 {
            rows.push((0..3).map(|k| (x(e, k), 1.0)).collect::<Vec<_>>());
            lo.push(1.0);
            up.push(1.0);
        }
        // 頂点 v の辺: 0 = {0, 2}, 1 = {0, 1}, 2 = {1, 2}
        for (a, b) in [(0, 2), (0, 1), (1, 2)] {
            for k in 0..3 {
                let mut r = vec![(x(a, k), 1.0), (x(b, k), 1.0), (c(k), -1.0)];
                r.sort_by_key(|t| t.0);
                rows.push(r);
                lo.push(f64::NEG_INFINITY);
                up.push(0.0);
            }
        }
        let n = 12;
        let cost: Vec<f64> = (0..n).map(|j| if j >= 9 { 1.0 } else { 0.0 }).collect();
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, lo, up)
    }

    #[test]
    fn triangle_classes_and_clique() {
        let p = triangle();
        let c = detect(&p).expect("color classes");
        assert_eq!(c.s, 3);
        assert_eq!(c.prows.len(), 3);
        assert_eq!(c.outside.len(), 3);
        // 3 辺は互いに隣り合う (クリーク 3)
        assert_eq!(c.clique.len(), 3);
        let q = front(&p, false).expect("fixed");
        assert!(applied());
        let ones: usize = (0..9).filter(|&j| q.col_lo[j] == 1.0).count();
        assert_eq!(ones, 3);
        // 固定した 3 列は違う組 (列番号 mod 3 が違う)
        let mut ks: Vec<usize> = (0..9).filter(|&j| q.col_lo[j] == 1.0).map(|j| j % 3).collect();
        ks.sort_unstable();
        assert_eq!(ks, vec![0, 1, 2]);
    }

    #[test]
    fn broken_symmetry_is_rejected() {
        // 色 0 を使う費用だけ変えると、組の入れ替えは自己同型でない
        let mut p = triangle();
        p.cost[9] = 2.0;
        assert!(detect(&p).is_none());
        // 片方の辺の色 2 を上限 0 にしても同じ
        let mut p = triangle();
        p.col_up[2] = 0.0;
        assert!(detect(&p).is_none());
    }
}
