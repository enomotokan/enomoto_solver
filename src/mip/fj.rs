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

#[derive(Clone, Copy)]
struct Cons {
    sense: Sense,
    /// 係数の並びの、[`FjMat::ent`] の中の始まりと長さ
    beg: u32,
    len: u32,
    rhs: f64,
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
    fresh: bool,
    weight_inc: f64,
    effort: u64,
    rows: FjRows,
    eq_tol: f64,
    viol_tol: f64,
    rng: u64,
    shift_buf: Vec<(f64, f64)>,
    /// 試作 `ENOMOTO_MIP_LSUNIFY` の flip の腕 ([`FjEngine`]): 違反がなく良い手もないとき、乱数の列の代わりに、費用を払っている列
    /// (費用 > 0 で下限より上、費用 < 0 で上限より下) を 1 つ選んで目的が良くなる向きへ 1 動かす (NuPBO の、満たされていない目的の項の反転)。
    /// FJ2 ([`fj2_search_from`]) では偽
    flip_obj: bool,
    /// 費用が 0 でない列 (`flip_obj` で使う)
    cost_cols: Vec<u32>,
    /// 目的の項の符号 (既定 −1 = 目的が下がる手のスコアが正)。`ENOMOTO_MIP_FJ_OBJSIGN=0` で +1 (HiGHS の写しの誤った向き。[`fj2_search_from`])
    obj_sign: f64,
}

/// FJ の仕事の秒の見積もり (`ENOMOTO_MIP_DET1T` の `J` の時計 [`crate::ticks::fj_clock`]) のための、触った行の数。手間 `effort` (触った非零) だけでは
/// 1 手間の秒が問題により 2〜19 ns とぶれる: 短い行をたくさん触る問題では、行の見出しの読み出しが重い (analysis/det1tfj_20261225)
#[derive(Clone, Copy, Default)]
struct FjRows {
    /// 重みを上げた行 ([`Fj::update_weights`])
    weight: u64,
    /// 動いた列の行 ([`Fj::do_move`])
    moved: u64,
}

/// 見積もりの重み (ns): 触った非零 1 つ、重みを上げた行 1 本、動いた列の行 1 本、組み立ての非零 1 つ。0.3 秒を超えた FJ2 102 回・44 問の実測に
/// 相対誤差で合わせた (analysis/det1tfj_20261225/fit.py。見積もり ÷ 実測は 0.34〜1.98)
const FJ_NS: [f64; 4] = [3.7, 94.0, 24.0, 38.0];

/// [`FjMat`] の 1 要素 (列または FJ の行の番号, 係数)。12 バイト (`(u32, f64)` は詰め物で 16 バイト)
#[derive(Clone, Copy)]
#[repr(C, packed(4))]
struct Ent(u32, f64);

/// FJ の行列: 問題の行を不等式の行 (等式・範囲の行は 2 本) に分けた形。境界・種・出発点に依らないので、同じ問題を探すスレッドの間で
/// 1 つを共有できる ([`FjShare`])。前はスレッドごと・呼び出しごとに、行 1 本・列 1 本ずつの `Vec` で持っていた
/// (uc720-7-4-4-8 の 4T で 1 スレッド約 0.9 GB、analysis/memtree_20261224/README.md)
pub(crate) struct FjMat {
    /// 問題の行 i の非零の係数は `ent[ebeg[i]..ebeg[i + 1]]` (2 本に分けた行も係数は 1 組)。目的の行 (`OBJTARGET`) は最後に続く
    ebeg: Vec<u32>,
    ent: Vec<Ent>,
    /// 列 j の (FJ の行, 係数) は `cent[cbeg[j]..cbeg[j + 1]]` (FJ の行の番号の順)
    cbeg: Vec<usize>,
    cent: Vec<Ent>,
    /// 問題の行 i の FJ の行は `rcon[i]..rcon[i + 1]` (0〜2 本)
    rcon: Vec<u32>,
    /// FJ の行 → 問題の行 (目的の行は `u32::MAX`)
    cons_row: Vec<u32>,
}

impl FjMat {
    #[inline]
    fn col(&self, j: usize) -> &[Ent] {
        &self.cent[self.cbeg[j]..self.cbeg[j + 1]]
    }

    #[inline]
    fn row(&self, c: &Cons) -> &[Ent] {
        &self.ent[c.beg as usize..c.beg as usize + c.len as usize]
    }

    /// 問題の行 `r` の FJ の行の番号
    #[inline]
    fn cons_of(&self, r: usize) -> std::ops::Range<usize> {
        self.rcon[r] as usize..self.rcon[r + 1] as usize
    }

    /// 組み立てる。`obj` は最後に足す目的の行 (試作 `OBJTARGET` の `f`)。係数のない行が右辺に反するか、`halt` が立てば `None`
    fn build(p: &super::problem::MipProblem, obj: &[(u32, f64)], halt: &dyn Fn() -> bool) -> Option<FjMat> {
        let z: usize = p.rows.iter().map(|r| r.len()).sum::<usize>() + obj.len();
        let mut ebeg: Vec<u32> = Vec::with_capacity(p.m + 2);
        let mut ent: Vec<Ent> = Vec::with_capacity(z);
        let mut rcon: Vec<u32> = Vec::with_capacity(p.m + 1);
        let mut cbeg = vec![0usize; p.n + 1];
        ebeg.push(0);
        rcon.push(0);
        let mut nc = 0u32;
        for i in 0..p.m {
            if halt() {
                return None;
            }
            let b = ent.len();
            ent.extend(p.rows[i].iter().filter(|&&(_, a)| a != 0.0).map(|&(j, a)| Ent(j as u32, a)));
            let sides = u32::from(p.row_lo[i].is_finite()) + u32::from(p.row_up[i].is_finite());
            if ent.len() == b {
                if (p.row_lo[i].is_finite() && !(1e-9 >= p.row_lo[i])) || (p.row_up[i].is_finite() && !(0.0 <= p.row_up[i] + 1e-9)) {
                    return None;
                }
            } else if sides == 0 {
                ent.truncate(b);
            } else {
                for &Ent(j, _) in &ent[b..] {
                    cbeg[j as usize + 1] += sides as usize;
                }
                nc += sides;
            }
            ebeg.push(ent.len() as u32);
            rcon.push(nc);
        }
        let mut cons_row: Vec<u32> = Vec::with_capacity(nc as usize + 1);
        for i in 0..p.m {
            for _ in rcon[i]..rcon[i + 1] {
                cons_row.push(i as u32);
            }
        }
        if !obj.is_empty() {
            ent.extend(obj.iter().map(|&(j, a)| Ent(j, a)));
            for &(j, _) in obj {
                cbeg[j as usize + 1] += 1;
            }
            ebeg.push(ent.len() as u32);
            cons_row.push(u32::MAX);
        }
        for j in 0..p.n {
            cbeg[j + 1] += cbeg[j];
        }
        let mut pos = cbeg.clone();
        let mut cent = vec![Ent(0, 0.0); cbeg[p.n]];
        for (ci, &r) in cons_row.iter().enumerate() {
            let i = if r == u32::MAX { p.m } else { r as usize };
            for &Ent(j, a) in &ent[ebeg[i] as usize..ebeg[i + 1] as usize] {
                let q = &mut pos[j as usize];
                cent[*q] = Ent(ci as u32, a);
                *q += 1;
            }
        }
        Some(FjMat { ebeg, ent, cbeg, cent, rcon, cons_row })
    }
}

/// 同じ問題を探すスレッドの間で [`FjMat`] を 1 つにするための置き場所。最初に要ったスレッドが組み立て、ほかはそれを待って使う
#[derive(Default)]
pub(crate) struct FjShare {
    mat: std::sync::Mutex<Option<std::sync::Arc<FjMat>>>,
    /// 同じ問題の Local-MIP の「整数を固定した LP」(`localmip/contlp.rs`) の行列
    pub(crate) lp: std::sync::Arc<crate::simplex::mip_lp::LpShare>,
}

