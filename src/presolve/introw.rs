//! 整数最適化の前処理で、整数の列だけ・整数の係数と右辺だけの行の破れを 1 の単位で判定する (`ENOMOTO_T_MIP_INTROW`、analysis/introw_20261229)。
//!
//! 前処理の許容は行の量に比例する (1e-9 倍) ので、1e9 級の行では 1 の破れを見逃して行を落としていた。判定そのものは木の側
//! ([`crate::mip::problem::exact_int_row`]) と同じ。MIP の前処理の外 (純 LP) では何もしない。
use crate::mip::problem::{exact_int_row, introw_hit, introw_on};

/// 行 `row` (右辺 `b`) が、境界 `lb`・`ub` の下で厳密な整数の行か。行の誤差の控え ([`super::rowerr`]) は呼ぶ側で見る
#[cold]
pub(crate) fn exact(row: impl Iterator<Item = (usize, f64)>, b: f64, lb: &[f64], ub: &[f64]) -> bool {
    introw_on() && super::int_mask().is_some_and(|m| exact_int_row(row, b, b, |j| m.get(j).copied().unwrap_or(false), lb, ub))
}

/// `v` が倍精度で誤差なしに足し引きできる整数か
#[inline]
fn whole(v: f64) -> bool {
    v == v.trunc() && v.abs() <= 2.0f64.powi(53)
}

/// 1 列だけの行 `a x (≤, =) b` の係数と右辺が整数か (列 `j` は整数列)
pub(crate) fn single(j: usize, a: f64, b: f64) -> bool {
    whole(a) && whole(b) && introw_on() && super::is_int_col(j) && introw_hit()
}

/// 係数と右辺がどれも整数で、列も全部整数か (境界を使わず、行と行を比べる所)
pub(crate) fn data(row: &[(usize, f64)], b: f64) -> bool {
    whole(b) && row.iter().all(|&(_, v)| whole(v)) && introw_on() && super::int_mask().is_some_and(|m| row.iter().all(|&(j, _)| m.get(j).copied().unwrap_or(false))) && introw_hit()
}

/// `num / den` を整数とみるか。どちらも整数なら余りで正確に (1e9 + 1 を 1e9 で割った比は相対 1e-9 で 1 に見える)、そうでなければ `loose` で
#[inline]
pub(crate) fn divides(num: f64, den: f64, loose: impl Fn(f64) -> bool) -> bool {
    loose(num / den) && !(whole(num) && whole(den) && num % den != 0.0 && introw_on() && introw_hit())
}
