//! 試作 `ENOMOTO_MIP_ROWSYMH` (段 1: 数えの診断だけ。2026-12-14 から `g` (段 3) だけ既定で入、ほかは切。親 HEAD5 経由の利用者の依頼、記録は analysis/rowsymh_20261210)。
//!
//! 行 (制約) だけを見ると対称で、目的で崩れている対称性を「行だけの群」G_row と呼ぶ。G_row の元 π を実行可能解 x に施した πx は
//! 必ず実行可能で、目的の変化は cᵀ(πx − x) (動いた列だけ)。これを解の改善の近傍に使えるかを、段 1 では数えるだけ (道筋は変えない)。
//! 目的込みの群 G (木の刈りに使う群) とは別に持つ。G_row は刈りには使わない。
//!
//! - `d`: 次を 1 行ずつ出す (`MIP: ROWSYMH ...`)。
//!   - 元の問題 (前処理の前) の G と G_row の大きさと形 (生成元・動く列・軌道・完全オービトープの塊の数と大きさ)。
//!   - 前処理の後の問題 (木の問題、対称性の行を足す前) の G (検出した群) と G_row の大きさと形。
//!   - 前処理の推論の段 (quick_probe・probe・lpprobe) が締めた境界を、段の前に成り立つ元の G・G_row の軌道で閉じたときに増える境界の数
//!     (数えるだけで置かない)。lpprobe は打ち切り値に頼りうるので別に数える。
//!   - 最初の暫定解に施したときの最良の改善の幅: 完全オービトープの塊は割当 (ハンガリー法) で厳密に、残りは生成元の貪欲で。
//!     前処理の後の空間 (G_row の前処理後) と、元の空間 (後処理で戻した解に元の G_row) の両方。元の空間の改善した解が前処理の後の問題に
//!     戻せる (前処理の後の問題で実行可能) かも見る。
use super::problem::MipProblem;
use super::symmetry::{Orbitope, Symmetry};
use std::sync::Mutex;

/// `ENOMOTO_MIP_ROWSYMH` の文字。2026-12-14 から既定は `g` (段 3 の支配のカット、利用者の決定。analysis/rowsymh_20261210 の 9.5 節)。
/// `=0`・`off` で前の形 (全部切)。ほかの文字を指定したときは、その文字だけ (`g` を続けるには `hg` のように書く)
fn letters() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_ROWSYMH", "g")
}

/// 診断 `d` を出すか
pub(crate) fn diag() -> bool {
    letters().is_some_and(|v| v.contains('d'))
}

/// `h` (段 2、ヒューリスティクス、1T・4T 共通): 新しい暫定解が入るたびに (出どころは問わない)、その解に G_row の入れ替え (塊の割当と
/// 生成元の貪欲) を施し、良くなれば暫定解にする ([`improve_point`]・[`push_pending`])。G_row は前処理の後の検出の後に 1 回だけ検出する ([`post`])
pub(crate) fn heur() -> bool {
    letters().is_some_and(|v| v.contains('h') || v.contains('f') || v.contains('b'))
}

/// `g` (段 3、木の刈り、1T・4T 共通、`h` とは別): 木のノードの LP 解 x̂ で破れた支配の不等式 cᵀ(x − τx) ≤ 0 (τ ∈ G_row) を、
/// 大域のカットの行として LP に入れて解き直す ([`dom_separate`]、[`super::solver`] の `dom_round`)。札は支配 (Dom):
/// 全部の最適解で成り立つ (実行可能解の全部ではない) ので、カットのプール・スレッド間の共有・再スタートの持ち越し・サブ MIP の写しには入れず、
/// これを入れた求解の知識は、再スタートの境で持ち越さない (子の木はこのカットを使わない)。正しさの議論は analysis/rowsymh_20261210/README.md 9 節
pub(crate) fn dom_cuts() -> bool {
    letters().is_some_and(|v| v.contains('g'))
}

/// `b` (`h` を含む): 塊の割当の費用に、塊に付いて一緒に動く行列の外の列 (連続列・整数列) の費用も入れて、割当を厳密にする
/// ([`attachments`]・[`best_assignment_att`])。付いて動く列の形がそろわない塊は、今の形 (行列の中の列だけ) のまま
pub(crate) fn block_exact() -> bool {
    letters().is_some_and(|v| v.contains('b'))
}

/// `f` (4T の根の FJ のスレッドだけの追加、`h` を含む): FJ・Local-MIP の中で、入れ替えた解を次の始点 (Local-MIP の始点) にも使う
pub(crate) fn fj_restart() -> bool {
    letters().is_some_and(|v| v.contains('f'))
}

thread_local! {
    /// `h`: 暫定解の受け取りの中で入れ替えて良くなった解 (受け取りの終わりで受け取り直す)
    static PENDING: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
}

/// `h`: 暫定解 `x` (空間 `p`) を入れ替えて良くなれば、受け取り直す解として控える
pub(crate) fn push_pending(p: &MipProblem, x: &[f64]) {
    if let Some(y) = improve_point(p, x) {
        PENDING.with(|c| *c.borrow_mut() = Some(y));
    }
}

/// `h`: 控えた解を取り出す
pub(crate) fn take_pending() -> Option<Vec<f64>> {
    PENDING.with(|c| c.borrow_mut().take())
}

/// [`heur`] の材料: 木の問題の列の数、G_row の生成元と逆元 (動く列の表つき)、完全オービトープの塊
struct Heur {
    n: usize,
    /// (置換, 動く列)
    perms: Vec<(Vec<usize>, Vec<usize>)>,
    orbs: Vec<Orbitope>,
    /// `b`: 塊ごとの、位置ごとの付いて動く列 ([`attachments`]。形がそろわなければ `None`)
    atts: Vec<Option<Vec<Vec<usize>>>>,
    /// `g`: 検出した問題 (前処理の後、対称性の行を足す前) の目的・行・境界 (木の問題がこれの部分か確かめる [`dom_base_ok`])
    base: Option<std::sync::Arc<MipProblem>>,
    /// `g`: `perms` のうち、`base` の行と境界を保つと確かめたもの
    perm_ok: Vec<bool>,
    /// `g`: `orbs` のうち、隣の列の入れ替えが全部 `base` の行と境界を保つと確かめたもの (任意の並べ替えが G_row の元)
    orb_ok: Vec<bool>,
}

/// `g`: 置換 `g` が問題 `p` の行 (目的は見ない) と列の境界・整数性を保つか
fn perm_keeps_rows(p: &MipProblem, g: &[usize]) -> bool {
    g.len() == p.n
        && (0..p.n).all(|j| {
            let k = g[j];
            k < p.n && p.col_lo[j] == p.col_lo[k] && p.col_up[j] == p.col_up[k] && p.is_int[j] == p.is_int[k]
        })
        && super::symmetry::rows_map_onto_rows(p, g)
}

static HEUR: crate::solve_id::Slots<Option<std::sync::Arc<Heur>>> = crate::solve_id::Slots::new(|| None);

/// [`heur`] の数え: [呼んだ回数, 良くなった回数, 塊の割当が効いた回数, 貪欲で当てた回数]
static HEUR_N: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

/// 前の求解の置換と、控えた従属な等式を捨てる。残っていれば真 ([`super::solvestate::begin`])
pub(crate) fn clear() -> bool {
    if let Ok(mut d) = DEP_ROWS.write() {
        d.clear();
    }
    PENDING.with(|c| c.borrow_mut().take());
    HEUR.write().is_ok_and(|mut w| w.take().is_some())
}

fn heur_set(p: &MipProblem, gens: Vec<Vec<usize>>) {
    let h = heur_build(p, gens, dom_cuts());
    for c in &HEUR_N {
        c.store(0, std::sync::atomic::Ordering::Relaxed);
    }
    if let Ok(mut d) = DEP_ROWS.write() {
        d.clear();
    }
    if let Ok(mut w) = HEUR.write() {
        *w = h.map(std::sync::Arc::new);
    }
}

/// `ENOMOTO_MIP_FINALDROP` ([`super::finaldrop`]): 置換の表と控えた従属な等式を、列を詰めた問題 `q` の番号で作り直す。
/// 置換は残す列に制限し、残す列と落とす列を入れ替えるものは捨てる
/// (`done`: 同じ列で詰め終えた問題の組、[`super::squeeze_fixed`])
pub(crate) fn renumber(q: &MipProblem, c: &super::finaldrop::Cols, done: &[(&MipProblem, &MipProblem)]) {
    if HEUR.read().map_or(true, |h| h.as_ref().is_none_or(|h| h.n != c.map.len())) {
        return;
    }
    // 古い表は写しながら放す (置換 1 本が列の数の長さなので、両方を持つと neos-827175 で 60 MB 増える)
    let Some(h) = HEUR.write().ok().and_then(|mut w| w.take()) else { return };
    let row = |r: &DepRow| -> DepRow {
        let (v, k) = c.row(&r.0);
        (v, r.1 - k, r.2 - k)
    };
    let dep: Vec<(Vec<DepRow>, Vec<DepRow>)> = DEP_ROWS.read().map(|d| d.iter().map(|(a, b)| (a.iter().map(row).collect(), b.iter().map(row).collect())).collect()).unwrap_or_default();
    let base = h.base.as_ref().map(|b| super::squeeze_fixed(b, 0.0, c.keep, c.map, c.base, done));
    let perms = std::sync::Arc::try_unwrap(h).map_or_else(|h| h.perms.clone(), |h| h.perms);
    // 対合でない置換は逆元を続けて持つ ([`heur_build`]) ので、逆元は飛ばして渡す
    let mut gens: Vec<Vec<usize>> = Vec::new();
    let mut it = perms.into_iter();
    while let Some((g, moved)) = it.next() {
        if !moved.iter().all(|&j| g[g[j]] == j) {
            it.next();
        }
        gens.extend(c.perm(&g));
    }
    let new = heur_build(base.as_ref().unwrap_or(q), gens, dom_cuts());
    if let Ok(mut w) = HEUR.write() {
        *w = new.map(std::sync::Arc::new);
    }
    if let Ok(mut d) = DEP_ROWS.write() {
        *d = dep;
    }
}

