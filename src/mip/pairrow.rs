//! `ENOMOTO_MIP_PAIRROW` (既定で入、`0`・`off` で前の形。記録は analysis/pairrow_20261225): 連続列の部分が同じ (正負の倍率を除いて) 行どうしを
//! 引き算して連続列を消し、0-1 列だけの関係 (同値・固定・衝突の組) を取り出す。
//!
//! - 例 (neos-5107597-kakapo): `s_j − s_i − 8000 y1 ∈ [−7924, −52]` と `s_i − s_j − 8000 y2 ∈ [−7974, −38]` は、足すと `y1 + y2 = 1` になる。
//!   プロービングは列ごとの境界しか伝えないので、2 本以上の連続列の差 `s_j − s_i` を通る含意は見えない。
//! - 行を連続列の部分 C (先頭の係数を 1 にそろえる) ごとに集める。1 行 `lo ≤ C + I(x) ≤ up` から、0-1 の文字 l を真にしたときの C の範囲
//!   `[L_l, U_l]` が出る (ほかの整数列は活動量の端)。同じ C の全部の行で共通部分をとる。範囲の交わらない 2 文字は同時に真にならない。
//!   組を並べ立てずに、範囲の端で整列した鎖 ([`super::scceq`] の補助の節点) で含意のグラフに入れるので、手間は非零の数にほぼ線形。
//! - 同値と固定は、行の含意・組と合わせた強連結成分から取る。同値は 2 項の等式として足し、前処理のかけ直しが代入で消す (後処理もそちら)。
//!   衝突の組は [`MipProblem::conflict_edges`] へ (クリーク表の辺になる)。引き算した行そのものは足さない。
//! - 向きは外側: 行の許容 (1e-6)・桁落ちの記録 ([`crate::presolve::rowerr`])・係数の比の丸めの分だけ範囲を広げてから比べる。
use super::problem::MipProblem;
use crate::fixhash::HashMap;

/// 値の文字: `e` 同値と固定、`c` 衝突の組。`1` は両方
pub(crate) fn has(c: char) -> bool {
    env_def!("ENOMOTO_MIP_PAIRROW", "1").is_some_and(|v| v.contains(c) || v.contains('1'))
}

