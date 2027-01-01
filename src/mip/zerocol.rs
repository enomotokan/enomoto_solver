//! 試作 `ENOMOTO_MIP_ZEROCOL` (既定は切、analysis/zerocol_20270101): LP の実行可能領域でいつも境界に張り付く整数列を前処理で固定し、前処理をもう一巡する。
//!
//! 証明は `ENOMOTO_MIP_HO4_ACFIX` の `d` ([`super::solver::Solver`] の `acfix_dual`) と同じ: 費用 0 の LP の任意の双対 `y` に対し、`d = -A^T y`、
//! `L(y)` = 費用 0 の Lagrange の下界とすると、実行可能な点は `Σ_j |d_j| × (x_j の、d_j の符号に合う境界からの距離) <= -L(y)` を満たす (各項は 0 以上)。
//! よって整数列は境界から `floor(-L / |d_j|)` までしか離れられない。打ち切り値も暫定解も使わないので、実行可能な整数解を 1 つも失わない。
//! `y` は内点法の近似でよく、`L`・`d` は行列から計算し直し、受け取りの許容 (1e-6) と丸めの分を引く ([`crate::simplex::mip_lp::TwoStageLp::acdual_of`])。
//! 違いは場所: ACFIX は根のカットの後 (固定しても、根の段の手間と再スタートの見込みに縛られる)、こちらは前処理の終わりで、縮んだ問題から根を始める。
//!
//! 根の終わりの ACFIX は同じ列をほぼ同じ本数だけ消す (README の 8 節) ので、`m` では内点法を足さずに前へ移す: 回す条件 (両側とも無限の自由な列がない)・
//! 予算 (全体の `ENOMOTO_T_MIP_IPM_TIME_FRAC`、1 スレッドは手間でも数える) は ACFIX のものを使い、回したら最初の根の ACFIX を省く。
//!
//! 値の文字: `1` は `am`。`a` 内点法 1 回の双対で証明。`m` ACFIX の条件と予算で回し、根の ACFIX の代わりにする。`t` 1 行の記録をいつも出す。`k` 反復ごとに固定できる数を記録。`x` 記録の後にプロセスを終える (数えるだけ)

use super::problem::MipProblem;
use super::Presolved;
use std::time::{Duration, Instant};

pub(super) fn mode() -> Option<&'static str> {
    match env_str!("ENOMOTO_MIP_ZEROCOL") {
        None | Some("0") | Some("off") => None,
        Some("1") => Some("am"),
        Some(v) => Some(v),
    }
}

type Lp = crate::simplex::mip_lp::TwoStageLp;

/// 証明 `(-L, d)` から締まる境界: (列, 上限を締めるか, 新しい境界) を `f` に渡す。`p` の境界は LP の境界と同じであること
fn each_tight(p: &MipProblem, g: f64, d: &[f64], mut f: impl FnMut(usize, bool, f64)) {
    if !(g.is_finite() && g >= 0.0) {
        return;
    }
    for j in 0..p.n {
        let (lo, up) = (p.col_lo[j], p.col_up[j]);
        if !p.is_int[j] || lo >= up {
            continue;
        }
        // 整数の幅: |d_j| (x_j - 境界) <= g。丸めの余裕 1e-9 (相対) を足す (ACFIX と同じ)
        let w = || (g / d[j].abs() * (1.0 + 1e-9) + 1e-9).floor();
        if d[j] > 0.0 && lo.is_finite() {
            let v = lo + w();
            if v < up {
                f(j, true, v);
            }
        } else if d[j] < 0.0 && up.is_finite() {
            let v = up - w();
            if v > lo {
                f(j, false, v);
            }
        }
    }
}

fn count(p: &MipProblem, g: f64, d: &[f64]) -> usize {
    let mut c = 0;
    each_tight(p, g, d, |_, _, _| c += 1);
    c
}

