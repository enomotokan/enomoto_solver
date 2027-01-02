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
//! `r`: 前処理の終わりでなく、最初の根の LP の直後 (カットの前) に回す ([`Solver::zerocol_root`])。`m` は、根の LP の前や直後で終わる問題 (ns1116954 は 3 秒 → 19 秒)
//! と、根の LP が予算を越えて既定なら ACFIX を省く問題に、払わなくてよい内点法を払わせていた。`r` は根の LP が予算内のときだけ回し、固定があって得なら再スタートする。
//!
//! `s` (`r` と組にする、README の 14 節): `r` の回す条件と作り直しの判断を、既存の見積もりに替える。(1) 固定は根の LP の直後に当て、作り直しは既存の判定
//! ([`Solver::rr2_value`]、残りの手間 w × 縮み s と手間 C の比べ) に任せる。C には縮んだ後の大きさ 1 − s を掛ける (`ENOMOTO_MIP_RR2COST=s` の形。ここで固定した根だけ)。
//! 根で見送って木に入ったら、木で使った手間で決める (`ENOMOTO_MIP_TREERENT` の判定 [`Solver::tree_rent_due`]、ここで固定した最初の根だけ)。
//! (2)(3) 内点法は「今も境界に寄り続けている列の割合 × w」が残りの内点法の手間の見込みを下回ったら、始めの反復も含めてそこで止める ([`Hug`])。止める前に、もう証明できた列の割合も見て、止めるときは証明できた分を当てる。止めた根では ACFIX を既定どおり回す
//!
//! 値の文字: `1` は `am`。`a` 内点法 1 回の双対で証明。`m` ACFIX の条件と予算で回し、根の ACFIX の代わりにする。`t` 1 行の記録をいつも出す。`k` 反復ごとに固定できる数を記録。`e` (`s` と組、試験用) 見切らずに終わりまで回す。`x` 記録の後にプロセスを終える (数えるだけ)

use super::problem::MipProblem;
use super::solver::Solver;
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

/// 双対 `y` の証明 (-L, d)。`repair` (`s`): 境界が無限の側をわずかに向いた列のせいで下界が -∞ なら、その列が触れる行の `y` を 0 にして計算し直す
/// ([`Lp::acdual_repair`]。余裕は変えない)
fn prove(lp: &Lp, y: &[f64], repair: bool) -> Option<(f64, Vec<f64>)> {
    let r = lp.acdual_of(y).map(|(l, d)| (-l, d));
    if !repair || r.as_ref().is_some_and(|r| r.0.is_finite()) {
        return r;
    }
    let neg: Vec<f64> = y.iter().map(|v| -v).collect();
    [y, &neg[..]].into_iter().filter_map(|y| lp.acdual_repair(y)).filter_map(|(y, ..)| lp.acdual_of(&y)).map(|(l, d)| (-l, d)).filter(|r| r.0.is_finite()).min_by(|a, b| a.0.total_cmp(&b.0))
}

fn count(p: &MipProblem, g: f64, d: &[f64]) -> usize {
    let mut c = 0;
    each_tight(p, g, d, |_, _, _| c += 1);
    c
}

/// 内点法の反復の間に、境界に寄り続けている列の割合を数える。いつも境界にある列は、距離が双対より速く縮む (費用 0 の中心路では、寄る側の距離は 0 へ、
/// 双対は正の値へ行く)。前の反復との比どうしの比べなので、列の縮尺にもしきい値にもよらない (Tapia の指標)。
#[derive(Default)]
struct Hug {
    prev: [Vec<(f64, f64)>; 2],
    mark: Vec<bool>,
    last: Option<f64>,
}

impl Hug {
    /// 有限の境界がある列のうち、どちらかの側に寄り続けている列の割合。最初の反復は比べる相手がないので 1
    fn share(&mut self, v: &crate::interior_point::boxed::IterView) -> f64 {
        // 内点法が動かなかった反復 (終わりの判定・やり直しの前に同じ点で呼ばれる) は比がどれも 1 で、何も語らない。前の割合を保つ
        if let Some(l) = self.last {
            if self.prev.iter().zip(&v.sides).all(|(pv, s)| pv.len() == s.0.len() && pv.iter().enumerate().all(|(k, &(s0, z0))| s0 == s.1[k] && z0 == s.2[k])) {
                return l;
            }
        }
        let n = v.sides.iter().flat_map(|s| s.0.iter()).max().map_or(0, |&j| j + 1);
        self.mark.clear();
        self.mark.resize(n, false);
        let mut first = true;
        for (pv, &(idx, s, z)) in self.prev.iter_mut().zip(&v.sides) {
            if pv.len() == idx.len() && !idx.is_empty() {
                first = false;
                for (k, &j) in idx.iter().enumerate() {
                    let (s0, z0) = pv[k];
                    if s[k] * z0 < z[k] * s0 {
                        self.mark[j] = true;
                    }
                }
            }
            pv.clear();
            pv.extend(s.iter().copied().zip(z.iter().copied()));
        }
        if first {
            self.last = Some(1.0);
            return 1.0;
        }
        let hug = self.mark.iter().filter(|&&b| b).count();
        for s in &v.sides {
            for &j in s.0 {
                self.mark[j] = true;
            }
        }
        let share = hug as f64 / self.mark.iter().filter(|&&b| b).count().max(1) as f64;
        self.last = Some(share);
        share
    }
}

