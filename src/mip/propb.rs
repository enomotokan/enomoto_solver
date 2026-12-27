//! 試作 `ENOMOTO_MIP_PROPB=<文字>` (既定は切。HEAD5 の 2026-12-20 の依頼 (B)、利用者の案。analysis/slow240e_20261219/deep2.md 11 節):
//! 伝播専用の行 (LP には入れない) を 2 種類作り、木のノードの伝播と LCG の探索役の伝播に足す。
//!
//! 行の種類:
//! - `r`: `PROPROW s` の (a) ([`super::proprow::split`]) で書き換える前の行。書き換えは「行 + 倍率 s × 等式」なので、
//!   書き換えた後の行 − s × 等式 で元の行に戻す。前処理の途中の列の番号は後で変わるので、書き換えた後の行と等式の中身
//!   (係数の値の並び (列の番号は見ない)・左辺・右辺) の鍵を書き留め ([`record_split`])、求解の問題で同じ鍵の行と等式
//!   (列を共有するもの) の組を探して作り直す。1 本の等式だけで書き換えた行、等式そのものが書き換わっていない組に限る。
//!   同じ中身の等式が多い問題 (Σx = 1 がたくさん) で取り違えないよう、等式の列のうち書き換えた後の行に無い列の数も書き留め、同じ数の組だけを使う。
//!   前処理がその後で行や等式の中身を変えたら見つからない (数を出す)。
//! - `c` (利用者の追加): 不等式の行と等式の組で、整数列の係数が一方の符号にそろう倍率の端 (それ以上動かすと符号が混ざる所) の組み合わせ。
//!   例: z ≥ Σc_j x_j と Σx_j = 1 から、倍率 −c_min の z − Σ(c_j − c_min)x_j ≥ c_min と −c_max の z + Σ(c_max − c_j)x_j ≥ c_max。
//!   行の整数列がすべて等式の列に含まれる組だけを使う (多くの等式にまたがる長い行を等式 1 本ずつと組み合わせない。turia の前処理の途中の
//!   問題で 1.8 億非零に膨らんだ)。行の長さが元の行を越える組み合わせ (フィルインの方が多い) は足さない。
//!
//! 渡す先:
//! - `t`: 木 (主と木のスレッドの [`super::solver`] の `solve_with` の始め) で、カットプールに伝播専用の行として入れる
//!   ([`super::solver::Solver::add_prop_row`])。プールの追い出しでは外さない。
//! - `l`: LCG の探索役 ([`super::lcg::Engine::new`]) の伝播の行に入れる (前処理の LCG・PRECHAIN の回・木の LCG のスレッドなど、
//!   探索役を作る所すべて)。試作 `LCGSHARE` の `p` の行と並べる。
//!
//! 正しさ: どの行も問題の行と等式の一次結合なので大域で正しい (鍵の取り違えがあっても正しさは崩れない)。数値は安全側に作る
//! ([`combine_mu`])。作った行は問題の中身の鍵ごとに 1 回だけ作って使い回す ([`rows_for`])。
use super::problem::MipProblem;
use crate::fixhash::HashMap;
use std::hash::{Hash, Hasher};
use std::sync::{Arc, OnceLock};

/// 伝播専用の行 (列の昇順の (列, 係数), 下限, 上限)
pub(crate) type PropRow = (Vec<(usize, f64)>, f64, f64);

pub(crate) fn has(c: char) -> bool {
    static V: OnceLock<Option<String>> = OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_PROPB").filter(|v| !v.is_empty() && *v != "0" && *v != "off").map(|v| v.to_string()))
        .as_ref()
        .is_some_and(|v| v.contains(c))
}

/// 行の中身の鍵 (係数の値を並べ替えたもの・左辺・右辺。列の番号は見ない)
fn row_key(row: &[(usize, f64)], lo: f64, up: f64) -> u64 {
    let mut v: Vec<u64> = row.iter().map(|&(_, a)| a.to_bits()).collect();
    v.sort_unstable();
    let mut h = std::collections::hash_map::DefaultHasher::new();
    v.hash(&mut h);
    lo.to_bits().hash(&mut h);
    up.to_bits().hash(&mut h);
    h.finish()
}

