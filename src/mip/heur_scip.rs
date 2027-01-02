//! SCIP 由来の主ヒューリスティクス (Crossover・DINS・locks・clique・vbounds) と解のプール。

use super::cuts::VarBounds;
use super::domain::Domain;
use super::problem::MipProblem;
use super::domain::FEASTOL;
use super::lp_api::MipLp;
use super::solver::Solver;

/// 解のプールに保つ解の数。
const POOL_SIZE: usize = 10;

impl<'a, L: MipLp> Solver<'a, L> {
    /// 実行可能解をプールに加える (目的値の良い順に最大 `POOL_SIZE` 個、整数列の値が同じものは入れない)。
    pub(super) fn pool_add(&mut self, z: f64, x: &[f64]) {
        let p = self.p;
        let same = |y: &[f64]| (0..p.n).all(|j| !p.is_int[j] || (x[j] - y[j]).abs() <= 0.5);
        if self.sol_pool.iter().any(|(_, y)| same(y)) {
            return;
        }
        // `ENOMOTO_MIP_ALNS_XO` の `p` ([`super::alns_cp::xo`]): crowding。整数列のハミング距離が最も近い解より良ければその解と入れ替える
        if super::alns_cp::xo_has('p') && !self.sol_pool.is_empty() {
            let dist = |y: &[f64]| (0..p.n).filter(|&j| p.is_int[j] && (x[j] - y[j]).abs() > 0.5).count();
            let near = (0..self.sol_pool.len()).min_by_key(|&q| (dist(&self.sol_pool[q].1), q)).unwrap();
            let drop = if z < self.sol_pool[near].0 {
                Some(near)
            } else if self.sol_pool.len() < POOL_SIZE {
                None
            } else if z < self.sol_pool[POOL_SIZE - 1].0 {
                Some(POOL_SIZE - 1)
            } else {
                return;
            };
            if let Some(q) = drop {
                self.sol_pool.remove(q);
            }
        }
        let pos = self.sol_pool.partition_point(|(w, _)| *w <= z);
        if pos >= POOL_SIZE {
            return;
        }
        self.sol_pool.insert(pos, (z, x.to_vec()));
        self.sol_pool.truncate(POOL_SIZE);
    }

    /// `ENOMOTO_MIP_CROSSOVER_FOCUS`: 解のプールのうち「目的値 - 今の全体の下界」が「最も悪い解の目的値 - 根の下界」の
    /// `ENOMOTO_T_MIP_CROSSOVER_FOCUS_FRAC` (既定 0.5) 倍以下の解が `ENOMOTO_T_MIP_CROSSOVER_FOCUS_MIN` (既定 3) 個以上あれば、
    /// その解の番号 (良い順) を返す。最も悪い解は最初の暫定解とプールの最悪の解の悪い方、根の下界はカットの後の根の LP の値。
    /// 大近傍探索 ([`Self::alns`]) はこのとき `ENOMOTO_T_MIP_CROSSOVER_FOCUS_PROB` (既定 0.75) の確率で、この解の中から選ぶ Crossover を使う
    pub(super) fn crossover_focus_set(&self) -> Option<Vec<usize>> {
        if env_str!("ENOMOTO_MIP_CROSSOVER_FOCUS").is_none() || self.params.submip || self.sol_pool.len() < 3 {
            return None;
        }
        let worst = self.sol_pool.iter().map(|(z, _)| *z).fold(self.proof_first_z, |a, b| if a.is_finite() { a.max(b) } else { b });
        let lb = self.global_lower_bound();
        if !(worst.is_finite() && lb.is_finite() && self.hcm_root_obj.is_finite()) {
            return None;
        }
        let thr = tunable!("ENOMOTO_T_MIP_CROSSOVER_FOCUS_FRAC", 0.5, f64) * (worst - self.hcm_root_obj).max(0.0);
        let good: Vec<usize> = (0..self.sol_pool.len()).filter(|&k| self.sol_pool[k].0 - lb <= thr).collect();
        (good.len() >= tunable!("ENOMOTO_T_MIP_CROSSOVER_FOCUS_MIN", 3usize, usize).max(2)).then_some(good)
    }

    /// Crossover (SCIP の heur_crossover): プールの最良の解と他の解 (最大 2 つ、乱数で選ぶ) で値が一致する整数列を
    /// 固定したサブ MIP を解く。固定率が 5 割に届かなければ使わない。
    pub(super) fn crossover(&mut self) -> bool {
        self.crossover_from(None)
    }

    /// [`Self::crossover`] を、`cands` (解のプールの番号、良い順) があればその中から選んだ解で行う。
    pub(super) fn crossover_from(&mut self, cands: Option<&[usize]>) -> bool {
        let p = self.p;
        if self.params.submip || self.sol_pool.len() < 2 || cands.is_some_and(|c| c.len() < 2) {
            return false;
        }
        let all: Vec<usize> = (0..self.sol_pool.len()).collect();
        let cands = cands.unwrap_or(&all);
        let mut picks = vec![cands[0]];
        let others: Vec<usize> = cands[1..].to_vec();
        let k = others.len().min(2);
        let mut rest = others;
        for _ in 0..k {
            let r = (self.rand() * rest.len() as f64) as usize;
            picks.push(rest.remove(r.min(rest.len() - 1)));
        }
        let mut lo = self.dom.global_lo.clone();
        let mut up = self.dom.global_up.clone();
        let (mut nint, mut nfix) = (p.lost_int, p.lost_int);
        for j in 0..p.n {
            if !p.is_int[j] {
                continue;
            }
            nint += 1;
            let v = self.sol_pool[picks[0]].1[j].round();
            if picks.iter().all(|&q| (self.sol_pool[q].1[j] - v).abs() <= FEASTOL) && v >= lo[j] && v <= up[j] {
                lo[j] = v;
                up[j] = v;
                nfix += 1;
            }
        }
        if nint == 0 || (nfix as f64) < tunable!("ENOMOTO_T_MIP_CROSSOVER_RATE", 0.5, f64) * nint as f64 || nfix == nint {
            return false;
        }
        let r = self.solve_submip(lo, up, 500);
        if self.params.verbose {
            eprintln!("MIP:   crossover ({nfix} of {nint} fixed, {} solutions): improved {r}", picks.len());
        }
        r
    }

    /// DINS (Ghosh 2007、SCIP の heur_dins の簡略版): 暫定解と LP 解の差が 0.5 未満の整数列を暫定解の値に固定し、
    /// 他の整数列は暫定解から LP 解との差の範囲に制限したサブ MIP を解く。
    pub(super) fn dins(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        let Some((_, inc)) = self.incumbent.as_ref() else { return false };
        let inc = inc.clone();
        let mut lo = self.dom.lo.clone();
        let mut up = self.dom.up.clone();
        let (mut nint, mut nfix) = (p.lost_int, p.lost_int);
        for j in 0..p.n {
            if !p.is_int[j] {
                continue;
            }
            nint += 1;
            let d = (inc[j] - x[j]).abs();
            if inc[j] < lo[j] || inc[j] > up[j] {
                continue;
            }
            if d < 0.5 {
                lo[j] = inc[j];
                up[j] = inc[j];
                nfix += 1;
            } else {
                lo[j] = lo[j].max((inc[j] - d).floor());
                up[j] = up[j].min((inc[j] + d).ceil());
            }
        }
        if nint == 0 || (nfix as f64) < 0.3 * nint as f64 || nfix == nint {
            return false;
        }
        let r = self.solve_submip(lo, up, 500);
        if self.params.verbose {
            eprintln!("MIP:   DINS ({nfix} of {nint} fixed): improved {r}");
        }
        r
    }

    /// 固定 (列, 値) を順に積んで伝播し (矛盾したものは飛ばす)、整数列の固定率が `stop_rate` に達したら止める。
    /// 固定率が `min_rate` 以上ならその定義域でサブ MIP を解く。定義域は戻す。
    fn fix_then_submip(&mut self, fixes: &[(usize, f64)], stop_rate: f64, min_rate: f64, label: &str) -> bool {
        self.hs_run("fix_then_submip", |s| s.fix_then_submip_hs(fixes, stop_rate, min_rate, label))
    }

