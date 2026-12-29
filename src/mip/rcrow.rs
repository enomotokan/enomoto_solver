//! `ENOMOTO_MIP_RCROW` (2026-12-12 から既定 `re`、`0`・`off` で切。analysis/rcrow_20261208・analysis/lcglprow_20261211): 木と並行に走る LCG ([`super::lcgthread`]) に、被約費用の行を
//! 線形の制約として持たせる。
//!
//! - 行: LP の双対値 y と被約費用 d = c − Aᵀy から `Σ_j d_j x_j ≤ U − Σ_i y_i b_i`。U は打ち切り値 (定数項なし、木と同じ式
//!   [`super::solver::prune_limit_of`] で締めた値)、b_i は y_i > 0 なら行の下限、y_i < 0 なら上限 (等式の行はどちらでも同じ)。
//!   c x = d x + yᵀ A x ≥ d x + yᵀ b が A x の範囲の全ての点で成り立つので、c x ≤ U の点は全てこの行を満たす。変数の境界の双対値は
//!   d の中に残る (境界を使わない) ので、ノードの LP から作っても大域で正しい (打ち切り値を前提に)。LP の行が局所の行を含むときは作らない。
//! - 数値: [`build`] で安全に丸める。数値誤差の見積もり (Σ |y_i| (1 + |b_i|) + Σ |d_j| (1 + |境界_j|)) × 1e-9 を右辺の余裕に足し、
//!   2 の冪 σ (係数の最大が 2^26 前後) を掛けて、整数の列は大域の境界で補って係数を切り下げる (x = l + y、y ≥ 0 なら
//!   σ d x ≥ σ d l + ⌊σ d⌋ y。上の境界なら ⌈σ d⌉ で同じ形)。連続の列・両側の境界が無限の整数の列は σ d のまま。
//!   丸めの差の項の和の誤差も余裕に足す。係数が全部整数で連続の列がなければ、右辺は余裕を足してから切り下げる ([`super::linlearn::LinPool::retarget`])。
//! - 右辺の締め直し: 行は (係数, σ, base) で持ち、右辺は σ U − base。LCG のスレッドが区切りの頭で今の打ち切り値で締め直す。
//! - 取る元: 根の LP (カットの前と後) と、木のノードの LP のうち打ち切り値で刈ったもの (下界と打ち切り値の差が 0 以下)。
//!   どのスレッドからでも共有の受け渡し箱 ([`super::lcgthread::Shared`]) に入れる。
//! - 取り分 (閾値なし): 行を作る秒の和が、(LCG の伝播で外の行が使われた数 + 1) / (それ + LCG の矛盾の数 + 1) × (求解の秒 × スレッド数) 以下のときだけ作る。
//! - 伝播と理由は LINLEARN の溜め ([`super::linlearn::LinPool`]) をそのまま使う (上限と捨て方は (使われた数 + 1) / LBD)。

use super::problem::MipProblem;

/// 切り替え (`ENOMOTO_MIP_RCROW`、既定 `re`)
pub(crate) fn on() -> bool {
    src_on() || super::regprobe::has('w') || super::solver::rootlpp('w')
}

/// 根の LP・双対の証明から行を作るか (`ENOMOTO_MIP_RCROW`)。[`on`] は受け渡しの道 (試作 `ENOMOTO_MIP_REGPROBE` の `w` も使う)
pub(crate) fn src_on() -> bool {
    val().is_some()
}

/// `ENOMOTO_MIP_RCROW` の値。未設定なら既定の `re` (根の LP だけ + 根の終わりの後の取り替え。利用者の判断で 2026-12-12 から既定、
/// analysis/lcglprow_20261211 の rcre: lcgproof 1T 0.991・4T 0.990、P58 1T 1.003・4T 1.010)。`0`・`off`・空なら切 (`None`、前の形)
fn val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_RCROW", "re").filter(|v| !v.is_empty())
}

