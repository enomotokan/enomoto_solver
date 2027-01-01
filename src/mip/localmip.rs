//! Local-MIP (Lin・Zou・Cai, CP 2024「Local-MIP: Efficient Local Search for Mixed Integer Programming」) 風の局所探索
//! (FJ のスレッドの Local-MIP `ENOMOTO_MIP_FJ_LMIP_MIX` (既定) などが使う。別スレッドで回す試作 `ENOMOTO_MIP_LOCALMIP` は
//! 2026-11-18 に削除)。論文は手元にないので、覚えている範囲の手順で組んだ。論文どおりの所:
//!
//! - **tight move** (mixed tight move): 違反している行を 1 本とり、その行の列 1 本を「その行をちょうど満たす境界 (等式なら右辺)」まで
//!   動かす。整数列は満たす向きに丸める。FJ の「跳び先」(その列の全部の行の重み付き違反の和を最小にする値) とは違い、1 本の行だけを見る。
//! - **スコア**: 動かした列の各行について、違反が減れば +重み、増えれば -重み (量ではなく向きで数える)。暫定解があれば目的の行
//!   (`c x <= 暫定解の値 - 刻み`) も 1 本の行として同じに数える。同点は breakthrough bonus (動かした後の目的値が暫定解より良い)
//!   で崩す。
//! - **BMS (best from multiple selections)**: 違反行を `SAMPLE_ROWS` 本選び、その行の手から最良のものを選ぶ。
//! - **タブー**: 列を増やしたら一定の手数は減らさない (逆も)。
//! - **重み**: 正の手がなければ、確率 `sp` で満たされた行の重みを 1 減らし (平滑化)、そうでなければ違反行の重みを 1 増やす。
//!   そのあと違反行を 1 本乱数で選び、その行の手の最良のもの (タブーを無視) を動かす (random walk)。
//! - **lift move**: 違反がなければ、行を全部満たしたまま目的が良くなる方向へ列を動かせる幅 (lift の幅) の端まで動かす。
//!   良くなる lift move がなくなったら、その点を暫定解として目的の行を付け (breakthrough)、違反のある状態から続ける。
//! - **再出発**: 一定の手数よくならなければ、暫定解 (なければ乱数で崩した出発点) から重みを戻してやり直す。
//!
//! 論文と違う (と思う) 所: lift move は「最良の 1 手」ではなく、費用のある列を乱数の順に見て良くなる手をその場で当てる掃引にした。
//! 論文の robust bonus (満たされた行の余裕を広げる手の加点) は入れていない。満たされた行からの tight move も入れていない。
//!
//! `ENOMOTO_MIP_LOCALMIP_PAIR` (試作): 違反行を満たす列 `j` の tight move が別の行 `r` を新たに破るとき、`r` を元に戻す
//! 2 本目の列 `k` (`r` に現れ、違反行には現れない) を同時に動かす組の手も候補に入れる (1 列ずつの探索では抜けられない形への手当て)。

use std::time::Instant;

thread_local! {
    /// 真なら、探索の手ごとに止める合図 ([`crate::cancel::halted`]) を見て止まる (16 手ごとの確かめを待たない)。PRECHAIN の worker だけが立てる
    /// ([`super::prechain`]。合図は求解の期限の後に止めるときだけ立つ)。ほかの場所の Local-MIP は今までどおり
    pub(super) static HALT_STEP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

use super::problem::MipProblem;
use super::lsboost;

mod contlp;
pub(crate) mod ejmove;
pub(crate) mod kern;
mod swap;

thread_local! {
    /// 診断 ([`ejmove`]): 今の Local-MIP の手間 (解を渡すときに書く)
    static EJ_WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

const TOL: f64 = 1e-6;

/// [`local_mip`] の結果。
pub(super) struct LocalMipResult {
    /// 目的値の最良の実行可能解
    pub best: Option<Vec<f64>>,
    /// 違反行の数が最も少なかった点の違反行の数 (実行可能解がなければ)
    pub least_viol: usize,
    /// その点に着いた歩み
    pub viol_step: u64,
    /// 最初の実行可能解を見つけた時刻 (秒、この関数の始めから)
    pub first_time: Option<f64>,
    pub steps: u64,
    pub pair_moves: u64,
    /// 連鎖の手で動かした列の数の合計
    pub chain_len: u64,
}

struct St<'a> {
    p: &'a MipProblem,
    lo: Vec<f64>,
    up: Vec<f64>,
    x: Vec<f64>,
    /// 行の左辺 (index m は目的の行)
    act: Vec<f64>,
    /// 行の重み (index m は目的の行)
    w: Vec<f64>,
    /// 目的の行の上限 (暫定解の値 - 刻み、暫定解がなければ +inf)
    obj_up: f64,
    vset: Vec<usize>,
    vpos: Vec<usize>,
    /// 列 j を減らす (0)・増やす (1) のを禁じる手数の終わり
    tabu: Vec<[u64; 2]>,
    rng: u64,
    /// 目的の行の列 (費用の非零)
    obj_cols: Vec<(usize, f64)>,
    /// 手を当てた回数 (`ENOMOTO_MIP_LMIP2` の `l`: lift の幅の記録が今の点のものかを見る)
    moves: u64,
    /// `l` の lift の幅の記録: 列ごとの lift の量 (0 = 動かせない)、記録した時の `moves`、計算し直しの印
    lift_d: Vec<f64>,
    lift_at: u64,
    lift_mark: Vec<u64>,
    /// `ENOMOTO_MIP_LMIP3` の `s` (試作): 本家 v2 の 2 段のスコア (満たせば 2w・違反のまま減れば w、目的はいつも ±2w0)
    tier2: bool,
    /// 列ごとに最後に動かした手数 (age、`ENOMOTO_MIP_LMIP3` の `a` で同点を崩すのに使う)
    last: Vec<u64>,
    /// lift の掃引で見た非零の数 (手の数に入らない重い部分。[`LocalMip::work_cap`] の数えに使う)
    lift_work: u64,
    /// 列の走査 ([`St::for_col`]、手のスコアなど) で見た非零の数 (試作 `ENOMOTO_MIP_LMIP_SCORE_TICKS` の手間の数えに使う)
    col_work: std::cell::Cell<u64>,
    /// 試作 `ENOMOTO_MIP_LSBOOST` の `r`: この回の違反の最良点 (チェックポイント) からの手の記録 (列, 前の値)。
    /// [`St::apply`] が積み、違反の最良が更新されたら空にする。チェックポイントへ戻すときは逆順に戻す
    undo: Vec<(u32, f64)>,
    undo_on: bool,
    /// 診断 ([`ejmove::Grp`]、ほかでは None): 重ならない「どれか 1 つ」の組の選択を状態に持つ
    grp: Option<Box<ejmove::Grp>>,
}

impl ChainView for St<'_> {
    fn prob(&self) -> &MipProblem {
        self.p
    }
    fn x(&self, j: usize) -> f64 {
        self.x[j]
    }
    fn lo(&self, j: usize) -> f64 {
        self.lo[j]
    }
    fn up(&self, j: usize) -> f64 {
        self.up[j]
    }
    fn act(&self, r: usize) -> f64 {
        self.act[r]
    }
    fn weight(&self, r: usize) -> f64 {
        self.w[r]
    }
    fn viol_at(&self, r: usize, a: f64) -> f64 {
        St::viol_at(self, r, a)
    }
    fn for_col(&self, j: usize, f: &mut dyn FnMut(usize, f64)) {
        St::for_col(self, j, |r, b| f(r, b))
    }
    fn row(&self, r: usize) -> &[(usize, f64)] {
        St::row(self, r)
    }
    fn tight_value(&self, i: usize, j: usize, a: f64) -> Option<f64> {
        St::tight_value(self, i, j, a)
    }
    fn below(&mut self, k: usize) -> usize {
        St::below(self, k)
    }
    fn magnitude(&self) -> bool {
        false
    }
    fn contrib(&self, r: usize, d: f64) -> Option<f64> {
        self.tier2.then(|| self.contrib_t2(r, d))
    }
}

