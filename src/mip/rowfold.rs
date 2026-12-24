//! 試作 `ENOMOTO_MIP_ROWFOLD` (既定は切。親 HEAD5 経由の利用者の依頼、記録は analysis/rowfold_20261211): 行だけの色の細分化で畳み、
//! 「対称な形の解」を作るヒューリスティクス。
//!
//! 既定の畳み `ENOMOTO_MIP_FOLD` ([`super::fold`]) は最初の色分けに費用を入れるので、畳んだ問題は元の緩和で最適値も同じになる。
//! ここでは費用を 0 にして色分けする。等分割 (同じ色の行は、各色の列の係数の和が等しい) なので、同じ色の列に同じ形の値
//! x_w = δ_w + λ_w z_q を入れた点は、畳んだ行を満たせば元の行も満たす。畳んだ問題は元の問題の「制限」になり、下界には使えないが、
//! その解を戻した点は実行可能な解 (上界) になる。
//!
//! 整数列の組の扱いは 3 つ (既定は和の形 (下の `s`)。同じ値の形・指示の形は試した比べ用):
//! - 文字 `e` (同じ値の形): 整数列も費用・境界・整数性が同じなら同じ色にまとめ、組の列には同じ値 x_w = δ_w + λ_w z_q (z_q は整数、
//!   δ_w は整数、λ_w = ±1) を入れる。戻した点は必ず整数なので TU の判定は要らない (そのかわり組の中の値は全部同じ)。
//!   畳んだ問題の目的は c'_q = Σ_{w ∈ q} c_w λ_w、定数は Σ_w c_w δ_w (組に入らない双極の列は δ_w に固定)。
//! - 文字 `t` (指示の形): 既定の畳みと同じ段階 3 (V_R の行の係数を鍵に入れ、TU の判定を通った組だけを和の変数にまとめる) を費用 0 で行い、
//!   戻すときは繊維の LP ([`super::fold::MipFold::lift`]) で本当の費用で配る。費用は c'_q = Σ c_w λ_w / s_q (s_q は組の大きさ)。
//!   0-1 の問題では V_R の行の鍵で整数列がほとんどまとまらず、畳めないことが多い (analysis/rowfold_20261211)。
//!
//! - 既定 (和の形、文字 `s` と同じ): 色分けは同じ値の形と同じ (V_R の鍵なし) で、整数の組は和の変数のまま畳んだ問題を解き、戻すときは
//!   繊維 (組の和を固定した元の問題) をサブ MIP として本当の費用で解く (TU の判定をしないので、繊維に整数解がなければ戻せない)。
//!   同じ値の形は割当のような行 (Σ x = 1) で畳んだ問題が実行不能になりやすい (組の列が全部同じ値では整数にならない) ので、その代わり。
//!
//! どれも戻した点は元の問題で全部確かめ (整数性も)、通れば暫定解の候補として木の受け入れの道 ([`super::solver::Solver::try_incumbent`]) へ。
//!
//! - 呼ぶ所: 前処理の後、根の LP の前に 1 回だけ (呼ぶ条件の閾値は置かない)。畳むのは対称性の行を足す前の問題。1 スレッドではその場で、
//!   2 スレッド以上では別のスレッドで解き、主は FJ のスレッドの受け渡し箱と同じ所 ([`super::solver::Solver::poll_lmip_thread`]) で受け取る。
//! - 時間の枠: 畳むのも解くのもサブ MIP の時間の枠 (`ENOMOTO_T_MIP_SUBMIP_TIME_FRAC` × 残り、最大 `ENOMOTO_T_MIP_SUBMIP_TIME_MAX`) ずつ。
//!   ノードの上限は `ENOMOTO_T_MIP_ROWFOLD_NODES` (既定 1000)。列が 1 本もまとまらない (行だけがまとまる) 畳みと、縮みが
//!   `ENOMOTO_T_FOLD_MAX_RATIO` (0.95) に届かない畳みは使わない。
//!
//! 値の文字: `c` 畳んだ数を出すだけで解かずに求解を終える (数える用。行の色分けの粗さを ROWSYMH の G_row と比べるときは
//! `ENOMOTO_MIP_ROWSYMH=d` と一緒に使う。`c` では `e`・`s` (色分けは同じ) と `t` の形を数える)、`e`・`t` (上)、`v` `t` の畳みのログ (`MIP_FOLD: ...`) も出す。
//! それ以外 (`1`・`s` など) は既定の和の形で使う。`0`・`off` は使わない。
use super::fold::MipFold;
use super::problem::MipProblem;
use crate::simplex::lp_fold::{Fold, FoldIn, FoldOpts};

