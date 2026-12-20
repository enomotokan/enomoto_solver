//! `ENOMOTO_MIP_OBJCLQ` (2026-12-20 に既定にした (利用者の承認)、analysis/slow_coll_20261219/pigeon.md 5 節。`0`・`off` で前の形。pigeon.md 4 節の案 B2): クリークを使う目的の伝播。
//!
//! 打ち切り値 u (最小化形、定数項を除く、`c x <= u`) の下で、目的の行の最小の活動量を、費用が負の 0-1 列をクリーク
//! (set packing の形の行: 自由な列のどの 2 本も同時に 1 にできない行) に分けて数える。クリーク Q は高々 1 本しか 1 にならないので、
//! Q の寄与の最小は Q の最小の費用 m_Q 1 つ分 (列ごとに数える今の伝播は Σ_{j∈Q} c_j と数え、緩い)。HiGHS の ObjectivePropagation と
//! 同じ考え方。
//!
//! 最小の活動量 M、余裕 s = u − M から次を導く ([`deduce`]):
//! - M > u: 打ち切り値より良い解はない。
//! - Q の列 j で c_j − m_Q > s: x_j = 1 にすると打ち切りを越えるので x_j = 0。
//! - −m_Q > s: Q を全部 0 にすると打ち切りを越えるので、Q のどれか 1 本は 1 (「覆い」)。行は高々 1 本なので、行の Q 以外の自由な列は 0。
//!   Q に残る列が 1 本なら、それを 1 に固定する。
//!
//! pigeon-10・13 は前処理の列シングルトンの代入 (`ENOMOTO_MIP_INTSING`) が箱を積む列 C_i = δ_i0 + δ_i1 + δ_i2 を消して費用を δ に移す。
//! 列ごとの伝播は暫定解 −9000 の打ち切りから何も導けないが、δ_i の 3 本は行 `δ_i0 + δ_i1 + δ_i2 <= 1` のクリークなので、
//! ここでは 10 個の覆い (C_i = 1 に当たる) が出る。
//!
//! 使い方 (2 か所):
//! - 根の目的の伝播 (`Solver::global_obj_prop_ex`): 固定を入れ、覆いの数を [`note_cover`] で残す。根の再スタートの判定
//!   (`restart check`) は覆いの数を新たな固定の数に足す (覆い 1 個は消された列 C_i の固定 1 本に当たる)。
//! - 再スタートの後の求解の始め (`solve_problem_inner`): 打ち切り値で [`tighten`] をかけ、覆いの行を「1 本以上」(係数がそろう
//!   行は下限を上げて等式) に締め、固定を入れてから前処理に渡す。
use super::problem::MipProblem;

/// `ENOMOTO_MIP_OBJCLQ` が入っているか。2026-12-20 に既定にした (利用者の承認)、analysis/slow_coll_20261219/pigeon.md 5 節。`0`・`off` で切 (前の形)
pub(crate) fn on() -> bool {
    env_def!("ENOMOTO_MIP_OBJCLQ", "1").is_some()
}

