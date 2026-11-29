//! 主単体法 (試作 `ENOMOTO_LP_PRIMAL`、既定では使わない。analysis/primal_20261129)。
//!
//! 双対単体法 ([`super::slope_intercept_dual`]) が強く退化する LP (30n20b8 のノードの LP: HiGHS でも双対単体法は 7000〜8800 反復、
//! 主単体法は 677 反復) のための、主単体法だけで解く経路。線形代数は双対単体法と共有する: 第 2 段は仕上げの引き継ぎで使っている
//! [`super::run_phase2_incremental`] (`BasisKernel` の FTRAN・BTRAN・Forrest-Tomlin 更新・再分解、主 Devex、EXPAND と Harris の
//! 比の検定、退化での Bland、`ext_primal_stop` の打ち切り) をそのまま使い、ここで新しい行列の処理は書かない。
//!
//! - 第 1 段 (実行不能な基底から): 区分線形の実行不能さの和 f(x) = Σ dist(x_j, [lb_j, ub_j]) を、同じ第 2 段の関数で回す。
//!   1 回の周では、境界を外れた基底の変数の境界を「今いる側」にゆるめ (上限を超えた列は [ub, +∞)・費用 +1、下限を割った列は
//!   (−∞, lb]・費用 −1)、ほかの列の費用は 0 にして第 2 段を最適まで回す。周の最適で f が減っていれば次の周、減らなければ
//!   第 1 段の費用での被約費用を見て、境界にある非基底の列のうち外へ出ると 1 より速く f を減らすもの (|d_j| > 1) の境界を外側へゆるめて
//!   (費用 ∓1) 次の周へ、そういう列がなければ f の最小 (凸な f の KKT) なので、f > 0 なら実行不能。
//! - 第 2 段: 費用を双対単体法と同じ形で摂動して ([`super::perturb_costs`]) 回し、真の費用でもう一度回す (仕上げ)。
//! - 結論は自分で確かめる (`run_phase2_incremental` は反復の上限でも `Optimal` を返す): 主実行可能さと、真の費用での被約費用の符号。
//!   確かめられなければ `None` を返し、呼び出し側は双対単体法で解く。
use super::*;
use crate::params::simplex::PRIMAL_FEAS_TOL;

/// 試作 `ENOMOTO_LP_PRIMAL` (既定では使わない。`0`・`off` で使わない): LP を主単体法で解く ([`solve`])
pub(crate) fn primal_on() -> bool {
    env_str!("ENOMOTO_LP_PRIMAL").is_some_and(|v| v != "0" && v != "off")
}

fn debug() -> bool {
    env_str!("ENOMOTO_DEBUG_PRIMAL").is_some()
}

/// 基底の状態 (周ごとに [`Tableau`] に貸す)
struct State {
    basis: Vec<usize>,
    basis_pos: Vec<Option<usize>>,
    nb: Vec<Option<NbStatus>>,
    x: Vec<f64>,
}

impl State {
    /// `std` に貸した [`Tableau`] で `f` を回し、状態を戻す
    fn with<R>(&mut self, std: &StdForm, f: impl FnOnce(&mut Tableau) -> R) -> R {
        let mut t = Tableau {
            std,
            basis: std::mem::take(&mut self.basis),
            basis_pos: std::mem::take(&mut self.basis_pos),
            nb_status: std::mem::take(&mut self.nb),
            x: std::mem::take(&mut self.x),
        };
        let r = f(&mut t);
        self.basis = t.basis;
        self.basis_pos = t.basis_pos;
        self.nb = t.nb_status;
        self.x = t.x;
        r
    }
}

/// 非基底の列を `lb`・`ub` に合う状態と値に置き直す (境界の値ちょうどに)
fn snap_nonbasic(st: &mut State, lb: &[f64], ub: &[f64]) {
    for j in 0..st.x.len() {
        if st.nb[j].is_none() {
            continue;
        }
        let (l, u) = (lb[j], ub[j]);
        let v = st.x[j];
        let s = if l.is_finite() && (!u.is_finite() || (v - l).abs() <= (v - u).abs()) {
            NbStatus::Lower
        } else if u.is_finite() {
            NbStatus::Upper
        } else {
            NbStatus::Zero
        };
        st.nb[j] = Some(s);
        st.x[j] = match s {
            NbStatus::Lower => l,
            NbStatus::Upper => u,
            NbStatus::Zero => 0.0,
        };
    }
}

/// 列 `j` の値 `v` の境界からの外れ (正なら外れ、上側は正の向き)
fn viol(v: f64, l: f64, u: f64, tol: f64) -> f64 {
    if v > u + tol * (1.0 + u.abs()) {
        v - u
    } else if v < l - tol * (1.0 + l.abs()) {
        v - l
    } else {
        0.0
    }
}

