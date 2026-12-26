//! 診断 `ENOMOTO_MIP_IMPCUT_DIAG` (既定は切、analysis/impcut_20261226、利用者の承認 2026-12-26): 根のカットのループが終わった所で、LCG の探索役に
//! 「場合 c かつ y ≤ l − 1」を仮定させて含意「c → y ≥ l_c」を作り、場合をまとめた行 y ≥ Σ_c l_c [c] が LP の解をどれだけ切るかを測る。
//! 測った後は木に入らずに終わる。
//!
//! - 場合の組: 0-1 の行 Σ x_i = 1 (等式) と Σ x_i ≤ 1 (「どれも 0」を場合に足す)、分数の 0-1 列 1 本の {x = 1, x = 0}。どの整数解でも
//!   ちょうど 1 つの場合が成り立つので、まとめた行は整数解を失わない。
//! - y: 目的の列 z (z ≥ c x の行を足した写しの上で作る。刻みがあれば刻みで割って整数列にする) と、伝播で動いた列。上側 (y ≤ …) も同じ。
//! - 文字: `p` 伝播だけ、`l` 伝播と LCG、`s` 強分枝の子の LP の値 (z だけ)。並べれば場合ごとに良い方をとる。`u` 打ち切り値を使う
//!   (付けなければ使わず、問題のどの解でも成り立つ含意だけ)。`z` y を目的だけにする。`v` 1 本ずつ出す。
//! - `d` LCG に、今の LP と強分枝の子の LP の双対から作った行 c x ≥ K + Σ d_j x_j を渡す (`s` と一緒に使う)。LCG は LP の下界を自分では
//!   持たないので、目的についての含意はこの行がないと伝播だけでは示せない。
//!   `r` その行を今の LP の 1 本だけにする。`e` LCG を効いた所だけに絞る: 場合ごとに最初の問いが示せなければ掘らず、LCG を使ったラウンドの
//!   「伸び ÷ 手間」がそれまでの平均を下回ったら、以後は LCG を使わない (強分枝の子の値だけで続ける)。
//! - 含意は問題 (前処理の後) の境界と行だけから作る。木の固定・根の被約費用の固定は使わない。`s` だけは今の LP (その固定を含む) を使う。
use super::conflict_pool::Lit;
use super::fjlcg::PLcg;
use super::lcg::Under;
use super::problem::MipProblem;
use super::solver::Solver;
use crate::fixhash::{HashMap, HashSet};
use super::lp::{LpStatus, SolveLimits};
use super::lp_api::MipLp;
use std::time::{Duration, Instant};

/// 診断の文字
pub(crate) fn diag() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_IMPCUT_DIAG").filter(|v| *v != "0" && *v != "off")
}
/// 試作 `ENOMOTO_MIP_IMPCUT` (既定は切): 根のカットのループの後で同じ行を作り、カットとして残して木へ進む。`1` は `ps`
pub(crate) fn live() -> Option<&'static str> {
    let on = env_def!("ENOMOTO_MIP_IMPCUT", "0").is_some_and(|v| v != "0" && v != "off");
    if on { env_str!("ENOMOTO_MIP_IMPCUT").map(|v| if v == "1" { "ps" } else { v }) } else { None }
}
fn val() -> Option<&'static str> {
    diag().or_else(live)
}
fn has(c: char) -> bool {
    val().is_some_and(|v| v.contains(c))
}

/// 場合: 0-1 列 `j` が 1 (`true`) か 0、`None` は組のどれも 0
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
enum Case {
    Lit(usize, bool),
    NoneOf(usize),
}

/// 場合の組 (どの整数解でもちょうど 1 つが成り立つ)
struct Group {
    cases: Vec<Case>,
    w: Vec<f64>,
}

/// 場合の下の伝播の結果: 成り立たない (`None`) か、締まった列の境界
type Bd = Option<HashMap<usize, (f64, f64)>>;

#[derive(Default)]
struct Stat {
    prop: u64,
    dead: u64,
    unsat: u64,
    sat: u64,
    budget: u64,
    sb: u64,
    tk_p: f64,
    tk_l: f64,
    tk_s: f64,
}

