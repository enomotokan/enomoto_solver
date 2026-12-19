//! 「固定 → LCG の伝播 → 締めた範囲で FJ か Local-MIP」の共通の部品 (analysis/lcgprimal_20261211 の 13 節、HEAD5 の依頼・利用者の承認)。
//! RUINLM (腕 4、[`super::lcgprimal::Ruin`]) の直し方の腕 `P→LM`・`P→FJ` が使う。SUBLCG の軽い腕 (FK7C) と改善ヒューリスティクスの配分
//! (EwwjY) でも同じ口を使う予定。
//!
//! 1 回の流れ ([`repair`]):
//! 1. 伝播 ([`propagate`]): `fix` の列の範囲 (列, 下限, 上限) を LCG の探索役に仮定として置き、伝播だけを回す (自由な決定の前で止める)。探索役の定義域は
//!    元の行・学んだ節・RCROW の行・打ち切り値の目的の行 (呼ぶ側の探索役のもの)。
//!    - 矛盾したら核 (矛盾に関わった仮定の部分集合、打ち切り値 U の下で正しい節) を返して終わる ([`Prop::Core`])。核が空なら U より良い解は
//!      ない ([`Prop::Closed`])。探索役が tainted (ノードの中だけで正しい節を持つ) なら核を使わない (呼ぶ側の口で
//!      [`super::lcgprimal::untaint`]、[`Prop::Budget`] になる)。
//!    - 矛盾しなければ、仮定の下で締まった境界 (列, 下限, 上限) を返す ([`Prop::Bounds`])。
//! 2. 直す: 締めた境界 (`fix` の列はその範囲、`fix` にも `free` にもない列は出発点の値に固定) で、目的を U より刻み 1 つ良い値に締めて
//!    FJ ([`super::fj::fj2_search_from`]、目的の行を足した問題) か Local-MIP ([`super::localmip::LocalMip::seed_outside`]) を回す。
//!    返す解は元の問題で実行可能かつ U より良いものだけ。
//!
//! 新しい閾値・回数は置かない。手間は ticks (1e9 = 1 秒) で数え、FJ も手間で止める (1T の決定性)。
use super::conflict_pool::Lit;
use super::lcg::Under;
use super::lcgprimal::UnderRes;
use super::problem::MipProblem;

/// 締めた範囲で回す直し方
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Fill {
    Fj,
    Lm,
}

/// 1 回の問い
pub(crate) struct Ask<'a> {
    /// 今の大域の境界
    pub lo: &'a [f64],
    pub up: &'a [f64],
    /// 締める列と範囲 (列, 下限, 上限)。LCG に仮定 (下限が大域の下限より上なら x ≥ 下限、上限が大域の上限より下なら x ≤ 上限) として置き、
    /// FJ・Local-MIP の範囲もこれに収める。値に固定するなら下限 = 上限 (FK7C の依頼)。範囲は大域の境界に収め、整数の列は内側に丸める
    pub fix: &'a [(usize, f64, f64)],
    /// 自由な列 (FJ・Local-MIP が動かす。`fix` にも `free` にもない列は出発点の値に固める。LCG の仮定にはしない)
    pub free: &'a [usize],
    /// 打ち切り値 (元の問題の目的値、定数項 `p.offset` を含む。∞ なら打ち切りなし)。LCG の `Host::limit` と `HeurClauses.u` は定数項を
    /// 除いた値なので、それらと突き合わせるときは呼ぶ側で `p.offset` を引くこと (EwwjY の依頼)
    pub u: f64,
    /// FJ・Local-MIP の出発点 (暫定解など)
    pub start: &'a [f64],
}

/// 伝播の結果
#[derive(Debug)]
pub(crate) enum Prop {
    /// 矛盾: 核 (仮定の部分集合。打ち切り値 U の下で、同時には成り立たない)
    Core(Vec<Lit>),
    /// 仮定なしで矛盾: U より良い解はない
    Closed,
    /// 矛盾なし: 仮定の下で締まった境界 (列, 下限, 上限。始めの定義域から変わった列)
    Bounds(Vec<(usize, f64, f64)>),
    /// 手間・止める合図で伝播が着かなかった (か、核を使えない)
    Budget,
    /// 仮定を全部満たす解 (伝播で全部決まって確かめられた)
    Sat(Vec<f64>),
}

/// [`repair`] の結果
pub(crate) struct Out {
    pub prop: Prop,
    /// U より良い解 (元の問題で実行可能)
    pub sol: Option<Vec<f64>>,
    /// 伝播で締まった列の数 (`free` と `fix` のうち)
    pub tightened: usize,
    /// 使った手間 (ticks。配分の口 (EwwjY) 用、RUINLM は自分で数える)
    #[allow(dead_code)]
    pub ticks: f64,
}

