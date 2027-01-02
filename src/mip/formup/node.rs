//! 手 `n`: 「1 の数が 0 か 2」の点を、入る和 = 出る和に分ける (材料は analysis/presgap_20270102 の 3 節、証明は analysis/formsrc_20270102)。
//!
//! 点は 0-1 列の集まり L で、`Σ_L x ≤ 2` と、どの e ∈ L にも「x_e = 1 なら L のほかのどれかが 1」を言う行 (`Σ_K x ≤ Σ_T x`、e ∈ K) がある。
//! L の中で「同時に 1 になれる」対のグラフが 2 部で、つながった成分ごとの両側 A_c・B_c の中はどれも同時に 1 になれないとき、
//! `Σ_{A_c} x = Σ_{B_c} x` (成分ごと) と `Σ_c Σ_{A_c} x ≤ 1` に置き換える。
use super::super::problem::MipProblem;
use super::{Budget, Edit};
use crate::presolve::rowerr;

/// 行 i の係数がどれも同じ大きさで、列がどれも 0-1 なら、その大きさ
fn unit(p: &MipProblem, i: usize) -> Option<f64> {
    let r = &p.rows[i];
    let a = r.first()?.1.abs();
    (r.len() >= 2 && r.iter().all(|&(j, v)| v.abs() == a && p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0)).then_some(a)
}

/// 2 部の分け: 列 L[k] の (成分, 側)
fn split(l: usize, conf: &[Vec<bool>]) -> Option<Vec<(usize, bool)>> {
    let mut at: Vec<Option<(usize, bool)>> = vec![None; l];
    let mut nc = 0;
    for s in 0..l {
        if at[s].is_some() {
            continue;
        }
        at[s] = Some((nc, false));
        let mut st = vec![s];
        while let Some(a) = st.pop() {
            let sd = at[a].unwrap().1;
            for b in (0..l).filter(|&b| b != a && !conf[a][b]) {
                match at[b] {
                    None => {
                        at[b] = Some((nc, !sd));
                        st.push(b);
                    }
                    Some((_, t)) if t == sd => return None,
                    _ => {}
                }
            }
        }
        nc += 1;
    }
    Some(at.into_iter().map(|t| t.unwrap()).collect())
}

