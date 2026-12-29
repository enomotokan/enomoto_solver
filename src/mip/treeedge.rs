//! 試作 `ENOMOTO_MIP_TREEEDGE` (既定は切、analysis/treeedge_20261229): 前処理の衝突の組 ([`MipProblem::conflict_edges`]) のうち、
//! 木のノードの伝播で実際に働いたものだけを、組専用の衝突の溜めに長さ 2 の節として入れ、以後の伝播に使う。
//!
//! 値の文字: `1` で使う。`f` はどのノードでも見る (下の比べをしない。診断・比べ用)。サブ MIP では使わない。
//!
//! - 拾い方: ノードの伝播が落ち着いた後に、前に見た所から新しく 0・1 に固定された 0-1 列だけについて、組の相手を見る。
//!   相手がまだ固定されていない (= 組が固定を出す) か、もう真 (= 矛盾) の組が「働いた組」。同じ相手には最初の 1 本だけ入れる。
//! - 見るかどうか: 組に使った手間 (見た相手の数 + 溜めで調べた文字の数) が、行の伝播の手間 (走査した非零の数) 以下なら見る。
//!   越えていれば、組が働いた数 ÷ 手間が行の伝播の同じ比 (境界の変更の数 ÷ 手間) 以上のときだけ見る。なので伝播の手間は、
//!   行より割の良いときのほかは 2 倍を越えない。決め打ちの上限は置かない。
//! - 残す・捨てるは溜めの年齢 (使われずに調べられた回数) で、学んだ節と同じ決まり。学んだ節の枠は奪わない (溜めは別)。
//! - 締めた変更には、学んだ節と同じ形の理由が付く (`Solver::lit_prop_pool`)。LEARN2 の `p` は組を定義域の含意の表に入れ、理由が
//!   「決定」と同じ扱いになって衝突の節が短くなりすぎた (analysis/learn2_20261205 の 3 節)。
//! - 溜めは境界の文字の節なら何でも持てる。行の外の列への含意 (analysis/enumrel_20261229 の A) を後で足すならここに入れる (今は入れない)。

use super::conflict_pool::{Lit, LitConflictPool};
use super::domain::Domain;
use super::problem::MipProblem;
use std::sync::Arc;

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_TREEEDGE").filter(|v| !v.is_empty() && *v != "0" && *v != "off")
}

/// 札が入っているか
pub(crate) fn on() -> bool {
    val().is_some()
}

/// 文字 → 同時に真にならない文字の並び。組を両方の文字の側に置く (全部のスレッドで 1 つを共有する)
#[derive(Debug)]
pub(crate) struct Adj {
    start: Vec<usize>,
    to: Vec<u32>,
}

impl Adj {
    fn build(p: &MipProblem) -> Adj {
        // 始めから固定の列に触れる組は使わない (前処理で代入して消した列の置き場を含む。LEARN2 の `p` と同じ)
        let bin = |l: u32| {
            let j = (l / 2) as usize;
            p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0
        };
        let ok = |a: u32, b: u32| a / 2 != b / 2 && bin(a) && bin(b);
        let mut start = vec![0usize; 2 * p.n + 1];
        for &(a, b) in p.conflict_edges.iter().filter(|e| ok(e.0, e.1)) {
            start[a as usize + 1] += 1;
            start[b as usize + 1] += 1;
        }
        for i in 0..2 * p.n {
            start[i + 1] += start[i];
        }
        let mut at = start.clone();
        let mut to = vec![0u32; start[2 * p.n]];
        for &(a, b) in p.conflict_edges.iter().filter(|e| ok(e.0, e.1)) {
            to[at[a as usize]] = b;
            at[a as usize] += 1;
            to[at[b as usize]] = a;
            at[b as usize] += 1;
        }
        Adj { start, to }
    }

    fn get(&self, l: u32) -> &[u32] {
        &self.to[self.start[l as usize]..self.start[l as usize + 1]]
    }
}

