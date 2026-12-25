//! 診断 `ENOMOTO_MIP_LCGWASTE` (既定は切、解き方は変えない。analysis/lcgwaste_20261207): 木が探したノードのうち、LCG の探索役が
//! それまでに学んだ節 (木に渡さなかったもの・木のプールから消えたものも含めた全部) で刈れたはずのものを数える。
//!
//! - 節の履歴: 探索役が学んだ大域的に正しい節を、長さの上限で落とす前に全部集める ([`super::lcg::Engine::take_hist`])。
//!   1 スレッドは LCGBANK の 1 回ごと、複数スレッドは LCG の専用スレッドの区切りごとに、0 番のスレッドが受け取った時刻で記録する。
//! - 調べ方: 0 番のスレッドがノードを取り出したとき (伝播・LP の前)、ノードの範囲 (大域の境界 + 分枝の変更) を診断用の定義域に置き、
//!   履歴の節だけで (2 watched literal の) 伝播をして矛盾するかを見る。行の伝播はしないので、刈れる数の下からの見積もり。
//!   診断用の定義域の大域の境界は作ったときのまま (後で締まった分は使わない。これも下から)。
//! - ノードの結果: 次にノードを取り出すまでに、閉じた葉 (実行不能・打ち切り以上・LP で刈った) が増えたら閉じた、そうでなければ分枝した
//!   (解が出て閉じたものも閉じたに入る)。そのノードの秒・LP の反復・学んだ節のプールの伝播の秒は、取り出しから次の取り出しまで。
//! - 生かせなかった理由: (i) 刈る節 (矛盾した最後の節) が木のプールにない (渡していない・上書き・年齢で消えた)、(ii) 木のプールにあったのに
//!   刈れていない (伝播が働かなかった: 文字がそろう前に LP を解いた、行と組まないと届かない、など)、(iii) ノードを処理した後に学んだ節で刈れる
//!   (探索の終わりに、取り出したときには刈れなかったノードを全部の履歴で調べ直す)。
//! - 複数スレッドでは 0 番のスレッドのノードだけを調べる。
use super::conflict_pool::{Lit, LitConflictPool};
use super::domain::Domain;
use super::problem::MipProblem;
use super::queue::BoundChange;
use crate::fixhash::HashMap;

/// 診断を使うか
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGWASTE").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

struct Rec {
    /// 取り出したときに刈れなかったノードの分枝の変更 (終わりに調べ直す)
    changes: Option<Vec<(usize, bool, f64)>>,
    depth: u32,
    pop_t: f64,
    end_t: f64,
    secs: f64,
    iters: u64,
    prop: f64,
    closed: bool,
    /// 閉じたうち、打ち切り値 (LP の下界) で閉じた葉が増えた (診断 `ENOMOTO_MIP_LCGPROOF` の分け)
    bound: bool,
    /// 取り出したときに刈れた: (刈る節が木のプールにあったか, その節を学んだ時刻)
    at_pop: Option<(bool, f64)>,
}

/// 0 番のスレッドが持つ診断の状態
pub(crate) struct Waste {
    pool: LitConflictPool,
    learn_t: HashMap<u64, f64>,
    dom: Option<Domain>,
    recs: Vec<Rec>,
    /// 今のノード: (記録の番号, 取り出した時刻, LP の反復, 閉じた葉の数, 伝播の秒, 打ち切り値で閉じた葉の数)
    cur: Option<(usize, f64, u64, u64, f64, u64)>,
    hist_lits: u64,
    /// 木の学んだ節のプールの伝播の秒と回数 (`lit_prop` で足す)
    pub prop_secs: f64,
    pub prop_calls: u64,
    /// 取り出したときに見た刈りの上限と、それが最後に締まった時刻 (0 番のスレッドが見た暫定解の改善)
    last_lim: f64,
    t_inc: f64,
}

impl Waste {
    pub(crate) fn new(p: &MipProblem) -> Self {
        let mut pool = LitConflictPool::new_with(p.n, usize::MAX >> 4, true, false);
        pool.set_max_age(u32::MAX);
        Waste { pool, learn_t: HashMap::default(), dom: None, recs: Vec::new(), cur: None, hist_lits: 0, prop_secs: 0.0, prop_calls: 0, last_lim: f64::INFINITY, t_inc: 0.0 }
    }

    fn dom_mut(&mut self, p: &MipProblem, glo: &[f64], gup: &[f64]) -> &mut Domain {
        if self.dom.is_none() {
            let mut d = Domain::new(p);
            for j in 0..p.n {
                d.tighten_lower(p, j, glo[j]);
                d.tighten_upper(p, j, gup[j]);
            }
            d.infeasible = false;
            d.conflict = None;
            self.dom = Some(d);
        }
        self.dom.as_mut().unwrap()
    }

