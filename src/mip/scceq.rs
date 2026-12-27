//! 試作 `ENOMOTO_MIP_SCCEQ` (既定は切。親の依頼・利用者の了承、analysis/satcp_survey_20261207 の優先順 2、analysis/cpsat_presolve_20261207 の 7.1 節の (a)、
//! 記録は analysis/scceq_20261207): 0-1 の文字の含意のグラフを 1 つにまとめ、強連結成分 (Tarjan) で同値 x = y・x = 1 − y を見つけて前処理の代入で列を消す。
//!
//! - 文字は衝突の組 ([`super::problem::MipProblem::conflict_edges`]) と同じ: `2j` が x_j = 1、`2j + 1` が x_j = 0、否定は `^ 1`。
//!   組 (a, b) (a と b は同時に真にならない) は含意 a → ¬b と b → ¬a。
//! - グラフの材料: 行 (長さ 2 の行も、ナップサックの形の行の衝突も。どの 2 文字が衝突するかは [`super::clique::CliqueGraph`] と同じ判定)、
//!   プロービングの含意 (衝突の組)、PRELCG の回で学んだ長さ 2 の節、再スタートの前に木と LCG で学んだ長さ 2 の節 ([`note_pairs`])。
//!   行の衝突は組に広げず、補助の節点の鎖 (前から・後ろからの累積) で表す (行の長さに比例する辺の数で、文字の間の到達はちょうど行の含意と同じ)。
//! - 強連結成分の中の文字は互いに同値。代表 (列の番号が最小の文字) と他の文字の組を、同値な 0-1 列の組 ([`super::PROBE_EQUIV`] と同じ形) として返し、
//!   前処理の 2 項の等式の消去が列を代入で消す (後処理は前処理の手順がする)。x と ¬x が同じ成分なら実行不能。
//! - 固定 (時刻印、unhiding): 探索 (DFS) の木で、文字 l の成分の根の子孫に ¬l があれば l → ¬l なので l は偽。
//! - 推移簡約 (unhiding、文字 `u`): プロービングの組のうち、どちらの向きも木の辺でなく、木の上の別の道で着く (時刻印の区間の包含) ものを捨てる。
//!   木の辺に使われた組は残す (捨てた組の根拠の道は、行か残した組だけでできている)。
//! - 木の含意の表には入れない (LEARN2 の `p`・`t` で bnatt が遅くなった。analysis/learn2_20261205)。
//! - 手数の配り方 (閾値なし): 1 回目はいつも回す。2 回目からは、成果 (消えた列 + 固定) のなかった回の手数の合計が、成果のあった回の手数と
//!   1 回目の手数の和を越えない間だけ回す。前の回から材料 (自由な 0-1 列の数・組の数・学んだ節の数) が変わっていなければ回さない。
use super::problem::MipProblem;
use std::cell::RefCell;

/// `ENOMOTO_MIP_SCCEQ` (既定は切)。`1` は全部の文字 (`plru`)。値の文字:
/// - `p`: 前処理のプロービングの後 (再スタートの前処理も) で回す
/// - `l`: PRELCG の回の終わりで、長さ 2 の節が増えたときに回す (見つけた同値は PRELCG の同値と同じ道で返す)
/// - `r`: 再スタートの前に、木と LCG で学んだ長さ 2 の 0-1 の節を材料に渡す
/// - `u`: 推移簡約で要らないプロービングの組を捨てる
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SCCEQ").is_some_and(|v| !v.is_empty() && v != "0" && v != "off")
}

pub(crate) fn has(c: char) -> bool {
    on() && env_str!("ENOMOTO_MIP_SCCEQ").is_some_and(|v| v.contains(c) || (v.contains('1') && "plru".contains(c)))
}

#[derive(Default)]
struct State {
    /// 材料に足す長さ 2 の節 (PRELCG の回・再スタートの前に学んだもの。衝突の組の形)
    extra: Vec<(u32, u32)>,
    /// 手数: 全部・成果のあった回・成果のなかった回・1 回目
    work: [u64; 4],
    runs: usize,
    /// 前の回の材料の印 (自由な 0-1 列の数, 組の数, 学んだ節の数, 行の数)
    last: Option<(usize, usize, usize, usize)>,
    /// 合計: 同値, 固定, 捨てた組
    tot: [usize; 3],
}

thread_local! {
    static ST: RefCell<State> = RefCell::new(State::default());
}

