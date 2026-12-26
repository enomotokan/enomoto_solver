//! 試作 `ENOMOTO_MIP_SUBDUP=<文字の並び>` (既定は切、analysis/subdup_20261226): 外側の求解で、前に解いたサブ MIP と同じ問題を解き直さない。
//!
//! 同じ問題の解き直しは既定でも起きる (k1mushroom の根の被約費用と LP face、supportcase7 の RENS と RINS、snp-02-004-104 の木の ALNS-CP)。
//! `ENOMOTO_MIP_HEUR1T` の `d` (1 スレッドの外側の根だけ、hash だけで見る) を、木の中と複数スレッドにも使える形に広げたもの。
//!
//! - `a`: 前に最後まで解けた問題。打ち切り値が同じか、実行不能だったなら厳しくなっても、最適だったなら前の下界以下まで厳しくなったときに省く
//!   (目的が元のままの最適解は、外側の暫定解がそれ以上に良いことも確かめる。違えば解く)
//! - `b`: 上限で止まった問題。打ち切り値・種・渡す基底と擬似費用が同じで、上限が増えていないときに省く (求解に渡すものが全部同じ = 同じ結果になる)
//! - `c`: 上限で止まり、しかも 0 ノードで終わった問題は、渡す基底と擬似費用が違っても省く (打ち切り値・種・上限の条件は `b` と同じ)
//! - `d`: 診断。上の条件に当たっても解き、当たったことだけをログに出す
//!
//! 問題は、元の問題 (この求解の [`Solver::p`]) との差だけで持つ: 境界の違う列、加えた行、目的・整数性の違う列。元の行が 1 本でも違うサブ MIP は扱わない。
//! hash が合っても中身を全部比べる。控えは求解 (スレッドごと・再スタートごと) に 1 つなので、列の番号付けが違う問題とは混ざらず、
//! スレッドの間の奪い合いもない (別のスレッドが解いた分は見えない)。控えの要素の合計は元の問題の非零 + 列の数までで、超えたら古い順に捨てる。
//!
//! 省いたときは、前の回の状態をそのまま返す (呼び手の次の手 — 固定率・近傍の大きさ・ノード上限を上げた解き直し — は解き直したときと同じになる)。
//! 木の ALNS-CP では、近傍の大きさだけを動かして回数・成果には数えず、その回は残りの探し方に番を回す ([`Solver::alns`])

use super::lp::VarStatus;
use super::problem::MipProblem;
use super::solver::{MipParams, MipStatus};
use std::collections::VecDeque;
use std::hash::{Hash, Hasher};

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SUBDUP").is_some_and(|v| v != "0" && v != "off")
}

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_SUBDUP").is_some_and(|v| v.contains(c))
}

/// サブ MIP の問題 (元の問題との差だけ)
#[derive(PartialEq)]
struct Diff {
    /// 境界が元の問題と違う列 (列, 下限, 上限)
    bounds: Vec<(u32, f64, f64)>,
    /// 加えた行 (係数, 下限, 上限)
    rows: Vec<(Vec<(usize, f64)>, f64, f64)>,
    /// 目的の係数が違う列
    cost: Vec<(u32, f64)>,
    /// 整数性が違う列
    is_int: Vec<u32>,
    offset: f64,
}

impl Diff {
    /// 元の行が違えば `None`
    fn new(p: &MipProblem, s: &MipProblem) -> Option<Diff> {
        if s.n != p.n || s.m < p.m || s.sense_sign != p.sense_sign || s.rows[..p.m] != p.rows[..] || s.row_lo[..p.m] != p.row_lo[..] || s.row_up[..p.m] != p.row_up[..] {
            return None;
        }
        // (+ 0.0 で -0.0 を 0.0 にそろえる。同じ固定でも 0 の符号が違うことがある)
        Some(Diff {
            bounds: (0..p.n).filter(|&j| s.col_lo[j] != p.col_lo[j] || s.col_up[j] != p.col_up[j]).map(|j| (j as u32, s.col_lo[j] + 0.0, s.col_up[j] + 0.0)).collect(),
            rows: (p.m..s.m).map(|i| (s.rows[i].clone(), s.row_lo[i] + 0.0, s.row_up[i] + 0.0)).collect(),
            cost: (0..p.n).filter(|&j| s.cost[j] != p.cost[j]).map(|j| (j as u32, s.cost[j] + 0.0)).collect(),
            is_int: (0..p.n).filter(|&j| s.is_int[j] != p.is_int[j]).map(|j| j as u32).collect(),
            offset: s.offset,
        })
    }

    fn key(&self) -> u64 {
        let mut h = std::collections::hash_map::DefaultHasher::new();
        for &(j, l, u) in &self.bounds {
            (j, l.to_bits(), u.to_bits()).hash(&mut h);
        }
        for (r, l, u) in &self.rows {
            for &(j, a) in r {
                (j, (a + 0.0).to_bits()).hash(&mut h);
            }
            (r.len(), l.to_bits(), u.to_bits()).hash(&mut h);
        }
        for &(j, c) in &self.cost {
            (j, c.to_bits()).hash(&mut h);
        }
        self.is_int.hash(&mut h);
        (self.bounds.len(), self.rows.len(), self.cost.len(), self.offset.to_bits()).hash(&mut h);
        h.finish()
    }

