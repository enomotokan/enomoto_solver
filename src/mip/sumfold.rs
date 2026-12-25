//! 診断 `ENOMOTO_MIP_SUMFOLD_DUMP=前置き` (既定では使わない。解かずに終わる。analysis/sumfold_20261225): 等分割 (色の細分化) で畳み、整数の組を
//! 「和だけ整数」にした問題を書き出す。畳みの本体は [`crate::simplex::lp_fold`]。
//!
//! 等分割で平均した点 x̄ は LP の可行領域に残り、組の和と目的値は x と同じ (Fischetti・Liberti の orbital shrinking の等分割版)。元の整数解の
//! 組の和 y_Q = Σ λ_w (x_w − δ_w) は、組の全員が整数列で δ_w も整数なら整数なので、和だけを整数にした問題は元の MIP の緩和になる。
//! 既定の `ENOMOTO_MIP_FOLD` と違い、和を元の列に配れるか (TU) は見ないので、解は戻せず下界にだけ使える。
//!
//! 書き出すのは最小化の形で、`<前置き>.o` 元の問題、`.of` 元の問題を畳んだもの (列の対応は `.of.map`、`.pf` も同じ)、`.p` 前処理の後 (対称性を崩す行を足す前)、`.pf` それを畳んだもの
//! (どれも `.mps`)。数は標準エラーの `SUMFOLD` の行。

use super::problem::MipProblem;
use crate::simplex::lp_fold::{opts_from_env, Fold, FoldIn};

/// 「和だけ整数」の形で畳む。畳めなければ (縮みが足りないときも) `None`。返すのは (畳み方, 畳んだ問題, 連続に緩めた整数の列の数)
pub(crate) fn fold(p: &MipProblem) -> Option<(Fold, MipProblem, usize)> {
    let keys = vec![0u64; p.n];
    let fin = FoldIn { col_lo: &p.col_lo, col_up: &p.col_up, cost: &p.cost, is_int: &p.is_int, rows: &p.rows, row_lo: &p.row_lo, row_up: &p.row_up, int_key: Some(&keys), single: None };
    let f = Fold::build(&fin, opts_from_env(true))?;
    let r = &f.red;
    // 和が整数と言えない組 (整数でない列や、整数でない δ が混ざる) は連続に緩める
    let mut is_int = r.is_int.clone();
    let mut relaxed = 0;
    for (q, mem) in f.red_members.iter().enumerate() {
        if is_int[q] && !mem.iter().all(|&w| p.is_int[w as usize] && f.col_off[w as usize].fract() == 0.0) {
            is_int[q] = false;
            relaxed += 1;
        }
    }
    let q = MipProblem::from_rows(r.col_lo.clone(), r.col_up.clone(), r.cost.clone(), p.offset + r.offset, p.sense_sign, is_int, r.rows.clone(), r.row_lo.clone(), r.row_up.clone());
    Some((f, q, relaxed))
}

/// 書き出す (両側とも無限の行は [`MipProblem::write_mps`] で書けないので除く)
fn write(p: &MipProblem, path: &str) {
    let k: Vec<usize> = (0..p.m).filter(|&i| p.row_lo[i].is_finite() || p.row_up[i].is_finite()).collect();
    let q = MipProblem::from_rows(
        p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(),
        k.iter().map(|&i| p.rows[i].clone()).collect::<Vec<_>>(), k.iter().map(|&i| p.row_lo[i]).collect(), k.iter().map(|&i| p.row_up[i]).collect(),
    );
    if let Err(e) = q.write_mps(path) {
        eprintln!("SUMFOLD write {path}: {e}");
    }
}

/// 畳んだ列から元の列への対応: 1 行に 1 つの畳んだ列 `q 倍率 w:λ:δ ...` (y_q = 倍率 × Σ λ_w (x_w − δ_w)。整数の組は和なので 1、連続の組は平均)。
/// 畳んだ問題の不等式 Σ g_q y_q ≤ h は、これを代入すれば元の問題でも成り立つ (analysis/sumfold_20261225/pullback.py)
fn write_map(f: &Fold, path: &str) {
    let mut s = String::new();
    for (q, mem) in f.red_members.iter().enumerate() {
        s += &format!("{q} {:e}", f.red_scale[q] / mem.len().max(1) as f64);
        for &w in mem {
            s += &format!(" {w}:{:e}:{:e}", f.col_sign[w as usize], f.col_off[w as usize]);
        }
        s.push('\n');
    }
    if let Err(e) = std::fs::write(path, s) {
        eprintln!("SUMFOLD write {path}: {e}");
    }
}

