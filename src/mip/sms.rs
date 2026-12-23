//! `ENOMOTO_MIP_SMS` (既定 `p`、2026-12-03 に既定化。`=0`・`off` で使わない。analysis/deep_murg_20261203、survey_20261202 の案 8): 単一機械スケジューリングの構造
//! (big-M の順序の行の対) を見つけ、開始時刻の妥当不等式を足す。HiGHS v1.16 PR #2990 (single machine scheduling separator) と同じ的。
//!
//! 文字で部品を選ぶ:
//! - `p`: 位置の行 s_i ≥ r_min + Σ_j p_j·[j が i の前] を前処理の後の問題に足す ([`add_pos_rows`])
//! - `q`: Queyranne の不等式 Σ_{j∈S} p_j s_j ≥ r_min(S)·p(S) + Σ_{i<j∈S} p_i p_j をカットとして分離する ([`queyranne_cuts`])
//! - `t`: 推移性の 3 つ組 ℓ_{a→b} + ℓ_{b→c} + ℓ_{c→a} ≤ 2 (順序に閉路はない) をカットとして分離する ([`triangle_cuts`])
//!
//! 検出 ([`detect`]):
//! - 3 項の行で、0-1 列 1 本と係数 ±a の非 0-1 列 2 本 (s_u・s_v) を持つものを、有限の側ごとに `a s_u − a s_v + m b ≥ L` の形に直す。
//!   b の 2 つの値のうち右辺の大きい方を「働く値」とし、そのときの隙間 g = (右辺) / a が正なら、弧 v→u (b = 働く値なら s_u ≥ s_v + g) とする。
//! - 2 本の弧 v→u (条件 ℓ1)・u→v (条件 ℓ2) で、ℓ1 ∨ ℓ2 が常に成り立つ (同じ列の逆の値、または 2 項の行 b1 + b2 ≥ 1 / ≤ 1 で値がそろう) なら、
//!   u と v は同時に動けない (どちらかが先) 対とする。
//! - 対の無向グラフで、貪欲にクリーク (3 本以上) を取り、1 台の機械とする。p_j は機械の中で j から出る弧の隙間の最小。
//!
//! 妥当性: 機械の中の 2 本の仕事は必ずどちらかが先で、先の仕事の後に少なくとも p_j の隙間がある (区間 [s_j, s_j + p_j) が重ならない)。
//! したがって i の前にある仕事の区間はすべて r_min 以降で重ならずに並び、s_i ≥ r_min + Σ p_j。S の区間を並べた Queyranne の不等式も同じ理由で成り立つ。

use super::cuts::RawCut;
use super::problem::MipProblem;
use crate::fixhash::HashMap;

/// 文字 `c` が `ENOMOTO_MIP_SMS` に含まれるか。既定 (付けない) は `p` だけ (2026-12-03 に既定化、利用者の判断、analysis/rel240b の段階 2)。
/// `=0`・`off` で使わない
/// `ENOMOTO_MIP_SMSRESTART` (2026-12-20 に既定にした (利用者の承認)、analysis/slow_coll_20261219/pigeon.md 5 節。`0`・`off` で前の形): 最初の求解 (再スタート前) で機械が 1 台も
/// 見つからなかったときだけ、根の再スタートの後の問題で位置の行の検出をやり直す。pigeon-10・13 は暫定解の打ち切りで箱を積む列 C_i が
/// すべて 1 に決まった後の問題にだけ 1 台の機械 (10・13 仕事) が現れ、最初の求解では見つからない (前の求解で足した行を重ねて足す
/// 不具合 (timtab1) は、最初に 0 台だったときに絞るので起きない)
pub(crate) fn restart_on() -> bool {
    env_def!("ENOMOTO_MIP_SMSRESTART", "1").is_some()
}

thread_local! {
    /// [`restart_on`]: (求解の鎖の番号、これまでに見つけた機械の台数)。最初の求解で書き、再スタートの後の求解で読む
    static FOUND: std::cell::Cell<(u64, usize)> = const { std::cell::Cell::new((u64::MAX, 0)) };
}

/// [`restart_on`]: 鎖 `chain` で見つけた台数を `k` 台足す (`first` なら書き直す)
pub(crate) fn note_found(chain: u64, k: usize, first: bool) {
    FOUND.with(|c| {
        let (ch, n) = c.get();
        c.set((chain, if first || ch != chain { k } else { n + k }));
    });
}

