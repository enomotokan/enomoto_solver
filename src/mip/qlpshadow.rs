//! 診断 `ENOMOTO_MIP_QLPSHADOW=<k>` (既定は切、道筋は変えない、analysis/queuelp_20261226 の 2 つ目の調べ):
//! 待ち行列から取ったノードの最初の LP の反復が、何から来ているかを影の求解で数える。
//! k 回に 1 回のノードで、分枝の直後の LP の写し (行・列の境界・基底・DSE の重み) と、強分枝で最適まで解けた子の終わりの基底を取っておき、
//! その子が待ち行列から出てきたとき、本物の LP の直前に、行と境界・出発の基底を入れ替えた写しを解いて反復と時間を出す
//! (1 ノード 1 行の `QLPS`)。手間の時計と次の 1 回だけの印は影の前に戻す。1 スレッドの主の木だけ。

use super::lp::{Basis, LpStatus, SolveLimits, VarStatus};
use super::lp_api::MipLp;
use super::queue::BoundChange;
use std::rc::Rc;
use std::time::{Duration, Instant};

/// 何回に 1 回見るか (0 なら切)
pub(super) fn period() -> u64 {
    env_str!("ENOMOTO_MIP_QLPSHADOW").and_then(|v| v.parse().ok()).unwrap_or(0)
}

/// 基底と DSE の重み・そのときのカットの行の番号
#[derive(Clone)]
pub(super) struct Start {
    pub b: Basis,
    pub dse: Option<Vec<(u32, f32)>>,
    pub ids: Rc<Vec<u64>>,
}

/// 分枝の直後の写し
pub(super) struct Save<L> {
    lp: L,
    start: Start,
    /// 強分枝の子 (下、上) の終わりの基底 (最適まで解けたもの) と反復
    sb: [Option<(Start, u64)>; 2],
    /// 強分枝でその列の子を解いたか (最適まで解けなくても)
    sb_tried: [bool; 2],
    node: u64,
}

pub(super) struct Qs<L> {
    k: u64,
    count: u64,
    /// 今のノードを見るか
    pub due: bool,
    /// 今のノードの強分枝の子: (列, 上か, 最適なら終わりの基底, 反復)
    sb: Vec<(usize, bool, Option<Start>, u64)>,
    map: crate::fixhash::HashMap<u64, Rc<Save<L>>>,
    /// 上限で取っておかなかった数
    skipped: u64,
    /// 取り出したときの、直前に解いた LP の基底
    prev: Option<Start>,
}

/// 分枝の並びの鍵
pub(super) fn key<'a>(ch: impl Iterator<Item = &'a BoundChange>) -> u64 {
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for c in ch {
        for v in [c.col as u64, c.upper as u64, c.value.to_bits()] {
            h = (h ^ v).wrapping_mul(0x0000_0100_0000_01b3).rotate_left(23);
        }
    }
    h
}

/// `s` の基底と重みを、カットの番号で今の行 (元の行 `m0` 本 + `ids`) に写す (今だけの行は基底)。(写した基底, 重み, 基底変数の数の余り)
fn map_start(s: &Start, m0: usize, ids: &[u64]) -> (Basis, Vec<(u32, f32)>, i64) {
    let n = s.b.col.len();
    let at: crate::fixhash::HashMap<u64, usize> = s.ids.iter().enumerate().map(|(k, &id)| (id, m0 + k)).collect();
    let mut row = s.b.row[..m0].to_vec();
    let mut to = vec![usize::MAX; s.b.row.len()];
    (0..m0).for_each(|i| to[i] = i);
    for (k, id) in ids.iter().enumerate() {
        match at.get(id) {
            Some(&r) if r < s.b.row.len() => {
                to[r] = m0 + k;
                row.push(s.b.row[r]);
            }
            _ => row.push(VarStatus::Basic),
        }
    }
    let dse = s.dse.iter().flatten().filter_map(|&(v, w)| {
        let v = v as usize;
        if v < n { Some((v as u32, w)) } else { to.get(v - n).filter(|&&r| r != usize::MAX).map(|&r| ((n + r) as u32, w)) }
    });
    let dse = dse.collect();
    let nb = s.b.col.iter().chain(row.iter()).filter(|&&x| x == VarStatus::Basic).count() as i64 - row.len() as i64;
    (Basis { col: s.b.col.clone(), row }, dse, nb)
}

impl<L: MipLp> Qs<L> {
    pub fn new() -> Option<Self> {
        let k = period();
        (k > 0).then(|| Qs { k, count: 0, due: false, sb: Vec::new(), map: Default::default(), skipped: 0, prev: None })
    }

    fn start_of(lp: &L, ids: &[u64]) -> Start {
        Start { b: lp.basis(), dse: lp.dse_snapshot(), ids: Rc::new(ids.to_vec()) }
    }

