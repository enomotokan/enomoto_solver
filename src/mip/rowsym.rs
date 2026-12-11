//! 試作 `ENOMOTO_MIP_ROWSYMH` (段 1: 数えの診断だけ。既定は切。親 HEAD5 経由の利用者の依頼、記録は analysis/rowsymh_20261210)。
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

/// 診断 `d` を出すか
pub(crate) fn diag() -> bool {
    env_str!("ENOMOTO_MIP_ROWSYMH").is_some_and(|v| v.contains('d'))
}

/// `h` (段 2、ヒューリスティクス、1T・4T 共通): 新しい暫定解が入るたびに (出どころは問わない)、その解に G_row の入れ替え (塊の割当と
/// 生成元の貪欲) を施し、良くなれば暫定解にする ([`improve_point`]・[`push_pending`])。G_row は前処理の後の検出の後に 1 回だけ検出する ([`post`])
pub(crate) fn heur() -> bool {
    env_str!("ENOMOTO_MIP_ROWSYMH").is_some_and(|v| v.contains('h') || v.contains('f'))
}

/// `f` (4T の根の FJ のスレッドだけの追加、`h` を含む): FJ・Local-MIP の中で、入れ替えた解を次の始点 (Local-MIP の始点) にも使う
pub(crate) fn fj_restart() -> bool {
    env_str!("ENOMOTO_MIP_ROWSYMH").is_some_and(|v| v.contains('f'))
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
}

static HEUR: std::sync::RwLock<Option<std::sync::Arc<Heur>>> = std::sync::RwLock::new(None);

/// [`heur`] の数え: [呼んだ回数, 良くなった回数, 塊の割当が効いた回数, 貪欲で当てた回数]
static HEUR_N: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

fn heur_set(p: &MipProblem, gens: &[Vec<usize>]) {
    let mut perms = Vec::new();
    for g in gens {
        let mut inv = vec![0; g.len()];
        for (j, &k) in g.iter().enumerate() {
            inv[k] = j;
        }
        let moved: Vec<usize> = (0..g.len()).filter(|&j| g[j] != j).collect();
        let invol = moved.iter().all(|&j| g[g[j]] == j);
        perms.push((g.clone(), moved.clone()));
        if !invol {
            perms.push((inv, moved));
        }
    }
    let orbs = if gens.is_empty() { Vec::new() } else { orbitopes(p, gens) };
    for c in &HEUR_N {
        c.store(0, std::sync::atomic::Ordering::Relaxed);
    }
    if let Ok(mut h) = HEUR.write() {
        *h = (!gens.is_empty()).then(|| std::sync::Arc::new(Heur { n: p.n, perms, orbs }));
    }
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
    for o in &h.orbs {
        let before = p.objective(&y);
        if let Some(perm) = best_assignment(p, o, &y) {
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
    env_str!("ENOMOTO_MIP_ROWSYMH").is_some_and(|v| v.contains('t'))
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
        t.w[0] += 0.5f64.powi(depth.min(1000) as i32);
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
        let w = 0.5f64.powi(depth.min(1000) as i32);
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

/// `h` の数えの 1 行 (G_row がなければ `None`)
pub(crate) fn heur_line() -> Option<String> {
    let h = HEUR.read().ok()?.clone()?;
    use std::sync::atomic::Ordering::Relaxed;
    let n: Vec<u64> = HEUR_N.iter().map(|c| c.load(Relaxed)).collect();
    Some(format!("MIP: ROWSYMH heuristic: G_row {} permutations, {} full orbitopes; calls {} improved {} (orbitope assignments {}, greedy moves {})", h.perms.len(), h.orbs.len(), n[0], n[1], n[2], n[3]))
}

/// 診断 `c` (`d` と組む): 根のカットのループの後で、目的で崩れる行の対称性の不等式 cᵀ(x − τx) ≤ 0 (τ ∈ G_row) を数え、
/// 根の LP に足して数周解き直したときの下界の伸びを出す ([`super::solver`] の `rowsym_probe`)。根の LP に行を足すので、その後の道筋は変わる
pub(crate) fn cut_probe() -> bool {
    diag() && env_str!("ENOMOTO_MIP_ROWSYMH").is_some_and(|v| v.contains('c'))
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
    let r = detect(p, time_cap, caps, true);
    if heur() || tree_diag() {
        heur_set(p, &r);
        if verbose {
            eprintln!("MIP: ROWSYMH G_row for the heuristic: {} generators ({:.3}s)", r.len(), t.elapsed().as_secs_f64());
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

/// 完全オービトープ `o` の列の並べ替えで、目的が一番下がるもの (割当、ハンガリー法) を問題全体の置換にして返す。
/// 割当の費用は、塊の中身 (列 k の値) を位置 c に置いたときの、オービトープの変数の目的。オービトープの外の列も一緒に動く置換
/// ([`Orbitope::transposition`]) は、置換を作ってから全体の目的で確かめる (呼び手が)
fn best_assignment(p: &MipProblem, o: &Orbitope, x: &[f64]) -> Option<Vec<usize>> {
    let s = o.vars[0].len();
    // a[k][c]: 列 k の中身を位置 c に置いたときの目的
    let a: Vec<Vec<f64>> = (0..s).map(|k| (0..s).map(|c| o.vars.iter().map(|row| p.cost[row[c]] * x[row[k]]).sum()).collect()).collect();
    let assign = hungarian(&a);
    if (0..s).all(|k| assign[k] == k) {
        return None;
    }
    // 列の並べ替え (中身 k を位置 assign[k] へ) を隣の互換の積にする: 今の位置 pos[k] から泡の並べ替えで
    let n = p.n;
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
        heur_set(&p, &[sw(0, 1), sw(1, 2), sw(2, 3)]);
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
        heur_set(&p, &[]);
        assert!(improve_point(&p, &x).is_none());
    }
}
