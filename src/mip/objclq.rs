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
    env_def!("ENOMOTO_MIP_OBJCLQ", "1").is_some() && !super::sumcut::lossless()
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
    let mut row_ok: crate::fixhash::HashMap<usize, bool> = crate::fixhash::HashMap::default();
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

/// `ENOMOTO_MIP_OBJCLQ` の値に文字 `c` が入っているか (試作、既定の `1` には入らない)。`g`: 分け方にクリーク表 (衝突グラフ、補変数の文字を含む) を使う。
/// `n`: ノードの目的の伝播 (`ENOMOTO_MIP_OBJ_PROP`) でも、局所の境界の下でクリークに分けた最小の活動量を使う。
/// どちらも入っていなければ (例 `1`) 上の [`deduce`] だけ (行のクリーク、根と再スタート)
pub(crate) fn has(c: char) -> bool {
    on() && env_def!("ENOMOTO_MIP_OBJCLQ", "1").is_some_and(|v| v.contains(c))
}

/// 大域で作って持つ、費用つきの 0-1 列の文字のクリークへの分け方 (`g`・`n`)。
/// 文字は `2j` が `x_j`、`2j + 1` が `1 − x_j`。列 j の文字は費用が負の向き (c_j < 0 なら x_j、c_j > 0 なら 1 − x_j。
/// c_j x_j = c_j + (−c_j)(1 − x_j) なので、文字の費用は w = −|c_j|)。クリークは高々 1 文字しか真にならない
#[derive(Default)]
pub(crate) struct Part {
    /// クリーク (文字の並び、費用の小さい順)
    pub cl: Vec<Vec<u32>>,
    /// 行から作ったクリークの行 (クリーク表から作ったものは `usize::MAX`)
    pub src: Vec<usize>,
    /// 列 → クリークの番号 (入らない列は `u32::MAX`)
    pub of: Vec<u32>,
    /// クリーク表から作ったクリークの数・行から作ったクリークの数・補変数の文字の数 (表示用)
    pub n_graph: usize,
    pub n_rows: usize,
    pub n_neg: usize,
}

/// 文字の費用 (負)
fn lit_w(p: &MipProblem, l: u32) -> f64 {
    -p.cost[(l / 2) as usize].abs()
}

/// 列 j の費用の向きの文字 (費用 0 なら `None`)
fn cost_lit(p: &MipProblem, j: usize) -> Option<u32> {
    let c = p.cost[j];
    (c != 0.0).then(|| if c < 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 })
}

