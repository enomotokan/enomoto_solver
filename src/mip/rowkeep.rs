//! 試作 `ENOMOTO_MIP_ROWKEEP` (既定では使わない。analysis/rowkeep_20261222、利用者の承認済みの HEAD5 の依頼 2026-12-22):
//! 木の中で効いていないカットの行を外す 3 つの仕組み (年齢の上限 [`Solver::remove_aged_cuts`] の 0.5 × 元の行・30〜300、
//! `NODEROWS_ADAPT` の取り出したときの片づけ [`Solver::node_cleanup_rows`] の σ(16.9 (φ − 0.49))、`TREEROWS` の a
//! [`Solver::tr_make_room`] の上限 A (1 + r)) を、行ごとの 1 つの物差し (ski-rental) に置き換える。外す時点は今の 3 か所のままで、
//! どの行を外すかの判定だけを替える。入れたときは 3 つの判定を止める。
//!
//! - 持ち続ける手間 H (行ごと): 木のノードの LP の後 (年齢を数えるのと同じ所、[`Solver::age_cuts`]) で、緩んでいる (論理変数が基底で
//!   活動が右辺より小さい) カットの行に「前に数えたときからの手間 (ticks) × その行の非零 / LP 全体の非零」を足す (LP の手間は非零に
//!   ほぼ比例するとみて、行がある分だけ重くなる手間を非零の割合で按分する)。効いている (論理変数が非基底) か右辺に張り付いていれば 0 に戻す。
//! - 外して要るようになったときの損 B = p × c̄。
//!   - c̄ (戻す 1 本あたりの損): 木のプールのラウンドごとに、戻した行の数 k、戻してから次の LP の結果までの手間 W、その解き直しの
//!     下界の伸び Δ (LP で切れたなら切る値まで) を数え、c̄ = (Σ W + Σ Δ / g + w̄) / (Σ k + 1)。Δ / g は、行がないために弱くなった
//!     下界を、木が分枝で同じだけ伸ばすのに要る手間に換えたもの (外した損は戻す手間ではなく LP が弱くてノードが増えること、neos-911970)。
//!     g は木の交換比: 普通のノードの最初の LP の下界の伸び (親から受けた下界から。LP で切れたなら切る値まで) の和 / そこまでの手間の和。
//!     事前の観測として、木の側にラウンド 1 回の平均を足す (木が自力で伸びないときも有限)。w̄ (ノード 1 個の平均の手間) は、ラウンドの
//!     観測がないうちの事前の観測 (1 本分)。
//!   - p (外した行がまた要るようになる見込み): 全体では p̄ = (戻った + 1) / (戻った + 戻らず + 2)。外した行 (プールにある行だけ。
//!     プールにない行は戻りようがないので数えない) を、外した後のプールの確かめ (木のプールのラウンドで、プールの破られたカットを
//!     走査するたび) で見て、破られていれば (ラウンドで選ばれなくても) 「戻った」に数える。分母には、外した後に確かめを一度でも経た行だけを
//!     入れる (確かめは毎ノードではないので、確かめを経ずに数えると「戻らない = 要らない」に偏る)。確かめの前に分離で同じ行がまた
//!     加わったときも「戻った」。行ごとには、その行 (プールの鍵) が戻った回数 n から p = (n + p̄) / (n + 1)。
//! - 外す条件: H ≥ B。対象は LP の全てのカットの行 (根のカット・再スタートで持ち越した行も同じ物差し)。外さないのは
//!   [`Solver::merged_cuts`]・局所カット・待ち行列の保護 (`ENOMOTO_MIP_PROTECT_QUEUE_CUTS`、既定は切) の行と、今の基底で効いている行だけ。
//! - 外す時点 (今の 3 か所): 年齢の削除の時点 (20 ノードごと・ノードの分離の前)、取り出したときの片づけ (置いた基底で基底にある行。
//!   NODEROWS_ADAPT の再スタートの持ち込みの記録 `k`・`3` はそのまま)、木のカットの行を足す前 (TREEROWS の a の場所)。
//!   LP の行の安全の上限 ([`Solver::remove_inactive_cuts`]) はそのまま。サブ MIP では使わない (今の形)。
//! - 新しい決め打ちの値はない。手間は決定的な手間の単位 ([`crate::ticks::total`]) で数えるので、1 スレッドで同じ種なら結果は決まる。
//!   木の再スタートでは、行ごとの数え (H・外した行・戻った回数) を捨てる (前処理で列が変わり鍵が合わない)。c̄・g・p̄ の和は残す。
//! - 数: 詳しい表示のとき、終わりに `MIP: ROWKEEP stats` の行。

use super::Solver;
use crate::mip::lp::VarStatus;
use crate::mip::lp_api::MipLp;
use std::collections::{HashMap, HashSet};

