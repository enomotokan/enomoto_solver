//! 診断 `ENOMOTO_MIP_PROOFSHADOW=1` (既定は切、analysis/dynparam_20261223/proofpool.md): 双対証明の溜めの大きさを変えたら、使われる証明が
//! どれだけ増減したかを、走らせ直さずに数える。溜めと同じ入れ方・捨て方 (分類ごとの FIFO + clock 法の年齢、非零の上限) の影の溜めを、
//! 上限の 1/4・1/2・1・2・4 倍の 5 つと、下の貸し借りの規則の 3 つ持ち、ノードごとの証明の評価 (`apply_dual_proofs`) の始めの境界で、それぞれが刈るか・締めるかを
//! 自分の写しだけで求める。道筋・手間の時計は変えない (境界も溜めも読むだけ)。外側の求解だけ。[`Shadow`] を捨てるときに `PROOFSHADOW {...}` を 1 行出す。

use std::collections::VecDeque;

/// 影の溜めの数と、上限に掛ける倍率 (分子は 4 分の 1 単位)
const NS: usize = 8;
const Q: [usize; NS] = [1, 2, 4, 8, 16, 4, 16, 4];
/// 今の決まり (上限だけ) の溜めの数。[`NR`] 以降は、上限に加えて貸し借り (ski-rental) の規則で捨てる: 最後に使われてから持った手間
/// (差分の更新でたどった項 + 呼び出しごとの 1 回の調べ) が、作った手間 (その証明を生んだ LP と解析の手間の時計) を超えたら捨てる。
/// 5 = 上限 1 倍、6 = 上限 4 倍、7 = 上限 1 倍で「使われた」を刈りだけにしたもの
const NR: usize = 5;
/// 今の大きさの番号
const DEF: usize = 2;
/// 使われた間隔の区切り (足した本数 ÷ 上限): 1/16・1/8・1/4・1/2・1・2・4 以下、それより上
const NB: usize = 8;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_PROOFSHADOW").is_some_and(|v| !v.is_empty() && v != "0")
}

struct Row {
    c: Vec<(usize, f64)>,
    keys: Vec<f64>,
    konst: f64,
    obj: bool,
    /// 取り込んだもの
    imp: bool,
    /// どの影の溜めにあるか・使われた印 (溜めごとの 1 ビット)
    mask: u8,
    refs: u8,
    /// 今の境界での最小活動量の有限な部分と無限の項の数
    act: f64,
    ninf: i32,
    /// 最も大きい溜めで最後に使われた (または足した) ときの足した本数の数え
    last: u64,
    /// 今の大きさの溜めで使われた回数
    uses: u32,
    /// 作った手間・規則の溜めごとの、最後に使われてから持った手間 (手間の時計の単位)
    build: f64,
    hold: [f64; NS - NR],
}

#[derive(Default)]
pub(crate) struct Shadow {
    rows: Vec<Row>,
    dead: usize,
    fifo: [[VecDeque<usize>; 2]; NS],
    nnz: [usize; NS],
    /// 溜めの分類ごとの本数 (`fifo` には規則で捨てたものが残る)
    cnt: [[usize; 2]; NS],
    /// 前の区切り (評価の終わり・足した所) の手間の時計
    mark: f64,
    /// 前に足したときの、伝播のほかの手間の生の数と、そのときの作った手間
    lp_mark: u64,
    last_build: f64,
    /// 規則で捨てた本数・作った手間の和
    evict_rule: [u64; NS],
    build_sum: f64,
    idx: [Vec<Vec<(usize, f64)>>; 2],
    lo: Vec<f64>,
    up: Vec<f64>,
    dd: Vec<(f64, i32, bool)>,
    n: usize,
    cap: usize,
    adds: u64,
    calls: u64,
    evict_cap: [u64; NS],
    evict_nnz: [u64; NS],
    /// 今の大きさの溜めから捨てたうち、一度も使われなかった本数
    evict_unused: u64,
    pruned: [u64; NS],
    gain: [u64; NS],
    loss: [u64; NS],
    tight: [u64; NS],
    /// どちらも刈らず、今の大きさより多く / 少なく締めたノードの数
    tmore: [u64; NS],
    tless: [u64; NS],
    /// 手間: 差分の更新でたどった索引の項の数、溜めにある証明の数の和 (呼び出しごと)
    work: [u64; NS],
    live: [u64; NS],
    live_nnz: [u64; NS],
    /// 使われた間隔の分布 ([刈り, 締め])
    age: [[u64; NB]; 2],
    /// 本物の評価との食い違い: [両方刈った, 影だけ, 本物だけ, どちらも刈らない]
    agree: [u64; 4],
}