/// `ENOMOTO_MIP_ROWFOLD` の値 (使わないなら `None`)
fn flags() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_ROWFOLD").filter(|v| !v.is_empty() && *v != "0" && *v != "off")
}

fn has(c: char) -> bool {
    flags().is_some_and(|v| v.contains(c))
}

/// 使うか
pub(crate) fn on() -> bool {
    flags().is_some()
}

/// 数えるだけか (値の文字 `c`)
pub(crate) fn count_only() -> bool {
    has('c')
}

/// 畳んだ結果 (1 行のログと、見つかって戻せた解)
pub(crate) struct RowFoldOut {
    pub x: Option<Vec<f64>>,
    pub line: String,
}

/// 畳み方 (戻し方が違う)
enum How {
    /// 文字 `e`: 組の列は同じ値。`scale` は [`Fold`] の和の変数の倍率 (z = y / scale)
    Eq(Fold),
    /// 文字 `t`: 段階 3 (繊維の LP で戻す)
    Tu(MipFold),
    /// 既定 (和の形): 同じ値の形と同じ色分けで、整数の組は和の変数のまま。戻すときは繊維の MIP ([`lift_fiber_mip`])
    Sum(Fold),
}

impl How {
    fn fold(&self) -> &Fold {
        match self {
            How::Eq(f) | How::Sum(f) => f,
            How::Tu(mf) => &mf.fold,
        }
    }

    /// 畳んだ問題の解を元に戻し、元の問題で確かめる
    fn lift(&self, p: &MipProblem, z: &[f64], frame: f64, nodes: u64, cutoff: f64, seed: u64) -> Option<Vec<f64>> {
        match self {
            How::Tu(mf) => mf.lift(p, z),
            How::Sum(f) => lift_fiber_mip(p, f, z, frame, nodes, cutoff, seed),
            How::Eq(f) => {
                let y: Vec<f64> = z.iter().zip(&f.red_scale).map(|(v, s)| v * s).collect();
                let mut x = f.unfold(&y);
                for j in 0..p.n {
                    if p.is_int[j] {
                        let v = x[j].round();
                        if (x[j] - v).abs() > 1e-6 {
                            return None;
                        }
                        x[j] = v;
                    }
                }
                p.is_feasible(&x, 1e-6).then_some(x)
            }
        }
    }
}

/// 同じ値の形で畳む (費用 0、整数列も同じ鍵、反転あり)。和の形も同じ色分け ([`fold_sum`])。組の和の変数を同じ値の変数 z = y / scale に直した畳んだ問題も返す。
fn fold_eq(p: &MipProblem, secs: f64) -> Option<(Fold, MipProblem)> {
    let zeros = vec![0.0; p.n];
    let keys = vec![0u64; p.n];
    let fin = FoldIn { col_lo: &p.col_lo, col_up: &p.col_up, cost: &zeros, is_int: &p.is_int, rows: &p.rows, row_lo: &p.row_lo, row_up: &p.row_up, int_key: Some(&keys), single: None };
    let o = crate::simplex::lp_fold::opts_from_env(true);
    let f = Fold::build(&fin, FoldOpts { max_secs: o.max_secs.min(secs.max(0.0)), ..o })?;
    // 列が 1 本もまとまらない畳みは同じ問題 (行を除くだけ)
    if f.stats.n_red == p.n && f.stats.bip_cols == 0 {
        return None;
    }
    // 整数列の δ は整数 (反転の δ は整数列では整数に選ぶ)。念のため確かめる
    if (0..p.n).any(|w| p.is_int[w] && (f.col_off[w] - f.col_off[w].round()).abs() > 1e-9) {
        return None;
    }
    let r = &f.red;
    let s = &f.red_scale;
    let nq = r.col_lo.len();
    let col_lo: Vec<f64> = (0..nq).map(|q| r.col_lo[q] / s[q]).collect();
    let col_up: Vec<f64> = (0..nq).map(|q| r.col_up[q] / s[q]).collect();
    let rows: Vec<Vec<(usize, f64)>> = r.rows.iter().map(|row| row.iter().map(|&(q, a)| (q, a * s[q])).collect()).collect();
    let (cost, offset) = folded_cost(p, &f, false);
    let q = MipProblem::from_rows(col_lo, col_up, cost, offset, p.sense_sign, r.is_int.clone(), rows, r.row_lo.clone(), r.row_up.clone());
    Some((f, q))
}

