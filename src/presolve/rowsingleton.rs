//! RowSingleton (行シングルトン): 非零係数がちょうど 1 個の等式行 `coeff * x_j = rhs` から
//! `x_j = rhs / coeff` を直接固定し、その行を削除する。
//!
//! - 行内に他の変数がないので、`colsingleton`/`doubleton` のような代入の記録は不要。
//! - `dualfix` (コスト符号による固定) や `propagate::extract_bounds` (`G` の単変数行のみを扱う)
//!   とは別物で、こちらは `A` の等式行だけを見る。
//! - 固定値が変数の `[lb, ub]` の外にあれば、境界を黙って上書きせず実行不能として報告する。
//!   ただし、はみ出しが丸めの範囲 (`TOL * (1 + |値|)`) なら値のまま、実行可能性許容誤差
//!   (`ROWSINGLETON_CLAMP_TOL * max(|値|, 1)`) 以内なら境界へクランプして固定する (作業 #9)。

use crate::sparse::{FaerCsr, csr_from_rows, csr_is_canonical, csr_row_iter};
use crate::params::presolve::{ROWSINGLETON_CLAMP_TOL, TOL};
use super::infeas_tol;

/// [`fix_singleton_equalities`] の結果。
pub struct RowSingletonResult {
    /// シングルトン行を除いた後の等式行列 `A`
    pub a: FaerCsr,
    /// `a` に対応する右辺
    pub b: Vec<f64>,
    /// このパスで固定した変数の `(j, 値)`
    pub fixes: Vec<(usize, f64)>,
    /// 値の精度が丸めの許容を越えるので固定せず、境界だけを締めた変数の `(j, 下限, 上限)` (行は外す)
    pub bounds: Vec<(usize, f64, f64)>,
    /// 固定値が境界外になり実行不能と判明したか (true のとき他フィールドは空)
    pub infeasible: bool,
}

