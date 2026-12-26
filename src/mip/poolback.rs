//! 試作 `ENOMOTO_MIP_POOLBACK=<文字の並び>` (既定は切、analysis/poolback_20261226、利用者の承認): 根のカットのループで選ばれずプールに残り、
//! 今の LP の解が破っているカットを LP に戻す。外側の主の根だけ (サブ MIP・裏のカット・木の写しでは使わない。再スタートの後の根では使う)。
//!
//! 選ばれなかった候補も毎周プールに入るが、既定では次の周の候補に戻らない。nexp-150-20-8-5 では、ループの終わりの LP の解が破っている
//! プールのカット 210 本を足すだけで、根の下界が 63 → 212 になる (analysis/rootjump_20261226)。
//!
//! - `a`: ループが終わった後に、破られたプールのカットを全部足して解き直すのを繰り返す。止めるのは、破れがない・下界が伸びない・
//!   足した LP の手間 ([`crate::ticks`]) の合計がループの LP の手間の合計を超える、のどれか。最適まで解けなかった回は足す前に戻す
//! - `w`: `a` の手間の歯止めの基準を、ループの LP の手間でなく、ループ全体 (LP + 分離) の手間にする。neos-911970 は LP がごく軽く (0.07 秒)、
//!   LP の手間を基準にすると 1 回目の LP が打ち切られて何も戻せない
//! - `r`: ループの各周で、破られたプールのカットを本数の上限・点数の下限と関係なく先に入れる (この周の候補に同じものがあれば候補の側を除く)
//!
//! どちらも新しい決め打ちの値は置かない

use super::lp::{LpStatus, SolveLimits};
use super::lp_api::MipLp;
use super::solver::Solver;

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_POOLBACK").is_some_and(|v| v != "0" && v != "off" && v.contains(c))
}

impl<L: MipLp> Solver<'_, L> {
    /// `a` の本体。`loop_tk` = 歯止めの基準の手間 (ループの LP か、`w` ならループ全体)。`self.lp` は最適まで解けていること。終わりも最適 (そうでなければ偽)
    pub(super) fn poolback_root_end(&mut self, loop_tk: f64) -> bool {
        let m0 = self.p.m;
        let (t0, tk0) = (std::time::Instant::now(), crate::ticks::total());
        let (z0, it0) = (self.lp.objective(), self.lp.total_iterations());
        let (mut z, mut rounds, mut added) = (z0, 0usize, 0usize);
        let why = loop {
            if self.time_up() {
                break "time";
            }
            let left = loop_tk - (crate::ticks::total() - tk0);
            if left <= 0.0 {
                break "work";
            }
            let x = self.lp.col_values();
            let mut viol = self.pool_violated(&x);
            if viol.is_empty() {
                break "no violated cut";
            }
            viol.sort_unstable_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = viol.iter().map(|&(_, k)| (self.cut_pool[k].0.to_vec(), f64::NEG_INFINITY, self.cut_pool[k].1)).collect();
            for &(_, k) in &viol {
                self.pool_age[k] = 0;
            }
            let saved = self.lp.save_state();
            let n0 = self.lp.num_rows();
            self.add_cut_rows(&rows);
            let st = {
                let _b = crate::ticks::budget_guard(left);
                self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() })
            };
            if st != LpStatus::Optimal {
                // 手間を使い切ったか、時間切れか、数値の失敗: 足した行を外して前の最適解に戻す
                let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= n0).collect();
                self.delete_lp_rows(&remove);
                self.lp.restore_state(&saved);
                let st2 = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                if self.params.verbose {
                    eprintln!("MIP: POOLBACK a: round {rounds}: LP with {} pool cuts ended {st:?}; removed them ({st2:?})", rows.len());
                }
                if st2 != LpStatus::Optimal {
                    return false;
                }
                break "LP not solved";
            }
            rounds += 1;
            added += rows.len();
            // 既定の TREE0DROP が、どの LP でも双対値が 0 だった行を木の前に外せるように、ループの周と同じく記録する
            if super::solver::tree0drop_on() {
                self.sync_cut_age();
                let duals = self.lp.row_duals();
                for i in m0..self.lp.num_rows() {
                    let id = self.cut_ids[i - m0];
                    self.root_seen_ids.insert(id);
                    if duals.get(i).is_some_and(|&y| y != 0.0) {
                        self.root_dual_ids.insert(id);
                    }
                }
            }
            let obj = self.lp.objective();
            if self.params.verbose {
                eprintln!("MIP: POOLBACK a: round {rounds}: {} pool cuts, obj {:.10e} -> {:.10e}, LP rows {}", rows.len(), z + self.p.offset, obj + self.p.offset, self.lp.num_rows());
            }
            let gain = obj - z;
            z = obj;
            self.remove_inactive_cuts();
            if self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) != LpStatus::Optimal {
                return false;
            }
            if gain <= 1e-9 * z.abs().max(1.0) {
                break "no gain";
            }
        };
        if self.params.verbose {
            eprintln!(
                "MIP: POOLBACK a: restarts {} stop ({why}): {rounds} rounds, {added} cuts, obj {:.10e} -> {:.10e}, {} LP iters, work {:.3e} of the limit {loop_tk:.3e}, LP rows {} ({:.2}s)",
                self.params.restarts,
                z0 + self.p.offset,
                self.lp.objective() + self.p.offset,
                self.lp.total_iterations() - it0,
                crate::ticks::total() - tk0,
                self.lp.num_rows(),
                t0.elapsed().as_secs_f64()
            );
        }
        true
    }
}