/// `ENOMOTO_MIP_RCROW` の値の文字 (親の依頼 LCGLPROW、analysis/lcglprow_20261211。どの値でも行は作る。文字は組み合わせてよい):
/// - `r`: 根の LP (カットの前と後) の行だけにする (打ち切り値で刈ったノードの LP からは作らない)
/// - `e`: 木の最初の根のノード (深さ 0) の LP からも作る。根の終わりの固定 (被約費用の固定・ROOTLPP など) が入った後の LP なので、
///   根のカットのループの終わりの行より締まった行になりうる。同じ係数の行は溜めの指紋で重ならない
pub(crate) fn has(c: char) -> bool {
    val().is_some_and(|v| v.contains(c))
}

/// 外から LCG に渡す行 `Σ coefs x ≤ scale U − base` (U は定数項なしの打ち切り値)。`int_rhs` なら係数が全部整数で連続の列がない
/// (右辺を切り下げてよい)。`err` は右辺の計算の誤差の見積もりの相対の倍率 (切り下げの前に足す余裕に使う)
#[derive(Clone, Debug)]
pub(crate) struct RcRow {
    pub coefs: Vec<(usize, f64)>,
    pub scale: f64,
    pub base: f64,
    pub int_rhs: bool,
}

/// 密な被約費用 `d` (列の数だけ) と定数 `konst` = Σ y_i b_i、誤差の見積もり `err` (許容を掛ける前) から、安全に丸めた行を作る。
/// 列の境界は問題の境界 (`p.col_lo`・`p.col_up`。LCG の始めの定義域より広いので、どこでも正しい)。作れなければ `None`
pub(crate) fn build(p: &MipProblem, d: &[f64], konst: f64, err: f64) -> Option<RcRow> {
    build_sparse(p, d.iter().copied().enumerate().take(p.n), konst, err)
}

/// [`build`] の、(列, 係数) の並びから作る形 (試作 `ENOMOTO_MIP_LEAFROW` の葉の行も使う)
pub(crate) fn build_sparse(p: &MipProblem, d: impl Iterator<Item = (usize, f64)> + Clone, konst: f64, err: f64) -> Option<RcRow> {
    let tol = tunable!("ENOMOTO_T_MIP_PROOF_NUM_TOL", 1e-9, f64);
    let mut err = err;
    let mut dmax = 0.0f64;
    for (j, dj) in d.clone() {
        if dj == 0.0 {
            continue;
        }
        // 誤差の見積もりに使う境界 (最小活動量の側)。無限なら見積もれないので作らない
        let b = if dj > 0.0 { p.col_lo[j] } else { p.col_up[j] };
        if !b.is_finite() {
            return None;
        }
        err += dj.abs() * (1.0 + b.abs());
        dmax = dmax.max(dj.abs());
    }
    if dmax == 0.0 || !konst.is_finite() || !err.is_finite() {
        return None;
    }
    // 元の行: Σ d x ≤ U − (konst − err·tol)
    let base0 = konst - err * tol;
    // σ: 係数の最大が 2^26 前後になる 2 の冪 (掛けても誤差が出ない)
    let sigma = 2f64.powi(26 - dmax.log2().ceil() as i32);
    let mut coefs = Vec::new();
    // 丸めの差の項 (σ d_j − 係数) × 境界 の和と、その絶対値の和 (誤差の見積もり)
    let mut adj = 0.0f64;
    let mut adj_abs = 0.0f64;
    let mut int_rhs = true;
    for (j, dj) in d.clone() {
        if dj == 0.0 {
            continue;
        }
        let sd = sigma * dj;
        let (l, u) = (p.col_lo[j], p.col_up[j]);
        if p.is_int[j] && l.is_finite() {
            // x = l + y: σ d x ≥ σ d l + ⌊σ d⌋ (x − l) = ⌊σ d⌋ x + (σ d − ⌊σ d⌋) l
            let f = sd.floor();
            let t = (sd - f) * l;
            adj += t;
            adj_abs += t.abs() + sd.abs() * l.abs();
            if f != 0.0 {
                coefs.push((j, f));
            }
        } else if p.is_int[j] && u.is_finite() {
            // x = u − y: σ d x ≥ ⌈σ d⌉ x + (σ d − ⌈σ d⌉) u
            let h = sd.ceil();
            let t = (sd - h) * u;
            adj += t;
            adj_abs += t.abs() + sd.abs() * u.abs();
            if h != 0.0 {
                coefs.push((j, h));
            }
        } else {
            int_rhs = false;
            coefs.push((j, sd));
        }
    }
    if coefs.is_empty() {
        return None;
    }
    // Σ coefs x ≤ σ (U − base0) − adj。adj の和の丸め誤差は安全側 (右辺を広げる) に寄せる
    let adj_err = adj_abs * (coefs.len() as f64 + 2.0) * f64::EPSILON;
    let base = sigma * base0 + adj - adj_err - (sigma * base0).abs() * 4.0 * f64::EPSILON;
    if !base.is_finite() {
        return None;
    }
    Some(RcRow { coefs, scale: sigma, base, int_rhs })
}