/// `A` の行を 1 回だけ走査し、シングルトン等式行を固定・削除する (連鎖はしない)。
///
/// 固定後に新たにシングルトンになった行は、呼び出し側の次のラウンドで拾われる
/// (`colsingleton` と同じ「1 パスのみ」方針)。
///
/// - `n`: 列数
/// - `a`, `b`: 等式制約 `A x = b`
/// - `lb`, `ub`: 変数の現在の境界 (実行不能判定に使用)
/// - `scale`: 行ごとの右辺の丸め誤差の尺度 (直前の foldfixed が返す `|元の右辺| + Σ|移した項|`、無ければ `None`)。
///   1 列の行 `a x = b` の値 `b / a` の誤差を `δ = 4 ε (|b| + scale) / |a|` と見積もり、`δ` が伝播の絶対の許容 (`PROPAGATE_EPS`) を
///   越えるときは固定せず、境界を `[値 - δ, 値 + δ]` と交わるところまで締めて行を外す (HIGHSFIX、analysis/highsfix_20261211)。
///   小さい係数の行が固定列を移した桁落ちの残りで 1 列になると、値は真の値から大きくずれ (fuzz_smallcoef 種 287: x8 = 1e6 が
///   999999.999999988)、その値での固定が他の等式を通して 0 付近の整数列に 1.2e-8 の交差を生み、実行可能な問題を実行不能にした。相対の許容では誤差 1.5e-6 は
///   値 1e6 の丸めの内だが、別の行で桁落ちすると絶対の誤差のまま残るので、絶対の許容と比べる。`ENOMOTO_T_ROWSINGLETON_PRECISION=0` で使わない
///   MIP の前処理では、代入・畳み込みで桁落ちした行の誤差 ([`super::rowerr::single`]) も `δ` に足す
pub fn fix_singleton_equalities(n: usize, a: &FaerCsr, b: &[f64], lb: &[f64], ub: &[f64], scale: Option<&[f64]>) -> RowSingletonResult {
    let ar = a.as_ref();
    // シングルトン行が一つもない場合 (初回ラウンド以降はこれが普通) は、正準形なら `a` をそのまま返す。
    if csr_is_canonical(a) && (0..ar.nrows()).all(|i| ar.col_indices_of_row_raw(i).len() != 1) {
        return RowSingletonResult { a: a.clone(), b: b[..ar.nrows()].to_vec(), fixes: Vec::new(), bounds: Vec::new(), infeasible: false };
    }
    let mut new_a_rows = Vec::with_capacity(ar.nrows());
    let mut new_b = Vec::with_capacity(b.len());
    let mut fixes = Vec::new();
    let mut bounds = Vec::new();
    // この走査で先に固定した (境界を締めた) 列の境界。同じ列の 1 列だけの行が 2 本あるとき、後の行を先の行の値と比べる。
    // 走査の前の境界とだけ比べると、`y = 1` と `y = 2` が両方とも通って後の値で上書きされ、実行不能を見落とす
    let mut seen: crate::fixhash::HashMap<usize, (f64, f64)> = crate::fixhash::HashMap::default();
    // 試験用 `ENOMOTO_T_ROWSINGLETON_TWICE=0` で比べない (誤りを入れて、出口の確かめ `simplex::lpcheck` が止めるかを見る。scripts/mip_fuzz_eqtri.py)
    let twice = tunable!("ENOMOTO_T_ROWSINGLETON_TWICE", 1usize, usize) != 0;
    let precision_on = scale.is_some() && tunable!("ENOMOTO_T_ROWSINGLETON_PRECISION", 1usize, usize) != 0;

    for i in 0..ar.nrows() {
        // 明示的な 0 を除いた行 i の非零要素
        let row: Vec<(usize, f64)> =
            csr_row_iter(a, i).filter(|&(_, v)| v != 0.0).collect();
        if row.len() == 1 {
            let (j, coeff) = row[0];
            let (lb_j, ub_j) = seen.get(&j).copied().filter(|_| twice).unwrap_or((lb[j], ub[j]));
            let mut value = b[i] / coeff;
            // 前の書き換えから引き継いだ行の誤差 (MIP の前処理だけ。なければ 0)
            let row_err = super::rowerr::single(j, coeff);
            if precision_on || row_err > 0.0 {
                let round = if precision_on { 4.0 * f64::EPSILON * (b[i].abs() + scale.and_then(|s| s.get(i)).copied().unwrap_or(0.0)) } else { 0.0 };
                let delta = (round + row_err) / coeff.abs();
                if delta > crate::params::presolve::PROPAGATE_EPS && value - delta <= ub_j && value + delta >= lb_j {
                    let (lo, up) = (lb_j.max(value - delta), ub_j.min(value + delta));
                    seen.insert(j, (lo, up));
                    bounds.push((j, lo, up));
                    continue;
                }
            }
            let track = super::rowerr::fixed_on();
            // 整数の列・係数・右辺の行は、割り切れないか境界の外なら実行不能 ([`super::introw`])
            if row_err == 0.0 && (b[i] % coeff != 0.0 || (lb_j - value).max(value - ub_j) > 0.5) && super::introw::single(j, coeff, b[i]) && scale.and_then(|s| s.get(i)).is_none_or(|&s| s <= 2.0f64.powi(53)) {
                return RowSingletonResult { a: csr_from_rows(&[], n), b: Vec::new(), fixes: Vec::new(), bounds: Vec::new(), infeasible: true };
            }
            // 境界からのはみ出し (境界内なら 0 以下)
            let viol = (lb_j - value).max(value - ub_j);
            if viol > 0.0 {
                // 丸めの範囲 (`TOL`、既定は値の大きさに対する相対形) なら値そのもの (行を厳密に満たす) で固定する。
                // それを超えても実行可能性許容誤差 (`ROWSINGLETON_CLAMP_TOL * max(|値|, 1)`、単体法の基底変数の判定と同じ形) 以内なら境界へクランプ
                // (HiGHS の行シングルトンと同じ)。さらに超えれば実行不能。
                // ken-18 では伝播で得た下限が桁落ちで真値より 1.4e-8 (相対 4e-14) 大きく、絶対 1e-9 では
                // 実行可能解そのものを境界外と判定していた。
                if viol > infeas_tol(TOL, value) {
                    let clamp_tol = tunable!("ENOMOTO_T_ROWSINGLETON_CLAMP_TOL", ROWSINGLETON_CLAMP_TOL, f64);
                    if viol > clamp_tol * value.abs().max(1.0) {
                        return RowSingletonResult { a: csr_from_rows(&[], n), b: Vec::new(), fixes: Vec::new(), bounds: Vec::new(), infeasible: true };
                    }
                    // 境界の幅がこのはみ出し以下なら、行は境界内のどの値もクランプと同じ精度でしか見分けられない
                    // (右辺が固定列を移した桁落ちの残りで、小さな係数で割ると誤差が幅を越える)。境界の片端へ固定すると
                    // 他の行がその列に求める値 (幅の内側) を捨てるので、列は固定せず行だけを外す
                    // (fuzz_smallcoef 種 358: 係数 -1.1e-9 の行の値が 5e8 から 65 ずれ、下限 5e8-6.5e-6 に固定して実行不能。
                    // `ENOMOTO_T_ROWSINGLETON_NARROW_KEEP=0` で従来どおり固定)
                    if ub_j - lb_j <= viol && tunable!("ENOMOTO_T_ROWSINGLETON_NARROW_KEEP", 1usize, usize) != 0 {
                        continue;
                    }
                    value = if value < lb_j { lb_j } else { ub_j };
                }
            }
            // 前に幅つきで締めた列なら、その締めは捨てる (呼び出し側は固定の後に締めを当てるので、残すと固定が消える)
            if seen.insert(j, (value, value)).is_some() {
                bounds.retain(|t| t.0 != j);
            }
            if track {
                // 値の誤差 (右辺の丸めと、前の書き換えから引き継いだ分) を覚え、この列を右辺へ移す行に伝える
                let round = 4.0 * f64::EPSILON * scale.and_then(|s| s.get(i)).copied().unwrap_or(0.0).max(b[i].abs());
                super::rowerr::note_value(j, true, value, (round + row_err) / coeff.abs());
            }
            fixes.push((j, value));
            continue;
        }
        new_a_rows.push(row);
        new_b.push(b[i]);
    }

    RowSingletonResult { a: csr_from_rows(&new_a_rows, n), b: new_b, fixes, bounds, infeasible: false }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fixes_a_singleton_row_and_drops_it() {
        // 2*x0 = 6 (row 0, singleton) ; x0 + x1 = 5 (row 1, not singleton)
        let a = csr_from_rows(&[vec![(0, 2.0)], vec![(0, 1.0), (1, 1.0)]], 2);
        let b = vec![6.0, 5.0];
        let lb = vec![0.0, 0.0];
        let ub = vec![10.0, 10.0];
        let result = fix_singleton_equalities(2, &a, &b, &lb, &ub, None);
        assert!(!result.infeasible);
        assert_eq!(result.fixes, vec![(0, 3.0)]);
        assert_eq!(result.a.nrows(), 1);
        assert_eq!(result.b, vec![5.0]);
    }

    #[test]
    fn reports_infeasible_when_forced_value_outside_bounds() {
        let a = csr_from_rows(&[vec![(0, 2.0)]], 1);
        let b = vec![100.0]; // x0 = 50, but ub is 10
        let lb = vec![0.0];
        let ub = vec![10.0];
        let result = fix_singleton_equalities(1, &a, &b, &lb, &ub, None);
        assert!(result.infeasible);
    }

    /// 同じ列の 1 列だけの行が 2 本あり、値が食い違えば実行不能 (同じ値なら固定)
    #[test]
    fn two_singleton_rows_of_one_column_are_compared() {
        let a = csr_from_rows(&[vec![(0, -1.0)], vec![(0, 1.0)]], 1);
        let run = |b: [f64; 2]| fix_singleton_equalities(1, &a, &b, &[0.0], &[8.0], None);
        assert!(run([-1.0, 2.0]).infeasible);
        let ok = run([-2.0, 2.0]);
        assert!(!ok.infeasible && ok.a.nrows() == 0 && ok.fixes.iter().all(|&f| f == (0, 2.0)));
    }

    /// ken-18 型: スケール後の大きな値 (3.5e5) で、伝播由来の下限が丸め・桁落ちで値より相対 4e-14
    /// (絶対 1.4e-8 > 1e-9) だけ大きい。実行可能なので値そのもので固定する。
    #[test]
    fn tiny_relative_bound_violation_at_large_scale_is_not_infeasible() {
        let coeff = -1.888290021904761e-2;
        let b = vec![-6.619373669328833e3];
        let a = csr_from_rows(&[vec![(0, coeff)]], 1);
        let value = b[0] / coeff;
        let lb = vec![3.505485700047277e5];
        assert!(lb[0] - value > 1e-9, "the absolute violation must exceed the old absolute TOL");
        let ub = vec![1.051645710014155e6];
        let result = fix_singleton_equalities(1, &a, &b, &lb, &ub, None);
        assert!(!result.infeasible);
        assert_eq!(result.fixes, vec![(0, value)]);
    }

    /// はみ出しが丸めより大きいが実行可能性許容誤差 (相対 1e-7) 以内なら境界へクランプする。
    #[test]
    fn feasibility_level_violation_is_clamped_to_the_bound() {
        let a = csr_from_rows(&[vec![(0, 1.0)]], 1);
        let b = vec![1000.0 * (1.0 + 1e-8)]; // ub を相対 1e-8 超える
        let lb = vec![0.0];
        let ub = vec![1000.0];
        let result = fix_singleton_equalities(1, &a, &b, &lb, &ub, None);
        assert!(!result.infeasible);
        assert_eq!(result.fixes, vec![(0, 1000.0)]);
    }

    /// 相対 1e-7 を超えるはみ出しは (値が大きくても) 実行不能。
    #[test]
    fn violation_beyond_feasibility_tolerance_is_infeasible_at_large_scale() {
        let a = csr_from_rows(&[vec![(0, 1.0)]], 1);
        let b = vec![1e6 * (1.0 + 1e-6)];
        let lb = vec![0.0];
        let ub = vec![1e6];
        let result = fix_singleton_equalities(1, &a, &b, &lb, &ub, None);
        assert!(result.infeasible);
    }
}
