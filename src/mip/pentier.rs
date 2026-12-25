//! `ENOMOTO_MIP_PENTIER` (既定 `p`、`0`・`off` で前の形。analysis/pentier_20261224、利用者の案): 罰金の列を費用の大きい段から下限に固定して、
//! 短い試しをする主ヒューリスティクス。既定は前処理の後・根の LP の前の FJ (`p`) だけで、根の LP の直後 (カットの前) の試し (`t`・`f`・`l`・`r`) は試作。
//!
//! 罰金の列 = 費用が正 (最小化形) で根の LP が下限に置き、上げると緩む行があって、上げるのを止める行がない列 ([`pen_tiers`])。連続・一般整数・0-1 を問わない。
//! 解探しは、連続の罰金の列を最後の LP に任せるか LP 解の値に引かれるので、罰金を払った悪い解に落ちやすい (trento1)。
//!
//! - **段:** 費用の大きい順に、同じ費用の列を 1 段にする。上から 1・2・4… 段と倍に固定し、成り立たなければ (伝播の矛盾・LP の実行不能・LP の値が
//!   打ち切り値を超える) 成り立った所との間を二分する。固定を足すほど LP の値は悪くなるだけなので、成り立つかは段の数について単調。
//! - **1 回の試し:** 固定と伝播 → `t` [`Solver::trivial`] の 4 種 → `f` FJ・Local-MIP (今の暫定解より良い最初の解まで。
//!   連続列は整数列を固定した LP で解き直す。`l` もあれば上限の半分まで) → `l` 今の基底からの LP と丸め。最後に `r` = 成り立った最も多い段の LP 解で RENS を 1 回。値の文字で選び、`1` は全部。
//! - **手間:** 決め打ちの秒はなく、手間の時計 ([`crate::ticks`]) で数える。試しに使ってよい手間は、それまでの手間 × 当たる見込み × 重み ([`credit`])。
//!   重み = 1 − 1 / (費用の隣の段との比の最大) ([`gap_weight`])。罰金らしい大きな隙間があれば 1 に近く、段が 1 つなら 0 で何もしない。
//!   根の LP の後の 1 回の上限は、根の LP の手間とその残りの小さい方。RENS は残りだけ。
//!   文字 `x` (確かめ用) は重みを見ない (根の LP の後は 1 回 1 手間秒まで使う。fuzz の小さい問題でも全部の道を通すため)。
//! - **`p` (前処理の中):** 前処理の後・根の LP の前に、元の問題で同じ段の試しを FJ だけで回す ([`pre_fj`])。根の LP を待たず、前処理が消す高い費用の列も見える。
//! - 見つけた解は暫定解に試すだけで、固定は試しごとに全部戻す (下界・枝刈りには使わない)。

use super::lp::LpStatus;
use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;

/// `ENOMOTO_MIP_PENTIER` の文字 `c` が入っているか (既定 `p`。`1` は `x` のほか全部、`0`・`off` は何も入らない)
fn on(c: char) -> bool {
    env_def!("ENOMOTO_MIP_PENTIER", "p").is_some_and(|v| v.contains(c) || (v == "1" && c != 'x'))
}

/// 根の LP の直後の部品 (`t`・`f`・`l`・`r`) を使うか。既定 (`p` だけ) では、根の LP の後は何もしない
/// (固定と伝播だけでも手間を数え、`p` の試しが走らない問題の道を変えうる)
pub(crate) fn root_on() -> bool {
    ['t', 'f', 'l', 'r'].iter().any(|&c| on(c))
}

