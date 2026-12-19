//! `ENOMOTO_MIP_IBAGG` (既定で入る。2026-12-18 に既定化、利用者の判断。`0`・`off` で前の形。型ごとの調べの候補 D、analysis/typegap_20261214 の 3.3 節): 集約した結びつきの行
//! `Σ_i a_i x_i ≤ M·y + b` (x は連続、y は 0-1) を、列ごとの結びつき `x_k ≤ b_k + (u_k − b_k)·y` に分けたカットを根で足す。
//!
//! - 型 (行の形の一致だけで決め、数の閾値は置かない): 0-1 列がちょうど 1 本 (y) で、残りが全部連続列の行。不等式の向きをそろえた
//!   `Σ a_i x_i + c·y ≤ r` で、a_i > 0 (全部同じ向き) と c < 0、連続列の下限が全部有限。
//!   - y = 0 なら x_k ≤ b_k = (r − Σ_{i≠k} a_i lo_i) / a_k、y = 1 なら x_k ≤ (r − c − Σ_{i≠k} a_i lo_i) / a_k。
//! - u_k は、列の上限、y = 1 の上の値、x_k の入るほかの行から出る上限 (ほかの列の境界での最小の活動量から) の最小。
//!   - 施設配置の型 (neos-848589) では、列の上限は無限で、上限は需要の等式 Σ_j x_ij = d_i からしか出ない。
//!   - 列の上限が無限だと、プロービングの含意からの implied bound カット (separation.rs の `SRC_IMPLBD`) は作られない。
//! - カット `x_k − (u_k − b_k)·y ≤ b_k` は、y = 0 で x_k ≤ b_k、y = 1 で x_k ≤ u_k なので妥当。u_k ≤ b_k の組は作らない。
//! - 足し方は implied bound カットと同じ (`forced`、選びと平行度の判定を通さない)。LP 解で違反するものだけ。
//! - 組は前処理の後の問題 (分離器の `p`) の行と列の境界から一度だけ作る。列の境界は大域で締まるだけなので、作ったときの境界で妥当。

use super::problem::MipProblem;

/// 使うか。印がなければ入る (既定)。`0`・`off` で切る。
pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_IBAGG").map_or(true, |v| v != "0" && v != "off")
}

/// 分けた結びつき 1 本: `x_k − (u − b)·y ≤ b`。
#[derive(Clone, Copy, Debug)]
pub(super) struct Link {
    pub y: u32,
    pub k: u32,
    pub b: f64,
    pub u: f64,
}

/// 行 i の、列 k を除いた最小の活動量 (下限側) が有限なら、x_k の上限を返す (行の上限側から)。
fn row_upper_for(p: &MipProblem, i: usize, k: usize, ak: f64, minact_inf: usize, minact: f64) -> Option<f64> {
    // 行の上限 ≥ Σ a x: a_k > 0 なら x_k ≤ (row_up − minact_{−k}) / a_k
    // 行の下限 ≤ Σ a x: a_k < 0 なら −|a_k| x_k ≥ row_lo − maxact_{−k} → x_k ≤ (maxact_{−k} − row_lo) / |a_k| (呼び出し側で符号を反転して渡す)
    let (lo_k, up_k) = (p.col_lo[k], p.col_up[k]);
    let own = if ak > 0.0 { ak * lo_k } else { ak * up_k };
    let own_inf = !own.is_finite();
    let rest_inf = minact_inf - usize::from(own_inf);
    if rest_inf > 0 {
        return None;
    }
    let rest = if own_inf { minact } else { minact - own };
    let r = p.row_up[i];
    if !r.is_finite() || ak <= 0.0 {
        return None;
    }
    Some((r - rest) / ak)
}

