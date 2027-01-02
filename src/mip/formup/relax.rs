//! 手 `c`: 芯の緩和と、1 度だけの埋め直し (仕様と証明は analysis/formup_a_20270102 の 8.2 節、記録は analysis/formsrc_20270102)。
//!
//! 費用 0 の整数列 S と、S の出る行 H を外した小さい問題 (芯) を MIP として解く。芯は元の問題の緩和なので、芯の下界は元の下界。
//! 芯の解の整数列だけを固定した元の問題 (S と連続列は自由) を 1 度だけ解き、芯の下界と同じ値の解が出れば最適。出なければ何も残さずに元の道へ戻る
//! (良い解は開始解として渡す)。
//!
//! 当てるのは、外しても根の LP の値が変わらない問題だけ: 芯の LP の基底に H の行を戻し、双対単体法の目的が芯の値を越えたら止める
//! (値が下がる芯の整数最適値は、ほとんどの問題で元の根の LP より低く、下界として役に立たなかった)。
use super::super::lp::{LpStatus, SolveLimits};
use super::super::problem::MipProblem;
use super::super::solver::{self, MipParams, MipResult, MipStatus};
use std::cell::Cell;
use crate::presolve::rowerr;
use crate::ticks;

/// 芯: 残す列
struct Core {
    q: MipProblem,
    cols: Vec<usize>,
    /// 桁落ちした行の誤差の表 (芯の列の番号に付け替えたもの)
    err: Option<crate::fixhash::HashMap<u64, f64>>,
}

/// 芯を作る。外す列・行がない、残る整数列がない、残る行に費用のある列が出ない時は `None`
fn core(p: &MipProblem) -> Option<Core> {
    let out = |j: usize| p.is_int[j] && p.cost[j] == 0.0 && p.col_lo[j] < p.col_up[j];
    let keep_row: Vec<bool> = p.rows.iter().map(|r| !r.is_empty() && !r.iter().any(|t| out(t.0))).collect();
    let cols: Vec<usize> = (0..p.n).filter(|&j| !out(j)).collect();
    let priced = (0..p.m).any(|i| keep_row[i] && p.rows[i].iter().any(|t| p.cost[t.0] != 0.0 && p.col_lo[t.0] < p.col_up[t.0]));
    if cols.len() == p.n || !priced || !cols.iter().any(|&j| p.is_int[j] && p.col_lo[j] < p.col_up[j]) {
        return None;
    }
    let mut at = vec![usize::MAX; p.n];
    cols.iter().enumerate().for_each(|(k, &j)| at[j] = k);
    let of = |v: &[f64]| cols.iter().map(|&j| v[j]).collect::<Vec<f64>>();
    let rows: Vec<usize> = (0..p.m).filter(|&i| keep_row[i]).collect();
    let sub: Vec<Vec<(usize, f64)>> = rows.iter().map(|&i| p.rows[i].iter().map(|&(j, a)| (at[j], a)).collect()).collect();
    let (mut lo, mut up): (Vec<f64>, Vec<f64>) = rows.iter().map(|&i| (p.row_lo[i], p.row_up[i])).unzip();
    let err = if rowerr::any() {
        let e: Vec<f64> = rows.iter().map(|&i| rowerr::logic(&p.rows[i])).collect();
        rowerr::renumbered(&sub, &e, &mut lo, &mut up, &of(&p.col_lo), &of(&p.col_up))
    } else {
        None
    };
    let q = MipProblem::from_rows(
        of(&p.col_lo), of(&p.col_up), of(&p.cost), p.offset, p.sense_sign,
        cols.iter().map(|&j| p.is_int[j]).collect(),
        sub, lo, up,
    );
    Some(Core { q, cols, err })
}