/// `r` の書き留め: (書き換えた後の行の鍵, 等式の鍵, 倍率 s, 等式の列のうち書き換えた後の行に無い列の数)
static REC: crate::solve_id::Slots<Vec<(u64, u64, f64, usize)>> = crate::solve_id::Slots::new(Vec::new);

/// [`super::proprow::split`] から: 書き換える前の行 (`pre`)・書き換えの手順 `ops` (行, 等式, 倍率)・書き換えた後の行 (`rows` など) を受け取り、
/// 1 本の等式だけで書き換え、等式そのものは書き換わっていない行の鍵を書き留める。(書き留めた数, 書き留めなかった数) を返す
pub(crate) fn record_split(pre: &[Vec<(usize, f64)>], ops: &[(usize, usize, f64)], rows: &[Vec<(usize, f64)>], lo: &[f64], up: &[f64]) -> (usize, usize) {
    let mut cnt: HashMap<usize, usize> = HashMap::default();
    for &(r, _, _) in ops {
        *cnt.entry(r).or_default() += 1;
    }
    let mut rec = REC.lock().unwrap_or_else(|e| e.into_inner());
    let (mut ok, mut skip) = (0usize, 0usize);
    for &(r, e, s) in ops {
        if cnt[&r] != 1 || cnt.contains_key(&e) || lo[e] != up[e] || pre[e] != rows[e] {
            skip += 1;
            continue;
        }
        let sr: crate::fixhash::HashSet<usize> = rows[r].iter().map(|x| x.0).collect();
        let d = rows[e].iter().filter(|&&(j, _)| !sr.contains(&j)).count();
        rec.push((row_key(&rows[r], lo[r], up[r]), row_key(&rows[e], lo[e], up[e]), s, d));
        ok += 1;
    }
    (ok, skip)
}

/// 行 `row` (`lo <= row x <= up`) + `mu` × 等式 `eq` (`eq x = rhs`) を安全側に作る。消えた小さい係数 (|v| ≤ 1e-9) は列の境界が
/// 有限のときだけ消してその寄与だけ範囲を広げ、最後に両側を 1e-9·(1 + |範囲|) 広げる。係数の大きさの比が 1e9 を越えれば `None`
#[allow(clippy::too_many_arguments)]
fn combine_mu(row: &[(usize, f64)], lo: f64, up: f64, eq: &[(usize, f64)], rhs: f64, mu: f64, col_lo: &[f64], col_up: &[f64]) -> Option<PropRow> {
    let mut v: HashMap<usize, f64> = row.iter().copied().collect();
    let mut t = 1e-12 * (mu * rhs).abs();
    for &(j, a) in eq {
        let x = v.get(&j).copied().unwrap_or(0.0) + mu * a;
        if x == 0.0 {
            v.remove(&j);
        } else if x.abs() <= 1e-9 {
            if !(col_lo[j].is_finite() && col_up[j].is_finite()) {
                v.insert(j, x);
                continue;
            }
            t += x.abs() * col_lo[j].abs().max(col_up[j].abs());
            v.remove(&j);
        } else {
            v.insert(j, x);
        }
    }
    if v.is_empty() {
        return None;
    }
    let (mn, mx) = v.values().fold((f64::INFINITY, 0.0f64), |(a, b), &x| (a.min(x.abs()), b.max(x.abs())));
    if mx > 1e9 * mn {
        return None;
    }
    let mut r: Vec<(usize, f64)> = v.into_iter().collect();
    r.sort_unstable_by_key(|x| x.0);
    let sl = |b: f64| t + 1e-9 * (1.0 + b.abs());
    let l = if lo.is_finite() { lo + mu * rhs - sl(lo + mu * rhs) } else { f64::NEG_INFINITY };
    let u = if up.is_finite() { up + mu * rhs + sl(up + mu * rhs) } else { f64::INFINITY };
    Some((r, l, u))
}

/// 作った行の数え
#[derive(Default, Clone, Copy, Debug)]
pub(crate) struct Stats {
    /// `r`: 書き留めの数、見つかって作った行
    pub rec: usize,
    pub r_rows: usize,
    /// `c`: 調べた (行, 等式) の組、作った行、長すぎて捨てた行
    pub pairs: usize,
    pub c_rows: usize,
    pub c_long: usize,
    pub nnz: usize,
    pub secs: f64,
}