fn min_act(c: &[(usize, f64)], lo: &[f64], up: &[f64]) -> (f64, i32) {
    let (mut s, mut k) = (0.0, 0);
    for &(j, a) in c {
        let v = if a > 0.0 { a * lo[j] } else { a * up[j] };
        if v.is_finite() { s += v } else { k += 1 }
    }
    (s, k)
}

impl Shadow {
    /// 溜めに足した証明を、どの影の溜めにも足す (`cat` 0 = 自前、1 = 取り込み。`cap`・`nnz_cap` は本物の上限)
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn add(&mut self, n: usize, coefs: &[(usize, f64)], keys: &[f64], konst: f64, obj: bool, cat: usize, cap: usize, nnz_cap: usize) {
        if self.n != n {
            self.n = n;
            self.idx = [vec![Vec::new(); n], vec![Vec::new(); n]];
        }
        if cat == 0 {
            self.cap = cap;
        }
        self.adds += 1;
        for s in 0..NS {
            let (cp, nc) = ((cap * Q[s] / 4).max(1), nnz_cap / 4 * Q[s]);
            while self.cnt[s][cat] >= cp {
                self.evict(s, cat);
                self.evict_cap[s] += 1;
            }
            while self.nnz[s] + coefs.len() > nc {
                let c = if self.cnt[s][1] > 0 { 1 } else if self.cnt[s][0] > 0 { 0 } else { break };
                self.evict(s, c);
                self.evict_nnz[s] += 1;
            }
        }
        if self.dead > self.rows.len() / 2 + 256 {
            self.compact();
        }
        let id = self.rows.len();
        for &(j, a) in coefs {
            self.idx[(a <= 0.0) as usize][j].push((id, a));
        }
        let (act, ninf) = if self.lo.is_empty() { (0.0, 0) } else { min_act(coefs, &self.lo, &self.up) };
        for s in 0..NS {
            self.fifo[s][cat].push_back(id);
            self.cnt[s][cat] += 1;
            self.nnz[s] += coefs.len();
        }
        let now = crate::ticks::work_clock();
        // 前に足してから LP を解いていなければ同じ LP から出た行 (証明と、それを CMIR で強めた行など) なので、前の行の手間から続けて数える
        let raw = crate::ticks::raw_parts();
        let lp = (0..raw.len()).filter(|&k| k != crate::ticks::PROP).fold(0u64, |a, k| a.wrapping_add(raw[k]));
        let build = now - self.mark + if lp == self.lp_mark { self.last_build } else { 0.0 };
        self.mark = now;
        self.lp_mark = lp;
        self.last_build = build;
        self.build_sum += build;
        self.rows.push(Row { build, hold: [0.0; NS - NR], c: coefs.to_vec(), keys: keys.to_vec(), konst, obj, imp: cat == 1, mask: u8::MAX, refs: 0, act, ninf, last: self.adds, uses: 0 });
    }

    fn evict(&mut self, s: usize, cat: usize) {
        let mut turns = self.fifo[s][cat].len();
        while let Some(id) = self.fifo[s][cat].pop_front() {
            let r = &mut self.rows[id];
            if r.mask >> s & 1 == 0 {
                turns = turns.saturating_sub(1);
                continue; // 規則で捨て済み
            }
            if turns > 0 && r.refs >> s & 1 == 1 {
                r.refs &= !(1 << s);
                self.fifo[s][cat].push_back(id);
                turns -= 1;
                continue;
            }
            self.kill(id, s, cat);
            return;
        }
    }

    fn kill(&mut self, id: usize, s: usize, cat: usize) {
        let r = &mut self.rows[id];
        r.mask &= !(1 << s);
        self.nnz[s] -= r.c.len();
        self.cnt[s][cat] -= 1;
        if s == DEF && r.uses == 0 {
            self.evict_unused += 1;
        }
        if r.mask == 0 {
            r.c = Vec::new();
            r.keys = Vec::new();
            self.dead += 1;
        }
    }

    fn compact(&mut self) {
        for s in NR..NS {
            for cat in 0..2 {
                let rows = &self.rows;
                self.fifo[s][cat].retain(|&i| rows[i].mask >> s & 1 == 1);
            }
        }
        let mut map = vec![usize::MAX; self.rows.len()];
        let mut k = 0;
        for (i, r) in self.rows.iter().enumerate() {
            if r.mask != 0 {
                map[i] = k;
                k += 1;
            }
        }
        self.rows.retain(|r| r.mask != 0);
        self.fifo.iter_mut().flatten().flatten().for_each(|i| *i = map[*i]);
        self.idx.iter_mut().flatten().for_each(|v| v.clear());
        for (i, r) in self.rows.iter().enumerate() {
            for &(j, a) in &r.c {
                self.idx[(a <= 0.0) as usize][j].push((i, a));
            }
        }
        self.dead = 0;
    }

