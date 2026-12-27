//! `ENOMOTO_MIP_VBLIFT` (**2026-12-14 に `lmg` を既定にした (利用者の決定)。`=0`・`off` で前の形 (切)**、analysis/vblift_20261214・analysis/waihi_20261211): 0-1 の列どうしの変数の上限の行 `x ≤ y` を使って、
//! 片側の行から y の項を落とす (HiGHS 1.16 の前処理の「Implied variable bound aggregation」と同じ考え)。
//!
//! `≤` の形の行 `Σ a_k w_k + Σ_{x ∈ X} a_x x + a_y y ≤ b` で、`a_y > 0`、X は `x ≤ y` の行がある 0-1 列 (行の中のもの) の集まり、
//! 残り (y と X を除いた項) の最大活動量 M が `M ≤ b − a_y` のとき、y を落として右辺を `b − a_y` にする。
//! - y = 1: 元の行と同じ。
//! - y = 0: `x ≤ y` から X の列はみな 0 で、元の行は `Σ a_k w_k ≤ b`、新しい行は `Σ a_k w_k ≤ b − a_y` で、どちらも M の条件で成り立つ。
//!
//! どちらでも整数解の集合は変わらない (`x ≤ y` の行は残す)。列の値は変えないので後処理は要らない。
//! LP の緩和は、y を 1 より小さくして行を緩める抜け道がなくなる分だけ締まる。neos-4532248-waihi では
//! `z − c y − c x ≥ −c` (z は目的の連続の列) が `z ≥ c x` になり、前処理の後の LP が 0.37 → 5 (HiGHS の前処理の後と同じ) になる。

//!
//! 値の文字 (`1` は `lm`):
//! - `g` (門、`l`・`m` と一緒に): まとめた行が 1 本もなければ `l`・`m` の書き換えを全部捨てる。まとめた行があっても、`l` の書き換えは
//!   `m` のまとめに使われた行だけ残し、ほかの行は元に戻す (境界・LP を変えない書き換えで道筋だけ変わるのを避ける。gfd-schedulen180f7d50m30k18 は
//!   `l` の 10 項だけで、根の LP は変わらず 4T で約 2 割遅くなっていた)。固定の数のしきい値は使わない (HEAD5 の指示)。
//! - `l`: 上の持ち上げ ([`lift`])。
//! - `m`: 変数の下限の行 `z ≥ c_i x_i` (z は 0-1 でない列、x_i は 0-1) のうち、x_i がクリーク (どの 2 つも同時に 1 になれない) に入るものを
//!   1 本の `z ≥ Σ c_i x_i` にまとめる ([`merge`])。1 つしか 1 になれないので整数解は変わらず、LP は締まる。waihi では持ち上げの後に
//!   `z ≥ c_i x_i` が 8 万本でき、x_i は等式 `y = Σ x_i` (y は 0-1) で 1 つまでしか 1 にならない。HiGHS の前処理はこの形で
//!   82512 行を除き、LP が 7.5 になる。

use crate::presolve::rowerr;

/// 使うか (未設定は `lmg`、`=0`・`off` で切)
pub(crate) fn on() -> bool {
    env_def!("ENOMOTO_MIP_VBLIFT", "lmg").is_some()
}

/// 値の文字 `c` が入っているか (`1` は全部)
pub(crate) fn has(c: char) -> bool {
    env_def!("ENOMOTO_MIP_VBLIFT", "lmg").is_some_and(|v| v == "1" || v.contains(c))
}