/// 型に当たる行から、分けた結びつきの組を作る。
pub(super) fn links(p: &MipProblem) -> Vec<Link> {
    let (n, m) = (p.n, p.m);
    let is_bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0 && p.col_lo[j] < p.col_up[j];
    // 行ごとの最小の活動量 (上限の向き) と最大の活動量 (下限の向き): (有限な部分の和, 無限の項の数)
    let mut minact = vec![(0.0f64, 0usize); m];
    let mut maxact = vec![(0.0f64, 0usize); m];
    for i in 0..m {
        for &(j, a) in &p.rows[i] {
            let (lo, up) = (p.col_lo[j], p.col_up[j]);
            let (mn, mx) = if a > 0.0 { (a * lo, a * up) } else { (a * up, a * lo) };
            if mn.is_finite() { minact[i].0 += mn } else { minact[i].1 += 1 }
            if mx.is_finite() { maxact[i].0 += mx } else { maxact[i].1 += 1 }
        }
    }
    // 連続列の上限 (列の上限と、入る行から出る上限の最小)
    let mut ub_cache: Vec<f64> = vec![f64::NAN; n];
    let mut col_ub = |k: usize| -> f64 {
        if !ub_cache[k].is_nan() {
            return ub_cache[k];
        }
        let mut u = p.col_up[k];
        for &(i, a) in &p.cols[k] {
            if a > 0.0 {
                if let Some(v) = row_upper_for(p, i, k, a, minact[i].1, minact[i].0) {
                    u = u.min(v);
                }
            } else if a < 0.0 && p.row_lo[i].is_finite() {
                // −|a| x_k + rest ≥ row_lo → x_k ≤ (maxact_{−k} − row_lo) / |a|
                let own = a * p.col_lo[k];
                let own_inf = !own.is_finite();
                let rest_inf = maxact[i].1 - usize::from(own_inf);
                if rest_inf == 0 {
                    let rest = if own_inf { maxact[i].0 } else { maxact[i].0 - own };
                    u = u.min((rest - p.row_lo[i]) / (-a));
                }
            }
        }
        ub_cache[k] = u;
        u
    };
    let mut out = Vec::new();
    for i in 0..m {
        let row = &p.rows[i];
        if row.len() < 2 {
            continue;
        }
        let ybin: Vec<&(usize, f64)> = row.iter().filter(|&&(j, _)| is_bin(j)).collect();
        if ybin.len() != 1 || row.iter().any(|&(j, _)| p.is_int[j] && !is_bin(j)) {
            continue;
        }
        let (y, cy) = *ybin[0];
        // 向きをそろえる: 上限の向き (s = 1) と下限の向き (s = −1、−row ≤ −row_lo)
        for (s, r) in [(1.0f64, p.row_up[i]), (-1.0f64, -p.row_lo[i])] {
            if !r.is_finite() {
                continue;
            }
            let c = s * cy;
            if c >= 0.0 {
                continue;
            }
            let conts: Vec<(usize, f64)> = row.iter().filter(|&&(j, _)| j != y).map(|&(j, a)| (j, s * a)).collect();
            if conts.iter().any(|&(j, a)| a <= 0.0 || !p.col_lo[j].is_finite() || p.is_int[j]) {
                continue;
            }
            let lo_sum: f64 = conts.iter().map(|&(j, a)| a * p.col_lo[j]).sum();
            for &(k, a) in &conts {
                if p.col_lo[k] == p.col_up[k] {
                    continue;
                }
                let rest = lo_sum - a * p.col_lo[k];
                let b = (r - rest) / a;
                let u1 = (r - c - rest) / a;
                let u = u1.min(col_ub(k));
                if !u.is_finite() || u <= b + 1e-9 * (1.0 + b.abs()) {
                    continue;
                }
                out.push(Link { y: y as u32, k: k as u32, b, u });
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 施設配置の小さな型: x_1 + x_2 ≤ 10 y、x_1 = 3 (需要)、x_2 ≤ 4 (列の上限)。分けた結びつきは x_1 ≤ 3 y と x_2 ≤ 4 y。
    #[test]
    fn facility_links() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 3], vec![inf, 4.0, 1.0], vec![0.0; 3], 0.0, 1.0, vec![false, false, true],
            vec![vec![(0, 1.0), (1, 1.0), (2, -10.0)], vec![(0, 1.0)]], vec![-inf, 3.0], vec![0.0, 3.0]);
        let l = links(&p);
        assert_eq!(l.len(), 2);
        for lk in &l {
            assert_eq!(lk.y, 2);
            assert_eq!(lk.b, 0.0);
            let want = if lk.k == 0 { 3.0 } else { 4.0 };
            assert!((lk.u - want).abs() < 1e-12, "{lk:?}");
        }
    }

    /// 0-1 列が 2 本ある行・係数の向きが混ざる行は型に当たらない。
    #[test]
    fn not_the_type() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 4], vec![5.0, 5.0, 1.0, 1.0], vec![0.0; 4], 0.0, 1.0, vec![false, false, true, true],
            vec![vec![(0, 1.0), (2, -10.0), (3, -10.0)], vec![(0, 1.0), (1, -1.0), (2, -10.0)]], vec![-inf, -inf], vec![0.0, 0.0]);
        assert!(links(&p).is_empty());
    }
}