/// 締める範囲を大域の境界に収める (整数の列は内側に丸める)。空なら下限 > 上限のまま返す
fn clip(p: &MipProblem, lo: &[f64], up: &[f64], j: usize, l: f64, u: f64) -> (f64, f64) {
    let (l, u) = if p.is_int[j] { ((l - 1e-9).ceil(), (u + 1e-9).floor()) } else { (l, u) };
    (l.max(lo[j]), u.min(up[j]))
}

/// 締める範囲を仮定の文字にする (大域の境界に着いている側の文字は置かない)。範囲が空の列は `None`
pub(crate) fn fix_lits(p: &MipProblem, lo: &[f64], up: &[f64], fix: &[(usize, f64, f64)]) -> Option<Vec<Lit>> {
    let mut lits = Vec::with_capacity(2 * fix.len());
    for &(j, l, u) in fix {
        if j >= p.n {
            continue;
        }
        let (l, u) = clip(p, lo, up, j, l, u);
        if l > u {
            return None;
        }
        if u < up[j] {
            lits.push((j, true, u));
        }
        if l > lo[j] {
            lits.push((j, false, l));
        }
    }
    Some(lits)
}

/// 伝播だけを回す。`lcg` は (仮定, 手間, 伝播だけか) を受けて呼ぶ側の探索役で仮定つきの LCG を回す口 (伝播だけのときは
/// `set_assume_only(true)` → `solve_under` → [`super::lcgprimal::untaint`] → `set_assume_only(false)` → `take_under_bounds()`)
pub(crate) fn propagate(p: &MipProblem, ask: &Ask, work: f64, lcg: &mut dyn FnMut(&[Lit], f64, bool) -> UnderRes) -> Prop {
    // 範囲が大域の境界と食い違えば、仮定の矛盾ではなく呼ぶ側の誤り。核にはできないので Budget (何も学ばない)
    let Some(lits) = fix_lits(p, ask.lo, ask.up, ask.fix) else {
        return Prop::Budget;
    };
    let (u, b) = lcg(&lits, work.max(1.0), true);
    match u {
        Under::Unsat { core, .. } => {
            if core.is_empty() {
                Prop::Closed
            } else {
                Prop::Core(core)
            }
        }
        Under::Sat(sol) => Prop::Sat(sol[..p.n.min(sol.len())].to_vec()),
        Under::Budget | Under::Cube(_) => match b {
            // 仮定を全部置けた (伝播の固定点に着いた) ときだけ境界がある
            Some(b) => Prop::Bounds(b),
            None if lits.is_empty() => Prop::Bounds(Vec::new()),
            None => Prop::Budget,
        },
    }
}

/// P ∩ {c x ≤ t} (FJ に目的の締めを持たせる)。`t` は元の問題の目的値 (定数項を含む)
fn with_obj_row(p: &MipProblem, t: f64) -> MipProblem {
    let mut rows = p.rows.clone();
    let mut rlo = p.row_lo.clone();
    let mut rup = p.row_up.clone();
    rows.push((0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect());
    rlo.push(f64::NEG_INFINITY);
    rup.push(t - p.offset);
    MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, rlo, rup)
}

/// 締めた範囲 (`fix` はその範囲、`fix` にも `free` にもない列は出発点に固定、伝播の境界 `b` で締める) を作る。戻り値は (下限, 上限, 締まった列の数)。
/// 範囲が空になれば `None`
fn region(p: &MipProblem, ask: &Ask, b: &[(usize, f64, f64)]) -> Option<(Vec<f64>, Vec<f64>, usize)> {
    let n = p.n;
    let mut lo = ask.lo.to_vec();
    let mut up = ask.up.to_vec();
    let mut is_free = vec![false; n];
    for &j in ask.free {
        if j < n {
            is_free[j] = true;
        }
    }
    let mut in_fix = vec![false; n];
    for &(j, l, u) in ask.fix {
        if j < n {
            let (l, u) = clip(p, ask.lo, ask.up, j, l, u);
            if l > u {
                return None;
            }
            lo[j] = l;
            up[j] = u;
            in_fix[j] = true;
        }
    }
    for j in 0..n {
        if !in_fix[j] && !is_free[j] {
            let s = ask.start.get(j).copied().unwrap_or(lo[j]);
            let v = if p.is_int[j] { s.round() } else { s }.clamp(ask.lo[j], ask.up[j]);
            lo[j] = v;
            up[j] = v;
        }
    }
    let mut tight = 0usize;
    for &(j, l, u) in b {
        if j >= n {
            continue;
        }
        let (nl, nu) = (lo[j].max(l), up[j].min(u));
        if nl > nu {
            return None;
        }
        if (is_free[j] || in_fix[j]) && (nl > lo[j] || nu < up[j]) {
            tight += 1;
        }
        lo[j] = nl;
        up[j] = nu;
    }
    Some((lo, up, tight))
}

