//! LP 求解の最上位の振り分け。`lp_solver` (`types::RootSolver`、Python の
//! `Model.solve(lp_solver=...)`) で選ばれたエンジンに LP を渡し、
//! 得られた解から目的関数値 (定数項込み) を計算して `SolveResult` にまとめる。
//! 既定は `Auto` (スレッドが 2 本以上なら傾き・切片二段解法と内点法 + クロスオーバーを同時に解き、1 本なら
//! 傾き・切片二段解法)。`Simplex`、`IpmCrossover`、`Interior` (IP-PMM 内点法、前処理も独立) は明示指定時。

use crate::interior_point;
use crate::params::simplex::PRIMAL_FEAS_TOL;
use crate::simplex;
use crate::types::{ConstraintRow, LpOptions, Objective, RootSolver, RowSense, SolveResult, Status, VariableData};

/// LP を 1 回解き、状態・目的関数値・解ベクトルを `SolveResult` で返す。
/// `Optimal` 以外では `objective`/`x` は `None`。`node_limit_hit` は常に `false`
/// (MIP の打ち切りは `mip::solve_mip` 側で設定する)。
pub fn solve_lp(
    variables: &[VariableData],
    objective: &Objective,
    constraints: &[ConstraintRow],
    root_solver: RootSolver,
    opts: LpOptions,
) -> SolveResult {
    // 試作 `ENOMOTO_LP_FOLD` (既定では使わない。analysis/drcr_20261110.md): 色の細分化で畳んで解き、解を配る
    if let Some(r) = simplex::lp_fold::try_solve_lp(variables, objective, constraints, &|v, o, c| solve_lp_plain(v, o, c, root_solver, opts)) {
        return r;
    }
    solve_lp_plain(variables, objective, constraints, root_solver, opts)
}

/// 行の破れの許容: 行の最大係数 (1 未満は 1) に対する相対。単体法は尺度をかけた後の行 (最大係数が 1 前後) で [`PRIMAL_FEAS_TOL`] まで
/// 破れを認め、尺度を戻すとその数倍になりうるので 1 桁の余裕を置く
const ROW_TOL: f64 = 10.0 * PRIMAL_FEAS_TOL;

/// 点 `x` が元の行・境界を許容 [`ROW_TOL`] の内で守っているか (内点法 `lp_solver="interior"` の出口の確かめ用)
fn point_ok(variables: &[VariableData], constraints: &[ConstraintRow], x: &[f64]) -> bool {
    row_violation(variables, constraints, x) <= ROW_TOL
}

/// 点 `x` が元の行・境界を破る量の最大 (行は最大係数、境界はその値に対する相対。行の値の計算の丸めの分は引く)。行の破れは、`x` のままと
/// 境界の中へ寄せた点との大きい方を見る: 境界を許容の内で破って行を守る点は、係数が大きいと目的値を許容よりずっと良く見せる
/// (scripts/lp_fuzz_wide.py の LP の種 104594: 上限 10 の列の 8e-6 のはみ出しで目的値が 0.047 ずれた)
fn row_violation(variables: &[VariableData], constraints: &[ConstraintRow], x: &[f64]) -> f64 {
    let mut worst = 0.0f64;
    for (v, &xj) in variables.iter().zip(x) {
        worst = worst.max((v.lb - xj) / v.lb.abs().max(1.0)).max((xj - v.ub) / v.ub.abs().max(1.0));
    }
    for r in constraints {
        let (mut act, mut abs, mut big) = (r.expr.constant, r.expr.constant.abs() + r.rhs.abs(), 1.0f64);
        let mut inside = act;
        for (&j, &v) in r.expr.coeffs.iter() {
            act += v * x[j];
            inside += v * x[j].max(variables[j].lb).min(variables[j].ub);
            abs += (v * x[j]).abs();
            big = big.max(v.abs());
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

fn solve_lp_plain(
    variables: &[VariableData],
    objective: &Objective,
    constraints: &[ConstraintRow],
    root_solver: RootSolver,
    opts: LpOptions,
) -> SolveResult {
    let (status, x) = match root_solver {
        RootSolver::Simplex => {
            let result = simplex::solve_lp_dual_with(variables, objective, constraints, opts);
            (result.status, result.x)
        }
        RootSolver::Auto => {
            let result = simplex::solve_lp_dual_with(variables, objective, constraints, LpOptions { auto_race: opts.threads >= 2, ..opts });
            (result.status, result.x)
        }
        RootSolver::IpmCrossover => {
            let result = simplex::solve_lp_dual_with(variables, objective, constraints, LpOptions { ipm_crossover: true, ..opts });
            (result.status, result.x)
        }
        RootSolver::Interior => {
            let result = interior_point::solve_lp(variables, objective, constraints);
            let ok = result.status == Status::Optimal && result.x.as_ref().is_some_and(|x| point_ok(variables, constraints, x));
            if ok {
                (Status::Optimal, result.x)
            } else if crate::cancel::is_cancelled() {
                (Status::NotSolved, None)
            } else {
                // 結論なし (実行不能・非有界の見込み、停滞など) か、最適の点が元の行を破る: 二段解法で解く
                if std::env::var_os("ENOMOTO_DEBUG_IPM").is_some() {
                    eprintln!("IPM interior: no conclusion, solving with the simplex method");
                }
                let result = simplex::solve_lp_dual_with(variables, objective, constraints, opts);
                (result.status, result.x)
            }
        }
    };

    match status {
        Status::Infeasible => SolveResult {
            status: Status::Infeasible,
            objective: None,
            x: None,
            node_limit_hit: false,
            mip: None,
        },
        Status::Unbounded => SolveResult {
            status: Status::Unbounded,
            objective: None,
            x: None,
            node_limit_hit: false,
            mip: None,
        },
        Status::InfeasibleOrUnbounded => SolveResult {
            status: Status::InfeasibleOrUnbounded,
            objective: None,
            x: None,
            node_limit_hit: false,
            mip: None,
        },
        Status::NotSolved | Status::TimeLimit | Status::NodeLimit | Status::MemoryLimit => SolveResult {
            status: Status::NotSolved,
            objective: None,
            x: None,
            node_limit_hit: false,
            mip: None,
        },
        Status::Optimal => {
            let x = x.unwrap();
            // 目的関数値 = 定数項 + Σ c_j x_j (元の変数空間で計算)
            let obj_val = objective.expr.constant
                + objective
                    .expr
                    .coeffs
                    .iter()
                    .map(|(&j, &c)| c * x[j])
                    .sum::<f64>();
            SolveResult {
                status: Status::Optimal,
                objective: Some(obj_val),
                x: Some(x),
                node_limit_hit: false,
                mip: None,
            }
        }
    }
}
