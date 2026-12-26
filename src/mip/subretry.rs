//! 試作 `ENOMOTO_MIP_SUBRETRY` (既定は切、analysis/losers_20261225/substop): 外側の根のサブ MIP は既定の枠 (時間・ノードの上限) で一度だけ
//! 走らせ、外側の暫定解を良くせずに上限で終わったもの (解なし・途中) を「続きの候補」として覚える。木に入った後、既にある木の大近傍探索の
//! 持ち分 (`alns_budget_frac` の割合で積む貯え。新しい持ち分は足さない) が次の 1 回分 (前の手間の倍) たまったら、同じサブ MIP を手間と
//! ノードの上限を倍にして最初から解き直す (1 スレッドの外側の求解だけ。続きから持つ形にはしない。決定的)。暫定解を良くしたら候補から外し、
//! 配分は今の ALNS の成果の仕組みに任せる。良くしなければ、次は倍の手間がたまるまで待つ。
//!
//! HEAD5 12-26 の組み替え: SUBSTOP (根のサブ MIP を手間と成果で止める) は、根のサブ MIP を長く回すと解の出る問題 (rail507・turia・
//! sing326・cmflsp50 など) で得をしたが、既定なら根で短く切って木で解いていた問題 (supportcase7・10teams・swath1) で、根の道が既定と
//! 変わって損をした。この形なら根は既定と同じ道で、長く回すと解の出るサブ MIP にも、木の手間に比例した時間の後には届く。
//! 机上の見込み (README): 既定の根のサブ MIP の多くはノードの上限 (50〜170 ノード) で終わっており、rail507・fast0507・turia の当たりは
//! ノードの上限を 8〜64 倍にすれば数手間秒で届く。根の LP と根のカットが重いもの (netdiversion・cmflsp50・unitcal_7) は、最初からの
//! 解き直しでは 300 秒の中に届かない見込み

use super::problem::MipProblem;
use super::solver::Solver;
use super::lp_api::MipLp;

/// 札が立っているか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SUBRETRY").is_some_and(|v| v != "0" && v != "off")
}

/// 続きの候補 1 本
pub(crate) struct Cand {
    /// 解き直すサブ問題 (根で解いたときのまま)
    sub: MipProblem,
    /// サブ MIP の名前 (外側の `heur_label`)
    label: &'static str,
    /// 次に解くときのノードの上限 (呼び出しの引数の値。倍率は呼び出しの中で掛かる)
    nodes: u64,
    /// 次に解くときの手間の上限 (thread ticks)
    budget: f64,
    /// 呼び出しの打ち切り値 (`None` なら元の打ち切り値)
    cutoff: Option<f64>,
    /// これまでに解いた回数 (根の 1 回を含む)
    tries: u32,
    /// 前の回の成果: サブ MIP の中の一番良い目的値と下界 (解がなければ目的値は None)
    obj: Option<f64>,
    bound: f64,
}