/// 大域の境界 `lo`・`up` の下で分け方を作る。`g` があればクリーク表 `graph` で貪欲に分け (費用の小さい文字から、隣接する
/// 費用つきの文字を費用の小さい順に、すでに入れた文字すべてと隣接するものだけ足す)、残った費用が負の列を set packing の行で分ける
pub(crate) fn build_part(p: &MipProblem, lo: &[f64], up: &[f64], graph: Option<&super::clique::CliqueGraph>) -> Part {
    let n = p.n;
    let mut part = Part { of: vec![u32::MAX; n], ..Default::default() };
    let free_bin = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    if let Some(g) = graph.filter(|g| g.num_lits() == 2 * n) {
        let mut lits: Vec<u32> = (0..n).filter(|&j| free_bin(j)).filter_map(|j| cost_lit(p, j)).collect();
        lits.sort_by(|&a, &b| lit_w(p, a).total_cmp(&lit_w(p, b)).then(a.cmp(&b)));
        for &l in &lits {
            if part.of[(l / 2) as usize] != u32::MAX {
                continue;
            }
            let mut cand: Vec<u32> = g
                .neighbors_rows(l)
                .into_iter()
                .filter(|&v| {
                    let k = (v / 2) as usize;
                    k != (l / 2) as usize && part.of[k] == u32::MAX && free_bin(k) && cost_lit(p, k) == Some(v)
                })
                .collect();
            if cand.is_empty() {
                continue;
            }
            cand.sort_by(|&a, &b| lit_w(p, a).total_cmp(&lit_w(p, b)).then(a.cmp(&b)));
            let mut q = vec![l];
            for v in cand {
                if q.iter().all(|&x| g.adjacent_rows(x, v)) {
                    q.push(v);
                }
            }
            if q.len() >= 2 {
                let id = part.cl.len() as u32;
                for &x in &q {
                    part.of[(x / 2) as usize] = id;
                }
                part.n_neg += q.iter().filter(|&&x| x & 1 == 1).count();
                part.cl.push(q);
                part.src.push(usize::MAX);
                part.n_graph += 1;
            }
        }
    }
    // 残った費用が負の列を set packing の行で ([`deduce`] と同じ貪欲。長い行はクリーク表に入らないことがある)
    let mut neg: Vec<usize> = (0..n).filter(|&j| p.cost[j] < 0.0 && free_bin(j) && part.of[j] == u32::MAX).collect();
    neg.sort_by(|&a, &b| p.cost[a].total_cmp(&p.cost[b]).then(a.cmp(&b)));
    let mut row_ok: crate::fixhash::HashMap<usize, bool> = crate::fixhash::HashMap::default();
    let avail = |part: &Part, k: usize| part.of[k] == u32::MAX && p.cost[k] < 0.0 && free_bin(k);
    for &j in &neg {
        if part.of[j] != u32::MAX {
            continue;
        }
        let mut best: Option<(usize, usize)> = None;
        for &(i, _) in &p.cols[j] {
            let ok = *row_ok.entry(i).or_insert_with(|| clique_row(p, lo, up, i).is_some());
            if !ok {
                continue;
            }
            let cnt = p.rows[i].iter().filter(|&&(k, _)| avail(&part, k)).count();
            if cnt >= 2 && best.is_none_or(|(_, c)| cnt > c) {
                best = Some((i, cnt));
            }
        }
        if let Some((i, _)) = best {
            let mut q: Vec<u32> = p.rows[i].iter().map(|&(k, _)| k).filter(|&k| avail(&part, k)).map(|k| 2 * k as u32).collect();
            q.sort_by(|&a, &b| lit_w(p, a).total_cmp(&lit_w(p, b)).then(a.cmp(&b)));
            let id = part.cl.len() as u32;
            for &x in &q {
                part.of[(x / 2) as usize] = id;
            }
            part.cl.push(q);
            part.src.push(i);
            part.n_rows += 1;
        }
    }
    part
}

/// [`deduce_part`] の結果
#[derive(Default)]
pub(crate) struct DeduceL {
    /// 0 に固定する列・1 に固定する列
    pub fix0: Vec<usize>,
    pub fix1: Vec<usize>,
    /// 覆い (どれか 1 文字は真) のクリークの番号 (残る文字が 2 つ以上のもの)
    pub cover: Vec<usize>,
}