    /// 強分枝の子を解いた直後
    pub fn note_sb(&mut self, lp: &L, ids: &[u64], j: usize, up: bool, st: LpStatus, iters: u64) {
        if self.due {
            let s = (st == LpStatus::Optimal).then(|| Self::start_of(lp, ids));
            self.sb.push((j, up, s, iters));
        }
    }

    /// 分枝の直後: 2 つの子の鍵で写しを取っておく (取っておく数の上限は 1500 組)
    pub fn save(&mut self, lp: &L, ids: &[u64], j: usize, keys: [u64; 2], node: u64) {
        let take = |up: bool| self.sb.iter().rev().find(|e| e.0 == j && e.1 == up);
        if self.due && self.map.len() < 3000 {
            let sb = [false, true].map(|u| take(u).and_then(|e| e.2.clone().map(|s| (s, e.3))));
            let sb_tried = [false, true].map(|u| take(u).is_some());
            let s = Rc::new(Save { lp: lp.clone(), start: Self::start_of(lp, ids), sb, sb_tried, node });
            for k in keys {
                self.map.insert(k, s.clone());
            }
        } else if self.due {
            self.skipped += 1;
        }
    }

    /// 取り出した直後 (基底を置く前)
    pub fn popped(&mut self, lp: &L, ids: &[u64], k: u64) {
        self.prev = self.map.contains_key(&k).then(|| Self::start_of(lp, ids));
    }