thread_local! {
    /// 同値を足した後のかけ直しの中か (2 項の等式が消えずに残っても、かけ直しを繰り返さない)
    static NESTED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 文字 `lit` が真のときの C の範囲
#[derive(Clone, Copy)]
pub(crate) struct Iv {
    pub lit: u32,
    pub lo: f64,
    pub up: f64,
}

/// 同じ連続の部分を持つ行 (行番号, 倍率: 行 × 倍率 の連続の部分が C, 広げ幅)
struct Group {
    /// C に一般の整数列も入れたか
    wide: bool,
    rows: Vec<(usize, f64, f64)>,
    ncont: usize,
}

fn is_free(p: &MipProblem, j: usize) -> bool {
    p.col_lo[j] < p.col_up[j]
}

/// 行どうしで同じとみる部分 C に入る列か: 固定されていない連続列。`g` (試作) では 0-1 でない固定されていない列の全部
/// (C はどんな列の和でもよく、正しさは C の範囲だけから出るので、連続である必要はない)
fn cont(p: &MipProblem, j: usize, g: bool) -> bool {
    is_free(p, j) && (!p.is_int[j] || (g && !(p.col_lo[j] == 0.0 && p.col_up[j] == 1.0)))
}

/// 指紋の候補を実際の係数で確かめて、2 行以上の組を返す (行の番号の順なので結果は決まる)
fn groups(p: &MipProblem, wide: bool) -> Vec<Group> {
    let mut ix: HashMap<u64, Vec<usize>> = HashMap::default();
    let mut gs: Vec<Group> = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        let Some(&(_, a0)) = r.iter().find(|t| cont(p, t.0, wide) && t.1 != 0.0) else { continue };
        let mut nint = false;
        let mut h = 0u64;
        let mut nc = 0usize;
        for &(j, a) in r {
            if cont(p, j, wide) {
                // 比は単精度に丸めて引く (境目で分かれた行は見逃すだけで、誤りにはならない)
                let mut x = (j as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ u64::from(((a / a0) as f32).to_bits());
                x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
                x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
                h = h.wrapping_add(x ^ (x >> 31));
                nc += 1;
            } else if is_free(p, j) {
                nint = true;
            }
        }
        if !nint {
            continue;
        }
        let cand = ix.entry(h).or_default();
        let mut placed = false;
        for &g in cand.iter() {
            let i0 = gs[g].rows[0].0;
            if gs[g].ncont != nc {
                continue;
            }
            if let Some(w) = same_part(p, i0, i, 1.0 / a0, wide) {
                gs[g].rows.push((i, 1.0 / a0, w));
                placed = true;
                break;
            }
        }
        if !placed {
            cand.push(gs.len());
            gs.push(Group { wide, rows: vec![(i, 1.0 / a0, 0.0)], ncont: nc });
        }
    }
    gs.retain(|g| g.rows.len() >= 2);
    gs
}

/// 行 `i` × `s` の連続の部分が、行 `i0` のもの (先頭の係数を 1 にそろえた形) と丸めを除いて同じなら、ずれの大きさの上限を返す
fn same_part(p: &MipProblem, i0: usize, i: usize, s: f64, wide: bool) -> Option<f64> {
    let mut a = p.rows[i0].iter().filter(|t| cont(p, t.0, wide));
    let mut b = p.rows[i].iter().filter(|t| cont(p, t.0, wide));
    let s0 = 1.0 / p.rows[i0].iter().find(|t| cont(p, t.0, wide) && t.1 != 0.0)?.1;
    let mut w = 0.0;
    loop {
        match (a.next(), b.next()) {
            (None, None) => return Some(w),
            (Some(&(j, u)), Some(&(k, v))) if j == k => {
                let (u, v) = (u * s0, v * s);
                let d = (u - v).abs();
                if d > 4.0 * f64::EPSILON * u.abs() {
                    return None;
                }
                if d > 0.0 {
                    let m = p.col_lo[j].abs().max(p.col_up[j].abs());
                    if !m.is_finite() {
                        return None;
                    }
                    w += d * m;
                }
            }
            _ => return None,
        }
    }
}

/// 1 行の、C 以外の部分の情報 (倍率をかけた後): 整数・固定列の活動量の範囲と右辺 (外向きに広げたもの)
struct Side {
    act: (f64, f64),
    lo: f64,
    up: f64,
}

fn side(p: &MipProblem, i: usize, s: f64, w: f64, wide: bool) -> Option<Side> {
    let (mut mn, mut mx, mut mag) = (0.0f64, 0.0f64, 0.0f64);
    for &(j, a) in &p.rows[i] {
        if cont(p, j, wide) {
            continue;
        }
        let (x, y) = (a * s * p.col_lo[j], a * s * p.col_up[j]);
        if !x.is_finite() || !y.is_finite() {
            return None;
        }
        mn += x.min(y);
        mx += x.max(y);
        mag += x.abs().max(y.abs());
    }
    let (mut lo, mut up) = (p.row_lo[i] * s, p.row_up[i] * s);
    if s < 0.0 {
        std::mem::swap(&mut lo, &mut up);
    }
    let err = crate::presolve::rowerr::get(p.rows[i].iter().copied()) * s.abs();
    let wide = |b: f64| w + err + 1e-6 * (s.abs() + b.abs()) + 1e-12 * mag;
    if lo.is_finite() {
        lo -= wide(lo);
    }
    if up.is_finite() {
        up += wide(up);
    }
    Some(Side { act: (mn, mx), lo, up })
}

/// 組の文字ごとの C の範囲 (交わらない文字の対があり得なければ空)
fn intervals(p: &MipProblem, g: &Group) -> Vec<Iv> {
    let (mut lo_all, mut up_all) = (f64::NEG_INFINITY, f64::INFINITY);
    let mut m: HashMap<u32, (f64, f64)> = HashMap::default();
    let mut order: Vec<u32> = Vec::new();
    for &(i, s, w) in &g.rows {
        let Some(sd) = side(p, i, s, w, g.wide) else { continue };
        // C ∈ [lo − I の最大, up − I の最小]
        lo_all = lo_all.max(sd.lo - sd.act.1);
        up_all = up_all.min(sd.up - sd.act.0);
        for &(j, a) in &p.rows[i] {
            if !(p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0) {
                continue;
            }
            let a = a * s;
            for v in [1.0, 0.0] {
                // x_j = v としたときの I の範囲
                let mn = sd.act.0 - a.min(0.0) + a * v;
                let mx = sd.act.1 - a.max(0.0) + a * v;
                let l = 2 * j as u32 + u32::from(v == 0.0);
                let e = m.entry(l).or_insert_with(|| {
                    order.push(l);
                    (f64::NEG_INFINITY, f64::INFINITY)
                });
                e.0 = e.0.max(sd.lo - mx);
                e.1 = e.1.min(sd.up - mn);
            }
        }
    }
    let v: Vec<Iv> = order
        .iter()
        .map(|l| {
            let (lo, up) = m[l];
            Iv { lit: *l, lo: lo.max(lo_all), up: up.min(up_all) }
        })
        .collect();
    let (ml, mu) = v.iter().fold((f64::NEG_INFINITY, f64::INFINITY), |(a, b), t| (a.max(t.lo), b.min(t.up)));
    if ml > mu { v } else { Vec::new() }
}

/// 範囲の交わらない文字の対のうち表 `g` にないものを `cap` 本まで返す (2 つ目は打ち切ったか、3 つ目は表にあったものを含む数)
fn new_edges(ivs: &[Vec<Iv>], g: &super::clique::CliqueGraph, cap: usize) -> (Vec<(u32, u32)>, bool, usize) {
    let mut out: Vec<(u32, u32)> = Vec::new();
    let mut seen = 0usize;
    for v in ivs {
        let mut by_lo: Vec<&Iv> = v.iter().collect();
        by_lo.sort_by(|a, b| b.lo.total_cmp(&a.lo).then(a.lit.cmp(&b.lit)));
        for a in v {
            for b in &by_lo {
                if b.lo <= a.up {
                    break;
                }
                if a.lit / 2 == b.lit / 2 {
                    continue;
                }
                seen += 1;
                if !g.adjacent(a.lit, b.lit) {
                    out.push((a.lit.min(b.lit), a.lit.max(b.lit)));
                }
                // 見た対の数でも打ち切る (表にある対ばかりのとき)
                if seen >= cap {
                    out.sort_unstable();
                    out.dedup();
                    return (out, true, seen);
                }
            }
        }
    }
    out.sort_unstable();
    out.dedup();
    (out, false, seen)
}

fn clique_graph(p: &MipProblem) -> super::clique::CliqueGraph {
    let bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0).collect();
    super::clique::CliqueGraph::build_with(p.n, &p.rows, &p.row_lo, &p.row_up, &bin, &p.col_lo, &p.col_up, &p.conflict_edges)
}

