//! 試作 `ENOMOTO_MIP_SYMKEEP` (既定は切。親の依頼・利用者の承認、記録は analysis/symkeep_20261209): 元の問題の対称性を前処理の
//! 一番前で検出して保ち、前処理で崩れた対称性を数え、前処理の後の検出に引き継ぐ。
//!
//! - 文字:
//!   - `c`: 前処理の後の最初の検出に、元の群の生成元を種として渡す (今の問題で確かめて通ったものだけ群に入る。PRELCG F の種渡しと同じ口)。
//!   - `d`: 診断。前処理の呼び出し (かけ直しを含む) の入口・前処理の後・検出の後で、元の群の生成元が今の問題で成り立つかを数えて 1 行ずつ出す。
//!     崩れた生成元は、境界・整数性が片側だけ変わったもの (固定・締め) と、行・目的が合わなくなったもの (係数の締め・行の削除・代入など) に分ける。
//!   - `1` は `cd`。
//! - 元の群の検出は PRELCG F と同じ検出・上限 ([`super::sympre::detect_seeded`])。PRELCG F が検出していれば、その生成元を使う。
//! - 列の番号: 前処理は列の番号を保つ (消した列も番号は残り、固定か後処理の手順で値が決まる)。生成元はそのまま今の問題で確かめる。
//!   番号が変わる所 (再スタートの列の詰め・畳み込みなど) では使わない (列の数が違えば確かめない)。
use super::problem::MipProblem;
use std::cell::RefCell;

fn val() -> &'static str {
    env_str!("ENOMOTO_MIP_SYMKEEP").unwrap_or("")
}

/// 使うか (`ENOMOTO_MIP_SYMKEEP` が空・`0`・`off` 以外)
pub(crate) fn on() -> bool {
    !matches!(val(), "" | "0" | "off")
}

/// 文字 `c` があるか (`1` は `cd`)
pub(crate) fn has(c: char) -> bool {
    on() && (val().contains(c) || (val().contains('1') && "cd".contains(c)))
}

#[derive(Default)]
struct State {
    /// 元の問題の生成元 (列の置換)
    gens: Vec<Vec<usize>>,
    /// 元の問題の列の数
    n: usize,
    /// 数えた段の番号 (出力の順)
    k: usize,
    /// 支配の固定のうち元の群が動かす列に当たったもの: [DOMCOL (同一の列を含む、全部を同点とみなす), 双対の固定の同点 (費用 0),
    /// 双対の固定の厳密 (費用が 0 でない), 支配の固定の全部]
    dom: [usize; 4],
    /// 元の群が動かす列の印 (`gens` から作る)
    moved: Vec<bool>,
}

thread_local! {
    static ST: RefCell<State> = RefCell::new(State::default());
}

/// 群の大きさの目安: (生成元の数, 動く列の数, 自明でない軌道の数, 最大の軌道の大きさ)。`free` があれば、自由な列だけで軌道を数える
pub(crate) fn group_stats(n: usize, gens: &[Vec<usize>], free: Option<&[bool]>) -> (usize, usize, usize, usize) {
    let mut par: Vec<usize> = (0..n).collect();
    fn find(p: &mut [usize], mut x: usize) -> usize {
        while p[x] != x {
            p[x] = p[p[x]];
            x = p[x];
        }
        x
    }
    let mut moved = vec![false; n];
    for g in gens.iter().filter(|g| g.len() == n) {
        for j in 0..n {
            if g[j] != j {
                moved[j] = true;
                let (a, b) = (find(&mut par, j), find(&mut par, g[j]));
                if a != b {
                    par[a] = b;
                }
            }
        }
    }
    let mut size = vec![0usize; n];
    for j in 0..n {
        if moved[j] && free.is_none_or(|f| f[j]) {
            let r = find(&mut par, j);
            size[r] += 1;
        }
    }
    let orbits = size.iter().filter(|&&s| s >= 2).count();
    let maxo = size.iter().copied().max().unwrap_or(0);
    let nmoved = (0..n).filter(|&j| moved[j] && free.is_none_or(|f| f[j])).count();
    (gens.len(), nmoved, orbits, maxo)
}

/// 前処理の一番前で元の群を置く (主の求解の最初の前処理の入口で 1 回)
pub(crate) fn set_front(n: usize, gens: Vec<Vec<usize>>) {
    let (g, m, o, mx) = group_stats(n, &gens, None);
    eprintln!("MIP: SYMKEEP front: {g} generators, {m} moved columns, {o} orbits (largest {mx})");
    let mut moved = vec![false; n];
    for g in &gens {
        for j in 0..n {
            if g[j] != j {
                moved[j] = true;
            }
        }
    }
    ST.with(|s| *s.borrow_mut() = State { gens, n, k: 0, dom: [0; 4], moved });
}