    /// ノードの最初の LP の直前。`queue`: 待ち行列から取ったノードか。影を解いたら結果の行の前半を返す
    #[allow(clippy::too_many_arguments)]
    pub fn before_lp(&mut self, lp: &L, ids: &[u64], m0: usize, k: u64, c: Option<&BoundChange>, queue: bool, lim: SolveLimits, node: u64, depth: usize) -> Option<String> {
        use crate::simplex::slope_intercept_dual::{set_tl_flags, tl_flags};
        self.count += 1;
        self.due = self.count % self.k == 0;
        self.sb.clear();
        let prev = self.prev.take();
        let s = self.map.remove(&k)?;
        let c = c.filter(|_| queue)?;
        let (tk, fl) = (crate::ticks::snap(), tl_flags());
        let n = s.start.b.col.len();
        let mut out = format!("QLPS node {node} depth {depth} age {} rows {} saved_rows {}", node - s.node, lp.num_rows(), s.lp.num_rows());
        let mut run = |name: &str, mut w: L, warm: Option<bool>| -> (L, bool) {
            set_tl_flags(match warm {
                None => fl,
                Some(true) => (fl & !0x06) | 0x02,
                Some(false) => fl & !0x06,
            });
            let (i0, t0) = (w.total_iterations(), Instant::now());
            let st = w.solve(&SolveLimits { deadline: Some(t0 + Duration::from_secs(20)), ..lim });
            let us = t0.elapsed().as_micros();
            let r = match st {
                LpStatus::Optimal => 'o',
                LpStatus::Infeasible => 'i',
                LpStatus::ObjectiveBound => 'c',
                _ => 'x',
            };
            out += &format!(" {name} {}/{us}/{r}", w.total_iterations() - i0);
            (w, st == LpStatus::Optimal)
        };
        let branch = |w: &mut L| {
            let (lo, up) = w.col_bounds(c.col);
            if c.upper { w.set_col_bounds(c.col, lo, c.value) } else { w.set_col_bounds(c.col, c.value, up) }
        };
        // 今のまま
        run("k0", lp.clone(), None);
        // 保存した LP: そのまま / 分枝だけ / 今の境界
        run("p0", s.lp.clone(), Some(true));
        let mut w = s.lp.clone();
        branch(&mut w);
        let end = run("p1", w, Some(true)).0;
        let mut w = s.lp.clone();
        for j in 0..n {
            let (l, u) = lp.col_bounds(j);
            if w.col_bounds(j) != (l, u) {
                w.set_col_bounds(j, l, u);
            }
        }
        run("p2", w, Some(true));
        // 今の行に、保存した境界 + 分枝
        let mut w = lp.clone();
        for j in 0..n {
            let (l, u) = s.lp.col_bounds(j);
            if w.col_bounds(j) != (l, u) {
                w.set_col_bounds(j, l, u);
            }
        }
        branch(&mut w);
        run("q1", w, None);
        // 出発の基底を替える
        let mut with = |name: &str, st: &Start, nbhint: bool| -> i64 {
            let (b, d, over) = map_start(st, m0, ids);
            let mut w = lp.clone();
            if nbhint { w.set_basis_nb(&b, &[c.col]) } else { w.set_basis(&b) }
            if !d.is_empty() {
                w.set_dse_vars(&d);
            }
            run(name, w, Some(!d.is_empty()));
            over
        };
        let mut ov = [0i64; 4];
        ov[0] = with("nb", &s.start, true);
        ov[1] = with("id", &Self::start_of(&end, &s.start.ids), false);
        let side = usize::from(!c.upper);
        if let Some((sb, _)) = &s.sb[side] {
            ov[2] = with("sb", sb, false);
        }
        if let Some(p) = &prev {
            ov[3] = with("pv", p, false);
        }
        // 保存した基底で効いていたのに今の LP にないカットを足し直す
        let have: std::collections::BTreeSet<u64> = ids.iter().copied().collect();
        let miss: Vec<usize> = s.start.ids.iter().enumerate().filter(|&(k, id)| s.start.b.row[m0 + k] != VarStatus::Basic && !have.contains(id)).map(|(k, _)| k).collect();
        if !miss.is_empty() {
            let mut w = lp.clone();
            let rows: Vec<_> = miss.iter().map(|&k| { let (l, u) = s.lp.row_bounds(m0 + k); (s.lp.row(m0 + k), l, u) }).collect();
            w.add_rows(&rows);
            let mut ids2 = ids.to_vec();
            ids2.extend(miss.iter().map(|&k| s.start.ids[k]));
            let (b, d, _) = map_start(&s.start, m0, &ids2);
            w.set_basis(&b);
            w.set_dse_vars(&d);
            run("rs", w, Some(true));
        }
        // 子の終わりの基底で効いていて今の LP にないカットも足し直す (写しの行は保存した LP から)
        let sb_start = s.sb[side].as_ref().map(|e| &e.0);
        for (name, st) in [("ir", Some(&Self::start_of(&end, &s.start.ids))), ("sr", sb_start)] {
            let Some(st) = st else { continue };
            let miss: Vec<usize> = st.ids.iter().enumerate().filter(|&(k, id)| st.b.row[m0 + k] != VarStatus::Basic && !have.contains(id)).map(|(k, _)| k).collect();
            let mut w = lp.clone();
            let mut ids2 = ids.to_vec();
            if !miss.is_empty() {
                let rows: Vec<_> = miss.iter().map(|&k| { let (l, u) = s.lp.row_bounds(m0 + k); (s.lp.row(m0 + k), l, u) }).collect();
                w.add_rows(&rows);
                ids2.extend(miss.iter().map(|&k| st.ids[k]));
            }
            let (b, d, _) = map_start(st, m0, &ids2);
            w.set_basis(&b);
            w.set_dse_vars(&d);
            run(name, w, Some(true));
        }
        // 保存した後に加わったカットを外して解き、破れたものだけ足して解き直す (破れがなくなるまで)。`lv` は 1 つ目、`l1`・`l2`… は続き
        {
            let olds: std::collections::BTreeSet<u64> = s.start.ids.iter().copied().collect();
            let mr = lp.num_rows();
            let rm: Vec<bool> = (0..mr).map(|i| i >= m0 && !olds.contains(&ids[i - m0])).collect();
            let mut pend: Vec<_> = (m0..mr).filter(|&i| rm[i]).map(|i| { let (l, u) = lp.row_bounds(i); (lp.row(i), l, u) }).collect();
            let mut w = lp.clone();
            w.delete_rows(&rm);
            let ids2: Vec<u64> = ids.iter().copied().filter(|id| olds.contains(id)).collect();
            let (b, d, _) = map_start(&s.start, m0, &ids2);
            w.set_basis(&b);
            w.set_dse_vars(&d);
            let (mut w, mut opt) = run("lv", w, Some(true));
            for r in 1..30 {
                if !opt || pend.is_empty() {
                    break;
                }
                let x = w.col_values();
                let (bad, rest): (Vec<_>, Vec<_>) = pend.into_iter().partition(|(c, l, u)| {
                    let a: f64 = c.iter().map(|&(j, v)| v * x[j]).sum();
                    a > *u + 1e-6 || a < *l - 1e-6
                });
                pend = rest;
                if bad.is_empty() {
                    break;
                }
                w.add_rows(&bad);
                (w, opt) = run(&format!("l{r}:{}", bad.len()), w, Some(true));
            }
        }
        let old: std::collections::BTreeSet<u64> = s.start.ids.iter().copied().collect();
        let added = ids.iter().filter(|id| !old.contains(id)).count();
        let nbd = (0..n).filter(|&j| lp.col_bounds(j) != s.lp.col_bounds(j)).count();
        out += &format!(" miss {} added {added} bounds {nbd} over {},{},{},{} sbtried {} sbit {}", miss.len(), ov[0], ov[1], ov[2], ov[3], s.sb_tried[side] as u8, s.sb[side].as_ref().map_or(-1, |e| e.1 as i64));
        set_tl_flags(fl);
        crate::ticks::restore(&tk);
        Some(out)
    }
}

impl<L> Drop for Qs<L> {
    fn drop(&mut self) {
        eprintln!("QLPS_LEFT {} skipped {}", self.map.len(), self.skipped);
    }
}
