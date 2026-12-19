//! 隠れた網の構造を数える診断 (`ENOMOTO_MIP_HIDNET_COUNT`、analysis/hidnet_20261201)。動きは変えない。
//!
//! 前処理の後の問題で、行のスケーリング (係数の絶対値が全部同じ行を ±1 にする) を許して、次の行の部分集合を欲張りに探して数える。
//!
//! - (A) 接続行列の形: 部分集合の中で、どの列も非零が 2 つ以下で、行の ±1 倍を選べば 2 つの非零が逆の符号になるもの。
//!   行を節点、非零が 2 つの列を節点の間の弧、1 つの列を外の節点への弧と見れば、網の流量保存の行 (MCF の節点の行) そのもの。
//!   符号の条件は、行を頂点・列を辺とする符号つきのグラフの釣り合い (偶奇つきの union-find) で確かめる。
//! - (N) ネットワーク行列: (A) を出発点に、残りの候補の行を足しても部分行列がネットワーク行列のままなら足す
//!   ([`super::network::is_network_cols`]、MATREC の列の追加と証明書の検査)。区間行列 (連続期間の和の行) などは (A) に入らず、ここで増える。
//!   ネットワーク行列は行を消してもネットワーク行列なので、塊で足せなければ半分に分けて試す。
//! - (T) ネットワーク行列の転置: 行を列として 1 本ずつ MATREC に足す ([`super::network::NetCols`])。
//!
//! そのうえで、(A) の連結成分 (行が [`MIN_NODES`] 本以上のもの) について、今の MCF の検出 ([`super::mcf::extract_base`]、補いをしない従来の検出) の
//! 節点の行との重なりと、容量の行 (成分の弧の列と、弧でない整数の列を持つ、成分の外の行) と組めるかを数える。

use super::mcf::McfNetwork;
use super::problem::MipProblem;

/// 網と見る成分の行 (節点) の数の下限 (今の MCF の検出の品種の節点の下限 `MINNODES` と同じ 3)
const MIN_NODES: usize = 3;

fn feq(a: f64, b: f64) -> bool {
    (a - b).abs() <= 1e-9 * a.abs().max(b.abs()).max(1.0)
}

struct Uf {
    rep: Vec<usize>,
    par: Vec<bool>,
}

impl Uf {
    fn find(&mut self, v: usize) -> (usize, bool) {
        let mut x = v;
        let mut p = false;
        while self.rep[x] != x {
            p ^= self.par[x];
            x = self.rep[x];
        }
        // 道の圧縮 (偶奇を直す)
        let (root, mut y, mut q) = (x, v, p);
        while self.rep[y] != root && self.rep[y] != y {
            let nx = self.rep[y];
            let np = q ^ self.par[y];
            self.rep[y] = root;
            self.par[y] = q;
            y = nx;
            q = np;
        }
        (root, p)
    }
}

/// 行の部分集合 `rows` の部分行列 (列の形、(局所の行, 負か)) がネットワーク行列か
fn rows_network(p: &MipProblem, rows: &[usize]) -> bool {
    let mut cols: Vec<Vec<(usize, bool)>> = vec![Vec::new(); p.n];
    for (i, &r) in rows.iter().enumerate() {
        for &(j, a) in &p.rows[r] {
            cols[j].push((i, a < 0.0));
        }
    }
    cols.retain(|c| c.len() >= 2);
    super::network::is_network_cols(rows.len(), &cols)
}

/// (N): `base` (ネットワーク行列) に `batch` を足せるだけ足す (足せた行を `base` に加える)
fn grow_network(p: &MipProblem, base: &mut Vec<usize>, batch: &[usize]) {
    if batch.is_empty() {
        return;
    }
    let mut try_rows = base.clone();
    try_rows.extend_from_slice(batch);
    if rows_network(p, &try_rows) {
        base.extend_from_slice(batch);
        return;
    }
    if batch.len() == 1 {
        return;
    }
    let h = batch.len() / 2;
    grow_network(p, base, &batch[..h]);
    grow_network(p, base, &batch[h..]);
}

