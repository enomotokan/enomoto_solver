//! Fourier-Motzkin 消去による連続列の消去 (試作 `ENOMOTO_MIP_FMELIM`、整数最適化の前処理だけ。既定では使わない)。
//!
//! HiGHS 1.16.0 の前処理に入った Fourier-Motzkin 消去 (PR #3255、`HPresolveFourierMotzkin.cpp`。Zhang・Ploskas・Sahinidis,
//! "A novel linear optimization presolve technique based on Fourier-Motzkin elimination", Math. Prog. Comp. 18 (2026))
//! の規則を読み、自前の書き方で作った (HiGHS は MIT ライセンス。コードは写していない)。記録は analysis/fmelim_20261211/。
//!
//! 対象: 費用 0 の連続列 `j` で、等式の行 (`A`) に現れず、`G` (`<=` に正規化済み) の行にだけ現れるもの。
//! `j` の係数が正の行の集まり `P` (上限が有限なら `x_j <= ub` も 1 本の行として入れる) と、負の行の集まり `M`
//! (下限が有限なら `-x_j <= -lb`) がどちらも空でないとき、`P × M` の各組の非負結合で `j` を消した行を作り、
//! `j` の現れる元の行を取り除く。`j` は連続なので、ほかの列 (整数列を含む) の値を何に固定しても、`j` について
//! 実行可能な値がある ⇔ 作った行がすべて成り立つ (1 変数の区間 `[max 下側, min 上側]` が空でない ⇔ 各組で
//! 下側 <= 上側)。したがって問題の実行可能な集合をほかの列へ射影したものは変わらず、費用 0 なので目的値も変わらない。
//! (`P` か `M` が空のときは、双対の固定・強制列の規則が扱うので触らない。)
//!
//! 結合の重み (HiGHS と同じ、論文 4.3 節): `P` の行の `j` の係数の絶対値 `p`、`M` の行の `m` に対し `s = p m / (p + m)`、
//! `P` の行に `s / p`、`M` の行に `s / m` を掛けて足す (違反の許容を元の行と同じ程度に保つ)。
//!
//! 消すかどうか: 作る行 (上下限だけで常に成り立つ行・空の行は捨てる) の非零の数と行の数が、どちらも取り除く元の行
//! (上下限の行は数えない。LP に残る行・非零だけ) を超えず、少なくとも一方が減るときだけ消す (段 3、analysis/fmelim_20261211 の 7 節。
//! 段 2 までは HiGHS の `isReduction` と同じく非零だけを見て上下限の行も 1 個と数えていたが、neos-873061 では行が 144 -> 234 に
//! 増えて根の LP が 33% 遅くなった)。HiGHS は結合前に非零の数を見積もるが、ここでは実際に作って数える。係数の絶対値が `[1e-3, 1e3]` を外れる列は扱わない (HiGHS と同じ)。
//! 作る行が空になり右辺が負 (どの値でも成り立たない) なら、消さずに残す (実行不能の判定はほかの規則・LP に任せる。
//! [`super::slackcol`] の空の区間の誤り (analysis/wrongans_20261112.md) と同じ形を避ける)。
//!
//! 後処理: 消した列ごとに、取り除く前の行 (他の項, 右辺, `j` の係数) と上下限を [`super::slackcol::SlackCol`] に記録する。
//! 後処理のログを逆順に当てると、後で消した列から値が決まる。前に消した列の行には、後で消した列が現れうるが、その値は
//! 既に決まっている (後で消した列の行は前に消した列を含まない)。

use super::slackcol::SlackCol;

/// 列の係数の絶対値の範囲 (HiGHS の `maxCoef` と同じ)。
const MAX_COEF: f64 = 1e3;
/// 1 列あたりの結合の組 (`|P| * |M|`) の上限。
const MAX_PAIRS: usize = 400;
/// 結合でできた係数を 0 とみなす絶対値。
const ZERO_TOL: f64 = 1e-12;