/// 費用 `c` での双対 `y = B^-T c_B` と被約費用 `d` (非基底の列だけ。基底の列は 0)
fn reduced_costs(std: &StdForm, st: &State, lu: &sparse_lu::FtLu, c: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let m = std.n_rows;
    let cb: Vec<f64> = st.basis.iter().map(|&b| c[b]).collect();
    let mut y = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    lu.solve_transpose_into(&cb, &mut scratch, &mut y);
    let d = (0..std.n_total).map(|j| if st.nb[j].is_some() { c[j] - sparse_dot_dense(std.cols.col(j), &y) } else { 0.0 }).collect();
    (y, d)
}

/// 主単体法で解く。結論を確かめられなければ `None` (呼び出し側は双対単体法で解く)
pub(super) fn solve(std0: &StdForm) -> Option<SimplexResult> {
    let t0 = std::time::Instant::now();
    let (m, n) = (std0.n_rows, std0.n_total);
    let ns = n - m;
    let dbg = debug();
    let tol = tunable!("ENOMOTO_T_PRIMAL_FEAS_TOL", PRIMAL_FEAS_TOL, f64);
    let dtol = tunable!("ENOMOTO_T_PRIMAL_DUAL_TOL", 1e-7, f64);
    let mut std = std0.clone();
    let (lb0, ub0, c0) = (std0.lb.clone(), std0.ub.clone(), std0.c.clone());
    // スラック基底。構造の列は絶対値の小さい方の有限な境界に (自由な列は 0 に) 置く
    let basis: Vec<usize> = (ns..n).collect();
    let mut basis_pos = vec![None; n];
    for (i, &v) in basis.iter().enumerate() {
        basis_pos[v] = Some(i);
    }
    let mut nb = vec![None; n];
    for (j, s) in nb.iter_mut().enumerate().take(ns) {
        *s = Some(NbStatus::Lower);
        let _ = j;
    }
    let mut st = State { basis, basis_pos, nb, x: vec![0.0; n] };
    for j in 0..ns {
        let (l, u) = (lb0[j], ub0[j]);
        st.x[j] = if l.is_finite() && (!u.is_finite() || l.abs() <= u.abs()) {
            l
        } else if u.is_finite() {
            u
        } else {
            0.0
        };
    }
    snap_nonbasic(&mut st, &lb0, &ub0);
    let mut repairs = 0usize;
    let mut lu = st.with(&std, |t| try_refactorize_repair(&std, t, None, &mut repairs))?;
    let mut stall = PrimalStallState::new();
    // 第 1 段
    let max_cycles = tunable!("ENOMOTO_T_PRIMAL_P1_CYCLES", 200usize, usize);
    let mut prev_f = f64::INFINITY;
    let mut ext: Vec<i8> = vec![0; n]; // 外側へゆるめた非基底の列 (+1: 上限の外、−1: 下限の外)
    let mut cycles = 0usize;
    let mut p1_iters = 0usize;
    let it0 = prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed);
    loop {
        st.with(&std, |t| t.recompute_basics(&lu));
        let f: f64 = st.basis.iter().map(|&b| viol(st.x[b], lb0[b], ub0[b], tol).abs()).sum();
        let ninf = st.basis.iter().filter(|&&b| viol(st.x[b], lb0[b], ub0[b], tol) != 0.0).count();
        if dbg {
            eprintln!("PRIMAL: phase 1 cycle {cycles}: {ninf} infeasible basics, sum {f:.6e}");
        }
        if ninf == 0 {
            break;
        }
        if cycles >= max_cycles {
            if dbg {
                eprintln!("PRIMAL: phase 1 gave up after {cycles} cycles");
            }
            return None;
        }
        // この周の第 1 段の費用と境界
        let mut c1 = vec![0.0; n];
        for &b in &st.basis {
            let v = viol(st.x[b], lb0[b], ub0[b], tol);
            c1[b] = v.signum() * (v != 0.0) as u8 as f64;
        }
        let progressed = f < prev_f * (1.0 - 1e-12) - 1e-15;
        prev_f = f;
        if !progressed {
            // 周の最適で f が減らない: 外へ出ると 1 より速く f を減らす非基底の列を探す
            let (_, d) = reduced_costs(&std, &st, &lu, &c1);
            let mut added = 0usize;
            for j in 0..n {
                if lb0[j] == ub0[j] || ext[j] != 0 {
                    continue;
                }
                match st.nb[j] {
                    Some(NbStatus::Lower) if d[j] > 1.0 + dtol && lb0[j].is_finite() => {
                        ext[j] = -1;
                        added += 1;
                    }
                    Some(NbStatus::Upper) if d[j] < -1.0 - dtol && ub0[j].is_finite() => {
                        ext[j] = 1;
                        added += 1;
                    }
                    _ => {}
                }
            }
            if dbg {
                eprintln!("PRIMAL: phase 1 no progress: {added} columns let out of their bounds");
            }
            if added == 0 {
                // f の最小 (KKT: 境界にある列の第 1 段の被約費用が [−1, 1] に入る)。f > 0 なら実行不能
                if dbg {
                    eprintln!("PRIMAL: infeasible (sum {f:.3e}, {cycles} cycles, {:.3}s)", t0.elapsed().as_secs_f64());
                }
                return Some(SimplexResult { status: Status::Infeasible, x: None });
            }
        } else {
            ext.iter_mut().for_each(|e| *e = 0);
        }
        // 境界をゆるめる
        std.c.copy_from_slice(&c1);
        for &b in &st.basis {
            if c1[b] > 0.0 {
                std.lb[b] = ub0[b];
                std.ub[b] = f64::INFINITY;
            } else if c1[b] < 0.0 {
                std.lb[b] = f64::NEG_INFINITY;
                std.ub[b] = lb0[b];
            }
        }
        for j in 0..n {
            if ext[j] > 0 {
                std.c[j] = 1.0;
                std.lb[j] = ub0[j];
                std.ub[j] = f64::INFINITY;
            } else if ext[j] < 0 {
                std.c[j] = -1.0;
                std.lb[j] = f64::NEG_INFINITY;
                std.ub[j] = lb0[j];
            }
        }
        let (lbr, ubr) = (std.lb.clone(), std.ub.clone());
        snap_nonbasic(&mut st, &lbr, &ubr);
        let r = st.with(&std, |t| run_phase2_incremental(&std, t, &mut lu, &mut stall, None));
        std.lb.copy_from_slice(&lb0);
        std.ub.copy_from_slice(&ub0);
        std.c.copy_from_slice(&c0);
        let r = r?;
        if r != Status::Optimal {
            // 第 1 段の費用は下に有界なので、非有界は数値の破綻
            return None;
        }
        // 外へ出た非基底の列は、ゆるめた境界 = 元の境界にある。元の境界に合わせて状態を置き直す
        snap_nonbasic(&mut st, &lb0, &ub0);
        cycles += 1;
    }
    p1_iters += prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed) - it0;
    // 第 2 段: 摂動した費用で回し、真の費用で仕上げる
    let it1 = prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed);
    let perturb = tunable!("ENOMOTO_T_PRIMAL_PERTURB", 1u8, u8) != 0;
    let mut status = Status::Optimal;
    if perturb {
        std.c = perturb_costs(&std);
        let r = st.with(&std, |t| run_phase2_incremental(&std, t, &mut lu, &mut stall, None));
        std.c.copy_from_slice(&c0);
        r?;
        snap_nonbasic(&mut st, &lb0, &ub0);
    }
    for _round in 0..3 {
        status = st.with(&std, |t| run_phase2_incremental(&std, t, &mut lu, &mut stall, None))?;
        snap_nonbasic(&mut st, &lb0, &ub0);
        if status != Status::Optimal {
            break;
        }
        // 真の費用での被約費用の符号を確かめる (反復の上限でも `Optimal` が返るので)
        let (_, d) = reduced_costs(&std, &st, &lu, &c0);
        let cmax = c0.iter().fold(1.0f64, |a, v| a.max(v.abs()));
        let bad = (0..n)
            .filter(|&j| match st.nb[j] {
                Some(NbStatus::Lower) => lb0[j] < ub0[j] && d[j] < -dtol * cmax,
                Some(NbStatus::Upper) => lb0[j] < ub0[j] && d[j] > dtol * cmax,
                Some(NbStatus::Zero) => d[j].abs() > dtol * cmax,
                None => false,
            })
            .count();
        if bad == 0 {
            break;
        }
        if dbg {
            eprintln!("PRIMAL: phase 2 ended with {bad} dual infeasible columns; again");
        }
        if _round == 2 {
            return None;
        }
    }
    let p2_iters = prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed) - it1;
    if status == Status::Unbounded {
        if dbg {
            eprintln!("PRIMAL: unbounded ({p1_iters} + {p2_iters} iterations, {:.3}s)", t0.elapsed().as_secs_f64());
        }
        return Some(SimplexResult { status: Status::Unbounded, x: None });
    }
    // 主実行可能さを確かめる
    st.with(&std, |t| t.recompute_basics(&lu));
    let ninf = (0..n).filter(|&j| viol(st.x[j], lb0[j], ub0[j], tol) != 0.0).count();
    if ninf > 0 {
        if dbg {
            eprintln!("PRIMAL: final point has {ninf} infeasible columns; giving up");
        }
        return None;
    }
    if dbg {
        let obj: f64 = (0..n).map(|j| c0[j] * st.x[j]).sum();
        eprintln!("PRIMAL: optimal {obj:.10e} ({cycles} phase-1 cycles, {p1_iters} + {p2_iters} iterations, {:.3}s)", t0.elapsed().as_secs_f64());
    }
    let mut x = st.x;
    x.truncate(ns);
    Some(SimplexResult { status: Status::Optimal, x: Some(x) })
}