/// 前処理の終わりの問題 `q` の締め。`worth` (`s`): 列が全部消えたときに浮く手間の見込み [秒] (残りの手間 w)。見合わなくなったら内点法を止め、`ran` を立てない。戻り値は (列, 上限を締めるか, 新しい境界) の並び
fn find(q: &MipProblem, m: &str, params: &super::solver::MipParams, ran: &mut Option<u32>, worth: Option<f64>) -> Vec<(usize, bool, f64)> {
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
        *ran = Some(0);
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
    let mut hug = Hug::default();
    let mut gave_up: Option<(usize, f64, f64, Option<(f64, Vec<f64>)>)> = None;
    let mut last_y: Vec<f64> = Vec::new();
    let mut first: Option<(Instant, f64)> = None;
    let ip = {
        let mut obs = |it: usize, y: &[f64], v: &crate::interior_point::boxed::IterView| -> bool {
            if k {
                let (g, c) = prove(&lp, y, worth.is_some()).map_or((f64::NAN, 0), |(g, d)| (g, count(q, g, &d)));
                traj.push(format!("{it}:{c}:{g:.2e}:{:.2}", t0.elapsed().as_secs_f64()));
            }
            stopped = cap.is_some_and(|c| crate::ticks::alt_clock() - ic0 > c);
            if let Some(w) = worth {
                last_y.clear();
                last_y.extend_from_slice(y);
                let (now, wk) = (Instant::now(), crate::ticks::alt_clock());
                let (t1, w1) = *first.get_or_insert((now, wk));
                // 残りの手間: 見込みの残りか、見込みを越えたらこれまでと同じだけ。壁時計で数えるときは、ここまでの秒 ÷ 手間で秒に直す
                let spent = wk - w1;
                let rem = (v.est_work - spent).max(spent);
                let rate = if super::solver::rr2_det() || spent <= 0.0 { 1e-9 } else { (now - t1).as_secs_f64() / spent };
                let mut sh = hug.share(v);
                // 止める前に、もう証明できた列の割合を見る (終わりの近くで歩幅が小さい反復では、寄り続ける向きの割合は当てにならない)
                let mut got = None;
                if sh * w < rem * rate {
                    got = prove(&lp, y, true).map(|(g, d)| (count(q, g, &d), g, d)).filter(|g| g.0 > 0);
                    sh = sh.max(got.as_ref().map_or(0.0, |g| g.0 as f64 / nfree as f64));
                }
                if k {
                    traj.push(format!("hug {sh:.3} rem {:.3}", rem * rate));
                }
                if sh * w < rem * rate {
                    gave_up = Some((it, sh, rem * rate, got.map(|(_, g, d)| (g, d))));
                    return true;
                }
            }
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
    if let Some((it, sh, rem, got)) = gave_up {
        let mut out = Vec::new();
        if let Some((g, d)) = &got {
            each_tight(q, *g, d, |j, up, v| out.push((j, up, v)));
        }
        *ran = None;
        if verbose || m.contains('t') {
            eprintln!("MIP: ZEROCOL: s: given up at iteration {it} ({} columns proved): share still at a bound {sh:.3} x work left {:.3}s < interior point work left {rem:.3}s ({:.3}s spent){}{}", out.len(), worth.unwrap_or(f64::NAN), t0.elapsed().as_secs_f64(), if traj.is_empty() { "" } else { " k: " }, traj.join(" "));
        }
        return out;
    }
    let mut out = Vec::new();
    let mut gap = f64::NAN;
    let solved = ip.is_some();
    let cert = match ip.as_ref().and_then(|ip| ip.acdual.as_ref()) {
        Some((l, d)) if l.is_finite() || last_y.is_empty() => Some((-l, d.clone())),
        _ if !solved || last_y.is_empty() => None,
        _ => prove(&lp, &last_y, true),
    };
    let repaired = cert.is_some() && ip.as_ref().and_then(|ip| ip.acdual.as_ref()).is_none_or(|a| !a.0.is_finite());
    if let Some((g, d)) = &cert {
        gap = *g;
        each_tight(q, *g, d, |j, up, v| out.push((j, up, v)));
    }
    if verbose || m.contains('t') {
        // 内点が 1e-6 以内で境界に寄っている列 (証明の前の候補) も数える
        let cand = ip.as_ref().map_or(0, |ip| (0..q.n).filter(|&j| q.is_int[j] && q.col_lo[j] < q.col_up[j] && (ip.x[j] - q.col_lo[j] < 1e-6 || q.col_up[j] - ip.x[j] < 1e-6)).count());
        let nfix = out.iter().filter(|&&(j, up, v)| if up { v <= q.col_lo[j] } else { v >= q.col_up[j] }).count();
        eprintln!(
            "MIP: ZEROCOL: rows {} free integer columns {nfree} nonzeros {}: zero-cost IPM solved {solved}{}{}, -L {gap:.3e}, candidates {cand}, fixed {nfix}, tightened {}, {:.3}s (work {:.3e}, presolve work so far {pre:.3e}, equality rows {}, with zero rhs and mixed signs {})",
            q.m, q.nnz, if stopped { " (stopped at the work budget)" } else { "" }, if repaired { " (dual repaired)" } else { "" }, out.len() - nfix, t0.elapsed().as_secs_f64(), work,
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
pub(super) fn after_presolve(p: &MipProblem, r: Option<Presolved>, params: &super::solver::MipParams, ran: &mut Option<u32>) -> Option<Presolved> {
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
    let f = find(q, m, params, ran, None);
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

impl<L: super::lp_api::MipLp> Solver<'_, L> {
    /// `r`: 根の LP の直後。回す条件は ACFIX (丸めの内点法) と同じで、根の LP が予算 (全体の割合) 以内のときだけ。証明できた締めを大域の境界に当て、
    /// 再スタートが得なら `true`: (消えた整数列の割合) × 残り時間 が、やり直しの手間 (ここまでの時間 = 前処理と根の LP) を越えるとき。
    /// 得でなければ締めは残してそのまま続け、根の終わりの ACFIX は省く
    pub(super) fn zerocol_root(&mut self) -> bool {
        let p = self.p;
        let budget = if self.params.frac_tl().is_finite() { tunable!("ENOMOTO_T_MIP_IPM_TIME_FRAC", 0.05, f64) * self.params.frac_tl() } else { 10.0 };
        let det = super::solver::det1t('i');
        let lp_secs = if det { self.root_lp_ticks * 1e-9 } else { self.root_lp_secs };
        if lp_secs > budget {
            if self.params.verbose {
                eprintln!("MIP: ZEROCOL: r: skipped (root LP {lp_secs:.2}s > budget {budget:.2}s)");
            }
            return false;
        }
        let mut ran = None;
        let n0 = self.newly_fixed_ints();
        let mode = mode().unwrap_or("amr");
        let s_on = mode.contains('s');
        let worth = s_on.then(|| if mode.contains('e') { f64::INFINITY } else { self.rr2_next_work() });
        if worth.is_some_and(|w| w <= 0.0) {
            return false;
        }
        let f = find(p, mode, &self.params, &mut ran, worth);
        self.params.zerocol_ran = ran;
        for (j, up, v) in f {
            let (lo, hi) = (self.dom.global_lo[j], self.dom.global_up[j]);
            if up && v < hi {
                self.tighten_global_here(j, true, v.max(lo));
            } else if !up && v > lo {
                self.tighten_global_here(j, false, v.min(hi));
            }
        }
        let newly = self.newly_fixed_ints() - n0;
        let free = p.nint.saturating_sub(self.root_fixed0).max(1);
        if s_on {
            if newly == 0 {
                return false;
            }
            // 1 = この根で固定した印 ([`Solver::rr2_value`] が C に縮みを掛ける) と、次の根の ACFIX も省くこと
            self.params.zerocol_ran = Some(1);
            return self.rr2_heur_e_ok("ZEROCOL");
        }
        let (left, spent) = (self.secs_left(), if det { crate::ticks::total() * 1e-9 } else { self.start.elapsed().as_secs_f64() });
        let go = newly > 0 && newly as f64 / free as f64 * left > spent;
        if self.params.verbose && newly > 0 {
            eprintln!("MIP: ZEROCOL: r: {newly} of {free} free integer columns fixed after the root LP; share x time left ({left:.1}s) vs time so far {spent:.2}s -> restart {go}");
        }
        go
    }
}