/// `d`: 前処理の支配の固定 (`kind` 0 = DOMCOL、1 = 双対の固定) のうち、元の群が動かす列に当たった本数を数える (`tie` は同点の固定か)
pub(crate) fn note_dom(kind: usize, n: usize, fixes: &[(usize, f64)], tie: impl Fn(usize) -> bool) {
    if !has('d') || fixes.is_empty() {
        return;
    }
    ST.with(|s| {
        let mut s = s.borrow_mut();
        if s.n != n {
            return;
        }
        s.dom[3] += fixes.len();
        for &(j, _) in fixes {
            if j < n && s.moved[j] {
                let k = if kind == 0 { 0 } else if tie(j) { 1 } else { 2 };
                s.dom[k] += 1;
            }
        }
    });
}

/// 元の群の生成元 (`c` の種)。列の数が `n` と違えば空
pub(crate) fn seed(n: usize) -> Vec<Vec<usize>> {
    ST.with(|s| {
        let s = s.borrow();
        if s.n == n {
            s.gens.clone()
        } else {
            Vec::new()
        }
    })
}

/// 元の群の生成元のうち、今の問題 `p` で成り立つもの (行・目的・境界・整数性)
pub(crate) fn valid_on(p: &MipProblem) -> Vec<Vec<usize>> {
    let g0 = seed(p.n);
    if g0.is_empty() {
        return Vec::new();
    }
    super::symmetry::verify_generators(p, &g0)
        .into_iter()
        .filter(|g| (0..p.n).all(|j| p.col_lo[g[j]] == p.col_lo[j] && p.col_up[g[j]] == p.col_up[j] && p.is_int[g[j]] == p.is_int[j]))
        .collect()
}

/// `d`: 段 `what` で、元の群の生成元が今の問題で成り立つかを数えて 1 行出す
pub(crate) fn stage(what: &str, p: &MipProblem) {
    if !has('d') {
        return;
    }
    let g0 = seed(p.n);
    if g0.is_empty() {
        return;
    }
    let n = p.n;
    let rows_ok = super::symmetry::verify_generators(p, &g0);
    let key = |g: &Vec<usize>| g.iter().take(64).copied().collect::<Vec<usize>>();
    let rows_ok_keys: std::collections::HashSet<Vec<usize>> = rows_ok.iter().map(key).collect();
    let bnd = |g: &Vec<usize>| (0..n).all(|j| p.col_lo[g[j]] == p.col_lo[j] && p.col_up[g[j]] == p.col_up[j] && p.is_int[g[j]] == p.is_int[j]);
    let (mut ok, mut only_bounds, mut only_rows, mut both) = (0usize, 0usize, 0usize, 0usize);
    let mut valid: Vec<Vec<usize>> = Vec::new();
    for g in &g0 {
        let r = rows_ok_keys.contains(&key(g));
        let b = bnd(g);
        match (r, b) {
            (true, true) => {
                ok += 1;
                valid.push(g.clone());
            }
            (true, false) => only_bounds += 1,
            (false, true) => only_rows += 1,
            (false, false) => both += 1,
        }
    }
    // 片側だけの固定: 固定された列 j で、どれかの生成元の像 g(j) が固定されていないか別の値に固定されたもの
    let fixed = |j: usize| p.col_lo[j] == p.col_up[j];
    let mut asym = 0usize;
    for j in 0..n {
        if fixed(j) && g0.iter().any(|g| g[j] != j && !(fixed(g[j]) && p.col_lo[g[j]] == p.col_lo[j])) {
            asym += 1;
        }
    }
    let free: Vec<bool> = (0..n).map(|j| p.col_lo[j] < p.col_up[j]).collect();
    let (_, m0, o0, mx0) = group_stats(n, &g0, Some(&free));
    let (gv, mv, ov, mxv) = group_stats(n, &valid, Some(&free));
    let (k, dom) = ST.with(|s| {
        let mut s = s.borrow_mut();
        s.k += 1;
        (s.k, s.dom)
    });
    eprintln!(
        "MIP: SYMKEEP stage {k} {what}: {} rows, {} columns ({} free); original generators {} holding {gv} (broken by bounds only {only_bounds}, by rows only {only_rows}, by both {both}); \
         on the free columns the original group moves {m0} in {o0} orbits (largest {mx0}), the holding part moves {mv} in {ov} orbits (largest {mxv}); one-sided fixings {asym}; \
         dominance fixings so far on moved columns: DOMCOL {} dual fixing tie {} strict {} (of all dominance fixings {})",
        p.m,
        n,
        free.iter().filter(|&&f| f).count(),
        g0.len(),
        dom[0],
        dom[1],
        dom[2],
        dom[3],
    );
    let _ = ok;
}