    fn fix_then_submip_hs(&mut self, fixes: &[(usize, f64)], stop_rate: f64, min_rate: f64, label: &str) -> bool {
        let p = self.p;
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).collect();
        if ints.is_empty() || fixes.is_empty() {
            return false;
        }
        let nint = ints.len() as f64;
        let rate = |s: &Self| ints.iter().filter(|&&j| s.dom.lo[j] == s.dom.up[j]).count() as f64 / nint;
        // 試作 `ENOMOTO_MIP_GAP4` の `k`: locks の固定の伝播に前処理の含意 (`conflict_edges`) も使う (写しの定義域で固定し、終わったら戻す)。
        // 行の伝播だけでは、`q` の前処理が含意で見つけた矛盾を見落とし、サブ MIP の前処理ですぐ実行不能になっていた (neos-3216931-puriri)
        // 試作 `ENOMOTO_MIP_LOCKS_IMPL` ([`locks_impl`]): `GAP4` の `k` のうち、含意を使った伝播だけ (やり直しはしない)
        let saved_dom = if label == "locks" && (super::solver::gap4('k') || locks_impl()) && !p.conflict_edges.is_empty() {
            let mut d = self.dom.clone();
            d.add_implications(p.n, &p.conflict_edges);
            if !d.propagate(p) {
                return false;
            }
            Some(std::mem::replace(&mut self.dom, d))
        } else {
            None
        };
        let pos = self.dom.stack_len();
        let work0 = self.dom.debug_work();
        let work_cap = crate::noconst_pre::or(crate::noconst_pre::Np::WcFs, u64::MAX, 20 * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000);
        // 試作 `ENOMOTO_MIP_LOCKS_EXACT` (既定オフ、analysis/deep_puriri_20261203): 固定を 1 本ずつ積み、伝播の後に固定率を見る。
        // その 1 本 (と伝播) で目標を越えるなら、その 1 本だけを戻して次の候補へ進み、目標にちょうど届いたら止める (16 本ごとに見る
        // 前の形は、伝播で一度に多く固まると目標を大きく越え (neos-3216931-puriri で 0.65 → 0.89)、サブ MIP がすぐ実行不能になった)
        let exact = locks_exact() && label == "locks";
        // 試作 `ENOMOTO_MIP_LOCKS_WHY` ([`locks_why`]): 積んだ固定の下の LP が実行不能なら、その証明の理由 (衝突解析で決定だけに
        // 戻した組) に出てきた locks の固定だけを外して積み直す。
        // 外した固定は二度と積まないので、外す組は毎回広がり、前と同じ固定の組に戻ることはない (新しい定数・回数の決め打ちなし)
        let why = locks_why() && label == "locks";
        let mut excluded = if why { vec![false; p.n] } else { Vec::new() };
        let mut is_fix = if why { vec![false; p.n] } else { Vec::new() };
        if why {
            for &(j, _) in fixes {
                is_fix[j] = true;
            }
        }
        let mut n_excluded = 0usize;
        let mut why_rounds = 0usize;
        'why: loop {
        let mut counted = if exact { vec![false; p.n] } else { Vec::new() };
        let mut nfixed = 0usize;
        let mut fresh: Vec<usize> = Vec::new();
        for (k, &(j, v)) in fixes.iter().enumerate() {
            if k % 64 == 0 && (self.time_up() || self.dom.debug_work() - work0 > work_cap) {
                break;
            }
            if why && excluded[j] {
                continue;
            }
            if self.dom.lo[j] == self.dom.up[j] || v < self.dom.lo[j] || v > self.dom.up[j] {
                continue;
            }
            let before = self.dom.stack_len();
            self.dom.tighten_lower(p, j, v);
            self.dom.tighten_upper(p, j, v);
            if !self.heur_propagate(before, 'n') {
                self.dom.backtrack_to(p, before);
                continue;
            }
            if exact {
                // この 1 本と伝播で新たに固定された整数列 (始めに自由だったもの)
                fresh.clear();
                for t in before..self.dom.stack_len() {
                    let c = self.dom.trail_entry(t).0;
                    if p.is_int[c] && !counted[c] && self.dom.lo[c] == self.dom.up[c] {
                        counted[c] = true;
                        fresh.push(c);
                    }
                }
                if (nfixed + fresh.len()) as f64 > stop_rate * nint && nfixed > 0 {
                    for &c in &fresh {
                        counted[c] = false;
                    }
                    self.dom.backtrack_to(p, before);
                    continue;
                }
                nfixed += fresh.len();
                if nfixed as f64 >= stop_rate * nint {
                    break;
                }
                continue;
            }
            if k % 16 == 0 && rate(self) >= stop_rate {
                break;
            }
        }
        if !why || self.time_up() || self.dom.debug_work() - work0 > work_cap {
            break 'why;
        }
        // 積んだ固定の下で LP を解き、実行不能なら Farkas の証明 (`d x <= rhs`、d = -y^T A、行は LP の行) を衝突解析で決定だけの組に戻し、
        // その中の locks の固定を理由とする (puriri の locks のサブ MIP は LP の緩和だけで実行不能。行の伝播・1 列ずつのプロービングでは見えない)。
        // LP 1 回の反復の上限は根のダイビングと同じ RHBUDGET の規則 (その求解の LP 反復の割合 + 定数、SCIP の maxlpiterquot と同じ形)
        let mut reason: Vec<usize> = Vec::new();
        {
            let saved_lp = self.lp.save_state();
            self.sync_lp();
            let it0 = self.lp.total_iterations();
            let cap = (tunable!("ENOMOTO_T_MIP_RHBUDGET_DIVE_Q", 0.05, f64) * it0 as f64) as u64 + tunable!("ENOMOTO_T_MIP_RHBUDGET_OFS", 1000u64, u64);
            let st = self.lp.solve(&self.limits_k(cap, 2));
            self.heur_iters += self.lp.total_iterations() - it0;
            if st == super::lp::LpStatus::Infeasible {
                if let Some(ray) = self.lp.farkas_ray() {
                    for sign in [1.0, -1.0] {
                        let mut d = vec![0.0; p.n];
                        for i in 0..self.lp.num_rows().min(ray.len()) {
                            let yi = sign * ray[i];
                            if yi.abs() <= 1e-12 {
                                continue;
                            }
                            let (lo, up) = self.lp.row_bounds(i);
                            if !(if yi > 0.0 { lo } else { up }).is_finite() {
                                continue;
                            }
                            for &(j, a) in self.lp.row_ref(i) {
                                d[j] -= yi * a;
                            }
                        }
                        let coefs: Vec<(usize, f64)> = d.iter().enumerate().filter(|e| e.1.abs() > 1e-12).map(|(j, &v)| (j, v)).collect();
                        if let Some(lits) = self.dom.analyze_proof_conflict(p, &coefs, p.n, true) {
                            reason.extend(lits.iter().map(|l| l.0).filter(|&j| is_fix[j]));
                        }
                        if !reason.is_empty() {
                            break;
                        }
                    }
                }
            }
            self.lp.restore_state(&saved_lp);
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   locks: LOCKS_WHY LP {st:?} ({} iterations), reason {} fixings", self.lp.total_iterations() - it0, reason.len());
            }
        }
        reason.sort_unstable();
        reason.dedup();
        reason.retain(|&j| !excluded[j]);
        if reason.is_empty() {
            break 'why;
        }
        for &j in &reason {
            excluded[j] = true;
        }
        n_excluded += reason.len();
        why_rounds += 1;
        self.dom.backtrack_to(p, pos);
        }
        if why && self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   locks: LOCKS_WHY removed {n_excluded} fixings in {why_rounds} rounds");
        }

        // 診断だけ (道筋は変えない。analysis/perm_vbtie_20261227 の 5 節)
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::WC_FIXSUB, (self.dom.debug_work() - work0) as f64, work_cap as f64);
        let fr = rate(self);
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        match saved_dom {
            Some(d) => self.dom = d,
            None => self.dom.backtrack_to(p, pos),
        }
        if label == "locks" {
            self.gap4_locks.0 = fr;
        }
        if self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   {label}: fixing rate {fr:.2}");
        }
        if fr < min_rate {
            return false;
        }
        self.solve_submip(lo, up, 500)
    }

    /// locks (SCIP の heur_locks): lock の多い整数列から、lock の少ない側の境界に固定して伝播し、固定率 65% で
    /// サブ MIP を解く。
    pub(super) fn locks_heur(&mut self) -> bool {
        self.locks_heur_with(0.65)
    }

    /// 試作 `ENOMOTO_MIP_GAP4` の `k` (既定では使わない。analysis/gap4_rootstuck_mem_20261109.md): 根の並列の locks のサブ MIP が根で実行不能
    /// (ノード 1 以下) だったら、並列のサブ MIP を受け取った後に主のスレッドで固定率の目標を「達した固定率 × 0.5」にしてやり直す
    /// (`SUBFIX` の RENS のやり直しと同じ形)。neos-3216931-puriri では `q` で締まった問題の locks の固定 (固定率 0.73) が
    /// サブ MIP の前処理ですぐ実行不能になり、既定で 81480 を出す locks が何も出さなかった
    pub(super) fn locks_retry(&mut self) -> bool {
        let fr = std::mem::replace(&mut self.gap4_locks, (0.0, false)).0;
        if self.time_up() || 0.5 * fr < 0.3 {
            return false;
        }
        let keep = self.parallel_submips;
        self.parallel_submips = false;
        if self.params.verbose {
            eprintln!("MIP:   GAP4 k: locks sub-MIP was infeasible at the root at fixing rate {fr:.2}; retrying on the main thread with target {:.2}", 0.5 * fr);
        }
        let r = self.locks_heur_with(0.5 * fr);
        self.parallel_submips = keep;
        r
    }

    fn locks_heur_with(&mut self, stop_rate: f64) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        let mut order: Vec<(u32, usize)> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).map(|j| (self.locks[j].0 + self.locks[j].1, j)).collect();
        order.sort_by(|a, b| b.0.cmp(&a.0));
        let fixes: Vec<(usize, f64)> = order
            .iter()
            .filter_map(|&(_, j)| {
                let (dl, ul) = self.locks[j];
                let (lo, up) = (self.dom.lo[j], self.dom.up[j]);
                let v = if dl <= ul { lo } else { up };
                let v = if v.is_finite() { v } else if lo.is_finite() { lo } else { up };
                v.is_finite().then_some((j, v))
            })
            .collect();
        self.fix_then_submip(&fixes, stop_rate, stop_rate.min(0.3), "locks")
    }

    /// clique (SCIP の heur_clique の簡略版): 集合パッキング・分割の行 (2 値列だけ、係数が同じ正の値で上限がその値)
    /// を大きい順に、まだ 1 の列がなければ LP 値 (なければ費用) の最も良い列を 1 に固定して伝播する (他の列は伝播で 0)。
    /// 固定率が 3 割以上ならサブ MIP を解く。`x` は根の LP 解。
    pub(super) fn clique_heur(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        let binary = |j: usize| p.is_int[j] && self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0;
        let mut cliques: Vec<usize> = (0..p.m)
            .filter(|&i| {
                let r = &p.rows[i];
                if r.len() < 2 {
                    return false;
                }
                let c = r[0].1;
                c > 0.0 && r.iter().all(|&(j, a)| binary(j) && (a - c).abs() <= 1e-12 * c) && (p.row_up[i] - c).abs() <= 1e-9 * c
            })
            .collect();
        if cliques.is_empty() {
            return false;
        }
        cliques.sort_by_key(|&i| std::cmp::Reverse(p.rows[i].len()));
        let mut fixes: Vec<(usize, f64)> = Vec::new();
        let mut chosen = vec![false; p.n];
        for &i in &cliques {
            if p.rows[i].iter().any(|&(j, _)| chosen[j]) {
                continue;
            }
            let best = p.rows[i].iter().map(|&(j, _)| j).max_by(|&a, &b| (x[a] - 1e-6 * p.cost[a]).total_cmp(&(x[b] - 1e-6 * p.cost[b])));
            if let Some(j) = best {
                chosen[j] = true;
                fixes.push((j, 1.0));
            }
        }
        self.fix_then_submip(&fixes, 1.0, 0.3, "clique")
    }

    /// vbounds (SCIP の heur_vbounds の簡略版): 変数上下限 (連続列 `x <= d y + e` / `x >= d y + e`、`y` は整数列) の
    /// 制御側の整数列を、`loose` なら上下限を緩める側 (VUB で d > 0 なら上限)、そうでなければ締める側に固定して伝播し、
    /// 固定率が 3 割以上ならサブ MIP を解く。
    pub(super) fn vbounds_heur(&mut self, loose: bool) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        // 前処理の最後に作った変数上下限 ([`MipProblem::pre`]) があればそれを使う (無ければここで作る。同じ p の行から作るので同じもの)
        let vb = match p.pre.as_ref().and_then(|s| s.vb.clone()) {
            Some(vb) => vb,
            None => std::sync::Arc::new(VarBounds::from_rows(p.n, &p.is_int, &p.rows, &p.row_lo, &p.row_up)),
        };
        let mut want: Vec<Option<bool>> = vec![None; p.n]; // 制御側の列を上限に (true) / 下限に
        for k in 0..p.n {
            for &(y, d, _) in &vb.vub[k] {
                // x <= d y + e: d > 0 なら y を大きくすると緩む
                want[y].get_or_insert((d > 0.0) == loose);
            }
            for &(y, d, _) in &vb.vlb[k] {
                // x >= d y + e: d > 0 なら y を小さくすると緩む
                want[y].get_or_insert((d < 0.0) == loose);
            }
        }
        let fixes: Vec<(usize, f64)> = (0..p.n)
            .filter_map(|y| {
                let w = want[y]?;
                let v = if w { self.dom.up[y] } else { self.dom.lo[y] };
                v.is_finite().then_some((y, v))
            })
            .collect();
        if fixes.is_empty() {
            return false;
        }
        self.fix_then_submip(&fixes, 1.0, 0.3, if loose { "vbounds (loose)" } else { "vbounds (tight)" })
    }

    /// 試作 `ENOMOTO_MIP_VB01` (既定では使わない。analysis/vb01_20261120/README.md): 0-1 列どうしの含意を使う vbounds
    /// (SCIP の heur_vbounds がクリーク表を変数上下限のグラフに入れる形をなぞる)。衝突グラフ ([`Self::clique_graph_get`]、行から作る組と
    /// 前処理の含意) の辺 a—b (同時には真にならない文字) を含意 a ⇒ ¬b と読む。境界の節点 (文字 `2j` = `x_j` の下限を 1 に上げる、
    /// `2j+1` = 上限を 0 に下げる) の逆向きのグラフ (a の後続は a を導く文字 = ¬a の隣) を、節点の番号の順に深さ優先でたどった帰りがけ順
    /// (SCIP の topologicalSort と同じ。辺のない節点だけの木は入れない) に、締める型では節点の境界を動かす側 (文字を真)、緩める型では
    /// 動かさない側 (文字を偽) に固定して伝播する。矛盾したら直前の列を反対の値にし、それも矛盾すればその型はやめる (反対にした回数が
    /// 10 を超えたら固定をやめる)。固定率が 0.65 以上ならサブ MIP (LP から) を解く。型の順は SCIP の既定と同じ: 緩める型の目的の良い側だけ・
    /// 悪い側だけ、締める型の目的を見ない・良い側だけ・悪い側だけ (費用 >= 0 なら 0 が良い側。目的で選ばない列は固定せず残す)。
    /// 手間: グラフの辺の数に比例する並べ替えと、型ごとの伝播 (`fix_then_submip` と同じ手間の上限) とサブ MIP (500 ノード)。
    pub(super) fn vbounds01_heur(&mut self) -> bool {
        self.hs_run("vbounds01_heur", |s| s.vbounds01_heur_hs())
    }

    fn vbounds01_heur_hs(&mut self) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        let g = self.clique_graph_get();
        let fb: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && self.dom.lo[j] == 0.0 && self.dom.up[j] == 1.0).collect();
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).collect();
        let cliques = if vb01_clq() { vb01_cliques(p, &self.dom.lo, &self.dom.up, &fb) } else { Default::default() };
        let order = vb01_order(&g, &fb, &cliques);
        // SCIP: 節点の数が整数列の数 × 0.65 に届かなければ使わない
        if ints.is_empty() || (order.len() as f64) < 0.65 * ints.len() as f64 {
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   VB01: {} bound nodes in the implication graph < 0.65 x {} free integer columns: not used", order.len(), ints.len());
            }
            return false;
        }
        // 前処理の含意 (`conflict_edges`) も伝播に使う (写しの定義域で固定する)
        let mut dom = self.dom.clone();
        if !p.conflict_edges.is_empty() {
            dom.add_implications(p.n, &p.conflict_edges);
            if !dom.propagate(p) {
                return false;
            }
        }
        let mut found = false;
        let (mut skip1, mut skip2) = (false, false);
        for (tight, obj) in VB01_VARIANTS {
            if self.time_up() || (obj == 1 && skip1) || (obj == 2 && skip2) {
                continue;
            }
            let deadline = self.deadline;
            let stop = || deadline.is_some_and(|d| std::time::Instant::now() >= d);
            let (bounds, all1, all2, log) = vb01_fix_dom(p, &mut dom, &order, tight, obj, &ints, &stop, false);
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   {log}");
            }
            if obj == 0 {
                // 目的を見ない型の固定がすべて良い側 (悪い側) だったら、その型は同じなので回さない (SCIP の skipobj)
                skip1 = all1;
                skip2 = all2;
            }
            if let Some((lo, up)) = bounds {
                found |= self.solve_submip(lo, up, 500);
            }
        }
        found
    }

    /// minimum relaxation (違反量を最小にする補助 MIP、Gurobi の feasRelax と同じ考え): 各行に違反量の非負の列
    /// (下限側・上限側) を足し、行の係数の大きさで割った違反量の合計を最小にするサブ MIP を解く。違反量 0 の点が
    /// 見つかれば実行可能解。0 にならなければ、その点の整数列の値を目標に固定・伝播し、連続部分を LP で解いて試す。
    pub(super) fn min_relaxation(&mut self) -> bool {
        let p = self.p;
        if self.params.submip || p.m == 0 {
            return false;
        }
        let n = p.n;
        let sub = slack_relaxed(p, self.dom.global_lo.clone(), self.dom.global_up.clone(), |_| true);
        let time_limit = (tunable!("ENOMOTO_T_MIP_MINREL_TIME_FRAC", 0.1, f64) * self.frac_left()).min(10.0);
        let r = self.solve_slack_relaxed(&sub, time_limit, 1000);
        let Some(xs) = r.x else {
            if self.params.verbose {
                eprintln!("MIP:   min relaxation: no point ({:?})", r.status);
            }
            return false;
        };
        if self.params.verbose {
            let viol: f64 = xs[n..].iter().sum();
            eprintln!("MIP:   min relaxation: status {:?}, nodes {}, total violation {viol:.3e}", r.status, r.nodes);
        }
        self.finish_slack_point(&xs)
    }

    /// LP face (SCIP の heur_lpface): 根の LP で被約費用が 0 でない非基底の列 (整数・連続とも) をその境界に固定し、
    /// LP の最適面に限ったサブ MIP を解く (そこで見つかる整数解は根の LP 値と同じ目的値なので最適)。
    /// LP は根の最適解の状態で呼ぶ。
    pub(super) fn lp_face(&mut self) -> bool {
        if self.params.submip {
            return false;
        }
        let Some((lo, up, nfix, nint)) = self.lp_face_bounds() else { return false };
        // `ENOMOTO_MIP_SUBCONT` ([`super::solver::subcont`]): 同じ問題の root reduced cost のサブ MIP が、この分の手間まで使って続けた
        if self.sc_done.take().is_some_and(|(l, u)| l == lo && u == up) {
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   LP face: skipped (SUBCONT: the root reduced cost sub-MIP already spent its effort on the same problem)");
            }
            return false;
        }
        // 試作 `ENOMOTO_MIP_LPFACE` (既定では使わない、analysis/scip_rens_20261120): SCIP の heur_lpface の形
        // (目的値 = LP の下界の等式を足し、面の上の実行可能解だけを探す)
        if let Some(v) = env_str!("ENOMOTO_MIP_LPFACE").filter(|v| !v.is_empty() && *v != "0") {
            return self.lp_face_obj(lo, up, nfix, nint, v);
        }
        let r = self.solve_submip(lo, up, 500);
        if self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   LP face: {nfix} of {nint} integer columns fixed, found {r}");
        }
        r
    }

    /// [`Self::lp_face`] の固定の後の境界と、固定した整数列の数・自由だった整数列の数。固定が少なければ `None`
    pub(super) fn lp_face_bounds(&mut self) -> Option<(Vec<f64>, Vec<f64>, usize, usize)> {
        let p = self.p;
        let b = self.lp.basis();
        let d = self.lp.reduced_costs();
        let dmax = d.iter().fold(0.0f64, |m, v| m.max(v.abs())).max(1.0);
        let mut lo = self.dom.lo.clone();
        let mut up = self.dom.up.clone();
        let (mut nint, mut nfix) = (0usize, 0usize);
        for j in 0..p.n {
            if p.is_int[j] && lo[j] < up[j] {
                nint += 1;
            }
            let fixv = match b.col[j] {
                super::lp::VarStatus::Lower if d[j] > 1e-7 * dmax => lo[j],
                super::lp::VarStatus::Upper if d[j] < -1e-7 * dmax => up[j],
                _ => continue,
            };
            if !fixv.is_finite() {
                continue;
            }
            if p.is_int[j] && lo[j] < up[j] {
                nfix += 1;
            }
            lo[j] = fixv;
            up[j] = fixv;
        }
        if nint == 0 || (nfix as f64) < tunable!("ENOMOTO_T_MIP_LPFACE_RATE", 0.3, f64) * nint as f64 {
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   LP face: only {nfix} of {nint} integer columns fixed");
            }
            return None;
        }
        Some((lo, up, nfix, nint))
    }

    /// 試作 `ENOMOTO_MIP_LPFACE=<文字の並び>` の LP face のサブ MIP。`lo`・`up` は面の固定の後の境界。
    /// 目的値の行 c·x ≤ z̄ (z̄ は今の LP の値を目的値の刻みに切り上げたもの) を足し、打ち切り値も z̄ のすぐ上にする
    /// (z̄ は根の下界なので、見つかる解は最適)。
    /// - `c`: この形を使う (目的は元のまま)
    /// - `z`: サブ MIP の目的を 0 にする (SCIP の既定 `subscipobjective = z`。最初の実行可能解で止まる)
    /// - `f`: 根で LP face を根の被約費用のサブ MIP より先に回す (solver.rs の根のヒューリスティクスの並び)
    /// - `r` (`c` と使う): 行のサブ MIP が解なしなら、行を外した今の LP face を残りのノードで解き直す (z̄ が最適値に届かない問題で
    ///   LP face の解を消さないため。neos-1582420 は根の下界 89.3・z̄ 90・最適 91 で、行なしの LP face が見つける 92 が消えていた)
    fn lp_face_obj(&mut self, lo: Vec<f64>, up: Vec<f64>, nfix: usize, nint: usize, v: &str) -> bool {
        let p = self.p;
        let z = self.lp.objective() + p.offset;
        // 目的値の刻みがあれば切り上げ、打ち切り値は刻みの半分の上。なければ相対 1e-6 の上
        // 刻みが数値の誤差の大きさなら使わない ([`super::solver::obj_step_usable`]、打ち切り値の余裕が 0 になる)
        let (zbar, cut) = match self.obj_step {
            Some(s) if s > 0.0 && super::solver::obj_step_usable(s, z) => {
                let zb = p.offset + ((z - p.offset) / s - 1e-6).ceil() * s;
                (zb, zb + 0.5 * s)
            }
            _ => (z, z + 1e-6 * z.abs().max(1.0)),
        };
        let mut sub = p.clone();
        sub.col_lo = lo;
        sub.col_up = up;
        let objrow: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        let mut rows = std::mem::take(&mut sub.rows);
        let mut row_lo = std::mem::take(&mut sub.row_lo);
        let mut row_up = std::mem::take(&mut sub.row_up);
        let objrow_empty = objrow.is_empty();
        if !objrow_empty {
            rows.push(objrow);
            row_lo.push(f64::NEG_INFINITY);
            row_up.push(cut - p.offset);
        }
        let zero = v.contains('z');
        let cost = if zero { vec![0.0; p.n] } else { std::mem::take(&mut sub.cost) };
        let mut s2 = super::problem::MipProblem::from_rows(std::mem::take(&mut sub.col_lo), std::mem::take(&mut sub.col_up), cost, if zero { 0.0 } else { sub.offset }, sub.sense_sign, std::mem::take(&mut sub.is_int), rows, row_lo, row_up);
        s2.conflict_edges = std::mem::take(&mut sub.conflict_edges);
        s2.implied_bounds = std::mem::take(&mut sub.implied_bounds);
        let cutoff = if zero { f64::INFINITY } else { cut.min(self.prune_limit()) };
        // `r`: 行のサブ MIP が解なし (面の上に z̄ 以下の解はない) なら、同じ固定で行を外し (今の LP face と同じ問題)、
        // 残りのノード (500 − 使ったノード) で解き直す。並列のときはサブ MIP のスレッドの中で続ける ([`Solver::spawn_submip`])
        let fb = v.contains('r') && !zero && !objrow_empty;
        let fb_row = p.m;
        let keep = (fb && !self.parallel_submips).then(|| s2.clone());
        if fb && self.parallel_submips {
            self.submip_lpface_fb = Some((fb_row, self.prune_limit()));
        }
        let r = self.solve_submip_problem(s2, 500, Some(cutoff));
        self.submip_lpface_fb = None;
        let mut found = r.as_ref().is_some_and(|r| r.1);
        if self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   LP face ({v}): {nfix} of {nint} integer columns fixed, objective row <= {zbar:.6e} (LP {z:.6e}), status {:?}, found {found}", r.map(|r| r.0));
        }
        lpface_count(&format!("row {:?} {found}", r.map(|r| r.0)));
        if let (Some(mut s3), Some((super::solver::MipStatus::Infeasible, _))) = (keep, r) {
            let used = self.last_submip_nodes;
            if used < 500 && !self.time_up() {
                s3.row_up[fb_row] = f64::INFINITY;
                let r2 = self.solve_submip_problem(s3, 500 - used, None);
                found = r2.as_ref().is_some_and(|r| r.1);
                if self.params.verbose && self.nodes <= 1 {
                    eprintln!("MIP:   LP face (r): objective row infeasible after {used} nodes; without the row: status {:?}, found {found}", r2.map(|r| r.0));
                }
                lpface_count(&format!("fb {:?} {found}", r2.map(|r| r.0)));
            }
        }
        found
    }

    /// 局所探索 ([`super::heuristics::local_search`]) を根で回す。見つからなければ、違反の最小だった点を
    /// `self.repair_start` に残す (Repair の出発点)。
    /// 局所探索を別スレッドで始める (`ENOMOTO_MIP_PAR_LOCAL_SEARCH`)。引数は [`Self::local_search_heur`] と同じ。
    pub(super) fn spawn_local_search(&mut self) {
        let p = self.p;
        let cap = self.ls_time_cap();
        let nnz: u64 = p.rows.iter().map(|r| r.len() as u64).sum();
        let seed = self.rng ^ 0xD1B5_4A32_D192_ED03;
        self.rand();
        let (q, lo, up) = match self.orig.clone() {
            Some(o) => ((*o).clone(), o.col_lo.clone(), o.col_up.clone()),
            None => (p.clone(), self.dom.lo.clone(), self.dom.up.clone()),
        };
        let steps = (200 * nnz).clamp(200_000, 100_000_000);
        let mw = self.ls_max_work();
        self.ls_thread = Some(std::thread::spawn(crate::mip::domain::own(move || {
            super::heuristics::LS_MAX_WORK.with(|c| c.set(mw));
            super::heuristics::local_search(&q, &lo, &up, cap, steps, seed)
        })));
    }

    /// 局所探索の時間の枠 (上限の `ENOMOTO_T_MIP_LS_TIME_FRAC` (0.05) 倍、最大 5 秒)。`ENOMOTO_MIP_OVERRUN3` の `h` (2026-12-27 から既定): 期限までの残りで
    /// 頭打ちにする (app1-2 では期限の 1 秒前に始めた局所探索が 3 秒の枠を使い切り、期限を 2 秒過ぎていた)
    /// 試作 `ENOMOTO_MIP_TIMEDEP` の `l`: 局所探索の手間 (触った非零の数) の上限 = `ENOMOTO_T_MIP_TIMEDEP_LS_RATE` (既定 1.5e8、
    /// この記録の機械で 1 秒に触る数。10teams で 3 秒 4.5e8) x 今の時間の枠の秒。使わないなら無制限
    fn ls_max_work(&self) -> u64 {
        if super::timedep('l') {
            (tunable!("ENOMOTO_T_MIP_TIMEDEP_LS_RATE", 1.5e8, f64) * self.ls_base_cap()) as u64
        } else {
            u64::MAX
        }
    }

    fn ls_base_cap(&self) -> f64 {
        if self.params.frac_tl().is_finite() { (tunable!("ENOMOTO_T_MIP_LS_TIME_FRAC", 0.05, f64) * self.params.frac_tl()).min(5.0) } else { 5.0 }
    }

    fn ls_time_cap(&self) -> f64 {
        let cap = self.ls_base_cap();
        // `ENOMOTO_MIP_TIMEDEP` の `l`: 時間は 10 倍の安全網 (止めるのは手間)
        let cap = if super::timedep('l') { 10.0 * cap } else { cap };
        match self.deadline.filter(|_| super::zerohalf::overrun3('h')) {
            Some(d) => cap.min(d.saturating_duration_since(std::time::Instant::now()).as_secs_f64()),
            None => cap,
        }
    }

    pub(super) fn local_search_heur(&mut self) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        if let Some(h) = self.ls_thread.take() {
            let Ok((feas, inf)) = h.join() else { return false };
            if let Some((x, v)) = inf {
                if self.params.verbose && self.nodes <= 1 {
                    eprintln!("MIP:   local search (parallel): least violation {v:.3e}");
                }
                self.repair_start = Some(x);
            }
            return match feas {
                Some(x) => self.try_incumbent(x),
                None => false,
            };
        }
        let cap = self.ls_time_cap();
        let nnz: u64 = p.rows.iter().map(|r| r.len() as u64).sum();
        let seed = self.rng ^ 0xD1B5_4A32_D192_ED03;
        self.rand();
        let t_dc = std::time::Instant::now();
        // 試作 `ENOMOTO_MIP_HEURBAL` の `4`: 解がない間は、証明の側の手間の残りまで
        let bal = super::heurbal::outside_left().map_or(u64::MAX, |l| (l / crate::ticks::weight(crate::ticks::HEUR).max(1e-9)) as u64);
        super::heuristics::LS_MAX_WORK.with(|c| c.set(self.ls_max_work().min(bal)));
        let (feas, inf) = match self.orig.clone() {
            Some(o) => super::heuristics::local_search(&o, &o.col_lo, &o.col_up, cap, (200 * nnz).clamp(200_000, 100_000_000), seed),
            None => super::heuristics::local_search(p, &self.dom.lo, &self.dom.up, cap, (200 * nnz).clamp(200_000, 100_000_000), seed),
        };
        super::heuristics::LS_MAX_WORK.with(|c| c.set(u64::MAX));
        if crate::mip::dyncount_pre::on() {
            let (st, _, bt) = super::heuristics::LS_LAST.with(|c| c.get());
            crate::mip::dyncount_pre::rec(crate::mip::dyncount_pre::K::LS_TIME, bt, bt || t_dc.elapsed().as_secs_f64() >= 0.5 * cap, bt, bt);
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::LS_STEPS, st as f64, (200 * nnz).clamp(200_000, 100_000_000) as f64);
        }
        if self.params.verbose && self.nodes <= 1 {
            let (st, w, bt) = super::heuristics::LS_LAST.with(|c| c.get());
            eprintln!("MIP:   local search: {st} steps, work {w} ({:.1} x nnz {nnz}), stopped by time {bt}, cap {cap:.2}s", w as f64 / nnz.max(1) as f64);
        }
        if let Some((x, v)) = inf {
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   local search: least violation {v:.3e}");
            }
            self.repair_start = Some(x);
        }
        match feas {
            Some(x) => self.try_incumbent(x),
            None => false,
        }
    }

    /// Repair (SCIP の heur_repair): 実行不能な点 `x0` (局所探索の違反最小の点、なければ丸めた LP 解) から、違反している
    /// 行にだけ違反量の列を足し、その行に現れない整数列を `x0` の値に固定した補助 MIP で違反量の合計を最小にする。
    /// 違反 0 なら実行可能解、残れば整数列の値を目標に固定・伝播して連続部分を LP で直す。
    pub(super) fn repair(&mut self, xlp: &[f64]) -> bool {
        let p = self.p;
        if self.params.submip || p.m == 0 {
            return false;
        }
        let x0: Vec<f64> = match self.repair_start.take() {
            Some(x) => x,
            None => (0..p.n).map(|j| if p.is_int[j] { xlp[j].round().clamp(self.dom.lo[j], self.dom.up[j]) } else { xlp[j] }).collect(),
        };
        // `ENOMOTO_MIP_UNIFY_FIX` の `r`: `is_feasible` と同じ許容誤差 (前は `1e-6 (1 + |b|)` で、|b| の大きい行の違反を見落とし、
        // 補助 MIP を試さずに `try_incumbent` で落ちていた)
        let fix_r = super::solver::unify_fix('r');
        let tol = |b: f64| if fix_r { FEASTOL + 1e-9 * b.abs() } else { 1e-6 * (1.0 + b.abs()) };
        let act: Vec<f64> = p.rows.iter().map(|r| r.iter().map(|&(j, a)| a * x0[j]).sum()).collect();
        let violated: Vec<bool> = (0..p.m).map(|i| act[i] < p.row_lo[i] - tol(p.row_lo[i]) || act[i] > p.row_up[i] + tol(p.row_up[i])).collect();
        let nviol = violated.iter().filter(|&&v| v).count();
        if nviol == 0 {
            return self.try_incumbent(x0);
        }
        // 違反行に現れる列は自由にし、それ以外の整数列は x0 に固定する
        let mut free = vec![false; p.n];
        for i in 0..p.m {
            if violated[i] {
                for &(j, _) in &p.rows[i] {
                    free[j] = true;
                }
            }
        }
        let n = p.n;
        let mut col_lo = self.dom.global_lo.clone();
        let mut col_up = self.dom.global_up.clone();
        for j in 0..n {
            if p.is_int[j] && !free[j] && x0[j] >= col_lo[j] && x0[j] <= col_up[j] {
                col_lo[j] = x0[j];
                col_up[j] = x0[j];
            }
        }
        let sub = slack_relaxed(p, col_lo, col_up, |i| violated[i]);
        let r = self.solve_slack_relaxed(&sub, (0.07 * self.frac_left()).min(6.0), 500);
        let Some(xs) = r.x else {
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   repair: {nviol} violated rows, no point ({:?})", r.status);
            }
            return false;
        };
        if self.params.verbose && self.nodes <= 1 {
            let v: f64 = xs[n..].iter().sum();
            eprintln!("MIP:   repair: {nviol} violated rows, {} free columns, remaining violation {v:.3e}", free.iter().filter(|&&f| f).count());
        }
        self.finish_slack_point(&xs)
    }

    /// 違反量の列を足した補助 MIP ([`slack_relaxed`]) を、サブ MIP の設定 (時間の上限 `time_limit`、ノードの上限 `node_limit`) で解く。
    /// [`Self::min_relaxation`] と [`Self::repair`] の共通部分
    fn solve_slack_relaxed(&mut self, sub: &MipProblem, time_limit: f64, node_limit: u64) -> super::solver::MipResult {
        let mut params = super::solver::MipParams::submip_base(time_limit, node_limit, self.params.seed);
        // 1 スレッドの手間の時計では、枠を手間で数え、秒は番人 (全体の残りと枠の 10 倍の短い方) だけにする (`ENOMOTO_MIP_VB01TICK` と同じ形)。
        // 壁時計の枠だと、irish-electricity 1T (枠 6 秒のうち 2.7 秒) のような問題で、台の速さで補助 MIP の終わりが変わる (analysis/wallclock_20261225)
        let _budget = (super::solver::rr2_det() && time_limit.is_finite()).then(|| {
            let wall = self.secs_left().min(super::solver::net_secs((10.0 * time_limit).clamp(1.0, 1e6)));
            params.wall_end = Some(std::time::Instant::now() + std::time::Duration::from_secs_f64(wall));
            crate::ticks::budget_guard(time_limit * 1e9)
        });
        let r = super::solve_problem(sub, params, env_str!("ENOMOTO_MIP_SUBMIP_NO_PRESOLVE").is_none());
        self.heur_iters += r.lp_iterations;
        r
    }

    /// 補助 MIP の点 `xs` (元の列 + 違反量の列) の元の列を暫定解として試す。違反が残って解にならなければ、整数列の値を目標に
    /// 固定・伝播し、連続部分を LP で解いて直す
    fn finish_slack_point(&mut self, xs: &[f64]) -> bool {
        let p = self.p;
        let x: Vec<f64> = xs[..p.n].to_vec();
        if self.try_incumbent(x.clone()) {
            return true;
        }
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
        self.fix_and_propagate(&x, &ints)
    }
}