/// 目的の列 z (番号 n) と行 c x / 刻み ≤ z を足した写し。返すのは (写し, 刻み)
fn with_z(p: &MipProblem, step: Option<f64>, u: f64, extra: &[(Vec<(usize, f64)>, f64)]) -> (MipProblem, f64, bool) {
    let s = step.unwrap_or(1.0);
    let mut row: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j] / s)).collect();
    let (mut lo, mut up) = (0.0, 0.0);
    for &(j, a) in &row {
        let (l, u) = if a > 0.0 { (a * p.col_lo[j], a * p.col_up[j]) } else { (a * p.col_up[j], a * p.col_lo[j]) };
        lo += l;
        up += u;
    }
    row.push((p.n, -1.0));
    let mut col_lo = p.col_lo.clone();
    let mut col_up = p.col_up.clone();
    let mut cost = p.cost.clone();
    let mut is_int = p.is_int.clone();
    let int = step.is_some();
    // 境界は外側へ
    col_lo.push(if int { (lo - 1e-6 * (1.0 + lo.abs())).floor() } else { lo - 1e-6 * (1.0 + lo.abs()) });
    col_up.push(if int { (up + 1e-6 * (1.0 + up.abs())).ceil() } else { up + 1e-6 * (1.0 + up.abs()) });
    // 打ち切り値を使うなら z ≤ u (z = c x と取れるので、u 以下の解を失わない)
    if u.is_finite() {
        let z = u / s + 1e-6 * (1.0 + (u / s).abs());
        let k = col_up.len() - 1;
        col_up[k] = col_up[k].min(if int { z.floor() } else { z });
    }
    cost.push(0.0);
    is_int.push(int);
    let mut rows: Vec<Vec<(usize, f64)>> = p.rows.iter().cloned().collect();
    rows.push(row);
    let (mut rl, mut ru) = (p.row_lo.clone(), p.row_up.clone());
    rl.push(f64::NEG_INFINITY);
    ru.push(0.0);
    // 双対から作った行 c x − Σ d_j x_j ≥ K を z で書く (c x ≤ s z なので s z − Σ d_j x_j ≥ K も正しい)
    for (d, k) in extra {
        let mut w: Vec<(usize, f64)> = d.iter().map(|&(j, a)| (j, -a)).collect();
        w.push((p.n, s));
        rows.push(w);
        rl.push(*k);
        ru.push(f64::INFINITY);
    }
    let mut q = MipProblem::from_rows(col_lo, col_up, cost, p.offset, p.sense_sign, is_int, rows, rl, ru);
    q.conflict_edges = p.conflict_edges.clone();
    q.implied_bounds = p.implied_bounds.clone();
    (q, s, int)
}

/// LP の双対から作る行 c x − Σ d_j x_j ≥ K の (d, K)。K = Σ (c_j − d_j) x*_j (行の側の値の和)。K は外側へ少し緩める
fn dual_row(p: &MipProblem, d: &[f64], x: &[f64]) -> (Vec<(usize, f64)>, f64) {
    let (mut k, mut big) = (0.0, 0.0f64);
    for j in 0..p.n {
        let a = (p.cost[j] - d[j]) * x[j];
        k += a;
        big = big.max(a.abs());
    }
    ((0..p.n).filter(|&j| d[j].abs() > 1e-9).map(|j| (j, d[j])).collect(), k - 1e-7 * (1.0 + big.max(k.abs())))
}

