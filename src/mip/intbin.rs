//! 試作 `ENOMOTO_MIP_INTBIN` の列を増やす形 (既定オフ、analysis/reform_20261229/5_intbin): 範囲の狭い整数列 x (l <= x <= u) を値ごとの 0-1 列で書く。
//!
//! `x = l + Σ_{k=1..u−l} k z_k`、`Σ_k z_k <= 1` を足し、ほかの行と目的の x を z で書き直す。x は定義の行だけに残す (分枝は x と z のどちらでもできる)。
//! 整数の x と z の点は 1 対 1 に対応し、対応する点で行と目的の値は変わらないので、解を失わず増やさない。LP の値も変わらない (z_{u−l} = (x − l) / (u − l))。
//! 効くのはその後のカットと分枝だけ。x が 0-1 列 y の 2 列の行で縛られていれば (`x − l <= (u − l) y` など)、許されない値の z の和を y で抑える行も足す
//! (`Σ_{k ∈ B} z_k <= y`。左辺が 1 なら右辺も 1 という包含なので、整数の解を切らない)。
//!
//! 値: `x` = ほかの行の x も z で書く、`y` = ほかの行は x のまま、`v` = 2 列の行からの強めた式も足す、`w<数>` = 幅の上限 (比べ用)。
//! 元の空間の c-MIR に z の空間のカットを戻す形 (`1`・`b`) は [`super::cuts::intbin_on`]。
//! 後処理は要らない ([`super::factor`] と同じく、新しい列は後ろに足し、尺度を戻す段で元の列数に詰まる)。

use super::problem::MipProblem;

/// 列を増やす形を使うときの値
pub(crate) fn mode() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_INTBIN").filter(|v| v.contains('x') || v.contains('y'))
}

/// 分けた列: 元の列、下限、最初の z の番号、z の数
pub(crate) struct Split {
    j: usize,
    lo: f64,
    z: usize,
    w: usize,
}

/// 列 j が分けられるなら幅 (境界が整数で有限、幅 2 以上)
fn width(p: &MipProblem, j: usize) -> Option<usize> {
    let (l, u) = (p.col_lo[j], p.col_up[j]);
    (p.is_int[j] && l.fract() == 0.0 && u.fract() == 0.0 && l.abs() <= 1e9 && u - l >= 2.0 && u - l <= 1e6).then(|| (u - l) as usize)
}

/// 分ける列を幅の小さい順に選ぶ。増える非零の合計は元の問題の非零まで (行を読む手間を、合わせて 2 倍を越えて増やさない)
fn pick(p: &MipProblem, wmax: usize) -> Vec<(usize, usize)> {
    let mut c: Vec<(usize, usize)> = (0..p.n).filter_map(|j| width(p, j).filter(|&w| w <= wmax).map(|w| (w, j))).collect();
    c.sort_unstable();
    let mut left = p.nnz.max(1);
    c.into_iter()
        .map_while(|(w, j)| {
            let add = w * (p.cols[j].len() + 2);
            left = left.checked_sub(add)?;
            Some((j, w))
        })
        .collect()
}