/// 違反量の列を足した補助 MIP (feasRelax 型): `relax(i)` の行 `i` に、下限側の違反 s_lo (a x + s_lo >= lo)・上限側の違反 s_up
/// (a x - s_up <= up) の非負の連続列を (有限な側だけ、この順に) 足す。違反量の係数は行の係数の絶対値の最大 (1e-9 以上) で、
/// 目的は違反量の合計 (元の列の費用は 0)。元の列の範囲は `col_lo`・`col_up`
fn slack_relaxed(p: &MipProblem, mut col_lo: Vec<f64>, mut col_up: Vec<f64>, relax: impl Fn(usize) -> bool) -> MipProblem {
    let mut rows = p.rows.clone();
    let mut cost = vec![0.0; p.n];
    let mut is_int = p.is_int.clone();
    for (i, r) in rows.iter_mut().enumerate() {
        if !relax(i) {
            continue;
        }
        let scale = r.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs())).max(1e-9);
        for (bound, sign) in [(p.row_lo[i], 1.0), (p.row_up[i], -1.0)] {
            if bound.is_finite() {
                r.push((col_lo.len(), sign * scale));
                col_lo.push(0.0);
                col_up.push(f64::INFINITY);
                cost.push(1.0);
                is_int.push(false);
            }
        }
    }
    MipProblem::from_rows(col_lo, col_up, cost, 0.0, 1.0, is_int, rows, p.row_lo.clone(), p.row_up.clone())
}