/// 前処理の結果
pub(crate) enum Out {
    Same,
    Infeasible,
    /// 同値の等式・固定を足した (前処理をかけ直す)
    Changed,
}

/// 前処理の 1 回 ([`super::presolve_mip_depth`] の PRELCG の前)
pub(crate) fn run(p: &mut MipProblem, verbose: bool) -> Out {
    if !has('e') && !has('c') {
        return Out::Same;
    }
    let t0 = std::time::Instant::now();
    let mut gs = groups(p, false);
    // `g`: 一般の整数列も C に入れた組。整数列を含む組だけを足す (含まない組は上と同じ)
    if env_str!("ENOMOTO_MIP_PAIRROW").is_some_and(|v| v.contains('g')) {
        gs.extend(groups(p, true).into_iter().filter(|g| p.rows[g.rows[0].0].iter().any(|t| p.is_int[t.0] && cont(p, t.0, true))));
    }
    let ivs: Vec<Vec<Iv>> = gs.iter().map(|g| intervals(p, g)).filter(|v| !v.is_empty()).collect();
    if ivs.is_empty() {
        return Out::Same;
    }
    let (mut ne, mut nf) = (0usize, 0usize);
    if has('e') && !NESTED.with(|c| c.get()) {
        let r = match super::scceq::analyze_ivs(p, &ivs) {
            Ok(r) => r,
            Err((_, why)) => {
                if verbose {
                    eprintln!("MIP: PAIRROW: {why}");
                }
                return Out::Infeasible;
            }
        };
        for &(j, v) in &r.fix {
            p.col_lo[j] = v;
            p.col_up[j] = v;
        }
        for &(j, k, neg) in &r.equiv {
            p.rows.push(vec![(j.min(k), 1.0), (j.max(k), if neg { 1.0 } else { -1.0 })]);
            let b = if neg { 1.0 } else { 0.0 };
            p.row_lo.push(b);
            p.row_up.push(b);
        }
        (ne, nf) = (r.equiv.len(), r.fix.len());
    }
    let mut nc = 0usize;
    if ne + nf > 0 {
        let (ce, ib) = (std::mem::take(&mut p.conflict_edges), std::mem::take(&mut p.implied_bounds));
        *p = MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), std::mem::take(&mut p.rows), std::mem::take(&mut p.row_lo), std::mem::take(&mut p.row_up));
        p.conflict_edges = ce;
        p.implied_bounds = ib;
    } else if has('c') {
        let (e, _, _) = new_edges(&ivs, &clique_graph(p), p.nnz);
        nc = e.len();
        p.conflict_edges.extend(e);
    }
    if verbose {
        eprintln!("MIP: PAIRROW: {} groups of rows with the same continuous part ({} with conflicts); equivalences {ne}, fixings {nf}, new conflict pairs {nc} ({:.3}s)", gs.len(), ivs.len(), t0.elapsed().as_secs_f64());
    }
    if ne + nf > 0 { Out::Changed } else { Out::Same }
}

