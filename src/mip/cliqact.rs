//! 診断 `ENOMOTO_MIP_DIAG_CLIQACT` (既定は切、解き方は変えない。analysis/slow_coll_20261219/cliqact.md、HEAD5 2026-12-23):
//! 行の伝播と被約費用の固定でクリークを使うと、今の数え方 (列ごと) では出ないものがどれだけ出るかを数える。
//!
//! - 行 (`r`): 行の片側 (`>= lo` なら最大の活動量、`<= up` なら符号を変えて同じ形) を、自由な 0-1 列の文字 (係数が正になる向き。負の係数は
//!   補数の文字 1 − x で表す) に直し、文字をクリーク (CLQTAB の表) で分ける。クリークの中で 1 になれるのは高々 1 つなので、その寄与は
//!   係数の最大 1 つ分。分けた活動量で、今の活動量では出ない「実行不能」「0-1 列の固定」「ほかの列の境界の締め」を数える。
//! - 被約費用 (`c`): 非基底の 0-1 列 x_j を境界から動かすと、x_j の文字と衝突する文字は反対の値に押し出される。押し出される列が
//!   反対側の境界で非基底なら、その被約費用の分だけ下界が上がる (z(x) >= z + Σ d_k (x_k − 境界_k) は線形)。押し出しの分を足して初めて
//!   打ち切りを越える列を数える。
//!
//! 数えるのは、外側の求解 (サブ MIP・写しでない) の根の被約費用の固定の時と、木のノードの被約費用の固定の時 (`ENOMOTO_T_MIP_DIAG_CLIQACT_EVERY`
//! (既定 50) 回ごとの標本、最大 `ENOMOTO_T_MIP_DIAG_CLIQACT_MAX` (既定 400) 回)。クリークの表は数え専用に作る (求解の表は使わない・作らない)。
//! 根で新しく出た 0-1 の固定は (列, 値) で重ねずに覚え、求解の終わりに大域の境界と突き合わせる ([`end`]、`CLIQACT end` の行)。
//! 行は `ENOMOTO_T_MIP_DIAG_CLIQACT_ROWLEN` (既定 5000) より長い 0-1 の文字の並びは飛ばして数を出す。
use super::clique::CliqueGraph;
use super::problem::MipProblem;
use std::sync::Arc;

/// 診断が入っているか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_CLIQACT").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_MIP_CLIQACT_APPLY` (既定は切、HEAD5 2026-12-23 の上限の得の見積もり): 木のノードごとに、この遅い数え方のまま見つけた
/// 0-1 の固定・ほかの列の締め・被約費用の押し出しの固定をノードの定義域に入れる (秒でなくノード数を既定と比べる用)
pub(crate) fn apply_on() -> bool {
    env_str!("ENOMOTO_MIP_CLIQACT_APPLY").is_some_and(|v| v != "0")
}

/// [`apply_on`]: 集め始める
pub(crate) fn collect_begin() {
    OUT.with(|o| *o.borrow_mut() = Some(Vec::new()));
}

/// [`apply_on`]: 集めたものを受け取って止める
pub(crate) fn collect_take() -> Vec<(usize, bool, f64)> {
    OUT.with(|o| o.borrow_mut().take().unwrap_or_default())
}

fn emit(j: usize, upper: bool, v: f64) {
    OUT.with(|o| {
        if let Some(v0) = o.borrow_mut().as_mut() {
            v0.push((j, upper, v));
        }
    });
}

/// 数えの合計 (根と木で別に持つ)
#[derive(Default, Clone, Copy)]
pub(crate) struct Counts {
    pub calls: u64,
    /// 見た行の側の数
    pub sides: u64,
    /// クリークで分けて活動量が変わった側の数
    pub tighter: u64,
    /// クリークで初めて実行不能が分かった側の数 (呼び出しのうちでなく、側の数)
    pub infeas: u64,
    /// クリークで初めて出る 0-1 列の固定
    pub fix01: u64,
    /// クリークで初めて出る、ほかの列 (連続・一般整数) の境界の締め
    pub tighten: u64,
    /// 長くて飛ばした側
    pub skipped: u64,
    /// 今の数え方の手間 (見た行の非零の数)
    pub work_std: u64,
    /// クリークで分ける手間 (表の問い合わせの数 + 非零の数)
    pub work_clq: u64,
    /// 被約費用: 見た非基底の自由な 0-1 列
    pub rc_cand: u64,
    /// 今の固定で固定できる列
    pub rc_std: u64,
    /// 押し出しの分を足して初めて固定できる列
    pub rc_new: u64,
    /// 被約費用の押し出しの手間 (隣接の文字の数)
    pub rc_work: u64,
    /// 隣接が多すぎて飛ばした列
    pub rc_skipped: u64,
}