/// 文字を境界の文字に直す
fn lit(l: u32) -> Lit {
    if l % 2 == 0 { ((l / 2) as usize, false, 1.0) } else { ((l / 2) as usize, true, 0.0) }
}

/// 固定された 0-1 列の、真の文字
fn fixed_lit(p: &MipProblem, d: &Domain, j: usize) -> Option<u32> {
    (p.is_int[j] && d.lo[j] == d.up[j] && (d.lo[j] == 0.0 || d.lo[j] == 1.0)).then(|| 2 * j as u32 + u32::from(d.lo[j] == 0.0))
}

fn is_true(d: &Domain, l: u32) -> bool {
    let j = (l / 2) as usize;
    if l % 2 == 0 { d.lo[j] >= 1.0 } else { d.up[j] <= 0.0 }
}

pub(crate) struct TreeEdge {
    adj: Option<Arc<Adj>>,
    /// 働いた組の溜め
    pub(crate) pool: LitConflictPool,
    /// ここまでの変更は見た (巻き戻しで下がる)
    pub(crate) pos: usize,
    always: bool,
    /// 相手の文字ごとの、最後に入れた回
    mark: Vec<u32>,
    gen: u32,
    /// 見た相手の数・見た回数・飛ばした回数・入れた組・組の矛盾の解析
    pub(crate) scan: u64,
    pub(crate) scans: u64,
    pub(crate) skips: u64,
    pub(crate) added: u64,
    pub(crate) analyzed: u64,
    secs: f64,
    /// 初めて見る所での、行の伝播の数え (スレッドごとの数えなので、使うスレッドで控える)
    base: Option<[u64; 2]>,
}

fn rows() -> [u64; 2] {
    [super::domain::chg_count(), super::domain::scan_work() + super::domain::act_work()]
}

/// 全部の木の合計 (試験・診断用): [入れた組, 締め, 矛盾, 組の矛盾の解析]
pub(crate) static TOTAL: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

impl Drop for TreeEdge {
    fn drop(&mut self) {
        for (t, v) in TOTAL.iter().zip([self.added, self.pool.stats[1][2], self.pool.stats[1][1], self.analyzed]) {
            t.fetch_add(v, std::sync::atomic::Ordering::Relaxed);
        }
    }
}

impl TreeEdge {
    pub(crate) fn new(p: &MipProblem) -> Option<Box<TreeEdge>> {
        (on() && !p.conflict_edges.is_empty()).then(|| {
            Box::new(TreeEdge {
                adj: None,
                // 本数の上限は組の全部 (年齢だけで捨てる)
                pool: LitConflictPool::new(p.n, p.conflict_edges.len()),
                pos: 0,
                always: val().is_some_and(|v| v.contains('f')),
                mark: Vec::new(),
                gen: 0,
                scan: 0,
                scans: 0,
                skips: 0,
                added: 0,
                analyzed: 0,
                secs: 0.0,
                base: None,
            })
        })
    }

    /// 組が働いた数と、組に使った手間
    fn rate(&self) -> (u64, u64) {
        let s = &self.pool.stats[1];
        (s[1] + s[2], self.scan + 2 * s[0])
    }

    /// 今見るか (ファイルの頭)
    fn worth(&mut self) -> bool {
        let (u, w) = self.rate();
        let r = rows();
        let b = *self.base.get_or_insert(r);
        let (rc, rw) = (r[0].saturating_sub(b[0]), r[1].saturating_sub(b[1]));
        self.always || w <= rw || u as f64 * rw as f64 >= w as f64 * rc as f64
    }