/// 分け方 `part` と境界 `lo`・`up` (局所でよい) の下で、打ち切り値 `u` (最小化形、定数項を除く) から固定と覆いを導く
/// ([`deduce`] の文字の形)。クリーク Q の寄与の最小は、Q の文字がすべて偽のときの値 (補変数の文字 1 − x_j が偽なら x_j = 1 で c_j)
/// に、真に固定された文字の費用の和 (なければ真にできる文字の最小の費用 m_Q、なければ 0) を足したもの。
/// `None` は打ち切り値より良い解がないこと
pub(crate) fn deduce_part(p: &MipProblem, part: &Part, lo: &[f64], up: &[f64], u: f64) -> Option<DeduceL> {
    let mut out = DeduceL::default();
    if !u.is_finite() || part.cl.is_empty() {
        return Some(out);
    }
    let mut m = 0.0;
    for j in 0..p.n {
        let c = p.cost[j];
        if c == 0.0 || part.of[j] != u32::MAX {
            continue;
        }
        let v = if c > 0.0 { c * lo[j] } else { c * up[j] };
        if !v.is_finite() {
            return Some(out);
        }
        m += v;
    }
    // 文字が真にできるか・偽にできるか
    let can = |l: u32| {
        let j = (l / 2) as usize;
        let (one, zero) = (up[j] > 0.5, lo[j] < 0.5);
        if l & 1 == 0 {
            (one, zero)
        } else {
            (zero, one)
        }
    };
    // クリークごとに (真に固定された文字があるか, m_Q)
    let mut qs: Vec<(bool, f64)> = Vec::with_capacity(part.cl.len());
    for q in &part.cl {
        let (mut base, mut tsum, mut nt, mut mq) = (0.0, 0.0, 0usize, 0.0f64);
        for &l in q {
            let j = (l / 2) as usize;
            if l & 1 == 1 {
                base += p.cost[j];
            }
            let (t, f) = can(l);
            if !f {
                tsum += lit_w(p, l);
                nt += 1;
            } else if t {
                mq = mq.min(lit_w(p, l));
            }
        }
        m += base + if nt > 0 { tsum } else { mq };
        qs.push((nt > 0, mq));
    }
    let tol = 1e-9 * (1.0 + u.abs());
    if m > u + tol {
        return None;
    }
    let s = u - m;
    let mut set_lit = |out: &mut DeduceL, l: u32, val: bool| {
        let j = (l / 2) as usize;
        if (l & 1 == 0) == val {
            out.fix1.push(j);
        } else {
            out.fix0.push(j);
        }
    };
    for (qi, q) in part.cl.iter().enumerate() {
        let (fixed_true, mq) = qs[qi];
        if fixed_true || mq >= 0.0 {
            continue;
        }
        let mut left: Vec<u32> = Vec::new();
        for &l in q {
            let (t, f) = can(l);
            if !(t && f) {
                continue;
            }
            if lit_w(p, l) - mq > s + tol {
                set_lit(&mut out, l, false);
            } else {
                left.push(l);
            }
        }
        if -mq > s + tol {
            // 覆い: Q のどれか 1 文字は真
            if left.len() == 1 {
                set_lit(&mut out, left[0], true);
            } else if !implied_cover(p, &left, lo, up) {
                out.cover.push(qi);
            }
            // 行から作ったクリーク: 行の Q 以外の自由な列は 0
            let i = part.src[qi];
            if i != usize::MAX {
                for &(k, _) in &p.rows[i] {
                    if lo[k] < up[k] && part.of[k] != qi as u32 {
                        out.fix0.push(k);
                    }
                }
            }
        }
    }
    out.fix0.sort_unstable();
    out.fix0.dedup();
    out.fix1.sort_unstable();
    out.fix1.dedup();
    Some(out)
}

/// 文字 `left` (どれか 1 つは真) の覆いが、すでにある行から出るか: `left` の最初の列を含む行で、係数が正で同じ a の
/// 自由な列がすべて `left` の (補変数でない) 文字の列で、固定された列を除いた左辺の下限が a 以上のもの。
/// 再スタートで等式にして渡した覆いを、次の求解で覆いと数え直さない (数え直すと再スタートが毎回起きる。pigeon で 4 回)
fn implied_cover(p: &MipProblem, left: &[u32], lo: &[f64], up: &[f64]) -> bool {
    if left.iter().any(|&l| l & 1 == 1) {
        return false;
    }
    let j0 = (left[0] / 2) as usize;
    'row: for &(i, a) in &p.cols[j0] {
        if a <= 0.0 || !p.row_lo[i].is_finite() {
            continue;
        }
        let mut rest = p.row_lo[i];
        let mut nfree = 0usize;
        for &(k, b) in &p.rows[i] {
            if lo[k] == up[k] {
                rest -= b * lo[k];
                continue;
            }
            if (b - a).abs() > 1e-12 * a || !left.contains(&(2 * k as u32)) {
                continue 'row;
            }
            nfree += 1;
        }
        if nfree > 0 && rest >= a - 1e-9 * (1.0 + a) {
            return true;
        }
    }
    false
}

/// ノードの伝播の回数・刈ったノード・固定した列の数 (全スレッドの合計、表示用)
pub(crate) static NODE_STATS: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];
