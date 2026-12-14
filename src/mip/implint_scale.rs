//! 試作 `ENOMOTO_MIP_IMPLINT_SCALE` (既定では使わない、analysis/worse_dual2_20261212 の 23・24 節): 倍率つきの暗黙の整数。
//!
//! HiGHS の `HPresolve::rowPresolve` (presolve/HPresolve.cpp の 2933–2971 行) と同じ規則: 等式の行 `a_j x_j + Σ a_k x_k = b` で、
//! 連続列 x_j がちょうど 1 本、ほかの列はすべて (暗黙の) 整数のとき、`[a_k …, b]` を全部整数にする倍率 s (1e3 以下) があれば、
//! `s a_j x_j` は整数なので x_j は刻み `d = 1 / |s a_j|` の格子に乗る (x_j = d z_j、z_j は暗黙の整数)。HiGHS は列を z に置き換えて
//! 暗黙の整数にする。係数や境界が整数でない列 (uccase9 の 1703 列の見込み) にも当たる。
//! 刻みの付いた列は、別の行では「a_k d_k が整数の係数の整数列」として連鎖する。

use super::problem::MipProblem;

/// HiGHS の `integralScale` の上限 (`intScale <= 1e3`)
const MAX_SCALE: f64 = 1e3;

/// 列ごとの刻み: 0 なら連続 (刻みなし)、1 なら整数か暗黙の整数 (`base`)、それ以外は倍率つきの暗黙の整数 (x = d z)。
/// 変化がなくなるまで繰り返す (印のついた列から更に判定が進む)。
pub fn steps(p: &MipProblem, base: &[bool]) -> Vec<f64> {
    let mut step: Vec<f64> = (0..p.n).map(|j| if base[j] { 1.0 } else { 0.0 }).collect();
    loop {
        let mut changed = false;
        for i in 0..p.m {
            if p.row_lo[i] != p.row_up[i] || !p.row_lo[i].is_finite() || p.rows[i].len() < 2 {
                continue;
            }
            let mut cont: Option<(usize, f64)> = None;
            let mut many = false;
            for &(k, a) in &p.rows[i] {
                if step[k] == 0.0 {
                    if cont.is_some() {
                        many = true;
                        break;
                    }
                    cont = Some((k, a));
                }
            }
            let Some((j, aj)) = cont else { continue };
            if many {
                continue;
            }
            let mut vals: Vec<f64> = p.rows[i].iter().filter(|&&(k, _)| k != j).map(|&(k, a)| a * step[k]).collect();
            if p.row_lo[i] != 0.0 {
                vals.push(p.row_lo[i]);
            }
            let Some(s) = super::cuts::int_scalar(&vals) else { continue };
            if !(s > 0.0 && s <= MAX_SCALE) {
                continue;
            }
            let d = 1.0 / (s * aj).abs();
            if !(d.is_finite() && d > 0.0) {
                continue;
            }
            step[j] = d;
            changed = true;
        }
        if !changed {
            return step;
        }
    }
}

/// 診断 `ENOMOTO_MIP_IMPLINT_SCALE_LOG`: 刻みの付いた列の本数と、刻みの分布 (1 とそれ以外) を出す
pub fn log(p: &MipProblem, base: &[bool]) {
    // `ENOMOTO_MIP_IMPLINT_DUMP=<file>`: 印のついた連続列の番号 (この MipProblem の列番号) を書き出す (前処理なし `ENOMOTO_MIP_NO_PRESOLVE` なら元の列番号)
    if let Some(f) = env_str!("ENOMOTO_MIP_IMPLINT_DUMP") {
        let s: String = (0..p.n).filter(|&j| base[j] && !p.is_int[j]).map(|j| format!("{j} {} {} {}\n", p.col_lo[j], p.col_up[j], p.cost[j])).collect();
        let _ = std::fs::write(f, s);
    }
    let st = steps(p, base);
    let nb = base.iter().filter(|&&b| b).count();
    let ncont = (0..p.n).filter(|&j| !p.is_int[j]).count();
    let unit = (0..p.n).filter(|&j| !base[j] && st[j] == 1.0).count();
    let scaled = (0..p.n).filter(|&j| !base[j] && st[j] != 0.0 && st[j] != 1.0).count();
    let mut ex: Vec<String> = (0..p.n).filter(|&j| !base[j] && st[j] != 0.0).take(8).map(|j| format!("c{j}:{:.6}", st[j])).collect();
    ex.sort();
    eprintln!(
        "IMPLINT_SCALE: {} cols, {} integer, {} continuous, base marks {nb}, new with step 1 {unit}, new with other step {scaled} (e.g. {})",
        p.n,
        p.nint,
        ncont,
        ex.join(" ")
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scaled_column_in_equation() {
        // 0.5 x + y1 + y2 = 3 (y は整数) なら x = 2 (3 - y1 - y2) は 2 の倍数 (刻み 2)。0.3 x + 0.5 y = 1.5 なら 0.3 x ∈ 0.5 Z で x ∈ (5/3) Z
        let p = MipProblem::from_rows(
            vec![0.0; 5],
            vec![10.0; 5],
            vec![0.0; 5],
            0.0,
            1.0,
            vec![false, true, true, false, true],
            vec![vec![(0, 0.5), (1, 1.0), (2, 1.0)], vec![(3, 0.3), (4, 0.5)]],
            vec![3.0, 1.5],
            vec![3.0, 1.5],
        );
        let st = steps(&p, &p.is_int);
        assert!((st[0] - 2.0).abs() < 1e-9, "{st:?}");
        assert!((st[3] - 5.0 / 3.0).abs() < 1e-9, "{st:?}");
    }
}