pub(super) fn run(p: &MipProblem) -> Option<Edit> {
    let un: Vec<Option<f64>> = (0..p.m).map(|i| unit(p, i)).collect();
    let two: Vec<usize> = (0..p.m)
        .filter(|&i| un[i].is_some_and(|a| {
            let s = p.rows[i][0].1.signum();
            let (lo, up) = if s > 0.0 { (p.row_lo[i], p.row_up[i]) } else { (-p.row_up[i], -p.row_lo[i]) };
            up == 2.0 * a && lo <= 0.0 && p.rows[i].len() >= 3 && p.rows[i].iter().all(|t| t.1.signum() == s)
        }) && rowerr::logic(&p.rows[i]) == 0.0)
        .collect();
    if two.is_empty() {
        return None;
    }
    // 含意の行 `Σ_K x ≤ Σ_T x`: 行ごとに、K が正の係数か (両側とも 0 の等式は両向き)
    let imp = |i: usize, pos: bool| un[i].is_some() && (if pos { p.row_up[i] } else { -p.row_lo[i] }) == 0.0;
    // 列 → (「同時に高々 1 つ」の行側の番号)。行側 i*2+s で、係数が (右辺 − 最小活動量) の半分を越える 0-1 列
    let mut pk: Vec<Vec<u32>> = vec![Vec::new(); p.n];
    for i in 0..p.m {
        let err = rowerr::logic(&p.rows[i]);
        for (s, sg) in [1.0f64, -1.0].into_iter().enumerate() {
            let b = if sg > 0.0 { p.row_up[i] } else { -p.row_lo[i] } + err;
            let mn: f64 = p.rows[i].iter().map(|&(j, a)| if sg * a > 0.0 { sg * a * p.col_lo[j] } else { sg * a * p.col_up[j] }).sum();
            if !(b - mn).is_finite() {
                continue;
            }
            let half = 0.5 * (b - mn) + 1e-6 * (b.abs() + mn.abs()).max(1.0);
            for &(j, a) in &p.rows[i] {
                if sg * a > half && p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0 {
                    pk[j].push((2 * i + s) as u32);
                }
            }
        }
    }
    let mut bud = Budget::new(p.nnz);
    let mut dead = vec![false; p.m];
    let mut add = Vec::new();
    let mut loc = vec![usize::MAX; p.n];
    // 行側 → 今の点の中の列
    let mut bucket: crate::fixhash::HashMap<u32, Vec<usize>> = Default::default();
    for i in two {
        let l: Vec<usize> = p.rows[i].iter().map(|t| t.0).collect();
        if !bud.spend(l.iter().map(|&j| p.cols[j].len()).sum()) {
            break;
        }
        // 含意の行のない列があれば点ではない (対の表を作る前に安く落とす)
        if !l.iter().all(|&e| p.cols[e].iter().any(|&(r, a)| imp(r, a > 0.0))) {
            continue;
        }
        // 始めた候補は最後まで確かめる (枠は次の候補を始めるかだけに使う)
        bud.spend(l.len() * l.len());
        bucket.clear();
        for (k, &j) in l.iter().enumerate() {
            loc[j] = k;
            pk[j].iter().for_each(|&r| bucket.entry(r).or_default().push(k));
        }
        let mut conf = vec![vec![false; l.len()]; l.len()];
        for v in bucket.values() {
            for (x, &a) in v.iter().enumerate() {
                for &b in &v[..x] {
                    conf[a][b] = true;
                    conf[b][a] = true;
                }
            }
        }
        let at = split(l.len(), &conf);
        // e の含意の行: T の列は、e と同時に 1 になれないか、e の向かい側
        let held = at.as_ref().is_some_and(|at| {
            l.iter().enumerate().all(|(k, &e)| {
                p.cols[e].iter().any(|&(r, a)| {
                    if !imp(r, a > 0.0) || rowerr::logic(&p.rows[r]) != 0.0 {
                        return false;
                    }
                    bud.spend(p.rows[r].len());
                    p.rows[r].iter().filter(|t| (t.1 > 0.0) != (a > 0.0)).all(|&(t, _)| {
                        let q = loc[t];
                        if q != usize::MAX { conf[k][q] || at[q] == (at[k].0, !at[k].1) } else { pk[t].iter().any(|s| pk[e].binary_search(s).is_ok()) }
                    })
                })
            })
        });
        if held {
            bud.found();
            let at = at.unwrap();
            let nc = at.iter().map(|t| t.0).max().unwrap() + 1;
            dead[i] = true;
            for c in 0..nc {
                add.push(((0..l.len()).filter(|&k| at[k].0 == c).map(|k| (l[k], if at[k].1 { -1.0 } else { 1.0 })).collect::<Vec<_>>(), 0.0, 0.0));
            }
            let one: Vec<(usize, f64)> = (0..l.len()).filter(|&k| !at[k].1).map(|k| (l[k], 1.0)).collect();
            if one.len() > 1 {
                add.push((one, f64::NEG_INFINITY, 1.0));
            }
            // 新しい式から出る含意の行: K が L の中で、T が K のどの列の向かい側も全部含む
            for &e in &l {
                for &(r, a) in &p.cols[e] {
                    let pos = a > 0.0;
                    if dead[r] || !imp(r, pos) || (p.row_lo[r].is_finite() && p.row_up[r].is_finite()) {
                        continue;
                    }
                    let (mut need, mut has) = (vec![false; l.len()], vec![false; l.len()]);
                    let mut inside = true;
                    for &(t, v) in &p.rows[r] {
                        let q = loc[t];
                        if (v > 0.0) != pos {
                            if q != usize::MAX {
                                has[q] = true;
                            }
                        } else if q == usize::MAX {
                            inside = false;
                            break;
                        } else {
                            (0..l.len()).filter(|&b| at[b] == (at[q].0, !at[q].1)).for_each(|b| need[b] = true);
                        }
                    }
                    dead[r] = inside && need.iter().zip(&has).all(|(n, h)| !n || *h);
                }
            }
        }
        l.iter().for_each(|&j| loc[j] = usize::MAX);
    }
    (!add.is_empty()).then_some(Edit { dead, add, ..Default::default() })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 乱数の小さい点の総当たり: 置き換えの前後で 0-1 の解の集まりが同じ
    #[test]
    fn keeps_the_solution_set() {
        let mut s = 5u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut gone, mut sols) = (0, 0, 0);
        for _ in 0..3000 {
            let n = 4 + rnd(6) as usize;
            let l: Vec<usize> = (0..n).filter(|_| rnd(5) > 0).collect();
            if l.len() < 3 {
                continue;
            }
            // 側と成分を決め、同じ側・違う成分の対を衝突の行にする (たまに 1 つ抜く)
            let at: Vec<(u64, u64)> = (0..n).map(|_| (rnd(2), rnd(2))).collect();
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
            for (x, &a) in l.iter().enumerate() {
                for &b in &l[..x] {
                    if (at[a].0 != at[b].0 || at[a].1 == at[b].1) && rnd(40) > 0 {
                        rows.push((vec![(b, 1.0), (a, 1.0)], f64::NEG_INFINITY, 1.0));
                    }
                }
            }
            let c = 1.0 + rnd(3) as f64;
            rows.push((l.iter().map(|&j| (j, c)).collect(), f64::NEG_INFINITY, 2.0 * c));
            for &e in &l {
                if rnd(60) > 0 {
                    let full = rnd(4) > 0;
                    // たまに K を 2 列にする
                    let e2 = if rnd(4) == 0 { l[rnd(l.len() as u64) as usize] } else { e };
                    let r: Vec<(usize, f64)> = (0..n).filter(|&j| j == e || j == e2 || (l.contains(&j) && (full || rnd(4) > 0))).map(|j| (j, if j == e || j == e2 { 1.0 } else { -1.0 })).collect();
                    if r.len() > 1 {
                        rows.push((r, f64::NEG_INFINITY, 0.0));
                    }
                }
            }
            for r in rows.iter_mut() {
                if rnd(2) == 0 {
                    r.0.iter_mut().for_each(|t| t.1 = -t.1);
                    (r.1, r.2) = (-r.2, -r.1);
                }
            }
            let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(e) = run(&p) else { continue };
            hit += 1;
            gone += e.dead.iter().filter(|d| **d).count();
            let new: Vec<_> = rows.iter().zip(&e.dead).filter(|t| !t.1).map(|t| t.0.clone()).chain(e.add).collect();
            for code in 0..1usize << n {
                let ok = |rs: &[(Vec<(usize, f64)>, f64, f64)]| rs.iter().all(|r| { let t: f64 = r.0.iter().map(|&(j, a)| a * (code >> j & 1) as f64).sum(); t >= r.1 && t <= r.2 });
                assert_eq!(ok(&rows), ok(&new), "{rows:?} -> {new:?} {code:b}");
                sols += usize::from(ok(&rows) && code != 0);
            }
        }
        assert!(hit > 500 && gone > 2 * hit && sols > 500, "{hit} {gone} {sols}");
    }
}