/// 求解の始め (最上段) で状態を消す
pub(crate) fn reset() {
    ST.with(|s| *s.borrow_mut() = State::default());
}

/// 材料に長さ 2 の節を足す (大域で正しい節だけを渡すこと)。成分分解の子の求解では使わない (列の番号が違う)
pub(crate) fn note_pairs(pairs: &[(u32, u32)]) {
    if pairs.is_empty() || super::compsplit::in_child() {
        return;
    }
    ST.with(|s| {
        let mut s = s.borrow_mut();
        s.extra.extend(pairs.iter().map(|&(a, b)| (a.min(b), a.max(b))));
        s.extra.sort_unstable();
        s.extra.dedup();
    });
}

/// 再スタートで列を詰めたとき ([`super::restart_drop_fixed`]): 学んだ節を詰めた番号に写す (`keep` は新しい列 -> 元の列、`n` は元の列の数)。
/// 詰めて消えた列に触れる節は捨てる
pub(crate) fn map_cols(n: usize, keep: &[usize]) {
    let mut map = vec![u32::MAX; n];
    for (k, &j) in keep.iter().enumerate() {
        map[j] = k as u32;
    }
    ST.with(|s| {
        let mut s = s.borrow_mut();
        let lit = |l: u32| -> Option<u32> { map.get((l / 2) as usize).filter(|&&m| m != u32::MAX).map(|&m| 2 * m + (l & 1)) };
        let v: Vec<(u32, u32)> = s.extra.iter().filter_map(|&(a, b)| Some((lit(a)?, lit(b)?))).map(|(a, b)| (a.min(b), a.max(b))).collect();
        s.extra = v;
        s.extra.sort_unstable();
        s.extra.dedup();
        s.last = None;
    });
}

/// 合計 (同値, 固定, 捨てた組, 回数)
pub(crate) fn totals() -> (usize, usize, usize, usize) {
    ST.with(|s| {
        let s = s.borrow();
        (s.tot[0], s.tot[1], s.tot[2], s.runs)
    })
}

/// 求解の終わりに合計を出す (最上段の求解の間持つ)
pub(crate) struct Summary(pub bool);

impl Drop for Summary {
    fn drop(&mut self) {
        if self.0 && on() {
            let (e, f, r, k) = totals();
            eprintln!("MIP: SCCEQ: total {k} runs, equivalences {e}, fixings {f}, transitive pairs removed {r}");
        }
    }
}

/// 結果
pub(crate) struct Out {
    /// 同値な 0-1 列の組 (j, k, 否定か): 否定でなければ x_k = x_j、否定なら x_k = 1 − x_j
    pub equiv: Vec<(usize, usize, bool)>,
    /// 固定 (列, 値 0 か 1)
    pub fix: Vec<(usize, f64)>,
    /// 推移簡約で捨てた組の数 (`pairs` から除いた)
    pub removed: usize,
}

/// 補助の節点を含む有向グラフ (辺は (始, 終, 出どころ)。出どころは組の番号、行・学んだ節は `u32::MAX`)
struct G {
    nodes: usize,
    edges: Vec<(u32, u32, u32)>,
}

impl G {
    fn node(&mut self) -> u32 {
        self.nodes += 1;
        (self.nodes - 1) as u32
    }
    fn add(&mut self, u: u32, v: u32, o: u32) {
        self.edges.push((u, v, o));
    }
    /// 鎖: `targets[i]` に向かう節点 C_i と C_i → C_{i−1} (C_i から targets[0..=i] に着く)
    fn chain(&mut self, targets: &[u32]) -> Vec<u32> {
        let mut c = Vec::with_capacity(targets.len());
        for (i, &t) in targets.iter().enumerate() {
            let x = self.node();
            self.add(x, t, u32::MAX);
            if i > 0 {
                self.add(x, c[i - 1], u32::MAX);
            }
            c.push(x);
        }
        c
    }
}