/// 試作を使うか (`ENOMOTO_MIP_ROWKEEP`、"0" か "off" なら使わない)
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ROWKEEP").is_some_and(|v| v != "0" && v != "off"))
}

/// 診断 `ENOMOTO_MIP_ROWKEEP_DIAG=1` (道筋は変えない): 試作を入れない腕でも、木の LP の行の数 (平均・最大) と、木の中で外したカットの行の数
/// (どの仕組みで外したかを問わない) を数え、終わりに `MIP: ROWKEEP stats` の行を出す (比べのため)
pub(crate) fn diag() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ROWKEEP_DIAG").is_some_and(|v| v != "0" && v != "off"))
}

/// 状態と数
#[derive(Default)]
pub(crate) struct RowKeep {
    /// 前に H を数えたときの手間 (木の再スタートで `None`)
    last_tk: Option<f64>,
    /// カットの番号 → 緩んでいる間に積んだ持ち続ける手間 H
    h: HashMap<u64, f64>,
    /// 外した行 (プールの鍵) → 外したときのプールの確かめの番号
    out: HashMap<u64, u64>,
    /// プールの鍵 → 戻った回数
    back: HashMap<u64, u32>,
    /// プールの確かめの回数
    checks: u64,
    /// 外した行のうち戻った数、確かめを経て戻らずにプールから消えた (または再スタートで捨てた) 数
    ret: u64,
    gone: u64,
    /// 木の交換比: 普通のノードの最初の LP の下界の伸びの和・手間の和・数
    tree: [f64; 3],
    /// 木のプールのラウンド: 手間の和、下界の伸びの和、戻した行の数、回
    round: [f64; 4],
    /// [外した行, そのうちプールにない行, 外した回 (呼び出し), H を数えた回, LP の行の和, LP の行の最大, 戻った (分離でまた加わった),
    /// 外した時点別 (年齢・取り出し・足す前), 木の中で外したカットの行 (どの仕組みでも)]
    pub(super) stats: [f64; 11],
}

