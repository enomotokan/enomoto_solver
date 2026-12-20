//! 試作 `ENOMOTO_MIP_ROOTRECUT` (既定では使わない。analysis/rootrecut_20261220、利用者の案・HEAD5 の依頼 2026-12-20): 木が進んだら根の LP を
//! 取り直す。
//!
//! - いつ: 主の木のループで、待ち行列からノードを取り出して根まで戻した所 (`reset_to_root` の後。GLOBALFIX `b` の大域の締め付けが置かれた後)。
//!   間隔は決め打ちにしない。成果 (根の界の伸び ÷ かけた秒) を、その間の木の下界の伸び ÷ 秒と比べて次までの待ちを決める
//!   ([`RootRecut::next_wait`])。始めの待ちは根にかかった秒 (木に入るまでの秒)。前回からカットプールの本数も大域の固定の数も
//!   変わっていなければ回さない (新しいものがない)。
//! - 何を: LP の列を大域の境界にして根の LP を解き、カットプール (根のカットと木の分離のカット。局所カットはプールに入らない) のうち
//!   根の LP 解を破るカットを根のカットの 1 ラウンドと同じ選び方 ([`Solver::rrc_select`]) で選んで足し、解き直す。破るカットがなくなるか
//!   界が伸びなくなるまで繰り返す (伸びなかったラウンドの行は外す)。
//! - 結果の使い方:
//!   - 上がった根の LP の値を根の界 (`root_cut_lb`) と、待ち行列の全ノードの下界の床にする ([`super::NodeQueue::raise_lower_bounds`])。
//!     根の LP が打ち切り値で閉じた (実行不能) なら、打ち切り値より良い解はないので待ち行列を刈る。
//!   - 新しい根の LP の被約費用を控え (`rrc.redcost`、初めの根の控え `root_redcost` とは別に持つ)、今と、以後に暫定解が良くなるたびに
//!     ([`Solver::root_redcost_fixing`] の後) 両方で大域の固定をする。
//!   - 足して効いた (最後の根の LP で論理変数が非基底の) 行は捨てない大域の行にする (`rrc.keep` と `merged_cuts` に入れ、
//!     年齢・効いていない行・ノードの片付けのどの道でも外さない。[`Solver::delete_lp_rows`] が外す印を消す)。全ノードの LP に入る。
//!     基底にある (効いていない) 行は外す (違反すればプールからまた戻る)。
//! - knowscope の印: 足した行はプールのカットの写しで、プールに残るので、再スタートで行を持ち越すときの印 (`know_cut_u`) はプールの印が
//!   そのまま引かれる。上がった界も、プールの印 (打ち切り値つきで成り立つカット) と同じ物差しの刈りの上限のもとで使う。
//! - 主のスレッドだけ (`pool_tid == 0`、写しなし、サブ MIP でない)。従のスレッドのノードの LP には、プールの違反カットとして戻る道で入る。
//! - 確かめ用の値 `a`: 待ちと「新しいものがない」の判定を飛ばし、根に戻るたびに回す (fuzz で道を通す)。
//! - 数: 詳しい表示のとき、回すたびに `MIP: ROOTRECUT:` の行、終わりに `MIP: ROOTRECUT stats` の行。

use super::Solver;
use crate::mip::lp::{LpStatus, VarStatus};
use crate::mip::lp_api::MipLp;

/// 試作を使うか (`ENOMOTO_MIP_ROOTRECUT`、"0" か "off" なら使わない)
pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_ROOTRECUT").is_some_and(|v| v != "0" && v != "off")
}

/// 確かめ用 (`ENOMOTO_MIP_ROOTRECUT=a`): 待ちと「新しいものがない」の判定を飛ばし、根に戻るたびに回す (fuzz で道を通すため。計測には使わない)
fn always() -> bool {
    env_str!("ENOMOTO_MIP_ROOTRECUT").is_some_and(|v| v.contains('a'))
}

/// 状態と数
pub(crate) struct RootRecut {
    /// 捨てない大域の行にしたカットの番号 (`Solver::cut_ids`)
    pub(crate) keep: std::collections::HashSet<u64>,
    /// 取り直した根の LP の被約費用 (`root_redcost` と同じ形)
    pub(super) redcost: Option<(f64, Vec<(usize, bool, f64, f64)>)>,
    /// 前に回した (または始めに見た) 時刻 (求解の始めからの秒)。NaN はまだ見ていない
    t_last: f64,
    /// 次に回すまでの待ち (秒)
    wait: f64,
    /// 前に回した時点の全体の下界
    glb: f64,
    /// 前に回した時点の (カットプールの本数, 大域の固定の数)
    seen: (usize, usize),
    /// [回した回数, ラウンド, 足した行, 残した行, 根の界が伸びた回数, 根の界の伸びの和, 秒, 新たな整数列の固定, 下界を上げたノード, 刈った回]
    pub(super) stats: [f64; 10],
}

impl Default for RootRecut {
    fn default() -> Self {
        RootRecut { keep: Default::default(), redcost: None, t_last: f64::NAN, wait: 0.0, glb: f64::NEG_INFINITY, seen: (usize::MAX, usize::MAX), stats: [0.0; 10] }
    }
}