impl St<'_> {
    #[inline]
    fn rand_u64(&mut self) -> u64 {
        self.rng ^= self.rng >> 12;
        self.rng ^= self.rng << 25;
        self.rng ^= self.rng >> 27;
        self.rng.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }
    #[inline]
    fn uniform(&mut self) -> f64 {
        ((self.rand_u64() >> 11) as f64) / ((1u64 << 53) as f64)
    }
    #[inline]
    fn below(&mut self, k: usize) -> usize {
        (self.rand_u64() % k.max(1) as u64) as usize
    }

    #[inline]
    fn bounds(&self, i: usize) -> (f64, f64) {
        if i < self.p.m { (self.p.row_lo[i], self.p.row_up[i]) } else { (f64::NEG_INFINITY, self.obj_up) }
    }

    #[inline]
    fn viol_at(&self, i: usize, a: f64) -> f64 {
        let (l, u) = self.bounds(i);
        // 許容誤差は `MipProblem::is_feasible` (1e-6 + 1e-9 |b|) より少し狭くする
        if a > u + 0.5 * TOL + 1e-10 * u.abs() {
            a - u
        } else if a < l - 0.5 * TOL - 1e-10 * l.abs() {
            l - a
        } else {
            0.0
        }
    }

    #[inline]
    fn row(&self, i: usize) -> &[(usize, f64)] {
        if i < self.p.m { &self.p.rows[i] } else { &self.obj_cols }
    }

    fn set_viol(&mut self, r: usize) {
        let v = self.viol_at(r, self.act[r]) > 0.0;
        super::idxset::set_member(&mut self.vset, &mut self.vpos, r, v);
    }

    fn reset(&mut self) {
        if let Some(g) = self.grp.as_mut() {
            g.settle(&mut self.x, &self.up);
        }
        let m = self.p.m;
        for i in 0..m {
            self.act[i] = self.p.rows[i].iter().map(|&(j, a)| a * self.x[j]).sum();
        }
        self.act[m] = self.obj_cols.iter().map(|&(j, c)| c * self.x[j]).sum();
        self.lift_at = u64::MAX;
        self.vset.clear();
        self.vpos.iter_mut().for_each(|v| *v = usize::MAX);
        for i in 0..=m {
            self.set_viol(i);
        }
    }

    /// 列 j の (行, 係数) を目的の行を含めて回す
    fn for_col(&self, j: usize, mut f: impl FnMut(usize, f64)) {
        self.col_work.set(self.col_work.get() + self.p.cols[j].len() as u64 + 1);
        for &(r, b) in &self.p.cols[j] {
            f(r, b);
        }
        let c = self.p.cost[j];
        if c != 0.0 && self.obj_up.is_finite() {
            f(self.p.m, c);
        }
    }

    /// 違反行 i の列 j (係数 a) の tight move の新しい値。動けなければ None
    fn tight_value(&self, i: usize, j: usize, a: f64) -> Option<f64> {
        let (l, u) = self.bounds(i);
        let act = self.act[i];
        let target = if act > u { u } else if act < l { l } else { return None };
        let mut d = (target - act) / a;
        if self.p.is_int[j] {
            d = if d > 0.0 { (d - 1e-9).ceil() } else { (d + 1e-9).floor() };
        }
        let v = (self.x[j] + d).clamp(self.lo[j], self.up[j]);
        (v.is_finite() && (v - self.x[j]).abs() > 1e-12).then_some(v)
    }

    /// 手 (列 j を d だけ動かす) のスコア: (向きで数えた重み付きの進み, 目的の行が満たされるか)
    fn score(&self, j: usize, d: f64) -> f64 {
        if let Some(g) = self.grp.as_ref() {
            if let Some(v) = g.score(self, j, d) {
                return v;
            }
        }
        let mut s = 0.0;
        if self.tier2 {
            self.for_col(j, |r, b| s += self.contrib_t2(r, b * d));
            return s;
        }
        self.for_col(j, |r, b| {
            let before = self.viol_at(r, self.act[r]);
            let after = self.viol_at(r, self.act[r] + b * d);
            if after < before - 1e-12 {
                s += self.w[r];
            } else if after > before + 1e-12 {
                s -= self.w[r];
            }
        });
        s
    }

    /// 2 段のスコア (`ENOMOTO_MIP_LMIP3` の `s`、本家 v2 `Scoring::progress`) での、行 r の左辺が d 変わるときの寄与。
    /// 違反 → 満たす = +2w、満たす → 違反 = -2w、違反のまま減る = +w・増える = -w、違反のまま反対の側へ越える = 0
    /// (本家は両側の行を 2 本の不等式に分けるので、+2w と -2w で 0)。目的の行 (暫定解があるときだけ for_col に出る) は
    /// 違反かどうかに関わらず、目的が下がれば +2w0、上がれば -2w0
    fn contrib_t2(&self, r: usize, d: f64) -> f64 {
        let w = self.w[r];
        if r == self.p.m {
            return if d < 0.0 { 2.0 * w } else if d > 0.0 { -2.0 * w } else { 0.0 };
        }
        let (a0, a1) = (self.act[r], self.act[r] + d);
        let (vb, va) = (self.viol_at(r, a0), self.viol_at(r, a1));
        match (vb > 0.0, va > 0.0) {
            (true, false) => 2.0 * w,
            (false, true) => -2.0 * w,
            (false, false) => 0.0,
            (true, true) => {
                let u = self.bounds(r).1;
                if (a0 > u) != (a1 > u) {
                    0.0
                } else if va < vb - 1e-12 {
                    w
                } else if va > vb + 1e-12 {
                    -w
                } else {
                    0.0
                }
            }
        }
    }

    /// 満たされた行 i (等式でない) の列 j (係数 a) を、行の余裕を使い切る所 (側 `upper` の端) まで動かす値
    /// (本家の満たされた行からの mixed tight move。整数列は行を満たしたままの向きに丸め、境界で clamp)
    fn sat_tight_value(&self, i: usize, j: usize, a: f64, upper: bool) -> Option<f64> {
        let (l, u) = self.bounds(i);
        let target = if upper { u } else { l };
        if !target.is_finite() {
            return None;
        }
        let mut d = (target - self.act[i]) / a;
        if self.p.is_int[j] {
            // upper: a d <= u - act、lower: a d >= l - act
            d = if upper == (a > 0.0) { (d + 1e-9).floor() } else { (d - 1e-9).ceil() };
        }
        let v = (self.x[j] + d).clamp(self.lo[j], self.up[j]);
        // 境界のない向きへ 1e6 を超えて動かす手は採らない (gen-ip002 の `sato` で、余裕の大きい行を使い切る手が上限のない列を
        // 次々に大きくし、値が 1e307 まで膨らんで左辺が NaN になり、lift の掃引が止まらなくなった)
        let unbounded = if v > self.x[j] { self.up[j] == f64::INFINITY } else { self.lo[j] == f64::NEG_INFINITY };
        if unbounded && v.abs() > 1e6 {
            return None;
        }
        (v.is_finite() && (v - self.x[j]).abs() > 1e-12).then_some(v)
    }

    /// 2 列の手のスコア (同じ行に両方現れる場合も正しく数える)
    fn score2(&self, j: usize, d: f64, k: usize, e: f64, buf: &mut Vec<(usize, f64)>) -> f64 {
        buf.clear();
        self.for_col(j, |r, b| buf.push((r, b * d)));
        self.for_col(k, |r, b| buf.push((r, b * e)));
        buf.sort_unstable_by_key(|t| t.0);
        let mut s = 0.0;
        let mut q = 0;
        while q < buf.len() {
            let r = buf[q].0;
            let mut delta = 0.0;
            while q < buf.len() && buf[q].0 == r {
                delta += buf[q].1;
                q += 1;
            }
            if self.tier2 {
                s += self.contrib_t2(r, delta);
                continue;
            }
            let before = self.viol_at(r, self.act[r]);
            let after = self.viol_at(r, self.act[r] + delta);
            if after < before - 1e-12 {
                s += self.w[r];
            } else if after > before + 1e-12 {
                s -= self.w[r];
            }
        }
        s
    }

    /// 何本かの列をまとめて動かす手 (列, 新しい値) のスコア ([`St::score2`] の一般形)
    fn score_multi(&self, mv: &[(usize, f64)], buf: &mut Vec<(usize, f64)>) -> f64 {
        buf.clear();
        for &(j, v) in mv {
            let d = v - self.x[j];
            self.for_col(j, |r, b| buf.push((r, b * d)));
        }
        buf.sort_unstable_by_key(|t| t.0);
        let mut s = 0.0;
        let mut q = 0;
        while q < buf.len() {
            let r = buf[q].0;
            let mut delta = 0.0;
            while q < buf.len() && buf[q].0 == r {
                delta += buf[q].1;
                q += 1;
            }
            if self.tier2 {
                s += self.contrib_t2(r, delta);
                continue;
            }
            let before = self.viol_at(r, self.act[r]);
            let after = self.viol_at(r, self.act[r] + delta);
            if after < before - 1e-12 {
                s += self.w[r];
            } else if after > before + 1e-12 {
                s -= self.w[r];
            }
        }
        s
    }

    /// 試作 `ENOMOTO_MIP_LSBOOST` の `b` (cuOpt の robust bonus): 列 j を d だけ動かすとき、行 (目的の行を除く) が「余裕が許容誤差を
    /// 超えて満たされる」状態に入れば +w、出れば −w を足したもの。手の比べの同点を崩すのにだけ使う
    fn robust(&self, j: usize, d: f64) -> f64 {
        self.col_work.set(self.col_work.get() + self.p.cols[j].len() as u64);
        let mut s = 0.0;
        for &(r, b) in &self.p.cols[j] {
            let (l, u) = self.bounds(r);
            let strict = |a: f64| (u == f64::INFINITY || a < u - TOL) && (l == f64::NEG_INFINITY || a > l + TOL);
            let (sb, sa) = (strict(self.act[r]), strict(self.act[r] + b * d));
            if sa && !sb {
                s += self.w[r];
            } else if sb && !sa {
                s -= self.w[r];
            }
        }
        s
    }

    fn breakthrough(&self, j: usize, d: f64) -> bool {
        self.obj_up.is_finite() && self.act[self.p.m] + self.p.cost[j] * d + self.grp.as_ref().map_or(0.0, |g| g.mate_cost(self, j, d)) <= self.obj_up + TOL
    }

    fn apply(&mut self, j: usize, v: f64, step: u64) {
        let d = v - self.x[j];
        if d == 0.0 {
            return;
        }
        if self.undo_on {
            self.undo.push((j as u32, self.x[j]));
        }
        self.x[j] = v;
        self.moves += 1;
        self.last[j] = step;
        let tt = step + 3 + self.below(10) as u64;
        // 増やしたら減らすのを、減らしたら増やすのを禁じる
        self.tabu[j][if d > 0.0 { 0 } else { 1 }] = tt;
        let m = self.p.m;
        if let Some(mut g) = self.grp.take() {
            g.note(self, j, d);
            self.grp = Some(g);
        }
        for k in 0..self.p.cols[j].len() {
            let (r, b) = self.p.cols[j][k];
            self.act[r] += b * d;
            self.set_viol(r);
        }
        let c = self.p.cost[j];
        if c != 0.0 {
            self.act[m] += c * d;
            self.set_viol(m);
        }
            // 組の選択を付け替える (相手の列も動かす)
        if let Some((k, z)) = self.grp.as_mut().and_then(|g| g.mate(&self.x, &self.up, j)) {
            self.apply(k, z, step);
        }
    }

    #[inline]
    fn tabu_ok(&self, j: usize, d: f64, step: u64) -> bool {
        self.tabu[j][if d > 0.0 { 1 } else { 0 }] <= step
    }

    /// 連鎖の手 ([`chain_move`]) を、向きで数えるスコアで作る。
    fn chain_move(&mut self, i: usize, max_depth: usize, max_cand: usize, set_of: &SetRows, abort: &dyn Fn() -> bool) -> Option<(f64, Vec<(usize, f64)>)> {
        // 確かめ用 (`ENOMOTO_MIP_CHAIN_CHECK`、既定では使わない): 今までの形と `h` の形を同じ乱数の状態から呼び、同じ手・同じ乱数の進みかを確かめる
        if env_str!("ENOMOTO_MIP_CHAIN_CHECK").is_some() {
            let (rng0, cw0) = (self.rng, self.col_work.get());
            let a = chain_move_hash(self, i, max_depth, max_cand, set_of, abort);
            let rng_a = self.rng;
            self.rng = rng0;
            self.col_work.set(cw0);
            let b = chain_move_fast(self, i, max_depth, max_cand, set_of, abort);
            if rng_a != self.rng || a != b {
                let f = |x: &Option<(f64, Vec<(usize, f64)>, u64)>| x.as_ref().map(|(sc, mv, e)| (*sc, mv.len(), *e, mv.iter().take(4).copied().collect::<Vec<_>>()));
                eprintln!("MIP:   [localmip] chain check: differ (rng same {}, aborted now {}) hash {:?} fast {:?}", rng_a == self.rng, abort(), f(&a), f(&b));
                CHAIN_DIFF.with(|c| c.set(c.get() + 1));
            } else {
                CHAIN_SAME.with(|c| c.set(c.get() + 1));
            }
            return b.map(|(sc, mv, _)| (sc, mv));
        }
        chain_move(self, i, max_depth, max_cand, set_of, abort).map(|(sc, mv, _)| (sc, mv))
    }

    /// lift move の掃引: 費用のある列を乱数の順に見て、全部の行を満たしたまま目的が良くなる幅の端まで動かす。動かした数を返す
    fn lift_sweep(&mut self, order: &mut [usize], step: u64) -> usize {
        let n = order.len();
        for k in (1..n).rev() {
            let r = self.below(k + 1);
            order.swap(k, r);
        }
        let mut moved = 0;
        for &j in order.iter() {
            let c = self.p.cost[j];
            if c == 0.0 || self.lo[j] == self.up[j] {
                continue;
            }
            let (mut dl, mut du) = (self.lo[j] - self.x[j], self.up[j] - self.x[j]);
            self.lift_work += self.p.cols[j].len() as u64 + 1;
            for &(r, b) in &self.p.cols[j] {
                let (l, u) = (self.p.row_lo[r], self.p.row_up[r]);
                let (sl, su) = (l - self.act[r], u - self.act[r]);
                let (a1, a2) = if b > 0.0 { (sl / b, su / b) } else { (su / b, sl / b) };
                dl = dl.max(a1);
                du = du.min(a2);
            }
            if self.p.is_int[j] {
                dl = (dl - 1e-9).ceil();
                du = (du + 1e-9).floor();
            }
            let d = if c > 0.0 { dl.min(0.0) } else { du.max(0.0) };
            if !d.is_finite() || d.abs() < 1e-9 || dl > du {
                continue;
            }
            let v = self.x[j] + d;
            self.apply(j, v, step);
            moved += 1;
        }
        moved
    }

    /// 列 j の lift の量 (全部の行を満たしたまま目的が良くなる向きへ動ける幅の端まで。動けなければ 0)
    fn lift_delta(&self, j: usize) -> f64 {
        let c = self.p.cost[j];
        if c == 0.0 || self.lo[j] == self.up[j] {
            return 0.0;
        }
        let (mut dl, mut du) = (self.lo[j] - self.x[j], self.up[j] - self.x[j]);
        for &(r, b) in &self.p.cols[j] {
            let (l, u) = (self.p.row_lo[r], self.p.row_up[r]);
            let (sl, su) = (l - self.act[r], u - self.act[r]);
            let (a1, a2) = if b > 0.0 { (sl / b, su / b) } else { (su / b, sl / b) };
            dl = dl.max(a1);
            du = du.min(a2);
        }
        if self.p.is_int[j] {
            dl = (dl - 1e-9).ceil();
            du = (du + 1e-9).floor();
        }
        let d = if c > 0.0 { dl.min(0.0) } else { du.max(0.0) };
        if !d.is_finite() || d.abs() < 1e-9 || dl > du { 0.0 } else { d }
    }

    /// `ENOMOTO_MIP_LMIP2` の `l` (試作): 本家の lift move。目的を最も良くする 1 手 (|c d| が最大) だけを当てる。幅は記録し、
    /// 前回の lift の後に他の手が入っていなければ、動かした列と行を共有する目的の列だけ計算し直す。当てたら真
    fn lift_best(&mut self, order: &[usize], step: u64) -> bool {
        if self.lift_d.len() != self.p.n {
            self.lift_d = vec![0.0; self.p.n];
            self.lift_mark = vec![0; self.p.n];
            self.lift_at = u64::MAX;
        }
        if self.lift_at != self.moves {
            for &j in order {
                self.lift_d[j] = self.lift_delta(j);
            }
        }
        let mut best: Option<(f64, usize)> = None;
        for &j in order {
            let d = self.lift_d[j];
            if d != 0.0 {
                let g = -self.p.cost[j] * d;
                if g > 1e-12 && best.is_none_or(|b| g > b.0) {
                    best = Some((g, j));
                }
            }
        }
        let Some((_, j)) = best else {
            self.lift_at = self.moves;
            return false;
        };
        let v = self.x[j] + self.lift_d[j];
        self.apply(j, v, step);
        // 動かした列と行を共有する目的の列の幅を計算し直す
        let mk = self.moves;
        self.lift_mark[j] = mk;
        self.lift_d[j] = self.lift_delta(j);
        for t in 0..self.p.cols[j].len() {
            let r = self.p.cols[j][t].0;
            for u in 0..self.p.rows[r].len() {
                let k = self.p.rows[r][u].0;
                if self.lift_mark[k] != mk && self.p.cost[k] != 0.0 {
                    self.lift_mark[k] = mk;
                    self.lift_d[k] = self.lift_delta(k);
                }
            }
        }
        self.lift_at = self.moves;
        true
    }
}

/// 途中で止めて続きから再開できる Local-MIP の探索 ([`LocalMip::run`])。FJ と時間を分け合うとき (`ENOMOTO_MIP_FJ_LMIP_MIX`) に使う。
pub(super) struct LocalMip<'a> {
    s: St<'a>,
    pub res: LocalMipResult,
    start: Vec<f64>,
    lift_order: Vec<usize>,
    set_of: SetRows,
    cand: Vec<(usize, f64)>,
    buf: Vec<(usize, f64)>,
    best_obj: f64,
    since_improve: u64,
    round_best: usize,
    restarts: u64,
    step: u64,
    chain_tries: u64,
    chain: bool,
    t0: Instant,
    /// これ以上探さない (解き終えた・続けられない)
    pub done: bool,
    /// `ENOMOTO_MIP_LMIP1_CAND` (試作) の作業域
    c1: Cand1,
    /// `ENOMOTO_MIP_LMIP_SWAP` (試作) の集合分割の行の索引 (最初の `run` で作る。外側の None = まだ作っていない)
    swap: Option<Option<swap::SwapIdx>>,
    /// 試作 `ENOMOTO_MIP_OBJTARGET` の `l`: 目的の行の上限を暫定解のすぐ下でなく T = U − α (U − L) に置く α
    /// (0 なら既定と同じ)。最後の改善から `ENOMOTO_T_MIP_OBJTARGET_STEPS` 手よくならなければ半分にする
    ot_alpha: f64,
    /// 最後に暫定解が良くなってからの手の数 ([`Self::ot_alpha`] を下げる判定)
    ot_since: u64,
    /// 手の数の上限 (`run` の累計の手 `step`。既定は無制限。試作 `ENOMOTO_MIP_TPRE` の `pl` が使う)
    pub step_cap: u64,
    /// 手間の上限 (手の数 × 1 手の見当の手間 + lift の掃引で見た非零の数。既定は無制限。`pl` が使う。手の数だけでは、実行可能な点で毎回回る
    /// lift の掃引が重い問題 (10teams: 15 秒で 2.7 万手) で止まらなかった)
    pub work_cap: u64,
    /// `ENOMOTO_MIP_LMIP_CONTLP` (2026-12-02 から既定 `1`、`0` で切る) ([`contlp`]): 実行可能な点の連続の列を、整数を固定した LP で決め直す
    clp: Option<contlp::ContLp>,
    /// 試作 `ENOMOTO_MIP_LMSLICE_TK` ([`Self::run_slice_full_lp`]) の間だけ真
    lp_full: bool,
    /// 点の全体を見る仕事 (実行可能の確かめ・左辺の数え直し・解の写し) と lift の掃引を手間に足す ([`crate::ticks::tickfill`] の `h` と同じ。
    /// 数え漏れがそのまま上乗せになる OBJUB の `3` だけが立てる: blp-ic98 で手間 2.4 秒の枠に実時間 13 秒。analysis/objub_20261226 の 12.23 節)
    pub(super) count_full: bool,
    /// 診断 `ENOMOTO_MIP_DEBUG_CHAINCNT` ([`ejmove`]) の間だけ Some
    ej: Option<Box<ejmove::Ej>>,
}

/// `ENOMOTO_MIP_LMIP1_CAND` (試作) の候補集めの作業域: 本家 v2 の `explore_unsat_mtm_bm` に合わせ、違反行を重複なしに
/// `ENOMOTO_T_MIP_LMIP1_ROWS` 本選び、その行の列の tight move を全部集めてから `ENOMOTO_T_MIP_LMIP1_OPS` 手を重複なしに抜き取る。
/// 1 手の中で同じ 0-1 列は 1 回しか評価しない (本家の `m_binary_op_stamp`)。
#[derive(Default)]
struct Cand1 {
    /// 集めた手 (列, 新しい値)
    ops: Vec<(usize, f64)>,
    /// 選んだ違反行の印 (`tok` と同じなら選び済み)
    row_mark: Vec<u32>,
    /// 0-1 列の評価済みの印 (`tok` と同じなら評価済み)
    bin_mark: Vec<u32>,
    tok: u32,
    rows: Vec<usize>,
    /// `d` の行の中の抜き取った位置
    pos: Vec<usize>,
    /// 計測: 集めた手の数・評価した手の数・0-1 の重複で飛ばした数 (`ENOMOTO_MIP_LOCALMIP_DEBUG` で出す)
    n_collect: u64,
    n_eval: u64,
    n_dup: u64,
}

impl<'a> LocalMip<'a> {
    /// 試作 `ENOMOTO_MIP_LMIP_SCORE_TICKS` (analysis/workcount_20261125): ここまでの仕事の量。1 手の見当 `step_work` × 手数に、列の走査で実際に見た非零
    /// ([`St::for_col`]) と lift の掃引で見た非零を足したもの (`run` の `work_cap` の判定と同じ数え)
    /// 今の点と、その点の違反行の数 (目的の行を含む)。試作 `ENOMOTO_MIP_BLOCKLNS` ([`super::blocklns`]) が違反の少ない割り当てを出発点に使う
    pub(super) fn point(&self) -> (&[f64], usize) {
        (&self.s.x, self.s.vset.len())
    }

    pub fn real_work(&self, step_work: u64) -> u64 {
        self.step.saturating_mul(step_work).saturating_add(self.s.col_work.get()).saturating_add(self.s.lift_work)
    }

