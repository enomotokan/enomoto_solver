//! LP 求解の最上位の振り分け。`lp_solver` (`types::RootSolver`、Python の
//! `Model.solve(lp_solver=...)`) で選ばれたエンジンに LP を渡し、
//! 得られた解から目的関数値 (定数項込み) を計算して `SolveResult` にまとめる。
//! 既定は `Auto` (スレッドが 2 本以上なら傾き・切片二段解法と内点法 + クロスオーバーを同時に解き、1 本なら
//! 傾き・切片二段解法から始め、手間が内点法の見込みに着いたら内点法 + クロスオーバーと交互に進める)。`Simplex`、`IpmCrossover`、`Interior` (IP-PMM 内点法、前処理も独立) は明示指定時。

use crate::interior_point;
use crate::simplex;
use crate::types::{ConstraintRow, LpOptions, Objective, RootSolver, SolveResult, Status, VariableData};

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
            let result = simplex::solve_lp_dual_with(variables, objective, constraints, LpOptions { auto_race: opts.threads >= 2, auto_alt: opts.threads < 2 && simplex::race::alt1t_on(), ..opts });
            (result.status, result.x)
        }
        RootSolver::IpmCrossover => {
            let result = simplex::solve_lp_dual_with(variables, objective, constraints, LpOptions { ipm_crossover: true, ..opts });
            (result.status, result.x)
        }
        RootSolver::Interior => {
            let result = interior_point::solve_lp(variables, objective, constraints);
            let ok = result.status == Status::Optimal && result.x.as_ref().is_some_and(|x| simplex::lpcheck::point_ok(variables, constraints, x));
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