/// 罰金の列の段 (費用の大きい順。各段は列の番号の昇順)。`lo`・`up` は今の境界、`x` は根の LP の解。
/// 罰金の列 = 費用が正・`x` で下限にあり、上げると緩む行があって、上げるのを止める行がないもの。止める行 = 上げると締まる向きで、`x` でもう
/// 余裕のない行だけを数える (前処理の後の trento1 では、罰金の列が全部、余裕の大きい予算の行 `費用 + ... <= 1e10` にも出る)。
/// 等式は 1 行だけなら緩む行に数える (上げた分を行のほかの列が吸う。trento1)
/// 根の LP の前 (`x` = `None`) は、上げると締まる行をどれも止める行に数える。ただし、目的値が `z` 以下の解では効かない行 ([`cost_implied`]) は除く
pub(crate) fn pen_tiers(p: &MipProblem, lo: &[f64], up: &[f64], x: Option<&[f64]>, z: f64) -> Vec<(f64, Vec<usize>)> {
    // `z` と、境界だけで決まる目的値の下限との差
    let dz = z - p.offset - (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| p.cost[j] * if p.cost[j] > 0.0 { lo[j] } else { up[j] }).sum::<f64>();
    // `x` で余裕のない側 (下, 上)
    let tight: Vec<(bool, bool)> = p
        .rows
        .iter()
        .enumerate()
        .map(|(i, r)| {
            let Some(x) = x else { return (p.row_lo[i].is_finite(), p.row_up[i].is_finite() && !cost_implied(p, lo, i, dz)) };
            let act: f64 = r.iter().map(|&(j, a)| a * x[j]).sum();
            let at = |b: f64, d: f64| b.is_finite() && d <= 1e-6 * b.abs().max(1.0);
            (at(p.row_lo[i], act - p.row_lo[i]), at(p.row_up[i], p.row_up[i] - act))
        })
        .collect();
    let pen = |j: usize| -> bool {
        if p.cost[j] <= 0.0 || !lo[j].is_finite() || lo[j] >= up[j] || x.is_some_and(|x| x[j] > lo[j] + 1e-7) {
            return false;
        }
        let (mut relax, mut eq) = (0usize, 0usize);
        for &(i, a) in &p.cols[j] {
            if p.row_lo[i] == p.row_up[i] {
                eq += 1;
            } else if if a > 0.0 { tight[i].1 } else { tight[i].0 } {
                return false;
            } else if if a > 0.0 { p.row_lo[i].is_finite() } else { p.row_up[i].is_finite() } {
                relax += 1;
            }
        }
        eq <= 1 && relax + eq > 0
    };
    let mut c: Vec<usize> = (0..p.n).filter(|&j| pen(j)).collect();
    c.sort_by(|&a, &b| p.cost[b].total_cmp(&p.cost[a]).then(a.cmp(&b)));
    let mut out: Vec<(f64, Vec<usize>)> = Vec::new();
    for j in c {
        match out.last_mut() {
            // 丸めの誤差だけの違いは同じ費用とみなす
            Some((t, v)) if p.cost[j] >= *t * (1.0 - 1e-9) => v.push(j),
            _ => out.push((p.cost[j], vec![j])),
        }
    }
    out
}

/// 目的値が下限 + `dz` 以下の解なら行 `i` の上限が必ず成り立つか: 費用が正の列だけの行で、(係数 / 費用) の最大 r について、行の活動量は
/// 下限での値 + r `dz` を超えない (例: 予算の行 `費用 + ... <= 1e10`)
fn cost_implied(p: &MipProblem, lo: &[f64], i: usize, dz: f64) -> bool {
    let (mut act, mut r) = (0.0f64, 0.0f64);
    for &(j, a) in &p.rows[i] {
        if a > 0.0 {
            if p.cost[j] <= 0.0 {
                return false;
            }
            r = r.max(a / p.cost[j]);
        }
        // 係数が負の列も、下限で活動量が最も大きい
        act += a * lo[j];
    }
    let v = act + r * dz;
    v.is_finite() && v <= p.row_up[i]
}

/// 部品 `p` を使うか
pub(crate) fn pre_on() -> bool {
    on('p')
}