/// 消去の結果の数 (診断用)。
#[derive(Default, Debug, Clone, Copy)]
pub struct FmStats {
    pub cols: usize,
    pub rows_removed: usize,
    pub rows_added: usize,
    pub nnz_before: usize,
    pub nnz_after: usize,
}

/// 作った行 1 本: 項と右辺 (`Σ a_k x_k <= rhs`)。
type Row = (Vec<(usize, f64)>, f64);

/// 行の左辺の最大値 (上下限から)。無限なら `None`。
fn max_activity(terms: &[(usize, f64)], lb: &[f64], ub: &[f64]) -> Option<f64> {
    let mut s = 0.0;
    for &(k, a) in terms {
        let v = if a > 0.0 { a * ub[k] } else { a * lb[k] };
        if !v.is_finite() {
            return None;
        }
        s += v;
    }
    Some(s)
}

/// 2 本の行 (`j` の項を除いたもの) を重みを付けて足す。`mark` は列ごとの作業用 (使い終わると全部 `usize::MAX` に戻す)。
fn combine(p: &Row, ps: f64, m: &Row, ms: f64, mark: &mut [usize]) -> Row {
    let mut out: Vec<(usize, f64)> = Vec::with_capacity(p.0.len() + m.0.len());
    for (terms, w) in [(&p.0, ps), (&m.0, ms)] {
        for &(k, a) in terms {
            if mark[k] == usize::MAX {
                mark[k] = out.len();
                out.push((k, w * a));
            } else {
                out[mark[k]].1 += w * a;
            }
        }
    }
    for t in &out {
        mark[t.0] = usize::MAX;
    }
    out.retain(|t| t.1.abs() > ZERO_TOL);
    // 試作 `ENOMOTO_T_FMELIM_SORT` (既定 0 = 切): 作った行を列の昇順に直す。切では 1 本目の項の後ろに 2 本目の項が並び、行が昇順であることを使う
    // 後ろの段 (`mip::liftspp` の二分探索) が項を見落とす (analysis/locality_20261227 の 8 節)
    if tunable!("ENOMOTO_T_FMELIM_SORT", 0u8, u8) != 0 {
        out.sort_unstable_by_key(|t| t.0);
    }
    (out, ps * p.1 + ms * m.1)
}

/// 費用 0 の連続列を Fourier-Motzkin 消去で消す。`real_rows`/`real_rhs` (`G` の多変数行、`<=`) を書き換え、消した列の
/// 後処理の記録を消した順に返す。消した列の上下限は呼び出し側で `[0, 0]` に固定すること。
/// 試作の `h` ([`eliminate`] の消すかどうか): `ENOMOTO_MIP_FMELIM` の値 (`all` 以外) に `h` があるか
fn rows_up_ok() -> bool {
    env_str!("ENOMOTO_MIP_FMELIM").is_some_and(|v| v != "all" && v.contains('h'))
}

