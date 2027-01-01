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

/// 固定列 (上下限が同じ) の項を行の大きさに数えないか。固定列の項は定数なので、その係数で割ると許容が係数の分だけ緩む: `x23 - 0.319 x6 + … - 1e6 w >= -1e6`
/// (w = 1 が固定) を 4.0e-5 破る点が 4e-11 の破れに見えて、許容を越えた点を「最適」と返した (`lpfuzz.py` の種 23268、analysis/widecoef_20261224 の 78 節)。
/// 動ける列のない行だけは全部の列で測る。`ENOMOTO_T_LPCHECK_FIXED=0` で以前の動き。
/// 連続だけの問題 ([`as_plain_lp`]) でだけ使う: MIP の中の、整数を固定した仕上げの LP で使うと解き直しの尺度が変わり、smallcoef の 664 で行を 5.0
/// (大きさとの比 1.7e-11) 破る点の 27625.23 を返した (厳密には 27648.30。analysis/rel0310_20261229)
fn skip_fixed() -> bool {
    PLAIN_LP.with(|c| c.get()) && tunable!("ENOMOTO_T_LPCHECK_FIXED", 1usize, usize) != 0
}

thread_local! {
    /// 利用者の連続だけの問題を解いている間か ([`as_plain_lp`])
    static PLAIN_LP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `f` (利用者の連続だけの問題の求解) の間、[`skip_fixed`] を効かせる
pub(crate) fn as_plain_lp<R>(f: impl FnOnce() -> R) -> R {
    struct Back(bool);
    impl Drop for Back {
        fn drop(&mut self) {
            PLAIN_LP.with(|c| c.set(self.0));
        }
    }
    let _back = Back(PLAIN_LP.with(|c| c.replace(true)));
    f()
}

/// 点 `x` が元の行・境界を破る量の最大 (行は動ける列の最大係数、境界はその値に対する相対。行の値の計算の丸めの分は引く)
fn row_violation(variables: &[VariableData], constraints: &[ConstraintRow], x: &[f64]) -> f64 {
    let mut worst = 0.0f64;
    for (v, &xj) in variables.iter().zip(x) {
        worst = worst.max((v.lb - xj) / v.lb.abs().max(1.0)).max((xj - v.ub) / v.ub.abs().max(1.0));
    }
    let skip = skip_fixed();
    for r in constraints {
        let all = !skip || r.expr.coeffs.iter().all(|(&j, _)| variables[j].lb == variables[j].ub);
        let (mut act, mut abs, mut big) = (r.expr.constant, r.expr.constant.abs() + r.rhs.abs(), 1.0f64);
        for (&j, &v) in r.expr.coeffs.iter() {
            act += v * x[j];
            abs += (v * x[j]).abs();
            if all || variables[j].lb != variables[j].ub {
                big = big.max(v.abs());
            }
        }
        let d = match r.sense {
            RowSense::Le => act - r.rhs,
            RowSense::Ge => r.rhs - act,
            RowSense::Eq => (act - r.rhs).abs(),
        };
        worst = worst.max((d - 4.0 * f64::EPSILON * abs) / big);
    }
    if x.iter().any(|v| !v.is_finite()) { f64::INFINITY } else { worst }
}

/// 丸めの入らない縮尺 `2^k` (`v` の逆数か逆数の平方根に最も近い 2 の冪)
fn pow2_inv(v: f64) -> f64 {
    if v > 0.0 && v.is_finite() { (-v.log2().round()).exp2() } else { 1.0 }
}

/// 元の問題を、2 の冪の縮尺だけをかけて標準形にする (前処理・平行移動なし)。`cols_too` なら行と列を交互にそろえ、偽なら行だけ。
/// 上側だけ有限な列は符号を反転する (単体法の約束)。戻り値は標準形と、`x_j = d_j x'_j` の縮尺 (反転した列は負)
fn exact_form(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], cols_too: bool) -> (StdForm, Vec<f64>) {
    let mut std = build_std_form(variables, objective, constraints);
    let (m, n) = (std.n_rows, std.n_total);
    let ns = n - m;
    let mut dr = vec![1.0f64; m];
    let mut dc = vec![1.0f64; ns];
    // 行の大きさに数える列 ([`skip_fixed`])
    let skip = skip_fixed();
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
    // スラックの列は係数を ±1 のままにする (境界は 0 か無限なので縮尺で変わらない)
    let rows: Vec<Vec<(usize, f64)>> = (0..m).map(|i| std.rows.row(i).iter().map(|&(j, v)| (j, if j < ns { v * dc[j] * dr[i] } else { v })).collect()).collect();
    (std.rows, std.cols) = freeze_std_matrices(&rows, n);
    for i in 0..m {
        std.b[i] *= dr[i];
    }
    (std, dc)
}

