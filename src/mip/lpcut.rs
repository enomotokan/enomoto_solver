//! 試作 `ENOMOTO_MIP_LPCUT` (既定は切、analysis/lpcut_20261228、HEAD5 の依頼・利用者の案): LP の解 x* を狙って作った 0-1 の矛盾を根のカットにする。
//!
//! 不足 (1 − 文字の値) の合計が 1 未満の 0-1 の文字の組を仮定して伝播し、矛盾したら仮定の文字だけに縮めて Σ(文字の値) ≤ k − 1 を作る。
//! 使う行は今の問題の行と LP に残っているカットの行、境界は根の大域の境界 (ほかの根のカットと同じ前提)。打ち切り値の行は使わない。
//! 縮めた組は、最後に必ず伝播だけで矛盾を確かめ直したものを使う。
//!
//! 値 (外側の求解の主のスレッドの根だけ):
//! - `a` (後): 根のカットのループが止まった後に足し、入ったら普通のループに戻る。使える手間は、普通の分離がそのループで使った分まで
//! - `s` (同): 毎周、普通の分離の候補と一緒に出し、同じ選別で競わせる。使える手間は普通の分離と同じだけ (使い過ぎた分は後の周で返す)
//! - `h` (配): `s` の形で、使える手間を「この式の成果 (残りのギャップと残りの整数列を減らした割合) ÷ 手間」と普通のカットのそれとの比 (1 まで) に絞る。比べる値がまだない間と、
//!   普通のカットが停滞の数えに入っている間は 1
//! - `q` (枠、`s`・`h` と一緒に): 普通のカットと競わせずに別に選ぶ。本数の上限は、前の LP で効いた新しいカットのうちこの式の割合で決める
//! - `p` (普通が先、`s`・`h` と一緒に): 普通のカットの選びを先に済ませ、残りの本数の中で平行度の判定だけを通す (普通のカットは減らない)
//! - `d` (`s`・`h` と一緒に): この式に押しのけられた普通のカットの本数を数える
//! - `x`: 最初の根のループの終わりで止める (計測用)。`X`: 根の終わり (木の始め) か再スタートの後の根の始めで止める (計測用)。
//!   診断 `ENOMOTO_MIP_LPCUT_OPT` に最適値を渡すと、「良い解が先にあれば」被約費用で固定できた整数列も数える (解き方は変えない)。`0` 以外の値なら 1 周ごとに `LPCUT {...}` を出す (`n` だけなら出すだけ)
use super::domain::{Domain, Expl};
use super::lp::VarStatus;
use super::lp_api::MipLp;
use super::solver::Solver;
use super::MipProblem;
use crate::fixhash::HashSet;
use std::time::Instant;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_LPCUT").is_some_and(|v| v != "0" && v != "off")
}

pub(crate) fn has(c: char) -> bool {
    on() && env_str!("ENOMOTO_MIP_LPCUT").is_some_and(|v| v.contains(c))
}

/// 候補の印 (`Candidate::sub`、`src` は `SRC_POOL`)
pub(crate) const SUB: u8 = 203;

/// 根のループ 1 回の間の状態
#[derive(Default, Clone)]
pub(crate) struct State {
    /// 普通の分離が使った手間と、この式に使ってよい手間・使った手間
    pub(crate) tk_norm: f64,
    pub(crate) allow: f64,
    pub(crate) used: f64,
    /// 用意 (問題の作り直しと根の伝播) の手間。残りがこれに足りない周は飛ばす
    setup: f64,
    /// 直近の周の、普通のカットの「成果 ÷ 手間」
    rate_n: Option<f64>,
    /// 直近の LP で効いた新しいカットのうち、この式の割合 (`q` の枠)
    pub(crate) share: Option<f64>,
    /// この周の普通の分離の手間・この式の手間・候補の数・選んだ数
    pub(crate) round: (f64, f64, usize, usize),
    pub(crate) secs: f64,
    /// この式の成果 ([`Self::note_outcome`]) の計
    out_l: f64,
    /// 直近の LP の伸びのうち、この式の割合
    part: f64,
    /// 周の始めに固定されていた整数列の数
    pub(crate) fixed0: usize,
    /// 被約費用で決まる境界を周ごとに重ねた [下限, 上限]: 今の打ち切り値・`ENOMOTO_MIP_LPCUT_OPT`。`base` はループの始めの境界
    rc: [Vec<(f64, f64)>; 2],
    base: Vec<(f64, f64)>,
    /// 計: 周・候補・選んだ・効いた・伸び (この式・全部)・縮めの前の不足で捨てた・暫定解を破って捨てた
    tot: [f64; 8],
}