/// [`Heur`] を作る (`dom`: `g` の確かめもする)。生成元がなければ `None`
fn heur_build(p: &MipProblem, gens: Vec<Vec<usize>>, dom: bool) -> Option<Heur> {
    if gens.is_empty() {
        return None;
    }
    let orbs = orbitopes(p, &gens);
    let mut perms = Vec::new();
    for g in gens {
        let mut inv = vec![0; g.len()];
        for (j, &k) in g.iter().enumerate() {
            inv[k] = j;
        }
        let moved: Vec<usize> = (0..g.len()).filter(|&j| g[j] != j).collect();
        let invol = moved.iter().all(|&j| g[g[j]] == j);
        if invol {
            perms.push((g, moved));
        } else {
            perms.push((g, moved.clone()));
            perms.push((inv, moved));
        }
    }
    let atts: Vec<Option<Vec<Vec<usize>>>> = orbs.iter().map(|o| if block_exact() { attachments(p.n, o) } else { None }).collect();
    // `g`: カットは誤れば最適解を切るので、使う置換を全部ここで確かめ直す (生成元は検出で確かめ済みだが、塊の並べ替えは隣の入れ替えを確かめる)
    let (base, perm_ok, orb_ok) = if dom {
        let perm_ok: Vec<bool> = perms.iter().map(|(g, _)| perm_keeps_rows(p, g)).collect();
        let orb_ok: Vec<bool> = orbs
            .iter()
            .map(|o| {
                let s = o.vars[0].len();
                (1..s).all(|c| {
                    let sw = if o.local {
                        let mut v: Vec<usize> = (0..p.n).collect();
                        for row in &o.vars {
                            v[row[c - 1]] = row[c];
                            v[row[c]] = row[c - 1];
                        }
                        Some(v)
                    } else {
                        o.transposition(c - 1, c)
                    };
                    sw.is_some_and(|v| perm_keeps_rows(p, &v))
                })
            })
            .collect();
        (Some(std::sync::Arc::new(p.clone())), perm_ok, orb_ok)
    } else {
        (None, Vec::new(), Vec::new())
    };
    Some(Heur { n: p.n, perms, orbs, atts, base, perm_ok, orb_ok })
}

/// `h`: 解 `x` (問題 `p` の空間。列の数が G_row を検出した木の問題と同じときだけ) に G_row の入れ替えを施し、目的が良くなれば
/// その解を返す (塊の割当、そのあと生成元の貪欲を良くなる限り)。入れ替えは G_row の元なので、前処理の後の問題の行と境界を保つ
/// (木の問題に G で足した対称性の行には反しうる。暫定解の受け取りの正準化に任せる)
pub(crate) fn improve_point(p: &MipProblem, x: &[f64]) -> Option<Vec<f64>> {
    let h = HEUR.read().ok()?.clone()?;
    if h.n != p.n || x.len() != p.n {
        return None;
    }
    use std::sync::atomic::Ordering::Relaxed;
    HEUR_N[0].fetch_add(1, Relaxed);
    let mut y = x.to_vec();
    let z0 = p.objective(&y);
    let tol = |z: f64| 1e-9 * z.abs().max(1.0);
    let mut assign = 0u64;
    for (oi, o) in h.orbs.iter().enumerate() {
        let before = p.objective(&y);
        let found = match h.atts.get(oi).and_then(|a| a.as_ref()) {
            Some(att) => best_assignment_att(p, o, att, &y),
            None => best_assignment(p, o, &y),
        };
        if let Some(perm) = found {
            let mut w = y.clone();
            apply(&perm, &mut w);
            if p.objective(&w) < before - tol(before) {
                y = w;
                assign += 1;
            }
        }
    }
    let mut greedy = 0u64;
    let mut z = p.objective(&y);
    for _ in 0..100 {
        let mut any = false;
        for (g, moved) in &h.perms {
            let d: f64 = moved.iter().map(|&j| (p.cost[g[j]] - p.cost[j]) * y[j]).sum();
            if d < -tol(z) {
                let old: Vec<f64> = moved.iter().map(|&j| y[j]).collect();
                for (k, &j) in moved.iter().enumerate() {
                    y[g[j]] = old[k];
                }
                z += d;
                greedy += 1;
                any = true;
            }
        }
        if !any {
            break;
        }
    }
    let z1 = p.objective(&y);
    if z1 < z0 - tol(z0) {
        HEUR_N[1].fetch_add(1, Relaxed);
        HEUR_N[2].fetch_add(assign, Relaxed);
        HEUR_N[3].fetch_add(greedy, Relaxed);
        Some(y)
    } else {
        None
    }
}

