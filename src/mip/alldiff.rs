//! 割り当ての構造 (alldifferent) の検出と、マッチング (Hall の定理) による伝播 (Régin の alldifferent の弧整合)。
//!
//! 「行の和 = 1 (か ≤ 1)、列の和 = 1 (か ≤ 1)」の 0-1 変数の格子は、行の集まり L と列の集まり R の 2 部グラフの
//! マッチングと同じ (変数 = 辺、Σ = 1 の行 = 必ず覆う頂点、Σ ≤ 1 の行 = 覆わなくてよい頂点)。行を 1 本ずつ伝播するだけでは見えない
//! 矛盾 (Hall の集合: 3 人がどれも同じ 2 つの仕事にしか就けない) や固定を、マッチングと強連結成分で見つける。
//!
//! 段階 1 (analysis/alldiff_20261201): 診断 `ENOMOTO_MIP_ALLDIFF_DIAG` (動きを変えない) で、構造の数・大きさと、根の直前の
//! 大域の境界で行の伝播だけで固定できる列の数と、マッチングの伝播を足して固定できる列の数を数える。
use super::domain::Domain;
use super::problem::MipProblem;

const NONE: u32 = u32::MAX;

/// 割り当ての構造 1 つ: 2 部グラフ (頂点 = 行、辺 = 0-1 列)。`eq[s][v]` は側 `s` (0 = L、1 = R) の頂点 `v` を必ず覆うか (Σ = 1 の行)。
/// `row[s][v]` は元の行 (片方の側の行にしか入っていない列のために足した頂点は `None`: 覆わなくてよい頂点)。
#[derive(Clone, Debug, Default)]
pub(crate) struct Assign {
    pub(crate) eq: [Vec<bool>; 2],
    pub(crate) row: [Vec<Option<usize>>; 2],
    /// 辺 (L の頂点, R の頂点, 列)
    pub(crate) edges: Vec<(u32, u32, usize)>,
}

impl Assign {
    pub(crate) fn n(&self, s: usize) -> usize {
        self.eq[s].len()
    }
}

/// 0-1 列だけで係数がそろった、和が 1 以下 (か 1 に等しい) の行か。`Some(等式か)`
fn packing_row(p: &MipProblem, i: usize) -> Option<bool> {
    let r = &p.rows[i];
    if r.len() < 2 {
        return None;
    }
    let s = r[0].1;
    if s != 1.0 && s != -1.0 {
        return None;
    }
    for &(j, a) in r {
        if a != s || !p.is_int[j] || p.col_lo[j] < 0.0 || p.col_up[j] > 1.0 {
            return None;
        }
    }
    let (lo, up) = if s > 0.0 { (p.row_lo[i], p.row_up[i]) } else { (-p.row_up[i], -p.row_lo[i]) };
    if (up - 1.0).abs() > 1e-9 {
        return None;
    }
    if (lo - 1.0).abs() <= 1e-9 {
        Some(true)
    } else if lo <= 1e-9 {
        Some(false)
    } else {
        None
    }
}