impl Cand {
    /// 前の回の成果の良さ (小さいほど良い): 解のあるものを先に、その中では相対の主ギャップ (目的値 − 下界) / max(|目的値|, 1) の小さい順。
    /// 解のないものは手間の小さい順 (解のあるものより後)
    fn rank(&self) -> (u8, f64) {
        match self.obj {
            Some(z) if z.is_finite() => (0, ((z - self.bound) / z.abs().max(1.0)).max(0.0)),
            _ => (1, self.budget),
        }
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 根のサブ MIP を候補にできる場面か (外側の求解の根、1 スレッド、並列のサブ MIP でない、解き直しの最中でない)
    pub(super) fn subretry_root_ok(&self) -> bool {
        on() && !self.params.submip && self.snap.is_none() && self.pool.is_none() && self.params.threads <= 1 && self.nodes <= 1 && !self.parallel_submips && !self.subretry_busy
    }

    /// 根のサブ MIP の結果から候補を覚える。`used` はそのサブ MIP に使った手間 (thread ticks)
    pub(super) fn subretry_note(&mut self, sub: MipProblem, node_limit: u64, cutoff: Option<f64>, r: Option<(super::solver::MipStatus, bool)>, used: f64) {
        use super::solver::MipStatus;
        let Some((st, acc)) = r else { return };
        // 解き切ったもの (最適・実行不能) と、外側の暫定解を良くしたものは候補にしない
        if acc || matches!(st, MipStatus::Optimal | MipStatus::Infeasible) {
            return;
        }
        let label = self.heur_label;
        if self.params.verbose {
            eprintln!("MIP: SUBRETRY: keeping the root sub-MIP ({label}) as a candidate: status {st:?}, {:.3}s of work, node limit {node_limit}", used * 1e-9);
        }
        let (obj, bound) = (self.last_submip_obj, self.last_submip_bound);
        self.subretry.push(Cand { sub, label, nodes: node_limit.saturating_mul(2), budget: (2.0 * used).max(1e8), cutoff, tries: 1, obj, bound });
    }

    /// 木の大近傍探索の 1 回の代わりに、貯え (`avail`、thread ticks) が届く候補を 1 本解き直す。解き直したら true
    pub(super) fn subretry_tree(&mut self, avail: f64) -> bool {
        if !on() || self.subretry.is_empty() || self.params.submip || self.pool.is_some() || self.params.threads > 1 {
            return false;
        }
        // 前の回の成果が一番良い 1 本 (HEAD5: 全部を倍にしない。並びが同じなら先に覚えたもの)
        let k = (0..self.subretry.len())
            .min_by(|&a, &b| {
                let (ra, rb) = (self.subretry[a].rank(), self.subretry[b].rank());
                ra.0.cmp(&rb.0).then(ra.1.total_cmp(&rb.1))
            })
            .unwrap();
        if avail < self.subretry[k].budget {
            return false;
        }
        let mut c = self.subretry.remove(k);
        // 箱は根のときと同じ (木に入ってからの大域の固定だけを反映する)。空になれば解き直さない
        let (glo, gup) = self.dom.root_bounds();
        if c.sub.n == glo.len() {
            for j in 0..c.sub.n {
                c.sub.col_lo[j] = c.sub.col_lo[j].max(glo[j]);
                c.sub.col_up[j] = c.sub.col_up[j].min(gup[j]);
            }
            if (0..c.sub.n).any(|j| c.sub.col_lo[j] > c.sub.col_up[j] + 1e-9) {
                if self.params.verbose {
                    eprintln!("MIP: SUBRETRY: dropping the root sub-MIP ({}): the global bounds left it empty", c.label);
                }
                return false;
            }
        }
        let z0 = self.incumbent.as_ref().map(|(z, _)| *z);
        let (label0, max0, frac0) = (self.heur_label, self.submip_time_max, self.submip_time_frac);
        self.heur_label = c.label;
        self.last_submip_obj = None;
        // 時間の上限の決め方 (残り時間の割合と最大) がこの 1 回の手間を削らないようにする (手間の期限で止める)
        self.submip_time_max = c.budget * 1e-9;
        self.submip_time_frac = 1.0;
        self.subretry_busy = true;
        let prev = crate::ticks::push_budget(c.budget);
        let tk0 = crate::ticks::total();
        let r = self.solve_submip_problem(c.sub.clone(), c.nodes, c.cutoff);
        let used = crate::ticks::total() - tk0;
        crate::ticks::pop_budget(prev);
        self.subretry_busy = false;
        self.heur_label = label0;
        self.submip_time_max = max0;
        self.submip_time_frac = frac0;
        let z1 = self.incumbent.as_ref().map(|(z, _)| *z);
        let improved = z1 != z0;
        if self.params.verbose {
            eprintln!(
                "MIP: SUBRETRY: re-solved the root sub-MIP ({}) at node {} (try {}): status {:?}, {:.3}s of work (budget {:.3}s), node limit {}, incumbent {z0:?} -> {z1:?}",
                c.label,
                self.nodes,
                c.tries + 1,
                r.map(|x| x.0),
                used * 1e-9,
                c.budget * 1e-9,
                c.nodes
            );
        }
        let done = improved || r.is_some_and(|(st, _)| matches!(st, super::solver::MipStatus::Optimal | super::solver::MipStatus::Infeasible));
        if !done && r.is_some() {
            let (obj, bound) = (self.last_submip_obj, self.last_submip_bound);
            self.subretry.push(Cand { budget: 2.0 * c.budget, nodes: c.nodes.saturating_mul(2), tries: c.tries + 1, obj, bound, ..c });
        }
        true
    }
}