/// 書き換えた問題と分けた列。分ける列がなければ `None`
pub(crate) fn apply(p: &MipProblem, m: &str, verbose: bool) -> Option<(MipProblem, Vec<Split>)> {
    let t0 = std::time::Instant::now();
    let wmax = m.split('w').nth(1).and_then(|s| s.parse().ok()).unwrap_or(usize::MAX);
    let (subst, vub) = (m.contains('x'), m.contains('v'));
    let sel = pick(p, wmax);
    if sel.is_empty() {
        return None;
    }
    let (mut lo, mut up, mut cost, mut is_int, mut offset) = (p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.is_int.clone(), p.offset);
    let mut at = vec![usize::MAX; p.n];
    let mut sp: Vec<Split> = Vec::with_capacity(sel.len());
    for (j, w) in sel {
        at[j] = sp.len();
        sp.push(Split { j, lo: p.col_lo[j], z: lo.len(), w });
        for k in 1..=w {
            lo.push(0.0);
            up.push(1.0);
            is_int.push(true);
            cost.push(if subst { p.cost[j] * k as f64 } else { 0.0 });
        }
        if subst {
            offset += p.cost[j] * p.col_lo[j];
            cost[j] = 0.0;
        }
    }
    let (mut rows, mut rl, mut ru) = (Vec::with_capacity(p.m + 2 * sp.len()), p.row_lo.clone(), p.row_up.clone());
    let mut extra: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        if vub {
            if let [a, b] = r[..] {
                for ((x, px), (y, qy)) in [(a, b), (b, a)] {
                    if at[x] != usize::MAX && p.is_int[y] && p.col_lo[y] == 0.0 && p.col_up[y] == 1.0 {
                        strengthen(&sp[at[x]], px, (y, qy), p.row_lo[i], p.row_up[i], &mut extra);
                    }
                }
            }
        }
        if !subst || r.iter().all(|&(j, _)| at[j] == usize::MAX) {
            rows.push(r.clone());
            continue;
        }
        let mut q: Vec<(usize, f64)> = Vec::with_capacity(r.len());
        let mut sh = 0.0;
        for &(j, a) in r {
            match sp.get(at[j]) {
                Some(s) => {
                    q.extend((0..s.w).map(|k| (s.z + k, a * (k + 1) as f64)));
                    sh += a * s.lo;
                }
                None => q.push((j, a)),
            }
        }
        q.sort_by_key(|e| e.0);
        rl[i] -= sh;
        ru[i] -= sh;
        rows.push(q);
    }
    for s in &sp {
        let mut d = vec![(s.j, 1.0)];
        d.extend((0..s.w).map(|k| (s.z + k, -((k + 1) as f64))));
        rows.push(d);
        rl.push(s.lo);
        ru.push(s.lo);
        rows.push((0..s.w).map(|k| (s.z + k, 1.0)).collect());
        rl.push(f64::NEG_INFINITY);
        ru.push(1.0);
    }
    let nx = extra.len();
    for (r, b) in extra {
        rows.push(r);
        rl.push(f64::NEG_INFINITY);
        ru.push(b);
    }
    let mut q = MipProblem::from_rows(lo, up, cost, offset, p.sense_sign, is_int, rows, rl, ru);
    q.conflict_edges.clone_from(&p.conflict_edges);
    q.implied_bounds.clone_from(&p.implied_bounds);
    crate::ticks::add(crate::ticks::PRE, (p.nnz + q.nnz) as u64);
    if verbose {
        eprintln!("MIP: INTBIN: {} integer columns written by value (width up to {}), {nx} rows from two-column rows; {} x {} (nnz {}) -> {} x {} (nnz {}) ({:.3}s)", sp.len(), sp.iter().map(|s| s.w).max().unwrap_or(0), p.m, p.n, p.nnz, q.m, q.n, q.nnz, t0.elapsed().as_secs_f64());
    }
    Some((q, sp))
}

/// 2 列の行 `l <= px x + qy y <= u` (y は 0-1) で、y = v のとき許されない x の値 B について `Σ_{k∈B} z_k <= [y ≠ v]`
fn strengthen(s: &Split, px: f64, (y, qy): (usize, f64), l: f64, u: f64, out: &mut Vec<(Vec<(usize, f64)>, f64)>) {
    // 行の許容の中で満たせる値は許されるものとして残す
    let tol = |b: f64| 1e-6 * (1.0 + if b.is_finite() { b.abs() } else { 0.0 });
    for v in [0.0, 1.0] {
        let ok = |k: usize| {
            let a = px * (s.lo + k as f64) + qy * v;
            a >= l - tol(l) && a <= u + tol(u)
        };
        let bad: Vec<usize> = (0..=s.w).filter(|&k| !ok(k)).collect();
        if bad.is_empty() {
            continue;
        }
        // [y ≠ v] = y (v = 0) か 1 − y (v = 1)
        let (cy, r) = if v == 0.0 { (-1.0, 0.0) } else { (1.0, 1.0) };
        let mut row = vec![(y, cy)];
        let mut rhs = r;
        if bad[0] == 0 {
            // 値 0 は 1 − Σ z: Σ_{k∈B} z_k + 1 − Σ z = 1 − Σ_{k∉B} z_k
            row.extend((1..=s.w).filter(|&k| ok(k)).map(|k| (s.z + k - 1, -1.0)));
            rhs -= 1.0;
        } else {
            row.extend(bad.iter().map(|&k| (s.z + k - 1, 1.0)));
        }
        out.push((row, rhs));
    }
}