/// 和の形 (既定) で畳む: 色分けは同じ値の形と同じ ([`fold_eq`])、整数の組は和の変数 y_q = Σ λ_w (x_w − δ_w) のまま
fn fold_sum(p: &MipProblem, secs: f64) -> Option<(Fold, MipProblem)> {
    let (f, _) = fold_eq(p, secs)?;
    let r = &f.red;
    let (cost, offset) = folded_cost(p, &f, true);
    let q = MipProblem::from_rows(r.col_lo.clone(), r.col_up.clone(), cost, offset, p.sense_sign, r.is_int.clone(), r.rows.clone(), r.row_lo.clone(), r.row_up.clone());
    Some((f, q))
}

/// 和の形 (既定) の戻し方: 繊維 (1 列だけの整数列は値に固定、整数の組は和 Σ λ_w x_w を固定、連続列 (双極の列も) は自由) を元の問題の
/// サブ MIP として本当の費用で解く。TU の判定はしないので、繊維に整数解がなければ戻せない (解けた点は元の問題で確かめる)。
fn lift_fiber_mip(p: &MipProblem, f: &Fold, y: &[f64], frame: f64, nodes: u64, cutoff: f64, seed: u64) -> Option<Vec<f64>> {
    let x0 = f.unfold(y);
    let mut lo = p.col_lo.clone();
    let mut up = p.col_up.clone();
    for j in 0..p.n {
        let q = f.col_red[j];
        let grouped = q != u32::MAX && f.red_scale[q as usize] > 1.0;
        if p.is_int[j] && !grouped {
            let v = x0[j].round();
            lo[j] = v;
            up[j] = v;
        }
    }
    let mut rows = p.rows.clone();
    let mut rlo = p.row_lo.clone();
    let mut rup = p.row_up.clone();
    for (q, mem) in f.red_members.iter().enumerate() {
        if f.red_scale[q] <= 1.0 {
            continue;
        }
        let mut row: Vec<(usize, f64)> = mem.iter().map(|&w| (w as usize, f.col_sign[w as usize])).collect();
        row.sort_by_key(|e| e.0);
        let s = y[q].round() + mem.iter().map(|&w| f.col_sign[w as usize] * f.col_off[w as usize]).sum::<f64>();
        rows.push(row);
        rlo.push(s);
        rup.push(s);
    }
    let sub = MipProblem::from_rows(lo, up, p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, rlo, rup);
    let params = super::solver::MipParams { cutoff, ..super::solver::MipParams::submip_base(frame, nodes, seed) };
    let r = super::solve_problem(&sub, params, true);
    let x = r.x?;
    let x: Vec<f64> = x[..p.n].to_vec();
    p.is_feasible(&x, 1e-6).then_some(x)
}

/// 文字 `t` の形で畳む (費用 0 で既定の畳みの段階 3)
fn fold_tu(p: &MipProblem, secs: f64) -> Option<(MipFold, MipProblem)> {
    let mut p0 = p.clone();
    p0.cost = vec![0.0; p.n];
    let fl = if has('v') { "rin" } else { "rinq" };
    let mf = super::fold::try_fold_timed(&p0, false, fl, secs)?;
    let (cost, offset) = folded_cost(p, &mf.fold, true);
    let r = &mf.q;
    let q = MipProblem::from_rows(r.col_lo.clone(), r.col_up.clone(), cost, offset, p.sense_sign, r.is_int.clone(), r.rows.clone(), r.row_lo.clone(), r.row_up.clone());
    Some((mf, q))
}