    /// 前に見た所から後の固定について、働く組を拾って溜めに入れる。返すのは、溜めの伝播を始める位置 (何も入れなければ `None`)
    pub(crate) fn pick(&mut self, p: &MipProblem, d: &Domain) -> Option<usize> {
        let from = self.pos;
        let end = d.stack_len();
        if from >= end {
            return None;
        }
        if !self.worth() {
            self.skips += 1;
            return None;
        }
        let t0 = std::time::Instant::now();
        let adj = self.adj.get_or_insert_with(|| p.tree_adj.get_or_init(|| Arc::new(Adj::build(p))).clone()).clone();
        if self.mark.is_empty() {
            self.mark = vec![0; 2 * p.n];
        }
        self.gen += 1;
        self.scans += 1;
        let (scan0, add0) = (self.scan, self.added);
        for j in d.changed_since(from) {
            let Some(l) = fixed_lit(p, d, j) else { continue };
            // 同じ列の変更が 2 度出ても 1 度だけ見る (真の文字自身に印を付ける。真の文字が相手として印を付くのは矛盾のときだけ)
            if self.mark[l as usize] == self.gen {
                continue;
            }
            self.mark[l as usize] = self.gen;
            let list = adj.get(l);
            self.scan += list.len() as u64;
            for &c in list {
                // 相手がもう偽なら働かない
                if is_true(d, c ^ 1) || (self.mark[c as usize] == self.gen && !is_true(d, c)) {
                    continue;
                }
                self.mark[c as usize] = self.gen;
                self.added += u64::from(self.pool.add(&[lit(l), lit(c)], true));
                if is_true(d, c) {
                    // 矛盾: ほかを見る必要はない
                    crate::ticks::add(crate::ticks::PROP, self.scan - scan0);
                    self.secs += t0.elapsed().as_secs_f64();
                    return Some(from);
                }
            }
        }
        self.pos = end;
        crate::ticks::add(crate::ticks::PROP, self.scan - scan0);
        self.secs += t0.elapsed().as_secs_f64();
        (self.added > add0).then_some(from)
    }

    /// 両方が真になっている組 (`from` から後に固定された列を含むもの) を 1 つ探す (衝突の解析の始点)
    pub(crate) fn violated(&mut self, p: &MipProblem, d: &Domain, from: usize) -> Option<[Lit; 2]> {
        let adj = self.adj.clone()?;
        for j in d.changed_since(from) {
            let Some(l) = fixed_lit(p, d, j) else { continue };
            self.scan += adj.get(l).len() as u64;
            if let Some(&c) = adj.get(l).iter().find(|&&c| is_true(d, c)) {
                return Some([lit(l), lit(c)]);
            }
        }
        None
    }

    pub(crate) fn report(&self) -> String {
        let (u, w) = self.rate();
        let r = rows();
        let b = self.base.unwrap_or(r);
        format!(
            "TREEEDGE: edges {} scans {} skipped {} partners {} added {} live {} aged {} tightened {} conflicts {} analyzed {} checked {} rate {:.2e} rows {:.2e} secs {:.3}",
            self.adj.as_ref().map_or(0, |a| a.to.len() / 2),
            self.scans,
            self.skips,
            self.scan,
            self.added,
            self.pool.len(),
            self.pool.removed,
            self.pool.stats[1][2],
            self.pool.stats[1][1],
            self.analyzed,
            self.pool.stats[1][0],
            u as f64 / w.max(1) as f64,
            r[0].saturating_sub(b[0]) as f64 / r[1].saturating_sub(b[1]).max(1) as f64,
            self.secs
        )
    }
}

#[cfg(test)]
mod tests {
    use super::super::problem::MipProblem;
    use super::super::solver::{solve, MipParams, MipStatus};