/// 割り当ての構造を探す。和が 1 以下の行 (集合詰め・分割の行) のうち、ちょうど 2 本に入る列で行をつなぎ、つながりごとに 2 色に塗る。
/// 塗れて、どの列も同じ色の行に 2 本以上入っていなければ構造とする (行・列の順は問わない。格子の一部の欠けも許す)。
/// 片方の色の行にしか入っていない列は、相手の側に覆わなくてよい頂点を足して辺にする。両方の側に 2 本以上の行がある構造だけを返す。
/// 3 本以上の行に入る列 (3 次元の割り当てなど) はつなぎには使わない (同じ構造の 2 色の行に 1 本ずつなら辺になる)
pub(crate) fn detect(p: &MipProblem) -> Vec<Assign> {
    let kind: Vec<Option<bool>> = (0..p.m).map(|i| packing_row(p, i)).collect();
    let mut col_rows: Vec<Vec<u32>> = vec![Vec::new(); p.n];
    for i in 0..p.m {
        if kind[i].is_some() {
            for &(j, _) in &p.rows[i] {
                col_rows[j].push(i as u32);
            }
        }
    }
    let mut adj: Vec<Vec<u32>> = vec![Vec::new(); p.m];
    for cr in &col_rows {
        if cr.len() == 2 {
            adj[cr[0] as usize].push(cr[1]);
            adj[cr[1] as usize].push(cr[0]);
        }
    }
    let mut color = vec![u8::MAX; p.m];
    let mut out = Vec::new();
    let mut comp: Vec<usize> = Vec::new();
    let mut in_comp = vec![false; p.m];
    for s0 in 0..p.m {
        if kind[s0].is_none() || color[s0] != u8::MAX || adj[s0].is_empty() {
            continue;
        }
        comp.clear();
        color[s0] = 0;
        comp.push(s0);
        let mut ok = true;
        let mut k = 0;
        while k < comp.len() {
            let i = comp[k];
            k += 1;
            for &t in &adj[i] {
                let t = t as usize;
                if color[t] == u8::MAX {
                    color[t] = 1 - color[i];
                    comp.push(t);
                } else if color[t] == color[i] {
                    ok = false;
                }
            }
        }
        if !ok {
            continue;
        }
        let nside = [comp.iter().filter(|&&i| color[i] == 0).count(), comp.iter().filter(|&&i| color[i] == 1).count()];
        if nside[0] < 2 || nside[1] < 2 {
            continue;
        }
        for &i in &comp {
            in_comp[i] = true;
        }
        let mut a = Assign::default();
        let mut node_of = crate::fixhash::HashMap::default();
        for &i in &comp {
            let s = color[i] as usize;
            node_of.insert(i, a.eq[s].len() as u32);
            a.eq[s].push(kind[i] == Some(true));
            a.row[s].push(Some(i));
        }
        let mut seen = crate::fixhash::HashSet::default();
        'cols: for &i in &comp {
            for &(j, _) in &p.rows[i] {
                if !seen.insert(j) {
                    continue;
                }
                let mut end = [NONE; 2];
                for &r in &col_rows[j] {
                    let r = r as usize;
                    if !in_comp[r] {
                        continue;
                    }
                    let s = color[r] as usize;
                    if end[s] != NONE {
                        ok = false;
                        break 'cols;
                    }
                    end[s] = node_of[&r];
                }
                for s in 0..2 {
                    if end[s] == NONE {
                        end[s] = a.eq[s].len() as u32;
                        a.eq[s].push(false);
                        a.row[s].push(None);
                    }
                }
                a.edges.push((end[0], end[1], j));
            }
        }
        for &i in &comp {
            in_comp[i] = false;
        }
        if ok {
            out.push(a);
        }
    }
    out
}

/// 側 `s` の頂点 `v` から `e` の相手の頂点
#[inline]
fn other(e: &(u32, u32, usize), s: usize) -> (usize, u32) {
    if s == 0 { (1, e.1) } else { (0, e.0) }
}
#[inline]
fn end(e: &(u32, u32, usize), s: usize) -> u32 {
    if s == 0 { e.0 } else { e.1 }
}

/// マッチングの伝播の結果
#[derive(Debug, PartialEq)]
pub(crate) enum Regin {
    /// 必ず覆う頂点をすべて覆うマッチングがない (Hall の集合がある)
    Infeasible,
    /// 固定できる列 (列, 値 0 か 1)
    Fix(Vec<(usize, f64)>),
}

