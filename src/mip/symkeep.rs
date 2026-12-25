//! 試作 `ENOMOTO_MIP_SYMKEEP` (既定は切。親の依頼・利用者の承認、記録は analysis/symkeep_20261209): 元の問題の対称性を前処理の
//! 一番前で検出して保ち、前処理で崩れた対称性を数え、前処理の後の検出に引き継ぐ。
//!
//! - 文字:
//!   - `c`: 前処理の後の最初の検出に、元の群の生成元を種として渡す (今の問題で確かめて通ったものだけ群に入る。PRELCG F の種渡しと同じ口)。
//!   - `d`: 診断。前処理の呼び出し (かけ直しを含む) の入口・前処理の後・検出の後で、元の群の生成元が今の問題で成り立つかを数えて 1 行ずつ出す。
//!     崩れた生成元は、境界・整数性が片側だけ変わったもの (固定・締め) と、行・目的が合わなくなったもの (係数の締め・行の削除・代入など) に分ける。
//!   - `t`: 試し。前処理の支配の固定 (DOMCOL・双対の固定。同点も厳密も) を、元の群が動かす列に当てない (支配の固定を捨てるのは常に安全)。
//!     片側だけの固定のうち、支配の固定から来たものと推論から来たものを分けるため。
//!   - `x`: 前処理の推論の段 (早めのプロービング `quick_probe`・プロービング `probe`・LP によるプロービングと固定 `lpprobe`。[`super::pre_staged`]) で
//!     締めた境界 (固定を含む) を、段の前の問題で成り立っていた元の群の生成元の軌道で広げる ([`before_step`]・[`after_step`])。
//!     正しさ: 段の前の問題 Q で生成元 g が成り立ち (行・目的・境界・整数性がそのまま)、段の締め f が Q から推論で出る (制約から、
//!     LP の固定なら打ち切り値の下で) なら、g(f) も Q から同じに出る (g は Q を Q に写し、目的も変えない)。Q がそれまでの縮約 (支配の固定を
//!     含む) で元の問題と違っていても、Q で g が成り立つことだけを使うので、それまでの縮約の出どころは要らない。
//!     支配の固定・対称性の扱い (orbitope・lex・orbital fixing) の段には当てない。根の終わり・再スタートの前・暫定解の後の固定は、木の問題に
//!     対称性の行があり、固定の出どころ (札) もまだ持たないので、広げない。
//!     広げると下限が上限を越える (Q が実行不能) ときは、その境界は置かない (安全側)。
//!   - `r` (ROWSYMH の段 1 の数え): 守る元の群を、目的を見ない行だけの群 G_row にする (目的を 0 にした写しで検出)。`t` と組むと、
//!     支配の固定 (目的に頼る) を G_row が動かす列に当てない。`x` は打ち切り値に頼る段 (lpprobe) の締めも広げるので、`r` では使わない
//!     (G_row で広げてよいのは行だけから出た固定だけ)。`c` の種は目的込みの確かめで落ちるので、G_row の元は木の群に入らない。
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
    /// `x`: 段ごとの [呼んだ回数, 生成元が成り立った回数, 段が締めた境界, 広げて足した境界 (うち固定), 越えて置かなかった境界]
    ex: Vec<(&'static str, [usize; 6])>,
    /// `x`: [`before_step`]・[`after_step`] にかかった秒の通算 (手間の診断)
    x_secs: f64,
    /// [`valid_idx`] の行の確かめの控え: 確かめたときの行 (係数・左右の辺) と、生成元ごとに行が行に写ったか。
    /// 行が同じなら、行の確かめ (手間の大半) を繰り返さない (列の比べは毎回する)
    rows_memo: Option<RowsMemo>,
}

struct RowsMemo {
    rows: super::problem::Shared<Vec<Vec<(usize, f64)>>>,
    row_lo: Vec<f64>,
    row_up: Vec<f64>,
    /// 生成元ごとに、行が行に写るか (確かめていなければ `None`)
    ok: Vec<Option<bool>>,
}

