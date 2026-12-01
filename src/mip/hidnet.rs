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

/// 診断の 1 行を返す (`nets` は今の MCF の検出の網)
pub(super) fn count_line(p: &MipProblem, nets: &[McfNetwork], mcf_fail: &str, t_mcf: f64) -> String {
    let t0 = std::time::Instant::now();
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
    let ncand = cand.len();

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