/// `rows` (列, 係数) と両辺 `row_lo`・`row_up`、列の境界 `lo`・`up`、整数か `is_int` について持ち上げる。
/// 戻り値は (書き換えた行の数, 落とした項の数, 見つけた `x ≤ y` の行の数)
pub(crate) fn lift(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &[f64], up: &[f64], is_int: &[bool]) -> (usize, usize, usize) {
    let bin = |j: usize| is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    // 含意 `x = 1 → y = 1` (x ≤ y、x・y は 0-1) を行から集める: vub[y] = x の並び (整列済み)。
    // `≤` の形の行 (等式・範囲制約は両側) で、x の係数 a_x > 0、y の係数 a_y < 0 のとき、x と y を除いた残りの最小活動量 m について
    // `m + a_x > b` なら x = 1、y = 0 は実行不能 (waihi の `y = Σ x_i` の等式や `x − y ≤ 0` の行)。1 行で調べる組の数は
    // `ENOMOTO_T_MIP_VBLIFT_PAIRS` (10000) まで
    let n = lo.len();
    let mut vub: Vec<Vec<usize>> = vec![Vec::new(); n];
    let mut nvub = 0usize;
    let pair_cap = tunable!("ENOMOTO_T_MIP_VBLIFT_PAIRS", 10000usize, usize);
    for i in 0..rows.len() {
        if rows[i].len() < 2 {
            continue;
        }
        let err = rowerr::logic(&rows[i]);
        for sg in [1.0f64, -1.0] {
            let b = if sg > 0.0 { row_up[i] } else { -row_lo[i] } + err;
            if !b.is_finite() {
                continue;
            }
            // 最小活動量 (無限の項の数も数える)
            let mut minact = 0.0f64;
            let mut ninf = 0usize;
            for &(j, a) in &rows[i] {
                let a = sg * a;
                let v = if a > 0.0 { lo[j] } else { up[j] };
                if v.is_finite() {
                    minact += a * v;
                } else {
                    ninf += 1;
                }
            }
            if ninf > 0 {
                continue;
            }
            let xs: Vec<(usize, f64)> = rows[i].iter().map(|&(j, a)| (j, sg * a)).filter(|&(j, a)| a > 0.0 && bin(j)).collect();
            let ys: Vec<(usize, f64)> = rows[i].iter().map(|&(j, a)| (j, sg * a)).filter(|&(j, a)| a < 0.0 && bin(j)).collect();
            if !xs.is_empty() && !ys.is_empty() {
                let k = xs.len() * ys.len();
                super::dyncount_cuts::tally(super::dyncount_cuts::VBLIFT_PAIRS, false, k <= pair_cap && k > pair_cap / 2, k > pair_cap && k <= 2 * pair_cap);
            }
            if xs.is_empty() || ys.is_empty() || xs.len() * ys.len() > pair_cap {
                continue;
            }
            let tol = 1e-9 * (1.0 + b.abs()).max(minact.abs());
            for &(y, ay) in &ys {
                // y = 0 にした最小活動量 (y の最小の寄与 ay を外す)
                let m_y0 = minact - ay;
                for &(x, ax) in &xs {
                    // x の最小の寄与は 0 (下限 0)。x = 1 で ax を足す
                    if m_y0 + ax > b + tol {
                        vub[y].push(x);
                        nvub += 1;
                    }
                }
            }
        }
    }
    if nvub == 0 {
        return (0, 0, 0);
    }
    for v in vub.iter_mut() {
        v.sort_unstable();
        v.dedup();
    }
    let (mut nrows, mut nterms) = (0usize, 0usize);
    for i in 0..rows.len() {
        if rows[i].len() < 3 {
            continue;
        }
        let (l, u) = (row_lo[i], row_up[i]);
        let sg = if u.is_finite() && !l.is_finite() {
            1.0
        } else if l.is_finite() && !u.is_finite() {
            -1.0
        } else {
            continue;
        };
        let mut b = if sg > 0.0 { u } else { -l };
        // 桁落ちした行の誤差: 項を落とす判定は右辺がその分小さいかもしれないとみて、書き換えた行へ引き継ぐ
        let err = rowerr::logic(&rows[i]);
        let mut changed = false;
        let mut k = 0;
        while k < rows[i].len() {
            let (y, ay) = (rows[i][k].0, sg * rows[i][k].1);
            if !(ay > 0.0) || !bin(y) || vub[y].is_empty() {
                k += 1;
                continue;
            }
            // 残り (y と X を除いた項) の最大活動量
            let mut m = 0.0f64;
            let mut nx = 0usize;
            let mut finite = true;
            for (t, &(j, a)) in rows[i].iter().enumerate() {
                if t == k {
                    continue;
                }
                if vub[y].binary_search(&j).is_ok() {
                    nx += 1;
                    continue;
                }
                let a = sg * a;
                let v = if a > 0.0 { up[j] } else { lo[j] };
                if !v.is_finite() {
                    finite = false;
                    break;
                }
                m += a * v;
            }
            let tol = 1e-9 * (1.0 + b.abs()).max(m.abs());
            if finite && nx > 0 && m + err <= b - ay + tol {
                rows[i].remove(k);
                b -= ay;
                nterms += 1;
                changed = true;
                continue;
            }
            k += 1;
        }
        if changed {
            nrows += 1;
            b += rowerr::rewritten(&rows[i], err);
            if sg > 0.0 {
                row_up[i] = b;
            } else {
                row_lo[i] = -b;
            }
        }
    }
    (nrows, nterms, nvub)
}