/// [`restart_on`]: 鎖 `chain` の最初の求解が記録されていて、まだ 1 台も見つかっていないか
pub(crate) fn none_found(chain: u64) -> bool {
    FOUND.with(|c| c.get() == (chain, 0))
}

pub(crate) fn sms_has(c: char) -> bool {
    match env_str!("ENOMOTO_MIP_SMS") {
        None => c == 'p',
        Some(v) if v == "0" || v == "off" => false,
        Some(v) => v.contains(c),
    }
}

/// 1 台の機械
#[derive(Clone, Debug)]
pub(crate) struct Machine {
    /// 開始時刻の列
    pub s: Vec<usize>,
    /// 処理時間 (機械の中で、その仕事から出る弧の隙間の最小)
    pub p: Vec<f64>,
    /// (前, 後) の添字の組 → 「前が後の前にある」ときに真になる条件 (0-1 列, 値)
    pub lit: HashMap<(usize, usize), (usize, bool)>,
}

/// 単一機械の構造を探す (問題の境界 `col_lo`・`col_up` で 0-1 列を判定する)
pub(crate) fn detect(p: &MipProblem) -> Vec<Machine> {
    let is_bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    // 弧: (v, u) → (条件の列, 値, 隙間)。同じ弧が何本もあれば隙間の大きい方
    let mut arcs: HashMap<(usize, usize), (usize, bool, f64)> = HashMap::default();
    // 2 項の 0-1 の行から、(b1, b2, 値) で「b1 = 値 か b2 = 値」が常に成り立つ組
    let mut or2: crate::fixhash::HashSet<(usize, usize, bool)> = crate::fixhash::HashSet::default();
    for i in 0..p.m {
        let r = &p.rows[i];
        let (rl, ru) = (p.row_lo[i], p.row_up[i]);
        if r.len() == 2 && is_bin(r[0].0) && is_bin(r[1].0) && r[0].1 == 1.0 && r[1].1 == 1.0 {
            let (a, b) = (r[0].0.min(r[1].0), r[0].0.max(r[1].0));
            if rl >= 1.0 {
                or2.insert((a, b, true));
            }
            if ru <= 1.0 {
                or2.insert((a, b, false));
            }
            continue;
        }
        if r.len() != 3 {
            continue;
        }
        let bins: Vec<(usize, f64)> = r.iter().copied().filter(|&(j, _)| is_bin(j)).collect();
        let others: Vec<(usize, f64)> = r.iter().copied().filter(|&(j, _)| !is_bin(j)).collect();
        if bins.len() != 1 || others.len() != 2 {
            continue;
        }
        let ((j1, a1), (j2, a2)) = (others[0], others[1]);
        if a1 * a2 >= 0.0 || (a1 + a2).abs() > 1e-12 * a1.abs() {
            continue;
        }
        // 有限の側ごとに a s_u − a s_v + m b ≥ L の形 (a > 0) に直す (範囲の行は両側で逆向きの 2 本の弧になる。前処理は対の 2 行を
        // 0-1 列の代入で 1 本の範囲の行にまとめる)
        for (sign, lhs) in [(1.0, rl), (-1.0, -ru)] {
            if !lhs.is_finite() {
                continue;
            }
            let (b, m) = (bins[0].0, sign * bins[0].1);
            let (c1, c2) = (sign * a1, sign * a2);
            let (u, v, a) = if c1 > 0.0 { (j1, j2, c1) } else { (j2, j1, c2) };
            // b = 0 なら右辺 L、b = 1 なら L − m。大きい方が働く値
            let (val, rhs) = if m >= 0.0 { (false, lhs) } else { (true, lhs - m) };
            let g = rhs / a;
            if !(g > 0.0) || !g.is_finite() {
                continue;
            }
            let e = arcs.entry((v, u)).or_insert((b, val, g));
            if g > e.2 && e.0 == b && e.1 == val {
                e.2 = g;
            }
        }
    }
    // 対: 両向きの弧があり、条件のどちらかが必ず真
    let mut adj: HashMap<usize, Vec<usize>> = HashMap::default();
    for (&(v, u), &(b1, v1, _)) in &arcs {
        if v >= u {
            continue;
        }
        let Some(&(b2, v2, _)) = arcs.get(&(u, v)) else { continue };
        let ok = (b1 == b2 && v1 != v2) || (b1 != b2 && v1 == v2 && or2.contains(&(b1.min(b2), b1.max(b2), v1)));
        if ok {
            adj.entry(u).or_default().push(v);
            adj.entry(v).or_default().push(u);
        }
    }
    // 貪欲なクリーク (次数の大きい列から。使った列は外す)
    let mut verts: Vec<usize> = adj.keys().copied().collect();
    verts.sort_by_key(|&j| (std::cmp::Reverse(adj[&j].len()), j));
    let mut used = crate::fixhash::HashSet::default();
    let mut out = Vec::new();
    for &start in &verts {
        if used.contains(&start) {
            continue;
        }
        let mut cl = vec![start];
        let mut cand: Vec<usize> = adj[&start].iter().copied().filter(|j| !used.contains(j)).collect();
        cand.sort_by_key(|&j| (std::cmp::Reverse(adj[&j].len()), j));
        for c in cand {
            if cl.iter().all(|&k| adj[&c].contains(&k)) {
                cl.push(c);
            }
        }
        if cl.len() < 3 {
            continue;
        }
        cl.sort_unstable();
        let k = cl.len();
        let mut pj = vec![f64::INFINITY; k];
        let mut lit = HashMap::default();
        for a in 0..k {
            for b in 0..k {
                if a != b {
                    let &(col, val, g) = &arcs[&(cl[a], cl[b])];
                    pj[a] = pj[a].min(g);
                    lit.insert((a, b), (col, val));
                }
            }
        }
        for &j in &cl {
            used.insert(j);
        }
        out.push(Machine { s: cl, p: pj, lit });
    }
    out
}