/// `f` (同値を足した後の前処理のかけ直し) の間は [`run`] で同値を足さない
pub(crate) fn nested<R>(f: impl FnOnce() -> R) -> R {
    let old = NESTED.with(|c| c.replace(true));
    let r = f();
    NESTED.with(|c| c.set(old));
    r
}

/// 診断 `ENOMOTO_MIP_DIAG_PAIRROW` (前処理の後の問題で数えて 1 行の JSON を出し、プロセスを終える):
/// C の列が 1 本の組 (`c1`) と 2 本以上の組 (`c2`) に分けて、組・行・衝突のある組・同値・固定・新しい衝突の組・引いた行の強まりを数える
pub(crate) fn diag(p: &MipProblem) {
    if env_str!("ENOMOTO_MIP_DIAG_PAIRROW").is_none() {
        return;
    }
    let t0 = std::time::Instant::now();
    let gs = groups(p, false);
    let tg = t0.elapsed().as_secs_f64();
    let cg = clique_graph(p);
    // 行と前からの組だけで出る同値・固定
    let base = super::scceq::analyze_ivs(p, &[]).map(|r| (r.equiv.len(), r.fix.len())).unwrap_or((usize::MAX, 0));
    let mut s = String::new();
    for (tag, big) in [("c1", false), ("c2", true)] {
        let t1 = std::time::Instant::now();
        let g: Vec<&Group> = gs.iter().filter(|g| (g.ncont >= 2) == big).collect();
        let ivs: Vec<Vec<Iv>> = g.iter().map(|g| intervals(p, g)).filter(|v| !v.is_empty()).collect();
        let r = if ivs.is_empty() { (base.0, base.1) } else { super::scceq::analyze_ivs(p, &ivs).map(|r| (r.equiv.len(), r.fix.len())).unwrap_or((usize::MAX, 0)) };
        let (e, cut, seen) = new_edges(&ivs, &cg, p.nnz);
        let ti = t1.elapsed().as_secs_f64();
        let (np, ns, nb) = strengthened(p, &g);
        s += &format!(
            ",\"{tag}\":{{\"groups\":{},\"rows\":{},\"maxrows\":{},\"conf_groups\":{},\"equiv\":{},\"fix\":{},\"edges\":{},\"edges_seen\":{seen},\"edges_cut\":{cut},\"pairs\":{np},\"strong\":{ns},\"strong3\":{nb},\"secs\":{ti:.4}}}",
            g.len(),
            g.iter().map(|x| x.rows.len()).sum::<usize>(),
            g.iter().map(|x| x.rows.len()).max().unwrap_or(0),
            ivs.len(),
            r.0 as i64,
            r.1,
            e.len()
        );
    }
    let nbin = (0..p.n).filter(|&j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0).count();
    let ncont = (0..p.n).filter(|&j| cont(p, j, false)).count();
    println!("PAIRROW_COUNT {{\"m\":{},\"n\":{},\"nnz\":{},\"nbin\":{nbin},\"ncont\":{ncont},\"base_equiv\":{},\"base_fix\":{},\"secs_group\":{tg:.4}{s}}}", p.m, p.n, p.nnz, base.0 as i64, base.1);
    std::process::exit(0);
}