    /// 列の境界 `lo`/`up` で、各列の下限から始める。整数列の境界が空なら `None`
    pub(super) fn new(p: &'a MipProblem, lo: &[f64], up: &[f64], seed: u64, chain: bool) -> Option<Self> {
        let (n, m) = (p.n, p.m);
        if n == 0 {
            return None;
        }
        let mut lb = lo.to_vec();
        let mut ub = up.to_vec();
        for j in 0..n {
            if p.is_int[j] {
                lb[j] = (lb[j] - 1e-6).ceil();
                ub[j] = (ub[j] + 1e-6).floor();
            }
            if !(lb[j] <= ub[j]) {
                return None;
            }
        }
        let start: Vec<f64> = (0..n).map(|j| if lb[j].is_finite() { lb[j] } else if ub[j].is_finite() { ub[j] } else { 0.0 }).collect();
        let obj_cols: Vec<(usize, f64)> = (0..n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        let mut s = St { p, lo: lb, up: ub, x: start.clone(), act: vec![0.0; m + 1], w: vec![1.0; m + 1], obj_up: f64::INFINITY, vset: Vec::new(), vpos: vec![usize::MAX; m + 1], tabu: vec![[0, 0]; n], rng: seed | 1, obj_cols, moves: 0, lift_d: Vec::new(), lift_at: u64::MAX, lift_mark: Vec::new(), tier2: false, last: vec![0; n], lift_work: 0, col_work: std::cell::Cell::new(0), undo: Vec::new(), undo_on: lsboost('r'), grp: None };
        s.reset();
        let set_of = if chain { set_rows(p, &s.lo, &s.up) } else { SetRows::default() };
        Some(LocalMip {
            s,
            res: LocalMipResult { best: None, least_viol: usize::MAX, viol_step: 0, first_time: None, steps: 0, pair_moves: 0, chain_len: 0 },
            start,
            lift_order: (0..n).filter(|&j| p.cost[j] != 0.0).collect(),
            set_of,
            cand: Vec::new(),
            buf: Vec::new(),
            best_obj: f64::INFINITY,
            since_improve: 0,
            round_best: usize::MAX,
            restarts: 0,
            step: 0,
            chain_tries: 0,
            chain,
            t0: Instant::now(),
            done: false,
            c1: Cand1::default(),
            swap: None,
            ot_alpha: if super::objtarget('l') { tunable!("ENOMOTO_T_MIP_OBJTARGET_ALPHA", 0.5, f64) } else { 0.0 },
            ot_since: 0,
            step_cap: u64::MAX,
            work_cap: u64::MAX,
            clp: contlp::ContLp::new(p, lo, up),
            lp_full: false,
            count_full: false,
            ej: None,
        })
    }

    /// 「整数を固定した LP」([`contlp`]) の行列を、同じ問題を探すほかの Local-MIP と共有する (解き方は変わらない)
    pub(super) fn set_lp_share(&mut self, s: &std::sync::Arc<crate::simplex::mip_lp::LpShare>) {
        if let Some(c) = self.clp.as_mut() {
            c.share = Some(s.clone());
        }
    }

    /// 出発点を `x` (整数列は四捨五入、境界の中に収める) にする。やり直し (restart) もこの点から始める。
    /// 戻り値は出発点で破られている行の数 (`ENOMOTO_MIP_DEBUG_LMIP_FROM_LP`、LP 解から始める Local-MIP の調査)
    pub(super) fn set_start(&mut self, x: &[f64]) -> usize {
        let p = self.s.p;
        let v: Vec<f64> = (0..p.n).map(|j| if p.is_int[j] { x[j].round() } else { x[j] }.clamp(self.s.lo[j], self.s.up[j])).collect();
        self.s.x = v.clone();
        self.start = v;
        self.s.undo.clear();
        self.s.reset();
        self.s.vset.len()
    }

    /// 試作 `ENOMOTO_MIP_LSUNIFY` ([`super::lsunify`]): 今の点
    pub(super) fn x(&self) -> &[f64] {
        &self.s.x
    }

    /// 試作 `ENOMOTO_MIP_LSUNIFY`: 外 (FJ の腕) で動いた列の値を当てる (境界に収める。同じ値なら何もしない)。手を当てたのと同じに
    /// 活動量・違反の集合・タブーを直す (手間は列の長さ)
    pub(super) fn set_values(&mut self, ch: &[(usize, f64)]) {
        for &(j, v) in ch {
            let v = v.clamp(self.s.lo[j], self.s.up[j]);
            if v != self.s.x[j] {
                self.s.apply(j, v, self.step);
            }
        }
    }

    /// 試作 `ENOMOTO_MIP_LSUNIFY`: 問題の行 `r` の重み
    pub(super) fn row_weight(&self, r: usize) -> f64 {
        self.s.w[r]
    }

    /// 試作 `ENOMOTO_MIP_LSUNIFY`: 問題の行 `r` の重みを `dw` 増やす (FJ の腕で上がった分を分け合う)
    pub(super) fn add_row_weight(&mut self, r: usize, dw: f64) {
        self.s.w[r] += dw;
    }

    /// 試作 `ENOMOTO_MIP_LSUNIFY`: 今の点の違反の量の和 (問題の行ごとに `scale[r]` を掛ける。目的の行は数えない)
    pub(super) fn scaled_violation(&self, scale: &[f64]) -> f64 {
        (0..self.s.p.m).map(|r| self.s.viol_at(r, self.s.act[r]) * scale[r]).sum()
    }

    /// やり直し (restart) の回数
    pub(super) fn restarts(&self) -> u64 {
        self.restarts
    }

    /// 目的値の最良
    pub(super) fn best_obj(&self) -> f64 {
        self.best_obj
    }

    /// 外から来た実行可能解 `x` (FJ の解など) が今の最良より良ければ、それを暫定解として受け取り、そこから探索を続ける
    /// (lift move で磨き、目的の行を締めて良い解を探す)。受け取ったら真
    pub(super) fn inject(&mut self, x: &[f64]) -> bool {
        let p = self.s.p;
        if x.len() != p.n || !p.is_feasible(x, 1e-6) {
            return false;
        }
        let z = p.objective(x) - p.offset;
        if self.best_obj.is_finite() && z >= self.best_obj - 1e-9 * self.best_obj.abs().max(1.0) {
            return false;
        }
        self.best_obj = z;
        self.res.best = Some(x.to_vec());
        self.s.x = x.iter().enumerate().map(|(j, &v)| v.clamp(self.s.lo[j], self.s.up[j])).collect();
        self.s.obj_up = f64::INFINITY;
        self.s.undo.clear();
        self.s.reset();
        self.since_improve = 0;
        self.round_best = usize::MAX;
        self.done = false;
        true
    }

    /// 試作 `ENOMOTO_MIP_PRECHAIN` の `R` (analysis/restchain_20261111.md): 範囲の外の点 `x` (打ち切り値で締めた範囲 (被約費用による
    /// 固定など) が外す主の暫定解、元の問題の目的値 `z`) から探し直す。範囲に収めた点から始め、目的の行を `z` より刻み 1 つ良い値に
    /// 締める (`x` は範囲の外なので最良の解としては持たない)。自分の最良が `z` 以下なら何もしない
    pub(super) fn seed_outside(&mut self, x: &[f64], z: f64) -> bool {
        let p = self.s.p;
        if x.len() != p.n || !z.is_finite() {
            return false;
        }
        let z = z - p.offset;
        if self.best_obj.is_finite() && self.best_obj <= z + 1e-9 * z.abs().max(1.0) {
            return false;
        }
        self.s.x = x.iter().enumerate().map(|(j, &v)| v.clamp(self.s.lo[j], self.s.up[j])).collect();
        self.s.obj_up = z - super::heuristics::ls_obj_step_pub(p, z);
        self.s.undo.clear();
        self.s.reset();
        self.since_improve = 0;
        self.round_best = usize::MAX;
        self.done = false;
        true
    }

    /// `t_end` まで (か `stop` が立つまで) 探す。`on_sol` は実行可能解が良くなるたびに呼ぶ。
    pub(super) fn run(&mut self, t_end: Instant, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64])) {
        // 試作 `ENOMOTO_MIP_TICKS` の `j` ([`crate::ticks::vclock`]): 終わりを手間で数える (`t_end` までの秒を同じ量の手間にする)
        let tk_end = crate::ticks::vclock().then(|| crate::ticks::total() + t_end.saturating_duration_since(Instant::now()).as_secs_f64() * 1e9);
        self.run_to(t_end, tk_end, stop, on_sol);
    }

    /// `secs` 秒 (か `stop` が立つまで) 探す。[`crate::ticks::vclock`] なら `secs` をそのまま手間 (× 1e9) にする (壁時計を挟まないので、
    /// 止まる点が手間だけで決まる。試作 `ENOMOTO_MIP_HYBRID` の `k`)
    pub(super) fn run_secs(&mut self, secs: f64, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64])) {
        let secs = secs.clamp(0.0, 1e9);
        let tk_end = crate::ticks::vclock().then(|| crate::ticks::total() + secs * 1e9);
        self.run_to(Instant::now() + std::time::Duration::from_secs_f64(secs), tk_end, stop, on_sol);
    }

    /// 試作 `ENOMOTO_MIP_LSUNIFY` の `r` ([`super::lsunify`]): 手間 ([`crate::ticks::total`]) を `work` だけ使うまで (か `stop` まで) 探す。
    /// 壁時計を見ないので、止まる点は手間だけで決まる (1 スレッドの決定性を保つ)
    pub(super) fn run_work(&mut self, work: f64, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64])) {
        let tk_end = crate::ticks::total() + work.max(0.0);
        self.run_to(Instant::now() + std::time::Duration::from_secs(86_400), Some(tk_end), stop, on_sol);
    }

    /// [`Self::run_work`] に壁時計の安全網 `t_end` を足したもの (手間の数え方が実時間より遅い問題で、手間の予算が求解の時間の上限を
    /// 越えて回らないように。試作 `LCGPRIMAL` の腕 4 (RUINLM) の直し)
    pub(super) fn run_work_until(&mut self, work: f64, t_end: Instant, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64])) {
        let tk_end = crate::ticks::total() + work.max(0.0);
        self.run_to_net(t_end, Some(tk_end), Some(t_end), stop, on_sol);
    }

    /// 試作 `ENOMOTO_MIP_LMSLICE_TK` (既定は切、analysis/wallclock_20261225 の 5 節): 切れは手間 `work` で数え、連続の列の LP は始めたら最後まで
    /// 解く (求解の期限 `t_end` と止めの合図 `halt` では止まる)。越えた分は呼ぶ側の持ち分の数えで返る
    pub(super) fn run_slice_full_lp(&mut self, work: f64, t_end: Instant, halt: std::sync::Arc<std::sync::atomic::AtomicBool>) {
        self.lp_full = true;
        let h = halt.clone();
        crate::cancel::with_halt(Some(h), || {
            crate::cancel::set_halt_cancels(true);
            self.run_to_net(t_end, Some(crate::ticks::total() + work.max(0.0)), Some(t_end), Some(&*halt), &|_| {});
            crate::cancel::set_halt_cancels(false);
        });
        self.lp_full = false;
    }

    fn run_to(&mut self, t_end: Instant, tk_end: Option<f64>, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64])) {
        self.run_to_net(t_end, tk_end, None, stop, on_sol)
    }

    /// `net`: 手間で止めるとき (`tk_end`) にも見る壁時計の安全網 ([`Self::run_work_until`])
    fn run_to_net(&mut self, t_end: Instant, tk_end: Option<f64>, net: Option<Instant>, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64])) {
        let _tk = crate::mip::tkscan::span("localmip");
        let lp_full = self.lp_full;
        let held0 = super::fj::held_base();
        let past_end = || match tk_end { Some(e) => crate::ticks::total() >= e || net.is_some_and(|t| super::fj::hold_now(held0) >= t), None => super::fj::hold_now(held0) >= t_end };
        if self.done {
            return;
        }
        let sample_rows = tunable!("ENOMOTO_T_MIP_LOCALMIP_SAMPLE_ROWS", crate::noconst_pre::or(crate::noconst_pre::Np::LmRow, 1_000_000, 3usize), usize).max(1);
        let sample_cols = tunable!("ENOMOTO_T_MIP_LOCALMIP_SAMPLE_COLS", 64usize, usize).max(1);
        let step_work = {
            let p = self.s.p;
            let nnz: usize = p.rows.iter().map(|r| r.len()).sum();
            ((nnz / p.m.max(1) + nnz / p.n.max(1) + 1) * sample_cols) as u64
        };
        let sp = tunable!("ENOMOTO_T_MIP_LOCALMIP_SP", crate::noconst_pre::or(crate::noconst_pre::Np::LmSp, 0.0, 0.0003), f64);
        let restart_after = tunable!("ENOMOTO_T_MIP_LOCALMIP_RESTART", crate::noconst_pre::or(crate::noconst_pre::Np::LmR, u64::MAX, 300_000u64), u64);
        let pair = env_str!("ENOMOTO_MIP_LOCALMIP_PAIR").is_some();
        let chain_depth = tunable!("ENOMOTO_T_MIP_LOCALMIP_CHAIN_DEPTH", crate::noconst_pre::or(crate::noconst_pre::Np::LmDep, 1_000_000, 32usize), usize);
        let pair_cols = tunable!("ENOMOTO_T_MIP_LOCALMIP_PAIR_COLS", 8usize, usize).max(1);
        let debug = env_str!("ENOMOTO_MIP_LOCALMIP_DEBUG").is_some();
        // 試作 `ENOMOTO_MIP_LMIP_SCORE_TICKS` (既定では使わない、analysis/comboharm_20261124/app1-1.md): 手間 ([`crate::ticks`]) に、1 手の見当
        // `step_work` (行・列の平均の長さ x 見る列の数) に加えて、列の走査で実際に見た非零の数 ([`St::for_col`]) を足す。候補の列は違反行の
        // 非零から選ぶので、選ばれる列の長さの期待は Σ len² / Σ len で、密な列があると平均の長さよりずっと長い (app1-1 は平均 7.4 に対し 429)。
        // 数えないと手間の期限で止める robust FJ・早めの FJ/Local-MIP (`ENOMOTO_MIP_TICKS` の `f`) で手間が実時間の 1/14 になり、
        // 上限 3.6 秒が 10 倍の安全網の 36 秒まで回った
        // [`crate::ticks::tickfill`] の `s` も同じ
        let score_ticks = env_str!("ENOMOTO_MIP_LMIP_SCORE_TICKS").is_some_and(|v| v != "0") || crate::ticks::tickfill('s');
        let realticks = env_str!("ENOMOTO_MIP_LMIP_REALTICKS").is_some_and(|v| v != "0");
        // [`crate::ticks::tickfill`] の `h`: 点の全体を見る仕事 (実行可能の確かめ・左辺の数え直し・解の写し) と lift の掃引も手間に足す。
        // 目的の列が連続だけの問題では、最初の解の後の手がどれも実行可能な点になって目的値をわずかずつ良くし続け、1 手ごとに全部の行を
        // 確かめる (neos-4359986-taipa では 12 万手のほぼ全部がこれで、手間の 1.2 秒に実際は 28 秒。analysis/tickscan_20261224)。配列を順に流す仕事なので
        // 行の数に比例する分と同じ区分 ([`crate::ticks::LUM`]) で数える
        let full_ticks = self.count_full || crate::ticks::tickfill('h');
        let full_nnz: u64 = if full_ticks { self.s.p.rows.iter().map(|r| r.len() as u64 + 1).sum::<u64>() + self.s.p.n as u64 } else { 0 };
        let full = |k: u64| {
            if full_ticks {
                crate::ticks::add(crate::ticks::LUM, k * full_nnz);
            }
        };
        let mut col_counted = self.s.col_work.get();
        // `ENOMOTO_MIP_LMIP2=文字` (試作、既定では使わない。本家 Local-MIP に寄せる): `b` = 暫定解の後、目的の行が違反していれば
        // 目的の全部の列の breakthrough move (目的の行の tight move) を毎回 BMS の候補に入れる (`ENOMOTO_T_MIP_LMIP2_BT_COLS` 本まで、
        // 越えれば抜き取り)、`l` = lift move を最良の 1 手にする (幅は差分更新)、`w` = 目的の行の重みは、違反行が目的の行だけのときに上げる
        let lmip2 = env_str!("ENOMOTO_MIP_LMIP2").unwrap_or_default();
        let (lm2_b, lm2_l, lm2_w) = (lmip2.contains('b'), lmip2.contains('l'), lmip2.contains('w'));
        let bt_cols = tunable!("ENOMOTO_T_MIP_LMIP2_BT_COLS", 2250usize, usize).max(1);
        // 試作 (既定では使わない): s = 2 段のスコアと目的の上下をいつも数える、a = 同点を age で崩す、
        // t = 実行可能解の後に満たされた行からの tight move を候補に足す (analysis/lmip3_score_20261105.md)
        let lm3 = env_str!("ENOMOTO_MIP_LMIP3").unwrap_or("");
        let (age_tie, sat_mtm) = (lm3.contains('a'), lm3.contains('t'));
        // o (確かめ用。LMIP2 の `w` と同じもの): 目的の行の重みは、ほかに違反行がないときだけ上げる (本家 v2 monotone)
        let obj_w_upstream = lm3.contains('o');
        let sat_rows = tunable!("ENOMOTO_T_MIP_LMIP3_SAT_ROWS", 3usize, usize).max(1);
        self.s.tier2 = lm3.contains('s');
        // `ENOMOTO_MIP_LMIP1_CAND` (試作、既定では使わない): 候補の集め方を本家 v2 に合わせる ([`Cand1`])。
        // 違反行の数 `ENOMOTO_T_MIP_LMIP1_ROWS` (本家 `bms_unsat_con` 10)、1 手の候補の上限 `ENOMOTO_T_MIP_LMIP1_OPS` (本家 `bms_unsat_ops` 2250)
        let cand1 = env_str!("ENOMOTO_MIP_LMIP1_CAND").is_some();
        // `ENOMOTO_MIP_LMIP1_CAND=d` (切り分け用): 数は既定のまま (違反行 `SAMPLE_ROWS` 本 × 各行 `SAMPLE_COLS` 列) で、行・列・0-1 列の
        // 重複だけを除く (違反行は重複なしに選び、64 列を超える行は位置を重複なしに抜き取る)
        let c1_dedup = env_str!("ENOMOTO_MIP_LMIP1_CAND") == Some("d");
        let c1_rows = tunable!("ENOMOTO_T_MIP_LMIP1_ROWS", 10usize, usize).max(1);
        let c1_ops = tunable!("ENOMOTO_T_MIP_LMIP1_OPS", 2250usize, usize).max(1);
        let c1_full = tunable!("ENOMOTO_T_MIP_LMIP1_FULL", 4.0, f64);
        let LocalMip { s, res, start, lift_order, set_of, cand, buf, best_obj: best_obj_r, since_improve: since_r, round_best: round_r, restarts: restarts_r, step: step_r, chain_tries: tries_r, chain, t0, done: done_r, c1, swap, ot_alpha, ot_since, step_cap, work_cap, clp, lp_full: _, count_full: _, ej } = self;
        let step_cap = *step_cap;
        let work_cap = *work_cap;
        let ot_steps = tunable!("ENOMOTO_T_MIP_OBJTARGET_STEPS", 20_000u64, u64).max(1);
        // 目的の行の上限: 既定は「最良 − 刻み」。`OBJTARGET` の `l` で下界 L (根の LP、外側の目的値から定数項を引く) が分かり、最良より下なら
        // 「最良 − max(刻み, α (最良 − L))」。目標に届かなくても、目的の行のほかを満たす点は解として記録する (下の nviol は目的の行を除く)
        let ot_up = |best: f64, alpha: f64, ostep: f64, p: &MipProblem| -> f64 {
            if alpha > 0.0 {
                if let Some((l, _)) = super::objtarget_bounds() {
                    let l = l - p.offset;
                    if l < best {
                        return best - ostep.max(alpha * (best - l));
                    }
                }
            }
            best - ostep
        };
        // `ENOMOTO_MIP_LMIP_SWAP` (既定で使う。`=0`・`off` で使わない): 集合分割の行の中で 1 を立てる列を入れ替える組の手を候補に足す ([`swap`])
        let swap_rows = tunable!("ENOMOTO_T_MIP_LMIP_SWAP_ROWS", 2usize, usize);
        let (swap_cols, swap_partners) = (tunable!("ENOMOTO_T_MIP_LMIP_SWAP_COLS", 16usize, usize).max(1), tunable!("ENOMOTO_T_MIP_LMIP_SWAP_PARTNERS", 4usize, usize));
        let swap = swap.get_or_insert_with(|| env_def!("ENOMOTO_MIP_LMIP_SWAP", "1").and_then(|_| swap::SwapIdx::build(s)));
        let (chain, t0) = (*chain, *t0);
        let (robust_tie, ddfw) = (lsboost('b'), lsboost('d'));
        let p = s.p;
        let (n, m) = (p.n, p.m);
        if cand1 && c1.bin_mark.len() != n {
            c1.bin_mark = vec![0; n];
            c1.row_mark = vec![0; m + 1];
        }
        let (mut best_obj, mut since_improve, mut round_best, mut restarts, mut step, mut chain_tries, mut done) = (*best_obj_r, *since_r, *round_r, *restarts_r, *step_r, *tries_r, false);
        let (start, lift_order, set_of, cand, buf) = (&*start, lift_order, &*set_of, cand, buf);
        let mut lift_counted = s.lift_work;
        let mut least_kinds = String::new();
        // `LSBOOST` の `k`: 強制の等式 (0-1 列だけ、右辺 0、負の係数の列 y が 1 本で残りは正: Σ a x = c y) の y の列。ほかの行は usize::MAX
        let force_y: Vec<usize> = if lsboost('k') {
            (0..m)
                .map(|i| {
                    let row = &p.rows[i];
                    if p.row_lo[i] != 0.0 || p.row_up[i] != 0.0 || row.len() < 2 || !row.iter().all(|&(j, _)| p.is_int[j] && s.lo[j] == 0.0 && s.up[j] == 1.0) {
                        return usize::MAX;
                    }
                    let mut neg = row.iter().filter(|e| e.1 < 0.0);
                    match (neg.next(), neg.next()) {
                        (Some(&(y, _)), None) => y,
                        _ => usize::MAX,
                    }
                })
                .collect()
        } else {
            Vec::new()
        };
        let mut multi: Vec<(usize, f64)> = Vec::new();
        let mut multi_try: Vec<(usize, f64)> = Vec::new();
        // 診断 (`ENOMOTO_MIP_LOCALMIP_DEBUG`): 手の中の部分ごとの時間
        let mut tm = [0.0f64; 5];
        let (mut t_chain, mut n_chain_ok) = (0.0f64, 0u64);
        let mut tmark = debug.then(Instant::now);
        let lap = |tm: &mut [f64; 5], t: &mut Option<Instant>, k: usize| {
            if let Some(t0) = t.as_mut() {
                let now = Instant::now();
                tm[(k + 4) % 5] += (now - *t0).as_secs_f64();
                *t0 = now;
            }
        };
        let halt_step = HALT_STEP.with(|c| c.get());
        loop {
            lap(&mut tm, &mut tmark, 0);
            step += 1;
            if halt_step && crate::cancel::halted() {
                break;
            }
            if let Some(e) = ej.as_ref() {
                let w = s.col_work.get() + s.lift_work + e.own.get();
                EJ_WORK.with(|c| c.set(w));
                if w >= e.cap {
                    break;
                }
            }
            // 止める合図と時間は 16 手ごとに見る (連鎖の手は 1 手が重く、256 手ごとでは mzzv42z で 2 秒ほど遅れて時間の上限を超えた)
            if step % 16 == 0 {
                // 手間の単位 ([`crate::ticks`]): 1 手 = (行の平均の長さ + 列の平均の長さ) x 見る列の数 (の見当)
                // 試作 `ENOMOTO_MIP_LMIP_REALTICKS` (既定では使わない。analysis/speedup_20261204 の 9 節): 見当 `step_work` (64 列を見る前提) の代わりに、
                // 実際に走査した非零 (列の走査 `col_work` と lift の掃引 `lift_work`) と 1 手 1 を数える。見当は問題により実時間の 0〜19 倍にずれ
                // (fhnw-binpack4-4 は 1 手 448 の見当に対し実際は違反行が短く 1 手 0.48 µs)、1 本の早い探索で FJ に回る実時間を変えていた
                if realticks {
                    let (cw, lw) = (s.col_work.get(), s.lift_work);
                    crate::ticks::add(crate::ticks::HEUR, 16 + cw.saturating_sub(col_counted) + lw.saturating_sub(lift_counted));
                    col_counted = cw;
                    lift_counted = lw;
                } else {
                    crate::ticks::add(crate::ticks::HEUR, 16 * step_work);
                }
                if score_ticks && !realticks {
                    let cw = s.col_work.get();
                    crate::ticks::add(crate::ticks::HEUR, cw - col_counted);
                    col_counted = cw;
                }
                // 門の付いたスレッド (試作 `ENOMOTO_MIP_TPRE` の `g` など) では lift の掃引の手間も数える (数えないと手間の進みが壁時計より
                // ずっと遅く見え、門で主が待つ。10teams で 1 手 0.5 ms のうち大半が掃引)。門のないスレッドの数えは変えない
                if (crate::ticks::has_gate() || full_ticks) && !realticks {
                    crate::ticks::add(crate::ticks::HEUR, s.lift_work - lift_counted);
                    lift_counted = s.lift_work;
                }
                // `LMIP_SCORE_TICKS`: 仕事の上限 `work_cap` も、手間の数えと同じく列の走査で実際に見た非零を足して判定する
                // (見当 `step_work` だけでは、密な列のある問題で上限より何倍も回る。analysis/workcount_20261125)
                let work_now = step.saturating_mul(step_work).saturating_add(s.lift_work).saturating_add(if score_ticks { s.col_work.get() } else { 0 });
                if crate::ticks::over() || past_end() || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped() || step >= step_cap || work_now >= work_cap {
                    break;
                }
            }
            // 実行可能 (目的の行を除いて違反なし)
            let nviol = s.vset.len() - usize::from(s.vpos[m] != usize::MAX);
            if nviol == 0 {
                // lift move で目的を良くし、良くならなくなったら暫定解として記録して目的の行を締める (breakthrough)
                if lm2_l {
                    // 本家と同じく 1 手ずつ (1 手を 1 歩と数え、時間の確かめも通す)
                    if s.lift_best(lift_order, step) {
                        continue;
                    }
                } else {
                    // lift move を動かなくなるまで繰り返す。連続列が少しずつ動き続けて終わらないことがある (binkar10_1 で、
                    // 止める合図も見ずに回り続けた。analysis/restchain_20261111.md) ので、回数に上限を置き、止める合図も見る
                    let mut sweeps = 0u32;
                    while s.lift_sweep(lift_order, step) > 0 {
                        sweeps += 1;
                        if sweeps >= 1000 || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped() || s.lift_work >= work_cap {
                            if debug || env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
                                eprintln!("MIP:   [localmip] lift sweeps stopped after {sweeps} sweeps (step {step})");
                            }
                            break;
                        }
                    }
                }
                if s.vset.iter().any(|&r| r < m) {
                    // 丸めの誤差で違反が出た (起きないはず): そのまま探索を続ける
                    continue;
                }
                let mut z = s.act[m];
                full(1);
                if !p.is_feasible(&s.x, 1e-6) {
                    // 左辺の誤差で違反を見落とした: 数え直して、それでも違反がなければ止める
                    full(1);
                    s.reset();
                    if s.vset.iter().any(|&r| r < m) {
                        continue;
                    }
                    if debug {
                        eprintln!("MIP:   [localmip] a point without violated rows is not feasible: stopped");
                    }
                    done = true;
                    break;
                }
                // `ENOMOTO_MIP_LMIP_CONTLP` (既定 `1`): 連続の列を整数を固定した LP の最適値にする (目的の行もその値で締まる)
                if let Some(c) = clp.as_mut() {
                    // 手間の時計 (`tk_end`) のときは、LP の期限も手間で付け (残りの手間)、壁時計は 10 倍の安全網 (1 秒以上) だけにする。
                    // 壁時計の締め切りで単体法を止めると、1 スレッドでも止まる点が走りごとに変わった (timtab1 1T 種 1 の PRECHAIN L の前置きで
                    // 4 通りの最初の解。PRELCG の既定の決定性の確かめ、analysis/rootdef_20261210)
                    let (lp_end, _lp_tk) = match tk_end {
                        Some(_) if lp_full => (t_end, None),
                        Some(e) => {
                            let left = (e - crate::ticks::total()).max(0.0);
                            (Instant::now() + std::time::Duration::from_secs_f64((10.0 * left * 1e-9).clamp(1.0, 1e6)), Some(crate::ticks::budget_guard(left)))
                        }
                        // 探索の終わりと同じく、休んだ分だけ後ろにずらす
                        None => (t_end + super::fj::held_since(held0), None),
                    };
                    if c.polish(p, &s.lo, &s.up, &mut s.x, z, best_obj, lp_end) {
                        // `LSBOOST` の `r`: 点を手の外で変えたので、ここをチェックポイントにする (違反は最良と同じ 0)
                        s.undo.clear();
                        full(1);
                        s.reset();
                        if s.vset.iter().any(|&r| r < m) {
                            continue;
                        }
                        z = s.act[m];
                    }
                }
                if !best_obj.is_finite() || super::solver::better_obj(z, best_obj, best_obj) {
                    best_obj = z;
                    *ot_since = 0;
                    res.best = Some(s.x.clone());
                    if full_ticks {
                        crate::ticks::add(crate::ticks::LUM, n as u64);
                    }
                    on_sol(&s.x);
                    res.first_time.get_or_insert(t0.elapsed().as_secs_f64());
                    since_improve = 0;
                    if debug {
                        eprintln!("MIP:   [localmip] feasible {z:.6e} at step {step} ({:.2}s)", t0.elapsed().as_secs_f64());
                    }
                }
                let ostep = super::heuristics::ls_obj_step_pub(p, best_obj);
                s.obj_up = ot_up(best_obj, *ot_alpha, ostep, p);
                if s.obj_cols.is_empty() {
                    done = true;
                    break;
                }
                s.set_viol(m);
                if s.vset.is_empty() {
                    if debug {
                        eprintln!("MIP:   [localmip] objective row not violated after a feasible point (obj_up {:.6e}, z {z:.6e}): stopped", s.obj_up);
                    }
                    done = true;
                    break;
                }
            }
            if nviol < res.least_viol {
                res.least_viol = nviol;
                res.viol_step = step;
                // 診断 (`ENOMOTO_MIP_LOCALMIP_DEBUG`): 違反の最少の点で違反の行を形で分けて数える
                if debug {
                    least_kinds = viol_kinds(s);
                }
            }
            // `OBJTARGET` の `l`: 目標の下で `ot_steps` 手よくならなければ α を半分にして目的の行を緩める (1/64 未満で既定の「最良 − 刻み」)
            if *ot_alpha > 0.0 && best_obj.is_finite() {
                *ot_since += 1;
                if *ot_since > ot_steps {
                    *ot_since = 0;
                    *ot_alpha = if *ot_alpha < 1.0 / 64.0 { 0.0 } else { 0.5 * *ot_alpha };
                    let ostep = super::heuristics::ls_obj_step_pub(p, best_obj);
                    s.obj_up = ot_up(best_obj, *ot_alpha, ostep, p);
                    s.set_viol(m);
                    if debug {
                        eprintln!("MIP:   [localmip] OBJTARGET: alpha {} (obj_up {:.6e}, best {best_obj:.6e})", *ot_alpha, s.obj_up);
                    }
                }
            }
            if nviol < round_best {
                crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::LOCALMIP_RESTART, since_improve as f64, restart_after as f64 + 1.0);
                round_best = nviol;
                since_improve = 0;
                // `LSBOOST` の `r`: 今の点をチェックポイントにする (手の記録を空にする)
                s.undo.clear();
            } else {
                since_improve += 1;
            }
            if since_improve > restart_after {
                crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::LOCALMIP_RESTART, since_improve as f64, restart_after as f64 + 1.0);
            }
            if since_improve > restart_after {
                // 再出発: 暫定解 (なければ出発点を乱数で崩した点) から、重みを戻す
                restarts += 1;
                full(1);
                // `LSBOOST` の `r` (cuOpt の escape): 奇数回目は、重みを残したまま、この回の違反の最良点 (チェックポイント) へ戻す
                if s.undo_on && restarts % 2 == 1 {
                    while let Some((j, v)) = s.undo.pop() {
                        s.x[j as usize] = v;
                    }
                    s.tabu.iter_mut().for_each(|t| *t = [0, 0]);
                    s.reset();
                    since_improve = 0;
                    continue;
                }
                let perturb_inc = lsboost('q');
                s.x = match &res.best {
                    Some(b) if !perturb_inc => b.clone(),
                    best_x => {
                        let mut x = match best_x { Some(b) => b.clone(), None => start.clone() };
                        for j in 0..n {
                            if p.is_int[j] && s.lo[j].is_finite() && s.up[j].is_finite() && s.uniform() < 0.1 {
                                x[j] = (s.lo[j] + ((s.up[j] - s.lo[j] + 1.0) * s.uniform()).floor()).min(s.up[j]);
                            }
                        }
                        x
                    }
                };
                s.w.iter_mut().for_each(|w| *w = 1.0);
                s.tabu.iter_mut().for_each(|t| *t = [0, 0]);
                s.undo.clear();
                s.reset();
                since_improve = 0;
                round_best = usize::MAX;
                continue;
            }
            lap(&mut tm, &mut tmark, 1);
            // BMS: 違反行を何本か選び、その行の tight move (タブーでないもの) の最良を選ぶ
            let mut best: Option<(f64, bool, usize, f64, Option<(usize, f64)>, u64)> = None;
            // (スコア, breakthrough, age) が今の最良より良いか。同点は breakthrough、`a` なら次に age の古い方
            let better = |b: &Option<(f64, bool, usize, f64, Option<(usize, f64)>, u64)>, sc: f64, bt: bool, ag: u64| {
                b.as_ref().is_none_or(|b| sc > b.0 || (sc == b.0 && ((bt && !b.1) || (age_tie && bt == b.1 && ag < b.5))))
            };
            if cand1 {
                c1.tok = c1.tok.wrapping_add(1);
                if c1.tok == 0 {
                    c1.bin_mark.iter_mut().for_each(|v| *v = 0);
                    c1.row_mark.iter_mut().for_each(|v| *v = 0);
                    c1.tok = 1;
                }
                let tok = c1.tok;
                // 違反行を重複なしに選ぶ (少なければ全部。多ければ印を付けて引き直す)
                c1.rows.clear();
                let nv = s.vset.len();
                let c1_rows = if c1_dedup { sample_rows } else { c1_rows };
                if nv <= c1_rows {
                    c1.rows.extend_from_slice(&s.vset);
                } else {
                    while c1.rows.len() < c1_rows {
                        let q = s.below(nv);
                        let i = s.vset[q];
                        if c1.row_mark[i] != tok {
                            c1.row_mark[i] = tok;
                            c1.rows.push(i);
                        }
                    }
                }
                // 選んだ行の列の tight move を全部集める (タブーのものは除く)。
                // 行の長さの和が `c1_full` × `c1_ops` を超えるときは、全部は集めず、行の中の位置を (行の長さに比例して) 乱数で
                // 抜き取って集める (本家は全部集めるが、nw04 のような長い行では集めるのが 1 手の大半になる。`ENOMOTO_T_MIP_LMIP1_FULL`
                // を大きくすれば本家と同じ)。0-1 列は集める時に重複を除く
                c1.ops.clear();
                let total: usize = c1.rows.iter().map(|&i| s.row(i).len()).sum();
                if c1_dedup {
                    // 各行 `sample_cols` 列: 少なければ全部、多ければ位置を重複なしに抜き取る (Floyd の方法)。0-1 列の重複は評価の時に除く
                    for ri in 0..c1.rows.len() {
                        let i = c1.rows[ri];
                        let len = s.row(i).len();
                        c1.pos.clear();
                        if len <= sample_cols {
                            c1.pos.extend(0..len);
                        } else {
                            for jj in len - sample_cols..len {
                                let t = s.below(jj + 1);
                                let q = if c1.pos.contains(&t) { jj } else { t };
                                c1.pos.push(q);
                            }
                        }
                        for pi in 0..c1.pos.len() {
                            let (j, a) = s.row(i)[c1.pos[pi]];
                            let Some(v) = s.tight_value(i, j, a) else { continue };
                            if s.tabu_ok(j, v - s.x[j], step) {
                                c1.ops.push((j, v));
                            }
                        }
                    }
                } else if total == 0 || total as f64 <= c1_full * c1_ops as f64 {
                    for &i in &c1.rows {
                        for &(j, a) in s.row(i) {
                            let Some(v) = s.tight_value(i, j, a) else { continue };
                            if s.tabu_ok(j, v - s.x[j], step) {
                                c1.ops.push((j, v));
                            }
                        }
                    }
                } else {
                    let tries = 2 * c1_ops;
                    for _ in 0..tries {
                        if c1.ops.len() >= c1_ops {
                            break;
                        }
                        let mut q = s.below(total);
                        let mut ii = 0;
                        while q >= s.row(c1.rows[ii]).len() {
                            q -= s.row(c1.rows[ii]).len();
                            ii += 1;
                        }
                        let i = c1.rows[ii];
                        let (j, a) = s.row(i)[q];
                        let bin = s.p.is_int[j] && s.lo[j] == 0.0 && s.up[j] == 1.0;
                        if bin && c1.bin_mark[j] == tok {
                            c1.n_dup += 1;
                            continue;
                        }
                        let Some(v) = s.tight_value(i, j, a) else { continue };
                        if s.tabu_ok(j, v - s.x[j], step) {
                            if bin {
                                c1.bin_mark[j] = tok;
                            }
                            c1.ops.push((j, v));
                        }
                    }
                    // 評価の時の 0-1 の重複除きをやり直すため、印を進める
                    c1.tok = c1.tok.wrapping_add(1);
                    if c1.tok == 0 {
                        c1.bin_mark.iter_mut().for_each(|v| *v = 0);
                        c1.row_mark.iter_mut().for_each(|v| *v = 0);
                        c1.tok = 1;
                    }
                }
                let tok = c1.tok;
                c1.n_collect += c1.ops.len() as u64;
                // 多ければ `c1_ops` 手を重複なしに抜き取る (部分的な Fisher–Yates)
                let k = c1.ops.len().min(c1_ops);
                if c1.ops.len() > c1_ops {
                    for t in 0..k {
                        let r = t + s.below(c1.ops.len() - t);
                        c1.ops.swap(t, r);
                    }
                }
                for t in 0..k {
                    let (j, v) = c1.ops[t];
                    // 0-1 列は 1 手で 1 回だけ (どの行から来ても反転の手は同じ)
                    if s.p.is_int[j] && s.lo[j] == 0.0 && s.up[j] == 1.0 {
                        if c1.bin_mark[j] == tok {
                            c1.n_dup += 1;
                            continue;
                        }
                        c1.bin_mark[j] = tok;
                    }
                    c1.n_eval += 1;
                    let d = v - s.x[j];
                    let sc = s.score(j, d);
                    let bt = s.breakthrough(j, d);
                    if better(&best, sc, bt, s.last[j]) {
                        best = Some((sc, bt, j, v, None, s.last[j]));
                    }
                }
            }
            for _ in 0..if cand1 { 0 } else { sample_rows.min(s.vset.len()) } {
                let kk = s.below(s.vset.len());
                let i = s.vset[kk];
                let len = s.row(i).len();
                let k = len.min(sample_cols);
                for t in 0..k {
                    let q = if len <= sample_cols { t } else { s.below(len) };
                    let (j, a) = s.row(i)[q];
                    let Some(v) = s.tight_value(i, j, a) else { continue };
                    let d = v - s.x[j];
                    if !s.tabu_ok(j, d, step) {
                        continue;
                    }
                    let sc = s.score(j, d);
                    let bt = s.breakthrough(j, d);
                    // `LSBOOST` の `b`: (スコア, breakthrough) が同じなら robust bonus の大きい方
                    let tie_rb = || robust_tie && best.as_ref().is_some_and(|b| b.0 == sc && b.1 == bt && b.4.is_none() && s.robust(j, d) > s.robust(b.2, b.3 - s.x[b.2]));
                    if better(&best, sc, bt, s.last[j]) || tie_rb() {
                        best = Some((sc, bt, j, v, None, s.last[j]));
                    }
                }
            }
            lap(&mut tm, &mut tmark, 2);
            // `LSBOOST` の `k`: 違反した強制の等式 Σ a x = c y で y = 1・左辺 < 0 (x が足りない) なら、y と 1 の x をまとめて 0 にする手を足す。
            // 1 列ずつでは、x を足すと別の行を破り、y を切るとこの行の違反が増えるので抜けにくい。見る行は BMS の違反行と同じ数
            let mut multi_sc: Option<f64> = None;
            if !force_y.is_empty() {
                for _ in 0..sample_rows.min(s.vset.len()) {
                    let kk = s.below(s.vset.len());
                    let i = s.vset[kk];
                    if i >= m || force_y[i] == usize::MAX {
                        continue;
                    }
                    let y = force_y[i];
                    if s.x[y] < 0.5 || s.act[i] >= 0.0 || !s.tabu_ok(y, -1.0, step) {
                        continue;
                    }
                    multi_try.clear();
                    multi_try.push((y, 0.0));
                    for &(j, a) in &p.rows[i] {
                        if a > 0.0 && s.x[j] > 0.5 {
                            multi_try.push((j, 0.0));
                        }
                    }
                    let sc = s.score_multi(&multi_try, buf);
                    if multi_sc.is_none_or(|b| sc > b) {
                        multi_sc = Some(sc);
                        std::mem::swap(&mut multi, &mut multi_try);
                    }
                }
            }
            lap(&mut tm, &mut tmark, 3);
            if let Some(sw) = swap.as_mut() {
                for _ in 0..swap_rows.min(s.vset.len()) {
                    let kk = s.below(s.vset.len());
                    let i = s.vset[kk];
                    if let Some((sc, bt, j, v, k, vk)) = sw.best_swap(s, i, swap_cols, swap_partners, step, buf) {
                        if better(&best, sc, bt, s.last[j]) {
                            best = Some((sc, bt, j, v, Some((k, vk)), s.last[j]));
                        }
                    }
                }
            }
            // `b`: 目的の全部の列の breakthrough move
            if lm2_b && s.obj_up.is_finite() && s.vpos[m] != usize::MAX {
                let len = s.obj_cols.len();
                for t in 0..len.min(bt_cols) {
                    let q = if len <= bt_cols { t } else { s.below(len) };
                    let (j, c) = s.obj_cols[q];
                    let Some(v) = s.tight_value(m, j, c) else { continue };
                    let d = v - s.x[j];
                    if !s.tabu_ok(j, d, step) {
                        continue;
                    }
                    let sc = s.score(j, d);
                    let bt = s.breakthrough(j, d);
                    if better(&best, sc, bt, s.last[j]) {
                        best = Some((sc, bt, j, v, None, s.last[j]));
                    }
                }
            }
            // 満たされた行からの tight move (`t`): 実行可能解を見つけた後、違反行からの手が正でなければ、満たされた行 (等式でない)
            // を乱数で選び、その行の余裕を使い切る所まで列を動かす手を足す (本家 explore_sat_mtm。両側の行は両方の端)
            if sat_mtm && res.best.is_some() && m > 0 && best.as_ref().is_none_or(|b| b.0 <= 0.0) {
                let mut got = 0;
                for _ in 0..4 * sat_rows {
                    if got >= sat_rows {
                        break;
                    }
                    let i = s.below(m);
                    if s.vpos[i] != usize::MAX || p.row_lo[i] == p.row_up[i] {
                        continue;
                    }
                    got += 1;
                    let len = s.row(i).len();
                    let k = len.min(sample_cols);
                    for t in 0..k {
                        let q = if len <= sample_cols { t } else { s.below(len) };
                        let (j, a) = s.row(i)[q];
                        for upper in [true, false] {
                            let Some(v) = s.sat_tight_value(i, j, a, upper) else { continue };
                            let d = v - s.x[j];
                            if !s.tabu_ok(j, d, step) {
                                continue;
                            }
                            let sc = s.score(j, d);
                            let bt = s.breakthrough(j, d);
                            if better(&best, sc, bt, s.last[j]) {
                                best = Some((sc, bt, j, v, None, s.last[j]));
                            }
                        }
                    }
                }
            }
            // 連鎖の手: 最良の 1 列の手が正でなければ
            if chain && best.as_ref().is_none_or(|b| b.0 <= 0.0) && !s.vset.is_empty() {
                let kk = s.below(s.vset.len());
                let i = s.vset[kk];
                chain_tries += 1;
                // `j` (手間の時計): 連鎖の手の探索の中でも手間の期限・門 (`over`) を見る (手間は [`chain_move`] が手数から足す)
                let abort = || {
                    if tk_end.is_some() && crate::ticks::over() {
                        return true;
                    }
                    past_end() || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped()
                };
                let tc = debug.then(Instant::now);
                let cm = s.chain_move(i, chain_depth, sample_cols, &set_of, &abort);
                if let Some(tc) = tc {
                    t_chain += tc.elapsed().as_secs_f64();
                    n_chain_ok += u64::from(cm.is_some());
                }
                let cm = cm.map(|t| t.1).or_else(|| {
                    let e = ej.as_mut().filter(|_| i < m || s.obj_up.is_finite())?;
                    let c0 = s.col_work.get();
                    e.host = c0 + s.lift_work;
                    let r = e.propose(s, i, sample_cols);
                    // 新しい手の列の分は `own` が数えている
                    s.col_work.set(c0);
                    r
                });
                if let Some(mv) = cm {
                    for &(k, v) in &mv {
                        s.apply(k, v, step);
                    }
                    res.pair_moves += 1;
                    res.chain_len += mv.len() as u64;
                    continue;
                }
            }
            // 組の手: 最良の 1 列の手が正でなければ、違反行の列の手が新たに破る行を戻す 2 本目の列を探す
            if pair && best.as_ref().is_none_or(|b| b.0 <= 0.0) && !s.vset.is_empty() {
                let kk = s.below(s.vset.len());
                let i = s.vset[kk];
                cand.clear();
                let len = s.row(i).len();
                for t in 0..len.min(sample_cols) {
                    let q = if len <= sample_cols { t } else { s.below(len) };
                    let (j, a) = s.row(i)[q];
                    if let Some(v) = s.tight_value(i, j, a) {
                        cand.push((j, v));
                    }
                }
                for &(j, v) in cand.iter().take(pair_cols) {
                    let d = v - s.x[j];
                    // j を動かして新たに破れる行 (目的の行は除く) を 1 本選ぶ
                    let mut broken: Option<(usize, f64)> = None;
                    for &(r, b) in &p.cols[j] {
                        if r != i && s.viol_at(r, s.act[r] + b * d) > s.viol_at(r, s.act[r]) + 1e-12 {
                            broken = Some((r, b));
                            break;
                        }
                    }
                    let Some((r, b)) = broken else { continue };
                    let (l, u) = s.bounds(r);
                    let na = s.act[r] + b * d;
                    let target = if na > u { u } else { l };
                    for &(k, c) in p.rows[r].iter() {
                        if k == j || s.lo[k] == s.up[k] {
                            continue;
                        }
                        let mut e = (target - na) / c;
                        if p.is_int[k] {
                            e = if e > 0.0 { (e - 1e-9).ceil() } else { (e + 1e-9).floor() };
                        }
                        let vk = (s.x[k] + e).clamp(s.lo[k], s.up[k]);
                        let e = vk - s.x[k];
                        if e.abs() < 1e-12 || !s.tabu_ok(k, e, step) {
                            continue;
                        }
                        let sc = s.score2(j, d, k, e, buf);
                        if best.as_ref().is_none_or(|bb| sc > bb.0) {
                            best = Some((sc, false, j, v, Some((k, vk)), 0));
                        }
                    }
                }
            }
            lap(&mut tm, &mut tmark, 4);
            if let Some(msc) = multi_sc {
                if msc > 0.0 && best.as_ref().is_none_or(|b| msc > b.0) {
                    for &(k, v) in &multi {
                        s.apply(k, v, step);
                    }
                    res.pair_moves += 1;
                    continue;
                }
            }
            match best {
                Some((sc, _, j, v, second, _)) if sc > 0.0 => {
                    s.apply(j, v, step);
                    if let Some((k, vk)) = second {
                        s.apply(k, vk, step);
                        res.pair_moves += 1;
                    }
                }
                _ => {
                    // 正の手がない: 重みを更新して、違反行 1 本の手の最良を動かす (random walk)
                    if s.uniform() < sp {
                        for r in 0..=m {
                            if s.vpos[r] == usize::MAX && s.w[r] > 1.0 {
                                s.w[r] -= 1.0;
                            }
                        }
                    } else {
                        let only_obj = s.vset.len() == 1 && s.vpos[m] != usize::MAX;
                        for q in 0..s.vset.len() {
                            let r = s.vset[q];
                            if (lm2_w || obj_w_upstream) && r == m && !only_obj {
                                continue;
                            }
                            s.w[r] += 1.0;
                            // `LSBOOST` の `d` (DDFW の寄付): 足した分を、同じ列でつながる満たされた行で重みの最も大きい 1 本 (重み > 1) から引く。
                            // 列は違反行の非零から乱数で 1 つ選ぶ
                            if ddfw && r < m && !p.rows[r].is_empty() {
                                let j = p.rows[r][s.below(p.rows[r].len())].0;
                                let mut donor: Option<usize> = None;
                                for &(t, _) in &p.cols[j] {
                                    if t != r && s.vpos[t] == usize::MAX && s.w[t] > 1.0 && donor.is_none_or(|d| s.w[t] > s.w[d]) {
                                        donor = Some(t);
                                    }
                                }
                                if let Some(t) = donor {
                                    s.w[t] -= 1.0;
                                }
                            }
                        }
                    }
                    if s.vset.is_empty() {
                        continue;
                    }
                    let kk = s.below(s.vset.len());
                let i = s.vset[kk];
                    let mut bw: Option<(f64, usize, f64, u64)> = None;
                    let len = s.row(i).len();
                    for t in 0..len.min(sample_cols) {
                        let q = if len <= sample_cols { t } else { s.below(len) };
                        let (j, a) = s.row(i)[q];
                        let Some(v) = s.tight_value(i, j, a) else { continue };
                        let sc = s.score(j, v - s.x[j]);
                        if bw.is_none_or(|b| sc > b.0 || (age_tie && sc == b.0 && s.last[j] < b.3)) {
                            bw = Some((sc, j, v, s.last[j]));
                        }
                    }
                    if let Some((_, j, v, _)) = bw {
                        s.apply(j, v, step);
                    }
                }
            }
            if step % 100_000 == 0 {
                // 左辺の誤差をためないよう数え直す
                s.reset();
            }
        }
        if debug && env_str!("ENOMOTO_MIP_CHAIN_CHECK").is_some() {
            eprintln!("MIP:   [localmip] chain check: same {} differ {}", CHAIN_SAME.with(|c| c.get()), CHAIN_DIFF.with(|c| c.get()));
        }
        if debug {
            eprintln!("MIP:   [localmip] time by part (s): head {:.2} bms {:.2} k {:.2} swap+rest {:.2} apply/weights {:.2} (chain {t_chain:.2}, chain tries {chain_tries} ok {n_chain_ok})", tm[0], tm[1], tm[2], tm[3], tm[4]);
        }
        res.steps = step;
        if let Some(c) = clp.as_ref() {
            c.report();
        }
        (*best_obj_r, *since_r, *round_r, *restarts_r, *step_r, *tries_r, *done_r) = (best_obj, since_improve, round_best, restarts, step, chain_tries, done);
        if debug && cand1 {
            eprintln!("MIP:   [localmip] cand1: {step} steps, collected {} evaluated {} binary duplicates skipped {} ({:.2}s)", c1.n_collect, c1.n_eval, c1.n_dup, t0.elapsed().as_secs_f64());
        }
        if let (true, Some(sw)) = (debug, swap.as_ref()) {
            eprintln!("MIP:   [localmip] swap: {step} steps, pairs evaluated {}, pair moves {}", sw.n_eval, res.pair_moves);
        }
        if debug {
            eprintln!("MIP:   [localmip] least-violation rows by kind: {least_kinds}");
        }
        if debug && done {
            eprintln!(
                "MIP:   [localmip] {step} steps, {restarts} restarts, least violated rows {}, pair/chain moves {} (chain tries {chain_tries}, columns {}), found {} (first {:?}), {:.2}s",
                res.least_viol,
                res.pair_moves,
                res.chain_len,
                res.best.as_ref().map(|x| p.objective(x)).map_or("none".to_string(), |z| format!("{z:.6e}")),
                res.first_time,
                t0.elapsed().as_secs_f64()
            );
        }
    }
}