fn add_x_secs(t: std::time::Instant) {
    let e = t.elapsed().as_secs_f64();
    ST.with(|s| s.borrow_mut().x_secs += e);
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
/// `secs` は検出にかかった秒 (手間の診断)
pub(crate) fn set_front(n: usize, gens: Vec<Vec<usize>>, secs: f64) {
    let (g, m, o, mx) = group_stats(n, &gens, None);
    eprintln!("MIP: SYMKEEP front: {g} generators, {m} moved columns, {o} orbits (largest {mx}) ({secs:.3}s)");
    let mut moved = vec![false; n];
    for g in &gens {
        for j in 0..n {
            if g[j] != j {
                moved[j] = true;
            }
        }
    }
    ST.with(|s| *s.borrow_mut() = State { gens, n, k: 0, dom: [0; 4], moved, ex: Vec::new(), x_secs: 0.0, rows_memo: None });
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

/// `t`: 支配の固定のうち、元の群が動かす列に当たるものを捨てる。捨てた本数を返す
pub(crate) fn filter_dom(n: usize, fixes: &mut Vec<(usize, f64)>) -> usize {
    if !has('t') || fixes.is_empty() {
        return 0;
    }
    ST.with(|s| {
        let s = s.borrow();
        if s.n != n {
            return 0;
        }
        let before = fixes.len();
        fixes.retain(|&(j, _)| j >= n || !s.moved[j]);
        before - fixes.len()
    })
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
    let idx = valid_idx(p);
    ST.with(|s| {
        let s = s.borrow();
        idx.iter().map(|&k| s.gens[k].clone()).collect()
    })
}

/// [`valid_on`] の番号の形 (元の群の生成元の番号)。判定は [`super::symmetry::verify_generators`] (目的・境界・整数性と、行が行に写るか) と
/// 境界・整数性の比べを合わせたものと同じ。行の確かめは、行 (係数・左右の辺) が前に確かめたときと同じなら控え ([`State::rows_memo`]) を使う
/// (列の比べは毎回する)。
pub(crate) fn valid_idx(p: &MipProblem) -> Vec<usize> {
    ST.with(|s| {
        let mut s = s.borrow_mut();
        if s.n != p.n || s.gens.is_empty() {
            return Vec::new();
        }
        // 列の比べ (目的・境界・整数性): 動く列 j と像 g(j) で同じ
        let col_ok = |g: &Vec<usize>| (0..p.n).all(|j| {
            let k = g[j];
            k == j || (p.cost[j] == p.cost[k] && p.col_lo[j] == p.col_lo[k] && p.col_up[j] == p.col_up[k] && p.is_int[j] == p.is_int[k])
        });
        let same_rows = s.rows_memo.as_ref().is_some_and(|m| m.rows == p.rows && m.row_lo == p.row_lo && m.row_up == p.row_up);
        if !same_rows {
            let ng = s.gens.len();
            s.rows_memo = Some(RowsMemo { rows: p.rows.clone(), row_lo: p.row_lo.clone(), row_up: p.row_up.clone(), ok: vec![None; ng] });
        }
        let st = &mut *s;
        let memo = st.rows_memo.as_mut().unwrap();
        let mut out = Vec::new();
        for (k, g) in st.gens.iter().enumerate() {
            if !col_ok(g) {
                continue;
            }
            if *memo.ok[k].get_or_insert_with(|| super::symmetry::rows_map_onto_rows(p, g)) {
                out.push(k);
            }
        }
        out
    })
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
    let rows_ok_keys: crate::fixhash::HashSet<Vec<usize>> = rows_ok.iter().map(key).collect();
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

/// `x`: 段の前の記録 (今の問題で成り立つ元の生成元と、段の前の境界)
pub(crate) struct Before {
    name: &'static str,
    /// 段の前に成り立っていた元の生成元の番号 ([`valid_idx`])
    gens: Vec<usize>,
    lo: Vec<f64>,
    up: Vec<f64>,
}

fn ex_add(name: &'static str, k: usize, v: usize) {
    ST.with(|s| {
        let mut s = s.borrow_mut();
        if let Some(e) = s.ex.iter_mut().find(|e| e.0 == name) {
            e.1[k] += v;
        } else {
            let mut a = [0usize; 6];
            a[k] = v;
            s.ex.push((name, a));
        }
    });
}

/// `x`: 推論の段 `name` の前に呼ぶ。元の群の生成元のうち今の問題で成り立つものがなければ `None`
pub(crate) fn before_step(name: &'static str, p: &MipProblem) -> Option<Before> {
    if !has('x') || has('r') || ST.with(|s| s.borrow().n != p.n || s.borrow().gens.is_empty()) {
        return None;
    }
    let t = std::time::Instant::now();
    ex_add(name, 0, 1);
    let gens = valid_idx(p);
    if gens.is_empty() {
        add_x_secs(t);
        return None;
    }
    ex_add(name, 1, 1);
    let b = Before { name, gens, lo: p.col_lo.clone(), up: p.col_up.clone() };
    add_x_secs(t);
    Some(b)
}

/// `x`: 段の後に呼ぶ。段が締めた境界を、段の前に成り立っていた生成元の軌道で閉じるまで広げる。足した境界の数を返す
pub(crate) fn after_step(b: Before, p: &mut MipProblem) -> usize {
    let t = std::time::Instant::now();
    let r = after_step_body(b, p);
    add_x_secs(t);
    r
}

fn after_step_body(b: Before, p: &mut MipProblem) -> usize {
    let n = p.n;
    if b.lo.len() != n {
        return 0;
    }
    // 生成元を一時的に取り出して使う (広げる間に [`ex_add`] が `ST` を借りるので、借りたままにしない)
    let all = ST.with(|s| {
        let mut s = s.borrow_mut();
        if s.n != n {
            Vec::new()
        } else {
            std::mem::take(&mut s.gens)
        }
    });
    if all.is_empty() {
        return 0;
    }
    let gens: Vec<&Vec<usize>> = b.gens.iter().map(|&k| &all[k]).collect();
    let r = close_bounds(&b, &gens, p);
    ST.with(|s| s.borrow_mut().gens = all);
    r
}

/// [`after_step_body`] の中身: 段が締めた境界を、`gens` (段の前に成り立っていた生成元) の軌道で閉じるまで広げる
fn close_bounds(b: &Before, gens: &[&Vec<usize>], p: &mut MipProblem) -> usize {
    let n = p.n;
    let mut queue: Vec<usize> = (0..n).filter(|&j| p.col_lo[j] > b.lo[j] || p.col_up[j] < b.up[j]).collect();
    ex_add(b.name, 2, queue.len());
    let (mut added, mut fixed, mut crossed) = (0usize, 0usize, 0usize);
    let mut inq = vec![false; n];
    for &j in &queue {
        inq[j] = true;
    }
    while let Some(j) = queue.pop() {
        inq[j] = false;
        let (lj, uj) = (p.col_lo[j], p.col_up[j]);
        for g in gens {
            let k = g[j];
            if k == j {
                continue;
            }
            let (nl, nu) = (p.col_lo[k].max(lj), p.col_up[k].min(uj));
            if nl == p.col_lo[k] && nu == p.col_up[k] {
                continue;
            }
            if nl > nu {
                crossed += 1;
                continue;
            }
            let was_free = p.col_lo[k] < p.col_up[k];
            p.col_lo[k] = nl;
            p.col_up[k] = nu;
            added += 1;
            if was_free && nl == nu {
                fixed += 1;
            }
            if !inq[k] {
                inq[k] = true;
                queue.push(k);
            }
        }
    }
    ex_add(b.name, 3, added);
    ex_add(b.name, 4, fixed);
    ex_add(b.name, 5, crossed);
    added
}

/// `x`: 段ごとの数を 1 行で出す (前処理の後の検出の前に呼ぶ)
pub(crate) fn ex_line() -> Option<String> {
    if !has('x') {
        return None;
    }
    ST.with(|s| {
        let s = s.borrow();
        let parts: Vec<String> = s.ex.iter().map(|(name, a)| format!("{name}: calls {} with holding generators {}, bounds by the step {}, added by the orbits {} (fixings {}), not placed (crossing) {}", a[0], a[1], a[2], a[3], a[4], a[5])).collect();
        Some(format!("{} ({:.3}s)", parts.join("; "), s.x_secs))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 0-1 の点 `x` が問題の行と境界を満たすか
    fn feasible(p: &MipProblem, x: &[f64]) -> bool {
        (0..p.n).all(|j| x[j] >= p.col_lo[j] && x[j] <= p.col_up[j])
            && (0..p.m).all(|i| {
                let a: f64 = p.rows[i].iter().map(|&(j, c)| c * x[j]).sum();
                a >= p.row_lo[i] - 1e-9 && a <= p.row_up[i] + 1e-9
            })
    }

    /// `x` の確かめ: 2 つの同じ形の塊 (列 0..k と k..2k を入れ替える対称性) の乱数の 0-1 問題で、全部の点を並べて、どの点でも 0 (か 1) の
    /// 列を片側の塊だけで固定した「段」の後に軌道で広げ、広げた境界が段の前の問題のどの実行可能点も切らないことを確かめる
    #[test]
    fn expansion_keeps_every_feasible_point_of_the_problem_before_the_step() {
        let mut seed = 12345u64;
        let mut rnd = |m: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % m
        };
        let mut checked = 0;
        for _ in 0..300 {
            let k = 2 + rnd(3) as usize;
            let n = 2 * k;
            // 塊ごとに同じ行 (係数 −2..2、右辺 0..2) と、塊をまたぐ対称な行 (列 j と j + k の和)
            let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let (mut lo, mut up) = (Vec::new(), Vec::new());
            for _ in 0..(1 + rnd(3)) {
                let r: Vec<(usize, f64)> = (0..k).map(|j| (j, rnd(5) as f64 - 2.0)).filter(|&(_, a)| a != 0.0).collect();
                if r.is_empty() {
                    continue;
                }
                let b = rnd(3) as f64;
                for off in [0, k] {
                    rows.push(r.iter().map(|&(j, a)| (j + off, a)).collect());
                    lo.push(f64::NEG_INFINITY);
                    up.push(b);
                }
            }
            if rnd(2) == 0 {
                let j = rnd(k as u64) as usize;
                rows.push(vec![(j, 1.0), (j + k, 1.0)]);
                lo.push(f64::NEG_INFINITY);
                up.push(1.0);
            }
            let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![1.0; n], 0.0, 1.0, vec![true; n], rows, lo, up);
            let g: Vec<usize> = (0..n).map(|j| if j < k { j + k } else { j - k }).collect();
            if super::super::symmetry::verify_generators(&p, std::slice::from_ref(&g)).is_empty() {
                continue;
            }
            let pts: Vec<Vec<f64>> = (0..(1u32 << n)).map(|m| (0..n).map(|j| f64::from((m >> j) & 1)).collect::<Vec<f64>>()).filter(|x| feasible(&p, x)).collect();
            if pts.is_empty() {
                continue;
            }
            // 段: 片側の塊 (列 0..k) だけで、どの実行可能点でも同じ値の列を固定する (推論で出る固定)
            let mut q = p.clone();
            let mut any = false;
            for j in 0..k {
                for v in [0.0, 1.0] {
                    if pts.iter().all(|x| x[j] == v) {
                        q.col_lo[j] = v;
                        q.col_up[j] = v;
                        any = true;
                    }
                }
            }
            if !any {
                continue;
            }
            set_front(n, vec![g.clone()], 0.0);
            let b = Before { name: "test", gens: vec![0], lo: p.col_lo.clone(), up: p.col_up.clone() };
            after_step(b, &mut q);
            for x in &pts {
                assert!((0..n).all(|j| x[j] >= q.col_lo[j] && x[j] <= q.col_up[j]), "an expanded bound cuts a feasible point {x:?}");
            }
            // 広げた後は対称 (像の列も同じ境界)
            assert!((0..n).all(|j| q.col_lo[g[j]] == q.col_lo[j] && q.col_up[g[j]] == q.col_up[j]));
            checked += 1;
        }
        assert!(checked > 20, "too few problems checked ({checked})");
    }

    /// [`valid_idx`] (行の確かめの控えを使う) が、前の形 (毎回 [`super::super::symmetry::verify_generators`] と境界・整数性の比べ) と同じ生成元を
    /// 返すことを、乱数の問題で境界・行・右辺を少しずつ変えながら確かめる (控えが当たる回と外れる回の両方)
    #[test]
    fn valid_idx_matches_full_verification() {
        let mut seed = 777u64;
        let mut rnd = |m: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % m
        };
        let old = |p: &MipProblem, gens: &[Vec<usize>]| -> Vec<Vec<usize>> {
            super::super::symmetry::verify_generators(p, gens)
                .into_iter()
                .filter(|g| (0..p.n).all(|j| p.col_lo[g[j]] == p.col_lo[j] && p.col_up[g[j]] == p.col_up[j] && p.is_int[g[j]] == p.is_int[j]))
                .collect()
        };
        let (mut hits, mut calls) = (0usize, 0usize);
        for _ in 0..200 {
            // 3 つの同じ形の塊 (列 0..k、k..2k、2k..3k) と、塊を入れ替える生成元 (互換 2 本と巡回 1 本)
            let k = 2 + rnd(3) as usize;
            let n = 3 * k;
            let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let (mut lo, mut up) = (Vec::new(), Vec::new());
            for _ in 0..(1 + rnd(3)) {
                let r: Vec<(usize, f64)> = (0..k).map(|j| (j, rnd(5) as f64 - 2.0)).filter(|&(_, a)| a != 0.0).collect();
                if r.is_empty() {
                    continue;
                }
                let b = rnd(3) as f64;
                for off in [0, k, 2 * k] {
                    rows.push(r.iter().map(|&(j, a)| (j + off, a)).collect());
                    lo.push(f64::NEG_INFINITY);
                    up.push(b);
                }
            }
            let mut p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![1.0; n], 0.0, 1.0, vec![true; n], rows, lo, up);
            let sw = |a: usize, b: usize| -> Vec<usize> { (0..n).map(|j| if j / k == a { j - a * k + b * k } else if j / k == b { j - b * k + a * k } else { j }).collect() };
            let cyc: Vec<usize> = (0..n).map(|j| (j + k) % n).collect();
            let gens = vec![sw(0, 1), sw(1, 2), cyc];
            set_front(n, gens.clone(), 0.0);
            for _ in 0..8 {
                // 変え方: 境界を締める (片側だけ・対称に)、行の係数・右辺を変える、何も変えない
                match rnd(5) {
                    0 => {
                        let j = rnd(n as u64) as usize;
                        p.col_up[j] = 0.0;
                    }
                    1 => {
                        let j = rnd(k as u64) as usize;
                        for off in [0, k, 2 * k] {
                            p.col_lo[j + off] = 1.0;
                        }
                    }
                    2 if p.m > 0 => {
                        let i = rnd(p.m as u64) as usize;
                        if let Some(e) = p.rows[i].first_mut() {
                            // 係数だけ変える (行と列のつながりは同じなので、列の向きの表は作り直さなくてよい)
                            e.1 += 1.0;
                        }
                    }
                    3 if p.m > 0 => {
                        let i = rnd(p.m as u64) as usize;
                        p.row_up[i] += 1.0;
                    }
                    _ => {}
                }
                let had = ST.with(|s| s.borrow().rows_memo.as_ref().is_some_and(|m| m.rows == p.rows && m.row_lo == p.row_lo && m.row_up == p.row_up));
                hits += had as usize;
                calls += 1;
                assert_eq!(valid_on(&p), old(&p, &gens));
            }
        }
        assert!(hits > calls / 4 && hits < calls, "the memo should be both used and refreshed ({hits} of {calls})");
    }
}