    struct Rng(u64);
    impl Rng {
        fn int(&mut self, lo: i64, hi: i64) -> i64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            lo + ((self.0 >> 11) % (hi - lo + 1) as u64) as i64
        }
    }

    /// 0-1 列 10〜14 本の問題の実行可能な点を全部並べ、正しい組 (同時に真になる点のない 2 文字) を全部持たせて、前処理なしで木を回す。
    /// 状態と最適値が全列挙と同じか。`ENOMOTO_MIP_TREEEDGE=1` を付けて回すと組の伝播の確かめになる (付けなければ既定の動きの確かめ)。
    /// 数は `TE_CASES` (既定 200)、始めの番号は `TE_START`、スレッドは `ENOMOTO_MIP_THREADS`
    #[test]
    fn tree_with_all_true_pairs_matches_enumeration() {
        let env = |k: &str, d: u64| std::env::var(k).ok().and_then(|v| v.parse().ok()).unwrap_or(d);
        let (cases, start, threads) = (env("TE_CASES", 200), env("TE_START", 0), env("ENOMOTO_MIP_THREADS", 1).max(1) as usize);
        let (mut nodes, mut infeas, mut treed) = (0, 0, 0);
        for case in start..start + cases {
            let mut g = Rng(0x9e37_79b9_7f4a_7c15 ^ (case + 1).wrapping_mul(0x2545_f491_4f6c_dd1d));
            for _ in 0..5 {
                g.int(0, 1);
            }
            let n = g.int(10, 14) as usize;
            let x0: Vec<bool> = (0..n).map(|_| g.int(0, 1) == 1).collect();
            let c: Vec<f64> = (0..n).map(|_| g.int(-30, 30) as f64).collect();
            let (mut rows, mut lo, mut up) = (Vec::new(), Vec::new(), Vec::new());
            let big = [12, 20, 40][g.int(0, 2) as usize];
            for t in 0..g.int(3, 7) {
                let r: Vec<(usize, f64)> = if t == 0 { (0..n).map(|j| (j, g.int(1, big) as f64)).collect() } else {
                    let k = g.int(3, 7);
                    let mut js: Vec<usize> = (0..k).map(|_| g.int(0, n as i64 - 1) as usize).collect();
                    js.sort_unstable();
                    js.dedup();
                    js.into_iter().map(|j| (j, (g.int(1, 9) * if g.int(0, 2) == 0 { -1 } else { 1 }) as f64)).collect()
                };
                let v: f64 = r.iter().map(|&(j, a)| if x0[j] { a } else { 0.0 }).sum::<f64>() + if g.int(0, 19) == 0 { g.int(-6, 6) as f64 } else { 0.0 };
                let w = g.int(0, 2) as f64;
                let (l, u) = if t == 0 { (v - (w - 1.0).max(0.0), v + (w - 1.0).max(0.0)) } else if g.int(0, 1) == 0 { (f64::NEG_INFINITY, v + w) } else { (v - w, f64::INFINITY) };
                rows.push(r);
                lo.push(l);
                up.push(u);
            }
            let pts: Vec<u32> = (0..1u32 << n).filter(|m| rows.iter().zip(lo.iter().zip(&up)).all(|(r, (l, u))| {
                let s: f64 = r.iter().map(|&(j, a)| if m >> j & 1 == 1 { a } else { 0.0 }).sum();
                s >= l - 1e-9 && s <= u + 1e-9
            })).collect();
            let best = pts.iter().map(|m| (0..n).map(|j| if m >> j & 1 == 1 { c[j] } else { 0.0 }).sum::<f64>()).fold(f64::INFINITY, f64::min);
            let mut p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], c, 0.0, 1.0, vec![true; n], rows, lo, up);
            let t = |m: u32, l: usize| (m >> (l / 2) & 1 == 1) == (l % 2 == 0);
            for a in 0..2 * n {
                for b in 2 * (a / 2 + 1)..2 * n {
                    if !pts.iter().any(|&m| t(m, a) && t(m, b)) {
                        p.conflict_edges.push((a as u32, b as u32));
                    }
                }
            }
            let r = solve(&p, MipParams { threads, time_limit: 60.0, ..Default::default() });
            nodes += r.nodes;
            treed += u64::from(r.nodes > 1);
            if pts.is_empty() {
                infeas += 1;
                assert_eq!(r.status, MipStatus::Infeasible, "case {case}");
            } else {
                assert_eq!(r.status, MipStatus::Optimal, "case {case}");
                assert!((r.objective.unwrap() - best).abs() <= 1e-6 * (1.0 + best.abs()), "case {case}: {:?} 全列挙 {best}", r.objective);
            }
        }
        println!("TREEEDGE 試験: {cases} 問 (実行不能 {infeas}、2 ノード以上 {treed}、ノード {nodes})、組 [入れた, 締め, 矛盾, 解析] {:?}", super::TOTAL);
    }
}