/// [`local_mip`] で、連鎖の手を使うかを `chain` で決めるもの。
#[allow(clippy::too_many_arguments)]
pub(super) fn local_mip_opts(p: &MipProblem, lo: &[f64], up: &[f64], time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>, on_sol: &dyn Fn(&[f64]), chain: bool) -> LocalMipResult {
    let t_end = Instant::now() + crate::cancel::secs(time_cap);
    let Some(mut lm) = LocalMip::new(p, lo, up, seed, chain) else {
        return LocalMipResult { best: None, least_viol: usize::MAX, viol_step: 0, first_time: None, steps: 0, pair_moves: 0, chain_len: 0 };
    };
    lm.run(t_end, stop, on_sol);
    lm.res
}

/// 集合分割の行 (0-1 列の和 = 1) を使った境界の締め (`ENOMOTO_MIP_FJ_SP_BOUNDS`、試作): 0-1 列が全部 1 本の集合分割 (か ≤ 1 の
/// 集合パッキング) の行に入っている行では、0-1 の部分の値は「どれか 1 本の係数」(か 0) しか取らないので、残りの 0-1 でない
/// 列が 1 本ならその境界を締める (30n20b8 の `sum_t t y_t - s = 0` で、t = 79〜81 の y が 0 に固定なら s >= 82)。
/// そのあと短い行 (10 列以下) の活動度で伝播する。締めた列の数を返す (矛盾したら何も変えず 0)。
pub(super) fn sp_implied_bounds(p: &mut MipProblem) -> usize {
    let (n, m) = (p.n, p.m);
    let free_bin = |p: &MipProblem, j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    // 集合の行と、0-1 列ごとの集合の行の一覧
    let mut set_of: Vec<Vec<u32>> = vec![Vec::new(); n];
    let mut set_info: Vec<(bool, usize)> = Vec::new(); // (分割か, 自由な列の数)
    for i in 0..m {
        if p.row_up[i] != 1.0 || !(p.row_lo[i] == 1.0 || p.row_lo[i] <= 0.0) {
            continue;
        }
        let ok = p.rows[i].iter().all(|&(j, a)| a == 1.0 && (free_bin(p, j) || (p.col_lo[j] == 0.0 && p.col_up[j] == 0.0)));
        if !ok {
            continue;
        }
        let k = set_info.len() as u32;
        let nf = p.rows[i].iter().filter(|&&(j, _)| free_bin(p, j)).count();
        set_info.push((p.row_lo[i] == 1.0, nf));
        for &(j, _) in &p.rows[i] {
            if free_bin(p, j) {
                set_of[j].push(k);
            }
        }
    }
    if set_info.is_empty() {
        return 0;
    }
    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
    let tighten = |lo: &mut [f64], up: &mut [f64], j: usize, l: f64, u: f64, is_int: bool| -> bool {
        let (l, u) = if is_int { ((l - 1e-6).ceil(), (u + 1e-6).floor()) } else { (l, u) };
        let mut ch = false;
        if l > lo[j] + 1e-9 {
            lo[j] = l;
            ch = true;
        }
        if u < up[j] - 1e-9 {
            up[j] = u;
            ch = true;
        }
        ch
    };
    for i in 0..m {
        let mut bins: Vec<(usize, f64)> = Vec::new();
        let mut other: Option<(usize, f64)> = None;
        let mut n_other = 0;
        let mut c = 0.0;
        for &(j, a) in &p.rows[i] {
            if p.col_lo[j] == p.col_up[j] {
                c += a * p.col_lo[j];
            } else if free_bin(p, j) {
                bins.push((j, a));
            } else {
                n_other += 1;
                other = Some((j, a));
            }
        }
        if n_other != 1 || bins.len() < 2 {
            continue;
        }
        // 0-1 列を全部含む集合の行
        let cand = &set_of[bins[0].0];
        let Some(&s) = cand.iter().find(|&&s| bins.iter().all(|&(j, _)| set_of[j].contains(&s))) else { continue };
        let (part, nf) = set_info[s as usize];
        let mut mn = bins.iter().map(|t| t.1).fold(f64::INFINITY, f64::min);
        let mut mx = bins.iter().map(|t| t.1).fold(f64::NEG_INFINITY, f64::max);
        if !part || nf > bins.len() {
            mn = mn.min(0.0);
            mx = mx.max(0.0);
        }
        let (j, a) = other.unwrap();
        // row_lo <= c + bin + a x_j <= row_up
        let (rl, ru) = (p.row_lo[i] - c, p.row_up[i] - c);
        let (sl, su) = (rl - mx, ru - mn); // a x_j の範囲
        let (l, u) = if a > 0.0 { (sl / a, su / a) } else { (su / a, sl / a) };
        tighten(&mut lo, &mut up, j, l, u, p.is_int[j]);
    }
    // 短い行の活動度で伝播
    for _ in 0..20 {
        let mut ch = false;
        for i in 0..m {
            let r = &p.rows[i];
            if r.len() > 10 {
                continue;
            }
            for &(j, a) in r {
                let (mut mn, mut mx) = (0.0, 0.0);
                for &(k, b) in r {
                    if k == j {
                        continue;
                    }
                    let (x1, x2) = if b > 0.0 { (b * lo[k], b * up[k]) } else { (b * up[k], b * lo[k]) };
                    mn += x1;
                    mx += x2;
                }
                let (sl, su) = (p.row_lo[i] - mx, p.row_up[i] - mn);
                let (l, u) = if a > 0.0 { (sl / a, su / a) } else { (su / a, sl / a) };
                let (l, u) = (if l.is_nan() { f64::NEG_INFINITY } else { l }, if u.is_nan() { f64::INFINITY } else { u });
                if tighten(&mut lo, &mut up, j, l, u, p.is_int[j]) {
                    ch = true;
                }
            }
        }
        if !ch {
            break;
        }
    }
    if (0..n).any(|j| lo[j] > up[j] + 1e-9) {
        return 0;
    }
    let k = (0..n).filter(|&j| lo[j] != p.col_lo[j] || up[j] != p.col_up[j]).count();
    p.col_lo = lo;
    p.col_up = up;
    k
}

