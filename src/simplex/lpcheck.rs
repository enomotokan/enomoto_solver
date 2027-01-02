//! LP の答えの出口での確かめ (analysis/widecoef_20261224)。
//!
//! 係数の範囲が広い問題 (1 桁の係数と 1e7 の係数が同じ行にある) では、前処理の代入・尺度・平行移動の丸めで、実行可能な問題を
//! 「実行不能」と答えたり、元の行を破る点を「最適」と答えたりした。ここでは元の問題のまま、次のどれかなら別の道で解き直す:
//! - 最適と答えた点が、元の行か境界を許容 ([`row_violation`]) を越えて破る。
//! - 前処理が実行不能と判定したが、元の問題の上の厳密な伝播 ([`proves_infeasible`]) では証明できない (前処理は小さい係数で割って境界を
//!   導くので、丸めの誤差が係数の比だけ広がり、破れの大きさでは本物と見分けられない)。
//! - 単体法が結論を出せなかった (実行不能の証明が丸めの大きさの余裕しかない場合を含む。`infeasibility_certified`)。
//!
//! 別の道は、前処理も平行移動もせず、2 の冪の縮尺だけをかけた標準形 ([`exact_form`]。丸めが一切入らない) を単体法で解くもの。
//! 答えを疑わない問題 (ふつうの問題) の道筋は変わらない。
use super::*;
use crate::params::simplex::PRIMAL_FEAS_TOL;
use crate::types::LpOptions;

/// 行の破れの許容: 行の最大係数 (1 未満は 1) に対する相対。単体法は尺度をかけた後の行 (最大係数が 1 前後) で [`PRIMAL_FEAS_TOL`] まで
/// 破れを認め、尺度を戻すとその数倍になりうるので 1 桁の余裕を置く
const ROW_TOL: f64 = 10.0 * PRIMAL_FEAS_TOL;

/// 点 `x` が元の行・境界を許容 [`ROW_TOL`] の内で守っているか (内点法 `lp_solver="interior"` の出口の確かめ用)
pub(crate) fn point_ok(variables: &[VariableData], constraints: &[ConstraintRow], x: &[f64]) -> bool {
    row_violation(variables, constraints, x) <= ROW_TOL
}

/// 固定列 (上下限が同じ) の項を行の大きさに数えないか。固定列の項は定数なので、その係数で割ると許容が係数の分だけ緩む: `x23 - 0.319 x6 + … - 1e6 w >= -1e6`
/// (w = 1 が固定) を 4.0e-5 破る点が 4e-11 の破れに見えて、許容を越えた点を「最適」と返した (`lpfuzz.py` の種 23268、analysis/widecoef_20261224 の 78 節)。
/// 動ける列のない行だけは全部の列で測る。`ENOMOTO_T_LPCHECK_FIXED=0` で以前の動き
fn skip_fixed() -> bool {
    tunable!("ENOMOTO_T_LPCHECK_FIXED", 1usize, usize) != 0
}

/// 点 `x` が元の行・境界を破る量の最大 (行は動ける列の最大係数、境界はその値に対する相対。行の値の計算の丸めの分は引く)。行の破れは、`x` のままと
/// 境界の中へ寄せた点との大きい方を見る: 境界を許容の内で破って行を守る点は、係数が大きいと目的値を許容よりずっと良く見せる
/// (scripts/lp_fuzz_wide.py の LP の種 104594: 上限 10 の列の 8e-6 のはみ出しで目的値が 0.047 ずれた)
fn row_violation(variables: &[VariableData], constraints: &[ConstraintRow], x: &[f64]) -> f64 {
    let mut worst = 0.0f64;
    for (v, &xj) in variables.iter().zip(x) {
        worst = worst.max((v.lb - xj) / v.lb.abs().max(1.0)).max((xj - v.ub) / v.ub.abs().max(1.0));
    }
    let skip = skip_fixed();
    for r in constraints {
        let all = !skip || r.expr.coeffs.iter().all(|(&j, _)| variables[j].lb == variables[j].ub);
        let (mut act, mut abs, mut big) = (r.expr.constant, r.expr.constant.abs() + r.rhs.abs(), 1.0f64);
        let mut inside = act;
        for (&j, &v) in r.expr.coeffs.iter() {
            act += v * x[j];
            inside += v * x[j].max(variables[j].lb).min(variables[j].ub);
            abs += (v * x[j]).abs();
            if all || variables[j].lb != variables[j].ub {
                big = big.max(v.abs());
            }
        }
        for a in [act, inside] {
            let d = match r.sense {
                RowSense::Le => a - r.rhs,
                RowSense::Ge => r.rhs - a,
                RowSense::Eq => (a - r.rhs).abs(),
            };
            worst = worst.max((d - 4.0 * f64::EPSILON * abs) / big);
        }
    }
    if x.iter().any(|v| !v.is_finite()) { f64::INFINITY } else { worst }
}

/// 丸めの入らない縮尺 `2^k` (`v` の逆数か逆数の平方根に最も近い 2 の冪)
fn pow2_inv(v: f64) -> f64 {
    if v > 0.0 && v.is_finite() { (-v.log2().round()).exp2() } else { 1.0 }
}

/// 元の問題を、2 の冪の縮尺だけをかけて標準形にする (前処理・平行移動なし)。`cols_too` なら行と列を交互にそろえ、偽なら行だけ。
/// 上側だけ有限な列は符号を反転する (単体法の約束)。戻り値は標準形と、`x_j = d_j x'_j` の縮尺 (反転した列は負)
fn exact_form(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], cols_too: bool, skip: bool) -> (StdForm, Vec<f64>) {
    let mut std = build_std_form(variables, objective, constraints);
    let (m, n) = (std.n_rows, std.n_total);
    let ns = n - m;
    let mut dr = vec![1.0f64; m];
    let mut dc = vec![1.0f64; ns];
    // 行の大きさに数える列 (`skip` なら固定列を除く、[`skip_fixed`])
    let sized: Vec<bool> = (0..ns).map(|j| !skip || std.lb[j] != std.ub[j]).collect();
    let norm = |i: usize, dc: &[f64]| {
        let of = |all: bool| std.rows.row(i).iter().filter(|t| t.0 < ns && (all || sized[t.0])).fold(0.0f64, |a, &(j, v)| a.max((v * dc[j]).abs()));
        let v = of(false);
        if v > 0.0 { v } else { of(true) }
    };
    if cols_too {
        for _ in 0..RUIZ_ITERS {
            for j in 0..ns {
                let v = std.cols.col(j).iter().fold(0.0f64, |a, &(i, v)| a.max((v * dr[i]).abs())) * dc[j];
                dc[j] *= pow2_inv(v.sqrt());
            }
            for i in 0..m {
                let v = norm(i, &dc) * dr[i];
                dr[i] *= pow2_inv(v.sqrt());
            }
        }
    }
    for i in 0..m {
        dr[i] *= pow2_inv(norm(i, &dc) * dr[i]);
    }
    for j in 0..ns {
        if std.lb[j] == f64::NEG_INFINITY && std.ub[j].is_finite() {
            dc[j] = -dc[j];
        }
        let (l, u) = (std.lb[j] / dc[j], std.ub[j] / dc[j]);
        (std.lb[j], std.ub[j]) = if dc[j] < 0.0 { (u, l) } else { (l, u) };
        std.c[j] *= dc[j];
    }
    // 費用も 2 の冪でそろえる (動ける列の最大が 1 前後)。単体法の被約費用の許容は絶対値なので、費用が 1e-3 しかない問題では、範囲 1e9 の列の
    // 小さい被約費用 1.7e-15 を見落とし、目的値が 1.7e-6 悪い点を最適と返した (fuzz_smallcoef 種 3112、analysis/widecoef_20261224 の 37 節)。
    // 1 より大きい費用は縮めない (許容が緩む)。最適点は変わらない。`ENOMOTO_T_LPCHECK_COST=0` で以前の動き
    let cost = (0..ns).filter(|&j| std.lb[j] < std.ub[j]).fold(0.0f64, |a, j| a.max(std.c[j].abs()));
    if cost < 1.0 && tunable!("ENOMOTO_T_LPCHECK_COST", 1usize, usize) != 0 {
        let k = pow2_inv(cost);
        std.c.iter_mut().for_each(|c| *c *= k);
    }
    // スラックの列は係数を ±1 のままにする (境界は 0 か無限なので縮尺で変わらない)
    let rows: Vec<Vec<(usize, f64)>> = (0..m).map(|i| std.rows.row(i).iter().map(|&(j, v)| (j, if j < ns { v * dc[j] * dr[i] } else { v })).collect()).collect();
    (std.rows, std.cols) = freeze_std_matrices(&rows, n);
    for i in 0..m {
        std.b[i] *= dr[i];
    }
    (std, dc)
}