pub fn eliminate(
    n: usize,
    in_equality: &[bool],
    real_rows: &mut Vec<Vec<(usize, f64)>>,
    real_rhs: &mut Vec<f64>,
    c: &[f64],
    lb: &[f64],
    ub: &[f64],
    is_int: &dyn Fn(usize) -> bool,
) -> (Vec<SlackCol>, FmStats) {
    let mut stats = FmStats::default();
    let coef_ok = |a: f64| {
        let x = a.abs();
        (1.0 / MAX_COEF..=MAX_COEF).contains(&x)
    };
    let base_cand = |j: usize| c[j] == 0.0 && !in_equality[j] && !is_int(j) && lb[j] < ub[j];
    if !(0..n).any(base_cand) {
        return (Vec::new(), stats);
    }
    // 行 (取り除いた行は `None`)、列ごとに現れる行 (取り除いた行も残りうるので読むときに確かめる)
    let mut rows: Vec<Option<Row>> = real_rows.drain(..).zip(real_rhs.drain(..)).map(Some).collect();
    let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); n];
    for (i, r) in rows.iter().enumerate() {
        for &(k, _) in &r.as_ref().unwrap().0 {
            col_rows[k].push(i);
        }
    }
    let mut mark = vec![usize::MAX; n];
    // 候補を列の長さの順に並べる (短い列ほど作る行が少ない)。消した後に影響を受けた列は待ち行列の後ろに足し直す
    let mut queue: Vec<usize> = (0..n).filter(|&j| base_cand(j) && !col_rows[j].is_empty()).collect();
    queue.sort_by_key(|&j| col_rows[j].len());
    let mut queued = vec![false; n];
    for &j in &queue {
        queued[j] = true;
    }
    let mut eliminated = vec![false; n];
    let mut out = Vec::new();
    let mut qi = 0;
    // 待ち行列に足し直す回数の上限 (列の数の 4 倍)
    let mut budget = 4 * n + 16;
    while qi < queue.len() {
        let j = queue[qi];
        qi += 1;
        queued[j] = false;
        if eliminated[j] {
            continue;
        }
        // j の現れる生きている行 (重複を除く)
        let mut live: Vec<usize> = col_rows[j].iter().copied().filter(|&i| rows[i].is_some()).collect();
        live.sort_unstable();
        live.dedup();
        col_rows[j] = live.clone();
        if live.is_empty() {
            continue;
        }
        // P・M に分ける (行の j の係数、他の項の行)
        let mut plus: Vec<(f64, Row)> = Vec::new();
        let mut minus: Vec<(f64, Row)> = Vec::new();
        let mut ok = true;
        // 取り除く元の行の非零 (j の係数を含む)。上下限の行は LP の行ではないので数えない
        let mut nnz_old = 0usize;
        for &i in &live {
            let (terms, rhs) = rows[i].as_ref().unwrap();
            let a = terms.iter().filter(|t| t.0 == j).map(|t| t.1).sum::<f64>();
            if !coef_ok(a) {
                ok = false;
                break;
            }
            nnz_old += terms.len();
            let other: Vec<(usize, f64)> = terms.iter().copied().filter(|t| t.0 != j).collect();
            if a > 0.0 {
                plus.push((a, (other, *rhs)));
            } else {
                minus.push((-a, (other, *rhs)));
            }
        }
        if !ok {
            continue;
        }
        if ub[j].is_finite() {
            plus.push((1.0, (Vec::new(), ub[j])));
        }
        if lb[j].is_finite() {
            minus.push((1.0, (Vec::new(), -lb[j])));
        }
        if plus.is_empty() || minus.is_empty() || plus.len() * minus.len() > MAX_PAIRS {
            continue;
        }
        let n_old_rows = live.len();
        // 結合した行を作る
        let mut new_rows: Vec<Row> = Vec::with_capacity(plus.len() * minus.len());
        let mut nnz_new = 0usize;
        let mut infeasible = false;
        'outer: for (pa, pr) in &plus {
            for (ma, mr) in &minus {
                let s = pa * ma / (pa + ma);
                let row = combine(pr, s / pa, mr, s / ma, &mut mark);
                let tol = 1e-9 * (1.0 + row.1.abs());
                if row.0.is_empty() {
                    if row.1 < -tol {
                        infeasible = true;
                        break 'outer;
                    }
                    continue;
                }
                // 上下限だけで常に成り立つ行は捨てる
                if let Some(mx) = max_activity(&row.0, lb, ub) {
                    if mx <= row.1 - tol {
                        continue;
                    }
                }
                nnz_new += row.0.len();
                new_rows.push(row);
            }
        }
        if infeasible {
            continue;
        }
        // 非零も行も増やさず、どちらかを減らすときだけ消す。試作 (`ENOMOTO_MIP_FMELIM` の値に `h`、analysis/renswhy_20261228 の 9 節):
        // 非零が増えなければ、行が `ENOMOTO_T_MIP_FMELIM_ROWS_UP` (既定 2) 本まで増えても消す (HiGHS の `isReduction` の非零の減りに近い形)
        let rows_up = if rows_up_ok() { tunable!("ENOMOTO_T_MIP_FMELIM_ROWS_UP", 2usize, usize) } else { 0 };
        let reduces = nnz_new <= nnz_old && new_rows.len() <= n_old_rows + rows_up && (nnz_new < nnz_old || new_rows.len() < n_old_rows);
        if !reduces {
            continue;
        }
        // 消す: 後処理の記録 (取り除く前の行と上下限)
        let mut rec = SlackCol { var: j, lb: lb[j], ub: ub[j], rows: Vec::with_capacity(live.len()) };
        let mut affected: Vec<usize> = Vec::new();
        for &i in &live {
            let (terms, rhs) = rows[i].take().unwrap();
            let a = terms.iter().filter(|t| t.0 == j).map(|t| t.1).sum::<f64>();
            let other: Vec<(usize, f64)> = terms.into_iter().filter(|t| t.0 != j).collect();
            affected.extend(other.iter().map(|t| t.0));
            rec.rows.push((other, rhs, a));
        }
        stats.cols += 1;
        stats.rows_removed += live.len();
        stats.rows_added += new_rows.len();
        stats.nnz_before += nnz_old;
        stats.nnz_after += nnz_new;
        for row in new_rows {
            let i = rows.len();
            for &(k, _) in &row.0 {
                col_rows[k].push(i);
            }
            rows.push(Some(row));
        }
        eliminated[j] = true;
        col_rows[j].clear();
        out.push(rec);
        // 影響を受けた候補の列を待ち行列に足し直す
        affected.sort_unstable();
        affected.dedup();
        for k in affected {
            if !eliminated[k] && !queued[k] && base_cand(k) && budget > 0 {
                budget -= 1;
                queued[k] = true;
                queue.push(k);
            }
        }
    }
    for r in rows.into_iter().flatten() {
        real_rows.push(r.0);
        real_rhs.push(r.1);
    }
    (out, stats)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn feasible(rows: &[Vec<(usize, f64)>], rhs: &[f64], x: &[f64]) -> bool {
        rows.iter().zip(rhs).all(|(r, &h)| r.iter().map(|&(k, a)| a * x[k]).sum::<f64>() <= h + 1e-9)
    }

    #[test]
    fn eliminates_a_continuous_column_between_two_rows() {
        // x0 - y <= 0, -x1 + y <= 0 (y は費用 0 の連続列、自由)。y を消すと x0 - x1 <= 0
        let mut rows = vec![vec![(0, 1.0), (2, -1.0)], vec![(1, -1.0), (2, 1.0)]];
        let mut rhs = vec![0.0, 0.0];
        let c = vec![1.0, -1.0, 0.0];
        let lb = vec![0.0, 0.0, f64::NEG_INFINITY];
        let ub = vec![5.0, 5.0, f64::INFINITY];
        let orig = (rows.clone(), rhs.clone());
        let (recs, st) = eliminate(3, &[false; 3], &mut rows, &mut rhs, &c, &lb, &ub, &|j| j < 2);
        assert_eq!(st.cols, 1);
        assert_eq!(rows.len(), 1);
        for (x0, x1) in [(0.0, 0.0), (1.0, 3.0), (2.0, 2.0), (4.0, 1.0)] {
            let mut x = vec![x0, x1, 0.0];
            let red_ok = feasible(&rows, &rhs, &x);
            for r in recs.iter().rev() {
                r.apply(&mut x);
            }
            assert_eq!(red_ok, x0 <= x1);
            if red_ok {
                assert!(feasible(&orig.0, &orig.1, &x), "{x:?}");
            }
        }
    }

    #[test]
    fn keeps_a_column_whose_pair_is_infeasible() {
        // y <= 1 - x0 と -y <= -3 (y >= 3) で x0 ∈ [0, 1]: 結合すると x0 <= -2 (上下限で成り立たないが空ではない)。
        // y の範囲が空になる組 (同じ行の反転) では消さない: y - x0 <= 0 と -y + x0 <= -1
        let mut rows = vec![vec![(1, 1.0), (0, -1.0)], vec![(1, -1.0), (0, 1.0)]];
        let mut rhs = vec![0.0, -1.0];
        let c = vec![0.0, 0.0];
        let lb = vec![0.0, f64::NEG_INFINITY];
        let ub = vec![1.0, f64::INFINITY];
        let (recs, _) = eliminate(2, &[false; 2], &mut rows, &mut rhs, &c, &lb, &ub, &|j| j == 0);
        assert!(recs.is_empty());
        assert_eq!(rows.len(), 2);
    }

    #[test]
    fn keeps_a_column_whose_elimination_adds_rows() {
        // y + x0 <= 5, y + x1 <= 5, -y + x2 <= 0 (y は費用 0 の連続列、[0, 10]、x は整数 [0, 6])。y を消すと
        // x0 <= 5, x1 <= 5, x0 + x2 <= 5, x1 + x2 <= 5 で、非零は 6 -> 6 のまま行が 3 -> 4 に増えるので消さない
        // (段 2 までの規則は上下限の行を非零 1 と数えて 7 -> 6 で消していた)
        let mut rows = vec![vec![(3, 1.0), (0, 1.0)], vec![(3, 1.0), (1, 1.0)], vec![(3, -1.0), (2, 1.0)]];
        let mut rhs = vec![5.0, 5.0, 0.0];
        let c = vec![-1.0, -1.0, -1.0, 0.0];
        let lb = vec![0.0; 4];
        let ub = vec![6.0, 6.0, 6.0, 10.0];
        let (recs, _) = eliminate(4, &[false; 4], &mut rows, &mut rhs, &c, &lb, &ub, &|j| j < 3);
        assert!(recs.is_empty());
        assert_eq!(rows.len(), 3);
    }

    #[test]
    fn uses_finite_bounds_as_rows_and_chains() {
        // 2 本の連続列 y1, y2 (費用 0、[0, 10]) を順に消す: x0 + y1 <= 4, -y1 + y2 <= 0, -y2 + x1 <= 0 (x は整数 [0, 6])
        let mut rows = vec![vec![(0, 1.0), (2, 1.0)], vec![(2, -1.0), (3, 1.0)], vec![(3, -1.0), (1, 1.0)]];
        let mut rhs = vec![4.0, 0.0, 0.0];
        let c = vec![-1.0, -1.0, 0.0, 0.0];
        let lb = vec![0.0, 0.0, 0.0, 0.0];
        let ub = vec![6.0, 6.0, 10.0, 10.0];
        let orig = (rows.clone(), rhs.clone());
        let (recs, st) = eliminate(4, &[false; 4], &mut rows, &mut rhs, &c, &lb, &ub, &|j| j < 2);
        assert!(st.cols >= 1);
        for x0 in 0..=6 {
            for x1 in 0..=6 {
                let mut x = vec![x0 as f64, x1 as f64, 0.0, 0.0];
                let red_ok = feasible(&rows, &rhs, &x);
                for r in recs.iter().rev() {
                    r.apply(&mut x);
                }
                // 元の問題で実行可能 ⇔ x0 + x1 <= 4
                assert_eq!(red_ok, x0 + x1 <= 4, "x0 {x0} x1 {x1}");
                if red_ok {
                    assert!(feasible(&orig.0, &orig.1, &x) && (0..4).all(|k| x[k] >= lb[k] - 1e-9 && x[k] <= ub[k] + 1e-9), "{x:?}");
                }
            }
        }
    }
}