/// (A) 接続行列の形の欲張りな探索の結果
pub(super) struct Inc {
    /// 候補の行 (並べた順)
    pub cand: Vec<usize>,
    /// 列ごとの (A) の行の中の非零の数 (0〜2)
    pub cnt: Vec<u8>,
    /// (A) に入った行
    pub in_a: Vec<bool>,
    pub a_rows: Vec<usize>,
    /// 行の成分の番号 (入っていなければ usize::MAX)
    pub comp_of: Vec<usize>,
    pub comps: Vec<Vec<usize>>,
    /// 行の反転 (成分の根に対する偶奇。行を ±1 倍した形で、2 つの非零を持つ列の符号が逆になる)
    pub flip: Vec<bool>,
}

/// (A) 接続行列の形を欲張りに探す
pub(super) fn incidence(p: &MipProblem) -> Inc {
    let (n, m) = (p.n, p.m);
    // 候補: 非零 2 つ以上で、係数の絶対値が全部同じ行 (±1 にスケールできる)
    let mut cand: Vec<usize> = (0..m)
        .filter(|&r| {
            let row = &p.rows[r];
            row.len() >= 2 && (p.row_lo[r].is_finite() || p.row_up[r].is_finite()) && row.iter().all(|&(_, a)| feq(a.abs(), row[0].1.abs()))
        })
        .collect();
    // 順: 等式、正負の両方を持つ行、長い行、番号
    let key = |r: usize| {
        let row = &p.rows[r];
        let eq = p.row_lo[r] == p.row_up[r];
        let both = row.iter().any(|e| e.1 > 0.0) && row.iter().any(|e| e.1 < 0.0);
        (!eq, !both, std::cmp::Reverse(row.len()), r)
    };
    cand.sort_by_key(|&r| key(r));

    // (A) 接続行列の形
    let mut cnt = vec![0u8; n];
    let mut first: Vec<(usize, bool)> = vec![(usize::MAX, false); n];
    let mut uf = Uf { rep: (0..m).collect(), par: vec![false; m] };
    let mut in_a = vec![false; m];
    let mut a_rows: Vec<usize> = Vec::new();
    let mut need: Vec<(usize, bool)> = Vec::new();
    for &r in &cand {
        need.clear();
        let mut ok = true;
        for &(j, a) in &p.rows[r] {
            match cnt[j] {
                0 => {}
                1 => {
                    let (u, su) = first[j];
                    let (ru, pu) = uf.find(u);
                    // 同じ符号なら一方を反転する (r の反転 = u の反転 xor (同じ符号))
                    let want = pu ^ (su == (a < 0.0));
                    if let Some(&(_, w)) = need.iter().find(|e| e.0 == ru) {
                        if w != want {
                            ok = false;
                            break;
                        }
                    } else {
                        need.push((ru, want));
                    }
                }
                _ => {
                    ok = false;
                    break;
                }
            }
        }
        if !ok {
            continue;
        }
        for &(j, a) in &p.rows[r] {
            if cnt[j] == 0 {
                first[j] = (r, a < 0.0);
            }
            cnt[j] += 1;
        }
        // r (まだ単独) を各成分の根の下につなぐ: r の偶奇 = 根に対する r の反転
        if let Some(&(r0, w0)) = need.first() {
            uf.rep[r] = r0;
            uf.par[r] = w0;
            for &(ru, w) in &need[1..] {
                // 根 ru を r0 の下に: ru の偶奇 = (r の r0 に対する偶奇) xor (r の ru に対する偶奇)
                uf.rep[ru] = r0;
                uf.par[ru] = w0 ^ w;
            }
        }
        in_a[r] = true;
        a_rows.push(r);
    }
    // 成分ごと
    let mut comp_of = vec![usize::MAX; m];
    let mut comps: Vec<Vec<usize>> = Vec::new();
    {
        let mut root_id: std::collections::HashMap<usize, usize> = std::collections::HashMap::new();
        for &r in &a_rows {
            let (rt, _) = uf.find(r);
            let id = *root_id.entry(rt).or_insert_with(|| {
                comps.push(Vec::new());
                comps.len() - 1
            });
            comps[id].push(r);
            comp_of[r] = id;
        }
    }
    let flip: Vec<bool> = (0..m).map(|r| in_a[r] && uf.find(r).1).collect();
    Inc { cand, cnt, in_a, a_rows, comp_of, comps, flip }
}