/// `exact_form` を解いて元の座標に戻す。結論が出なければ `NotSolved`
fn solve_exact(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], opts: &LpOptions, cols_too: bool, skip: bool) -> SimplexResult {
    let (std, dc) = exact_form(variables, objective, constraints, cols_too, skip);
    let mut r = slope_intercept_dual::solve_slope_intercept_dual(&std, opts).unwrap_or(SimplexResult { status: Status::NotSolved, x: None });
    if let Some(x) = r.x.as_mut() {
        x.truncate(dc.len());
        for ((v, d), b) in x.iter_mut().zip(&dc).zip(variables) {
            *v = (*v * d).max(b.lb).min(b.ub);
        }
    }
    r
}

/// 元の問題の行と境界だけから、伝播で実行不能を証明できるか。導く境界を毎回、丸めの誤差の上界だけ外側へ緩める (元のデータは誤差なしと
/// 見る) ので、真を返せば証明になる。`int` が真の列は境界を整数に丸める。偽は「証明できない」で、実行可能とは限らない
pub(crate) fn proves_infeasible(lb: &[f64], ub: &[f64], int: &dyn Fn(usize) -> bool, rows: &[(Vec<(usize, f64)>, f64, f64)]) -> bool {
    let (mut lb, mut ub) = (lb.to_vec(), ub.to_vec());
    // `|x|` の相対の丸めの上界 (和の項数は行の長さで掛ける)
    let round = |j: usize, lb: &mut [f64], ub: &mut [f64]| {
        if int(j) {
            (lb[j], ub[j]) = (lb[j].ceil(), ub[j].floor());
        }
    };
    for j in 0..lb.len() {
        round(j, &mut lb, &mut ub);
        if lb[j] > ub[j] {
            return true;
        }
    }
    for _ in 0..PROPAGATION_PASSES {
        let mut changed = false;
        for (row, lo, up) in rows {
            let u = (row.len() + 4) as f64 * f64::EPSILON;
            // 上側 (`Σ a x <= up`) と下側 (`-Σ a x <= -lo`)
            for (sg, h) in [(1.0, *up), (-1.0, -*lo)] {
                if h == f64::INFINITY {
                    continue;
                }
                // 最小の活動度 (有限の項の和、絶対値の和、無限の項の数)
                let (mut sum, mut abs, mut infs) = (0.0f64, h.abs(), 0usize);
                let low = |j: usize, v: f64, lb: &[f64], ub: &[f64]| if v > 0.0 { v * lb[j] } else { v * ub[j] };
                for &(j, a) in row {
                    let t = if a == 0.0 { 0.0 } else { low(j, sg * a, &lb, &ub) };
                    if t.is_finite() {
                        sum += t;
                        abs += t.abs();
                    } else {
                        infs += 1;
                    }
                }
                if infs == 0 && sum - h > u * abs {
                    return true;
                }
                if infs > 1 {
                    continue;
                }
                for &(k, a) in row {
                    let v = sg * a;
                    let t = if v == 0.0 { continue } else { low(k, v, &lb, &ub) };
                    if t.is_finite() && infs == 1 {
                        continue;
                    }
                    let rest = if t.is_finite() { sum - t } else { sum };
                    // `v x_k <= h - rest`。誤差は引いた項も含めた絶対値の和 `abs` に対して測る
                    let c = (h - rest + 2.0 * u * abs) / v;
                    let c = c + v.signum() * f64::EPSILON * 2.0 * c.abs();
                    // 有意に締まる時だけ書く (少しずつ削り続けない)
                    let width = if (ub[k] - lb[k]).is_finite() { ub[k] - lb[k] } else { 1.0 + c.abs() };
                    if v > 0.0 && c < ub[k] && ub[k] - c > 1e-3 * width {
                        ub[k] = c;
                    } else if v < 0.0 && c > lb[k] && c - lb[k] > 1e-3 * width {
                        lb[k] = c;
                    } else {
                        continue;
                    }
                    round(k, &mut lb, &mut ub);
                    if lb[k] > ub[k] {
                        return true;
                    }
                    changed = true;
                    // 締めた列の項を入れ直す手間を省くため、この行の残りの列は次の回りで見る
                    break;
                }
            }
        }
        if !changed {
            break;
        }
    }
    false
}

/// [`proves_infeasible`] を LP の元の行で呼ぶ
fn lp_proves_infeasible(variables: &[VariableData], constraints: &[ConstraintRow]) -> bool {
    let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = constraints
        .iter()
        .map(|r| {
            let h = r.rhs - r.expr.constant;
            let (lo, up) = match r.sense {
                RowSense::Le => (f64::NEG_INFINITY, h),
                RowSense::Ge => (h, f64::INFINITY),
                RowSense::Eq => (h, h),
            };
            (r.expr.coeffs.iter().map(|(&j, &v)| (j, v)).collect(), lo, up)
        })
        .collect();
    let (lb, ub): (Vec<f64>, Vec<f64>) = variables.iter().map(|v| (v.lb, v.ub)).unzip();
    proves_infeasible(&lb, &ub, &|_| false, &rows)
}

