//! 試作 `ENOMOTO_MIP_PRBORD` (既定は切、analysis/prbord_20261209): プロービングの候補 (0-1 列) を、成果の出そうな列から試す並べ方。
//! 普通のプロービング ([`super::probe`]) と、LCG のプロービング (`PRELCG` の `P`) の両方から呼べる形にする。
//!
//! 値の文字で部品を選ぶ (`1` = `sdpl`):
//! - `s` (静的な目安): 列ごとに (1) クリーク・衝突の組の次数 (0-1 の詰め込みの行に一緒に出る列の数 + `conflict_edges` の本数)、
//!   (2) 両向きのロックの少ない方 (上げると破れうる行の数と下げると破れうる行の数の小さい方。片方が 0 の列は試しても片側しか動かない)、
//!   (3) 短い行への出現 (Σ 1 / 行の長さ)、(4) 等式への出現の数 を測り、目安ごとの順位 (大きい方が上、同点は平均の順位) の和の小さい順に並べる
//!   (決め打ちの重みは置かない。どの列も同じ値の目安は順位の和を変えない)。同点は今の並び (行の多い順) のまま。
//! - `d` (成果に合わせた並べ直し): 試した列で固定・締め付けが出たら、その列と同じ行に出る列 (まだ試していない列) を残りの先頭へ出す。
//! - `c` (`d` と使う): 何も出なかった列と同じ行に出る列は「冷えた」印を付け、残りの並びで順番が来たら後ろの列 (冷えた列だけの列) へ回す。
//! - `p` (前の回の成果): 同じ求解 (再スタートを含む) で前にプロービングをしたとき、成果の出た列とその行の列を目安 (5) として足す。
//! - `l` (LCG の活動度): 前処理の LCG の回で衝突によく出た列 ([`note_lcg_activity`] で受け取る) を目安 (6) として足す。
//! - `h` (HiGHS の順、analysis/probeorder_20261227): HiGHS 1.16.1 の `HPresolve::computeProbingScore` と同じ式で並べる ([`order_h`])。
//!   ほかの並べ方 (`s`・`p`・`l`) とは一緒に使わない (`h` が優先)。`u` (`h` と使う): 列挙の後・巡ごと・消えた列が HiGHS の
//!   `probingEarlyAbort` の数を越えるごとに、含意の数を数え直して残りを並べ直す。`t` (`h` と使う): HiGHS の `runProbing` の打ち切りの条件
//!   ([`HCap`]) も使う (当方の成果 ÷ 手間の止め方はそのまま残し、先に届いた方で止まる)。
use super::problem::MipProblem;
use std::cell::RefCell;

/// 値 (`1` は `sdpl`)
fn val() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_PRBORD") {
        None | Some("0") | Some("off") => String::new(),
        Some("1") => "sdpl".to_string(),
        Some(v) => v.to_string(),
    })
}

/// 文字 `c` を使うか
pub(crate) fn has(c: char) -> bool {
    val().contains(c)
}

/// どれかの部品を使うか
pub(crate) fn on() -> bool {
    !val().is_empty()
}

thread_local! {
    /// `p`: 前の回のプロービングで成果の出た列の重み (列の数, 列ごとの成果)。外側の求解の始めに消す ([`reset`])
    static PREV: RefCell<Option<(usize, Vec<f64>)>> = const { RefCell::new(None) };
    /// `l`: 前処理の LCG の活動度 (列の数, 列ごと)
    static LCG_ACT: RefCell<Option<(usize, Vec<f64>)>> = const { RefCell::new(None) };
    /// `h`: 1 回の前処理 (かけ直しを含む) の間の探りの数え。前処理の間は列の番号が変わらないので、列の番号で持つ ([`reset_h`])
    static HSTATE: RefCell<Option<HState>> = const { RefCell::new(None) };
}

/// 数え (全スレッドの和): [0] 並べた回, [1] 並べた候補の数, [2] 前へ出した列, [3] 冷えた印で後ろへ回した列, [4] 前の回の成果を使った回,
/// [5] LCG の活動度を使った回
pub(crate) static STATS: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];