/// 前処理の終わりの問題 `q` の締め。戻り値は (列, 上限を締めるか, 新しい境界) の並び
fn find(q: &MipProblem, m: &str, params: &super::solver::MipParams, ran: &mut bool) -> Vec<(usize, bool, f64)> {
    let verbose = params.verbose;
    let t0 = Instant::now();
    let nfree = (0..q.n).filter(|&j| q.is_int[j] && q.col_lo[j] < q.col_up[j]).count();
    if nfree == 0 || q.m == 0 {
        return Vec::new();
    }
    // `m`: ACFIX と同じ条件。両側とも無限の自由な列は被約費用がちょうど 0 でないと証明の下界が -∞ になる
    if m.contains('m') {
        if super::heur_ipm::acfix_has_free_column(q) {
            if verbose {
                eprintln!("MIP: ZEROCOL: skipped (a column is free on both sides even with the derived bounds)");
            }
            return Vec::new();
        }
        *ran = true;
    }
    let Some(_mg) = crate::memguard::acquire(crate::memguard::Kind::Ipm, crate::memguard::est_ipm(q.m, q.n, q.nnz)) else {
        return Vec::new();
    };
    let deadline = super::presolve_deadline().unwrap_or_else(|| Instant::now() + Duration::from_secs(1 << 30));
    // `m`: 予算は ACFIX と同じ (全体の割合。時間制限がなければ 10 秒)
    let budget = m.contains('m').then(|| if params.frac_tl().is_finite() { tunable!("ENOMOTO_T_MIP_IPM_TIME_FRAC", 0.05, f64) * params.frac_tl() } else { 10.0 });
    let deadline = budget.map_or(deadline, |b| deadline.min(t0 + Duration::from_secs_f64(b)));
    let lp = Lp::new_arc(&q.col_lo, &q.col_up, &q.cost, q.rows.arc(), &q.row_lo, &q.row_up);
    let pre = crate::ticks::total();
    let ic0 = crate::ticks::alt_clock();
    // 予算の手間は [`crate::ticks::alt_clock`] (1 ≒ 1 ns に合わせた決定的な時計) で反復ごとに見る。ACFIX の数え方 (`ipm_add`) は実際の 5 倍ほどに
    // 数え、satellites2-40 (5 秒) を双対が固定を示す前に止めていた (README の 9 節)
    let cap = budget.filter(|_| super::solver::det1t('i')).map(|b| b * 1e9);
    let mut traj: Vec<String> = Vec::new();
    let k = m.contains('k');
    let mut stopped = false;
    let ip = {
        let mut obs = |it: usize, y: &[f64]| -> bool {
            if k {
                let (g, c) = lp.acdual_of(y).map_or((f64::NAN, 0), |(l, d)| (-l, count(q, -l, &d)));
                traj.push(format!("{it}:{c}:{g:.2e}:{:.2}", t0.elapsed().as_secs_f64()));
            }
            stopped = cap.is_some_and(|c| crate::ticks::alt_clock() - ic0 > c);
            stopped
        };
        crate::interior_point::boxed::with_iter_observer(&mut obs, || lp.interior_point(true, false, deadline))
    };
    let work = crate::ticks::alt_clock() - ic0;
    if budget.is_some() {
        // 内点法の手間をスレッドの手間の合計に足す (後の見積もり・予算の割合が狂わないように。合計にもう入っている分は除く)
        let wk = (work - (crate::ticks::total() - pre)).max(0.0);
        crate::ticks::add(crate::ticks::HEUR, (wk / crate::ticks::weight(crate::ticks::HEUR)) as u64);
    }
    let mut out = Vec::new();
    let mut gap = f64::NAN;
    let solved = ip.is_some();
    if let Some((l, d)) = ip.as_ref().and_then(|ip| ip.acdual.as_ref()) {
        gap = -l;
        each_tight(q, -l, d, |j, up, v| out.push((j, up, v)));
    }
    if verbose || m.contains('t') {
        // 内点が 1e-6 以内で境界に寄っている列 (証明の前の候補) も数える
        let cand = ip.as_ref().map_or(0, |ip| (0..q.n).filter(|&j| q.is_int[j] && q.col_lo[j] < q.col_up[j] && (ip.x[j] - q.col_lo[j] < 1e-6 || q.col_up[j] - ip.x[j] < 1e-6)).count());
        let nfix = out.iter().filter(|&&(j, up, v)| if up { v <= q.col_lo[j] } else { v >= q.col_up[j] }).count();
        eprintln!(
            "MIP: ZEROCOL: rows {} free integer columns {nfree} nonzeros {}: zero-cost IPM solved {solved}{}, -L {gap:.3e}, candidates {cand}, fixed {nfix}, tightened {}, {:.3}s (work {:.3e}, presolve work so far {pre:.3e}, equality rows {}, with zero rhs and mixed signs {})",
            q.m, q.nnz, if stopped { " (stopped at the work budget)" } else { "" }, out.len() - nfix, t0.elapsed().as_secs_f64(), work,
            (0..q.m).filter(|&i| q.row_lo[i] == q.row_up[i]).count(),
            (0..q.m).filter(|&i| q.row_lo[i] == 0.0 && q.row_up[i] == 0.0 && q.rows[i].iter().any(|&(_, a)| a > 0.0) && q.rows[i].iter().any(|&(_, a)| a < 0.0)).count()
        );
        if !traj.is_empty() {
            eprintln!("MIP: ZEROCOL: k: iteration:count:-L:seconds {}", traj.join(" "));
        }
    }
    out
}