/// 変数の下限の行 `z ≥ c_i x_i` を、x_i のクリークごとに `z ≥ Σ c_i x_i` にまとめる (`m`)。まとめた行は 1 本目の行に書き、
/// 残りの行は空 (両辺が無限) にする。戻り値は (まとめた後の行の数, 空にした行の数, まとめに使った行の印)
pub(crate) fn merge(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &[f64], up: &[f64], is_int: &[bool]) -> (usize, usize, Vec<bool>) {
    let bin = |j: usize| is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    let n = lo.len();
    // 変数の下限の行: x ごとに (z, 行, c)
    let mut vlb: Vec<Vec<(usize, usize, f64)>> = vec![Vec::new(); n];
    let mut nvlb = 0usize;
    for i in 0..rows.len() {
        if rows[i].len() != 2 {
            continue;
        }
        let sg = if row_up[i].is_finite() && !row_lo[i].is_finite() {
            1.0
        } else if row_lo[i].is_finite() && !row_up[i].is_finite() {
            -1.0
        } else {
            continue;
        };
        let b = if sg > 0.0 { row_up[i] } else { -row_lo[i] };
        if b.abs() > 1e-12 {
            continue;
        }
        let (e0, e1) = ((rows[i][0].0, sg * rows[i][0].1), (rows[i][1].0, sg * rows[i][1].1));
        // ≤ の形で −a z + c' x ≤ 0 (a > 0、c' > 0、x は 0-1、z は 0-1 でない)
        let ((z, az), (x, ax)) = if bin(e1.0) && !bin(e0.0) { (e0, e1) } else if bin(e0.0) && !bin(e1.0) { (e1, e0) } else { continue };
        if !(az < 0.0 && ax > 0.0) {
            continue;
        }
        vlb[x].push((z, i, ax / -az));
        nvlb += 1;
    }
    if nvlb < 2 {
        return (0, 0, vec![false; rows.len()]);
    }
    let mut used = vec![false; rows.len()];
    let (mut nmerged, mut ncleared) = (0usize, 0usize);
    let nrows = rows.len();
    for i in 0..nrows {
        for sg in [1.0f64, -1.0] {
            let b = if sg > 0.0 { row_up[i] } else { -row_lo[i] } + rowerr::logic(&rows[i]);
            if !b.is_finite() || rows[i].len() < 2 {
                continue;
            }
            let mut minact = 0.0f64;
            let mut fin = true;
            for &(j, a) in &rows[i] {
                let a = sg * a;
                let v = if a > 0.0 { lo[j] } else { up[j] };
                if !v.is_finite() {
                    fin = false;
                    break;
                }
                minact += a * v;
            }
            if !fin {
                continue;
            }
            // クリーク: 係数が (b − 最小活動量) / 2 を越える正の 0-1 列 (どの 2 つも 1 にすると行が破れる)
            let half = 0.5 * (b - minact);
            let tol = 1e-9 * (1.0 + b.abs()).max(minact.abs());
            let clique: Vec<usize> = rows[i].iter().filter(|&&(j, a)| sg * a > half + tol && bin(j) && !vlb[j].is_empty()).map(|&(j, _)| j).collect();
            if clique.len() < 2 {
                continue;
            }
            // z ごとに、まだ使っていない変数の下限の行を集める
            let mut by_z: std::collections::BTreeMap<usize, Vec<(usize, usize, f64)>> = std::collections::BTreeMap::new();
            for &x in &clique {
                for &(z, r, c) in &vlb[x] {
                    if !used[r] && r != i {
                        by_z.entry(z).or_default().push((x, r, c));
                    }
                }
            }
            for (z, mut g) in by_z {
                // 同じ x が 2 回入らないように (x ごとに一番きつい c の行を 1 本)
                g.sort_by(|a, b| a.0.cmp(&b.0).then(b.2.total_cmp(&a.2)));
                g.dedup_by_key(|e| e.0);
                if g.len() < 2 {
                    continue;
                }
                let r0 = g[0].1;
                let mut row = vec![(z, -1.0)];
                // x は 1 つしか 1 にならないので、まとめた行の誤差は元の行 (z の係数で割った形) の誤差の最大
                let mut err = 0.0f64;
                for &(x, r, c) in &g {
                    let az = rows[r].iter().find(|t| t.0 == z).map_or(1.0, |t| t.1.abs());
                    err = err.max(rowerr::logic(&rows[r]) / az);
                    row.push((x, c));
                    used[r] = true;
                    if r != r0 {
                        rows[r].clear();
                        row_lo[r] = f64::NEG_INFINITY;
                        row_up[r] = f64::INFINITY;
                        ncleared += 1;
                    }
                }
                row_lo[r0] = f64::NEG_INFINITY;
                row_up[r0] = rowerr::rewritten(&row, err);
                rows[r0] = row;
                nmerged += 1;
            }
        }
    }
    (nmerged, ncleared, used)
}