/// Régin の方法: 今の境界 `lo`・`up` で、必ず覆う頂点をすべて覆うマッチングのどれにも入らない辺 (列) を 0 に、どれにも入る辺を 1 に固定する。
/// 1. 1 に固定された辺の端の、ほかの辺を除く (行の伝播と同じ)。
/// 2. 必ず覆う頂点を 1 つずつ交互路で覆う (覆わなくてよい頂点は外してよい)。覆えなければ矛盾。
/// 3. 覆わなくてよい頂点に相手のいない頂点 (ダミー) を足して完全マッチングの形にし (ダミーどうしは完全 2 部グラフ。数をそろえる余りのダミーも足す)、
///    マッチングの辺を R→L、ほかを L→R に向けた有向グラフの強連結成分を求める。マッチングにない辺は両端が同じ成分のときだけ、
///    あるマッチングに入る。マッチングの辺は両端が違う成分なら、どのマッチングにも入る。ダミーどうしの完全 2 部グラフは中継の頂点 1 つで表す
///    (ダミーどうしのマッチングの組がちょうど 1 つのときは、その組の辺を中継しないように別に張る)
pub(crate) fn regin(a: &Assign, lo: &[f64], up: &[f64]) -> Regin {
    let nn = [a.n(0), a.n(1)];
    let mut fix: Vec<(usize, f64)> = Vec::new();
    // 1. 使える辺と 1 に固定された辺
    let mut forced = [vec![NONE; nn[0]], vec![NONE; nn[1]]];
    for (k, e) in a.edges.iter().enumerate() {
        if lo[e.2] > 0.5 {
            for s in 0..2 {
                let v = end(e, s) as usize;
                if forced[s][v] != NONE {
                    return Regin::Infeasible;
                }
                forced[s][v] = k as u32;
            }
        }
    }
    let mut alive = vec![false; a.edges.len()];
    let mut adj: [Vec<Vec<u32>>; 2] = [vec![Vec::new(); nn[0]], vec![Vec::new(); nn[1]]];
    for (k, e) in a.edges.iter().enumerate() {
        if up[e.2] < 0.5 {
            continue;
        }
        let f0 = forced[0][e.0 as usize];
        let f1 = forced[1][e.1 as usize];
        if (f0 != NONE && f0 != k as u32) || (f1 != NONE && f1 != k as u32) {
            fix.push((e.2, 0.0));
            continue;
        }
        alive[k] = true;
        adj[0][e.0 as usize].push(k as u32);
        adj[1][e.1 as usize].push(k as u32);
    }
    // 2. マッチング (mate[s][v] = 辺)
    let mut mate = [vec![NONE; nn[0]], vec![NONE; nn[1]]];
    for (k, e) in a.edges.iter().enumerate() {
        if alive[k] && lo[e.2] > 0.5 {
            mate[0][e.0 as usize] = k as u32;
            mate[1][e.1 as usize] = k as u32;
        }
    }
    let mut vis = [vec![0u32; nn[0]], vec![0u32; nn[1]]];
    let mut par = [vec![NONE; nn[0]], vec![NONE; nn[1]]];
    let mut stamp = 0u32;
    let mut queue: Vec<u32> = Vec::new();
    for s in 0..2 {
        let t = 1 - s;
        for root in 0..nn[s] {
            if !a.eq[s][root] || mate[s][root] != NONE {
                continue;
            }
            // 交互路の幅優先探索: 側 s の頂点 x から、マッチングにない辺で側 t の頂点 y へ。y が空いていれば終わり。
            // y の相手 x' が覆わなくてよい頂点なら x' を外して終わり。そうでなければ x' から続ける
            stamp += 1;
            queue.clear();
            queue.push(root as u32);
            vis[s][root] = stamp;
            let mut found: Option<(usize, u32)> = None; // (y, 外す x' か NONE)
            let mut qi = 0;
            'bfs: while qi < queue.len() {
                let x = queue[qi] as usize;
                qi += 1;
                for &k in &adj[s][x] {
                    if mate[s][x] == k {
                        continue;
                    }
                    let (_, y) = other(&a.edges[k as usize], s);
                    let y = y as usize;
                    if vis[t][y] == stamp {
                        continue;
                    }
                    vis[t][y] = stamp;
                    par[t][y] = k;
                    let m = mate[t][y];
                    if m == NONE {
                        found = Some((y, NONE));
                        break 'bfs;
                    }
                    let x2 = end(&a.edges[m as usize], s) as usize;
                    if !a.eq[s][x2] {
                        found = Some((y, x2 as u32));
                        break 'bfs;
                    }
                    if vis[s][x2] != stamp {
                        vis[s][x2] = stamp;
                        queue.push(x2 as u32);
                    }
                }
            }
            let Some((mut y, drop)) = found else { return Regin::Infeasible };
            if drop != NONE {
                mate[s][drop as usize] = NONE;
                mate[t][y] = NONE;
            }
            loop {
                let k = par[t][y];
                let x = end(&a.edges[k as usize], s) as usize;
                let old = mate[s][x];
                mate[s][x] = k;
                mate[t][y] = k;
                if x == root {
                    break;
                }
                y = end(&a.edges[old as usize], t) as usize;
            }
        }
    }
    // 3. 有向グラフ: 頂点は L (0..n0)、R (n0..n0+n1)、L 側のダミー、R 側のダミー、中継
    let n0 = nn[0];
    let n1 = nn[1];
    // L 側のダミー: 覆わなくてよい R の頂点ごとに 1 つ (+ 余り)、R 側のダミー: 覆わなくてよい L の頂点ごとに 1 つ (+ 余り)
    let nl_d0 = (0..n1).filter(|&v| !a.eq[1][v]).count();
    let nr_d0 = (0..n0).filter(|&v| !a.eq[0][v]).count();
    let (l0, r0) = (n0 + nl_d0, n1 + nr_d0);
    let (nl_d, nr_d) = (nl_d0 + r0.saturating_sub(l0), nr_d0 + l0.saturating_sub(r0));
    let base_ld = n0 + n1;
    let base_rd = base_ld + nl_d;
    let hub = base_rd + nr_d;
    let nv = hub + 1;
    let mut g: Vec<Vec<u32>> = vec![Vec::new(); nv];
    for (k, e) in a.edges.iter().enumerate() {
        if !alive[k] {
            continue;
        }
        let (u, v) = (e.0 as usize, n0 + e.1 as usize);
        if mate[0][e.0 as usize] == k as u32 {
            g[v].push(u as u32);
        } else {
            g[u].push(v as u32);
        }
    }
    // ダミーの組: 空いた覆わなくてよい頂点は自分のダミーと組む。残ったダミーどうしを順に組む
    let mut ld_free: Vec<usize> = Vec::new();
    let mut rd_free: Vec<usize> = Vec::new();
    let mut di = 0;
    for v in 0..n1 {
        if !a.eq[1][v] {
            let d = base_ld + di;
            di += 1;
            if mate[1][v] == NONE {
                g[n0 + v].push(d as u32);
            } else {
                g[d].push((n0 + v) as u32);
                ld_free.push(d);
            }
        }
    }
    ld_free.extend(base_ld + di..base_rd);
    let mut di = 0;
    for v in 0..n0 {
        if !a.eq[0][v] {
            let d = base_rd + di;
            di += 1;
            if mate[0][v] == NONE {
                g[d].push(v as u32);
            } else {
                g[v].push(d as u32);
                rd_free.push(d);
            }
        }
    }
    rd_free.extend(base_rd + di..hub);
    debug_assert_eq!(ld_free.len(), rd_free.len());
    if ld_free.len() != rd_free.len() {
        // 数が合わない (起こらないはず): 何も固定しない
        return Regin::Fix(fix);
    }
    let pairs: Vec<(usize, usize)> = ld_free.iter().copied().zip(rd_free.iter().copied()).collect();
    for &(x, y) in &pairs {
        g[y].push(x as u32);
    }
    if pairs.len() == 1 {
        let (xs, ys) = pairs[0];
        for x in base_ld..base_rd {
            if x != xs {
                g[x].push(hub as u32);
                g[x].push(ys as u32);
            }
        }
        for y in base_rd..hub {
            if y != ys {
                g[hub].push(y as u32);
                g[xs].push(y as u32);
            }
        }
    } else {
        for x in base_ld..base_rd {
            g[x].push(hub as u32);
        }
        for y in base_rd..hub {
            g[hub].push(y as u32);
        }
    }
    let comp = scc(&g);
    for (k, e) in a.edges.iter().enumerate() {
        if !alive[k] || lo[e.2] > 0.5 {
            continue;
        }
        if comp[e.0 as usize] != comp[n0 + e.1 as usize] {
            fix.push((e.2, if mate[0][e.0 as usize] == k as u32 { 1.0 } else { 0.0 }));
        }
    }
    Regin::Fix(fix)
}

