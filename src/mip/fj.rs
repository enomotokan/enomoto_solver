//! Feasibility Jump (Luteberget & Sartor 2023) の移植。HiGHS が使う実装 (`extern/FeasibilityJump/FeasibilityJump.hpp`、
//! MIT ライセンス) と同じ手順にしてある:
//!
//! - 各変数について「跳び先の値」(その変数だけを動かしたときに、重み付きの違反の和が最小になる値) と、そこへ動かしたときの
//!   スコア (重み付きの違反の減り + 目的の重み × 目的値の減り) を持ち、変数を動かすたびに関わる行の変数のスコアを増分で直す。
//! - スコアが正の変数 (良い変数) の集合から 25 個を乱数で選び、スコアの最大のものを動かす。良い変数がなければ (局所最適)
//!   違反している行の重みを 1 上げ (違反がなければ目的の重みを上げ)、違反している行を 1 本選んでその中で最良の変数を動かす。
//! - 違反がなくなるたびに、目的値が相対 1e-4 以上良くなっていれば解として記録し、続ける。
//! - 手間 (触った非零の数) の合計が非零の数 × 1024、最後の改善からの手間が非零の数 × 256 を超えたら止める。
//!
//! 等式の行は `>=` と `<=` の 2 本にする (HiGHS と同じ)。

use std::time::Instant;