thread_local! {
    static GRAPH: std::cell::RefCell<Option<Arc<CliqueGraph>>> = const { std::cell::RefCell::new(None) };
    static ACC: std::cell::RefCell<[Counts; 2]> = const { std::cell::RefCell::new([Counts { calls: 0, sides: 0, tighter: 0, infeas: 0, fix01: 0, tighten: 0, skipped: 0, work_std: 0, work_clq: 0, rc_cand: 0, rc_std: 0, rc_new: 0, rc_work: 0, rc_skipped: 0 }; 2]) };
    static SEEN: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 試作 `ENOMOTO_MIP_CLIQACT_APPLY` ([`apply_on`]): 見つけた (列, 上限か, 値) を集める置き場 (`Some` の間だけ集める)
    static OUT: std::cell::RefCell<Option<Vec<(usize, bool, f64)>>> = const { std::cell::RefCell::new(None) };
    /// 根で新しく出た 0-1 列の固定 (列, 値, 出どころ 0 = 行・1 = 被約費用)。この求解の間だけ持つ
    static ROOT_FIX: std::cell::RefCell<std::collections::BTreeMap<(usize, u8), u8>> = const { std::cell::RefCell::new(std::collections::BTreeMap::new()) };
}

/// 求解の始め: 数え専用の表と根の固定の記録を捨てる (再スタートの後は列の並びが違う)
pub(crate) fn begin() {
    GRAPH.with(|g| *g.borrow_mut() = None);
    ROOT_FIX.with(|r| r.borrow_mut().clear());
}

/// 求解の終わり: 根で新しく出た固定 (重ねずに数える) を、終わりの大域の境界と突き合わせる。
/// 「後で同じ値に固定」なら得は早く分かる分だけ、「最後まで自由」なら既存の処理では出ない固定
pub(crate) fn end(glo: &[f64], gup: &[f64], restarts: u32, inc: Option<&[f64]>) {
    ROOT_FIX.with(|r| {
        let r = r.borrow();
        if r.is_empty() {
            return;
        }
        let mut st = [[0u64; 3]; 2];
        // 行からの固定はどの実行可能解も満たすはず (破る暫定解があれば数え方の誤り)。被約費用の固定は打ち切り値より良い解だけに効く
        let mut bad = [0u64; 2];
        for (&(j, v), &src) in r.iter() {
            let v = v as f64;
            if inc.is_some_and(|x| (x[j] - v).abs() > 0.5) {
                bad[src as usize] += 1;
            }
            let k = if glo[j] == gup[j] && glo[j] == v { 0 } else if glo[j] == gup[j] { 1 } else { 2 };
            st[src as usize][k] += 1;
        }
        eprintln!(
            "CLIQACT end: restarts {restarts} root new 0-1 fixings distinct: rows {} (later fixed same {}, opposite {}, still free {}), reduced cost {} (same {}, opposite {}, free {}); differ from the final incumbent: rows {}, reduced cost {}",
            st[0].iter().sum::<u64>(), st[0][0], st[0][1], st[0][2], st[1].iter().sum::<u64>(), st[1][0], st[1][1], st[1][2], bad[0], bad[1]
        );
    });
}

fn note_root_fix(j: usize, v: u8, src: u8) {
    ROOT_FIX.with(|r| {
        r.borrow_mut().entry((j, v)).or_insert(src);
    });
}

