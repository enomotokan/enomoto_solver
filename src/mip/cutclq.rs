//! 試作 `ENOMOTO_MIP_CUTCLQ` (既定は切、`1` で使う。親の依頼・利用者の承認、analysis/cutclq_20261209): カットの係数を、クリーク (衝突) の表で締める。
//!
//! 今の [`super::separation`] の `finish_cut` の係数の締め (HiGHS の `tightenCoefficients`) は、1 行の最大活動量だけを見る (列を独立とみなす)。
//! ここでは、カットの 0-1 列を文字 (係数が正なら x_j = 1、負なら x_j = 0) に直し、文字の重み (係数の絶対値) を、クリークの表で
//! 同時には真にならない文字の組を除いて締め直す (プロービングの係数強化と同じ考え。プロービングは回さず、表を引くだけ)。
//! 文字 ℓ_k ごとに:
//! - ℓ_k が偽のとき、ほかの文字の重みの和の最大 M0 (¬ℓ_k と衝突する文字は偽) が右辺 R より d 小さければ、
//!   w_k と R を min(d, w_k) だけ下げる (ℓ_k が偽なら ほか ≤ M0 = R − d、真なら元の式と同じ)。
//! - ℓ_k が真のとき、ほかの文字の重みの和の最大 M1 (ℓ_k と衝突する文字は偽) で w_k + M1 < R なら、w_k を R − M1 に上げる。
//!
//! ほかの文字の重みの和の最大は、文字を重みの大きい順にクリークに分け (どのクリークでも真は高々 1 つ)、クリークごとの最大の和で上から押さえる
//! (HiGHS の `cliquePartition` と同じ考え)。例: 3x1 + 2x2 + 2x3 ≤ 4 と x2 + x3 ≤ 1 から x1 + 2x2 + 2x3 ≤ 2。
//!
//! 正しさ: 表は、クリークのカットが大域のカットに使うのと同じクリークのグラフ ([`super::clique::CliqueGraph`]、行と前処理のプロービングの
//! 衝突の組 `conflict_edges` から作る。大域で成り立つ) だけを使う。打ち切り値に依存しうる学んだ長さ 2 の節を表に入れる試作
//! (`ENOMOTO_MIP_LEARN2` の `t`・`r`) が入っているときは使わない (迷えば使わない)。0-1 列は境界がちょうど 0 と 1 の整数列だけ。
//! 衝突の組は、カットの文字どうし (どちらも今の大域の境界で 0-1 の自由な列) の組だけを引く。前の回の組が、代入で消えて固定になった列に
//! 触れたまま残ることがある (PREMARG の `r`、analysis/learn2_20261205 の 5 節) ので、固定の列の組は使わない (EwwjY の助言、LEARN2 の `p` と同じ絞り方)。
//! 木の定義域の含意の表 (`impl_adj`) は根の目的のプロービング (打ち切り値に頼る) の辺が混ざるので使わない。
//! 0-1 でない列は境界が有限でなければ何もしない (最大活動量が要る)。
//! 手間: 文字の隣を引いた数を分離の手間 (`ticks::SEP`) に数える。新しい閾値は置かない。
use std::cell::RefCell;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::Arc;

use super::clique::CliqueGraph;

/// 試作 `ENOMOTO_MIP_GUBCOVER` (既定は切、`1` で使う。analysis/cutclq_20261209 の 7 節): ナップサックの被覆カットを作るときに、
/// クリークの表 (この模組の表、同じ条件) で同時に 1 になれない組をまとめた GUB 被覆を、c-MIR の候補に足す ([`super::cuts`] の `gub_cover_terms`)
pub(crate) fn gub_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_GUBCOVER").is_some_and(|v| v != "0" && v != "off") && !super::learn2('t') && !super::learn2('r'))
}

/// 表を分離の間に置くか (CUTCLQ・GUBCOVER・CMIRCLQ のどれか)
pub(crate) fn table_on() -> bool {
    on() || gub_on() || super::cuts::cmirclq_on()
}

/// 試験用: 今のスレッドに表を置く (戻さない)
#[cfg(test)]
pub(crate) fn set_current_for_test(s: State) {
    CUR.with(|c| *c.borrow_mut() = s);
}

