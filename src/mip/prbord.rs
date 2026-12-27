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
    if cands.len() < 2 || !(has('s') || has('p') || has('l')) {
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

/// 診断: 数えの 1 行
pub(crate) fn report() -> String {
    let v: Vec<u64> = STATS.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    format!("PRBORD: orders {} candidates {} moved_front {} moved_back {} prev_used {} lcg_used {}", v[0], v[1], v[2], v[3], v[4], v[5])
}

thread_local! {
    /// [`order_changed`] の前の回の控え: 列の境界と、行 (両辺・係数) の指紋の集まり
    static NBR_LAST: std::cell::RefCell<Option<(Vec<f64>, Vec<f64>, crate::fixhash::HashSet<u64>)>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_MIP_PRBNBR` (既定は切、analysis/probeorder_20261227/perm.md): 主の求解の前処理の P の 2 回目以降で、前の回の後に変わった列
/// (境界が変わった列と、中身の変わった行・新しい行に出る列)、その隣 (同じ行に出る列)、残りの順に並べる (同じ組の中は今の順)。
/// `n` を含む値では、並べずに本数だけを出す
pub(super) fn order_changed(p: &super::MipProblem, cols: &mut [usize], verbose: bool, tag: &str) {
    use std::hash::{Hash, Hasher};
    let Some(v) = env_str!("ENOMOTO_MIP_PRBNBR").filter(|v| *v != "0" && *v != "off") else { return };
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
