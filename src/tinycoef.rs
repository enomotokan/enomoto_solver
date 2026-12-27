//! 受け取ったモデルの行から、計算の丸めの残りの係数を外す (既定、`ENOMOTO_TINYCOEF=0` で切る、analysis/viagg_20261226/tinyrow.md)。
//!
//! 利用者が係数を数で計算すると (`(0.1*3 - 0.3) * x + y <= 0`)、数学では 0 の係数が 5.6e-17 になって届く。字のとおりに解くと、
//! 強制行や 1 項の行が x を 0 に固定し、意図した最適解を失う。式の足し合わせの打ち消し (`function.py` の `_add_terms`) は式に入る前の計算を見られない。
//!
//! 見るのは求解の入口で受け取った行を 1 回だけ (伝播や前処理の途中で縮んだ列の幅では見ない)。外すのは次を全部満たす係数:
//! - 大きさが [`LINE`] 以下で、同じ行に `1 / PROPAGATE_EPS` (1e9) 倍以上の係数がある。行全体が小さい単位で書かれた正しいモデルは比で守られる。
//!   比の線を [`LINE`] にすると、1 前後の数の計算の残り (4e-16) が最大の係数 0.01 の行で残り、誤答になる
//! - 1 項の行は比べる相手がないので、右辺がちょうど 0 のときだけ (`5e-17 x <= 0`)。右辺が 0 でない小さい行 (`1e-15 x <= 5e-16`) は残す
//! - 列の境界が有限で、外す項の活動の大きさの合計が `PROPAGATE_EPS` (1e-9) 以下。外した解は元の行を 1e-9 までしか余分に破らない

use crate::params::presolve::PROPAGATE_EPS;
use crate::types::{ConstraintRow, LinearExpr, VariableData};

/// 丸めの残りとみなす線 2^-45 (`function.py` の `_OUTER` と同じ)
const LINE: f64 = 256.0 * (f64::EPSILON / 2.0);

/// 残りの係数を外した行。外すものがなければ `None`
fn clean_row(variables: &[VariableData], row: &ConstraintRow) -> Option<ConstraintRow> {
    let c = &row.expr.coeffs;
    if !c.iter().any(|(_, v)| *v != 0.0 && v.abs() <= LINE) {
        return None;
    }
    let big = c.iter().fold(0.0f64, |m, (_, v)| m.max(v.abs()));
    let single = c.iter().filter(|(_, v)| **v != 0.0).count() == 1;
    let drop = |v: f64| v != 0.0 && v.abs() <= LINE && if single { row.rhs == row.expr.constant } else { v.abs() <= PROPAGATE_EPS * big };
    let act: f64 = c.iter().filter(|(_, v)| drop(**v)).map(|(&j, v)| v.abs() * variables[j].lb.abs().max(variables[j].ub.abs())).sum();
    // 境界が無限の列があれば act は無限 (落とす項がなければ 0)
    if !(act <= PROPAGATE_EPS) || !c.iter().any(|(_, v)| drop(*v)) {
        return None;
    }
    let coeffs = c.iter().filter(|(_, v)| !drop(**v)).map(|(&j, &v)| (j, v)).collect();
    Some(ConstraintRow { expr: LinearExpr { coeffs, constant: row.expr.constant }, sense: row.sense, rhs: row.rhs })
}

/// 丸めの残りの係数を外した行の一覧。外すものがなければ (ふつうの問題) `None` で、写しも作らない
pub(crate) fn clean(variables: &[VariableData], constraints: &[ConstraintRow]) -> Option<Vec<ConstraintRow>> {
    if env_def!("ENOMOTO_TINYCOEF", "1").is_none() {
        return None;
    }
    let found: Vec<(usize, ConstraintRow)> = constraints.iter().enumerate().filter_map(|(i, r)| clean_row(variables, r).map(|r| (i, r))).collect();
    if found.is_empty() {
        return None;
    }
    if env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("TINYCOEF: roundoff coefficients removed from {} rows", found.len());
    }
    let mut rows = constraints.to_vec();
    for (i, r) in found {
        rows[i] = r;
    }
    Some(rows)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::{RowSense, VarType};

    fn left(terms: &[(usize, f64)], rhs: f64, ub: f64) -> Option<Vec<(usize, f64)>> {
        let vars: Vec<VariableData> = (0..3).map(|_| VariableData { vtype: VarType::Continuous, lb: 0.0, ub }).collect();
        let row = ConstraintRow { expr: LinearExpr { coeffs: terms.iter().copied().collect(), constant: 0.0 }, sense: RowSense::Le, rhs };
        clean_row(&vars, &row).map(|r| r.expr.coeffs.iter().map(|(&j, &v)| (j, v)).collect())
    }

    #[test]
    fn only_roundoff_coefficients_are_removed() {
        let t = 0.1 * 3.0 - 0.3;
        assert!(t != 0.0);
        // 残り: ほかの係数との比・右辺 0 の 1 項の行
        assert_eq!(left(&[(0, t), (1, 1.0)], 0.0, 1.0), Some(vec![(1, 1.0)]));
        assert_eq!(left(&[(0, t), (1, 1.0)], 5.0, 1e6), Some(vec![(1, 1.0)]));
        assert_eq!(left(&[(0, t)], 0.0, 1.0), Some(vec![]));
        // 残りの計算の数 (1 前後) より小さい係数の行
        assert_eq!(left(&[(0, 4.4e-16), (1, 1e-3)], 0.0, 1.0), Some(vec![(1, 1e-3)]));
        // 行全体が小さい正しいモデル
        assert_eq!(left(&[(0, 3e-15), (1, 1e-6)], 0.0, 1.0), None);
        assert_eq!(left(&[(0, 3e-15), (1, 4e-15), (2, 2e-15)], 5e-15, 1.0), None);
        assert_eq!(left(&[(0, 2e-15)], 1e-15, 1.0), None);
        // 線より大きい係数・幅の広い列・上限のない列
        assert_eq!(left(&[(0, 1e-10), (1, 1.0)], 0.0, 1.0), None);
        assert_eq!(left(&[(0, 1e-15), (1, 1.0)], 0.0, 1e12), None);
        assert_eq!(left(&[(0, t), (1, 1.0)], 0.0, f64::INFINITY), None);
    }
}
