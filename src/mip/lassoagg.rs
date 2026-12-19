//! 試作 `ENOMOTO_MIP_LASSOAGG` (既定オフ、analysis/lassoagg_20261204): 経路集約で足す行を、境界に乗らない連続変数
//! (bad column) を消す ℓ0 最小化の lasso 近似として LP で決める (Xu, Mexi, Bestuzheva, "Sparsity-driven Aggregation of
//! Mixed Integer Programs", arXiv:2502.01192, 2025 の式 (13) と Algorithm 3 の第 1 段)。
//!
//! 論文の値をそのまま使った所 (新しい決め打ちは足していない):
//! - lasso の重み: 列 j の重み w_j は境界からの距離 bdd(x̃_j) (論文の式 (6)・(8))、行 i の重み w'_i は LP 解での行のすき間
//!   b_i − A_i x̃ (論文の式 (13))。正則化の係数はほかに無い (論文も重みは境界からの距離とすき間そのもの)。
//! - bad column の数の上限 50 本、使える行の上限 5000 本 (論文 6.1 節)。
//! - 始点の行は、それまでの集約に使われていない行だけ (論文 6.1 節の 1 つ目の違い)。
//!
//! 作らなかった所: 第 2 段の重み付けの反復 (式 (14)・(15)) は、密度の閾値 η と式 (15) の ε の値が論文に無いので入れていない
//! (入れると新しい決め打ちが要る)。そのため論文の MAXAGGR (根 6) は使わない (1 始点 1 集約)。
//!
//! LP は |J| 本 (≤ 50) の等式の小さな LP なので、ここで密な逆行列を持つ改訂単体法で解く (乱数も共有の状態も使わないので、
//! スレッド数に依らず同じ答えになる)。

use std::sync::atomic::{AtomicU64, Ordering};

/// `ENOMOTO_MIP_LASSOAGG`: `1` で根の経路集約 (HiGHS の移植と Marchand–Wolsey 型の両方) を lasso の集約に置き換える。
/// `a` で両方を残したまま lasso の集約を足す。`g` は `1` と同じだが bad column を始点に依らず全体で選ぶ (最初に試した形)。
/// `s` は伸びが鈍って止める判定 (根の停滞の規則・木の中の 1.01 倍の規則) が出たときだけ、止める代わりに lasso の集約を足したラウンドを
/// 1 回入れ、同じ規則で伸びていなければ止める (利用者の案、2026-12-04)。既定 (未設定・`0`) では使わない
pub(super) fn mode() -> Option<char> {
    env_str!("ENOMOTO_MIP_LASSOAGG").and_then(|s| s.chars().next()).filter(|&c| c != '0')
}

/// 論文 6.1 節: bad column の数の上限
pub(super) const MAX_BAD: usize = 50;
/// 論文 6.1 節: 使える行の数の上限
pub(super) const MAX_ROWS: usize = 5000;

/// 診断 `ENOMOTO_MIP_LASSOAGG_LOG`: 集約行の bad column の数などを数える (既定の経路集約でも数える)
pub(super) fn log_on() -> bool {
    env_str!("ENOMOTO_MIP_LASSOAGG_LOG").is_some()
}

/// 数え: [0] 集約行の数 (カットの生成に渡した行)、[1] 集約行に残った bad column の数の和、[2] 集約に使った行の数の和、
/// [3] LP を解いた数、[4] LP が解けなかった数、[5] 単体法の反復の和。0 = HiGHS の移植、1 = Marchand–Wolsey 型、2 = lasso
static STATS: [[AtomicU64; 6]; 3] = [const { [const { AtomicU64::new(0) }; 6] }; 3];

pub(super) fn note(kind: usize, nbad: usize, nrows: usize) {
    STATS[kind][0].fetch_add(1, Ordering::Relaxed);
    STATS[kind][1].fetch_add(nbad as u64, Ordering::Relaxed);
    STATS[kind][2].fetch_add(nrows as u64, Ordering::Relaxed);
}

pub(super) fn note_lp(ok: bool, iters: usize) {
    STATS[2][if ok { 3 } else { 4 }].fetch_add(1, Ordering::Relaxed);
    STATS[2][5].fetch_add(iters as u64, Ordering::Relaxed);
}

/// 数えの累計を 1 行で出す (`ENOMOTO_MIP_LASSOAGG_LOG`)
pub(super) fn report() {
    let names = ["pathh", "path", "lasso"];
    let mut s = String::from("LASSOAGG");
    for (k, nm) in names.iter().enumerate() {
        let v: Vec<u64> = STATS[k].iter().map(|a| a.load(Ordering::Relaxed)).collect();
        let d = v[0].max(1) as f64;
        s += &format!(" {nm}: rows {} bad {:.3} used {:.3}", v[0], v[1] as f64 / d, v[2] as f64 / d);
        if k == 2 {
            s += &format!(" lp {} fail {} iters {}", v[3], v[4], v[5]);
        }
    }
    eprintln!("{s}");
}