/// `p` の文字: 位置の行を足す。同じ位置の行がもうあれば足さない ([`has_parallel_row`])。足した行の数を返す
pub(crate) fn add_pos_rows(p: &mut MipProblem, machines: &[Machine]) -> usize {
    let mut added = 0;
    for mc in machines {
        let k = mc.s.len();
        let rmin = mc.s.iter().map(|&j| p.col_lo[j]).fold(f64::INFINITY, f64::min);
        if !rmin.is_finite() {
            continue;
        }
        for i in 0..k {
            // s_i − Σ_j p_j ℓ_{j→i} ≥ rmin。ℓ が b = 0 のとき 1 − b なので − p_j (1 − b) = − p_j + p_j b
            let mut row: HashMap<usize, f64> = HashMap::default();
            *row.entry(mc.s[i]).or_insert(0.0) += 1.0;
            let mut rhs = rmin;
            for j in 0..k {
                if j == i {
                    continue;
                }
                let (b, val) = mc.lit[&(j, i)];
                if val {
                    *row.entry(b).or_insert(0.0) -= mc.p[j];
                } else {
                    *row.entry(b).or_insert(0.0) += mc.p[j];
                    rhs += mc.p[j];
                }
            }
            let mut r: Vec<(usize, f64)> = row.into_iter().filter(|&(_, a)| a != 0.0).collect();
            r.sort_unstable_by_key(|t| t.0);
            // 同じ位置の行 (同じ列の組で係数が正の倍数、下限が同じか強い) がもうあれば足さない。根の再スタートの後の前処理でも検出が
            // 走り、前の求解で足した行 (前処理で倍率が変わったものを含む) が問題に残っているので、重ねて足すと LP が重くなる
            if has_parallel_row(p, &r, rhs) {
                continue;
            }
            let ri = p.m;
            for &(j, a) in &r {
                p.cols[j].push((ri, a));
            }
            p.nnz += r.len();
            p.rows.push(r);
            p.row_lo.push(rhs);
            p.row_up.push(f64::INFINITY);
            p.m += 1;
            added += 1;
        }
    }
    added
}