/// 今のスレッドに置かれた表 (GUBCOVER が読む)
pub(crate) fn current() -> State {
    CUR.with(|c| c.borrow().clone())
}

/// GUBCOVER の数え (全スレッド): [0] 試したナップサック、[1] 作った GUB 被覆、[2] 2 つ以上の文字をまとめた組の数 (延べ)、[3] 表を引いた数
pub(crate) static GUB_STATS: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4];

/// `ENOMOTO_MIP_CUTCLQ` が入っているか
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_CUTCLQ").is_some_and(|v| v != "0" && v != "off") && !super::learn2('t') && !super::learn2('r'))
}

/// 数え (全スレッド): [0] 見たカット、[1] 締めたカット、[2] 下げた係数、[3] 上げた係数、[4] 消えた係数 (0 まで下がった)、
/// [5] 隣を引いた数、[6] デバッグ解を切った (あってはならない)、[7] 手間の枠を越えてやめたカット
pub(crate) static STATS: [AtomicU64; 8] = [const { AtomicU64::new(0) }; 8];

/// 分離の間だけ置く表: クリークのグラフと、本当の 0-1 列か (問題の整数列で、大域の境界が 0 と 1。カットの整数列 `cut_int` は
/// 暗黙の整数の連続列を含むので、それとは別に持つ)
pub(crate) type State = Option<(Arc<CliqueGraph>, Arc<Vec<bool>>)>;

thread_local! {
    static CUR: RefCell<State> = const { RefCell::new(None) };
    /// 手間の残高 (スレッドごと): 仕上げたカットの手間を足し、締められなかったカットで表を引いた手間を引く。締めたカットの手間は引かない
    /// (成果の出た手間は返す)。残高が正のときだけ次のカットを試す。締められないカットの手間の合計は、カットの仕上げの手間の合計
    /// (と最後の 1 本の分) までになる (LCGBANK の事前 1/2 と同じ「相手と同じ手間まで」。決め打ちの上限は置かない)。
    /// クリークの分け方はカットの文字の数の 2 乗の手間がかかるので、締まらない問題では試すカットがまばらになる
    static BANK: std::cell::Cell<i64> = const { std::cell::Cell::new(0) };
}

/// 今のスレッドの表の写し (並列の分離のスレッドに渡す)
pub(crate) fn snapshot() -> State {
    CUR.with(|c| c.borrow().clone())
}

/// 表を置き、落とすときに元に戻す ([`super::hnfcut::Guard`] と同じ形)
pub(crate) struct Guard(Option<State>);

impl Guard {
    pub fn new(g: State) -> Guard {
        if !table_on() {
            return Guard(None);
        }
        Guard(Some(CUR.with(|c| c.replace(g))))
    }
}

impl Drop for Guard {
    fn drop(&mut self) {
        if let Some(s) = self.0.take() {
            CUR.with(|c| *c.borrow_mut() = s);
        }
    }
}

/// 表が置かれていれば `coefs`・`rhs` (Σ c x ≤ rhs、`lo`・`up` は大域の境界) を締める。締めたら真
/// `fin_work` は呼ぶ側の、そのカットの仕上げの手間 (残高 [`BANK`] に足す)。表を引く手間は残高の分まで
pub(crate) fn tighten(coefs: &mut Vec<(usize, f64)>, rhs: &mut f64, is_int: &[bool], lo: &[f64], up: &[f64], fin_work: u64) -> bool {
    if !on() {
        return false;
    }
    let Some((g, bin)) = CUR.with(|c| c.borrow().clone()) else { return false };
    let bank = BANK.with(|b| {
        b.set(b.get().saturating_add(fin_work as i64));
        b.get()
    });
    if bank <= 0 {
        return false;
    }
    // 1 本は途中でやめずに最後まで引く (残高は負になりうる。負の間は次のカットを試さず、仕上げの手間で戻るのを待つ)
    let mut used = 0u64;
    let ok = tighten_with(&g, coefs, rhs, &|j| is_int[j] && bin.get(j).copied().unwrap_or(false), lo, up, u64::MAX, &mut used);
    if !ok {
        BANK.with(|b| b.set(b.get() - used as i64));
    }
    ok
}