/// 診断 `ENOMOTO_MIP_HIDNET_COUNT=s` (analysis/hidnet_20261201 の 9 節、段階 1 の数え直し): 条件を正しくした数えの 1 行。
/// `nets` (今の MCF の検出) の行と重ならない成分から [`networks`] (段階 2 の試作と同じ: 節点の行・容量の行とも要る側が有限) で網を作り、
/// 需要のある節点があり、容量の行のつく弧がある網 (`dem_cap`) と、需要のある節点に容量の行のつく弧が接する網 (`local`。
/// 1 節点の cut-set の集約が出うる) を数える。(N)・(T) は数えない
pub(super) fn strict_line(p: &MipProblem, nets: &[McfNetwork], mcf_fail: &str, t_mcf: f64) -> String {
    let t0 = std::time::Instant::now();
    let used: std::collections::HashSet<usize> = nets.iter().flat_map(|g| g.rows()).collect();
    let hid = networks(p, &used);
    let (mut dem_nets, mut dem_cap, mut local, mut local_nodes, mut local_largest) = (0usize, 0usize, 0usize, 0usize, 0usize);
    let (mut nodes, mut capped) = (0usize, 0usize);
    for g in &hid {
        let (nd, nc, both) = g.demand_stats(&p.row_lo, &p.row_up);
        nodes += g.nnodes;
        capped += nc;
        dem_nets += usize::from(nd > 0);
        dem_cap += usize::from(nd > 0 && nc > 0);
        if both > 0 {
            local += 1;
            local_nodes += both;
            local_largest = local_largest.max(g.nnodes);
        }
    }
    format!(
        "HIDNET STRICT: rows {} cols {} | mcf fail '{mcf_fail}' nets {} | hid nets {} nodes {nodes} capped_arcs {capped} | dem nets {dem_nets} dem_cap {dem_cap} local {local} local_nodes {local_nodes} local_largest {local_largest} | time mcf {t_mcf:.3} hid {:.3}",
        p.m,
        p.n,
        nets.len(),
        hid.len(),
        t0.elapsed().as_secs_f64()
    )
}