/// 外しても根の LP の値が変わらないか。自明な下限 (境界だけの最小) と同じ値なら、芯は何も言わないので偽
fn same_lp(p: &MipProblem, end: Option<std::time::Instant>) -> Option<f64> {
    let out = |j: usize| p.is_int[j] && p.cost[j] == 0.0 && p.col_lo[j] < p.col_up[j];
    let (h, k): (Vec<usize>, Vec<usize>) = (0..p.m).filter(|&i| !p.rows[i].is_empty()).partition(|&i| p.rows[i].iter().any(|t| out(t.0)));
    let of = |r: &[usize], v: &[f64]| r.iter().map(|&i| v[i]).collect::<Vec<f64>>();
    let rows: Vec<_> = k.iter().map(|&i| p.rows[i].clone()).collect();
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &rows, &of(&k, &p.row_lo), &of(&k, &p.row_up));
    if lp.solve(&SolveLimits { deadline: end, ..Default::default() }) != LpStatus::Optimal {
        return None;
    }
    let z = lp.objective();
    // 停滞の線 (相対 1e-4) より小さい差は同じとみる (前処理の締めで、元の LP だけがわずかに上がることがある)
    let m = (z + p.offset).abs();
    let tol = (1e-4 * m).max(1e-9 * m.max(1.0));
    let free: f64 = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (p.cost[j] * p.col_lo[j]).min(p.cost[j] * p.col_up[j])).sum();
    if z <= free + tol {
        return None;
    }
    lp.add_rows(&h.iter().map(|&i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect::<Vec<_>>());
    let st = lp.solve(&SolveLimits { deadline: end, cutoff: z + tol, ..Default::default() });
    (st == LpStatus::Optimal && lp.objective() <= z + tol).then_some(z + p.offset)
}

/// 芯の求解の手間の枠: 仕込んだ時の期限、今の枠の始まりと終わり、始まりの時の下界、次に見る手間
#[derive(Clone, Copy)]
struct Span {
    base: f64,
    /// 芯の求解の始まり
    t0: f64,
    from: f64,
    to: f64,
    lb: f64,
    next: f64,
    /// 延ばした回数
    k: usize,
}

thread_local! {
    static SPAN: Cell<Option<Span>> = const { Cell::new(None) };
}

/// 芯の求解の中で、枠を見直す時か (枠の半分を使ってから)
pub(crate) fn due() -> bool {
    SPAN.with(|s| s.get()).is_some_and(|s| ticks::total() >= s.next)
}

/// 枠の始まりから上がった下界が残りの隙間 `ub − lb` 以上なら、同じ速さで、枠の始まりから使った手間の中で閉じる。その時は、残りの枠を
/// 「芯の始めから使った手間と同じだけ」に延ばし、次は延ばした所から測り直す。延ばすたびに隙間が半分以下にならないといけないので、
/// 見込みのない問題で使うのは初めの枠まで
pub(crate) fn extend(lb: f64, ub: f64, nodes: u64) {
    let (Some(s), t) = (SPAN.with(|s| s.get()), ticks::total()) else { return };
    let used = t - s.from;
    let go = ub.is_finite() && lb - s.lb >= ub - lb;
    let n = if go {
        let to = s.to.max(t + (t - s.t0));
        // 期限を直接上げると、中の手続きが積んだ期限を戻す時に元へ戻るので、仕込んだ時の期限の値で見分けて延ばす
        ticks::extend_at(s.base, f64::INFINITY, to);
        Span { from: t, to, lb, next: t + 0.5 * (to - t), k: s.k + 1, ..s }
    } else {
        // 見直しの手間を抑えるため、残りの枠を細かく割った間隔で見る
        Span { next: t + (s.to - s.from) / 64.0, ..s }
    };
    SPAN.with(|c| c.set(Some(n)));
    if go && env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP: FORMUP c: core bound {:.6e} -> {lb:.6e} (incumbent {ub:.6e}, nodes {nodes}) in {used:.3e}: limit raised to {:.3e}", s.lb, n.to);
    }
}

/// 芯を解いている求解の番号に立てる印
static ASIDE: crate::solve_id::PerSolve<bool> = crate::solve_id::PerSolve::new();

