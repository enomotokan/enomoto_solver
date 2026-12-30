//! 試作 `ENOMOTO_MIP_ALTROOT` (既定では使わない、analysis/alternate_20261225 の 4 節、利用者の了解 2026-12-24、HEAD5 の依頼):
//! 開いたノードを待ち行列に残したまま根の LP に戻り、根のカットのループを続けてから、また木を続ける。1 スレッド・外側の求解だけ。
//!
//! - 番の長さ: 木に入った後 (前に戻った後) の木の手間が 2^k × Rc に届いたら戻る。k は戻った回数、Rc はこの求解の根のカットのループの手間
//!   ([`crate::ticks::total`])。根の番の上限も同じ 2^k × Rc で、LP の反復に直して (根のループの反復 × 2^k) `cut_cont` に渡す。停滞の窓と伸びの下限は
//!   裏のカットの続きと同じ値 ([`super::BgDeterm`])。新しい決め打ちの値は置かない。根のループが LP を 1 回も解いていなければ戻らない。
//! - 戻っても全体の下界が上がらなければ、その木では以後戻らない (analysis/alternate_20261225 の 7.5 節: 失う伸びは 1〜2%)。
//! - 文字 (`1` はどれも付けない形):
//!   - `x`: 確かめ用。番を待たずに、待ち行列から取り出すたびに戻る (fuzz 用)。
//!   - `B` (analysis/boundlose_20261229/README.md の 10・12 節、利用者の了解 2026-12-30): 番の決まりを測った値だけで決める形。
//!     木の番の手間が目標 (始めは Rc、根の番で全体の下界が上がらなければ 2 倍、上がれば同じ) に届いたら、潜りの途中でも戻る。
//!     根の番はラウンド数・停滞・第 2 段階で止めず、番の「伸び ÷ 手間」が直前の木の番を下回るか、直前の木の番と同じ手間を使ったら終わる ([`TurnStop`])。
//!     木の伸びは床を除いた待ち行列の下界で測り、始まりの値は根のカットの後の LP の値。支配のカットは戻る前に LP から外す。全体の下界が上がらなくてもやめ切らない。
//!   - `f` (`B` と一緒に): 根の LP を木の LP と別に持ち、木には下界 (床) と大域の固定だけを渡す (木の LP の行は変えない)。
//!   - `l` (`B` と一緒に、analysis/boundlose_20261229/README.md の 13 節、利用者の了解 2026-12-30): 根の番の手間の上限を LP の途中でも見る
//!     (残りの手間を LP の手間の期限にする。止まったらその周のカットを外して番を終える)。木のノードの LP が上限に当たったときは、全スラック基底に
//!     戻さず止まった基底から続ける ([`Solver::altroot_resume_lp`])。どちらも新しい値は置かない。
//! - 根の LP の値は、列の境界が大域の境界より狭くない (緩和になっている) ことを全部の列で照合してから、下界に使う。合わなければ根のループを回さず、
//!   以後も戻らない。根のループは解けた LP の値を `root_lb`・`root_cut_lb` に入れ、これは終わりの下界の報告にも使われるので、ループの後で前の値に戻す
//!   (照合を通った値は床 `alt_floor` にだけ入れる。ループの途中で時間切れになると照合できず、その番の伸びは捨てる)。
//! - 支配のカット (`ROWSYMH` の `g`)・局所カット・道筋の行が LP にある間は戻らない (そこから作ったカットがプールに入ると、再スタートやサブ MIP に漏れる)。

use super::{rowscope_on, Solver};
use crate::mip::lp::{Basis, LpStatus, SolveLimits};
use crate::mip::lp_api::MipLp;
use std::rc::Rc;

fn letters() -> &'static str {
    static V: std::sync::OnceLock<&'static str> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_ALTROOT") {
        None | Some("" | "0" | "off") => "",
        Some(v) => v,
    })
}

pub(super) fn on() -> bool {
    !letters().is_empty()
}

fn has(c: char) -> bool {
    letters().contains(c)
}

/// 次に戻るまでの木の手間と根の番の上限の倍率 2^k
fn turn_mult(k: u32) -> f64 {
    2f64.powi(k.min(1000) as i32)
}