impl<L: MipLp> Solver<'_, L> {
    /// `live` = (カットのループに入る前の LP の値, その時の手間の時計): 行をカットとして残す。`None` なら診断。
    /// 止め方 (`live`): 全部の手間は根のカットのループに使った分まで。1 ラウンドの「伸び ÷ 手間」が、カットのループの始めから今までの
    /// 平均の「伸び ÷ 手間」を下回ったら終える (`x`: これを見ずに手間の上限まで回す、確かめ用)
    pub(super) fn impcut_run(&mut self, live: Option<(f64, f64)>) {
        let say = live.is_none() || self.params.verbose;
        let p = self.p;
        let n = p.n;
        let t_all = Instant::now();
        let tk_all = crate::ticks::total();
        let (arm_p, arm_l, arm_s, only_z) = (has('p') || has('l'), has('l'), has('s'), has('z'));
        let use_u = has('u');
        let qwork = tunable!("ENOMOTO_T_MIP_IMPCUT_Q", 0.02, f64) * 1e9;
        let round_diag = tunable!("ENOMOTO_T_MIP_IMPCUT_ROUND", 5.0, f64) * 1e9;
        let cap = live.map_or(f64::INFINITY, |(_, tk0)| tk_all - tk0);
        let max_rounds = tunable!("ENOMOTO_T_MIP_IMPCUT_ROUNDS", 20, usize);
        let max_rows = tunable!("ENOMOTO_T_MIP_IMPCUT_ROWS", 300, usize);
        let t_end = self.deadline.unwrap_or_else(|| Instant::now() + Duration::from_secs(3600));
        let u = if use_u { self.incumbent.as_ref().map_or(f64::INFINITY, |(z, _)| *z) } else { f64::INFINITY };
        let z0 = self.lp.objective();
        let off = p.offset;
        let step0 = self.obj_step.or_else(|| p.objective_step()).filter(|s| *s > 0.0);
        let (mut q, step, z_int) = with_z(p, step0, u - off, &[]);
        // `d`: 今の LP と強分枝の子の LP の双対から作った行 (場合ごとに 1 本)
        let arm_d = has('d');
        let mut drow: HashMap<Case, (Vec<(usize, f64)>, f64)> = HashMap::default();
        if say {
            eprintln!("IMPCUT: start obj {:.10e} incumbent {:?} n {n} step {step} z_int {z_int} arms {:?} cutoff {u:.6e}", z0 + off, self.incumbent.as_ref().map(|(z, _)| *z), val());
        }
        let mut d0 = super::domain::Domain::new(&q);
        if !d0.propagate(&q) {
            eprintln!("IMPCUT: infeasible at the root");
            return;
        }
        let (glo, gup) = (d0.lo.clone(), d0.up.clone());
        let Some(mut eng) = PLcg::new(&q, &q.col_lo, &q.col_up, self.params.seed ^ 0x51) else { return };
        // 場合の組になる行
        let is_bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
        let groups_rows: Vec<(usize, bool)> = (0..p.m)
            .filter_map(|i| {
                let r = &p.rows[i];
                let a = r.first()?.1;
                if a == 0.0 || r.len() < 2 || r.iter().any(|&(j, b)| b != a || !is_bin(j)) {
                    return None;
                }
                let (lo, up) = if a > 0.0 { (p.row_lo[i] / a, p.row_up[i] / a) } else { (p.row_up[i] / a, p.row_lo[i] / a) };
                (up < 1.5 && up > 0.5).then_some((i, lo > 0.5))
            })
            .collect();
        let mut memo: HashMap<Case, Bd> = HashMap::default();
        // LCG で上げた下限・上限: (場合, 列, 上側か) → 値。`fail` は試して示せなかった値
        let mut got: HashMap<(Case, usize, bool), f64> = HashMap::default();
        let mut fail: HashMap<(Case, usize, bool), f64> = HashMap::default();
        let mut sbv: HashMap<Case, f64> = HashMap::default();
        let mut st = Stat::default();
        let mut seen_rows: HashSet<u64> = HashSet::default();
        let mut quiet = 0;
        // `e`: LCG をまだ使うか
        let mut lcg_on = true;
        let mut tot_rows = 0usize;
        for round in 0..max_rounds {
            if Instant::now() >= t_end {
                break;
            }
            let tk_round = crate::ticks::total();
            // このラウンドの各段 (伝播・強分枝の子・LCG) の手間の上限: 残りの半分
            let round_tk = if live.is_some() { 0.5 * (cap - (tk_round - tk_all)) } else { round_diag };
            if round_tk <= 0.0 {
                break;
            }
            let x = self.lp.col_values();
            let zlp = self.lp.objective() / step;
            // LP の下界はどの場合でも成り立つ (今の LP が打ち切り値に頼る固定を含めば、その範囲で。診断なので印は付けない)
            let zbase = if z_int { (zlp - 1e-6 * (1.0 + zlp.abs())).ceil() } else { zlp - 1e-9 * (1.0 + zlp.abs()) };
            // 目的は、刻みの切り上げだけで届く値 (zbase) より上がる分だけを切れたと数える (切り上げはどの腕でもただで得られる)
            let val_of = |j: usize| -> f64 { if j == n { zlp.max(zbase) } else { x[j] } };
            let mut groups: Vec<Group> = Vec::new();
            for &(i, eq) in &groups_rows {
                let r = &p.rows[i];
                let s: f64 = r.iter().map(|&(j, _)| x[j]).sum();
                if r.iter().filter(|&&(j, _)| x[j] > 1e-6 && x[j] < 1.0 - 1e-6).count() < 2 {
                    continue;
                }
                let mut cases: Vec<Case> = r.iter().filter(|&&(j, _)| gup[j] > 0.5).map(|&(j, _)| Case::Lit(j, true)).collect();
                let mut w: Vec<f64> = cases.iter().map(|c| if let Case::Lit(j, _) = c { x[*j].max(0.0) } else { 0.0 }).collect();
                if !eq {
                    cases.push(Case::NoneOf(i));
                    w.push(f64::max(1.0 - s, 0.0));
                }
                groups.push(Group { cases, w });
            }
            let n_clq = groups.len();
            for j in (0..n).filter(|&j| is_bin(j) && x[j] > 1e-6 && x[j] < 1.0 - 1e-6) {
                groups.push(Group { cases: vec![Case::Lit(j, true), Case::Lit(j, false)], w: vec![x[j], 1.0 - x[j]] });
            }
            let score = |g: &Group| g.w.iter().map(|&w| w * (1.0 - w)).sum::<f64>();
            groups.sort_by(|a, b| score(b).total_cmp(&score(a)));
            let assum = |c: Case| -> Vec<Lit> {
                match c {
                    Case::Lit(j, true) => vec![(j, false, 1.0)],
                    Case::Lit(j, false) => vec![(j, true, 0.0)],
                    Case::NoneOf(i) => p.rows[i].iter().filter(|&&(j, _)| gup[j] > 0.5).map(|&(j, _)| (j, true, 0.0)).collect(),
                }
            };
            // 1. 伝播 (場合ごとに 1 回だけ)
            let t0 = crate::ticks::total();
            let mut n_done = groups.len();
            if arm_p {
                for (gi, g) in groups.iter().enumerate() {
                    if crate::ticks::total() - t0 > round_tk || Instant::now() >= t_end {
                        n_done = gi;
                        break;
                    }
                    for &c in &g.cases {
                        if memo.contains_key(&c) {
                            continue;
                        }
                        st.prop += 1;
                        let (r, b) = eng.under(&q, &assum(c), 1e9, true, u, t_end, None);
                        let v: Bd = match r {
                            Under::Unsat { .. } => {
                                st.dead += 1;
                                None
                            }
                            _ => Some(b.unwrap_or_default().into_iter().map(|(j, l, h)| (j, (l, h))).collect()),
                        };
                        memo.insert(c, v);
                    }
                }
            }
            st.tk_p += crate::ticks::total() - t0;
            // 場合 c の下の y の値 (上側なら上限)。None なら場合が成り立たない
            let bound = |memo: &HashMap<Case, Bd>, got: &HashMap<(Case, usize, bool), f64>, sbv: &HashMap<Case, f64>, c: Case, y: usize, up: bool, prop_only: bool| -> Option<f64> {
                let mut v = if up { gup[y] } else { glo[y] };
                if y == n && !up {
                    v = v.max(zbase);
                }
                match memo.get(&c) {
                    Some(None) => return None,
                    Some(Some(m)) => {
                        if let Some(&(l, h)) = m.get(&y) {
                            v = if up { v.min(h) } else { v.max(l) };
                        }
                    }
                    None => {}
                }
                if !prop_only {
                    if let Some(&g) = got.get(&(c, y, up)) {
                        v = if up { v.min(g) } else { v.max(g) };
                    }
                    if y == n && !up {
                        if let Some(&g) = sbv.get(&c) {
                            v = v.max(g);
                        }
                    }
                }
                Some(v)
            };
            // まとめた行の違反 (正なら切れる)
            let viol = |memo: &HashMap<Case, Bd>, got: &HashMap<(Case, usize, bool), f64>, sbv: &HashMap<Case, f64>, g: &Group, y: usize, up: bool, po: bool| -> f64 {
                let mut a = 0.0;
                for (&c, &w) in g.cases.iter().zip(&g.w) {
                    match bound(memo, got, sbv, c, y, up, po) {
                        Some(v) if v.is_finite() => a += v * w,
                        // 成り立たない場合に重みがある: 列を固定する方が強い。ここでは y の今の値として数える
                        None => a += val_of(y) * w,
                        _ => return f64::NEG_INFINITY,
                    }
                }
                if up { val_of(y) - a } else { a - val_of(y) }
            };
            let scale = |y: usize| -> f64 {
                let r = gup[y] - glo[y];
                if y == n || !r.is_finite() { f64::max(1e-2 * val_of(y).abs(), 1.0) } else { r.max(1e-9) }
            };
            // 2. 強分枝の子
            let t0 = crate::ticks::total();
            if arm_s {
                let s0 = self.lp.save_state();
                for g in groups.iter() {
                    if crate::ticks::total() - t0 > round_tk || Instant::now() >= t_end {
                        break;
                    }
                    for (&c, &w) in g.cases.iter().zip(&g.w) {
                        if w <= 1e-6 || sbv.contains_key(&c) {
                            continue;
                        }
                        let ls = assum(c);
                        let old: Vec<(usize, f64, f64)> = ls.iter().map(|&(j, _, _)| (j, self.lp.col_bounds(j).0, self.lp.col_bounds(j).1)).collect();
                        for &(j, isup, v) in &ls {
                            let (l, h) = self.lp.col_bounds(j);
                            if isup { self.lp.set_col_bounds(j, l.min(v), v) } else { self.lp.set_col_bounds(j, v, h.max(v)) }
                        }
                        let r = {
                            let _b = crate::ticks::budget_guard(self.root_lp_ticks.max(1e8));
                            self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() })
                        };
                        st.sb += 1;
                        let v = match r {
                            LpStatus::Optimal => {
                                if arm_d && !has('r') {
                                    drow.insert(c, dual_row(p, &self.lp.reduced_costs(), &self.lp.col_values()));
                                }
                                let o = self.lp.objective() / step;
                                if z_int { (o - 1e-6 * (1.0 + o.abs())).ceil() } else { o - 1e-6 * (1.0 + o.abs()) }
                            }
                            LpStatus::Infeasible => {
                                memo.insert(c, None);
                                f64::NEG_INFINITY
                            }
                            _ => f64::NEG_INFINITY,
                        };
                        sbv.insert(c, v);
                        for &(j, l, h) in &old {
                            self.lp.set_col_bounds(j, l, h);
                        }
                        self.lp.restore_state(&s0);
                    }
                }
                self.lp.restore_state(&s0);
                self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            }
            st.tk_s += crate::ticks::total() - t0;
            if arm_d && lcg_on {
                let mut ex: Vec<(Case, (Vec<(usize, f64)>, f64))> = drow.iter().map(|(c, r)| (*c, r.clone())).collect();
                ex.sort_by_key(|(c, _)| match *c { Case::Lit(j, b) => (j, b as usize), Case::NoneOf(i) => (n + i, 0) });
                let mut ex: Vec<(Vec<(usize, f64)>, f64)> = ex.into_iter().map(|e| e.1).collect();
                ex.push(dual_row(p, &self.lp.reduced_costs(), &self.lp.col_values()));
                if let Some((_, xi)) = self.incumbent.as_ref() {
                    let cx: f64 = (0..n).map(|j| p.cost[j] * xi[j]).sum();
                    let bad = ex.iter().filter(|(d, k)| cx - d.iter().map(|&(j, a)| a * xi[j]).sum::<f64>() < k - 1e-5 * (1.0 + k.abs())).count();
                    if bad > 0 {
                        eprintln!("IMPCUT: ERROR the incumbent violates {bad} dual rows of {}", ex.len());
                    }
                }
                q = with_z(p, step0, u - off, &ex).0;
                match PLcg::new(&q, &q.col_lo, &q.col_up, self.params.seed ^ 0x51) {
                    Some(e) => eng = e,
                    None => {
                        eprintln!("IMPCUT: the dual rows closed the problem in round {round} (cutoff {u:.6e})");
                        break;
                    }
                }
                fail.clear();
            }
            // 3. (組, y, 側) の候補
            let mut cand: Vec<(f64, usize, usize, bool)> = Vec::new();
            for (gi, g) in groups.iter().enumerate().take(if arm_p { n_done } else { groups.len() }) {
                let mut ys: Vec<usize> = Vec::new();
                if arm_p && !only_z {
                    let mut cnt: HashMap<usize, f64> = HashMap::default();
                    for (c, &w) in g.cases.iter().zip(&g.w) {
                        if let Some(Some(m)) = memo.get(c) {
                            for &y in m.keys() {
                                *cnt.entry(y).or_default() += w;
                            }
                        }
                    }
                    ys = cnt.into_iter().filter(|&(y, w)| w > 1e-6 && y < n && !g.cases.iter().any(|c| matches!(c, Case::Lit(j, _) if *j == y))).map(|(y, _)| y).collect();
                    ys.sort_unstable();
                }
                for y in ys {
                    for up in [false, true] {
                        let v = viol(&memo, &got, &sbv, g, y, up, false);
                        if v.is_finite() {
                            cand.push((v / scale(y), gi, y, up));
                        }
                    }
                }
                cand.push((viol(&memo, &got, &sbv, g, n, false, false) / scale(n), gi, n, false));
            }
            // 4. LCG: 目的を先に (組は分数の多い順)、次に切れるまでの足りない分の小さい順。手間は半分ずつ
            let t0 = crate::ticks::total();
            let (mut nq, mut nraise) = (0u64, [0u64; 2]);
            let mut closed = false;
            if arm_l && lcg_on {
                let mut ord: Vec<usize> = (0..cand.len()).filter(|&i| cand[i].2 == n).collect();
                let nz = ord.len();
                let mut rest: Vec<usize> = (0..cand.len()).filter(|&i| cand[i].2 != n && cand[i].0 <= 1e-6).collect();
                rest.sort_by(|&a, &b| cand[b].0.total_cmp(&cand[a].0));
                ord.extend(rest);
                'lcg: for (oi, &i) in ord.iter().enumerate() {
                    let used = crate::ticks::total() - t0;
                    if used > round_tk || Instant::now() >= t_end {
                        break;
                    }
                    if oi < nz && !only_z && used > 0.5 * round_tk {
                        continue;
                    }
                    let (_, gi, y, up) = cand[i];
                    let g = &groups[gi];
                    let isint = q.is_int[y];
                    let mut cs: Vec<usize> = (0..g.cases.len()).filter(|&k| g.w[k] > 1e-6).collect();
                    cs.sort_by(|&a, &b| g.w[b].total_cmp(&g.w[a]));
                    for k in cs {
                        let c = g.cases[k];
                        let sg = if up { -1.0 } else { 1.0 };
                        // 区切り: 整数なら 1、連続なら幅の 1/100 (目的は LP の値の 1/1000)
                        let unit = if isint { 1.0 } else if y == n { 0.1 * scale(y) } else { 1e-2 * scale(y) };
                        let mut d = unit;
                        loop {
                            let Some(cur) = bound(&memo, &got, &sbv, c, y, up, false) else { break };
                            if !cur.is_finite() {
                                break;
                            }
                            // 今の LP の値を越える所から始め、示せたら幅を倍に、示せなければ「示せた所」と「示せなかった所」の中ほどを試す
                            let v = val_of(y);
                            let rnd = |t: f64| if !isint { t } else if up { (t - 1e-6).ceil() } else { (t + 1e-6).floor() };
                            let t = match fail.get(&(c, y, up)) {
                                Some(&f) if (f - cur) * sg <= 1.5 * unit => break,
                                Some(_) if has('e') && !got.contains_key(&(c, y, up)) => break,
                                Some(&f) => rnd(0.5 * (f + cur)),
                                None => rnd((if up { cur.min(v) } else { cur.max(v) }) + sg * d),
                            };
                            if (up && t < glo[y]) || (!up && t > gup[y]) || (t - cur) * sg <= 1e-9 {
                                break;
                            }
                            let mut a = assum(c);
                            // 示す式の否定: 下側なら y ≤ t − 1 (連続なら y ≤ t)、上側なら y ≥ t + 1 (y ≥ t)
                            a.push(match (up, isint) {
                                (false, true) => (y, true, t - 1.0),
                                (false, false) => (y, true, t),
                                (true, true) => (y, false, t + 1.0),
                                (true, false) => (y, false, t),
                            });
                            nq += 1;
                            let (r, _) = eng.under(&q, &a, qwork, false, u, t_end, None);
                            match r {
                                Under::Unsat { core, .. } => {
                                    st.unsat += 1;
                                    nraise[(y == n) as usize] += 1;
                                    if core.is_empty() {
                                        closed = true;
                                        break 'lcg;
                                    }
                                    got.insert((c, y, up), if isint { t } else { t - sg * 1e-6 * (1.0 + t.abs()) });
                                    d *= 2.0;
                                }
                                Under::Sat(_) => {
                                    st.sat += 1;
                                    fail.insert((c, y, up), t);
                                }
                                _ => {
                                    st.budget += 1;
                                    fail.insert((c, y, up), t);
                                }
                            }
                        }
                    }
                }
            }
            st.tk_l += crate::ticks::total() - t0;
            if closed {
                eprintln!("IMPCUT: the LCG closed the problem in round {round}");
                break;
            }
            // 5. 切る行を選んで足す
            let mut rows: Vec<(f64, Vec<(usize, f64)>, f64, usize, bool)> = Vec::new();
            for &(_, gi, y, up) in &cand {
                let g = &groups[gi];
                let v = viol(&memo, &got, &sbv, g, y, up, false);
                if v <= 1e-6 * scale(y).max(1.0) {
                    continue;
                }
                let vp = viol(&memo, &got, &sbv, g, y, up, true);
                // y ≥ Σ l_c [c]: 0 の場合・「どれも 0」は定数に直す。a·x ≥ rhs の形
                let mut a: HashMap<usize, f64> = HashMap::default();
                let mut rhs = 0.0;
                if y == n {
                    for j in 0..n {
                        if p.cost[j] != 0.0 {
                            *a.entry(j).or_default() += p.cost[j] / step;
                        }
                    }
                } else {
                    *a.entry(y).or_default() += 1.0;
                }
                let sg = if up { -1.0 } else { 1.0 };
                for &c in &g.cases {
                    let l = match bound(&memo, &got, &sbv, c, y, up, false) {
                        Some(l) => l,
                        // 成り立たない場合: 係数はどうでもよい (列の固定は下で別の行にする)
                        None => val_of(y),
                    };
                    match c {
                        Case::Lit(j, true) => *a.entry(j).or_default() -= l,
                        Case::Lit(j, false) => {
                            // l (1 − x_j)
                            *a.entry(j).or_default() += l;
                            rhs += l;
                        }
                        Case::NoneOf(i) => {
                            for &(j, _) in &p.rows[i] {
                                *a.entry(j).or_default() += l;
                            }
                            rhs += l;
                        }
                    }
                }
                let mut r: Vec<(usize, f64)> = a.into_iter().filter(|&(_, b)| b.abs() > 1e-11).map(|(j, b)| (j, sg * b)).collect();
                r.sort_unstable_by_key(|e| e.0);
                let rhs = sg * rhs - 1e-9 * (1.0 + rhs.abs());
                let act: f64 = r.iter().map(|&(j, b)| b * x[j]).sum();
                let nrm = r.iter().map(|&(_, b)| b * b).sum::<f64>().sqrt().max(1e-12);
                let eff = (rhs - act) / nrm;
                if eff > 1e-6 {
                    rows.push((eff, r, rhs, y, vp > 1e-6 * scale(y).max(1.0)));
                }
            }
            rows.sort_by(|a, b| b.0.total_cmp(&a.0));
            // 種類 (z・整数・連続・0-1) × (伝播だけでも切れる, 要 LCG/LP) の本数
            let mut kinds = [[0u32; 2]; 4];
            let mut add: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
            let nviol = rows.len();
            for (eff, r, rhs, y, byp) in rows {
                let k = if y == n { 0 } else if !p.is_int[y] { 2 } else if is_bin(y) { 3 } else { 1 };
                kinds[k][!byp as usize] += 1;
                if add.len() >= max_rows {
                    continue;
                }
                let mut h = 0xcbf2_9ce4_8422_2325u64;
                for &(j, b) in &r {
                    h = (h ^ j as u64).wrapping_mul(0x100_0000_01b3);
                    h = (h ^ b.to_bits()).wrapping_mul(0x100_0000_01b3);
                }
                if !seen_rows.insert(h) {
                    continue;
                }
                if has('v') {
                    eprintln!("IMPCUT:   row y {} eff {eff:.4e} by-prop {byp} len {} rhs {rhs:.6e} {:?}", if y == n { "z".to_string() } else { y.to_string() }, r.len(), &r[..r.len().min(12)]);
                }
                // 暫定解が破れば誤り (打ち切り値を使わないとき)
                if let Some((_, xi)) = self.incumbent.as_ref().filter(|_| !use_u && !arm_s) {
                    let act: f64 = r.iter().map(|&(j, b)| b * xi[j]).sum();
                    if act < rhs - 1e-5 * (1.0 + rhs.abs()) {
                        eprintln!("IMPCUT: ERROR the incumbent violates a row: y {y} act {act:.9e} rhs {rhs:.9e}");
                        continue;
                    }
                }
                // ほかのカットと同じ ≤ の形にする (外す判定・溜めは上側だけを見る)
                add.push((r.into_iter().map(|(j, b)| (j, -b)).collect(), f64::NEG_INFINITY, -rhs));
            }
            // 成り立たない場合に LP の重みがあれば、その 0-1 列を固定する行
            let mut nfix = 0;
            for (c, _) in memo.iter().filter(|(_, b)| b.is_none()) {
                if let Case::Lit(j, one) = *c {
                    if one && x[j] > 1e-6 {
                        add.push((vec![(j, 1.0)], f64::NEG_INFINITY, 0.0));
                        nfix += 1;
                    } else if !one && x[j] < 1.0 - 1e-6 {
                        add.push((vec![(j, -1.0)], f64::NEG_INFINITY, -1.0));
                        nfix += 1;
                    }
                }
            }
            let zb = self.lp.objective();
            let (n_add, m0) = (add.len(), self.lp.num_rows());
            let mut r = LpStatus::Optimal;
            if n_add > 0 {
                let st0 = live.map(|_| self.lp.save_state());
                self.add_cut_rows(&add);
                let _b = live.map(|_| crate::ticks::budget_guard(self.root_lp_ticks.max(cap)));
                r = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                drop(_b);
                if let Some(st0) = st0.filter(|_| r != LpStatus::Optimal) {
                    // 解けなければ (実行不能も含めて) 足した行を外して戻る
                    let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m0).collect();
                    self.delete_lp_rows(&remove);
                    self.lp.restore_state(&st0);
                    self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                }
            }
            tot_rows += n_add;
            let za = self.lp.objective();
            if say {
            eprintln!(
                "IMPCUT: round {round} groups {} (cliques {n_clq}, propagated {n_done}) cand {} queries {nq} raised y {} z {} violated {nviol} [z,int,cont,bin]x[prop,other] {kinds:?} added {n_add} fixes {nfix} (rows {m0}) {r:?} obj {:.10e} -> {:.10e} {:.1}s",
                groups.len(), cand.len(), nraise[0], nraise[1], zb + off, za + off, t_all.elapsed().as_secs_f64()
            );
            }
            if r != LpStatus::Optimal || (n_add == 0 && nq == 0) {
                break;
            }
            if let Some((o0, tk0)) = live {
                if n_add > 0 {
                    self.remove_inactive_cuts();
                }
                let now = crate::ticks::total();
                let avg = (za - o0).max(0.0) / (now - tk0).max(1.0);
                if n_add == 0 || (!has('x') && (za - zb) / (now - tk_round).max(1.0) < avg) || za - zb <= 1e-9 * (1.0 + zb.abs()) {
                    break;
                }
            }
            if has('e') && lcg_on && nq > 0 {
                let now = crate::ticks::total();
                // このラウンドを含まない平均 (最初のラウンドは比べない)
                let avg = (zb - z0) / (tk_round - tk_all).max(1.0);
                lcg_on = round == 0 || (za - zb) / (now - tk_round).max(1.0) >= avg;
            }
            quiet = if za - zb > 1e-6 * (1.0 + zb.abs()) { 0 } else { quiet + 1 };
            if quiet >= 3 {
                break;
            }
        }
        if say {
        eprintln!(
            "IMPCUT: end arms {} obj {:.10e} -> {:.10e} rows {tot_rows} prop {} (dead {}) queries unsat {} sat {} budget {} sb {} ticks prop {:.3} lcg {:.3} sb {:.3} all {:.3} {:.1}s",
            val().unwrap_or(""), z0 + off, self.lp.objective() + off, st.prop, st.dead, st.unsat, st.sat, st.budget, st.sb, st.tk_p * 1e-9, st.tk_l * 1e-9, st.tk_s * 1e-9, (crate::ticks::total() - tk_all) * 1e-9, t_all.elapsed().as_secs_f64()
        );
        }
        if live.is_some() {
            let z = self.lp.objective() + off;
            self.root_cut_lb = self.root_cut_lb.max(z);
            self.sumside_note(self.root_cut_lb);
            self.note_root_proven(z);
        }
    }
}