thread_local! {
    /// [`with_solved_size`]: 最後に解いた標準形の右辺・境界の絶対値の最大
    pub(super) static SOLVED_SIZE: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// `f` の中で [`solve_lp_dual_full_status`] が実際に解いた標準形の、右辺・境界の絶対値の最大も返す (前処理で解き終われば 0)
fn with_solved_size<R>(f: impl FnOnce() -> R) -> (R, f64) {
    SOLVED_SIZE.with(|s| s.set(0.0));
    let r = f();
    (r, SOLVED_SIZE.with(|s| s.get()))
}

/// LP を解き ([`solve_lp_dual_full_status`])、答えを元の問題で確かめる。疑わしければ解き直す (モジュールの説明)
pub(super) fn solve(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], opts: LpOptions) -> SimplexResult {
    let dbg = env_str!("ENOMOTO_DEBUG_LPCHECK").is_some();
    // 試験用 `ENOMOTO_T_LPCHECK_FORCE=k` (1: 行と列をそろえる、2: 行だけ、3・4: 同じで行の大きさに固定列を数えない): 初めから k 番目の別の道だけで解く (別の道そのものの検査用)
    let force = tunable!("ENOMOTO_T_LPCHECK_FORCE", 0usize, usize);
    if force > 0 {
        return solve_exact(variables, objective, constraints, &opts, force % 2 == 1, force > 2);
    }
    // 前処理で縮まなければ解かない約束の呼び出し ([`PRESOLVE_GATE`]) の `NotSolved` は、数値の問題ではない
    let gated = PRESOLVE_GATE.with(|g| g.get()).is_some();
    crate::presolve::take_infeasible_verdict();
    // 最初の求解の手間 (解き直しの上限の元) と、解いた標準形の数の大きさ
    let used = crate::cancel::Meter::new(f64::INFINITY);
    let (first, size) = with_solved_size(|| crate::cancel::with_meter(Some(used.clone()), || solve_lp_dual_full_status(variables, objective, constraints, opts)));
    let by_presolve = crate::presolve::take_infeasible_verdict();
    let mut best = first.x.as_ref().map_or(f64::INFINITY, |x| row_violation(variables, constraints, x));
    if dbg {
        eprintln!("LPCHECK: first {:?} (violation {best:.2e}, limit {ROW_TOL:.0e})", first.status);
    }
    let doubt = match first.status {
        Status::Optimal => best > ROW_TOL,
        Status::Infeasible => by_presolve && !lp_proves_infeasible(variables, constraints),
        Status::NotSolved => !gated,
        _ => false,
    };
    if !doubt || tunable!("ENOMOTO_T_LPCHECK", 1usize, usize) == 0 {
        return first;
    }
    if crate::cancel::is_cancelled() {
        return withhold(first, best);
    }
    if dbg {
        eprintln!("LPCHECK: doubtful {:?} (violation {best:.2e}, by presolve {by_presolve})", first.status);
    }
    user_log!("The {} answer fails the check on the original problem; solving again without presolve", first.status.as_str());
    let mut result = first;
    // `ENOMOTO_LPCHECK_TIGHT` (既定 1、0 で行わない。analysis/lpchecktight_20261231): 破れが単体法の許容の戻しで越えた分だけのことがあるので、先に
    // 許容を越えた比だけ締めて、同じ道 (前処理つき) で 1 回解き直す。元の問題をスラックの基底から解く下の道は、大きい問題では終わらない
    // (irish-electricity は許容の 1.8 倍の破れで 600 秒)。締めた許容が右辺・境界の丸めを下回るときと、目的値の打ち切りがあるときは飛ばす。
    // 丸めは元の問題でなく実際に解いた標準形の大きさで測る: ns1688926 は前処理が自由列に付けた境界で右辺が 5.7e6 → 5.7e8 になり、丸め 1.3e-7 の
    // 下の許容 6e-9 を追って終わらなかった。それでも終わらない問題のために、手間の上限 (最初の求解の 2 倍から、回ごとに
    // 倍) を付けて、締めた解き直しと前処理なしの道を交互に試す。どちらかが解けるなら、その手間の定数倍で終わる (最初の求解と同じ手間までだと、
    // irish-electricity の並べ替えがわずかに届かない。analysis/lp4t_20270101)
    let k = (best / ROW_TOL).log2().ceil().exp2() * 2.0;
    let size = constraints.iter().map(|r| r.rhs.abs()).chain(variables.iter().flat_map(|v| [v.lb.abs(), v.ub.abs()])).filter(|v| v.is_finite()).fold(size.max(1.0), f64::max);
    let cut = slope_intercept_dual::ext_control().is_some_and(|c| c.cutoff.is_finite());
    // 2 は丸めの判定を飛ばす (手間の上限を試すため)
    let tight = env_def!("ENOMOTO_LPCHECK_TIGHT", "1").map_or(0, |v| v.parse().unwrap_or(0));
    // 前処理なしの道の最初の縮尺を、交互の中で解き終えたときの答え
    let mut exact = None;
    if tight > 0 && result.status == Status::Optimal && !cut && (tight == 2 || PRIMAL_FEAS_TOL / k > f64::EPSILON * size) {
        let mut cap = 2.0 * used.used().max(1e6);
        loop {
            TIGHTEN.with(|t| t.set(k));
            let m = crate::cancel::Meter::new(cap);
            let r = crate::cancel::with_meter(Some(m.clone()), || solve_lp_dual_full_status(variables, objective, constraints, opts));
            TIGHTEN.with(|t| t.set(1.0));
            crate::presolve::take_infeasible_verdict();
            let v = r.x.as_ref().map_or(f64::INFINITY, |x| row_violation(variables, constraints, x));
            if dbg {
                eprintln!("LPCHECK: tightened by {k}: {:?} (violation {v:.2e}, work {:.2e}, cap {cap:.2e}, first {:.2e})", r.status, m.used(), used.used());
            }
            let cut_off = r.status == Status::NotSolved && m.used() >= cap;
            if r.status == Status::Optimal && v < best {
                best = v;
                result = r;
                if v <= ROW_TOL {
                    return result;
                }
            }
            if crate::cancel::is_cancelled() {
                return withhold(result, best);
            }
            // 手間の上限で止まったのでなければ、締めた解き直しはもう試さない
            if !cut_off {
                break;
            }
            let m = crate::cancel::Meter::new(cap);
            let r = crate::cancel::with_meter(Some(m.clone()), || solve_exact(variables, objective, constraints, &opts, true, false));
            if crate::cancel::is_cancelled() || !(r.status == Status::NotSolved && m.used() >= cap) {
                exact = Some(r);
                break;
            }
            if dbg {
                eprintln!("LPCHECK: scaling rows+columns: cut off at work {cap:.2e}");
            }
            cap *= 2.0;
        }
    }
    // 解き直しが出した「有限の最適解がない」の結論 (前処理なしの道なので、前処理の誤りは入らない)
    let mut none = None;
    // 行の大きさに固定列を数えない縮尺は後に試す: 大きい固定列の項を右辺に持つ行では、残りの小さい係数に許容を合わせると倍精度の丸めが許容を越えて
    // 解けない (smallcoef_mip_664 の仕上げの LP。analysis/widecoef_20261224 の 80 節)。固定列がなければ同じ縮尺なので省く
    let fixed = skip_fixed() && variables.iter().any(|v| v.lb == v.ub);
    for (cols_too, skip) in [(true, false), (false, false), (true, true), (false, true)] {
        if skip && !fixed {
            break;
        }
        let r = exact.take().unwrap_or_else(|| solve_exact(variables, objective, constraints, &opts, cols_too, skip));
        let v = r.x.as_ref().map_or(f64::INFINITY, |x| row_violation(variables, constraints, x));
        if dbg {
            eprintln!("LPCHECK: scaling {}{}: {:?} (violation {v:.2e})", if cols_too { "rows+columns" } else { "rows" }, if skip { " without fixed columns" } else { "" }, r.status);
        }
        match r.status {
            Status::Optimal if v < best => {
                best = v;
                result = r;
                if v <= ROW_TOL {
                    return result;
                }
            }
            Status::Infeasible | Status::Unbounded | Status::InfeasibleOrUnbounded => {
                if best == f64::INFINITY {
                    return r;
                }
                // 行を破る「最適」の点は、解がある証拠にならない。別の道が守る点を出さなければ、この結論を採る
                none.get_or_insert(r);
            }
            _ => {}
        }
        if crate::cancel::is_cancelled() {
            break;
        }
    }
    // どの道でも確かめられなければ、破れた点を最適とは言わない (0.3.7 までは破れの一番小さい点を「最適」と返し、前処理の 1 つの段の
    // 誤りがそのまま誤答になった。analysis/intprobe_20261227)。余裕のない実行不能も結論にしない
    none.unwrap_or_else(|| withhold(result, best))
}