impl State {
    /// 普通の分離の手間 `tk` を記録し、この式に使ってよい手間を増やす
    pub(crate) fn credit(&mut self, tk: f64, stalling: bool) {
        self.tk_norm += tk;
        self.round = (tk, 0.0, 0, 0);
        // これまでの伸びを、直近の普通のカットの伸び ÷ 手間で手間に直して、使った手間と比べる。平均 1 回分は同じ効きと見込む
        // (1 度も効いていなくても 0 にはならず、回を重ねるほど間が開く)
        let w = match self.rate_n {
            Some(n) if has('h') && !stalling && n > 0.0 && self.tot[0] > 0.0 => {
                let one = self.used / self.tot[0];
                ((self.out_l / n + one) / (self.used + one)).min(1.0)
            }
            _ => 1.0,
        };
        self.allow += w * tk;
    }

    /// LP を解いた後: 新しい行ごとの (この式か, 双対の値 × 足す前の違反) と下界の伸び
    pub(crate) fn note_lp(&mut self, new: &[(bool, f64)], gain: f64) {
        let mut s = [0.0f64; 2];
        let mut act = [0usize; 2];
        for &(l, v) in new {
            s[usize::from(l)] += v.max(0.0);
            act[usize::from(l)] += usize::from(v > 1e-12);
        }
        let t = s[0] + s[1];
        let g = gain.max(0.0);
        self.part = if t > 0.0 { s[1] / t } else { 0.0 };
        let gl = g * self.part;
        if self.round.3 > 0 && act[0] + act[1] > 0 {
            self.share = Some(act[1] as f64 / (act[0] + act[1]) as f64);
        }
        self.tot[2] += self.round.3 as f64;
        self.tot[3] += act[1] as f64;
        self.tot[4] += gl;
        self.tot[5] += g;
    }

    /// 周の終わり: 成果 `out` (残りのギャップを閉じた割合 + 残りの整数列を固定した割合) を、LP の伸びと同じ割合で分ける
    pub(crate) fn note_outcome(&mut self, out: f64) {
        self.out_l += out * self.part;
        if self.round.0 > 0.0 {
            self.rate_n = Some(out * (1.0 - self.part) / self.round.0);
        }
    }

    pub(crate) fn json(&self) -> String {
        format!(
            "\"tk_norm\": {:.4e}, \"tk\": {:.4e}, \"secs\": {:.3}, \"calls\": {}, \"offered\": {}, \"chosen\": {}, \"active\": {}, \"gain\": {:.6e}, \"gain_all\": {:.6e}, \"weak\": {}, \"inc_drop\": {}",
            self.tk_norm, self.used, self.secs, self.tot[0], self.tot[1], self.tot[2], self.tot[3], self.tot[4], self.tot[5], self.tot[6], self.tot[7]
        )
    }
}

/// 0-1 の文字 (列, x = 1 か)
type Lit = (u32, bool);

fn short(x: &[f64], l: Lit) -> f64 {
    let v = x[l.0 as usize].clamp(0.0, 1.0);
    if l.1 { 1.0 - v } else { v }
}

/// 仮定を積む定義域と、その記録の索引
struct Dom {
    d: Domain,
    ex: Expl,
}

impl Dom {
    fn state(&self, l: Lit) -> Option<bool> {
        let j = l.0 as usize;
        if self.d.lo[j] > 0.5 {
            Some(l.1)
        } else if self.d.up[j] < 0.5 {
            Some(!l.1)
        } else {
            None
        }
    }