/// 連鎖の手を作るのに要る探索の状態 (Local-MIP と FJ で共有する)。行の番号は問題の行 (`0..m`)、Local-MIP では `m` が目的の行。
pub(super) trait ChainView {
    fn prob(&self) -> &MipProblem;
    fn x(&self, j: usize) -> f64;
    fn lo(&self, j: usize) -> f64;
    fn up(&self, j: usize) -> f64;
    /// 行の左辺
    fn act(&self, r: usize) -> f64;
    fn weight(&self, r: usize) -> f64;
    /// 左辺が `a` のときの行 `r` の違反量
    fn viol_at(&self, r: usize, a: f64) -> f64;
    /// 列 `j` の (行, 係数)
    fn for_col(&self, j: usize, f: &mut dyn FnMut(usize, f64));
    fn row(&self, r: usize) -> &[(usize, f64)];
    /// 違反行 `i` の列 `j` (係数 `a`) をその行をちょうど満たす値へ動かす値
    fn tight_value(&self, i: usize, j: usize, a: f64) -> Option<f64>;
    fn below(&mut self, k: usize) -> usize;
    /// スコアを違反量の重み付きの減りで数えるか (FJ)。偽なら向き (良くなれば +重み、悪くなれば -重み) で数える (Local-MIP)
    fn magnitude(&self) -> bool;
    /// 行 `r` の左辺の変化 `d` に対するスコアへの寄与を自分で数えるなら Some (Local-MIP の 2 段のスコア、`ENOMOTO_MIP_LMIP3` の `s`)
    fn contrib(&self, _r: usize, _d: f64) -> Option<f64> {
        None
    }
}