thread_local! {
    /// 根の目的の伝播で見つけた覆いの数 (まだ行に締めていないもの)。再スタートの判定で読む
    static COVER: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

/// 根の目的の伝播で見つけた覆いの数を残す (同じ求解で何度呼ばれても多い方)
pub(crate) fn note_cover(k: usize) {
    COVER.with(|c| c.set(c.get().max(k)));
}

/// 残した覆いの数
pub(crate) fn cover() -> usize {
    COVER.with(|c| c.get())
}

/// 求解の始めに覆いの数を消す
pub(crate) fn reset() {
    COVER.with(|c| c.set(0));
}

/// [`deduce`] の結果
#[derive(Default)]
pub(crate) struct Deduce {
    /// 0 に固定する列
    pub fix0: Vec<usize>,
    /// 1 に固定する列
    pub fix1: Vec<usize>,
    /// 覆いの行 (どれか 1 本は 1、まだ行の下限がそれを言っていないもの)
    pub cover: Vec<usize>,
    /// クリークに分けた費用つきの列の数・クリークの数 (表示用)
    pub ncol: usize,
    pub nclq: usize,
}

fn is_bin(p: &MipProblem, lo: &[f64], up: &[f64], j: usize) -> bool {
    p.is_int[j] && lo[j] >= -1e-9 && up[j] <= 1.0 + 1e-9
}

/// 行 i が (境界 lo・up の下で) クリークの行なら、(自由な列のどれか 1 本を 1 にしたときに下限側を満たすのに要る値, 自由な列の係数がそろうか)
/// を返す。クリークの行: 上限が有限、列はすべて 0-1 で係数 > 0、固定された列の活動量 F の下で、自由な列は 1 本なら 1 にできて
/// (a_k <= up − F)、どの 2 本も同時には 1 にできない (小さい方から 2 本の和 > up − F)
fn clique_row(p: &MipProblem, lo: &[f64], up: &[f64], i: usize) -> Option<(f64, f64, bool)> {
    let ru = p.row_up[i];
    if !ru.is_finite() {
        return None;
    }
    let mut f = 0.0;
    let (mut a1, mut a2) = (f64::INFINITY, f64::INFINITY);
    let mut amax: f64 = 0.0;
    let mut nfree = 0usize;
    for &(k, a) in &p.rows[i] {
        if a <= 0.0 || !is_bin(p, lo, up, k) {
            return None;
        }
        if lo[k] == up[k] {
            f += a * lo[k];
            continue;
        }
        nfree += 1;
        amax = amax.max(a);
        if a < a1 {
            a2 = a1;
            a1 = a;
        } else if a < a2 {
            a2 = a;
        }
    }
    let r = ru - f;
    let tol = 1e-9 * (1.0 + ru.abs());
    if nfree < 2 || amax > r + tol || a1 + a2 <= r + tol {
        return None;
    }
    // 返す値: 固定の活動量 F、自由な列の最小の係数、自由な列の係数がそろうか
    Some((f, a1, (amax - a1).abs() <= 1e-12 * (1.0 + amax)))
}

/// 打ち切り値 `u` (最小化形、定数項を除く) と列の境界 `lo`・`up` から、クリークを使う目的の伝播で固定と覆いを導く。
/// `None` は打ち切り値より良い解がないこと
pub(crate) fn deduce(p: &MipProblem, lo: &[f64], up: &[f64], u: f64) -> Option<Deduce> {
    let mut out = Deduce::default();
    if !u.is_finite() {
        return Some(out);
    }
    let n = p.n;
    // 費用が負の自由な 0-1 列を、費用の小さい順に
    let mut neg: Vec<usize> = (0..n).filter(|&j| p.cost[j] < 0.0 && lo[j] < up[j] && is_bin(p, lo, up, j)).collect();
    if neg.len() < 2 {
        return Some(out);
    }
    neg.sort_by(|&a, &b| p.cost[a].total_cmp(&p.cost[b]).then(a.cmp(&b)));
    let mut part = vec![usize::MAX; n]; // 列 → クリークの番号
    let mut cliques: Vec<(usize, Vec<usize>)> = Vec::new(); // (行, 列)
    let mut row_ok: std::collections::HashMap<usize, bool> = std::collections::HashMap::new();
    for &j in &neg {
        if part[j] != usize::MAX {
            continue;
        }
        // j を含むクリークの行のうち、まだ割り当てていない費用が負の自由な列の多い行
        let mut best: Option<(usize, usize)> = None;
        for &(i, _) in &p.cols[j] {
            let ok = *row_ok.entry(i).or_insert_with(|| clique_row(p, lo, up, i).is_some());
            if !ok {
                continue;
            }
            let cnt = p.rows[i].iter().filter(|&&(k, _)| part[k] == usize::MAX && p.cost[k] < 0.0 && lo[k] < up[k]).count();
            if cnt >= 2 && best.is_none_or(|(_, c)| cnt > c) {
                best = Some((i, cnt));
            }
        }
        if let Some((i, _)) = best {
            let q: Vec<usize> = p.rows[i].iter().map(|&(k, _)| k).filter(|&k| part[k] == usize::MAX && p.cost[k] < 0.0 && lo[k] < up[k]).collect();
            for &k in &q {
                part[k] = cliques.len();
            }
            cliques.push((i, q));
        }
    }
    if cliques.is_empty() {
        return Some(out);
    }
    // 最小の活動量: クリークは最小の費用 1 つ分、ほかは列ごと
    let mut m = 0.0;
    for j in 0..n {
        let c = p.cost[j];
        if c == 0.0 || part[j] != usize::MAX {
            continue;
        }
        let v = if c > 0.0 { c * lo[j] } else { c * up[j] };
        if !v.is_finite() {
            return Some(out);
        }
        m += v;
    }
    let mins: Vec<f64> = cliques.iter().map(|(_, q)| q.iter().map(|&k| p.cost[k]).fold(f64::INFINITY, f64::min)).collect();
    m += mins.iter().sum::<f64>();
    let tol = 1e-9 * (1.0 + u.abs());
    if m > u + tol {
        return None;
    }
    let s = u - m;
    out.nclq = cliques.len();
    out.ncol = cliques.iter().map(|(_, q)| q.len()).sum();
    for (ci, (i, q)) in cliques.iter().enumerate() {
        let mq = mins[ci];
        let mut left: Vec<usize> = Vec::new();
        for &k in q {
            if p.cost[k] - mq > s + tol {
                out.fix0.push(k);
            } else {
                left.push(k);
            }
        }
        if -mq > s + tol {
            // 覆い: Q のどれか 1 本は 1。行の Q 以外の自由な列は 0
            for &(k, _) in &p.rows[*i] {
                if lo[k] < up[k] && part[k] != ci {
                    out.fix0.push(k);
                }
            }
            if left.len() == 1 {
                out.fix1.push(left[0]);
            } else {
                // 行の下限がもう「1 本以上」を言っていれば数えない (再スタートの後に同じ覆いを数え直さない)
                if let Some((f, a1, _)) = clique_row(p, lo, up, *i) {
                    if p.row_lo[*i] < f + a1 - 1e-9 * (1.0 + a1) {
                        out.cover.push(*i);
                    }
                }
            }
        }
    }
    out.fix0.sort_unstable();
    out.fix0.dedup();
    Some(out)
}

/// 再スタートの後の求解の始め: 打ち切り値 `cutoff` (最小化形、定数項込み) で [`deduce`] をかけ、固定を入れ、覆いの行の下限を
/// 上げた問題を返す (係数がそろう行は「F + a」= どれか 1 本、そろわない行は締めない)。何も変わらなければ `None`
pub(crate) fn tighten(p: &MipProblem, cutoff: f64, verbose: bool) -> Option<MipProblem> {
    let u = cutoff - p.offset;
    if !u.is_finite() {
        return None;
    }
    let Some(d) = deduce(p, &p.col_lo, &p.col_up, u) else {
        // 打ち切り値より良い解がない: 締めずに渡す (求解が閉じる)
        if verbose {
            eprintln!("MIP: OBJCLQ: no solution better than the cutoff {cutoff:.10e} by the clique objective propagation (restart)");
        }
        return None;
    };
    if d.fix0.is_empty() && d.fix1.is_empty() && d.cover.is_empty() {
        return None;
    }
    let mut q = p.clone();
    let mut rows_tight = 0usize;
    for &i in &d.cover {
        if let Some((f, a1, same)) = clique_row(p, &p.col_lo, &p.col_up, i) {
            if same {
                q.row_lo[i] = q.row_lo[i].max(f + a1);
                rows_tight += 1;
            }
        }
    }
    for &j in &d.fix0 {
        q.col_up[j] = q.col_lo[j];
    }
    for &j in &d.fix1 {
        q.col_lo[j] = q.col_up[j];
    }
    if verbose {
        eprintln!(
            "MIP: OBJCLQ: restart: cutoff {cutoff:.10e}, {} cliques ({} costed columns), fixed {} to 0 and {} to 1, {} covering rows ({} tightened to at least one)",
            d.nclq,
            d.ncol,
            d.fix0.len(),
            d.fix1.len(),
            d.cover.len(),
            rows_tight
        );
    }
    Some(q)
}