/// 診断の 1 行を返す (`nets` は今の MCF の検出の網)
pub(super) fn count_line(p: &MipProblem, nets: &[McfNetwork], mcf_fail: &str, t_mcf: f64) -> String {
    let t0 = std::time::Instant::now();
    let (n, m) = (p.n, p.m);
    let Inc { cand, cnt, in_a, a_rows, comp_of, comps, .. } = incidence(p);
    let ncand = cand.len();
    let mcf_rows: std::collections::HashSet<usize> = nets.iter().flat_map(|g| g.node_row_ids()).collect();
    let mcf_in_a = mcf_rows.iter().filter(|&&r| r < m && in_a[r]).count();
    // 大きい成分 (行が MIN_NODES 本以上)
    let (mut big, mut big_rows, mut big_arcs2, mut big_arcs1, mut big_int_arcs) = (0usize, 0usize, 0usize, 0usize, 0usize);
    let mut big_eq_rows = 0usize;
    let (mut new_comps, mut new_rows, mut new_arcs, mut new_cap_comps, mut new_cap_rows, mut new_capped_arcs) = (0usize, 0usize, 0usize, 0usize, 0usize, 0usize);
    let mut new_largest = 0usize;
    let mut arc_mark = vec![usize::MAX; n];
    for (id, rows) in comps.iter().enumerate() {
        if rows.len() < MIN_NODES {
            continue;
        }
        big += 1;
        big_rows += rows.len();
        big_eq_rows += rows.iter().filter(|&&r| p.row_lo[r] == p.row_up[r]).count();
        let mut arcs: Vec<usize> = Vec::new();
        for &r in rows {
            for &(j, _) in &p.rows[r] {
                if arc_mark[j] != id {
                    arc_mark[j] = id;
                    arcs.push(j);
                }
            }
        }
        for &j in &arcs {
            if cnt[j] >= 2 {
                big_arcs2 += 1;
            } else {
                big_arcs1 += 1;
            }
            if p.is_int[j] {
                big_int_arcs += 1;
            }
        }
        if rows.iter().any(|r| mcf_rows.contains(r)) {
            continue;
        }
        // 今の MCF の検出が節点の行として使っていない成分
        new_comps += 1;
        new_rows += rows.len();
        new_arcs += arcs.len();
        new_largest = new_largest.max(rows.len());
        // 容量の行: 成分の外の行で、成分の弧の列と、弧でない整数の列を持つもの
        let mut caprows: Vec<usize> = Vec::new();
        let mut capped: std::collections::HashSet<usize> = std::collections::HashSet::new();
        for r in 0..m {
            if comp_of[r] == id {
                continue;
            }
            // `sum f_a - c x <= u` の形: 弧の列の係数が同じ符号で、どの (A) の行にもない整数の列を逆の符号で持つ
            let row = &p.rows[r];
            let mut arc_sign = 0i8;
            let mut mixed = false;
            for &(j, a) in row {
                if arc_mark[j] == id {
                    let sg = if a > 0.0 { 1 } else { -1 };
                    mixed |= arc_sign != 0 && arc_sign != sg;
                    arc_sign = sg;
                }
            }
            let has_cap = arc_sign != 0 && row.iter().any(|&(j, a)| cnt[j] == 0 && p.is_int[j] && (a > 0.0) != (arc_sign > 0));
            if !mixed && has_cap {
                caprows.push(r);
                capped.extend(row.iter().filter(|&&(j, _)| arc_mark[j] == id).map(|&(j, _)| j));
            }
        }
        if !caprows.is_empty() {
            new_cap_comps += 1;
            new_cap_rows += caprows.len();
            new_capped_arcs += capped.len();
        }
    }
    let t_a = t0.elapsed().as_secs_f64();

    // (N) ネットワーク行列 ((A) から始めて残りの候補を足す)
    let t1 = std::time::Instant::now();
    let mut net_rows = a_rows.clone();
    let rest: Vec<usize> = cand.iter().copied().filter(|&r| !in_a[r]).collect();
    let net_ok0 = rows_network(p, &net_rows);
    if net_ok0 {
        grow_network(p, &mut net_rows, &rest);
    }
    let net_extra = net_rows.len() - a_rows.len();
    let net_extra_mcf = net_rows[a_rows.len()..].iter().filter(|r| mcf_rows.contains(r)).count();
    let t_n = t1.elapsed().as_secs_f64();

    // (T) ネットワーク行列の転置 (行を列として 1 本ずつ足す)
    let t2 = std::time::Instant::now();
    let t_rows: Vec<usize> = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let mut net = super::network::NetCols::new(n, m);
        let mut acc = Vec::new();
        for &r in &cand {
            let col: Vec<(usize, bool)> = p.rows[r].iter().map(|&(j, a)| (j, a < 0.0)).collect();
            if net.add(r, &col) {
                acc.push(r);
            }
        }
        acc
    }))
    .unwrap_or_default();
    // 証明書: 足した行の転置がネットワーク行列か
    let t_verified = {
        let cols: Vec<Vec<(usize, bool)>> = t_rows.iter().map(|&r| p.rows[r].iter().map(|&(j, a)| (j, a < 0.0)).collect()).collect();
        super::network::is_network_cols(n, &cols)
    };
    let t_t = t2.elapsed().as_secs_f64();

    let mcf_desc: Vec<String> = nets.iter().map(|g| format!("{}n/{}a/{}k", g.nnodes, g.narcs(), g.ncom)).collect();
    format!(
        "HIDNET COUNT: rows {m} cols {n} cand {ncand} | inc rows {} comps>={MIN_NODES} {big} rows {big_rows} eq {big_eq_rows} arcs2 {big_arcs2} arcs1 {big_arcs1} int_arcs {big_int_arcs} | mcf fail '{mcf_fail}' nets [{}] node_rows {} in_inc {mcf_in_a} | new comps {new_comps} rows {new_rows} largest {new_largest} arcs {new_arcs} with_cap {new_cap_comps} cap_rows {new_cap_rows} capped_arcs {new_capped_arcs} | net ok0 {} rows {} extra {net_extra} extra_mcf {net_extra_mcf} | tnet rows {} verified {} | time mcf {t_mcf:.3} inc {t_a:.3} net {t_n:.3} tnet {t_t:.3}",
        a_rows.len(),
        mcf_desc.join(","),
        mcf_rows.len(),
        net_ok0 as u8,
        net_rows.len(),
        t_rows.len(),
        t_verified as u8,
    )
}