    /// ノードの証明の評価の始めの境界で、影の溜めごとに刈るか・締めるかを求める。`obj_lim` は目的の証明の右辺の元 (打ち切り値 − 定数項)。
    /// 今の大きさの溜めが刈るかを返す
    pub(crate) fn eval(&mut self, lo: &[f64], up: &[f64], is_int: &[bool], obj_lim: f64, tol: impl Fn(f64) -> f64) -> bool {
        if self.n == 0 {
            self.mark = crate::ticks::work_clock();
            return false; // まだ 1 本も足していない
        }
        self.calls += 1;
        for s in 0..NS {
            self.live[s] += (self.cnt[s][0] + self.cnt[s][1]) as u64;
            self.live_nnz[s] += self.nnz[s] as u64;
        }
        if self.lo.len() != lo.len() || self.calls % 1024 == 0 {
            self.lo = lo.to_vec();
            self.up = up.to_vec();
            for r in &mut self.rows {
                (r.act, r.ninf) = min_act(&r.c, lo, up);
            }
        } else {
            for j in 0..lo.len() {
                for side in 0..2 {
                    let (old_v, new_v) = if side == 0 { (self.lo[j], lo[j]) } else { (self.up[j], up[j]) };
                    if old_v == new_v {
                        continue;
                    }
                    if side == 0 { self.lo[j] = new_v } else { self.up[j] = new_v }
                    for &(i, a) in &self.idx[side][j] {
                        let r = &mut self.rows[i];
                        if r.mask == 0 {
                            continue;
                        }
                        for s in 0..NS {
                            self.work[s] += (r.mask >> s & 1) as u64;
                        }
                        r.hold.iter_mut().for_each(|h| *h += 1.0);
                        let (old, new) = (a * old_v, a * new_v);
                        if old.is_finite() { r.act -= old } else { r.ninf -= 1 }
                        if new.is_finite() { r.act += new } else { r.ninf += 1 }
                    }
                }
            }
        }
        let w = crate::ticks::prop_weight();
        let rhs = |r: &Row| if r.obj { obj_lim - r.konst } else { r.konst };
        // 始めの境界で刈るか、締められる列のある証明だけを残す (同じ輪の中の締めは幅を狭めるだけなので、ほかの証明が新しく締めることはない)
        let mut act0: Vec<usize> = Vec::new();
        for (i, r) in self.rows.iter().enumerate() {
            if r.mask == 0 || r.ninf > 0 {
                continue;
            }
            let b = rhs(r);
            if !b.is_finite() {
                continue;
            }
            let slack = b - r.act;
            let hit = slack < -tol(b)
                || r.c.iter().zip(&r.keys).take_while(|(_, k)| **k > slack + 1e-9).any(|(&(j, a), _)| is_int[j] && self.lo[j] < self.up[j] && a.abs() * (self.up[j] - self.lo[j]) > slack + 1e-9);
            if hit {
                act0.push(i);
            }
        }
        self.dd.clear();
        self.dd.resize(self.rows.len(), (0.0, 0, false));
        let mut res = [(false, 0u64); NS];
        for s in 0..NS {
            let mut undo: Vec<(usize, bool, f64)> = Vec::new();
            let mut touched: Vec<usize> = Vec::new();
            let mut scan: Vec<usize> = act0.iter().copied().filter(|&i| self.rows[i].mask >> s & 1 == 1).collect();
            let mut from = 0;
            'out: for _ in 0..8 {
                for &i in &scan {
                    let b = rhs(&self.rows[i]);
                    if !b.is_finite() || self.rows[i].ninf + self.dd[i].1 > 0 {
                        continue;
                    }
                    let slack = b - (self.rows[i].act + self.dd[i].0);
                    let mut used = slack < -tol(b);
                    let mut prune = used;
                    if !prune {
                        let r = &self.rows[i];
                        let ch: Vec<(usize, bool, f64)> = r.c.iter().zip(&r.keys).take_while(|(_, k)| **k > slack + 1e-9)
                            .filter(|&(&(j, a), _)| is_int[j] && self.lo[j] != self.up[j] && a.abs() * (self.up[j] - self.lo[j]) > slack + 1e-9)
                            .map(|(&(j, a), _)| if a > 0.0 { (j, true, (self.lo[j] + slack / a + 2e-6).floor()) } else { (j, false, (self.up[j] + slack / a - 2e-6).ceil()) })
                            .collect();
                        for (j, upper, v) in ch {
                            if upper && v < self.up[j] {
                                undo.push((j, true, self.up[j]));
                                self.up[j] = v;
                            } else if !upper && v > self.lo[j] {
                                undo.push((j, false, self.lo[j]));
                                self.lo[j] = v;
                            } else {
                                continue;
                            }
                            used = true;
                            res[s].1 += 1;
                            if self.lo[j] > self.up[j] + 1e-9 {
                                prune = true;
                                break;
                            }
                        }
                    }
                    if used {
                        let r = &mut self.rows[i];
                        r.refs |= 1 << s;
                        if s >= NR && (s != NS - 1 || prune) {
                            r.hold[s - NR] = 0.0;
                        }
                        if s == DEF {
                            r.uses += 1;
                        }
                        if s == NR - 1 {
                            let x = (self.adds - r.last) as f64 / self.cap.max(1) as f64;
                            let b = (0..NB - 1).find(|&b| x <= 0.0625 * (1u32 << b) as f64).unwrap_or(NB - 1);
                            self.age[!prune as usize][b] += 1;
                            r.last = self.adds;
                        }
                    }
                    if prune {
                        res[s].0 = true;
                        break 'out;
                    }
                }
                if undo.len() == from {
                    break;
                }
                // この輪で締めた境界を、証明の最小活動量の差分に足す
                let mut next: Vec<usize> = Vec::new();
                for (u, &(j, upper, old_v)) in undo.iter().enumerate().skip(from) {
                    // 同じ側を 2 度締めたときは、次に締めた前の値まで
                    let new_v = undo[u + 1..].iter().find(|x| x.0 == j && x.1 == upper).map_or(if upper { self.up[j] } else { self.lo[j] }, |x| x.2);
                    for &(i, a) in &self.idx[upper as usize][j] {
                        if self.rows[i].mask >> s & 1 == 0 {
                            continue;
                        }
                        let d = &mut self.dd[i];
                        let (old, new) = (a * old_v, a * new_v);
                        if old.is_finite() { d.0 -= old } else { d.1 -= 1 }
                        if new.is_finite() { d.0 += new } else { d.1 += 1 }
                        if !d.2 {
                            d.2 = true;
                            touched.push(i);
                        }
                        next.push(i);
                    }
                }
                from = undo.len();
                next.sort_unstable();
                next.dedup();
                scan = next;
            }
            for &(j, upper, v) in undo.iter().rev() {
                if upper { self.up[j] = v } else { self.lo[j] = v }
            }
            for i in touched {
                self.dd[i] = (0.0, 0, false);
            }
        }
        // 貸し借りの規則: 持った手間が作った手間を超えたものを捨てる
        for i in 0..self.rows.len() {
            for s in NR..NS {
                let r = &mut self.rows[i];
                if r.mask >> s & 1 == 0 {
                    continue;
                }
                r.hold[s - NR] += 1.0;
                if r.hold[s - NR] * w > r.build {
                    let cat = r.imp as usize;
                    self.kill(i, s, cat);
                    self.evict_rule[s] += 1;
                }
            }
        }
        self.mark = crate::ticks::work_clock();
        let d = res[DEF];
        for s in 0..NS {
            self.pruned[s] += res[s].0 as u64;
            self.gain[s] += (res[s].0 && !d.0) as u64;
            self.loss[s] += (!res[s].0 && d.0) as u64;
            self.tight[s] += res[s].1;
            if !res[s].0 && !d.0 {
                self.tmore[s] += (res[s].1 > d.1) as u64;
                self.tless[s] += (res[s].1 < d.1) as u64;
            }
        }
        d.0
    }

    /// 本物の評価が刈ったかと比べる
    pub(crate) fn compare(&mut self, shadow: bool, real: bool) {
        self.agree[if shadow && real { 0 } else if shadow { 1 } else if real { 2 } else { 3 }] += 1;
    }
}

impl Drop for Shadow {
    fn drop(&mut self) {
        if self.adds == 0 {
            return;
        }
        eprintln!(
            "PROOFSHADOW {{\"n\":{},\"cap\":{},\"adds\":{},\"calls\":{},\"evict_cap\":{:?},\"evict_nnz\":{:?},\"evict_unused\":{},\"pruned\":{:?},\"gain\":{:?},\"loss\":{:?},\"tight\":{:?},\"tmore\":{:?},\"tless\":{:?},\"work\":{:?},\"live\":{:?},\"live_nnz\":{:?},\"age_prune\":{:?},\"age_tight\":{:?},\"agree\":{:?},\"evict_rule\":{:?},\"build_sum\":{:.0}}}",
            self.n, self.cap, self.adds, self.calls, self.evict_cap, self.evict_nnz, self.evict_unused, self.pruned, self.gain, self.loss, self.tight, self.tmore, self.tless, self.work, self.live, self.live_nnz, self.age[0], self.age[1], self.agree, self.evict_rule, self.build_sum
        );
    }
}
