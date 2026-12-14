//! 試作 `ENOMOTO_MIP_STRENGTHEN_INEQ` (既定は切、analysis/highsgap_20261214 の 4 位): 被覆による不等式の強化。
//! HiGHS の `HPresolve::strengthenInequalities` (presolve/HPresolveStrengthenIneq.cpp) を移したもの。
//!
//! 片側の行 `sum a_j x_j <= b` (`>=` は符号を反転) で、すべての列の境界が有限のとき:
//! 1. 列ごとに、違反を増やす向きの境界に寄せた形 (補い) で「減らした費用」`r_j = |a_j|` と幅 `u_j` を持ち、行の最大の違反量
//!    `V = (最大活動量 - b)` を出す (V <= 0 なら行は冗長なので触らない)。
//! 2. 整数列から被覆 C (Σ_{C} r_j u_j が「V - 連続列の寄与 - 小さな寄与」を越える最小の組) を作り、
//!    C の上の切り捨てた係数 `ceil(min(r_j, λ) / al)` の不等式の倍を引いて、V を繰り返し減らす (Achterberg の形)。
//! 3. 最後に残った `r_j` が V より大きい列の係数を、`r_j - V` だけ縮める (右辺も合わせて動かす)。
//!
//! 整数解の集合は変えず、LP の緩和だけを締める。列の値は変えないので後処理は要らない。
//! 1 本の係数ずつの締め ([`super::tighten_coefficients`]) より強くなりうる (いくつもの係数をまとめて締める)。

/// 印 `ENOMOTO_MIP_STRENGTHEN_INEQ` (`0` 以外で使う)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_STRENGTHEN_INEQ").is_some_and(|v| v != "0")
}