impl<L: MipLp> Solver<'_, L> {
    /// (p̄, c̄): 外した行がまた要るようになる見込み (全体) と、戻す 1 本あたりの損
    fn rk_thresholds(&self) -> (f64, f64) {
        let rk = &self.rk;
        let exposed_out = rk.out.values().filter(|&&c0| c0 < rk.checks).count() as f64;
        let nret = rk.gone as f64 + exposed_out;
        let pbar = (rk.ret as f64 + 1.0) / (rk.ret as f64 + nret + 2.0);
        let [wr, gr, kr, nr] = rk.round;
        let [gt, wt, nt] = rk.tree;
        let wbar = if nt > 0.0 { wt / nt } else { 0.0 };
        let (gp, wp) = if nr > 0.0 { (gr / nr, wr / nr) } else { (0.0, 0.0) };
        let g = if wt + wp > 0.0 { (gt + gp) / (wt + wp) } else { 0.0 };
        let weak = if g > 0.0 { gr / g } else { 0.0 };
        let cbar = (wr + weak + wbar) / (kr + 1.0);
        (pbar, cbar)
    }

    /// LP の行 `i` のプールの鍵 (並べたままの鍵、なければ列の順に並べた鍵。どちらもプールになければ `None`)
    fn rk_row_key(&self, i: usize) -> Option<u64> {
        let (_, up) = self.lp.row_bounds(i);
        if !up.is_finite() {
            return None;
        }
        let mut c = self.lp.row(i);
        let k = crate::mip::separation::pool_key(&c, up);
        if self.cut_pool_keys.contains_key(&k) {
            return Some(k);
        }
        c.sort_by_key(|&(j, _)| j);
        let k = crate::mip::separation::pool_key(&c, up);
        self.cut_pool_keys.contains_key(&k).then_some(k)
    }

    /// LP の行 `i` (カットの番号 `id`、基底にある) を外すか: H ≥ p × c̄
    fn rk_due(&self, i: usize, id: u64, pbar: f64, cbar: f64) -> bool {
        let h = self.rk.h.get(&id).copied().unwrap_or(0.0);
        if h <= 0.0 || h < pbar * cbar {
            return false;
        }
        if h >= cbar {
            return true;
        }
        let n = self.rk_row_key(i).and_then(|k| self.rk.back.get(&k)).copied().unwrap_or(0) as f64;
        h >= (n + pbar) / (n + 1.0) * cbar
    }

    /// LP の行 `i` を外す前に呼ぶ: プールにあれば外した行として覚える
    fn rk_mark_removed(&mut self, i: usize) {
        self.rk.stats[0] += 1.0;
        match self.rk_row_key(i) {
            Some(k) => {
                let c = self.rk.checks;
                self.rk.out.insert(k, c);
            }
            None => self.rk.stats[1] += 1.0,
        }
    }

    /// 外さない行 (merged_cuts・局所カット・待ち行列の保護) か
    fn rk_exempt(&self, id: u64, local: &HashSet<u64>) -> bool {
        self.merged_cuts.contains(&id) || local.contains(&id) || (self.prot_aging_on() && self.queue.is_protected(id))
    }

    /// 取り出したときの片づけ ([`Solver::node_cleanup_rows`]) 用: カットの位置 `k` の行を外す候補にするか
    pub(super) fn rk_cleanup_due(&self, k: usize, pbar: f64, cbar: f64, local: &HashSet<u64>) -> bool {
        let id = self.cut_ids[k];
        !self.rk_exempt(id, local) && self.rk_due(self.p.m + k, id, pbar, cbar)
    }

    /// 片づけ用の準備: (p̄, c̄, 局所カットの番号)
    pub(super) fn rk_prep(&self) -> (f64, f64, HashSet<u64>) {
        let (p, c) = self.rk_thresholds();
        (p, c, self.local_cut_ids.iter().copied().collect())
    }

    /// 取り出したときの片づけで外す行を覚える (外す前に呼ぶ)
    pub(super) fn rk_cleanup_mark(&mut self, i: usize) {
        self.rk_mark_removed(i);
        self.rk.stats[8] += 1.0;
    }

    /// 年齢の削除・行を足す前の時点で、H ≥ B の基底の行を外す (`at` = 7: 年齢の削除の時点、9: 足す前)。外した数
    pub(crate) fn rk_remove(&mut self, at: usize) -> usize {
        if self.params.submip {
            return 0;
        }
        self.sync_cut_age();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 || self.rk.h.is_empty() {
            return 0;
        }
        let (pbar, cbar, local) = self.rk_prep();
        let mut remove = vec![false; mr];
        let mut cnt = 0usize;
        {
            let b = self.lp.basis_ref();
            if b.row.len() != mr {
                return 0;
            }
            for k in 0..self.cut_ids.len().min(mr - m0) {
                if b.row[m0 + k] == VarStatus::Basic && self.rk_cleanup_due(k, pbar, cbar, &local) {
                    remove[m0 + k] = true;
                    cnt += 1;
                }
            }
        }
        if cnt == 0 {
            return 0;
        }
        for i in m0..mr {
            if remove[i] {
                self.rk_mark_removed(i);
            }
        }
        self.rk.stats[2] += 1.0;
        self.rk.stats[at] += cnt as f64;
        self.delete_lp_rows(&remove);
        cnt
    }

    /// ノードの LP の後 ([`Solver::age_cuts`] から): 緩んでいるカットの行の H に、前に数えたときからの手間の非零の割合の分を足す
    pub(crate) fn rk_observe(&mut self) {
        if !(on() || diag()) || self.params.submip || self.nodes == 0 {
            return;
        }
        let mr = self.lp.num_rows();
        self.rk.stats[3] += 1.0;
        self.rk.stats[4] += mr as f64;
        self.rk.stats[5] = self.rk.stats[5].max(mr as f64);
        if !on() {
            return;
        }
        let tk = crate::ticks::total();
        let w = self.rk.last_tk.map_or(0.0, |t| (tk - t).max(0.0));
        self.rk.last_tk = Some(tk);
        let m0 = self.p.m;
        if mr <= m0 {
            return;
        }
        let nnz: usize = (0..mr).map(|i| self.lp.row_ref(i).len()).sum();
        if nnz == 0 {
            return;
        }
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        for k in 0..self.cut_ids.len().min(mr - m0) {
            let i = m0 + k;
            let id = self.cut_ids[k];
            let (_, up) = self.lp.row_bounds(i);
            if b.row[i] == VarStatus::Basic && act[i] < up - 1e-6 * (1.0 + up.abs()) {
                *self.rk.h.entry(id).or_insert(0.0) += w * self.lp.row_ref(i).len() as f64 / nnz as f64;
            } else {
                self.rk.h.remove(&id);
            }
        }
        if self.rk.h.len() > 2 * mr + 1000 {
            let live: HashSet<u64> = self.cut_ids.iter().copied().collect();
            self.rk.h.retain(|id, _| live.contains(id));
        }
    }

    /// 木のプールのラウンドの確かめ (プールの破られたカット `viol` = (効き目, 番号)): 外した行が破られていれば戻ったに数える
    pub(crate) fn rk_check(&mut self, viol: &[(f64, usize)]) {
        if !on() || self.params.submip || self.nodes == 0 {
            return;
        }
        if !self.rk.out.is_empty() {
            for &(_, k) in viol {
                let key = self.pool_hash[k];
                if self.rk.out.remove(&key).is_some() {
                    self.rk.ret += 1;
                    *self.rk.back.entry(key).or_insert(0) += 1;
                }
            }
            // プールから消えた行はもう戻らない: 確かめを経ていれば「戻らず」に数えて捨てる
            if self.rk.out.len() > self.cut_pool.len() {
                let (keys, c) = (&self.cut_pool_keys, self.rk.checks);
                let mut gone = 0u64;
                self.rk.out.retain(|key, c0| {
                    let keep = keys.contains_key(key);
                    if !keep && *c0 < c {
                        gone += 1;
                    }
                    keep
                });
                self.rk.gone += gone;
            }
            if self.rk.back.len() > 2 * self.cut_pool.len() + 1000 {
                let keys = &self.cut_pool_keys;
                self.rk.back.retain(|key, _| keys.contains_key(key));
            }
        }
        self.rk.checks += 1;
    }

    /// LP に加える行 ([`Solver::add_cut_rows`] から): 外した行が (分離で) また加わったら戻ったに数える
    pub(crate) fn rk_readd(&mut self, rows: &[(Vec<(usize, f64)>, f64, f64)]) {
        if self.rk.out.is_empty() {
            return;
        }
        for (c, _, up) in rows {
            if !up.is_finite() {
                continue;
            }
            let mut key = crate::mip::separation::pool_key(c, *up);
            if !self.rk.out.contains_key(&key) {
                let mut s = c.clone();
                s.sort_by_key(|&(j, _)| j);
                key = crate::mip::separation::pool_key(&s, *up);
            }
            if self.rk.out.remove(&key).is_some() {
                self.rk.ret += 1;
                self.rk.stats[6] += 1.0;
                *self.rk.back.entry(key).or_insert(0) += 1;
            }
        }
    }

    /// 普通のノードの最初の LP: 下界の伸び `gain` とそこまでの手間 `w` (木の交換比 g)
    pub(super) fn rk_tree_obs(&mut self, gain: f64, w: f64) {
        if on() && !self.params.submip {
            self.rk.tree[0] += gain.max(0.0);
            self.rk.tree[1] += w.max(0.0);
            self.rk.tree[2] += 1.0;
        }
    }

    /// 木のプールのラウンドの結果: 戻した行の数 `k`、解き直しの下界の伸び `gain`、手間 `w`
    pub(super) fn rk_round_obs(&mut self, gain: f64, w: f64, k: u64) {
        if k == 0 {
            return;
        }
        self.rk.round[0] += w.max(0.0);
        self.rk.round[1] += gain.max(0.0);
        self.rk.round[2] += k as f64;
        self.rk.round[3] += 1.0;
    }

    /// 木の再スタート: 行ごとの数えを捨てる (前処理で列が変わり鍵が合わない)。確かめを経た外した行は「戻らず」に数える
    pub(super) fn rk_restart(&mut self) {
        if !on() {
            return;
        }
        let c = self.rk.checks;
        self.rk.gone += self.rk.out.values().filter(|&&c0| c0 < c).count() as u64;
        self.rk.out.clear();
        self.rk.back.clear();
        self.rk.h.clear();
        self.rk.last_tk = None;
    }

    /// [`Solver::delete_lp_rows`] から: 木の中で外すカットの行を数える (`on` か `diag` のとき)
    pub(crate) fn rk_count_deleted(&mut self, n: usize) {
        if (on() || diag()) && !self.params.submip && self.nodes > 0 {
            self.rk.stats[10] += n as f64;
        }
    }

    pub(super) fn rk_report(&self) {
        let s = self.rk.stats;
        let (pbar, cbar) = self.rk_thresholds();
        let [wr, gr, kr, nr] = self.rk.round;
        let [gt, wt, nt] = self.rk.tree;
        eprintln!(
            "MIP: ROWKEEP stats: tree cut rows deleted (any cause) {} | removed {} (not in the pool {}; at aging {} cleanup {} before adding {}) calls {} | returned {} (re-separated {}) not returned {} out {} checks {} pbar {:.3} | cbar {:.4e} rounds {} rows back {} round work {:.4e} round gain {:.4e} | tree nodes {} gain {:.4e} work {:.4e} | LP rows mean {:.1} max {} observes {}",
            s[10], s[0], s[1], s[7], s[8], s[9], s[2], self.rk.ret, s[6], self.rk.gone, self.rk.out.len(), self.rk.checks, pbar, cbar, nr, kr, wr, gr, nt, gt, wt,
            if s[3] > 0.0 { s[4] / s[3] } else { 0.0 }, s[5], s[3]
        );
    }
}