/// 確かめを通らなかった答え: 許容を越えて破れた最適と、証明のない実行不能は「結論なし」にする
fn withhold(r: SimplexResult, violation: f64) -> SimplexResult {
    match r.status {
        Status::Optimal if violation <= ROW_TOL => r,
        Status::Optimal | Status::Infeasible => SimplexResult { status: Status::NotSolved, x: None },
        _ => r,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::{MipSettings, VarType};

    /// scripts/lp_fuzz_wide.py が作った、係数の範囲の広い実行可能な問題 (tests/data/lp_bugs/wide_*.txt)。直す前は「実行不能」と答えるか、
    /// 元の行を破る点を「最適」と答えた。4 番目の欄が `i` の列は整数。
    fn load(name: &str) -> (Vec<VariableData>, Objective, Vec<ConstraintRow>) {
        let path = format!("tests/data/lp_bugs/{name}.txt");
        let (mut vars, obj, cons) = super::super::lp_bug_debug::load(&path);
        for (v, l) in vars.iter_mut().zip(std::fs::read_to_string(&path).unwrap().lines().skip(1)) {
            if l.ends_with(" i") {
                v.vtype = VarType::Integer;
            }
        }
        (vars, obj, cons)
    }

    /// 許容を越えて破れた点は「最適」と言わない (許容の内なら変えない)
    #[test]
    fn a_violating_point_is_not_reported_optimal() {
        let r = || SimplexResult { status: Status::Optimal, x: Some(vec![3.0, 2.0]) };
        let bad = withhold(r(), 0.5);
        assert!(bad.status == Status::NotSolved && bad.x.is_none());
        assert_eq!(withhold(r(), 0.5 * ROW_TOL).status, Status::Optimal);
    }

    fn value(obj: &Objective, x: &[f64]) -> f64 {
        obj.expr.coeffs.iter().map(|(&j, c)| c * x[j]).sum()
    }

    /// 最適値は HiGHS (許容 1e-9) の点を元の行で確かめたもの
    #[test]
    fn wide_range_lps_are_solved_on_the_original_rows() {
        for (name, z) in [
            ("wide_lp_139", 221408.46625),
            ("wide_lp_471", 103698.4125),
            ("wide_lp_1288", 368.185),
            ("wide_lp_4181", -84081.691500875),
            ("wide_eq_lp_528", 181770.42375),
            // 上限のはみ出しで目的値が良く見えていた
            ("wide_lp_104594", 14644.70760956),
        ] {
            let (vars, obj, cons) = load(name);
            let r = solve_lp_dual_with(&vars, &obj, &cons, LpOptions::default());
            assert_eq!(r.status, Status::Optimal, "{name}");
            let x = r.x.unwrap();
            assert!(row_violation(&vars, &cons, &x) <= ROW_TOL, "{name}");
            assert!((value(&obj, &x) - z).abs() <= 1e-6 * z.abs(), "{name}: {} != {z}", value(&obj, &x));
        }
    }

    /// 前処理の後の目的値が -1.45e8 (元は 1.28e4) で、1.09 の差を相対 7.5e-9 と見て、修復した頂点を最適と返していた。
    /// 最適値は有理数の厳密な計算 (analysis/widecoef_20261224/exact.py)
    #[test]
    fn crossover_vertices_are_judged_by_the_original_objective() {
        let (vars, obj, cons) = load("wide_lp_25574");
        let r = solve_lp_dual_with(&vars, &obj, &cons, LpOptions { ipm_crossover: true, ..Default::default() });
        assert_eq!(r.status, Status::Optimal);
        let z = value(&obj, &r.x.unwrap());
        assert!((z - 12815.05490704061).abs() <= 1e-6 * z.abs(), "{z}");
    }

    /// 大きさ 5e8 の列の下限を 0 に寄せるとき、右辺が 2.9e8 から -0.011 に縮んで 3e-8 の丸めが残り、双対 1.2e7 の行だったので 181224.752 を
    /// 最適と返していた ([`super::super::MovedRhs`])。最適値は有理数の厳密な計算
    #[test]
    fn shifting_a_large_bound_keeps_the_row_exact() {
        let (vars, obj, cons) = load("wide_lp_130687");
        for ipm_crossover in [false, true] {
            let r = solve_lp_dual_with(&vars, &obj, &cons, LpOptions { ipm_crossover, ..Default::default() });
            assert_eq!(r.status, Status::Optimal);
            let z = value(&obj, &r.x.unwrap());
            assert!((z - 181224.11674076522).abs() <= 1e-6 * z.abs(), "{z}");
        }
    }

    /// 等式の行から 4e-12 ずれて固定された列を係数 1.9e6 の行へ移し、右辺が 8e-6 きつくなって整数列の下限 2962 を 2963 とし、128366.595 を
    /// 最適と返していた (`presolve::rowerr` の `fixed_terms_err`)
    #[test]
    fn errors_of_fixed_columns_follow_into_the_rows() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_303034", 128353.48794874903)], threads);
        }
    }

    /// 整数列だけが残った行の誤差を木に渡す前に緩めず、正しい葉を 3e-6 の破れで「解なし」とし、3514.244 を最適と返していた (`mip::rowerr_sides`)
    #[test]
    fn integer_rows_are_relaxed_by_their_error() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_711909", 3452.678125)], threads);
        }
    }

    /// 大きさ 1.8e5 の行から出した連続列の上限が 3.9e-11 きつく、ほかの列を通って 1.6e-6 の破れになり、LCG が正しい葉を「解なし」と学んで
    /// 100340.759 を最適と返していた (`presolve::rowerr` の `relax_bounds`)
    #[test]
    fn derived_bounds_are_relaxed_by_their_error() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_803812", 100338.5025)], threads);
        }
    }

    /// 目的の定数 5.45e8 を足す前の LP の値 -5.45e8 の相対 1e-6 を許容にして検算し、3.4 高い根の下界を通して、42665.960 を最適と返していた
    /// ([`crate::simplex::prunechk::size`])
    #[test]
    fn lp_bounds_are_checked_at_the_size_of_the_original_objective() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_1813810", 42664.948145021925)], threads);
        }
    }

    /// 大きさ 3.7e10 の行がある問題。連続列を直す LP の最適な点が絶対値の確かめを 5e-6 破って捨てられ、前処理なしの解き直しが
    /// 時間いっぱい終わらなかった (`mip::repair_postsolved` の磨き)
    #[test]
    fn repaired_points_are_refined_on_large_rows() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_1010253", 26047.78369455357)], threads);
        }
    }

    /// 行を縮める・割る・列を固定する段が、縮める前の大きさの丸めやずれを落として最適解を切っていたもの: 係数の強化の右辺の丸め (1609112)、
    /// 幅の細い列の固定で等式に残るずれ (1615728)、整数の行の正規化で消す係数の端数 (1616089)
    #[test]
    fn shrunk_rows_keep_the_rounding_of_the_original() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_1609112", 106444.975), ("wide_mip_1615728", 57066.3057694477), ("wide_mip_1616089", 261994.51602864583)], threads);
        }
    }

    /// 前処理の伝播 (30)・LCG の葉の LP の際どい証明 (86)・行の伝播の丸め (262・2291)・平行移動した右辺の桁落ち (295) で、実行不能としていた
    #[test]
    fn wide_range_mips_are_not_declared_infeasible() {
        check_mips(&[
            ("wide_mip_30", 14165.705),
            ("wide_mip_86", 113611.66375),
            ("wide_mip_262", 58353.364386127),
            ("wide_mip_295", -59627.06375),
            ("wide_mip_2291", 582435.23),
            // 解き直しに、1 回目の前処理の LCG の誤った節が残っていた
            ("wide_eq_mip_1013", 217367.255),
        ]);
    }

    /// 代入で桁落ちした行の誤差で整数列の境界を 1 つ誤って丸め、最適でない値を最適と答える例 (presolve/rowerr.rs)。
    #[test]
    fn wide_range_mips_with_cancelled_rows_are_optimal() {
        check_mips(&[
            ("wide_mip_650", -137940.00625),
            ("wide_mip_2895", 88911.9875),
            ("wide_mip_3048", -254499.47375),
            ("wide_mip_3866", 70958.145),
        ]);
    }

    /// 慎重な確かめ (`domain::Careful`) の中でも、桁落ちした行の誤差を忘れない
    #[test]
    fn careful_rounding_keeps_the_cancelled_rows() {
        let _c = crate::mip::domain::Careful::new();
        check_mips(&[("wide_mip_650", -137940.00625)]);
    }

    /// 最適値をわずかに切っていた残りの例 (analysis/widecoef_20261224 の 8 節)。順に、行の疎化の桁落ち・元の問題での研磨を拒んでいた・
    /// 右辺 1e10 級の行の丸めが係数 1 の整数列に効く
    #[test]
    fn wide_range_mips_keep_the_optimum() {
        check_mips(&[("wide_mip_804", 377766.14703125), ("wide_mip_807", 18361.868426424), ("wide_mip_3545", 250161.24375)]);
    }

    /// 右辺 -632303529.5 (相対 1e-9 の許容では 0.63 の幅) を整数とみて、半整数になる連続列を暗黙の整数にし、カットが最適解を切っていた
    #[test]
    fn half_integers_with_large_values_are_not_integers() {
        check_mips(&[("wide_mip_8653", 412867.4151714)]);
    }

    /// 近道で終わった双対単体法が、被約費用の符号の違う基底を最適と返し、最適値より高い下界で刈っていた (`fast_finish_dual_bad`)
    #[test]
    fn fast_reoptimization_checks_the_dual_signs() {
        check_mips(&[("wide_mip_12943", -40664.488631738), ("wide_mip_14195", 22534.150321807)]);
    }

    /// 2 スレッドの求解を同じプロセスで並べても、片方の慎重な解き直しがもう片方の答えに効かない (`domain::own`)
    #[test]
    fn concurrent_wide_range_mips_do_not_interfere() {
        std::thread::scope(|s| {
            s.spawn(|| check_mips_t(&[("wide_mip_30", 14165.705), ("wide_mip_262", 58353.364386127), ("wide_mip_2291", 582435.23)], 2));
            s.spawn(|| check_mips_t(&[("wide_mip_650", -137940.00625), ("wide_mip_2895", 88911.9875), ("wide_mip_3866", 70958.145)], 2));
        });
    }

    /// 再スタートの後の偽の値の解が、再スタートの前の良い解に勝たない (元の問題では 99981 の点が、木の問題の値 −16.999 で返っていた)。
    /// 並び方で道筋が変わるので繰り返す (直す前は 4 スレッドの 8 割で誤答)
    #[test]
    fn restart_keeps_the_better_incumbent() {
        for _ in 0..20 {
            check_mips_t(&[("smallcoef_mip_1111", -12.999)], 4);
        }
    }

    /// 根のカットの右辺のずれで、解のある問題を実行不能と返していた (`mip/cuts.rs` の `base_rhs_noise`・`small_term_min`)。2606 は 1e13 級の右辺の打ち消しに
    /// 残る丸め (行を少しも緩めない最適は -41、丸めの分だけ緩めると -43)、5365 は係数 4e-15・境界 5.8e13 の行の余裕を 0 とみなした分
    #[test]
    fn cuts_from_huge_rows_keep_the_solutions() {
        for threads in [1, 4] {
            check_mips_t(&[("smallcoef_mip_2606", -43.0), ("smallcoef_mip_5365", 100014.5)], threads);
        }
    }

    /// 右辺の端数を取り違えないように 64ε だけ緩めた問題 (`split_real_fractions`) で最後の確かめをし、元の行を 1.4e-5 (許容の幅の 5 倍) 破る点を
    /// 最適と返していた (fuzz_smallcoef.py の種 9108829。`ENOMOTO_T_FINALCHECK_ORIG`)
    #[test]
    fn final_check_uses_the_unshifted_right_hand_sides() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("smallcoef_mip_9108829");
            let set = MipSettings { rel_gap: Some(1e-9), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal);
            let x = r.x.unwrap();
            assert!((value(&obj, &x) + 416.999999).abs() <= 1e-6 * 417.0);
            for c in &cons {
                let (act, mag) = c.expr.coeffs.iter().fold((0.0f64, 0.0f64), |(s, m), (&j, a)| (s + a * x[j], m + (a * x[j]).abs()));
                let viol = match c.sense {
                    RowSense::Le => act - c.rhs,
                    RowSense::Ge => c.rhs - act,
                    RowSense::Eq => (act - c.rhs).abs(),
                };
                assert!(viol <= 1e-6 + 8.0 * f64::EPSILON * mag, "{viol:e}");
            }
        }
    }

    /// 前処理なしの求解で、打ち切り値にした前処理中の解 (494682.537、許容の内) を返さず、それより悪い 494684.537 を最適と返していた
    /// (fuzz_smallcoef.py の種 9301460。`ENOMOTO_T_MIP_TPRE_NOPRE`)。厳密な最適は 494683.53707690845。「結論なし」は誤りとしない
    #[test]
    fn the_cutoff_solution_survives_without_presolve() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("smallcoef_mip_9301460");
            let set = MipSettings { rel_gap: Some(1e-9), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert!(matches!(r.status, Status::Optimal | Status::NotSolved), "{:?}", r.status);
            if r.status == Status::Optimal {
                assert!(value(&obj, &r.x.unwrap()) <= 494683.53707690845 + 0.01);
            }
        }
    }

    /// 前処理が、行の単位では小さいずれを、同じ行の小さい係数の列では大きいずれになると見落とし、最適解を切っていた例 (fuzz_smallcoef.py の種。
    /// 直す前は -14・-48.9999・-3・9・-33 を最適と返した。9316078 は `ENOMOTO_T_IMPLIED_ROUND=0` で -156。analysis/widecoef_20261224 の 68 節)
    #[test]
    fn small_row_shifts_are_measured_on_the_finest_column() {
        for threads in [1, 4] {
            check_mips_t(
                &[
                    ("smallcoef_mip_9310439", -18.0),
                    ("smallcoef_mip_9316078", -164.0),
                    ("smallcoef_mip_9316311", -52.99989998102005),
                    ("smallcoef_mip_9316793", -4.000108978229984),
                    ("smallcoef_mip_9317430", 8.0),
                    ("smallcoef_mip_9319038", -36.0),
                ],
                threads,
            );
        }
    }

    /// 不等式の行のスラックは上の境界が無限なので、仕上げの範囲の確かめから外れ、行の双対 1.1e-11 の向き違い (行の活動量の幅 4e13 で目的 498 に
    /// なる) を見逃していた。根の LP が -549.25 (本当は -1046.3) で止まり、-549 を最適と返した (`ENOMOTO_T_DUAL_RANGE_ONESIDED`。
    /// analysis/widecoef_20261224 の 69 節)
    #[test]
    fn range_check_covers_one_sided_columns() {
        for threads in [1, 4] {
            check_mips_t(&[("smallcoef_mip_9319574", -1044.0)], threads);
        }
    }

    /// 受け取りの場で元の問題で直した値 (-26.1) で枝を閉じたのに、直す前の点 (66.29) を最適と返していた (`ENOMOTO_T_MIP_PAIR_VALUE`、69 節)。
    /// 行を 1e-9 緩めるだけで最適値が 23.2568 から -16.1 まで動く問題なので、厳密な最適より悪い値を最適と言わないことだけを確かめる
    #[test]
    fn returned_point_matches_the_value_that_closed_the_tree() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("smallcoef_mip_9333138");
            let set = MipSettings { rel_gap: Some(1e-9), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert!(matches!(r.status, Status::Optimal | Status::NotSolved), "{:?}", r.status);
            if r.status == Status::Optimal {
                assert!(value(&obj, &r.x.unwrap()) <= 23.256777215270056 + 1e-3);
            }
        }
    }

    /// 「1 つだけ選ぶ」組で切り替わる線形の系を big-M (1e6〜1e7) で書いた問題 (`analysis/control30_20261228/fuzz_switch.py --wide`)。27022 は、強制行から作った
    /// 2 項等式 (`mip/mod.rs` の `tree2_forceq_rows`) が、余裕 1e-9 だけ広がった境界を値に取り、元の行と引き合って 0-1 列を固定していた。残りの 3 種は、係数を
    /// 縮める引き算の桁落ち (`tightened_exactly`) で最適解を切っていた (11518 は連続列の境界を締めた形)。analysis/widecoef_20261224 の 71・72 節
    #[test]
    fn big_m_switching_systems_keep_the_optimum() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_27022", -629.8703259400921), ("bigm_mip_29720", -141.343871377), ("bigm_mip_25837", 328.24609672011013), ("bigm_mip_11518", -16.472218998843722)], threads);
        }
    }

    /// 係数の強化で 1139886 を 1 に縮めた係数と右辺が 1e-10 食い違い、後の代入で係数が 1.9e-9 の行になって 0-1 列を 1 に固定し、171 を最適と返していた
    /// (`tightened_exactly` の `rounding`、0.3.8 も同じ)。neos-3656078-kumeu の並べ替えの目的を既知の解からの距離に替えて 8 行まで減らしたもの
    /// (analysis/kumeu_cut_20261228)
    #[test]
    fn tightened_big_m_rows_leave_no_residue() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_kumeu8", -60.0)], threads);
        }
    }

    /// 係数 1e9 の行の LP の解が列の境界を 1e-6 より越えると、境界の追いつき遅れと読んで同じ LP を解き直し続け、1T が終わらなかった
    /// (`mip::solver` の stale の輪、scripts/mip_fuzz_wideint.py の種 818)
    #[test]
    fn stale_bound_check_does_not_loop_on_lp_noise() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_818", -28.0)], threads);
        }
    }

    /// 支配の判定が係数 1e9 と 1e9 - 1 (行を割った後は 1 と 1 - 1e-9) を同じとみなし、支配されない列を固定して最適解を切っていた
    /// (`mip::dominated_binary_fixings_b`、0.3.8 も。scripts/mip_fuzz_wideint.py の種 13194・3009371)
    #[test]
    fn dominance_sees_a_unit_in_billion_coefficients() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_13194", -4.0), ("wideint_mip_3009371", -2.0)], threads);
        }
    }

    /// 係数 1e9 の行の 1 単位を許容 1e-9 に隠していた所 (scripts/mip_fuzz_wideint.py)。1542: 整数列の端数の境界、2000016: 支配の費用の比べ、
    /// 3006018: 幅 1 の範囲の行を等式とみなす、1007439・3010883: 主単体法の非有界の誤判定、2009592・1009303: 仕上げの雑音の単位、
    /// 6001531: 係数を打ち消した残り 1.2e-7 (1 ulp) を係数として伝播。
    /// intbound_snap_300000: 1542 と同じ誤りが普通の係数で出る例 (0.3.8 も実行不能と返す。係数 5e4 から)。
    /// smallcoef_mip_width: 幅 6e-11 の列を、行の余裕の内で動けるのに強制行が固定する (0.3.8 も 0 と返す)
    #[test]
    fn a_unit_in_billion_rows_is_kept() {
        for threads in [1, 4] {
            check_mips_t(&[("intbound_snap_300000", 0.0), ("bigm_mip_snap2140", -20.0), ("smallcoef_mip_width", -28.0), ("wideint_mip_6001531", 5.0), ("wideint_mip_1542", -7.0), ("wideint_mip_2000016", 3.0), ("wideint_mip_3006018", -8.0), ("wideint_mip_1007439", -32.0), ("wideint_mip_3010883", -32.0), ("wideint_mip_2009592", -9.0), ("wideint_mip_1009303", -11.0)], threads);
        }
    }

    /// 整数と証明した連続列の境界が計算の丸めで −13.999999999999998 になり、合同式の丸め (`mip::hnf::apply_bounds`) が許容なしで −13 に切り上げて、
    /// −30 の問題を −9 と返していた (analysis/preswap_20270102 の 4 節)
    #[test]
    fn congruence_bounds_absorb_rounding() {
        for threads in [1, 4] {
            check_mips_t(&[("cong_round_1513", -30.0)], threads);
        }
    }

    /// 疎化の足し引きで積もった丸め 2.7e-15 が誤差の表に入らず、代入の後に `1.25e-9 x <= 1.25e-9` だけになった行で x の上限 1 が 0 に切り下がって、
    /// 43 の問題を 46 と返していた (`mip::sparsify_rows_highs`、analysis/preswap_20270102 の 5 節)
    #[test]
    fn sparsify_rounding_is_carried_to_later_substitutions() {
        for threads in [1, 4] {
            check_mips_t(&[("sparsify_round_10606", 43.0)], threads);
        }
    }

    /// 等式の係数の比が 1 から 1e-10 級だけずれ、列の値が 1e3〜1e4 の問題 (analysis/preswap_20270102 の 6.3 節)。1915・23941 は、比を掛けた値が整数から
    /// 離れる連続列を整数とみなして (`MipProblem::implied_integers`) カットが最適解を切り、−45620・−39065 を返していた。2079 は、疎化で残った
    /// 係数 −6e-10 (値を掛けると 2.6e-6) を捨てた行が締まり、−25776 を返していた
    #[test]
    fn a_ratio_error_is_scaled_by_the_column_value() {
        for threads in [1, 4] {
            check_mips_t(&[("ratio_mip_1915", -45624.00004179774), ("ratio_mip_2079", -25777.999993641104), ("ratio_mip_23941", -47479.99999458084)], threads);
        }
    }

    /// 係数の最大公約数 g が 1e6 を越える行 `g a x <= g k - 1` を割るとき、割った後の右辺に足した余裕 1e-6 で k に切り上がり、1 単位の破れを許した
    /// 前処理の後の問題の「解」が元の問題で退けられて、実行可能な問題を実行不能と返していた (0.3.8 も同じ種類で誤る。
    /// `mip::normalize_integer_rows`、analysis/kumeu_cut_20261228/bigdiv.py の種)
    #[test]
    fn dividing_a_row_keeps_the_slack_in_row_units() {
        for threads in [1, 4] {
            check_mips_t(&[("bigdiv_mip_9855", -11.0), ("bigdiv_mip_4599", -12.0)], threads);
        }
    }

    /// 代入で落とした項 8e-13 の分だけ不等式の行が締まり、係数 9.4e-9 の列の境界が 1.2e-5 交差して、最適解を切って 9 を返していた
    /// (`sparse::axpy_row_safe`、fuzz_smallcoef の種 9311407)。厳密な最適値は 4、行の許容の内の値は 3
    #[test]
    fn a_dropped_term_does_not_tighten_a_row_with_a_small_coefficient() {
        let (vars, obj, cons) = load("smallcoef_mip_9311407");
        for threads in [1, 4] {
            let set = MipSettings { rel_gap: Some(1e-9), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal);
            let got = value(&obj, &r.x.unwrap());
            assert!((3.0 - 1e-5..=4.0 + 1e-5).contains(&got), "{got}");
        }
    }

    /// 連続だけの LP: 2 の冪でない倍率を掛けた丸めが、係数 1e7 の固定列を右辺へ移したときに 5e-9 の交差になり、前処理がそれを小さい係数で割って
    /// 最適でない点を「最適」と返していた (0.3.8・0.3.9 も。`presolve::scaling` の `pow2`)。8x7・8x9 は縮めた例、82519 は fuzz_switch の種、
    /// 983・5298 は `lpfuzz.py` の種、23268 は行の破れを固定列の係数で割って見落とした例 ([`skip_fixed`]) (analysis/widecoef_20261224 の 78 節)
    #[test]
    fn folding_a_big_fixed_term_does_not_cut_the_lp_optimum() {
        for (name, z) in [("bigfix_lp_8x7", 0.0), ("bigfix_lp_8x9", 0.0), ("bigfix_lp_82519", -1168.159717159), ("bigfix_lp_983", -997.7009427338), ("bigfix_lp_5298", -233.2163674573), ("bigfix_lp_23268", -1656.5401236961816)] {
            let (vars, obj, cons) = load(name);
            let r = crate::solver::solve_lp(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default());
            assert_eq!(r.status, Status::Optimal, "{name}");
            let got = value(&obj, &r.x.unwrap());
            assert!((got - z).abs() <= 1e-6 * (1.0 + z.abs()), "{name}: {got} != {z}");
        }
    }

    /// 根のカットの後の LP が正しく実行不能でも、証明の隙間が信用の線を下回ると、値 -6 は正しいのに `not_solved` で終えていた (1T。
    /// `mip::solve_problem` の `ROOTCUT_RETRY`、scripts/mip_fuzz_wideint.py の種 6044061)
    #[test]
    fn an_untrusted_infeasible_cut_lp_is_solved_again() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_6044061", -6.0)], threads);
        }
    }

    /// 費用 -5e-10・幅 1e9 の整数列を、支配の固定が「費用は負でない」とみて 0 に固定し、-40 を最適と返していた (0.3.8 も同じ。
    /// `mip::dominated_binary_fixings_b` の `cost_negative`、analysis/kumeu_cut_20261228)。2409 は、同じような費用を目的の刻みが 0 とみなし、
    /// -0.0305 を最適と返していた (`mip::problem` の `step_error_ok`)
    #[test]
    fn a_tiny_cost_on_a_wide_column_is_not_zero() {
        for threads in [1, 4] {
            check_mips_t(&[("tinycost_mip_87", -40.1666666675), ("tinycost_mip_2409", -0.2303000009)], threads);
        }
    }

    /// 整数列の係数の比 1 / 1e9 を整数 0 とみなすと、等式にした行 `1e9 x0 + x3 = 57e9` が x3 = 0 を強いて最適解を切り、1 を最適と返していた
    /// (0.3.1〜0.3.8、`mip::dual_row_equalities`。analysis/kumeu_cut_20261228)。12 行の方は整数行の正規化の丸め (既定では発見法が先に解を見つける)
    #[test]
    fn huge_coefficient_ratio_is_not_an_integer() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_dualeq4", -1.0), ("bigm_mip_normrow12", -758.0)], threads);
        }
    }

    /// big-M の行と、係数の幅の広い等式の組 (analysis/control30_20261228/fuzz_switch.py --wide)。42688 は、経路の集約が小さい項を右辺を緩めずに
    /// 落としたカット (`mip::cuts::small_term_relax`) が最適解を 1.3e-4 切り、43915 は、整数が決まった葉の LP の点を受け取れないまま
    /// 葉を閉じて (`Solver::leaf_still_open`)、どちらも別の値を最適と返していた (0.3.8 の 1T。analysis/widecoef_20261224 の 72・73 節)
    #[test]
    fn big_m_switching_systems_close_no_open_leaf() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_42688", -25789.233907104568), ("bigm_mip_43915", -866698.4374226215)], threads);
        }
    }

    /// 同じ生成器の残りの種 (0.3.8 の 1T の誤答。analysis/widecoef_20261224 の 73 節)。51646 は仕上げで打ち消した残り、6215 は境界の置き換えが小さい項を右辺を緩めずに
    /// 落とし (`mip::cuts::small_term_relax` の 16 と 8)、51234・55096・6524 は受け取れない葉をそのまま閉じていた。6215・6524 は `--wide` なし
    #[test]
    fn big_m_switching_systems_relax_the_dropped_terms() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_51234", -2505.2862630647282), ("bigm_mip_51646", -41.63953153111041), ("bigm_mip_55096", -81673.44238263331), ("bigm_mip_6215", 1.1637867763886753), ("bigm_mip_6524", -5.310896877200664)], threads);
        }
    }

    /// 大 M の行の許容の内で良く見える点の値で木が枝を閉じ、研磨で値が上がって「結論なし」になっていた問題 (同じ生成器の `--wide` の種)。その整数の選び方を
    /// 除いて残りを解けば証明できる (`mip::Part`、`ENOMOTO_T_MIP_EXCLUDE`)。期待の値は有理数の LP で求めた厳密な最適値
    #[test]
    fn excluding_the_settled_choice_closes_the_proof() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_97278", 9.07438360229815), ("bigm_mip_94799", 0.4058710736581001), ("bigm_mip_101453", -3.456547623249116)], threads);
        }
    }

    /// 係数 1e9 級の整数の行の、幅 1 の範囲を等式とみなすと最適解を切る (`presolve::redundancy` の `pair_width_ok`。先端は `ENOMOTO_T_OPPOSITE_PAIR_ABS=2` で正しい)
    #[test]
    fn a_unit_range_of_a_billion_row_is_not_an_equality() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_3001152", 2.0), ("wideint_mip_3006806", -37.0)], threads);
        }
    }

    /// 79987 は、1e7 の行を 1e-7 倍した集約で小さい項を落とし (`mip::cuts::small_term_all`)、76486 は、右辺が丸めの分だけ厳しいカットを表の行が 1e8 倍で使って
    /// (`mip/separation.rs` の `cut_rows_amplified`)、最適解を切っていた (0.3.8 の 1T。analysis/widecoef_20261224 の 73 節)
    #[test]
    fn big_m_switching_systems_survive_the_tableau_scaling() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_76486", -48040.43476421337), ("bigm_mip_79987", -273.41055040614305)], threads);
        }
    }

    /// 37083 は、flow cover の右辺に残った丸め (1.9e-9) を表の行が 1.1e8 倍で使い、0-1 列の下限を 1 に上げて最適解を切っていた (開発の枝の 1T)。
    /// `ENOMOTO_T_CUT_NOISE_FIN` と `ENOMOTO_T_MIP_TAB_CUT_AMP` のどちらかがあれば正しい (analysis/prunechk_20261228 の 7 節)
    #[test]
    fn rounded_cut_rhs_is_not_amplified_by_the_tableau() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_37083", -8.439515980741822)], threads);
        }
    }

    /// 相対ギャップを指定すると、成分ごとの差の合計が許容に収まるまで解き直す。LP の許容の差 (7e-7) は許容を狭めても縮まず、終わらなかった
    /// (`mip::compsplit`。直す前は時間の上限がなければ永久に回る)
    #[test]
    fn component_gap_rounds_stop_when_the_gap_does_not_shrink() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("bigm_mip_76554");
            let set = MipSettings { rel_gap: Some(1e-9), time_limit: Some(60.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal);
            assert!((value(&obj, &r.x.unwrap()) + 3.10895374).abs() <= 1e-6);
        }
    }

    /// 64476・85703 は、1e7 どうしを引いたカットの右辺の丸め (1.9e-9) を見込まず (`ENOMOTO_T_CUT_NOISE_FIN`)、92489 は、双対が 1e9 を越える LP の下界で
    /// 本物の被約費用を 0 とみなし (`slope_intercept_dual::lb_tiny`)、最適解を失っていた (analysis/widecoef_20261224 の 74 節)
    #[test]
    fn big_m_switching_systems_keep_valid_bounds() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_64476", 56.238242055543694), ("bigm_mip_85703", -6910.836021923362), ("bigm_mip_92489", -242962.82762589896)], threads);
        }
    }

    /// 2 項の等式の代入が行の誤差を引き継がず、整数列の下限を 3 から 4 に上げて -0.4 を最適と返していた (`presolve/rowerr.rs` の `bound_row`)
    #[test]
    fn bound_rows_inherit_the_error_of_the_equation() {
        for threads in [1, 4] {
            check_mips_t(&[("smallcoef_mip_3749", -3.4)], threads);
        }
    }

    /// 2 項の等式の代入が重なったとき、2 本目の式の誤差を数えず、最適解を切って -984 を返していた (`presolve/doubleton.rs` の `rewrite_row`)。
    /// 厳密には実行不能で、行を丸め 1 つ分緩めた最適が -988
    #[test]
    fn chained_substitutions_carry_every_row_error() {
        for threads in [1, 4] {
            check_mips_t(&[("smallcoef_mip_4476", -988.0)], threads);
        }
    }

    /// 4T の根の LP の同時実行で、丸めに埋もれた「実行不能」が先に着くと信用し、暫定解の 293728.299 を最適と返していた (約半分の割合。
    /// `mip/solver.rs` の `lpinf_fresh_check`)
    #[test]
    fn marginal_root_infeasibility_is_not_trusted() {
        for _ in 0..12 {
            check_mips_t(&[("wide_mip_1346", 293721.41057)], 4);
        }
    }

    /// 右辺が 1.6e10 から 6 に縮んだ行の誤差 1.9e-6 を、前処理の終わりに作るクリークの表が読まず、同時に 1 になれる 2 列を「なれない」として
    /// -115548.495 を最適と返していた (`presolve/rowerr.rs` の `logic`)
    #[test]
    fn clique_table_reads_the_row_errors() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_901383", -115563.53537108861)], threads);
        }
    }

    /// 係数の締めが行の小さい誤差 8e-10 の記録を切り、係数 1.9e6 のほかの行がそれを 8.6e-5 の破れと見て正しい枝を「解なし」とし、
    /// 725653.58 を最適と返していた (`presolve/rowerr.rs` の `small_any`)
    #[test]
    fn small_row_errors_survive_coefficient_tightening() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_3301421", 725649.02125)], threads);
        }
    }

    /// 疎化で 1 列だけになった 2 本の行の境界が 2.2e-9 すれ違い、連続列を片端に固定して係数 1001 の行を 1.1e-6 破らせ、正しい 0-1 の値を
    /// 切って 31044.68 を最適と返していた (`mip::sparsify_unit_rows`)
    #[test]
    fn crossing_unit_rows_keep_the_interval() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_5001538", 30995.34625)], threads);
        }
    }

    /// 葉の LP の最適点が行の絶対値の確かめに通らず、LCG の探索役が代わりの (最適でない) 点をその葉の最良とみなして正しい組を捨て、
    /// 220865.857 を最適と返していた (`mip::lcg::leaf_open`)
    #[test]
    fn a_leaf_with_a_poor_point_stays_open() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_5000968", 220865.47866)], threads);
        }
    }

    /// 解き直しの標準形の費用が小さすぎて、最適でない点が被約費用の許容を通っていた ([`exact_form`])
    #[test]
    fn small_costs_are_scaled_in_the_exact_form() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("smallcoef_mip_3112");
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal);
            let got = value(&obj, &r.x.unwrap());
            assert!((got - 0.5999937982504854).abs() <= 1e-9, "{got}");
        }
    }

    /// 前処理後の右辺 3957906.2962963 の端数 8/27 を 3/10 と取り違え、Hermite 標準形の前処理が「整数解なし」と答えていた (`mip/hnf.rs` の `to_rat`、
    /// fuzz_cutinf.py の種 901)。2 つ目は係数が 1e5〜1e6 台で端数のある等式 1 本 (fuzz_frac.py の種 56)
    #[test]
    fn fractions_of_large_rows_are_not_confused() {
        check_mips(&[("cutinf_mip_901", 120.0), ("frac_mip_56", 1177.755)]);
    }

    /// 係数の範囲が 1e6 倍に届かない問題でも、前処理の縮約が言った「実行不能」は確かめる (`mip/mod.rs` の `unproved_infeasible`、fuzz_frac.py の種 1852・2102)
    #[test]
    fn presolve_infeasibility_is_checked_on_the_original_rows() {
        for threads in [1, 4] {
            check_mips_t(&[("frac_mip_1852", 261299.96), ("frac_mip_2102", 5.75)], threads);
        }
    }

    /// 右辺が 2.2e6 から 121.5 に縮んだ行の誤差 1e-9 が、比 7e4 の代入で整数だけの行に 7e-5 のずれを作り、LCG が正しい点を「解なし」と閉じていた
    /// (`presolve/rowerr.rs` の `from_err`、`mip/mod.rs` の `sparsify_rows_highs`、fuzz_frac.py の種 8804)。解は 1 つだけ (総当たり)
    #[test]
    fn small_row_errors_are_carried_through_steep_substitutions() {
        for threads in [1, 4] {
            check_mips_t(&[("frac_mip_8804", 3004194.1)], threads);
        }
    }

    /// 最後の研磨で値が大きく悪くなった点を「最適」と返さない (直す前は 45853.4)。前処理なしで解き直す。行を少しも緩めない厳密な最適は 27648.303 で、
    /// ここの値は許容の内の破れの分だけ低い (analysis/widecoef_20261224 の 25 節)
    #[test]
    fn final_polish_does_not_break_the_optimality_proof() {
        check_mips(&[("smallcoef_mip_664", 27647.89345959)]);
    }

    /// 「結論なし」に終わった回の解き直し (`mip/mod.rs` の `careful_np`)。193・1100 は研磨で値が上がって「最適」を取り下げていた。1742 は解き直しの根の LP が
    /// 解けず、4 スレッドでは LCG の証明が付かなかった。1100 の 1006.001 は、行を絶対値で 1e-9 緩めたときの最適 (厳密には 1009.001)
    #[test]
    fn unresolved_solves_are_repeated_carefully() {
        for (name, z) in [("smallcoef_mip_193", [-118.00049018739104; 2]), ("smallcoef_mip_1100", [1009.001, 1006.001]), ("smallcoef_mip_1742", [5.001; 2])] {
            let (vars, obj, cons) = load(name);
            for threads in [1, 4] {
                let set = MipSettings { rel_gap: Some(1e-9), threads: Some(threads), ..Default::default() };
                let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
                assert_eq!(r.status, Status::Optimal, "{name} {threads}T");
                let got = value(&obj, &r.x.unwrap());
                assert!(z.iter().any(|z| (got - z).abs() <= 1e-6 * z.abs()), "{name} {threads}T: {got} != {z:?}");
            }
        }
    }

    /// 厳密な最適は 4.0。3.999 は行を丸めの分だけ破る点なので、それを「最適」とは返さない (結論なしは可)
    #[test]
    fn rounding_level_violation_is_not_reported_optimal() {
        let (vars, obj, cons) = load("smallcoef_mip_643");
        for threads in [1, 4] {
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            if r.status == Status::Optimal {
                let got = value(&obj, &r.x.unwrap());
                assert!((got - 4.0).abs() <= 4e-6, "{got} != 4");
            }
        }
    }

    /// LCG の線形の学習の割り算が、4e-13 ずれた右辺で 1.00000000000023 を 2 に切り上げ、解のある問題を実行不能としていた (`mip::linlearn` の `div_tol`)
    #[test]
    fn learned_rows_are_divided_with_a_margin() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9035919", -32805.6025)], threads);
        }
    }

    /// 列を消すとき境界の項を右辺へ移す引き算の丸めが、残った小さい係数の行で効き、最適解を切っていた
    /// (`presolve::rowerr` の `chained_bound_row` は 9022950、`without_col` は 9048112)
    #[test]
    fn moved_bounds_keep_their_rounding_error() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9022950", 3608.26375420472), ("wide_mip_9048112", -252499.14132316248)], threads);
        }
    }

    /// 桁落ちした等式の行が 1 列だけになると誤差を忘れ、ずれた値で列を固定して最適解を切っていた (`presolve::rowerr::single`)
    #[test]
    fn cancelled_singleton_rows_do_not_fix_a_shifted_value() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9030722", 941516.31146968), ("wide_mip_9040121", 303577.80375)], threads);
        }
    }

    /// 前処理で生じる目的の定数を測る点で、代入の値が境界へ丸められて定数が 6.64 ずれ、最適解を目的の上限で切っていた (`PostsolveStep::apply_affine`)
    #[test]
    fn objective_constant_is_measured_without_clamping() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9065234", -24102.778327314332)], threads);
        }
    }

    /// 3.4e10 どうしの引き算の残り 3.8e-6 を本物の破れとみて、整数列の下限を 1 に上げていた (`presolve::rowerr::note_moved_single`)
    #[test]
    fn moved_bounds_of_integer_columns_keep_the_size_of_the_row() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9068276", -24868.124304319703)], threads);
        }
    }

    /// 行の誤差の分だけ緩めた境界 8.9999993 を、強制される値 (正しくは 9) として 2 項等式にしていた (`mip::forceq_shifted`)
    #[test]
    fn relaxed_bounds_are_not_forced_values() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9078172", 80446.69)], threads);
        }
    }

    /// 成分ごとの求解は桁落ちした行を緩めて解くのに、合わせた解を緩める前の行で確かめ、正しい最適解を捨てて「結論なし」にしていた (`mip::compsplit`)
    #[test]
    fn combined_component_solutions_are_checked_with_the_row_error() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_9034706", 548685.4786528571)], threads);
        }
    }

    /// 許容 1e-6 のすき間を使って少しだけ良い点が、正しい最適の証明を取り消していた (`mip::best_guard` の LP の裁定)
    #[test]
    fn points_using_the_tolerance_do_not_cancel_the_proof() {
        // 9045137 は、行の丸めの大きさ (右辺 1.9e7 の行で 9e-9) の破れだけで値が 1.1e-3 動く: 厳密な最適は 162.5075、行を 1e-8 緩めた厳密な最適は
        // 162.50624。162.5064 も「最適」として正しい (研磨の点の破れも 1.1e-8 で、どちらが残るかは丸めで決まる)
        let (vars, obj, cons) = load("wide_mip_9045137");
        for threads in [1, 4] {
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal, "wide_mip_9045137");
            let got = value(&obj, &r.x.unwrap());
            assert!((162.50623..=162.50751).contains(&got), "wide_mip_9045137: {got}");
            check_mips_t(&[("wide_mip_3305684", 187292.35608771042)], threads);
        }
    }

    fn check_mips(cases: &[(&str, f64)]) {
        check_mips_t(cases, 1);
    }

    fn check_mips_t(cases: &[(&str, f64)], threads: usize) {
        for &(name, z) in cases {
            let (vars, obj, cons) = load(name);
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal, "{name}");
            let got = value(&obj, &r.x.unwrap());
            assert!((got - z).abs() <= 1e-6 * z.abs(), "{name}: {got} != {z}");
        }
    }

    /// 厳密な伝播は、余裕のある矛盾は証明し、丸めの大きさの矛盾 (1e11 級の行で 1e-6) は証明しない
    #[test]
    fn exact_propagation_proves_only_beyond_rounding() {
        let row = |b: f64| vec![(vec![(0usize, 1e6), (1, 1.0)], b, b)];
        let (lb, ub) = ([1e5, 0.0], [1e5, 1.0]);
        assert!(proves_infeasible(&lb, &ub, &|_| false, &row(1e11 + 1.5)));
        assert!(!proves_infeasible(&lb, &ub, &|_| false, &row(1e11 + 1.0 + 2e-5)));
        // 整数列は境界を丸める: x1 = 0.5 しか残らない
        assert!(!proves_infeasible(&lb, &ub, &|_| false, &row(1e11 + 0.5)));
        assert!(proves_infeasible(&lb, &ub, &|j| j == 1, &row(1e11 + 0.5)));
    }
}