    fn put(&mut self, p: &MipProblem, l: Lit) {
        if l.1 {
            self.d.tighten_lower(p, l.0 as usize, 1.0);
        } else {
            self.d.tighten_upper(p, l.0 as usize, 0.0);
        }
    }

    fn back(&mut self, p: &MipProblem, pos: usize) {
        self.ex.cut(pos);
        self.d.backtrack_to(p, pos);
    }
}

fn lits_of(c: &[(usize, bool)]) -> Vec<Lit> {
    c.iter().map(|&(j, upper)| (j as u32, !upper)).collect()
}

struct Sep<'p> {
    p: &'p MipProblem,
    x: &'p [f64],
    dom: Dom,
    dmin: Dom,
    is01: Vec<bool>,
    /// 手間の期限 ([`crate::ticks::total`]) と時刻の期限
    lim: f64,
    dead: Option<Instant>,
    raw: HashSet<Vec<Lit>>,
    keys: HashSet<Vec<Lit>>,
    cuts: Vec<Vec<Lit>>,
    weak: u64,
}

const NEAR1: f64 = 1.0 - 1e-6;

impl<'p> Sep<'p> {
    fn over(&self) -> bool {
        crate::ticks::total() > self.lim || self.dead.is_some_and(|d| Instant::now() >= d)
    }

    /// 文字の組だけを仮定して矛盾するなら、理由の文字
    fn refute(&mut self, lits: &[Lit]) -> Option<Vec<Lit>> {
        let p = self.p;
        for &l in lits {
            self.dmin.put(p, l);
            if self.dmin.d.infeasible {
                break;
            }
        }
        let bad = self.dmin.d.infeasible || !self.dmin.d.propagate(p);
        let r = if bad { self.dmin.d.explain_light(p, None, &mut self.dmin.ex, |_, _| 0.0, 1.0).ok().map(|c| lits_of(&c)) } else { None };
        self.dmin.back(p, 0);
        r
    }

    /// 矛盾の候補 `c` (合計の不足は 1 未満) を縮めて取っておく
    fn take(&mut self, mut c: Vec<Lit>) {
        c.sort_unstable();
        c.dedup();
        if !self.raw.insert(c.clone()) {
            return;
        }
        let Some(mut cur) = self.refute(&c) else { return };
        let x = self.x;
        // 不足の大きい文字から 1 つずつ抜く (違反が一番増える)
        cur.sort_by(|a, b| short(x, *b).total_cmp(&short(x, *a)).then(a.cmp(b)));
        let mut k = 0;
        while k < cur.len() && cur.len() > 1 && !self.over() {
            let l = cur[k];
            let rest: Vec<Lit> = cur.iter().copied().filter(|&t| t != l).collect();
            match self.refute(&rest) {
                Some(r) => {
                    let keep: HashSet<Lit> = r.into_iter().collect();
                    k = cur[..k].iter().filter(|t| keep.contains(t)).count();
                    cur.retain(|t| keep.contains(t));
                }
                None => k += 1,
            }
        }
        cur.sort_unstable();
        if !cur.is_empty() && self.keys.insert(cur.clone()) {
            self.cuts.push(cur);
        }
    }

    /// 直前の伝播の矛盾 (`at` が `None`) か、文字 `at` が偽に決まったことから矛盾を取る
    fn conflict(&mut self, at: Option<Lit>, out: &mut Vec<Vec<Lit>>) {
        let x = self.x;
        let is01 = &self.is01;
        let (s0, b) = match at {
            Some(l) => (short(x, l), Some((l.0 as usize, l.1))),
            None => (0.0, None),
        };
        if s0 >= NEAR1 {
            self.weak += 1;
            return;
        }
        let w = |j: usize, upper: bool| if is01[j] { short(x, (j as u32, !upper)) } else { f64::INFINITY };
        match self.dom.d.explain_light(self.p, b, &mut self.dom.ex, w, NEAR1 - s0) {
            Ok(c) => {
                let mut c = lits_of(&c);
                c.extend(at);
                out.push(c);
            }
            Err(true) => self.weak += 1,
            Err(false) => {}
        }
    }