impl RootRecut {
    /// 次までの待ち。根の取り直しの成果の速さ (界の伸び `gain` ÷ 秒 `cost`) が、前回からの木の下界の伸びの速さ `tree_rate` 以上なら、
    /// かけた秒と同じだけ (時間の半分まで) 木を進めてから次を回す。下回るなら、速さの比だけ待ちを伸ばす。伸びなければ待ちを倍にする
    /// (閾値は置かない。伸びの有無と速さの比だけで決める)
    fn next_wait(&self, gain: f64, cost: f64, tree_rate: f64) -> f64 {
        let cost = cost.max(1e-6);
        if gain > 0.0 {
            let rate = gain / cost;
            cost * (tree_rate / rate).max(1.0)
        } else {
            2.0 * self.wait.max(cost)
        }
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 木のループから、取り出したノードのために根まで戻した所で呼ぶ。根の界が上がったらその値を返す (取り出したノードの下界の床にする)。
    pub(super) fn rrc_tick(&mut self) -> Option<f64> {
        if self.dom.infeasible || self.dom.stack_len() != 0 {
            return None;
        }
        let now = self.start.elapsed().as_secs_f64();
        if self.rrc.t_last.is_nan() && !always() {
            // 始め: 根にかかった秒 (木に入るまで) と同じだけ木を進めてから
            self.rrc.t_last = now;
            self.rrc.wait = now;
            self.rrc.glb = self.global_lower_bound();
            return None;
        }
        let always = always();
        if !always && now < self.rrc.t_last + self.rrc.wait {
            return None;
        }
        let p = self.p;
        let fixed = (0..p.n).filter(|&j| self.dom.global_lo[j] == self.dom.global_up[j]).count();
        let sig = (self.cut_pool.len(), fixed);
        if !always && sig == self.rrc.seen {
            return None;
        }
        self.rrc.seen = sig;
        let glb0 = self.global_lower_bound();
        let tree_rate = if glb0.is_finite() && self.rrc.glb.is_finite() { (glb0 - self.rrc.glb).max(0.0) / (now - self.rrc.t_last).max(1e-6) } else { 0.0 };
        let t0 = std::time::Instant::now();
        let z_old = self.root_lb_now();
        let fixed0 = self.newly_fixed_ints();
        let m0 = p.m;
        let it0 = self.lp.total_iterations();
        self.sync_lp();
        let mut st = self.lp.solve(&self.limits(u64::MAX));
        let mut z = f64::NAN;
        let mut closed = false;
        let mut rounds = 0usize;
        let mut added = 0usize;
        let mut gained: Vec<u64> = Vec::new();
        let mut last: Vec<u64> = Vec::new();
        loop {
            if matches!(st, LpStatus::Infeasible | LpStatus::ObjectiveBound) && !self.lpinf_untrusted(st) {
                closed = true;
                break;
            }
            if st != LpStatus::Optimal {
                break;
            }
            let zr = self.lp.objective() + p.offset;
            if !z.is_nan() && !(zr > z + 1e-9 * (1.0 + z.abs())) {
                // 伸びなかったラウンドの行は外して解き直す (値は変わらない)
                if !last.is_empty() {
                    self.rrc_delete_ids(&last);
                    st = self.lp.solve(&self.limits(u64::MAX));
                    if st != LpStatus::Optimal {
                        break;
                    }
                }
                break;
            }
            z = zr;
            gained.append(&mut last);
            let x = self.lp.col_values();
            let rows = self.rrc_select(&x);
            if rows.is_empty() {
                break;
            }
            let id0 = self.next_cut_id;
            self.add_cut_rows(&rows);
            last = (id0..self.next_cut_id).collect();
            added += rows.len();
            rounds += 1;
            st = self.lp.solve(&self.limits(u64::MAX));
        }
        let mut raised = 0usize;
        let mut kept = 0usize;
        let lim = self.prune_limit();
        if closed {
            // 根の LP (大域の境界・大域のカット) が打ち切り値で閉じた: 打ち切り値より良い解はない
            if lim.is_finite() {
                self.root_cut_lb = self.root_cut_lb.max(lim);
                raised = self.queue.raise_lower_bounds(lim);
                self.prune_queue(lim);
                self.rrc.stats[9] += 1.0;
                z = lim;
            }
        } else if st == LpStatus::Optimal && !z.is_nan() {
            // 効いていない (論理変数が基底の) 足した行は外す。効いている行は捨てない大域の行にする
            let ids: std::collections::HashSet<u64> = gained.iter().copied().collect();
            let mut drop = Vec::new();
            {
                let b = self.lp.basis_ref();
                for (k, &id) in self.cut_ids.iter().enumerate() {
                    if ids.contains(&id) {
                        if b.row[m0 + k] == VarStatus::Basic {
                            drop.push(id);
                        } else {
                            self.rrc.keep.insert(id);
                            self.merged_cuts.insert(id);
                            kept += 1;
                        }
                    }
                }
            }
            if !drop.is_empty() {
                self.rrc_delete_ids(&drop);
                st = self.lp.solve(&self.limits(u64::MAX));
            }
            if st == LpStatus::Optimal {
                z = self.lp.objective() + p.offset;
                if z > z_old {
                    self.root_cut_lb = self.root_cut_lb.max(z);
                    raised = self.queue.raise_lower_bounds(z);
                    if lim.is_finite() {
                        self.prune_queue(lim);
                    }
                }
                // 新しい根の LP の被約費用を控えて (初めの根の控えとは別)、今の打ち切り値で大域の固定をする
                let old = self.root_redcost.take();
                self.store_root_redcost(z);
                self.rrc.redcost = self.root_redcost.take();
                self.root_redcost = old;
                if lim.is_finite() {
                    self.rrc_refix();
                    if !self.dom.propagate(p) {
                        // 固定の伝播が矛盾: 打ち切り値より良い解はない
                        self.root_cut_lb = self.root_cut_lb.max(lim);
                        raised = self.queue.raise_lower_bounds(lim);
                        self.prune_queue(lim);
                        self.rrc.stats[9] += 1.0;
                        closed = true;
                        z = lim;
                    } else if self.dom.stack_len() != 0 {
                        self.dom.commit_root();
                    }
                    self.sync_lp();
                }
            }
        }
        let cost = t0.elapsed().as_secs_f64();
        let gain = if z.is_finite() && z_old.is_finite() { (z - z_old).max(0.0) } else { 0.0 };
        let fixed1 = self.newly_fixed_ints();
        let s = &mut self.rrc.stats;
        s[0] += 1.0;
        s[1] += rounds as f64;
        s[2] += added as f64;
        s[3] += kept as f64;
        if gain > 0.0 {
            s[4] += 1.0;
            s[5] += gain;
        }
        s[6] += cost;
        s[7] += fixed1.saturating_sub(fixed0) as f64;
        s[8] += raised as f64;
        let wait = self.rrc.next_wait(gain, cost, tree_rate);
        if self.params.verbose {
            eprintln!(
                "MIP: ROOTRECUT: node {} pool {} rounds {rounds} added {added} kept {kept} (kept rows {}) root LP {:.10e} -> {:.10e} ({st:?}{}) newly fixed integers {fixed0} -> {fixed1}, queue lower bounds raised {raised}, LP iterations {}, {:.3}s, tree rate {:.3e}, next wait {:.2}s ({:.2}s)",
                self.nodes,
                sig.0,
                self.rrc.keep.len(),
                z_old,
                z,
                if closed { ", closed" } else { "" },
                self.lp.total_iterations().saturating_sub(it0),
                cost,
                tree_rate,
                wait,
                self.start.elapsed().as_secs_f64()
            );
        }
        self.rrc.wait = wait;
        self.rrc.t_last = self.start.elapsed().as_secs_f64();
        self.rrc.glb = self.global_lower_bound();
        if closed || (gain > 0.0 && z.is_finite()) {
            Some(z)
        } else {
            None
        }
    }

    /// 取り直した根の被約費用でも大域の固定をする ([`Self::root_redcost_fixing`] の後に呼ばれる。控えがなければ何もしない)
    pub(super) fn rrc_refix(&mut self) {
        let Some(rc) = self.rrc.redcost.take() else { return };
        let old = self.root_redcost.replace(rc);
        self.root_redcost_fixing_once();
        self.rrc.redcost = self.root_redcost.take();
        self.root_redcost = old;
    }

    /// 番号 `ids` のカットの行を LP から外す (捨てない行の印も外す)
    fn rrc_delete_ids(&mut self, ids: &[u64]) {
        let set: std::collections::HashSet<u64> = ids.iter().copied().collect();
        for id in ids {
            self.rrc.keep.remove(id);
            self.merged_cuts.remove(id);
        }
        let m0 = self.p.m;
        let mut remove = vec![false; self.lp.num_rows()];
        let mut any = false;
        for (k, id) in self.cut_ids.iter().enumerate() {
            if set.contains(id) {
                remove[m0 + k] = true;
                any = true;
            }
        }
        if any {
            self.delete_lp_rows(&remove);
        }
    }

    /// [`Self::delete_lp_rows`] の外す印から、捨てない行 (`rrc.keep`) の印を消したもの
    pub(crate) fn rrc_filter_remove(&self, remove: &[bool]) -> Vec<bool> {
        let m0 = self.p.m;
        let mut r = remove.to_vec();
        for (k, id) in self.cut_ids.iter().enumerate() {
            if m0 + k < r.len() && r[m0 + k] && self.rrc.keep.contains(id) {
                r[m0 + k] = false;
            }
        }
        r
    }

    /// 終わりの表示
    pub(super) fn rrc_report(&self) {
        let s = self.rrc.stats;
        eprintln!(
            "MIP: ROOTRECUT stats: runs {} rounds {} added {} kept {} (rows now {}) runs with root gain {} gain sum {:.6e} secs {:.2} newly fixed integers {} queue lower bounds raised {} closed {}",
            s[0], s[1], s[2], s[3], self.rrc.keep.len(), s[4], s[5], s[6], s[7], s[8], s[9]
        );
    }
}