/// 試作 `ENOMOTO_MIP_VB01` の `c`: 位相順に行のクリーク ([`vb01_cliques`]) も使う (衝突グラフで落ちる長い集合分割・詰め込みの行を入れる)
fn vb01_clq() -> bool {
    env_str!("ENOMOTO_MIP_VB01").is_some_and(|v| v.contains('c'))
}

/// [`Solver::vbounds01_heur`] の型 (締めるか, 目的: 0 見ない・1 良い側だけ・2 悪い側だけ)。SCIP の既定 (feasvariant 6・tightenvariant 7) の順。
const VB01_VARIANTS: [(bool, u8); 5] = [(false, 1), (false, 2), (true, 0), (true, 1), (true, 2)];

fn vb01_label(tight: bool, obj: u8) -> &'static str {
    match (tight, obj) {
        (true, 0) => "VB01 (tight)",
        (true, 1) => "VB01 (tight, best)",
        (true, _) => "VB01 (tight, worst)",
        (false, 1) => "VB01 (loose, best)",
        (false, _) => "VB01 (loose, worst)",
    }
}

/// VB01 のクリーク (SCIP のクリーク表に当たる): 行のうち、0-1 列の文字 (係数が正なら `x = 1`、負なら `x = 0`) のどの 2 つも同時には真に
/// なれない行 (重みの小さい 2 つの和が余裕を超える。集合分割・詰め込みなど)。衝突グラフ ([`super::clique::CliqueGraph`]) は組の辺で持ち、
/// 文字 2000 を超える行・辺 2 万を超える行を落とすので、長い行の含意は入らない (nw04)。クリークは 1 つの物として持ち、深さ優先では
/// SCIP と同じく 1 つのクリークを 1 度だけ展開する ([`vb01_order`])。`lo`・`up` は列の境界。(クリークの文字の並び, 文字ごとのクリークの番号)
pub(super) fn vb01_cliques(p: &MipProblem, lo: &[f64], up: &[f64], fb: &[bool]) -> (Vec<Vec<u32>>, Vec<Vec<u32>>) {
    let mut cl: Vec<Vec<u32>> = Vec::new();
    let mut of_lit: Vec<Vec<u32>> = vec![Vec::new(); 2 * p.n];
    for (i, r) in p.rows.iter().enumerate() {
        if r.len() < 3 {
            continue;
        }
        for (sign, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !b.is_finite() {
                continue;
            }
            let mut minact = 0.0;
            let mut lits: Vec<(f64, u32)> = Vec::new();
            let mut ok = true;
            for &(j, a0) in r {
                let a = sign * a0;
                let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                if !m.is_finite() {
                    ok = false;
                    break;
                }
                minact += m;
                if fb[j] && a != 0.0 {
                    lits.push((a.abs(), if a > 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 }));
                }
            }
            if !ok || lits.len() < 3 {
                continue;
            }
            let slack = b - minact;
            let tol = 1e-9 * (1.0 + b.abs());
            // 重みの小さい 2 つでも余裕を超えれば、どの 2 つも同時には真になれない
            let (mut w1, mut w2) = (f64::INFINITY, f64::INFINITY);
            for &(w, _) in &lits {
                if w < w1 {
                    w2 = w1;
                    w1 = w;
                } else if w < w2 {
                    w2 = w;
                }
            }
            if w1 + w2 <= slack + tol {
                continue;
            }
            let id = cl.len() as u32;
            for &(_, l) in &lits {
                of_lit[l as usize].push(id);
            }
            cl.push(lits.into_iter().map(|(_, l)| l).collect());
        }
    }
    (cl, of_lit)
}