/// lasso の LP (論文の式 (13)):
///   min Σ_j w_j |μ_j| + Σ_k c_k λ_k   s.t.  μ_j = Σ_k A_kj λ_k (j < nj)、λ ≥ 0、λ_{k0} ≥ 1
/// `cols[k]` は λ_k の列 ((j, A_kj)、j < nj)、`cost[k]` は c_k (行のすき間)、`w[j]` は w_j (境界からの距離)。
/// `skip` の列は使わない (始点の行の反対の向き)。λ を返す (解けなければ `None`)。2 つ目は反復の数
pub(super) fn solve_lasso(nj: usize, cols: &[Vec<(usize, f64)>], cost: &[f64], w: &[f64], k0: usize, skip: Option<usize>, max_iter: usize) -> (Option<Vec<f64>>, usize) {
    // λ_{k0} = 1 + λ'_{k0} と置くと、等式は Σ_k A_kj λ_k − μ⁺_j + μ⁻_j = −A_{k0 j} (μ = μ⁺ − μ⁻)。
    // 変数の番号: 0..K が λ、K..K+nj が μ⁺、K+nj..K+2nj が μ⁻
    const TOL: f64 = 1e-9;
    let kk = cols.len();
    let m = nj;
    let mut b = vec![0.0f64; m];
    for &(j, a) in &cols[k0] {
        b[j] -= a;
    }
    let col_of = |q: usize, out: &mut Vec<(usize, f64)>| {
        out.clear();
        if q < kk {
            out.extend_from_slice(&cols[q]);
        } else if q < kk + m {
            out.push((q - kk, -1.0));
        } else {
            out.push((q - kk - m, 1.0));
        }
    };
    let cost_of = |q: usize| -> f64 {
        if q < kk {
            cost[q]
        } else if q < kk + m {
            w[q - kk]
        } else {
            w[q - kk - m]
        }
    };
    // 初めの基底: 行 j ごとに μ⁻_j (b_j ≥ 0) か μ⁺_j (b_j < 0)
    let mut basis: Vec<usize> = (0..m).map(|j| if b[j] >= 0.0 { kk + m + j } else { kk + j }).collect();
    let mut is_basic = vec![false; kk + 2 * m];
    for &q in &basis {
        is_basic[q] = true;
    }
    // B の逆行列 (密、行優先) を基底から作り直す
    let mut binv = vec![0.0f64; m * m];
    let mut colbuf: Vec<(usize, f64)> = Vec::new();
    let reinvert = |basis: &[usize], binv: &mut Vec<f64>, colbuf: &mut Vec<(usize, f64)>| -> bool {
        let mut a = vec![0.0f64; m * m];
        for (r, &q) in basis.iter().enumerate() {
            col_of(q, colbuf);
            for &(j, v) in colbuf.iter() {
                a[j * m + r] = v;
            }
        }
        binv.iter_mut().for_each(|v| *v = 0.0);
        for i in 0..m {
            binv[i * m + i] = 1.0;
        }
        // ガウス・ジョルダン (部分ピボット)
        for c in 0..m {
            let mut piv = c;
            for r in c + 1..m {
                if a[r * m + c].abs() > a[piv * m + c].abs() {
                    piv = r;
                }
            }
            if a[piv * m + c].abs() < 1e-12 {
                return false;
            }
            if piv != c {
                for t in 0..m {
                    a.swap(piv * m + t, c * m + t);
                    binv.swap(piv * m + t, c * m + t);
                }
            }
            let d = a[c * m + c];
            for t in 0..m {
                a[c * m + t] /= d;
                binv[c * m + t] /= d;
            }
            for r in 0..m {
                if r != c {
                    let f = a[r * m + c];
                    if f != 0.0 {
                        for t in 0..m {
                            a[r * m + t] -= f * a[c * m + t];
                            binv[r * m + t] -= f * binv[c * m + t];
                        }
                    }
                }
            }
        }
        true
    };
    if !reinvert(&basis, &mut binv, &mut colbuf) {
        return (None, 0);
    }
    let mut xb: Vec<f64> = (0..m).map(|r| (0..m).map(|j| binv[r * m + j] * b[j]).sum()).collect();
    let mut pi = vec![0.0f64; m];
    let mut alpha = vec![0.0f64; m];
    let mut degen = 0usize;
    let mut since_inv = 0usize;
    let mut iters = 0usize;
    loop {
        if iters >= max_iter {
            return (None, iters);
        }
        // π = c_B^T B^{-1}
        for j in 0..m {
            pi[j] = (0..m).map(|r| cost_of(basis[r]) * binv[r * m + j]).sum();
        }
        // 入る列: 被約費用が最も負のもの (退化の続く間は番号の最も小さいもの、Bland の規則で巡回を避ける)
        let bland = degen > m;
        let mut enter: Option<(usize, f64)> = None;
        for q in 0..kk + 2 * m {
            if is_basic[q] || Some(q) == skip {
                continue;
            }
            let d = if q < kk {
                cost[q] - cols[q].iter().map(|&(j, a)| pi[j] * a).sum::<f64>()
            } else if q < kk + m {
                w[q - kk] + pi[q - kk]
            } else {
                w[q - kk - m] - pi[q - kk - m]
            };
            if d < -TOL * (1.0 + cost_of(q).abs()) {
                if bland {
                    enter = Some((q, d));
                    break;
                }
                if enter.is_none_or(|(_, bd)| d < bd) {
                    enter = Some((q, d));
                }
            }
        }
        let Some((q, _)) = enter else { break };
        col_of(q, &mut colbuf);
        for r in 0..m {
            alpha[r] = colbuf.iter().map(|&(j, v)| binv[r * m + j] * v).sum();
        }
        // 比の検定 (同じ比なら基底の変数の番号の小さい方)
        let mut leave: Option<(usize, f64)> = None;
        for r in 0..m {
            if alpha[r] > TOL {
                let t = xb[r].max(0.0) / alpha[r];
                if leave.is_none_or(|(lr, lt)| t < lt - 1e-12 || (t <= lt + 1e-12 && basis[r] < basis[lr])) {
                    leave = Some((r, t));
                }
            }
        }
        // 目的は下に有界 (費用はすべて非負) なので、ここに来るのは数値の誤差だけ
        let Some((r, t)) = leave else { return (None, iters) };
        degen = if t <= 1e-12 { degen + 1 } else { 0 };
        for i in 0..m {
            if i != r {
                xb[i] -= t * alpha[i];
            }
        }
        xb[r] = t;
        let pv = alpha[r];
        for c in 0..m {
            binv[r * m + c] /= pv;
        }
        for i in 0..m {
            if i != r && alpha[i] != 0.0 {
                let f = alpha[i];
                for c in 0..m {
                    binv[i * m + c] -= f * binv[r * m + c];
                }
            }
        }
        is_basic[basis[r]] = false;
        basis[r] = q;
        is_basic[q] = true;
        iters += 1;
        since_inv += 1;
        // 誤差がたまらないよう、m 回の更新ごとに逆行列を作り直す
        if since_inv >= m.max(1) {
            since_inv = 0;
            if !reinvert(&basis, &mut binv, &mut colbuf) {
                return (None, iters);
            }
            for i in 0..m {
                xb[i] = (0..m).map(|j| binv[i * m + j] * b[j]).sum();
            }
        }
    }
    let mut lam = vec![0.0f64; kk];
    for (r, &q) in basis.iter().enumerate() {
        if q < kk {
            lam[q] = xb[r].max(0.0);
        }
    }
    lam[k0] += 1.0;
    (Some(lam), iters)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 論文の例 1・2: 3 行 (7a)〜(7c)、bad column は x2・x3、すき間は 0。どの行から始めても λ ∝ (1, 1, 2) で x2・x3 が消える
    #[test]
    fn paper_example() {
        // 行 k の列: (j, A_kj)、j = 0 が x2、1 が x3
        let cols = vec![vec![(0, 1.0), (1, -2.0 / 3.0)], vec![(0, -1.0 / 3.0), (1, -4.0 / 3.0)], vec![(0, -1.0 / 3.0), (1, 1.0)]];
        let cost = vec![0.0; 3];
        let w = vec![1.0, 1.0];
        for k0 in 0..3 {
            let (lam, _) = solve_lasso(2, &cols, &cost, &w, k0, None, 1000);
            let lam = lam.unwrap();
            assert!(lam[k0] >= 1.0 - 1e-9);
            for j in 0..2 {
                let mu: f64 = (0..3).map(|k| cols[k].iter().filter(|t| t.0 == j).map(|t| t.1 * lam[k]).sum::<f64>()).sum();
                assert!(mu.abs() < 1e-9, "k0 {k0} j {j} mu {mu} lam {lam:?}");
            }
            let s = lam[0];
            assert!((lam[1] / s - 1.0).abs() < 1e-9 && (lam[2] / s - 2.0).abs() < 1e-9, "{lam:?}");
        }
    }

    /// すき間の費用が大きい行は使わない (消すより残す方が安い)
    #[test]
    fn slack_penalty() {
        let cols = vec![vec![(0, 1.0)], vec![(0, -1.0)]];
        let w = vec![1.0];
        let (lam, _) = solve_lasso(1, &cols, &[0.0, 5.0], &w, 0, None, 100);
        assert_eq!(lam.unwrap(), vec![1.0, 0.0]);
        let (lam, _) = solve_lasso(1, &cols, &[0.0, 0.5], &w, 0, None, 100);
        assert_eq!(lam.unwrap(), vec![1.0, 1.0]);
        // 反対の向きを使わない
        let (lam, _) = solve_lasso(1, &cols, &[0.0, 0.0], &w, 0, Some(1), 100);
        assert_eq!(lam.unwrap(), vec![1.0, 0.0]);
    }
}