/// 打ち切り値 `u` (定数項なし) のときの行の右辺。係数が整数なら、余裕 (右辺の大きさの 1e-12 倍と 1e-9) を足してから切り下げる
pub(crate) fn rhs_at(scale: f64, base: f64, int_rhs: bool, u: f64) -> f64 {
    let r = scale * u - base;
    if int_rhs && r.is_finite() {
        (r + 1e-12 * r.abs() + 1e-9).floor()
    } else {
        r + 4.0 * f64::EPSILON * (scale * u).abs().max(base.abs())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(n: usize, is_int: Vec<bool>, lo: Vec<f64>, up: Vec<f64>, cost: Vec<f64>) -> MipProblem {
        debug_assert_eq!(n, is_int.len());
        MipProblem::from_rows(lo, up, cost, 0.0, 1.0, is_int, Vec::new(), Vec::new(), Vec::new())
    }

    /// 丸めた行は、元の行 Σ d x ≤ U − konst を満たす整数の点 (境界の中) を全部満たす
    #[test]
    fn rcrow_rounding_keeps_all_points() {
        let mut s = 12345u64;
        let mut rnd = || {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s
        };
        let mut checked = 0usize;
        for _ in 0..300 {
            let n = 1 + (rnd() % 4) as usize;
            let is_int: Vec<bool> = (0..n).map(|_| rnd() % 4 != 0).collect();
            let lo: Vec<f64> = (0..n).map(|_| -((rnd() % 3) as f64)).collect();
            let up: Vec<f64> = (0..n).map(|j| lo[j] + (rnd() % 4) as f64).collect();
            let d: Vec<f64> = (0..n).map(|_| ((rnd() % 2001) as f64 - 1000.0) / 37.0).collect();
            let konst = ((rnd() % 200) as f64 - 100.0) / 7.0;
            let p = prob(n, is_int.clone(), lo.clone(), up.clone(), vec![0.0; n]);
            let Some(r) = build(&p, &d, konst, 0.0) else { continue };
            for &u in &[-5.0, 0.0, 3.3, 10.0] {
                let rhs = rhs_at(r.scale, r.base, r.int_rhs, u);
                // 格子の点 (連続の列は境界と中点) を全部回る
                let pts: Vec<Vec<f64>> = (0..n).map(|j| if is_int[j] { (lo[j] as i64..=up[j] as i64).map(|v| v as f64).collect() } else { vec![lo[j], 0.5 * (lo[j] + up[j]), up[j]] }).collect();
                let mut idx = vec![0usize; n];
                loop {
                    let x: Vec<f64> = (0..n).map(|j| pts[j][idx[j]]).collect();
                    let orig: f64 = (0..n).map(|j| d[j] * x[j]).sum();
                    if orig <= u - konst {
                        let a: f64 = r.coefs.iter().map(|&(j, c)| c * x[j]).sum();
                        assert!(a <= rhs + 1e-9 * (1.0 + rhs.abs()), "x {x:?} d {d:?} konst {konst} u {u}: {a} > {rhs} ({r:?})");
                        checked += 1;
                    }
                    let mut k = 0;
                    while k < n {
                        idx[k] += 1;
                        if idx[k] < pts[k].len() {
                            break;
                        }
                        idx[k] = 0;
                        k += 1;
                    }
                    if k == n {
                        break;
                    }
                }
            }
        }
        assert!(checked > 1000, "{checked}");
    }
}