/// VB01 の位相順 (SCIP の topologicalSort): 境界の節点 (文字 `2j` = `x_j` の下限、`2j+1` = 上限) の逆向きのグラフ (a の後続は a を導く文字 =
/// ¬a の衝突グラフの隣と、¬a を含むクリークの他の文字) を、節点の番号の順に深さ優先でたどった帰りがけ順。辺のない節点だけの木は入れない。
/// クリークは SCIP の cliqueexit と同じく、最初に入った節点 u から全員を展開し、2 度目からは u の反対の文字 (u の展開に入らない唯一の
/// 文字) だけを見る (長いクリークでも手間は長さに比例)。`fb[j]`: 自由な 0-1 列か。`cliques`: [`vb01_cliques`] (空でもよい)。
pub(super) fn vb01_order(g: &super::clique::CliqueGraph, fb: &[bool], cliques: &(Vec<Vec<u32>>, Vec<Vec<u32>>)) -> Vec<u32> {
    let n = fb.len();
    let (cl, of_lit) = cliques;
    let empty: Vec<u32> = Vec::new();
    // クリークの出口: 0 = まだ入っていない、e + 1 = 最初に入った節点の反対の文字 e、-1 = 出口も使った
    let mut exit: Vec<i64> = vec![0; cl.len()];
    let mut visited = vec![false; 2 * n];
    let mut order: Vec<u32> = Vec::new();
    // (節点, 組の辺の位置, クリークの位置, クリークの中の位置)
    let mut stack: Vec<(u32, usize, usize, usize)> = Vec::new();
    for s0 in 0..2 * n as u32 {
        if visited[s0 as usize] || !fb[(s0 / 2) as usize] {
            continue;
        }
        stack.push((s0, 0, 0, 0));
        let mut maxstack = 1usize;
        while let Some(top) = stack.last_mut() {
            let a = top.0;
            visited[a as usize] = true;
            let mut next = None;
            let nb = g.neighbors(a ^ 1);
            while top.1 < nb.len() {
                let b = nb[top.1];
                top.1 += 1;
                if fb[(b / 2) as usize] && !visited[b as usize] {
                    next = Some(b);
                    break;
                }
            }
            if next.is_none() {
                let cs = of_lit.get((a ^ 1) as usize).unwrap_or(&empty);
                while top.2 < cs.len() {
                    let c = cs[top.2] as usize;
                    if top.3 == 0 {
                        // このクリークに入るのは初めてか
                        if exit[c] > 0 {
                            let e = (exit[c] - 1) as u32;
                            exit[c] = -1;
                            top.2 += 1;
                            if e != a && !visited[e as usize] && fb[(e / 2) as usize] {
                                next = Some(e);
                                break;
                            }
                            continue;
                        } else if exit[c] == 0 {
                            exit[c] = (a ^ 1) as i64 + 1;
                        } else {
                            top.2 += 1;
                            continue;
                        }
                    }
                    let mem = &cl[c];
                    while top.3 < mem.len() {
                        let b = mem[top.3];
                        top.3 += 1;
                        if b != (a ^ 1) && fb[(b / 2) as usize] && !visited[b as usize] {
                            next = Some(b);
                            break;
                        }
                    }
                    if next.is_some() {
                        break;
                    }
                    top.2 += 1;
                    top.3 = 0;
                }
            }
            if let Some(b) = next {
                stack.push((b, 0, 0, 0));
                maxstack = maxstack.max(stack.len());
                continue;
            }
            stack.pop();
            if maxstack > 1 {
                order.push(a);
            } else {
                visited[a as usize] = false;
            }
        }
    }
    order
}

/// 試作 `ENOMOTO_MIP_VBTIE` (既定では使わない。analysis/perm_vbtie_20261227): [`vb01_order`] を、節点を番号の順でなく `rank` (文字 → 順位) の順に
/// 見る形で回す。根にする順も、隣の文字を見る順も `rank` の順にする。隣の並べ直しは順位の順に配るので手間は辺の数に比例する。
/// (並べた後の順, 触った辺の数)
fn vb01_order_ranked(g: &super::clique::CliqueGraph, fb: &[bool], seq: &[u32]) -> (Vec<u32>, u64) {
    let nl = 2 * fb.len();
    let mut adj: Vec<Vec<u32>> = vec![Vec::new(); nl];
    let mut touched = nl as u64;
    for &a in seq {
        let nb = g.neighbors(a);
        touched += nb.len() as u64;
        for &b in nb {
            adj[b as usize].push(a);
        }
    }
    let mut visited = vec![false; nl];
    let mut order: Vec<u32> = Vec::new();
    let mut stack: Vec<(u32, usize)> = Vec::new();
    for &s0 in seq {
        if visited[s0 as usize] || adj[(s0 ^ 1) as usize].is_empty() {
            continue;
        }
        visited[s0 as usize] = true;
        stack.push((s0, 0));
        while let Some(top) = stack.last_mut() {
            let nb = &adj[(top.0 ^ 1) as usize];
            let a = top.0;
            let mut next = None;
            while top.1 < nb.len() {
                let b = nb[top.1];
                top.1 += 1;
                if !visited[b as usize] {
                    next = Some(b);
                    break;
                }
            }
            if let Some(b) = next {
                visited[b as usize] = true;
                stack.push((b, 0));
            } else {
                stack.pop();
                order.push(a);
            }
        }
    }
    (order, 2 * touched)
}