/// 試作 `ENOMOTO_MIP_HIDNET` の `a` (段階 2、analysis/hidnet_20261201): (A) の成分のうち、`used` (今の網の行) と重ならないものを
/// 1 品種の網 ([`McfNetwork`]) に直す。節点は成分の行、弧は成分の列 (非零 2 つなら節点の間、1 つなら外との弧)。
/// 行を ±1/|係数| 倍した形で +1 の節点が始点 (`out - in` の形)。成分の全体を反転してもよいので、要る側 (正の倍率なら右辺、
/// 負なら左辺) が有限な節点の行が多い向きを選び (同数なら反転しない)、要る側が無限の行は節点の行なしにする。
/// 容量の行は段階 1 と同じ判定 (成分の外の行で、成分の弧の係数が同じ符号、どの (A) の行にもない整数の列を逆の符号で持ち、要る側が有限)。
/// 弧ごとに、成分の弧の数が少ない容量の行 (同数なら番号の小さい方) を選ぶ。節点・弧の下限は今の検出と同じ (MINNODES・MINARCS)。
/// 容量の行のつく弧がない成分は集約が出ないので使わない。大きさの閾値は置かない (節点の多い順に並べ、集約の本数の上限は今のまま)
pub(super) fn networks(p: &MipProblem, used: &std::collections::HashSet<usize>) -> Vec<McfNetwork> {
    let (n, m) = (p.n, p.m);
    let inc = incidence(p);
    let mut out: Vec<McfNetwork> = Vec::new();
    let mut arc_mark = vec![usize::MAX; n];
    let mut lid = vec![usize::MAX; m];
    // 使わなかった成分の理由 (診断用): 小さい、今の網と重なる、弧が少ない、容量の行がない、弧 / 節点が多い
    let mut why = [0usize; 5];
    for (id, rows) in inc.comps.iter().enumerate() {
        if rows.len() < super::mcf::MINNODES {
            why[0] += 1;
            continue;
        }
        if rows.iter().any(|r| used.contains(r)) {
            why[1] += 1;
            continue;
        }
        let mut arcs: Vec<usize> = Vec::new();
        for (i, &r) in rows.iter().enumerate() {
            lid[r] = i;
            for &(j, _) in &p.rows[r] {
                if arc_mark[j] != id {
                    arc_mark[j] = id;
                    arcs.push(j);
                }
            }
        }
        arcs.sort_unstable();
        if arcs.len() < super::mcf::MINARCS {
            why[2] += 1;
            continue;
        }
        // 行の倍率 (反転を含む)。成分の全体の向きを選ぶ
        let sc0: Vec<f64> = rows.iter().map(|&r| (if inc.flip[r] { -1.0 } else { 1.0 }) / p.rows[r][0].1.abs()).collect();
        let fin = |r: usize, s: f64| if s > 0.0 { p.row_up[r].is_finite() } else { p.row_lo[r].is_finite() };
        let ok_keep = rows.iter().zip(&sc0).filter(|&(&r, &s)| fin(r, s)).count();
        let ok_flip = rows.iter().zip(&sc0).filter(|&(&r, &s)| fin(r, -s)).count();
        let g = if ok_flip > ok_keep { -1.0 } else { 1.0 };
        let sc: Vec<f64> = sc0.iter().map(|&s| g * s).collect();
        let node_rows: Vec<Option<(usize, f64, bool)>> = rows.iter().zip(&sc).map(|(&r, &s)| fin(r, s).then_some((r, s, false))).collect();
        // 容量の行の候補
        let mut caps: Vec<(usize, f64, usize)> = Vec::new();
        for r in 0..m {
            if inc.comp_of[r] == id {
                continue;
            }
            let row = &p.rows[r];
            let (mut sign, mut mixed, mut na, mut a0) = (0i8, false, 0usize, 0.0f64);
            for &(j, a) in row {
                if arc_mark[j] == id {
                    let sg = if a > 0.0 { 1 } else { -1 };
                    mixed |= sign != 0 && sign != sg;
                    sign = sg;
                    if na == 0 {
                        a0 = a.abs();
                    }
                    na += 1;
                }
            }
            if sign == 0 || mixed {
                continue;
            }
            let has_cap = row.iter().any(|&(j, a)| inc.cnt[j] == 0 && p.is_int[j] && (a > 0.0) != (sign > 0));
            let s = f64::from(sign) / a0;
            if has_cap && fin(r, s) {
                caps.push((r, s, na));
            }
        }
        if caps.is_empty() {
            why[3] += 1;
            continue;
        }
        let mut best: std::collections::HashMap<usize, (usize, usize, f64)> = std::collections::HashMap::new();
        for &(r, s, na) in &caps {
            for &(j, _) in &p.rows[r] {
                if arc_mark[j] != id {
                    continue;
                }
                let e = best.entry(j).or_insert((na, r, s));
                if (na, r) < (e.0, e.1) {
                    *e = (na, r, s);
                }
            }
        }
        let mut arc_cap = Vec::with_capacity(arcs.len());
        let (mut arc_src, mut arc_tgt) = (Vec::with_capacity(arcs.len()), Vec::with_capacity(arcs.len()));
        for &j in &arcs {
            let (mut s, mut t) = (-1i32, -1i32);
            for &(r, a) in &p.cols[j] {
                if inc.comp_of[r] != id {
                    continue;
                }
                let v = lid[r];
                if sc[v] * a > 0.0 {
                    s = v as i32;
                } else {
                    t = v as i32;
                }
            }
            arc_src.push(s);
            arc_tgt.push(t);
            arc_cap.push(best.get(&j).map(|&(_, r, s)| (r, s)));
        }
        let mut col_com = vec![-1i32; n];
        for &j in &arcs {
            col_com[j] = 0;
        }
        if env_str!("ENOMOTO_MIP_DEBUG_MCF").is_some() {
            // 需要のある節点 (要る側が 0 でない) と、容量の行のつく弧
            let dem = node_rows.iter().flatten().filter(|&&(r, s, _)| (if s > 0.0 { p.row_up[r] } else { p.row_lo[r] }).abs() > 1e-9).count();
            let eq = node_rows.iter().flatten().filter(|&&(r, _, _)| p.row_lo[r] == p.row_up[r]).count();
            eprintln!(
                "HIDNET net: nodes {} (node rows {} eq {} demand {}) arcs {} (inner {} capped {} cap rows {})",
                node_rows.len(),
                node_rows.iter().flatten().count(),
                eq,
                dem,
                arc_cap.len(),
                arc_src.iter().zip(&arc_tgt).filter(|&(&s, &t)| s >= 0 && t >= 0).count(),
                arc_cap.iter().flatten().count(),
                caps.len()
            );
        }
        if let Some(net) = McfNetwork::from_hidden(node_rows, arc_cap, arc_src, arc_tgt, col_com) {
            out.push(net);
        } else {
            why[4] += 1;
        }
    }
    if env_str!("ENOMOTO_MIP_DEBUG_MCF").is_some() {
        eprintln!("HIDNET nets: comps {} used {} skipped small {} overlap {} few arcs {} no cap rows {} arc/node ratio {}", inc.comps.len(), out.len(), why[0], why[1], why[2], why[3], why[4]);
    }
    out.sort_by_key(|g| std::cmp::Reverse(g.nnodes));
    out
}