thread_local! {
    /// `h`: このスレッドの FJ・Local-MIP が回る問題の列が、G_row を検出した問題の列と同じ (番号・尺度とも) か。呼び手 (根の FJ のスレッド) が置く
    static SPACE_OK: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `h`: 列の空間が G_row と同じ (`ok`) として `f` を回す (FJ・Local-MIP の中で入れ替えた解を次の始点にしてよいか)
pub(crate) fn with_space<T>(ok: bool, f: impl FnOnce() -> T) -> T {
    let old = SPACE_OK.with(|c| c.replace(ok));
    let r = f();
    SPACE_OK.with(|c| c.set(old));
    r
}

/// `h`: このスレッドの FJ・Local-MIP の問題 `p` で、入れ替えを施してよいか (呼び手が同じ空間と言い、列の数も同じ)
pub(crate) fn space_ok(p: &MipProblem) -> bool {
    fj_restart() && SPACE_OK.with(|c| c.get()) && HEUR.read().ok().and_then(|h| h.as_ref().map(|h| h.n == p.n)).unwrap_or(false)
}

/// 診断 `t` (段 3 の前の数え、解き方は変えない): 木の各ノードの最初の LP 解 x̂ で、目的で崩れる行の対称性の不等式
/// cᵀ(x̂ − τx̂) ≤ 0 が破れるか (τ は G_row の生成元・逆元と、完全オービトープの塊の割当で一番破れるもの) を数え、
/// 破れたノードがどう閉じたか (下界で刈った・分枝した・ほか) と重み (0.5^深さ) を深さ別に溜める ([`tree_line`])
pub(crate) fn tree_diag() -> bool {
    letters().is_some_and(|v| v.contains('t'))
}

const TD: usize = 24;

#[derive(Default)]
struct TreeDiag {
    /// 深さ別 (TD − 1 以上はまとめる): [取り出したノード, LP 解を見たノード, 破れたノード]
    n: [[u64; 3]; TD],
    /// 重み (0.5^深さ) の和: [取り出したノード, LP 解を見たノード, 破れたノード, 破れて下界で刈った, 破れて分枝した, 破れてほかで閉じた]
    w: [f64; 6],
    /// 破れたノードの閉じ方の数: [下界で刈った, 分枝した, ほか]
    how: [u64; 3],
    /// 破れの最大と和 (|cᵀx̂| と 1 の大きい方で割る)
    max_v: f64,
    sum_v: f64,
    /// 分離の秒の和と、試した τ の数
    secs: f64,
    tried: u64,
}

static TREE: Mutex<Option<TreeDiag>> = Mutex::new(None);

fn tree_with(f: impl FnOnce(&mut TreeDiag)) {
    if let Ok(mut g) = TREE.lock() {
        f(g.get_or_insert_with(TreeDiag::default));
    }
}

/// `t`: ノードを取り出した (深さ `depth`)
pub(crate) fn tree_node(depth: usize) {
    tree_with(|t| {
        t.n[depth.min(TD - 1)][0] += 1;
        t.w[0] += crate::mip::half_pow(depth.min(1000) as i32);
    });
}

/// `t`: ノードの最初の LP 解 `x` (木の問題 `p` の空間) で、破れの一番大きい τ の破れ (|cᵀx| と 1 の大きい方で割ったもの) を返す。破れなければ 0
pub(crate) fn tree_probe(p: &MipProblem, x: &[f64]) -> f64 {
    let Some(h) = HEUR.read().ok().and_then(|h| h.clone()) else { return 0.0 };
    if h.n != p.n || x.len() < p.n {
        return 0.0;
    }
    let t0 = std::time::Instant::now();
    let z: f64 = (0..p.n).map(|j| p.cost[j] * x[j]).sum();
    let scale = z.abs().max(1.0);
    let mut best = 0.0f64;
    let mut tried = 0u64;
    for (g, moved) in &h.perms {
        tried += 1;
        let v: f64 = moved.iter().map(|&j| (p.cost[j] - p.cost[g[j]]) * x[j]).sum();
        best = best.max(v);
    }
    for o in &h.orbs {
        if let Some(t) = best_assignment(p, o, &x[..p.n]) {
            tried += 1;
            let v: f64 = (0..p.n).filter(|&j| t[j] != j).map(|j| (p.cost[j] - p.cost[t[j]]) * x[j]).sum();
            best = best.max(v);
        }
    }
    let rel = if best > 1e-6 * scale { best / scale } else { 0.0 };
    let secs = t0.elapsed().as_secs_f64();
    tree_with(|t| {
        t.secs += secs;
        t.tried += tried;
    });
    rel
}

/// `t`: LP 解を見たノードが閉じた。`viol` は [`tree_probe`] の値、`how` は 0 = 下界で刈った、1 = 分枝した、2 = ほか
pub(crate) fn tree_close(depth: usize, viol: f64, how: usize) {
    tree_with(|t| {
        let d = depth.min(TD - 1);
        let w = crate::mip::half_pow(depth.min(1000) as i32);
        t.n[d][1] += 1;
        t.w[1] += w;
        if viol > 0.0 {
            t.n[d][2] += 1;
            t.w[2] += w;
            t.w[3 + how] += w;
            t.how[how] += 1;
            t.max_v = t.max_v.max(viol);
            t.sum_v += viol;
        }
    });
}

/// `t`: 木の数えの 1 行 (空にする)
pub(crate) fn tree_line() -> Option<String> {
    let t = TREE.lock().ok()?.take()?;
    let nodes: u64 = t.n.iter().map(|a| a[0]).sum();
    let seen: u64 = t.n.iter().map(|a| a[1]).sum();
    let viol: u64 = t.n.iter().map(|a| a[2]).sum();
    let by_depth: Vec<String> = (0..TD).filter(|&d| t.n[d][1] > 0).map(|d| format!("{d}{}:{}/{}", if d == TD - 1 { "+" } else { "" }, t.n[d][2], t.n[d][1])).collect();
    Some(format!(
        "MIP: ROWSYMH tree: nodes {nodes} with LP {seen} violated {viol}; weight total {:.6e} with LP {:.6e} violated {:.6e} (pruned by bound {:.6e}, branched {:.6e}, other {:.6e}); \
         violated closed by bound {} branched {} other {}; violation max {:.3e} mean {:.3e}; separation {:.3}s for {} taus; by depth violated/with LP [{}]",
        t.w[0], t.w[1], t.w[2], t.w[3], t.w[4], t.w[5], t.how[0], t.how[1], t.how[2], t.max_v, if viol > 0 { t.sum_v / viol as f64 } else { 0.0 }, t.secs, t.tried, by_depth.join(" ")
    ))
}

/// `g` の数え: [木の問題を確かめて使えた解き手, 使えなかった解き手, 分離のラウンド, 入れたカット, 試した τ, カットを入れて分枝せずに閉じたノード (下界・実行不能・整数解),
/// カットを入れて分枝したノード, 分離の秒 (マイクロ秒)]
static DOM_N: [std::sync::atomic::AtomicU64; 8] = [const { std::sync::atomic::AtomicU64::new(0) }; 8];

/// `g` の数えを足す
pub(crate) fn dom_count(k: usize, v: u64) {
    DOM_N[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// `g`: 木の問題 `p` が、G_row を検出した問題 (`base`) の部分か (列の数・目的・整数性が同じ、列の境界と最初の `base.m` 行の境界が
/// 同じか締まっていて、その行の中身が同じ)。そうでなければカットを作らない (列の意味が変わった恐れ)
pub(crate) fn dom_base_ok(p: &MipProblem) -> bool {
    let h = HEUR.read().ok().and_then(|h| h.clone());
    let mut ok = h.as_ref().is_some_and(|h| base_ok_in(h, p));
    let mut why = String::new();
    if !ok && (domrowmap() || env_str!("ENOMOTO_MIP_LOG").is_some()) {
        let r = h.as_ref().ok_or("no generators".to_string()).and_then(|h| base_ok_dropped(h, p, &DEP_ROWS.read().map(|d| d.clone()).unwrap_or_default()));
        ok = domrowmap() && r.is_ok();
        why = r.map_or_else(|e| e, |r| r.0);
    }
    if !why.is_empty() && env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP: ROWSYMH dom base: row numbers differ or not a part; {why} (ENOMOTO_MIP_DOMROWMAP {}): {}", domrowmap(), if ok { "usable" } else { "not usable" });
    }
    dom_count(if ok { 0 } else { 1 }, 1);
    ok
}

/// `ENOMOTO_MIP_DOMROWMAP` (既定で入、`0`・`off` で切 = 前の動き。analysis/domcutfix_20261223): G_row の検出の後で行が外れて番号がずれた木の
/// 問題でも、外れた行が残りから出ると確かめられれば支配のカットを使う ([`base_ok_dropped`])。2026-12-23 に利用者の承認で既定にした:
/// P58 の時間の比は 1T 0.992・4T 1.000 で中立、従属な等式を消した後に支配のカットが使えなくなっていた misc07 は 1T の秒が 0.65
fn domrowmap() -> bool {
    env_def!("ENOMOTO_MIP_DOMROWMAP", "1").is_some()
}

/// 行 (係数・左の辺・右の辺)
type DepRow = (Vec<(usize, f64)>, f64, f64);

/// G_row の検出の後に従属な等式として消した行 ([`note_dependent`])。検出のたびに空にする ([`heur_set`])。
/// 1 件 = `depdrop_struct` の 1 回分の (消した行, そのとき残した等式の全部)
static DEP_ROWS: crate::solve_id::Slots<Vec<(Vec<DepRow>, Vec<DepRow>)>> = crate::solve_id::Slots::new(Vec::new);

/// `DEPDROP=sa` ([`super::solver::depdrop_struct`]) が問題 `p` から消す行 (`drop[i]`) と、残す等式を控える (消す行は右辺も含めて残す等式の一次結合)。
/// G_row を検出した問題と列の数・目的・整数性が同じときだけ (別の問題の行を取り違えない)
pub(crate) fn note_dependent(p: &MipProblem, drop: &[bool]) {
    if !dom_cuts() || !(domrowmap() || env_str!("ENOMOTO_MIP_LOG").is_some()) {
        return;
    }
    let same = HEUR.read().ok().and_then(|h| h.clone()).and_then(|h| h.base.clone()).is_some_and(|b| b.n == p.n && b.cost == p.cost && b.is_int == p.is_int);
    if let (true, Ok(mut d)) = (same, DEP_ROWS.write()) {
        let take = |f: &dyn Fn(usize) -> bool| (0..p.m).filter(|&i| f(i)).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect::<Vec<_>>();
        d.push((take(&|i| drop[i]), take(&|i| !drop[i] && p.row_lo[i] == p.row_up[i])));
    }
}

/// 行の中身 (列・係数のビット列) から番号を引く表
struct RowIndex(crate::fixhash::HashMap<u64, Vec<usize>>);

impl RowIndex {
    fn key(r: &[(usize, f64)]) -> u64 {
        use std::hash::{Hash, Hasher};
        let mut h = std::collections::hash_map::DefaultHasher::new();
        for &(j, v) in r {
            (j, v.to_bits()).hash(&mut h);
        }
        h.finish()
    }
    fn new<'a>(rows: impl Iterator<Item = &'a [(usize, f64)]>) -> Self {
        let mut m: crate::fixhash::HashMap<u64, Vec<usize>> = crate::fixhash::HashMap::default();
        for (i, r) in rows.enumerate() {
            m.entry(Self::key(r)).or_default().push(i);
        }
        RowIndex(m)
    }
    fn get(&self, r: &[(usize, f64)]) -> &[usize] {
        self.0.get(&Self::key(r)).map_or(&[], |v| v.as_slice())
    }
}

/// `ENOMOTO_MIP_DOMROWMAP`: 木の問題 `p` の実行可能な点が全部、G_row を検出した問題 (`base`) でも実行可能か。列の境界と整数性は直に比べ、
/// `base` の行ごとに次のどれかを求める (行の番号・順は見ない)。どれでもなければ使わない。
/// 1. 同じ中身で、両辺が同じか締まった行が `p` にある。
/// 2. `p` の列の境界だけで成り立つ ([`row_by_bounds`]、`orbpp_reprobe` が外す行)。
/// 3. 従属な等式として消したと控えてあり (`dep`)、そのとき残した等式の全部が 1・2、またはそれより後の控えの 3 で成り立つ。
///    控えは後のものから順に確かめ、相手には後の控えだけを使うので、消えた行どうしが互いを根拠にすることはない。
/// 正しさ (analysis/rowsymh_20261210 の 9.3 節、analysis/domcutfix_20261223 の 2 節): 支配の不等式は `base` の最適解の全部で成り立つ。`p` が
/// `base` の部分で、`base` の最適解を 1 つ以上含む (対称性の固定などが今までどおり保つ) ので、木の最適値は変わらない。
/// 戻り値は、使えるなら (内訳, `p` に残っていない `base` の行)、使えないなら理由
fn base_ok_dropped(h: &Heur, p: &MipProblem, dep: &[(Vec<DepRow>, Vec<DepRow>)]) -> Result<(String, Vec<usize>), String> {
    let Some(b) = h.base.as_ref() else { return Err("no generators".into()) };
    if p.n != b.n || p.cost != b.cost || p.is_int != b.is_int {
        return Err("columns or objective changed".into());
    }
    if (0..p.n).any(|j| !(p.col_lo[j] >= b.col_lo[j] && p.col_up[j] <= b.col_up[j])) {
        return Err("a column bound is wider".into());
    }
    if !h.perm_ok.iter().chain(&h.orb_ok).any(|&o| o) {
        return Err("no verified permutation".into());
    }
    let pi = RowIndex::new(p.rows.iter().map(|r| r.as_slice()));
    let in_p = |r: &[(usize, f64)], lo: f64, up: f64| pi.get(r).iter().any(|&k| p.rows[k] == r && p.row_lo[k] >= lo && p.row_up[k] <= up);
    // 控えた従属な行のうち、残した等式が全部成り立つもの (後の控えから)
    let mut dep_ok: Vec<&DepRow> = Vec::new();
    for (gone, kept) in dep.iter().rev() {
        let di = RowIndex::new(dep_ok.iter().map(|d| d.0.as_slice()));
        if kept.iter().all(|(r, lo, up)| in_p(r, *lo, *up) || row_by_bounds(p, r, *lo, *up) || di.get(r).iter().any(|&k| dep_ok[k].0 == *r && dep_ok[k].1 >= *lo && dep_ok[k].2 <= *up)) {
            dep_ok.extend(gone);
        }
    }
    let di = RowIndex::new(dep_ok.iter().map(|d| d.0.as_slice()));
    let (mut by_bounds, mut by_dep, mut changed) = (0usize, 0usize, 0usize);
    let mut gone = Vec::new();
    for i in 0..b.m {
        let (r, lo, up) = (&b.rows[i], b.row_lo[i], b.row_up[i]);
        if in_p(r, lo, up) {
            continue;
        }
        gone.push(i);
        if row_by_bounds(p, r, lo, up) {
            by_bounds += 1;
        } else if di.get(r).iter().any(|&k| dep_ok[k].0 == *r && dep_ok[k].1 >= lo && dep_ok[k].2 <= up) {
            by_dep += 1;
        } else {
            changed += 1;
        }
    }
    let text = format!("{} rows detected, {} in the tree problem: dropped by the bounds {by_bounds}, dependent {by_dep}, changed {changed}", b.m, p.m);
    if changed > 0 {
        return Err(text);
    }
    Ok((format!("{text}; permutations {}, orbitopes {}", h.perm_ok.iter().filter(|&&o| o).count(), h.orb_ok.iter().filter(|&&o| o).count()), gone))
}

/// 行が `p` の列の境界だけで成り立つか。許容は置かず、活動量の丸めの誤差の上限を外側に足して厳しい側で判定する
/// (積と和の誤差は `mul_add` と 2 項の和の誤差の式で求めるので、整数のデータのように誤差のない計算では、ちょうど等しい行も通る)
fn row_by_bounds(p: &MipProblem, row: &[(usize, f64)], rlo: f64, rup: f64) -> bool {
    // Σ a_j·(境界) と、その誤差の絶対値の上限
    let act = |upper: bool| {
        let (mut s, mut e) = (0.0f64, 0.0f64);
        for &(j, a) in row {
            let b = if (a > 0.0) == upper { p.col_up[j] } else { p.col_lo[j] };
            let t = a * b;
            let n = s + t;
            let bb = n - s;
            e += a.mul_add(b, -t).abs() + ((s - (n - bb)) + (t - bb)).abs();
            s = n;
        }
        (s, e * (1.0 + 1e-6))
    };
    let side = |upper: bool, rhs: f64| {
        let (s, e) = act(upper);
        let d = if upper { rhs - s } else { s - rhs };
        // e = 0 なら s は正確。そうでなければ d の計算の丸めも足す
        (s + e).is_finite() && if e == 0.0 { d >= 0.0 } else { d >= e + f64::EPSILON * (s.abs() + rhs.abs()) }
    };
    (rup == f64::INFINITY || side(true, rup)) && (rlo == f64::NEG_INFINITY || side(false, rlo))
}

/// 診断 `ENOMOTO_MIP_DOMROWMAP_CHECK=1` (fuzz 用): 木の問題 `p` で実行可能と受け取った解 `x` が、G_row を検出した問題の行のうち `p` に残っていない行も
/// 満たすかを確かめる。破れていれば印字して終了コード 97 で終わる。カットを使える ([`base_ok_dropped`]) 問題だけで見る
pub(crate) fn rowmap_check(p: &MipProblem, x: &[f64], tol: f64) {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*ON.get_or_init(|| domrowmap() && env_str!("ENOMOTO_MIP_DOMROWMAP_CHECK").is_some()) {
        return;
    }
    let Some(h) = HEUR.read().ok().and_then(|h| h.clone()) else { return };
    let Ok((text, gone)) = base_ok_dropped(&h, p, &DEP_ROWS.read().map(|d| d.clone()).unwrap_or_default()) else { return };
    let (Some(b), false) = (h.base.as_ref(), gone.is_empty()) else { return };
    let mut worst = 0.0f64;
    for &i in &gone {
        let act: f64 = b.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
        // 従属な等式は残した等式の一次結合なので、許容は行の大きさに合わせる
        let sc = 1.0 + b.rows[i].iter().map(|&(j, a)| (a * x[j]).abs()).sum::<f64>();
        worst = worst.max((b.row_lo[i] - act).max(act - b.row_up[i]) / sc);
    }
    eprintln!("DOMROWMAP CHECK: {} missing rows, worst relative violation {worst:.1e} ({text})", gone.len());
    if worst > 10.0 * tol {
        eprintln!("DOMROWMAP CHECK: VIOLATED");
        std::process::exit(97);
    }
}

fn base_ok_in(h: &Heur, p: &MipProblem) -> bool {
    (|| {
        let b = h.base.as_ref()?;
        let same = p.n == b.n
            && p.m >= b.m
            && p.cost == b.cost
            && p.is_int == b.is_int
            && (0..p.n).all(|j| p.col_lo[j] >= b.col_lo[j] && p.col_up[j] <= b.col_up[j])
            && (0..b.m).all(|i| p.row_lo[i] >= b.row_lo[i] && p.row_up[i] <= b.row_up[i] && p.rows[i] == b.rows[i]);
        Some(same && (h.perm_ok.iter().any(|&o| o) || h.orb_ok.iter().any(|&o| o)))
    })()
    .unwrap_or(false)
}

/// `g`: LP 解 `x` (木の問題の空間。呼び手が [`dom_base_ok`] で確かめた) で破れる支配の不等式 Σ_j (c_j − c_{τ(j)}) x_j ≤ 0 を、
/// 破れの大きい順に `max` 本まで返す (係数は列の番号の順、右辺は 0)。τ は確かめた生成元とその逆元、確かめた完全オービトープの塊の割当
/// (ハンガリー法で cᵀ(x − τx) を最大にする並べ替え)。破れは |cᵀx| と 1 の大きい方の 1e-6 倍を超え、かつ係数の長さで割って 1e-6 を超えるものだけ
pub(crate) fn dom_separate(x: &[f64], max: usize) -> Vec<(Vec<(usize, f64)>, f64)> {
    let Some(h) = HEUR.read().ok().and_then(|h| h.clone()) else { return Vec::new() };
    let t0 = std::time::Instant::now();
    let (out, tried) = dom_separate_in(&h, x, max);
    dom_count(4, tried);
    dom_count(7, (t0.elapsed().as_secs_f64() * 1e6) as u64);
    out
}

fn dom_separate_in(h: &Heur, x: &[f64], max: usize) -> (Vec<(Vec<(usize, f64)>, f64)>, u64) {
    let Some(b) = h.base.as_ref() else { return (Vec::new(), 0) };
    let n = b.n;
    if x.len() < n {
        return (Vec::new(), 0);
    }
    let c = &b.cost;
    let z: f64 = (0..n).map(|j| c[j] * x[j]).sum();
    let thr = 1e-6 * z.abs().max(1.0);
    let mut tried = 0u64;
    let mut found: Vec<(f64, Vec<(usize, f64)>)> = Vec::new();
    let mut take = |g: &[usize], moved: &mut dyn Iterator<Item = usize>| {
        let mut coefs: Vec<(usize, f64)> = moved.filter_map(|j| {
            let a = c[j] - c[g[j]];
            (a != 0.0).then_some((j, a))
        }).collect();
        let v: f64 = coefs.iter().map(|&(j, a)| a * x[j]).sum();
        if v > thr && !coefs.is_empty() {
            let norm = coefs.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt();
            if v / norm > 1e-6 {
                coefs.sort_by_key(|&(j, _)| j);
                found.push((v / norm, coefs));
            }
        }
    };
    for (k, (g, moved)) in h.perms.iter().enumerate() {
        if !h.perm_ok[k] {
            continue;
        }
        tried += 1;
        take(g, &mut moved.iter().copied());
    }
    for (k, o) in h.orbs.iter().enumerate() {
        if !h.orb_ok[k] {
            continue;
        }
        if let Some(t) = best_assignment(b, o, &x[..n]) {
            tried += 1;
            take(&t, &mut (0..n).filter(|&j| t[j] != j));
        }
    }
    found.sort_by(|a, b| b.0.total_cmp(&a.0));
    found.dedup_by(|a, b| a.1 == b.1);
    found.truncate(max);
    (found.into_iter().map(|(_, r)| (r, 0.0)).collect(), tried)
}

/// `g` の数えの 1 行 (空にする。使っていなければ `None`)
pub(crate) fn dom_line() -> Option<String> {
    use std::sync::atomic::Ordering::Relaxed;
    let n: Vec<u64> = DOM_N.iter().map(|c| c.swap(0, Relaxed)).collect();
    (n[0] + n[1] > 0).then(|| {
        format!(
            "MIP: ROWSYMH dom: solvers usable {} not usable {}; rounds {} cuts {} taus tried {}; nodes with cuts closed without branching {} branched {}; separation {:.3}s",
            n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7] as f64 * 1e-6
        )
    })
}