    /// 探索役が学んだ節を時刻 `t` で履歴に足す
    pub(crate) fn add(&mut self, p: &MipProblem, glo: &[f64], gup: &[f64], clauses: &[Vec<Lit>], t: f64) {
        if clauses.is_empty() {
            return;
        }
        self.dom_mut(p, glo, gup);
        let d = self.dom.as_ref().unwrap();
        for c in clauses {
            if c.is_empty() {
                continue;
            }
            let k = super::conflict_pool::clause_key(c);
            if self.learn_t.contains_key(&k) {
                continue;
            }
            if self.pool.add_import(p, d, c) {
                self.learn_t.insert(k, t);
                self.hist_lits += c.len() as u64;
            }
        }
    }

    /// 分枝の変更 `ch` のノードが履歴の節の伝播で矛盾するか。矛盾したら `Some(最後に矛盾した節)` (定義域が空になった矛盾なら `Some(None)`)
    fn check(&mut self, p: &MipProblem, ch: &[(usize, bool, f64)]) -> Option<Option<Vec<Lit>>> {
        let d = self.dom.as_mut()?;
        let s0 = d.stack_len();
        let mut bad = false;
        for &(j, up, v) in ch {
            if up {
                d.tighten_upper(p, j, v);
            } else {
                d.tighten_lower(p, j, v);
            }
            if d.infeasible {
                bad = true;
                break;
            }
        }
        let r = if bad {
            None
        } else {
            self.pool.last_conflict = None;
            // 締めで定義域が空になった矛盾では最後の節が残らないので、締めに使った節を書き留め、最後のものを刈った節とする
            let mut lastc: Option<Vec<Lit>> = None;
            let mut tg = |c: &super::conflict_pool::Clause, _: &mut Domain| lastc = Some(c.to_vec());
            let r = self.pool.propagate_tag(p, d, s0, Some(&mut tg));
            match r {
                Err(()) => Some(self.pool.last_conflict.take().or(lastc)),
                Ok(_) => None,
            }
        };
        d.backtrack_to(p, s0);
        r
    }

    fn learned_at(&self, c: &Option<Vec<Lit>>) -> f64 {
        c.as_ref().and_then(|c| self.learn_t.get(&super::conflict_pool::clause_key(c)).copied()).unwrap_or(f64::NAN)
    }

    /// 0 番のスレッドがノードを取り出した (前のノードを締めくくってから、このノードを調べる)
    #[allow(clippy::too_many_arguments)]
    /// `lim` は今の刈りの上限
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn begin(&mut self, p: &MipProblem, glo: &[f64], gup: &[f64], changes: &[BoundChange], depth: u32, t: f64, iters: u64, leaves: (u64, u64), lim: f64, tree: &LitConflictPool) {
        self.end(t, iters, leaves);
        if lim < self.last_lim {
            self.last_lim = lim;
            self.t_inc = t;
        }
        self.dom_mut(p, glo, gup);
        let ch: Vec<(usize, bool, f64)> = changes.iter().map(|c| (c.col, c.upper, c.value)).collect();
        let at_pop = if self.learn_t.is_empty() {
            None
        } else {
            self.check(p, &ch).map(|c| {
                // 木のプールは大域的に成り立つ文字を除いて入れる ([`super::solver`] の `add_lit_conflict`) ので、同じく除いて探す
                let in_tree = c.as_ref().is_some_and(|c| {
                    let l: Vec<Lit> = c.iter().copied().filter(|&(j, up, v)| if up { gup[j] > v } else { glo[j] < v }).collect();
                    tree.contains(&l) || tree.contains(c)
                });
                (in_tree, self.learned_at(&c))
            })
        };
        let changes = at_pop.is_none().then_some(ch);
        self.recs.push(Rec { changes, depth, pop_t: t, end_t: t, secs: 0.0, iters: 0, prop: 0.0, closed: false, bound: false, at_pop });
        self.cur = Some((self.recs.len() - 1, t, iters, leaves.0, self.prop_secs, leaves.1));
    }

    /// 今のノードを締めくくる (次の取り出し・探索の終わり)。`leaves` は (閉じた葉の数, そのうち打ち切り値で閉じた数)
    pub(crate) fn end(&mut self, t: f64, iters: u64, leaves: (u64, u64)) {
        if let Some((i, t0, it0, l0, pr0, b0)) = self.cur.take() {
            let r = &mut self.recs[i];
            r.end_t = t;
            r.secs = t - t0;
            r.iters = iters.saturating_sub(it0);
            r.closed = leaves.0 > l0;
            r.bound = leaves.1 > b0;
            r.prop = self.prop_secs - pr0;
        }
    }