/// `B` の根の番の止め方 (手間は [`crate::ticks::total`] の単位)
#[derive(Clone, Copy, Debug)]
pub(in crate::mip) struct TurnStop {
    /// 番の始まりの手間と LP の値
    pub t0: f64,
    pub z0: f64,
    /// 手間の上限 (直前の木の番の手間)
    pub budget: f64,
    /// 直前の木の番の、下界の伸び ÷ 手間
    pub rate: f64,
}

impl TurnStop {
    /// 残りの手間 (LP の途中でも止める `l` のときだけ。ほかは `None`)
    pub(in crate::mip) fn lp_budget(&self, now: f64) -> Option<f64> {
        has('l').then(|| (self.budget - (now - self.t0)).max(0.0))
    }

    /// LP の値 `z`・手間 `now` で番を終える理由 (続けるなら `None`)
    pub(in crate::mip) fn stop(&self, z: f64, now: f64) -> Option<&'static str> {
        let w = (now - self.t0).max(1.0);
        if w >= self.budget {
            Some("work of the last tree turn used up")
        } else if (z - self.z0).max(0.0) < self.rate * w {
            Some("gain per work below the last tree turn")
        } else {
            None
        }
    }
}

/// `f` の、木と別に持つ根の LP と行の控え ([`Solver`] の同じ名の欄と入れ替えて使う)
pub(super) struct RootLp<L> {
    lp: L,
    cut_ids: Vec<u64>,
    cut_age: Vec<u32>,
    row_log: Vec<super::RowEdit>,
    /// 木の世代と重ならない番号 (行の番号の写しの控えを混ぜないため)
    gen: u64,
}

/// 根の LP に戻るための控えと番の数え
pub(super) struct AltRoot {
    basis: Rc<Basis>,
    epoch: usize,
    gen: u64,
    prot: Option<Rc<Vec<u64>>>,
    /// 控えたときの根の LP の値 (定数項こみ)
    z: f64,
    /// 今の木の番の始まりの (手間, 全体の下界, ノード数)
    tree0: (f64, f64, u64),
    k: u32,
    /// `B`: 次に戻るまでの木の手間の目標と、今の木の番の始まりの待ち行列の下界
    target: f64,
    q0: f64,
    /// 戻って足したカットの番号の範囲 [始め, 終わり) (木の片づけで木の行と数えない)
    ids: Vec<(u64, u64)>,
    done: bool,
    /// 根の番の合計 (手間, LP の反復)
    sum: (f64, u64),
}

/// [`Solver::altroot_tick`] の結果
pub(super) enum AltStep {
    /// 木を続ける
    Tree,
    /// 根の下界が打ち切り値に届いた
    Closed(f64),
}