/// 行 `r` (列の順に並んだ係数、列は重複しない) と下限 `rhs` (上限なし) に対し、同じ列の組で係数が正の倍数 c の行があり、その行の下限が c·rhs 以上
/// (同じか強い) なら真。範囲や等式の行は、下限の側だけを見る (上限の側は関係しない)
fn has_parallel_row(p: &MipProblem, r: &[(usize, f64)], rhs: f64) -> bool {
    let Some(&(j0, a0)) = r.first() else { return false };
    for &(i, b0) in &p.cols[j0] {
        let q = &p.rows[i];
        if q.len() != r.len() {
            continue;
        }
        let c = b0 / a0;
        if !(c > 0.0) || !c.is_finite() {
            continue;
        }
        // 問題の行の列の並びは列の順とは限らないので、列ごとに引いて比べる (r の列は重複しない)
        let same = q.iter().all(|&(jq, bq)| r.binary_search_by_key(&jq, |t| t.0).is_ok_and(|k| (bq - c * r[k].1).abs() <= 1e-9 * (1.0 + bq.abs())));
        if same && p.row_lo[i] >= c * rhs - 1e-9 * (1.0 + (c * rhs).abs()) {
            return true;
        }
    }
    false
}

/// `q` の文字: Queyranne の不等式を、LP 解 `x` の開始時刻の昇順 (s + p/2) の先頭の集合で分離する。開始時刻の大域の下限 `lo` の
/// それぞれの値 r0 について、下限が r0 以上の仕事だけを並べる (r_min(S) ≥ r0)。破られるものを `Σ −p_j s_j ≤ −右辺` の形で返す
pub(crate) fn queyranne_cuts(machines: &[Machine], lo: &[f64], x: &[f64]) -> Vec<RawCut> {
    let mut out = Vec::new();
    for mc in machines {
        let k = mc.s.len();
        if mc.s.iter().any(|&j| !lo[j].is_finite()) {
            continue;
        }
        let mut rs: Vec<f64> = mc.s.iter().map(|&j| lo[j]).collect();
        rs.sort_by(f64::total_cmp);
        rs.dedup();
        for r0 in rs {
            let mut jobs: Vec<usize> = (0..k).filter(|&a| lo[mc.s[a]] >= r0).collect();
            jobs.sort_by(|&a, &b| (x[mc.s[a]] + 0.5 * mc.p[a]).total_cmp(&(x[mc.s[b]] + 0.5 * mc.p[b])).then(a.cmp(&b)));
            let (mut ps, mut p2, mut act) = (0.0f64, 0.0f64, 0.0f64);
            for (t, &a) in jobs.iter().enumerate() {
                let pa = mc.p[a];
                ps += pa;
                p2 += pa * pa;
                act += pa * x[mc.s[a]];
                if t == 0 {
                    continue;
                }
                let rhs = r0 * ps + 0.5 * (ps * ps - p2);
                if act < rhs - 1e-6 * (1.0 + rhs.abs()) {
                    let coefs: Vec<(usize, f64)> = jobs[..=t].iter().map(|&b| (mc.s[b], -mc.p[b])).collect();
                    out.push(RawCut { coefs, rhs: -rhs, kind: 0 });
                }
            }
        }
    }
    out
}

/// `t` の文字: 推移性の 3 つ組 ℓ_{a→b} + ℓ_{b→c} + ℓ_{c→a} ≤ 2 で、LP 解 `x` が破るものを返す (機械の中の全部の 3 つ組の両向き)。
/// ℓ は (列, 値) で、値が偽なら 1 − b なので、係数 −1 と右辺 −1 に直す
pub(crate) fn triangle_cuts(machines: &[Machine], x: &[f64]) -> Vec<RawCut> {
    let mut out = Vec::new();
    let lv = |&(b, val): &(usize, bool)| if val { x[b] } else { 1.0 - x[b] };
    for mc in machines {
        let k = mc.s.len();
        for a in 0..k {
            for b in a + 1..k {
                for c in a + 1..k {
                    if c == b {
                        continue;
                    }
                    let tri = [mc.lit[&(a, b)], mc.lit[&(b, c)], mc.lit[&(c, a)]];
                    let v: f64 = tri.iter().map(lv).sum();
                    if v <= 2.0 + 1e-6 {
                        continue;
                    }
                    let mut co: HashMap<usize, f64> = HashMap::default();
                    let mut rhs = 2.0;
                    for &(col, val) in &tri {
                        if val {
                            *co.entry(col).or_insert(0.0) += 1.0;
                        } else {
                            *co.entry(col).or_insert(0.0) -= 1.0;
                            rhs -= 1.0;
                        }
                    }
                    let mut coefs: Vec<(usize, f64)> = co.into_iter().filter(|&(_, a)| a != 0.0).collect();
                    coefs.sort_unstable_by_key(|t| t.0);
                    out.push(RawCut { coefs, rhs, kind: 0 });
                }
            }
        }
    }
    out
}