/// 元の列の点 `x` (長さ `n0`) に z の値を足す
pub(crate) fn extend_point(x: &mut Vec<f64>, n0: usize, sp: &[Split]) {
    if x.len() == n0 {
        for s in sp {
            let k = (x[s.j] - s.lo).round();
            x.extend((1..=s.w).map(|i| f64::from(u8::from(i as f64 == k))));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 乱数の小さい問題で、元の列の整数の点ごとに「行を満たすか」と目的の値が書き換えの前後で同じこと (x・y・v の全部の形)
    #[test]
    fn intbin_split_keeps_points_and_objective() {
        let mut s = 0x9e37_79b9_7f4a_7c15u64;
        let mut rnd = |n: u64| {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s % n
        };
        let mut nv = 0;
        for t in 0..3000 {
            let lo: Vec<f64> = vec![0.0, rnd(5) as f64 - 2.0, rnd(5) as f64 - 2.0];
            let up: Vec<f64> = vec![1.0, lo[1] + 1.0 + rnd(4) as f64, lo[2] + 1.0 + rnd(4) as f64];
            let mut rows = Vec::new();
            let (mut rl, mut ru) = (Vec::new(), Vec::new());
            for _ in 0..1 + rnd(4) {
                let mut r: Vec<(usize, f64)> = (0..3).filter_map(|j| Some((j, rnd(9) as f64 - 4.0)).filter(|e| e.1 != 0.0)).collect();
                if r.len() == 3 && rnd(2) == 0 {
                    r.remove(1 + rnd(2) as usize);
                }
                let c = rnd(9) as f64 - 4.0;
                rl.push(if rnd(2) == 0 { f64::NEG_INFINITY } else { c - 3.0 });
                ru.push(if rnd(2) == 0 { f64::INFINITY } else { c + rnd(4) as f64 });
                rows.push(r);
            }
            // 非零の予算に掛からないよう、いつも成り立つ行を足しておく
            for _ in 0..12 {
                rows.push(vec![(0, 1.0), (1, 1.0), (2, 1.0)]);
                rl.push(-99.0);
                ru.push(99.0);
            }
            let p = MipProblem::from_rows(lo.clone(), up.clone(), vec![1.0, 2.0, -3.0], 0.5, 1.0, vec![true; 3], rows, rl, ru);
            let Some((q, sp)) = apply(&p, ["x", "y", "xv", "yv"][t % 4], false) else { continue };
            nv += q.m - p.m - 2 * sp.len();
            for a in 0..=1 {
                for b in 0..=(up[1] - lo[1]) as usize {
                    for c in 0..=(up[2] - lo[2]) as usize {
                        let x = vec![a as f64, lo[1] + b as f64, lo[2] + c as f64];
                        let mut y = x.clone();
                        extend_point(&mut y, 3, &sp);
                        assert_eq!(y.len(), q.n);
                        assert_eq!(p.is_feasible(&x, 1e-9), q.is_feasible(&y, 1e-9), "{x:?}");
                        let f = |p: &MipProblem, x: &[f64]| p.offset + p.cost.iter().zip(x).map(|(c, v)| c * v).sum::<f64>();
                        assert!((f(&p, &x) - f(&q, &y)).abs() < 1e-9);
                    }
                }
            }
        }
        assert!(nv > 100, "{nv}");
    }
}