/// 部品 `p`: 前処理の後・根の LP の前に、元の問題 `p` で罰金の列を費用の大きい段から下限に固定して FJ・Local-MIP を回す (固定した問題の解は元の問題の解)。
/// 前処理が高い費用の列を消して費用をほかの列に移すと、前処理の後では段が見えない (neos-935234 の費用 1000 の 139 列) ので、元の問題を使う。
/// 1 回の試しは、今の解の値 `z_start` と前の試しの解より良い最初の解まで。手間は取り分の残り ([`credit`]) と `cap` 秒分まで。良い解があれば返す
pub(crate) fn pre_fj(p: &MipProblem, z_start: f64, cap: f64, seed: u64, verbose: bool) -> Option<Vec<f64>> {
    let tiers = pen_tiers(p, &p.col_lo, &p.col_up, None, z_start);
    if tiers.is_empty() {
        return None;
    }
    let w = if on('x') { 1.0 } else { gap_weight(&tiers) };
    if w <= 0.0 {
        return None;
    }
    let snap = crate::ticks::snap();
    let (t0, tk0) = (std::time::Instant::now(), crate::ticks::total());
    let (mut n, mut hit, mut ok, mut bad, mut best) = (0usize, 0usize, 0usize, None, None::<Vec<f64>>);
    let mut note: Vec<String> = Vec::new();
    // 最初は罰金と普通の費用の境目の段 ([`gap_k`])。そこからは倍に足すか二分する
    while let Some(k) = if n == 0 { Some(gap_k(&tiers)) } else { next_k(ok, bad, tiers.len()) } {
        let tk = crate::ticks::total();
        let left = credit(w, n, hit, tk - tk0, tk0).min(cap * 1e9 - (tk - tk0));
        if left <= 0.0 {
            note.push("budget".to_string());
            break;
        }
        let mut up = p.col_up.clone();
        for &j in tiers[..k].iter().flat_map(|t| &t.1) {
            up[j] = p.col_lo[j];
        }
        let z = best.as_deref().map_or(z_start, |x| p.objective(x));
        let x = run_fj(p, &p.col_lo, &up, left * 1e-9, cap - t0.elapsed().as_secs_f64(), seed, z).filter(|x| p.is_feasible(x, 1e-6));
        n += 1;
        let took = crate::ticks::total() - tk;
        match x {
            Some(x) => {
                note.push(format!("{k}:{:.6e} ({took:.2e})", p.objective(&x)));
                hit += 1;
                ok = k;
                best = Some(x);
            }
            None => {
                note.push(format!("{k}:none ({took:.2e})"));
                bad = Some(k);
            }
        }
    }
    if verbose && crate::diag_on() {
        eprintln!(
            "MIP: PENTIER P: {} penalty columns in {} tiers (cost {:.4e} .. {:.4e}, weight {w:.3}); trials {n} hits {hit} [{}]; objective {z_start:.6e} -> {:.6e}; ticks {:.3e} (before {tk0:.3e}) {:.3}s",
            tiers.iter().map(|t| t.1.len()).sum::<usize>(),
            tiers.len(),
            tiers[0].0,
            tiers[tiers.len() - 1].0,
            note.join(" "),
            best.as_deref().map_or(z_start, |x| p.objective(x)),
            crate::ticks::total() - tk0,
            t0.elapsed().as_secs_f64()
        );
    }
    // 試しの手間は、このスレッドの手間の合計に残さない。残すと、「ここまでの手間」に対する割合で決める枠 (LCG の出番など) がずれ、
    // 試しが外れても後の道が変わる (30n20b8 の種 1。analysis/pentier_20261224 の 10 節)
    crate::ticks::restore(&snap);
    best
}

/// 範囲 `lo`・`up` で FJ・Local-MIP を、目的値 `z` より良い最初の解まで、手間の時計で `cap` 秒分まで回す。手間の時計は実時間とずれる
/// (buildingenergy では LP の約 1/8 の速さで進む) ので、今から実時間で `wall` 秒たったら見張りが止める (それまでは道筋に触らない)
fn run_fj(p: &MipProblem, lo: &[f64], up: &[f64], cap: f64, wall: f64, seed: u64, z: f64) -> Option<Vec<f64>> {
    use std::sync::atomic::{AtomicBool, Ordering};
    let stop = AtomicBool::new(false);
    let found: std::sync::Mutex<Option<Vec<f64>>> = std::sync::Mutex::new(None);
    let on_sol = |x: &[f64]| {
        if z == f64::INFINITY || p.objective(x) < z - 1e-9 * z.abs().max(1.0) {
            *found.lock().unwrap() = Some(x.to_vec());
            stop.store(true, Ordering::Relaxed);
        }
    };
    let stall = super::heuristics::MIX_STALL.with(|c| c.replace(0.0));
    let clock = crate::ticks::vclock();
    crate::ticks::set_vclock(true);
    std::thread::scope(|s| {
        let (tx, rx) = std::sync::mpsc::channel::<()>();
        if wall.is_finite() {
            let stop = &stop;
            s.spawn(move || {
                if rx.recv_timeout(crate::cancel::secs(wall)) == Err(std::sync::mpsc::RecvTimeoutError::Timeout) {
                    stop.store(true, Ordering::Relaxed);
                }
            });
        }
        let _ = super::heuristics::fj_lmip_mix(p, lo, up, cap, seed ^ 0x9E37_79B9_7F4A_7C15, &stop, &on_sol);
        // 見張りを終わらせる
        drop(tx);
    });
    crate::ticks::set_vclock(clock);
    super::heuristics::MIX_STALL.with(|c| c.set(stall));
    found.into_inner().unwrap()
}