fn add(k: usize, v: u64) {
    STATS[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// 外側の求解の始めに呼ぶ
pub(crate) fn reset() {
    PREV.with(|p| *p.borrow_mut() = None);
    LCG_ACT.with(|p| *p.borrow_mut() = None);
    HSTATE.with(|h| *h.borrow_mut() = None);
    for a in &STATS {
        a.store(0, std::sync::atomic::Ordering::Relaxed);
    }
}

/// `l`: 前処理の LCG の回の終わりに、列ごとの活動度 (衝突に出た重み) を渡す (列の数 `n`)
pub(crate) fn note_lcg_activity(n: usize, act: &[(usize, f64)]) {
    if !has('l') {
        return;
    }
    LCG_ACT.with(|p| {
        let mut p = p.borrow_mut();
        let v = match p.as_mut() {
            Some((m, v)) if *m == n => v,
            _ => {
                *p = Some((n, vec![0.0; n]));
                &mut p.as_mut().unwrap().1
            }
        };
        for &(j, a) in act {
            if j < n {
                v[j] = a;
            }
        }
    });
}

/// 0-1 の詰め込みの行 (0-1 の整数列だけで、係数が全て 1、上限 1 以下) か
fn packing(prob: &MipProblem, i: usize) -> bool {
    prob.row_up[i] <= 1.0 + 1e-9 && prob.rows[i].iter().all(|&(k, a)| a == 1.0 && prob.is_int[k] && prob.col_lo[k] >= 0.0 && prob.col_up[k] <= 1.0)
}

/// 値の大きい方を上とした順位 (0 から。同点は平均の順位)
fn ranks(v: &[f64]) -> Vec<f64> {
    let mut idx: Vec<usize> = (0..v.len()).collect();
    idx.sort_by(|&a, &b| v[b].total_cmp(&v[a]));
    let mut r = vec![0.0; v.len()];
    let mut i = 0;
    while i < idx.len() {
        let mut k = i;
        while k + 1 < idx.len() && v[idx[k + 1]] == v[idx[i]] {
            k += 1;
        }
        let avg = (i + k) as f64 / 2.0;
        for &t in &idx[i..=k] {
            r[t] = avg;
        }
        i = k + 1;
    }
    r
}

/// 候補 `cands` (今の並び。同点はこの順) を目安の順位の和で並べ替える (`s`・`p`・`l` のどれかがあるとき)
pub(crate) fn order(prob: &MipProblem, cands: &mut Vec<usize>) {
    if has('h') || cands.len() < 2 || !(has('s') || has('p') || has('l')) {
        return;
    }
    add(0, 1);
    add(1, cands.len() as u64);
    let n = prob.n;
    let mut keys: Vec<Vec<f64>> = Vec::new();
    if has('s') {
        // 衝突の組の本数 (文字 2j・2j+1 のどちらか)
        let mut ce = vec![0.0f64; n];
        for &(a, b) in &prob.conflict_edges {
            for l in [a, b] {
                if let Some(x) = ce.get_mut((l / 2) as usize) {
                    *x += 1.0;
                }
            }
        }
        let mut deg = Vec::with_capacity(cands.len());
        let mut lock = Vec::with_capacity(cands.len());
        let mut short = Vec::with_capacity(cands.len());
        let mut eq = Vec::with_capacity(cands.len());
        for &j in cands.iter() {
            let (mut d, mut lu, mut ld, mut s, mut e) = (ce[j], 0.0f64, 0.0f64, 0.0f64, 0.0f64);
            for &(i, a) in &prob.cols[j] {
                let len = prob.rows[i].len().max(1) as f64;
                if packing(prob, i) {
                    d += len - 1.0;
                }
                let (fl, fu) = (prob.row_lo[i].is_finite(), prob.row_up[i].is_finite());
                // 上げると破れうる: a > 0 で上限あり、a < 0 で下限あり
                if (a > 0.0 && fu) || (a < 0.0 && fl) {
                    lu += 1.0;
                }
                if (a > 0.0 && fl) || (a < 0.0 && fu) {
                    ld += 1.0;
                }
                s += 1.0 / len;
                if fl && fu && prob.row_lo[i] == prob.row_up[i] {
                    e += 1.0;
                }
            }
            deg.push(d);
            lock.push(lu.min(ld));
            short.push(s);
            eq.push(e);
        }
        keys.extend([deg, lock, short, eq]);
    }
    if has('p') {
        if let Some(v) = PREV.with(|p| p.borrow().as_ref().filter(|(m, _)| *m == n).map(|(_, v)| cands.iter().map(|&j| v[j]).collect::<Vec<f64>>())) {
            add(4, 1);
            keys.push(v);
        }
    }
    if has('l') {
        if let Some(v) = LCG_ACT.with(|p| p.borrow().as_ref().filter(|(m, _)| *m == n).map(|(_, v)| cands.iter().map(|&j| v[j]).collect::<Vec<f64>>())) {
            add(5, 1);
            keys.push(v);
        }
    }
    if keys.is_empty() {
        return;
    }
    let mut sum = vec![0.0f64; cands.len()];
    for k in &keys {
        for (s, r) in sum.iter_mut().zip(ranks(k)) {
            *s += r;
        }
    }
    let mut idx: Vec<usize> = (0..cands.len()).collect();
    idx.sort_by(|&a, &b| sum[a].total_cmp(&sum[b]).then(a.cmp(&b)));
    *cands = idx.into_iter().map(|i| cands[i]).collect();
}

/// HiGHS の `probingScore` の 1 つ目の上限・2 つ目の上限 (HPresolveProbing.cpp の `computeProbingScore`。**HiGHS の値**)
const H_PROD_CAP: i64 = 5000;
const H_SUM_CAP: i64 = 100;
/// HiGHS の実行可能性の許容誤差 (`primal_feasibility_tolerance` の既定。クリークの取り出しに使う。**HiGHS の値**)
const H_FEASTOL: f64 = 1e-6;

/// `h`: HiGHS の `numProbes`・`probingContingent`・`numProbed`・`probingNumDelCol` (HPresolve::setInput で前処理の始めに 0 に戻し、
/// 前処理の中の探りの回をまたいで続ける)
struct HState {
    probes: Vec<u16>,
    contingent: i64,
    probed: i64,
    del: i64,
}

impl HState {
    fn new(n: usize) -> Self {
        // 1000 は HiGHS の値 (HPresolve::setInput の `probingContingent`)
        HState { probes: vec![0; n], contingent: 1000, probed: 0, del: 0 }
    }
}

/// `h`: 前処理の始め (かけ直しでない) に数えを消す
pub(crate) fn reset_h() {
    if has('h') {
        HSTATE.with(|h| *h.borrow_mut() = None);
    }
}

/// 文字ごとの含意の数。HiGHS の `HighsCliqueTable::getNumImplications(col, val)` と同じ数え方: その文字を含むクリークごとに、大きさ 2 なら 1、
/// 3 以上なら (大きさ − 1) × (等式の行そのもののクリークなら 2)。クリークは HiGHS の `extractCliques` と同じ取り出し方で今の行から数え直す
/// (数だけなら前の部分の和で足りるので、クリークを作らない。行の非零の並べ替えの手間で済み、本数の上限が要らない)。
/// `edges` (探り・列挙で見つけた衝突の組) は、行から分かる組を除いて 1 つにつき 1 と数える (HiGHS の `addClique` も、すでに共通の
/// クリークを持つ 2 つ組は足さない)
///
/// `known`: 組ごとの、行から分かるかの印。`edges` は後ろに足されるだけなので、前の呼び出しで見た組は見直さない (境界が締まって後から
/// 行で分かるようになった組は、別に数えたままになる)
fn literal_implications(p: &MipProblem, lo: &[f64], up: &[f64], edges: &[(u32, u32)], known: &mut Vec<bool>) -> Vec<i64> {
    let n = p.n;
    let bin = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    let mut cnt = vec![0i64; 2 * n];
    let mut work = p.nnz as u64 + n as u64;
    // 行ごとの余裕 (上限の側: 上限 − 最小の活動、下限の側: 最大の活動 − 下限)。クリークを取り出さない側は無限大
    let mut slack = vec![(f64::INFINITY, f64::INFINITY); p.rows.len()];
    let mut e: Vec<(f64, u32)> = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        let (mut mn, mut mx, mut nb) = (0.0f64, 0.0f64, 0usize);
        for &(j, a) in r {
            let (l, u) = if a > 0.0 { (lo[j], up[j]) } else { (up[j], lo[j]) };
            mn += a * l;
            mx += a * u;
            nb += usize::from(bin(j));
        }
        if nb < 2 {
            continue;
        }
        // 行そのものがクリークの等式か (係数の絶対値が全部同じ c の 0-1 の行で、上限の側の余裕も c。固定の列は移項する)。HiGHS は探りの前に
        // `normaliseCliqueRows` でこの形の行を ±1 の等式にそろえる
        let c1 = r.iter().find(|&&(j, _)| bin(j)).map_or(1.0, |x| x.1.abs());
        let eq = p.row_lo[i] == p.row_up[i] && r.iter().all(|&(j, a)| lo[j] == up[j] || (bin(j) && a.abs() == c1)) && (p.row_up[i] - mn - c1).abs() <= H_FEASTOL * c1;
        for side in 0..2 {
            let rhs = if side == 0 { p.row_up[i] - mn } else { mx - p.row_lo[i] };
            if !rhs.is_finite() || (eq && side == 1) {
                continue;
            }
            // 上限の側では係数が正の列の文字は x = 1 (2j)、負は x = 0 (2j + 1)。下限の側は逆
            e.clear();
            e.extend(r.iter().filter(|&&(j, _)| bin(j)).map(|&(j, a)| (a.abs(), 2 * j as u32 + u32::from((a > 0.0) == (side == 1)))));
            // 係数が同じ文字の間の順は、下の数に影響しない (区切りは係数だけで決まる)
            e.sort_by(|x, y| y.0.total_cmp(&x.0));
            work += 4 * e.len() as u64;
            let m = e.len();
            if e[0].0 + e[1].0 <= rhs + H_FEASTOL {
                continue;
            }
            if side == 0 {
                slack[i].0 = rhs;
            } else {
                slack[i].1 = rhs;
            }
            if e[0].0 - e[m - 1].0 <= H_FEASTOL && rhs < 2.0 * e[m - 1].0 - H_FEASTOL {
                let c = if m == 2 { 1 } else { (m as i64 - 1) * if eq { 2 } else { 1 } };
                for &(_, l) in &e {
                    cnt[l as usize] += c;
                }
                continue;
            }
            // k を後ろから: クリーク = {係数が rhs − a_k より大きい前の列} ∪ {k}。前の列に足す分は、区切りごとに後で配る
            let mut add = vec![0i64; m + 1];
            for k in (1..m).rev() {
                let lim = rhs - e[k].0 + H_FEASTOL;
                let end = e[..k].partition_point(|x| x.0 > lim);
                if end == 0 {
                    continue;
                }
                cnt[e[k].1 as usize] += end as i64;
                add[end] += end as i64;
                if end == k {
                    break;
                }
            }
            let mut s = 0i64;
            for k in (0..m).rev() {
                s += add[k + 1];
                cnt[e[k].1 as usize] += s;
            }
        }
    }
    // 組: 行から分かるもの (同じ行の 2 つの文字の係数の和が余裕を越える) は、上で数えたので除く。短い方の列をたどり、長い方を二分探索する
    known.reserve(edges.len().saturating_sub(known.len()));
    for (k, &(a, b)) in edges.iter().enumerate() {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        let ok = ja < n && jb < n && ja != jb && bin(ja) && bin(jb);
        if k == known.len() {
            let mut kn = false;
            if ok {
                let (a, b, ca, cb) = if p.cols[ja].len() <= p.cols[jb].len() { (a, b, &p.cols[ja], &p.cols[jb]) } else { (b, a, &p.cols[jb], &p.cols[ja]) };
                let (one_a, one_b) = (a & 1 == 0, b & 1 == 0);
                for &(i, va) in ca {
                    work += 1;
                    // 文字 a が効く側の余裕。その側でクリークを取り出さない行 (無限大) は飛ばす
                    let s = if (va > 0.0) == one_a { slack[i].0 } else { slack[i].1 };
                    if s == f64::INFINITY {
                        continue;
                    }
                    work += cb.len().ilog2() as u64;
                    if let Ok(y) = cb.binary_search_by_key(&i, |x| x.0) {
                        let vb = cb[y].1;
                        if ((va > 0.0) == one_a) == ((vb > 0.0) == one_b) && va.abs() + vb.abs() > s + H_FEASTOL {
                            kn = true;
                            break;
                        }
                    }
                }
            }
            known.push(kn);
        }
        if ok && !known[k] {
            cnt[a as usize] += 1;
            cnt[b as usize] += 1;
        }
    }
    crate::ticks::add(crate::ticks::PROP, work);
    cnt
}

/// 列の中身の鍵 ([`crate::presolve::ordkey::column_keys`] と同じ考え。行を写さずに 2 回精密化する)。行・列の番号によらない
fn content_keys(p: &MipProblem) -> Vec<u64> {
    use crate::presolve::ordkey::{mix, qf};
    let salt = mix(super::solver::default_seed() ^ 0x5a5a_5a5a);
    let mut col: Vec<u64> = (0..p.n).map(|j| mix(qf(p.cost[j]) ^ mix(qf(p.col_lo[j]) ^ 0x9e37) ^ mix(qf(p.col_up[j]) ^ 0x7f4a) ^ salt)).collect();
    let mut row: Vec<u64> = (0..p.rows.len()).map(|i| mix(qf(p.row_lo[i]) ^ mix(qf(p.row_up[i]) ^ 0x1234))).collect();
    for _ in 0..2 {
        for (i, r) in p.rows.iter().enumerate() {
            let s = r.iter().fold(0u64, |s, &(j, v)| s.wrapping_add(mix(qf(v) ^ col[j].rotate_left(17))));
            row[i] = mix(row[i] ^ s.rotate_left(5));
        }
        for (j, c) in p.cols.iter().enumerate() {
            let s = c.iter().fold(0u64, |s, &(i, v)| s.wrapping_add(mix(qf(v) ^ row[i].rotate_left(29))));
            col[j] = mix(col[j] ^ s.rotate_left(11));
        }
    }
    crate::ticks::add(crate::ticks::PROP, 4 * p.nnz as u64);
    col
}

/// `h`: 1 回の探りの中の並べ直しで使い回すもの (列の中身の鍵、組ごとの印)
#[derive(Default)]
pub(crate) struct HMemo {
    keys: Option<Vec<u64>>,
    known: Vec<bool>,
}

/// `h`: HiGHS の順。鍵は (min(5000, 1 の側の含意 × 0 の側の含意) ÷ (1 + 前に調べた回数) の大きい順、min(100, 含意の和) の大きい順、同点崩し)。
/// 同点崩しは HiGHS では乱数。当方は中身の鍵 (求解の種を混ぜたもの) で、鍵まで同じ列だけ列の番号の順
pub(crate) fn order_h(p: &MipProblem, lo: &[f64], up: &[f64], edges: &[(u32, u32)], memo: &mut HMemo, cands: &mut Vec<usize>) {
    if cands.len() < 2 {
        return;
    }
    add(0, 1);
    add(1, cands.len() as u64);
    let cnt = literal_implications(p, lo, up, edges, &mut memo.known);
    let keys = memo.keys.get_or_insert_with(|| content_keys(p));
    let sub = super::PRESOLVE_IN_SUBMIP.with(|f| f.get());
    HSTATE.with(|h| {
        let h = h.borrow();
        let pr = h.as_ref().filter(|h| !sub && h.probes.len() == p.n);
        cands.sort_by_cached_key(|&j| {
            let (u, d) = (cnt[2 * j], cnt[2 * j + 1]);
            let s = u.saturating_mul(d).min(H_PROD_CAP) / (1 + pr.map_or(0, |h| h.probes[j] as i64));
            (-s, -(u + d).min(H_SUM_CAP), keys[j], j)
        });
    });
}

/// `h` の 1 回の探り ([`super::prelcg::lcg_probe`]) の数えと、`t` (打ち切り)・`u` (並べ直しの時機) の判定。HiGHS の `HPresolve::runProbing` の
/// ループの頭と尻をそのまま写す。数の値は全部 **HiGHS の値** (当方の値は足していない)。違い: `numNeighbourhoodQueries` (クリーク表への問い合わせの数)
/// に当たるものは当方に無いので 0 とみなす (その分 `t` は HiGHS より遅く止まる)
#[derive(Clone, Debug)]
pub struct HCap {
    stop: bool,
    resort: bool,
    submip: bool,
    st_probes: Vec<u32>,
    contingent: i64,
    probed0: i64,
    pub(crate) probed: i64,
    /// 並べ直した後に調べた列の数 (HiGHS の 1 回の `runProbing` の中の数)
    probed_since: i64,
    nnz: i64,
    /// 写しに渡した時の `contingent`・`del`
    base: (i64, i64),
    del0: i64,
    del: i64,
    /// 並べ直した後に消えた列の数
    del_since: i64,
    splay: i64,
    fail: i64,
    new_pairs: i64,
    pair_lim: i64,
    size: i64,
    /// 同値で消える側の列 (HiGHS の `getSubstitution(i) != nullptr`)・消えたと数えた列
    gone: Vec<bool>,
    /// 並べ直しを頼んだか / `t` で止めたか (理由)
    pub want_resort: bool,
    pub why: Option<&'static str>,
}

impl HCap {
    pub(crate) fn new(p: &MipProblem) -> Option<Self> {
        if !has('h') || !(has('u') || has('t')) {
            return None;
        }
        let submip = super::PRESOLVE_IN_SUBMIP.with(|f| f.get());
        let (contingent, probed0, del0) = HSTATE.with(|h| {
            let mut h = h.borrow_mut();
            if submip {
                return (1000, 0, 0);
            }
            if h.as_ref().is_none_or(|h| h.probes.len() != p.n) {
                *h = Some(HState::new(p.n));
            }
            h.as_ref().map(|h| (h.contingent, h.probed, h.del)).unwrap()
        });
        Some(HCap {
            stop: has('t'),
            resort: has('u'),
            submip,
            st_probes: Vec::new(),
            contingent,
            probed0,
            probed: 0,
            probed_since: 0,
            nnz: p.nnz as i64,
            base: (0, 0),
            del0,
            del: 0,
            del_since: 0,
            splay: (10 * p.nnz as i64).max(if submip { 0 } else { 100_000 }),
            fail: 0,
            new_pairs: 0,
            pair_lim: (2 * p.nnz as i64).max(1_000_000),
            size: (p.rows.len() + p.n) as i64,
            gone: vec![false; p.n],
            want_resort: false,
            why: None,
        })
    }

    /// 並列の探り (PRBPAR) の写しに渡す形: 予算を `k` で割る
    pub(crate) fn split(&self, k: usize) -> Self {
        let k = k.max(1) as i64;
        let mut c = self.clone();
        c.st_probes = Vec::new();
        c.resort = false;
        c.contingent = (self.contingent - self.probed0 - self.probed).div_euclid(k);
        c.probed0 = 0;
        c.probed = 0;
        c.splay = self.splay.div_euclid(k);
        c.pair_lim = (self.pair_lim - self.new_pairs).div_euclid(k);
        c.new_pairs = 0;
        c.fail = 0;
        c.base = (c.contingent, c.del);
        c
    }

    /// 並べ直した後 (HiGHS では次の `runProbing` の呼び出し) の数えの始め
    pub(crate) fn restart(&mut self) {
        self.want_resort = false;
        self.probed_since = 0;
        self.del_since = 0;
        self.new_pairs = 0;
        self.fail = 0;
        self.splay = (10 * self.nnz).max(if self.submip { 0 } else { 100_000 });
    }

    /// 写しの結果を合わせる
    pub(crate) fn absorb(&mut self, o: &HCap) {
        self.probed += o.probed;
        self.st_probes.extend_from_slice(&o.st_probes);
        self.contingent += o.contingent - o.base.0;
        self.new_pairs += o.new_pairs;
        self.del += o.del - o.base.1;
        self.why = self.why.or(o.why);
        for (a, b) in self.gone.iter_mut().zip(&o.gone) {
            *a |= *b;
        }
    }

    /// 今の巡で調べた列 (調べた順)
    pub(crate) fn tail(&self) -> &[u32] {
        &self.st_probes
    }

    /// 列 `j` を調べる前: 飛ばす列か (同値で消えた列)
    pub(crate) fn skip(&self, j: usize) -> bool {
        self.gone[j]
    }

    /// 列を調べる前に、ここで切るか (`want_resort` か `why` を立てる)
    pub(crate) fn halt(&mut self) -> bool {
        if self.resort {
            let lim = if self.probed_since < 2500 { (self.size / 20).max(1000) } else { (self.size / 20).min(1000) };
            if self.del_since > lim {
                self.want_resort = true;
                return true;
            }
        }
        if self.stop {
            self.why = if self.new_pairs > self.pair_lim {
                Some("too many new implications")
            } else if self.splay < 0 {
                Some("failures in a row")
            } else if self.contingent - self.probed0 - self.probed < 0 {
                Some("contingent")
            } else {
                None
            };
        }
        self.why.is_some()
    }

    /// 列 `j` を調べた後: `bounds` = 両側で締まった境界の数、`cols` = 固定された列・同値で消える列、`pairs` = 新しい組の数
    pub(crate) fn note(&mut self, j: usize, bounds: usize, cols: impl Iterator<Item = usize>, pairs: usize) {
        let mut d = 0i64;
        for k in cols {
            if !std::mem::replace(&mut self.gone[k], true) {
                d += 1;
            }
        }
        let pairs = pairs as i64;
        self.contingent += bounds as i64;
        self.new_pairs += pairs;
        if d > 0 {
            self.contingent += self.del;
            self.del += d;
            self.del_since += d;
            if !self.submip {
                self.splay += 100 * (self.del + self.del0) + 1000 * pairs;
            }
            self.fail = 0;
        } else if self.submip || pairs == 0 {
            self.splay -= if self.probed_since >= 2500 { 250 } else { 100 } * self.fail;
            self.fail += 1;
        } else {
            self.splay += 1000 * pairs;
            self.fail = 0;
        }
        self.probed += 1;
        self.probed_since += 1;
        self.st_probes.push(j as u32);
    }

    /// 巡の終わり・探りの終わりに、前処理の間の数えへ移す
    pub(crate) fn commit(&mut self) {
        let l = std::mem::take(&mut self.st_probes);
        if self.submip {
            return;
        }
        HSTATE.with(|h| {
            if let Some(h) = h.borrow_mut().as_mut().filter(|h| h.probes.len() == self.gone.len()) {
                for j in l {
                    h.probes[j as usize] = h.probes[j as usize].saturating_add(1);
                }
                h.contingent = self.contingent;
                h.probed = self.probed0 + self.probed;
                h.del = self.del0 + self.del;
            }
        });
    }
}

/// 診断: 数えの 1 行
pub(crate) fn report() -> String {
    let v: Vec<u64> = STATS.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    format!("PRBORD: orders {} candidates {} moved_front {} moved_back {} prev_used {} lcg_used {}", v[0], v[1], v[2], v[3], v[4], v[5])
}

thread_local! {
    /// [`order_changed`] の前の回の控え: 列の境界と、行 (両辺・係数) の指紋の集まり
    static NBR_LAST: std::cell::RefCell<Option<(Vec<f64>, Vec<f64>, std::collections::HashSet<u64>)>> = const { std::cell::RefCell::new(None) };
}

/// 診断 `ENOMOTO_MIP_DEBUG_PRBNBR` (既定は切、analysis/probeorder_20261227/perm.md): 主の求解の前処理の P の 2 回目以降で、前の回の後に変わった列
/// (境界が変わった列と、中身の変わった行・新しい行に出る列)、その隣 (同じ行に出る列)、残りの順に並べる (同じ組の中は今の順)。
/// `n` を含む値では、並べずに本数だけを出す
pub(super) fn order_changed(p: &super::MipProblem, cols: &mut [usize], verbose: bool, tag: &str) {
    use std::hash::{Hash, Hasher};
    let Some(v) = env_str!("ENOMOTO_MIP_DEBUG_PRBNBR") else { return };
    if super::PRESOLVE_IN_SUBMIP.with(|f| f.get()) {
        return;
    }
    let keys: Vec<u64> = (0..p.m)
        .map(|i| {
            let mut h = std::collections::hash_map::DefaultHasher::new();
            (p.row_lo[i].to_bits(), p.row_up[i].to_bits()).hash(&mut h);
            for &(j, a) in &p.rows[i] {
                (j, a.to_bits()).hash(&mut h);
            }
            h.finish()
        })
        .collect();
    let last = NBR_LAST.with(|c| c.borrow_mut().replace((p.col_lo.clone(), p.col_up.clone(), keys.iter().copied().collect())));
    let Some((lo, up, old)) = last.filter(|(lo, _, _)| lo.len() == p.n) else { return };
    let mut class = vec![2u8; p.n];
    for j in 0..p.n {
        if lo[j] != p.col_lo[j] || up[j] != p.col_up[j] {
            class[j] = 0;
        }
    }
    let changed_rows = (0..p.m).filter(|&i| !old.contains(&keys[i])).collect::<Vec<_>>();
    for &i in &changed_rows {
        for &(j, _) in &p.rows[i] {
            class[j] = 0;
        }
    }
    for i in 0..p.m {
        if p.rows[i].iter().any(|&(j, _)| class[j] == 0) {
            for &(j, _) in &p.rows[i] {
                class[j] = class[j].min(1);
            }
        }
    }
    if verbose {
        let k = |c: u8| cols.iter().filter(|&&j| class[j] == c).count();
        eprintln!("MIP: {tag}: PRBNBR: {} of {} rows changed; candidates changed {}, neighbors {}, others {}", changed_rows.len(), p.m, k(0), k(1), k(2));
    }
    if !v.contains('n') {
        cols.sort_by_key(|&j| class[j]);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 文字ごとの含意の数 ([`literal_implications`]) が、HiGHS の `extractCliques` と同じ手順でクリークを 1 つずつ作って数えた値と一致する
    #[test]
    fn literal_implications_match_explicit_cliques() {
        let mut st = 7u64;
        let mut rnd = |k: u64| {
            st = st.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (st >> 33) % k
        };
        for _ in 0..400 {
            let n = 3 + rnd(7) as usize;
            let m = 1 + rnd(5) as usize;
            // 最後の列は連続か固定のことがある
            let is_int: Vec<bool> = (0..n).map(|j| j + 1 < n || rnd(2) == 0).collect();
            let up: Vec<f64> = (0..n).map(|j| if j + 1 == n && rnd(2) == 0 { 0.0 } else { 1.0 }).collect();
            let (mut rows, mut lo, mut hi) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..m {
                let unit = rnd(2) == 0;
                let r: Vec<(usize, f64)> = (0..n).filter_map(|j| (rnd(4) > 0).then(|| (j, (if rnd(3) == 0 { -1.0 } else { 1.0 }) * if unit { 1.0 } else { 1.0 + rnd(5) as f64 }))).collect();
                if r.len() < 2 {
                    continue;
                }
                let mn: f64 = r.iter().map(|&(_, a)| a.min(0.0)).sum();
                let b = mn + 1.0 + if unit { rnd(2) } else { rnd(7) } as f64;
                let k = rnd(3);
                lo.push(if k == 0 { b } else if k == 1 { f64::NEG_INFINITY } else { b - rnd(4) as f64 });
                hi.push(if k == 2 && rnd(2) == 0 { f64::INFINITY } else { b });
                rows.push(r);
            }
            let p = MipProblem::from_rows(vec![0.0; n], up.clone(), vec![0.0; n], 0.0, 1.0, is_int.clone(), rows, lo, hi);
            let edges: Vec<(u32, u32)> = (0..3).map(|_| (rnd(2 * n as u64) as u32, rnd(2 * n as u64) as u32)).collect();
            let bin = |j: usize| is_int[j] && up[j] == 1.0;
            let mut cl: Vec<(Vec<u32>, bool)> = Vec::new();
            for i in 0..p.rows.len() {
                let mut done = false;
                for dir in [1.0, -1.0] {
                    let mut rhs = if dir > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
                    if done || !rhs.is_finite() {
                        continue;
                    }
                    let mut v: Vec<(f64, u32)> = Vec::new();
                    for &(j, a) in &p.rows[i] {
                        let a = dir * a;
                        if a < 0.0 {
                            rhs -= a * up[j];
                        }
                        if bin(j) {
                            v.push((a.abs(), 2 * j as u32 + u32::from(a < 0.0)));
                        }
                    }
                    v.sort_by(|a, b| b.0.total_cmp(&a.0));
                    if v.len() < 2 || v[0].0 + v[1].0 <= rhs {
                        continue;
                    }
                    let m = v.len();
                    if v[0].0 == v[m - 1].0 && rhs < 2.0 * v[m - 1].0 {
                        let pure = p.rows[i].iter().all(|&(j, a)| up[j] == 0.0 || (bin(j) && a.abs() == v[0].0));
                        let eq = dir > 0.0 && pure && rhs == v[0].0 && p.row_lo[i] == p.row_up[i];
                        cl.push((v.iter().map(|x| x.1).collect(), eq));
                        done = eq;
                        continue;
                    }
                    for k in (1..m).rev() {
                        let mut c: Vec<u32> = v[..k].iter().filter(|x| x.0 > rhs - v[k].0).map(|x| x.1).collect();
                        if c.is_empty() {
                            continue;
                        }
                        let all = c.len() == k;
                        c.push(v[k].1);
                        cl.push((c, false));
                        if all {
                            break;
                        }
                    }
                }
            }
            let mut want = vec![0i64; 2 * n];
            for (c, eq) in &cl {
                let k = if c.len() == 2 { 1 } else { (c.len() as i64 - 1) * if *eq { 2 } else { 1 } };
                c.iter().for_each(|&l| want[l as usize] += k);
            }
            for &(a, b) in &edges {
                if a / 2 != b / 2 && bin((a / 2) as usize) && bin((b / 2) as usize) && !cl.iter().any(|(c, _)| c.contains(&a) && c.contains(&b)) {
                    want[a as usize] += 1;
                    want[b as usize] += 1;
                }
            }
            assert_eq!(literal_implications(&p, &p.col_lo, &p.col_up, &edges, &mut Vec::new()), want, "{:?} {:?} {:?} {up:?} {is_int:?} {edges:?}", p.rows, p.row_lo, p.row_up);
        }
    }
}