/// 問題 `p` の伝播専用の行を作る ([`rows_for`] が鍵ごとに 1 回呼ぶ)
pub(crate) fn derive(p: &MipProblem) -> (Vec<PropRow>, Stats) {
    let t0 = std::time::Instant::now();
    let mut st = Stats::default();
    let mut out: Vec<PropRow> = Vec::new();
    let is_eq = |i: usize| p.row_lo[i] == p.row_up[i] && p.row_lo[i].is_finite();
    // 列 → 行 (p.cols が無い問題もあるので作る)
    let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); p.n];
    for (i, r) in p.rows.iter().enumerate() {
        for &(j, _) in r {
            col_rows[j].push(i);
        }
    }
    let mut mark = vec![usize::MAX; p.m];
    if has('r') {
        let rec = REC.lock().unwrap_or_else(|e| e.into_inner()).clone();
        st.rec = rec.len();
        if !rec.is_empty() {
            let mut by_key: HashMap<u64, Vec<usize>> = HashMap::default();
            for i in 0..p.m {
                by_key.entry(row_key(&p.rows[i], p.row_lo[i], p.row_up[i])).or_default().push(i);
            }
            let mut seen: crate::fixhash::HashSet<(usize, usize, u64)> = crate::fixhash::HashSet::default();
            for (k, &(kr, ke, s, d)) in rec.iter().enumerate() {
                let (Some(rs), Some(es)) = (by_key.get(&kr), by_key.get(&ke)) else { continue };
                for &e in es {
                    if !is_eq(e) {
                        continue;
                    }
                    for &(j, _) in &p.rows[e] {
                        for &i in &col_rows[j] {
                            mark[i] = k;
                        }
                    }
                    for &i in rs {
                        if i == e || mark[i] != k {
                            continue;
                        }
                        let si: crate::fixhash::HashSet<usize> = p.rows[i].iter().map(|x| x.0).collect();
                        let di = p.rows[e].iter().filter(|&&(j, _)| !si.contains(&j)).count();
                        if di != d || !seen.insert((i, e, (-s).to_bits())) {
                            continue;
                        }
                        if let Some(row) = combine_mu(&p.rows[i], p.row_lo[i], p.row_up[i], &p.rows[e], p.row_lo[e], -s, &p.col_lo, &p.col_up) {
                            st.nnz += row.0.len();
                            st.r_rows += 1;
                            out.push(row);
                        }
                    }
                }
            }
        }
    }
    if has('c') {
        let mut in_e = vec![false; p.n];
        let mut stamp = vec![usize::MAX; p.m];
        for e in 0..p.m {
            if !is_eq(e) || !p.rows[e].iter().any(|&(j, _)| p.is_int[j]) {
                continue;
            }
            for &(j, _) in &p.rows[e] {
                in_e[j] = true;
            }
            for &(j, _) in &p.rows[e] {
                if !p.is_int[j] {
                    continue;
                }
                for &r in &col_rows[j] {
                    if r == e || stamp[r] == e || is_eq(r) {
                        continue;
                    }
                    stamp[r] = e;
                    // 行の整数列がすべて等式の列に含まれる組だけ
                    if p.rows[r].iter().any(|&(k, _)| p.is_int[k] && !in_e[k]) {
                        continue;
                    }
                    st.pairs += 1;
                    let ra: HashMap<usize, f64> = p.rows[r].iter().filter(|&&(k, _)| in_e[k]).copied().collect();
                    // 側 0: 整数列の係数がすべて ≤ 0、側 1: すべて ≥ 0。倍率の区間 [l, u]
                    let mut mus: Vec<f64> = Vec::new();
                    for side in 0..2 {
                        let (mut l, mut u) = (f64::NEG_INFINITY, f64::INFINITY);
                        for &(k, ek) in &p.rows[e] {
                            if !p.is_int[k] || ek == 0.0 {
                                continue;
                            }
                            let t = -ra.get(&k).copied().unwrap_or(0.0) / ek;
                            // side 0: a + mu e <= 0
                            let upper = (side == 0) == (ek > 0.0);
                            if upper {
                                u = u.min(t);
                            } else {
                                l = l.max(t);
                            }
                        }
                        if l > u {
                            continue;
                        }
                        for mu in [l, u] {
                            if mu.is_finite() && mu != 0.0 && !mus.iter().any(|&x| x == mu) {
                                mus.push(mu);
                            }
                        }
                    }
                    for mu in mus {
                        let Some(row) = combine_mu(&p.rows[r], p.row_lo[r], p.row_up[r], &p.rows[e], p.row_lo[e], mu, &p.col_lo, &p.col_up) else { continue };
                        if row.0.len() > p.rows[r].len() {
                            st.c_long += 1;
                            continue;
                        }
                        // 丸めで符号が混ざったら捨てる
                        let ints = row.0.iter().filter(|&&(k, _)| p.is_int[k]);
                        let (sp, sn) = ints.fold((false, false), |(a, b), &(_, v)| (a || v > 0.0, b || v < 0.0));
                        if (sp && sn) || !(sp || sn) {
                            continue;
                        }
                        st.nnz += row.0.len();
                        st.c_rows += 1;
                        out.push(row);
                    }
                }
            }
            for &(j, _) in &p.rows[e] {
                in_e[j] = false;
            }
        }
    }
    st.secs = t0.elapsed().as_secs_f64();
    (out, st)
}