/// 行 `lo <= Σ a x <= up` の両側から、文字の衝突を鎖で足す (判定は [`super::clique::CliqueGraph`] と同じ: 2 文字を真にした増分の和が余裕を越える)
fn add_rows(p: &MipProblem, lo: &[f64], up: &[f64], free: &[bool], g: &mut G) {
    let mut lits: Vec<(f64, u32)> = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        let err = crate::presolve::rowerr::logic(r);
        for (sign, b) in [(1.0, p.row_up[i] + err), (-1.0, err - p.row_lo[i])] {
            if !b.is_finite() {
                continue;
            }
            lits.clear();
            let mut minact = 0.0;
            let mut ok = true;
            for &(j, a0) in r {
                let a = sign * a0;
                let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                if !m.is_finite() {
                    ok = false;
                    break;
                }
                minact += m;
                if free[j] {
                    if a > 0.0 {
                        lits.push((a, 2 * j as u32));
                    } else if a < 0.0 {
                        lits.push((-a, 2 * j as u32 + 1));
                    }
                }
            }
            if !ok || lits.len() < 2 {
                continue;
            }
            let slack = b - minact;
            let tol = 1e-9 * (1.0 + b.abs());
            lits.sort_by(|x, y| y.0.total_cmp(&x.0));
            if lits[0].0 + lits[1].0 <= slack + tol {
                continue;
            }
            let k = lits.len();
            // t[u]: u と衝突する文字は並びの先頭 t[u] 個 (u 自身を含みうる)。重みの降順なので t は増えない
            let mut t = vec![0usize; k];
            let mut q = k;
            for u in 0..k {
                while q > 0 && lits[q - 1].0 + lits[u].0 <= slack + tol {
                    q -= 1;
                }
                t[u] = q;
            }
            // 互いに衝突する先頭 c 個 (2 w_u > 余裕)
            let c = (0..k).take_while(|&u| t[u] > u).count();
            let w: Vec<u32> = lits.iter().map(|x| x.1).collect();
            let neg: Vec<u32> = w.iter().map(|&l| l ^ 1).collect();
            // 先頭の c 個の clique: 前から (P) と後ろから (S) の鎖。小さければ直に
            if c >= 2 {
                if c <= 4 {
                    for u in 0..c {
                        for v in 0..c {
                            if u != v {
                                g.add(w[u], neg[v], u32::MAX);
                            }
                        }
                    }
                } else {
                    let pc = g.chain(&neg[..c]);
                    let rev: Vec<u32> = neg[..c].iter().rev().copied().collect();
                    let sc = g.chain(&rev); // sc[i] は neg[c−1−i..c] に着く
                    for u in 0..c {
                        if u >= 1 {
                            g.add(w[u], pc[u - 1], u32::MAX);
                        }
                        if u + 1 < c {
                            g.add(w[u], sc[c - 2 - u], u32::MAX);
                        }
                    }
                }
            }
            // 先頭の外の u (u ≥ c) は先頭 t[u] 個 (どれも clique の中) と衝突: u → ¬w[0..t[u]]、その対偶は v → ¬w[c..t[v]] (v < c)
            if (c..k).any(|u| t[u] > 0) {
                let big = (c..k).filter(|&u| t[u] > 2).count() > 0;
                let pc = if big { g.chain(&neg[..c.max(1)]) } else { Vec::new() };
                for u in c..k {
                    if t[u] == 0 {
                        break;
                    }
                    if t[u] <= 2 || !big {
                        for v in 0..t[u] {
                            g.add(w[u], neg[v], u32::MAX);
                        }
                    } else {
                        g.add(w[u], pc[t[u] - 1], u32::MAX);
                    }
                }
                let d: Vec<u32> = neg[c..k].to_vec();
                let bigd = (0..c).any(|v| t[v] > c + 2);
                let dc = if bigd { g.chain(&d) } else { Vec::new() };
                for v in 0..c {
                    if t[v] <= c {
                        continue;
                    }
                    if t[v] - c <= 2 || !bigd {
                        for x in c..t[v] {
                            g.add(w[v], neg[x], u32::MAX);
                        }
                    } else {
                        g.add(w[v], dc[t[v] - c - 1], u32::MAX);
                    }
                }
            }
        }
    }
}

/// 回すか (手数の配り)
fn allowed(sig: (usize, usize, usize, usize)) -> bool {
    ST.with(|s| {
        let s = s.borrow();
        if s.last == Some(sig) {
            return false;
        }
        s.runs == 0 || s.work[2] <= s.work[1] + s.work[3]
    })
}