impl FjShare {
    fn get(&self, p: &super::problem::MipProblem, halt: &dyn Fn() -> bool) -> Option<std::sync::Arc<FjMat>> {
        loop {
            match self.mat.try_lock() {
                Ok(mut g) => {
                    if g.is_none() {
                        *g = FjMat::build(p, &[], halt).map(std::sync::Arc::new);
                    }
                    return g.clone();
                }
                // ほかのスレッドが組み立てている間も、自分の止めの合図は見る
                Err(std::sync::TryLockError::WouldBlock) => {
                    if halt() {
                        return None;
                    }
                    std::thread::sleep(std::time::Duration::from_micros(200));
                }
                Err(std::sync::TryLockError::Poisoned(_)) => return FjMat::build(p, &[], halt).map(std::sync::Arc::new),
            }
        }
    }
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

    fn reset_incumbent(&mut self, m: &FjMat) {
        self.objective = (0..self.x.len()).map(|j| self.obj[j] * self.x[j]).sum();
        self.violated.clear();
        for (ci, c) in self.cons.iter_mut().enumerate() {
            c.lhs = m.row(c).iter().map(|&Ent(j, a)| a * self.x[j as usize]).sum();
            if c.score(c.lhs) < -self.viol_tol {
                c.viol_idx = self.violated.len() as i32;
                self.violated.push(ci as u32);
            } else {
                c.viol_idx = -1;
            }
        }
    }