/// 強連結成分の番号 (Tarjan、再帰なし)
fn scc(g: &[Vec<u32>]) -> Vec<u32> {
    let n = g.len();
    let mut index = vec![NONE; n];
    let mut low = vec![0u32; n];
    let mut on = vec![false; n];
    let mut comp = vec![NONE; n];
    let mut st: Vec<u32> = Vec::new();
    let mut call: Vec<(u32, u32)> = Vec::new();
    let mut idx = 0u32;
    let mut nc = 0u32;
    for s in 0..n {
        if index[s] != NONE {
            continue;
        }
        call.push((s as u32, 0));
        index[s] = idx;
        low[s] = idx;
        idx += 1;
        st.push(s as u32);
        on[s] = true;
        while let Some(&mut (v, ref mut pos)) = call.last_mut() {
            let v = v as usize;
            if (*pos as usize) < g[v].len() {
                let w = g[v][*pos as usize] as usize;
                *pos += 1;
                if index[w] == NONE {
                    index[w] = idx;
                    low[w] = idx;
                    idx += 1;
                    st.push(w as u32);
                    on[w] = true;
                    call.push((w as u32, 0));
                } else if on[w] {
                    low[v] = low[v].min(index[w]);
                }
            } else {
                call.pop();
                if let Some(&(u, _)) = call.last() {
                    let u = u as usize;
                    low[u] = low[u].min(low[v]);
                }
                if low[v] == index[v] {
                    loop {
                        let w = st.pop().unwrap() as usize;
                        on[w] = false;
                        comp[w] = nc;
                        if w == v {
                            break;
                        }
                    }
                    nc += 1;
                }
            }
        }
    }
    comp
}