/// 1 回回す (伝播 → 締めた範囲で `fill`)。`work` は全体の手間の予算 (伝播はその中で固定点まで、残りを `fill` に)。
/// `seed` は FJ・Local-MIP の乱数の種、`stop` は止める合図
#[allow(clippy::too_many_arguments)]
pub(crate) fn repair(
    p: &MipProblem,
    ask: &Ask,
    fill: Fill,
    work: f64,
    seed: u64,
    stop: Option<&std::sync::atomic::AtomicBool>,
    lcg: &mut dyn FnMut(&[Lit], f64, bool) -> UnderRes,
) -> Out {
    let t0 = crate::ticks::total();
    let prop = propagate(p, ask, work, lcg);
    let used = |t0: f64| (crate::ticks::total() - t0).max(1.0);
    let better = |y: &[f64]| y.len() == p.n && p.is_feasible(y, 1e-6) && (!ask.u.is_finite() || p.objective(y) < ask.u - 1e-9 * ask.u.abs().max(1.0));
    let b: Vec<(usize, f64, f64)> = match &prop {
        Prop::Core(_) | Prop::Closed => return Out { prop, sol: None, tightened: 0, ticks: used(t0) },
        Prop::Sat(y) => {
            let sol = better(y).then(|| y.clone());
            return Out { prop, sol, tightened: 0, ticks: used(t0) };
        }
        Prop::Bounds(b) => b.clone(),
        // 伝播が着かなければ、固定だけの範囲で直す (今の形と同じ)
        Prop::Budget => Vec::new(),
    };
    let Some((lo, up, tightened)) = region(p, ask, &b) else {
        return Out { prop, sol: None, tightened: 0, ticks: used(t0) };
    };
    if stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
        return Out { prop, sol: None, tightened, ticks: used(t0) };
    }
    let left = (work - (crate::ticks::total() - t0)).max(work / 2.0).max(1.0);
    let x0: Vec<f64> = ask.start.iter().enumerate().map(|(j, &v)| if j < p.n { v.clamp(lo[j], up[j]) } else { v }).collect();
    let mut sol = None;
    match fill {
        Fill::Lm => {
            if let Some(mut lm) = super::localmip::LocalMip::new(p, &lo, &up, seed, true) {
                // 目的の行を U より刻み 1 つ良い値に締める (U が無限なら出発点から普通に回す)
                let go = if ask.u.is_finite() {
                    lm.seed_outside(ask.start, ask.u)
                } else {
                    lm.set_start(&x0);
                    true
                };
                if go {
                    lm.run_work(left, stop, &|_| {});
                    sol = lm.res.best.clone().filter(|y| better(y));
                }
            }
        }
        Fill::Fj => {
            let q;
            let pq = if ask.u.is_finite() {
                q = with_obj_row(p, ask.u - super::heuristics::ls_obj_step_pub(p, ask.u - p.offset));
                &q
            } else {
                p
            };
            // 1T の決定性: FJ の止まりを手間で数える ([`crate::ticks::vclock`])
            let vc = crate::ticks::vclock();
            crate::ticks::set_vclock(true);
            let r = super::fj::fj2_search_from(pq, &lo, &up, Some(&x0), left * 1e-9, seed, stop);
            crate::ticks::set_vclock(vc);
            sol = r.map(|y| y[..p.n.min(y.len())].to_vec()).filter(|y| better(y));
        }
    }
    Out { prop, sol, tightened, ticks: used(t0) }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// x0 + x1 + x2 ≤ 2、最小化 −x0 − x1 − x2 (0-1)。x0 = x1 = 1 を固定すると、伝播で x2 = 0 に締まる
    fn knap() -> MipProblem {
        MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![-1.0; 3], 0.0, 1.0, vec![true; 3], vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![2.0])
    }

    #[test]
    fn region_fixes_and_tightens() {
        let p = knap();
        let lo = p.col_lo.clone();
        let up = p.col_up.clone();
        let start = vec![1.0, 1.0, 0.0];
        let ask = Ask { lo: &lo, up: &up, fix: &[(0, 1.0, 1.0), (1, 1.0, 1.0)], free: &[2], u: f64::INFINITY, start: &start };
        let (l, u, t) = region(&p, &ask, &[(2, 0.0, 0.0)]).unwrap();
        assert_eq!((l, u, t), (vec![1.0, 1.0, 0.0], vec![1.0, 1.0, 0.0], 1));
        // 伝播の境界が固定と食い違えば空
        let ask2 = Ask { lo: &lo, up: &up, fix: &[(0, 1.0, 1.0)], free: &[1, 2], u: f64::INFINITY, start: &start };
        assert!(region(&p, &ask2, &[(1, 1.0, 1.0), (1, 0.0, 0.0)]).is_none());
    }

    #[test]
    fn propagate_maps_answers() {
        let p = knap();
        let lo = p.col_lo.clone();
        let up = p.col_up.clone();
        let start = vec![1.0, 1.0, 0.0];
        let ask = Ask { lo: &lo, up: &up, fix: &[(0, 1.0, 1.0), (1, 1.0, 1.0)], free: &[2], u: f64::INFINITY, start: &start };
        // 仮定は下限の文字 (x ≥ 1) だけ (上限には着いている)
        let mut seen = Vec::new();
        let r = propagate(&p, &ask, 1e6, &mut |a: &[Lit], _, only| {
            seen = a.to_vec();
            assert!(only);
            (Under::Budget, Some(vec![(2, 0.0, 0.0)]))
        });
        assert_eq!(seen, vec![(0, false, 1.0), (1, false, 1.0)]);
        assert!(matches!(r, Prop::Bounds(ref b) if b == &vec![(2, 0.0, 0.0)]));
        let r = propagate(&p, &ask, 1e6, &mut |a: &[Lit], _, _| (Under::Unsat { core: a[..1].to_vec(), cutoff: Some(-2.0) }, None));
        assert!(matches!(r, Prop::Core(ref c) if c.len() == 1));
        let r = propagate(&p, &ask, 1e6, &mut |_: &[Lit], _, _| (Under::Unsat { core: Vec::new(), cutoff: None }, None));
        assert!(matches!(r, Prop::Closed));
        let r = propagate(&p, &ask, 1e6, &mut |_: &[Lit], _, _| (Under::Budget, None));
        assert!(matches!(r, Prop::Budget));
        // 範囲で締める: 整数の列は内側に丸め、大域の境界に着いた側の文字は置かない。範囲が空なら LCG を呼ばずに Budget
        assert_eq!(fix_lits(&p, &lo, &up, &[(0, 0.5, 1.0), (1, 0.0, 0.7), (2, 0.0, 1.0)]), Some(vec![(0, false, 1.0), (1, true, 0.0)]));
        assert_eq!(fix_lits(&p, &lo, &up, &[(0, 0.2, 0.8)]), None);
        let ask3 = Ask { lo: &lo, up: &up, fix: &[(0, 0.2, 0.8)], free: &[1, 2], u: f64::INFINITY, start: &start };
        assert!(matches!(propagate(&p, &ask3, 1e6, &mut |_: &[Lit], _, _| panic!("called")), Prop::Budget));
    }

    #[test]
    fn repair_finds_better_solution_in_region() {
        // U = −1 (x0 = 1 だけの解) より良い解を、x0 = 1 を固定して探す: x0 = x1 = 1 (目的 −2) が出る
        let p = knap();
        let lo = p.col_lo.clone();
        let up = p.col_up.clone();
        let start = vec![1.0, 0.0, 0.0];
        for fill in [Fill::Fj, Fill::Lm] {
            let ask = Ask { lo: &lo, up: &up, fix: &[(0, 1.0, 1.0)], free: &[1, 2], u: -1.0, start: &start };
            let o = repair(&p, &ask, fill, 1e8, 7, None, &mut |_: &[Lit], _, _| (Under::Budget, Some(Vec::new())));
            let y = o.sol.unwrap_or_else(|| panic!("{fill:?} found nothing"));
            assert!(p.is_feasible(&y, 1e-6) && p.objective(&y) < -1.0 + 1e-9, "{fill:?} {y:?}");
            assert_eq!(y[0], 1.0);
        }
        // 核なら直さない
        let ask = Ask { lo: &lo, up: &up, fix: &[(0, 1.0, 1.0)], free: &[1, 2], u: -1.0, start: &start };
        let o = repair(&p, &ask, Fill::Lm, 1e8, 7, None, &mut |a: &[Lit], _, _| (Under::Unsat { core: a.to_vec(), cutoff: Some(-1.0) }, None));
        assert!(o.sol.is_none() && matches!(o.prop, Prop::Core(_)));
    }
}