/// 含意のグラフを作って強連結成分・時刻印をとる。`lo`・`up` は今の列の境界、`pairs` は衝突の組 (推移簡約で捨てたものは除かれる)。
/// 実行不能なら `None`。回さなかったら空の結果
pub(crate) fn run(p: &MipProblem, lo: &[f64], up: &[f64], pairs: &mut Vec<(u32, u32)>, prune: bool, place: &str, verbose: bool) -> Option<Out> {
    let n = p.n;
    let empty = Out { equiv: Vec::new(), fix: Vec::new(), removed: 0 };
    let free: Vec<bool> = (0..n).map(|j| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0).collect();
    let nfree = free.iter().filter(|&&f| f).count();
    let extra = if super::compsplit::in_child() { Vec::new() } else { ST.with(|s| s.borrow().extra.clone()) };
    let sig = (nfree, pairs.len(), extra.len(), p.m);
    if nfree < 2 || !allowed(sig) {
        return Some(empty);
    }
    let t0 = std::time::Instant::now();
    let mut g = G { nodes: 2 * n, edges: Vec::new() };
    let okp = |a: u32, b: u32| (a / 2) as usize != (b / 2) as usize || a == b;
    for (k, &(a, b)) in pairs.iter().enumerate() {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        if ja >= n || jb >= n || !free[ja] || !free[jb] || !okp(a, b) {
            continue;
        }
        g.add(a, b ^ 1, k as u32);
        if a != b {
            g.add(b, a ^ 1, k as u32);
        }
    }
    for &(a, b) in &extra {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        if ja >= n || jb >= n || !free[ja] || !free[jb] || !okp(a, b) {
            continue;
        }
        g.add(a, b ^ 1, u32::MAX);
        if a != b {
            g.add(b, a ^ 1, u32::MAX);
        }
    }
    add_rows(p, lo, up, &free, &mut g);
    let nn = g.nodes;
    let core = match solve(&g, n, &free, pairs.len()) {
        Ok(c) => c,
        Err((_, why)) => {
            if verbose {
                eprintln!("MIP: SCCEQ {place}: {why}");
            }
            return None;
        }
    };
    let Core { equiv, fix, ncomp, disc, fin, tree_pair } = core;
    let desc = |a: u32, b: u32| -> bool { disc[a as usize] < disc[b as usize] && fin[b as usize] < fin[a as usize] };
    // 推移簡約: どちらの向きも木の辺でなく、木の上の別の道で着く組を捨てる
    let mut removed = 0usize;
    if prune {
        let mut keep = vec![true; pairs.len()];
        for (k, &(a, b)) in pairs.iter().enumerate() {
            let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
            if tree_pair[k] || ja >= n || jb >= n || !free[ja] || !free[jb] || a == b || ja == jb {
                continue;
            }
            if desc(a, b ^ 1) || desc(b, a ^ 1) {
                keep[k] = false;
                removed += 1;
            }
        }
        if removed > 0 {
            let mut it = keep.iter();
            pairs.retain(|_| *it.next().unwrap());
        }
    }
    let work = (nn + g.edges.len()) as u64;
    let gain = equiv.len() + fix.len();
    ST.with(|s| {
        let mut s = s.borrow_mut();
        if s.runs == 0 {
            s.work[3] = work;
        }
        s.work[0] += work;
        if gain > 0 {
            s.work[1] += work;
        } else {
            s.work[2] += work;
        }
        s.runs += 1;
        s.last = Some(sig);
        s.tot[0] += equiv.len();
        s.tot[1] += fix.len();
        s.tot[2] += removed;
    });
    if verbose {
        eprintln!(
            "MIP: SCCEQ {place}: {} free binaries, {} aux nodes, {} edges ({} pairs, {} learned); {} components; equivalences {}, fixings {}, transitive pairs removed {}; work {work} ({:.3}s)",
            nfree,
            nn - 2 * n,
            g.edges.len(),
            pairs.len() + removed,
            extra.len(),
            ncomp,
            equiv.len(),
            fix.len(),
            removed,
            t0.elapsed().as_secs_f64()
        );
    }
    Some(Out { equiv, fix, removed })
}