impl<L: MipLp> Solver<'_, L> {
    fn altroot_scope(&self) -> bool {
        on() && !self.params.submip && self.params.threads <= 1 && self.snap.is_none() && self.watch.is_none() && self.pool.is_none()
    }

    /// 根のカットのループの後に呼ぶ: 手間 Rc と LP の反復、ループに渡した根の LP の反復を控える
    pub(super) fn altroot_note_cuts(&mut self, ticks: f64, iters: u64, root_iters: u64) {
        if self.altroot_scope() {
            self.alt_rc = (ticks, iters, root_iters);
        }
    }

    /// 木に入る直前 (LP は根のまま) に呼ぶ
    pub(super) fn altroot_start(&mut self) {
        self.alt = None;
        if !self.altroot_scope() {
            return;
        }
        if self.params.verbose {
            eprintln!("MIP: ALTROOT start: root cut loop work {:.3} LP iters {} (root LP iters {})", self.alt_rc.0 * 1e-9, self.alt_rc.1, self.alt_rc.2);
        }
        if self.alt_rc.0 <= 0.0 || self.alt_rc.1 == 0 {
            return;
        }
        let z = self.lp.objective() + self.p.offset;
        if !z.is_finite() {
            return;
        }
        let mut a = self.altroot_snapshot(z, 0, Vec::new(), (0.0, 0));
        a.target = self.alt_rc.0;
        a.q0 = z;
        self.alt = Some(Box::new(a));
        if has('B') && has('f') {
            self.sync_cut_age();
            self.alt_lp = Some(Box::new(RootLp { lp: self.lp.clone(), cut_ids: self.cut_ids.clone(), cut_age: self.cut_age.clone(), row_log: Vec::new(), gen: u64::MAX }));
        }
    }

    /// 今の LP (根の最適基底) を控える。効いているカットの行は、片づけで消えても中身が残るように待ち行列の保護の数に入れる
    fn altroot_snapshot(&mut self, z: f64, k: u32, ids: Vec<(u64, u64)>, sum: (f64, u64)) -> AltRoot {
        // `f` では根の LP を別に持つので、待ち行列の保護は要らない
        let prot = if has('B') && has('f') { None } else { self.basis_protected_cuts() };
        if let Some(p) = &prot {
            self.queue.hold(p, true);
        }
        let tree0 = (crate::ticks::total(), self.global_lower_bound(), self.nodes);
        AltRoot { basis: Rc::new(self.lp.basis()), epoch: self.row_log.len(), gen: self.row_log_gen, prot, z, tree0, k, target: 0.0, q0: f64::NAN, ids, done: false, sum }
    }

    /// 番号 `id` のカットが、根に戻って足したものか
    pub(super) fn altroot_row(&self, id: u64) -> bool {
        self.alt.as_ref().is_some_and(|a| a.ids.iter().any(|&(s, e)| id >= s && id < e))
    }

    /// LP の列の境界が大域の境界より狭い列の数 (0 なら、この LP の値は問題全体の下界。行は大域のものだけなので)
    fn altroot_tight_cols(&self) -> usize {
        let mut n = 0;
        for j in 0..self.p.n {
            let (l, u) = self.lp.col_bounds(j);
            let (gl, gu) = (self.dom.global_lo[j], self.dom.global_up[j]);
            if l > gl || u < gu {
                n += 1;
                if self.params.verbose && n <= 3 {
                    eprintln!("MIP: ALTROOT check: column {j} (int {}) LP [{l:e}, {u:e}] global [{gl:e}, {gu:e}] domain [{:e}, {:e}] stack {}", self.p.is_int[j], self.dom.lo[j], self.dom.up[j], self.dom.stack_len());
                }
            }
        }
        n
    }

    fn altroot_stop(&mut self, why: &str) {
        if let Some(a) = self.alt.as_mut() {
            a.done = true;
            if self.params.verbose {
                eprintln!("MIP: ALTROOT: no more turns: {why} (turns {}, {:.2}s)", a.k, self.start.elapsed().as_secs_f64());
            }
        }
    }

    /// `f`: 木の LP と根の LP を入れ替え、入れた側の列の境界を今の定義域に合わせる (どちらの向きも根まで戻した定義域で呼ぶ)
    fn altroot_swap(&mut self) {
        let Some(mut r) = self.alt_lp.take() else { return };
        self.sync_cut_age();
        std::mem::swap(&mut self.lp, &mut r.lp);
        std::mem::swap(&mut self.cut_ids, &mut r.cut_ids);
        std::mem::swap(&mut self.cut_age, &mut r.cut_age);
        std::mem::swap(&mut self.row_log, &mut r.row_log);
        std::mem::swap(&mut self.row_log_gen, &mut r.gen);
        self.alt_lp = Some(r);
        self.dom.reset_to_root(self.p);
        self.sync_lp();
        let int_only = super::lp_int_bounds();
        let (t0, mut moved) = (std::time::Instant::now(), 0usize);
        for j in 0..self.p.n {
            let (l, u) = if int_only && !self.p.is_int[j] { (self.dom.global_lo[j], self.dom.global_up[j]) } else { (self.dom.lo[j], self.dom.up[j]) };
            if self.lp.col_bounds(j) != (l, u) {
                self.lp.set_col_bounds(j, l, u);
                moved += 1;
            }
        }
        if self.params.verbose {
            eprintln!("MIP: ALTROOT swap: {moved} column bounds changed, {:.2}s ({:.2}s)", t0.elapsed().as_secs_f64(), self.start.elapsed().as_secs_f64());
        }
    }

    /// `l`: ノードの LP が上限に当たったとき、止まった基底から続けるか。今までの道は全スラック基底から同じ上限で解き直すので、根の LP が上限より
    /// 重い問題ではそれも切られ、LP なしで分枝した子がその基底を引き継いで、潜りが終わるまで全部のノードが切られ続ける (loue)
    pub(super) fn altroot_resume_lp(&self) -> bool {
        self.alt.is_some() && has('B') && has('l') && !self.params.submip
    }

    /// 終わりの記録: 今の木の番の手間と目標 (一度も戻らなかった理由を見るため)
    pub(super) fn altroot_end_log(&self) {
        if let Some(a) = self.alt.as_ref().filter(|_| self.params.verbose) {
            eprintln!(
                "MIP: ALTROOT end: turns {} current tree turn work {:.3} of {:.3} ({:.3} s-equivalent in the whole solve), node LPs resumed after the cap {} (still not solved {})",
                a.k,
                (crate::ticks::total() - a.tree0.0) * 1e-9,
                a.target * 1e-9,
                crate::ticks::total() * 1e-9,
                self.alt_resumed.0,
                self.alt_resumed.1
            );
        }
    }

    /// `B`: 今の木の番の手間が目標に届いたか (潜りの途中でも呼ぶ)
    pub(super) fn altroot_due(&self) -> bool {
        has('B') && self.alt.as_ref().is_some_and(|a| !a.done && (has('x') || crate::ticks::total() - a.tree0.0 >= a.target)) && !self.time_up()
    }

    /// 待ち行列から次のノードを取り出す前 (潜り中の子も兄弟の積み残しもない所) に呼ぶ
    pub(super) fn altroot_tick(&mut self) -> AltStep {
        let Some(a) = self.alt.as_ref().filter(|a| !a.done) else { return AltStep::Tree };
        let b = has('B');
        let w = crate::ticks::total() - a.tree0.0;
        let goal = if b { a.target } else { turn_mult(a.k) * self.alt_rc.0 };
        if self.queue.len() == 0 || self.time_up() || (!has('x') && w < goal) {
            return AltStep::Tree;
        }
        let m0 = self.p.m;
        let dom: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m0 && self.is_dom_row(i)).collect();
        let ndom = dom.iter().filter(|&&d| d).count();
        if self.local_rows_in_lp() || rowscope_on() || (!b && ndom > 0) {
            self.altroot_stop("rows that are not valid for every feasible solution are in the LP");
            return AltStep::Tree;
        }
        let (q0, target, glb0) = (a.q0, a.target, self.global_lower_bound());
        let q1 = self.queue.best_lower_bound();
        let stop = b.then(|| {
            let gain = if q0.is_finite() && q1.is_finite() { (q1 - q0).max(0.0) } else { 0.0 };
            TurnStop { t0: crate::ticks::total(), z0: f64::NAN, budget: w, rate: gain / w.max(1.0) }
        });
        if b && has('f') {
            self.dom.reset_to_root(self.p);
            self.altroot_swap();
        } else if ndom > 0 {
            // 支配のカットは最適解の一部しか残さない行なので、根のカットに混ぜない (木では要るときにまた作られる)
            self.delete_lp_rows(&dom);
        }
        let r = self.altroot_turn(w, stop);
        if b && has('f') {
            self.altroot_swap();
        }
        // 根の番の後始末 (どの終わり方でも): 木の設定に戻し、次の木の番を今から数える
        self.lp.set_lu_extend_tree(true);
        let now = (crate::ticks::total(), self.global_lower_bound(), self.nodes);
        if let Some(a) = self.alt.as_mut() {
            a.tree0 = now;
            a.q0 = q1;
            let raised = glb0.is_finite() && now.1 > glb0 + 1e-9 * glb0.abs().max(1.0);
            a.target = if raised { target } else { 2.0 * target };
            if b && self.params.verbose {
                eprintln!(
                    "MIP: ALTROOT B: tree gain {:.6e} (queue bound {q0:.10e} -> {q1:.10e}) work {:.3}; raised {raised}; dominance rows removed {ndom}; next tree turn {:.3}",
                    stop.map_or(0.0, |s| s.rate * w),
                    w * 1e-9,
                    a.target * 1e-9
                );
            }
        }
        r
    }

    fn altroot_turn(&mut self, tree_w: f64, stop: Option<TurnStop>) -> AltStep {
        let (tk0, it0) = (crate::ticks::total(), self.lp.total_iterations());
        let (basis, epoch, gen, prot, z0, (_, glb0, nodes0), k) = {
            let a = self.alt.as_ref().unwrap();
            (a.basis.clone(), a.epoch, a.gen, a.prot.clone(), a.z, a.tree0, a.k)
        };
        // 倍にする数は、途中でやめても進める (同じ所で毎回やめ続けないように)
        self.alt.as_mut().unwrap().k = k + 1;
        let open0 = self.queue.len();
        let glb1 = self.global_lower_bound();
        self.dom.reset_to_root(self.p);
        if self.dom.infeasible || self.dom.root_dead {
            // 打ち切り値より良い解はない。閉じるのは今までの道 (取り出したノードが順に刈られる) に任せる
            return AltStep::Tree;
        }
        self.sync_lp();
        let tight = self.altroot_tight_cols() + self.dom.stack_len();
        if tight > 0 {
            diag_log!("MIP: ALTROOT WARNING: {tight} columns of the LP are tighter than the global bounds after the return to the root; not used");
            self.altroot_stop("bound check failed");
            return AltStep::Tree;
        }
        self.lp.set_lu_extend_tree(false);
        // (`f` の根の LP は、前の番の終わりの最適基底を持ったまま)
        if self.alt_lp.is_none() && gen == self.row_log_gen && epoch <= self.row_log.len() {
            self.tp_kind = 0;
            self.restore_node_basis(&basis, epoch, None, &[], prot.as_deref().map(|v| v.as_slice()));
        }
        let (t_lp, it_lp, tk_lp) = (std::time::Instant::now(), self.lp.total_iterations(), crate::ticks::total());
        let st = {
            let _budget = stop.and_then(|s| s.lp_budget(crate::ticks::total())).map(crate::ticks::budget_guard);
            self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() })
        };
        if self.params.verbose {
            eprintln!("MIP: ALTROOT turn {}: first root LP {st:?}, {} iters, work {:.3}, {:.2}s", k + 1, self.lp.total_iterations() - it_lp, (crate::ticks::total() - tk_lp) * 1e-9, t_lp.elapsed().as_secs_f64());
        }
        if st != LpStatus::Optimal {
            // 期限・数値の問題・実行不能 (打ち切り値つきの固定で起きうる)。どれも結論には使わない
            if self.params.verbose {
                eprintln!("MIP: ALTROOT turn {}: the root LP ended {st:?}; back to the tree", k + 1);
            }
            return AltStep::Tree;
        }
        let z1 = self.lp.objective() + self.p.offset;
        let rows0 = self.lp.num_rows();
        let id0 = self.next_cut_id;
        // 根のカットのループは根の状態を前提にするので、木の間の値を退避する:
        // - `cur_lb`: 最後に処理したノードの下界。根を閉じる判定 ([`Self::root_gap_closed`]) が全体の下界として読むので、根の値にする
        // - `restarts`: 0 の間だけの準備 (対称性の像・クリークの試しなど) を繰り返さない
        // - 早めの再スタートの判定 (`m`): 待ち行列を捨てることになるので、根の番では使わない
        let keep = (self.cur_lb, self.params.restarts, self.early_restart, self.rr2_m_left, self.rr2_m_off);
        self.cur_lb = z1;
        self.params.restarts = self.params.restarts.max(1);
        self.rr2_m_off = true;
        let (win, eps) = super::BgDeterm::stall_window();
        self.sep.alt_turn = stop.map(|s| TurnStop { z0: z1, ..s });
        let budget = if stop.is_some() { u64::MAX as f64 } else if has('x') { self.alt_rc.1 as f64 } else { turn_mult(k) * self.alt_rc.1 as f64 };
        self.sep.cut_cont = Some((budget as u64, win, eps));
        let lb_keep = (self.root_lb, self.root_cut_lb);
        let ok = self.root_cut_loop(self.alt_rc.2);
        // ループの途中の LP の値は照合を通っていないので、終わりの下界の報告に残さない
        (self.root_lb, self.root_cut_lb) = lb_keep;
        self.sep.cut_cont = None;
        self.sep.alt_turn = None;
        (self.cur_lb, self.params.restarts, self.early_restart, self.rr2_m_left, self.rr2_m_off) = keep;
        let id1 = self.next_cut_id;
        // ループの中の締まり (根の伝播。発見的解法の丸めも同じ記録に仮の値を積む) は、ここでは見分けられないので大域にしない。
        // 根まで戻して捨て、大域の境界の LP を解き直した値だけを床に使う (50v-10 は伝播の締まりが 2 列残っていた)
        self.dom.reset_to_root(self.p);
        if self.dom.infeasible || self.dom.root_dead {
            return AltStep::Tree;
        }
        self.sync_lp();
        let ok = ok && self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) == LpStatus::Optimal;
        // 大域の境界の方が締まっていれば、LP はそれより緩いだけなので下界として正しい。狭い列があれば使わない
        let tight = self.altroot_tight_cols();
        if tight > 0 {
            diag_log!("MIP: ALTROOT WARNING: {tight} columns of the LP are tighter than the global bounds after the cut loop; the bound is not used");
            self.altroot_stop("bound check failed");
            return AltStep::Tree;
        }
        let z2 = if ok { self.lp.objective() + self.p.offset } else { f64::NEG_INFINITY };
        let z2 = if z2.is_finite() { z2.max(z1) } else { z1 };
        self.alt_floor = self.alt_floor.max(z2);
        if ok {
            // 被約費用の一覧は、根の値が伸びた時だけ置き換える (前の一覧の固定はもう大域の境界に入っている)
            if self.root_redcost.as_ref().is_none_or(|r| z2 > r.0) && (self.lp.objective() + self.p.offset - z2).abs() <= 1e-9 * z2.abs().max(1.0) {
                self.store_root_redcost(z2);
                self.root_redcost_fixing();
            }
            let old = self.alt.take().unwrap();
            if let Some(p) = &old.prot {
                self.queue.hold(p, false);
            }
            let AltRoot { mut ids, sum, .. } = *old;
            if id1 > id0 {
                ids.push((id0, id1));
            }
            let sum = (sum.0 + crate::ticks::total() - tk0, sum.1 + self.lp.total_iterations() - it0);
            let a = self.altroot_snapshot(z2, k + 1, ids, sum);
            self.alt = Some(Box::new(a));
        }
        let root_w = crate::ticks::total() - tk0;
        if self.params.verbose {
            let sum = self.alt.as_ref().map_or((0.0, 0), |a| a.sum);
            eprintln!(
                "MIP: ALTROOT turn {}: tree work {:.3} nodes {} bound {glb0:.10e} -> {glb1:.10e}; root work {:.3} LP {z0:.10e} -> {z1:.10e} -> {z2:.10e} (ok {ok}), rows {rows0} -> {}, ids {id0}..{id1}, open {open0} -> {}, floor {:.10e}, sum root work {:.3} iters {} ({:.2}s)",
                k + 1,
                tree_w * 1e-9,
                self.nodes - nodes0,
                root_w * 1e-9,
                self.lp.num_rows(),
                self.queue.len(),
                self.alt_floor,
                sum.0 * 1e-9,
                sum.1,
                self.start.elapsed().as_secs_f64()
            );
        }
        if self.root_gap_closed_at(self.alt_floor) {
            return AltStep::Closed(self.alt_floor);
        }
        // 全体の下界が上がらなかったら、この木では以後戻らない (丸めの幅は上の被約費用の一覧と同じ)。`x` は戻り続ける
        if stop.is_none() && !has('x') && glb1.is_finite() && self.global_lower_bound() <= glb1 + 1e-9 * glb1.abs().max(1.0) {
            self.altroot_stop("the turn did not raise the global lower bound");
        }
        AltStep::Tree
    }
}

#[cfg(test)]
mod tests {
    use super::turn_mult;

    #[test]
    fn turns_double() {
        let t = super::TurnStop { t0: 10.0, z0: 5.0, budget: 100.0, rate: 0.1 };
        assert!(t.stop(8.0, 30.0).is_none() && t.stop(6.0, 30.0).is_some() && t.stop(50.0, 110.0).is_some());
        // 木が伸びていなければ、根が伸びなくても上限まで続ける
        assert!(super::TurnStop { rate: 0.0, ..t }.stop(5.0, 60.0).is_none());
        assert_eq!((turn_mult(0), turn_mult(1), turn_mult(5)), (1.0, 2.0, 32.0));
    }
}