thread_local! {
    /// 止める合図が立った FJ2 では LP 修復をしない ([`super::heuristics::fj_lmip_mix`] が立てる)
    pub(super) static SKIP_REPAIR_ON_STOP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_LSBOOST` の `x` ([`super::t1primal`] の局所探索の腕が 0-1 だけの問題で立てる): 全体の手間の上限 (非零 × 1024) で止めない。
    /// 改善が止まる (最後の改善からの手間の上限) か、呼び出し側の秒 (HYBRID の腕の窓、Thompson の取り分で決まる) か、止める合図で終わる
    pub(super) static NO_TOTAL_CAP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

#[derive(Clone, Copy, PartialEq)]
enum Sense {
    Lte,
    Gte,
}

struct Cons {
    sense: Sense,
    rhs: f64,
    coeffs: Vec<(u32, f64)>,
    weight: f64,
    lhs: f64,
    viol_idx: i32,
    /// 重みの単位 (試作 `ENOMOTO_MIP_LSBOOST` の `w` なら 1 / 行の係数の絶対値の平均、ほかは 1)。重みの初期値と増分に掛ける
    wscale: f64,
}

impl Cons {
    /// 行の違反の負 (満たしていれば 0)。
    #[inline]
    fn score(&self, lhs: f64) -> f64 {
        match self.sense {
            Sense::Lte => -(lhs - self.rhs).max(0.0),
            Sense::Gte => -(self.rhs - lhs).max(0.0),
        }
    }
}

#[derive(Clone, Copy)]
struct Move {
    value: f64,
    score: f64,
}

struct Fj {
    lb: Vec<f64>,
    ub: Vec<f64>,
    is_int: Vec<bool>,
    obj: Vec<f64>,
    vcols: Vec<Vec<(u32, f64)>>,
    cons: Vec<Cons>,
    x: Vec<f64>,
    objective: f64,
    violated: Vec<u32>,
    moves: Vec<Move>,
    good: Vec<u32>,
    good_idx: Vec<i32>,
    obj_weight: f64,
    /// 試作 `ENOMOTO_MIP_LSBOOST` の `a` (NuPBO の同点の崩し): 手のスコアが同じなら、最後に動かしてから長い変数を選ぶ。`last` は列ごとの最後に動かした手の番号
    age_tie: bool,
    /// `ENOMOTO_MIP_EFFFIX` の `j` ([`Fj::do_move`] の行で変わらない値を外に出す) と、その確かめ (`ENOMOTO_MIP_EFFFIX_CHECK`)
    jfast: bool,
    jcheck: bool,
    last: Vec<u64>,
    nmoves: u64,
    /// 目的の項の単位 (試作 `ENOMOTO_MIP_LSBOOST` の `o` なら 1 / 費用の絶対値の平均 (非零の費用で)、ほかは 1)
    obj_scale: f64,
    weight_inc: f64,
    effort: u64,
    eq_tol: f64,
    viol_tol: f64,
    rng: u64,
    shift_buf: Vec<(f64, f64)>,
    /// 目的の項の符号 (既定 −1 = 目的が下がる手のスコアが正)。`ENOMOTO_MIP_FJ_OBJSIGN=0` で +1 (HiGHS の写しの誤った向き。[`fj2_search_from`])
    obj_sign: f64,
}

impl Fj {
    #[inline]
    fn next_u64(&mut self) -> u64 {
        self.rng ^= self.rng >> 12;
        self.rng ^= self.rng << 25;
        self.rng ^= self.rng >> 27;
        self.rng.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }

    #[inline]
    fn uniform(&mut self) -> f64 {
        ((self.next_u64() >> 11) as f64) / ((1u64 << 53) as f64)
    }

    fn reset_incumbent(&mut self) {
        self.objective = (0..self.x.len()).map(|j| self.obj[j] * self.x[j]).sum();
        self.violated.clear();
        for (ci, c) in self.cons.iter_mut().enumerate() {
            c.lhs = c.coeffs.iter().map(|&(j, a)| a * self.x[j as usize]).sum();
            if c.score(c.lhs) < -self.viol_tol {
                c.viol_idx = self.violated.len() as i32;
                self.violated.push(ci as u32);
            } else {
                c.viol_idx = -1;
            }
        }
    }

    /// 変数 `v` の跳び先の値を計算し直す (HiGHS の `JumpMove::updateValue`)。
    fn update_value(&mut self, v: usize) {
        self.shift_buf.clear();
        let xi = self.x[v];
        let (lower, upper) = (self.lb[v], self.ub[v]);
        let mut cur_value = lower;
        let mut slope = 0.0;
        for &(ci, a) in &self.vcols[v] {
            let c = &self.cons[ci as usize];
            let (blo, bup) = match c.sense {
                Sense::Lte => (f64::NEG_INFINITY, c.rhs),
                Sense::Gte => (c.rhs, f64::INFINITY),
            };
            let resid = c.lhs - a * xi;
            let mut r = ((1.0 / a) * (blo - resid), (1.0 / a) * (bup - resid));
            // 負の係数で割ると区間の向きが逆になる (参照実装 sintef/feasibilityjump と同じ。HiGHS 1.15.1 の写しにはこの
            // 入れ替えがなく、負の係数の行は空の区間として飛ばされる)
            if a < 0.0 {
                r = (r.1, r.0);
            }
            if self.is_int[v] {
                r = ((r.0 - self.eq_tol).ceil(), (r.1 + self.eq_tol).floor());
            }
            if r.0 > r.1 {
                continue;
            }
            if r.0 > cur_value {
                slope -= c.weight;
                if r.0 < upper {
                    self.shift_buf.push((r.0, c.weight));
                }
            }
            if r.1 <= cur_value {
                slope += c.weight;
            } else if r.1 < upper {
                self.shift_buf.push((r.1, c.weight));
            }
        }
        if lower.is_finite() {
            self.shift_buf.push((lower, 0.0));
        }
        if upper.is_finite() {
            self.shift_buf.push((upper, 0.0));
        }
        self.shift_buf.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1)));
        let mut score = 0.0;
        cur_value = if self.shift_buf.is_empty() { xi } else { self.shift_buf[0].0 };
        let mut best_score = score;
        let mut best_value = cur_value;
        let eq = |a: f64, b: f64, t: f64| (a - b).abs() < t;
        for &(val, w) in &self.shift_buf {
            score += (val - cur_value) * slope;
            slope += w;
            cur_value = val;
            if eq(best_value, xi, self.eq_tol) || (!eq(cur_value, xi, self.eq_tol) && score < best_score) {
                best_score = score;
                best_value = cur_value;
            }
            if !eq(best_value, xi, self.eq_tol) && slope >= 0.0 {
                break;
            }
        }
        self.moves[v].value = best_value;
    }

    fn update_good(&mut self, v: usize) {
        let good = self.moves[v].score > 0.0;
        if good && self.good_idx[v] == -1 {
            self.good_idx[v] = self.good.len() as i32;
            self.good.push(v as u32);
        } else if !good && self.good_idx[v] != -1 {
            let k = self.good_idx[v] as usize;
            let last = *self.good.last().unwrap();
            self.good.swap_remove(k);
            if last as usize != v {
                self.good_idx[last as usize] = k as i32;
            }
            self.good_idx[v] = -1;
        }
    }

    fn reset_moves(&mut self, v: usize) {
        self.effort += self.vcols[v].len() as u64;
        self.update_value(v);
        let mv = self.moves[v].value;
        let d = mv - self.x[v];
        let mut s = self.obj_sign * self.obj_weight * self.obj_scale * self.obj[v] * d;
        for &(ci, a) in &self.vcols[v] {
            let c = &self.cons[ci as usize];
            s += c.weight * (c.score(c.lhs + a * d) - c.score(c.lhs));
        }
        self.moves[v].score = s;
        self.update_good(v);
    }

    fn update_weights(&mut self) {
        let mut rescale = false;
        let mut dt = 0u64;
        let inc = self.weight_inc;
        if self.violated.is_empty() {
            self.obj_weight += inc;
            if self.obj_weight > 1e20 {
                rescale = true;
            }
            dt += self.x.len() as u64;
            for v in 0..self.x.len() {
                self.moves[v].score += self.obj_sign * inc * self.obj_scale * self.obj[v] * (self.moves[v].value - self.x[v]);
            }
        } else {
            let viol = self.violated.clone();
            for ci in viol {
                let ci = ci as usize;
                let inc = inc * self.cons[ci].wscale;
                self.cons[ci].weight += inc;
                if self.cons[ci].weight > 1e20 {
                    rescale = true;
                }
                dt += self.cons[ci].coeffs.len() as u64;
                for k in 0..self.cons[ci].coeffs.len() {
                    let (j, a) = self.cons[ci].coeffs[k];
                    let j = j as usize;
                    let c = &self.cons[ci];
                    let cand = c.lhs + a * (self.moves[j].value - self.x[j]);
                    self.moves[j].score += inc * (c.score(cand) - c.score(c.lhs));
                    self.update_good(j);
                }
            }
        }
        if rescale {
            self.weight_inc *= 1e-20;
            self.obj_weight *= 1e-20;
            for c in self.cons.iter_mut() {
                c.weight *= 1e-20;
            }
            dt += self.cons.len() as u64;
            for v in 0..self.x.len() {
                self.reset_moves(v);
            }
        }
        self.effort += dt;
    }

    fn select_variable(&mut self) -> usize {
        if !self.good.is_empty() {
            if self.uniform() < 0.001 {
                let k = (self.next_u64() % self.good.len() as u64) as usize;
                return self.good[k] as usize;
            }
            let sample = self.good.len().min(25);
            self.effort += sample as u64;
            let mut best = (f64::NEG_INFINITY, usize::MAX);
            for _ in 0..sample {
                let k = (self.next_u64() % self.good.len() as u64) as usize;
                let v = self.good[k] as usize;
                let sc = self.moves[v].score;
                if sc > best.0 || (self.age_tie && sc == best.0 && self.last[v] < self.last[best.1]) {
                    best = (sc, v);
                }
            }
            return best.1;
        }
        self.update_weights();
        if !self.violated.is_empty() {
            let k = (self.next_u64() % self.violated.len() as u64) as usize;
            let ci = self.violated[k] as usize;
            if self.uniform() < 0.01 {
                let k = (self.next_u64() % self.cons[ci].coeffs.len() as u64) as usize;
                return self.cons[ci].coeffs[k].0 as usize;
            }
            let mut best = (f64::NEG_INFINITY, usize::MAX);
            for &(j, _) in &self.cons[ci].coeffs {
                let s = self.moves[j as usize].score;
                if s > best.0 || (self.age_tie && s == best.0 && self.last[j as usize] < self.last[best.1]) {
                    best = (s, j as usize);
                }
            }
            return best.1;
        }
        (self.next_u64() % self.x.len() as u64) as usize
    }

    fn do_move(&mut self, v: usize) {
        let new_value = self.moves[v].value;
        let old = self.x[v];
        let delta = new_value - old;
        self.x[v] = new_value;
        self.nmoves += 1;
        if self.age_tie {
            self.last[v] = self.nmoves;
        }
        self.objective += self.obj[v] * delta;
        for k in 0..self.vcols[v].len() {
            let (ci, a) = self.vcols[v][k];
            let ci = ci as usize;
            let old_lhs = self.cons[ci].lhs;
            let new_lhs = old_lhs + a * delta;
            self.cons[ci].lhs = new_lhs;
            let new_cost = self.cons[ci].score(new_lhs);
            if new_cost < -self.viol_tol && self.cons[ci].viol_idx == -1 {
                self.cons[ci].viol_idx = self.violated.len() as i32;
                self.violated.push(ci as u32);
            }
            if new_cost >= -self.viol_tol && self.cons[ci].viol_idx != -1 {
                let k2 = self.cons[ci].viol_idx as usize;
                let last = *self.violated.last().unwrap() as usize;
                self.violated.swap_remove(k2);
                if last != ci {
                    self.cons[last].viol_idx = k2 as i32;
                }
                self.cons[ci].viol_idx = -1;
            }
            self.effort += self.cons[ci].coeffs.len() as u64;
            // `ENOMOTO_MIP_EFFFIX` の `j`: 行の重みと、行の今と前の左辺の点数は、行の中で変わらないので 1 度だけ計る (式は同じでビットで同じ値)
            let (w0, so, sn) = if self.jfast { (self.cons[ci].weight, self.cons[ci].score(old_lhs), self.cons[ci].score(new_lhs)) } else { (0.0, 0.0, 0.0) };
            for kk in 0..self.cons[ci].coeffs.len() {
                let (j, b) = self.cons[ci].coeffs[kk];
                let j = j as usize;
                if j == v {
                    continue;
                }
                // 行 ci の左辺の変化を、変数 j の手のスコアに反映する (HiGHS の `modifyMove`)
                let c = &self.cons[ci];
                let mv = self.moves[j].value - self.x[j];
                let (old_term, new_term) = if self.jfast {
                    let t = (w0 * (c.score(old_lhs + b * mv) - so), w0 * (c.score(new_lhs + b * mv) - sn));
                    if self.jcheck {
                        let o = (c.weight * (c.score(old_lhs + b * mv) - c.score(old_lhs)), c.weight * (c.score(new_lhs + b * mv) - c.score(new_lhs)));
                        super::efffix_report('j', o.0.to_bits() == t.0.to_bits() && o.1.to_bits() == t.1.to_bits(), &|| format!("fj do_move terms {o:?} vs {t:?}"));
                    }
                    t
                } else {
                    (c.weight * (c.score(old_lhs + b * mv) - c.score(old_lhs)), c.weight * (c.score(new_lhs + b * mv) - c.score(new_lhs)))
                };
                self.moves[j].score += new_term - old_term;
                self.update_good(j);
            }
        }
        self.reset_moves(v);
    }
}

/// 行の重みの単位: 試作 `ENOMOTO_MIP_LSBOOST` の `w` (NuPBO の制約の重みの正規化、analysis/pbls_20261202 の 6・7 節) なら 1 / 係数の絶対値の平均、ほかは 1。
/// 重みに掛けるので、行の違反を係数の平均で割って数えるのと同じ (違反かどうかの判定は変えない)
fn row_wscale(row: &[(u32, f64)]) -> f64 {
    if !super::lsboost('w') || row.is_empty() {
        return 1.0;
    }
    let mean = row.iter().map(|e| e.1.abs()).sum::<f64>() / row.len() as f64;
    if mean > 0.0 && mean.is_finite() { 1.0 / mean } else { 1.0 }
}

/// Feasibility Jump で実行可能な点を探す。`lo`/`up` は列の境界、`time_cap` は秒、`stop` が立ったら止める。
/// 見つけた実行可能な点のうち目的値の最良のものを返す。
pub(super) fn fj2_search(p: &super::problem::MipProblem, lo: &[f64], up: &[f64], time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>) -> Option<Vec<f64>> {
    fj2_search_from(p, lo, up, None, time_cap, seed, stop)
}

thread_local! {
    /// 最後の [`fj2_search_from`] の (出発点で違反している行 (不等式に分けた数), 最初の実行可能解までの手の数, その手間, 全部の手の数)。
    /// 最初の解がなければ手の数は `u64::MAX` (analysis/objtarget_20261119/ の 8、診断用)
    pub(super) static FJ_LAST: std::cell::Cell<(usize, u64, u64, u64)> = const { std::cell::Cell::new((0, u64::MAX, u64::MAX, 0)) };
}

/// [`fj2_search`] で、出発点を `start` にするもの (整数列は四捨五入、境界に収める。`None` なら各列の下限 (なければ上限、なければ 0))
pub(super) fn fj2_search_from(p: &super::problem::MipProblem, lo: &[f64], up: &[f64], start: Option<&[f64]>, time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>) -> Option<Vec<f64>> {
    let n = p.n;
    if n == 0 {
        return None;
    }
    let t_end = Instant::now() + crate::cancel::secs(time_cap);
    // 試作 `ENOMOTO_MIP_TICKS` の `j` ([`crate::ticks::vclock`]): 終わりを手間で数える
    let tk_end = crate::ticks::vclock().then(|| crate::ticks::total() + time_cap.max(0.0) * 1e9);
    let past_end = || match tk_end { Some(e) => crate::ticks::total() >= e, None => Instant::now() >= t_end };
    let feastol = 1e-6;
    let mut lb = vec![0.0; n];
    let mut ub = vec![0.0; n];
    for j in 0..n {
        let (mut l, mut u) = (lo[j], up[j]);
        if p.is_int[j] {
            l = (l - feastol).ceil();
            u = (u + feastol).floor();
        }
        if !(l <= u) || l == f64::INFINITY || u == f64::NEG_INFINITY {
            return None;
        }
        lb[j] = l;
        ub[j] = u;
    }
    let x: Vec<f64> = match start {
        Some(x0) if x0.len() == n => (0..n).map(|j| {
            let v = if p.is_int[j] { x0[j].round() } else { x0[j] };
            let v = v.clamp(lb[j], ub[j]);
            if v.is_finite() { v } else if lb[j].is_finite() { lb[j] } else if ub[j].is_finite() { ub[j] } else { 0.0 }
        }).collect(),
        _ => (0..n).map(|j| if lb[j].is_finite() { lb[j] } else if ub[j].is_finite() { ub[j] } else { 0.0 }).collect(),
    };
    let mut cons: Vec<Cons> = Vec::new();
    // 問題の行 → FJ の行 (等式は 2 本)、FJ の行 → 問題の行 (連鎖の手で使う)
    let mut row_cons: Vec<Vec<u32>> = vec![Vec::new(); p.m];
    let mut cons_row: Vec<u32> = Vec::new();
    let mut vcols: Vec<Vec<(u32, f64)>> = vec![Vec::new(); n];
    let mut nnz = 0u64;
    // 準備 (行の組み立てと手の点数の初期化、どちらも O(非零)) の間も止めの合図と時間の上限を見る (行・列ごと)。見ないと、大きな問題では
    // 合図から止まるまで準備の分だけ待たせる (square47 の 4T・60 秒: FJ のスレッドを待つのに 1.61 秒かかり、上限を 1.9 秒越えた。
    // analysis/hybrid_20261202 41 節)。止まったら解なし (準備の途中の点は使わない)
    let halt = || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || past_end();
    for i in 0..p.m {
        if halt() {
            return None;
        }
        let row: Vec<(u32, f64)> = p.rows[i].iter().filter(|&&(_, a)| a != 0.0).map(|&(j, a)| (j as u32, a)).collect();
        for (sense, rhs) in [(Sense::Gte, p.row_lo[i]), (Sense::Lte, p.row_up[i])] {
            if !rhs.is_finite() {
                continue;
            }
            if row.is_empty() {
                let ok = match sense {
                    Sense::Lte => 0.0 <= rhs + 1e-9,
                    Sense::Gte => 1e-9 >= rhs,
                };
                if !ok {
                    return None;
                }
                continue;
            }
            let ci = cons.len() as u32;
            for &(j, a) in &row {
                vcols[j as usize].push((ci, a));
            }
            nnz += row.len() as u64;
            let ws = row_wscale(&row);
            row_cons[i].push(ci);
            cons_row.push(i as u32);
            cons.push(Cons { sense, rhs, coeffs: row.clone(), weight: ws, lhs: 0.0, viol_idx: -1, wscale: ws });
        }
    }
    // 試作 `ENOMOTO_MIP_OBJTARGET` の `f` (analysis/objtarget_20261119/): 目的の行 `c x <= T` を固い行として足す (違反として数える)。
    // T = U − α (U − L) (U = 全体の最良の暫定解、なければ T = L、L = 根の LP の値。外側の目的値から定数項を引く)。根より前 (L がない) では足さない。
    // 目的の行だけに反する点も解として記録する (目標は道案内で、届かなくても解を失わない)
    let mut obj_ci: Option<u32> = None;
    if super::objtarget('f') && p.cost.iter().any(|&c| c != 0.0) {
        if let Some((l, u)) = super::objtarget_bounds() {
            let alpha = tunable!("ENOMOTO_T_MIP_OBJTARGET_ALPHA", 0.5, f64);
            let t = if u.is_finite() && u > l { u - alpha * (u - l) } else { l } - p.offset;
            let row: Vec<(u32, f64)> = (0..n).filter(|&j| p.cost[j] != 0.0).map(|j| (j as u32, p.cost[j])).collect();
            let ci = cons.len() as u32;
            for &(j, a) in &row {
                vcols[j as usize].push((ci, a));
            }
            nnz += row.len() as u64;
            obj_ci = Some(ci);
            // 連鎖の手 (`ENOMOTO_MIP_FJ_CHAIN`) では問題の行でないので選ばない (下の `u32::MAX`)
            cons_row.push(u32::MAX);
            let ws = row_wscale(&row);
            cons.push(Cons { sense: Sense::Lte, rhs: t, coeffs: row, weight: ws, lhs: 0.0, viol_idx: -1, wscale: ws });
        }
    }
    let mut s = Fj {
        lb,
        ub,
        is_int: p.is_int.clone(),
        obj: p.cost.clone(),
        vcols,
        cons,
        x,
        objective: 0.0,
        violated: Vec::new(),
        moves: vec![Move { value: 0.0, score: 0.0 }; n],
        good: Vec::new(),
        good_idx: vec![-1; n],
        obj_weight: 0.0,
        age_tie: super::lsboost('a'),
        jfast: super::efffix('j'),
        jcheck: super::efffix('j') && super::efffix_check(),
        last: if super::lsboost('a') { vec![0; n] } else { Vec::new() },
        nmoves: 0,
        obj_scale: if super::lsboost('o') {
            let (sum, k) = p.cost.iter().filter(|c| **c != 0.0).fold((0.0, 0usize), |(s, k), c| (s + c.abs(), k + 1));
            if k > 0 { k as f64 / sum } else { 1.0 }
        } else {
            1.0
        },
        weight_inc: 1.0,
        effort: 0,
        eq_tol: 1e-9,
        viol_tol: feastol,
        rng: seed | 1,
        shift_buf: Vec::new(),
        // 目的の符号 (2026-12-02 の直し、analysis/lsboost_20261202 の 0 節): 最小化なので、目的を d 動かす手の目的の項は −c d (目的が下がれば正)。
        // HiGHS の FJ (1.15.1) の写しは +c d で、実行可能な点で目的の重みを上げるたびに目的を悪くする手を「良い」としていた
        // (Spoorendonk 2026 が報告した HiGHS の FJ の符号の誤り。参照実装 sintef/feasibilityjump は −c d)。`=0`・`off` で前の向き
        obj_sign: if env_def!("ENOMOTO_MIP_FJ_OBJSIGN", "1").is_some() { -1.0 } else { 1.0 },
    };
    s.reset_incumbent();
    s.effort += nnz;
    for v in 0..n {
        if halt() {
            return None;
        }
        s.reset_moves(v);
    }
    // 手間の上限 (非零の数 × 1024、最後の改善から × 256)。`ENOMOTO_T_MIP_FJ_EFFORT_MULT` 倍にする (診断用、既定 1)
    let mult = tunable!("ENOMOTO_T_MIP_FJ_EFFORT_MULT", 1u64, u64).max(1);
    let max_total = (nnz.max(1) << 10) * mult;
    let max_since = (nnz.max(1) << 8) * mult;
    let start_viol = s.violated.len();
    let (mut first_steps, mut first_effort) = (u64::MAX, u64::MAX);
    let mut best_viol = usize::MAX;
    let mut best_obj = f64::INFINITY;
    let mut best_x: Option<Vec<f64>> = None;
    // FJ の問題 (`ENOMOTO_MIP_FJ_P3`) では、解が見つからなければ、違反の行の数が最も少なかった点 (`ENOMOTO_T_MIP_FJ_LP_REPAIR_MAX_VIOL`
    // 行以下、既定 50) の整数列を固定して、連続列を LP で解き直す ([`lp_repair`])
    let repair = crate::fj_p3_force() && p.is_int.iter().any(|&b| !b);
    let repair_max = tunable!("ENOMOTO_T_MIP_FJ_LP_REPAIR_MAX_VIOL", 50usize, usize);
    let mut best_inf: Option<Vec<f64>> = None;
    // `ENOMOTO_MIP_FJ_DUMP=ディレクトリ` (診断用): 解が見つからなければ、問題 (`prob.mps`、最初の 1 回だけ) と違反の行の数が最も少ない点
    // (`fj_<回>_<違反行>.txt`) を書き出す
    let dump = env_str!("ENOMOTO_MIP_FJ_DUMP");
    let mut best_pt: Option<Vec<f64>> = None;
    let mut effort_last_improve = 0u64;
    let mut effort_last_check = 0u64;
    let t0 = Instant::now();
    let mut why = "select";
    let mut steps = 0u64;
    // `ENOMOTO_MIP_FJ_CHAIN` (試作): 局所最適 (良い変数がない) で、違反行から連鎖の手 ([`super::localmip::chain_move`]、
    // スコアは FJ と同じ重み付きの違反量の減り) を試し、正なら当てる
    let chain = env_str!("ENOMOTO_MIP_FJ_CHAIN").is_some();
    let chain_depth = tunable!("ENOMOTO_T_MIP_LOCALMIP_CHAIN_DEPTH", 32usize, usize);
    let set_of = if chain { super::localmip::set_rows(p, &s.lb, &s.ub) } else { Vec::new() };
    let (mut chain_tries, mut chain_ok, mut chain_cols) = (0u64, 0u64, 0u64);
    let (mut chain_same, mut chain_diff) = (0u64, 0u64);
    // 試作 `ENOMOTO_MIP_LSBOOST` の `v` (解がないときの再出発): 解がまだなく、最後の改善からの手間の上限に着いたら、全体の手間の上限までは
    // 違反の行の数が最も少なかった点 (この呼び出しの中の最良。写す間隔の分だけずれることがある) へ戻り、そこで違反している行ごとに 1 列 (有界の整数列から乱数で) を境界の中の乱数の値に
    // 置き直し、重みは残したまま続ける (重みを 1 に戻すと highschool1-aigio の 4T で違反の最少が 69 行、残すと 43 行)。崩す量は違反の残った行の数で決まる (新しい定数を置かない)。解が見つかれば今までどおり止める
    let lv_restart = super::lsboost('v');
    let no_total_cap = NO_TOTAL_CAP.with(|c| c.get());
    let mut lv: Option<(Vec<f64>, Vec<u32>)> = None;
    let mut lv_eff = 0u64;
    let mut fj_restarts = 0u64;
    loop {
        steps += 1;
        if s.violated.len() < best_viol {
            effort_last_improve = s.effort;
            best_viol = s.violated.len();
            if repair && best_viol > 0 && best_viol <= repair_max {
                best_inf = Some(s.x.clone());
            }
            if dump.is_some() && best_viol <= 200 {
                best_pt = Some(s.x.clone());
            }
            // 点を写すのは、前に写してから列の数以上の手間が経ったときだけ (写す手間を手間の和の定数倍に抑える。最初の急な減りの間は写さない)
            if lv_restart && best_viol > 0 && (lv.is_none() || s.effort - lv_eff >= n as u64) {
                lv = Some((s.x.clone(), s.violated.clone()));
                lv_eff = s.effort;
            }
        }
        let mut check = s.effort - effort_last_check > 500_000;
        // 目的の行 (`OBJTARGET` の `f`) だけに反する点も実行可能
        let feasible = s.violated.is_empty() || (obj_ci.is_some() && s.violated.len() == 1 && Some(s.violated[0]) == obj_ci);
        if feasible && s.objective < best_obj {
            let rel = (best_obj - s.objective) / s.objective.abs().max(1.0);
            if rel > 1e-4 {
                if first_steps == u64::MAX {
                    first_steps = steps;
                    first_effort = s.effort;
                }
                effort_last_improve = s.effort;
                best_obj = s.objective;
                best_x = Some(s.x.clone());
                check = true;
            }
        }
        if check {
            // 手間の単位 ([`crate::ticks`]): 前の確認からの effort を足す (手間の期限も見る)
            crate::ticks::add(crate::ticks::HEUR, s.effort - effort_last_check);
            effort_last_check = s.effort;
            if s.effort - effort_last_improve > max_since || (s.effort > max_total && !no_total_cap) {
                if lv_restart && best_x.is_none() && s.effort <= max_total {
                    if let Some((x, viol)) = lv.as_ref() {
                        fj_restarts += 1;
                        let mut x = x.clone();
                        for &ci in viol {
                            let cs: Vec<usize> = s.cons[ci as usize].coeffs.iter().map(|&(j, _)| j as usize).filter(|&j| s.is_int[j] && s.lb[j].is_finite() && s.ub[j].is_finite() && s.lb[j] < s.ub[j]).collect();
                            if cs.is_empty() {
                                continue;
                            }
                            let j = cs[(s.next_u64() % cs.len() as u64) as usize];
                            x[j] = (s.lb[j] + ((s.ub[j] - s.lb[j] + 1.0) * s.uniform()).floor()).min(s.ub[j]);
                        }
                        s.x = x;
                        s.reset_incumbent();
                        let mut halted = false;
                        for v in 0..n {
                            if halt() {
                                halted = true;
                                break;
                            }
                            s.reset_moves(v);
                        }
                        if halted {
                            why = "time/stop";
                            break;
                        }
                        s.effort += nnz;
                        effort_last_improve = s.effort;
                        continue;
                    }
                }
                why = "effort";
                break;
            }
            // 手間の期限・門 (`over`) を先に見る (門で止まっている間に出た止めの合図は `over` が受け取る)
            if crate::ticks::over() || past_end() || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) {
                why = "time/stop";
                break;
            }
        }
        if chain && s.good.is_empty() && !s.violated.is_empty() {
            let k = (s.next_u64() % s.violated.len() as u64) as usize;
            let r = cons_row[s.violated[k] as usize];
            if r == u32::MAX {
                let v = s.select_variable();
                if v == usize::MAX {
                    break;
                }
                s.do_move(v);
                continue;
            }
            let r = r as usize;
            chain_tries += 1;
            let mut view = FjView { fj: &mut s, p, row_cons: &row_cons };
            let abort = || {
                if tk_end.is_some() && crate::ticks::over() {
                    return true;
                }
                past_end() || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed))
            };
            // 確かめ用 (`ENOMOTO_MIP_CHAIN_CHECK`): 今までの形と速い形を同じ乱数の状態から呼び、同じ手・同じ乱数の進みかを数える
            let res = if env_str!("ENOMOTO_MIP_CHAIN_CHECK").is_some() {
                let rng0 = view.fj.rng;
                let a = super::localmip::chain_move_hash(&mut view, r, chain_depth, 64, &set_of, &abort);
                let rng_a = view.fj.rng;
                view.fj.rng = rng0;
                let b = super::localmip::chain_move_fast(&mut view, r, chain_depth, 64, &set_of, &abort);
                if rng_a != view.fj.rng || a != b {
                    chain_diff += 1;
                    eprintln!("MIP:   FJ2 chain check: differ (rng same {}, aborted now {})", rng_a == view.fj.rng, abort());
                } else {
                    chain_same += 1;
                }
                b
            } else {
                super::localmip::chain_move(&mut view, r, chain_depth, 64, &set_of, &abort)
            };
            if let Some((_, mv, eff)) = res {
                s.effort += eff;
                chain_ok += 1;
                chain_cols += mv.len() as u64;
                for (k, val) in mv {
                    s.moves[k].value = val;
                    s.do_move(k);
                }
                continue;
            }
        }
        let v = s.select_variable();
        if v == usize::MAX {
            break;
        }
        s.do_move(v);
    }
    if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some_and(|v| v == "2") && best_x.is_none() {
        // 終わったときに違反している行の形 (向き・長さ・連続列の数・右辺) を数える
        let mut kinds: std::collections::BTreeMap<String, usize> = std::collections::BTreeMap::new();
        for &ci in &s.violated {
            let c = &s.cons[ci as usize];
            let nc = c.coeffs.iter().filter(|&&(j, _)| !s.is_int[j as usize]).count();
            let k = format!("{} len {} cont {} rhs {:.4}", if c.sense == Sense::Lte { "<=" } else { ">=" }, c.coeffs.len(), nc, c.rhs);
            *kinds.entry(k).or_insert(0) += 1;
        }
        eprintln!("MIP:   FJ2 violated rows at the end: {kinds:?}");
    }
    if let (Some(dir), None, Some(xb)) = (dump.as_ref(), best_x.as_ref(), best_pt.as_ref()) {
        static K: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
        let k = K.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let _ = std::fs::create_dir_all(dir);
        let pf = format!("{dir}/prob.mps");
        if !std::path::Path::new(&pf).exists() {
            let _ = p.write_mps(&pf);
        }
        let body: String = xb.iter().map(|v| format!("{v:.17e}\n")).collect();
        let _ = std::fs::write(format!("{dir}/fj_{k}_{best_viol}.txt"), body);
    }
    let mut repaired = "";
    // FJ と Local-MIP を混ぜる形 ([`super::heuristics::fj_lmip_mix`]) では、止める合図が立っていれば LP 修復はしない。混ぜる形の
    // FJ のスレッドは根が終わるまで回り、LP は合図を見ないので、大きな問題では止めるのが 2 秒ほど遅れて時間の上限を超えていた
    // (physiciansched6-2)。既定の FJ は時間の上限 (60 秒なら 3 秒) で終わるので、今までどおり修復する
    let stopped = stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed));
    if best_x.is_none() && !(stopped && SKIP_REPAIR_ON_STOP.with(|c| c.get())) {
        if let Some(xi) = best_inf.as_ref() {
            best_x = lp_repair(p, &s.lb, &s.ub, xi);
            repaired = if best_x.is_some() { " (LP repair: found)" } else { " (LP repair: failed)" };
        }
    }
    crate::ticks::add(crate::ticks::HEUR, s.effort.saturating_sub(effort_last_check));
    FJ_LAST.with(|c| c.set((start_viol, first_steps, first_effort, steps)));
    if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
        eprintln!(
            "MIP:   FJ2{repaired}: {} rows (as inequalities), {} nonzeros, {steps} steps, effort {} (max {max_total}), least violated rows {best_viol}, found {} (objective {best_obj:.6e}), stopped by {why}, restarts {fj_restarts}, chain {chain_ok}/{chain_tries} ({chain_cols} columns, check same {chain_same} differ {chain_diff}), {:.2}s",
            s.cons.len(),
            nnz,
            s.effort,
            best_x.is_some(),
            t0.elapsed().as_secs_f64()
        );
    }
    best_x
}

/// FJ の点の修復 (FJ の問題 `ENOMOTO_MIP_FJ_P3` で使う): 整数列を `x` の値 (丸めたもの) に固定し、連続列だけの LP を
/// 元の費用で解く。FJ は 1 変数ずつ動かすので、連続列どうしの 2 行 (`0.5 a - b <= 43.75`・`b - a <= -925` で、両方を満たすのは
/// 両方の列を同時に動かしたときだけ) を満たせずに止まることがある (physiciansched6-2、HiGHS の前処理の後の問題)。
/// 整数列だけの行が破れていれば何もしない。実行可能なら (行と境界を 1e-6 で確かめて) 点を返す。
fn lp_repair(p: &super::problem::MipProblem, lb: &[f64], ub: &[f64], x: &[f64]) -> Option<Vec<f64>> {
    use crate::types::{ConstraintRow, LinearExpr, LpOptions, Objective, RootSolver, RowSense, Status, VarType, VariableData};
    let n = p.n;
    let xi: Vec<f64> = (0..n).map(|j| if p.is_int[j] { x[j].round() } else { x[j] }).collect();
    // 連続列の番号付け
    let mut idx = vec![usize::MAX; n];
    let mut vars: Vec<VariableData> = Vec::new();
    let mut cost: Vec<f64> = Vec::new();
    for j in 0..n {
        if !p.is_int[j] {
            idx[j] = vars.len();
            vars.push(VariableData { vtype: VarType::Continuous, lb: lb[j], ub: ub[j] });
            cost.push(p.cost[j]);
        }
    }
    let mut cons: Vec<ConstraintRow> = Vec::new();
    for i in 0..p.m {
        let mut k = 0.0;
        let mut coeffs: Vec<(usize, f64)> = Vec::new();
        for &(j, a) in &p.rows[i] {
            if p.is_int[j] { k += a * xi[j] } else { coeffs.push((idx[j], a)) }
        }
        let (lo, up) = (p.row_lo[i] - k, p.row_up[i] - k);
        if coeffs.is_empty() {
            if lo > 1e-6 * (1.0 + lo.abs()) || up < -1e-6 * (1.0 + up.abs()) {
                return None;
            }
            continue;
        }
        let expr = LinearExpr { coeffs: coeffs.into_iter().collect(), constant: 0.0 };
        if lo == up {
            cons.push(ConstraintRow { expr, sense: RowSense::Eq, rhs: lo });
            continue;
        }
        if lo.is_finite() {
            cons.push(ConstraintRow { expr: expr.clone(), sense: RowSense::Ge, rhs: lo });
        }
        if up.is_finite() {
            cons.push(ConstraintRow { expr, sense: RowSense::Le, rhs: up });
        }
    }
    let obj = Objective { expr: LinearExpr { coeffs: cost.iter().enumerate().filter(|&(_, &c)| c != 0.0).map(|(k, &c)| (k, c)).collect(), constant: 0.0 }, sense: crate::types::Sense::Minimize };
    let r = crate::solver::solve_lp(&vars, &obj, &cons, RootSolver::Simplex, LpOptions::default());
    let (Status::Optimal, Some(y)) = (r.status, r.x) else { return None };
    let mut out = xi;
    for j in 0..n {
        if !p.is_int[j] {
            out[j] = y[idx[j]].clamp(lb[j], ub[j]);
        }
    }
    p.is_feasible(&out, 1e-6).then_some(out)
}

/// 連鎖の手 ([`super::localmip::chain_move`]) に FJ の状態を見せる。行は問題の行、左辺・重みは FJ の行 (等式は 2 本の重みの和) から取る。
struct FjView<'a> {
    fj: &'a mut Fj,
    p: &'a super::problem::MipProblem,
    row_cons: &'a [Vec<u32>],
}

impl super::localmip::ChainView for FjView<'_> {
    fn prob(&self) -> &super::problem::MipProblem {
        self.p
    }
    fn x(&self, j: usize) -> f64 {
        self.fj.x[j]
    }
    fn lo(&self, j: usize) -> f64 {
        self.fj.lb[j]
    }
    fn up(&self, j: usize) -> f64 {
        self.fj.ub[j]
    }
    fn act(&self, r: usize) -> f64 {
        self.row_cons[r].first().map_or(0.0, |&c| self.fj.cons[c as usize].lhs)
    }
    fn weight(&self, r: usize) -> f64 {
        self.row_cons[r].iter().map(|&c| self.fj.cons[c as usize].weight).sum()
    }
    fn viol_at(&self, r: usize, a: f64) -> f64 {
        if self.row_cons[r].is_empty() {
            return 0.0;
        }
        let (l, u) = (self.p.row_lo[r], self.p.row_up[r]);
        let v = (l - a).max(a - u).max(0.0);
        if v > self.fj.viol_tol { v } else { 0.0 }
    }
    fn for_col(&self, j: usize, f: &mut dyn FnMut(usize, f64)) {
        for &(r, b) in &self.p.cols[j] {
            if b != 0.0 {
                f(r, b);
            }
        }
    }
    fn row(&self, r: usize) -> &[(usize, f64)] {
        &self.p.rows[r]
    }
    fn tight_value(&self, i: usize, j: usize, a: f64) -> Option<f64> {
        if a == 0.0 {
            return None;
        }
        let (l, u) = (self.p.row_lo[i], self.p.row_up[i]);
        let act = self.act(i);
        let target = if act > u { u } else if act < l { l } else { return None };
        let mut d = (target - act) / a;
        if self.fj.is_int[j] {
            d = if d > 0.0 { (d - 1e-9).ceil() } else { (d + 1e-9).floor() };
        }
        let v = (self.fj.x[j] + d).clamp(self.fj.lb[j], self.fj.ub[j]);
        (v.is_finite() && (v - self.fj.x[j]).abs() > 1e-12).then_some(v)
    }
    fn below(&mut self, k: usize) -> usize {
        (self.fj.next_u64() % k.max(1) as u64) as usize
    }
    fn magnitude(&self) -> bool {
        true
    }
}
