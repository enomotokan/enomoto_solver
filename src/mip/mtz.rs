//! `ENOMOTO_MIP_MTZ` (既定 `s`、`=0` で切。2026-12-30 に既定化、記録と証明は analysis/reform_20261229/4_mtz): 巡回・配送・段取りの「順番の式」
//! `a u − a v + Σ c y + (残り) ≤ b` から、カットを分離する。
//!
//! - 弧 u → v (文字 l、間隔 g > 0): 0-1 の文字 l が真なら `u + g ≤ v` が、その行だけから (残りの項を最小にしても) 出るもの。
//!   真の弧は閉路を作らない (閉路で足すと Σ g ≤ 0)。
//! - 組: 1 本の行から「高々 1 つだけ真」と分かる文字の集まり (0-1 でない列は最小の寄与で見積もる)。組の行がない弧は 1 本だけの組とする。
//! - `s` 部分巡回: 節点の集合 S の各 i に、i から出る弧の組 Q_i を 1 つずつ選ぶと `Σ_i Σ_{a ∈ Q_i, 行き先 ∈ S} l_a ≤ |S| − 1`。入る弧でも同じ
//!   (出ると入るは混ぜない)。次数の行がないと S の中の弧の総和では正しくないので、組を使う。根の節点を決めた最小カットで分離する。
//! - `c` 容量: S の中の弧のうち、出る組と入る組の両方に入るものだけなら、S は道に分かれる。1 本の道の間隔の和は
//!   `cap = max ub(u_j) − min (lb(u_j) − w_j)` 以下 (w_j は j に入る間隔の最小) なので `Σ l_a ≤ |S| − ⌈Σ w_j / cap⌉`。
//! - `l` 持ち上げた行: `u_i − u_j ≤ U_i − L_j − (U_i − L_j + g) l_a − Σ_{Q_i} (U_i − U_k + g_b)^+ l_b − Σ_{R_j} (L_h + g_b − L_j)^+ l_b` と、u だけの形。
//!
//! どれも元の行と列の境界だけから出て、整数の解を 1 つも切らない。値の文字を並べて使う。`1` は `lsc`。
use super::problem::MipProblem;
use super::solvestate::RowsKey;
use crate::fixhash::{HashMap, HashSet};
use std::sync::Arc as Rc;

/// 札の値 (既定 `s`)。切なら `None`
fn val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_MTZ", "s")
}

pub(crate) fn has(c: char) -> bool {
    val().is_some_and(|v| v.contains(c) || v == "1")
}

/// 値の `f`: 普通の根のカットのループの前に、この分離だけを破れがなくなるまで回す ([`super::separation`] の `mtz_front`)。
/// `F` は前だけで、ループの中では分離しない。`1` には入らない
pub(crate) fn front() -> bool {
    val().is_some_and(|v| v.contains('f') || v.contains('F'))
}

/// 普通のループの中で分離するか
pub(crate) fn in_loop() -> bool {
    val().is_some_and(|v| !v.contains('F'))
}

/// 値の `r`: 根だけで分離する (木のノードでは分離しない)。ない場合は、木の分離の既定の規則で回るノードでも、ほかのカットと一緒に分離する
pub(crate) fn root_only() -> bool {
    val().is_some_and(|v| v.contains('r'))
}

/// 木のノードでの数え (診断の表示だけに使い、道筋は変えない): 分離した回数、破れのあった回数、見つけた本数、選ばれて LP に入った本数、
/// 解き直した後に効いていた (行が非基底の) 本数、効いていなかった本数、分離の時間 (ns)
pub(crate) static TREE: [std::sync::atomic::AtomicU64; 7] = [const { std::sync::atomic::AtomicU64::new(0) }; 7];