/// 診断 `ENOMOTO_MIP_ALLDIFF_DIAG` (動きを変えない): 構造の数・大きさ、根の直前の大域の境界 (`p` の境界) で、
/// 行の伝播 ([`Domain::propagate`]) だけで固定できる列の数と、マッチングの伝播と行の伝播を交互に不動点まで回して固定できる列の数を出す。
/// 値に `s` を含めば出した後にプロセスを終える (計測用)。`n` を含めば見つけた構造を木のノードの診断 ([`node_diag`]) に渡す
pub(crate) fn diag(p: &MipProblem, restarts: u32, mode: &str) {
    let t0 = std::time::Instant::now();
    let st = detect(p);
    let t_det = t0.elapsed().as_secs_f64();
    let nrows: usize = st.iter().map(|a| a.row[0].iter().chain(a.row[1].iter()).filter(|r| r.is_some()).count()).sum();
    let neq: usize = st.iter().map(|a| a.eq[0].iter().chain(a.eq[1].iter()).filter(|&&e| e).count()).sum();
    let nedges: usize = st.iter().map(|a| a.edges.len()).sum();
    let mut in_st = vec![false; p.n];
    for a in &st {
        for e in &a.edges {
            in_st[e.2] = true;
        }
    }
    let ncols = in_st.iter().filter(|&&b| b).count();
    let big = st.iter().max_by_key(|a| a.edges.len()).map(|a| (a.row[0].iter().filter(|r| r.is_some()).count(), a.row[1].iter().filter(|r| r.is_some()).count(), a.edges.len())).unwrap_or((0, 0, 0));
    let fixed = |lo: &[f64], up: &[f64], j: usize| lo[j] == up[j];
    let count = |lo: &[f64], up: &[f64], only: bool| (0..p.n).filter(|&j| (!only || in_st[j]) && p.is_int[j] && !fixed(&p.col_lo, &p.col_up, j) && fixed(lo, up, j)).count();
    // マッチングだけ (行の伝播なし)
    let t1 = std::time::Instant::now();
    let mut alone = 0usize;
    let mut alone_inf = false;
    for a in &st {
        match regin(a, &p.col_lo, &p.col_up) {
            Regin::Infeasible => alone_inf = true,
            Regin::Fix(f) => alone += f.len(),
        }
    }
    let t_alone = t1.elapsed().as_secs_f64();
    // 行の伝播だけ
    let mut d = Domain::new(p);
    let row_ok = d.propagate(p);
    let (row_s, row_all) = (count(&d.lo, &d.up, true), count(&d.lo, &d.up, false));
    // マッチングと行の伝播を交互に
    let t2 = std::time::Instant::now();
    let mut rounds = 0;
    let mut reg_inf = false;
    let mut by_regin = 0usize;
    if row_ok && !st.is_empty() {
        loop {
            rounds += 1;
            let mut ch = false;
            for a in &st {
                match regin(a, &d.lo, &d.up) {
                    Regin::Infeasible => {
                        reg_inf = true;
                        break;
                    }
                    Regin::Fix(f) => {
                        for (j, v) in f {
                            let c = if v > 0.5 { d.tighten_lower(p, j, 1.0) } else { d.tighten_upper(p, j, 0.0) };
                            if c {
                                by_regin += 1;
                                ch = true;
                            }
                        }
                    }
                }
            }
            if reg_inf {
                break;
            }
            if !d.propagate(p) {
                reg_inf = true;
                break;
            }
            if !ch {
                break;
            }
        }
    }
    let t_reg = t2.elapsed().as_secs_f64();
    let (both_s, both_all) = (count(&d.lo, &d.up, true), count(&d.lo, &d.up, false));
    eprintln!(
        "MIP: alldiff diag (restart {restarts}): structs {} rows {} (eq {}) edges {} cols {} biggest {}x{} ({} edges) | free int cols {} | rowprop fix {} (all {}) infeas {} | regin alone fix {} infeas {} | regin+rowprop fix {} (all {}) by regin {} rounds {} infeas {} | detect {:.3}s alone {:.3}s regin {:.3}s",
        st.len(),
        nrows,
        neq,
        nedges,
        ncols,
        big.0,
        big.1,
        big.2,
        (0..p.n).filter(|&j| p.is_int[j] && !fixed(&p.col_lo, &p.col_up, j)).count(),
        row_s,
        row_all,
        !row_ok,
        alone,
        alone_inf,
        both_s,
        both_all,
        by_regin,
        rounds,
        reg_inf,
        t_det,
        t_alone,
        t_reg
    );
    if mode.contains('n') && !st.is_empty() {
        *NODE_ST.lock().unwrap() = Some((p.n, std::sync::Arc::new(st)));
    }
    if mode.contains('s') {
        std::process::exit(0);
    }
}