thread_local! {
    /// 連鎖の手の手間 (`effort`) を手間の単位 ([`crate::ticks`]) に数えるか ([`count_chain_guard`])。`ENOMOTO_MIP_TICKS` の `j` (手間の時計) でなくても
    /// 手間の上限で止める呼び出し側 (前処理・根の後の早めの探索の 1 スレッド、`ENOMOTO_MIP_TICKS` の `f`) が真にする
    static COUNT_CHAIN: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`COUNT_CHAIN`] を真にし、戻り値を落とすと元に戻す。数えなかった版では Local-MIP の手間が連鎖の手の分だけ抜け、実時間の 1/8 程度にしか
/// ならない問題があった (neos859080: 46 秒を 5.5 秒と数え、上限 6 秒の早めの探索が 46 秒回った。analysis/hang_20261117/README.md)
pub(crate) fn count_chain_guard() -> impl Drop {
    struct G(bool);
    impl Drop for G {
        fn drop(&mut self) {
            COUNT_CHAIN.with(|c| c.set(self.0));
        }
    }
    G(COUNT_CHAIN.with(|c| c.replace(true)))
}

/// 連鎖の手 (`ENOMOTO_MIP_FJ_CHAIN`・FJ のスレッドの Local-MIP、試作。Local-MIP の別スレッドで使う試作 `ENOMOTO_MIP_LOCALMIP_CHAIN` は 2026-11-18 に削除): 違反行 `i` の tight move から始め、その手で新たに
/// 悪くなった行 (等式を先に、同じなら重みの大きい方) を元に戻す手 (その行の 1 列の tight move か、その行の 1 の 0-1 列を
/// 集合分割の行の中の 0 の列と入れ替える 2 列の手) を次々に足す (ejection chain)。途中でスコアの合計が最良だった所までの
/// 手を返す (正のときだけ)。`set_of` は 0-1 列ごとの集合分割 (パッキング) の行。3 つ目は評価で触った非零の数 (手間)。
/// 30n20b8 では 1 列ずつの探索が抜けられない「0-1 の時刻の選択と時刻の整数列を結ぶ等式 + precedence」の鎖をこれで直せる
///
/// `abort` は手の評価 32 回ごと (と深さごと) に見て、真なら手を返さずに止める (時間の上限・止めの合図)。列が多くの行に出る問題
/// (sorrell3: 前処理のクリーク行の拡張で非零が 700 万増え、0-1 列 1024 本がそれぞれ数千行に出る) では、入れ替えの候補の評価だけで
/// 1 回の連鎖に数秒かかり、呼び出し側が 16 手ごとに時間を見るのでは時間の上限を 50 秒以上超えた (analysis/cand_default_20261031.md)
pub(super) fn chain_move<V: ChainView + ?Sized>(v: &mut V, i: usize, max_depth: usize, max_cand: usize, set_of: &SetRows, abort: &dyn Fn() -> bool) -> Option<(f64, Vec<(usize, f64)>, u64)> {
    // `ENOMOTO_MIP_CHAIN_FAST` (既定で使う。`=0`・`off` で今までの HashMap の形に戻す): [`chain_move_fast`] を使う。
    // 同じ手を返すことを確かめた上での速さの直し (analysis/lsboost_20261202 の 9・10 節)
    if env_def!("ENOMOTO_MIP_CHAIN_FAST", "1").is_some() {
        return chain_move_fast(v, i, max_depth, max_cand, set_of, abort);
    }
    chain_move_hash(v, i, max_depth, max_cand, set_of, abort)
}