/// 試作 `ENOMOTO_MIP_EQLIT` ([`super::eqlit`]): 状態 (手数の配り・材料の印・覚えた組) を使わずに、衝突の組 `pairs` と
/// (`rows` なら) 問題の行から含意のグラフを作り、固定と同値を出す (推移簡約はしない)。`lo`・`up` は列の境界 (自由な 0-1 列を決め、
/// 行の衝突の判定に使う)。実行不能なら `Err((列, 理由))`。手数 (節点 + 辺の数) も返す
pub(crate) fn analyze(p: &MipProblem, lo: &[f64], up: &[f64], pairs: &[(u32, u32)], rows: bool) -> (Result<Out, (usize, String)>, u64) {
    let n = p.n;
    let free: Vec<bool> = (0..n).map(|j| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0).collect();
    let mut g = G { nodes: 2 * n, edges: Vec::new() };
    for &(a, b) in pairs {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        if ja >= n || jb >= n || !free[ja] || !free[jb] || (ja == jb && a != b) {
            continue;
        }
        g.add(a, b ^ 1, u32::MAX);
        if a != b {
            g.add(b, a ^ 1, u32::MAX);
        }
    }
    if rows {
        add_rows(p, lo, up, &free, &mut g);
    }
    let work = (g.nodes + g.edges.len()) as u64;
    let r = solve(&g, n, &free, 0).map(|c| Out { equiv: c.equiv, fix: c.fix, removed: 0 });
    (r, work)
}

/// `ENOMOTO_MIP_PAIRROW` ([`super::pairrow`]): 行・衝突の組に、「同じ量の範囲が交わらない文字は同時に真にならない」を足したグラフで
/// 固定と同値を出す。`ivs` は量ごとの文字の範囲 (外向きに広げてあること)。範囲の端で整列した鎖で表すので辺は文字の数に比例する
pub(crate) fn analyze_ivs(p: &MipProblem, ivs: &[Vec<super::pairrow::Iv>]) -> Result<Out, (usize, String)> {
    let n = p.n;
    let free: Vec<bool> = (0..n).map(|j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0).collect();
    let mut g = G { nodes: 2 * n, edges: Vec::new() };
    for &(a, b) in &p.conflict_edges {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        if ja >= n || jb >= n || !free[ja] || !free[jb] || (ja == jb && a != b) {
            continue;
        }
        g.add(a, b ^ 1, u32::MAX);
        if a != b {
            g.add(b, a ^ 1, u32::MAX);
        }
    }
    add_rows(p, &p.col_lo, &p.col_up, &free, &mut g);
    for v in ivs {
        // 下端の大きい順・上端の小さい順の鎖: C_i は先頭の i+1 個の文字の否定に着く
        let mut lo: Vec<&super::pairrow::Iv> = v.iter().collect();
        lo.sort_by(|a, b| b.lo.total_cmp(&a.lo).then(a.lit.cmp(&b.lit)));
        let mut up: Vec<&super::pairrow::Iv> = v.iter().collect();
        up.sort_by(|a, b| a.up.total_cmp(&b.up).then(a.lit.cmp(&b.lit)));
        let cl = g.chain(&lo.iter().map(|t| t.lit ^ 1).collect::<Vec<u32>>());
        let cu = g.chain(&up.iter().map(|t| t.lit ^ 1).collect::<Vec<u32>>());
        for t in v {
            // t の範囲が空なら自分の鎖に自分が入り、t → ¬t (固定) になる
            let k = lo.partition_point(|b| b.lo > t.up);
            if k > 0 {
                g.add(t.lit, cl[k - 1], u32::MAX);
            }
            let k = up.partition_point(|b| b.up < t.lo);
            if k > 0 {
                g.add(t.lit, cu[k - 1], u32::MAX);
            }
        }
    }
    solve(&g, n, &free, 0).map(|c| Out { equiv: c.equiv, fix: c.fix, removed: 0 })
}

/// [`solve`] の結果: 固定・同値と、推移簡約に使う時刻印 (入った・出た時刻) と木の辺に使われた組
struct Core {
    equiv: Vec<(usize, usize, bool)>,
    fix: Vec<(usize, f64)>,
    ncomp: usize,
    disc: Vec<u32>,
    fin: Vec<u32>,
    tree_pair: Vec<bool>,
}

