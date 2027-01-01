//! FoldFixed (固定列の畳み込み): 既に固定された列 (`lb[j] == ub[j]`) の項を各行から取り除き、
//! `coeff * value` を右辺へ移す。
//!
//! `dualfix`・[`super::dualpropagate`] の列固定・`rowsingleton` は境界を固定するだけで
//! `A`/`G` の行を書き換えないため、固定済み変数の項が行に残り、`rowsingleton`・`doubleton`・
//! `aggregator` から見た「生きている項の数」が実際より多くなる。本モジュールはその後始末を行う。
//! (`doubleton`/`colsingleton`/`aggregator` は自分で行を書き換えるのでこの残骸を残さない。)
//!
//! 外側ラウンドごとに 1 回、固定処理の直後に呼ばれる。同ラウンド内で新たに固定された列は
//! 次ラウンドで処理される。

use crate::types::RowSense;
use crate::params::presolve::{EMPTY_ROW_FEAS_TOL, TOL};
use super::infeas_tol;

/// [`fold_fixed_columns`] の結果。
pub struct FoldFixedResult {
    /// 固定列の項を除いた後の行 (生きている項が 0 になった行は削除済み)
    pub rows: Vec<Vec<(usize, f64)>>,
    /// `rows` に対応する、定数を畳み込んだ後の右辺
    pub rhs: Vec<f64>,
    /// 項がすべて消えた行が矛盾し、実行不能と判明したか (true のとき他フィールドは空)
    pub infeasible: bool,
    /// `rows` に対応する、元の右辺と移した項の絶対値の和 `|r| + Σ|v_j x_j|` (畳み込んだ右辺の丸め誤差の尺度。
    /// [`super::rowsingleton::fix_singleton_equalities`] が 1 列の行の値の精度を見積もるのに使う)
    pub scale: Vec<f64>,
}