    /// 仮定 `l` を積んで伝播し、新しく決まった小数の列から矛盾を取る。矛盾すれば戻して偽
    fn push(&mut self, l: Lit, frac: &[bool], out: &mut Vec<Vec<Lit>>) -> bool {
        let p = self.p;
        let pos = self.dom.d.stack_len();
        self.dom.put(p, l);
        if self.dom.d.infeasible || !self.dom.d.propagate(p) {
            self.conflict(None, out);
            self.dom.back(p, pos);
            return false;
        }
        self.implied(pos, l, frac, out);
        true
    }

    fn implied(&mut self, pos: usize, own: Lit, frac: &[bool], out: &mut Vec<Vec<Lit>>) {
        let new: Vec<(usize, bool)> = self.dom.d.changes_since(pos).filter(|c| frac[c.0]).map(|c| (c.0, c.1)).collect();
        for (j, upper) in new {
            // 上限が 0 に締まった = x_j = 0 が決まった。反対の文字 x_j = 1 と理由の文字は同時に成り立たない
            if j as u32 != own.0 {
                self.conflict(Some((j as u32, upper)), out);
            }
        }
    }

    fn flush(&mut self, got: &mut Vec<Vec<Lit>>) {
        for c in got.drain(..) {
            if self.over() {
                break;
            }
            self.take(c);
        }
        got.clear();
    }