#[cfg(test)]
mod tests {
    use super::{lift, merge};

    /// z ≥ 3 x1、z ≥ 5 x2、x1 + x2 ≤ 1 から z ≥ 3 x1 + 5 x2
    #[test]
    fn merges_vlb_rows_on_a_clique() {
        let mut rows = vec![vec![(0, -1.0), (1, 3.0)], vec![(0, 1.0), (2, -5.0)], vec![(1, 1.0), (2, 1.0)]];
        let mut lo = vec![f64::NEG_INFINITY, 0.0, f64::NEG_INFINITY];
        let mut up = vec![0.0, f64::INFINITY, 1.0];
        let (m, c, _) = merge(&mut rows, &mut lo, &mut up, &[0.0, 0.0, 0.0], &[f64::INFINITY, 1.0, 1.0], &[false, true, true]);
        assert_eq!((m, c), (1, 1));
        assert_eq!(rows[0], vec![(0, -1.0), (1, 3.0), (2, 5.0)]);
        assert_eq!((lo[0], up[0]), (f64::NEG_INFINITY, 0.0));
        assert!(rows[1].is_empty());
    }

    /// waihi の形: z − c y − c x ≥ −c と x − y ≤ 0 から z − c x ≥ 0
    #[test]
    fn lifts_big_m_row() {
        let mut rows = vec![vec![(0, 1.0), (1, -5.0), (2, -5.0)], vec![(2, 1.0), (1, -1.0)]];
        let mut lo = vec![-5.0, f64::NEG_INFINITY];
        let mut up = vec![f64::INFINITY, 0.0];
        let (r, t, v) = lift(&mut rows, &mut lo, &mut up, &[0.0, 0.0, 0.0], &[f64::INFINITY, 1.0, 1.0], &[false, true, true]);
        assert_eq!((r, t, v), (1, 1, 1));
        assert_eq!(rows[0], vec![(0, 1.0), (2, -5.0)]);
        assert_eq!(lo[0], 0.0);
    }

    /// 残りの最大活動量が足りないと落とさない (y = 0 で行が成り立たない)
    #[test]
    fn keeps_when_rest_can_violate() {
        // −z + 5 y + 5 x + w ≤ 5、w ∈ [0, 1]: y = 0、x = 0 で −z + w ≤ 5 は成り立つが、落とした後の −z + w ≤ 0 は z = 0、w = 1 で破れる
        let mut rows = vec![vec![(0, -1.0), (1, 5.0), (2, 5.0), (3, 1.0)], vec![(2, 1.0), (1, -1.0)]];
        let mut lo = vec![f64::NEG_INFINITY, f64::NEG_INFINITY];
        let mut up = vec![5.0, 0.0];
        let (r, t, _) = lift(&mut rows, &mut lo, &mut up, &[0.0, 0.0, 0.0, 0.0], &[f64::INFINITY, 1.0, 1.0, 1.0], &[false, true, true, false]);
        assert_eq!((r, t), (0, 0));
        assert_eq!(rows[0].len(), 4);
    }

    /// 全部の 0-1 点で、持ち上げの前後の行 (と x ≤ y) の実行可能性が同じ
    #[test]
    fn keeps_integer_feasible_set() {
        // 2 y + 3 x1 − x2 + w ≤ 4 (w ∈ {0, 1, 2} 整数)、x1 ≤ y
        let orig = vec![(1usize, 2.0), (2usize, 3.0), (3usize, -1.0), (4usize, 1.0)];
        let mut rows = vec![orig.clone(), vec![(2, 1.0), (1, -1.0)]];
        let mut lo = vec![f64::NEG_INFINITY, f64::NEG_INFINITY];
        let mut up = vec![4.0, 0.0];
        let clo = [0.0, 0.0, 0.0, 0.0, 0.0];
        let cup = [0.0, 1.0, 1.0, 1.0, 2.0];
        lift(&mut rows, &mut lo, &mut up, &clo, &cup, &[true; 5]);
        let ev = |r: &[(usize, f64)], x: &[f64]| r.iter().map(|&(j, a)| a * x[j]).sum::<f64>();
        for y in 0..2 {
            for x1 in 0..2 {
                for x2 in 0..2 {
                    for w in 0..3 {
                        let x = [0.0, y as f64, x1 as f64, x2 as f64, w as f64];
                        if x1 > y {
                            continue;
                        }
                        assert_eq!(ev(&orig, &x) <= 4.0 + 1e-9, ev(&rows[0], &x) <= up[0] + 1e-9, "{x:?}");
                    }
                }
            }
        }
    }
}