pub(crate) fn tree_add(k: usize, v: u64) {
    TREE[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// [`TREE`] を 1 行にする (木で 1 度も分離していなければ `None`)
pub(crate) fn tree_line() -> Option<String> {
    let v: Vec<u64> = TREE.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    (v[0] > 0).then(|| {
        let left = v[3].saturating_sub(v[4] + v[5]);
        format!("MIP: MTZ tree: {} rounds, {} with violated cuts, {} cuts found, {} added, {} tight, {} loose, {left} on nodes closed after the re-solve, separation {:.3}s", v[0], v[1], v[2], v[3], v[4], v[5], v[6] as f64 * 1e-9)
    })
}

/// 根も木も合わせた数え (診断の表示だけ): 破れのあった分離の回数、見つけた本数
static ALL: [std::sync::atomic::AtomicU64; 2] = [const { std::sync::atomic::AtomicU64::new(0) }; 2];

/// [`ALL`] を 1 行にする (1 本も見つけていなければ `None`)
pub(crate) fn all_line() -> Option<String> {
    let v = ALL.each_ref().map(|a| a.load(std::sync::atomic::Ordering::Relaxed));
    (v[1] > 0).then(|| format!("MIP: MTZ all: {} separations with violated cuts, {} cuts found", v[0], v[1]))
}

const EPS: f64 = 1e-9;

struct Arc {
    /// 節点の番号 (`Data::node` の位置)
    u: u32,
    v: u32,
    /// 文字: `2j` は x_j、`2j + 1` は 1 − x_j
    lit: u32,
    g: f64,
}

pub(crate) struct Data {
    /// 節点 → 列
    node: Vec<usize>,
    lb: Vec<f64>,
    ub: Vec<f64>,
    arcs: Vec<Arc>,
    /// 節点から出る弧・入る弧
    out: Vec<Vec<u32>>,
    inn: Vec<Vec<u32>>,
    /// 弧 → 弧の文字を含む組の行の番号
    grp: Vec<Vec<u32>>,
    /// 閉路に乗りうる弧か (両端が同じ強連結成分)
    cyc: Vec<bool>,
}

thread_local! {
    /// 問題の中身 ([`RowsKey`]) ごとに 1 回だけ探す
    static DATA: std::cell::RefCell<Option<(RowsKey, Rc<Data>)>> = const { std::cell::RefCell::new(None) };
}

/// 求解の終わりに作り置きを消す ([`super::solvestate`])
pub(crate) fn clear() -> bool {
    TREE.iter().chain(&ALL).for_each(|a| a.store(0, std::sync::atomic::Ordering::Relaxed));
    DATA.with(|c| c.borrow_mut().take()).is_some()
}

/// 行 `sgn · r ≤ b` の「高々 1 つだけ真」の文字。0-1 でない列は最小の寄与で見積もって右辺に移し、負の係数の 0-1 列を裏返して
/// `Σ c l ≤ b` にしたときの c > b / 2 のもの
fn row_group(p: &MipProblem, r: &[(usize, f64)], sgn: f64, b: f64, bin: &dyn Fn(usize) -> bool) -> Vec<u32> {
    let mut b = b;
    for &(j, c) in r {
        let c = sgn * c;
        b -= if bin(j) { c.min(0.0) } else if c > 0.0 { c * p.col_lo[j] } else { c * p.col_up[j] };
    }
    // 右辺が 0 に近いと、許容の分だけ破れた解で 2 つ真になりうるので使わない (係数は b / 2 を許容の 100 倍以上越えるもの)
    if !b.is_finite() || b <= 1e-4 {
        return Vec::new();
    }
    r.iter().filter(|&&(j, c)| bin(j) && c.abs() > b / 2.0 + 1e-4 * b.max(1.0)).map(|&(j, c)| 2 * j as u32 + u32::from(sgn * c < 0.0)).collect()
}

fn detect(p: &MipProblem) -> Data {
    detect_in(p, false)
}

/// 診断 ([`super::localmip::ejmove`]) 用: 順番の弧 (両端が同じ強連結成分のもの)。0〜1 の連続の列も 0-1 とみなした形 (swath の弧は、前処理の後に
/// 整数の印がない列が多い) と比べ、弧の多い方。手は当てた後に行で確かめるので、弧の読み違いは解の正しさに影響しない
pub(crate) fn ls_tour(p: &MipProblem) -> Option<super::localmip::ejmove::Tour> {
    let n = |d: &Data| d.cyc.iter().filter(|c| **c).count();
    let (a, b) = (detect_in(p, false), detect_in(p, true));
    let d = if n(&b) > n(&a) { b } else { a };
    let arcs: Vec<(u32, u32, u32, f64)> = d.arcs.iter().zip(&d.cyc).filter(|t| *t.1).map(|(a, _)| (a.u, a.v, a.lit, a.g)).collect();
    if arcs.is_empty() {
        return None;
    }
    let (mut out, mut inn) = (vec![Vec::new(); d.node.len()], vec![Vec::new(); d.node.len()]);
    for (k, a) in arcs.iter().enumerate() {
        out[a.0 as usize].push(k as u32);
        inn[a.1 as usize].push(k as u32);
    }
    Some(super::localmip::ejmove::Tour { node: d.node, arcs, out, inn })
}

fn detect_in(p: &MipProblem, cont: bool) -> Data {
    let bin = |j: usize| (p.is_int[j] || cont) && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0 && p.col_lo[j] < p.col_up[j];
    // 候補の行: 0-1 でない列に正と負があり、対の数が行の長さ以下 (手間は非零の数に比例)
    let mut cand: Vec<usize> = Vec::new();
    let mut inter = vec![false; p.n];
    let mut work = 0u64;
    for (i, r) in p.rows.iter().enumerate().take(p.m) {
        work += r.len() as u64;
        let (mut a, mut b, mut nb) = (0usize, 0usize, 0usize);
        for &(j, c) in r.iter() {
            match (bin(j), c > 0.0) {
                (true, _) => nb += 1,
                (false, true) => a += 1,
                (false, false) => b += 1,
            }
        }
        if nb > 0 && a > 0 && b > 0 && a * b <= r.len() {
            cand.push(i);
            r.iter().filter(|e| bin(e.0)).for_each(|e| inter[e.0] = true);
        }
    }
    let mut of: HashMap<u32, Vec<u32>> = HashMap::default();
    if !cand.is_empty() {
        let mut ng = 0u32;
        for (i, r) in p.rows.iter().enumerate().take(p.m) {
            if r.iter().filter(|e| inter[e.0]).count() < 2 {
                continue;
            }
            for (s, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
                if b.is_finite() {
                    let g: Vec<u32> = row_group(p, r, s, b, &bin).into_iter().filter(|&l| inter[l as usize / 2]).collect();
                    if g.len() >= 2 {
                        g.iter().for_each(|&l| of.entry(l).or_default().push(ng));
                        ng += 1;
                    }
                }
            }
        }
    }
    let share = |a: u32, b: u32| match (of.get(&a), of.get(&b)) {
        (Some(x), Some(y)) => x.iter().any(|q| y.binary_search(q).is_ok()),
        _ => false,
    };
    let mut id: HashMap<usize, u32> = HashMap::default();
    let mut node: Vec<usize> = Vec::new();
    let mut arcs: Vec<Arc> = Vec::new();
    let mut at: HashMap<(u32, u32, u32), usize> = HashMap::default();
    for &i in &cand {
        let r = &p.rows[i];
        let (ys, cs): (Vec<(usize, f64)>, Vec<(usize, f64)>) = r.iter().partition(|e| bin(e.0));
        for (s, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !b.is_finite() {
                continue;
            }
            // 0-1 でない列の最小の寄与
            let lo: Vec<f64> = cs.iter().map(|&(j, c)| if s * c > 0.0 { s * c * p.col_lo[j] } else { s * c * p.col_up[j] }).collect();
            let inf = lo.iter().filter(|v| !v.is_finite()).count();
            let fin: f64 = lo.iter().filter(|v| v.is_finite()).sum();
            let cmax = ys.iter().fold(0.0f64, |m, e| m.max(e.1.abs()));
            let neg: f64 = ys.iter().map(|&(_, c)| (s * c).min(0.0)).sum();
            for (x, &(u, cu)) in cs.iter().enumerate() {
                if s * cu <= 0.0 {
                    continue;
                }
                for (y, &(v, cv)) in cs.iter().enumerate() {
                    if cv != -cu || inf > usize::from(!lo[x].is_finite()) + usize::from(!lo[y].is_finite()) {
                        continue;
                    }
                    let a = cu.abs();
                    let of0 = |v: f64| if v.is_finite() { v } else { 0.0 };
                    let rest = fin - of0(lo[x]) - of0(lo[y]) + neg;
                    // どの文字でも間隔が正にならない対は、文字を見ずに飛ばす
                    if rest - neg + cmax - b < 1e-4 {
                        continue;
                    }
                    work += ys.len() as u64;
                    for (k, &(j, c)) in ys.iter().enumerate() {
                        let c = s * c;
                        let lit = 2 * j as u32 + u32::from(c < 0.0);
                        // 文字が真のときの、残りの 0-1 列の最小。同じ組の文字は 0
                        let mut mn = rest + c.abs();
                        if neg < 0.0 && of.contains_key(&lit) {
                            work += ys.len() as u64;
                            for (t, &(jt, ct)) in ys.iter().enumerate() {
                                if t != k && s * ct < 0.0 && share(lit, 2 * jt as u32) {
                                    mn -= s * ct;
                                }
                            }
                        }
                        let g = (mn - b) / a;
                        // 行の許容 (1e-6) で破れた解を切らないため、間隔は列の単位でも行の単位でも許容の 100 倍以上
                        if g < 1e-4 || mn - b < 1e-4 || !g.is_finite() {
                            continue;
                        }
                        let mut nd = |j: usize| {
                            *id.entry(j).or_insert_with(|| {
                                node.push(j);
                                node.len() as u32 - 1
                            })
                        };
                        let (ui, vi) = (nd(u), nd(v));
                        match at.entry((ui, vi, lit)) {
                            std::collections::hash_map::Entry::Occupied(e) => arcs[*e.get()].g = arcs[*e.get()].g.max(g),
                            std::collections::hash_map::Entry::Vacant(e) => {
                                e.insert(arcs.len());
                                arcs.push(Arc { u: ui, v: vi, lit, g });
                            }
                        }
                    }
                }
            }
        }
    }
    let n = node.len();
    let (mut out, mut inn) = (vec![Vec::new(); n], vec![Vec::new(); n]);
    for (k, a) in arcs.iter().enumerate() {
        out[a.u as usize].push(k as u32);
        inn[a.v as usize].push(k as u32);
    }
    let adj: Vec<Vec<u32>> = out.iter().map(|l: &Vec<u32>| l.iter().map(|&k| arcs[k as usize].v).collect()).collect();
    let comp = scc(&adj);
    let cyc: Vec<bool> = arcs.iter().map(|a| comp[a.u as usize] == comp[a.v as usize]).collect();
    let grp = arcs.iter().map(|a| of.get(&a.lit).cloned().unwrap_or_default()).collect();
    // 使える弧がなければ、探した手間 (1 回だけ、256 問で最大 0.011 秒) を時計に足さない。足すと、カットが 1 本も出ない問題でも、手間の割合で決める
    // ほかの判断 (LCG の取り分など) がずれて道筋が変わる (eil33-2・mas76・neos5・noswot・neos-911970・roll3000 で起きた。4_mtz の 3.7 節)
    if cyc.contains(&true) || (has('l') && !arcs.is_empty()) {
        crate::ticks::add(crate::ticks::SEP, work + arcs.len() as u64 * 4);
    }
    let (lb, ub) = (node.iter().map(|&j| p.col_lo[j]).collect(), node.iter().map(|&j| p.col_up[j]).collect());
    Data { node, lb, ub, arcs, out, inn, grp, cyc }
}

/// 強連結成分の番号 (Tarjan、再帰なし)
pub(crate) fn scc(adj: &[Vec<u32>]) -> Vec<u32> {
    let n = adj.len();
    let (mut idx, mut low, mut comp) = (vec![u32::MAX; n], vec![0u32; n], vec![u32::MAX; n]);
    let (mut st, mut t, mut nc) = (Vec::new(), 0u32, 0u32);
    for r in 0..n {
        if idx[r] != u32::MAX {
            continue;
        }
        let mut call = vec![(r, 0usize)];
        while let Some(&mut (v, ref mut e)) = call.last_mut() {
            if *e == 0 {
                idx[v] = t;
                low[v] = t;
                t += 1;
                st.push(v);
            }
            if *e < adj[v].len() {
                let w = adj[v][*e] as usize;
                *e += 1;
                if idx[w] == u32::MAX {
                    call.push((w, 0));
                } else if comp[w] == u32::MAX {
                    low[v] = low[v].min(idx[w]);
                }
                continue;
            }
            call.pop();
            if let Some(&(q, _)) = call.last() {
                low[q] = low[q].min(low[v]);
            }
            if low[v] == idx[v] {
                while let Some(w) = st.pop() {
                    comp[w] = nc;
                    if w == v {
                        break;
                    }
                }
                nc += 1;
            }
        }
    }
    comp
}

/// 最大流 (Dinic)。値が `lim` に届いたら打ち切る。辺は 2 つ組 (e と e ^ 1)
struct Flow {
    head: Vec<Vec<u32>>,
    to: Vec<u32>,
    cap: Vec<f64>,
    cap0: Vec<f64>,
}

impl Flow {
    fn new(n: usize) -> Self {
        Flow { head: vec![Vec::new(); n], to: Vec::new(), cap: Vec::new(), cap0: Vec::new() }
    }
    fn edge(&mut self, a: usize, b: usize, c: f64) {
        self.head[a].push(self.to.len() as u32);
        self.to.push(b as u32);
        self.cap0.push(c);
        self.head[b].push(self.to.len() as u32);
        self.to.push(a as u32);
        self.cap0.push(0.0);
    }
    /// s から t への流れの値 (lim で打ち切り) と、打ち切らなければ s の側の節点
    fn run(&mut self, s: usize, t: usize, lim: f64, work: &mut u64) -> (f64, Option<Vec<usize>>) {
        self.cap.clone_from(&self.cap0);
        *work += self.cap.len() as u64;
        let n = self.head.len();
        let mut val = 0.0;
        loop {
            let mut lev = vec![u32::MAX; n];
            lev[s] = 0;
            let mut q = vec![s];
            let mut h = 0;
            while h < q.len() {
                let v = q[h];
                h += 1;
                *work += self.head[v].len() as u64;
                for &e in &self.head[v] {
                    let w = self.to[e as usize] as usize;
                    if self.cap[e as usize] > EPS && lev[w] == u32::MAX {
                        lev[w] = lev[v] + 1;
                        q.push(w);
                    }
                }
            }
            if lev[t] == u32::MAX {
                return (val, Some(q));
            }
            let mut it = vec![0usize; n];
            let mut path: Vec<u32> = Vec::new();
            let mut v = s;
            loop {
                if v == t {
                    let f = path.iter().map(|&e| self.cap[e as usize]).fold(f64::INFINITY, f64::min);
                    val += f;
                    for &e in &path {
                        self.cap[e as usize] -= f;
                        self.cap[e as usize ^ 1] += f;
                    }
                    *work += 2 * path.len() as u64;
                    if val >= lim {
                        return (val, None);
                    }
                    path.clear();
                    v = s;
                    continue;
                }
                if it[v] < self.head[v].len() {
                    let e = self.head[v][it[v]] as usize;
                    let w = self.to[e] as usize;
                    *work += 1;
                    if self.cap[e] > EPS && lev[w] == lev[v] + 1 {
                        path.push(e as u32);
                        v = w;
                    } else {
                        it[v] += 1;
                    }
                } else if let Some(e) = path.pop() {
                    lev[v] = u32::MAX;
                    v = self.to[e as usize ^ 1] as usize;
                    it[v] += 1;
                } else {
                    break;
                }
            }
        }
    }
}

pub(crate) type Row = (Vec<(usize, f64)>, f64);

impl Data {
    fn val(&self, a: &Arc, x: &[f64]) -> f64 {
        let v = x[a.lit as usize / 2].clamp(0.0, 1.0);
        if a.lit & 1 == 1 { 1.0 - v } else { v }
    }

    /// 弧の番号の集まりを「文字ごとに 1 本」にする (同じ文字の弧が 2 本あると、組の和が 1 を越える)。`w` の大きいもの、同じなら番号の小さいものを残す
    fn by_lit(&self, k: &[u32], w: &dyn Fn(u32) -> f64) -> Vec<u32> {
        let mut l = k.to_vec();
        l.sort_by(|&a, &b| self.arcs[a as usize].lit.cmp(&self.arcs[b as usize].lit).then(w(b).total_cmp(&w(a))).then(a.cmp(&b)));
        l.dedup_by_key(|a| self.arcs[*a as usize].lit);
        l
    }

    /// 節点ごとに、今の点で値の和が最大の組 (弧の番号)。閉路に乗る弧だけ
    fn best_groups(&self, side: &[Vec<u32>], y: &[f64], work: &mut u64) -> Vec<Vec<u32>> {
        side.iter()
            .map(|l| {
                let l: Vec<u32> = l.iter().copied().filter(|&k| self.cyc[k as usize]).collect();
                let Some(&one) = l.iter().max_by(|&&a, &&b| y[a as usize].total_cmp(&y[b as usize]).then(b.cmp(&a))) else { return Vec::new() };
                let mut m: Vec<(u32, u32)> = l.iter().flat_map(|&k| self.grp[k as usize].iter().map(move |&g| (g, k))).collect();
                *work += (l.len() + m.len()) as u64;
                m.sort_unstable();
                let mut best = (y[one as usize], vec![one]);
                for c in m.chunk_by(|a, b| a.0 == b.0) {
                    let k: Vec<u32> = c.iter().map(|e| e.1).collect();
                    let k = self.by_lit(&k, &|a| self.arcs[a as usize].g);
                    let s: f64 = k.iter().map(|&a| y[a as usize]).sum();
                    if s > best.0 + EPS || (s >= best.0 - EPS && k.len() > best.1.len()) {
                        best = (s, k);
                    }
                }
                best.1
            })
            .collect()
    }

    /// 文字の係数の和を列の行にする
    fn add_lit(&self, d: &mut Vec<(usize, f64)>, rhs: &mut f64, k: u32, c: f64) {
        let l = self.arcs[k as usize].lit;
        if l & 1 == 1 {
            d.push((l as usize / 2, -c));
            *rhs -= c;
        } else {
            d.push((l as usize / 2, c));
        }
    }

    fn finish(mut d: Vec<(usize, f64)>, rhs: f64) -> Row {
        d.sort_by_key(|e| e.0);
        let mut r: Vec<(usize, f64)> = Vec::with_capacity(d.len());
        for (j, c) in d {
            match r.last_mut() {
                Some(e) if e.0 == j => e.1 += c,
                _ => r.push((j, c)),
            }
        }
        r.retain(|e| e.1 != 0.0);
        (r, rhs)
    }

    /// 部分巡回 (`sec`) と容量 (`cap`) のカット。返り値は (破れ / 長さ, 行)
    fn cycle_cuts(&self, y: &[f64], sec: bool, cap: bool, work: &mut u64) -> Vec<(f64, Row)> {
        let n = self.node.len();
        let q = [self.best_groups(&self.out, y, work), self.best_groups(&self.inn, y, work)];
        let mut both = vec![0u8; self.arcs.len()];
        q.iter().for_each(|q| q.iter().flatten().for_each(|&k| both[k as usize] += 1));
        let mut res: Vec<(f64, Row)> = Vec::new();
        let mut seen: HashSet<Vec<usize>> = HashSet::default();
        let mut mark = vec![false; n];
        let mut eval = |s: &[usize], work: &mut u64| {
            let mut s = s.to_vec();
            s.sort_unstable();
            if s.len() < 2 || seen.contains(&s) {
                return;
            }
            s.iter().for_each(|&i| mark[i] = true);
            let mut push = |k: Vec<u32>, rhs: f64| {
                let v = k.iter().map(|&a| y[a as usize]).sum::<f64>() - rhs;
                if v > 1e-4 {
                    let (mut d, mut r) = (Vec::with_capacity(k.len()), rhs);
                    k.iter().for_each(|&a| self.add_lit(&mut d, &mut r, a, 1.0));
                    res.push((v / (k.len() as f64).sqrt(), Self::finish(d, r)));
                }
            };
            for (side, q) in q.iter().enumerate() {
                *work += s.iter().map(|&i| q[i].len() as u64).sum::<u64>();
                let far = |k: u32| if side == 0 { self.arcs[k as usize].v } else { self.arcs[k as usize].u } as usize;
                if sec {
                    push(s.iter().flat_map(|&i| q[i].iter().copied()).filter(|&k| mark[far(k)]).collect(), s.len() as f64 - 1.0);
                }
                if cap && side == 0 {
                    let k: Vec<u32> = s.iter().flat_map(|&i| q[i].iter().copied()).filter(|&k| both[k as usize] == 2 && mark[far(k)]).collect();
                    let mut w: HashMap<usize, f64> = HashMap::default();
                    k.iter().for_each(|&a| {
                        let e = w.entry(far(a)).or_insert(f64::INFINITY);
                        *e = e.min(self.arcs[a as usize].g);
                    });
                    // 足す順を節点の番号の順にして、丸めを決まった値にする
                    let wj = |j: usize| w.get(&j).copied().unwrap_or(0.0);
                    let c = s.iter().map(|&j| self.ub[j]).fold(f64::NEG_INFINITY, f64::max) - s.iter().map(|&j| self.lb[j] - wj(j)).fold(f64::INFINITY, f64::min);
                    if c.is_finite() && c > 0.0 {
                        // 境界と行の許容の分だけ道を長めに見る
                        let paths = (s.iter().map(|&j| wj(j)).sum::<f64>() / c - 1e-4).ceil();
                        if paths > 1.0 {
                            push(k, s.len() as f64 - paths);
                        }
                    }
                }
            }
            s.iter().for_each(|&i| mark[i] = false);
            seen.insert(s);
        };
        for (side, q) in q.iter().enumerate() {
            let far = |k: u32| if side == 0 { self.arcs[k as usize].v } else { self.arcs[k as usize].u } as usize;
            let adj: Vec<Vec<u32>> = q.iter().map(|l| l.iter().filter(|&&k| y[k as usize] > 1e-6).map(|&k| far(k) as u32).collect()).collect();
            let comp = scc(&adj);
            *work += self.arcs.len() as u64;
            let nc = comp.iter().max().map_or(0, |c| *c as usize + 1);
            let mut mem = vec![Vec::new(); nc];
            comp.iter().enumerate().for_each(|(i, &c)| mem[c as usize].push(i));
            let mut loc = vec![usize::MAX; n];
            for c in mem.iter().filter(|c| c.len() >= 2) {
                eval(c, work);
                c.iter().enumerate().for_each(|(t, &i)| loc[i] = t);
                let m = c.len();
                let mut f = Flow::new(m + 1);
                for (t, &i) in c.iter().enumerate() {
                    let mut leave = 1.0;
                    for &k in &q[i] {
                        let v = y[k as usize];
                        if v > 1e-6 && comp[far(k)] == comp[i] && far(k) != i {
                            f.edge(t, loc[far(k)], v);
                            leave -= v;
                        }
                    }
                    f.edge(t, m, leave.max(0.0));
                }
                let mut done = vec![false; m];
                for r in 0..m {
                    if done[r] {
                        continue;
                    }
                    // 流れの値 = S の足りない分。1 未満なら部分巡回が破れる。容量の候補には 1 以上の S も使うので、打ち切らずに最後まで流す
                    let (v, s) = f.run(r, m, if cap { f64::INFINITY } else { 1.0 - 1e-4 }, work);
                    if let Some(s) = s {
                        if v < 1.0 - 1e-4 {
                            s.iter().for_each(|&t| done[t] = true);
                        }
                        eval(&s.iter().map(|&t| c[t]).collect::<Vec<_>>(), work);
                    }
                }
            }
        }
        if cap {
            // 容量の候補: 両方の組に入る弧を値の大きい順につないだ塊
            let mut e: Vec<u32> = (0..self.arcs.len() as u32).filter(|&k| both[k as usize] == 2 && y[k as usize] > 1e-6).collect();
            e.sort_by(|&a, &b| y[b as usize].total_cmp(&y[a as usize]).then(a.cmp(&b)));
            let mut id: Vec<usize> = (0..n).collect();
            let mut mem: Vec<Vec<usize>> = (0..n).map(|i| vec![i]).collect();
            for k in e {
                let (mut a, mut b) = (id[self.arcs[k as usize].u as usize], id[self.arcs[k as usize].v as usize]);
                if a == b {
                    continue;
                }
                if mem[a].len() < mem[b].len() {
                    std::mem::swap(&mut a, &mut b);
                }
                let t = std::mem::take(&mut mem[b]);
                *work += t.len() as u64;
                t.iter().for_each(|&i| id[i] = a);
                mem[a].extend(t);
                eval(&mem[a], work);
            }
        }
        res
    }

    /// 持ち上げた行 (弧ごとと u だけの形)。組は、点 `x` で引ける量が最大のもの
    fn lifted(&self, y: &[f64], x: &[f64], work: &mut u64) -> Vec<(f64, Row)> {
        let up = |k: u32| (self.ub[self.arcs[k as usize].u as usize] - self.ub[self.arcs[k as usize].v as usize] + self.arcs[k as usize].g).max(0.0);
        let dn = |k: u32| (self.lb[self.arcs[k as usize].u as usize] + self.arcs[k as usize].g - self.lb[self.arcs[k as usize].v as usize]).max(0.0);
        // 節点ごとの組の一覧: (組, 引ける量の和, 弧)。組のない弧は 1 本だけの組 (番号は u32::MAX)
        type Groups = Vec<Vec<(u32, f64, Vec<u32>)>>;
        let build = |side: &[Vec<u32>], c: &dyn Fn(u32) -> f64, work: &mut u64| -> Groups {
            side.iter()
                .map(|l| {
                    let mut m: Vec<(u32, u32)> = l.iter().filter(|&&k| c(k) > EPS).flat_map(|&k| self.grp[k as usize].iter().map(move |&g| (g, k)).chain([(u32::MAX, k)])).collect();
                    m.sort_unstable();
                    *work += m.len() as u64 + l.len() as u64;
                    let mut r: Vec<(u32, f64, Vec<u32>)> = Vec::new();
                    for q in m.chunk_by(|a, b| a.0 == b.0 && a.0 != u32::MAX) {
                        let k: Vec<u32> = q.iter().map(|e| e.1).collect();
                        let k = self.by_lit(&k, c);
                        r.push((q[0].0, k.iter().map(|&a| c(a) * y[a as usize]).sum(), k));
                    }
                    r
                })
                .collect()
        };
        let (o, i) = (build(&self.out, &up, work), build(&self.inn, &dn, work));
        let mut res: Vec<(f64, Row)> = Vec::new();
        let mut push = |d: Vec<(usize, f64)>, r: f64, work: &mut u64| {
            *work += d.len() as u64;
            let (d, r) = Self::finish(d, r);
            let v = d.iter().map(|&(j, c)| c * x[j]).sum::<f64>() - r;
            let n = d.iter().map(|e| e.1 * e.1).sum::<f64>().sqrt();
            if d.len() > 1 && v > 1e-4 * n && r.is_finite() && n.is_finite() {
                res.push((v / n, (d, r)));
            }
        };
        let top = |g: &[(u32, f64, Vec<u32>)]| g.iter().enumerate().max_by(|a, b| a.1.1.total_cmp(&b.1.1).then(b.0.cmp(&a.0))).map(|e| e.0);
        for (v, &j) in self.node.iter().enumerate() {
            // u だけの形
            for (g, c, b, s) in [(&o[v], &up as &dyn Fn(u32) -> f64, self.ub[v], 1.0), (&i[v], &dn as &dyn Fn(u32) -> f64, -self.lb[v], -1.0)] {
                let Some(t) = top(g).filter(|&t| b.is_finite() && s * x[j] + g[t].1 > b + 1e-6) else { continue };
                let (mut d, mut r) = (vec![(j, s)], b);
                g[t].2.iter().for_each(|&k| self.add_lit(&mut d, &mut r, k, c(k)));
                push(d, r, work);
            }
        }
        for (k, a) in self.arcs.iter().enumerate() {
            let k = k as u32;
            let (u, v) = (a.u as usize, a.v as usize);
            let b = self.ub[u] - self.lb[v];
            // 緩い行 (大 M がきつくない元の行も) は、文字が真のときの右辺 −g と、偽のときの b の間を結ぶ
            if !b.is_finite() || b + a.g <= 0.0 {
                continue;
            }
            // 弧 k の文字を含む組のうち、k のほかの文字で引ける量が最大のもの
            let pick = |g: &[(u32, f64, Vec<u32>)], c: &dyn Fn(u32) -> f64| -> Option<(usize, f64)> {
                let mut best: Option<(usize, f64)> = None;
                for &q in &self.grp[k as usize] {
                    if let Ok(t) = g.binary_search_by_key(&q, |e| e.0) {
                        let own: f64 = g[t].2.iter().filter(|&&z| self.arcs[z as usize].lit == a.lit).map(|&z| c(z) * y[z as usize]).sum();
                        let s = g[t].1 - own;
                        if best.is_none_or(|e| s > e.1 + EPS) {
                            best = Some((t, s));
                        }
                    }
                }
                best
            };
            *work += 2;
            let (po, pi) = (pick(&o[u], &up), pick(&i[v], &dn));
            let act = x[self.node[u]] - x[self.node[v]] + (b + a.g) * y[k as usize] + po.map_or(0.0, |e| e.1) + pi.map_or(0.0, |e| e.1);
            if act <= b + 1e-6 {
                continue;
            }
            let (mut d, mut r) = (vec![(self.node[u], 1.0), (self.node[v], -1.0)], b);
            self.add_lit(&mut d, &mut r, k, b + a.g);
            if let Some((t, _)) = po {
                o[u][t].2.iter().filter(|&&z| self.arcs[z as usize].lit != a.lit).for_each(|&z| self.add_lit(&mut d, &mut r, z, up(z)));
            }
            if let Some((t, _)) = pi {
                i[v][t].2.iter().filter(|&&z| self.arcs[z as usize].lit != a.lit).for_each(|&z| self.add_lit(&mut d, &mut r, z, dn(z)));
            }
            push(d, r, work);
        }
        res
    }
}

/// 問題 `p` の点 `x` が破るカットを、破れの大きい順に `ENOMOTO_T_MIP_MTZ_MAX` (300) 本まで返す。`p` の行と境界だけから出るので大域に成り立つ
pub(crate) fn separate(p: &MipProblem, x: &[f64], verbose: bool) -> Vec<Row> {
    let d = DATA.with(|c| {
        let mut c = c.borrow_mut();
        if c.as_ref().is_none_or(|(k, _)| !k.is(p)) {
            let t = std::time::Instant::now();
            let d = detect(p);
            if verbose {
                eprintln!("MIP: MTZ ({:.3}s): {} order arcs on {} nodes, {} arcs in cycles, {} arcs with an at-most-one row", t.elapsed().as_secs_f64(), d.arcs.len(), d.node.len(), d.cyc.iter().filter(|c| **c).count(), d.grp.iter().filter(|g| !g.is_empty()).count());
            }
            *c = Some((RowsKey::of(p), Rc::new(d)));
        }
        c.as_ref().unwrap().1.clone()
    });
    // `s`・`c` は閉路に乗る弧がなければ出ない (手間も時計に足さない)
    if d.arcs.is_empty() || x.len() < p.n || !(has('l') || d.cyc.contains(&true)) {
        return Vec::new();
    }
    let mut r = cuts(&d, x, has('l'), has('s'), has('c'));
    r.truncate(tunable!("ENOMOTO_T_MIP_MTZ_MAX", 300usize, usize));
    if !r.is_empty() {
        ALL[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        ALL[1].fetch_add(r.len() as u64, std::sync::atomic::Ordering::Relaxed);
    }
    r.into_iter().map(|e| e.1).collect()
}

fn cuts(d: &Data, x: &[f64], l: bool, s: bool, c: bool) -> Vec<(f64, Row)> {
    let mut work = d.arcs.len() as u64;
    let y: Vec<f64> = d.arcs.iter().map(|a| d.val(a, x)).collect();
    let mut r = if (s || c) && d.cyc.contains(&true) { d.cycle_cuts(&y, s, c, &mut work) } else { Vec::new() };
    if l {
        r.extend(d.lifted(&y, x, &mut work));
    }
    crate::ticks::add(crate::ticks::SEP, work);
    r.sort_by(|a, b| b.0.total_cmp(&a.0));
    r
}

#[cfg(test)]
mod tests {
    use super::*;
    const INF: f64 = f64::INFINITY;

    struct Rng(u64);
    impl Rng {
        fn n(&mut self, k: u64) -> u64 {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (self.0 >> 33) % k
        }
        fn f(&mut self) -> f64 {
            self.n(1 << 20) as f64 / f64::from(1 << 20)
        }
    }

    /// 節点 `k` 個 (列 0..k)、弧の 0-1 列 (列 k..)。次数の行は半分の割合で落とす。間隔・境界・大 M は乱数。返り値は (問題, k)
    fn random(g: &mut Rng) -> (MipProblem, usize) {
        let k = 2 + g.n(3) as usize;
        let mut pairs: Vec<(usize, usize)> = (0..k).flat_map(|i| (0..k).map(move |j| (i, j))).filter(|(i, j)| i != j).collect();
        while pairs.len() > 8 {
            let t = g.n(pairs.len() as u64) as usize;
            pairs.remove(t);
        }
        if pairs.len() < 8 && g.n(3) == 0 {
            let t = pairs[g.n(pairs.len() as u64) as usize];
            pairs.push(t);
        }
        let nb = pairs.len();
        let mut lo: Vec<f64> = (0..k).map(|_| g.n(3) as f64).collect();
        let mut up: Vec<f64> = lo.iter().map(|l| l + 1.0 + g.n(4) as f64).collect();
        lo.extend(vec![0.0; nb]);
        up.extend(vec![1.0; nb]);
        let (mut rows, mut rl, mut ru) = (Vec::new(), Vec::new(), Vec::new());
        let dem: Vec<f64> = (0..k).map(|_| 1.0 + g.n(3) as f64).collect();
        let same = g.n(2) == 0;
        for (t, &(i, j)) in pairs.iter().enumerate() {
            let gap = if same { dem[j] } else { (1 + g.n(6)) as f64 / 2.0 };
            let m = up[i] - lo[j] + gap + g.n(3) as f64 * f64::from(g.n(2) as u32);
            let a = [1.0, 2.0, 0.5][g.n(3) as usize];
            let mut r = vec![(i, a), (j, -a)];
            let mut b = a * (m - gap);
            if g.n(5) == 0 {
                // y = 0 のとき効く形
                r.push((k + t, -a * m));
                b -= a * m;
            } else {
                r.push((k + t, a * m));
            }
            // 逆向きの弧の列に負の係数 (間隔が減る) か正の係数
            if g.n(4) == 0 {
                if let Some(q) = pairs.iter().position(|&e| e == (j, i)) {
                    r.push((k + q, a * (g.n(3) as f64 - 1.0) * 0.5));
                    r.retain(|e| e.1 != 0.0);
                }
            }
            r.sort_by_key(|e| e.0);
            if g.n(3) == 0 {
                rows.push(r.into_iter().map(|(j, v)| (j, -v)).collect());
                rl.push(-b);
                ru.push(INF);
            } else {
                rows.push(r);
                rl.push(-INF);
                ru.push(b);
            }
        }
        for v in 0..k {
            for side in 0..2 {
                let r: Vec<(usize, f64)> = pairs.iter().enumerate().filter(|(_, e)| if side == 0 { e.0 == v } else { e.1 == v }).map(|(t, _)| (k + t, 1.0)).collect();
                if r.len() > 1 && g.n(3) > 0 {
                    let mut r = r;
                    let mut b = if g.n(8) == 0 { 2.0 } else { 1.0 };
                    if g.n(4) == 0 {
                        // 連続列 (下限 0.5) も入る行
                        r.push((lo.len(), 1.0));
                        lo.push(0.5);
                        up.push(2.0);
                        b += [0.0, 0.5][g.n(2) as usize];
                    }
                    rows.push(r);
                    rl.push(-INF);
                    ru.push(b);
                }
            }
        }
        let n = lo.len();
        let is_int = (0..n).map(|j| j >= k && j < k + nb).collect();
        (MipProblem::from_rows(lo, up, vec![0.0; n], 0.0, 1.0, is_int, rows, rl, ru), k)
    }

    /// 0-1 の割り当て全部で、行を満たす u がカットを破らないことを確かめる。0-1 列を決めると行は u の差の上限だけになり、カットの u の側は
    /// 差 1 つか u 1 つなので、最大値は最短路 (境界は始点からの辺) でちょうど出る
    #[test]
    fn mtz_cuts_keep_all_solutions() {
        let mut g = Rng(20261229);
        let mut kinds = [0usize; 3];
        for _ in 0..3000 {
            let (p, k) = random(&mut g);
            let d = detect(&p);
            let mut all: Vec<(usize, Row)> = Vec::new();
            for t in 0..12 {
                // 点は乱数 (実行可能とは限らない)。3 回に 1 回は 1 に寄せる
                let x: Vec<f64> = (0..p.n).map(|j| p.col_lo[j] + (p.col_up[j] - p.col_lo[j]) * if t % 3 == 0 { 0.5 + g.f() / 2.0 } else { g.f() }).collect();
                for (q, (l, s, c)) in [(true, false, false), (false, true, false), (false, false, true)].into_iter().enumerate() {
                    let r = cuts(&d, &x, l, s, c);
                    kinds[q] += r.len();
                    all.extend(r.into_iter().map(|e| (q, e.1)));
                }
            }
            let nb = p.is_int.iter().filter(|b| **b).count();
            'asg: for m in 0..1u32 << nb {
                // 次数の行の連続列は、行がいちばん緩む下限に置く
                let y = |j: usize| if j >= k + nb { p.col_lo[j] } else { f64::from(m >> (j - k) & 1) };
                // w[a][b]: u_a − u_b の上限。番号 k は値 0 の始点
                let mut w = vec![vec![INF; k + 1]; k + 1];
                for v in 0..k {
                    w[v][k] = p.col_up[v];
                    w[k][v] = -p.col_lo[v];
                    w[v][v] = 0.0;
                }
                w[k][k] = 0.0;
                for (i, r) in p.rows.iter().enumerate() {
                    let fix: f64 = r.iter().filter(|e| e.0 >= k).map(|e| e.1 * y(e.0)).sum();
                    let u: Vec<(usize, f64)> = r.iter().copied().filter(|e| e.0 < k).collect();
                    for (s, b) in [(1.0, p.row_up[i] - fix), (-1.0, fix - p.row_lo[i])] {
                        if u.is_empty() {
                            if b < 0.0 {
                                continue 'asg;
                            }
                        } else if b.is_finite() {
                            let (a, c) = if s * u[0].1 > 0.0 { (u[0].0, u[1].0) } else { (u[1].0, u[0].0) };
                            w[a][c] = w[a][c].min(b / u[0].1.abs());
                        }
                    }
                }
                for q in 0..=k {
                    for a in 0..=k {
                        for b in 0..=k {
                            w[a][b] = w[a][b].min(w[a][q] + w[q][b]);
                        }
                    }
                }
                if (0..=k).any(|v| w[v][v] < 0.0) {
                    continue;
                }
                for (q, (r, b)) in &all {
                    let (mut plus, mut minus, mut act) = (k, k, 0.0);
                    for &(j, c) in r {
                        if j >= k {
                            act += c * y(j);
                        } else if c > 0.0 {
                            assert!(c == 1.0 && plus == k);
                            plus = j;
                        } else {
                            assert!(c == -1.0 && minus == k);
                            minus = j;
                        }
                    }
                    assert!(act + w[plus][minus] <= b + 1e-9, "kind {q}: {r:?} <= {b}, assignment {m:b}, rows {:?} {:?} {:?}", p.rows, p.row_lo, p.row_up);
                }
            }
        }
        assert!(kinds.iter().all(|&k| k > 1000), "{kinds:?}");
    }

    #[test]
    fn mtz_finds_subtours_and_paths() {
        // 4 節点の荷重の式 u_i − u_j + (Q + q) x_ij ≤ Q (Q = 5、q = 2、u は [2, 5])。次数の行つき
        let (k, cap, dem) = (4usize, 5.0, 2.0);
        let e: Vec<(usize, usize)> = (0..k).flat_map(|i| (0..k).map(move |j| (i, j))).filter(|(i, j)| i != j).collect();
        let mut rows: Vec<Vec<(usize, f64)>> = e.iter().enumerate().map(|(t, &(i, j))| vec![(i.min(j), if i < j { 1.0 } else { -1.0 }), (i.max(j), if i < j { -1.0 } else { 1.0 }), (k + t, cap)]).collect();
        let mut ru = vec![cap - dem; e.len()];
        for v in 0..k {
            for side in 0..2 {
                rows.push(e.iter().enumerate().filter(|(_, a)| (if side == 0 { a.0 } else { a.1 }) == v).map(|(t, _)| (k + t, 1.0)).collect());
                ru.push(1.0);
            }
        }
        let n = k + e.len();
        let (mut lo, mut up) = (vec![dem; k], vec![cap; k]);
        lo.resize(n, 0.0);
        up.resize(n, 1.0);
        let p = MipProblem::from_rows(lo, up, vec![0.0; n], 0.0, 1.0, (0..n).map(|j| j >= k).collect(), rows, vec![-INF; ru.len()], ru);
        let d = detect(&p);
        assert_eq!((d.arcs.len(), d.node.len()), (12, 4));
        // 3 循環に 0.9 ずつ: 部分巡回 (Σ ≤ 2) が破れる
        let mut x = vec![3.0; n];
        x[k..].fill(0.0);
        for a in [(0, 1), (1, 2), (2, 0)] {
            x[k + e.iter().position(|&b| b == a).unwrap()] = 0.9;
        }
        let r = cuts(&d, &x, false, true, false);
        assert!(r.iter().any(|c| c.1.1 == 2.0), "{r:?}");
        // 荷重 2 が 4 つで容量 5: 道は 2 本以上なので Σ ≤ 2
        let r = cuts(&d, &x, false, false, true);
        assert!(r.iter().any(|c| c.1.1 == 1.0), "{r:?}");
    }
}