/// 木のノードの診断 (`ENOMOTO_MIP_ALLDIFF_DIAG` の値に `n`): 根の診断で見つけた構造 (列の数, 構造)。分枝切除法の全スレッドで共有する
static NODE_ST: crate::solve_id::Slots<Option<(usize, std::sync::Arc<Vec<Assign>>)>> = crate::solve_id::Slots::new(|| None);
/// [ノード, 固定が増えたノード, 増えた固定 (0 へ), 増えた固定 (1 へ), 矛盾を見つけたノード, 構造の空いた列 (ノードの合計), 手間 (ナノ秒)]
static NODE_CNT: [std::sync::atomic::AtomicU64; 7] = [const { std::sync::atomic::AtomicU64::new(0) }; 7];

fn node_mode() -> bool {
    env_str!("ENOMOTO_MIP_ALLDIFF_DIAG").is_some_and(|v| v.contains('n'))
}

/// ノードの伝播が不動点に着いた後に呼ぶ (境界は変えない): 各構造でマッチングの伝播をして、行の伝播などの後に増える固定と矛盾を数える
pub(crate) fn node_diag(p: &MipProblem, d: &Domain) {
    if !node_mode() {
        return;
    }
    let st = match NODE_ST.lock().unwrap().as_ref() {
        Some((n, st)) if *n == p.n => st.clone(),
        _ => return,
    };
    use std::sync::atomic::Ordering::Relaxed;
    let t0 = std::time::Instant::now();
    let (mut f0, mut f1, mut inf, mut free) = (0u64, 0u64, false, 0u64);
    for a in st.iter() {
        free += a.edges.iter().filter(|e| d.lo[e.2] < d.up[e.2]).count() as u64;
        match regin(a, &d.lo, &d.up) {
            Regin::Infeasible => {
                inf = true;
                break;
            }
            Regin::Fix(f) => {
                for (j, v) in f {
                    if d.lo[j] < d.up[j] {
                        if v > 0.5 { f1 += 1 } else { f0 += 1 }
                    }
                }
            }
        }
    }
    NODE_CNT[0].fetch_add(1, Relaxed);
    if f0 + f1 > 0 && !inf {
        NODE_CNT[1].fetch_add(1, Relaxed);
    }
    if !inf {
        NODE_CNT[2].fetch_add(f0, Relaxed);
        NODE_CNT[3].fetch_add(f1, Relaxed);
    } else {
        NODE_CNT[4].fetch_add(1, Relaxed);
    }
    NODE_CNT[5].fetch_add(free, Relaxed);
    NODE_CNT[6].fetch_add(t0.elapsed().as_nanos() as u64, Relaxed);
}