/// [`vb01_order_ranked`] に渡す、自由な 0-1 列の文字の並び。列の内容の鍵 `ck` ([`crate::presolve::ordkey`]) と `salt` から作る乱数の順。内容の鍵まで同じ文字 (見分けられない列) だけは番号の順が残る
fn vb01_seq(fb: &[bool], ck: &[u64], salt: u64) -> Vec<u32> {
    let mix = crate::presolve::ordkey::mix;
    let mut v: Vec<(u64, u32)> = (0..2 * fb.len() as u32)
        .filter(|&l| fb[(l / 2) as usize])
        .map(|l| (mix(ck[(l / 2) as usize] ^ mix(salt.wrapping_mul(2).wrapping_add((l % 2) as u64).wrapping_add(0x9e37_79b9))), l))
        .collect();
    v.sort_unstable();
    v.into_iter().map(|e| e.1).collect()
}

/// 診断 `ENOMOTO_MIP_VBTIE_DIAG=<回数>` (求解の結果は変えない): 型ごとに、乱数を変えて潜りを何度も回し、
/// 値・手間・その値で pseudoobj が固定できる列の数を 1 行ずつ出す
fn vbtie_diag(p: &MipProblem, g: &super::clique::CliqueGraph, fb: &[bool], ints: &[usize], n_dives: u64, t_lim: f64, seed: u64) {
    let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = (0..p.m).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect();
    let ck = crate::presolve::ordkey::column_keys(p.n, &rows, &p.cost, &p.col_lo, &p.col_up, &p.is_int);
    let mut dom = Domain::new(p);
    dom.add_implications(p.n, &p.conflict_edges);
    if !dom.propagate(p) {
        return;
    }
    let pf = |z: f64| {
        let mut d = Domain::new(p);
        d.add_implications(p.n, &p.conflict_edges);
        d.propagate(p);
        let o = super::vbclq::pseudoobj(p, &mut d, g, z - p.offset);
        (o.fixed, o.slack0)
    };
    {
        let mut u = ck.clone();
        u.sort_unstable();
        let fp = u.iter().fold(0u64, |h, &x| crate::presolve::ordkey::mix(h ^ x));
        u.dedup();
        let ne: usize = (0..2 * p.n as u32).map(|l| g.neighbors(l).len()).sum();
        eprintln!("VBTIE-FP n {} m {} distinct {} fingerprint {fp:016x} edges {ne} conflict_edges {}", p.n, p.m, u.len(), p.conflict_edges.len());
    }
    for k in 0..n_dives {
        let t0 = std::time::Instant::now();
        let (order, touched) = vb01_order_ranked(g, fb, &vb01_seq(fb, &ck, k + 1));
        let t_ord = t0.elapsed().as_secs_f64();
        for (tight, obj) in VB01_VARIANTS {
            let (t1, tk, w0, a0, c0) = (std::time::Instant::now(), crate::ticks::total(), dom.debug_work(), super::domain::act_work(), super::domain::chg_count());
            let (bounds, _, _, log) = vb01_fix_dom(p, &mut dom, &order, tight, obj, ints, &|| false, true);
            let (w1, t_fix, a1, c1) = (dom.debug_work() - w0, t1.elapsed().as_secs_f64(), super::domain::act_work() - a0, super::domain::chg_count() - c0);
            let (mut z, mut st) = (f64::INFINITY, "nofix".to_string());
            if let Some((lo, up)) = bounds {
                let mut sub = p.clone();
                sub.col_lo = lo;
                sub.col_up = up;
                let r = super::solve_problem(&sub, super::solver::MipParams::submip_base(t_lim, 500, seed), true);
                st = format!("{:?}", r.status);
                if let Some(x) = r.x {
                    if p.is_feasible(&x, 1e-6) {
                        z = p.objective(&x);
                    }
                }
            }
            let (nf, sl) = if z.is_finite() { pf(z) } else { (0, f64::NAN) };
            eprintln!(
                "VBTIE-DIAG {k} {} z {z:.8e} pf {nf} slack {sl:.4e} st {st} ticks {:.3e} work {w1} act {a1} chg {c1} touched {touched} t_ord {t_ord:.6} t_fix {t_fix:.6} t_all {:.4} | {log}",
                vb01_label(tight, obj).replace(' ', "_"),
                crate::ticks::total() - tk,
                t1.elapsed().as_secs_f64()
            );
        }
    }
}

/// VB01 の 1 つの型の固定・伝播 (SCIP の applyVboundsFixings): `order` の順に、締める型は節点の文字を真、緩める型は偽に固定して伝播する
/// (目的で選ばない列は飛ばす。費用 >= 0 なら 0 が良い側)。矛盾したら直前の列を反対の値にし、それも矛盾すればやめる (反対にした回数が 10 を
/// 超えたら固定をやめる)。整数列 (`ints`) の固定率と全列の固定率 (SCIP の minintfixingrate・minmipfixingrate) がともに 0.65 以上なら、
/// 固定した後の境界を返す。(境界, 固定がすべて目的の良い側だったか, すべて悪い側だったか, ログの 1 行)。`dom` は戻す。
/// 手間の上限は伝播で非零数 × 20 + 100 万 ([`Solver::fix_then_submip`] と同じ)。`nocap`: この上限を使わない (`ENOMOTO_MIP_VBTIE` の潜り。
/// 残りの予算を `stop` で見る)
pub(super) fn vb01_fix_dom(p: &MipProblem, dom: &mut Domain, order: &[u32], tight: bool, obj: u8, ints: &[usize], stop: &dyn Fn() -> bool, nocap: bool) -> (Option<(Vec<f64>, Vec<f64>)>, bool, bool, String) {
    let (mut all1, mut all2) = (true, true);
    let pos = dom.stack_len();
    let work0 = dom.debug_work();
    let work_cap = if nocap { u64::MAX } else { crate::noconst_pre::or(crate::noconst_pre::Np::WcVb, u64::MAX, 20 * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000) };
    let (mut nback, mut dead, mut nfix) = (0usize, false, 0usize);
    for (k, &a) in order.iter().enumerate() {
        if k % 64 == 0 && (stop() || dom.debug_work() - work0 > work_cap) {
            break;
        }
        let j = (a / 2) as usize;
        if dom.lo[j] + 0.5 > dom.up[j] {
            continue;
        }
        let v = if (a % 2 == 0) == tight { 1.0 } else { 0.0 };
        let best = (p.cost[j] >= 0.0) == (v == 0.0);
        if !best {
            if obj == 1 {
                continue;
            }
            all1 = false;
        }
        if best {
            if obj == 2 {
                continue;
            }
            all2 = false;
        }
        let before = dom.stack_len();
        dom.tighten_lower(p, j, v);
        dom.tighten_upper(p, j, v);
        nfix += 1;
        if dom.propagate(p) {
            continue;
        }
        dom.backtrack_to(p, before);
        nback += 1;
        let w = 1.0 - v;
        dom.tighten_lower(p, j, w);
        dom.tighten_upper(p, j, w);
        if !dom.propagate(p) {
            dead = true;
            break;
        }
        if nback > 10 {
            break;
        }
    }
    if !nocap {
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::WC_VB01, (dom.debug_work() - work0) as f64, work_cap as f64);
    }
    let nfree = ints.iter().filter(|&&j| dom.lo[j] < dom.up[j]).count();
    let fr = 1.0 - nfree as f64 / ints.len().max(1) as f64;
    // 全列の固定率は定義域で固定された列で数える (SCIP はサブ問題の前処理の後で数える)。連続列の多い問題 (neos-5188808-nattai) で、
    // 整数列だけ固定してもサブ MIP の LP が大きく時間切れになっていた
    let frall = (p.n_full() - p.n + (0..p.n).filter(|&j| dom.lo[j] == dom.up[j]).count()) as f64 / p.n_full().max(1) as f64;
    let bounds = (!dead && fr >= 0.65 && frall >= 0.65).then(|| (dom.lo.clone(), dom.up.clone()));
    dom.backtrack_to(p, pos);
    let log = format!("{}: {nfix} fixings, {nback} backtracks{}, fixing rate {fr:.2} (all columns {frall:.2})", vb01_label(tight, obj), if dead { ", infeasible" } else { "" });
    (bounds, all1, all2, log)
}

/// `ENOMOTO_MIP_VB01TICK` (既定、`=0`・`off` で前の形の秒の上限): [`vbounds01_on_problem`] のサブ MIP 1 本の上限を、秒でなく同じ秒の手間
/// (手間 × 1e-9 秒) で数える。秒で切ると、切れる所が走りごとに変わり、その後の PRELCG の予算 (使った手間で決まる) も変わって、
/// neos-4532248-waihi は縮約の結果まで走りごとに分かれていた (analysis/prespeed_20261224 の 6 節)
fn vb01_tick() -> bool {
    env_def!("ENOMOTO_MIP_VB01TICK", "1").is_some()
}

/// [`vbounds01_on_problem`] の 1 つの型のサブ MIP: 固定した境界 `lo`・`up` の問題を、それまでの最良 `best` の値を打ち切り値にして解き、良くなったら
/// `best` に入れて真を返す。`tick_cap` は手間の上限への追加の上限 (`ENOMOTO_MIP_VBTIE` の残りの予算。`None` なら前の形)
#[allow(clippy::too_many_arguments)]
fn vb01_submip(p: &MipProblem, lo: Vec<f64>, up: Vec<f64>, best: &mut Option<(f64, Vec<f64>)>, time_limit: f64, tick_cap: Option<f64>, seed: u64, label: &str, verbose: bool) -> bool {
    let mut sub = p.clone();
    sub.col_lo = lo;
    sub.col_up = up;
    let left = super::presolve_secs_left().unwrap_or(f64::INFINITY);
    let mut params = super::solver::MipParams { cutoff: best.as_ref().map_or(f64::INFINITY, |(z, _)| *z), ..super::solver::MipParams::submip_base(time_limit.min(left), 500, seed) };
    // `ENOMOTO_MIP_VB01TICK` ([`vb01_tick`]): 上限を手間で数え、秒は番人 (全体の残りと、手間の予算の換算の 10 倍の短い方) だけにする
    let tick = vb01_tick() && params.time_limit.is_finite();
    let _budget = tick.then(|| {
        let wall = left.min(super::solver::net_secs((10.0 * params.time_limit).clamp(1.0, 1e6)));
        params.wall_end = Some(std::time::Instant::now() + std::time::Duration::from_secs_f64(wall));
        crate::ticks::budget_guard((params.time_limit * 1e9).min(tick_cap.unwrap_or(f64::INFINITY)))
    });
    let (t_sub, tk_sub) = (std::time::Instant::now(), crate::ticks::total());
    let r = super::solve_problem(&sub, params, true);
    if verbose {
        // どの上限で止まったか (wall: 秒の上限・番人、ticks: 手間の上限、no: 上限の前に終わった)
        let by = if crate::ticks::over() { "ticks" } else if t_sub.elapsed().as_secs_f64() >= params.wall_end.map_or(params.time_limit, |w| w.saturating_duration_since(t_sub).as_secs_f64()) { "wall" } else { "no" };
        eprintln!("MIP:   {}: sub-MIP stopped by the limit: {by}, {:?}, {} nodes, {:.3e} ticks ({:.2}s)", label, r.status, r.nodes, crate::ticks::total() - tk_sub, t_sub.elapsed().as_secs_f64());
    }
    drop(_budget);
    let mut hit = false;
    if let Some(x) = r.x {
        let z = p.objective(&x);
        if p.is_feasible(&x, 1e-6) && best.as_ref().is_none_or(|(b, _)| z < *b) {
            hit = true;
            if verbose {
                eprintln!("MIP:   {}: sub-MIP solution {z:.10e}", label);
            }
            *best = Some((z, x));
        }
    }
    hit
}