/// [`chain_move`] の今までの形 (行・列の記録を `HashMap` で持つ)
pub(super) fn chain_move_hash<V: ChainView + ?Sized>(v: &mut V, i: usize, max_depth: usize, max_cand: usize, set_of: &SetRows, abort: &dyn Fn() -> bool) -> Option<(f64, Vec<(usize, f64)>, u64)> {
    use crate::fixhash::HashMap;
    let m = v.prob().m;
    let mag = v.magnitude();
    let mut effort = 0u64;
    // 手の評価の回数 (`abort` を見る間隔に使う)
    let mut evals = 0u32;
    let use_abort = env_str!("ENOMOTO_MIP_NO_CHAIN_ABORT").is_none();
    // 試作 `ENOMOTO_MIP_TICKS` の `j` (手間の時計): 打ち切りを見るたびに、その間の手数 (`effort`) × `ENOMOTO_T_MIP_CHAIN_EFFORT_TICKS` (4) を
    // ヒューリスティクスの手間に足す (連鎖の手の探索は他に手間を数えない)
    // [`crate::ticks::tickfill`] の `c`: どの道でも数える
    let vc = crate::ticks::vclock() || COUNT_CHAIN.with(|c| c.get()) || crate::ticks::tickfill('c');
    let effort_seen = std::cell::Cell::new(0u64);
    let chain_k = tunable!("ENOMOTO_T_MIP_CHAIN_EFFORT_TICKS", 4u64, u64);
    let aborted = |evals: &mut u32, effort: u64| {
        *evals += 1;
        if use_abort && *evals % 32 == 0 {
            if vc {
                crate::ticks::add(crate::ticks::HEUR, chain_k * effort.saturating_sub(effort_seen.replace(effort)));
            }
            return abort();
        }
        false
    };
    let mut newv: HashMap<usize, f64> = HashMap::default();
    let mut dl: HashMap<usize, f64> = HashMap::default();
    let mut moves: Vec<(usize, f64)> = Vec::new();
    // 行 r の、左辺の変化 d に対するスコアへの寄与
    let contrib = |v: &V, r: usize, d: f64| -> f64 {
        if let Some(c) = v.contrib(r, d) {
            return c;
        }
        let before = v.viol_at(r, v.act(r));
        let after = v.viol_at(r, v.act(r) + d);
        if mag {
            v.weight(r) * (before - after)
        } else if after < before - 1e-12 {
            v.weight(r)
        } else if after > before + 1e-12 {
            -v.weight(r)
        } else {
            0.0
        }
    };
    // 手 ks を今の連鎖に足したときのスコアの変化
    // `gain` の作業域 (`ENOMOTO_MIP_DETHASH` のとき): 行ごとの左辺の変化 (密な配列)・触れたか・触れた行の一覧。評価のたびに `HashMap` に集めて
    // `Vec` に写し、組 (行, 変化) を並べ替えていた形 (HOTSPOT 2026-12-11、analysis/hotspot_20261211/README.md の候補 3: 30n20b8 で時間の 11%) を、
    // 同じ値・同じ順で足す形にした (変化は手の順・列の項の順に 0.0 から足し、行の番号の順に評価する)
    let scratch: std::cell::RefCell<(Vec<f64>, Vec<bool>, Vec<usize>)> = std::cell::RefCell::new((Vec::new(), Vec::new(), Vec::new()));
    let gain = |v: &V, dl: &HashMap<usize, f64>, newv: &HashMap<usize, f64>, ks: &[(usize, f64)], effort: &mut u64| -> f64 {
        let mut g = 0.0;
        // 試作 `ENOMOTO_MIP_DETHASH`: 和の順 (浮動小数の丸め) が `HashMap` の走査順で変わらないよう、行の番号の順に足す
        if super::dethash() {
            let mut sc = scratch.borrow_mut();
            let (acc, seen, touched) = &mut *sc;
            for &(k, val) in ks {
                let d = val - newv.get(&k).copied().unwrap_or(v.x(k));
                v.for_col(k, &mut |r, b| {
                    if r >= acc.len() {
                        acc.resize(r + 1, 0.0);
                        seen.resize(r + 1, false);
                    }
                    if !seen[r] {
                        seen[r] = true;
                        acc[r] = 0.0;
                        touched.push(r);
                    }
                    acc[r] += b * d;
                });
            }
            *effort += touched.len() as u64;
            touched.sort_unstable();
            for &r in touched.iter() {
                let dd = acc[r];
                seen[r] = false;
                let d0 = dl.get(&r).copied().unwrap_or(0.0);
                g += contrib(v, r, d0 + dd) - contrib(v, r, d0);
            }
            touched.clear();
            return g;
        }
        let mut loc: HashMap<usize, f64> = HashMap::default();
        for &(k, val) in ks {
            let d = val - newv.get(&k).copied().unwrap_or(v.x(k));
            v.for_col(k, &mut |r, b| *loc.entry(r).or_insert(0.0) += b * d);
        }
        *effort += loc.len() as u64;
        for (&r, &dd) in &loc {
            let d0 = dl.get(&r).copied().unwrap_or(0.0);
            g += contrib(v, r, d0 + dd) - contrib(v, r, d0);
        }
        g
    };
    let push = |v: &V, dl: &mut HashMap<usize, f64>, newv: &mut HashMap<usize, f64>, moves: &mut Vec<(usize, f64)>, k: usize, val: f64| {
        let d = val - newv.get(&k).copied().unwrap_or(v.x(k));
        v.for_col(k, &mut |r, b| *dl.entry(r).or_insert(0.0) += b * d);
        newv.insert(k, val);
        moves.push((k, val));
    };
    if use_abort && abort() {
        return None;
    }
    // 始めの手: 行 i の tight move の最良
    let mut first: Option<(f64, usize, f64)> = None;
    let len = v.row(i).len();
    for t in 0..len.min(max_cand) {
        let q = if len <= max_cand { t } else { v.below(len) };
        let (j, a) = v.row(i)[q];
        if let Some(val) = v.tight_value(i, j, a) {
            let g = gain(v, &dl, &newv, &[(j, val)], &mut effort);
            if first.is_none_or(|f| g > f.0) {
                first = Some((g, j, val));
            }
            if aborted(&mut evals, effort) {
                return None;
            }
        }
    }
    let (mut score, j0, v0) = first?;
    push(v, &mut dl, &mut newv, &mut moves, j0, v0);
    let mut best = (score, moves.len());
    let mut tried_rows: Vec<usize> = Vec::new();
    for _ in 0..max_depth {
        if use_abort && abort() {
            return None;
        }
        let p = v.prob();
        // 新たに悪くなった行
        let mut pick: Option<(bool, f64, usize, f64)> = None;
        for (&r, &d) in &dl {
            if r >= m || tried_rows.contains(&r) {
                continue;
            }
            if v.viol_at(r, v.act(r) + d) > v.viol_at(r, v.act(r)) + 1e-12 {
                let eq = p.row_lo[r] == p.row_up[r];
                let key = (eq, v.weight(r));
                if pick.is_none_or(|pk| key > (pk.0, pk.1) || (key == (pk.0, pk.1) && r < pk.2)) {
                    pick = Some((eq, v.weight(r), r, d));
                }
            }
        }
        let Some((_, _, r, d)) = pick else { break };
        tried_rows.push(r);
        let na = v.act(r) + d;
        let (need_lo, need_up) = (p.row_lo[r] - na, p.row_up[r] - na); // 左辺の変化の範囲
        let mut cands: Vec<Vec<(usize, f64)>> = Vec::new();
        let rlen = p.rows[r].len();
        for t in 0..rlen.min(max_cand) {
            let q = if rlen <= max_cand { t } else { v.below(rlen) };
            let p = v.prob();
            let (k, c) = p.rows[r][q];
            if newv.contains_key(&k) || v.lo(k) == v.up(k) {
                continue;
            }
            let xk = v.x(k);
            // 1 列の tight move
            let target = if need_lo > 0.0 { need_lo } else { need_up };
            let mut e = target / c;
            if p.is_int[k] {
                e = if e > 0.0 { (e - 1e-9).ceil() } else { (e + 1e-9).floor() };
            }
            let vk = (xk + e).clamp(v.lo(k), v.up(k));
            if (vk - xk).abs() > 1e-12 {
                cands.push(vec![(k, vk)]);
            }
            // 入れ替え: k が 1 の 0-1 列なら、同じ集合分割の行の 0 の列 k2 を 1 にして、行 r の変化が範囲に入るもの
            if xk == 1.0 {
                for &sr in &set_of[k] {
                    for &(k2, _) in &p.rows[sr as usize] {
                        if k2 == k || v.x(k2) != 0.0 || v.up(k2) < 1.0 || newv.contains_key(&k2) {
                            continue;
                        }
                        let c2 = p.rows[r].binary_search_by_key(&k2, |t| t.0).map(|ix| p.rows[r][ix].1).unwrap_or(0.0);
                        let ch = c2 - c;
                        if ch >= need_lo - 1e-9 && ch <= need_up + 1e-9 {
                            cands.push(vec![(k, 0.0), (k2, 1.0)]);
                        }
                    }
                }
            }
        }
        if cands.is_empty() {
            break;
        }
        let mut bc: Option<(f64, usize)> = None;
        for (ci, c) in cands.iter().enumerate() {
            let g = gain(v, &dl, &newv, c, &mut effort);
            if bc.is_none_or(|b| g > b.0) {
                bc = Some((g, ci));
            }
            if aborted(&mut evals, effort) {
                return None;
            }
        }
        let (g, ci) = bc.unwrap();
        for &(k, val) in &cands[ci] {
            push(v, &mut dl, &mut newv, &mut moves, k, val);
        }
        score += g;
        if score > best.0 {
            best = (score, moves.len());
        }
    }
    moves.truncate(best.1);
    (best.0 > 1e-12).then_some((best.0, moves, effort))
}

/// [`chain_move_fast`] の作業場 (スレッドごとに持ち回り、問題の大きさまで伸ばす)。印 (`*_mark`) が今の呼び出しの番号 (`stamp`) と
/// 等しい所だけが有効で、呼び出しのたびに配列を空にしない
#[derive(Default)]
struct ChainScratch {
    stamp: u32,
    /// 連鎖の今までの手による行の左辺の変化 (`dl`)、触った行の表
    dl: Vec<f64>,
    dl_mark: Vec<u32>,
    dl_rows: Vec<usize>,
    /// 今の連鎖で直そうとした行の印 (前は行の表を頭から探していて、触った行の数 × 連鎖の深さになっていた。analysis/waste2_20261226)
    tried_mark: Vec<u32>,
    /// 連鎖の中の列の新しい値 (`newv`)
    nv: Vec<f64>,
    nv_mark: Vec<u32>,
    /// 1 つの候補の評価 (`gain`) の行の変化。印は評価ごとの番号 (`loc_stamp`)
    loc: Vec<f64>,
    loc_mark: Vec<u32>,
    loc_rows: Vec<usize>,
    loc_stamp: u32,
    /// 行ごとの「今の連鎖での寄与」contrib(r, dl[r]) の覚え。印は連鎖が伸びるたびに変わる番号 (`cb_stamp`)
    cb: Vec<f64>,
    cb_mark: Vec<u32>,
    cb_stamp: u32,
    /// 直前の評価の 1 つ目の列 (列, 値) とその列の (行, 左辺の変化) を for_col の順に覚えたもの (`cb_stamp` の間だけ有効)
    pre: Option<(usize, f64, u32)>,
    pre_rows: Vec<(usize, f64)>,
    /// 候補の手を平らに並べたもの (候補 c は `cand[cand_at[c]..cand_at[c + 1]]`)
    cand: Vec<(usize, f64)>,
    cand_at: Vec<usize>,
}

impl ChainScratch {
    fn prepare(&mut self, rows: usize, cols: usize) {
        if self.dl.len() < rows {
            self.dl.resize(rows, 0.0);
            self.dl_mark.resize(rows, 0);
            self.tried_mark.resize(rows, 0);
            self.loc.resize(rows, 0.0);
            self.loc_mark.resize(rows, 0);
            self.cb.resize(rows, 0.0);
            self.cb_mark.resize(rows, 0);
        }
        if self.nv.len() < cols {
            self.nv.resize(cols, 0.0);
            self.nv_mark.resize(cols, 0);
        }
        self.stamp = self.stamp.wrapping_add(1);
        if self.stamp == 0 {
            self.dl_mark.iter_mut().for_each(|t| *t = 0);
            self.tried_mark.iter_mut().for_each(|t| *t = 0);
            self.nv_mark.iter_mut().for_each(|t| *t = 0);
            self.stamp = 1;
        }
        self.dl_rows.clear();
        self.bump_cb();
    }
    /// 連鎖が伸びた (dl・nv が変わった): 寄与の覚えと 1 つ目の列の覚えを捨てる
    fn bump_cb(&mut self) {
        self.cb_stamp = self.cb_stamp.wrapping_add(1);
        if self.cb_stamp == 0 {
            self.cb_mark.iter_mut().for_each(|t| *t = 0);
            self.cb_stamp = 1;
        }
        self.pre = None;
    }
    #[inline]
    fn dl_get(&self, r: usize) -> f64 {
        if self.dl_mark[r] == self.stamp { self.dl[r] } else { 0.0 }
    }
    #[inline]
    fn in_chain(&self, k: usize) -> bool {
        self.nv_mark[k] == self.stamp
    }
}