/// 前処理の結果 `r` (前処理が何も減らさなければ `None`、問題は `p`) に当てる。固定があれば、境界を締めた問題に前処理をもう一巡かけ、後処理を並べる
pub(super) fn after_presolve(p: &MipProblem, r: Option<Presolved>, params: &super::solver::MipParams, ran: &mut bool) -> Option<Presolved> {
    let verbose = params.verbose;
    let Some(m) = mode() else { return r };
    if super::presolve_stop() {
        return r;
    }
    let q = match &r {
        Some(Presolved::Infeasible) => return r,
        // 列の尺度つき (整数最適化では使わない) なら触らない
        Some(Presolved::Reduced { scaling, .. }) if scaling.d.iter().any(|&d| d != 1.0) => return r,
        Some(Presolved::Reduced { prob, .. }) => prob,
        None => p,
    };
    let f = find(q, m, params, ran);
    if m.contains('x') {
        std::process::exit(0);
    }
    if f.is_empty() {
        return r;
    }
    let (mut q, mut postsolve, scaling) = match r {
        Some(Presolved::Reduced { prob, postsolve, scaling }) => (prob, postsolve, scaling),
        _ => (p.clone(), Vec::new(), crate::presolve::scaling::Scaling { d: vec![1.0; p.n], e_a: Vec::new(), e_g: Vec::new() }),
    };
    for &(j, up, v) in &f {
        if up { q.col_up[j] = v } else { q.col_lo[j] = v }
    }
    let t0 = Instant::now();
    let (m0, z0) = (q.m, q.nnz);
    match super::presolve_mip_depth(&q, verbose, false, None, 1) {
        Some(Presolved::Infeasible) => Some(Presolved::Infeasible),
        Some(Presolved::Reduced { prob, postsolve: post2, scaling: sc2 }) if sc2.d.iter().all(|&d| d == 1.0) => {
            if verbose {
                eprintln!("MIP: ZEROCOL: presolved again: rows {m0} -> {}, nonzeros {z0} -> {} ({:.3}s)", prob.m, prob.nnz, t0.elapsed().as_secs_f64());
            }
            postsolve.extend(post2);
            Some(Presolved::Reduced { prob, postsolve, scaling })
        }
        _ => Some(Presolved::Reduced { prob: q, postsolve, scaling }),
    }
}