/// `h` の数えの 1 行 (G_row がなければ `None`)
pub(crate) fn heur_line() -> Option<String> {
    let h = HEUR.read().ok()?.clone()?;
    use std::sync::atomic::Ordering::Relaxed;
    let n: Vec<u64> = HEUR_N.iter().map(|c| c.load(Relaxed)).collect();
    // `b` で付いて動く列のある塊の数と、その列の数 (b を切ると 0)
    let att_blocks = h.atts.iter().filter(|a| a.as_ref().is_some_and(|v| v.iter().any(|c| !c.is_empty()))).count();
    let att_cols: usize = h.atts.iter().flatten().map(|v| v.iter().map(|c| c.len()).sum::<usize>()).sum();
    Some(format!(
        "MIP: ROWSYMH heuristic: G_row {} permutations, {} full orbitopes ({} with attached columns, {} attached); calls {} improved {} (orbitope assignments {}, greedy moves {})",
        h.perms.len(),
        h.orbs.len(),
        att_blocks,
        att_cols,
        n[0],
        n[1],
        n[2],
        n[3]
    ))
}

/// 診断 `c` (`d` と組む): 根のカットのループの後で、目的で崩れる行の対称性の不等式 cᵀ(x − τx) ≤ 0 (τ ∈ G_row) を数え、
/// 根の LP に足して数周解き直したときの下界の伸びを出す ([`super::solver`] の `rowsym_probe`)。根の LP に行を足すので、その後の道筋は変わる
pub(crate) fn cut_probe() -> bool {
    diag() && letters().is_some_and(|v| v.contains('c'))
}

/// 目的で崩れる行の対称性の不等式の分離の数え
#[derive(Default, Debug)]
pub(crate) struct CutStats {
    /// 試した τ (生成元と逆元、塊の割当) の数
    pub tried: usize,
    /// LP 解で破れる τ の数
    pub violated: usize,
    /// 破れの最大と和 (cᵀx̄ − cᵀ(τx̄)、|cᵀx̄| と 1 の大きい方で割る)
    pub max_v: f64,
    pub sum_v: f64,
    /// 2 元の入れ替え (互換) の不等式の本数 (塊の列の組 + 対合の生成元)
    pub transpositions: usize,
}

/// LP 解 `x` (木の問題 `p` の空間) で破れる、目的で崩れる行の対称性の不等式 Σ_j (c_j − c_{τ(j)}) x_j ≤ 0 を返す。
/// τ は G_row の生成元とその逆元、完全オービトープの塊は割当 (ハンガリー法) で cᵀ(x − τx) を最大にする列の並べ替え。
/// 正しさ: τ が前処理の後の問題の実行可能領域を自分に写すので、最適解 x は cᵀx ≤ cᵀ(τx) を満たす (同点は残る。最適解を 1 つも切らない)
pub(crate) fn sym_cuts(p: &MipProblem, x: &[f64]) -> (Vec<(Vec<(usize, f64)>, f64)>, CutStats) {
    let mut st = CutStats::default();
    let Some((pp, gens)) = with(|s| (s.post_p.clone(), s.post_row.clone())) else { return (Vec::new(), st) };
    let Some(pp) = pp else { return (Vec::new(), st) };
    if pp.n != p.n || gens.is_empty() {
        return (Vec::new(), st);
    }
    let z = p.cost.iter().zip(x).map(|(c, v)| c * v).sum::<f64>();
    let scale = z.abs().max(1.0);
    let mut out = Vec::new();
    let mut taus: Vec<Vec<usize>> = Vec::new();
    for g in &gens {
        let mut inv = vec![0; g.len()];
        for (j, &k) in g.iter().enumerate() {
            inv[k] = j;
        }
        if (0..g.len()).all(|j| g[g[j]] == j) {
            st.transpositions += 1;
            taus.push(g.clone());
        } else {
            taus.push(g.clone());
            taus.push(inv);
        }
    }
    for o in orbitopes(&pp, &gens) {
        let s = o.vars[0].len();
        st.transpositions += s * (s - 1) / 2;
        // cᵀ(τx) を最小にする並べ替え = cᵀ(x − τx) を最大にする
        if let Some(t) = best_assignment(&pp, &o, x) {
            taus.push(t);
        }
    }
    for t in taus {
        st.tried += 1;
        let coefs: Vec<(usize, f64)> = (0..p.n).filter(|&j| t[j] != j).map(|j| (j, p.cost[j] - p.cost[t[j]])).filter(|&(_, a)| a != 0.0).collect();
        let v: f64 = coefs.iter().map(|&(j, a)| a * x[j]).sum();
        if v > 1e-6 * scale {
            st.violated += 1;
            st.max_v = st.max_v.max(v / scale);
            st.sum_v += v / scale;
            out.push((coefs, 0.0));
        }
    }
    (out, st)
}

