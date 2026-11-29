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

thread_local! {
    /// [`solve`] の中か (このときだけ、[`run_phase2_incremental`] の破綻検出のうち「目的値が上がった回数」の規則を使わない)
    static IN_PRIMAL: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`solve`] の中か ([`IN_PRIMAL`])
pub(super) fn in_primal() -> bool {
    IN_PRIMAL.with(|f| f.get())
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
            // 自由な列は今の値のまま (superbasic。行を外す前の解から温めるとき、自由にした行のスラックは 0 でない)
            NbStatus::Zero => v,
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

/// `Option` を開き、`None` ならどこで抜けたかを (`ENOMOTO_DEBUG_PRIMAL` で) 出して `None` を返す
macro_rules! need {
    ($e:expr, $what:literal) => {
        match $e {
            Some(v) => v,
            None => {
                if debug() {
                    eprintln!("PRIMAL: {} failed (numerical trouble, iteration or time limit)", $what);
                }
                return None;
            }
        }
    };
}

/// [`run_phase2_incremental`] を回す。破綻検出 (目的値が上がり続ける・値が発散する、`ENOMOTO_T_PRIMAL_BLOWUP_GUARD`) で打ち切られたら、
/// 基底を一から分解し直して 2 回まで続ける (打ち切り値・時刻・反復の上限での打ち切りはそのまま `None`)。
/// fit2p・dfl001 は目的値が 3 回上がった (相対 1e-4) ところで打ち切られ、双対単体法に戻っていた
fn run2(std: &StdForm, st: &mut State, lu: &mut sparse_lu::FtLu, stall: &mut PrimalStallState) -> Option<Status> {
    slope_intercept_dual::take_restart_bailout();
    for k in 0..3 {
        if let Some(r) = st.with(std, |t| run_phase2_incremental(std, t, lu, stall, None)) {
            return Some(r);
        }
        if !slope_intercept_dual::take_restart_bailout() || k == 2 {
            return None;
        }
        if debug() {
            eprintln!("PRIMAL: bailed out by the blow-up guard; refactorizing from scratch and going on");
        }
        let mut repairs = 0usize;
        *lu = st.with(std, |t| try_refactorize_repair(std, t, None, &mut repairs))?;
        st.with(std, |t| t.recompute_basics(lu));
    }
    None
}

/// 主単体法で解く。結論を確かめられなければ `None` (呼び出し側は双対単体法で解く)
pub(super) fn solve(std0: &StdForm) -> Option<SimplexResult> {
    let (m, n) = (std0.n_rows, std0.n_total);
    let ns = n - m;
    let (lb0, ub0) = (&std0.lb, &std0.ub);
    // スラック基底。構造の列は絶対値の小さい方の有限な境界に (自由な列は 0 に) 置く
    let basis: Vec<usize> = (ns..n).collect();
    let mut basis_pos = vec![None; n];
    for (i, &v) in basis.iter().enumerate() {
        basis_pos[v] = Some(i);
    }
    let mut nb = vec![None; n];
    for s in nb.iter_mut().take(ns) {
        *s = Some(NbStatus::Lower);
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
    core(std0, st).map(|o| o.res)
}

/// 主単体法の結果 ([`core`])
pub(crate) struct Outcome {
    /// 状態と構造の列の解
    pub res: SimplexResult,
    /// 最適で終わったときの基底 (基底の位置順の列番号)、全列の値、双対 `y = B^-T c_B`、被約費用、LU
    pub opt: Option<(Vec<usize>, Vec<f64>, Vec<f64>, Vec<f64>, sparse_lu::FtLu)>,
}

/// 温めた出発: 基底 `basis` (位置順の列番号、長さは行の数) と全列の値 `x` (非基底の列の置き場所。境界にない列は近い方の境界に寄せる。
/// 両側とも無限の列は値のまま) から主単体法で解く。基底の値は分解して作り直す
pub(crate) fn solve_warm(std0: &StdForm, basis: Vec<usize>, x: Vec<f64>) -> Option<Outcome> {
    let n = std0.n_total;
    if basis.len() != std0.n_rows || x.len() != n {
        return None;
    }
    let mut basis_pos = vec![None; n];
    for (i, &v) in basis.iter().enumerate() {
        if v >= n || basis_pos[v].is_some() {
            return None;
        }
        basis_pos[v] = Some(i);
    }
    let nb = (0..n).map(|j| if basis_pos[j].is_some() { None } else { Some(NbStatus::Lower) }).collect();
    core(std0, State { basis, basis_pos, nb, x })
}

/// [`solve`]・[`solve_warm`] の本体: 状態 `st` (非基底の列の置き場所は `snap_nonbasic` で境界に寄せる) から第 1 段・第 2 段を回す
fn core(std0: &StdForm, mut st: State) -> Option<Outcome> {
    // 目的値が上がった回数の規則は、双対単体法の仕上げの引き継ぎ (主実行可能さが崩れて基底を巡回する fome13) のためのもの。
    // 主単体法の入口では EXPAND・Harris の許容で小さく上がることがあり (fit2p は 0.34 前後で相対 1e-4 を 3 回)、これで打ち切ると
    // 双対単体法に戻ってしまう。値の発散・修復の回数・改善しない反復の規則はそのまま使う
    struct Guard(bool);
    impl Drop for Guard {
        fn drop(&mut self) {
            IN_PRIMAL.with(|f| f.set(self.0));
        }
    }
    let _g = Guard(IN_PRIMAL.with(|f| f.replace(true)));
    let t0 = std::time::Instant::now();
    let (m, n) = (std0.n_rows, std0.n_total);
    let ns = n - m;
    let dbg = debug();
    let tol = tunable!("ENOMOTO_T_PRIMAL_FEAS_TOL", PRIMAL_FEAS_TOL, f64);
    let dtol = tunable!("ENOMOTO_T_PRIMAL_DUAL_TOL", 1e-7, f64);
    let mut std = std0.clone();
    let (lb0, ub0, c0) = (std0.lb.clone(), std0.ub.clone(), std0.c.clone());
    snap_nonbasic(&mut st, &lb0, &ub0);
    let mut repairs = 0usize;
    let mut lu = need!(st.with(&std, |t| try_refactorize_repair(&std, t, None, &mut repairs)), "the first factorization");
    let mut stall = PrimalStallState::new();
    let max_cycles = tunable!("ENOMOTO_T_PRIMAL_P1_CYCLES", 200usize, usize);
    let (mut cycles, mut p1_iters, mut p2_iters) = (0usize, 0usize, 0usize);
    // 仕上がった点が主実行可能でなければ (第 2 段の EXPAND の行き過ぎ・数値の誤差)、第 1 段からやり直す (3 回まで)
    for outer in 0..3usize {
    // 第 1 段
    let mut prev_f = f64::INFINITY;
    let mut ext: Vec<i8> = vec![0; n]; // 外側へゆるめた非基底の列 (+1: 上限の外、−1: 下限の外)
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
                return Some(Outcome { res: SimplexResult { status: Status::Infeasible, x: None }, opt: None });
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
        let r = run2(&std, &mut st, &mut lu, &mut stall);
        std.lb.copy_from_slice(&lb0);
        std.ub.copy_from_slice(&ub0);
        std.c.copy_from_slice(&c0);
        let r = need!(r, "a phase-1 cycle");
        if r != Status::Optimal {
            // 第 1 段の費用は下に有界なので、非有界は数値の破綻
            if dbg {
                eprintln!("PRIMAL: a phase-1 cycle returned {r:?}");
            }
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
        let r = run2(&std, &mut st, &mut lu, &mut stall);
        std.c.copy_from_slice(&c0);
        need!(r, "phase 2 with perturbed costs");
        snap_nonbasic(&mut st, &lb0, &ub0);
    }
    for _round in 0..3 {
        status = need!(run2(&std, &mut st, &mut lu, &mut stall), "phase 2 with the true costs");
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
    p2_iters += prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed) - it1;
    if status == Status::Unbounded {
        if dbg {
            eprintln!("PRIMAL: unbounded ({p1_iters} + {p2_iters} iterations, {:.3}s)", t0.elapsed().as_secs_f64());
        }
        return Some(Outcome { res: SimplexResult { status: Status::Unbounded, x: None }, opt: None });
    }
    // 主実行可能さを確かめる
    st.with(&std, |t| t.recompute_basics(&lu));
    let ninf = (0..n).filter(|&j| viol(st.x[j], lb0[j], ub0[j], tol) != 0.0).count();
    if ninf > 0 {
        if dbg {
            let worst = (0..n).map(|j| viol(st.x[j], lb0[j], ub0[j], tol).abs()).fold(0.0f64, f64::max);
            eprintln!("PRIMAL: final point has {ninf} infeasible columns (max {worst:.3e}); {}", if outer < 2 { "phase 1 again" } else { "giving up" });
        }
        continue;
    }
    if dbg {
        let obj: f64 = (0..n).map(|j| c0[j] * st.x[j]).sum();
        eprintln!("PRIMAL: optimal {obj:.10e} ({cycles} phase-1 cycles, {p1_iters} + {p2_iters} iterations, {:.3}s)", t0.elapsed().as_secs_f64());
    }
    let (y, d) = reduced_costs(&std, &st, &lu, &c0);
    let mut x = st.x.clone();
    x.truncate(ns);
    return Some(Outcome { res: SimplexResult { status: Status::Optimal, x: Some(x) }, opt: Some((st.basis, st.x, y, d, lu)) });
    }
    None
}