    /// 控えの大きさ (要素の数)
    fn size(&self) -> usize {
        self.bounds.len() + self.rows.iter().map(|r| r.0.len() + 1).sum::<usize>() + self.cost.len() + self.is_int.len()
    }
}

/// 求解に渡すもの (問題のほか)
pub(crate) struct Limits {
    pub cutoff: f64,
    pub node_limit: u64,
    /// 手間の期限までの残り (なければ無限大)
    pub ticks: f64,
    pub time_limit: f64,
    pub seed: u64,
    /// 外側の根のサブ MIP か (成果連動の打ち切りなど、根だけの決まりがある)・ギャップ・サブ MIP の設定の印
    pub kind: (bool, u64, u64, bool, bool, u64),
    pub basis: u64,
    pub pc: u64,
}

impl Limits {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn new(params: &MipParams, root: bool, hs_drop: u64, r0: bool, iter_cap: u64, ticks: f64, basis: Option<&[VarStatus]>, pc: u64) -> Limits {
        let mut h = std::collections::hash_map::DefaultHasher::new();
        if let Some(b) = basis {
            b.iter().for_each(|s| (*s as u8).hash(&mut h));
        }
        Limits {
            cutoff: params.cutoff,
            node_limit: params.node_limit,
            ticks,
            time_limit: params.time_limit,
            seed: params.seed,
            kind: (root, params.rel_gap.to_bits(), hs_drop, r0, params.fc_submip, iter_cap),
            basis: h.finish(),
            pc,
        }
    }
}

/// 解いた結果のうち、省いたときに呼び手へ返すもの
#[derive(Clone, Copy)]
pub(crate) struct Outcome {
    pub status: MipStatus,
    pub nodes: u64,
    pub bound: f64,
    pub objective: Option<f64>,
    pub full_nodes: bool,
    pub nosol_timeout: bool,
    pub root_undone: bool,
    /// 使った手間 (別スレッドで解いている分は 0)
    pub work: f64,
}

struct Entry {
    key: u64,
    diff: Diff,
    lim: Limits,
    out: Outcome,
    label: &'static str,
}

#[derive(Default)]
pub(crate) struct Store {
    list: VecDeque<Entry>,
    size: usize,
    /// 今解いているサブ MIP (結果を待って控えに入れる)
    pending: Option<(u64, Diff, Limits)>,
    /// 直前のサブ MIP を省いたか ([`super::solver::Solver::alns`] が見る)
    pub skipped: bool,
    /// (見た数, `a`・`b`・`c` に当たった数, 省いた手間の見込み)
    pub stats: (u64, [u64; 3], f64),
}

/// 前の回の結果 `e` があれば、今の `lim` では解かなくてよいか。当たった文字を返す。`inc` は外側の暫定解の目的値 (目的が元のままのときだけ使う)
fn covers(e: &Limits, out: &Outcome, same_obj: bool, lim: &Limits, inc: Option<f64>) -> Option<char> {
    let same_cut = lim.cutoff == e.cutoff;
    match out.status {
        MipStatus::Infeasible => (lim.cutoff <= e.cutoff).then_some('a'),
        MipStatus::Optimal => {
            let done = same_cut || (lim.cutoff < e.cutoff && lim.cutoff <= out.bound);
            // 最適解が外側に渡っていなければ (受け入れの検査で落ちたなど) 解き直す
            let have = !same_obj || matches!((inc, out.objective), (Some(a), Some(b)) if a <= b + 1e-9 * b.abs().max(1.0));
            (done && have).then_some('a')
        }
        MipStatus::TimeLimit | MipStatus::NodeLimit | MipStatus::NotSolved => {
            if !same_cut || lim.seed != e.seed || lim.kind != e.kind || lim.node_limit > e.node_limit {
                return None;
            }
            // ノードの上限で止まったなら時間・手間の上限は効いていない。ほかは、手間の期限があればそれを、なければ時間の上限を比べる
            // (手間の期限は区切りでしか見ないので少し超えて止まる。前の回が使った手間までなら、期限が延びても同じ区切りで止まる)
            let grown = out.status != MipStatus::NodeLimit && if e.ticks.is_finite() || lim.ticks.is_finite() { lim.ticks > e.ticks.max(out.work) } else { lim.time_limit > e.time_limit };
            if grown {
                None
            } else if lim.basis == e.basis && lim.pc == e.pc {
                Some('b')
            } else if out.status != MipStatus::NotSolved && out.nodes == 0 {
                Some('c')
            } else {
                None
            }
        }
        _ => None,
    }
}