/// [`tighten`] の本体 (表と 0-1 列の判定を引数で受ける。試験とカットのプールの締め直しでも使える形)
/// `budget` を越えたら締めずにやめる。`used` に表を引いた手間を返す
#[allow(clippy::too_many_arguments)]
pub(crate) fn tighten_with(g: &CliqueGraph, coefs: &mut Vec<(usize, f64)>, rhs: &mut f64, is_bin: &dyn Fn(usize) -> bool, lo: &[f64], up: &[f64], budget: u64, used: &mut u64) -> bool {
    STATS[0].fetch_add(1, Relaxed);
    let nlit_all = g.num_lits();
    // 文字の形に直す: 0-1 列は (文字, 重み)、ほかは最大の寄与を右辺へ移す
    let mut lits: Vec<(u32, f64, usize)> = Vec::new(); // (文字, 重み, coefs の位置)
    let mut r = *rhs;
    for (t, &(j, c)) in coefs.iter().enumerate() {
        if c == 0.0 {
            continue;
        }
        let bin = is_bin(j) && lo[j] == 0.0 && up[j] == 1.0 && 2 * j + 1 < nlit_all;
        if bin {
            if c > 0.0 {
                lits.push((2 * j as u32, c, t));
            } else {
                lits.push((2 * j as u32 + 1, -c, t));
                r -= c; // c x = |c| (1 - x) - |c|
            }
        } else {
            let m = if c > 0.0 { c * up[j] } else { c * lo[j] };
            if !m.is_finite() {
                return false;
            }
            r -= m;
        }
    }
    if lits.len() < 2 || !r.is_finite() {
        return false;
    }
    let tol = 1e-6 * (1.0 + r.abs());
    // 重みの大きい順にクリークに分ける (文字ごとに、隣の文字が入っているクリークの数を数え、全員と隣のクリークの最初に入れる)
    lits.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
    let nl = lits.len();
    let mut pos: crate::fixhash::HashMap<u32, usize> = crate::fixhash::HashMap::with_capacity_and_hasher(nl, Default::default());
    for (i, &(l, _, _)) in lits.iter().enumerate() {
        pos.insert(l, i);
    }
    let mut work = 0u64;
    // 文字 `lit` と衝突するカットの文字 (位置)。隣の数がカットの文字の数に比べて多ければ (集合分割型の問題では 1 文字に数万〜数十万)、
    // カットの文字ごとに隣接を二分探索で確かめる (どちらの形も同じ組を返す。手間は少ない方を数える)
    let lits_l: Vec<u32> = lits.iter().map(|&(l, _, _)| l).collect();
    let cut_nbrs = |lit: u32, out: &mut Vec<usize>, work: &mut u64| {
        out.clear();
        let nb = g.neighbors(lit);
        let lg = (usize::BITS - nb.len().leading_zeros()) as usize + 1;
        if nb.len() <= nl * lg {
            *work += nb.len() as u64;
            for &m in nb {
                if let Some(&k) = pos.get(&m) {
                    out.push(k);
                }
            }
        } else {
            *work += (nl * lg) as u64;
            for (k, &m) in lits_l.iter().enumerate() {
                if nb.binary_search(&m).is_ok() {
                    out.push(k);
                }
            }
        }
    };
    let mut nbuf: Vec<usize> = Vec::new();
    let mut grp = vec![usize::MAX; nl];
    let mut groups: Vec<Vec<usize>> = Vec::new();
    let mut cnt: Vec<usize> = Vec::new();
    let mut over = |work: u64| -> bool {
        if work > budget {
            crate::ticks::add(crate::ticks::SEP, work);
            STATS[5].fetch_add(work, Relaxed);
            STATS[7].fetch_add(1, Relaxed);
            *used = work;
            true
        } else {
            false
        }
    };
    for i in 0..nl {
        if over(work) {
            return false;
        }
        cut_nbrs(lits[i].0, &mut nbuf, &mut work);
        let mut touched: Vec<usize> = Vec::new();
        for &k in &nbuf {
            if k < i {
                let q = grp[k];
                if cnt[q] == 0 {
                    touched.push(q);
                }
                cnt[q] += 1;
            }
        }
        let mut chosen = usize::MAX;
        let mut best = usize::MAX;
        for &q in &touched {
            if cnt[q] == groups[q].len() && q < best {
                best = q;
            }
        }
        if best != usize::MAX {
            chosen = best;
        }
        for &q in &touched {
            cnt[q] = 0;
        }
        if chosen == usize::MAX {
            chosen = groups.len();
            groups.push(Vec::new());
            cnt.push(0);
        }
        groups[chosen].push(i);
        grp[i] = chosen;
    }
    let mut w: Vec<f64> = lits.iter().map(|&(_, w, _)| w).collect();
    let gmax = |grp_members: &[usize], w: &[f64], skip: &dyn Fn(usize) -> bool| -> f64 {
        grp_members.iter().filter(|&&i| !skip(i)).fold(0.0f64, |m, &i| m.max(w[i]))
    };
    let mut gm: Vec<f64> = groups.iter().map(|q| gmax(q, &w, &|_| false)).collect();
    let mut total: f64 = gm.iter().sum();
    if total <= r + tol {
        // どの点でも締まらない (緩い) カット: 触らない
        crate::ticks::add(crate::ticks::SEP, work);
        STATS[5].fetch_add(work, Relaxed);
        *used = work;
        return false;
    }
    // 文字 i を除き、衝突する文字 (`lit` と同時に真になれない文字) も除いたときの、ほかの重みの和の最大
    let mut mark = vec![false; nl];
    let rest_max = |i: usize, lit: u32, w: &[f64], gm: &[f64], total: f64, mark: &mut Vec<bool>, nbuf: &mut Vec<usize>, work: &mut u64| -> f64 {
        cut_nbrs(lit, nbuf, work);
        let mut hit: Vec<usize> = vec![i];
        mark[i] = true;
        for &k in nbuf.iter() {
            if !mark[k] {
                mark[k] = true;
                hit.push(k);
            }
        }
        let mut qs: Vec<usize> = hit.iter().map(|&k| grp[k]).collect();
        qs.sort_unstable();
        qs.dedup();
        let mut s = total;
        for &q in &qs {
            let nm = gmax(&groups[q], w, &|k| mark[k]);
            s -= gm[q] - nm;
        }
        for &k in &hit {
            mark[k] = false;
        }
        s
    };
    let (mut ndown, mut nup, mut nzero) = (0u64, 0u64, 0u64);
    for i in 0..nl {
        if over(work) {
            return false;
        }
        let l = lits[i].0;
        // ℓ が偽 (¬ℓ が真) のとき
        let m0 = rest_max(i, l ^ 1, &w, &gm, total, &mut mark, &mut nbuf, &mut work);
        let d = (r - m0).min(w[i]);
        if d > tol {
            w[i] -= d;
            r -= d;
            ndown += 1;
            if w[i] <= tol {
                w[i] = 0.0;
                nzero += 1;
            }
        }
        // ℓ が真のとき
        if w[i] > 0.0 {
            let m1 = rest_max(i, l, &w, &gm, total, &mut mark, &mut nbuf, &mut work);
            if w[i] + m1 < r - tol {
                w[i] = r - m1;
                nup += 1;
            }
        }
        // クリークの最大と和を直す
        let q = grp[i];
        let nm = gmax(&groups[q], &w, &|_| false);
        total += nm - gm[q];
        gm[q] = nm;
    }
    crate::ticks::add(crate::ticks::SEP, work);
    STATS[5].fetch_add(work, Relaxed);
    *used = work;
    if ndown + nup == 0 {
        return false;
    }
    // 元の形に戻す
    let mut newc = coefs.clone();
    let mut new_rhs = r;
    let mut is_lit = vec![false; coefs.len()];
    for (i, &(l, _, t)) in lits.iter().enumerate() {
        is_lit[t] = true;
        if l & 1 == 0 {
            newc[t].1 = w[i];
        } else {
            newc[t].1 = -w[i];
            new_rhs -= w[i];
        }
    }
    for (t, &(j, c)) in coefs.iter().enumerate() {
        if !is_lit[t] && c != 0.0 {
            new_rhs += if c > 0.0 { c * up[j] } else { c * lo[j] };
        }
    }
    // デバッグ解の確かめ (`ENOMOTO_MIP_DEBUG_SOL`): 締める前は満たし、後で破るなら知らせる (あってはならない)
    let bad = super::solver::DEBUG_SOL.with(|d| {
        d.borrow().as_ref().is_some_and(|xd| {
            let a0: f64 = coefs.iter().map(|&(j, c)| c * xd[j]).sum();
            let a1: f64 = newc.iter().map(|&(j, c)| c * xd[j]).sum();
            let bad = a0 <= *rhs + 1e-6 * (1.0 + rhs.abs()) && a1 > new_rhs + 1e-6 * (1.0 + new_rhs.abs());
            if bad {
                eprintln!("MIP_DEBUG_SOL: CUTCLQ made the cut cut off the debug solution: before {a0:.6e} <= {:.6e}, after {a1:.6e} > {new_rhs:.6e}", *rhs);
            }
            bad
        })
    });
    if bad {
        STATS[6].fetch_add(1, Relaxed);
        return false;
    }
    newc.retain(|&(_, c)| c != 0.0);
    if newc.is_empty() {
        return false;
    }
    *coefs = newc;
    *rhs = new_rhs;
    STATS[1].fetch_add(1, Relaxed);
    STATS[2].fetch_add(ndown, Relaxed);
    STATS[3].fetch_add(nup, Relaxed);
    STATS[4].fetch_add(nzero, Relaxed);
    true
}