/// 含意のグラフ `g` (文字の節点 0..2n と補助の節点) の強連結成分 (反復の Tarjan)・時刻印から、固定と同値を出す。
/// `free` の列の文字だけから探す。`npairs` は出どころが組の番号の辺の組の数。実行不能なら (列, 理由) を返す
fn solve(g: &G, n: usize, free: &[bool], npairs: usize) -> Result<Core, (usize, String)> {
    let nn = g.nodes;
    // 隣接 (CSR)
    let mut start = vec![0u32; nn + 1];
    for &(u, _, _) in &g.edges {
        start[u as usize + 1] += 1;
    }
    for i in 0..nn {
        start[i + 1] += start[i];
    }
    let mut pos = start.clone();
    let mut adj = vec![(0u32, 0u32); g.edges.len()];
    for &(u, v, o) in &g.edges {
        adj[pos[u as usize] as usize] = (v, o);
        pos[u as usize] += 1;
    }
    // 反復の Tarjan (時刻印: 入った時刻 disc・出た時刻 fin、木の辺の出どころ)
    const NONE: u32 = u32::MAX;
    let mut disc = vec![NONE; nn];
    let mut fin = vec![0u32; nn];
    let mut low = vec![0u32; nn];
    let mut comp = vec![NONE; nn];
    let mut on_stack = vec![false; nn];
    let mut stack: Vec<u32> = Vec::new();
    let mut call: Vec<(u32, u32)> = Vec::new(); // (節点, 次に見る辺)
    let mut tree_pair = vec![false; npairs];
    let mut comp_root: Vec<u32> = Vec::new();
    let mut clock = 0u32;
    // 文字の節点から始める (補助の節点は文字から着く分だけで足りる)
    for s0 in 0..(2 * n) as u32 {
        if disc[s0 as usize] != NONE || !free[(s0 / 2) as usize] {
            continue;
        }
        disc[s0 as usize] = clock;
        low[s0 as usize] = clock;
        clock += 1;
        stack.push(s0);
        on_stack[s0 as usize] = true;
        call.push((s0, start[s0 as usize]));
        while let Some(&(v, ei)) = call.last() {
            let vi = v as usize;
            if ei < start[vi + 1] {
                call.last_mut().unwrap().1 += 1;
                let (w, o) = adj[ei as usize];
                let wi = w as usize;
                if disc[wi] == NONE {
                    if o != NONE {
                        tree_pair[o as usize] = true;
                    }
                    disc[wi] = clock;
                    low[wi] = clock;
                    clock += 1;
                    stack.push(w);
                    on_stack[wi] = true;
                    call.push((w, start[wi]));
                } else if on_stack[wi] && disc[wi] < low[vi] {
                    low[vi] = disc[wi];
                }
            } else {
                call.pop();
                fin[vi] = clock;
                clock += 1;
                if let Some(&(u, _)) = call.last() {
                    if low[vi] < low[u as usize] {
                        low[u as usize] = low[vi];
                    }
                }
                if low[vi] == disc[vi] {
                    let c = comp_root.len() as u32;
                    comp_root.push(v);
                    loop {
                        let x = stack.pop().unwrap();
                        on_stack[x as usize] = false;
                        comp[x as usize] = c;
                        if x == v {
                            break;
                        }
                    }
                }
            }
        }
    }
    let desc = |a: u32, b: u32| -> bool { disc[a as usize] < disc[b as usize] && fin[b as usize] < fin[a as usize] };
    // 固定: 成分の根から ¬l に着けば、その成分の文字はみな偽
    let ncomp = comp_root.len();
    let mut falsec = vec![false; ncomp];
    for l in 0..(2 * n) as u32 {
        if !free[(l / 2) as usize] {
            continue;
        }
        let c = comp[l as usize];
        if comp[(l ^ 1) as usize] == c {
            return Err(((l / 2) as usize, format!("x{} and its negation are in one component: infeasible", l / 2)));
        }
        let r = comp_root[c as usize];
        if r == l ^ 1 || desc(r, l ^ 1) {
            falsec[c as usize] = true;
        }
    }
    let mut fix = Vec::new();
    for j in 0..n {
        if !free[j] {
            continue;
        }
        let (f1, f0) = (falsec[comp[2 * j] as usize], falsec[comp[2 * j + 1] as usize]);
        match (f1, f0) {
            (true, true) => {
                return Err((j, format!("x{j} implies both values false: infeasible")));
            }
            (true, false) => fix.push((j, 0.0)),
            (false, true) => fix.push((j, 1.0)),
            _ => {}
        }
    }
    // 同値: 成分ごとの代表 (列の番号が最小の文字、x_j = 1 と x_j = 0 の両方の成分に同じ組が出るので、正の文字の成分だけ見る)
    let mut rep = vec![NONE; ncomp];
    for l in 0..(2 * n) as u32 {
        if free[(l / 2) as usize] && rep[comp[l as usize] as usize] == NONE {
            rep[comp[l as usize] as usize] = l;
        }
    }
    let mut fixed = vec![false; n];
    for &(j, _) in &fix {
        fixed[j] = true;
    }
    let mut equiv = Vec::new();
    for j in 0..n {
        if !free[j] || fixed[j] {
            continue;
        }
        let l = 2 * j as u32;
        let r = rep[comp[l as usize] as usize];
        if r / 2 == l / 2 {
            continue;
        }
        // r の成分に ¬ がつく形も、正の文字 l の成分で 1 度だけ数える (l と r の否定が同じ成分なら、¬l と ¬r の成分の代表は別の列)
        equiv.push(((r / 2) as usize, j, (r & 1) == 1));
    }
    Ok(Core { equiv, fix, ncomp, disc, fin, tree_pair })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(rows: Vec<Vec<(usize, f64)>>, lo: Vec<f64>, up: Vec<f64>, n: usize) -> MipProblem {
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], rows, lo, up)
    }

    #[test]
    fn scc_finds_equivalences_through_rows_and_pairs() {
        // x0 ≤ x1 (x0 − x1 ≤ 0)、x1 ≤ x2、組 (x2 = 1, x0 = 0) すなわち x2 → x0。同値 x0 = x1 = x2。
        // x3 + x4 = 1 (等式の行) で x4 = 1 − x3
        let p = prob(vec![vec![(0, 1.0), (1, -1.0)], vec![(1, 1.0), (2, -1.0)], vec![(3, 1.0), (4, 1.0)]], vec![f64::NEG_INFINITY, f64::NEG_INFINITY, 1.0], vec![0.0, 0.0, 1.0], 5);
        reset();
        let mut pairs = vec![(4u32, 1u32)];
        let out = run(&p, &p.col_lo, &p.col_up, &mut pairs, false, "test", false).unwrap();
        let mut e = out.equiv.clone();
        e.sort_unstable();
        assert_eq!(e, vec![(0, 1, false), (0, 2, false), (3, 4, true)]);
        assert!(out.fix.is_empty());
    }

    #[test]
    fn scc_fixes_failed_literals_and_detects_infeasible() {
        // 集合詰め込み x0 + x1 + x2 + x3 + x4 + x5 ≤ 1 (鎖の形) と x0 ≤ x1 (x0 − x1 ≤ 0): x0 → x1 → ¬x0 (詰め込み) なので x0 = 0
        let p = prob(vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0), (4, 1.0), (5, 1.0)], vec![(0, 1.0), (1, -1.0)]], vec![f64::NEG_INFINITY, f64::NEG_INFINITY], vec![1.0, 0.0], 6);
        reset();
        let mut pairs = Vec::new();
        let out = run(&p, &p.col_lo, &p.col_up, &mut pairs, false, "test", false).unwrap();
        assert_eq!(out.fix, vec![(0, 0.0)]);
        // x0 = x1 と x0 + x1 = 1 は実行不能
        let q = prob(vec![vec![(0, 1.0), (1, -1.0)], vec![(0, 1.0), (1, 1.0)]], vec![0.0, 1.0], vec![0.0, 1.0], 2);
        reset();
        assert!(run(&q, &q.col_lo, &q.col_up, &mut Vec::new(), false, "test", false).is_none());
    }

    #[test]
    fn scc_knapsack_chain_matches_pairwise() {
        // 3 x0 + 3 x1 + 3 x2 + 3 x3 + 3 x4 + 2 x5 + 2 x6 ≤ 5: x0..x4 は互いに衝突 (6 > 5、鎖で表す)、x5・x6 は誰とも衝突しない (2 + 3 ≤ 5)。
        // 組 (x0 = 0, x1 = 0) を足すと x0 = 1 − x1
        let p = prob(vec![vec![(0, 3.0), (1, 3.0), (2, 3.0), (3, 3.0), (4, 3.0), (5, 2.0), (6, 2.0)]], vec![f64::NEG_INFINITY], vec![5.0], 7);
        reset();
        let mut pairs = vec![(1u32, 3u32)]; // x0 = 0 と x1 = 0 は同時に真にならない: ¬x0 → x1
        let out = run(&p, &p.col_lo, &p.col_up, &mut pairs, false, "test", false).unwrap();
        assert_eq!(out.equiv, vec![(0, 1, true)]);
        // x2・x3・x4 = 1 なら x0 = x1 = 0 になり組を破るので、固定が出るならどれも 0 (x5・x6 は 2 + 3 ≤ 5 で誰とも衝突しない)
        assert!(out.fix.iter().all(|&(j, v)| (2..=4).contains(&j) && v == 0.0));
    }

    #[test]
    fn scc_prunes_transitive_pairs_only() {
        // x0 ≤ x1、x1 ≤ x2 の行と、組 (x0 = 1, x2 = 0) (x0 → x2、推移で出る) は捨てる
        let p = prob(vec![vec![(0, 1.0), (1, -1.0)], vec![(1, 1.0), (2, -1.0)]], vec![f64::NEG_INFINITY; 2], vec![0.0; 2], 3);
        reset();
        let mut pairs = vec![(0u32, 5u32)];
        let out = run(&p, &p.col_lo, &p.col_up, &mut pairs, true, "test", false).unwrap();
        assert!(out.equiv.is_empty());
        // 木の辺に使われれば残る。使われなければ捨てる (どちらでも正しい)。どちらの場合も、残った組と行で x0 → x2 は着く
        assert!(out.removed <= 1);
        assert_eq!(pairs.len() + out.removed, 1);
    }

    #[test]
    fn scc_results_hold_on_all_feasible_points() {
        // 乱数の小さい問題 (0-1 列 7 本、係数 −3..3 の行と組) で、出した同値・固定が全部の実行可能な点で成り立ち、実行不能と言うのは実行可能な点がないときだけ
        let mut seed = 12345u64;
        let mut rnd = |m: u64| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed % m
        };
        for _ in 0..3000 {
            let n = 7;
            let m = 1 + rnd(4) as usize;
            let mut rows = Vec::new();
            let (mut lo, mut up) = (Vec::new(), Vec::new());
            for _ in 0..m {
                let k = 2 + rnd(4) as usize;
                let mut r: Vec<(usize, f64)> = Vec::new();
                for _ in 0..k {
                    let j = rnd(n as u64) as usize;
                    let a = rnd(7) as f64 - 3.0;
                    if a != 0.0 && !r.iter().any(|t| t.0 == j) {
                        r.push((j, a));
                    }
                }
                r.sort_by_key(|t| t.0);
                let b = rnd(4) as f64;
                match rnd(3) {
                    0 => {
                        lo.push(f64::NEG_INFINITY);
                        up.push(b);
                    }
                    1 => {
                        lo.push(-b);
                        up.push(f64::INFINITY);
                    }
                    _ => {
                        lo.push(b);
                        up.push(b + rnd(2) as f64);
                    }
                }
                rows.push(r);
            }
            let p = prob(rows, lo, up, n);
            let mut pairs: Vec<(u32, u32)> = (0..rnd(4)).map(|_| (rnd(2 * n as u64) as u32, rnd(2 * n as u64) as u32)).collect();
            let feas = |x: &[f64], pairs: &[(u32, u32)]| {
                let lit = |l: u32| (x[(l / 2) as usize] == 1.0) == (l & 1 == 0);
                p.rows.iter().enumerate().all(|(i, r)| {
                    let a: f64 = r.iter().map(|&(j, v)| v * x[j]).sum();
                    a >= p.row_lo[i] - 1e-9 && a <= p.row_up[i] + 1e-9
                }) && pairs.iter().all(|&(a, b)| !(lit(a) && lit(b)))
            };
            let pts: Vec<Vec<f64>> = (0..1u32 << n).map(|m| (0..n).map(|j| ((m >> j) & 1) as f64).collect()).filter(|x: &Vec<f64>| feas(x, &pairs)).collect();
            let pairs0 = pairs.clone();
            reset();
            let out = run(&p, &p.col_lo, &p.col_up, &mut pairs, true, "test", false);
            match out {
                None => assert!(pts.is_empty(), "infeasible claimed with {} feasible points", pts.len()),
                Some(o) => {
                    for x in &pts {
                        for &(j, k, neg) in &o.equiv {
                            assert_eq!(x[k], if neg { 1.0 - x[j] } else { x[j] });
                        }
                        for &(j, v) in &o.fix {
                            assert_eq!(x[j], v);
                        }
                        // 推移簡約で捨てた組は残りの組と行で成り立つ (残りで実行可能な点は元の組でも実行可能)
                    }
                    let pts2: Vec<Vec<f64>> = (0..1u32 << n).map(|m| (0..n).map(|j| ((m >> j) & 1) as f64).collect()).filter(|x: &Vec<f64>| feas(x, &pairs)).collect();
                    assert!(pts2.iter().all(|x| feas(x, &pairs0)));
                }
            }
        }
    }
}