/// 診断 `ENOMOTO_MIP_DEBUG_ROOT_ROWS` の行 (pullback.py が書く): 1 行目は列の数、続きは 1 行に 1 本 `下限 上限 j:a ...`。
/// 列の番号は解く問題のもの。前処理が代入で消した列は番号だけ残って値に意味がないので、前処理の後の問題 (`.p.mps`) を
/// `ENOMOTO_MIP_NO_PRESOLVE=1` で解くときだけ使う (そうでなければ止める)
pub(super) fn read_rows(path: &str, n: usize) -> Vec<(Vec<(usize, f64)>, f64, f64)> {
    assert!(env_str!("ENOMOTO_MIP_NO_PRESOLVE").is_some(), "ENOMOTO_MIP_DEBUG_ROOT_ROWS は ENOMOTO_MIP_NO_PRESOLVE=1 と一緒に使う");
    let s = std::fs::read_to_string(path).expect("ROOT_ROWS");
    let mut it = s.lines();
    assert_eq!(it.next().and_then(|v| v.trim().parse::<usize>().ok()), Some(n), "ROOT_ROWS: 列の数が違う");
    it.map(|l| {
        let mut t = l.split_whitespace();
        let mut num = || t.next().and_then(|v| v.parse::<f64>().ok()).expect("ROOT_ROWS: 境界");
        let (lo, up) = (num(), num());
        let c = t.map(|e| e.split_once(':').and_then(|(j, a)| Some((j.parse().ok()?, a.parse().ok()?))).expect("ROOT_ROWS: 項")).collect();
        (c, lo, up)
    })
    .collect()
}

/// 前処理の記録を書く (元の問題の行を前処理の後の問題の行に直す診断 translate.py 用。x = d ∘ x' の後、下の段を上から順に行へ代入する):
/// `D j d` (1 でない尺度)、`S j 右辺 係数 下限 上限 k:a ...` (x_j = (右辺 − Σ a x_k) / 係数)、`P j 残す列 s j の下限 上限` (z = x_残す列 + s x_j)、
/// `N j 下限 上限` (一次式で書けない: 強制列・スラック列)
pub(super) fn write_log(steps: &[crate::presolve::PostsolveStep], d: &[f64], path: &str) {
    use crate::presolve::PostsolveStep as P;
    use std::fmt::Write as _;
    let mut s = String::new();
    for (j, d) in d.iter().enumerate().filter(|x| *x.1 != 1.0) {
        let _ = writeln!(s, "D {j} {d:e}");
    }
    for t in steps {
        let _ = match t {
            P::Sub(b) => {
                let _ = write!(s, "S {} {:e} {:e} {:e} {:e}", b.var, b.rhs, b.coeff, b.lb, b.ub);
                for &(k, a) in &b.terms {
                    let _ = write!(s, " {k}:{a:e}");
                }
                writeln!(s)
            }
            P::ParallelCol(b) => writeln!(s, "P {} {} {:e} {:e} {:e}", b.var, b.kept, b.s, b.var_lb, b.var_ub),
            P::Forcing(b) => writeln!(s, "N {} {:e} {:e}", b.var, b.lb, b.ub),
            P::Slack(b) => writeln!(s, "N {} {:e} {:e}", b.var, b.lb, b.ub),
        };
    }
    if let Err(e) = std::fs::write(path, s) {
        eprintln!("SUMFOLD write {path}: {e}");
    }
}