thread_local! {
    static CHAIN_DIFF: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    static CHAIN_SAME: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    static CHAIN_SCRATCH: std::cell::RefCell<ChainScratch> = std::cell::RefCell::new(ChainScratch::default());
}

/// 連鎖の手の既定の形 (`ENOMOTO_MIP_CHAIN_FAST`、2026-12-02 に試作 `ENOMOTO_MIP_LSBOOST` の `h` から既定に): [`chain_move_hash`] と同じ探索 (同じ候補を同じ順に評価し、同じ手を返す。乱数の引き方も同じ) を、
/// `HashMap` の代わりに印付きの密な配列と触った行の表で行う。評価の和は行の番号の順に足す (既定の `ENOMOTO_MIP_DETHASH` と同じ)。
/// 悪くなった行の選び方は同点を行の番号で崩すので、行を見る順によらない
pub(super) fn chain_move_fast<V: ChainView + ?Sized>(v: &mut V, i: usize, max_depth: usize, max_cand: usize, set_of: &SetRows, abort: &dyn Fn() -> bool) -> Option<(f64, Vec<(usize, f64)>, u64)> {
    let m = v.prob().m;
    let n = v.prob().n;
    let mag = v.magnitude();
    let mut effort = 0u64;
    let mut evals = 0u32;
    let use_abort = env_str!("ENOMOTO_MIP_NO_CHAIN_ABORT").is_none();
    // [`crate::ticks::tickfill`] の `c`: どの道でも数える
    let vc = crate::ticks::vclock() || COUNT_CHAIN.with(|c| c.get()) || crate::ticks::tickfill('c');
    let effort_seen = std::cell::Cell::new(0u64);
    let chain_k = tunable!("ENOMOTO_T_MIP_CHAIN_EFFORT_TICKS", 4u64, u64);
    let aborted = |evals: &mut u32, effort: u64| {
        *evals += 1;
        if use_abort && *evals % 32 == 0 {
            if vc {
                crate::ticks::add(crate::ticks::HEUR, chain_k * effort.saturating_sub(effort_seen.replace(effort)));
            }
            return abort();
        }
        false
    };
    let contrib = |v: &V, r: usize, d: f64| -> f64 {
        if let Some(c) = v.contrib(r, d) {
            return c;
        }
        let before = v.viol_at(r, v.act(r));
        let after = v.viol_at(r, v.act(r) + d);
        if mag {
            v.weight(r) * (before - after)
        } else if after < before - 1e-12 {
            v.weight(r)
        } else if after > before + 1e-12 {
            -v.weight(r)
        } else {
            0.0
        }
    };
    // 手 ks (作業場の候補の範囲 a..b、または 1 列) を今の連鎖に足したときのスコアの変化
    let gain = |v: &V, sc: &mut ChainScratch, ks: &[(usize, f64)], effort: &mut u64| -> f64 {
        sc.loc_stamp = sc.loc_stamp.wrapping_add(1);
        if sc.loc_stamp == 0 {
            sc.loc_mark.iter_mut().for_each(|t| *t = 0);
            sc.loc_stamp = 1;
        }
        let ls = sc.loc_stamp;
        sc.loc_rows.clear();
        for (t, &(k, val)) in ks.iter().enumerate() {
            let cur = if sc.in_chain(k) { sc.nv[k] } else { v.x(k) };
            let d = val - cur;
            // 1 つ目の列が直前の評価と同じなら、その列の (行, 変化) の覚えを同じ順に足す (入れ替えの候補は 1 つ目の列が続けて同じ)
            if t == 0 && sc.pre == Some((k, val, sc.cb_stamp)) {
                for q in 0..sc.pre_rows.len() {
                    let (r, bd) = sc.pre_rows[q];
                    if sc.loc_mark[r] != ls {
                        sc.loc_mark[r] = ls;
                        sc.loc[r] = 0.0;
                        sc.loc_rows.push(r);
                    }
                    sc.loc[r] += bd;
                }
                continue;
            }
            let first = t == 0;
            if first {
                sc.pre_rows.clear();
            }
            let (loc, mark, rows, pre) = (&mut sc.loc, &mut sc.loc_mark, &mut sc.loc_rows, &mut sc.pre_rows);
            v.for_col(k, &mut |r, b| {
                if mark[r] != ls {
                    mark[r] = ls;
                    loc[r] = 0.0;
                    rows.push(r);
                }
                let bd = b * d;
                loc[r] += bd;
                if first {
                    pre.push((r, bd));
                }
            });
            if first {
                sc.pre = Some((k, val, sc.cb_stamp));
            }
        }
        *effort += sc.loc_rows.len() as u64;
        sc.loc_rows.sort_unstable();
        let mut g = 0.0;
        let cs = sc.cb_stamp;
        for q in 0..sc.loc_rows.len() {
            let r = sc.loc_rows[q];
            let d0 = sc.dl_get(r);
            // contrib(r, d0) は連鎖が伸びるまで変わらないので覚える
            let base = if sc.cb_mark[r] == cs {
                sc.cb[r]
            } else {
                let c0 = contrib(v, r, d0);
                sc.cb[r] = c0;
                sc.cb_mark[r] = cs;
                c0
            };
            g += contrib(v, r, d0 + sc.loc[r]) - base;
        }
        g
    };
    let push = |v: &V, sc: &mut ChainScratch, moves: &mut Vec<(usize, f64)>, k: usize, val: f64| {
        let cur = if sc.in_chain(k) { sc.nv[k] } else { v.x(k) };
        let d = val - cur;
        let st = sc.stamp;
        let (dl, mark, rows) = (&mut sc.dl, &mut sc.dl_mark, &mut sc.dl_rows);
        v.for_col(k, &mut |r, b| {
            if mark[r] != st {
                mark[r] = st;
                dl[r] = 0.0;
                rows.push(r);
            }
            dl[r] += b * d;
        });
        sc.nv[k] = val;
        sc.nv_mark[k] = st;
        sc.bump_cb();
        moves.push((k, val));
    };
    if use_abort && abort() {
        return None;
    }
    CHAIN_SCRATCH.with(|cell| {
        let mut guard = cell.borrow_mut();
        let sc = &mut *guard;
        sc.prepare(m + 1, n);
        let mut moves: Vec<(usize, f64)> = Vec::new();
        let mut first: Option<(f64, usize, f64)> = None;
        let len = v.row(i).len();
        for t in 0..len.min(max_cand) {
            let q = if len <= max_cand { t } else { v.below(len) };
            let (j, a) = v.row(i)[q];
            if let Some(val) = v.tight_value(i, j, a) {
                let g = gain(v, sc, &[(j, val)], &mut effort);
                if first.is_none_or(|f| g > f.0) {
                    first = Some((g, j, val));
                }
                if aborted(&mut evals, effort) {
                    return None;
                }
            }
        }
        let (mut score, j0, v0) = first?;
        push(v, sc, &mut moves, j0, v0);
        let mut best = (score, moves.len());
        for _ in 0..max_depth {
            if use_abort && abort() {
                return None;
            }
            let p = v.prob();
            let mut pick: Option<(bool, f64, usize, f64)> = None;
            for q in 0..sc.dl_rows.len() {
                let r = sc.dl_rows[q];
                let d = sc.dl[r];
                if r >= m || sc.tried_mark[r] == sc.stamp {
                    continue;
                }
                if v.viol_at(r, v.act(r) + d) > v.viol_at(r, v.act(r)) + 1e-12 {
                    let eq = p.row_lo[r] == p.row_up[r];
                    let key = (eq, v.weight(r));
                    if pick.is_none_or(|pk| key > (pk.0, pk.1) || (key == (pk.0, pk.1) && r < pk.2)) {
                        pick = Some((eq, v.weight(r), r, d));
                    }
                }
            }
            let Some((_, _, r, d)) = pick else { break };
            sc.tried_mark[r] = sc.stamp;
            let na = v.act(r) + d;
            let (need_lo, need_up) = (p.row_lo[r] - na, p.row_up[r] - na);
            sc.cand.clear();
            sc.cand_at.clear();
            sc.cand_at.push(0);
            let rlen = p.rows[r].len();
            for t in 0..rlen.min(max_cand) {
                let q = if rlen <= max_cand { t } else { v.below(rlen) };
                let p = v.prob();
                let (k, c) = p.rows[r][q];
                if sc.in_chain(k) || v.lo(k) == v.up(k) {
                    continue;
                }
                let xk = v.x(k);
                let target = if need_lo > 0.0 { need_lo } else { need_up };
                let mut e = target / c;
                if p.is_int[k] {
                    e = if e > 0.0 { (e - 1e-9).ceil() } else { (e + 1e-9).floor() };
                }
                let vk = (xk + e).clamp(v.lo(k), v.up(k));
                if (vk - xk).abs() > 1e-12 {
                    sc.cand.push((k, vk));
                    sc.cand_at.push(sc.cand.len());
                }
                if xk == 1.0 {
                    for &sr in &set_of[k] {
                        for &(k2, _) in &p.rows[sr as usize] {
                            if k2 == k || v.x(k2) != 0.0 || v.up(k2) < 1.0 || sc.in_chain(k2) {
                                continue;
                            }
                            let c2 = p.rows[r].binary_search_by_key(&k2, |t| t.0).map(|ix| p.rows[r][ix].1).unwrap_or(0.0);
                            let ch = c2 - c;
                            if ch >= need_lo - 1e-9 && ch <= need_up + 1e-9 {
                                sc.cand.push((k, 0.0));
                                sc.cand.push((k2, 1.0));
                                sc.cand_at.push(sc.cand.len());
                            }
                        }
                    }
                }
            }
            let nc = sc.cand_at.len() - 1;
            if nc == 0 {
                break;
            }
            let mut bc: Option<(f64, usize)> = None;
            let mut ks: [(usize, f64); 2] = [(0, 0.0); 2];
            for ci in 0..nc {
                let (a, b) = (sc.cand_at[ci], sc.cand_at[ci + 1]);
                let w = b - a;
                ks[..w].copy_from_slice(&sc.cand[a..b]);
                let g = gain(v, sc, &ks[..w], &mut effort);
                if bc.is_none_or(|bb| g > bb.0) {
                    bc = Some((g, ci));
                }
                if aborted(&mut evals, effort) {
                    return None;
                }
            }
            let (g, ci) = bc.unwrap();
            let (a, b) = (sc.cand_at[ci], sc.cand_at[ci + 1]);
            for t in a..b {
                let (k, val) = sc.cand[t];
                push(v, sc, &mut moves, k, val);
            }
            score += g;
            if score > best.0 {
                best = (score, moves.len());
            }
        }
        moves.truncate(best.1);
        (best.0 > 1e-12).then_some((best.0, moves, effort))
    })
}

/// [`set_rows`] の表: 列 `j` の行は `self[j]` (昇順)。列ごとの `Vec` にせず 1 本に並べる (スレッドごとに持つので、大きい問題で
/// 列ごとの確保が積み重なる。analysis/memlp_20270101)
#[derive(Default)]
pub(super) struct SetRows {
    start: Vec<usize>,
    row: Vec<u32>,
}

impl std::ops::Index<usize> for SetRows {
    type Output = [u32];
    #[inline]
    fn index(&self, j: usize) -> &[u32] {
        &self.row[self.start[j]..self.start[j + 1]]
    }
}

/// 0-1 列ごとの集合分割 (パッキング) の行: 係数が全部 1、上限 1、0-1 列と 0 固定の列だけの行。
pub(super) fn set_rows(p: &MipProblem, lo: &[f64], up: &[f64]) -> SetRows {
    let fb = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    let sets: Vec<u32> = (0..p.m).filter(|&i| p.row_up[i] == 1.0 && p.rows[i].iter().all(|&(j, a)| a == 1.0 && (fb(j) || up[j] <= 0.0))).map(|i| i as u32).collect();
    // 列 j の数を start[j + 2] に入れて累積すると start[j + 1] が列 j の始まりになり、詰め終わると列 j の終わりになる
    let mut start = vec![0usize; p.n + 2];
    for &i in &sets {
        for &(j, _) in &p.rows[i as usize] {
            if fb(j) {
                start[j + 2] += 1;
            }
        }
    }
    for j in 2..start.len() {
        start[j] += start[j - 1];
    }
    let mut row = vec![0u32; start[p.n + 1]];
    for &i in &sets {
        for &(j, _) in &p.rows[i as usize] {
            if fb(j) {
                row[start[j + 1]] = i;
                start[j + 1] += 1;
            }
        }
    }
    start.pop();
    SetRows { start, row }
}

/// 診断用: 違反の行を形で分けて数える (集合分割 sp・「0-1 列の和 = c y」の強制の等式 force・ほかの等式 eq・不等式 ineq・目的 obj)
fn viol_kinds(s: &St) -> String {
    let p = s.p;
    let mut c = [0usize; 5];
    for &r in &s.vset {
        let k = if r == p.m {
            4
        } else if p.row_lo[r] != p.row_up[r] {
            3
        } else {
            let row = &p.rows[r];
            let bin = row.iter().all(|&(j, _)| p.is_int[j] && s.lo[j] >= 0.0 && s.up[j] <= 1.0);
            let a = row.first().map_or(0.0, |e| e.1);
            if bin && row.iter().all(|e| e.1 == a) && p.row_lo[r] == a {
                0
            } else if bin && p.row_lo[r] == 0.0 && row.iter().filter(|e| e.1 < 0.0).count() == 1 {
                1
            } else {
                2
            }
        };
        c[k] += 1;
    }
    format!("sp {} force {} eq {} ineq {} obj {}", c[0], c[1], c[2], c[3], c[4])
}

#[cfg(test)]
mod set_rows_tests {
    use super::*;

    /// 列ごとに行を足していく作り方 (1 本に並べる前の形) と同じ表になる
    #[test]
    fn flat_table_matches_per_column_lists() {
        let (mut seed, n, m) = (12345u64, 40usize, 60usize);
        let mut next = |k: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % k
        };
        // 0-1 列・0 固定の列・広い整数列・連続列を混ぜる
        let kind: Vec<u64> = (0..n).map(|_| next(12)).collect();
        let up: Vec<f64> = kind.iter().map(|&k| if k == 0 { 0.0 } else if k == 1 { 5.0 } else { 1.0 }).collect();
        let is_int: Vec<bool> = kind.iter().map(|&k| k != 2).collect();
        let rows: Vec<Vec<(usize, f64)>> = (0..m)
            .map(|_| {
                let (every, bad) = (4 + next(20), next(4) == 0);
                (0..n).filter(|_| next(every) == 0).collect::<Vec<_>>().into_iter().map(|j| (j, if bad { 2.0 } else { 1.0 })).collect()
            })
            .collect();
        let row_up: Vec<f64> = (0..m).map(|_| if next(5) == 0 { 2.0 } else { 1.0 }).collect();
        let p = MipProblem::from_rows(vec![0.0; n], up, vec![1.0; n], 0.0, 1.0, is_int, rows, vec![f64::NEG_INFINITY; m], row_up);
        let fb = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
        let mut want = vec![Vec::new(); p.n];
        for i in 0..p.m {
            if p.row_up[i] == 1.0 && p.rows[i].iter().all(|&(j, a)| a == 1.0 && (fb(j) || p.col_up[j] <= 0.0)) {
                for &(j, _) in p.rows[i].iter().filter(|e| fb(e.0)) {
                    want[j].push(i as u32);
                }
            }
        }
        let got = set_rows(&p, &p.col_lo, &p.col_up);
        assert!(want.iter().map(Vec::len).sum::<usize>() > 0 && want.iter().any(Vec::is_empty));
        for j in 0..p.n {
            assert_eq!(&got[j], &want[j][..], "列 {j}");
        }
    }
}