/// 試作 `ENOMOTO_MIP_VBTIE=1` (既定では使わない。analysis/perm_vbtie_20261227、HEAD5 の依頼): VB01 の 5 つの型の後に、位相順の同点を列の番号でなく
/// 内容から作る乱数 ([`vb01_seq`]) で崩した潜りを続ける。行・列の並びに頼った当たり (hypothyroid-k1) を減らす
fn vbtie() -> bool {
    env_str!("ENOMOTO_MIP_VBTIE").is_some_and(|v| v != "0" && v != "off")
}

thread_local! {
    /// (求解の始めの手間 [`super::solve_ticks0`], その求解の中で [`vbounds01_on_problem`] が使った手間)
    static VB01_OWN: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((f64::NAN, 0.0)) };
    /// (同上, その求解の中で [`vbtie_dives`] が使った手間 (捨てて時計を戻した分も入る))。前処理のかけ直しで何度も呼ばれるとき、予算は呼び出しごとでなく
    /// 求解の合計で見る (irish-electricity は 3 回の呼び出しのそれぞれで予算を使い切り、合わせて 14 秒を空振りしていた)
    static VBTIE_USED: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((f64::NAN, 0.0)) };
}

/// [`vbtie`] の潜り。固定できる列が 1% 以上増えたときだけ解を残し、ほかは解も手間も元に戻す (後の道筋は札を切ったときと同じ)。止めどきは回数でなく手間と見込みで決める:
/// - n 回独立に引いた後の次の 1 回が新しい最良になる確率は、値の分布によらず 1/(n+1)。得の見込み B に対して B/(n+1) が 1 回の手間 c を越える間続ける
///   ことは、これまでの潜りの手間の合計が B より小さい間続けることと同じ。
/// - B = (求解の始めから VB01 の前までの手間) × (目的の上限で偽にできる文字のうち、今の最良の値ではまだ偽にできない割合)。最良の値がなければ割合は 1、
///   目的の損のある文字がなければ 0 (値が良くなっても pseudoobj は何も固定しない)。良い解が出て固定できる文字が増えるほど早く止まる。
/// - 型は、これまでの手間の合計が一番小さいものを次に回す (型ごとに同じ手間を配る。安い型ほど多く回る)。
#[allow(clippy::too_many_arguments)]
fn vbtie_dives(p: &MipProblem, g: &super::clique::CliqueGraph, fb: &[bool], ints: &[usize], dom: &mut Domain, best: &mut Option<(f64, Vec<f64>)>, skip: (bool, bool), spent: f64, time_limit: f64, seed: u64, verbose: bool) {
    let t0 = std::time::Instant::now();
    // 固定が進まなかったら、解と手間の時計をここに戻す (潜りの後の道筋を、潜りがないときと同じにする)
    let (entry, best0) = (crate::ticks::snap(), best.clone());
    let nnz: usize = p.rows.iter().map(|r| r.len()).sum();
    // 文字を真にしたときの目的の損 (自分 + 衝突して偽になる列。[`super::vbclq::pseudoobj`] と同じ数え方。同じ列の両側と衝突する分の無限大は見ない)
    let (cost, cconst, _) = super::vbclq::spread_cost(p);
    let side = |l: u32| if l % 2 == 0 { cost[(l / 2) as usize].max(0.0) } else { (-cost[(l / 2) as usize]).max(0.0) };
    let mut loss: Vec<f64> = (0..2 * p.n as u32)
        .filter(|&l| fb[(l / 2) as usize] && dom.lo[(l / 2) as usize] < dom.up[(l / 2) as usize])
        .map(|l| side(l) + g.neighbors(l).iter().filter(|&&m| m / 2 != l / 2 && dom.lo[(m / 2) as usize] < dom.up[(m / 2) as usize]).map(|&m| side(m ^ 1)).sum::<f64>())
        .filter(|&d| d > 1e-9)
        .collect();
    let minobj: f64 = cconst + (0..p.n).map(|j| if cost[j] > 0.0 { cost[j] * dom.lo[j] } else if cost[j] < 0.0 { cost[j] * dom.up[j] } else { 0.0 }).sum::<f64>();
    if loss.is_empty() || !minobj.is_finite() {
        if verbose {
            eprintln!("MIP:   VBTIE: no literal can be fixed by an objective bound: not used");
        }
        return;
    }
    loss.sort_by(f64::total_cmp);
    // 目的の上限で固定できる列は、固定されていない列のうち多くても `share`。残りの求解のうち潜りで減らせる分もそこまでと見て、予算に掛ける
    // (掛けないと、固定できる列が 3% しかない neos8 で潜りが 400 回・0.9 秒続いた)
    let nfree = (0..p.n).filter(|&j| dom.lo[j] < dom.up[j]).count().max(1) as f64;
    let share = (loss.len() as f64 / nfree).min(1.0);
    let nfix = |best: &Option<(f64, Vec<f64>)>| best.as_ref().map_or(0, |(z, _)| loss.len() - loss.partition_point(|&d| d <= z - p.offset - minobj + 1e-9 * z.abs().max(1.0)));
    let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = (0..p.m).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect();
    let ck = crate::presolve::ordkey::column_keys(p.n, &rows, &p.cost, &p.col_lo, &p.col_up, &p.is_int);
    drop(rows);
    let variants: Vec<(bool, u8)> = VB01_VARIANTS.into_iter().filter(|&(_, o)| !(o == 1 && skip.0 || o == 2 && skip.1)).collect();
    let mut used_v = vec![0.0f64; variants.len()];
    // 内容の鍵を作る手間 (行列を 3 往復)
    let solve0 = super::solve_ticks0();
    let mut used = 6.0 * nnz as f64 + Some(VBTIE_USED.with(|c| c.get())).filter(|u| u.0 == solve0).map_or(0.0, |u| u.1);
    let (z0, f0) = (best.as_ref().map_or(f64::INFINITY, |b| b.0), nfix(best));
    let (mut n, mut nhit) = (0u64, 0u64);
    let w_act = tunable!("ENOMOTO_T_MIP_VBTIE_WACT", 6.0, f64);
    let w_scan = tunable!("ENOMOTO_T_MIP_VBTIE_WSCAN", 1.0, f64);
    let w_chg = tunable!("ENOMOTO_T_MIP_VBTIE_WCHG", 60.0, f64);
    let w_edge = tunable!("ENOMOTO_T_MIP_VBTIE_WEDGE", 6.0, f64);
    let mut why = "budget";
    loop {
        let limit = tunable!("ENOMOTO_T_MIP_VBTIE_MULT", 1.0, f64) * spent * share * (1.0 - nfix(best) as f64 / loss.len() as f64);
        if used >= limit {
            break;
        }
        if super::presolve_stop() {
            why = "stop";
            break;
        }
        let k = (0..variants.len()).min_by(|&a, &b| used_v[a].total_cmp(&used_v[b])).unwrap();
        let (tight, obj) = variants[k];
        let tk = crate::ticks::total();
        n += 1;
        let (order, touched) = vb01_order_ranked(g, fb, &vb01_seq(fb, &ck, crate::presolve::ordkey::mix(seed.wrapping_add(n << 20))));
        // 固定の手間は、実際にした活動量の更新・境界の変更と、小さい重みの行の走査で数える (重みは P58 の 28 問の実時間に合わせた、README)。伝播の手間の時計 (`PROP`) は余裕で省いた行も走査したものとして数え、ここでは実時間の
        // 10 倍以上になるので、固定の前に戻してこの数えを足す
        let (snap, a0, c0, s0) = (crate::ticks::snap(), super::domain::act_work(), super::domain::chg_count(), dom.debug_work());
        let fix_cost = |scan: u64| w_scan * (scan - s0) as f64 + w_act * (super::domain::act_work() - a0) as f64 + w_chg * (super::domain::chg_count() - c0) as f64;
        let edge = w_edge * touched as f64;
        let (bounds, _, _, _) = vb01_fix_dom(p, dom, &order, tight, obj, ints, &|| super::presolve_stop() || fix_cost(super::domain::scan_work()) + edge > limit - used, true);
        let mut own = edge + fix_cost(dom.debug_work());
        crate::ticks::restore(&snap);
        if let Some((lo, up)) = bounds {
            // 問題の写しの手間
            own += nnz as f64;
            if vb01_submip(p, lo, up, best, time_limit, Some(limit - used), seed, vb01_label(tight, obj), false) {
                nhit += 1;
                if verbose {
                    eprintln!("MIP:   VBTIE: dive {n} {}: {:.10e}, {} of {} literals fixable ({:.2}s)", vb01_label(tight, obj), best.as_ref().map_or(0.0, |b| b.0), nfix(best), loss.len(), t0.elapsed().as_secs_f64());
                }
            }
        }
        let c = crate::ticks::total() - tk + own;
        crate::ticks::add(crate::ticks::PROP, (own / crate::ticks::weights()[crate::ticks::PROP].max(1e-9)) as u64);
        used += c;
        used_v[k] += c;
    }
    VBTIE_USED.with(|c| c.set((solve0, used)));
    // 固定できる列が増えない (列の 1% 未満) 解は、上限だけ下がっても後の探索を速くせず、道筋を変えるだけだった
    // (misc07・drayage-25-23・neos-860300 の並べ替え 9 通りの平均で 1.05〜1.09 倍遅い、README)。解ごと捨てて元の道に戻す
    let (z1, f1) = (best.as_ref().map_or(f64::INFINITY, |b| b.0), nfix(best));
    let keep = (f1 - f0.min(f1)) as f64 >= tunable!("ENOMOTO_T_MIP_VBTIE_KEEP", 0.01, f64) * nfree;
    if !keep {
        crate::ticks::restore(&entry);
        *best = best0;
    }
    if verbose {
        eprintln!(
            "MIP:   VBTIE: {n} dives, {nhit} improvements, {z0:.10e} -> {z1:.10e}, fixable literals {f0} -> {f1} of {}, {used:.3e} ticks (before VB01 {spent:.3e}, share {share:.3}), stopped by {why}, {} ({:.2}s)",
            loss.len(),
            if keep { "kept" } else { "dropped" },
            t0.elapsed().as_secs_f64()
        );
    }
}