#[derive(Default)]
struct State {
    /// 元の問題の列の数
    orig_n: usize,
    /// 元の問題の G と G_row の生成元
    orig_g: Vec<Vec<usize>>,
    orig_row: Vec<Vec<usize>>,
    /// 前処理の後の問題 (木の問題、対称性の行を足す前) と、その G_row・G の生成元
    post_p: Option<std::sync::Arc<MipProblem>>,
    post_row: Vec<Vec<usize>>,
    post_g: Vec<Vec<usize>>,
    /// 最初の暫定解 (前処理の後の空間)
    first: Option<Vec<f64>>,
    /// 推論の段ごとの [呼んだ回数, 締めた境界, G で増える境界, G_row で増える境界]
    steps: Vec<(&'static str, [usize; 4])>,
}

static ST: Mutex<Option<State>> = Mutex::new(None);

fn with<T>(f: impl FnOnce(&mut State) -> T) -> Option<T> {
    let mut g = ST.lock().ok()?;
    g.as_mut().map(f)
}

/// 一番外の求解の始め (前処理の前): 状態を空にし、元の問題の G と G_row を検出して形を出す
pub(crate) fn front(p: &MipProblem, time_cap: f64, caps: (u64, u64)) {
    let t = std::time::Instant::now();
    let g = detect(p, time_cap, caps, false);
    let r = detect(p, time_cap, caps, true);
    eprintln!("MIP: ROWSYMH original: G {}; G_row {} ({:.3}s)", shape(p, &g), shape(p, &r), t.elapsed().as_secs_f64());
    if let Ok(mut s) = ST.lock() {
        *s = Some(State { orig_n: p.n, orig_g: g, orig_row: r, ..State::default() });
    }
}

/// 前処理の後の検出の後 (主の求解の最初だけ): 木の問題 `p` の G_row を検出し、検出した G (`gens`) と並べて出す
pub(crate) fn post(p: &MipProblem, gens: &[Vec<usize>], time_cap: f64, caps: (u64, u64), verbose: bool) {
    let t = std::time::Instant::now();
    let mut r = detect(p, time_cap, caps, true);
    if heur() || tree_diag() || dom_cuts() {
        let k = r.len();
        // 生成元は列の数の長さの表なので、診断で後に読むときだけ写す
        heur_set(p, if diag() { r.clone() } else { std::mem::take(&mut r) });
        if verbose {
            eprintln!("MIP: ROWSYMH G_row for the heuristic: {k} generators ({:.3}s)", t.elapsed().as_secs_f64());
        }
    }
    if !diag() {
        return;
    }
    // 診断 `ENOMOTO_MIP_ROWSYMH_DUMP=ディレクトリ` (`d` と組む。既定は切、道筋は変えない。analysis/dwscan_20261211): 木の問題を
    // `prob.mps` ([`MipProblem::write_mps`]、列 `c<j>`) に、G_row と G の生成元を `grow.txt`・`g.txt` (1 行に 1 つ、列 j の像を空白で並べる) に書く。
    // DW の構造の検出 (つなぐ行 + 同じ形のブロック) と、G_row がブロックを丸ごと写すかを突き合わせるため
    if let Some(dir) = env_str!("ENOMOTO_MIP_ROWSYMH_DUMP") {
        let _ = std::fs::create_dir_all(dir);
        let _ = p.write_mps(&format!("{dir}/prob.mps"));
        for (name, gs) in [("grow.txt", &r[..]), ("g.txt", gens)] {
            let body: String = gs.iter().map(|g| g.iter().map(|j| j.to_string()).collect::<Vec<_>>().join(" ") + "\n").collect();
            let _ = std::fs::write(format!("{dir}/{name}"), body);
        }
    }
    eprintln!("MIP: ROWSYMH presolved: G {}; G_row {} ({:.3}s)", shape(p, gens), shape(p, &r), t.elapsed().as_secs_f64());
    let lines = step_lines();
    if !lines.is_empty() {
        eprintln!("MIP: ROWSYMH presolve steps closed by the original groups: {lines}");
    }
    with(|s| {
        s.post_p = Some(std::sync::Arc::new(p.clone()));
        s.post_row = r;
        s.post_g = gens.to_vec();
    });
}

/// 木の暫定解 (前処理の後の空間、列の数が木の問題と同じ) を受け取る。最初のものだけ控える
pub(crate) fn note_incumbent(x: &[f64]) {
    with(|s| {
        if s.first.is_none() && s.post_p.as_ref().is_some_and(|p| p.n == x.len()) {
            s.first = Some(x.to_vec());
        }
    });
}

/// 一番外の求解の終わり: 最初の暫定解の改善の幅を出す。`orig` は元の問題、`back` は前処理の後の空間の解を元の空間に戻す関数 (後処理と尺度の戻し)、
/// `d` は列の尺度 (元の値 = d × 前処理の後の値。前処理は列の番号を保つ)
/// `prob_n` は `back` が受け取る解の列の数 (この段の前処理の後の問題)。成分分解の成分の求解のように、控えた問題と列の数が合わなければ何もしない
pub(crate) fn finish(orig: &MipProblem, prob_n: usize, back: &dyn Fn(&[f64]) -> Vec<f64>, d: &[f64]) {
    let Some((orig_n, pp, row, g, first, orig_row)) = with(|s| (s.orig_n, s.post_p.clone(), s.post_row.clone(), s.post_g.clone(), s.first.clone(), s.orig_row.clone())) else { return };
    if orig_n != orig.n || pp.as_ref().is_some_and(|q| q.n != prob_n) {
        return;
    }
    let (Some(pp), Some(x)) = (pp, first) else {
        eprintln!("MIP: ROWSYMH improvement: no first incumbent");
        return;
    };
    let t = std::time::Instant::now();
    // 前処理の後の空間: G (目的込み。改善はないはず) と G_row
    let (dg, _) = improve(&pp, &g, &x);
    let (dr, yr) = improve(&pp, &row, &x);
    let z = pp.objective(&x);
    let feas_r = pp.is_feasible(&yr, 1e-6);
    // 元の空間: 戻した解に元の G_row
    let xo = back(&x);
    let zo = orig.objective(&xo);
    let feas0 = orig.is_feasible(&xo, 1e-6);
    let (dro, yo) = if feas0 { improve(orig, &orig_row, &xo) } else { (Gain::default(), xo.clone()) };
    // 元の空間の改善した解を前処理の後の空間に写す (同じ番号の列の値を尺度で割る) と、前処理の後の問題で実行可能か
    let back_ok = dro.delta > 0.0 && d.len() == pp.n && yo.len() == pp.n && {
        let m: Vec<f64> = (0..pp.n).map(|j| yo[j] / d[j]).collect();
        pp.is_feasible(&m, 1e-6)
    };
    eprintln!(
        "MIP: ROWSYMH improvement of the first incumbent: presolved z {z} G {} G_row {} (blocks {} by assignment, generators {} greedy, feasible {feas_r}); \
         original z {zo} (feasible {feas0}) G_row {} (blocks {}, generators {}), maps back to the presolved problem {back_ok} ({:.3}s)",
        dg.delta,
        dr.delta,
        dr.assign,
        dr.greedy,
        dro.delta,
        dro.assign,
        dro.greedy,
        t.elapsed().as_secs_f64()
    );
}

/// 推論の段の前の記録
pub(crate) struct Before {
    name: &'static str,
    lo: Vec<f64>,
    up: Vec<f64>,
    g: Vec<Vec<usize>>,
    row: Vec<Vec<usize>>,
}

/// 推論の段の前: 元の G・G_row の生成元のうち今の問題で成り立つものと境界を控える
pub(crate) fn before_step(name: &'static str, p: &MipProblem) -> Option<Before> {
    let (g, row) = with(|s| (s.orig_g.clone(), s.orig_row.clone()))?;
    if g.is_empty() && row.is_empty() {
        return None;
    }
    let g: Vec<Vec<usize>> = g.into_iter().filter(|h| h.len() == p.n && holds(p, h, true)).collect();
    let row: Vec<Vec<usize>> = row.into_iter().filter(|h| h.len() == p.n && holds(p, h, false)).collect();
    Some(Before { name, lo: p.col_lo.clone(), up: p.col_up.clone(), g, row })
}

/// 推論の段の後: 段が締めた境界を、段の前に成り立っていた G と G_row の軌道で閉じたときに増える境界の数を数える (置かない)
pub(crate) fn after_step(b: Before, p: &MipProblem) {
    let tightened = (0..p.n).filter(|&j| p.col_lo[j] > b.lo[j] || p.col_up[j] < b.up[j]).count();
    let ng = closure_added(&b.lo, &b.up, &p.col_lo, &p.col_up, &b.g);
    let nr = closure_added(&b.lo, &b.up, &p.col_lo, &p.col_up, &b.row);
    with(|s| {
        let e = match s.steps.iter_mut().find(|e| e.0 == b.name) {
            Some(e) => e,
            None => {
                s.steps.push((b.name, [0; 4]));
                s.steps.last_mut().unwrap()
            }
        };
        e.1[0] += 1;
        e.1[1] += tightened;
        e.1[2] += ng;
        e.1[3] += nr;
    });
}

fn step_lines() -> String {
    with(|s| s.steps.iter().map(|(n, a)| format!("{n}: calls {} tightened {} added by G {} by G_row {}", a[0], a[1], a[2], a[3])).collect::<Vec<_>>().join("; ")).unwrap_or_default()
}

/// 生成元 `h` が `p` で成り立つか (行が行に写り、境界・整数性が同じ。`with_cost` なら目的も同じ)
fn holds(p: &MipProblem, h: &[usize], with_cost: bool) -> bool {
    (0..p.n).all(|j| {
        let k = h[j];
        k == j || (p.col_lo[j] == p.col_lo[k] && p.col_up[j] == p.col_up[k] && p.is_int[j] == p.is_int[k] && (!with_cost || p.cost[j] == p.cost[k]))
    }) && super::symmetry::rows_map_onto_rows(p, h)
}

/// 段の前の境界 (`lo0`・`up0`) から段の後の境界 (`lo`・`up`) へ締まった分を、`gens` の軌道で閉じたときに増える境界の数 (越えるものは数えない)
fn closure_added(lo0: &[f64], up0: &[f64], lo: &[f64], up: &[f64], gens: &[Vec<usize>]) -> usize {
    if gens.is_empty() {
        return 0;
    }
    let n = lo.len();
    let (mut l, mut u) = (lo.to_vec(), up.to_vec());
    let mut queue: Vec<usize> = (0..n).filter(|&j| l[j] > lo0[j] || u[j] < up0[j]).collect();
    let mut added = 0usize;
    while let Some(j) = queue.pop() {
        for g in gens {
            let k = g[j];
            if k == j {
                continue;
            }
            let (nl, nu) = (l[k].max(l[j]), u[k].min(u[j]));
            if (nl == l[k] && nu == u[k]) || nl > nu {
                continue;
            }
            l[k] = nl;
            u[k] = nu;
            added += 1;
            queue.push(k);
        }
    }
    added
}

/// 群の検出 (`row` なら目的を 0 にした写しで)。上限は前処理の終わりの検出と同じ形で呼び手が渡す
fn detect(p: &MipProblem, time_cap: f64, caps: (u64, u64), row: bool) -> Vec<Vec<usize>> {
    let tries = tunable!("ENOMOTO_T_MIP_SYM_TRIES", 2000usize, usize);
    let run = |q: &MipProblem| super::sympre::detect_seeded(q, time_cap, tries, caps.0, caps.1, &[], None, &[], false).0.map(|s| s.generators).unwrap_or_default();
    if row {
        let mut q = p.clone();
        q.cost.iter_mut().for_each(|c| *c = 0.0);
        run(&q)
    } else {
        run(p)
    }
}

/// 群の完全オービトープ ([`super::symmetry::find_orbitopes`] と ORBGRP の [`super::symmetry::find_orbitopes_grp`])
fn orbitopes(p: &MipProblem, gens: &[Vec<usize>]) -> Vec<Orbitope> {
    let Some(sym) = Symmetry::from_generators(p.n, gens.to_vec()) else { return Vec::new() };
    let (mut o, mut used) = super::symmetry::find_orbitopes(p, &sym);
    if super::symmetry::orbgrp() {
        let (o2, u2) = super::symmetry::find_orbitopes_grp(p, &sym, &used, 50_000_000, 256);
        for k in u2 {
            used[k] = true;
        }
        o.extend(o2);
    }
    o
}

/// 群の形: 生成元・動く列・軌道 (最大)・完全オービトープの塊 (行 × 列の大きさを大きい順に 5 つまで)
fn shape(p: &MipProblem, gens: &[Vec<usize>]) -> String {
    let (g, m, o, mx) = super::symkeep::group_stats(p.n, gens, None);
    let orb = orbitopes(p, gens);
    let mut sz: Vec<(usize, usize)> = orb.iter().map(|o| (o.vars.len(), o.vars[0].len())).collect();
    sz.sort_by(|a, b| (b.0 * b.1).cmp(&(a.0 * a.1)));
    let cols: usize = orb.iter().map(|o| o.vars.len() * o.vars[0].len()).sum();
    let list: Vec<String> = sz.iter().take(5).map(|(r, c)| format!("{r}x{c}")).collect();
    format!("{g} generators, {m} moved columns, {o} orbits (largest {mx}), {} full orbitopes on {cols} columns [{}]", orb.len(), list.join(" "))
}

/// 改善の幅の内訳
#[derive(Default, Clone, Copy)]
struct Gain {
    /// 目的の下がり (最小化の形、0 以上)
    delta: f64,
    /// 割当で良くなった塊の数
    assign: usize,
    /// 貪欲で当てた生成元の回数
    greedy: usize,
}

/// 解 `x` (`p` で実行可能) に群 `gens` を施したときの最良の改善: 完全オービトープの塊は割当で厳密に、そのあと生成元の貪欲 (良くなる限り)。
/// 返す解は `p` で実行可能 (群の元を施しただけ)
fn improve(p: &MipProblem, gens: &[Vec<usize>], x: &[f64]) -> (Gain, Vec<f64>) {
    let mut y = x.to_vec();
    let mut gain = Gain::default();
    if gens.is_empty() {
        return (gain, y);
    }
    let z0 = p.objective(&y);
    for o in orbitopes(p, gens) {
        let before = p.objective(&y);
        if let Some(perm) = best_assignment(p, &o, &y) {
            let mut w = y.clone();
            apply(&perm, &mut w);
            if p.objective(&w) < before - 1e-9 * before.abs().max(1.0) {
                y = w;
                gain.assign += 1;
            }
        }
    }
    // 生成元の貪欲 (生成元と逆元。良くなる限り、回数の上限つき)
    let inv: Vec<Vec<usize>> = gens.iter().map(|g| {
        let mut v = vec![0; g.len()];
        for (j, &k) in g.iter().enumerate() {
            v[k] = j;
        }
        v
    }).collect();
    let mut z = p.objective(&y);
    for _ in 0..100 {
        let mut any = false;
        for g in gens.iter().chain(inv.iter()) {
            // 動く列だけで目的の差を数える
            let d: f64 = (0..p.n).filter(|&j| g[j] != j).map(|j| p.cost[g[j]] * y[j] - p.cost[j] * y[j]).sum();
            if d < -1e-9 * z.abs().max(1.0) {
                apply(g, &mut y);
                z = p.objective(&y);
                gain.greedy += 1;
                any = true;
            }
        }
        if !any {
            break;
        }
    }
    gain.delta = (z0 - p.objective(&y)).max(0.0);
    (gain, y)
}

/// 置換 `perm` (`perm[j] = σ(j)`) で解を写す: `y[σ(j)] = x[j]`
fn apply(perm: &[usize], x: &mut [f64]) {
    let old = x.to_vec();
    for (j, &k) in perm.iter().enumerate() {
        x[k] = old[j];
    }
}

/// `b`: 完全オービトープ `o` の位置 c ごとの、塊に付いて一緒に動く行列の外の列 (位置 0 の列 A0 の i 番目を、位置 0 と c の入れ替え
/// π_c で写したものを c の i 番目とする)。π_c が動かす行列の外の列は A0 ∪ π_c(A0) (互いに素) でなければならない。
/// 位置が 3 つ以上なら A0 は π_1 と π_2 の両方が動かす外の列、2 つなら π_1 の対の片側 (番号の小さい方)。形がそろわなければ `None`
fn attachments(n: usize, o: &Orbitope) -> Option<Vec<Vec<usize>>> {
    let s = o.vars[0].len();
    if o.local || s < 2 {
        return None;
    }
    let mut inmat = vec![false; n];
    for row in &o.vars {
        for &j in row {
            inmat[j] = true;
        }
    }
    let pis: Vec<Vec<usize>> = (1..s).map(|c| o.transposition(0, c)).collect::<Option<Vec<_>>>()?;
    let out = |pi: &Vec<usize>| -> Vec<usize> { (0..n).filter(|&j| !inmat[j] && pi[j] != j).collect() };
    let a0: Vec<usize> = if s >= 3 {
        let o2: crate::fixhash::HashSet<usize> = out(&pis[1]).into_iter().collect();
        out(&pis[0]).into_iter().filter(|j| o2.contains(j)).collect()
    } else {
        out(&pis[0]).into_iter().filter(|&j| j < pis[0][j]).collect()
    };
    if a0.is_empty() {
        return None;
    }
    let mut att = vec![a0.clone()];
    for pi in &pis {
        let ac: Vec<usize> = a0.iter().map(|&j| pi[j]).collect();
        // π_c が動かす外の列は A0 ∪ π_c(A0) で、互いに素
        let mut want: Vec<usize> = a0.iter().chain(ac.iter()).copied().collect();
        want.sort_unstable();
        let before = want.len();
        want.dedup();
        if want.len() != before || out(pi) != want {
            return None;
        }
        att.push(ac);
    }
    Some(att)
}

/// `b`: [`best_assignment`] の費用に、塊に付いて動く外の列 (`att`、[`attachments`]) の費用も入れたもの
fn best_assignment_att(p: &MipProblem, o: &Orbitope, att: &[Vec<usize>], x: &[f64]) -> Option<Vec<usize>> {
    let s = o.vars[0].len();
    let a: Vec<Vec<f64>> = (0..s)
        .map(|k| (0..s).map(|c| o.vars.iter().map(|row| p.cost[row[c]] * x[row[k]]).sum::<f64>() + att[c].iter().zip(&att[k]).map(|(&jc, &jk)| p.cost[jc] * x[jk]).sum::<f64>()).collect())
        .collect();
    realize_assignment(p.n, o, &hungarian(&a))
}

/// 完全オービトープ `o` の列の並べ替えで、目的が一番下がるもの (割当、ハンガリー法) を問題全体の置換にして返す。
/// 割当の費用は、塊の中身 (列 k の値) を位置 c に置いたときの、オービトープの変数の目的。オービトープの外の列も一緒に動く置換
/// ([`Orbitope::transposition`]) は、置換を作ってから全体の目的で確かめる (呼び手が)
fn best_assignment(p: &MipProblem, o: &Orbitope, x: &[f64]) -> Option<Vec<usize>> {
    let s = o.vars[0].len();
    // a[k][c]: 列 k の中身を位置 c に置いたときの目的
    let a: Vec<Vec<f64>> = (0..s).map(|k| (0..s).map(|c| o.vars.iter().map(|row| p.cost[row[c]] * x[row[k]]).sum()).collect()).collect();
    realize_assignment(p.n, o, &hungarian(&a))
}

/// 割当 `assign` (中身 k を位置 assign[k] へ) を、隣の互換の積の問題全体の置換にする (恒等なら `None`)
fn realize_assignment(n: usize, o: &Orbitope, assign: &[usize]) -> Option<Vec<usize>> {
    let s = o.vars[0].len();
    if (0..s).all(|k| assign[k] == k) {
        return None;
    }
    // 列の並べ替え (中身 k を位置 assign[k] へ) を隣の互換の積にする: 今の位置 pos[k] から泡の並べ替えで
    let mut total: Vec<usize> = (0..n).collect();
    let mut at: Vec<usize> = (0..s).collect(); // 位置 c にある中身
    let target: Vec<usize> = {
        let mut t = vec![0; s];
        for k in 0..s {
            t[assign[k]] = k;
        }
        t
    };
    for c in 0..s {
        // 位置 c に target[c] を持ってくる
        let mut i = at.iter().position(|&k| k == target[c])?;
        while i > c {
            let sw = if o.local {
                let mut v: Vec<usize> = (0..n).collect();
                for row in &o.vars {
                    v[row[i - 1]] = row[i];
                    v[row[i]] = row[i - 1];
                }
                v
            } else {
                o.transposition(i - 1, i)?
            };
            // total ← sw ∘ total (先に total、次に sw)
            total = total.iter().map(|&j| sw[j]).collect();
            at.swap(i - 1, i);
            i -= 1;
        }
    }
    Some(total)
}

/// 最小費用の割当 (ハンガリー法、O(s³))。`a[k][c]` は k を c に当てる費用。返り値は k → c
fn hungarian(a: &[Vec<f64>]) -> Vec<usize> {
    let n = a.len();
    let inf = f64::INFINITY;
    let (mut u, mut v) = (vec![0.0; n + 1], vec![0.0; n + 1]);
    let (mut pm, mut way) = (vec![0usize; n + 1], vec![0usize; n + 1]);
    for i in 1..=n {
        pm[0] = i;
        let mut j0 = 0usize;
        let mut minv = vec![inf; n + 1];
        let mut used = vec![false; n + 1];
        loop {
            used[j0] = true;
            let i0 = pm[j0];
            let mut delta = inf;
            let mut j1 = 0usize;
            for j in 1..=n {
                if !used[j] {
                    let cur = a[i0 - 1][j - 1] - u[i0] - v[j];
                    if cur < minv[j] {
                        minv[j] = cur;
                        way[j] = j0;
                    }
                    if minv[j] < delta {
                        delta = minv[j];
                        j1 = j;
                    }
                }
            }
            for j in 0..=n {
                if used[j] {
                    u[pm[j]] += delta;
                    v[j] -= delta;
                } else {
                    minv[j] -= delta;
                }
            }
            j0 = j1;
            if pm[j0] == 0 {
                break;
            }
        }
        loop {
            let j1 = way[j0];
            pm[j0] = pm[j1];
            j0 = j1;
            if j0 == 0 {
                break;
            }
        }
    }
    let mut r = vec![0; n];
    for j in 1..=n {
        if pm[j] > 0 {
            r[pm[j] - 1] = j - 1;
        }
    }
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    /// ハンガリー法が全部の並べ替えの最小と同じ値を返す (乱数の 4×4・5×5)
    #[test]
    fn hungarian_matches_brute_force() {
        let mut seed = 99u64;
        let mut rnd = || {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((seed >> 33) % 21) as f64 - 10.0
        };
        fn perms(n: usize) -> Vec<Vec<usize>> {
            if n == 0 {
                return vec![vec![]];
            }
            let mut out = Vec::new();
            for p in perms(n - 1) {
                for i in 0..n {
                    let mut q = p.clone();
                    q.insert(i, n - 1);
                    out.push(q);
                }
            }
            out
        }
        for n in [1usize, 2, 3, 4, 5] {
            for _ in 0..30 {
                let a: Vec<Vec<f64>> = (0..n).map(|_| (0..n).map(|_| rnd()).collect()).collect();
                let h = hungarian(&a);
                let hv: f64 = (0..n).map(|k| a[k][h[k]]).sum();
                let best = perms(n).iter().map(|p| (0..n).map(|k| a[k][p[k]]).sum::<f64>()).fold(f64::INFINITY, f64::min);
                assert!((hv - best).abs() < 1e-9, "n {n}: hungarian {hv} vs {best}");
                let mut seen = vec![false; n];
                assert!(h.iter().all(|&c| !std::mem::replace(&mut seen[c], true)));
            }
        }
    }

    /// 機械 4 台・仕事 2 つ (列 4t+m) で、機械ごとに費用が違う (目的で崩れた対称性)。行だけの群の割当で、仕事を安い機械へ寄せる改善が
    /// 実行可能のまま厳密に出る
    #[test]
    fn improve_moves_jobs_to_cheap_machines() {
        // 行: 仕事ごとにちょうど 1 台 (列 4t..4t+3 の和 = 1)、機械ごとに高々 1 つ
        let mut rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], vec![(4, 1.0), (5, 1.0), (6, 1.0), (7, 1.0)]];
        let (mut lo, mut up) = (vec![1.0, 1.0], vec![1.0, 1.0]);
        for m in 0..4 {
            rows.push(vec![(m, 1.0), (4 + m, 1.0)]);
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
        }
        // 機械 m の費用 m + 1 (仕事によらない)
        let cost: Vec<f64> = (0..8).map(|j| (j % 4) as f64 + 1.0).collect();
        let p = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], cost, 0.0, 1.0, vec![true; 8], rows, lo, up);
        // 行だけの群: 機械の入れ替え (列 m と m' を両方の仕事で)
        let sw = |a: usize, b: usize| -> Vec<usize> { (0..8).map(|j| if j % 4 == a { j - a + b } else if j % 4 == b { j - b + a } else { j }).collect() };
        let gens = vec![sw(0, 1), sw(1, 2), sw(2, 3)];
        // 仕事 0 は機械 3、仕事 1 は機械 2 (費用 4 + 3 = 7)。最良は機械 0・1 (1 + 2 = 3)
        let mut x = vec![0.0; 8];
        x[3] = 1.0;
        x[6] = 1.0;
        assert!(p.is_feasible(&x, 1e-9));
        let (g, y) = improve(&p, &gens, &x);
        assert!(p.is_feasible(&y, 1e-9));
        assert!((p.objective(&y) - 3.0).abs() < 1e-9, "improved objective {}", p.objective(&y));
        assert!((g.delta - 4.0).abs() < 1e-9);
        // 目的込みの群 (機械の費用が違うので自明) では改善なし
        let (g0, _) = improve(&p, &[], &x);
        assert_eq!(g0.delta, 0.0);
    }

    /// 閉包の数え: 列 0 の固定は、0↔1 の生成元で列 1 にも広がる (1 本増える)
    #[test]
    fn closure_counts_added_bounds() {
        let lo0 = vec![0.0; 3];
        let up0 = vec![1.0; 3];
        let lo = vec![0.0; 3];
        let up = vec![0.0, 1.0, 1.0];
        let g = vec![vec![1, 0, 2]];
        assert_eq!(closure_added(&lo0, &up0, &lo, &up, &g), 1);
        assert_eq!(closure_added(&lo0, &up0, &lo, &up, &[]), 0);
    }

    /// `ENOMOTO_MIP_DOMROWMAP` ([`base_ok_dropped`]): 境界で成り立つ行・控えた従属な行だけが外れた問題は使え、理由なく消えた行・中身の変わった行・
    /// 広がった境界があれば使わない。後ろに足された行は許す
    #[test]
    fn dropped_rows_need_a_reason() {
        // x0 + x1 = 1, x2 + x3 = 1, x0 + x1 + x2 + x3 = 2 (従属), x0 + x2 <= 1, x1 + x3 <= 1
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(2, 1.0), (3, 1.0)], vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], vec![(0, 1.0), (2, 1.0)], vec![(1, 1.0), (3, 1.0)]];
        let (lo, up) = (vec![1.0, 1.0, 2.0, f64::NEG_INFINITY, f64::NEG_INFINITY], vec![1.0, 1.0, 2.0, 1.0, 1.0]);
        let mk = |ids: &[usize], cu: Vec<f64>, extra: Option<Vec<(usize, f64)>>| {
            let mut r: Vec<_> = ids.iter().map(|&i| rows[i].clone()).collect();
            let mut l: Vec<f64> = ids.iter().map(|&i| lo[i]).collect();
            let mut u: Vec<f64> = ids.iter().map(|&i| up[i]).collect();
            if let Some(e) = extra {
                r.push(e);
                l.push(f64::NEG_INFINITY);
                u.push(1.0);
            }
            MipProblem::from_rows(vec![0.0; 4], cu, vec![1.0, 2.0, 1.0, 3.0], 0.0, 1.0, vec![true; 4], r, l, u)
        };
        let b = mk(&[0, 1, 2, 3, 4], vec![1.0; 4], None);
        let h = heur_build(&b, vec![vec![1, 0, 3, 2]], true).expect("generator");
        let eqs = vec![(rows[0].clone(), 1.0, 1.0), (rows[1].clone(), 1.0, 1.0)];
        let dep = vec![(vec![(rows[2].clone(), 2.0, 2.0)], eqs.clone())];
        // x3 = 0 なら行 4 (x1 + x3 <= 1) は境界で成り立つ
        let fixed = vec![1.0, 1.0, 1.0, 0.0];
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 2, 3], fixed.clone(), None), &[]).is_ok());
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 3], fixed.clone(), None), &dep).is_ok());
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 3], fixed, Some(vec![(0, 1.0), (3, -1.0)])), &dep).is_ok());
        // 理由のない行の消え方 (控えなしの従属な行、境界では成り立たない行)
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 3, 4], vec![1.0; 4], None), &[]).is_err());
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 2, 3], vec![1.0; 4], None), &dep).is_err());
        // 従属の相手の行 0 が消えたら、控えがあっても使わない。境界で成り立って消えた (x0 = 0, x1 = 1) なら使える。互いを根拠にする控えも使わない
        assert!(base_ok_dropped(&h, &mk(&[1, 3, 4], vec![1.0; 4], None), &dep).is_err());
        let mut q = mk(&[1, 3, 4], vec![0.0, 1.0, 1.0, 1.0], None);
        q.col_lo[1] = 1.0;
        assert!(base_ok_dropped(&h, &q, &dep).is_ok());
        let ring = vec![(vec![(rows[2].clone(), 2.0, 2.0)], eqs), (vec![(rows[0].clone(), 1.0, 1.0)], vec![(rows[2].clone(), 2.0, 2.0)])];
        assert!(base_ok_dropped(&h, &mk(&[1, 3, 4], vec![1.0; 4], None), &ring).is_err());
        // 右辺だけ違う控え
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 3, 4], vec![1.0; 4], None), &[(vec![(rows[2].clone(), 3.0, 3.0)], vec![])]).is_err());
        // 行 4 の中身が変わった (x1 + 2 x3 <= 1)、列の境界が広がった
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 2, 3], vec![1.0; 4], Some(vec![(1, 1.0), (3, 2.0)])), &dep).is_err());
        assert!(base_ok_dropped(&h, &mk(&[0, 1, 2, 3, 4], vec![2.0; 4], None), &dep).is_err());
    }

    /// [`row_by_bounds`]: 整数のデータでちょうど等しい行は通り、許容より小さい破れでも通さない。丸めの出る和は厳しい側に倒す
    #[test]
    fn row_by_bounds_is_strict() {
        let mk = |cu: Vec<f64>| MipProblem::from_rows(vec![0.0; 3], cu, vec![0.0; 3], 0.0, 1.0, vec![false; 3], vec![], vec![], vec![]);
        let (r, inf) = (vec![(0, 1.0), (1, 1.0), (2, 1.0)], f64::INFINITY);
        assert!(row_by_bounds(&mk(vec![1.0; 3]), &r, 0.0, 3.0));
        assert!(!row_by_bounds(&mk(vec![1.0; 3]), &r, 0.0, 3.0 - 1e-12));
        assert!(!row_by_bounds(&mk(vec![1.0; 3]), &r, 1e-12, inf));
        assert!(!row_by_bounds(&mk(vec![0.1, 0.2, 0.3]), &r, -inf, 0.6));
        assert!(row_by_bounds(&mk(vec![0.1, 0.2, 0.3]), &r, -inf, 0.61));
        assert!(!row_by_bounds(&mk(vec![1.0, inf, 1.0]), &r, 0.0, 3.0));
        assert!(row_by_bounds(&mk(vec![1.0, inf, 1.0]), &r, 0.0, inf));
    }

    /// `h`: [`improve_point`] が、機械の入れ替えの生成元から仕事を安い機械へ寄せた解を返し、良くならない解には `None` を返す
    #[test]
    fn improve_point_uses_the_cached_row_group() {
        let mut rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], vec![(4, 1.0), (5, 1.0), (6, 1.0), (7, 1.0)]];
        let (mut lo, mut up) = (vec![1.0, 1.0], vec![1.0, 1.0]);
        for m in 0..4 {
            rows.push(vec![(m, 1.0), (4 + m, 1.0)]);
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
        }
        let cost: Vec<f64> = (0..8).map(|j| (j % 4) as f64 + 1.0).collect();
        let p = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], cost, 0.0, 1.0, vec![true; 8], rows, lo, up);
        let sw = |a: usize, b: usize| -> Vec<usize> { (0..8).map(|j| if j % 4 == a { j - a + b } else if j % 4 == b { j - b + a } else { j }).collect() };
        heur_set(&p, vec![sw(0, 1), sw(1, 2), sw(2, 3)]);
        let mut x = vec![0.0; 8];
        x[3] = 1.0;
        x[6] = 1.0;
        let y = improve_point(&p, &x).expect("should improve");
        assert!(p.is_feasible(&y, 1e-9));
        assert!((p.objective(&y) - 3.0).abs() < 1e-9, "objective {}", p.objective(&y));
        // 最良の解には何もしない
        assert!(improve_point(&p, &y).is_none());
        // 列の数が違う問題には当てない
        assert!(improve_point(&p, &x[..7]).is_none());
        heur_set(&p, vec![]);
        assert!(improve_point(&p, &x).is_none());
    }

    /// `b`: 機械 3 台・仕事 2 つ (0-1 列 3t+m) と、機械ごとの連続列 y_m (列 6+m、x_{t,m} ≤ y_m)。行列の中の費用だけ見ると機械 2 が安いが、
    /// y の費用を入れると機械 0・1 が安い。付いて動く列 ([`attachments`]) を入れた割当は後者を選び、全体の目的で最良になる
    #[test]
    fn block_assignment_counts_attached_columns() {
        let n = 9;
        let mut rows: Vec<Vec<(usize, f64)>> = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(3, 1.0), (4, 1.0), (5, 1.0)]];
        let (mut lo, mut up) = (vec![1.0, 1.0], vec![1.0, 1.0]);
        for m in 0..3 {
            rows.push(vec![(m, 1.0), (3 + m, 1.0)]);
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
            for t in 0..2 {
                rows.push(vec![(3 * t + m, 1.0), (6 + m, -1.0)]);
                lo.push(f64::NEG_INFINITY);
                up.push(0.0);
            }
        }
        // x の費用: 機械 2 が安い (0)、0・1 は 1。y の費用: 機械 2 が 10、0・1 は 0
        let mut cost = vec![0.0; n];
        for t in 0..2 {
            cost[3 * t] = 1.0;
            cost[3 * t + 1] = 1.0;
        }
        cost[8] = 10.0;
        let mut is_int = vec![true; n];
        for m in 0..3 {
            is_int[6 + m] = false;
        }
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, is_int, rows, lo, up);
        let sw = |a: usize, b: usize| -> Vec<usize> {
            (0..n).map(|j| { let (blk, m) = if j < 6 { (j / 3, j % 3) } else { (2, j - 6) }; let m2 = if m == a { b } else if m == b { a } else { m }; if blk < 2 { 3 * blk + m2 } else { 6 + m2 } }).collect()
        };
        let gens = vec![sw(0, 1), sw(1, 2)];
        // 行だけの対称性 (目的を 0 にした写しで確かめる。目的込みでは崩れている)
        let mut q = p.clone();
        q.cost.iter_mut().for_each(|c| *c = 0.0);
        for g in &gens {
            assert_eq!(super::super::symmetry::verify_generators(&q, std::slice::from_ref(g)).len(), 1, "generator should be a row symmetry");
        }
        assert!(super::super::symmetry::verify_generators(&p, &gens).len() < gens.len(), "the objective should break some generator");
        let orbs = orbitopes(&q, &gens);
        let o = orbs.iter().find(|o| o.vars[0].len() == 3).expect("a 2x3 orbitope");
        let att = attachments(n, o).expect("attached continuous columns");
        assert_eq!(att.len(), 3);
        // 仕事 0 は機械 0、仕事 1 は機械 1 (y_0・y_1 を 1): 目的 1 + 1 = 2。機械 2 に寄せると x は 0 だが y_2 が 10
        let mut x = vec![0.0; n];
        x[0] = 1.0;
        x[4] = 1.0;
        x[6] = 1.0;
        x[7] = 1.0;
        assert!(p.is_feasible(&x, 1e-9));
        let z0 = p.objective(&x);
        if let Some(perm) = best_assignment_att(&p, o, &att, &x) {
            let mut y = x.clone();
            apply(&perm, &mut y);
            assert!(p.is_feasible(&y, 1e-9));
            assert!(p.objective(&y) <= z0 + 1e-9, "the exact assignment must not worsen {} -> {}", z0, p.objective(&y));
        }
        // 行列の中だけの割当は機械 2 へ動かそうとし、全体では悪くなる (だから b が要る)
        let perm = best_assignment(&p, o, &x).expect("matrix-only assignment moves a job to machine 2");
        let mut y = x.clone();
        apply(&perm, &mut y);
        assert!(p.objective(&y) > z0, "matrix-only assignment should look better inside but be worse overall");
    }

    /// `g`: 機械の入れ替えの問題で、仕事を高い機械に置いた LP 解に対し、破れた支配の不等式を返す。最適解 (安い機械 0・1) はどの不等式も満たし、
    /// 検出した問題と違う問題 (行の中身が違う) では使わない
    #[test]
    fn dom_cuts_cut_the_expensive_assignment_but_keep_the_optimum() {
        let mut rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], vec![(4, 1.0), (5, 1.0), (6, 1.0), (7, 1.0)]];
        let (mut lo, mut up) = (vec![1.0, 1.0], vec![1.0, 1.0]);
        for m in 0..4 {
            rows.push(vec![(m, 1.0), (4 + m, 1.0)]);
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
        }
        let cost: Vec<f64> = (0..8).map(|j| (j % 4) as f64 + 1.0).collect();
        let p = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], cost, 0.0, 1.0, vec![true; 8], rows.clone(), lo.clone(), up.clone());
        let sw = |a: usize, b: usize| -> Vec<usize> { (0..8).map(|j| if j % 4 == a { j - a + b } else if j % 4 == b { j - b + a } else { j }).collect() };
        let h = heur_build(&p, vec![sw(0, 1), sw(1, 2), sw(2, 3)], true).expect("group");
        assert!(h.perm_ok.iter().all(|&o| o));
        assert!(base_ok_in(&h, &p));
        let mut x = vec![0.0; 8];
        x[3] = 1.0;
        x[6] = 1.0;
        let (cuts, tried) = dom_separate_in(&h, &x, 10);
        assert!(tried > 0 && !cuts.is_empty());
        let act = |c: &[(usize, f64)], y: &[f64]| c.iter().map(|&(j, a)| a * y[j]).sum::<f64>();
        for (c, r) in &cuts {
            assert!(act(c, &x) > *r + 1e-9, "the cut should be violated");
        }
        // 最適解 (仕事 0 は機械 0、仕事 1 は機械 1) と、その対称な最適解 (仕事 0 は機械 1、仕事 1 は機械 0) は全部の不等式を満たす
        for opt in [[0usize, 5usize], [1, 4]] {
            let mut y = vec![0.0; 8];
            for &j in &opt {
                y[j] = 1.0;
            }
            for (c, r) in &cuts {
                assert!(act(c, &y) <= *r + 1e-9);
            }
        }
        // 行が違う (機械 3 だけ高々 0) 問題は検出した問題の部分ではない
        let mut up2 = up.clone();
        up2[5] = 0.0;
        let q = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], p.cost.clone(), 0.0, 1.0, vec![true; 8], rows.clone(), lo.clone(), up2);
        assert!(base_ok_in(&h, &q), "tightened row bounds keep a subset");
        let mut rows3 = rows;
        rows3[2] = vec![(0, 2.0), (4, 1.0)];
        let q3 = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], p.cost.clone(), 0.0, 1.0, vec![true; 8], rows3, lo, up);
        assert!(!base_ok_in(&h, &q3));
        // 確かめが通らない置換 (行を保たない) は使わない
        assert!(!perm_keeps_rows(&q3, &sw(0, 1)));
    }
}