    /// 探索の終わり: 取り出したときに刈れなかったノードを全部の履歴で調べ直し、まとめを 1 行で出す
    /// 最後に刈りの上限が締まった (暫定解が良くなった) 後に取り出したノードを別に数える (診断 `ENOMOTO_MIP_LCGPROOF`)
    pub(crate) fn finish(&mut self, p: &MipProblem, t: f64, iters: u64, leaves: (u64, u64), tree: &LitConflictPool) {
        self.end(t, iters, leaves);
        let t_inc = self.t_inc;
        // 最後の暫定解の後: [打ち切り値で閉じた, 実行不能で閉じた, 分枝した] × [全部, 取り出したときに LCG の節で刈れた, 後で学んだ節で刈れる]
        let mut aft = [[0u64; 3]; 3];
        // [閉じた, 分枝した] × [全部, (i), (ii), (iii)] × [数, 重み, 秒, 反復, 伝播の秒]、遅れの和 [(i)+(ii) の閉じた時刻 − 学んだ時刻, (iii) の学んだ時刻 − 取り出した時刻] と数
        let mut a = [[[0f64; 5]; 4]; 2];
        let mut gap = [[0f64; 2]; 2];
        let recs = std::mem::take(&mut self.recs);
        for r in &recs {
            let k = usize::from(!r.closed);
            let cat = match r.at_pop {
                Some((false, _)) => 1,
                Some((true, _)) => 2,
                None => match r.changes.as_ref().filter(|_| self.dom.is_some()).and_then(|ch| self.check(p, ch)) {
                    Some(c) => {
                        let lt = self.learned_at(&c);
                        if lt.is_finite() {
                            gap[1][0] += lt - r.pop_t;
                            gap[1][1] += 1.0;
                        }
                        3
                    }
                    None => 0,
                },
            };
            if let Some((_, lt)) = r.at_pop {
                if lt.is_finite() {
                    gap[0][0] += r.end_t - lt;
                    gap[0][1] += 1.0;
                }
            }
            if r.pop_t >= t_inc {
                let k3 = if !r.closed { 2 } else if r.bound { 0 } else { 1 };
                aft[k3][0] += 1;
                match cat {
                    1 | 2 => aft[k3][1] += 1,
                    3 => aft[k3][2] += 1,
                    _ => {}
                }
            }
            let w = crate::mip::half_pow(r.depth as i32);
            let cats: &[usize] = if cat == 0 { &[0] } else { &[0, cat] };
            for &c in cats {
                let v = &mut a[k][c];
                v[0] += 1.0;
                v[1] += w;
                v[2] += r.secs;
                v[3] += r.iters as f64;
                v[4] += r.prop;
            }
        }
        let fmt = |v: &[f64; 5]| format!("[{}, {:.4e}, {:.3}, {}, {:.3}]", v[0] as u64, v[1], v[2], v[3] as u64, v[4]);
        let cls = |k: usize| format!("{{\"all\": {}, \"i_not_in_pool\": {}, \"ii_in_pool\": {}, \"iii_learned_later\": {}}}", fmt(&a[k][0]), fmt(&a[k][1]), fmt(&a[k][2]), fmt(&a[k][3]));
        let n_hist = self.learn_t.len();
        eprintln!(
            "LCGWASTE: {{\"hist\": {}, \"hist_len_avg\": {:.2}, \"closed\": {}, \"branched\": {}, \"gap_avail_to_closed_avg\": {:.3}, \"gap_n\": {}, \"gap_pop_to_learned_avg\": {:.3}, \"gap_later_n\": {}, \"tree_pool_live\": {}, \"tree_pool_cap\": {}, \"tree_pool_aged_out\": {}, \"tree_pool_overwritten\": {}, \"tree_pool_lcg_added\": {}, \"tree_pool_lcg_used\": {}, \"tree_prop_secs\": {:.3}, \"tree_prop_calls\": {}, \"nodes\": {}, \"t_inc\": {:.3}, \"after_inc\": {{\"bound\": {:?}, \"infeas\": {:?}, \"branched\": {:?}}}}}",
            n_hist,
            if n_hist > 0 { self.hist_lits as f64 / n_hist as f64 } else { 0.0 },
            cls(0),
            cls(1),
            if gap[0][1] > 0.0 { gap[0][0] / gap[0][1] } else { 0.0 },
            gap[0][1] as u64,
            if gap[1][1] > 0.0 { gap[1][0] / gap[1][1] } else { 0.0 },
            gap[1][1] as u64,
            tree.len(),
            tree.cap(),
            tree.removed,
            tree.overwritten,
            tree.lcg_stats[2],
            tree.lcg_used_n,
            self.prop_secs,
            self.prop_calls,
            recs.len(),
            t_inc,
            aft[0],
            aft[1],
            aft[2]
        );
    }
}