/// [`Solver::vbounds01_heur`] を Solver を作らずに問題 `p` (前処理の後) の上で回す (SCIP-GATE の `ENOMOTO_MIP_VBCLQ=e` が前処理の
/// LP probing の前に呼ぶ)。定義域は `p` の境界 + 含意 `conflict_edges`、衝突グラフは行と `conflict_edges` から作り、サブ MIP は
/// [`super::solve_problem`] (500 ノード、1 本 `time_limit` 秒まで、それまでの最良の値を打ち切り値に) で解く。
/// 見つけた最良の実行可能解 (目的値 (最小化形、定数項込み), `p` の列の空間の値) を返す。
pub(crate) fn vbounds01_on_problem(p: &MipProblem, verbose: bool, time_limit: f64, seed: u64) -> Option<(f64, Vec<f64>)> {
    let t0 = std::time::Instant::now();
    // [`vbtie_dives`] の予算: ここまでの手間から、同じ求解の前の回の VB01 (と潜り) の手間を除いたもの
    let (tk0, solve0) = (crate::ticks::total(), super::solve_ticks0());
    let own0 = VB01_OWN.with(|c| c.get());
    let own0 = if own0.0 == solve0 { own0.1 } else { 0.0 };
    let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0).collect();
    // 前処理の期限・止めの合図 ([`super::presolve_stop`]) を、グラフを作る途中・固定の途中・変種の間で見る。止めたらそこまでの解を返す
    // (サブ MIP の時間の上限も前処理の期限までの残りで切る。analysis/hybrid_20261202 35 節)
    let g = super::clique::CliqueGraph::build_with_stop(p.n, &p.rows, &p.row_lo, &p.row_up, &binary, &p.col_lo, &p.col_up, &p.conflict_edges, &super::presolve_stop)?;
    let fb: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0).collect();
    let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && p.col_lo[j] < p.col_up[j]).collect();
    let cliques = if vb01_clq() { vb01_cliques(p, &p.col_lo, &p.col_up, &fb) } else { Default::default() };
    let order = vb01_order(&g, &fb, &cliques);
    if ints.is_empty() || (order.len() as f64) < 0.65 * ints.len() as f64 {
        if verbose {
            eprintln!("MIP:   VB01: {} bound nodes in the implication graph < 0.65 x {} free integer columns: not used", order.len(), ints.len());
        }
        return None;
    }
    let mut dom = Domain::new(p);
    dom.add_implications(p.n, &p.conflict_edges);
    if !dom.propagate(p) {
        return None;
    }
    let mut best: Option<(f64, Vec<f64>)> = None;
    let (mut skip1, mut skip2) = (false, false);
    let stop = super::presolve_stop;
    // 試作 `ENOMOTO_MIP_VBCLQ` の `g` (既定オフ、analysis/hybrid_20261202 36 節): 解が出た後は、サブ MIP を回した変種が解を良くしなければ、
    // 次の変種のサブ MIP は回さない (解が出るまでは回す)。1 本の時間の上限 × 変種の数 (時間の上限の 5% × 5 本) という決め打ちの取り分の代わりに、
    // 当たり続ける間だけ続ける形 (割合を置かない)
    let gate = super::solver::vbclq().is_some_and(|v| v.contains('g'));
    let mut last_hit = true;
    for (tight, obj) in VB01_VARIANTS {
        if (obj == 1 && skip1) || (obj == 2 && skip2) {
            continue;
        }
        if super::presolve_stop() {
            break;
        }
        // 解がまだなければ止めない (最初の変種が外れて後の変種が見つける問題がある: splice1k1 は 1 本目が外れ、後の変種が −121 を出す。
        // 1 本目で止めると −3 で終わった)。解が出た後は、前のサブ MIP が良くしなかったら止める
        if gate && best.is_some() && !last_hit {
            if verbose {
                eprintln!("MIP:   VB01: the previous sub-MIP did not improve the solution; the remaining variants are skipped (VBCLQ g)");
            }
            break;
        }
        let (bounds, all1, all2, log) = vb01_fix_dom(p, &mut dom, &order, tight, obj, &ints, &stop, false);
        if verbose {
            eprintln!("MIP:   {log}");
        }
        if obj == 0 {
            skip1 = all1;
            skip2 = all2;
        }
        let Some((lo, up)) = bounds else { continue };
        last_hit = vb01_submip(p, lo, up, &mut best, time_limit, None, seed, vb01_label(tight, obj), verbose);
    }
    if vbtie() && !super::presolve_stop() {
        vbtie_dives(p, &g, &fb, &ints, &mut dom, &mut best, (skip1, skip2), (tk0 - solve0 - own0).max(0.0), time_limit, seed, verbose);
    }
    VB01_OWN.with(|c| c.set((solve0, own0 + (crate::ticks::total() - tk0).max(0.0))));
    if let Some(k) = env_str!("ENOMOTO_MIP_VBTIE_DIAG").and_then(|v| v.parse::<u64>().ok()) {
        vbtie_diag(p, &g, &fb, &ints, k, time_limit, seed);
    }
    if verbose {
        eprintln!("MIP: VB01 on the presolved problem: {} ({:.2}s)", best.as_ref().map_or("none".to_string(), |(z, _)| format!("{z:.10e}")), t0.elapsed().as_secs_f64());
    }
    best
}

#[cfg(test)]
mod tests {
    use super::*;

    /// [`vbounds01_on_problem`]: 0-1 列 4 本、含意 x0 <= x1・クリーク x2 + x3 <= 1・被覆 x1 + x2 >= 1 の問題で、実行可能な解を返す
    #[test]
    fn vb01_on_problem_finds_feasible() {
        let inf = f64::INFINITY;
        let rows = vec![vec![(0, 1.0), (1, -1.0)], vec![(2, 1.0), (3, 1.0)], vec![(1, 1.0), (2, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![-1.0, 0.0, 0.0, -1.0], 0.0, 1.0, vec![true; 4], rows, vec![-inf, -inf, 1.0], vec![0.0, 1.0, inf]);
        let (z, x) = vbounds01_on_problem(&p, false, 10.0, 0).expect("VB01 should find a solution");
        assert!(p.is_feasible(&x, 1e-9));
        assert!((p.objective(&x) - z).abs() <= 1e-9);
    }

    /// `ENOMOTO_MIP_VBTIE` の並び ([`vb01_seq`]・[`vb01_order_ranked`]): 列を並べ替えた同じ問題では、同じ列の並びになる
    #[test]
    fn vbtie_order_follows_the_columns_under_permutation() {
        let inf = f64::INFINITY;
        let (n, cost) = (6usize, [1.0, -2.0, 3.0, -4.0, 5.0, -6.0]);
        let rows = [vec![(0, 1.0), (1, 1.0)], vec![(1, 1.0), (2, -1.0)], vec![(2, 1.0), (3, 1.0), (4, 1.0)], vec![(4, 1.0), (5, -1.0)], vec![(0, 1.0), (5, 1.0)]];
        let up = [1.0, 0.0, 1.0, 0.0, 1.0];
        let run = |perm: &[usize]| {
            // 新しい列 q = 元の列 perm[q]
            let mut inv = vec![0usize; n];
            perm.iter().enumerate().for_each(|(q, &j)| inv[j] = q);
            let r: Vec<Vec<(usize, f64)>> = rows.iter().map(|r| { let mut v: Vec<(usize, f64)> = r.iter().map(|&(j, a)| (inv[j], a)).collect(); v.sort_by_key(|e| e.0); v }).collect();
            let c: Vec<f64> = perm.iter().map(|&j| cost[j]).collect();
            let g = super::super::clique::CliqueGraph::build(n, &r, &[-inf; 5], &up, &[true; 6], &[0.0; 6], &[1.0; 6]);
            let kr: Vec<(Vec<(usize, f64)>, f64, f64)> = r.iter().zip(up).map(|(r, u)| (r.clone(), -inf, u)).collect();
            let ck = crate::presolve::ordkey::column_keys(n, &kr, &c, &[0.0; 6], &[1.0; 6], &[true; 6]);
            let o = vb01_order_ranked(&g, &[true; 6], &vb01_seq(&[true; 6], &ck, 7)).0;
            o.into_iter().map(|l| 2 * perm[(l / 2) as usize] as u32 + l % 2).collect::<Vec<u32>>()
        };
        let a = run(&[0, 1, 2, 3, 4, 5]);
        assert!(a.len() >= 6);
        assert_eq!(a, run(&[3, 5, 0, 2, 1, 4]));
    }
}

/// 診断用 `ENOMOTO_MIP_LPFACE_COUNT=<ファイル>`: 試作 `ENOMOTO_MIP_LPFACE` のサブ MIP の結果を 1 行ずつ足す (fuzz で `r` の道を通る回数を数える)
pub(super) fn lpface_count(line: &str) {
    if let Some(f) = env_str!("ENOMOTO_MIP_LPFACE_COUNT") {
        use std::io::Write;
        if let Ok(mut w) = std::fs::OpenOptions::new().create(true).append(true).open(f) {
            let _ = writeln!(w, "{line}");
        }
    }
}

/// 試作 `ENOMOTO_MIP_LOCKS_EXACT` (既定オフ、analysis/deep_puriri_20261203): locks の固定を 1 本ずつ積み、固定率が目標を越える 1 本は戻す
/// ([`super::solver::Solver::fix_then_submip`] の中)
fn locks_exact() -> bool {
    env_str!("ENOMOTO_MIP_LOCKS_EXACT").is_some_and(|v| v != "0" && v != "off")
}

/// 試作 `ENOMOTO_MIP_LOCKS_IMPL` (既定オフ、analysis/deep_puriri_20261203): locks の固定の伝播に前処理の含意 (`conflict_edges`) も使う
/// (`ENOMOTO_MIP_GAP4` の `k` のうちこの部分だけ。固定率を半分にするやり直しはしない)。neos-3216931-puriri では、行の伝播だけでは
/// 含意と矛盾する固定を積み、locks のサブ MIP が根ですぐ実行不能になっていた (GAP4=k では 3 種とも locks が解を出した)
fn locks_impl() -> bool {
    env_str!("ENOMOTO_MIP_LOCKS_IMPL").is_some_and(|v| v != "0" && v != "off")
}

/// 試作 `ENOMOTO_MIP_LOCKS_WHY` (既定オフ、analysis/deep_puriri_20261203): locks の固定を積んだ後、その境界の LP が実行不能なら、
/// Farkas の証明を衝突解析で決定に戻した組に出てきた固定だけを外して積み直す (外した固定は二度と積まない)
fn locks_why() -> bool {
    env_str!("ENOMOTO_MIP_LOCKS_WHY").is_some_and(|v| v != "0" && v != "off")
}