/// 当たり外れの試しにあと払ってよい手間: `t_other` (それまでのほかの手間) × 当たる見込み (hit + ½) / (n + 1) × 重み `w` から、使った手間 `t` を
/// 引いたもの (負なら 0)。最初の 1 回は `t_other` × `w` / 2、当たり続けても `t_other` × `w` を超えない
fn credit(w: f64, n: usize, hit: usize, t: f64, t_other: f64) -> f64 {
    (w * (hit as f64 + 0.5) / (n as f64 + 1.0) * t_other.max(0.0) - t).max(0.0)
}

/// 試しの手間の重み: 1 − 1 / (段の費用の隣との比の最大)。段が 1 つなら 0。境の値を置かず、比に応じて続けて変わる
fn gap_weight(tiers: &[(f64, Vec<usize>)]) -> f64 {
    1.0 - 1.0 / tiers.windows(2).map(|w| w[0].0 / w[1].0).fold(1.0, f64::max)
}

/// 次に試す段の数 (`ok` = 成り立った最大、`bad` = 成り立たなかった最小、なければ `None`)。もうなければ `None`
fn next_k(ok: usize, bad: Option<usize>, total: usize) -> Option<usize> {
    match bad {
        None if ok >= total => None,
        None => Some((2 * ok).clamp(1, total)),
        Some(b) if b <= ok + 1 => None,
        Some(b) => Some(ok + (b - ok) / 2),
    }
}

/// 費用の隣との比がいちばん大きい隙間より上の段の数 (同じ比が並べば費用の小さい側。段が 1 つなら 1)。罰金と普通の費用の境目の見立て
fn gap_k(tiers: &[(f64, Vec<usize>)]) -> usize {
    let mut best = (tiers.len().min(1), 1.0f64);
    for k in 1..tiers.len() {
        let r = tiers[k - 1].0 / tiers[k].0;
        if r >= best.1 * (1.0 - 1e-3) {
            best = (k, r.max(best.1));
        }
    }
    best.0
}