/// 畳んだ問題の費用と定数。`sum` なら畳んだ列は和の変数 (x_w = δ_w + λ_w y_q / s_q)、そうでなければ同じ値 (x_w = δ_w + λ_w z_q)。
fn folded_cost(p: &MipProblem, f: &Fold, sum: bool) -> (Vec<f64>, f64) {
    let mut cost = vec![0.0; f.red.col_lo.len()];
    let mut offset = p.offset;
    for w in 0..p.n {
        offset += p.cost[w] * f.col_off[w];
        let q = f.col_red[w];
        if q != u32::MAX {
            let q = q as usize;
            cost[q] += p.cost[w] * f.col_sign[w] / if sum { f.red_scale[q] } else { 1.0 };
        }
    }
    (cost, offset)
}

/// 列の組の形 (組の数、2 列以上の組の数、そこに入る列の数、最大の組の大きさ、双極で固定した列の数、整数の組)
fn shape(p: &MipProblem, f: &Fold) -> String {
    let mut size = vec![0usize; f.red.col_lo.len()];
    let mut bip = 0usize;
    for w in 0..p.n {
        match f.col_red[w] {
            u32::MAX => bip += 1,
            q => size[q as usize] += 1,
        }
    }
    let big: Vec<usize> = size.iter().copied().filter(|&s| s >= 2).collect();
    format!(
        "column classes {} (nontrivial {} with {} columns, largest {}), fixed bipolar columns {bip}, int groups {} with {} columns",
        size.len(),
        big.len(),
        big.iter().sum::<usize>(),
        big.iter().copied().max().unwrap_or(1),
        f.stats.int_groups,
        f.stats.int_grouped_cols
    )
}

/// 畳んだ形の 1 行
fn head(tag: &str, p: &MipProblem, f: &Fold, q: &MipProblem, secs: f64) -> String {
    let st = &f.stats;
    format!("MIP: ROWFOLD {tag}: n {} -> {}, m {} -> {} (ints {} -> {}); {}; fold {secs:.3}s", st.n, st.n_red, st.m, st.m_red, p.nint, q.nint, shape(p, f))
}