/// 木のノードの標本にするか (呼ばれるたびに数え、`EVERY` 回ごとに真、最大 `MAX` 回)
pub(crate) fn sample_node() -> bool {
    let every = tunable!("ENOMOTO_T_MIP_DIAG_CLIQACT_EVERY", 50u64, u64).max(1);
    let max = tunable!("ENOMOTO_T_MIP_DIAG_CLIQACT_MAX", 400u64, u64);
    let k = SEEN.with(|s| {
        let k = s.get();
        s.set(k + 1);
        k
    });
    k % every == 0 && k / every < max
}

/// 数え専用のクリークの表 (最初の呼び出しで、そのときの大域の境界で作る)
fn graph(p: &MipProblem, glo: &[f64], gup: &[f64]) -> Arc<CliqueGraph> {
    GRAPH.with(|g| {
        g.borrow_mut()
            .get_or_insert_with(|| {
                let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && glo[j] >= 0.0 && gup[j] <= 1.0).collect();
                Arc::new(CliqueGraph::build_with(p.n, &p.rows, &p.row_lo, &p.row_up, &binary, glo, gup, &p.conflict_edges))
            })
            .clone()
    })
}

fn is_bin(p: &MipProblem, lo: &[f64], up: &[f64], j: usize) -> bool {
    p.is_int[j] && lo[j] >= 0.0 && up[j] <= 1.0
}

/// 文字の並び (係数の大きい順) をクリークに分ける。返すのは文字ごとの組の番号と、組ごとの (係数の最大, 2 番目)。`q` に問い合わせの数を足す
fn partition(g: &CliqueGraph, lits: &[(u32, f64)], q: &mut u64) -> (Vec<usize>, Vec<(f64, f64)>) {
    // 組ごとに、全員が入っているクリークの表の番号 (なければ空) と、表に頼らない小さい組の文字
    let mut groups: Vec<(Vec<u32>, Vec<u32>)> = Vec::new();
    let mut best: Vec<(f64, f64)> = Vec::new();
    let mut of = vec![0usize; lits.len()];
    for (i, &(u, c)) in lits.iter().enumerate() {
        let lc = g.lit_cliques(u);
        let mut put = None;
        for (k, (common, mem)) in groups.iter_mut().enumerate() {
            *q += 1;
            // 全員が入っているクリークに u も入っていれば同じ組
            if !common.is_empty() && !lc.is_empty() {
                let keep: Vec<u32> = common.iter().copied().filter(|r| lc.binary_search(r).is_ok()).collect();
                *q += common.len() as u64;
                if !keep.is_empty() {
                    *common = keep;
                    mem.push(u);
                    put = Some(k);
                    break;
                }
            }
            // 小さい組は 2 文字ずつ確かめる
            if mem.len() <= 64 {
                *q += mem.len() as u64;
                if mem.iter().all(|&v| g.adjacent(u, v)) {
                    common.retain(|r| lc.binary_search(r).is_ok());
                    mem.push(u);
                    put = Some(k);
                    break;
                }
            }
        }
        let k = match put {
            Some(k) => k,
            None => {
                groups.push((lc.to_vec(), vec![u]));
                best.push((0.0, 0.0));
                groups.len() - 1
            }
        };
        of[i] = k;
        let b = &mut best[k];
        if c > b.0 {
            b.1 = b.0;
            b.0 = c;
        } else if c > b.1 {
            b.1 = c;
        }
    }
    (of, best)
}