impl Store {
    /// サブ MIP `s` を解く前に呼ぶ。省いてよければ (文字, 前の結果, 前の札) を返す。省かないなら、解いた後の [`Store::finish`] を待つ
    pub(crate) fn look(&mut self, p: &MipProblem, s: &MipProblem, lim: Limits, inc: Option<f64>) -> Option<(char, Outcome, &'static str)> {
        self.pending = None;
        let diff = Diff::new(p, s)?;
        self.stats.0 += 1;
        let key = diff.key();
        let same_obj = diff.cost.is_empty() && diff.offset == p.offset;
        let hit = self.list.iter().rev().filter(|e| e.key == key && e.diff == diff).find_map(|e| covers(&e.lim, &e.out, same_obj, &lim, inc).filter(|&c| has(c)).map(|c| (c, e.out, e.label)));
        if let Some((c, o, _)) = &hit {
            self.stats.1[(*c as u8 - b'a') as usize] += 1;
            self.stats.2 += o.work;
            if !has('d') {
                return hit;
            }
        }
        self.pending = Some((key, diff, lim));
        hit
    }

    /// 解いた結果を控える (同じ問題の前の控えは置き換える)。`cap` は控えの要素の合計の上限
    pub(crate) fn finish(&mut self, out: Outcome, label: &'static str, cap: usize) {
        let Some((key, diff, lim)) = self.pending.take() else { return };
        if let Some(k) = self.list.iter().position(|e| e.key == key && e.diff == diff) {
            if let Some(e) = self.list.remove(k) {
                self.size -= e.diff.size();
            }
        }
        self.size += diff.size();
        self.list.push_back(Entry { key, diff, lim, out, label });
        while self.size > cap && self.list.len() > 1 {
            if let Some(e) = self.list.pop_front() {
                self.size -= e.diff.size();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lim(cutoff: f64, nodes: u64, ticks: f64, basis: u64) -> Limits {
        Limits { cutoff, node_limit: nodes, ticks, time_limit: 10.0, seed: 1, kind: (false, 0, 0, false, false, 0), basis, pc: 0 }
    }
    fn out(status: MipStatus, nodes: u64, objective: Option<f64>, bound: f64) -> Outcome {
        Outcome { status, nodes, bound, objective, full_nodes: false, nosol_timeout: false, root_undone: false, work: 1.0 }
    }

    #[test]
    fn covers_only_when_nothing_new_can_come_out() {
        let e = lim(10.0, 500, 1e9, 7);
        let inf = out(MipStatus::Infeasible, 3, None, f64::INFINITY);
        // 実行不能: 打ち切り値が同じか厳しければ省く。緩めば解く
        assert_eq!(covers(&e, &inf, true, &lim(10.0, 900, 9e9, 0), None), Some('a'));
        assert_eq!(covers(&e, &inf, true, &lim(9.0, 900, 9e9, 0), None), Some('a'));
        assert_eq!(covers(&e, &inf, true, &lim(11.0, 500, 1e9, 7), None), None);
        // 最適: 解が外側に渡っていて、打ち切り値が同じか前の下界以下なら省く。間 (ギャップの中) なら解く
        let opt = out(MipStatus::Optimal, 3, Some(8.0), 7.9);
        assert_eq!(covers(&e, &opt, true, &lim(10.0, 500, 1e9, 7), Some(8.0)), Some('a'));
        assert_eq!(covers(&e, &opt, true, &lim(7.9, 500, 1e9, 7), Some(8.0)), Some('a'));
        assert_eq!(covers(&e, &opt, true, &lim(7.95, 500, 1e9, 7), Some(8.0)), None);
        assert_eq!(covers(&e, &opt, true, &lim(10.0, 500, 1e9, 7), Some(9.0)), None);
        assert_eq!(covers(&e, &opt, true, &lim(10.0, 500, 1e9, 7), None), None);
        // 上限で止まった: 打ち切り値が同じで上限が増えていないときだけ。基底が違えば 0 ノードのときだけ
        let tl = out(MipStatus::TimeLimit, 5, None, f64::NEG_INFINITY);
        assert_eq!(covers(&e, &tl, true, &lim(10.0, 500, 1e9, 7), None), Some('b'));
        assert_eq!(covers(&e, &tl, true, &lim(10.0, 500, 2e9, 7), None), None);
        assert_eq!(covers(&e, &Outcome { work: 1.1e9, ..tl }, true, &lim(10.0, 500, 1.05e9, 7), None), Some('b'));
        assert_eq!(covers(&e, &tl, true, &lim(10.0, 600, 1e9, 7), None), None);
        assert_eq!(covers(&e, &tl, true, &lim(9.0, 500, 1e9, 7), None), None);
        assert_eq!(covers(&e, &tl, true, &lim(10.0, 500, 1e9, 8), None), None);
        assert_eq!(covers(&e, &out(MipStatus::TimeLimit, 0, None, 0.0), true, &lim(10.0, 500, 1e9, 8), None), Some('c'));
        // 別スレッドで解いている途中 (0 ノードの控え) は、渡すものが全部同じときだけ
        assert_eq!(covers(&e, &out(MipStatus::NotSolved, 0, None, 0.0), true, &lim(10.0, 500, 1e9, 8), None), None);
    }
}