/// 診断 `ENOMOTO_MIP_CLQDIAG` (既定は切。analysis/cutclq_20261209 の 7 節): クリークを使って作った・締めたカット (CUTCLQ で締めた、CMIRCLQ で
/// クリークの余りに置き換えた行から作った、GUBCOVER の GUB 被覆) とほかのカットについて、仕上げたカットの効き (違反 / ノルム) と
/// LP の行との平行度の最大 (|cos|) を数える。解き方は変えない (表を引く手間だけ増える)
pub(crate) fn diag_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_CLQDIAG").is_some_and(|v| v != "0" && v != "off"))
}

/// 生のカットの `kind` の印 (診断 [`diag_on`] のときだけ付ける): クリークを使って作ったカット。仕上げの入口 (`finish_cut`) で外す
pub(crate) const CLQ_MARK: u8 = 0x40;

/// 診断の数え (全スレッド)。[種類][項目]、種類 0 = ほかのカット、1 = クリークを使ったカット。項目: [0] 仕上がったカット、[1] 効きの和 (1e6 倍)、
/// [2] LP の行との平行度の最大の和 (1e6 倍)、[3] 平行度 ≥ 0.99、[4] 平行度 ≥ 0.9、[5] 非零の和
pub(crate) static DIAG: [[AtomicU64; 6]; 2] = [const { [const { AtomicU64::new(0) }; 6] }; 2];