/// 行 `i` の 1 つの側 (`sign` = 1 なら `a x >= rhs`、-1 なら `-a x >= -rhs`) を数える
#[allow(clippy::too_many_arguments)]
fn side(p: &MipProblem, g: &CliqueGraph, lo: &[f64], up: &[f64], i: usize, sign: f64, rhs: f64, c: &mut Counts, root: bool) {
    let row = &p.rows[i];
    let maxlen = tunable!("ENOMOTO_T_MIP_DIAG_CLIQACT_ROWLEN", 5000usize, usize);
    // 最大の活動量: 自由な 0-1 列は文字 (係数 >= 0) に直す。ほかの列は境界の端
    let mut cst = 0.0f64;
    let mut lits: Vec<(u32, f64)> = Vec::new();
    let mut other = 0.0f64;
    for &(j, a0) in row {
        let a = sign * a0;
        if lo[j] == up[j] {
            cst += a * lo[j];
        } else if is_bin(p, lo, up, j) {
            if a > 0.0 {
                lits.push((2 * j as u32, a));
            } else if a < 0.0 {
                cst += a;
                lits.push((2 * j as u32 + 1, -a));
            }
        } else {
            let v = if a > 0.0 { a * up[j] } else { a * lo[j] };
            if !v.is_finite() {
                return;
            }
            other += v;
        }
    }
    c.sides += 1;
    c.work_std += row.len() as u64;
    if lits.len() < 2 {
        return;
    }
    if lits.len() > maxlen {
        c.skipped += 1;
        return;
    }
    lits.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
    let std_sum: f64 = lits.iter().map(|l| l.1).sum();
    let mut q = 0u64;
    let (of, best) = partition(g, &lits, &mut q);
    c.work_clq += q + row.len() as u64;
    let clq_sum: f64 = best.iter().map(|b| b.0).sum();
    let m_std = cst + other + std_sum;
    let m_clq = cst + other + clq_sum;
    let tol = 1e-6 * (1.0 + rhs.abs());
    if m_clq < m_std - tol {
        c.tighter += 1;
    } else {
        return;
    }
    if m_clq < rhs - tol {
        if m_std >= rhs - tol {
            c.infeas += 1;
        }
        return;
    }
    // 0-1 の文字 u (係数 a) を 0 にすると、最大は組の最大が 2 番目 (u が最大なら) に下がる分だけ減る
    for (k, &(u, a)) in lits.iter().enumerate() {
        let b = best[of[k]];
        let drop = if a >= b.0 { b.0 - b.1 } else { 0.0 };
        let clq_fix = m_clq - drop < rhs - tol;
        let std_fix = m_std - a < rhs - tol;
        if clq_fix && !std_fix {
            c.fix01 += 1;
            // 文字 u は 1 でなければならない: u = x_j なら x_j = 1、u = 1 − x_j なら x_j = 0
            if u % 2 == 0 {
                emit((u / 2) as usize, false, 1.0);
            } else {
                emit((u / 2) as usize, true, 0.0);
            }
            if root {
                note_root_fix((u / 2) as usize, (u % 2 == 0) as u8, 0);
            }
        }
    }
    // ほかの列 x_j (係数 a): a x_j >= rhs - (最大 - a の端)
    for &(j, a0) in row {
        let a = sign * a0;
        if lo[j] == up[j] || is_bin(p, lo, up, j) || a == 0.0 {
            continue;
        }
        let end = if a > 0.0 { a * up[j] } else { a * lo[j] };
        let nb = |m: f64| (rhs - (m - end)) / a;
        let (vc, vs) = (nb(m_clq), nb(m_std));
        let gain = if a > 0.0 {
            let t = 1e-6 * (1.0 + lo[j].abs());
            vc > lo[j] + t && vs <= lo[j] + t
        } else {
            let t = 1e-6 * (1.0 + up[j].abs());
            vc < up[j] - t && vs >= up[j] - t
        };
        if gain {
            c.tighten += 1;
            let v = if p.is_int[j] { if a > 0.0 { (vc - 1e-6).ceil() } else { (vc + 1e-6).floor() } } else { vc };
            emit(j, a < 0.0, v);
        }
    }
}

/// 今の境界 (`lo`・`up`) で全部の行を数え、`acc` (0 = 根、1 = 木) に足す
pub(crate) fn count_rows(p: &MipProblem, glo: &[f64], gup: &[f64], lo: &[f64], up: &[f64], acc: usize) {
    let g = graph(p, glo, gup);
    let mut c = Counts::default();
    for i in 0..p.m {
        if p.row_lo[i].is_finite() {
            side(p, &g, lo, up, i, 1.0, p.row_lo[i], &mut c, acc == 0);
        }
        if p.row_up[i].is_finite() {
            side(p, &g, lo, up, i, -1.0, -p.row_up[i], &mut c, acc == 0);
        }
    }
    ACC.with(|a| {
        let a = &mut a.borrow_mut()[acc];
        a.calls += 1;
        a.sides += c.sides;
        a.tighter += c.tighter;
        a.infeas += c.infeas;
        a.fix01 += c.fix01;
        a.tighten += c.tighten;
        a.skipped += c.skipped;
        a.work_std += c.work_std;
        a.work_clq += c.work_clq;
    });
}