/// 畳んで (数えるだけでなければ) 解き、戻す。`frame` は畳むのと解くのに使える秒 (それぞれ)、`cutoff` は打ち切り値 (最小化形)。
pub(crate) fn run(p: &MipProblem, frame: f64, nodes: u64, cutoff: f64, seed: u64) -> RowFoldOut {
    if count_only() {
        // 両方の形を数える
        let mut lines = Vec::new();
        let t0 = std::time::Instant::now();
        match fold_eq(p, frame) {
            Some((f, q)) => lines.push(head("eq", p, &f, &q, t0.elapsed().as_secs_f64())),
            None => lines.push(format!("MIP: ROWFOLD eq: no fold (n {} m {}) in {:.3}s", p.n, p.m, t0.elapsed().as_secs_f64())),
        }
        let t0 = std::time::Instant::now();
        match fold_tu(p, frame) {
            Some((mf, q)) => lines.push(head("tu", p, &mf.fold, &q, t0.elapsed().as_secs_f64())),
            None => lines.push(format!("MIP: ROWFOLD tu: no fold (n {} m {}) in {:.3}s", p.n, p.m, t0.elapsed().as_secs_f64())),
        }
        return RowFoldOut { x: None, line: lines.join("\n") };
    }
    let t0 = std::time::Instant::now();
    let tag = if has('t') { "tu" } else if has('e') { "eq" } else { "sum" };
    let folded = match tag {
        "tu" => fold_tu(p, frame).map(|(mf, q)| (How::Tu(mf), q)),
        "sum" => fold_sum(p, frame).map(|(f, q)| (How::Sum(f), q)),
        _ => fold_eq(p, frame).map(|(f, q)| (How::Eq(f), q)),
    };
    let Some((how, q)) = folded else {
        return RowFoldOut { x: None, line: format!("MIP: ROWFOLD {tag}: no fold (n {} m {}) in {:.3}s", p.n, p.m, t0.elapsed().as_secs_f64()) };
    };
    let head = head(tag, p, how.fold(), &q, t0.elapsed().as_secs_f64());
    let t1 = std::time::Instant::now();
    let params = super::solver::MipParams { cutoff, ..super::solver::MipParams::submip_base(frame, nodes, seed) };
    let r = super::solve_problem(&q, params, true);
    let solve_secs = t1.elapsed().as_secs_f64();
    let t2 = std::time::Instant::now();
    let x = r.x.as_ref().and_then(|z| how.lift(p, z, frame, nodes, cutoff, seed));
    let lift_secs = t2.elapsed().as_secs_f64();
    let zx = x.as_ref().map(|x| p.sense_sign * p.objective(x));
    let line = format!(
        "{head}; cutoff {}; folded MIP {:?} nodes {} objective {:?} ({solve_secs:.2}s); lifted {} ({lift_secs:.2}s)",
        if cutoff.is_finite() { format!("{}", p.sense_sign * cutoff) } else { "none".to_string() },
        r.status,
        r.nodes,
        r.objective.map(|v| p.sense_sign * v),
        match (r.x.is_some(), zx) {
            (false, _) => "-".to_string(),
            (true, None) => "failed".to_string(),
            (true, Some(z)) => format!("objective {z}"),
        }
    );
    RowFoldOut { x, line }
}

/// 新しい組み込みの形 (既定、親 HEAD5 経由の利用者の指示) を使うか: FJ・Local-MIP が解を出せなかったとき、行だけで畳んだ問題 (和の形) に
/// 軽い前処理 (FJ_P3、[`super::fj_p3_problem`]) をかけ、その上で FJ・Local-MIP を回す ([`fj_attempt`])。文字 `m` なら前の形
/// (根の LP の前に畳んだ MIP をサブ MIP で解く、[`run`]) を使い、こちらは使わない。
pub(crate) fn fj_on() -> bool {
    on() && !has('m') && !has('c')
}

/// 前の形 (文字 `m`、根の LP の前に畳んだ MIP をサブ MIP で解く) を使うか
pub(crate) fn submip_on() -> bool {
    on() && has('m')
}