/// [`node_diag`] の合計を出す (`solve_with` の終わり。何度でも出す。数は通算)
pub(crate) struct NodeDiagGuard;
impl Drop for NodeDiagGuard {
    fn drop(&mut self) {
        if !node_mode() {
            return;
        }
        use std::sync::atomic::Ordering::Relaxed;
        let c: Vec<u64> = NODE_CNT.iter().map(|a| a.load(Relaxed)).collect();
        eprintln!(
            "MIP: alldiff node diag: nodes {} fixnodes {} fix0 {} fix1 {} infeas {} free {} secs {:.3}",
            c[0], c[1], c[2], c[3], c[4], c[5], c[6] as f64 * 1e-9
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 小さな乱数の構造で、Régin の固定を全列挙と比べる
    fn brute(a: &Assign, lo: &[f64], up: &[f64]) -> Option<(Vec<bool>, Vec<bool>)> {
        let m = a.edges.len();
        let mut can0 = vec![false; m];
        let mut can1 = vec![false; m];
        let mut any = false;
        for mask in 0u32..(1 << m) {
            let mut ok = true;
            let mut deg = [vec![0; a.n(0)], vec![0; a.n(1)]];
            for (k, e) in a.edges.iter().enumerate() {
                let v = (mask >> k) & 1 == 1;
                if (v && up[e.2] < 0.5) || (!v && lo[e.2] > 0.5) {
                    ok = false;
                }
                if v {
                    deg[0][e.0 as usize] += 1;
                    deg[1][e.1 as usize] += 1;
                }
            }
            for s in 0..2 {
                for v in 0..a.n(s) {
                    if deg[s][v] > 1 || (a.eq[s][v] && deg[s][v] == 0) {
                        ok = false;
                    }
                }
            }
            if ok {
                any = true;
                for k in 0..m {
                    if (mask >> k) & 1 == 1 {
                        can1[k] = true;
                    } else {
                        can0[k] = true;
                    }
                }
            }
        }
        any.then_some((can0, can1))
    }

    #[test]
    fn regin_matches_brute_force() {
        let mut seed = 12345u64;
        let mut rnd = |n: u64| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed % n
        };
        for _ in 0..30000 {
            let n0 = 1 + rnd(4) as usize;
            let n1 = 1 + rnd(4) as usize;
            let mut a = Assign::default();
            for _ in 0..n0 {
                a.eq[0].push(rnd(2) == 0);
                a.row[0].push(None);
            }
            for _ in 0..n1 {
                a.eq[1].push(rnd(2) == 0);
                a.row[1].push(None);
            }
            let mut lo = Vec::new();
            let mut up = Vec::new();
            for u in 0..n0 {
                for v in 0..n1 {
                    if rnd(3) != 0 && a.edges.len() < 12 {
                        let j = a.edges.len();
                        a.edges.push((u as u32, v as u32, j));
                        let r = rnd(10);
                        lo.push(if r == 0 { 1.0 } else { 0.0 });
                        up.push(if r == 1 { 0.0 } else { 1.0 });
                    }
                }
            }
            let b = brute(&a, &lo, &up);
            match regin(&a, &lo, &up) {
                Regin::Infeasible => assert!(b.is_none(), "{a:?} {lo:?} {up:?}"),
                Regin::Fix(f) => {
                    let (can0, can1) = b.unwrap_or_else(|| panic!("feasible missed {a:?} {lo:?} {up:?}"));
                    let mut want: Vec<(usize, f64)> = Vec::new();
                    for k in 0..a.edges.len() {
                        if lo[k] == up[k] {
                            continue;
                        }
                        if !can1[k] {
                            want.push((k, 0.0));
                        } else if !can0[k] {
                            want.push((k, 1.0));
                        }
                    }
                    let mut f = f;
                    f.sort_by(|x, y| x.0.cmp(&y.0));
                    f.dedup();
                    assert_eq!(f, want, "{a:?} {lo:?} {up:?}");
                }
            }
        }
    }
}