    fn run(&mut self) {
        let (p, x) = (self.p, self.x);
        let mut frac = vec![false; p.n];
        let mut zero: Vec<Lit> = Vec::new();
        let mut lits: Vec<Lit> = Vec::new();
        for j in 0..p.n {
            if !self.is01[j] {
                continue;
            }
            let v = x[j].clamp(0.0, 1.0);
            if v.min(1.0 - v) <= 1e-9 {
                zero.push((j as u32, v > 0.5));
            } else {
                frac[j] = true;
                lits.push((j as u32, false));
                lits.push((j as u32, true));
            }
        }
        let mut got: Vec<Vec<Lit>> = Vec::new();
        const NONE: Lit = (u32::MAX, false);
        // 不足 0 の文字: まとめて置く。矛盾したら 1 つずつ置き直す
        for &l in &zero {
            if self.dom.d.infeasible {
                break;
            }
            self.dom.put(p, l);
        }
        if self.dom.d.infeasible || !self.dom.d.propagate(p) {
            self.conflict(None, &mut got);
            self.dom.back(p, 0);
            for &l in &zero {
                if self.over() {
                    break;
                }
                if self.dom.state(l).is_none() {
                    self.push(l, &frac, &mut got);
                }
            }
        } else {
            self.implied(0, NONE, &frac, &mut got);
        }
        self.flush(&mut got);
        let base = self.dom.d.stack_len();
        lits.retain(|&l| self.dom.state(l).is_none());
        lits.sort_by(|a, b| short(x, *a).total_cmp(&short(x, *b)).then(a.cmp(b)));
        let mut near = vec![0u32; p.n];
        for (t, &seed) in lits.iter().enumerate() {
            // 並べ方: 不足の順、種と同じ行の文字を先に
            for ord in 0..2 {
                if self.over() {
                    return;
                }
                let list: Vec<Lit>;
                let order: &[Lit] = if ord == 0 {
                    &lits
                } else {
                    let g = t as u32 + 1;
                    let mut w = 2 * lits.len();
                    for &(i, _) in p.cols[seed.0 as usize].iter() {
                        w += p.rows[i as usize].len();
                        for &(j, _) in p.rows[i as usize].iter() {
                            near[j] = g;
                        }
                    }
                    crate::ticks::add(crate::ticks::PROP, w as u64);
                    let (a, b): (Vec<Lit>, Vec<Lit>) = lits.iter().partition(|l| near[l.0 as usize] == g);
                    list = a.into_iter().chain(b).collect();
                    &list
                };
                let mut total = short(x, seed);
                if self.push(seed, &frac, &mut got) {
                    let mut seen = 0u64;
                    for &l in order {
                        seen += 1;
                        let s = short(x, l);
                        if total + s >= NEAR1 {
                            if ord == 0 {
                                break;
                            }
                            continue;
                        }
                        if self.dom.state(l).is_none() && self.push(l, &frac, &mut got) {
                            total += s;
                        }
                        if self.over() {
                            break;
                        }
                    }
                    crate::ticks::add(crate::ticks::PROP, seen);
                }
                self.dom.back(p, base);
                self.flush(&mut got);
            }
        }
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 今の LP の被約費用で決まる整数列の境界を、今の打ち切り値と `ENOMOTO_MIP_LPCUT_OPT` のそれぞれで重ねる (数えるだけ)
    pub(super) fn lpcut_rc_union(&mut self) {
        let p = self.p;
        let z = self.lp.objective() + p.offset;
        let opt = env_str!("ENOMOTO_MIP_LPCUT_OPT").and_then(|v| v.parse::<f64>().ok()).map_or(f64::INFINITY, |v| p.sense_sign * v);
        let b = self.lp.basis_ref();
        let d = self.lp.reduced_costs_ref();
        let now: Vec<(f64, f64)> = (0..p.n).map(|j| (self.dom.global_lo[j], self.dom.global_up[j])).collect();
        let st = &mut self.sep.lpcut;
        if st.base.is_empty() {
            st.base = now.clone();
            st.rc = [now.clone(), now];
        }
        for (k, lim) in [self.incumbent.as_ref().map_or(f64::INFINITY, |t| t.0), opt].into_iter().enumerate() {
            let gap = lim - z;
            if !(gap.is_finite() && gap >= 0.0) {
                continue;
            }
            for j in 0..p.n {
                if !p.is_int[j] || d[j].abs() <= 1e-7 {
                    continue;
                }
                let e = &mut st.rc[k][j];
                match b.col[j] {
                    VarStatus::Lower if d[j] > 0.0 => e.1 = e.1.min((self.dom.global_lo[j] + gap / d[j] + 1e-6).floor()),
                    VarStatus::Upper if d[j] < 0.0 => e.0 = e.0.max((self.dom.global_up[j] + gap / d[j] - 1e-6).ceil()),
                    _ => {}
                }
            }
        }
    }

    /// [固定, 締まり] の数: 今の打ち切り値・`ENOMOTO_MIP_LPCUT_OPT`・実際の大域の境界 (伝播の分も入る)
    pub(super) fn lpcut_fix_json(&self) -> String {
        let p = self.p;
        let st = &self.sep.lpcut;
        let cnt = |f: &dyn Fn(usize) -> (f64, f64)| {
            let mut c = [0usize; 2];
            for j in (0..p.n).filter(|&j| p.is_int[j] && j < st.base.len() && st.base[j].0 < st.base[j].1) {
                let (l, u) = f(j);
                if l >= u {
                    c[0] += 1;
                } else if l > st.base[j].0 || u < st.base[j].1 {
                    c[1] += 1;
                }
            }
            c
        };
        let free = (0..st.base.len()).filter(|&j| p.is_int[j] && st.base[j].0 < st.base[j].1).count();
        format!(
            "\"n\": {}, \"m\": {}, \"free_int\": {free}, \"frac\": {}, \"rc_now\": {:?}, \"rc_opt\": {:?}, \"fixed\": {:?}",
            p.n,
            p.m,
            self.fractional(&self.lp.col_values()).len(), // ループの終わりの LP の解で端数の整数列の数
            cnt(&|j| st.rc[0][j]),
            cnt(&|j| st.rc[1][j]),
            cnt(&|j| (self.dom.global_lo[j], self.dom.global_up[j]))
        )
    }

    /// `X`: 計測を終える
    pub(super) fn lpcut_exit(&self, why: &str) {
        eprintln!("LPCUT {{\"exit\": \"{why}\", \"restarts\": {}, \"n\": {}, \"m\": {}, \"new_fixed\": {}, \"secs\": {:.3}}}", self.params.restarts, self.p.n, self.p.m, self.newly_fixed_ints(), self.start.elapsed().as_secs_f64());
        std::thread::sleep(std::time::Duration::from_secs(1));
        std::process::exit(0);
    }

    /// 今の LP の解 `x` を切る式 (係数, 右辺, 効き) を、残りの手間の中で作る
    pub(super) fn lpcut_cands(&mut self, x: &[f64]) -> Vec<(Vec<(usize, f64)>, f64, f64)> {
        let left = self.sep.lpcut.allow - self.sep.lpcut.used;
        if left <= 0.0 || self.sep.lpcut.setup > left || self.dom.infeasible {
            return Vec::new();
        }
        let p = self.p;
        let (tk0, t0) = (crate::ticks::total(), Instant::now());
        let (mut rows, mut rlo, mut rup) = (p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
        for i in p.m..self.lp.num_rows() {
            let (l, u) = self.lp.row_bounds(i);
            rows.push(self.lp.row(i).into_iter().filter(|t| t.0 < p.n).collect());
            rlo.push(l);
            rup.push(u);
        }
        // 行・列の写しと活動量の用意 (1 項を 4 回ほど触る)
        crate::ticks::add(crate::ticks::LUM, 4 * rows.iter().map(|r| r.len() + 1).sum::<usize>() as u64 + 4 * p.n as u64);
        let q = MipProblem::from_rows(self.dom.global_lo.clone(), self.dom.global_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, rlo, rup);
        let mut d = Domain::new(&q);
        let mut out = Vec::new();
        if d.propagate(&q) {
            d.commit_root();
            let is01: Vec<bool> = (0..q.n).map(|j| q.is_int[j] && d.lo[j] == 0.0 && d.up[j] == 1.0).collect();
            self.sep.lpcut.setup = crate::ticks::total() - tk0;
            let mut s = Sep {
                p: &q,
                x,
                dmin: Dom { d: d.clone(), ex: Expl::default() },
                dom: Dom { d, ex: Expl::default() },
                is01,
                lim: tk0 + left,
                dead: self.deadline,
                raw: HashSet::default(),
                keys: HashSet::default(),
                cuts: Vec::new(),
                weak: 0,
            };
            s.run();
            self.sep.lpcut.tot[6] += s.weak as f64;
            for c in &s.cuts {
                let n1 = c.iter().filter(|l| l.1).count() as f64;
                let row: Vec<(usize, f64)> = c.iter().map(|&(j, v)| (j as usize, if v { 1.0 } else { -1.0 })).collect();
                let v = row.iter().map(|&(j, a)| a * x[j]).sum::<f64>() - (n1 - 1.0);
                // 安全網: 今の暫定解を破る式は捨てて数える (正しければ起きない。大域の境界の外の暫定解は比べない)
                if let Some((_, xi)) = self.incumbent.as_ref() {
                    let inb = (0..p.n).all(|j| xi[j] >= self.dom.global_lo[j] - 1e-6 && xi[j] <= self.dom.global_up[j] + 1e-6);
                    if inb && row.iter().map(|&(j, a)| a * xi[j]).sum::<f64>() > n1 - 1.0 + 0.5 {
                        self.sep.lpcut.tot[7] += 1.0;
                        continue;
                    }
                }
                if v > 1e-6 * n1.max(1.0) {
                    let e = v / (row.len() as f64).sqrt();
                    out.push((row, n1 - 1.0, e));
                }
            }
        } else {
            self.sep.lpcut.setup = crate::ticks::total() - tk0;
        }
        let tk = crate::ticks::total() - tk0;
        let st = &mut self.sep.lpcut;
        st.used += tk;
        st.secs += t0.elapsed().as_secs_f64();
        st.round.1 = tk;
        st.round.2 = out.len();
        st.tot[0] += 1.0;
        st.tot[1] += out.len() as f64;
        out
    }
}