/// 被約費用: `nb[j]` = 非基底なら Some((下限にいるか, d_j))。`gap` = 打ち切り値 − LP の値
pub(crate) fn count_rc(p: &MipProblem, glo: &[f64], gup: &[f64], lo: &[f64], up: &[f64], nb: &dyn Fn(usize) -> Option<(bool, f64)>, gap: f64, acc: usize) {
    if !(gap.is_finite() && gap >= 0.0) {
        return;
    }
    let g = graph(p, glo, gup);
    let (mut cand, mut sf, mut nf, mut w, mut sk) = (0u64, 0u64, 0u64, 0u64, 0u64);
    for j in 0..p.n {
        if lo[j] == up[j] || !is_bin(p, lo, up, j) {
            continue;
        }
        let Some((at_lower, d)) = nb(j) else { continue };
        // 動かす向きの被約費用 (正なら下界が上がる)
        let dj = if at_lower { d } else { -d };
        if dj <= 1e-7 {
            continue;
        }
        cand += 1;
        if dj > gap {
            sf += 1;
            continue;
        }
        // x_j を動かした後に成り立つ文字: 下限 (0) から 1 へなら x_j、上限から 0 へなら 1 − x_j
        let u = 2 * j as u32 + if at_lower { 0 } else { 1 };
        // 隣接の見積もりが `ENOMOTO_T_MIP_DIAG_CLIQACT_RCDEG` (既定 20000) を越える列は飛ばす (nw04 は長い集合分割の行で 3.6e9 文字をたどって時間切れになった)
        if g.degree_rows(u) > tunable!("ENOMOTO_T_MIP_DIAG_CLIQACT_RCDEG", 20000usize, usize) {
            sk += 1;
            continue;
        }
        let nbrs = g.neighbors_rows(u);
        w += nbrs.len() as u64;
        let mut push = 0.0;
        let mut seen_col = usize::MAX;
        for &v in &nbrs {
            let k = (v / 2) as usize;
            if k == seen_col || lo[k] == up[k] {
                continue;
            }
            seen_col = k;
            // v が成り立たない値へ押し出される: v = x_k なら x_k = 0、v = 1 − x_k なら x_k = 1
            if let Some((kl, dk)) = nb(k) {
                if v % 2 == 0 && !kl && dk < 0.0 {
                    push += -dk;
                } else if v % 2 == 1 && kl && dk > 0.0 {
                    push += dk;
                }
            }
        }
        if dj + push > gap * (1.0 + 1e-9) + 1e-9 {
            nf += 1;
            emit(j, at_lower, if at_lower { 0.0 } else { 1.0 });
            // 動かせないので今の境界に固定: 下限にいれば 0、上限にいれば 1
            if acc == 0 {
                note_root_fix(j, (!at_lower) as u8, 1);
            }
        }
    }
    ACC.with(|a| {
        let a = &mut a.borrow_mut()[acc];
        a.rc_cand += cand;
        a.rc_std += sf;
        a.rc_new += nf;
        a.rc_work += w;
        a.rc_skipped += sk;
    });
}

/// 合計を `CLIQACT` の行で出す (呼ばれるたびに、それまでの合計)
pub(crate) fn report(tag: &str) {
    ACC.with(|a| {
        let a = a.borrow();
        for (k, c) in a.iter().enumerate() {
            if c.calls == 0 && c.rc_cand == 0 {
                continue;
            }
            eprintln!(
                "CLIQACT {tag} {}: calls {} sides {} tighter {} infeas {} fix01 {} tighten {} skipped {} work_std {} work_clq {} ratio {:.2} | rc cand {} std {} new {} work {} skipped {}",
                if k == 0 { "root" } else { "tree" },
                c.calls,
                c.sides,
                c.tighter,
                c.infeas,
                c.fix01,
                c.tighten,
                c.skipped,
                c.work_std,
                c.work_clq,
                c.work_clq as f64 / c.work_std.max(1) as f64,
                c.rc_cand,
                c.rc_std,
                c.rc_new,
                c.rc_work,
                c.rc_skipped
            );
        }
    });
}