/// 問題の中身の鍵 (列・行の数、境界・整数・行の中身)
fn problem_key(p: &MipProblem) -> u64 {
    let mut h = std::collections::hash_map::DefaultHasher::new();
    (p.n, p.m, p.nnz).hash(&mut h);
    for i in 0..p.m {
        p.row_lo[i].to_bits().hash(&mut h);
        p.row_up[i].to_bits().hash(&mut h);
        for &(j, a) in &p.rows[i] {
            j.hash(&mut h);
            a.to_bits().hash(&mut h);
        }
    }
    p.is_int.hash(&mut h);
    h.finish()
}

static CACHE: crate::solve_id::Slots<Vec<(u64, Arc<Vec<PropRow>>)>> = crate::solve_id::Slots::new(Vec::new);

/// 問題 `p` の伝播専用の行 (中身の鍵ごとに 1 回作って使い回す。直近の 4 つを覚える)。`PROPB` が切なら空
pub(crate) fn rows_for(p: &MipProblem) -> Arc<Vec<PropRow>> {
    if !(has('r') || has('c')) || p.m == 0 {
        return Arc::new(Vec::new());
    }
    let k = problem_key(p);
    if let Some(v) = CACHE.lock().unwrap_or_else(|e| e.into_inner()).iter().find(|(kk, _)| *kk == k).map(|(_, v)| v.clone()) {
        return v;
    }
    let (rows, st) = derive(p);
    if env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!(
            "MIP: PROPB: problem {} cols {} rows: r {} rows (of {} records), c {} rows ({} pairs, {} longer than the row dropped), {} nonzeros ({:.3}s)",
            p.n, p.m, st.r_rows, st.rec, st.c_rows, st.pairs, st.c_long, st.nnz, st.secs
        );
    }
    let v = Arc::new(rows);
    let mut c = CACHE.lock().unwrap_or_else(|e| e.into_inner());
    if c.len() >= 4 {
        c.remove(0);
    }
    c.push((k, v.clone()));
    v
}

/// 前の求解の行と書き留めを捨てる。残っていれば真 ([`super::solvestate::begin`])
pub(crate) fn clear() -> bool {
    let a = !std::mem::take(&mut *CACHE.lock().unwrap_or_else(|e| e.into_inner())).is_empty();
    let b = !std::mem::take(&mut *REC.lock().unwrap_or_else(|e| e.into_inner())).is_empty();
    a || b
}

/// `sum a x <= rhs` の形の行 (上限があれば `a x <= up`、下限があれば `-a x <= -lo`)
pub(crate) fn le_rows(rows: &[PropRow]) -> Vec<(Vec<(usize, f64)>, f64)> {
    let mut out = Vec::new();
    for (c, l, u) in rows {
        if u.is_finite() {
            out.push((c.clone(), *u));
        }
        if l.is_finite() {
            out.push((c.iter().map(|&(j, v)| (j, -v)).collect(), -*l));
        }
    }
    out
}