/// 組の行どうしの引き算で、係数の締めが効く (LP で元の 2 行の和より真に強くなる) ものを数える。行ごとに、相手は一番きつい 1 本だけ
/// (組の行の数に線形)。返り値は (冗長でない組, 強まる組, そのうち整数列が 3 本以上のもの)
fn strengthened(p: &MipProblem, gs: &[&Group]) -> (usize, usize, usize) {
    let (mut np, mut ns, mut nb) = (0, 0, 0);
    for g in gs {
        let sd: Vec<Option<Side>> = g.rows.iter().map(|&(i, s, w)| side(p, i, s, w, g.wide)).collect();
        // きつさ: 上側は up − I の最大 (小さいほど)、下側は lo − I の最小 (大きいほど)
        let best = |upper: bool, skip: usize| -> Option<usize> {
            (0..sd.len()).filter(|&k| k != skip).filter_map(|k| sd[k].as_ref().map(|d| (k, if upper { d.act.1 - d.up } else { d.lo - d.act.0 }))).filter(|t| t.1.is_finite()).max_by(|a, b| a.1.total_cmp(&b.1).then(b.0.cmp(&a.0))).map(|t| t.0)
        };
        let firsts = [best(true, usize::MAX), best(false, usize::MAX)];
        let mut pairs: Vec<(usize, usize)> = Vec::new();
        for k in 0..sd.len() {
            let Some(d) = &sd[k] else { continue };
            for upper in [true, false] {
                if !(if upper { d.up } else { d.lo }).is_finite() {
                    continue;
                }
                let f = firsts[usize::from(upper)];
                let o = if f == Some(k) { best(!upper, k) } else { f };
                if let Some(o) = o {
                    pairs.push(if upper { (k, o) } else { (o, k) });
                }
            }
        }
        pairs.sort_unstable();
        pairs.dedup();
        for (u, l) in pairs {
            let (du, dl) = (sd[u].as_ref().unwrap(), sd[l].as_ref().unwrap());
            // I_u − I_l ≤ up_u − lo_l
            let b = du.up - dl.lo;
            let mut c: std::collections::BTreeMap<usize, f64> = Default::default();
            for (k, sg) in [(u, 1.0), (l, -1.0)] {
                let (i, s, _) = g.rows[k];
                for &(j, a) in &p.rows[i] {
                    if !cont(p, j, g.wide) {
                        *c.entry(j).or_insert(0.0) += sg * s * a;
                    }
                }
            }
            c.retain(|_, a| a.abs() > 1e-9);
            let mx: f64 = c.iter().map(|(&j, &a)| (a * p.col_lo[j]).max(a * p.col_up[j])).sum();
            let d = mx - b;
            if d <= 1e-6 * (1.0 + b.abs()) {
                continue;
            }
            np += 1;
            if c.iter().any(|(&j, &a)| is_free(p, j) && a.abs() > d * (1.0 + 1e-6) + 1e-6) {
                ns += 1;
                nb += usize::from(c.keys().filter(|&&j| is_free(p, j)).count() >= 3);
            }
        }
    }
    (np, ns, nb)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 列 0・1 は連続 [0, 9000]、列 2 以降は 0-1
    fn prob(rows: Vec<Vec<(usize, f64)>>, lo: Vec<f64>, up: Vec<f64>, nb: usize) -> MipProblem {
        let n = 2 + nb;
        let cu = (0..n).map(|j| if j < 2 { 9000.0 } else { 1.0 }).collect();
        MipProblem::from_rows(vec![0.0; n], cu, vec![0.0; n], 0.0, 1.0, (0..n).map(|j| j >= 2).collect(), rows, lo, up)
    }

    fn ivs(p: &MipProblem) -> Vec<Vec<Iv>> {
        groups(p, false).iter().map(|g| intervals(p, g)).filter(|v| !v.is_empty()).collect()
    }

    #[test]
    fn pairrow_finds_order_pairs() {
        // kakapo の形 (2 行目は −2 倍で書く): y1 + y2 = 1
        let p = prob(
            vec![vec![(0, -1.0), (1, 1.0), (2, -8000.0)], vec![(0, -2.0), (1, 2.0), (3, 16000.0)]],
            vec![-7924.0, 76.0],
            vec![-52.0, 15948.0],
            2,
        );
        let r = super::super::scceq::analyze_ivs(&p, &ivs(&p)).ok().unwrap();
        assert_eq!(r.equiv, vec![(2, 3, true)]);
        assert!(r.fix.is_empty());
    }

    #[test]
    fn pairrow_keeps_to_the_tolerance() {
        // x0 − x1 ≤ 5 − 5 y1 と x0 − x1 ≥ δ y2: 両方 1 が禁止されるのは δ が許容を越えるときだけ
        for (d, k) in [(1e-7, 0usize), (1.0, 1)] {
            let p = prob(vec![vec![(0, 1.0), (1, -1.0), (2, 5.0)], vec![(0, 1.0), (1, -1.0), (3, -d)]], vec![f64::NEG_INFINITY, 0.0], vec![5.0, f64::INFINITY], 2);
            let e: Vec<(u32, u32)> = new_edges(&ivs(&p), &clique_graph(&p), 100).0;
            assert_eq!(e.len(), k, "{d}");
        }
    }

    #[test]
    fn pairrow_needs_the_same_continuous_part() {
        // 係数の比が違えば組にしない
        let p = prob(vec![vec![(0, 1.0), (1, -1.0), (2, 5.0)], vec![(0, 1.0), (1, -1.0 - 1e-9), (3, -5.0)]], vec![f64::NEG_INFINITY, 0.0], vec![5.0, f64::INFINITY], 2);
        assert!(groups(&p, false).is_empty());
    }

    /// 乱数の小さい問題で、同値・固定・組が 0-1 の点の全列挙 (C の範囲が空でない点) に反しない
    #[test]
    fn pairrow_agrees_with_enumeration() {
        let mut s = 12345u64;
        let mut r = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let mut found = 0;
        for _ in 0..3000 {
            let nb = 4;
            let (mut rows, mut lo, mut up) = (vec![], vec![], vec![]);
            for _ in 0..3 {
                let t = [1.0, -1.0, 2.0, -0.5][r(4) as usize];
                let mut row = vec![(0, t), (1, -t)];
                let (a, b) = (r(4) as usize, r(4) as usize);
                row.push((2 + a, t * (r(41) as f64 - 20.0)));
                if b > a {
                    row.push((2 + b, t * (r(41) as f64 - 20.0)));
                }
                row.retain(|x| x.1 != 0.0);
                let l = r(31) as f64 - 20.0;
                let u = l + r(15) as f64;
                rows.push(row);
                lo.push((l * t).min(u * t));
                up.push((l * t).max(u * t));
            }
            let p = prob(rows, lo, up, nb);
            // C の範囲が空でない 0-1 の点
            let pts: Vec<usize> = (0..1usize << nb)
                .filter(|m| {
                    let (mut a, mut b) = (-9000.0f64, 9000.0f64);
                    for (i, row) in p.rows.iter().enumerate() {
                        let t = row[0].1;
                        let v: f64 = row.iter().filter(|x| x.0 >= 2 && (m >> (x.0 - 2)) & 1 == 1).map(|x| x.1).sum();
                        let (x, y) = ((p.row_lo[i] - v) / t, (p.row_up[i] - v) / t);
                        a = a.max(x.min(y));
                        b = b.min(x.max(y));
                    }
                    a <= b
                })
                .collect();
            let val = |m: usize, l: u32| ((m >> (l as usize / 2 - 2)) & 1 == 1) == (l % 2 == 0);
            let iv = ivs(&p);
            for (a, b) in new_edges(&iv, &clique_graph(&p), usize::MAX).0 {
                assert!(pts.iter().all(|&m| !(val(m, a) && val(m, b))));
            }
            match super::super::scceq::analyze_ivs(&p, &iv) {
                Err(_) => assert!(pts.is_empty()),
                Ok(o) => {
                    found += o.equiv.len() + o.fix.len();
                    for (j, k, neg) in o.equiv {
                        assert!(pts.iter().all(|&m| (val(m, 2 * j as u32) != val(m, 2 * k as u32)) == neg));
                    }
                    for (j, v) in o.fix {
                        assert!(pts.iter().all(|&m| val(m, 2 * j as u32) == (v == 1.0)));
                    }
                }
            }
        }
        assert!(found > 100, "{found}");
    }

    /// `g`: C に一般の整数列が入る組でも、文字の対の衝突が全列挙に反しない
    #[test]
    fn pairrow_wide_agrees_with_enumeration() {
        let mut s = 777u64;
        let mut r = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut nedge, mut nint) = (0usize, 0usize);
        for _ in 0..3000 {
            // 列 0・1 は整数 0〜4、列 2〜5 は 0-1
            let (mut rows, mut lo, mut up) = (vec![], vec![], vec![]);
            for _ in 0..3 {
                let t = [1.0, -1.0, 2.0][r(3) as usize];
                let mut row = vec![(0, t), (1, -t)];
                let (a, b) = (r(4) as usize, r(4) as usize);
                row.push((2 + a, t * (r(13) as f64 - 6.0)));
                if b > a {
                    row.push((2 + b, t * (r(13) as f64 - 6.0)));
                }
                row.retain(|x| x.1 != 0.0);
                let l = r(9) as f64 - 5.0;
                let u = l + r(4) as f64;
                rows.push(row);
                lo.push((l * t).min(u * t));
                up.push((l * t).max(u * t));
            }
            let p = MipProblem::from_rows(vec![0.0; 6], vec![4.0, 4.0, 1.0, 1.0, 1.0, 1.0], vec![0.0; 6], 0.0, 1.0, vec![true; 6], rows, lo, up);
            assert!(groups(&p, false).is_empty());
            let iv: Vec<Vec<Iv>> = groups(&p, true).iter().map(|g| intervals(&p, g)).filter(|v| !v.is_empty()).collect();
            let e = new_edges(&iv, &clique_graph(&p), usize::MAX).0;
            nedge += e.len();
            for m in 0..400usize {
                let z: Vec<f64> = (0..6).map(|j| if j < 2 { [m % 5, m / 5 % 5][j] as f64 } else { (m / 25 >> (j - 2) & 1) as f64 }).collect();
                let ok = p.rows.iter().enumerate().all(|(i, row)| {
                    let v: f64 = row.iter().map(|&(j, a)| a * z[j]).sum();
                    v >= p.row_lo[i] - 1e-9 && v <= p.row_up[i] + 1e-9
                });
                if ok {
                    nint += 1;
                    let val = |l: u32| (z[l as usize / 2] == 1.0) == (l % 2 == 0);
                    assert!(e.iter().all(|&(a, b)| !(val(a) && val(b))), "{e:?} {z:?}");
                }
            }
        }
        assert!(nedge > 100 && nint > 1000, "{nedge} {nint}");
    }
}