/// `rows` の各行から固定列 (`lb[j] == ub[j]`) の項を取り除き、`coeff * lb[j]` を右辺から引く。
///
/// `A` の等式行にも `G` の実不等式行にも同じように使える。`sense` は項がすべて消えた行の
/// 判定にのみ使う:
/// - [`RowSense::Eq`]: 畳み込み後の右辺が `tol` 以内で 0 であること
/// - [`RowSense::Le`]: 畳み込み後の右辺が `-tol` 以上 (余裕が非負) であること
///
/// `tol` は既定で `TOL * (1 + max(|右辺|, max_j |係数 * 固定値|))` (相対形、作業 #9)、
/// `ENOMOTO_T_PRESOLVE_REL_TOL=0` で従来の絶対 `TOL`。
/// - [`RowSense::Ge`]: 実際には渡されない (`G` は常に `<=` 正規化済み) が、対称に扱う
///
/// 判定を通った空行は削除し、通らなければ実行不能を返す。明示的な 0 係数は右辺に触れず捨てる。
pub fn fold_fixed_columns(rows: &[Vec<(usize, f64)>], rhs: &[f64], lb: &[f64], ub: &[f64], sense: RowSense) -> FoldFixedResult {
    let mut new_rows = Vec::with_capacity(rows.len());
    let mut new_rhs = Vec::with_capacity(rhs.len());
    let mut new_scale = Vec::with_capacity(rhs.len());
    let empty_tol = tunable!("ENOMOTO_T_EMPTY_ROW_FEAS_TOL", EMPTY_ROW_FEAS_TOL, f64);
    for (row, &r) in rows.iter().zip(rhs.iter()) {
        // 固定されていない (生きている) 項
        let mut live = Vec::with_capacity(row.len());
        // 固定列の寄与を差し引いた右辺
        let mut folded = r;
        // 畳み込んだ量の大きさ `max(|r|, max_j |v_j x_j|)` (空行の判定の許容誤差の基準。丸め誤差はこれに比例する)
        let mut scale = r.abs();
        // 移した量の和 (丸め誤差の見積もり用)
        let mut moved = r.abs();
        // 右辺と移した項がどれも整数か (整数の足し算には丸めがない)
        let mut whole = r.fract() == 0.0;
        for &(j, v) in row {
            if v == 0.0 {
                continue;
            }
            if lb[j] == ub[j] {
                let t = v * lb[j];
                folded -= t;
                scale = scale.max(t.abs());
                moved += t.abs();
                whole &= t.fract() == 0.0;
            } else {
                live.push((j, v));
            }
        }
        if live.is_empty() {
            // 既定は相対形 `TOL * (1 + scale)` (`ENOMOTO_T_PRESOLVE_REL_TOL=0` で従来の絶対 `TOL`)。
            // ただし主実行可能性の許容誤差 [`EMPTY_ROW_FEAS_TOL`] (1e-7) より厳しくはしない (HiGHS の空行の判定と同じ)。
            // 代入 (doubleton など) で書き換わった行は元の右辺の大きさ (丸め・固定の誤差の基準) を失っており、
            // `scale` が誤差そのもの (1e-9 程度) になって、許容誤差内の幅の固定の誤差だけで実行不能と判定していた
            // (fuzz の seed 3470、analysis/wrong3470_20261114.md)
            let tol = infeas_tol(TOL, scale).max(empty_tol);
            // 厳密な整数の行 ([`super::introw`]) の残りは 0 か 1 以上
            let tol = if tol > 0.5 && whole && super::introw::exact(row.iter().copied(), r, lb, ub) && super::rowerr::get(row) == 0.0 { 0.5 } else { tol };
            let ok = match sense {
                RowSense::Eq => folded.abs() <= tol,
                RowSense::Le => folded >= -tol,
                RowSense::Ge => folded <= tol,
            };
            if !ok {
                return FoldFixedResult { rows: Vec::new(), rhs: Vec::new(), infeasible: true, scale: Vec::new() };
            }
            // 診断用 (`ENOMOTO_DEBUG_EMPTY_ROW`): 下限 `empty_tol` で初めて通った (従来なら実行不能とした) 空行を出す
            if env_str!("ENOMOTO_DEBUG_EMPTY_ROW").is_some() && match sense {
                RowSense::Eq => folded.abs(),
                RowSense::Le => -folded,
                RowSense::Ge => folded,
            } > infeas_tol(TOL, scale)
            {
                eprintln!("EMPTY_ROW: kept an empty row with residual {folded:e} ({sense:?}, scale {scale:e}, tol {:e})", infeas_tol(TOL, scale));
            }
            continue;
        }
        if live.len() < row.len() {
            // 代入で桁落ちした行の誤差は、固定列を外した後の行にも引き継ぐ ([`super::rowerr`])
            let e = super::rowerr::carry(row, &live);
            if e > 0.0 && matches!(sense, RowSense::Le) {
                folded += e;
            }
        }
        new_rows.push(live);
        new_rhs.push(folded);
        new_scale.push(moved);
    }
    FoldFixedResult { rows: new_rows, rhs: new_rhs, infeasible: false, scale: new_scale }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn drops_fixed_terms_and_folds_their_value_into_rhs() {
        // x0 + 2*x1 + x2 = 10, x1 fixed at 3 => x0 + x2 = 4.
        let rows = vec![vec![(0, 1.0), (1, 2.0), (2, 1.0)]];
        let rhs = vec![10.0];
        let lb = vec![0.0, 3.0, 0.0];
        let ub = vec![10.0, 3.0, 10.0];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(!result.infeasible);
        assert_eq!(result.rows, vec![vec![(0, 1.0), (2, 1.0)]]);
        assert_eq!(result.rhs, vec![4.0]);
    }

    #[test]
    fn leaves_a_row_with_no_fixed_columns_untouched() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let rhs = vec![5.0];
        let lb = vec![0.0, 0.0];
        let ub = vec![10.0, 10.0];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(!result.infeasible);
        assert_eq!(result.rows, rows);
        assert_eq!(result.rhs, rhs);
    }

    #[test]
    fn a_row_reduced_to_zero_live_terms_vanishes_when_consistent() {
        // x0 + x1 = 5, both fixed at 2 and 3 => 0 = 0, row drops entirely.
        let rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let rhs = vec![5.0];
        let lb = vec![2.0, 3.0];
        let ub = vec![2.0, 3.0];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(!result.infeasible);
        assert!(result.rows.is_empty());
    }

    /// 相対形の空行判定: 大きな量 (3e8) の畳み込みで残る丸め程度 (相対 1e-15) の残差は矛盾としない。
    #[test]
    fn a_row_reduced_to_zero_live_terms_tolerates_relative_rounding_at_large_scale() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let rhs = vec![3e8 + 3e-7];
        let lb = vec![1e8, 2e8];
        let ub = vec![1e8, 2e8];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(!result.infeasible);
        // 相対 1e-6 の残差は矛盾
        let rhs = vec![3e8 * (1.0 + 1e-6)];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(result.infeasible);
    }

    #[test]
    fn a_row_reduced_to_zero_live_terms_is_infeasible_when_inconsistent() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let rhs = vec![5.0];
        let lb = vec![2.0, 2.0];
        let ub = vec![2.0, 2.0];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(result.infeasible);
    }

    #[test]
    fn an_inequality_row_reduced_to_zero_live_terms_only_needs_nonnegative_slack() {
        // x0 <= 5, x0 fixed at 3 => 0 <= 2, satisfied, row drops.
        let rows = vec![vec![(0, 1.0)]];
        let rhs = vec![5.0];
        let lb = vec![3.0];
        let ub = vec![3.0];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Le);
        assert!(!result.infeasible);
        assert!(result.rows.is_empty());

        // x0 <= 5, x0 fixed at 7 => 0 <= -2, violated.
        let lb2 = vec![7.0];
        let ub2 = vec![7.0];
        let result2 = fold_fixed_columns(&rows, &rhs, &lb2, &ub2, RowSense::Le);
        assert!(result2.infeasible);
    }

    #[test]
    fn explicit_zero_coefficients_are_dropped_without_touching_rhs() {
        let rows = vec![vec![(0, 0.0), (1, 1.0)]];
        let rhs = vec![5.0];
        let lb = vec![100.0, 0.0]; // x0's own bound is irrelevant: its coefficient here is 0
        let ub = vec![100.0, 10.0];
        let result = fold_fixed_columns(&rows, &rhs, &lb, &ub, RowSense::Eq);
        assert!(!result.infeasible);
        assert_eq!(result.rows, vec![vec![(1, 1.0)]]);
        assert_eq!(result.rhs, vec![5.0]);
    }
}