/// 数を出し、前置きが `-` でなければ書き出す
pub(crate) fn dump(p: &MipProblem, prefix: &str) {
    let one = |p: &MipProblem, tag: &str| {
        let t = std::time::Instant::now();
        let free = |q: &MipProblem| (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count();
        let def = super::fold::try_fold_with(p, false, "rinq").map(|d| (d.q.n, d.q.m, d.fold.stats.int_groups));
        match fold(p) {
            Some((f, q, relaxed)) => {
                let st = &f.stats;
                eprintln!(
                    "SUMFOLD {tag}: sense {} n {} m {} nint {} free {} -> n {} m {} nint {} free {}; int groups {} with {} cols, relaxed {relaxed}, bip cols {}; default fold {def:?}; {:.2}s",
                    p.sense_sign, p.n, p.m, p.nint, free(p), q.n, q.m, q.nint, free(&q), st.int_groups, st.int_grouped_cols, st.bip_cols, t.elapsed().as_secs_f64()
                );
                if prefix != "-" {
                    write(&q, &format!("{prefix}.{tag}f.mps"));
                    write_map(&f, &format!("{prefix}.{tag}f.map"));
                }
            }
            None => eprintln!("SUMFOLD {tag}: sense {} n {} m {} nint {} free {} -> no fold; default fold {def:?}; {:.2}s", p.sense_sign, p.n, p.m, p.nint, free(p), t.elapsed().as_secs_f64()),
        }
        if prefix != "-" {
            write(p, &format!("{prefix}.{tag}.mps"));
        }
    };
    one(p, "o");
    match super::presolve_for_fold(p, false) {
        Some((q, _)) => one(&q, "p"),
        None => eprintln!("SUMFOLD p: presolve changed nothing or proved infeasibility"),
    }
}

/// 診断 `ENOMOTO_MIP_SUMFOLD_LP=前置き` (既定では使わない): 根の LP (整数性は無視、固定列は右辺へ移す) がどれだけ畳めるかと細分化の秒を出す。
/// 対称性を崩す行を足す前 (`b`) と後 (`s`) で呼び、後の回で終わる。前置きが `-` でなければ LP と畳んだ LP を書き出す。
pub(crate) fn lp(p: &MipProblem, tag: &str) {
    let Some(prefix) = env_str!("ENOMOTO_MIP_SUMFOLD_LP") else { return };
    let mut id = vec![usize::MAX; p.n];
    let keep: Vec<usize> = (0..p.n).filter(|&j| p.col_lo[j] < p.col_up[j]).collect();
    for (k, &j) in keep.iter().enumerate() {
        id[j] = k;
    }
    let mut offset = p.offset;
    for j in 0..p.n {
        if id[j] == usize::MAX {
            offset += p.cost[j] * p.col_lo[j];
        }
    }
    let (mut rows, mut lo, mut up) = (Vec::new(), Vec::new(), Vec::new());
    for i in 0..p.m {
        let mut sh = 0.0;
        let mut r = Vec::new();
        for &(j, a) in &p.rows[i] {
            if id[j] == usize::MAX {
                sh += a * p.col_lo[j];
            } else {
                r.push((id[j], a));
            }
        }
        if !r.is_empty() && (p.row_lo[i].is_finite() || p.row_up[i].is_finite()) {
            rows.push(r);
            lo.push(p.row_lo[i] - sh);
            up.push(p.row_up[i] - sh);
        }
    }
    let pick = |v: &[f64]| -> Vec<f64> { keep.iter().map(|&j| v[j]).collect() };
    let q = MipProblem::from_rows(pick(&p.col_lo), pick(&p.col_up), pick(&p.cost), offset, p.sense_sign, vec![false; keep.len()], rows, lo, up);
    let fin = FoldIn { col_lo: &q.col_lo, col_up: &q.col_up, cost: &q.cost, is_int: &q.is_int, rows: &q.rows, row_lo: &q.row_lo, row_up: &q.row_up, int_key: None, single: None };
    let t = std::time::Instant::now();
    let f = Fold::build(&fin, opts_from_env(true));
    let secs = t.elapsed().as_secs_f64();
    if prefix != "-" {
        write(&q, &format!("{prefix}.L{tag}.mps"));
    }
    match f {
        Some(f) => {
            let r = &f.red;
            let rq = MipProblem::from_rows(r.col_lo.clone(), r.col_up.clone(), r.cost.clone(), q.offset + r.offset, q.sense_sign, r.is_int.clone(), r.rows.clone(), r.row_lo.clone(), r.row_up.clone());
            eprintln!("SUMFOLD_LP {tag}: n {} m {} nnz {} -> n {} m {} nnz {} rounds {} refine {secs:.4}s", q.n, q.m, q.nnz, rq.n, rq.m, rq.nnz, f.stats.rounds);
            if prefix != "-" {
                write(&rq, &format!("{prefix}.L{tag}f.mps"));
            }
        }
        None => eprintln!("SUMFOLD_LP {tag}: n {} m {} nnz {} -> no fold refine {secs:.4}s", q.n, q.m, q.nnz),
    }
    if tag == "s" {
        std::process::exit(0);
    }
}