/// このスレッドが芯の求解で働いているか (値は元の問題の値ではないので、暫定解・下界の記録から外す)
pub(crate) fn aside() -> bool {
    super::has('c') && ASIDE.get() == Some(true)
}

/// 前処理の後の問題 `p` を芯から解く。最適と示せた時だけ結果を返す
pub(crate) fn try_solve(p: &MipProblem, params: &MipParams) -> Option<MipResult> {
    if !super::has('c') {
        return None;
    }
    let (t0, tk0, snap) = (std::time::Instant::now(), ticks::total(), ticks::snap());
    let c = core(p)?;
    let end = match (params.deadline_from(t0), crate::cancel::deadline()) {
        (Some(a), Some(b)) => Some(a.min(b)),
        (a, b) => a.or(b),
    };
    // 手間の上限: ここまでの仕事の手間 (ほかのスレッドも同じだけ働いたとみる) の、芯が小さくなった分 (元の非零 ÷ 芯の非零 − 1) の倍。
    // 芯が元とほとんど同じ大きさなら 0 に近い (試験用 `ENOMOTO_T_FORMUP_CORE_CAP` はその倍率)。芯の LP・芯の求解を合わせてこの中で行い、埋め直しは芯に使った手間まで
    let cap = tk0 * params.threads as f64 * (p.nnz as f64 / c.q.nnz.max(1) as f64 - 1.0) * tunable!("ENOMOTO_T_FORMUP_CORE_CAP", 1.0, f64);
    let Some(z) = ticks::with_budget(cap, || same_lp(p, end)) else {
        if params.verbose {
            eprintln!("MIP: FORMUP c: the core LP is weaker or too slow (columns {} -> {}, rows {} -> {}, {:.3}s)", p.n, c.q.n, p.m, c.q.m, t0.elapsed().as_secs_f64());
        }
        ticks::restore(&snap);
        return None;
    };
    let tk1 = ticks::total();
    // 外側の前処理の持ち物を消さないよう、別のスレッドと求解の番号で解く。その間は、裏で回っている探索 (FJ・Local-MIP) を休ませて CPU を借りる
    super::super::prechain::lend(params.threads);
    let (r, w, f) = super::super::compsplit::apart(|| {
        ASIDE.update(|_| true);
        super::super::heuristics::SUBMIP_DEPTH.with(|d| d.set(1));
        // 芯は外側と同じ形で (サブ MIP の形は、証明の前に打ち切る)、埋め直しはサブ MIP の形で解く
        let run = |q: &MipProblem, cap: f64, full: bool| {
            let left = end.map_or(f64::INFINITY, |e| e.saturating_duration_since(std::time::Instant::now()).as_secs_f64());
            let pr = if full {
                MipParams { time_limit: left, tl_base: left, restarts: 0, cutoff: f64::INFINITY, chain_id: 0, sub_outer: true, verbose: false, ..*params }
            } else {
                MipParams { rel_gap: params.rel_gap, abs_gap: params.abs_gap, ..MipParams::submip_base(left, u64::MAX, params.seed) }
            };
            let _e = full.then(|| rowerr::Carried::enter(c.err.clone()));
            let t = ticks::total();
            let r = ticks::with_budget(cap, || {
                let to = ticks::deadline();
                SPAN.with(|s| s.set((full && to.is_finite()).then_some(Span { base: to, t0: t, from: t, to, lb: z, next: t + 0.5 * (to - t), k: 0 })));
                super::super::solve_problem(q, pr, true)
            });
            let k = SPAN.with(|s| s.take()).map_or(0, |s| s.k);
            if k > 0 {
                ticks::clear_extend();
            }
            (r, ticks::total() - t)
        };
        let (r, w) = run(&c.q, cap - (tk1 - tk0), true);
        // 芯が解き切れなかった時は、埋めても最適と示せないので埋めない
        let f = r.x.as_ref().filter(|_| r.status == MipStatus::Optimal).map(|y| {
            let mut q = p.clone();
            for (&j, v) in c.cols.iter().zip(y).filter(|t| p.is_int[*t.0]) {
                (q.col_lo[j], q.col_up[j]) = (v.round(), v.round());
            }
            run(&q, w, false)
        });
        (r, w, f)
    });
    super::super::prechain::unlend();
    let x = f.as_ref().and_then(|f| f.0.x.as_ref()).filter(|x| p.is_feasible(x, 1e-6));
    let u = x.map_or(f64::INFINITY, |x| p.objective(x));
    let done = u.is_finite() && u - r.best_bound <= super::super::proof_tol((params.abs_gap, params.rel_gap), u);
    if params.verbose {
        eprintln!(
            "MIP: FORMUP c: core columns {} -> {}, rows {} -> {}, nonzeros {} -> {}: {:?} bound {:.10e} (LP {z:.10e}), nodes {}, fill {:?} objective {u:.10e}, {} (work before {tk0:.3e}, LPs {:.3e}, cap {cap:.3e}, core {w:.3e}, fill {:.3e}, {:.3}s)",
            p.n, c.q.n, p.m, c.q.m, p.nnz, c.q.nnz, r.status, r.best_bound, r.nodes, f.as_ref().map(|f| f.0.status), if done { "optimal" } else { "back" }, tk1 - tk0, f.as_ref().map_or(0.0, |f| f.1), t0.elapsed().as_secs_f64()
        );
    }
    let Some(x) = x.cloned() else {
        // 何も得ていなければ、手間の数えも戻す (元の道の道筋を変えない)
        ticks::restore(&snap);
        return None;
    };
    if done {
        super::super::record_incumbent(u);
        super::super::record_root_bound(r.best_bound);
        let f = f.unwrap().0;
        return Some(MipResult { status: MipStatus::Optimal, x: Some(x), objective: Some(u), best_bound: r.best_bound.min(u), nodes: r.nodes + f.nodes, lp_iterations: r.lp_iterations + f.lp_iterations });
    }
    solver::START_SOL.with(|s| {
        let mut s = s.borrow_mut();
        if s.as_ref().is_none_or(|y| y.len() != p.n || p.objective(y) > u) {
            *s = Some(x);
        }
    });
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 乱数の小問題 (費用 0 の 0-1 列を混ぜる) で、芯の下界が最適値を越えないこと、「最適」と言った時の値が本当の最適値であることを見る
    #[test]
    fn core_bounds_and_optimal_answers_are_right() {
        let mut s = 9u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut cores, mut same) = (0, 0);
        for it in 0..400 {
            let n = 6 + rnd(5) as usize;
            let cost: Vec<f64> = (0..n).map(|_| if rnd(3) == 0 { 0.0 } else { rnd(9) as f64 - 6.0 }).collect();
            let rows: Vec<Vec<(usize, f64)>> = (0..3 + rnd(4)).map(|_| (0..n).filter_map(|j| (rnd(3) == 0).then(|| (j, 1.0 + rnd(4) as f64 - 5.0 * f64::from(u8::from(rnd(5) == 0))))).collect::<Vec<_>>()).filter(|r| !r.is_empty()).collect();
            let up: Vec<f64> = rows.iter().map(|_| rnd(6) as f64).collect();
            let m = rows.len();
            let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, vec![f64::NEG_INFINITY; m], up);
            let best = |p: &MipProblem| (0..1u32 << p.n).map(|c| (0..p.n).map(|j| (c >> j & 1) as f64).collect::<Vec<f64>>()).filter(|x| p.is_feasible(x, 1e-9)).map(|x| p.objective(&x)).fold(f64::INFINITY, f64::min);
            let Some(c) = core(&p) else { continue };
            cores += 1;
            let (zp, zc) = (best(&p), best(&c.q));
            assert!(zc <= zp + 1e-9, "{it}: {zc} {zp}");
            if let Some(z) = same_lp(&p, None) {
                same += 1;
                assert!(z <= zc + 1e-6, "{it}: {z} {zc}");
            }
        }
        assert!(cores > 150 && same > 20, "{cores} {same}");
    }
}