/// 1 回の試しの結果
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Trial {
    /// 固定が成り立つ (`l` なら LP も解けた)
    Fits,
    /// 固定が成り立たない (伝播の矛盾・LP の実行不能か打ち切り値超え)
    Fails,
    /// 手間の上限か数値の理由で分からない
    Unknown,
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 根の LP の直後に 1 回呼ぶ (`x` = 根の LP の解)。暫定解が良くなったら真
    pub(super) fn pentier(&mut self, x: &[f64]) -> bool {
        self.hs_run("pentier", |s| s.pentier_hs(x))
    }

    fn pentier_hs(&mut self, x: &[f64]) -> bool {
        if x.len() < self.p.n {
            return false;
        }
        let tiers = pen_tiers(self.p, &self.dom.lo, &self.dom.up, Some(&x[..self.p.n]), f64::INFINITY);
        if tiers.is_empty() {
            return false;
        }
        // `x`: 重みと取り分を見ない (確かめ用。`1` には入らない)
        let free = on('x');
        let w = gap_weight(&tiers);
        if !free && w <= 0.0 {
            return false;
        }
        let ncol: usize = tiers.iter().map(|t| t.1.len()).sum();
        let ncont = tiers.iter().flat_map(|t| &t.1).filter(|&&j| !self.p.is_int[j]).count();
        let obj = |s: &Self| s.incumbent.as_ref().map(|(z, _)| *z);
        let z_start = obj(self);
        let (tk0, unit) = (crate::ticks::total(), self.root_lp_ticks.max(1.0));
        let (mut n, mut hit, mut ok, mut bad) = (0usize, 0usize, 0usize, None);
        // 成り立った最も多い段の LP 解 (RENS に使う)
        let mut x_ok: Option<Vec<f64>> = None;
        let mut note: Vec<String> = Vec::new();
        while let Some(k) = next_k(ok, bad, tiers.len()) {
            let used = crate::ticks::total() - tk0;
            let left = if free { 1e9 } else { unit.min(credit(w, n, hit, used, tk0)) };
            if self.time_up() || left <= 0.0 {
                note.push("budget".to_string());
                break;
            }
            let z0 = obj(self);
            let fix: Vec<usize> = tiers[..k].iter().flat_map(|t| t.1.iter().copied()).collect();
            let (r, xl) = {
                let _b = crate::ticks::budget_guard(left);
                self.pentier_trial(&fix)
            };
            n += 1;
            let better = obj(self) != z0;
            hit += better as usize;
            note.push(format!("{k}:{r:?}{}", if better { "*" } else { "" }));
            match r {
                Trial::Fits => {
                    ok = k;
                    x_ok = xl.or(x_ok);
                }
                Trial::Fails => bad = Some(k),
                Trial::Unknown => break,
            }
        }
        // 最後の形で RENS を 1 回 (今のスレッドで。固定は定義域に置くだけで、サブ MIP が自分の LP を作る)
        if let Some(xl) = x_ok.filter(|_| on('r') && !self.time_up()) {
            let left = if free { 1e9 } else { credit(w, n, hit, crate::ticks::total() - tk0, tk0) };
            if left > 0.0 {
                let (pos, z0) = (self.dom.stack_len(), obj(self));
                if tiers[..ok].iter().all(|t| t.1.iter().all(|&j| self.pentier_fix(j))) && self.heur_propagate(pos, 'n') {
                    let keep = std::mem::replace(&mut self.parallel_submips, false);
                    let _b = crate::ticks::budget_guard(left);
                    self.heur_label = "PENTIER RENS";
                    self.rens_old_pub(&xl);
                    self.heur_label = "";
                    self.parallel_submips = keep;
                }
                self.dom.backtrack_to(self.p, pos);
                self.sync_lp();
                note.push(format!("RENS{}", if obj(self) != z0 { "*" } else { "" }));
            }
        }
        if self.params.verbose {
            eprintln!(
                "MIP: PENTIER: {ncol} penalty columns ({ncont} continuous) in {} tiers (cost {:.4e} .. {:.4e}, weight {w:.3}); trials {n} hits {hit} [{}]; tiers fixed {ok}; incumbent {z_start:?} -> {:?}; ticks {:.3e} (root LP {:.3e}, before {:.3e}) ({:.2}s)",
                tiers.len(),
                tiers[0].0,
                tiers[tiers.len() - 1].0,
                note.join(" "),
                obj(self),
                crate::ticks::total() - tk0,
                self.root_lp_ticks,
                tk0,
                self.start.elapsed().as_secs_f64()
            );
        }
        obj(self) != z_start
    }

    /// 列 `j` を今の下限に固定する (伝播はしない)。定義域が空になったら偽
    fn pentier_fix(&mut self, j: usize) -> bool {
        let v = self.dom.lo[j];
        self.dom.tighten_upper(self.p, j, v);
        !self.dom.infeasible
    }

    /// 列 `fix` を下限に固定した 1 回の試し。定義域と LP は呼ぶ前に戻す。戻り値は (結果, 固定した LP の解)
    fn pentier_trial(&mut self, fix: &[usize]) -> (Trial, Option<Vec<f64>>) {
        let p = self.p;
        let pos = self.dom.stack_len();
        if !fix.iter().all(|&j| self.pentier_fix(j)) || !self.heur_propagate(pos, 'n') {
            self.dom.backtrack_to(p, pos);
            self.sync_lp();
            return (Trial::Fails, None);
        }
        if on('t') {
            self.heur_label = "PENTIER trivial";
            self.trivial();
        }
        // FJ は LP より先に、LP もあるなら上限の残りの半分まで (LP が先だと、trento1 のように LP が上限を使い切って FJ の番が来ない)
        if on('f') && !self.time_up() {
            let left = (crate::ticks::deadline() - crate::ticks::total()).max(0.0);
            self.pentier_fj(if on('l') { 0.5 * left } else { left });
        }
        let (mut r, mut xl) = (Trial::Fits, None);
        if on('l') {
            let saved = self.lp.save_state();
            for j in 0..p.n {
                // 連続列の固定も LP に置く (`ENOMOTO_MIP_LP_INT_BOUNDS` の `sync_lp` は連続列を大域的な境界のままにする)
                let (l, u) = self.lp.col_bounds(j);
                if l != self.dom.lo[j] || u != self.dom.up[j] {
                    self.lp.set_col_bounds(j, self.dom.lo[j], self.dom.up[j]);
                }
            }
            let it0 = self.lp.total_iterations();
            let st = self.lp.solve(&self.limits_k(u64::MAX, 2));
            self.heur_iters += self.lp.total_iterations() - it0;
            r = match st {
                LpStatus::Optimal => Trial::Fits,
                LpStatus::Infeasible | LpStatus::ObjectiveBound => Trial::Fails,
                _ => Trial::Unknown,
            };
            if st == LpStatus::Optimal {
                let x = self.lp.col_values();
                self.pentier_round(&x);
                xl = Some(x);
            }
            self.lp.restore_state(&saved);
        }
        self.heur_label = "";
        self.dom.backtrack_to(p, pos);
        self.sync_lp();
        (r, xl)
    }

    /// 固定した LP の解 `x` の丸め (根のヒューリスティクスの軽いものと同じ並び)。1 つでも暫定解を良くしたら止める
    fn pentier_round(&mut self, x: &[f64]) {
        self.heur_label = "PENTIER rounding";
        if self.fractional(x).is_empty() {
            self.try_lp_solution();
            return;
        }
        let _ = self.simple_rounding(x)
            || self.zi_round(x)
            || (super::solver::shift_heurs_on() && (self.lock_rounding(x) || self.shifting(x) || (super::solver::shift_heurs_int() && self.int_shifting(x))))
            || (!self.time_up() && self.randomized_rounding(x, 3));
    }

    /// 今の定義域で FJ・Local-MIP を、今の暫定解より良い最初の解まで手間 `ticks` の間回す (時計は手間。前処理の `PRECHAIN` の `L` と同じ形)
    fn pentier_fj(&mut self, ticks: f64) {
        let p = self.p;
        let (cap, tk0) = (ticks * 1e-9, crate::ticks::total());
        if !(cap > 0.0) {
            return;
        }
        let z = self.incumbent.as_ref().map_or(f64::INFINITY, |(z, _)| *z);
        let found = run_fj(p, &self.dom.lo.clone(), &self.dom.up.clone(), cap, self.secs_left(), self.params.seed, z);
        self.heur_label = "PENTIER FJ";
        let took = found.as_ref().map(|x| (p.objective(x), self.try_incumbent(x.clone())));
        if self.params.verbose {
            eprintln!("MIP: PENTIER FJ: cap {:.3e} used {:.3e} ticks, incumbent {z:.6e}, found (objective, accepted) {took:?} ({:.2}s)", ticks, crate::ticks::total() - tk0, self.start.elapsed().as_secs_f64());
        }
        let Some(x) = found else { return };
        // 連続列は、整数列を FJ の値に固定した LP で解き直す
        if p.is_int.iter().any(|&b| !b) && !self.time_up() {
            let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
            self.fix_and_propagate(&x, &ints);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn next_k_doubles_then_bisects() {
        assert_eq!(next_k(0, None, 5), Some(1));
        assert_eq!(next_k(1, None, 5), Some(2));
        assert_eq!(next_k(4, None, 5), Some(5));
        assert_eq!(next_k(5, None, 5), None);
        assert_eq!(next_k(4, Some(8), 9), Some(6));
        assert_eq!(next_k(0, Some(1), 9), None);
        assert_eq!(next_k(6, Some(7), 9), None);
    }

    #[test]
    fn gap_k_splits_penalties() {
        let t = |c: &[f64]| gap_k(&c.iter().map(|&c| (c, vec![0])).collect::<Vec<_>>());
        assert_eq!(t(&[7.0]), 1);
        assert_eq!(t(&[500.0, 100.0, 2.0, 1.0]), 2);
        assert_eq!(t(&[1000.0, 1.0]), 1);
        assert_eq!(t(&[1e3, 1e2, 1e1, 5.0]), 2);
    }

    #[test]
    fn credit_scales_with_weight() {
        assert_eq!(credit(1.0, 0, 0, 0.0, 10.0), 5.0);
        assert_eq!(credit(0.5, 0, 0, 0.0, 10.0), 2.5);
        assert_eq!(credit(0.0, 0, 0, 0.0, 10.0), 0.0);
        assert_eq!(credit(1.0, 1, 0, 5.0, 10.0), 0.0); // 外れて使い切ったら終わり
        assert_eq!(credit(1.0, 1, 1, 5.0, 10.0), 2.5); // 当たれば続ける
        let t = |c: &[f64]| gap_weight(&c.iter().map(|&c| (c, vec![0])).collect::<Vec<_>>());
        assert_eq!((t(&[]), t(&[7.0]), t(&[4.0, 2.0, 1.5]), t(&[1000.0, 1.0])), (0.0, 0.0, 0.5, 0.999));
    }

    /// 段は費用の大きい順。緩むだけの列・1 行だけの等式の列・余裕のある行だけが締まる列を入れ、詰まった行が締まる列・下限にない列・費用のない列は入れない
    #[test]
    fn tiers_by_role() {
        // 行 0: x0 + s1 + s2 >= 3 (s1・s2 は緩むだけ)、行 1: x0 + s3 = 3 (s3 は 1 行だけの等式)、行 2: x0 + x4 <= 3 (x4 は詰まった行が締まる)、
        // 行 3: s5 >= -1 (下限にない)、行 4: 目的に近い予算の行 (余裕が大きいので数えない)
        let inf = f64::INFINITY;
        let budget = vec![(1, 10.0), (2, 10.0), (3, 100.0), (4, 5.0)];
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (3, 1.0)], vec![(0, 1.0), (4, 1.0)], vec![(0, 1.0), (5, 1.0)], budget];
        let cost = vec![0.0, 10.0, 10.0, 100.0, 5.0, 1.0];
        let p = MipProblem::from_rows(vec![0.0; 6], vec![9.0; 6], cost, 0.0, 1.0, vec![true, false, true, false, false, false], rows, vec![3.0, 3.0, -inf, -1.0, -inf], vec![inf, 3.0, 3.0, inf, 1e6]);
        let t = pen_tiers(&p, &p.col_lo, &p.col_up, Some(&[3.0, 0.0, 0.0, 0.0, 0.0, 0.5]), f64::INFINITY);
        assert_eq!(t, vec![(100.0, vec![3]), (10.0, vec![1, 2])]);
        // LP の前: 解がなければ予算の行も止める行、目的値 1000 の解があれば予算の行 (係数 / 費用 = 1) は効かない。x5 は下限が分からないので入る
        assert_eq!(pen_tiers(&p, &p.col_lo, &p.col_up, None, f64::INFINITY), vec![(1.0, vec![5])]);
        assert_eq!(pen_tiers(&p, &p.col_lo, &p.col_up, None, 1000.0), vec![(100.0, vec![3]), (10.0, vec![1, 2]), (1.0, vec![5])]);
    }

    /// 手間の枠がいくら大きくても、実時間の期限で止まる (解のない問題: x + y = 1、x = y、x・y は 0-1)
    #[test]
    fn run_fj_stops_at_wall() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (1, -1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0; 2], 0.0, 1.0, vec![true; 2], rows, vec![1.0, 0.0], vec![1.0, 0.0]);
        let t = std::time::Instant::now();
        assert!(run_fj(&p, &p.col_lo, &p.col_up, 1e6, 0.3, 1, f64::INFINITY).is_none());
        let t = t.elapsed().as_secs_f64();
        assert!((0.29..20.0).contains(&t), "{t}");
    }
}