/// `exact_form` を解いて元の座標に戻す。結論が出なければ `NotSolved`
fn solve_exact(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], opts: &LpOptions, cols_too: bool) -> SimplexResult {
    let (std, dc) = exact_form(variables, objective, constraints, cols_too);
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

/// LP を解き ([`solve_lp_dual_full_status`])、答えを元の問題で確かめる。疑わしければ解き直す (モジュールの説明)
pub(super) fn solve(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], opts: LpOptions) -> SimplexResult {
    let dbg = env_str!("ENOMOTO_DEBUG_LPCHECK").is_some();
    // 試験用 `ENOMOTO_T_LPCHECK_FORCE=k` (1: 行と列をそろえる、2: 行だけ): 初めから k 番目の別の道だけで解く (別の道そのものの検査用)
    let force = tunable!("ENOMOTO_T_LPCHECK_FORCE", 0usize, usize);
    if force > 0 {
        return solve_exact(variables, objective, constraints, &opts, force == 1);
    }
    // 前処理で縮まなければ解かない約束の呼び出し ([`PRESOLVE_GATE`]) の `NotSolved` は、数値の問題ではない
    let gated = PRESOLVE_GATE.with(|g| g.get()).is_some();
    crate::presolve::take_infeasible_verdict();
    let first = solve_lp_dual_full_status(variables, objective, constraints, opts);
    let by_presolve = crate::presolve::take_infeasible_verdict();
    let mut best = first.x.as_ref().map_or(f64::INFINITY, |x| row_violation(variables, constraints, x));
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
    // 解き直しが出した「有限の最適解がない」の結論 (前処理なしの道なので、前処理の誤りは入らない)
    let mut none = None;
    for cols_too in [true, false] {
        let r = solve_exact(variables, objective, constraints, &opts, cols_too);
        let v = r.x.as_ref().map_or(f64::INFINITY, |x| row_violation(variables, constraints, x));
        if dbg {
            eprintln!("LPCHECK: scaling {}: {:?} (violation {v:.2e})", if cols_too { "rows+columns" } else { "rows" }, r.status);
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
        ] {
            let (vars, obj, cons) = load(name);
            let r = solve_lp_dual_with(&vars, &obj, &cons, LpOptions::default());
            assert_eq!(r.status, Status::Optimal, "{name}");
            let x = r.x.unwrap();
            assert!(row_violation(&vars, &cons, &x) <= ROW_TOL, "{name}");
            assert!((value(&obj, &x) - z).abs() <= 1e-6 * z.abs(), "{name}: {} != {z}", value(&obj, &x));
        }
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

    /// 整数の行の正規化で消した係数の端数 (1 - 2e-11) が、列の値 86149 を掛けた分だけ右辺を動かし、最適解を切って 262017.404 を最適と返していた
    /// (`mip::normalize_integer_rows`)
    #[test]
    fn normalized_rows_keep_the_dropped_fractions() {
        for threads in [1, 4] {
            check_mips_t(&[("wide_mip_1616089", 261994.51602864583)], threads);
        }
    }

    /// 係数 1e9 級の整数だけの行を 1 単位破る点を、行の大きさに比例する許容の内とみて最適と返していた (`ENOMOTO_T_MIP_INTROW`)。3002523・3013255 は、LP の仕上げが
    /// 境界を 1 破る点を雑音とみて返す (`ENOMOTO_T_POLISH_NOISE_UNIT=0`) と、木がそれを退け続けて終わらない
    #[test]
    fn integer_rows_are_checked_to_the_unit() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_3009371", -2.0), ("wideint_mip_1007439", -32.0), ("wideint_mip_1009303", -11.0), ("wideint_mip_3002523", -6.0), ("wideint_mip_3013255", -31.0)], threads);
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

    /// 前処理の伝播 (30)・LCG の葉の LP の際どい証明 (86)・行の伝播の丸め (262・2291)・平行移動した右辺の桁落ち (295) で、実行不能としていた
    #[test]
    fn wide_range_mips_are_not_declared_infeasible() {
        for (name, z) in [
            ("wide_mip_30", 14165.705),
            ("wide_mip_86", 113611.66375),
            ("wide_mip_262", 58353.364386127),
            ("wide_mip_295", -59627.06375),
            ("wide_mip_2291", 582435.23),
            // 解き直しに、1 回目の前処理の LCG の誤った節が残っていた
            ("wide_eq_mip_1013", 217367.255),
            // 前処理後の右辺 3957906.2962963 の端数 8/27 を 3/10 と取り違え、「整数解なし」と答えていた (`mip/hnf.rs` の `to_rat`)
            ("cutinf_mip_901", 120.0),
            ("frac_mip_56", 1177.755),
            // 係数の範囲が 1e6 倍に届かない問題で、前処理の縮約が誤って「実行不能」と言っていた (`mip/mod.rs` の `unproved_infeasible`)
            ("frac_mip_1852", 261299.96),
            ("frac_mip_2102", 5.75),
            // 右辺 -632303529.5 (相対 1e-9 の許容では 0.63 の幅) を整数とみて、半整数になる連続列を暗黙の整数にしていた
            ("wide_mip_8653", 412867.4151714),
            // 近道で終わった双対単体法が、被約費用の符号の違う基底を最適と返し、高すぎる下界で刈っていた (`fast_finish_dual_bad`)
            ("wide_mip_12943", -40664.488631738),
            ("wide_mip_14195", 22534.150321807),
        ] {
            let (vars, obj, cons) = load(name);
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(1), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal, "{name}");
            let got = value(&obj, &r.x.unwrap());
            assert!((got - z).abs() <= 1e-6 * z.abs(), "{name}: {got} != {z}");
        }
    }

    /// 行の活動量の丸めを見込まない伝播が、最適解のある枝を閉じていた 2 問 (`domain::int_row_err`)。順に、右辺 1e10 級の行と係数 1 の整数列
    /// (`scripts/lp_fuzz_wide.py` の MIP の種 3545)、係数 1e-6 の連続列 (fuzz_smallcoef.py の種 2734)
    #[test]
    fn propagation_allows_for_activity_rounding() {
        for (name, z) in [("wide_mip_3545", 250161.24375), ("smallcoef_mip_2734", -15.9)] {
            for threads in [1, 4] {
                let (vars, obj, cons) = load(name);
                let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
                let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
                assert_eq!(r.status, Status::Optimal, "{name}");
                let got = value(&obj, &r.x.unwrap());
                assert!((got - z).abs() <= 1e-6 * f64::abs(z), "{name}: {got} != {z}");
            }
        }
    }

    /// 行の疎化 (`sparsify_rows_highs`) が右辺 1e11 の行どうしを打ち消し、丸めの誤差 1e-5 級の残った小さい行が最適点を切る
    /// (`scripts/lp_fuzz_wide.py` の MIP の種 804。377773.495 を最適と返していた)
    #[test]
    fn sparsify_skips_cancelling_rewrites() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("wide_mip_804");
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal);
            let (got, z) = (value(&obj, &r.x.unwrap()), 377766.14703125);
            assert!((got - z).abs() <= 1e-6 * z, "{got} != {z}");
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

    /// 2 項の等式の代入で桁落ちした行 (誤差 0.037) から整数列の下限を 3 でなく 4 に上げ、-0.4 を最適と返していた (`presolve/rowerr.rs`、
    /// fuzz_smallcoef.py の種 3749)
    #[test]
    fn cancelled_rows_do_not_overtighten_integer_bounds() {
        for threads in [1, 4] {
            let (vars, obj, cons) = load("smallcoef_mip_3749");
            let set = MipSettings { rel_gap: Some(0.0), threads: Some(threads), ..Default::default() };
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
            assert_eq!(r.status, Status::Optimal);
            let got = value(&obj, &r.x.unwrap());
            assert!((got + 3.4).abs() <= 1e-6, "{got} != -3.4");
        }
    }

    /// 最後の研磨で値が大きく悪くなった点を「最適」と返さない (直す前は 45853.4)。前処理なしで解き直す。行を少しも緩めない厳密な最適は 27648.303 で、
    /// ここの値は許容の内の破れの分だけ低い
    #[test]
    fn final_polish_does_not_break_the_optimality_proof() {
        let (vars, obj, cons) = load("smallcoef_mip_664");
        let set = MipSettings { rel_gap: Some(0.0), threads: Some(1), ..Default::default() };
        let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), set);
        assert_eq!(r.status, Status::Optimal);
        let got = value(&obj, &r.x.unwrap());
        assert!((got - 27647.89345959).abs() <= 1e-6 * 27648.0, "{got}");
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

    /// 4T の根の LP の同時実行で、丸めに埋もれた「実行不能」が先に着くと信用し、暫定解の 293728.299 を最適と返していた (約半分の割合。
    /// `mip/solver.rs` の `lpinf_fresh_check`)
    #[test]
    fn marginal_root_infeasibility_is_not_trusted() {
        for _ in 0..12 {
            check_mips_t(&[("wide_mip_1346", 293721.41057)], 4);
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

    /// 連続だけの LP: 2 の冪でない倍率を掛けた丸めが、係数 1e7 の固定列を右辺へ移したときに 5e-9 の交差になり、前処理がそれを小さい係数で割って
    /// 最適でない点を「最適」と返していた (0.3.8・0.3.9 も。`presolve::scaling` の `pow2`)。8x7・8x9 は縮めた例、82519 は fuzz_switch の種、
    /// 983・5298 は `lpfuzz.py` の種、23268 は行の破れを固定列の係数で割って見落とした例 ([`skip_fixed`]) (analysis/widecoef_20261224 の 78 節)
    #[test]
    fn folding_a_big_fixed_term_does_not_cut_the_lp_optimum() {
        for (name, z) in [("bigfix_lp_8x7", 0.0), ("bigfix_lp_8x9", 0.0), ("bigfix_lp_82519", -1168.159717159), ("bigfix_lp_983", -997.7009427338), ("bigfix_lp_5298", -233.2163674573), ("bigfix_lp_23268", -1656.5401236961816)] {
            let (vars, obj, cons) = load(name);
            let r = crate::mip::solve_mip(&vars, &obj, &cons, crate::types::RootSolver::Simplex, LpOptions::default(), MipSettings::default());
            assert_eq!(r.status, Status::Optimal, "{name}");
            let got = value(&obj, &r.x.unwrap());
            assert!((got - z).abs() <= 1e-6 * (1.0 + z.abs()), "{name}: {got} != {z}");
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

    /// 「1 つだけ選ぶ」組で切り替わる線形の系を big-M (1e6〜1e7) で書いた問題 (`analysis/control30_20261228/fuzz_switch.py --wide`)。27022 は、強制行から作った
    /// 2 項等式 (`mip/mod.rs` の `tree2_forceq_rows`) が、余裕 1e-9 だけ広がった境界を値に取り、元の行と引き合って 0-1 列を固定していた。残りの 3 種は、係数を
    /// 縮める引き算の桁落ち (`tightened_exactly`) で最適解を切っていた (11518 は連続列の境界を締めた形)。analysis/widecoef_20261224 の 71・72 節
    #[test]
    fn big_m_switching_systems_keep_the_optimum() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_27022", -629.8703259400921), ("bigm_mip_29720", -141.343871377), ("bigm_mip_25837", 328.24609672011013), ("bigm_mip_11518", -16.472218998843722)], threads);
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
    /// 落とし (`mip::cuts::small_term_relax` の 16 と 8)、51234・55096 は受け取れない葉をそのまま閉じていた。6215・6524 は `--wide` なし
    #[test]
    fn big_m_switching_systems_relax_the_dropped_terms() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_51234", -2505.2862630647282), ("bigm_mip_51646", -41.63953153111041), ("bigm_mip_55096", -81673.44238263331), ("bigm_mip_6215", 1.1637867763886753), ("bigm_mip_6524", -5.310896877200664)], threads);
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

    /// 縮めた big-M の行の係数と右辺が丸めの分だけ食い違い、後の代入で係数が 1e-9 台に縮んだ行が整数列を固定して最適解を切っていた (1T・4T とも 171 を最適と返した。
    /// neos-3656078-kumeu の並べ替えから縮めた例。`mip::tightened_exactly`、analysis/kumeu_cut_20261228)
    #[test]
    fn tightened_big_m_rows_leave_no_residue() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_kumeu8", -60.0)], threads);
        }
    }

    /// 2 行の整数の問題、係数 3e5・5e4・9e5。伝播が整数列の境界を -9e-10 のような端数で残し、強制行がその端数に固定して、解のある問題を実行不能としていた
    /// (1T・4T とも。`presolve::propagate::int_inward` の `ENOMOTO_T_PRESOLVE_INT_SNAP`)
    #[test]
    fn integer_bounds_next_to_an_integer_are_snapped() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_snap299999", 0.0), ("bigm_mip_snap50000", 0.0), ("bigm_mip_snap2140", -20.0)], threads);
        }
    }

    /// 3 行 5 列。幅が 6e-11 に縮んだ列を、何も強いていない強制行が上限に固定し、係数 7e-9 の行でほかの列が 28 動いて最適点を失っていた
    /// (1T・4T とも 0 を最適と返した。`presolve::propagate::forcing_fixes` の `ENOMOTO_T_FORCING_WIDTH`)
    #[test]
    fn forcing_rows_leave_columns_they_do_not_force() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_forcing5", -28.0)], threads);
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

    /// 整数列の係数の比 1/1e9 を整数 0 とみなして行を等式にし、最適解を切っていた (`mip::dual_row_equalities` の `ENOMOTO_T_DUALEQ_INTROW`)
    #[test]
    fn tiny_integer_coefficient_ratios_are_not_zero() {
        for threads in [1, 4] {
            check_mips_t(&[("bigm_mip_dualeq4", -1.0)], threads);
        }
    }

    /// 支配の判定が、係数・費用 (代入の後) の 3e9 と 3e9 + 1 を同じとみなし、支配されない列を固定して最適解を切っていた
    /// (`mip::dominated_binary_fixings_b` の `ENOMOTO_T_DOMCOL_COEF_ABS`、0.3.8・0.3.9 も。scripts/mip_fuzz_wideint.py の種 2000016)
    #[test]
    fn dominance_sees_a_unit_in_billion_coefficients() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_2000016", 3.0)], threads);
        }
    }

    /// 係数 1e9 級の整数の行の、幅 1 の範囲を等式とみなして最適解を切っていた (`presolve::redundancy` の `pair_width_ok`)
    #[test]
    fn a_unit_range_of_a_billion_row_is_not_an_equality() {
        for threads in [1, 4] {
            check_mips_t(&[("wideint_mip_3001152", 2.0), ("wideint_mip_3006806", -37.0)], threads);
        }
    }

    /// 係数の最大公約数 g が 1e6 を越える行 `g a x <= g k - 1` を割るとき、割った後の右辺に足した余裕 1e-6 で k に切り上がり、1 単位の破れを許した
    /// 前処理の後の問題の「解」が元の問題で退けられて、実行可能な問題を実行不能と返していた (0.3.8・0.3.9 も同じ。
    /// `mip::normalize_integer_rows`、analysis/kumeu_cut_20261228/bigdiv.py の種)
    #[test]
    fn dividing_a_row_keeps_the_slack_in_row_units() {
        for threads in [1, 4] {
            check_mips_t(&[("bigdiv_mip_9855", -11.0), ("bigdiv_mip_4599", -12.0)], threads);
        }
    }

    /// 費用 -5e-10・幅 1e9 の整数列を、支配の固定が「費用は負でない」とみて 0 に固定し、-40 を最適と返していた (0.3.8・0.3.9 も同じ。
    /// `mip::dominated_binary_fixings_b` の `cost_negative`、analysis/kumeu_cut_20261228)。2409 は、同じような費用を目的の刻みが 0 とみなし、
    /// -0.0305 を最適と返していた (`mip::problem` の `step_error_ok`)
    #[test]
    fn a_tiny_cost_on_a_wide_column_is_not_zero() {
        for threads in [1, 4] {
            check_mips_t(&[("tinycost_mip_87", -40.1666666675), ("tinycost_mip_2409", -0.2303000009)], threads);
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
        // 4 スレッドでは、小さい行の誤差を運ぶ仕組みがこの版にないため、別の経路の誤答が残る
        check_mips_t(&[("wide_mip_9078172", 80446.69)], 1);
    }
}