/// [`fj_on`] の本体: `p` (FJ・Local-MIP が解を出せなかった問題) を和の形で畳み、軽い前処理をかけ、FJ・Local-MIP (混ぜる形
/// [`super::heuristics::fj_lmip_mix`]) を `window` 秒 (元の FJ・Local-MIP と同じ枠) 回す。見つかった解は良い順に 3 つまで、前処理の
/// 後処理 → 畳みの戻し (繊維のサブ MIP、`window` 秒まで) で元の問題に戻し、元の問題で確かめる。`stop` は呼び出し側の止めの合図。
/// 戻り値は (戻せた解、1 行のログ)。解なしの延長 (`FJ_NOSOL_CAP`) と主の暫定解の受け渡し (`FJ_MAIN_INC`) はこの間だけ外す。
pub(crate) fn fj_attempt(p: &MipProblem, window: f64, seed: u64, stop: &std::sync::atomic::AtomicBool) -> (Option<Vec<f64>>, String) {
    use std::sync::atomic::Ordering;
    let t0 = std::time::Instant::now();
    let Some((f, qf)) = fold_sum(p, window) else {
        return (None, format!("MIP: ROWFOLD fj: no fold (n {} m {}) in {:.3}s", p.n, p.m, t0.elapsed().as_secs_f64()));
    };
    let head = head("fj", p, &f, &qf, t0.elapsed().as_secs_f64());
    if stop.load(Ordering::Relaxed) {
        return (None, format!("{head}; stopped before FJ"));
    }
    // 軽い前処理: FJ・Local-MIP のスレッドと同じ FJ_P3 (列を消さない形。プロービングなどの重い段は止めの合図・期限で打ち切る)
    let t1 = std::time::Instant::now();
    let p3 = super::fj_p3_problem(&qf);
    let (q, post, sc) = match &p3 {
        Some((q, post, sc)) => (q.clone(), post.clone(), sc.clone()),
        None => (qf.clone(), std::sync::Arc::new(Vec::new()), std::sync::Arc::new(None)),
    };
    let pre_secs = t1.elapsed().as_secs_f64();
    let found: std::sync::Mutex<Vec<Vec<f64>>> = Default::default();
    let on_sol = |x: &[f64]| found.lock().unwrap().push(x.to_vec());
    let t2 = std::time::Instant::now();
    let prev_cap = super::heuristics::FJ_NOSOL_CAP.with(|c| c.replace(0.0));
    let prev_inc = super::heuristics::FJ_MAIN_INC.with(|c| c.replace(None));
    let prev_stall = super::heuristics::MIX_STALL.with(|c| c.replace(0.0));
    let prev_force = crate::fj_p3_force();
    crate::set_fj_p3_force(p3.is_some());
    let best = super::heuristics::fj_lmip_mix(&q, &q.col_lo, &q.col_up, window, seed ^ 0x52F0_1D00_C0DE_F01D, stop, &on_sol);
    crate::set_fj_p3_force(prev_force);
    super::heuristics::MIX_STALL.with(|c| c.set(prev_stall));
    super::heuristics::FJ_MAIN_INC.with(|c| *c.borrow_mut() = prev_inc);
    super::heuristics::FJ_NOSOL_CAP.with(|c| c.set(prev_cap));
    let fj_secs = t2.elapsed().as_secs_f64();
    let mut sols = found.into_inner().unwrap();
    if let Some(b) = best {
        sols.push(b);
    }
    let nsol = sols.len();
    // 良い順 (後に見つかった解ほど良い) に 3 つまで戻す。繊維のサブ MIP はこのスレッドの印を持ち込まない別のスレッドで解く
    let t3 = std::time::Instant::now();
    let mut out = None;
    let mut tried = 0;
    for xq in sols.into_iter().rev().take(3) {
        tried += 1;
        let y = super::fj_p3_solution(xq, &post, &sc);
        let (pp, ff) = (p.clone(), fold_clone(&f));
        let h = std::thread::spawn(crate::mip::domain::own(move || {
            super::heuristics::SUBMIP_DEPTH.with(|d| d.set(1));
            lift_fiber_mip(&pp, &ff, &y, window, tunable!("ENOMOTO_T_MIP_ROWFOLD_NODES", 1000u64, u64), f64::INFINITY, seed)
        }));
        if let Ok(Some(x)) = h.join() {
            out = Some(x);
            break;
        }
    }
    let line = format!(
        "{head}; light presolve {} ({pre_secs:.2}s, rows {} -> {}); FJ/LM {fj_secs:.2}s found {nsol}; lifted {} of {tried} tried ({:.2}s){}",
        if p3.is_some() { "FJ_P3" } else { "none" },
        qf.m,
        q.m,
        match &out {
            Some(x) => format!("objective {}", p.sense_sign * p.objective(x)),
            None => "none".to_string(),
        },
        t3.elapsed().as_secs_f64(),
        if stop.load(Ordering::Relaxed) { "; stop signal set" } else { "" }
    );
    (out, line)
}

/// [`Fold`] の写し (繊維のサブ MIP を別のスレッドで解くため)
fn fold_clone(f: &Fold) -> Fold {
    f.clone()
}

thread_local! {
    /// FJ のスレッドが受け渡し箱に入れた解の数 ([`note_push`]。FJ・Local-MIP が解を出せなかったかの判定に使う)
    static PUSHES: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// FJ のスレッドが受け渡し箱に解を 1 つ入れた
pub(crate) fn note_push() {
    PUSHES.with(|c| c.set(c.get() + 1));
}

/// このスレッドが受け渡し箱に入れた解の数
pub(crate) fn pushes() -> u64 {
    PUSHES.with(|c| c.get())
}