    /// 変数 `v` の跳び先の値を計算し直す (HiGHS の `JumpMove::updateValue`)。
    fn update_value(&mut self, m: &FjMat, v: usize) {
        self.shift_buf.clear();
        let xi = self.x[v];
        let (lower, upper) = (self.lb[v], self.ub[v]);
        let mut cur_value = lower;
        let mut slope = 0.0;
        for &Ent(ci, a) in m.col(v) {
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

    /// ここまでの仕事の秒の見積もり (ns、[`FJ_NS`])
    fn ns(&self) -> f64 {
        FJ_NS[0] * self.effort as f64 + FJ_NS[1] * self.rows.weight as f64 + FJ_NS[2] * self.rows.moved as f64
    }

    fn reset_moves(&mut self, m: &FjMat, v: usize) {
        self.effort += m.col(v).len() as u64;
        self.update_value(m, v);
        let mv = self.moves[v].value;
        let d = mv - self.x[v];
        let mut s = self.obj_sign * self.obj_weight * self.obj_scale * self.obj[v] * d;
        for &Ent(ci, a) in m.col(v) {
            let c = &self.cons[ci as usize];
            s += c.weight * (c.score(c.lhs + a * d) - c.score(c.lhs));
        }
        self.moves[v].score = s;
        self.update_good(v);
    }

    fn update_weights(&mut self, m: &FjMat) {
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
                let c = self.cons[ci];
                dt += c.len as u64;
                self.rows.weight += 1;
                for &Ent(j, a) in m.row(&c) {
                    let j = j as usize;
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
                self.reset_moves(m, v);
            }
        }
        self.effort += dt;
    }

    fn select_variable(&mut self, m: &FjMat) -> usize {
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
        self.update_weights(m);
        if !self.violated.is_empty() {
            let k = (self.next_u64() % self.violated.len() as u64) as usize;
            let ci = self.violated[k] as usize;
            // 試作 `ENOMOTO_MIP_FJ_FRESH` (analysis/typegap_20261214 の候補 B): 跳び先の値は列が動いたときにしか計算し直さないので、
            // ほかの列の動きで古くなる (turia の目的の列 z は、最初の 0 のまま min-max の行を満たす値へ跳ばない)。違反の行から選ぶときに、
            // その行の列の跳び先と点数を今の点で計算し直す (手間は行の列の列の長さの和)
            if self.fresh {
                for &Ent(j, _) in m.row(&self.cons[ci]) {
                    self.reset_moves(m, j as usize);
                }
            }
            let row = m.row(&self.cons[ci]);
            if self.uniform() < 0.01 {
                let k = (self.next_u64() % row.len() as u64) as usize;
                return row[k].0 as usize;
            }
            let mut best = (f64::NEG_INFINITY, usize::MAX);
            for &Ent(j, _) in row {
                let s = self.moves[j as usize].score;
                if s > best.0 || (self.age_tie && s == best.0 && self.last[j as usize] < self.last[best.1]) {
                    best = (s, j as usize);
                }
            }
            return best.1;
        }
        if self.flip_obj && !self.cost_cols.is_empty() {
            // 費用を払っている列を、乱数で最大 25 回まで探す
            let tries = self.cost_cols.len().min(25);
            self.effort += tries as u64;
            for _ in 0..tries {
                let k = (self.next_u64() % self.cost_cols.len() as u64) as usize;
                let v = self.cost_cols[k] as usize;
                let c = self.obj[v];
                let to = if c > 0.0 { (self.x[v] - 1.0).max(self.lb[v]) } else { (self.x[v] + 1.0).min(self.ub[v]) };
                if to != self.x[v] {
                    self.moves[v].value = to;
                    return v;
                }
            }
        }
        (self.next_u64() % self.x.len() as u64) as usize
    }

    /// 診断 `F3`: 列 `j` の手を、組なら付け替え (相手の列) と合わせた点数の和で返す。手間は組の列を見た分
    fn group_move(&mut self, g: &super::localmip::ejmove::Grp, j: usize) -> (f64, Option<usize>) {
        let q = g.of[j];
        let own = self.moves[j].score;
        if q == u32::MAX {
            return (own, None);
        }
        let q = q as usize;
        if self.x[j] < 0.5 {
            return g.cur[q].map_or((own, None), |k| (own + self.moves[k].score, Some(k)));
        }
        self.effort += g.mem[q].len() as u64;
        let b = g.mem[q].iter().copied().filter(|&k| k != j && self.ub[k] >= 1.0).max_by(|&a, &b| self.moves[a].score.total_cmp(&self.moves[b].score));
        match b {
            Some(k) if g.exact[q] || self.moves[k].score > 0.0 => (own + self.moves[k].score, Some(k)),
            None if g.exact[q] => (f64::NEG_INFINITY, None),
            _ => (own, None),
        }
    }

    /// 診断 `F3`: 2 列が両方入る行の分の直し
    fn cross(&self, m: &FjMat, j: usize, k: usize) -> f64 {
        let (dj, dk) = (self.moves[j].value - self.x[j], self.moves[k].value - self.x[k]);
        let (a, b) = (m.col(j), m.col(k));
        let (mut x, mut y, mut s) = (0, 0, 0.0);
        while x < a.len() && y < b.len() {
            match a[x].0.cmp(&b[y].0) {
                std::cmp::Ordering::Less => x += 1,
                std::cmp::Ordering::Greater => y += 1,
                _ => {
                    let c = &self.cons[a[x].0 as usize];
                    let (u, v) = (a[x].1 * dj, b[y].1 * dk);
                    s += c.weight * (c.score(c.lhs + u + v) - c.score(c.lhs + u) - c.score(c.lhs + v) + c.score(c.lhs));
                    x += 1;
                    y += 1;
                }
            }
        }
        s
    }

    /// 診断 `F3`: [`Self::select_variable`] の組の形。(列, 一緒に動かす列) を返す
    fn select_group(&mut self, m: &FjMat, g: &super::localmip::ejmove::Grp, st: &mut [u64; 4]) -> (usize, Option<usize>) {
        // 候補を和の良い順に直し、最初に正になったもの
        let best = |s: &mut Self, js: &[usize], st: &mut [u64; 4], need: bool| -> Option<(usize, Option<usize>)> {
            let mut c: Vec<(f64, usize, Option<usize>)> = js.iter().map(|&j| { let (v, k) = s.group_move(g, j); (v, j, k) }).collect();
            c.retain(|t| if need { t.0 > 0.0 } else { t.0 > f64::NEG_INFINITY });
            c.sort_by(|a, b| b.0.total_cmp(&a.0));
            if c.is_empty() {
                return None;
            }
            // 診断の比べ (手間に数えない): 和の最良が、直した後も最良か
            let ex: Vec<f64> = c.iter().map(|t| t.0 + t.2.map_or(0.0, |k| s.cross(m, t.1, k))).collect();
            st[0] += 1;
            st[1] += u64::from(ex.iter().all(|&e| e <= ex[0] + 1e-9 * ex[0].abs().max(1.0)));
            for (t, &e) in c.iter().zip(&ex) {
                if let Some(k) = t.2 {
                    s.effort += (m.col(t.1).len() + m.col(k).len()) as u64;
                }
                if !need || e > 0.0 {
                    return Some((t.1, t.2));
                }
                st[2] += 1;
            }
            None
        };
        if !self.good.is_empty() {
            if self.uniform() < 0.001 {
                let z = self.next_u64() as usize % self.good.len();
                let j = self.good[z] as usize;
                let k = self.group_move(g, j).1;
                return (j, k);
            }
            let sample = self.good.len().min(25);
            self.effort += sample as u64;
            let js: Vec<usize> = (0..sample).map(|_| {
                let z = self.next_u64() as usize % self.good.len();
                self.good[z] as usize
            }).collect();
            if let Some(r) = best(self, &js, st, true) {
                return r;
            }
            // 抜き取りにない場合だけ全部見る
            let js: Vec<usize> = self.good.iter().map(|&j| j as usize).collect();
            self.effort += js.len() as u64;
            if let Some(r) = best(self, &js, st, true) {
                return r;
            }
        }
        self.update_weights(m);
        if !self.violated.is_empty() {
            let z = self.next_u64() as usize % self.violated.len();
            let ci = self.violated[z] as usize;
            let js: Vec<usize> = m.row(&self.cons[ci]).iter().map(|e| e.0 as usize).collect();
            if self.uniform() < 0.01 {
                let j = js[(self.next_u64() % js.len() as u64) as usize];
                let k = self.group_move(g, j).1;
                return (j, k);
            }
            return best(self, &js, st, false).unwrap_or((js[0], None));
        }
        let j = (self.next_u64() % self.x.len() as u64) as usize;
        let k = self.group_move(g, j).1;
        (j, k)
    }

    fn do_move(&mut self, m: &FjMat, v: usize) {
        let new_value = self.moves[v].value;
        let old = self.x[v];
        let delta = new_value - old;
        self.x[v] = new_value;
        self.nmoves += 1;
        if self.age_tie {
            self.last[v] = self.nmoves;
        }
        self.objective += self.obj[v] * delta;
        for &Ent(ci, a) in m.col(v) {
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
            // 行の中では変わらない (左辺はもう新しい値)
            let c = self.cons[ci];
            self.effort += c.len as u64;
            self.rows.moved += 1;
            // `ENOMOTO_MIP_EFFFIX` の `j`: 行の重みと、行の今と前の左辺の点数は、行の中で変わらないので 1 度だけ計る (式は同じでビットで同じ値)
            let (w0, so, sn) = if self.jfast { (c.weight, c.score(old_lhs), c.score(new_lhs)) } else { (0.0, 0.0, 0.0) };
            for &Ent(j, b) in m.row(&c) {
                let j = j as usize;
                if j == v {
                    continue;
                }
                // 行 ci の左辺の変化を、変数 j の手のスコアに反映する (HiGHS の `modifyMove`)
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
        self.reset_moves(m, v);
    }
}

/// 行の重みの単位: 試作 `ENOMOTO_MIP_LSBOOST` の `w` (NuPBO の制約の重みの正規化、analysis/pbls_20261202 の 6・7 節) なら 1 / 係数の絶対値の平均、ほかは 1。
/// 重みに掛けるので、行の違反を係数の平均で割って数えるのと同じ (違反かどうかの判定は変えない)
fn row_wscale(row: impl ExactSizeIterator<Item = f64>) -> f64 {
    let len = row.len();
    if !super::lsboost('w') || len == 0 {
        return 1.0;
    }
    let mean = row.map(|a| a.abs()).sum::<f64>() / len as f64;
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
    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の腕 2・3 ([`super::lcgprimal`]): 立っていれば [`fj2_search_from`] が違反の行の数が最も少なかった点を
    /// [`FJ_LEAST`] に残す (写す間隔は `LSBOOST` の `v` と同じく、前に写してから列の数以上の手間。解き方は変えない)
    pub(super) static FJ_KEEP_LEAST: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`FJ_KEEP_LEAST`] のときの、最後の [`fj2_search_from`] の違反の最も少ない点 (解が出たら `None`)
    pub(super) static FJ_LEAST: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
}

/// [`fj2_search_from`] の組み立て (行の 2 本化・重み・左辺・全列の跳び先とスコア) を切り出したもの。順と式は前と同じ。
/// `objtarget` が偽なら試作 `ENOMOTO_MIP_OBJTARGET` の `f` の目的の行は足さない ([`FjEngine`] から)。`halt` が立てば `None`
#[allow(clippy::type_complexity)]
fn fj_build(p: &super::problem::MipProblem, lo: &[f64], up: &[f64], start: Option<&[f64]>, seed: u64, objtarget: bool, share: Option<&FjShare>, halt: &dyn Fn() -> bool) -> Option<(Fj, std::sync::Arc<FjMat>, u64, Option<u32>)> {
    let n = p.n;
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
    // 試作 `ENOMOTO_MIP_OBJTARGET` の `f` (analysis/objtarget_20261119/): 目的の行 `c x <= T` を固い行として足す (違反として数える)。
    // T = U − α (U − L) (U = 全体の最良の暫定解、なければ T = L、L = 根の LP の値。外側の目的値から定数項を引く)。根より前 (L がない) では足さない。
    // 目的の行だけに反する点も解として記録する (目標は道案内で、届かなくても解を失わない)
    let mut obj_row: Option<(Vec<(u32, f64)>, f64)> = None;
    if objtarget && super::objtarget('f') && p.cost.iter().any(|&c| c != 0.0) {
        if let Some((l, u)) = super::objtarget_bounds() {
            let alpha = tunable!("ENOMOTO_T_MIP_OBJTARGET_ALPHA", 0.5, f64);
            let t = if u.is_finite() && u > l { u - alpha * (u - l) } else { l } - p.offset;
            obj_row = Some(((0..n).filter(|&j| p.cost[j] != 0.0).map(|j| (j as u32, p.cost[j])).collect(), t));
        }
    }
    // 準備 (行の組み立てと手の点数の初期化、どちらも O(非零)) の間も止めの合図と時間の上限を見る (行・列ごと)。見ないと、大きな問題では
    // 合図から止まるまで準備の分だけ待たせる (square47 の 4T・60 秒: FJ のスレッドを待つのに 1.61 秒かかり、上限を 1.9 秒越えた。
    // analysis/hybrid_20261202 41 節)。止まったら解なし (準備の途中の点は使わない)
    let mat = match (share, &obj_row) {
        (Some(sh), None) => sh.get(p, halt)?,
        _ => std::sync::Arc::new(FjMat::build(p, obj_row.as_ref().map_or(&[], |o| &o.0), halt)?),
    };
    let mut cons: Vec<Cons> = Vec::with_capacity(mat.cons_row.len());
    for i in 0..p.m {
        if halt() {
            return None;
        }
        if mat.cons_of(i).is_empty() {
            continue;
        }
        let (beg, len) = (mat.ebeg[i], mat.ebeg[i + 1] - mat.ebeg[i]);
        let ws = row_wscale(mat.ent[beg as usize..mat.ebeg[i + 1] as usize].iter().map(|e| e.1));
        for (sense, rhs) in [(Sense::Gte, p.row_lo[i]), (Sense::Lte, p.row_up[i])] {
            if rhs.is_finite() {
                cons.push(Cons { sense, beg, len, rhs, weight: ws, lhs: 0.0, viol_idx: -1, wscale: ws });
            }
        }
    }
    let mut obj_ci: Option<u32> = None;
    if let Some((row, t)) = &obj_row {
        // 連鎖の手 (`ENOMOTO_MIP_FJ_CHAIN`) では問題の行でないので選ばない (`cons_row` が `u32::MAX`)
        obj_ci = Some(cons.len() as u32);
        let ws = row_wscale(row.iter().map(|e| e.1));
        cons.push(Cons { sense: Sense::Lte, beg: mat.ebeg[p.m], len: row.len() as u32, rhs: *t, weight: ws, lhs: 0.0, viol_idx: -1, wscale: ws });
    }
    let nnz = mat.cent.len() as u64;
    let mut s = Fj {
        lb,
        ub,
        is_int: p.is_int.clone(),
        obj: p.cost.clone(),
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
        fresh: env_str!("ENOMOTO_MIP_FJ_FRESH").is_some(),
        effort: 0,
        rows: FjRows::default(),
        eq_tol: 1e-9,
        viol_tol: feastol,
        rng: seed | 1,
        shift_buf: Vec::new(),
        flip_obj: false,
        cost_cols: Vec::new(),
        // 目的の符号 (2026-12-02 の直し、analysis/lsboost_20261202 の 0 節): 最小化なので、目的を d 動かす手の目的の項は −c d (目的が下がれば正)。
        // HiGHS の FJ (1.15.1) の写しは +c d で、実行可能な点で目的の重みを上げるたびに目的を悪くする手を「良い」としていた
        // (Spoorendonk 2026 が報告した HiGHS の FJ の符号の誤り。参照実装 sintef/feasibilityjump は −c d)。`=0`・`off` で前の向き
        obj_sign: if env_def!("ENOMOTO_MIP_FJ_OBJSIGN", "1").is_some() { -1.0 } else { 1.0 },
    };
    s.reset_incumbent(&mat);
    s.effort += nnz;
    for v in 0..n {
        if halt() {
            return None;
        }
        s.reset_moves(&mat, v);
    }
    Some((s, mat, nnz, obj_ci))
}

/// [`fj2_search`] で、出発点を `start` にするもの (整数列は四捨五入、境界に収める。`None` なら各列の下限 (なければ上限、なければ 0))
/// 試作 `ENOMOTO_MIP_ROOTLCGCORE` の `f` (analysis/worse_primal_20261211 7.9 節): 4T の根の LP の同時実行の間、FJ のスレッドの FJ・Local-MIP を
/// 休ませて、そのコアを LCG の専用スレッドに回す。主が立てて下ろす。FJ のスレッド ([`FJ_THREAD`]) だけが [`hold_now`] で待つ
pub(crate) static FJ_HOLD: crate::solve_id::Val<bool> = crate::solve_id::Val::new(|| false);

thread_local! {
    /// FJ のスレッドか ([`FJ_HOLD`] で待つのはこのスレッドだけ)
    pub(crate) static FJ_THREAD: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`hold_now`] で待った秒の合計 (終わりの時刻をその分だけ後ろにずらす)
    static HELD: std::cell::Cell<std::time::Duration> = const { std::cell::Cell::new(std::time::Duration::ZERO) };
}

/// 並列の区間の口 (試作 `ENOMOTO_MIP_PARHOLD`、利用者の方針 2026-12-13、analysis/parlcg_20261213): 今空いているコアの数を出す。
/// 空き = スレッドの数 − 1 (主の流れ) − 並列の区間が主のほかに使っている本数 ([`PAR_EXTRA`])。解探しのスレッド ([`SEARCH_ID`] の番号を持つ
/// スレッド: PRECHAIN の FJ/Local-MIP、根に残る FJ、FJLCG の worker) は、番号が空きの数以上の間 [`hold_now`]・[`hold_point`] で休み
/// (状態は保つ。休んだ秒は時間の枠を後ろにずらす)、空きが戻れば再開する。空きの数が変わるのは並列の区間 ([`ParHold`]) の出入りだけで、
/// 出入りは主の流れの決まった所 (P の始めと終わりなど) で決まる
pub(crate) static PAR_EXTRA: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
/// 求解のスレッドの数 (空きの数の元。[`set_threads`] で置く。0 なら口を使わない)
static PAR_THREADS: crate::solve_id::Val<usize> = crate::solve_id::Val::new(|| 0);

/// `ENOMOTO_MIP_PARHOLD=文字` (2026-12-13 から既定は `prc`、`=0`・`off` で前の形 (切)。analysis/combo_20261213、HEAD5 の依頼・利用者の承認。
/// 根拠: PRBPAR・PRGROW と組んだ cmb の既定との秒の sgm 比 P58 1T 0.985・4T 0.954、lcgproof 1T 0.919・4T 1.095): どの並列の区間で解探しを休ませるか。`p` 前処理の並列の区間 (`PRBPAR` の P・`PARLCG` の裏の探索)、
/// `r` 根の LP の内点法の並列の分解 ([`crate::interior_point::kkt::IpmKkt::factor`])、`c` 根のカットの周と根のヒューリスティクスの段
/// (主の分離の並列・裏のカット・PAR4ROLE の手伝い・ROOTLPP の手伝い・解発見スレッド。[`root_hold`]。PRECHAIN が根に残す本数も空きの数まで増やす)
pub(crate) fn parhold(c: char) -> bool {
    env_def!("ENOMOTO_MIP_PARHOLD", "prc").is_some_and(|v| v.contains(c))
}

/// 求解のスレッドの数を置く (主の求解の始め)
pub(crate) fn set_threads(t: usize) {
    PAR_THREADS.store(t, std::sync::atomic::Ordering::Relaxed);
}

/// 今空いているコアの数 (主の流れのほか)。口を使わないなら `usize::MAX`
pub(crate) fn free_cores() -> usize {
    let t = PAR_THREADS.load(std::sync::atomic::Ordering::Relaxed);
    if t == 0 {
        return usize::MAX;
    }
    (t - 1).saturating_sub(PAR_EXTRA.load(std::sync::atomic::Ordering::Relaxed))
}

/// 並列の区間の見張り: 区間が主のほかに `extra` 本使う ([`PAR_EXTRA`] に足し、落とすと引く)。`extra` が 0 なら何もしない
pub(crate) struct ParHold(usize);

impl ParHold {
    pub(crate) fn enter(extra: usize) -> Self {
        if extra > 0 {
            PAR_EXTRA.fetch_add(extra, std::sync::atomic::Ordering::Relaxed);
            PAR_OWN.with(|o| o.set(o.get() + extra));
        }
        ParHold(extra)
    }
}

impl Drop for ParHold {
    fn drop(&mut self) {
        if self.0 > 0 {
            PAR_EXTRA.fetch_sub(self.0, std::sync::atomic::Ordering::Relaxed);
            PAR_OWN.with(|o| o.set(o.get().saturating_sub(self.0)));
        }
    }
}

thread_local! {
    /// [`PAR_EXTRA`] のうち、このスレッドが自分で足した分
    static PAR_OWN: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

/// ほかのスレッドが足した並列の区間の本数 ([`PAR_EXTRA`] − 自分の分)。自分の中の並列の区間を待って止まらないように分ける ([`super::rootalns`])
pub(crate) fn par_extra_others() -> usize {
    PAR_EXTRA.load(std::sync::atomic::Ordering::Relaxed).saturating_sub(PAR_OWN.with(|o| o.get()))
}

/// 求解のスレッドの数 ([`set_threads`] で置いた値。口を使わないなら 0)
pub(crate) fn par_threads() -> usize {
    PAR_THREADS.load(std::sync::atomic::Ordering::Relaxed)
}

/// `ENOMOTO_MIP_PARHOLD` の `c` (根のカットの周と根のヒューリスティクスの段、HEAD5 の依頼 2026-12-13): 主の求解の根の流れ
/// ([`root_begin`] から木の始めまで、主のスレッドの上) で口を使うか
pub(crate) fn root_on() -> bool {
    parhold('c') && par_threads() > 1 && ROOT_FLOW.with(|f| f.get())
}

/// `c`: 主の求解の根の LP の後に主のスレッドで呼ぶ (ここから木の始めまでが根の段)
pub(crate) fn root_begin() {
    if parhold('c') {
        ROOT_FLOW.with(|f| f.set(true));
    }
}

/// `c`: 主の流れの並列の区間 (分離の `thread::scope` で `nth` 本、主も 1 本として数える) の見張り
pub(crate) fn sep_hold(nth: usize) -> ParHold {
    ParHold::enter(if root_on() { nth.saturating_sub(1) } else { 0 })
}

thread_local! {
    /// `c`: 根の段で主のほかに動く区間 (名前と見張り)。出入りは主の流れの決まった所 ([`root_hold`]・[`root_release`])。
    /// 木の始めと次の求解の始めで全部下ろす ([`root_release_all`])
    static ROOT_HOLDS: std::cell::RefCell<Vec<(&'static str, ParHold)>> = const { std::cell::RefCell::new(Vec::new()) };
    /// `c`: 主の求解の根の段の主のスレッドか ([`root_begin`] で立て、[`root_release_all`] で下ろす)
    static ROOT_FLOW: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `c`: 名前 `name` の区間に `extra` 本足す (同じ名前は重ねられる)。口を使わないなら何もしない
pub(crate) fn root_hold(name: &'static str, extra: usize) {
    if extra > 0 && root_on() {
        ROOT_HOLDS.with(|h| h.borrow_mut().push((name, ParHold::enter(extra))));
    }
}

/// `c`: 名前 `name` の区間の本数
pub(crate) fn root_count(name: &'static str) -> usize {
    ROOT_HOLDS.with(|h| h.borrow().iter().filter(|(n, _)| *n == name).map(|(_, p)| p.0).sum())
}

/// `c`: 名前 `name` の区間を全部下ろす
pub(crate) fn root_release(name: &'static str) {
    ROOT_HOLDS.with(|h| h.borrow_mut().retain(|(n, _)| *n != name));
}

/// `c`: 全部の区間を下ろし、根の段を終える (木の始め・求解の始め)
pub(crate) fn root_release_all() {
    ROOT_HOLDS.with(|h| h.borrow_mut().clear());
    ROOT_FLOW.with(|f| f.set(false));
}

thread_local! {
    /// 解探しのスレッドの番号 (0 から。番号が空きの数以上の間は休む)。解探しのスレッドでなければ `None`
    pub(crate) static SEARCH_ID: std::cell::Cell<Option<usize>> = const { std::cell::Cell::new(None) };
}

thread_local! {
    /// 解探しのスレッドの止めの合図 (立っていれば空きの数で休まない。止める側が join で待つので、休んだままだと止まらない:
    /// 受け取られずに残った PARLCG の区間で空きが 0 のまま、求解の終わりの PRECHAIN の join で止まった。analysis/parlcg_20261213 4 節)
    pub(crate) static HOLD_STOP: std::cell::RefCell<Option<Box<dyn Fn() -> bool>>> = const { std::cell::RefCell::new(None) };
}

fn hold_wanted() -> bool {
    // 止めの合図が立っていれば、どちらの印でも休まない (止める側が join で待つ。[`FJ_HOLD`] も、それを立てた根の LP の区間から
    // 下ろさずに抜けて join する道 (1 スレッドの根の LCG で閉じたとき) があるので、合図を先に見る)
    if HOLD_STOP.with(|h| h.borrow().as_ref().is_some_and(|f| f())) {
        return false;
    }
    (FJ_THREAD.with(|f| f.get()) && FJ_HOLD.load(std::sync::atomic::Ordering::Relaxed))
        || SEARCH_ID.with(|f| f.get()).is_some_and(|i| i >= free_cores())
}

/// 解探しのスレッドの休みの点 (区切りで呼ぶ)。休む印が立っていれば下りるまで待ち、待った秒を時間の枠に足す
pub(crate) fn hold_point() {
    if hold_wanted() {
        let t = Instant::now();
        while hold_wanted() {
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
        HELD.with(|h| h.set(h.get() + t.elapsed()));
    }
}

/// 探索の始めに控える、このスレッドがそれまでに休んだ秒 ([`hold_now`]・[`held_since`] に渡す)。休んだ秒の合計はスレッドの始めからの累計なので、
/// 控えずに区切りごとの終わりと比べると、一度休んだスレッドの区切りがどれも「それまでの休みの合計」だけ延びる (analysis/contlperr_20261227 の
/// 8 節)。`ENOMOTO_MIP_HOLD_CUM=1` で前の形 (控えない)
pub(crate) fn held_base() -> std::time::Duration {
    if hold_cum() { std::time::Duration::ZERO } else { HELD.with(|h| h.get()) }
}

/// `base` ([`held_base`]) を控えてから休んだ秒。前の形 (`ENOMOTO_MIP_HOLD_CUM=1`) では 0
pub(crate) fn held_since(base: std::time::Duration) -> std::time::Duration {
    if hold_cum() { std::time::Duration::ZERO } else { HELD.with(|h| h.get()).saturating_sub(base) }
}

fn hold_cum() -> bool {
    env_str!("ENOMOTO_MIP_HOLD_CUM").is_some_and(|v| v == "1")
}

/// 終わりの時刻と比べる今の時刻。[`FJ_HOLD`] が立っていて FJ のスレッドなら (または解探しのスレッドで番号が空きの数以上なら) 下りるまで待ち、
/// 探索の始め (`base`、[`held_base`]) から待った秒を今の時刻から引く (待った分だけ時間の枠を後ろにずらす)。印がなければ `Instant::now()` と同じ
pub(crate) fn hold_now(base: std::time::Duration) -> Instant {
    if FJ_THREAD.with(|f| f.get()) || SEARCH_ID.with(|f| f.get()).is_some() {
        hold_point();
        let h = HELD.with(|h| h.get()).saturating_sub(base);
        let now = Instant::now();
        return now.checked_sub(h).unwrap_or(now);
    }
    Instant::now()
}

pub(super) fn fj2_search_from(p: &super::problem::MipProblem, lo: &[f64], up: &[f64], start: Option<&[f64]>, time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>) -> Option<Vec<f64>> {
    fj2_search_shared(p, lo, up, start, time_cap, seed, stop, None)
}

/// FJ2 の 1 回の手間の上限。既定では上限なし (最後の改善からの上限で止まる)、`ENOMOTO_MIP_NOCONST=0` で前の形の「非零の数 × 1024」([`crate::noconst_pre`] の `fjtot`)
fn fj2_total_cap(nnz: u64, mult: u64) -> u64 {
    crate::noconst_pre::or(crate::noconst_pre::Np::FjTot, u64::MAX, (nnz << 10) * mult)
}

/// [`fj2_search_from`] で、同じ問題 `p` を探すほかのスレッドと行列を共有するもの (`share` は `p` ごとに 1 つ)
#[allow(clippy::too_many_arguments)]
pub(super) fn fj2_search_shared(p: &super::problem::MipProblem, lo: &[f64], up: &[f64], start: Option<&[f64]>, time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>, share: Option<&FjShare>) -> Option<Vec<f64>> {
    let _tk = crate::mip::tkscan::span("fj2");
    let t_b = Instant::now();
    let n = p.n;
    if n == 0 {
        return None;
    }
    let held0 = held_base();
    let t_end = Instant::now() + crate::cancel::secs(time_cap);
    // 試作 `ENOMOTO_MIP_TICKS` の `j` ([`crate::ticks::vclock`]): 終わりを手間で数える
    let tk_end = crate::ticks::vclock().then(|| crate::ticks::total() + time_cap.max(0.0) * 1e9);
    // `ENOMOTO_MIP_DET1T` の `J` ([`crate::ticks::with_fj_clock`]): 終わりを FJ の仕事の ns ([`Fj::ns`]) で数える
    let fj_end = crate::ticks::fj_clock().map(|t| t + time_cap.max(0.0) * 1e9);
    let past_end = || if let (Some(e), Some(t)) = (fj_end, crate::ticks::fj_clock()) { t >= e } else { match tk_end { Some(e) => crate::ticks::total() >= e, None => hold_now(held0) >= t_end } };
    let halt = || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped() || past_end();
    // 診断 `ENOMOTO_MIP_DEBUG_CHAINCNT` ([`super::localmip::ejmove::FjDiag`]。ほかでは None)
    let mut dg = super::localmip::ejmove::FJD.with(|c| c.borrow_mut().take());
    let mut start_g: Vec<f64> = Vec::new();
    if let Some(g) = dg.as_mut().and_then(|d| d.grp.as_mut()) {
        start_g = start.map_or_else(|| (0..n).map(|j| if lo[j].is_finite() { lo[j] } else if up[j].is_finite() { up[j] } else { 0.0 }).collect(), |x| x.to_vec());
        g.settle(&mut start_g, up);
    }
    let start = if start_g.is_empty() { start } else { Some(&start_g[..]) };
    let Some((mut s, mat, nnz, obj_ci)) = fj_build(p, lo, up, start, seed, true, share, &halt) else {
        super::localmip::ejmove::FJD.with(|c| *c.borrow_mut() = dg);
        return None;
    };
    let mat = &*mat;
    if let Some(g) = dg.as_ref().and_then(|d| d.grp.as_ref()) {
        // 組の行は重みから外す (組はいつも満たすので、違反にも出ない)
        for r in (0..p.m).filter(|&r| g.is_row[r]) {
            for c in mat.cons_of(r) {
                s.cons[c].weight = 0.0;
                s.cons[c].wscale = 0.0;
            }
        }
        for v in 0..n {
            s.reset_moves(mat, v);
        }
    }
    // 手間の上限 (全体は [`fj2_total_cap`]、最後の改善からは非零の数 × 256)。`ENOMOTO_T_MIP_FJ_EFFORT_MULT` 倍にする (診断用、既定 1)
    let mult = tunable!("ENOMOTO_T_MIP_FJ_EFFORT_MULT", 1u64, u64).max(1);
    let max_total = fj2_total_cap(nnz.max(1), mult);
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
    crate::ticks::fj_clock_add(FJ_NS[3] * nnz as f64);
    let (ns0, mut ns_last) = (s.ns(), s.ns());
    let t0 = Instant::now();
    let mut why = "select";
    let mut steps = 0u64;
    // `ENOMOTO_MIP_FJ_CHAIN` (試作): 局所最適 (良い変数がない) で、違反行から連鎖の手 ([`super::localmip::chain_move`]、
    // スコアは FJ と同じ重み付きの違反量の減り) を試し、正なら当てる
    let dg_jump0 = dg.as_ref().map_or(0, |d| d.jump);
    let chain = env_str!("ENOMOTO_MIP_FJ_CHAIN").is_some() || dg.as_ref().is_some_and(|d| d.chain || d.ej.is_some());
    let chain_depth = tunable!("ENOMOTO_T_MIP_LOCALMIP_CHAIN_DEPTH", crate::noconst_pre::or(crate::noconst_pre::Np::LmDep, 1_000_000, 32usize), usize);
    let set_of = if chain { super::localmip::set_rows(p, &s.lb, &s.ub) } else { Vec::new() };
    let (mut chain_tries, mut chain_ok, mut chain_cols) = (0u64, 0u64, 0u64);
    let (mut chain_same, mut chain_diff) = (0u64, 0u64);
    let mut n_best = 0u64;
    let mut eject = (super::fjeject::on() && dg.is_none()).then(|| super::fjeject::Eject::new(p, nnz));
    // 試作 `ENOMOTO_MIP_LSBOOST` の `v` (解がないときの再出発): 解がまだなく、最後の改善からの手間の上限に着いたら、全体の手間の上限までは
    // 違反の行の数が最も少なかった点 (この呼び出しの中の最良。写す間隔の分だけずれることがある) へ戻り、そこで違反している行ごとに 1 列 (有界の整数列から乱数で) を境界の中の乱数の値に
    // 置き直し、重みは残したまま続ける (重みを 1 に戻すと highschool1-aigio の 4T で違反の最少が 69 行、残すと 43 行)。崩す量は違反の残った行の数で決まる (新しい定数を置かない)。解が見つかれば今までどおり止める
    let lv_restart = super::lsboost('v');
    let no_total_cap = NO_TOTAL_CAP.with(|c| c.get());
    let mut lv: Option<(Vec<f64>, Vec<u32>)> = None;
    let mut lv_eff = 0u64;
    let mut fj_restarts = 0u64;
    let keep_least = FJ_KEEP_LEAST.with(|c| c.get());
    let mut least: Option<Vec<f64>> = None;
    let mut least_eff = 0u64;
    loop {
        steps += 1;
        if let Some(d) = dg.as_mut() {
            d.jump = dg_jump0 + s.effort;
            d.steps += 1;
            d.least = d.least.min(s.violated.len());
            d.locals += u64::from(s.good.is_empty());
            if s.violated.is_empty() && d.first.is_none() {
                d.first = Some((d.jump, d.ch));
            }
            if d.total() >= d.cap {
                why = "diag";
                break;
            }
        }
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
            if keep_least && best_viol > 0 && (least.is_none() || s.effort - least_eff >= n as u64) {
                least = Some(s.x.clone());
                least_eff = s.effort;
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
                n_best += 1;
                check = true;
            }
        }
        if check {
            // 手間の単位 ([`crate::ticks`]): 前の確認からの effort を足す (手間の期限も見る)
            crate::ticks::add(crate::ticks::HEUR, s.effort - effort_last_check);
            let ns = s.ns();
            crate::ticks::fj_clock_add(ns - ns_last);
            ns_last = ns;
            effort_last_check = s.effort;
            if s.effort - effort_last_improve > max_since || (s.effort > max_total && !no_total_cap) {
                if lv_restart && best_x.is_none() && s.effort <= max_total {
                    if let Some((x, viol)) = lv.as_ref() {
                        fj_restarts += 1;
                        let mut x = x.clone();
                        for &ci in viol {
                            let cs: Vec<usize> = mat.row(&s.cons[ci as usize]).iter().map(|&Ent(j, _)| j as usize).filter(|&j| s.is_int[j] && s.lb[j].is_finite() && s.ub[j].is_finite() && s.lb[j] < s.ub[j]).collect();
                            if cs.is_empty() {
                                continue;
                            }
                            let j = cs[(s.next_u64() % cs.len() as u64) as usize];
                            x[j] = (s.lb[j] + ((s.ub[j] - s.lb[j] + 1.0) * s.uniform()).floor()).min(s.ub[j]);
                        }
                        s.x = x;
                        s.reset_incumbent(mat);
                        let mut halted = false;
                        for v in 0..n {
                            if halt() {
                                halted = true;
                                break;
                            }
                            s.reset_moves(mat, v);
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
            if crate::ticks::over() || past_end() || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped() {
                why = "time/stop";
                break;
            }
        }
        if let Some(d) = dg.as_mut().filter(|d| d.grp.is_some()) {
            let (g, st) = (d.grp.as_mut().unwrap(), &mut d.pair);
            let (j, k) = s.select_group(mat, g, st);
            if j == usize::MAX {
                break;
            }
            s.do_move(mat, j);
            if let Some(k) = k {
                s.do_move(mat, k);
                st[3] += 1;
            }
            for j in [Some(j), k].into_iter().flatten() {
                let q = g.of[j];
                if q != u32::MAX {
                    if s.x[j] > 0.5 {
                        g.cur[q as usize] = Some(j);
                    } else if g.cur[q as usize] == Some(j) {
                        g.cur[q as usize] = None;
                    }
                }
            }
            continue;
        }
        if let Some(ej) = eject.as_mut().filter(|_| s.good.is_empty()) {
            // 試作 `ENOMOTO_MIP_FJ_EJECT` ([`super::fjeject`])
            if let Some(lim) = ej.local(s.violated.len(), best_viol, n_best, s.effort) {
                let k = (s.next_u64() % s.violated.len() as u64) as usize;
                let r = mat.cons_row[s.violated[k] as usize];
                if r != u32::MAX {
                    let e0 = s.effort;
                    let (mv, add) = ej.propose(&mut FjView { fj: &mut s, p, mat }, r as usize, e0, lim, &|| crate::ticks::over() || halt());
                    s.effort += add;
                    if let Some(mv) = mv {
                        for (k, val) in mv {
                            s.moves[k].value = val;
                            s.do_move(mat, k);
                        }
                        continue;
                    }
                }
            }
        }
        if chain && s.good.is_empty() && !s.violated.is_empty() {
            let k = (s.next_u64() % s.violated.len() as u64) as usize;
            let r = mat.cons_row[s.violated[k] as usize];
            if r == u32::MAX {
                let v = s.select_variable(mat);
                if v == usize::MAX {
                    break;
                }
                s.do_move(mat, v);
                continue;
            }
            let r = r as usize;
            chain_tries += 1;
            let mut view = FjView { fj: &mut s, p, mat };
            let abort = || {
                if tk_end.is_some() && crate::ticks::over() {
                    return true;
                }
                past_end() || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped()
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
            } else if let Some(d) = dg.as_mut() {
                let vw = &super::localmip::ejmove::VIEW_WORK;
                let v0 = vw.with(|c| c.get());
                d.tries += 1;
                let mut res = None;
                if d.chain {
                    res = super::localmip::chain_move(&mut view, r, chain_depth, 64, &set_of, &abort).map(|t| (t.0, t.1, 0));
                    d.ch += vw.with(|c| c.get()) - v0;
                } else if let Some(e) = d.ej.as_mut() {
                    let o0 = e.own.get();
                    e.host = d.jump;
                    res = e.propose(&mut view, r, 64).map(|m| (0.0, m, 0));
                    d.ch += e.own.get() - o0;
                }
                d.ok += u64::from(res.is_some());
                res
            } else {
                super::localmip::chain_move(&mut view, r, chain_depth, 64, &set_of, &abort)
            };
            if let Some((_, mv, eff)) = res {
                s.effort += eff;
                chain_ok += 1;
                chain_cols += mv.len() as u64;
                for (k, val) in mv {
                    s.moves[k].value = val;
                    s.do_move(mat, k);
                }
                continue;
            }
        }
        let v = s.select_variable(mat);
        if v == usize::MAX {
            break;
        }
        s.do_move(mat, v);
    }
    if dg.is_some() {
        super::localmip::ejmove::FJD.with(|c| *c.borrow_mut() = dg);
    }
    if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some_and(|v| v == "2") && best_x.is_none() {
        // 終わったときに違反している行の形 (向き・長さ・連続列の数・右辺) を数える
        let mut kinds: std::collections::BTreeMap<String, usize> = std::collections::BTreeMap::new();
        for &ci in &s.violated {
            let c = &s.cons[ci as usize];
            let nc = mat.row(c).iter().filter(|&&Ent(j, _)| !s.is_int[j as usize]).count();
            let k = format!("{} len {} cont {} rhs {:.4}", if c.sense == Sense::Lte { "<=" } else { ">=" }, c.len, nc, c.rhs);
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
    if let Some(e) = &eject {
        e.finish(s.effort);
        if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
            e.report(s.effort, t0.elapsed().as_secs_f64());
        }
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
    crate::ticks::fj_clock_add(s.ns() - ns_last);
    crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::FJ_TOTAL, s.effort as f64, max_total as f64);
    crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::FJ_SINCE, (s.effort - effort_last_improve) as f64, max_since as f64);
    FJ_LAST.with(|c| c.set((start_viol, first_steps, first_effort, steps)));
    if keep_least {
        FJ_LEAST.with(|c| *c.borrow_mut() = if best_x.is_some() { None } else { least });
    }
    if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
        eprintln!(
            "MIP:   FJ2{repaired}: {} rows (as inequalities), {} nonzeros, {steps} steps, effort {} (max {max_total}), least violated rows {best_viol}, found {} (objective {best_obj:.6e}), stopped by {why}, restarts {fj_restarts}, chain {chain_ok}/{chain_tries} ({chain_cols} columns, check same {chain_same} differ {chain_diff}), rows touched {}+{}, estimated {:.3}s + build {:.3}s, build {:.3}s, {:.3}s",
            s.cons.len(),
            nnz,
            s.effort,
            best_x.is_some(),
            s.rows.weight,
            s.rows.moved,
            (s.ns() - ns0) * 1e-9,
            FJ_NS[3] * nnz as f64 * 1e-9,
            (t0 - t_b).as_secs_f64(),
            t0.elapsed().as_secs_f64()
        );
    }
    best_x
}

/// 試作 `ENOMOTO_MIP_LSUNIFY` ([`super::lsunify`]) の FJ: [`fj2_search_from`] と同じ組み立て・同じ手 (jump) で、作り直さずに続きから回せるもの。
/// - [`FjEngine::run`] は FJ2 の既定の道 (連鎖の手・再出発 `v`・LP 修復・目的の行 `OBJTARGET` を除く) の 1 手ごとの手順をそのまま回す。
///   新しく作った直後に FJ2 と同じ上限で回せば、FJ2 と同じ手を同じ順に打つ ([`tests::engine_matches_fj2`] で確かめる)。
/// - [`FjEngine::set_values`] は外 (Local-MIP の腕) で動いた列を当てる (FJ の連鎖の手と同じく、跳び先をその値にして `do_move`)。
///   手のキャッシュは動いた列の行の分だけ差分で直るので、作り直し (非零の約 2 倍) は要らない。
/// - 行の重みは問題の行ごとに足し引きできる ([`FjEngine::add_row_weight`]、Local-MIP と重みを分け合う)。
pub(super) struct FjEngine {
    s: Fj,
    mat: std::sync::Arc<FjMat>,
    nnz: u64,
    /// これまでに記録した最良の目的値 (前処理の後の問題の `c x`、定数項なし)。これより相対 1e-4 以上良い実行可能な点だけを解とする
    best_obj: f64,
    effort_last_check: u64,
}

impl FjEngine {
    /// FJ2 と同じ組み立て (`start` が `None` なら各列の下限 (なければ上限、なければ 0) から)
    pub(super) fn new(p: &super::problem::MipProblem, lo: &[f64], up: &[f64], start: Option<&[f64]>, seed: u64, halt: &dyn Fn() -> bool) -> Option<Self> {
        if p.n == 0 {
            return None;
        }
        let (s, mat, nnz, _) = fj_build(p, lo, up, start, seed, false, None, halt)?;
        Some(FjEngine { s, mat, nnz, best_obj: f64::INFINITY, effort_last_check: 0 })
    }

    /// 非零の数 (FJ の行、等式は 2 本で数える)
    pub(super) fn nnz(&self) -> u64 {
        self.nnz
    }

    /// これまでの手間 (触った非零の数の和)
    pub(super) fn effort(&self) -> u64 {
        self.s.effort
    }

    pub(super) fn x(&self) -> &[f64] {
        &self.s.x
    }

    /// 違反している行 (不等式に分けた数) の数
    pub(super) fn n_violated(&self) -> usize {
        self.s.violated.len()
    }

    /// flip の手 (NuPBO 由来) と、同点を「最後に動かしてから長い」で崩す形にする (flip の腕)。`false` で jump の腕 (FJ2 と同じ) に戻す
    pub(super) fn set_flip(&mut self, on: bool, p: &super::problem::MipProblem) {
        self.s.flip_obj = on;
        if on && self.s.cost_cols.is_empty() {
            self.s.cost_cols = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| j as u32).collect();
        }
        if on && self.s.last.is_empty() {
            self.s.last = vec![0; p.n];
        }
        self.s.age_tie = on || super::lsboost('a');
    }

    /// 記録した最良より良い解だけを解として返すための最良 (外で見つかった解で締める。定数項なしの `c x`)
    pub(super) fn note_best(&mut self, z: f64) {
        if z < self.best_obj {
            self.best_obj = z;
        }
    }

    /// 外で動いた列の値を当てる (値は境界に収める。同じ値なら何もしない)
    pub(super) fn set_values(&mut self, ch: &[(usize, f64)]) {
        for &(j, v) in ch {
            let v = v.clamp(self.s.lb[j], self.s.ub[j]);
            if v != self.s.x[j] {
                self.s.moves[j].value = v;
                self.s.do_move(&self.mat, j);
            }
        }
    }

    /// 問題の行 `r` の重み (等式・両側の行は 2 本の和)
    pub(super) fn row_weight(&self, r: usize) -> f64 {
        self.mat.cons_of(r).map(|ci| self.s.cons[ci].weight).sum()
    }

    /// 問題の行 `r` の重みを `dw` 増やす。2 本の行は今の重みの比で分ける。手のスコアをその行の列の分だけ差分で直す
    pub(super) fn add_row_weight(&mut self, r: usize, dw: f64) {
        if dw == 0.0 || self.mat.cons_of(r).is_empty() {
            return;
        }
        let tot = self.row_weight(r);
        let k = self.mat.cons_of(r).len() as f64;
        for ci in self.mat.cons_of(r) {
            let share = if tot > 0.0 { self.s.cons[ci].weight / tot } else { 1.0 / k };
            let inc = dw * share;
            if inc == 0.0 {
                continue;
            }
            self.s.cons[ci].weight += inc;
            let c = self.s.cons[ci];
            self.s.effort += c.len as u64;
            for &Ent(j, a) in self.mat.row(&c) {
                let j = j as usize;
                let cand = c.lhs + a * (self.s.moves[j].value - self.s.x[j]);
                self.s.moves[j].score += inc * (c.score(cand) - c.score(c.lhs));
                self.s.update_good(j);
            }
        }
    }

    /// FJ2 の既定の道と同じ手順で、手間 (`effort`) が `limit` を超えるか、この呼び出しの中で最後に改善 (違反の行の数の最少の更新、
    /// または実行可能解の目的値の相対 1e-4 以上の改善) してからの手間が `max_since` を超えるか、`halt` が立つまで回す。
    /// 見つけた最良の実行可能解を返す (なければ `None`)。手間は FJ2 と同じく 50 万ごとと改善のときに [`crate::ticks`] に足す
    pub(super) fn run(&mut self, limit: u64, max_since: u64, halt: &dyn Fn() -> bool) -> Option<Vec<f64>> {
        let (s, mat) = (&mut self.s, &*self.mat);
        let mut best_viol = usize::MAX;
        let mut effort_last_improve = s.effort;
        let mut best_x: Option<Vec<f64>> = None;
        loop {
            if s.violated.len() < best_viol {
                effort_last_improve = s.effort;
                best_viol = s.violated.len();
            }
            let mut check = s.effort - self.effort_last_check > 500_000;
            if s.violated.is_empty() && s.objective < self.best_obj {
                let rel = (self.best_obj - s.objective) / s.objective.abs().max(1.0);
                if rel > 1e-4 {
                    effort_last_improve = s.effort;
                    self.best_obj = s.objective;
                    best_x = Some(s.x.clone());
                    check = true;
                }
            }
            if check {
                crate::ticks::add(crate::ticks::HEUR, s.effort - self.effort_last_check);
                self.effort_last_check = s.effort;
                if s.effort - effort_last_improve > max_since || s.effort > limit {
                    break;
                }
                if crate::ticks::over() || halt() {
                    break;
                }
            }
            let v = s.select_variable(mat);
            if v == usize::MAX {
                break;
            }
            s.do_move(mat, v);
        }
        crate::ticks::add(crate::ticks::HEUR, s.effort.saturating_sub(self.effort_last_check));
        self.effort_last_check = s.effort;
        best_x
    }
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
    mat: &'a FjMat,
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
        self.mat.cons_of(r).next().map_or(0.0, |c| self.fj.cons[c].lhs)
    }
    fn weight(&self, r: usize) -> f64 {
        self.mat.cons_of(r).map(|c| self.fj.cons[c].weight).sum()
    }
    fn viol_at(&self, r: usize, a: f64) -> f64 {
        if self.mat.cons_of(r).is_empty() {
            return 0.0;
        }
        let (l, u) = (self.p.row_lo[r], self.p.row_up[r]);
        let v = (l - a).max(a - u).max(0.0);
        if v > self.fj.viol_tol { v } else { 0.0 }
    }
    fn for_col(&self, j: usize, f: &mut dyn FnMut(usize, f64)) {
        super::localmip::ejmove::VIEW_WORK.with(|c| c.set(c.get() + self.p.cols[j].len() as u64 + 1));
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

#[cfg(test)]
mod tests {
    use super::super::problem::MipProblem;

    /// 乱数で作った小さな問題 (0-1 と一般整数、等式・範囲・片側の行) で、[`super::FjEngine`] を作った直後に FJ2 と同じ上限で回すと、
    /// [`super::fj2_search`] と同じ解 (ビットで同じ) を返すこと (試作 `ENOMOTO_MIP_LSUNIFY` の段 1: jump だけの腕が今の FJ2 と同じ道筋をたどる)
    #[test]
    fn engine_matches_fj2() {
        let mut rng = 0x1234_5678_9ABC_DEF1u64;
        let mut next = move || {
            rng ^= rng << 13;
            rng ^= rng >> 7;
            rng ^= rng << 17;
            rng
        };
        let mut same = 0;
        for case in 0..40 {
            let n = 8 + (next() % 24) as usize;
            let m = 4 + (next() % 16) as usize;
            let is_int = vec![true; n];
            let col_lo = vec![0.0; n];
            let col_up: Vec<f64> = (0..n).map(|_| if next() % 3 == 0 { 5.0 } else { 1.0 }).collect();
            let cost: Vec<f64> = (0..n).map(|_| (next() % 21) as f64 - 10.0).collect();
            let mut rows = Vec::new();
            let (mut lo, mut up) = (Vec::new(), Vec::new());
            for _ in 0..m {
                let mut row: Vec<(usize, f64)> = Vec::new();
                for j in 0..n {
                    if next() % 4 == 0 {
                        row.push((j, ((next() % 9) as f64) - 3.0));
                    }
                }
                row.retain(|e| e.1 != 0.0);
                if row.is_empty() {
                    row.push(((next() % n as u64) as usize, 1.0));
                }
                let s: f64 = row.iter().map(|e| e.1.abs()).sum();
                let b = ((next() % (s as u64 + 1)) as f64) * 0.5;
                match next() % 3 {
                    0 => { lo.push(b); up.push(b); }
                    1 => { lo.push(f64::NEG_INFINITY); up.push(b); }
                    _ => { lo.push(-b); up.push(b + 2.0); }
                }
                rows.push(row);
            }
            let p = MipProblem::from_rows(col_lo.clone(), col_up.clone(), cost, 0.0, 1.0, is_int, rows, lo, up);
            let seed = 7 + case as u64;
            let a = super::fj2_search(&p, &col_lo, &col_up, 1e9, seed, None);
            let halt = || false;
            let b = super::FjEngine::new(&p, &col_lo, &col_up, None, seed, &halt).and_then(|mut e| {
                let nnz = e.nnz().max(1);
                e.run(super::fj2_total_cap(nnz, 1), nnz << 8, &halt)
            });
            let bits = |v: &Option<Vec<f64>>| v.as_ref().map(|x| x.iter().map(|f| f.to_bits()).collect::<Vec<_>>());
            assert_eq!(bits(&a), bits(&b), "case {case}");
            if a.is_some() {
                same += 1;
            }
        }
        assert!(same > 0, "解のある場合が 1 つもない (試験の問題の作りを見直す)");
    }
}