/// 種類ごとに数えるカットの上限 (表を引く手間を抑える)
const DIAG_CAP: u64 = 200_000;

thread_local! {
    /// 今の仕上げで CUTCLQ が係数を締めたか (`finish_cut` が読む)
    pub(crate) static LAST_TIGHTENED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// LP の行の列ごとの索引 (行の並びの先頭の番地・行の数・非零の数で見分ける): 列 → (行, 係数)、行のノルム
    static COLIDX: RefCell<(usize, usize, usize, Vec<Vec<(u32, f64)>>, Vec<f64>)> = const { RefCell::new((0, 0, 0, Vec::new(), Vec::new())) };
}

/// 仕上げたカット (`coefs`、効き `eff`) を数える。`marked` はクリークを使ったカットか
pub(crate) fn diag_note(marked: bool, coefs: &[(usize, f64)], eff: f64, lp_rows: &[Vec<(usize, f64)>], n: usize) {
    use std::sync::atomic::Ordering::Relaxed;
    let d = &DIAG[marked as usize];
    if lp_rows.is_empty() || d[0].load(Relaxed) >= DIAG_CAP {
        return;
    }
    let nnz: usize = lp_rows.iter().map(|r| r.len()).sum();
    let maxpar = COLIDX.with(|c| {
        let mut c = c.borrow_mut();
        let key = (lp_rows.as_ptr() as usize, lp_rows.len(), nnz);
        if (c.0, c.1, c.2) != key {
            let mut cols: Vec<Vec<(u32, f64)>> = vec![Vec::new(); n];
            let mut norms = Vec::with_capacity(lp_rows.len());
            for (i, r) in lp_rows.iter().enumerate() {
                let mut s = 0.0;
                for &(j, a) in r {
                    if j < n {
                        cols[j].push((i as u32, a));
                        s += a * a;
                    }
                }
                norms.push(s.sqrt());
            }
            *c = (key.0, key.1, key.2, cols, norms);
        }
        let mut dot: crate::fixhash::HashMap<u32, f64> = crate::fixhash::HashMap::default();
        let mut cn = 0.0;
        for &(j, a) in coefs {
            cn += a * a;
            if j < n {
                for &(i, b) in &c.3[j] {
                    *dot.entry(i).or_insert(0.0) += a * b;
                }
            }
        }
        let cn = cn.sqrt();
        dot.iter().map(|(&i, &v)| if c.4[i as usize] > 0.0 && cn > 0.0 { v.abs() / (c.4[i as usize] * cn) } else { 0.0 }).fold(0.0f64, f64::max)
    });
    d[0].fetch_add(1, Relaxed);
    d[1].fetch_add((eff.max(0.0) * 1e6) as u64, Relaxed);
    d[2].fetch_add((maxpar * 1e6) as u64, Relaxed);
    if maxpar >= 0.99 {
        d[3].fetch_add(1, Relaxed);
    }
    if maxpar >= 0.9 {
        d[4].fetch_add(1, Relaxed);
    }
    d[5].fetch_add(coefs.len() as u64, Relaxed);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clique_tightens_example() {
        // 3x0 + 2x1 + 2x2 <= 4、クリーク x1 + x2 <= 1 → x0 + 2x1 + 2x2 <= 2
        let rows = vec![vec![(1usize, 1.0), (2usize, 1.0)]];
        let g = CliqueGraph::build(3, &rows, &[f64::NEG_INFINITY], &[1.0], &[true; 3], &[0.0; 3], &[1.0; 3]);
        let mut c = vec![(0usize, 3.0), (1, 2.0), (2, 2.0)];
        let mut r = 4.0;
        assert!(tighten_with(&g, &mut c, &mut r, &|_| true, &[0.0; 3], &[1.0; 3], u64::MAX, &mut 0));
        // すべての 0-1 の点で、クリークを満たす点の元の式と新しい式が同じ可否
        for m in 0..8u32 {
            let x: Vec<f64> = (0..3).map(|j| ((m >> j) & 1) as f64).collect();
            if x[1] + x[2] > 1.0 {
                continue;
            }
            let old = 3.0 * x[0] + 2.0 * x[1] + 2.0 * x[2] <= 4.0 + 1e-9;
            let new = c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() <= r + 1e-9;
            assert_eq!(old, new, "点 {x:?}");
        }
        // LP の点 (0.5, 0.5, 0.5) を切る (元の式は 3.5 <= 4 で切らない)
        let a: f64 = c.iter().map(|&(j, a)| a * [0.5, 0.5, 0.5][j]).sum();
        assert!(a > r + 1e-9, "{c:?} {r}");
    }

    #[test]
    fn negative_coefficients_and_continuous_stay_valid() {
        // -2x0 + 3x1 + 3x2 + y <= 3 (y in [0, 1] 連続)、クリーク x1 + x2 <= 1、x0 と x1 は x0 >= x1 (¬x0 と x1 が衝突)
        let rows = vec![vec![(1usize, 1.0), (2usize, 1.0)], vec![(1usize, 1.0), (0usize, -1.0)]];
        let g = CliqueGraph::build(4, &rows, &[f64::NEG_INFINITY; 2], &[1.0, 0.0], &[true, true, true, false], &[0.0; 4], &[1.0; 4]);
        let mut c = vec![(0usize, -2.0), (1, 3.0), (2, 3.0), (3, 1.0)];
        let mut r = 3.0;
        let is_int = [true, true, true, false];
        let _ = tighten_with(&g, &mut c, &mut r, &|j| is_int[j], &[0.0; 4], &[1.0; 4], u64::MAX, &mut 0);
        for m in 0..8u32 {
            let x: Vec<f64> = (0..3).map(|j| ((m >> j) & 1) as f64).collect();
            if x[1] + x[2] > 1.0 || x[1] > x[0] {
                continue;
            }
            for &y in &[0.0, 0.5, 1.0] {
                let old = -2.0 * x[0] + 3.0 * x[1] + 3.0 * x[2] + y <= 3.0 + 1e-9;
                let v = [x[0], x[1], x[2], y];
                let new = c.iter().map(|&(j, a)| a * v[j]).sum::<f64>() <= r + 1e-9;
                assert!(!old || new, "妥当な点を切った: {v:?} {c:?} {r}");
            }
        }
    }

    #[test]
    fn random_cuts_stay_valid_and_dominate() {
        // 乱数の小さな問題: 0-1 列 6 本と連続列 1 本、クリークの行 3 本、乱数のカット。クリークを満たす 0-1 の点 (連続列は端) で
        // 元のカットを満たす点は新しいカットも満たす (妥当)、箱の中の点で新しいカットの違反は元以上 (強い)
        let mut seed = 12345u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed
        };
        let n = 7usize;
        for _ in 0..3000 {
            let mut rows = Vec::new();
            for _ in 0..3 {
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..6 {
                    if rnd() % 3 == 0 {
                        r.push((j, if rnd() % 4 == 0 { -1.0 } else { 1.0 }));
                    }
                }
                if r.len() >= 2 {
                    let neg = r.iter().filter(|&&(_, a)| a < 0.0).count() as f64;
                    rows.push((r, 1.0 - neg));
                }
            }
            let rr: Vec<Vec<(usize, f64)>> = rows.iter().map(|(r, _)| r.clone()).collect();
            let up_r: Vec<f64> = rows.iter().map(|&(_, u)| u).collect();
            let binary = [true, true, true, true, true, true, false];
            let g = CliqueGraph::build(n, &rr, &vec![f64::NEG_INFINITY; rr.len()], &up_r, &binary, &[0.0; 7], &[1.0; 7]);
            let mut c: Vec<(usize, f64)> = Vec::new();
            for j in 0..n {
                let a = (rnd() % 9) as f64 - 3.0;
                if rnd() % 4 != 0 && a != 0.0 {
                    c.push((j, a));
                }
            }
            let mut r = (rnd() % 8) as f64;
            let (c0, r0) = (c.clone(), r);
            if !tighten_with(&g, &mut c, &mut r, &|j| binary[j], &[0.0; 7], &[1.0; 7], u64::MAX, &mut 0) {
                continue;
            }
            let lhs = |cc: &[(usize, f64)], x: &[f64]| cc.iter().map(|&(j, a)| a * x[j]).sum::<f64>();
            for m in 0..64u32 {
                let mut x: Vec<f64> = (0..6).map(|j| ((m >> j) & 1) as f64).collect();
                if rows.iter().any(|(row, u)| row.iter().map(|&(j, a)| a * x[j]).sum::<f64>() > u + 1e-9) {
                    continue;
                }
                for &y in &[0.0, 1.0] {
                    x.truncate(6);
                    x.push(y);
                    if lhs(&c0, &x) <= r0 + 1e-9 {
                        assert!(lhs(&c, &x) <= r + 1e-9, "妥当な点を切った: {x:?} 元 {c0:?} <= {r0} 新 {c:?} <= {r}");
                    }
                }
            }
            for _ in 0..20 {
                let x: Vec<f64> = (0..n).map(|_| (rnd() % 101) as f64 / 100.0).collect();
                assert!(lhs(&c, &x) - r >= lhs(&c0, &x) - r0 - 1e-9, "弱くなった: {x:?} 元 {c0:?} <= {r0} 新 {c:?} <= {r}");
            }
        }
    }
}