/// 行を強化する。締めた係数の数を返す。`feastol` は HiGHS の primal_feastol に当たる (1e-6)
pub(crate) fn strengthen_inequalities(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &[f64], up: &[f64], is_int: &[bool], ncols: usize) -> usize {
    let feastol = 1e-6;
    let small_matrix_value = 1e-9;
    let mut num = 0usize;
    // 整数列の境界は整数に丸めて使う (前処理のこの段では整数列の境界がまだ整数でないことがある。HiGHS の手順は整数の境界を前提にする。
    // 整数列のとれる値は丸めた範囲に限られるので、正しさは変わらない)
    let bl = |j: usize| if is_int[j] { (lo[j] - 1e-9).ceil() } else { lo[j] };
    let bu = |j: usize| if is_int[j] { (up[j] + 1e-9).floor() } else { up[j] };
    // 列の数の 1/20 (少なくとも 1000) より長い行は扱わない (HiGHS と同じ)
    let rowsize_limit = 1000usize.max(ncols / 20);
    for i in 0..rows.len() {
        let n = rows[i].len();
        if n <= 1 || n > rowsize_limit {
            continue;
        }
        let (l, u) = (row_lo[i], row_up[i]);
        // 片側の行だけ (範囲制約・等式は扱わない)
        if l.is_finite() && u.is_finite() {
            continue;
        }
        if !l.is_finite() && !u.is_finite() {
            continue;
        }
        // scale = 1: ax <= ub、scale = -1: -ax <= -lb
        let (mut maxviolation, scale) = if l.is_finite() { (l, -1.0) } else { (-u, 1.0) };
        let mut continuous = 0.0f64;
        let mut small = 0.0f64;
        // 整数列の項: (行の中の位置, 減らした費用, 幅, 補い (1 = 上限に寄せる, -1 = 下限に寄せる))
        let mut redcost: Vec<f64> = Vec::new();
        let mut upper: Vec<f64> = Vec::new();
        let mut comp: Vec<i8> = Vec::new();
        let mut pos: Vec<usize> = Vec::new();
        let mut skip = false;
        for (k, &(j, a)) in rows[i].iter().enumerate() {
            let (lj, uj) = (bl(j), bu(j));
            if !lj.is_finite() || !uj.is_finite() || uj < lj {
                skip = true;
                break;
            }
            let mut w = a * scale;
            let ub = uj - lj;
            let c: i8;
            if w > 0.0 {
                c = 1;
                maxviolation += uj * w;
            } else {
                c = -1;
                maxviolation += lj * w;
                w = -w;
            }
            if !is_int[j] {
                continuous += w * ub;
                continue;
            }
            if w * ub <= feastol {
                small += w * ub;
                continue;
            }
            pos.push(k);
            redcost.push(w);
            upper.push(ub);
            comp.push(c);
        }
        if skip || maxviolation <= feastol {
            continue;
        }
        let small_val = (100.0 * feastol).max(feastol * maxviolation);
        // 被覆の手順で V を減らす。indices は redcost の添字 (被覆の不等式の「スラック」も項として足していく)
        let mut indices: Vec<usize> = (0..redcost.len()).collect();
        let mut guard = 0usize;
        loop {
            guard += 1;
            if guard > 10 * n + 100 {
                break;
            }
            if maxviolation - continuous - small <= small_val || indices.is_empty() {
                break;
            }
            // 減らした費用の大きい順 (同じなら添字の大きい順。HiGHS の pair の比べと同じ)
            indices.sort_by(|&a, &b| redcost[b].total_cmp(&redcost[a]).then(b.cmp(&a)));
            let mut lambda = maxviolation - continuous - small;
            let mut cover: Vec<usize> = Vec::new();
            for &idx in indices.iter().rev() {
                let delta = upper[idx] * redcost[idx];
                if upper[idx] <= 1000.0 && redcost[idx] > small_val && lambda - delta <= small_val {
                    cover.push(idx);
                } else {
                    lambda -= delta;
                }
            }
            if cover.is_empty() || lambda <= small_val {
                break;
            }
            let alpos = *cover
                .iter()
                .min_by(|&&i1, &&i2| {
                    if redcost[i1] <= 1e-3 || redcost[i2] <= 1e-3 {
                        // 小さいものがあれば大きいほうを選ぶ (HiGHS の比べと同じ向き)
                        redcost[i2].total_cmp(&redcost[i1])
                    } else {
                        redcost[i1].total_cmp(&redcost[i2])
                    }
                })
                .unwrap();
            let al = redcost[alpos];
            let coverrhs = ((lambda / al - feastol).ceil()).max(1.0);
            let mut slackupper = -coverrhs;
            let mut step = f64::INFINITY;
            let mut coefs = vec![0.0f64; cover.len()];
            for (q, &idx) in cover.iter().enumerate() {
                coefs[q] = (redcost[idx].min(lambda) / al - small_matrix_value).ceil();
                slackupper += upper[idx] * coefs[q];
                step = step.min(redcost[idx] / coefs[q]);
            }
            if !(slackupper >= -1e-9) || !step.is_finite() || step <= 0.0 {
                break;
            }
            step = step.min(maxviolation / coverrhs);
            maxviolation -= step * coverrhs;
            for (q, &idx) in cover.iter().enumerate() {
                redcost[idx] -= step * coefs[q];
                if redcost[idx] * upper[idx] <= feastol {
                    if redcost[idx] > 0.0 {
                        small += redcost[idx] * upper[idx];
                    }
                    redcost[idx] = 0.0;
                }
            }
            indices.retain(|&k| redcost[k] > 0.0);
            if step * slackupper <= feastol {
                small += step * slackupper.max(0.0);
            } else {
                indices.push(redcost.len());
                redcost.push(step);
                upper.push(slackupper);
            }
        }
        let threshold = maxviolation + feastol;
        let npos = pos.len();
        let idx: Vec<usize> = indices.into_iter().filter(|&k| k < npos && redcost[k].abs() > threshold).collect();
        if idx.is_empty() {
            continue;
        }
        // 係数と右辺を書き換える (direction = scale: 行は scale * (ax) <= scale * 辺 の形で扱った)
        let dump = env_str!("ENOMOTO_MIP_STRENGTHEN_INEQ_DUMP").is_some();
        if dump {
            eprintln!("STRENGTHEN before row {i}: {:?} [{}, {}]", rows[i], row_lo[i], row_up[i]);
        }
        let mut rhs = if scale < 0.0 { row_lo[i] } else { row_up[i] };
        let direction = scale;
        for &k in &idx {
            let coefdelta = direction * (redcost[k] - maxviolation);
            let p = pos[k];
            let j = rows[i][p].0;
            if comp[k] == -1 {
                rhs += coefdelta * bl(j);
                rows[i][p].1 += coefdelta;
            } else {
                rhs -= coefdelta * bu(j);
                rows[i][p].1 -= coefdelta;
            }
        }
        rows[i].retain(|&(_, a)| a.abs() > small_matrix_value);
        if dump {
            eprintln!("STRENGTHEN bounds {:?}", rows[i].iter().map(|&(j, _)| (j, lo[j], up[j], is_int[j])).collect::<Vec<_>>());
        }
        if scale < 0.0 {
            row_lo[i] = rhs;
        } else {
            row_up[i] = rhs;
        }
        if dump {
            eprintln!("STRENGTHEN after  row {i}: {:?} [{}, {}]", rows[i], row_lo[i], row_up[i]);
        }
        num += idx.len();
    }
    num
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 小さな 0-1 (と一般整数) の行で、整数解の集合が変わらないことを全部たどって確かめる
    fn int_points(lo: &[f64], up: &[f64]) -> Vec<Vec<f64>> {
        let mut pts = vec![Vec::new()];
        for j in 0..lo.len() {
            let mut next = Vec::new();
            for p in &pts {
                let mut v = (lo[j] - 1e-9).ceil();
                while v <= up[j] + 1e-9 {
                    let mut q = p.clone();
                    q.push(v);
                    next.push(q);
                    v += 1.0;
                }
            }
            pts = next;
        }
        pts
    }

    fn feasible(row: &[(usize, f64)], l: f64, u: f64, x: &[f64]) -> bool {
        let a: f64 = row.iter().map(|&(j, v)| v * x[j]).sum();
        a >= l - 1e-7 && a <= u + 1e-7
    }

    #[test]
    fn strengthen_keeps_integer_points() {
        let mut seed = 12345u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed
        };
        let mut changed_rows = 0;
        for t in 0..6000 {
            let n = 2 + (rnd() % 5) as usize;
            // 半分は前処理の途中と同じく、整数列の境界が整数でない・負の下限の形 (fuzz の seed 67 の誤りを捕まえる形)
            let odd = t % 2 == 1;
            let lo: Vec<f64> = (0..n).map(|_| if odd { -((rnd() % 3) as f64) + if rnd() % 2 == 0 { 0.3 } else { 0.0 } } else { 0.0 }).collect();
            let up: Vec<f64> = (0..n).map(|j| lo[j].floor() + 1.0 + (rnd() % 2) as f64 + if odd && rnd() % 2 == 0 { 0.6 } else { 0.0 }).collect();
            let mut row: Vec<(usize, f64)> = (0..n).map(|j| (j, (rnd() % 19) as f64 - 9.0)).filter(|&(_, a)| a != 0.0).collect();
            if row.len() < 2 {
                continue;
            }
            row.sort_by_key(|e| e.0);
            let rhs = (rnd() % 15) as f64 - 4.0;
            let (mut l, mut u) = if rnd() % 2 == 0 { (vec![f64::NEG_INFINITY], vec![rhs]) } else { (vec![rhs], vec![f64::INFINITY]) };
            let is_int = vec![true; n];
            let orig = row.clone();
            let (l0, u0) = (l[0], u[0]);
            let mut rows = vec![row];
            let k = strengthen_inequalities(&mut rows, &mut l, &mut u, &lo, &up, &is_int, n);
            if k > 0 {
                changed_rows += 1;
            }
            for x in int_points(&lo, &up) {
                assert_eq!(feasible(&orig, l0, u0, &x), feasible(&rows[0], l[0], u[0], &x), "row {orig:?} [{l0}, {u0}] -> {:?} [{}, {}] at {x:?}", rows[0], l[0], u[0]);
            }
        }
        assert!(changed_rows > 0);
    }

    #[test]
    fn strengthen_tightens_knapsack() {
        // 3 x1 + 3 x2 + 3 x3 <= 4 (0-1): 整数解は高々 1 つが 1。x1 + x2 + x3 <= 1 の形まで締まる
        let mut rows = vec![vec![(0, 3.0), (1, 3.0), (2, 3.0)]];
        let (mut l, mut u) = (vec![f64::NEG_INFINITY], vec![4.0]);
        let k = strengthen_inequalities(&mut rows, &mut l, &mut u, &[0.0; 3], &[1.0; 3], &[true; 3], 3);
        assert!(k > 0);
        // LP の点 (1/2, 1/2, 1/2) は締めた行で切られる (元の行 4.5 <= 4 でも切られるが、締めた行のほうが余裕がない)
        let act: f64 = rows[0].iter().map(|&(_, a)| a * 0.5).sum();
        assert!(act > u[0] + 1e-9, "{:?} <= {}", rows[0], u[0]);
    }
}
